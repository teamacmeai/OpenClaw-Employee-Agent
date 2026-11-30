from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import List, Optional
from uuid import UUID
from zoneinfo import ZoneInfo

from psycopg import Connection

from app.clients.ollama import LLMClient
from app.config import Settings, get_settings
from app.db.pool import connection
from app.repositories.window_repo import WindowRepository
from app.services.report_service import ReportService
from app.workers.processor import ProcessorWorker

logger = logging.getLogger(__name__)


class WorkerScheduler:
    """Orchestrates periodic window processing, heartbeats, EOD reports, and late regenerations."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        client: Optional[LLMClient] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.client = client
        self.processor = ProcessorWorker()

    def get_tz(self) -> ZoneInfo:
        try:
            return ZoneInfo(self.settings.eod_timezone)
        except Exception:
            return ZoneInfo("Asia/Dhaka")

    def get_employees_with_activity(
        self,
        conn: Connection,
        day: date,
        tz_name: str,
    ) -> List[UUID]:
        """Fetch distinct employee IDs with events on the given local calendar date."""
        zone = ZoneInfo(tz_name)
        start_dt = datetime.combine(day, datetime.min.time(), tzinfo=zone)
        end_dt = datetime.combine(day, datetime.max.time(), tzinfo=zone)

        query = """
            SELECT DISTINCT employee_id
            FROM activity_events
            WHERE occurred_at >= %s AND occurred_at <= %s;
        """
        with conn.cursor() as cur:
            cur.execute(query, (start_dt, end_dt))
            return [row[0] for row in cur.fetchall()]

    def run_windows_pass(self) -> int:
        """Run single window processing pass over all employees."""
        return self.processor.run_once()

    def run_heartbeat(
        self,
        target_day: Optional[date] = None,
        target_employee: Optional[UUID] = None,
    ) -> int:
        """Refresh facts-only reports for today (no LLM narrative)."""
        tz = self.get_tz()
        now_local = datetime.now(tz)
        day = target_day or now_local.date()

        count = 0
        with connection() as conn:
            service = ReportService(conn, client=self.client, settings=self.settings)
            employees = (
                [target_employee]
                if target_employee
                else self.get_employees_with_activity(conn, day, tz.key)
            )

            for emp_id in employees:
                try:
                    logger.info("Heartbeat report: generating facts-only for employee %s on %s", emp_id, day)
                    service.generate(
                        employee_id=emp_id,
                        day=day,
                        tz=tz.key,
                        force=True,
                        include_narrative=False,
                    )
                    count += 1
                except Exception as e:
                    logger.error("Error in heartbeat report for employee %s: %s", emp_id, e)

        return count

    def run_eod(
        self,
        target_day: Optional[date] = None,
        target_employee: Optional[UUID] = None,
    ) -> int:
        """Generate final EOD report with narrative for every employee with activity, sequentially."""
        tz = self.get_tz()
        now_local = datetime.now(tz)
        day = target_day or now_local.date()

        count = 0
        with connection() as conn:
            service = ReportService(conn, client=self.client, settings=self.settings)
            employees = (
                [target_employee]
                if target_employee
                else self.get_employees_with_activity(conn, day, tz.key)
            )

            for emp_id in employees:
                try:
                    logger.info("EOD report: generating for employee %s on %s", emp_id, day)
                    service.generate(
                        employee_id=emp_id,
                        day=day,
                        tz=tz.key,
                        force=True,
                        include_narrative=True,
                    )
                    count += 1
                except Exception as e:
                    logger.error("Error in EOD report for employee %s: %s", emp_id, e)

        return count

    def run_late_regeneration(
        self,
        target_day: Optional[date] = None,
        target_employee: Optional[UUID] = None,
    ) -> int:
        """Regenerate yesterday's report (or target_day - 1) to incorporate late uploads."""
        tz = self.get_tz()
        now_local = datetime.now(tz)
        day = target_day or (now_local.date() - timedelta(days=1))

        count = 0
        with connection() as conn:
            service = ReportService(conn, client=self.client, settings=self.settings)
            employees = (
                [target_employee]
                if target_employee
                else self.get_employees_with_activity(conn, day, tz.key)
            )

            for emp_id in employees:
                try:
                    logger.info("Late regen report: regenerating for employee %s on %s", emp_id, day)
                    service.generate(
                        employee_id=emp_id,
                        day=day,
                        tz=tz.key,
                        force=True,
                        include_narrative=True,
                    )
                    count += 1
                except Exception as e:
                    logger.error("Error in late report regeneration for employee %s: %s", emp_id, e)

        return count
