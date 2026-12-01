from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from psycopg import Connection

from app.config import get_settings
from app.core.errors import AppException
from app.core.security import (
    generate_device_token,
    generate_enrollment_code,
    generate_user_token,
    hash_enrollment_code,
)
from app.repositories.consent_repo import ConsentRepository
from app.repositories.employee_repo import EmployeeRepository
from app.repositories.enrollment_repo import EnrollmentRepository
from app.repositories.token_repo import TokenRepository
from app.repositories.user_token_repo import UserTokenRepository
from app.repositories.workstation_repo import WorkstationRepository
from app.services.policy_service import get_current_policy, get_notice


def create_enrollment_code(
    conn: Connection,
    employee_id: UUID,
    kind: str,
    access_role: str,
    created_by: UUID | None = None,
    ttl_hours: int | None = None,
) -> dict:
    """Create a single-use enrollment code and return it once."""
    settings = get_settings()
    hours = ttl_hours if ttl_hours is not None else settings.enrollment_code_ttl_hours
    expires_at = datetime.now(timezone.utc) + timedelta(hours=hours)
    raw_code, code_hash = generate_enrollment_code()

    row = EnrollmentRepository(conn).create_code(
        id=uuid4(),
        code_hash=code_hash,
        employee_id=employee_id,
        kind=kind,
        access_role=access_role,
        expires_at=expires_at,
        created_by=created_by,
    )
    return {
        "id": row["id"],
        "code": raw_code,
        "employee_id": row["employee_id"],
        "kind": row["kind"],
        "access_role": row["access_role"],
        "expires_at": row["expires_at"],
    }


def redeem_enrollment_code(
    conn: Connection,
    code: str,
    hostname: str | None = None,
    os: str | None = None,
    collector_version: str | None = None,
    accepted_notice_version: str | None = None,
) -> dict:
    """Redeem a one-time enrollment code for a device or user-only session."""
    settings = get_settings()
    repo = EnrollmentRepository(conn)
    code_hash = hash_enrollment_code(code)
    record = repo.get_by_hash(code_hash)

    if record is None:
        raise AppException(
            status_code=401,
            code="invalid_enrollment_code",
            message="Invalid enrollment code",
        )

    if record["used_at"] is not None:
        raise AppException(
            status_code=409,
            code="enrollment_code_used",
            message="Enrollment code has already been used",
        )

    now = datetime.now(timezone.utc)
    if record["expires_at"] <= now:
        raise AppException(
            status_code=410,
            code="enrollment_code_expired",
            message="Enrollment code has expired",
        )

    if record["failed_attempts"] >= settings.enrollment_max_failed_attempts:
        raise AppException(
            status_code=423,
            code="enrollment_code_locked",
            message="Enrollment code is locked due to too many failed attempts",
        )

    notice = get_notice()
    kind = record["kind"]

    if kind == "device":
        if not hostname or not os or not collector_version or not accepted_notice_version:
            repo.increment_failed_attempts(record["id"])
            conn.commit()
            raise AppException(
                status_code=400,
                code="validation_error",
                message="hostname, os, collector_version, and accepted_notice_version are required for device enrollment",
            )
        if accepted_notice_version != notice["version"]:
            repo.increment_failed_attempts(record["id"])
            conn.commit()
            raise AppException(
                status_code=400,
                code="notice_version_mismatch",
                message="accepted_notice_version does not match current notice version",
            )
    elif accepted_notice_version is not None and accepted_notice_version != notice["version"]:
        repo.increment_failed_attempts(record["id"])
        conn.commit()
        raise AppException(
            status_code=400,
            code="notice_version_mismatch",
            message="accepted_notice_version does not match current notice version",
        )

    employee = EmployeeRepository(conn).get_by_id(record["employee_id"])
    if employee is None:
        raise AppException(
            status_code=404,
            code="employee_not_found",
            message="Employee not found",
        )

    workstation_id: UUID | None = None
    device_token: str | None = None

    if kind == "device":
        ws = WorkstationRepository(conn).create(
            id=uuid4(),
            employee_id=employee["id"],
            name=hostname,
            hostname=hostname,
            os=os,
            collector_version=collector_version,
        )
        workstation_id = ws["id"]
        raw_dev_token, dev_prefix, dev_hash = generate_device_token()
        TokenRepository(conn).create(
            id=uuid4(),
            workstation_id=workstation_id,
            prefix=dev_prefix,
            token_hash=dev_hash,
        )
        device_token = raw_dev_token

    raw_user_token, user_prefix, user_hash = generate_user_token()
    user_expires_at = now + timedelta(days=settings.user_token_ttl_days)
    UserTokenRepository(conn).create(
        id=uuid4(),
        employee_id=employee["id"],
        prefix=user_prefix,
        token_hash=user_hash,
        expires_at=user_expires_at,
    )

    ConsentRepository(conn).grant(
        employee_id=employee["id"],
        scope="activity_capture",
        notice_version=accepted_notice_version or notice["version"],
    )

    repo.mark_used(record["id"], workstation_id=workstation_id)
    current_policy = get_current_policy(conn)

    return {
        "kind": kind,
        "employee": {
            "id": str(employee["id"]),
            "name": employee["display_name"],
            "email": employee["external_ref"],
            "access_role": employee["access_role"],
        },
        "workstation_id": str(workstation_id) if workstation_id else None,
        "device_token": device_token,
        "user_token": raw_user_token,
        "org_policy": current_policy,
        "server_time": now,
    }
