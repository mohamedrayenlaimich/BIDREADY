from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, get_current_user
from app.dependencies import get_db_session, get_storage
from app.schemas.compliance import (
    ComplianceAssessmentResponse,
    ComplianceEvidenceMatchResponse,
    ComplianceReviewUpdate,
    EvidenceMatchCreate,
    RequirementComplianceResponse,
)
from app.services.compliance_service import (
    associate_requirement_evidence,
    check_tender_compliance,
    generate_compliance_report,
    get_compliance_assessment,
    get_requirement_evidence,
    remove_requirement_evidence,
    review_compliance,
)
from app.storage.base import Storage

router = APIRouter(tags=["compliance"])


@router.post(
    "/tenders/{tender_id}/compliance/check",
    response_model=ComplianceAssessmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def check_tender_compliance_endpoint(
    tender_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    storage: Storage = Depends(get_storage),
) -> ComplianceAssessmentResponse:
    return check_tender_compliance(session, identity, tender_id, storage)


@router.get(
    "/tenders/{tender_id}/compliance",
    response_model=ComplianceAssessmentResponse,
)
def get_tender_compliance_endpoint(
    tender_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> ComplianceAssessmentResponse:
    return get_compliance_assessment(session, identity, tender_id)


@router.get("/tenders/{tender_id}/compliance/report")
def compliance_report_endpoint(
    tender_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> Response:
    return generate_compliance_report(session, identity, tender_id)


@router.get(
    "/requirements/{requirement_id}/evidence",
    response_model=list[ComplianceEvidenceMatchResponse],
)
def requirement_evidence_endpoint(
    requirement_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> list[ComplianceEvidenceMatchResponse]:
    return get_requirement_evidence(session, identity, requirement_id)


@router.post(
    "/requirements/{requirement_id}/evidence",
    response_model=list[ComplianceEvidenceMatchResponse],
    status_code=status.HTTP_201_CREATED,
)
def associate_requirement_evidence_endpoint(
    requirement_id: UUID,
    payload: EvidenceMatchCreate,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    storage: Storage = Depends(get_storage),
) -> list[ComplianceEvidenceMatchResponse]:
    return associate_requirement_evidence(
        session, identity, requirement_id, payload, storage
    )


@router.delete(
    "/requirements/{requirement_id}/evidence/{match_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_requirement_evidence_endpoint(
    requirement_id: UUID,
    match_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> Response:
    remove_requirement_evidence(session, identity, requirement_id, match_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch(
    "/compliance/{assessment_id}/review",
    response_model=RequirementComplianceResponse,
)
def review_compliance_endpoint(
    assessment_id: UUID,
    payload: ComplianceReviewUpdate,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> RequirementComplianceResponse:
    return review_compliance(session, identity, assessment_id, payload)
