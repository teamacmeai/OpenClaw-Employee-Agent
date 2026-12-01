from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class WorkingHours(BaseModel):
    days: list[str] = Field(default_factory=lambda: ["mon", "tue", "wed", "thu", "fri"])
    start: str = "09:00"
    end: str = "18:00"
    timezone: str = "Asia/Dhaka"


class OrgPolicyPayload(BaseModel):
    work_domains: list[str] = Field(default_factory=list)
    denied_domains: list[str] = Field(default_factory=list)
    denied_apps: list[str] = Field(default_factory=list)
    browser_tracking_enabled: bool = False
    working_hours: WorkingHours = Field(default_factory=WorkingHours)
    notice_version: str = "1.0"


class OrgPolicyResponse(BaseModel):
    version: int
    policy: OrgPolicyPayload
    updated_at: datetime


class NoticeResponse(BaseModel):
    version: str
    markdown: str


class EnrollRequest(BaseModel):
    code: str
    hostname: str | None = None
    os: str | None = None
    collector_version: str | None = None
    accepted_notice_version: str | None = None


class EnrollEmployeeInfo(BaseModel):
    id: str
    name: str
    email: str
    access_role: str


class EnrollResponse(BaseModel):
    kind: Literal["device", "user_only"]
    employee: EnrollEmployeeInfo
    workstation_id: str | None = None
    device_token: str | None = None
    user_token: str
    org_policy: OrgPolicyResponse
    server_time: datetime


class DeviceStatusRequest(BaseModel):
    collector_version: str | None = None
    spool_depth: int = 0
    last_error_code: str | None = None


class DeviceStatusResponse(BaseModel):
    workstation_id: UUID
    last_seen_at: datetime


class AdminCreateEmployeeRequest(BaseModel):
    name: str
    email: str
    access_role: Literal["employee", "manager", "admin"] = "employee"


class EmployeeResponse(BaseModel):
    id: UUID
    name: str
    email: str
    access_role: str
    created_at: datetime


class AdminCreateEnrollmentCodeRequest(BaseModel):
    employee_id: UUID
    kind: Literal["device", "user_only"] = "device"
    ttl_hours: int | None = None


class EnrollmentCodeResponse(BaseModel):
    id: UUID
    code: str
    employee_id: UUID
    kind: str
    access_role: str
    expires_at: datetime


class ComputerSummary(BaseModel):
    id: UUID
    employee_id: UUID
    employee_name: str
    employee_email: str
    name: str
    hostname: str | None = None
    os: str | None = None
    collector_version: str | None = None
    last_seen_at: datetime | None = None
    last_batch_at: datetime | None = None
    revoked_at: datetime | None = None
    events_24h: int = 0
    status: Literal["online", "stale", "revoked"]


class IngestHealthResponse(BaseModel):
    batches_24h: int
    accepted_events_24h: int
    status_counts: dict[str, int]


class ConsentItem(BaseModel):
    id: UUID
    employee_id: UUID
    scope: str
    notice_version: str
    granted_at: datetime
    withdrawn_at: datetime | None = None


class ConsentUpdateRequest(BaseModel):
    scope: Literal["activity_capture", "learning", "documents", "exit_interview"]
    action: Literal["grant", "withdraw"]
    notice_version: str | None = None
