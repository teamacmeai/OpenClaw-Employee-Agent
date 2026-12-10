from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.api.deps import require_role
from app.core.passwords import PasswordPolicyError
from app.db.pool import connection
from app.services.auth_service import UserIdentity
from app.services.password_auth_service import (
    StaffConflictError,
    StaffNotFoundError,
    StaffOperationError,
    create_staff_account,
    list_staff_accounts,
    reset_staff_password,
    set_staff_disabled,
    set_staff_role,
)

router = APIRouter(prefix="/v1/admin/staff", tags=["admin-staff"])


class CreateStaffRequest(BaseModel):
    username: str
    display_name: str
    access_role: Literal["admin", "manager"]
    temp_password: str | None = None


class UpdateStaffRoleRequest(BaseModel):
    access_role: Literal["admin", "manager"]


@router.post("", status_code=status.HTTP_201_CREATED)
def post_create_staff(
    body: CreateStaffRequest,
    admin: Annotated[UserIdentity, Depends(require_role("admin"))],
):
    try:
        with connection() as conn:
            with conn.transaction():
                created = create_staff_account(
                    conn=conn,
                    actor_id=admin.employee_id,
                    username=body.username,
                    display_name=body.display_name,
                    access_role=body.access_role,
                    temp_password=body.temp_password,
                )
    except StaffConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except (PasswordPolicyError, StaffOperationError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    return {
        "employee_id": str(created["employee_id"]),
        "username": created["username"],
        "display_name": created["display_name"],
        "access_role": created["access_role"],
        "temp_password": created["temp_password"],
        "must_change_password": created["must_change_password"],
    }


@router.get("")
def get_list_staff(
    admin: Annotated[UserIdentity, Depends(require_role("admin"))],
):
    with connection() as conn:
        rows = list_staff_accounts(conn)
    return {
        "staff": [
            {
                "employee_id": str(r["employee_id"]),
                "username": r["username"],
                "display_name": r["display_name"],
                "access_role": r["access_role"],
                "must_change_password": bool(r["must_change_password"]),
                "failed_attempts": r["failed_attempts"],
                "locked_until": r["locked_until"].isoformat() if r["locked_until"] else None,
                "last_login_at": r["last_login_at"].isoformat() if r["last_login_at"] else None,
                "disabled_at": r["disabled_at"].isoformat() if r["disabled_at"] else None,
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            }
            for r in rows
        ]
    }


@router.post("/{employee_id}/reset-password")
def post_reset_staff_password(
    employee_id: UUID,
    admin: Annotated[UserIdentity, Depends(require_role("admin"))],
):
    try:
        with connection() as conn:
            with conn.transaction():
                result = reset_staff_password(conn, admin.employee_id, employee_id)
    except StaffNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {
        "employee_id": str(result["employee_id"]),
        "username": result["username"],
        "temp_password": result["temp_password"],
    }


@router.post("/{employee_id}/disable")
def post_disable_staff(
    employee_id: UUID,
    admin: Annotated[UserIdentity, Depends(require_role("admin"))],
):
    try:
        with connection() as conn:
            with conn.transaction():
                updated = set_staff_disabled(conn, admin.employee_id, employee_id, disabled=True)
    except StaffNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except StaffOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {
        "employee_id": str(updated["employee_id"]),
        "username": updated["username"],
        "disabled_at": updated["disabled_at"].isoformat() if updated["disabled_at"] else None,
    }


@router.post("/{employee_id}/enable")
def post_enable_staff(
    employee_id: UUID,
    admin: Annotated[UserIdentity, Depends(require_role("admin"))],
):
    try:
        with connection() as conn:
            with conn.transaction():
                updated = set_staff_disabled(conn, admin.employee_id, employee_id, disabled=False)
    except StaffNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {
        "employee_id": str(updated["employee_id"]),
        "username": updated["username"],
        "disabled_at": None,
    }


@router.put("/{employee_id}/role")
def put_staff_role(
    employee_id: UUID,
    body: UpdateStaffRoleRequest,
    admin: Annotated[UserIdentity, Depends(require_role("admin"))],
):
    try:
        with connection() as conn:
            with conn.transaction():
                updated = set_staff_role(conn, admin.employee_id, employee_id, body.access_role)
    except StaffNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except StaffOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {
        "employee_id": str(updated["id"]),
        "display_name": updated["display_name"],
        "access_role": updated["access_role"],
    }
