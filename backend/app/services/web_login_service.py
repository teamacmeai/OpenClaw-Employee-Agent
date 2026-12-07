import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from psycopg import Connection

from app.config import get_settings
from app.core.errors import AppException
from app.core.security import generate_user_token, hash_enrollment_code, hash_token
from app.repositories.employee_repo import EmployeeRepository
from app.repositories.enrollment_repo import EnrollmentRepository
from app.repositories.user_token_repo import UserTokenRepository
from app.repositories.web_login_repo import WebLoginRepository

WEB_LOGIN_CODE_TTL_SECONDS = 120

# Simple in-memory IP lockout tracker for failed web login attempts
_failed_attempts_by_ip: dict[str, list[datetime]] = {}
_MAX_IP_FAILURES = 10
_LOCKOUT_WINDOW_SECONDS = 300


def _check_ip_lockout(client_ip: str, now: datetime) -> None:
    attempts = _failed_attempts_by_ip.get(client_ip, [])
    cutoff = now - timedelta(seconds=_LOCKOUT_WINDOW_SECONDS)
    recent = [ts for ts in attempts if ts > cutoff]
    _failed_attempts_by_ip[client_ip] = recent
    if len(recent) >= _MAX_IP_FAILURES:
        raise AppException(
            status_code=429,
            code="web_login_locked",
            message="Too many failed login attempts; please try again later",
        )


def _record_ip_failure(client_ip: str, now: datetime) -> None:
    attempts = _failed_attempts_by_ip.setdefault(client_ip, [])
    attempts.append(now)


def _clear_ip_failures(client_ip: str) -> None:
    _failed_attempts_by_ip.pop(client_ip, None)


def create_web_login_code(
    *,
    conn: Connection,
    employee_id: UUID,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    expires_at = now + timedelta(seconds=WEB_LOGIN_CODE_TTL_SECONDS)
    raw_code = secrets.token_urlsafe(24)
    code_hash = hash_token(raw_code)

    WebLoginRepository(conn).create(
        id=uuid4(),
        code_hash=code_hash,
        employee_id=employee_id,
        expires_at=expires_at,
    )
    return {"code": raw_code, "expires_at": expires_at}


def redeem_web_login_code(
    *,
    conn: Connection,
    code: str,
    client_ip: str = "unknown",
) -> dict[str, Any]:
    now = datetime.now(UTC)
    _check_ip_lockout(client_ip, now)

    cleaned = code.strip()
    if not cleaned:
        _record_ip_failure(client_ip, now)
        raise AppException(
            status_code=401,
            code="invalid_login_code",
            message="Invalid or expired login code",
        )

    code_hash = hash_token(cleaned)
    web_repo = WebLoginRepository(conn)
    record = web_repo.get_by_hash(code_hash)

    employee_id = None
    if record is not None:
        if record["used_at"] is not None:
            _record_ip_failure(client_ip, now)
            raise AppException(
                status_code=401,
                code="invalid_login_code",
                message="Invalid or expired login code",
            )
        expires_at = record["expires_at"]
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if now >= expires_at:
            _record_ip_failure(client_ip, now)
            raise AppException(
                status_code=401,
                code="invalid_login_code",
                message="Invalid or expired login code",
            )
        if not web_repo.mark_used(record["id"], now):
            _record_ip_failure(client_ip, now)
            raise AppException(
                status_code=401,
                code="invalid_login_code",
                message="Invalid or expired login code",
            )
        employee_id = record["employee_id"]
    else:
        # Also allow redeeming a user_only enrollment code (manager invitation)
        enroll_repo = EnrollmentRepository(conn)
        enroll_record = enroll_repo.get_by_hash(hash_enrollment_code(cleaned))
        if (
            enroll_record is None
            or enroll_record["kind"] != "user_only"
            or enroll_record["used_at"] is not None
        ):
            _record_ip_failure(client_ip, now)
            raise AppException(
                status_code=401,
                code="invalid_login_code",
                message="Invalid or expired login code",
            )
        expires_at = enroll_record["expires_at"]
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if now >= expires_at:
            _record_ip_failure(client_ip, now)
            raise AppException(
                status_code=401,
                code="invalid_login_code",
                message="Invalid or expired login code",
            )
        if not enroll_repo.mark_used(enroll_record["id"]):
            _record_ip_failure(client_ip, now)
            raise AppException(
                status_code=401,
                code="invalid_login_code",
                message="Invalid or expired login code",
            )
        employee_id = enroll_record["employee_id"]

    employee = EmployeeRepository(conn).get_by_id(employee_id)
    if employee is None or employee.get("status") != "active":
        _record_ip_failure(client_ip, now)
        raise AppException(
            status_code=401,
            code="invalid_login_code",
            message="Invalid or expired login code",
        )

    _clear_ip_failures(client_ip)
    settings = get_settings()
    raw_token, token_prefix, token_hash = generate_user_token()
    token_expires_at = now + timedelta(days=settings.user_token_ttl_days)
    UserTokenRepository(conn).create(
        id=uuid4(),
        employee_id=employee["id"],
        prefix=token_prefix,
        token_hash=token_hash,
        expires_at=token_expires_at,
    )

    return {
        "user_token": raw_token,
        "expires_at": token_expires_at,
        "employee": {
            "id": employee["id"],
            "display_name": employee["display_name"],
            "access_role": employee["access_role"],
        },
        "access_role": employee["access_role"],
    }
