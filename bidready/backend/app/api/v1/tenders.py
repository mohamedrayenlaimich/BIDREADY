from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, get_current_user
from app.dependencies import get_db_session, get_storage
from app.schemas.tender import TenderCreate, TenderResponse, TenderStatus, TenderUpdate
from app.services.tender_service import (
    create_tender,
    delete_tender,
    get_tender_for_member,
    list_tenders,
    update_tender,
)
from app.storage.base import Storage

router = APIRouter(prefix="/tenders", tags=["tenders"])


@router.get("", response_model=list[TenderResponse])
def list_tenders_endpoint(
    q: str | None = Query(default=None, max_length=200),
    tender_status: TenderStatus | None = Query(default=None, alias="status"),
    deadline_after: datetime | None = None,
    deadline_before: datetime | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> list[TenderResponse]:
    tenders = list_tenders(
        session,
        identity,
        query=q,
        tender_status=tender_status,
        deadline_after=deadline_after,
        deadline_before=deadline_before,
        offset=offset,
        limit=limit,
    )
    return [TenderResponse.model_validate(tender) for tender in tenders]


@router.post("", response_model=TenderResponse, status_code=status.HTTP_201_CREATED)
def create_tender_endpoint(
    payload: TenderCreate,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> TenderResponse:
    return TenderResponse.model_validate(create_tender(session, identity, payload))


@router.get("/{tender_id}", response_model=TenderResponse)
def get_tender_endpoint(
    tender_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> TenderResponse:
    return TenderResponse.model_validate(get_tender_for_member(session, identity, tender_id))


@router.patch("/{tender_id}", response_model=TenderResponse)
def update_tender_endpoint(
    tender_id: UUID,
    payload: TenderUpdate,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> TenderResponse:
    tender = update_tender(
        session,
        identity,
        tender_id,
        payload.model_dump(exclude_unset=True),
    )
    return TenderResponse.model_validate(tender)


@router.delete("/{tender_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tender_endpoint(
    tender_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    storage: Storage = Depends(get_storage),
) -> Response:
    delete_tender(session, identity, tender_id, storage)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
