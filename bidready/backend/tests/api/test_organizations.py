from uuid import UUID, uuid4
from typing import TypedDict

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import AuthenticatedUser, get_current_user
from app.models.audit import AuditLog
from app.models.organization import Organization, OrganizationMember
from app.models.user import UserProfile


class CreatedOrganization(TypedDict):
    id: str
    name: str
    legal_identifier: str
    industry: str
    contact_email: str


def create_organization(test_client: TestClient, name: str) -> CreatedOrganization:
    response = test_client.post(
        "/api/v1/organizations",
        json={
            "name": name,
            "legal_identifier": "1234567/A",
            "industry": "Engineering",
            "address": "Tunis, Tunisia",
            "contact_email": "contact@example.test",
            "phone_number": "+216 71 000 000",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_create_organization_persists_owner_membership(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    created = create_organization(test_client, "  Northstar  ")
    assert created["name"] == "Northstar"
    assert created["legal_identifier"] == "1234567/A"
    assert created["contact_email"] == "contact@example.test"

    with db_session_factory() as session:
        organization = session.get(Organization, UUID(created["id"]))
        assert organization is not None
        assert organization.creator.email == "owner@example.test"
        assert len(organization.members) == 1
        assert organization.members[0].role == "owner"
        assert organization.members[0].user_id == organization.created_by_user_id
        creation_audit = session.scalar(
            select(AuditLog).where(
                AuditLog.organization_id == organization.id,
                AuditLog.action == "organization.created",
            )
        )
        assert creation_audit is not None


def test_current_organization_and_members_are_available(
    test_client: TestClient,
) -> None:
    created = create_organization(test_client, "Northstar")

    details = test_client.get("/api/v1/organizations/current")
    members = test_client.get("/api/v1/organizations/current/members")
    by_id = test_client.get(f"/api/v1/organizations/{created['id']}")

    assert details.status_code == 200
    assert details.json()["industry"] == "Engineering"
    assert details.json()["role"] == "owner"
    assert members.status_code == 200
    assert [member["role"] for member in members.json()] == ["owner"]
    assert by_id.status_code == 200
    assert by_id.json()["id"] == created["id"]


def test_organization_update_records_only_updated_field_names(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    created = create_organization(test_client, "Northstar")

    response = test_client.patch(
        "/api/v1/organizations/current",
        json={"industry": "Construction"},
    )

    assert response.status_code == 200
    assert response.json()["industry"] == "Construction"
    with db_session_factory() as session:
        audit = session.scalar(
            select(AuditLog).where(
                AuditLog.organization_id == UUID(created["id"]),
                AuditLog.action == "organization.updated",
            )
        )
        assert audit is not None
        assert audit.details == '{"updated_fields": ["industry"]}'


def test_organization_membership_is_tenant_isolated(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    created = create_organization(test_client, "Private organization")
    intruder_id = uuid4()
    test_client.app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=intruder_id,
        email="intruder@example.test",
    )

    response = test_client.get("/api/v1/organizations/current")
    by_id = test_client.get(f"/api/v1/organizations/{created['id']}")

    assert response.status_code == 404
    assert by_id.status_code == 404
    assert "Private organization" not in response.text
    with db_session_factory() as session:
        assert session.get(Organization, UUID(created["id"])) is not None


def test_member_cannot_update_organization(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    created = create_organization(test_client, "Read only organization")
    member_id = uuid4()
    with db_session_factory() as session:
        profile = UserProfile(id=member_id, email="member@example.test")
        session.add(profile)
        session.flush()
        session.add(
            OrganizationMember(
                organization_id=UUID(created["id"]),
                user_id=member_id,
                role="member",
            )
        )
        session.commit()

    test_client.app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=member_id,
        email="member@example.test",
    )
    response = test_client.patch(
        "/api/v1/organizations/current",
        json={"name": "Unauthorized change"},
    )

    assert response.status_code == 403
    with db_session_factory() as session:
        assert session.get(Organization, UUID(created["id"])).name == "Read only organization"


def test_owner_can_add_existing_user_with_limited_role(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    created = create_organization(test_client, "Member organization")
    member_id = uuid4()
    with db_session_factory() as session:
        session.add(UserProfile(id=member_id, email="new-member@example.test"))
        session.commit()

    response = test_client.post(
        "/api/v1/organizations/current/members",
        json={"user_id": str(member_id), "role": "admin"},
    )

    assert response.status_code == 201, response.text
    assert response.json()["role"] == "admin"
    assert response.json()["user_id"] == str(member_id)
    with db_session_factory() as session:
        organization = session.get(Organization, UUID(created["id"]))
        assert {member.role for member in organization.members} == {"owner", "admin"}
        membership_audit = session.scalar(
            select(AuditLog).where(
                AuditLog.organization_id == organization.id,
                AuditLog.action == "organization.member_added",
            )
        )
        assert membership_audit is not None


def test_admin_cannot_grant_admin_role(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    created = create_organization(test_client, "Admin organization")
    admin_id = uuid4()
    target_id = uuid4()
    with db_session_factory() as session:
        session.add_all(
            [
                UserProfile(id=admin_id, email="admin@example.test"),
                UserProfile(id=target_id, email="target@example.test"),
                OrganizationMember(
                    organization_id=UUID(created["id"]),
                    user_id=admin_id,
                    role="admin",
                ),
            ]
        )
        session.commit()
    test_client.app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=admin_id,
        email="admin@example.test",
    )

    response = test_client.post(
        "/api/v1/organizations/current/members",
        json={"user_id": str(target_id), "role": "admin"},
    )

    assert response.status_code == 403
