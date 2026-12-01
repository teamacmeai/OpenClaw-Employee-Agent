from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response
from fastapi.responses import JSONResponse
from psycopg import Connection
from pydantic import BaseModel

from app.api.deps import require_device
from app.db.pool import connection
from app.repositories.workstation_repo import WorkstationRepository
from app.schemas.enrollment_policy import (
    DeviceStatusRequest,
    DeviceStatusResponse,
    OrgPolicyResponse,
)
from app.services.auth_service import DeviceIdentity
from app.services.policy_service import get_current_policy

router = APIRouter(prefix="/v1/device", tags=["device"])


class DeviceWhoamiResponse(BaseModel):
    employee_id: UUID
    workstation_id: UUID


@router.get("/whoami", response_model=DeviceWhoamiResponse)
def whoami(
    device: DeviceIdentity = Depends(require_device),
) -> DeviceWhoamiResponse:
    """Return identity of the authenticated workstation/device."""
    return DeviceWhoamiResponse(
        employee_id=device.employee_id,
        workstation_id=device.workstation_id,
    )


@router.get("/policy", response_model=OrgPolicyResponse)
def get_device_policy(
    if_none_match: str | None = Header(default=None, alias="If-None-Match"),
    _: DeviceIdentity = Depends(require_device),
) -> Response:
    with connection() as conn:
        current = get_current_policy(conn)
    etag = f'"{current["version"]}"'
    if if_none_match is not None and if_none_match.strip() in (etag, str(current["version"])):
        return Response(status_code=304, headers={"ETag": etag})
    body = OrgPolicyResponse(**current).model_dump(mode="json")
    return JSONResponse(content=body, headers={"ETag": etag})


@router.post("/status", response_model=DeviceStatusResponse)
def post_device_status(
    payload: DeviceStatusRequest,
    device: DeviceIdentity = Depends(require_device),
) -> DeviceStatusResponse:
    with connection() as conn:
        row = WorkstationRepository(conn).update_status(
            device.workstation_id,
            collector_version=payload.collector_version,
        )
    return DeviceStatusResponse(
        workstation_id=device.workstation_id,
        last_seen_at=row["last_seen_at"],
    )
