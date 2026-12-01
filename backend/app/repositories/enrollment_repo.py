from datetime import datetime
from uuid import UUID

from psycopg import Connection
from psycopg.rows import dict_row


class EnrollmentRepository:
    """Data access repository for one-time enrollment codes."""

    def __init__(self, conn: Connection) -> None:
        self.conn = conn

    def create_code(
        self,
        id: UUID,
        code_hash: str,
        employee_id: UUID,
        kind: str,
        access_role: str,
        expires_at: datetime,
        created_by: UUID | None = None,
    ) -> dict:
        query = """
            INSERT INTO enrollment_codes (
                id, code_hash, employee_id, kind, access_role, created_by, expires_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id, employee_id, kind, access_role, created_by, created_at,
                      expires_at, used_at, workstation_id, failed_attempts;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                query,
                (id, code_hash, employee_id, kind, access_role, created_by, expires_at),
            )
            return cur.fetchone()

    def get_by_hash(self, code_hash: str) -> dict | None:
        query = """
            SELECT id, code_hash, employee_id, kind, access_role, created_by,
                   created_at, expires_at, used_at, workstation_id, failed_attempts
            FROM enrollment_codes
            WHERE code_hash = %s;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (code_hash,))
            return cur.fetchone()

    def increment_failed_attempts(self, code_id: UUID) -> int:
        query = """
            UPDATE enrollment_codes
            SET failed_attempts = failed_attempts + 1
            WHERE id = %s
            RETURNING failed_attempts;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (code_id,))
            row = cur.fetchone()
            return int(row["failed_attempts"]) if row else 0

    def mark_used(self, code_id: UUID, workstation_id: UUID | None = None) -> dict | None:
        query = """
            UPDATE enrollment_codes
            SET used_at = NOW(), workstation_id = %s
            WHERE id = %s AND used_at IS NULL
            RETURNING id, employee_id, kind, access_role, used_at, workstation_id;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (workstation_id, code_id))
            return cur.fetchone()
