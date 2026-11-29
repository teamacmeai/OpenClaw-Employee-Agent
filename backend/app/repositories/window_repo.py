import json
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from psycopg import Connection
from psycopg.rows import dict_row


class WindowRepository:
    """Data access repository for activity_windows and event windowing."""

    def __init__(self, conn: Connection) -> None:
        self.conn = conn

    def try_advisory_lock(self, lock_key: int) -> bool:
        """Try to acquire a session-level Postgres advisory lock (non-blocking)."""
        query = "SELECT pg_try_advisory_lock(%s) AS acquired;"
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (lock_key,))
            res = cur.fetchone()
            return bool(res["acquired"]) if res else False

    def release_advisory_lock(self, lock_key: int) -> bool:
        """Release session-level advisory lock."""
        query = "SELECT pg_advisory_unlock(%s) AS released;"
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (lock_key,))
            res = cur.fetchone()
            return bool(res["released"]) if res else False

    def get_events_for_employee(
        self,
        employee_id: UUID,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        include_late: bool = False,
    ) -> List[Dict[str, Any]]:
        """Fetch canonical activity events for an employee ordered by occurred_at."""
        conditions = ["employee_id = %s"]
        params: List[Any] = [employee_id]

        if not include_late:
            conditions.append("late = FALSE")

        if start_time is not None:
            conditions.append("occurred_at >= %s")
            params.append(start_time)

        if end_time is not None:
            conditions.append("occurred_at < %s")
            params.append(end_time)

        where_clause = " AND ".join(conditions)
        query = f"""
            SELECT id, ingest_batch_id, employee_id, source_type, source_name,
                   event_kind, occurred_at, duration_seconds, subject, container,
                   metrics, attributes, late
            FROM activity_events
            WHERE {where_clause}
            ORDER BY occurred_at ASC;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, tuple(params))
            return cur.fetchall()

    def get_distinct_employees_with_events(self) -> List[UUID]:
        """Fetch IDs of all employees with stored activity events."""
        query = "SELECT DISTINCT employee_id FROM activity_events;"
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query)
            return [row["employee_id"] for row in cur.fetchall()]

    def get_window(
        self, employee_id: UUID, window_start: datetime
    ) -> Optional[Dict[str, Any]]:
        query = """
            SELECT id, employee_id, window_start, window_end, active_seconds,
                   idle_seconds, items, status, created_at
            FROM activity_windows
            WHERE employee_id = %s AND window_start = %s;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (employee_id, window_start))
            return cur.fetchone()

    def list_windows(
        self,
        employee_id: UUID,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        conditions = ["employee_id = %s"]
        params: List[Any] = [employee_id]

        if start_time is not None:
            conditions.append("window_start >= %s")
            params.append(start_time)
        if end_time is not None:
            conditions.append("window_start < %s")
            params.append(end_time)

        where_clause = " AND ".join(conditions)
        query = f"""
            SELECT id, employee_id, window_start, window_end, active_seconds,
                   idle_seconds, items, status, created_at
            FROM activity_windows
            WHERE {where_clause}
            ORDER BY window_start ASC;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, tuple(params))
            return cur.fetchall()

    def upsert_window(
        self,
        id: UUID,
        employee_id: UUID,
        window_start: datetime,
        window_end: datetime,
        active_seconds: float,
        idle_seconds: float,
        items: List[Dict[str, Any]],
        status: str = "ready",
    ) -> Dict[str, Any]:
        """Insert or update activity window on conflict."""
        query = """
            INSERT INTO activity_windows (
                id, employee_id, window_start, window_end, active_seconds,
                idle_seconds, items, status, created_at
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s::jsonb, %s, NOW()
            )
            ON CONFLICT (employee_id, window_start) DO UPDATE SET
                window_end = EXCLUDED.window_end,
                active_seconds = EXCLUDED.active_seconds,
                idle_seconds = EXCLUDED.idle_seconds,
                items = EXCLUDED.items,
                status = EXCLUDED.status
            RETURNING id, employee_id, window_start, window_end, active_seconds,
                      idle_seconds, items, status, created_at;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                query,
                (
                    id,
                    employee_id,
                    window_start,
                    window_end,
                    active_seconds,
                    idle_seconds,
                    json.dumps(items),
                    status,
                ),
            )
            return cur.fetchone()

    def get_max_finalised_window_end(self, employee_id: UUID) -> Optional[datetime]:
        """Get the latest window_end among finalised windows for this employee."""
        query = """
            SELECT MAX(window_end) AS max_end
            FROM activity_windows
            WHERE employee_id = %s AND status = 'finalised';
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (employee_id,))
            res = cur.fetchone()
            return res["max_end"] if res else None

    def mark_late_events(
        self, employee_id: UUID, cutoff: datetime
    ) -> int:
        """Mark events occurring before a finalised window cutoff as late."""
        query = """
            UPDATE activity_events
            SET late = TRUE
            WHERE employee_id = %s AND occurred_at < %s AND late = FALSE;
        """
        with self.conn.cursor() as cur:
            cur.execute(query, (employee_id, cutoff))
            return cur.rowcount
