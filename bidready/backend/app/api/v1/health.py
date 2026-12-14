from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.core.logging import get_logger
from app.database.session import check_database_connection

router = APIRouter()
logger = get_logger(__name__)


class HealthResponse(BaseModel):
    status: Literal["healthy"]
    application: str


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    return HealthResponse(status="healthy", application=get_settings().app_name)


@router.get("/health/ready")
def readiness_check() -> dict[str, str]:
    try:
        check_database_connection()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except SQLAlchemyError as exc:
        logger.exception("Database readiness check failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The database is unavailable.",
        ) from exc
    return {"status": "ready", "application": get_settings().app_name}
