from __future__ import annotations

from datetime import date
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps import require_role, require_user
from app.db.pool import connection
from app.repositories.audit_repo import AuditLogRepository
from app.repositories.employee_repo import EmployeeRepository
from app.repositories.report_repo import DailyReportRepository
from app.schemas.reporting_api import (
    AuditLogItemResponse,
    AuditLogListResponse,
    ContainerSummary,
    EmployeeSummaryReportResponse,
    ReportItemResponse,
    ReportListResponse,
    TeamEmployeeSummary,
    TeamSummaryResponse,
)
from app.services.auth_service import UserIdentity

reports_router = APIRouter(prefix="/v1", tags=["reports"])


# 1. GET /v1/me/reports?from=&to=
@reports_router.get("/me/reports", response_model=ReportListResponse)
def get_my_reports(
    from_day: Optional[date] = Query(None, alias="from", description="Start day filter (YYYY-MM-DD)"),
    to_day: Optional[date] = Query(None, alias="to", description="End day filter (YYYY-MM-DD)"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: UserIdentity = Depends(require_user),
) -> ReportListResponse:
    with connection() as conn:
        repo = DailyReportRepository(conn)
        reports = repo.list_reports(
            employee_id=user.employee_id,
            from_day=from_day,
            to_day=to_day,
            limit=limit,
            offset=offset,
        )
        total = repo.count_reports(
            employee_id=user.employee_id,
            from_day=from_day,
            to_day=to_day,
        )

    items = [
        ReportItemResponse(
            id=r["id"],
            employee_id=r["employee_id"],
            day=r["day"],
            facts=r["facts"],
            report_md=r["report_md"],
            narrative=r["narrative"],
            narrative_status=r["narrative_status"],
            llm_run_id=r["llm_run_id"],
            generated_at=r["generated_at"],
        )
        for r in reports
    ]
    return ReportListResponse(items=items, total=total, limit=limit, offset=offset)


# 2. GET /v1/me/reports/{day}
@reports_router.get("/me/reports/{day}", response_model=ReportItemResponse)
def get_my_report_for_day(
    day: date,
    user: UserIdentity = Depends(require_user),
) -> ReportItemResponse:
    with connection() as conn:
        repo = DailyReportRepository(conn)
        report = repo.get_report(employee_id=user.employee_id, day=day)

    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report for day {day} not found",
        )

    return ReportItemResponse(
        id=report["id"],
        employee_id=report["employee_id"],
        day=report["day"],
        facts=report["facts"],
        report_md=report["report_md"],
        narrative=report["narrative"],
        narrative_status=report["narrative_status"],
        llm_run_id=report["llm_run_id"],
        generated_at=report["generated_at"],
    )


# 3. GET /v1/team/summary?date=&container= (manager, admin)
# Aggregates only per employee (active hours, commit count, net lines, open failures, narrative).
# No file paths, subjects or commit messages!
@reports_router.get("/team/summary", response_model=TeamSummaryResponse)
def get_team_summary(
    date_val: Optional[date] = Query(None, alias="date", description="Report date (YYYY-MM-DD), defaults to today"),
    container: Optional[str] = Query(None, description="Optional container filter"),
    user: UserIdentity = Depends(require_role("manager", "admin")),
) -> TeamSummaryResponse:
    target_date = date_val or date.today()

    with connection() as conn:
        emp_repo = EmployeeRepository(conn)
        rep_repo = DailyReportRepository(conn)
        employees = emp_repo.list_all(limit=1000)
        reports = rep_repo.list_reports(day=target_date, limit=1000)

    report_by_emp = {r["employee_id"]: r for r in reports}
    summaries: list[TeamEmployeeSummary] = []

    for emp in employees:
        emp_id = emp["id"]
        report = report_by_emp.get(emp_id)

        if not report:
            continue

        facts = report.get("facts") or {}
        projects = facts.get("projects", {})

        # Filter by container if requested
        if container:
            if container not in projects:
                continue
            proj_data = projects[container]
            active_sec = facts.get("active_sec", 0)  # active_sec is overall day
            active_hours = round(active_sec / 3600.0, 2)
            commits = proj_data.get("commits", [])
            commit_count = len(commits) if isinstance(commits, list) else int(commits or 0)
            net_lines = proj_data.get("net", 0)
            open_failures = proj_data.get("failures_open", 0)
            narrative = report.get("narrative")
        else:
            active_sec = facts.get("active_sec", 0)
            active_hours = round(active_sec / 3600.0, 2)
            commit_count = facts.get("total_commits", 0)
            net_lines = sum(p.get("net", 0) for p in projects.values())
            open_failures = facts.get("total_open", 0)
            narrative = report.get("narrative")

        summaries.append(
            TeamEmployeeSummary(
                employee_id=emp_id,
                display_name=emp["display_name"],
                date=target_date,
                active_hours=active_hours,
                commit_count=commit_count,
                net_lines=net_lines,
                open_failures=open_failures,
                narrative=narrative,
            )
        )

    return TeamSummaryResponse(
        date=target_date,
        container=container,
        summaries=summaries,
        total_employees=len(summaries),
    )


# 4. GET /v1/team/employees/{id}/report?day= (manager, admin)
# The summary view of one employee's report:
# per container net lines, commits count, failures, narrative; no file paths or commit messages!
# Audited!
@reports_router.get("/team/employees/{id}/report", response_model=EmployeeSummaryReportResponse)
def get_employee_summary_report(
    id: UUID,
    day: Optional[date] = Query(None, description="Report day (YYYY-MM-DD), defaults to today"),
    user: UserIdentity = Depends(require_role("manager", "admin")),
) -> EmployeeSummaryReportResponse:
    target_day = day or date.today()

    with connection() as conn:
        emp_repo = EmployeeRepository(conn)
        rep_repo = DailyReportRepository(conn)
        audit_repo = AuditLogRepository(conn)

        target_emp = emp_repo.get_by_id(id)
        if not target_emp:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Employee ID {id} not found",
            )

        report = rep_repo.get_report(employee_id=id, day=target_day)
        if not report:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Report for employee {id} on day {target_day} not found",
            )

        # Audit log entry for cross-user or admin/manager inspection
        from uuid import uuid4
        audit_repo.log(
            id=uuid4(),
            actor_employee_id=user.employee_id,
            action="read_employee_report",
            resource=f"/v1/team/employees/{id}/report?day={target_day}",
            target_employee_id=id,
        )

    facts = report.get("facts") or {}
    active_sec = facts.get("active_sec", 0)
    idle_sec = facts.get("idle_sec", 0)
    projects = facts.get("projects", {})

    containers: list[ContainerSummary] = []
    total_net = 0
    for proj_name, proj_data in projects.items():
        commits = proj_data.get("commits", [])
        commits_cnt = len(commits) if isinstance(commits, list) else int(commits or 0)
        net = proj_data.get("net", 0)
        total_net += net
        containers.append(
            ContainerSummary(
                container=proj_name,
                net_lines=net,
                commits_count=commits_cnt,
                failures_open=proj_data.get("failures_open", 0),
                failures_fixed=proj_data.get("failures_fixed", 0),
            )
        )

    return EmployeeSummaryReportResponse(
        employee_id=target_emp["id"],
        display_name=target_emp["display_name"],
        day=target_day,
        active_hours=round(active_sec / 3600.0, 2),
        idle_hours=round(idle_sec / 3600.0, 2),
        total_commits=facts.get("total_commits", 0),
        total_net_lines=total_net,
        total_failures_open=facts.get("total_open", 0),
        total_failures_fixed=facts.get("total_fixed", 0),
        containers=containers,
        narrative=report.get("narrative"),
        narrative_status=report.get("narrative_status"),
        generated_at=report["generated_at"],
    )


# 5. GET /v1/admin/audit (admin)
@reports_router.get("/admin/audit", response_model=AuditLogListResponse)
def get_audit_logs(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: UserIdentity = Depends(require_role("admin")),
) -> AuditLogListResponse:
    with connection() as conn:
        audit_repo = AuditLogRepository(conn)
        logs = audit_repo.list_logs(limit=limit, offset=offset)

    items = [
        AuditLogItemResponse(
            id=log["id"],
            actor_employee_id=log["actor_employee_id"],
            action=log["action"],
            target_employee_id=log["target_employee_id"],
            resource=log["resource"],
            occurred_at=log["occurred_at"],
        )
        for log in logs
    ]
    return AuditLogListResponse(
        items=items,
        total=len(items),
        limit=limit,
        offset=offset,
    )
