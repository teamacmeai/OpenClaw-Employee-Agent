from datetime import datetime
from uuid import UUID

from psycopg import Connection
from psycopg.rows import dict_row


class UserCredentialsRepository:
    """Data access repository for user_credentials (staff password login)."""

    def __init__(self, conn: Connection) -> None:
        self.conn = conn

    def create(
        self,
        employee_id: UUID,
        username: str,
        password_hash: str,
        must_change_password: bool = True,
    ) -> dict:
        query = """
            INSERT INTO user_credentials (
                employee_id, username, password_hash, must_change_password
            )
            VALUES (%s, %s, %s, %s)
            RETURNING employee_id, username, password_hash, must_change_password,
                      failed_attempts, locked_until, password_changed_at,
                      last_login_at, disabled_at, created_at;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (employee_id, username, password_hash, must_change_password))
            return cur.fetchone()

    def get_by_username(self, username: str) -> dict | None:
        query = """
            SELECT uc.employee_id, uc.username, uc.password_hash, uc.must_change_password,
                   uc.failed_attempts, uc.locked_until, uc.password_changed_at,
                   uc.last_login_at, uc.disabled_at, uc.created_at,
                   e.display_name, e.access_role, e.status AS employee_status
            FROM user_credentials uc
            JOIN employees e ON e.id = uc.employee_id
            WHERE LOWER(uc.username) = LOWER(%s);
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (username,))
            return cur.fetchone()

    def get_by_employee_id(self, employee_id: UUID) -> dict | None:
        query = """
            SELECT employee_id, username, password_hash, must_change_password,
                   failed_attempts, locked_until, password_changed_at,
                   last_login_at, disabled_at, created_at
            FROM user_credentials
            WHERE employee_id = %s;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (employee_id,))
            return cur.fetchone()

    def list_staff(self) -> list[dict]:
        query = """
            SELECT uc.employee_id, uc.username, uc.must_change_password,
                   uc.failed_attempts, uc.locked_until, uc.password_changed_at,
                   uc.last_login_at, uc.disabled_at, uc.created_at,
                   e.display_name, e.access_role, e.status AS employee_status
            FROM user_credentials uc
            JOIN employees e ON e.id = uc.employee_id
            ORDER BY uc.created_at ASC;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query)
            return cur.fetchall()

    def record_failed_attempt(
        self,
        employee_id: UUID,
        max_attempts: int = 5,
        lock_minutes: int = 15,
    ) -> dict | None:
        query = """
            UPDATE user_credentials
            SET failed_attempts = failed_attempts + 1,
                locked_until = CASE
                    WHEN failed_attempts + 1 >= %s
                    THEN NOW() + (%s || ' minutes')::INTERVAL
                    ELSE locked_until
                END
            WHERE employee_id = %s
            RETURNING employee_id, failed_attempts, locked_until;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (max_attempts, str(lock_minutes), employee_id))
            return cur.fetchone()

    def record_login_success(self, employee_id: UUID) -> None:
        query = """
            UPDATE user_credentials
            SET failed_attempts = 0,
                locked_until = NULL,
                last_login_at = NOW()
            WHERE employee_id = %s;
        """
        with self.conn.cursor() as cur:
            cur.execute(query, (employee_id,))

    def set_password(
        self,
        employee_id: UUID,
        password_hash: str,
        must_change_password: bool,
    ) -> dict | None:
        query = """
            UPDATE user_credentials
            SET password_hash = %s,
                must_change_password = %s,
                failed_attempts = 0,
                locked_until = NULL,
                password_changed_at = NOW()
            WHERE employee_id = %s
            RETURNING employee_id, username, must_change_password, password_changed_at;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (password_hash, must_change_password, employee_id))
            return cur.fetchone()

    def set_disabled(self, employee_id: UUID, disabled_at: datetime | None) -> dict | None:
        query = """
            UPDATE user_credentials
            SET disabled_at = %s
            WHERE employee_id = %s
            RETURNING employee_id, username, disabled_at;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (disabled_at, employee_id))
            return cur.fetchone()
