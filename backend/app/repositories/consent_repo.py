from uuid import UUID, uuid4

from psycopg import Connection
from psycopg.rows import dict_row


class ConsentRepository:
    """Data access repository for employee consent records."""

    def __init__(self, conn: Connection) -> None:
        self.conn = conn

    def has_active_consent(self, employee_id: UUID, scope: str = "activity_capture") -> bool:
        query = """
            SELECT 1
            FROM consents
            WHERE employee_id = %s
              AND scope = %s
              AND withdrawn_at IS NULL
            LIMIT 1;
        """
        with self.conn.cursor() as cur:
            cur.execute(query, (employee_id, scope))
            return cur.fetchone() is not None

    def grant(self, employee_id: UUID, scope: str, notice_version: str) -> dict:
        """Grant consent for a scope, withdrawing any prior active record for that scope."""
        withdraw_q = """
            UPDATE consents
            SET withdrawn_at = NOW()
            WHERE employee_id = %s AND scope = %s AND withdrawn_at IS NULL;
        """
        insert_q = """
            INSERT INTO consents (id, employee_id, scope, notice_version)
            VALUES (%s, %s, %s, %s)
            RETURNING id, employee_id, scope, notice_version, granted_at, withdrawn_at;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(withdraw_q, (employee_id, scope))
            cur.execute(insert_q, (uuid4(), employee_id, scope, notice_version))
            return cur.fetchone()

    def withdraw(self, employee_id: UUID, scope: str) -> dict | None:
        query = """
            UPDATE consents
            SET withdrawn_at = NOW()
            WHERE employee_id = %s AND scope = %s AND withdrawn_at IS NULL
            RETURNING id, employee_id, scope, notice_version, granted_at, withdrawn_at;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (employee_id, scope))
            return cur.fetchone()

    def list_for_employee(self, employee_id: UUID) -> list[dict]:
        query = """
            SELECT id, employee_id, scope, notice_version, granted_at, withdrawn_at
            FROM consents
            WHERE employee_id = %s
            ORDER BY granted_at DESC;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (employee_id,))
            return cur.fetchall()
