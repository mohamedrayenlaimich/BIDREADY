from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, get_current_user
from app.dependencies import get_db_session
from app.schemas.auth import UserProfileResponse
from app.services.auth_service import get_or_create_profile

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.get("/me", response_model=UserProfileResponse)
def get_me(
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> UserProfileResponse:
    profile = get_or_create_profile(session, identity)
    return UserProfileResponse.model_validate(profile)
