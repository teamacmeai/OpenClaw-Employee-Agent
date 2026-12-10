import logging
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer, OAuth2PasswordBearer

from app.config import get_settings
from app.core.errors import AppException
from app.core.rate_limit import TokenBucketRateLimiter
from app.db.pool import connection
from app.services.auth_service import AuthService, AuthenticationError, DeviceIdentity, UserAuthService, UserIdentity

logger = logging.getLogger(__name__)

_rate_limiter: TokenBucketRateLimiter | None = None

_device_scheme = HTTPBearer(auto_error=False)
_user_scheme = OAuth2PasswordBearer(tokenUrl="/v1/auth/token", auto_error=False)

_PASSWORD_CHANGE_ALLOWED_PATHS = frozenset(
    {
        "/v1/auth/change-password",
        "/v1/auth/logout",
        "/v1/me",
    }
)


def get_rate_limiter() -> TokenBucketRateLimiter:
    global _rate_limiter
    if _rate_limiter is None:
        settings = get_settings()
        _rate_limiter = TokenBucketRateLimiter(rate_per_minute=settings.rate_limit_per_minute)
    return _rate_limiter


def require_device(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_device_scheme)] = None,
    rate_limiter: Annotated[TokenBucketRateLimiter, Depends(get_rate_limiter)] = None,
) -> DeviceIdentity:
    """FastAPI dependency requiring valid Bearer device token and enforcing per-workstation rate limit.

    Missing, malformed, invalid, revoked, or expired tokens all return 401 with standard message.
    """
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials.strip()

    try:
        with connection() as conn:
            service = AuthService(conn)
            identity = service.authenticate(token)
    except AuthenticationError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Per-workstation rate limiting
    allowed, retry_after = rate_limiter.check(str(identity.workstation_id))
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(retry_after)},
        )

    return identity


def require_user(
    request: Request,
    token: Annotated[str | None, Depends(_user_scheme)] = None,
) -> UserIdentity:
    """FastAPI dependency requiring valid Bearer user token.

    Missing, malformed, invalid, revoked, expired tokens, or inactive employees
    return 401 with standard message.
    """
    if not token or not token.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = token.strip()

    try:
        with connection() as conn:
            service = UserAuthService(conn)
            identity = service.authenticate(token)
    except AuthenticationError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if identity.must_change_password and request.url.path not in _PASSWORD_CHANGE_ALLOWED_PATHS:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="password_change_required",
            message="Password change required",
        )

    return identity


def require_role(*allowed_roles: str):
    """Factory creating a dependency that checks if the authenticated user has one of allowed_roles."""

    def role_checker(
        user: Annotated[UserIdentity, Depends(require_user)],
    ) -> UserIdentity:
        if user.access_role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return user

    return role_checker
