from uuid import UUID, uuid4

from fastapi import APIRouter, Depends

from app.api.deps import require_user
from app.api.routes.admin_management import _compute_computer_status
from app.core.errors import AppException
from app.db.pool import connection
from app.repositories.audit_repo import AuditLogRepository
from app.repositories.consent_repo import ConsentRepository
from app.repositories.workstation_repo import WorkstationRepository
from app.schemas.enrollment_policy import (
    ComputerSummary,
    ConsentItem,
    ConsentUpdateRequest,
)
from app.services.auth_service import UserIdentity
from app.services.policy_service import get_notice

router = APIRouter(prefix="/v1/me", tags=["me"])


@router.get("/computers", response_model=list[ComputerSummary])
def me_list_computers(
    identity: UserIdentity = Depends(require_user),
) -> list[ComputerSummary]:
    with connection() as conn:
        rows = WorkstationRepository(conn).list_computers(employee_id=identity.employee_id)
    return [ComputerSummary(**row, status=_compute_computer_status(row)) for row in rows]


@router.post("/computers/{computer_id}/revoke", response_model=ComputerSummary)
def me_revoke_computer(
    computer_id: UUID,
    identity: UserIdentity = Depends(require_user),
) -> ComputerSummary:
    with connection() as conn:
        repo = WorkstationRepository(conn)
        ws = repo.get_by_id(computer_id)
        if ws is None or ws["employee_id"] != identity.employee_id:
            raise AppException(
                status_code=404,
                code="computer_not_found",
                message="Computer not found",
            )
        repo.revoke(computer_id)
        AuditLogRepository(conn).log(
            id=uuid4(),
            actor_employee_id=identity.employee_id,
            action="computer_revoked_self",
            resource=f"workstation:{computer_id}",
            target_employee_id=identity.employee_id,
        )
        rows = [r for r in repo.list_computers(employee_id=identity.employee_id) if r["id"] == computer_id]
    row = rows[0]
    return ComputerSummary(**row, status=_compute_computer_status(row))


@router.get("/consents", response_model=list[ConsentItem])
def me_list_consents(
    identity: UserIdentity = Depends(require_user),
) -> list[ConsentItem]:
    with connection() as conn:
        rows = ConsentRepository(conn).list_for_employee(identity.employee_id)
    return [ConsentItem(**row) for row in rows]


@router.post("/consents", response_model=ConsentItem)
def me_update_consent(
    payload: ConsentUpdateRequest,
    identity: UserIdentity = Depends(require_user),
) -> ConsentItem:
    with connection() as conn:
        repo = ConsentRepository(conn)
        if payload.action == "grant":
            notice_version = payload.notice_version or get_notice()["version"]
            row = repo.grant(
                employee_id=identity.employee_id,
                scope=payload.scope,
                notice_version=notice_version,
            )
        else:
            row = repo.withdraw(employee_id=identity.employee_id, scope=payload.scope)
            if row is None:
                raise AppException(
                    status_code=404,
                    code="consent_not_found",
                    message="No active consent found for this scope",
                )
    return ConsentItem(**row)
