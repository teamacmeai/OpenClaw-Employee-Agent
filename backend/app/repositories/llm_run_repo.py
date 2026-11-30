from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from psycopg import Connection
from psycopg.rows import dict_row


class LLMRunRepository:
    """Repository for recording and querying llm_runs records."""

    def __init__(self, conn: Connection) -> None:
        self.conn = conn

    def record_run(
        self,
        *,
        employee_id: UUID,
        day: date,
        purpose: str,
        model: str,
        status: str,
        latency_ms: int = 0,
        load_ms: int = 0,
        prompt_tokens: Optional[int] = None,
        output_tokens: Optional[int] = None,
        error: Optional[str] = None,
        run_id: Optional[UUID] = None,
    ) -> UUID:
        """Insert a new LLM run record and return its UUID."""
        if run_id is None:
            run_id = uuid4()

        query = """
            INSERT INTO llm_runs (
                id, employee_id, day, purpose, model, status,
                latency_ms, load_ms, prompt_tokens, output_tokens, error
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                query,
                (
                    run_id,
                    employee_id,
                    day,
                    purpose,
                    model,
                    status,
                    latency_ms,
                    load_ms,
                    prompt_tokens,
                    output_tokens,
                    error,
                ),
            )
            row = cur.fetchone()
            assert row is not None
            return row["id"]

    def get_run(self, run_id: UUID) -> Optional[Dict[str, Any]]:
        """Retrieve an LLM run by its ID."""
        query = "SELECT * FROM llm_runs WHERE id = %s;"
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (run_id,))
            return cur.fetchone()

    def list_runs_for_employee(
        self, employee_id: UUID, day: Optional[date] = None
    ) -> List[Dict[str, Any]]:
        """List runs for an employee, optionally filtered by day."""
        if day is not None:
            query = (
                "SELECT * FROM llm_runs WHERE employee_id = %s AND day = %s ORDER BY created_at ASC;"
            )
            params = (employee_id, day)
        else:
            query = "SELECT * FROM llm_runs WHERE employee_id = %s ORDER BY created_at ASC;"
            params = (employee_id,)

        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, params)
            return cur.fetchall()
