from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from typing import Any, Dict, Optional, Union
from uuid import UUID

from psycopg import Connection

from app.clients.ollama import FakeLLMClient, LLMClient
from app.config import Settings, get_settings
from app.reporting.renderer import render_report
from app.repositories.employee_repo import EmployeeRepository
from app.repositories.report_repo import DailyReportRepository
from app.schemas.day_facts import DayFacts
from app.services.day_facts import compute_day_facts
from app.services.narrative_service import NarrativeResult, NarrativeService

logger = logging.getLogger(__name__)


@dataclass
class ReportGenerationResult:
    report_id: UUID
    employee_id: UUID
    day: date
    report_md: str
    facts: DayFacts
    narrative: Optional[str]
    narrative_status: str
    llm_run_id: Optional[UUID] = None


class ReportService:
    """Service to generate, format, and persist daily employee reports."""

    def __init__(
        self,
        conn: Connection,
        client: Optional[LLMClient] = None,
        settings: Optional[Settings] = None,
    ) -> None:
        self.conn = conn
        self.settings = settings or get_settings()
        self.client = client
        self.report_repo = DailyReportRepository(conn)
        self.emp_repo = EmployeeRepository(conn)
        self.narrative_service = NarrativeService(
            conn=conn,
            client=client,
            settings=self.settings,
        )

    def check_active_consent(self, employee_id: UUID) -> bool:
        """Check if employee has active capture consent.

        If consents table does not exist (before PH-13), check if employee is active.
        If table exists, query for active activity_capture consent.
        """
        emp = self.emp_repo.get_by_id(employee_id)
        if not emp or emp.get("status") == "revoked":
            return False

        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.tables 
                    WHERE table_schema = 'public' AND table_name = 'consents'
                );
                """
            )
            has_consents_table = cur.fetchone()[0]
            if has_consents_table:
                cur.execute(
                    """
                    SELECT 1 FROM consents
                    WHERE employee_id = %s
                      AND scope = 'activity_capture'
                      AND withdrawn_at IS NULL
                    LIMIT 1;
                    """,
                    (employee_id,),
                )
                return cur.fetchone() is not None

        return True

    def generate(
        self,
        employee_id: UUID,
        day: Union[str, date],
        tz: str = "UTC",
        force: bool = False,
        include_narrative: bool = True,
    ) -> ReportGenerationResult:
        """Compute day facts, generate optional grounded narrative, render, and upsert report."""
        if isinstance(day, str):
            day_date = date.fromisoformat(day)
        else:
            day_date = day

        # Check existing report if force=False
        existing = self.report_repo.get_report(employee_id, day_date)
        if existing and not force:
            facts_obj = DayFacts.model_validate(existing["facts"])
            return ReportGenerationResult(
                report_id=existing["id"],
                employee_id=existing["employee_id"],
                day=existing["day"],
                report_md=existing["report_md"],
                facts=facts_obj,
                narrative=existing["narrative"],
                narrative_status=existing["narrative_status"],
                llm_run_id=existing["llm_run_id"],
            )

        # 1. Compute DayFacts
        facts = compute_day_facts(
            employee_id=employee_id,
            day=day_date,
            tz=tz,
            conn=self.conn,
        )

        # 2. Check consent and narrative generation
        has_consent = self.check_active_consent(employee_id)
        narrative_text: Optional[str] = None
        narrative_status: str = "disabled"
        llm_run_id: Optional[UUID] = None

        if not include_narrative:
            narrative_status = "disabled"
        elif not has_consent:
            narrative_status = "disabled"
            logger.info("Employee %s has no active consent; generating facts-only report", employee_id)
        elif not self.settings.narrative_enabled:
            narrative_status = "disabled"
        else:
            # Check daily LLM call cap per employee (e.g. max 5 runs per day)
            runs_today = self.report_repo.count_llm_runs_today(employee_id, day_date)
            max_daily_runs = getattr(self.settings, "daily_llm_cap_per_employee", 5)
            if runs_today >= max_daily_runs:
                logger.warning(
                    "Employee %s hit daily LLM cap (%d/%d runs); falling back to facts-only",
                    employee_id, runs_today, max_daily_runs
                )
                narrative_status = "disabled"
            else:
                try:
                    res = self.narrative_service.generate(
                        facts,
                        employee_id=employee_id,
                        day=day_date,
                    )
                    llm_run_id = res.llm_run_id
                    if res.status == "ok":
                        narrative_text = res.narrative
                        narrative_status = "ok"
                    elif res.status == "invalid":
                        narrative_status = "skipped_invalid"
                    elif res.status == "failed":
                        narrative_status = "failed"
                    else:
                        narrative_status = "disabled"
                except Exception as e:
                    logger.error("Error generating narrative for employee %s: %s", employee_id, e)
                    narrative_status = "failed"

        # 3. Render Markdown
        container_lbl = getattr(self.settings, "container_label", "project")
        report_md = render_report(
            facts=facts,
            narrative=narrative_text,
            container_label=container_lbl,
        )

        # 4. Upsert into daily_reports
        import uuid
        report_id = existing["id"] if existing else uuid.uuid4()
        upserted = self.report_repo.upsert_report(
            id=report_id,
            employee_id=employee_id,
            day=day_date,
            facts=facts.model_dump(),
            report_md=report_md,
            narrative=narrative_text,
            narrative_status=narrative_status,
            llm_run_id=llm_run_id,
        )

        return ReportGenerationResult(
            report_id=upserted["id"],
            employee_id=upserted["employee_id"],
            day=upserted["day"],
            report_md=upserted["report_md"],
            facts=facts,
            narrative=narrative_text,
            narrative_status=narrative_status,
            llm_run_id=llm_run_id,
        )
