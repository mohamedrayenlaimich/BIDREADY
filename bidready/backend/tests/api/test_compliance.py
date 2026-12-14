from io import BytesIO
from uuid import UUID, uuid4

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import AuthenticatedUser, get_current_user
from app.dependencies import get_storage
from app.models.compliance import ComplianceAssessment, ComplianceItem, ComplianceReport, ComplianceReview
from app.models.documents import CompanyDocument
from app.models.organization import Organization, OrganizationMember
from app.models.tender import Requirement, Tender
from app.models.user import UserProfile


class ComplianceMemoryStorage:
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    def upload(self, key: str, content: bytes, content_type: str) -> str:
        self.files[key] = content
        return key

    def download(self, key: str) -> bytes:
        return self.files[key]

    def delete(self, key: str) -> None:
        self.files.pop(key, None)


def _pdf(text: str) -> bytes:
    output = BytesIO()
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), text)
    pdf.save(output)
    pdf.close()
    return output.getvalue()


def _create_org_and_tender(client: TestClient) -> tuple[str, str]:
    organization = client.post(
        "/api/v1/organizations",
        json={
            "name": "Compliance Test Organization",
            "legal_identifier": "COMPLIANCE-1",
            "industry": "Testing",
            "address": "Synthetic address",
            "contact_email": "compliance@example.test",
            "phone_number": "000",
        },
    )
    assert organization.status_code == 201, organization.text
    tender = client.post(
        "/api/v1/tenders",
        json={"title": "Synthetic Tax Certificate Tender"},
    )
    assert tender.status_code == 201, tender.text
    return organization.json()["id"], tender.json()["id"]


def test_compliance_suggests_then_requires_human_acceptance_and_reports(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    organization_id, tender_id = _create_org_and_tender(test_client)
    with db_session_factory() as session:
        requirement = Requirement(
            organization_id=UUID(organization_id),
            tender_id=UUID(tender_id),
            title="Valid tax certificate",
            description="The bidder must provide a valid tax certificate.",
            category="administrative",
            mandatory=True,
            review_status="NEEDS_REVIEW",
        )
        session.add(requirement)
        session.commit()
        requirement_id = requirement.id

    storage = ComplianceMemoryStorage()
    test_client.app.dependency_overrides[get_storage] = lambda: storage
    uploaded_bytes = _pdf("Valid tax certificate for the bidder. Issued 2026.")
    uploaded = test_client.post(
        "/api/v1/documents/upload",
        data={"scope": "company", "category": "tax_certificate"},
        files={
            "file": (
                "tax-certificate.pdf",
                uploaded_bytes,
                "application/pdf",
            )
        },
    )
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()["id"]
    assert storage.files

    checked = test_client.post(f"/api/v1/tenders/{tender_id}/compliance/check")
    assert checked.status_code == 201, checked.text
    assessment = checked.json()
    assert assessment["summary"]["total_requirements"] == 1
    item = assessment["items"][0]
    assert item["status"] == "NEEDS_REVIEW"
    assert len(item["matches"]) == 1
    match = item["matches"][0]
    assert match["document_id"] == document_id
    assert match["status"] == "suggested"
    assert "Valid tax certificate" in match["source_excerpt"]
    assert match["page_number"] == 1

    accepted = test_client.patch(
        f"/api/v1/compliance/{assessment['id']}/review",
        json={
            "requirement_id": str(requirement_id),
            "decision": "ACCEPT_MATCH",
            "match_id": match["id"],
        },
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "NEEDS_REVIEW"
    assert accepted.json()["matches"][0]["status"] == "accepted"
    assert accepted.json()["reviews"][0]["decision"] == "ACCEPT_MATCH"
    with db_session_factory() as session:
        requirement = session.get(Requirement, requirement_id)
        assert requirement is not None
        requirement.review_status = "VERIFIED"
        session.commit()
    accepted_again = test_client.patch(
        f"/api/v1/compliance/{assessment['id']}/review",
        json={
            "requirement_id": str(requirement_id),
            "decision": "ACCEPT_MATCH",
            "match_id": match["id"],
        },
    )
    assert accepted_again.status_code == 200, accepted_again.text
    assert accepted_again.json()["status"] == "SATISFIED"
    assert accepted_again.json()["reviews"][-1]["decision"] == "ACCEPT_MATCH"

    report = test_client.get(f"/api/v1/tenders/{tender_id}/compliance/report")
    assert report.status_code == 200
    assert report.headers["content-type"] == "application/pdf"
    report_pdf = pymupdf.open(stream=report.content, filetype="pdf")
    report_text = "\n".join(page.get_text() for page in report_pdf)
    report_pdf.close()
    assert "does not constitute legal certification" in report_text
    assert "SATISFIED" in report_text

    not_applicable = test_client.patch(
        f"/api/v1/compliance/{assessment['id']}/review",
        json={
            "requirement_id": str(requirement_id),
            "decision": "NOT_APPLICABLE",
            "reason": "The tender conditions exempt this company.",
        },
    )
    assert not_applicable.status_code == 200, not_applicable.text
    assert not_applicable.json()["status"] == "NOT_APPLICABLE"
    assert not_applicable.json()["reviews"][-1]["reason"] == (
        "The tender conditions exempt this company."
    )

    deleted_match = test_client.delete(
        f"/api/v1/requirements/{requirement_id}/evidence/{match['id']}"
    )
    assert deleted_match.status_code == 204
    remaining = test_client.get(
        f"/api/v1/requirements/{requirement_id}/evidence"
    )
    assert remaining.status_code == 200
    assert remaining.json()[0]["status"] == "rejected"

    with db_session_factory() as session:
        stored_assessment = session.get(ComplianceAssessment, UUID(assessment["id"]))
        assert stored_assessment is not None
        stored_item = session.scalar(
            select(ComplianceItem).where(
                ComplianceItem.assessment_id == stored_assessment.id,
                ComplianceItem.requirement_id == requirement_id,
            )
        )
        assert stored_item is not None and stored_item.status == "MISSING"
        document = session.get(CompanyDocument, UUID(document_id))
        assert document is not None
        assert document.organization_id == UUID(organization_id)
        assert session.scalar(
            select(ComplianceReview).where(
                ComplianceReview.assessment_id == stored_assessment.id,
                ComplianceReview.decision == "ACCEPT_MATCH",
            )
        ) is not None
        assert session.scalar(
            select(ComplianceReview).where(
                ComplianceReview.assessment_id == stored_assessment.id,
                ComplianceReview.decision == "REJECT_MATCH",
            )
        ) is not None
        assert session.scalar(
            select(ComplianceReview).where(
                ComplianceReview.assessment_id == stored_assessment.id,
                ComplianceReview.decision == "NOT_APPLICABLE",
                ComplianceReview.reason == "The tender conditions exempt this company.",
            )
        ) is not None
        assert session.scalar(
            select(ComplianceReport).where(
                ComplianceReport.assessment_id == stored_assessment.id
            )
        ) is not None


def test_compliance_evidence_and_reviews_are_tenant_scoped(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    organization_id, tender_id = _create_org_and_tender(test_client)
    with db_session_factory() as session:
        first_requirement = Requirement(
            organization_id=UUID(organization_id),
            tender_id=UUID(tender_id),
            title="Tax certificate",
            description="Provide a valid tax certificate.",
            category="administrative",
            mandatory=True,
            review_status="VERIFIED",
        )
        session.add(first_requirement)
        session.commit()
        first_requirement_id = first_requirement.id

    storage = ComplianceMemoryStorage()
    test_client.app.dependency_overrides[get_storage] = lambda: storage
    uploaded = test_client.post(
        "/api/v1/documents/upload",
        data={"scope": "company", "category": "tax_certificate"},
        files={"file": ("certificate.pdf", _pdf("Valid tax certificate."), "application/pdf")},
    )
    assert uploaded.status_code == 201
    first_document_id = uploaded.json()["id"]
    assessment_response = test_client.post(
        f"/api/v1/tenders/{tender_id}/compliance/check"
    )
    assert assessment_response.status_code == 201, assessment_response.text
    assessment_id = assessment_response.json()["id"]

    second_user_id = uuid4()
    second_organization_id = uuid4()
    second_tender_id = uuid4()
    second_requirement_id = uuid4()
    with db_session_factory() as session:
        session.add(UserProfile(id=second_user_id, email="other@example.test"))
        session.add(
            Organization(
                id=second_organization_id,
                name="Other organization",
                created_by_user_id=second_user_id,
            )
        )
        session.add(
            OrganizationMember(
                organization_id=second_organization_id,
                user_id=second_user_id,
                role="owner",
            )
        )
        session.add(
            Tender(
                id=second_tender_id,
                organization_id=second_organization_id,
                title="Other tender",
            )
        )
        session.add(
            Requirement(
                id=second_requirement_id,
                organization_id=second_organization_id,
                tender_id=second_tender_id,
                title="Other requirement",
                description="Other organization private requirement.",
                category="administrative",
            )
        )
        session.commit()
    test_client.app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=second_user_id,
        email="other@example.test",
    )

    assert test_client.get(f"/api/v1/tenders/{tender_id}/compliance").status_code == 404
    assert test_client.get(
        f"/api/v1/requirements/{first_requirement_id}/evidence"
    ).status_code == 404
    denied_review = test_client.patch(
        f"/api/v1/compliance/{assessment_id}/review",
        json={
            "requirement_id": str(first_requirement_id),
            "decision": "MARK_MISSING",
        },
    )
    assert denied_review.status_code == 404
    second_check = test_client.post(
        f"/api/v1/tenders/{second_tender_id}/compliance/check"
    )
    assert second_check.status_code == 201, second_check.text
    denied_association = test_client.post(
        f"/api/v1/requirements/{second_requirement_id}/evidence",
        json={"company_document_id": first_document_id},
    )
    assert denied_association.status_code == 404
    assert test_client.get(
        f"/api/v1/tenders/{tender_id}/compliance/report"
    ).status_code == 404


def test_expired_evidence_requires_a_recorded_human_confirmation(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    organization_id, tender_id = _create_org_and_tender(test_client)
    with db_session_factory() as session:
        requirement = Requirement(
            organization_id=UUID(organization_id),
            tender_id=UUID(tender_id),
            title="Current tax certificate",
            description="Submit a current tax certificate.",
            category="administrative",
            mandatory=True,
            review_status="VERIFIED",
        )
        session.add(requirement)
        session.commit()
        requirement_id = requirement.id

    storage = ComplianceMemoryStorage()
    test_client.app.dependency_overrides[get_storage] = lambda: storage
    upload = test_client.post(
        "/api/v1/documents/upload",
        data={
            "scope": "company",
            "category": "tax_certificate",
            "expiration_date": "2020-01-01",
        },
        files={
            "file": (
                "expired-tax-certificate.pdf",
                _pdf("Current tax certificate."),
                "application/pdf",
            )
        },
    )
    assert upload.status_code == 201, upload.text
    checked = test_client.post(f"/api/v1/tenders/{tender_id}/compliance/check")
    assert checked.status_code == 201, checked.text
    item = checked.json()["items"][0]
    assert item["status"] == "EXPIRED"
    match = item["matches"][0]
    assert match["evidence_status"] == "EXPIRED"

    confirmed = test_client.patch(
        f"/api/v1/compliance/{checked.json()['id']}/review",
        json={
            "requirement_id": str(requirement_id),
            "decision": "CONFIRM_EXPIRED",
            "match_id": match["id"],
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "EXPIRED"
    assert confirmed.json()["reviews"][0]["decision"] == "CONFIRM_EXPIRED"
