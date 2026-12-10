from typing import Annotated
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.api.deps import require_user
from app.core.passwords import PasswordPolicyError
from app.core.rate_limit import TokenBucketRateLimiter
from app.db.pool import connection
from app.services.auth_service import UserIdentity
from app.services.password_auth_service import (
    InvalidCredentialsError,
    change_password,
    login_with_password,
    logout_token,
)

router = APIRouter(prefix="/v1/auth", tags=["auth"])

_login_ip_limiter = TokenBucketRateLimiter(rate_per_minute=20)


class LoginRequest(BaseModel):
    username: str
    password: str


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


def _client_ip(request: Request) -> str:
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _invalid_credentials_response() -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"error": {"code": "invalid_credentials"}},
        headers={"WWW-Authenticate": "Bearer"},
    )


def _rate_limited_response(retry_after: int) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"error": {"code": "rate_limited"}},
        headers={"Retry-After": str(retry_after)},
    )


@router.post("/login")
def post_login(body: LoginRequest, request: Request):
    allowed, retry_after = _login_ip_limiter.check(_client_ip(request))
    if not allowed:
        return _rate_limited_response(retry_after)

    try:
        with connection() as conn:
            with conn.transaction():
                result = login_with_password(conn, body.username, body.password)
    except InvalidCredentialsError:
        return _invalid_credentials_response()

    return {
        "user_token": result["user_token"],
        "expires_at": result["expires_at"].isoformat(),
        "employee": {
            "id": str(result["employee"]["id"]),
            "display_name": result["employee"]["display_name"],
            "access_role": result["employee"]["access_role"],
            "username": result["employee"]["username"],
        },
        "must_change_password": result["must_change_password"],
    }


@router.post("/token")
async def post_oauth_token(request: Request):
    allowed, retry_after = _login_ip_limiter.check(_client_ip(request))
    if not allowed:
        return _rate_limited_response(retry_after)

    raw_body = (await request.body()).decode("utf-8", errors="ignore")
    parsed = parse_qs(raw_body, keep_blank_values=True)
    username = (parsed.get("username") or [""])[0]
    password = (parsed.get("password") or [""])[0]

    try:
        with connection() as conn:
            with conn.transaction():
                result = login_with_password(conn, username, password)
    except InvalidCredentialsError:
        return _invalid_credentials_response()

    return {
        "access_token": result["user_token"],
        "token_type": "bearer",
    }


@router.post("/logout")
def post_logout(user: Annotated[UserIdentity, Depends(require_user)]):
    with connection() as conn:
        with conn.transaction():
            logout_token(conn, user.token_id)
    return {"ok": True}


@router.post("/change-password")
def post_change_password(
    body: ChangePasswordRequest,
    user: Annotated[UserIdentity, Depends(require_user)],
):
    try:
        with connection() as conn:
            with conn.transaction():
                change_password(
                    conn=conn,
                    employee_id=user.employee_id,
                    current_token_id=user.token_id,
                    old_password=body.old_password,
                    new_password=body.new_password,
                )
    except InvalidCredentialsError:
        return _invalid_credentials_response()
    except PasswordPolicyError as exc:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"error": {"code": "password_policy_violation", "message": str(exc)}},
        )
    return {"ok": True}
