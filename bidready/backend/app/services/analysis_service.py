from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.intelligence.classification.context import analyze_clause
from app.intelligence.classification.requirements import (
    classify_obligation,
    extract_requirement_code,
    score_classification_confidence,
    score_evidence_confidence,
)
from app.intelligence.extraction.document import ExtractionBlock
from app.intelligence.validation.evidence import validate_evidence
from app.models.analysis import (
    DocumentExtraction,
    ExtractionJob,
    RequirementEvidence,
    TenderAnalysis,
)
from app.models.documents import TenderDocument
from app.models.organization import OrganizationMember
from app.models.tender import Requirement, Tender
from app.schemas.analysis import (
    AnalysisJobResponse,
    RequirementEvidenceResponse,
    ReviewStatus,
    TenderAnalysisReport,
    TenderAnalysisResponse,
    TenderRequirementResponse,
    TenderRequirementUpdate,
)
from app.services.organization_service import get_current_organization, require_admin

REPORT_LIMITATIONS = [
    "Extracted requirements must be reviewed by a person before use.",
    "This analysis is not legal advice and does not determine legal compliance.",
    "No requirement is created without an exact excerpt from its source document.",
]


def start_analysis(
    session: Session,
    identity: AuthenticatedUser,
    tender_id: UUID,
) -> tuple[ExtractionJob, bool]:
    organization, membership = get_current_organization(session, identity.id)
    require_admin(membership)
    tender = session.scalar(
        select(Tender).where(
            Tender.id == tender_id,
            Tender.organization_id == organization.id,
        )
    )
    if tender is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")
    document_count = session.scalar(
        select(func.count(TenderDocument.id)).where(
            TenderDocument.organization_id == organization.id,
            TenderDocument.tender_id == tender.id,
        )
    )
    if not document_count:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Upload at least one tender document before starting analysis.",
        )
    active_job = session.scalar(
        select(ExtractionJob)
        .where(
            ExtractionJob.organization_id == organization.id,
            ExtractionJob.tender_id == tender.id,
            ExtractionJob.status.in_(("PENDING", "PROCESSING")),
        )
        .order_by(ExtractionJob.created_at.desc())
    )
    if active_job is not None:
        return active_job, False

    now = datetime.now(timezone.utc)
    analysis = TenderAnalysis(
        id=uuid4(),
        organization_id=organization.id,
        tender_id=tender.id,
        status="PENDING",
        provider="rules",
    )
    job = ExtractionJob(
        id=uuid4(),
        organization_id=organization.id,
        tender_id=tender.id,
        analysis_id=analysis.id,
        status="PENDING",
        attempts=0,
        available_at=now,
    )
    session.add(analysis)
    session.flush()
    session.add(job)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        active_job = session.scalar(
            select(ExtractionJob)
            .where(
                ExtractionJob.organization_id == organization.id,
                ExtractionJob.tender_id == tender.id,
                ExtractionJob.status.in_(("PENDING", "PROCESSING")),
            )
            .order_by(ExtractionJob.created_at.desc())
        )
        if active_job is not None:
            return active_job, False
        raise
    session.refresh(job)
    return job, True


def get_job(
    session: Session,
    identity: AuthenticatedUser,
    job_id: UUID,
) -> AnalysisJobResponse:
    organization, _ = get_current_organization(session, identity.id)
    job = session.scalar(
        select(ExtractionJob).where(
            ExtractionJob.id == job_id,
            ExtractionJob.organization_id == organization.id,
        )
    )
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis job not found.")
    return AnalysisJobResponse.model_validate(job)


def get_latest_analysis(
    session: Session,
    identity: AuthenticatedUser,
    tender_id: UUID,
) -> TenderAnalysisResponse:
    organization, _ = get_current_organization(session, identity.id)
    _require_tender(session, organization.id, tender_id)
    analysis = session.scalar(
        select(TenderAnalysis)
        .where(
            TenderAnalysis.organization_id == organization.id,
            TenderAnalysis.tender_id == tender_id,
        )
        .order_by(TenderAnalysis.created_at.desc(), TenderAnalysis.id.desc())
        .limit(1)
    )
    if analysis is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No analysis has been started for this tender.",
        )
    job = session.scalar(
        select(ExtractionJob).where(ExtractionJob.analysis_id == analysis.id)
    )
    requirement_count = session.scalar(
        select(func.count(func.distinct(RequirementEvidence.requirement_id))).where(
            RequirementEvidence.analysis_id == analysis.id,
            RequirementEvidence.organization_id == organization.id,
        )
    ) or 0
    warning_rows = session.scalars(
        select(DocumentExtraction.warnings).where(
            DocumentExtraction.analysis_id == analysis.id,
            DocumentExtraction.organization_id == organization.id,
        )
    )
    warnings = sorted({warning for row in warning_rows for warning in row})
    return TenderAnalysisResponse(
        id=analysis.id,
        tender_id=analysis.tender_id,
        status=analysis.status,
        provider=analysis.provider,
        error_message=analysis.error_message,
        job_id=job.id if job else None,
        requirement_count=requirement_count,
        warnings=warnings,
        created_at=analysis.created_at,
        started_at=analysis.started_at,
        completed_at=analysis.completed_at,
    )


def list_requirements(
    session: Session,
    identity: AuthenticatedUser,
    tender_id: UUID,
) -> list[TenderRequirementResponse]:
    organization, _ = get_current_organization(session, identity.id)
    _require_tender(session, organization.id, tender_id)
    analysis = session.scalar(
        select(TenderAnalysis)
        .where(
            TenderAnalysis.organization_id == organization.id,
            TenderAnalysis.tender_id == tender_id,
        )
        .order_by(TenderAnalysis.created_at.desc(), TenderAnalysis.id.desc())
        .limit(1)
    )
    if analysis is None:
        return []
    requirements = session.scalars(
        select(Requirement)
        .join(
            RequirementEvidence,
            RequirementEvidence.requirement_id == Requirement.id,
        )
        .where(
            RequirementEvidence.analysis_id == analysis.id,
            RequirementEvidence.organization_id == organization.id,
            Requirement.organization_id == organization.id,
            Requirement.tender_id == tender_id,
        )
        .distinct()
        .order_by(Requirement.created_at, Requirement.id)
    )
    return [
        _serialize_requirement(session, requirement, analysis.id)
        for requirement in requirements
    ]


def update_requirement(
    session: Session,
    identity: AuthenticatedUser,
    requirement_id: UUID,
    updates: TenderRequirementUpdate,
) -> TenderRequirementResponse:
    organization, membership = get_current_organization(session, identity.id)
    _require_reviewer(membership)
    requirement, analysis_id = _get_requirement(
        session, organization.id, requirement_id
    )
    for field, value in updates.model_dump(exclude_unset=True).items():
        if field == "category" and value is not None:
            value = value.lower()
        setattr(requirement, field, value)
    requirement.review_status = "NEEDS_REVIEW"
    requirement.status = "unreviewed"
    session.commit()
    session.refresh(requirement)
    return _serialize_requirement(session, requirement, analysis_id)


def review_requirement(
    session: Session,
    identity: AuthenticatedUser,
    requirement_id: UUID,
    review_status: ReviewStatus,
) -> TenderRequirementResponse:
    organization, membership = get_current_organization(session, identity.id)
    _require_reviewer(membership)
    requirement, analysis_id = _get_requirement(
        session, organization.id, requirement_id
    )
    if review_status == "VERIFIED":
        evidence_rows = list(
            session.execute(
                select(RequirementEvidence, DocumentExtraction.extracted_text).join(
                    DocumentExtraction,
                    (DocumentExtraction.analysis_id == RequirementEvidence.analysis_id)
                    & (
                        DocumentExtraction.source_document_id
                        == RequirementEvidence.source_document_id
                    ),
                ).where(
                    RequirementEvidence.organization_id == organization.id,
                    RequirementEvidence.requirement_id == requirement.id,
                    RequirementEvidence.analysis_id == analysis_id,
                    DocumentExtraction.organization_id == organization.id,
                )
            )
        )
        if not evidence_rows or any(
            evidence.evidence_excerpt not in extracted_text
            for evidence, extracted_text in evidence_rows
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Requirement cannot be verified because its source evidence is unavailable.",
            )
    requirement.review_status = review_status
    session.commit()
    session.refresh(requirement)
    return _serialize_requirement(session, requirement, analysis_id)


def get_analysis_report(
    session: Session,
    identity: AuthenticatedUser,
    tender_id: UUID,
) -> TenderAnalysisReport:
    analysis = get_latest_analysis(session, identity, tender_id)
    requirements = list_requirements(session, identity, tender_id)
    return TenderAnalysisReport(
        tender_id=tender_id,
        analysis_id=analysis.id,
        status=analysis.status,
        provider=analysis.provider,
        generated_at=datetime.now(timezone.utc),
        requirements=requirements,
        limitations=REPORT_LIMITATIONS,
    )


def _serialize_requirement(
    session: Session,
    requirement: Requirement,
    analysis_id: UUID,
) -> TenderRequirementResponse:
    rows = session.execute(
        select(RequirementEvidence, TenderDocument.filename)
        .join(
            TenderDocument,
            TenderDocument.id == RequirementEvidence.source_document_id,
        )
        .where(
            RequirementEvidence.requirement_id == requirement.id,
            RequirementEvidence.analysis_id == analysis_id,
            RequirementEvidence.organization_id == requirement.organization_id,
        )
        .order_by(RequirementEvidence.page_number, RequirementEvidence.id)
    )
    evidence = [
        RequirementEvidenceResponse(
            id=row.id,
            source_document_id=row.source_document_id,
            document_name=filename,
            page_number=row.page_number,
            section_heading=row.section_heading,
            evidence_excerpt=row.evidence_excerpt,
        )
        for row, filename in rows
    ]
    source_text = requirement.evidence_excerpt or requirement.description
    section_heading = evidence[0].section_heading if evidence else requirement.source_reference
    primary_page = evidence[0].page_number if evidence else requirement.source_page
    primary_document_id = (
        evidence[0].source_document_id if evidence else requirement.source_document_id
    )
    category = requirement.category.upper()  # type: ignore[assignment]
    code = extract_requirement_code(source_text)
    clause_analysis = analyze_clause(source_text, section_heading)
    _, obligation_type, condition_text = classify_obligation(
        source_text,
        category,  # type: ignore[arg-type]
        section_heading,
    )
    classification_confidence = score_classification_confidence(
        source_text,
        category,  # type: ignore[arg-type]
        section_heading,
        clause_analysis,
    )

    extraction_row = None
    if primary_document_id is not None:
        extraction_row = session.execute(
            select(
                DocumentExtraction.extracted_text,
                DocumentExtraction.blocks,
                DocumentExtraction.page_count,
            ).where(
                DocumentExtraction.analysis_id == analysis_id,
                DocumentExtraction.organization_id == requirement.organization_id,
                DocumentExtraction.source_document_id == primary_document_id,
            )
        ).first()

    extraction_confidence: float | None = None
    evidence_quality: str | None = None
    warnings = list(clause_analysis.ambiguity_warnings)
    if obligation_type == "conditional":
        warnings.append("Conditional requirement; confirm whether it applies.")
    if extraction_row is not None:
        extracted_text, blocks, page_count = extraction_row
        matched_block = _find_evidence_block(
            blocks,
            source_text,
            primary_page,
            section_heading,
        )
        if matched_block is not None:
            extraction_confidence, extraction_warnings = score_evidence_confidence(
                matched_block,
                source_text,
            )
            validation = validate_evidence(
                source_text,
                extracted_text,
                page_number=primary_page,
                page_count=page_count,
                ocr_derived=matched_block.ocr_derived,
                reconstructed=matched_block.reconstructed,
            )
            evidence_quality = validation.quality
            warnings.extend(validation.warnings)
            warnings.extend(extraction_warnings)
    if evidence_quality is None:
        validation = validate_evidence(
            source_text,
            source_text,
            page_number=primary_page,
        )
        evidence_quality = validation.quality
    return TenderRequirementResponse(
        id=requirement.id,
        title=requirement.title or requirement.description[:300],
        description=requirement.description,
        category=category,
        mandatory=requirement.mandatory,
        requirement_code=code,
        obligation_type=obligation_type,
        condition_text=condition_text,
        confidence=requirement.confidence,
        extraction_confidence=extraction_confidence,
        classification_confidence=classification_confidence,
        evidence_quality=evidence_quality,  # type: ignore[arg-type]
        actor=clause_analysis.actor,
        lifecycle_stage=clause_analysis.lifecycle_stage,
        clause_type=clause_analysis.clause_type,
        warnings=list(dict.fromkeys(warnings)),
        review_status=requirement.review_status,
        evidence=evidence,
        created_at=requirement.created_at,
        updated_at=requirement.updated_at,
    )


def _find_evidence_block(
    blocks: list[dict[str, object]],
    excerpt: str,
    page_number: int | None,
    section_heading: str | None,
) -> ExtractionBlock | None:
    candidates: list[tuple[int, ExtractionBlock]] = []
    for raw in blocks or []:
        if not isinstance(raw, dict):
            continue
        kind = str(raw.get("kind") or "paragraph")
        if kind == "heading":
            continue
        text = str(raw.get("text") or "")
        if not text or excerpt not in text:
            continue
        block = ExtractionBlock(
            kind=kind,  # type: ignore[arg-type]
            text=text,
            page_number=raw.get("page_number") if isinstance(raw.get("page_number"), int) else None,
            section_heading=(
                str(raw["section_heading"])
                if raw.get("section_heading") is not None
                else None
            ),
            ocr_derived=bool(raw.get("ocr_derived")),
            reconstructed=bool(raw.get("reconstructed")),
        )
        score = 0
        if page_number is None or block.page_number == page_number:
            score += 2
        if section_heading is None or block.section_heading == section_heading:
            score += 1
        candidates.append((score, block))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def _get_requirement(
    session: Session,
    organization_id: UUID,
    requirement_id: UUID,
) -> tuple[Requirement, UUID]:
    result = session.execute(
        select(Requirement, RequirementEvidence.analysis_id)
        .join(
            RequirementEvidence,
            RequirementEvidence.requirement_id == Requirement.id,
        )
        .where(
            Requirement.id == requirement_id,
            Requirement.organization_id == organization_id,
            RequirementEvidence.organization_id == organization_id,
        )
        .order_by(RequirementEvidence.created_at.desc())
        .limit(1)
    ).first()
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requirement not found.",
        )
    return result[0], result[1]


def _require_tender(session: Session, organization_id: UUID, tender_id: UUID) -> Tender:
    tender = session.scalar(
        select(Tender).where(
            Tender.id == tender_id,
            Tender.organization_id == organization_id,
        )
    )
    if tender is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")
    return tender


def _require_reviewer(membership: OrganizationMember) -> None:
    if membership.role == "viewer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Viewer permissions cannot review tender requirements.",
        )
