from fastapi import APIRouter, Depends, Request

from app.api.deps import require_user
from app.config import get_settings
from app.core.errors import AppException
from app.core.rate_limit import TokenBucketRateLimiter
from app.db.pool import connection
from app.schemas.web_login import (
    MeResponse,
    WebLoginCodeResponse,
    WebLoginRequest,
    WebLoginResponse,
)
from app.services.auth_service import UserIdentity
from app.services.web_login_service import create_web_login_code, redeem_web_login_code

router = APIRouter(prefix="/v1", tags=["web-login"])
_web_login_rate_limiter = TokenBucketRateLimiter(
    rate_per_minute=get_settings().enroll_rate_limit_per_minute
)


@router.get("/me", response_model=MeResponse)
def get_me(identity: UserIdentity = Depends(require_user)) -> MeResponse:
    return MeResponse(
        employee_id=identity.employee_id,
        display_name=identity.display_name,
        access_role=identity.access_role,
    )


@router.post("/me/web-login-code", response_model=WebLoginCodeResponse)
def issue_web_login_code(
    identity: UserIdentity = Depends(require_user),
) -> WebLoginCodeResponse:
    with connection() as conn:
        result = create_web_login_code(conn=conn, employee_id=identity.employee_id)
    return WebLoginCodeResponse(**result)


@router.post("/web/login", response_model=WebLoginResponse)
def web_login(
    payload: WebLoginRequest,
    request: Request,
) -> WebLoginResponse:
    client_ip = request.client.host if request.client else "unknown"
    allowed, _ = _web_login_rate_limiter.check(f"web_login:{client_ip}")
    if not allowed:
        raise AppException(
            status_code=429,
            code="rate_limit_exceeded",
            message="Too many login attempts; please try again later",
        )

    with connection() as conn:
        result = redeem_web_login_code(
            conn=conn,
            code=payload.code,
            client_ip=client_ip,
        )
    return WebLoginResponse(**result)
