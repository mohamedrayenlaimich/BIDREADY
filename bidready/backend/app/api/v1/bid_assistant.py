from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, get_current_user
from app.dependencies import get_db_session, get_storage
from app.reports.proposal_exporter import ExportFormat, ExportKind
from app.schemas.bid_assistant import (
    BidResponseDecisionRequest,
    BidResponseOut,
    BidResponseUpdateRequest,
    GenerateResponsesRequest,
    TenderProposalOut,
)
from app.services.bid_assistant_service import (
    approve_bid_response,
    export_tender_proposal,
    generate_tender_proposal,
    generate_tender_responses,
    get_bid_response,
    get_tender_proposal,
    list_tender_responses,
    reject_bid_response,
    update_bid_response,
)
from app.storage.base import Storage

router = APIRouter(tags=["bid-assistant"])


@router.post(
    "/tenders/{tender_id}/responses/generate",
    response_model=list[BidResponseOut],
    status_code=status.HTTP_201_CREATED,
)
def generate_tender_responses_endpoint(
    tender_id: UUID,
    payload: GenerateResponsesRequest | None = None,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    storage: Storage = Depends(get_storage),
) -> list[BidResponseOut]:
    return generate_tender_responses(session, identity, tender_id, payload, storage)


@router.get(
    "/tenders/{tender_id}/responses",
    response_model=list[BidResponseOut],
)
def list_tender_responses_endpoint(
    tender_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> list[BidResponseOut]:
    return list_tender_responses(session, identity, tender_id)


@router.get(
    "/responses/{response_id}",
    response_model=BidResponseOut,
)
def get_bid_response_endpoint(
    response_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> BidResponseOut:
    return get_bid_response(session, identity, response_id)


@router.patch(
    "/responses/{response_id}",
    response_model=BidResponseOut,
)
def update_bid_response_endpoint(
    response_id: UUID,
    payload: BidResponseUpdateRequest,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> BidResponseOut:
    return update_bid_response(session, identity, response_id, payload)


@router.post(
    "/responses/{response_id}/approve",
    response_model=BidResponseOut,
)
def approve_bid_response_endpoint(
    response_id: UUID,
    payload: BidResponseDecisionRequest | None = None,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> BidResponseOut:
    return approve_bid_response(session, identity, response_id, payload)


@router.post(
    "/responses/{response_id}/reject",
    response_model=BidResponseOut,
)
def reject_bid_response_endpoint(
    response_id: UUID,
    payload: BidResponseDecisionRequest | None = None,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> BidResponseOut:
    return reject_bid_response(session, identity, response_id, payload)


@router.post(
    "/tenders/{tender_id}/proposal/generate",
    response_model=TenderProposalOut,
    status_code=status.HTTP_201_CREATED,
)
def generate_tender_proposal_endpoint(
    tender_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    storage: Storage = Depends(get_storage),
) -> TenderProposalOut:
    return generate_tender_proposal(session, identity, tender_id, storage)


@router.get(
    "/tenders/{tender_id}/proposal",
    response_model=TenderProposalOut,
)
def get_tender_proposal_endpoint(
    tender_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> TenderProposalOut:
    return get_tender_proposal(session, identity, tender_id)


@router.get("/tenders/{tender_id}/proposal/export")
def export_tender_proposal_endpoint(
    tender_id: UUID,
    format: ExportFormat = Query(default="pdf"),
    kind: ExportKind = Query(default="proposal"),
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> Response:
    return export_tender_proposal(
        session,
        identity,
        tender_id,
        export_format=format,
        export_kind=kind,
    )
