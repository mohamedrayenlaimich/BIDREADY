from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import AuthenticatedUser, get_current_user
from app.models.audit import AuditLog
from app.models.organization import Organization, OrganizationMember
from app.models.tender import Tender
from app.models.user import UserProfile


def create_organization(test_client: TestClient) -> str:
    response = test_client.post(
        "/api/v1/organizations",
        json={
            "name": "Tender Test Company",
            "legal_identifier": "TT-1",
            "industry": "Construction",
            "address": "Test address",
            "contact_email": "tender@example.test",
            "phone_number": "000",
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_tender_crud_search_filter_and_audit(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    create_organization(test_client)
    created = test_client.post(
        "/api/v1/tenders",
        json={
            "title": "Road construction",
            "reference_number": "ROAD-42",
            "issuing_authority": "Public Works",
            "description": "Bridge resurfacing",
            "published_on": "2026-01-03",
            "submission_deadline": "2026-12-20T12:00:00Z",
            "estimated_budget": "12500.50",
            "currency": "TND",
            "source_url": "https://example.test/tender/42",
            "status": "under_review",
        },
    )

    assert created.status_code == 201, created.text
    tender_id = created.json()["id"]
    assert created.json()["estimated_budget"] == "12500.50"
    assert created.json()["status"] == "under_review"

    assert test_client.get("/api/v1/tenders?q=ROAD-42").json()[0]["id"] == tender_id
    assert test_client.get("/api/v1/tenders?status=draft").json() == []
    assert test_client.get(f"/api/v1/tenders/{tender_id}").status_code == 200

    updated = test_client.patch(
        f"/api/v1/tenders/{tender_id}",
        json={"status": "ready", "title": "  Updated road project  "},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "ready"
    assert updated.json()["title"] == "Updated road project"

    with db_session_factory() as session:
        tender = session.get(Tender, UUID(tender_id))
        assert tender is not None
        assert tender.currency == "TND"
        assert session.scalar(
            select(AuditLog).where(
                AuditLog.organization_id == tender.organization_id,
                AuditLog.action == "tender.updated",
            )
        ) is not None

    deleted = test_client.delete(f"/api/v1/tenders/{tender_id}")
    assert deleted.status_code == 204
    assert test_client.get(f"/api/v1/tenders/{tender_id}").status_code == 404


def test_tender_access_is_organization_scoped_and_writes_require_admin(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    organization_id = create_organization(test_client)
    created = test_client.post(
        "/api/v1/tenders",
        json={"title": "Private tender"},
    )
    assert created.status_code == 201
    tender_id = created.json()["id"]
    member_id = uuid4()
    with db_session_factory() as session:
        session.add(UserProfile(id=member_id, email="viewer@example.test"))
        session.add(
            OrganizationMember(
                organization_id=UUID(organization_id),
                user_id=member_id,
                role="viewer",
            )
        )
        session.commit()

    test_client.app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=member_id,
        email="viewer@example.test",
    )
    assert test_client.get("/api/v1/tenders").status_code == 200
    assert test_client.get(f"/api/v1/tenders/{tender_id}").status_code == 200
    denied_create = test_client.post("/api/v1/tenders", json={"title": "Denied"})
    denied_update = test_client.patch(
        f"/api/v1/tenders/{tender_id}",
        json={"title": "Unauthorized"},
    )
    denied_delete = test_client.delete(f"/api/v1/tenders/{tender_id}")
    assert denied_create.status_code == 403
    assert denied_update.status_code == 403
    assert denied_delete.status_code == 403

    intruder_id = uuid4()
    test_client.app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=intruder_id,
        email="intruder@example.test",
    )
    assert test_client.get(f"/api/v1/tenders/{tender_id}").status_code == 404
    with db_session_factory() as session:
        assert session.get(Tender, UUID(tender_id)).title == "Private tender"
        assert session.scalar(
            select(Organization).where(Organization.id == UUID(organization_id))
        ) is not None


def test_tender_payload_cannot_choose_organization_or_invalid_status(
    test_client: TestClient,
) -> None:
    create_organization(test_client)
    invalid_org = test_client.post(
        "/api/v1/tenders",
        json={"title": "Attempt", "organization_id": str(uuid4())},
    )
    invalid_status = test_client.post(
        "/api/v1/tenders",
        json={"title": "Attempt", "status": "made_up"},
    )
    assert invalid_org.status_code == 422
    assert invalid_status.status_code == 422
