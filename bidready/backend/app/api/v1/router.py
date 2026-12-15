from fastapi import APIRouter

from app.api.v1.analysis import router as analysis_router
from app.api.v1.auth import router as auth_router
from app.api.v1.bid_assistant import router as bid_assistant_router
from app.api.v1.compliance import router as compliance_router
from app.api.v1.documents import router as documents_router
from app.api.v1.health import router as health_router
from app.api.v1.organizations import router as organizations_router
from app.api.v1.tenders import router as tenders_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router, tags=["health"])
api_v1_router.include_router(auth_router)
api_v1_router.include_router(organizations_router)
api_v1_router.include_router(tenders_router)
api_v1_router.include_router(documents_router)
api_v1_router.include_router(analysis_router)
api_v1_router.include_router(compliance_router)
api_v1_router.include_router(bid_assistant_router)
