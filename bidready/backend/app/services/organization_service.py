import json
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.security import AuthenticatedUser
from app.models.audit import AuditLog
from app.models.organization import Organization, OrganizationMember
from app.models.user import UserProfile
from app.schemas.organization import AssignableMemberRole, OrganizationCreate
from app.services.auth_service import get_or_create_profile

ADMIN_ROLES = {"owner", "admin"}


def create_organization(
    session: Session,
    identity: AuthenticatedUser,
    payload: OrganizationCreate,
) -> Organization:
    profile = get_or_create_profile(session, identity)
    organization = Organization(
        **payload.model_dump(),
        created_by_user_id=profile.id,
    )
    organization.members.append(
        OrganizationMember(user_id=profile.id, role="owner")
    )
    session.add(organization)
    try:
        session.flush()
        session.add(
            AuditLog(
                organization_id=organization.id,
                actor_user_id=profile.id,
                action="organization.created",
                resource_type="organization",
                resource_id=str(organization.id),
            )
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The organization could not be created because it conflicts with existing data.",
        ) from exc
    session.refresh(organization)
    return organization


def get_current_organization(
    session: Session,
    user_id: UUID,
) -> tuple[Organization, OrganizationMember]:
    result = session.execute(
        select(Organization, OrganizationMember)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(OrganizationMember.user_id == user_id)
        .options(selectinload(Organization.members).selectinload(OrganizationMember.user))
        .order_by(Organization.created_at.asc(), Organization.id.asc())
        .limit(1)
    ).first()
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No organization is associated with this account.",
        )
    return result


def update_organization(
    session: Session,
    identity: AuthenticatedUser,
    updates: dict[str, str | None],
) -> tuple[Organization, OrganizationMember]:
    organization, membership = get_current_organization(session, identity.id)
    require_admin(membership)
    for field, value in updates.items():
        setattr(organization, field, value)
    session.add(
        AuditLog(
            organization_id=organization.id,
            actor_user_id=identity.id,
            action="organization.updated",
            resource_type="organization",
            resource_id=str(organization.id),
            details=json.dumps({"updated_fields": sorted(updates)}),
        )
    )
    session.commit()
    session.refresh(organization)
    return organization, membership


def get_organization_for_member(
    session: Session,
    identity: AuthenticatedUser,
    organization_id: UUID,
) -> tuple[Organization, OrganizationMember]:
    result = session.execute(
        select(Organization, OrganizationMember)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(
            Organization.id == organization_id,
            OrganizationMember.user_id == identity.id,
        )
        .options(selectinload(Organization.members).selectinload(OrganizationMember.user))
    ).first()
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found.",
        )
    return result


def add_organization_member(
    session: Session,
    identity: AuthenticatedUser,
    target_user_id: UUID,
    role: AssignableMemberRole,
) -> OrganizationMember:
    organization, membership = get_current_organization(session, identity.id)
    require_admin(membership)
    if membership.role == "admin" and role == "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only an organization owner can assign the admin role.",
        )

    target = session.get(UserProfile, target_user_id)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The target user has not signed in to BidReady.",
        )

    new_member = OrganizationMember(
        organization_id=organization.id,
        user_id=target.id,
        role=role,
    )
    session.add(new_member)
    session.add(
        AuditLog(
            organization_id=organization.id,
            actor_user_id=identity.id,
            action="organization.member_added",
            resource_type="organization_member",
            resource_id=str(target.id),
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This user is already a member of the organization.",
        ) from exc
    session.refresh(new_member)
    return new_member


def require_admin(membership: OrganizationMember) -> None:
    if membership.role not in ADMIN_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization owner or admin permissions are required.",
        )
