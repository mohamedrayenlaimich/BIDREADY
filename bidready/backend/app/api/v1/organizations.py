from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from uuid import UUID

from app.core.security import AuthenticatedUser, get_current_user
from app.dependencies import get_db_session
from app.models.organization import OrganizationMember
from app.schemas.organization import (
    CurrentOrganizationResponse,
    OrganizationCreate,
    OrganizationMemberCreate,
    OrganizationMemberResponse,
    OrganizationResponse,
    OrganizationUpdate,
)
from app.services.organization_service import (
    add_organization_member,
    create_organization,
    get_current_organization,
    get_organization_for_member,
    update_organization,
)

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.post(
    "",
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_organization_endpoint(
    payload: OrganizationCreate,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> OrganizationResponse:
    organization = create_organization(session, identity, payload)
    return OrganizationResponse.model_validate(organization)


@router.get("/current", response_model=CurrentOrganizationResponse)
def get_current_organization_endpoint(
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> CurrentOrganizationResponse:
    organization, membership = get_current_organization(session, identity.id)
    return CurrentOrganizationResponse(
        **OrganizationResponse.model_validate(organization).model_dump(),
        role=membership.role,
        members=[
            OrganizationMemberResponse(
                user_id=member.user_id,
                email=member.user.email,
                full_name=member.user.full_name,
                role=member.role,
            )
            for member in organization.members
        ],
    )


@router.patch("/current", response_model=OrganizationResponse)
def update_current_organization_endpoint(
    payload: OrganizationUpdate,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> OrganizationResponse:
    organization, _ = update_organization(
        session,
        identity,
        payload.model_dump(exclude_unset=True),
    )
    return OrganizationResponse.model_validate(organization)


@router.get(
    "/current/members",
    response_model=list[OrganizationMemberResponse],
)
def list_current_organization_members_endpoint(
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> list[OrganizationMemberResponse]:
    organization, _ = get_current_organization(session, identity.id)
    return [
        OrganizationMemberResponse(
            user_id=member.user_id,
            email=member.user.email,
            full_name=member.user.full_name,
            role=member.role,
        )
        for member in organization.members
    ]


@router.get("/{organization_id}", response_model=CurrentOrganizationResponse)
def get_organization_details_endpoint(
    organization_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> CurrentOrganizationResponse:
    organization, membership = get_organization_for_member(
        session,
        identity,
        organization_id,
    )
    return CurrentOrganizationResponse(
        **OrganizationResponse.model_validate(organization).model_dump(),
        role=membership.role,
        members=[
            OrganizationMemberResponse(
                user_id=member.user_id,
                email=member.user.email,
                full_name=member.user.full_name,
                role=member.role,
            )
            for member in organization.members
        ],
    )


@router.post(
    "/current/members",
    response_model=OrganizationMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_current_organization_member_endpoint(
    payload: OrganizationMemberCreate,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> OrganizationMemberResponse:
    membership: OrganizationMember = add_organization_member(
        session,
        identity,
        payload.user_id,
        payload.role,
    )
    return OrganizationMemberResponse(
        user_id=membership.user_id,
        email=membership.user.email,
        full_name=membership.user.full_name,
        role=membership.role,
    )
