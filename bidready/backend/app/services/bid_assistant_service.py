from __future__ import annotations

from datetime import date, datetime, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import AuthenticatedUser
from app.intelligence.extraction.document import DocumentExtractionError, extract_document
from app.intelligence.providers.bid_assistant import (
    BidAssistantProvider,
    BidProviderError,
    BidProviderUnavailableError,
    GroundedCompanyProfile,
    GroundedEvidenceItem,
    InvalidBidProviderResponse,
    ProposalGenerationContext,
    RequirementGenerationContext,
    build_bid_assistant,
)
from app.models.bid_assistant import (
    BidResponse,
    BidResponseReview,
    ProposalSection,
    ResponseEvidence,
)
from app.models.compliance import ComplianceAssessment
from app.models.documents import CompanyDocument
from app.models.evidence import EvidenceMatch
from app.models.organization import Organization, OrganizationMember
from app.models.tender import Requirement, Tender
from app.reports.proposal_exporter import (
    ExportFormat,
    ExportKind,
    export_proposal_package,
)
from app.schemas.bid_assistant import (
    BidResponseDecisionRequest,
    BidResponseOut,
    BidResponseReviewItem,
    BidResponseUpdateRequest,
    GenerateResponsesRequest,
    ProposalSectionOut,
    ResponseEvidenceItem,
    TenderProposalOut,
)
from app.services.organization_service import get_current_organization
from app.storage.base import Storage

MAX_DOCUMENTS_PER_GENERATION = 50
MAX_DOCUMENT_BYTES_PER_GENERATION = 100 * 1024 * 1024


def generate_tender_responses(
    session: Session,
    identity: AuthenticatedUser,
    tender_id: UUID,
    payload: GenerateResponsesRequest | None,
    storage: Storage,
    provider: BidAssistantProvider | None = None,
) -> list[BidResponseOut]:
    organization, membership = get_current_organization(session, identity.id)
    _require_reviewer(membership)
    tender = _get_tender(session, organization.id, tender_id)

    req_query = (
        select(Requirement)
        .where(
            Requirement.organization_id == organization.id,
            Requirement.tender_id == tender.id,
        )
        .order_by(Requirement.created_at, Requirement.id)
    )
    if payload and payload.requirement_ids:
        req_query = req_query.where(Requirement.id.in_(payload.requirement_ids))
    requirements = list(session.scalars(req_query))
    if not requirements:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No matching tender requirements found for response generation.",
        )

    active_provider = provider or _resolve_provider()
    evidence_items = _collect_grounded_evidence(session, organization.id, tender.id, storage)
    company_profile = _company_profile(organization)
    now = datetime.now(timezone.utc)

    for req in requirements:
        ctx = RequirementGenerationContext(
            tender_title=tender.title,
            tender_reference=tender.reference_number,
            issuing_authority=tender.issuing_authority,
            requirement_id=req.id,
            requirement_title=req.title or req.description[:120],
            requirement_description=req.description,
            requirement_category=req.category,
            mandatory=req.mandatory,
            requirement_verified=req.review_status == "VERIFIED",
            company=company_profile,
            evidence_items=evidence_items,
        )
        try:
            draft = active_provider.generate_requirement_response(ctx)
        except BidProviderUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
        except InvalidBidProviderResponse as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=str(exc),
            ) from exc
        except BidProviderError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc

        existing = session.scalar(
            select(BidResponse).where(
                BidResponse.tender_id == tender.id,
                BidResponse.requirement_id == req.id,
                BidResponse.organization_id == organization.id,
            )
        )
        if existing is None:
            existing = BidResponse(
                id=uuid4(),
                organization_id=organization.id,
                tender_id=tender.id,
                requirement_id=req.id,
                generated_by=identity.id,
            )
            session.add(existing)

        existing.draft_text = draft.draft_text
        existing.generation_status = draft.generation_status
        existing.review_status = draft.review_status
        existing.missing_information = draft.missing_information
        existing.ai_provider = draft.ai_provider
        existing.ai_model = draft.ai_model
        existing.is_ai_generated = draft.is_ai_generated
        existing.generated_by = identity.id
        existing.generated_at = now
        existing.reviewed_by = None
        existing.reviewed_at = None
        existing.review_notes = None
        session.flush()

        # Replace evidence links for the regenerated draft
        old_links = list(
            session.scalars(
                select(ResponseEvidence).where(
                    ResponseEvidence.bid_response_id == existing.id,
                    ResponseEvidence.organization_id == organization.id,
                )
            )
        )
        for link in old_links:
            session.delete(link)
        session.flush()

        for ref in draft.evidence_refs:
            session.add(
                ResponseEvidence(
                    id=uuid4(),
                    organization_id=organization.id,
                    bid_response_id=existing.id,
                    company_document_id=ref.company_document_id,
                    evidence_match_id=ref.evidence_match_id,
                    source_kind=ref.source_kind,
                    document_name=ref.document_name,
                    source_excerpt=ref.source_excerpt,
                    source_page=ref.source_page,
                )
            )

        session.add(
            BidResponseReview(
                id=uuid4(),
                organization_id=organization.id,
                bid_response_id=existing.id,
                action="GENERATED",
                reviewer_id=identity.id,
                notes=f"Generated via {draft.ai_provider}"
                + (f" ({draft.ai_model})" if draft.ai_model else ""),
                reviewed_at=now,
            )
        )

    session.commit()
    return list_tender_responses(session, identity, tender.id)


def list_tender_responses(
    session: Session,
    identity: AuthenticatedUser,
    tender_id: UUID,
) -> list[BidResponseOut]:
    organization, _ = get_current_organization(session, identity.id)
    tender = _get_tender(session, organization.id, tender_id)
    rows = list(
        session.scalars(
            select(BidResponse)
            .where(
                BidResponse.organization_id == organization.id,
                BidResponse.tender_id == tender.id,
            )
            .order_by(BidResponse.created_at, BidResponse.id)
        )
    )
    return [_serialize_response(session, organization.id, row) for row in rows]


def get_bid_response(
    session: Session,
    identity: AuthenticatedUser,
    response_id: UUID,
) -> BidResponseOut:
    organization, _ = get_current_organization(session, identity.id)
    row = _get_response(session, organization.id, response_id)
    return _serialize_response(session, organization.id, row)


def update_bid_response(
    session: Session,
    identity: AuthenticatedUser,
    response_id: UUID,
    payload: BidResponseUpdateRequest,
) -> BidResponseOut:
    organization, membership = get_current_organization(session, identity.id)
    _require_reviewer(membership)
    row = _get_response(session, organization.id, response_id)
    now = datetime.now(timezone.utc)

    if payload.draft_text is not None:
        row.draft_text = payload.draft_text.strip() or None
        if row.draft_text and row.review_status in {"NEEDS_INPUT", "APPROVED", "REJECTED", "DRAFT"}:
            row.review_status = "NEEDS_REVIEW"
    if payload.review_notes is not None:
        row.review_notes = payload.review_notes.strip() or None

    row.reviewed_by = identity.id
    row.reviewed_at = now
    session.add(
        BidResponseReview(
            id=uuid4(),
            organization_id=organization.id,
            bid_response_id=row.id,
            action="EDITED",
            reviewer_id=identity.id,
            notes=payload.review_notes,
            reviewed_at=now,
        )
    )
    session.commit()
    return _serialize_response(session, organization.id, row)


def approve_bid_response(
    session: Session,
    identity: AuthenticatedUser,
    response_id: UUID,
    payload: BidResponseDecisionRequest | None = None,
) -> BidResponseOut:
    organization, membership = get_current_organization(session, identity.id)
    _require_reviewer(membership)
    row = _get_response(session, organization.id, response_id)

    if not (row.draft_text and row.draft_text.strip()):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot approve an empty response. Provide or generate grounded content first.",
        )

    now = datetime.now(timezone.utc)
    row.review_status = "APPROVED"
    row.reviewed_by = identity.id
    row.reviewed_at = now
    if payload and payload.notes is not None:
        row.review_notes = payload.notes.strip() or None

    session.add(
        BidResponseReview(
            id=uuid4(),
            organization_id=organization.id,
            bid_response_id=row.id,
            action="APPROVED",
            reviewer_id=identity.id,
            notes=payload.notes if payload else None,
            reviewed_at=now,
        )
    )
    session.commit()
    return _serialize_response(session, organization.id, row)


def reject_bid_response(
    session: Session,
    identity: AuthenticatedUser,
    response_id: UUID,
    payload: BidResponseDecisionRequest | None = None,
) -> BidResponseOut:
    organization, membership = get_current_organization(session, identity.id)
    _require_reviewer(membership)
    row = _get_response(session, organization.id, response_id)
    now = datetime.now(timezone.utc)

    row.review_status = "REJECTED"
    row.reviewed_by = identity.id
    row.reviewed_at = now
    if payload and payload.notes is not None:
        row.review_notes = payload.notes.strip() or None

    session.add(
        BidResponseReview(
            id=uuid4(),
            organization_id=organization.id,
            bid_response_id=row.id,
            action="REJECTED",
            reviewer_id=identity.id,
            notes=payload.notes if payload else None,
            reviewed_at=now,
        )
    )
    session.commit()
    return _serialize_response(session, organization.id, row)


def generate_tender_proposal(
    session: Session,
    identity: AuthenticatedUser,
    tender_id: UUID,
    storage: Storage,
    provider: BidAssistantProvider | None = None,
) -> TenderProposalOut:
    organization, membership = get_current_organization(session, identity.id)
    _require_reviewer(membership)
    tender = _get_tender(session, organization.id, tender_id)

    active_provider = provider or _resolve_provider()
    evidence_items = _collect_grounded_evidence(session, organization.id, tender.id, storage)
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
    responses = list_tender_responses(session, identity, tender.id)

    ctx = ProposalGenerationContext(
        tender_id=tender.id,
        tender_title=tender.title,
        tender_reference=tender.reference_number,
        issuing_authority=tender.issuing_authority,
        tender_description=tender.description,
        company=_company_profile(organization),
        requirements=[
            {
                "id": str(r.id),
                "title": r.title or r.description[:120],
                "description": r.description,
                "category": r.category,
                "mandatory": r.mandatory,
            }
            for r in requirements
        ],
        approved_or_draft_responses=[
            {
                "id": str(resp.id),
                "requirement_id": str(resp.requirement_id),
                "requirement_title": resp.requirement_title,
                "requirement_description": resp.requirement_description,
                "requirement_category": resp.requirement_category,
                "draft_text": resp.draft_text,
                "review_status": resp.review_status,
            }
            for resp in responses
        ],
        evidence_items=evidence_items,
    )

    drafts = active_provider.generate_proposal_sections(ctx)
    now = datetime.now(timezone.utc)

    for draft in drafts:
        section = session.scalar(
            select(ProposalSection).where(
                ProposalSection.tender_id == tender.id,
                ProposalSection.section_key == draft.section_key,
                ProposalSection.organization_id == organization.id,
            )
        )
        if section is None:
            section = ProposalSection(
                id=uuid4(),
                organization_id=organization.id,
                tender_id=tender.id,
                section_key=draft.section_key,
            )
            session.add(section)

        section.title = draft.title
        section.sort_order = draft.sort_order
        section.content = draft.content
        section.status = draft.status
        section.missing_information = draft.missing_information
        section.source_document_ids = [str(uid) for uid in draft.source_document_ids]
        section.source_response_ids = [str(uid) for uid in draft.source_response_ids]
        section.ai_provider = draft.ai_provider
        section.ai_model = draft.ai_model
        section.is_ai_generated = draft.is_ai_generated
        section.generated_at = now

    session.commit()
    return get_tender_proposal(session, identity, tender.id)


def get_tender_proposal(
    session: Session,
    identity: AuthenticatedUser,
    tender_id: UUID,
) -> TenderProposalOut:
    organization, _ = get_current_organization(session, identity.id)
    tender = _get_tender(session, organization.id, tender_id)
    rows = list(
        session.scalars(
            select(ProposalSection)
            .where(
                ProposalSection.organization_id == organization.id,
                ProposalSection.tender_id == tender.id,
            )
            .order_by(ProposalSection.sort_order, ProposalSection.id)
        )
    )
    sections = [_serialize_section(row) for row in rows]
    populated = sum(1 for s in sections if s.status in {"POPULATED", "APPROVED"})
    incomplete = len(sections) - populated
    return TenderProposalOut(
        tender_id=tender.id,
        tender_title=tender.title,
        is_draft=True,
        populated_sections=populated,
        incomplete_sections=incomplete,
        total_sections=len(sections),
        sections=sections,
    )


def export_tender_proposal(
    session: Session,
    identity: AuthenticatedUser,
    tender_id: UUID,
    *,
    export_format: ExportFormat,
    export_kind: ExportKind,
) -> Response:
    organization, _ = get_current_organization(session, identity.id)
    tender = _get_tender(session, organization.id, tender_id)
    proposal = get_tender_proposal(session, identity, tender.id)
    responses = list_tender_responses(session, identity, tender.id)

    if export_kind == "proposal" and not proposal.sections:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Generate a draft proposal before exporting.",
        )

    content, media_type, filename = export_proposal_package(
        organization=organization,
        tender=tender,
        sections=proposal.sections,
        responses=responses,
        export_format=export_format,
        export_kind=export_kind,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


def _resolve_provider() -> BidAssistantProvider:
    try:
        return build_bid_assistant(get_settings())
    except BidProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


def _collect_grounded_evidence(
    session: Session,
    organization_id: UUID,
    tender_id: UUID,
    storage: Storage,
) -> list[GroundedEvidenceItem]:
    latest_assessment = session.scalar(
        select(ComplianceAssessment)
        .where(
            ComplianceAssessment.organization_id == organization_id,
            ComplianceAssessment.tender_id == tender_id,
        )
        .order_by(ComplianceAssessment.created_at.desc(), ComplianceAssessment.id.desc())
        .limit(1)
    )
    matches_by_doc: dict[UUID, EvidenceMatch] = {}
    if latest_assessment is not None:
        matches = session.scalars(
            select(EvidenceMatch).where(
                EvidenceMatch.organization_id == organization_id,
                EvidenceMatch.assessment_id == latest_assessment.id,
                EvidenceMatch.status != "rejected",
            )
        )
        for match in matches:
            existing = matches_by_doc.get(match.company_document_id)
            if existing is None or (match.status == "accepted" and existing.status != "accepted"):
                matches_by_doc[match.company_document_id] = match

    documents = list(
        session.scalars(
            select(CompanyDocument)
            .where(CompanyDocument.organization_id == organization_id)
            .order_by(CompanyDocument.created_at, CompanyDocument.id)
            .limit(MAX_DOCUMENTS_PER_GENERATION)
        )
    )

    items: list[GroundedEvidenceItem] = []
    total_bytes = 0
    ocr_enabled = get_settings().ocr_enabled
    for doc in documents:
        expired = doc.status == "expired" or (
            doc.expires_on is not None and doc.expires_on < date.today()
        )
        match = matches_by_doc.get(doc.id)
        snippet: str | None = None
        if total_bytes < MAX_DOCUMENT_BYTES_PER_GENERATION:
            try:
                raw = storage.download(doc.storage_key)
                total_bytes += len(raw)
                if total_bytes <= MAX_DOCUMENT_BYTES_PER_GENERATION:
                    extracted = extract_document(doc.filename, raw, ocr_enabled=ocr_enabled)
                    snippet = extracted.text[:1500]
            except (FileNotFoundError, DocumentExtractionError):
                snippet = None

        items.append(
            GroundedEvidenceItem(
                company_document_id=doc.id,
                document_name=doc.filename,
                category=doc.document_type,
                evidence_match_id=match.id if match else None,
                match_status=match.status if match else None,
                expired=expired,
                source_excerpt=match.source_excerpt if match else None,
                source_page=match.source_page if match else None,
                extracted_snippet=snippet,
            )
        )
    return items


def _company_profile(organization: Organization) -> GroundedCompanyProfile:
    return GroundedCompanyProfile(
        name=organization.name,
        legal_identifier=organization.legal_identifier,
        industry=organization.industry,
        address=organization.address,
        contact_email=organization.contact_email,
        phone_number=organization.phone_number,
    )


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


def _get_response(
    session: Session, organization_id: UUID, response_id: UUID
) -> BidResponse:
    row = session.scalar(
        select(BidResponse).where(
            BidResponse.id == response_id,
            BidResponse.organization_id == organization_id,
        )
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bid response not found.",
        )
    return row


def _require_reviewer(membership: OrganizationMember) -> None:
    if membership.role == "viewer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Viewer permissions cannot modify bid responses or proposals.",
        )


def _serialize_response(
    session: Session, organization_id: UUID, row: BidResponse
) -> BidResponseOut:
    req = session.scalar(
        select(Requirement).where(
            Requirement.id == row.requirement_id,
            Requirement.organization_id == organization_id,
        )
    )
    evidence_rows = list(
        session.scalars(
            select(ResponseEvidence)
            .where(
                ResponseEvidence.bid_response_id == row.id,
                ResponseEvidence.organization_id == organization_id,
            )
            .order_by(ResponseEvidence.created_at, ResponseEvidence.id)
        )
    )
    review_rows = list(
        session.scalars(
            select(BidResponseReview)
            .where(
                BidResponseReview.bid_response_id == row.id,
                BidResponseReview.organization_id == organization_id,
            )
            .order_by(BidResponseReview.reviewed_at, BidResponseReview.id)
        )
    )
    return BidResponseOut(
        id=row.id,
        tender_id=row.tender_id,
        requirement_id=row.requirement_id,
        requirement_title=req.title or req.description[:120] if req else "Requirement",
        requirement_description=req.description if req else "",
        requirement_category=req.category.upper() if req else "OTHER",
        mandatory=req.mandatory if req else True,
        draft_text=row.draft_text,
        generation_status=row.generation_status,  # type: ignore[arg-type]
        review_status=row.review_status,  # type: ignore[arg-type]
        missing_information=list(row.missing_information or []),
        ai_provider=row.ai_provider,
        ai_model=row.ai_model,
        is_ai_generated=row.is_ai_generated,
        generated_by=row.generated_by,
        generated_at=row.generated_at,
        reviewed_by=row.reviewed_by,
        reviewed_at=row.reviewed_at,
        review_notes=row.review_notes,
        evidence=[
            ResponseEvidenceItem(
                id=ev.id,
                company_document_id=ev.company_document_id,
                evidence_match_id=ev.evidence_match_id,
                source_kind=ev.source_kind,
                document_name=ev.document_name,
                source_excerpt=ev.source_excerpt,
                source_page=ev.source_page,
            )
            for ev in evidence_rows
        ],
        reviews=[
            BidResponseReviewItem(
                id=rev.id,
                action=rev.action,
                reviewer_id=rev.reviewer_id,
                notes=rev.notes,
                reviewed_at=rev.reviewed_at,
            )
            for rev in review_rows
        ],
    )


def _serialize_section(row: ProposalSection) -> ProposalSectionOut:
    return ProposalSectionOut(
        id=row.id,
        tender_id=row.tender_id,
        section_key=row.section_key,  # type: ignore[arg-type]
        title=row.title,
        sort_order=row.sort_order,
        content=row.content,
        status=row.status,  # type: ignore[arg-type]
        missing_information=list(row.missing_information or []),
        source_document_ids=[UUID(val) for val in (row.source_document_ids or [])],
        source_response_ids=[UUID(val) for val in (row.source_response_ids or [])],
        ai_provider=row.ai_provider,
        ai_model=row.ai_model,
        is_ai_generated=row.is_ai_generated,
        generated_at=row.generated_at,
    )
