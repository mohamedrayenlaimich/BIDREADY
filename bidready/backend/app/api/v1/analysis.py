from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, get_current_user
from app.dependencies import get_db_session
from app.schemas.analysis import (
    AnalysisJobResponse,
    TenderAnalysisReport,
    TenderAnalysisResponse,
    TenderRequirementResponse,
    TenderRequirementUpdate,
)
from app.services.analysis_service import (
    get_analysis_report,
    get_job,
    get_latest_analysis,
    list_requirements,
    review_requirement,
    start_analysis,
    update_requirement,
)

router = APIRouter(tags=["tender analysis"])


@router.post(
    "/tenders/{tender_id}/analyze",
    response_model=AnalysisJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_analysis_endpoint(
    tender_id: UUID,
    response: Response,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> AnalysisJobResponse:
    job, created = start_analysis(session, identity, tender_id)
    if not created:
        response.status_code = status.HTTP_200_OK
    return AnalysisJobResponse.model_validate(job)


@router.get(
    "/tenders/{tender_id}/analysis",
    response_model=TenderAnalysisResponse,
)
def latest_analysis_endpoint(
    tender_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> TenderAnalysisResponse:
    return get_latest_analysis(session, identity, tender_id)


@router.get(
    "/tenders/{tender_id}/requirements",
    response_model=list[TenderRequirementResponse],
)
def list_requirements_endpoint(
    tender_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> list[TenderRequirementResponse]:
    return list_requirements(session, identity, tender_id)


@router.get(
    "/analysis/jobs/{job_id}",
    response_model=AnalysisJobResponse,
)
def get_job_endpoint(
    job_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> AnalysisJobResponse:
    return get_job(session, identity, job_id)


@router.patch(
    "/requirements/{requirement_id}",
    response_model=TenderRequirementResponse,
)
def update_requirement_endpoint(
    requirement_id: UUID,
    payload: TenderRequirementUpdate,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> TenderRequirementResponse:
    return update_requirement(session, identity, requirement_id, payload)


@router.post(
    "/requirements/{requirement_id}/validate",
    response_model=TenderRequirementResponse,
)
def validate_requirement_endpoint(
    requirement_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> TenderRequirementResponse:
    return review_requirement(session, identity, requirement_id, "VERIFIED")


@router.post(
    "/requirements/{requirement_id}/reject",
    response_model=TenderRequirementResponse,
)
def reject_requirement_endpoint(
    requirement_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> TenderRequirementResponse:
    return review_requirement(session, identity, requirement_id, "REJECTED")


@router.post(
    "/requirements/{requirement_id}/needs-review",
    response_model=TenderRequirementResponse,
)
def mark_requirement_for_review_endpoint(
    requirement_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> TenderRequirementResponse:
    return review_requirement(session, identity, requirement_id, "NEEDS_REVIEW")


@router.get(
    "/tenders/{tender_id}/analysis/report",
    response_model=TenderAnalysisReport,
)
def analysis_report_endpoint(
    tender_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> TenderAnalysisReport:
    return get_analysis_report(session, identity, tender_id)
