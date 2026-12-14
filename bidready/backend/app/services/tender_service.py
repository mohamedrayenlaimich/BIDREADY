import json
from datetime import datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.audit import AuditLog
from app.models.organization import OrganizationMember
from app.models.tender import Tender
from app.schemas.tender import TenderCreate, TenderStatus
from app.services.organization_service import get_current_organization, require_admin
from app.storage.base import Storage


def list_tenders(
    session: Session,
    identity: AuthenticatedUser,
    *,
    query: str | None,
    tender_status: TenderStatus | None,
    deadline_after: datetime | None,
    deadline_before: datetime | None,
    offset: int,
    limit: int,
) -> list[Tender]:
    organization, _ = get_current_organization(session, identity.id)
    statement = select(Tender).where(Tender.organization_id == organization.id)
    if query:
        search = f"%{query.strip()}%"
        statement = statement.where(
            or_(
                Tender.title.ilike(search),
                Tender.reference_number.ilike(search),
                Tender.issuing_authority.ilike(search),
                Tender.description.ilike(search),
            )
        )
    if tender_status:
        statement = statement.where(Tender.status == tender_status)
    if deadline_after:
        statement = statement.where(Tender.submission_deadline >= deadline_after)
    if deadline_before:
        statement = statement.where(Tender.submission_deadline <= deadline_before)
    return list(
        session.scalars(
            statement.order_by(Tender.updated_at.desc(), Tender.id.asc())
            .offset(offset)
            .limit(limit)
        )
    )


def get_tender_for_member(
    session: Session,
    identity: AuthenticatedUser,
    tender_id: UUID,
) -> Tender:
    organization, _ = get_current_organization(session, identity.id)
    tender = session.scalar(
        select(Tender).where(
            Tender.id == tender_id,
            Tender.organization_id == organization.id,
        )
    )
    if tender is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")
    return tender


def create_tender(
    session: Session,
    identity: AuthenticatedUser,
    payload: TenderCreate,
) -> Tender:
    organization, membership = get_current_organization(session, identity.id)
    require_admin(membership)
    tender = Tender(organization_id=organization.id, **payload.model_dump())
    session.add(tender)
    session.flush()
    session.add(
        AuditLog(
            organization_id=organization.id,
            actor_user_id=identity.id,
            action="tender.created",
            resource_type="tender",
            resource_id=str(tender.id),
        )
    )
    session.commit()
    session.refresh(tender)
    return tender


def update_tender(
    session: Session,
    identity: AuthenticatedUser,
    tender_id: UUID,
    updates: dict[str, object],
) -> Tender:
    tender = get_tender_for_member(session, identity, tender_id)
    membership = session.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == tender.organization_id,
            OrganizationMember.user_id == identity.id,
        )
    )
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")
    require_admin(membership)
    for field, value in updates.items():
        setattr(tender, field, value)
    session.add(
        AuditLog(
            organization_id=tender.organization_id,
            actor_user_id=identity.id,
            action="tender.updated",
            resource_type="tender",
            resource_id=str(tender.id),
            details=json.dumps({"updated_fields": sorted(updates)}),
        )
    )
    session.commit()
    session.refresh(tender)
    return tender


def delete_tender(
    session: Session,
    identity: AuthenticatedUser,
    tender_id: UUID,
    storage: Storage,
) -> None:
    tender = get_tender_for_member(session, identity, tender_id)
    membership = session.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == tender.organization_id,
            OrganizationMember.user_id == identity.id,
        )
    )
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")
    require_admin(membership)

    for document in tender.documents:
        storage.delete(document.storage_key)

    session.add(
        AuditLog(
            organization_id=tender.organization_id,
            actor_user_id=identity.id,
            action="tender.deleted",
            resource_type="tender",
            resource_id=str(tender.id),
        )
    )
    session.delete(tender)
    session.commit()
