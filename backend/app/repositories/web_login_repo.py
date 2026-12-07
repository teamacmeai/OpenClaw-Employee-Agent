from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg import Connection


class WebLoginRepository:
    """Data access for single-use web_login_codes."""

    def __init__(self, conn: Connection) -> None:
        self.conn = conn

    def create(
        self,
        *,
        id: UUID,
        code_hash: str,
        employee_id: UUID,
        expires_at: datetime,
    ) -> dict[str, Any]:
        with self.conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO web_login_codes (id, code_hash, employee_id, expires_at)
                VALUES (%s, %s, %s, %s)
                RETURNING id, code_hash, employee_id, created_at, expires_at, used_at
                """,
                (id, code_hash, employee_id, expires_at),
            )
            row = cur.fetchone()
        return self._row_to_dict(row)  # type: ignore[arg-type]

    def get_by_hash(self, code_hash: str) -> dict[str, Any] | None:
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, code_hash, employee_id, created_at, expires_at, used_at
                FROM web_login_codes
                WHERE code_hash = %s
                """,
                (code_hash,),
            )
            row = cur.fetchone()
        return self._row_to_dict(row) if row else None

    def mark_used(self, code_id: UUID, used_at: datetime) -> bool:
        with self.conn.cursor() as cur:
            cur.execute(
                """
                UPDATE web_login_codes
                SET used_at = %s
                WHERE id = %s AND used_at IS NULL
                """,
                (used_at, code_id),
            )
            return cur.rowcount == 1

    @staticmethod
    def _row_to_dict(row: tuple[Any, ...]) -> dict[str, Any]:
        return {
            "id": row[0],
            "code_hash": row[1],
            "employee_id": row[2],
            "created_at": row[3],
            "expires_at": row[4],
            "used_at": row[5],
        }
