from datetime import date, timedelta
from uuid import uuid4

from app.intelligence.extraction.document import ExtractionBlock
from app.models.documents import CompanyDocument
from app.models.tender import Requirement
from app.rules.evidence_matching import (
    candidate_compliance_status,
    propose_evidence_match,
)


def _requirement(*, mandatory: bool = True) -> Requirement:
    return Requirement(
        id=uuid4(),
        organization_id=uuid4(),
        tender_id=uuid4(),
        title="Valid tax certificate",
        description="The bidder must provide a valid tax certificate.",
        category="administrative",
        mandatory=mandatory,
        review_status="VERIFIED",
    )


def _document(
    *,
    name: str = "tax-certificate.pdf",
    category: str = "tax_certificate",
    expires_on: date | None = None,
    status: str = "active",
) -> CompanyDocument:
    return CompanyDocument(
        id=uuid4(),
        organization_id=uuid4(),
        filename=name,
        storage_key="opaque",
        media_type="application/pdf",
        document_type=category,
        status=status,
        expires_on=expires_on,
    )


def test_matching_uses_category_and_verbatim_excerpt_with_page() -> None:
    requirement = _requirement()
    document = _document()

    proposal = propose_evidence_match(
        requirement,
        document,
        [
            ExtractionBlock(
                kind="paragraph",
                text="The bidder must provide a valid tax certificate.",
                page_number=3,
            )
        ],
    )

    assert proposal is not None
    assert proposal.score > 0
    assert proposal.excerpt == "The bidder must provide a valid tax certificate."
    assert proposal.page_number == 3
    assert proposal.expired is False


def test_unrelated_document_is_not_a_candidate() -> None:
    proposal = propose_evidence_match(
        _requirement(),
        _document(name="insurance-policy.pdf", category="insurance"),
        [ExtractionBlock(kind="paragraph", text="Professional liability insurance coverage.")],
    )

    assert proposal is None


def test_only_human_accepted_current_evidence_satisfies_verified_requirement() -> None:
    requirement = _requirement()
    current_document = _document()
    current = propose_evidence_match(
        requirement,
        current_document,
        [ExtractionBlock(kind="paragraph", text="Valid tax certificate.")],
    )
    assert current is not None
    assert (
        candidate_compliance_status(
            mandatory=True,
            candidates=[current],
            accepted_document_ids=set(),
            requirement_verified=True,
            extraction_uncertain=False,
        )
        == "NEEDS_REVIEW"
    )
    assert (
        candidate_compliance_status(
            mandatory=True,
            candidates=[current],
            accepted_document_ids={current_document.id},
            requirement_verified=True,
            extraction_uncertain=False,
        )
        == "SATISFIED"
    )

    expired_document = _document(
        expires_on=date.today() - timedelta(days=1),
    )
    expired = propose_evidence_match(
        requirement,
        expired_document,
        [ExtractionBlock(kind="paragraph", text="Valid tax certificate.")],
    )
    assert expired is not None
    assert (
        candidate_compliance_status(
            mandatory=True,
            candidates=[expired],
            accepted_document_ids=set(),
            requirement_verified=True,
            extraction_uncertain=False,
        )
        == "EXPIRED"
    )


def test_missing_evidence_and_uncertain_search_do_not_claim_satisfaction() -> None:
    assert (
        candidate_compliance_status(
            mandatory=True,
            candidates=[],
            accepted_document_ids=set(),
            requirement_verified=True,
            extraction_uncertain=False,
        )
        == "MISSING"
    )
    assert (
        candidate_compliance_status(
            mandatory=True,
            candidates=[],
            accepted_document_ids=set(),
            requirement_verified=True,
            extraction_uncertain=True,
        )
        == "NEEDS_REVIEW"
    )
