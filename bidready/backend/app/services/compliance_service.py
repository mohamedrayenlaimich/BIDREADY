from __future__ import annotations

from datetime import date, datetime, timezone
import hashlib
import textwrap
from uuid import UUID, uuid4

import pymupdf
from fastapi import HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import AuthenticatedUser
from app.intelligence.extraction.document import (
    DocumentExtractionError,
    ExtractionBlock,
    extract_document,
)
from app.models.compliance import (
    ComplianceAssessment,
    ComplianceItem,
    ComplianceReport,
    ComplianceReview,
)
from app.models.documents import CompanyDocument, TenderDocument
from app.models.evidence import EvidenceMatch
from app.models.analysis import RequirementEvidence
from app.models.organization import Organization, OrganizationMember
from app.models.tender import Requirement, Tender
from app.rules.evidence_matching import (
    EvidenceProposal,
    candidate_compliance_status,
    propose_evidence_match,
)
from app.schemas.analysis import RequirementEvidenceResponse
from app.schemas.compliance import (
    ComplianceAssessmentResponse,
    ComplianceEvidenceMatchResponse,
    ComplianceReviewResponse,
    ComplianceReviewUpdate,
    ComplianceSummary,
    EvidenceMatchCreate,
    RequirementComplianceResponse,
)
from app.services.organization_service import get_current_organization
from app.storage.base import Storage

MAX_DOCUMENTS_PER_CHECK = 50
MAX_DOCUMENT_BYTES_PER_CHECK = 100 * 1024 * 1024
MAX_TEXT_CHARACTERS_PER_CHECK = 10_000_000
REPORT_DISCLAIMER = (
    "This report is an assistance tool and does not constitute legal "
    "certification or guarantee tender eligibility."
)
REPORT_WARNINGS = [
    "Evidence matches are deterministic suggestions and require human review.",
    "A satisfied status requires accepted evidence and a verified tender requirement.",
    "This report is not legal advice and does not determine legal compliance.",
]


def check_tender_compliance(
    session: Session,
    identity: AuthenticatedUser,
    tender_id: UUID,
    storage: Storage,
) -> ComplianceAssessmentResponse:
    organization, membership = get_current_organization(session, identity.id)
    _require_reviewer(membership)
    tender = _get_tender(session, organization.id, tender_id)
    requirements = list(
        session.scalars(
            select(Requirement)
            .where(
                Requirement.organization_id == organization.id,
                Requirement.tender_id == tender.id,
            )
            .order_by(Requirement.created_at, Requirement.id)
        )
    )
    documents = list(
        session.scalars(
            select(CompanyDocument)
            .where(CompanyDocument.organization_id == organization.id)
            .order_by(CompanyDocument.created_at, CompanyDocument.id)
            .limit(MAX_DOCUMENTS_PER_CHECK + 1)
        )
    )
    if len(documents) > MAX_DOCUMENTS_PER_CHECK:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="This compliance check supports at most 50 company documents.",
        )

    extracted: dict[UUID, list[ExtractionBlock]] = {}
    warnings: list[str] = []
    total_bytes = 0
    total_text = 0
    extraction_uncertain = False
    ocr_enabled = get_settings().ocr_enabled
    for document in documents:
        try:
            content = storage.download(document.storage_key)
        except FileNotFoundError:
            extraction_uncertain = True
            warnings.append(
                f"Stored content for {document.filename} is unavailable; review its metadata manually."
            )
            continue
        total_bytes += len(content)
        if total_bytes > MAX_DOCUMENT_BYTES_PER_CHECK:
            extraction_uncertain = True
            warnings.append(
                "The company-document byte limit was reached; some documents were not analyzed."
            )
            break
        try:
            result = extract_document(
                document.filename,
                content,
                ocr_enabled=ocr_enabled,
            )
        except DocumentExtractionError as exc:
            extraction_uncertain = True
            warnings.append(
                f"{document.filename} could not be text-extracted ({exc.error_code}); "
                "review the original file manually."
            )
            continue
        if result.warnings:
            extraction_uncertain = True
            warnings.extend(
                f"{document.filename}: {warning}" for warning in result.warnings
            )
        total_text += len(result.text)
        if total_text > MAX_TEXT_CHARACTERS_PER_CHECK:
            extraction_uncertain = True
            warnings.append(
                "The extracted-text limit was reached; remaining company documents were not analyzed."
            )
            extracted[document.id] = result.blocks
            break
        extracted[document.id] = result.blocks

    assessment = ComplianceAssessment(
        id=uuid4(),
        organization_id=organization.id,
        tender_id=tender.id,
        status="COMPLETED",
        warnings=list(dict.fromkeys(warnings)),
        assessed_by=identity.id,
    )
    session.add(assessment)
    session.flush()

    for requirement in requirements:
        proposals: list[EvidenceProposal] = []
        for document in documents:
            proposal = propose_evidence_match(
                requirement,
                document,
                extracted.get(document.id, []),
                _organization_identity(organization),
            )
            if proposal is not None:
                proposals.append(proposal)
        proposals.sort(key=lambda proposal: (-proposal.score, str(proposal.document_id)))
        item = ComplianceItem(
            organization_id=organization.id,
            tender_id=tender.id,
            requirement_id=requirement.id,
            assessment_id=assessment.id,
            status=candidate_compliance_status(
                mandatory=requirement.mandatory,
                candidates=proposals,
                accepted_document_ids=set(),
                requirement_verified=requirement.review_status == "VERIFIED",
                extraction_uncertain=extraction_uncertain,
            ),
            notes=_initial_explanation(proposals, requirement.mandatory, extraction_uncertain),
        )
        session.add(item)
        for proposal in proposals:
            document = next(doc for doc in documents if doc.id == proposal.document_id)
            session.add(
                EvidenceMatch(
                    organization_id=organization.id,
                    assessment_id=assessment.id,
                    requirement_id=requirement.id,
                    company_document_id=document.id,
                    status="suggested",
                    confidence=proposal.score,
                    rationale=proposal.explanation,
                    source_excerpt=proposal.excerpt,
                    source_page=proposal.page_number,
                    expires_on=proposal.expires_on,
                )
            )
    session.commit()
    return get_compliance_assessment(session, identity, tender.id)


def get_compliance_assessment(
    session: Session,
    identity: AuthenticatedUser,
    tender_id: UUID,
) -> ComplianceAssessmentResponse:
    organization, _ = get_current_organization(session, identity.id)
    _get_tender(session, organization.id, tender_id)
    assessment = _latest_assessment(session, organization.id, tender_id)
    if assessment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No compliance assessment has been run for this tender.",
        )
    return _serialize_assessment(session, organization, assessment)


def get_requirement_evidence(
    session: Session,
    identity: AuthenticatedUser,
    requirement_id: UUID,
) -> list[ComplianceEvidenceMatchResponse]:
    organization, _ = get_current_organization(session, identity.id)
    requirement = _get_requirement(session, organization.id, requirement_id)
    assessment = _latest_assessment(session, organization.id, requirement.tender_id)
    if assessment is None:
        return []
    return _serialize_matches(
        session,
        organization.id,
        assessment.id,
        requirement.id,
    )


def associate_requirement_evidence(
    session: Session,
    identity: AuthenticatedUser,
    requirement_id: UUID,
    payload: EvidenceMatchCreate,
    storage: Storage,
) -> list[ComplianceEvidenceMatchResponse]:
    organization, membership = get_current_organization(session, identity.id)
    _require_reviewer(membership)
    requirement = _get_requirement(session, organization.id, requirement_id)
    assessment = _latest_assessment(session, organization.id, requirement.tender_id)
    if assessment is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Run a compliance check before associating evidence.",
        )
    document = session.scalar(
        select(CompanyDocument).where(
            CompanyDocument.id == payload.company_document_id,
            CompanyDocument.organization_id == organization.id,
        )
    )
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company document not found.",
        )
    existing = session.scalar(
        select(EvidenceMatch).where(
            EvidenceMatch.assessment_id == assessment.id,
            EvidenceMatch.requirement_id == requirement.id,
            EvidenceMatch.company_document_id == document.id,
        )
    )
    if existing is not None:
        return _serialize_matches(session, organization.id, assessment.id, requirement.id)

    blocks: list[ExtractionBlock] = []
    try:
        content = storage.download(document.storage_key)
        extraction = extract_document(
            document.filename,
            content,
            ocr_enabled=get_settings().ocr_enabled,
        )
        blocks = extraction.blocks
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Company document content is unavailable in private storage.",
        ) from exc
    except DocumentExtractionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Company document could not be text-extracted ({exc.error_code}).",
        ) from exc
    proposal = propose_evidence_match(
        requirement,
        document,
        blocks,
        _organization_identity(organization),
    )
    session.add(
        EvidenceMatch(
            organization_id=organization.id,
            assessment_id=assessment.id,
            requirement_id=requirement.id,
            company_document_id=document.id,
            status="suggested",
            confidence=proposal.score if proposal else 0.0,
            rationale=(
                proposal.explanation
                if proposal
                else "Manually associated by a reviewer; no supporting text excerpt was found."
            ),
            source_excerpt=proposal.excerpt if proposal else None,
            source_page=proposal.page_number if proposal else None,
            expires_on=document.expires_on,
        )
    )
    item = _get_assessment_item(session, organization.id, assessment.id, requirement.id)
    if item.status in {"MISSING", "EXPIRED"}:
        item.status = "NEEDS_REVIEW"
        item.notes = "A reviewer associated a document; evaluate its relevance and validity."
    _record_review(
        session,
        organization.id,
        assessment.id,
        requirement.id,
        identity.id,
        "ASSOCIATE_DOCUMENT",
        notes="Company document manually associated; match remains unverified.",
    )
    session.commit()
    return _serialize_matches(session, organization.id, assessment.id, requirement.id)


def remove_requirement_evidence(
    session: Session,
    identity: AuthenticatedUser,
    requirement_id: UUID,
    match_id: UUID,
) -> None:
    organization, membership = get_current_organization(session, identity.id)
    _require_reviewer(membership)
    requirement = _get_requirement(session, organization.id, requirement_id)
    assessment = _latest_assessment(session, organization.id, requirement.tender_id)
    match = session.scalar(
        select(EvidenceMatch).where(
            EvidenceMatch.id == match_id,
            EvidenceMatch.organization_id == organization.id,
            EvidenceMatch.requirement_id == requirement.id,
            EvidenceMatch.assessment_id == (assessment.id if assessment else None),
        )
    )
    if assessment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No compliance assessment exists for this requirement.",
        )
    if match is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence match not found.")
    match.status = "rejected"
    item = _get_assessment_item(session, organization.id, assessment.id, requirement.id)
    _recompute_after_match_change(session, item, requirement, assessment.id, organization.id)
    _record_review(
        session,
        organization.id,
        assessment.id,
        requirement.id,
        identity.id,
        "REJECT_MATCH",
        match_id=match.id,
        reason="Evidence association removed by a reviewer.",
    )
    session.commit()


def review_compliance(
    session: Session,
    identity: AuthenticatedUser,
    assessment_id: UUID,
    payload: ComplianceReviewUpdate,
) -> RequirementComplianceResponse:
    organization, membership = get_current_organization(session, identity.id)
    _require_reviewer(membership)
    assessment = session.scalar(
        select(ComplianceAssessment).where(
            ComplianceAssessment.id == assessment_id,
            ComplianceAssessment.organization_id == organization.id,
        )
    )
    if assessment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Compliance assessment not found.")
    requirement = session.scalar(
        select(Requirement).where(
            Requirement.id == payload.requirement_id,
            Requirement.organization_id == organization.id,
            Requirement.tender_id == assessment.tender_id,
        )
    )
    if requirement is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found.")
    item = _get_assessment_item(
        session, organization.id, assessment.id, requirement.id
    )
    match: EvidenceMatch | None = None
    if payload.match_id is not None:
        match = session.scalar(
            select(EvidenceMatch).where(
                EvidenceMatch.id == payload.match_id,
                EvidenceMatch.organization_id == organization.id,
                EvidenceMatch.assessment_id == assessment.id,
                EvidenceMatch.requirement_id == requirement.id,
            )
        )
        if match is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence match not found.")
    decision = payload.decision
    if decision == "ACCEPT_MATCH":
        assert match is not None
        if match.status == "rejected":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Rejected evidence cannot be accepted.")
        document = session.scalar(
            select(CompanyDocument).where(
                CompanyDocument.id == match.company_document_id,
                CompanyDocument.organization_id == organization.id,
            )
        )
        if document is None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Evidence document is no longer available.")
        match.status = "accepted"
        if _document_is_expired(document):
            item.status = "EXPIRED"
            item.notes = "Accepted evidence has expired; it cannot satisfy the requirement."
        elif requirement.review_status == "VERIFIED":
            item.status = "SATISFIED"
            item.notes = "Reviewer accepted valid evidence for a verified requirement."
        else:
            item.status = "NEEDS_REVIEW"
            item.notes = "Evidence accepted; the tender requirement itself still needs verification."
    elif decision == "REJECT_MATCH":
        assert match is not None
        match.status = "rejected"
        _recompute_after_match_change(
            session, item, requirement, assessment.id, organization.id
        )
    elif decision == "MARK_MISSING":
        item.status = "MISSING"
        item.notes = payload.notes or "A reviewer marked suitable evidence as missing."
    elif decision == "CONFIRM_EXPIRED":
        assert match is not None
        document = session.scalar(
            select(CompanyDocument).where(
                CompanyDocument.id == match.company_document_id,
                CompanyDocument.organization_id == organization.id,
            )
        )
        if document is None or not _document_is_expired(document):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This document is not recorded as expired.",
            )
        item.status = "EXPIRED"
        item.notes = payload.reason or "Reviewer confirmed that the available evidence is expired."
    elif decision == "NOT_APPLICABLE":
        item.status = "NOT_APPLICABLE"
        item.notes = payload.reason.strip() if payload.reason else None
    elif decision == "ADD_NOTE":
        item.notes = payload.notes.strip() if payload.notes else item.notes

    _record_review(
        session,
        organization.id,
        assessment.id,
        requirement.id,
        identity.id,
        decision,
        match_id=match.id if match else None,
        reason=payload.reason.strip() if payload.reason else None,
        notes=payload.notes.strip() if payload.notes else None,
    )
    session.commit()
    session.refresh(item)
    return _serialize_item(session, organization.id, assessment.id, item)


def generate_compliance_report(
    session: Session,
    identity: AuthenticatedUser,
    tender_id: UUID,
) -> Response:
    organization, _ = get_current_organization(session, identity.id)
    tender = _get_tender(session, organization.id, tender_id)
    assessment = _latest_assessment(session, organization.id, tender.id)
    if assessment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run a compliance check before generating a report.",
        )
    data = _serialize_assessment(session, organization, assessment)
    generated_at = datetime.now(timezone.utc)
    content = _render_report(organization, tender, data, generated_at)
    report = ComplianceReport(
        organization_id=organization.id,
        assessment_id=assessment.id,
        generated_by=identity.id,
        generated_at=generated_at,
        content_sha256=hashlib.sha256(content).hexdigest(),
    )
    session.add(report)
    session.commit()
    filename = f"bidready-compliance-{tender.id}.pdf"
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


def _serialize_assessment(
    session: Session,
    organization: Organization,
    assessment: ComplianceAssessment,
) -> ComplianceAssessmentResponse:
    rows = list(
        session.scalars(
            select(ComplianceItem)
            .where(
                ComplianceItem.organization_id == organization.id,
                ComplianceItem.assessment_id == assessment.id,
            )
            .order_by(ComplianceItem.created_at, ComplianceItem.requirement_id)
        )
    )
    items = [
        _serialize_item(session, organization.id, assessment.id, item)
        for item in rows
    ]
    counts = {
        value: sum(item.status == value for item in items)
        for value in ("SATISFIED", "MISSING", "EXPIRED", "NEEDS_REVIEW", "NOT_APPLICABLE")
    }
    denominator = len(items) - counts["NOT_APPLICABLE"]
    progress = round(100 * counts["SATISFIED"] / denominator, 1) if denominator else 0.0
    return ComplianceAssessmentResponse(
        id=assessment.id,
        tender_id=assessment.tender_id,
        status=assessment.status,
        generated_at=assessment.completed_at,
        warnings=assessment.warnings,
        summary=ComplianceSummary(
            total_requirements=len(items),
            satisfied=counts["SATISFIED"],
            missing=counts["MISSING"],
            expired=counts["EXPIRED"],
            needs_review=counts["NEEDS_REVIEW"],
            not_applicable=counts["NOT_APPLICABLE"],
            progress_percent=progress,
        ),
        items=items,
    )


def _serialize_item(
    session: Session,
    organization_id: UUID,
    assessment_id: UUID,
    item: ComplianceItem,
) -> RequirementComplianceResponse:
    requirement = session.get(Requirement, item.requirement_id)
    if requirement is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found.")
    evidence_rows = session.execute(
        select(RequirementEvidence, TenderDocument.filename)
        .join(TenderDocument, TenderDocument.id == RequirementEvidence.source_document_id)
        .where(
            RequirementEvidence.organization_id == organization_id,
            RequirementEvidence.requirement_id == requirement.id,
            TenderDocument.organization_id == organization_id,
            TenderDocument.tender_id == requirement.tender_id,
        )
        .order_by(RequirementEvidence.created_at, RequirementEvidence.id)
    )
    tender_evidence = [
        RequirementEvidenceResponse(
            id=row.id,
            source_document_id=row.source_document_id,
            document_name=filename,
            page_number=row.page_number,
            section_heading=row.section_heading,
            evidence_excerpt=row.evidence_excerpt,
        )
        for row, filename in evidence_rows
    ]
    matches = _serialize_matches(session, organization_id, assessment_id, requirement.id)
    reviews = list(
        session.scalars(
            select(ComplianceReview)
            .where(
                ComplianceReview.organization_id == organization_id,
                ComplianceReview.assessment_id == assessment_id,
                ComplianceReview.requirement_id == requirement.id,
            )
            .order_by(ComplianceReview.reviewed_at, ComplianceReview.id)
        )
    )
    return RequirementComplianceResponse(
        id=item.id,
        requirement_id=requirement.id,
        title=requirement.title or requirement.description[:300],
        description=requirement.description,
        category=requirement.category.upper(),
        mandatory=requirement.mandatory,
        status=item.status,
        explanation=item.notes or "No explanation recorded.",
        notes=item.notes,
        tender_evidence=tender_evidence,
        matches=matches,
        reviews=[ComplianceReviewResponse.model_validate(review) for review in reviews],
    )


def _serialize_matches(
    session: Session,
    organization_id: UUID,
    assessment_id: UUID,
    requirement_id: UUID,
) -> list[ComplianceEvidenceMatchResponse]:
    rows = session.execute(
        select(EvidenceMatch, CompanyDocument)
        .join(CompanyDocument, CompanyDocument.id == EvidenceMatch.company_document_id)
        .where(
            EvidenceMatch.organization_id == organization_id,
            EvidenceMatch.assessment_id == assessment_id,
            EvidenceMatch.requirement_id == requirement_id,
            CompanyDocument.organization_id == organization_id,
        )
        .order_by(EvidenceMatch.confidence.desc(), EvidenceMatch.created_at)
    )
    return [
        ComplianceEvidenceMatchResponse(
            id=match.id,
            document_id=document.id,
            document_name=document.filename,
            category=document.document_type,
            score=match.confidence or 0.0,
            explanation=match.rationale or "No matching explanation was recorded.",
            source_excerpt=match.source_excerpt,
            page_number=match.source_page,
            expiration_date=document.expires_on,
            evidence_status="EXPIRED"
            if _document_is_expired(document)
            else "CURRENT",
            status=match.status,
        )
        for match, document in rows
    ]


def _latest_assessment(
    session: Session,
    organization_id: UUID,
    tender_id: UUID,
) -> ComplianceAssessment | None:
    return session.scalar(
        select(ComplianceAssessment)
        .where(
            ComplianceAssessment.organization_id == organization_id,
            ComplianceAssessment.tender_id == tender_id,
        )
        .order_by(ComplianceAssessment.created_at.desc(), ComplianceAssessment.id.desc())
        .limit(1)
    )


def _get_assessment_item(
    session: Session,
    organization_id: UUID,
    assessment_id: UUID,
    requirement_id: UUID,
) -> ComplianceItem:
    item = session.scalar(
        select(ComplianceItem).where(
            ComplianceItem.organization_id == organization_id,
            ComplianceItem.assessment_id == assessment_id,
            ComplianceItem.requirement_id == requirement_id,
        )
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requirement is not part of this compliance assessment.",
        )
    return item


def _get_requirement(
    session: Session,
    organization_id: UUID,
    requirement_id: UUID,
) -> Requirement:
    requirement = session.scalar(
        select(Requirement).where(
            Requirement.id == requirement_id,
            Requirement.organization_id == organization_id,
        )
    )
    if requirement is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found.")
    return requirement


def _get_tender(session: Session, organization_id: UUID, tender_id: UUID) -> Tender:
    tender = session.scalar(
        select(Tender).where(
            Tender.id == tender_id,
            Tender.organization_id == organization_id,
        )
    )
    if tender is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")
    return tender


def _record_review(
    session: Session,
    organization_id: UUID,
    assessment_id: UUID,
    requirement_id: UUID,
    reviewed_by: UUID,
    decision: str,
    *,
    match_id: UUID | None = None,
    reason: str | None = None,
    notes: str | None = None,
) -> None:
    session.add(
        ComplianceReview(
            organization_id=organization_id,
            assessment_id=assessment_id,
            requirement_id=requirement_id,
            match_id=match_id,
            decision=decision,
            reason=reason,
            notes=notes,
            reviewed_by=reviewed_by,
            reviewed_at=datetime.now(timezone.utc),
        )
    )


def _recompute_after_match_change(
    session: Session,
    item: ComplianceItem,
    requirement: Requirement,
    assessment_id: UUID,
    organization_id: UUID,
) -> None:
    assessment = session.scalar(
        select(ComplianceAssessment).where(
            ComplianceAssessment.id == assessment_id,
            ComplianceAssessment.organization_id == organization_id,
        )
    )
    rows = session.execute(
        select(EvidenceMatch, CompanyDocument)
        .join(CompanyDocument, CompanyDocument.id == EvidenceMatch.company_document_id)
        .where(
            EvidenceMatch.organization_id == organization_id,
            EvidenceMatch.assessment_id == assessment_id,
            EvidenceMatch.requirement_id == requirement.id,
            CompanyDocument.organization_id == organization_id,
            EvidenceMatch.status != "rejected",
        )
    )
    proposals = [
        EvidenceProposal(
            document_id=document.id,
            score=match.confidence or 0,
            explanation=match.rationale or "",
            excerpt=match.source_excerpt,
            page_number=match.source_page,
            expires_on=document.expires_on,
            expired=_document_is_expired(document),
        )
        for match, document in rows
    ]
    accepted = {
        match.company_document_id
        for match in session.scalars(
            select(EvidenceMatch).where(
                EvidenceMatch.organization_id == organization_id,
                EvidenceMatch.assessment_id == assessment_id,
                EvidenceMatch.requirement_id == requirement.id,
                EvidenceMatch.status == "accepted",
            )
        )
    }
    item.status = candidate_compliance_status(
        mandatory=requirement.mandatory,
        candidates=proposals,
        accepted_document_ids=accepted,
        requirement_verified=requirement.review_status == "VERIFIED",
        extraction_uncertain=bool(assessment and assessment.warnings),
    )
    if item.status == "MISSING":
        item.notes = "No non-rejected suitable evidence remains associated."
    elif item.status == "NEEDS_REVIEW":
        item.notes = "Evidence associations changed; the remaining candidates need review."


def _document_is_expired(document: CompanyDocument) -> bool:
    return document.status == "expired" or (
        document.expires_on is not None and document.expires_on < date.today()
    )


def _organization_identity(organization: Organization) -> tuple[str, ...]:
    return tuple(
        value
        for value in (organization.name, organization.legal_identifier or "")
        if value.strip()
    )


def _require_reviewer(membership: OrganizationMember) -> None:
    if membership.role == "viewer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Viewer permissions cannot change compliance assessments.",
        )


def _initial_explanation(
    proposals: list[EvidenceProposal],
    mandatory: bool,
    extraction_uncertain: bool,
) -> str:
    if proposals:
        if all(proposal.expired for proposal in proposals):
            return "Matching evidence candidates were found, but all are expired."
        return "Potential evidence matches were found; a reviewer must assess relevance and validity."
    if extraction_uncertain:
        return "Some company documents could not be fully searched; review the original files."
    if mandatory:
        return "No suitable evidence match was found in the searchable company document library."
    return "No evidence match was found; applicability needs human review."


def _render_report(
    organization: Organization,
    tender: Tender,
    assessment: ComplianceAssessmentResponse,
    generated_at: datetime,
) -> bytes:
    pdf = pymupdf.open()
    page = pdf.new_page()
    y = 52

    def write(text: str, *, size: int = 10, indent: int = 0) -> None:
        nonlocal page, y
        wrapped = textwrap.wrap(text, width=max(30, 96 - indent)) or [""]
        for line in wrapped:
            if y > 770:
                page = pdf.new_page()
                y = 52
            page.insert_text((50 + indent, y), line, fontsize=size)
            y += size + 5

    write("BidReady Compliance Assistance Report", size=18)
    y += 6
    write(f"Company: {organization.name}", size=12)
    write(f"Tender: {tender.title}", size=12)
    write(f"Report generated: {generated_at.isoformat()}")
    write(f"Compliance assessment: {assessment.id}")
    y += 5
    summary = assessment.summary
    write(
        "Summary: "
        f"{summary.satisfied} satisfied; {summary.missing} missing; "
        f"{summary.expired} expired; {summary.needs_review} needing review; "
        f"{summary.not_applicable} not applicable."
    )
    write(f"Progress (excluding not applicable): {summary.progress_percent:.1f}%")
    y += 8
    for item in assessment.items:
        write(f"{item.status} · {item.category} · {item.title}", size=12)
        write(item.explanation, indent=12)
        if item.tender_evidence:
            for source in item.tender_evidence:
                page_label = f", page {source.page_number}" if source.page_number else ""
                write(f"Tender source {source.document_name}{page_label}: {source.evidence_excerpt}", indent=12)
        if item.matches:
            for match in item.matches:
                write(
                    f"Evidence: {match.document_name} · score {match.score:.2f} · "
                    f"{match.evidence_status} · review {match.status}",
                    indent=12,
                )
                if match.source_excerpt:
                    page_label = f", page {match.page_number}" if match.page_number else ""
                    write(f"Source excerpt{page_label}: {match.source_excerpt}", indent=24)
        else:
            write("No associated company evidence.", indent=12)
        if item.reviews:
            for review in item.reviews:
                write(
                    f"Human review: {review.decision} · {review.reviewed_at.isoformat()}",
                    indent=12,
                )
                if review.reason:
                    write(f"Reason: {review.reason}", indent=24)
                if review.notes:
                    write(f"Reviewer note: {review.notes}", indent=24)
        y += 6
    if assessment.warnings:
        write("Warnings", size=12)
        for warning in assessment.warnings:
            write(f"- {warning}", indent=12)
    write(REPORT_DISCLAIMER, size=10)
    for warning in REPORT_WARNINGS:
        write(f"- {warning}", size=9)
    content = pdf.tobytes()
    pdf.close()
    return content
