from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class ReportItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    employee_id: UUID
    day: date
    facts: Dict[str, Any]
    report_md: str
    narrative: Optional[str] = None
    narrative_status: str
    llm_run_id: Optional[UUID] = None
    generated_at: datetime


class ReportListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: List[ReportItemResponse]
    total: int
    limit: int
    offset: int


class TeamEmployeeSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    employee_id: UUID
    display_name: str
    date: date
    active_hours: float = Field(..., ge=0.0)
    commit_count: int = Field(..., ge=0)
    net_lines: int
    open_failures: int = Field(..., ge=0)
    narrative: Optional[str] = None


class TeamSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date
    container: Optional[str] = None
    summaries: List[TeamEmployeeSummary]
    total_employees: int


class ContainerSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    container: str
    net_lines: int
    commits_count: int = Field(..., ge=0)
    failures_open: int = Field(..., ge=0)
    failures_fixed: int = Field(..., ge=0)


class EmployeeSummaryReportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    employee_id: UUID
    display_name: str
    day: date
    active_hours: float = Field(..., ge=0.0)
    idle_hours: float = Field(..., ge=0.0)
    total_commits: int = Field(..., ge=0)
    total_net_lines: int
    total_failures_open: int = Field(..., ge=0)
    total_failures_fixed: int = Field(..., ge=0)
    containers: List[ContainerSummary]
    narrative: Optional[str] = None
    narrative_status: str
    generated_at: datetime


class AuditLogItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    actor_employee_id: UUID
    action: str
    target_employee_id: Optional[UUID] = None
    resource: str
    occurred_at: datetime


class AuditLogListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: List[AuditLogItemResponse]
    total: int
    limit: int
    offset: int
