from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from psycopg import Connection
from psycopg.rows import dict_row


class DailyReportRepository:
    """Data access repository for daily_reports table."""

    def __init__(self, conn: Connection) -> None:
        self.conn = conn

    def upsert_report(
        self,
        id: UUID,
        employee_id: UUID,
        day: date,
        facts: Dict[str, Any],
        report_md: str,
        narrative: Optional[str],
        narrative_status: str,
        llm_run_id: Optional[UUID] = None,
        generated_at: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Insert or update daily report on (employee_id, day) conflict."""
        query = """
            INSERT INTO daily_reports (
                id, employee_id, day, facts, report_md, narrative,
                narrative_status, llm_run_id, generated_at
            ) VALUES (
                %s, %s, %s, %s::jsonb, %s, %s, %s, %s, COALESCE(%s, NOW())
            )
            ON CONFLICT (employee_id, day) DO UPDATE SET
                facts = EXCLUDED.facts,
                report_md = EXCLUDED.report_md,
                narrative = EXCLUDED.narrative,
                narrative_status = EXCLUDED.narrative_status,
                llm_run_id = EXCLUDED.llm_run_id,
                generated_at = EXCLUDED.generated_at
            RETURNING id, employee_id, day, facts, report_md, narrative,
                      narrative_status, llm_run_id, generated_at;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                query,
                (
                    id,
                    employee_id,
                    day,
                    json.dumps(facts),
                    report_md,
                    narrative,
                    narrative_status,
                    llm_run_id,
                    generated_at,
                ),
            )
            return cur.fetchone()

    def get_report(self, employee_id: UUID, day: date) -> Optional[Dict[str, Any]]:
        """Fetch report for employee on given day."""
        query = """
            SELECT id, employee_id, day, facts, report_md, narrative,
                   narrative_status, llm_run_id, generated_at
            FROM daily_reports
            WHERE employee_id = %s AND day = %s;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (employee_id, day))
            return cur.fetchone()

    def list_reports(
        self,
        employee_id: Optional[UUID] = None,
        day: Optional[date] = None,
        from_day: Optional[date] = None,
        to_day: Optional[date] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """List reports with optional filters."""
        conditions: List[str] = []
        params: List[Any] = []

        if employee_id is not None:
            conditions.append("employee_id = %s")
            params.append(employee_id)
        if day is not None:
            conditions.append("day = %s")
            params.append(day)
        if from_day is not None:
            conditions.append("day >= %s")
            params.append(from_day)
        if to_day is not None:
            conditions.append("day <= %s")
            params.append(to_day)

        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        query = f"""
            SELECT id, employee_id, day, facts, report_md, narrative,
                   narrative_status, llm_run_id, generated_at
            FROM daily_reports
            {where_clause}
            ORDER BY day DESC, generated_at DESC
            LIMIT %s OFFSET %s;
        """
        params.extend([limit, offset])
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, tuple(params))
            return cur.fetchall()

    def count_llm_runs_today(self, employee_id: UUID, day: date) -> int:
        """Count LLM attempts logged for this employee and day in llm_runs."""
        query = """
            SELECT COUNT(*) AS total
            FROM llm_runs
            WHERE employee_id = %s AND day = %s;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (employee_id, day))
            row = cur.fetchone()
            return int(row["total"]) if row else 0

    def count_reports(
        self,
        employee_id: Optional[UUID] = None,
        day: Optional[date] = None,
        from_day: Optional[date] = None,
        to_day: Optional[date] = None,
    ) -> int:
        """Count reports matching filter criteria."""
        conditions: List[str] = []
        params: List[Any] = []

        if employee_id is not None:
            conditions.append("employee_id = %s")
            params.append(employee_id)
        if day is not None:
            conditions.append("day = %s")
            params.append(day)
        if from_day is not None:
            conditions.append("day >= %s")
            params.append(from_day)
        if to_day is not None:
            conditions.append("day <= %s")
            params.append(to_day)

        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        query = f"SELECT COUNT(*) AS total FROM daily_reports {where_clause};"
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, tuple(params))
            row = cur.fetchone()
            return int(row["total"]) if row else 0
