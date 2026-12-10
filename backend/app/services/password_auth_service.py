from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from psycopg import Connection

from app.config import get_settings
from app.core.passwords import (
    PasswordPolicyError,
    dummy_verify,
    generate_temp_password,
    hash_password,
    normalize_username,
    validate_password_policy,
    verify_password,
)
from app.core.security import generate_user_token, hash_token
from app.repositories.audit_repo import AuditLogRepository
from app.repositories.employee_repo import EmployeeRepository
from app.repositories.user_credentials_repo import UserCredentialsRepository
from app.repositories.user_token_repo import UserTokenRepository


class InvalidCredentialsError(Exception):
    """Raised on any password login failure; always maps to 401 invalid_credentials."""


class StaffConflictError(Exception):
    """Raised when a staff username already exists."""


class StaffNotFoundError(Exception):
    """Raised when a target staff member is not found."""


class StaffOperationError(Exception):
    """Raised on invalid staff management operations (e.g. self-disable, self-demote)."""


def login_with_password(conn: Connection, username: str, password: str) -> dict:
    """Authenticate a staff user (admin or manager) with username and password.

    Unknown user, employee username, wrong password, disabled account, and locked
    account all raise InvalidCredentialsError so the API returns a uniform 401.
    """
    creds_repo = UserCredentialsRepository(conn)
    token_repo = UserTokenRepository(conn)

    if not username or not password:
        dummy_verify(password or "")
        raise InvalidCredentialsError()

    normalized = username.strip().lower()
    record = creds_repo.get_by_username(normalized)
    if record is None:
        dummy_verify(password)
        raise InvalidCredentialsError()

    # Only admin and manager may sign in with password
    if record["access_role"] not in ("admin", "manager"):
        dummy_verify(password)
        raise InvalidCredentialsError()

    # Disabled staff or inactive employee
    if record["disabled_at"] is not None or record["employee_status"] != "active":
        dummy_verify(password)
        raise InvalidCredentialsError()

    now = datetime.now(UTC)
    locked_until = record["locked_until"]
    if locked_until is not None:
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=UTC)
        if now < locked_until:
            dummy_verify(password)
            raise InvalidCredentialsError()

    if not verify_password(password, record["password_hash"]):
        creds_repo.record_failed_attempt(record["employee_id"], max_attempts=5, lock_minutes=15)
        raise InvalidCredentialsError()

    creds_repo.record_login_success(record["employee_id"])

    settings = get_settings()
    raw_token, prefix, token_hash = generate_user_token()
    expires_at = now + timedelta(days=settings.user_token_ttl_days)
    token_repo.create(
        id=uuid4(),
        employee_id=record["employee_id"],
        prefix=prefix,
        token_hash=token_hash,
        expires_at=expires_at,
    )

    return {
        "user_token": raw_token,
        "expires_at": expires_at,
        "employee": {
            "id": record["employee_id"],
            "display_name": record["display_name"],
            "access_role": record["access_role"],
            "username": record["username"],
        },
        "must_change_password": bool(record["must_change_password"]),
    }


def logout_token(conn: Connection, token_id: UUID | None) -> None:
    """Revoke the current user token."""
    if token_id is not None:
        UserTokenRepository(conn).revoke(token_id)


def change_password(
    conn: Connection,
    employee_id: UUID,
    current_token_id: UUID | None,
    old_password: str,
    new_password: str,
) -> None:
    """Verify old password, enforce policy, update hash, clear flag, revoke other tokens."""
    creds_repo = UserCredentialsRepository(conn)
    emp_repo = EmployeeRepository(conn)
    token_repo = UserTokenRepository(conn)

    record = creds_repo.get_by_employee_id(employee_id)
    if record is None or record["disabled_at"] is not None:
        raise InvalidCredentialsError()

    if not verify_password(old_password, record["password_hash"]):
        raise InvalidCredentialsError()

    emp = emp_repo.get_by_id(employee_id)
    display_name = emp["display_name"] if emp else None
    validate_password_policy(new_password, username=record["username"], display_name=display_name)

    new_hash = hash_password(new_password)
    creds_repo.set_password(employee_id, new_hash, must_change_password=False)
    token_repo.revoke_all_for_employee(employee_id, exclude_token_id=current_token_id)


def create_staff_account(
    conn: Connection,
    actor_id: UUID,
    username: str,
    display_name: str,
    access_role: str,
    temp_password: str | None = None,
) -> dict:
    """Create a new admin or manager account with a temporary password."""
    if access_role not in ("admin", "manager"):
        raise StaffOperationError("access_role must be 'admin' or 'manager'.")

    norm_username = normalize_username(username)
    creds_repo = UserCredentialsRepository(conn)
    if creds_repo.get_by_username(norm_username) is not None:
        raise StaffConflictError("Username already exists.")

    plain_temp = temp_password if temp_password is not None else generate_temp_password()
    validate_password_policy(plain_temp, username=norm_username, display_name=display_name)

    emp_repo = EmployeeRepository(conn)
    emp = emp_repo.create(
        id=uuid4(),
        external_ref=f"staff:{norm_username}",
        display_name=display_name.strip(),
        role_id=access_role,
        access_role=access_role,
    )
    creds = creds_repo.create(
        employee_id=emp["id"],
        username=norm_username,
        password_hash=hash_password(plain_temp),
        must_change_password=True,
    )
    AuditLogRepository(conn).log(
        id=uuid4(),
        actor_employee_id=actor_id,
        action="staff.create",
        resource=f"staff:{norm_username}",
        target_employee_id=emp["id"],
    )
    return {
        "employee_id": emp["id"],
        "username": creds["username"],
        "display_name": emp["display_name"],
        "access_role": emp["access_role"],
        "temp_password": plain_temp,
        "must_change_password": True,
    }


def list_staff_accounts(conn: Connection) -> list[dict]:
    """List all staff accounts (without password hashes)."""
    return UserCredentialsRepository(conn).list_staff()


def reset_staff_password(
    conn: Connection,
    actor_id: UUID | None,
    target_employee_id: UUID,
) -> dict:
    """Reset a staff member's password to a new temporary password and revoke all tokens."""
    creds_repo = UserCredentialsRepository(conn)
    record = creds_repo.get_by_employee_id(target_employee_id)
    if record is None:
        raise StaffNotFoundError("Staff account not found.")

    plain_temp = generate_temp_password()
    creds_repo.set_password(target_employee_id, hash_password(plain_temp), must_change_password=True)
    UserTokenRepository(conn).revoke_all_for_employee(target_employee_id)

    if actor_id is not None:
        AuditLogRepository(conn).log(
            id=uuid4(),
            actor_employee_id=actor_id,
            action="staff.reset_password",
            resource=f"staff:{record['username']}",
            target_employee_id=target_employee_id,
        )

    return {
        "employee_id": target_employee_id,
        "username": record["username"],
        "temp_password": plain_temp,
    }


def set_staff_disabled(
    conn: Connection,
    actor_id: UUID,
    target_employee_id: UUID,
    disabled: bool,
) -> dict:
    """Disable or enable a staff account. Admins cannot disable themselves."""
    if disabled and actor_id == target_employee_id:
        raise StaffOperationError("Cannot disable your own account.")

    creds_repo = UserCredentialsRepository(conn)
    record = creds_repo.get_by_employee_id(target_employee_id)
    if record is None:
        raise StaffNotFoundError("Staff account not found.")

    disabled_at = datetime.now(UTC) if disabled else None
    updated = creds_repo.set_disabled(target_employee_id, disabled_at)
    if disabled:
        UserTokenRepository(conn).revoke_all_for_employee(target_employee_id)

    AuditLogRepository(conn).log(
        id=uuid4(),
        actor_employee_id=actor_id,
        action="staff.disable" if disabled else "staff.enable",
        resource=f"staff:{record['username']}",
        target_employee_id=target_employee_id,
    )
    return updated


def set_staff_role(
    conn: Connection,
    actor_id: UUID,
    target_employee_id: UUID,
    access_role: str,
) -> dict:
    """Update a staff member's access_role. Admins cannot demote themselves."""
    if access_role not in ("admin", "manager"):
        raise StaffOperationError("access_role must be 'admin' or 'manager'.")
    if actor_id == target_employee_id and access_role != "admin":
        raise StaffOperationError("Cannot demote your own account.")

    creds_repo = UserCredentialsRepository(conn)
    record = creds_repo.get_by_employee_id(target_employee_id)
    if record is None:
        raise StaffNotFoundError("Staff account not found.")

    emp = EmployeeRepository(conn).update_access_role(target_employee_id, access_role)
    AuditLogRepository(conn).log(
        id=uuid4(),
        actor_employee_id=actor_id,
        action="staff.role_change",
        resource=f"staff:{record['username']}:{access_role}",
        target_employee_id=target_employee_id,
    )
    return emp
