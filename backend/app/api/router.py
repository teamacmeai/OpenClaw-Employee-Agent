from fastapi import APIRouter

from app.api.routes import (
    admin_management,
    device,
    enrollment,
    health,
    ingest,
    me_management,
    reports,
    web_login,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(device.router)
api_router.include_router(ingest.router)
api_router.include_router(reports.reports_router)
api_router.include_router(enrollment.router)
api_router.include_router(admin_management.router)
api_router.include_router(me_management.router)
api_router.include_router(web_login.router)
