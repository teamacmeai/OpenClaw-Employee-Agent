from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from psycopg.rows import dict_row

from app.api.deps import require_role
from app.core.errors import AppException
from app.db.pool import connection
from app.repositories.audit_repo import AuditLogRepository
from app.repositories.employee_repo import EmployeeRepository
from app.repositories.workstation_repo import WorkstationRepository
from app.schemas.enrollment_policy import (
    AdminCreateEmployeeRequest,
    AdminCreateEnrollmentCodeRequest,
    ComputerSummary,
    EmployeeResponse,
    EnrollmentCodeResponse,
    IngestHealthResponse,
    OrgPolicyPayload,
    OrgPolicyResponse,
)
from app.services.auth_service import UserIdentity
from app.services.enrollment_service import create_enrollment_code
from app.services.policy_service import get_current_policy, update_policy

router = APIRouter(prefix="/v1/admin", tags=["admin"])


def _compute_computer_status(row: dict) -> str:
    if row["revoked_at"] is not None:
        return "revoked"
    last_seen = row.get("last_seen_at") or row.get("last_batch_at")
    if last_seen is not None and last_seen >= datetime.now(timezone.utc) - timedelta(hours=24):
        return "online"
    return "stale"


@router.get("/policy", response_model=OrgPolicyResponse)
def admin_get_policy(
    _: UserIdentity = Depends(require_role("admin")),
) -> OrgPolicyResponse:
    with connection() as conn:
        return OrgPolicyResponse(**get_current_policy(conn))


@router.put("/policy", response_model=OrgPolicyResponse)
def admin_update_policy(
    payload: OrgPolicyPayload,
    identity: UserIdentity = Depends(require_role("admin")),
) -> OrgPolicyResponse:
    with connection() as conn:
        updated = update_policy(
            conn=conn,
            policy_data=payload.model_dump(),
            updated_by=identity.employee_id,
        )
    return OrgPolicyResponse(**updated)


@router.post("/employees", response_model=EmployeeResponse, status_code=201)
def admin_create_employee(
    payload: AdminCreateEmployeeRequest,
    identity: UserIdentity = Depends(require_role("admin")),
) -> EmployeeResponse:
    with connection() as conn:
        repo = EmployeeRepository(conn)
        existing = repo.get_by_external_ref(payload.email)
        if existing is not None:
            raise AppException(
                status_code=409,
                code="employee_exists",
                message="An employee with this email already exists",
            )
        emp = repo.create(
            id=uuid4(),
            external_ref=payload.email,
            display_name=payload.name,
            role_id=payload.access_role,
            access_role=payload.access_role,
        )
        AuditLogRepository(conn).log(
            id=uuid4(),
            actor_employee_id=identity.employee_id,
            action="employee_created",
            resource=f"employee:{emp['id']}",
            target_employee_id=emp["id"],
        )
    return EmployeeResponse(
        id=emp["id"],
        name=emp["display_name"],
        email=emp["external_ref"],
        access_role=emp["access_role"],
        created_at=emp["created_at"],
    )


@router.post("/enrollment-codes", response_model=EnrollmentCodeResponse, status_code=201)
def admin_create_enrollment_code(
    payload: AdminCreateEnrollmentCodeRequest,
    identity: UserIdentity = Depends(require_role("admin")),
) -> EnrollmentCodeResponse:
    with connection() as conn:
        emp = EmployeeRepository(conn).get_by_id(payload.employee_id)
        if emp is None:
            raise AppException(
                status_code=404,
                code="employee_not_found",
                message="Employee not found",
            )
        created = create_enrollment_code(
            conn=conn,
            employee_id=emp["id"],
            kind=payload.kind,
            access_role=emp["access_role"],
            created_by=identity.employee_id,
            ttl_hours=payload.ttl_hours,
        )
        AuditLogRepository(conn).log(
            id=uuid4(),
            actor_employee_id=identity.employee_id,
            action="enrollment_code_created",
            resource=f"enrollment_code:{created['id']}",
            target_employee_id=emp["id"],
        )
    return EnrollmentCodeResponse(**created)


@router.get("/computers", response_model=list[ComputerSummary])
def admin_list_computers(
    _: UserIdentity = Depends(require_role("admin")),
) -> list[ComputerSummary]:
    with connection() as conn:
        rows = WorkstationRepository(conn).list_computers()
    return [ComputerSummary(**row, status=_compute_computer_status(row)) for row in rows]


@router.post("/computers/{computer_id}/revoke", response_model=ComputerSummary)
def admin_revoke_computer(
    computer_id: UUID,
    identity: UserIdentity = Depends(require_role("admin")),
) -> ComputerSummary:
    with connection() as conn:
        repo = WorkstationRepository(conn)
        revoked = repo.revoke(computer_id)
        if revoked is None:
            raise AppException(
                status_code=404,
                code="computer_not_found",
                message="Computer not found",
            )
        AuditLogRepository(conn).log(
            id=uuid4(),
            actor_employee_id=identity.employee_id,
            action="computer_revoked",
            resource=f"workstation:{computer_id}",
            target_employee_id=revoked["employee_id"],
        )
        rows = [r for r in repo.list_computers() if r["id"] == computer_id]
    row = rows[0] if rows else {**revoked, "employee_name": "", "employee_email": "", "events_24h": 0}
    return ComputerSummary(**row, status=_compute_computer_status(row))


@router.get("/ingest-health", response_model=IngestHealthResponse)
def admin_ingest_health(
    _: UserIdentity = Depends(require_role("admin")),
) -> IngestHealthResponse:
    """Return aggregate ingest batch counts and status counts only (never payloads)."""
    query = """
        SELECT status, COUNT(*)::int AS cnt, COALESCE(SUM(event_count), 0)::int AS events
        FROM ingest_batches
        WHERE received_at >= NOW() - INTERVAL '24 hours'
        GROUP BY status;
    """
    with connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query)
            rows = cur.fetchall()

    batches_24h = sum(r["cnt"] for r in rows)
    accepted_events_24h = sum(r["events"] for r in rows)
    status_counts = {r["status"]: r["cnt"] for r in rows}
    return IngestHealthResponse(
        batches_24h=batches_24h,
        accepted_events_24h=accepted_events_24h,
        status_counts=status_counts,
    )
