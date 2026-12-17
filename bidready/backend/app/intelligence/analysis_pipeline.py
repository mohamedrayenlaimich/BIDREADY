from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import logging
from uuid import UUID

import httpx
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from storage3.utils import StorageException

from app.config import Settings, get_settings
from app.database.session import get_session_factory
from app.intelligence.classification.requirements import (
    RequirementCandidate,
    detect_requirements,
)
from app.intelligence.extraction.document import (
    DocumentExtractionError,
    ExtractedDocument,
    extract_document,
)
from app.intelligence.providers.classifier import (
    ClassificationError,
    build_classifier,
)
from app.intelligence.validation.evidence import (
    EvidenceOccurrence,
    validate_evidence,
)
from app.models.analysis import (
    DocumentExtraction,
    ExtractionJob,
    RequirementEvidence,
    TenderAnalysis,
)
from app.models.documents import TenderDocument
from app.models.tender import Requirement
from app.storage.base import Storage

logger = logging.getLogger(__name__)
MAX_ANALYSIS_DOCUMENTS = 50
MAX_ANALYSIS_CHARACTERS = 10_000_000
MAX_JOB_ATTEMPTS = 2
RETRY_DELAY_SECONDS = 30
STALE_JOB_SECONDS = 60 * 60


class StorageReadError(Exception):
    error_code = "STORAGE_UNAVAILABLE"
    message = "Document storage is temporarily unavailable."


class EvidenceValidationError(Exception):
    error_code = "EVIDENCE_VALIDATION_FAILED"
    message = "An extracted requirement did not match its stored source evidence."


@dataclass(frozen=True)
class SourceDocument:
    id: UUID
    filename: str
    storage_key: str


def claim_next_job(
    session_factory: sessionmaker[Session] | None = None,
) -> UUID | None:
    factory = session_factory or get_session_factory()
    now = datetime.now(timezone.utc)
    with factory() as session:
        stale = session.scalar(
            select(ExtractionJob)
            .where(
                ExtractionJob.status == "PROCESSING",
                ExtractionJob.started_at <= now - timedelta(seconds=STALE_JOB_SECONDS),
            )
            .order_by(ExtractionJob.started_at, ExtractionJob.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if stale is not None:
            analysis = session.get(TenderAnalysis, stale.analysis_id)
            if stale.attempts < MAX_JOB_ATTEMPTS:
                stale.status = "PENDING"
                stale.started_at = None
                stale.available_at = now
                stale.error_code = "WORKER_INTERRUPTED"
                stale.error_message = "A worker stopped before completing analysis. Retry scheduled."
                if analysis is not None:
                    analysis.status = "PENDING"
                    analysis.error_message = stale.error_message
            else:
                stale.status = "FAILED"
                stale.error_code = "WORKER_INTERRUPTED"
                stale.error_message = "Analysis could not complete after a worker interruption."
                stale.completed_at = now
                if analysis is not None:
                    analysis.status = "FAILED"
                    analysis.error_message = stale.error_message
                    analysis.completed_at = now
            session.flush()
            if stale.status == "FAILED":
                session.commit()
                return None
        candidate_id = session.scalar(
            select(ExtractionJob.id)
            .where(
                ExtractionJob.status == "PENDING",
                ExtractionJob.available_at <= now,
            )
            .order_by(ExtractionJob.created_at, ExtractionJob.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if candidate_id is None:
            return None
        claimed = session.execute(
            update(ExtractionJob)
            .where(
                ExtractionJob.id == candidate_id,
                ExtractionJob.status == "PENDING",
            )
            .values(
                status="PROCESSING",
                attempts=ExtractionJob.attempts + 1,
                started_at=now,
                error_code=None,
                error_message=None,
            )
        )
        if claimed.rowcount != 1:
            session.rollback()
            return None
        analysis = session.get(TenderAnalysis, session.scalar(
            select(ExtractionJob.analysis_id).where(ExtractionJob.id == candidate_id)
        ))
        if analysis is not None:
            analysis.status = "PROCESSING"
            analysis.started_at = now
            analysis.error_message = None
        session.commit()
        return candidate_id


def process_analysis_job(
    job_id: UUID,
    storage: Storage,
    *,
    settings: Settings | None = None,
    session_factory: sessionmaker[Session] | None = None,
) -> None:
    factory = session_factory or get_session_factory()
    configuration = settings or get_settings()
    with factory() as session:
        job = session.get(ExtractionJob, job_id)
        if job is None or job.status != "PROCESSING":
            return
        analysis_id = job.analysis_id
        organization_id = job.organization_id
        tender_id = job.tender_id
        documents = list(
            session.scalars(
                select(TenderDocument)
                .where(
                    TenderDocument.tender_id == tender_id,
                    TenderDocument.organization_id == organization_id,
                )
                .order_by(TenderDocument.created_at, TenderDocument.id)
            )
        )
        sources = [
            SourceDocument(
                id=document.id,
                filename=document.filename,
                storage_key=document.storage_key,
            )
            for document in documents
        ]
    if not sources:
        _fail_job(
            job_id,
            error_code="NO_TENDER_DOCUMENTS",
            error_message="No tender documents are available for analysis.",
            session_factory=factory,
        )
        return
    if len(sources) > MAX_ANALYSIS_DOCUMENTS:
        _fail_job(
            job_id,
            error_code="DOCUMENT_LIMIT_EXCEEDED",
            error_message="A single analysis can process at most 50 tender documents.",
            session_factory=factory,
        )
        return

    extracted: list[tuple[SourceDocument, ExtractedDocument]] = []
    candidates: list[RequirementCandidate] = []
    total_characters = 0
    try:
        for source in sources:
            try:
                content = storage.download(source.storage_key)
            except FileNotFoundError:
                _fail_job(
                    job_id,
                    error_code="SOURCE_FILE_MISSING",
                    error_message="A tender document's stored content is unavailable.",
                    session_factory=factory,
                )
                return
            except (StorageException, httpx.HTTPError, OSError) as exc:
                raise StorageReadError from exc
            result = extract_document(
                source.filename,
                content,
                ocr_enabled=configuration.ocr_enabled,
            )
            total_characters += len(result.text)
            if total_characters > MAX_ANALYSIS_CHARACTERS:
                raise DocumentExtractionError(
                    "Combined extracted text exceeds the safe analysis limit."
                )
            doc_candidates = detect_requirements(source.id, result.blocks)
            if result.text.strip() and not doc_candidates:
                warning = (
                    "No requirements were detected in this document despite extracted text; "
                    "review the original file manually."
                )
                if warning not in result.warnings:
                    result.warnings.append(warning)
            extracted.append((source, result))
            candidates.extend(doc_candidates)

        classifier = build_classifier(configuration)
        classified = classifier.classify(candidates)
        if len(classified) != len(candidates):
            raise ClassificationError("The classifier returned an incomplete result.")
        extracted_by_document = {
            source.id: result for source, result in extracted
        }
        for candidate in classified:
            occurrences = candidate.occurrences or (
                EvidenceOccurrence(
                    source_document_id=candidate.source_document_id,
                    page_number=candidate.page_number,
                    section_heading=candidate.section_heading,
                    evidence_excerpt=candidate.evidence_excerpt,
                ),
            )
            for occurrence in occurrences:
                result = extracted_by_document.get(occurrence.source_document_id)
                if result is None:
                    raise EvidenceValidationError()
                validation = validate_evidence(
                    occurrence.evidence_excerpt,
                    result.text,
                    page_number=occurrence.page_number,
                    page_count=result.page_count,
                    ocr_derived=occurrence.ocr_derived,
                    reconstructed=occurrence.reconstructed,
                )
                if not validation.valid:
                    raise EvidenceValidationError()
        _persist_results(
            job_id,
            analysis_id,
            organization_id,
            tender_id,
            sources,
            extracted,
            classified,
            classifier.name,
            session_factory=factory,
        )
    except StorageReadError as exc:
        with factory() as session:
            current_job = session.get(ExtractionJob, job_id)
            attempt = current_job.attempts if current_job is not None else MAX_JOB_ATTEMPTS
        if attempt < MAX_JOB_ATTEMPTS:
            _retry_job(job_id, exc.error_code, exc.message, session_factory=factory)
        else:
            _fail_job(job_id, exc.error_code, exc.message, session_factory=factory)
    except (DocumentExtractionError, ClassificationError, EvidenceValidationError) as exc:
        _fail_job(
            job_id,
            error_code=getattr(exc, "error_code", "ANALYSIS_FAILED"),
            error_message=str(exc),
            session_factory=factory,
        )
    except SQLAlchemyError as exc:
        logger.error(
            "Tender analysis database operation failed job_id=%s error_type=%s",
            job_id,
            type(exc).__name__,
        )
        _fail_job(
            job_id,
            error_code="DATABASE_OPERATION_FAILED",
            error_message="Analysis could not be saved because of a database error.",
            session_factory=factory,
        )
    except Exception as exc:
        logger.error(
            "Tender analysis failed unexpectedly job_id=%s error_type=%s",
            job_id,
            type(exc).__name__,
        )
        _fail_job(
            job_id,
            error_code="ANALYSIS_FAILED",
            error_message="Analysis could not be completed because of an unexpected processing error.",
            session_factory=factory,
        )


def _persist_results(
    job_id: UUID,
    analysis_id: UUID,
    organization_id: UUID,
    tender_id: UUID,
    sources: list[SourceDocument],
    extracted: list[tuple[SourceDocument, ExtractedDocument]],
    candidates: list[RequirementCandidate],
    provider_name: str,
    *,
    session_factory: sessionmaker[Session],
) -> None:
    now = datetime.now(timezone.utc)
    source_by_id = {source.id: source for source in sources}
    with session_factory() as session:
        job = session.get(ExtractionJob, job_id)
        analysis = session.get(TenderAnalysis, analysis_id)
        if job is None or analysis is None or job.status != "PROCESSING":
            return
        for source, result in extracted:
            session.add(
                DocumentExtraction(
                    organization_id=organization_id,
                    analysis_id=analysis_id,
                    source_document_id=source.id,
                    extracted_text=result.text,
                    blocks=result.serialized_blocks(),
                    page_count=result.page_count,
                    warnings=result.warnings,
                )
            )
        for candidate in candidates:
            requirement = Requirement(
                organization_id=organization_id,
                tender_id=tender_id,
                title=candidate.title,
                description=candidate.evidence_excerpt,
                category=candidate.category,
                mandatory=candidate.mandatory,
                status="unreviewed",
                review_status="NEEDS_REVIEW",
                confidence=candidate.confidence,
                evidence_excerpt=candidate.evidence_excerpt,
                source_document_id=candidate.source_document_id,
                source_page=candidate.page_number,
                source_reference=candidate.section_heading,
            )
            session.add(requirement)
            session.flush()
            occurrences = candidate.occurrences or (
                EvidenceOccurrence(
                    source_document_id=candidate.source_document_id,
                    page_number=candidate.page_number,
                    section_heading=candidate.section_heading,
                    evidence_excerpt=candidate.evidence_excerpt,
                ),
            )
            seen_occurrences: set[tuple[UUID, int | None, str]] = set()
            for occurrence in occurrences:
                source = source_by_id.get(occurrence.source_document_id)
                if source is None:
                    continue
                occurrence_key = (
                    source.id,
                    occurrence.page_number,
                    occurrence.evidence_excerpt,
                )
                if occurrence_key in seen_occurrences:
                    continue
                seen_occurrences.add(occurrence_key)
                session.add(
                    RequirementEvidence(
                        organization_id=organization_id,
                        analysis_id=analysis_id,
                        requirement_id=requirement.id,
                        source_document_id=source.id,
                        page_number=occurrence.page_number,
                        section_heading=occurrence.section_heading,
                        evidence_excerpt=occurrence.evidence_excerpt,
                    )
                )
        job.status = "COMPLETED"
        job.completed_at = now
        job.error_code = None
        job.error_message = None
        analysis.status = "COMPLETED"
        analysis.provider = provider_name
        analysis.error_message = None
        analysis.completed_at = now
        session.commit()


def _retry_job(
    job_id: UUID,
    error_code: str,
    error_message: str,
    *,
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory() as session:
        job = session.get(ExtractionJob, job_id)
        if job is None:
            return
        job.status = "PENDING"
        job.error_code = error_code
        job.error_message = f"{error_message} Retry scheduled."
        job.available_at = datetime.now(timezone.utc) + timedelta(
            seconds=RETRY_DELAY_SECONDS
        )
        analysis = session.get(TenderAnalysis, job.analysis_id)
        if analysis is not None:
            analysis.status = "PENDING"
            analysis.error_message = job.error_message
        session.commit()


def _fail_job(
    job_id: UUID,
    *,
    error_code: str,
    error_message: str,
    session_factory: sessionmaker[Session] | None = None,
) -> None:
    factory = session_factory or get_session_factory()
    now = datetime.now(timezone.utc)
    with factory() as session:
        job = session.get(ExtractionJob, job_id)
        if job is None:
            return
        job.status = "FAILED"
        job.error_code = error_code
        job.error_message = error_message
        job.completed_at = now
        analysis = session.get(TenderAnalysis, job.analysis_id)
        if analysis is not None:
            analysis.status = "FAILED"
            analysis.error_message = error_message
            analysis.completed_at = now
        session.commit()
