from io import BytesIO
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import fitz
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import AuthenticatedUser, get_current_user
from app.dependencies import get_storage
from app.intelligence.analysis_pipeline import claim_next_job, process_analysis_job
from app.models.analysis import ExtractionJob, RequirementEvidence, TenderAnalysis
from app.models.organization import OrganizationMember
from app.models.user import UserProfile


class AnalysisMemoryStorage:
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
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), text)
    pdf.save(output)
    pdf.close()
    return output.getvalue()


def _create_tender_with_pdf(
    test_client: TestClient,
) -> tuple[str, AnalysisMemoryStorage]:
    created = test_client.post(
        "/api/v1/organizations",
        json={
            "name": "Analysis Test Company",
            "legal_identifier": "ANALYSIS-1",
            "industry": "Engineering",
            "address": "Test address",
            "contact_email": "analysis@example.test",
            "phone_number": "000",
        },
    )
    assert created.status_code == 201
    tender_response = test_client.post(
        "/api/v1/tenders",
        json={"title": "Synthetic procurement notice"},
    )
    assert tender_response.status_code == 201
    tender_id = tender_response.json()["id"]
    storage = AnalysisMemoryStorage()
    test_client.app.dependency_overrides[get_storage] = lambda: storage
    uploaded = test_client.post(
        "/api/v1/documents/upload",
        data={"scope": "tender", "tender_id": tender_id},
        files={
            "file": (
                "notice.pdf",
                _pdf("The bidder must submit a valid tax certificate."),
                "application/pdf",
            )
        },
    )
    assert uploaded.status_code == 201, uploaded.text
    return tender_id, storage


def test_analysis_job_lifecycle_duplicate_protection_and_requirement_review(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    tender_id, storage = _create_tender_with_pdf(test_client)
    started = test_client.post(f"/api/v1/tenders/{tender_id}/analyze")
    assert started.status_code == 202, started.text
    job = started.json()
    duplicate = test_client.post(f"/api/v1/tenders/{tender_id}/analyze")
    assert duplicate.status_code == 200
    assert duplicate.json()["id"] == job["id"]

    claimed_job_id = claim_next_job(db_session_factory)
    assert claimed_job_id == UUID(job["id"])
    process_analysis_job(
        claimed_job_id,
        storage,
        session_factory=db_session_factory,
    )
    status_response = test_client.get(f"/api/v1/analysis/jobs/{job['id']}")
    assert status_response.status_code == 200
    assert status_response.json()["status"] == "COMPLETED"

    analysis = test_client.get(f"/api/v1/tenders/{tender_id}/analysis")
    assert analysis.status_code == 200
    assert analysis.json()["status"] == "COMPLETED"
    assert analysis.json()["provider"] == "rules"
    assert analysis.json()["requirement_count"] == 1
    listed = test_client.get(f"/api/v1/tenders/{tender_id}/requirements")
    assert listed.status_code == 200
    requirement = listed.json()[0]
    assert requirement["category"] == "ADMINISTRATIVE"
    assert requirement["review_status"] == "NEEDS_REVIEW"
    assert requirement["actor"] == "bidder"
    assert requirement["clause_type"] == "obligation"
    assert requirement["lifecycle_stage"] == "submission"
    assert requirement["evidence_quality"] == "exact"
    assert requirement["extraction_confidence"] is not None
    assert requirement["classification_confidence"] is not None
    assert isinstance(requirement["warnings"], list)
    assert requirement["evidence"][0]["page_number"] == 1
    assert requirement["evidence"][0]["evidence_excerpt"] == (
        "The bidder must submit a valid tax certificate."
    )

    validated = test_client.post(
        f"/api/v1/requirements/{requirement['id']}/validate"
    )
    assert validated.status_code == 200
    assert validated.json()["review_status"] == "VERIFIED"
    edited = test_client.patch(
        f"/api/v1/requirements/{requirement['id']}",
        json={"title": "Review the tax certificate"},
    )
    assert edited.status_code == 200
    assert edited.json()["review_status"] == "NEEDS_REVIEW"
    rejected = test_client.post(
        f"/api/v1/requirements/{requirement['id']}/reject"
    )
    assert rejected.status_code == 200
    assert rejected.json()["review_status"] == "REJECTED"

    report = test_client.get(f"/api/v1/tenders/{tender_id}/analysis/report")
    assert report.status_code == 200
    assert "not legal advice" in " ".join(report.json()["limitations"])

    with db_session_factory() as session:
        stored_job = session.get(ExtractionJob, UUID(job["id"]))
        assert stored_job is not None
        assert stored_job.attempts == 1
        assert stored_job.status == "COMPLETED"
        stored_analysis = session.get(TenderAnalysis, UUID(job["analysis_id"]))
        assert stored_analysis is not None
        evidence = session.scalar(select(RequirementEvidence))
        assert evidence is not None


def test_analysis_requires_documents_and_rejects_cross_tenant_job_access(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    created = test_client.post(
        "/api/v1/organizations",
        json={
            "name": "No Documents Test Company",
            "legal_identifier": "ANALYSIS-2",
            "industry": "Engineering",
            "address": "Test address",
            "contact_email": "analysis2@example.test",
            "phone_number": "000",
        },
    )
    assert created.status_code == 201
    tender = test_client.post(
        "/api/v1/tenders",
        json={"title": "Tender without attachments"},
    )
    response = test_client.post(f"/api/v1/tenders/{tender.json()['id']}/analyze")
    assert response.status_code == 422

    storage = AnalysisMemoryStorage()
    test_client.app.dependency_overrides[get_storage] = lambda: storage
    upload = test_client.post(
        "/api/v1/documents/upload",
        data={"scope": "tender", "tender_id": tender.json()["id"]},
        files={
            "file": (
                "notice.pdf",
                _pdf("The bidder must submit a valid tax certificate."),
                "application/pdf",
            )
        },
    )
    assert upload.status_code == 201
    pending = test_client.post(f"/api/v1/tenders/{tender.json()['id']}/analyze")
    assert pending.status_code == 202

    outsider_id = uuid4()
    test_client.app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=outsider_id,
        email="outsider@example.test",
    )
    hidden_job = test_client.get(
        f"/api/v1/analysis/jobs/{pending.json()['id']}"
    )
    assert hidden_job.status_code == 404

    viewer_id = uuid4()
    with db_session_factory() as session:
        organization_id = session.scalar(select(OrganizationMember.organization_id))
        session.add(UserProfile(id=viewer_id, email="analysis-viewer@example.test"))
        session.add(
            OrganizationMember(
                organization_id=organization_id,
                user_id=viewer_id,
                role="viewer",
            )
        )
        session.commit()
    test_client.app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=viewer_id,
        email="analysis-viewer@example.test",
    )
    denied = test_client.post(f"/api/v1/tenders/{tender.json()['id']}/analyze")
    assert denied.status_code == 403


def test_interrupted_analysis_is_retried_once_then_failed(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    tender_id, _ = _create_tender_with_pdf(test_client)
    started = test_client.post(f"/api/v1/tenders/{tender_id}/analyze")
    assert started.status_code == 202
    job_id = UUID(started.json()["id"])

    assert claim_next_job(db_session_factory) == job_id
    with db_session_factory() as session:
        job = session.get(ExtractionJob, job_id)
        assert job is not None
        job.started_at = datetime.now(timezone.utc) - timedelta(hours=2)
        session.commit()

    assert claim_next_job(db_session_factory) == job_id
    with db_session_factory() as session:
        job = session.get(ExtractionJob, job_id)
        assert job is not None
        assert job.attempts == 2
        assert job.status == "PROCESSING"
        job.started_at = datetime.now(timezone.utc) - timedelta(hours=2)
        session.commit()

    assert claim_next_job(db_session_factory) is None
    with db_session_factory() as session:
        job = session.get(ExtractionJob, job_id)
        analysis = session.get(TenderAnalysis, UUID(started.json()["analysis_id"]))
        assert job is not None and job.status == "FAILED"
        assert job.error_code == "WORKER_INTERRUPTED"
        assert analysis is not None and analysis.status == "FAILED"
