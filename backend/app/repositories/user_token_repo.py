from datetime import datetime
from uuid import UUID

from psycopg import Connection
from psycopg.rows import dict_row


class UserTokenRepository:
    """Data access repository for user_tokens."""

    def __init__(self, conn: Connection) -> None:
        self.conn = conn

    def create(
        self,
        id: UUID,
        employee_id: UUID,
        prefix: str,
        token_hash: str,
        expires_at: datetime | None = None,
        created_at: datetime | None = None,
    ) -> dict:
        query = """
            INSERT INTO user_tokens (id, employee_id, prefix, token_hash, expires_at, created_at)
            VALUES (%s, %s, %s, %s, %s, COALESCE(%s, NOW()))
            RETURNING id, employee_id, prefix, token_hash, expires_at, revoked_at, last_used_at, created_at;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                query,
                (id, employee_id, prefix, token_hash, expires_at, created_at),
            )
            return cur.fetchone()

    def get_by_id(self, id: UUID) -> dict | None:
        query = """
            SELECT id, employee_id, prefix, token_hash, expires_at, revoked_at, last_used_at, created_at
            FROM user_tokens
            WHERE id = %s;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (id,))
            return cur.fetchone()

    def get_by_hash(self, token_hash: str) -> dict | None:
        query = """
            SELECT id, employee_id, prefix, token_hash, expires_at, revoked_at, last_used_at, created_at
            FROM user_tokens
            WHERE token_hash = %s;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (token_hash,))
            return cur.fetchone()

    def list_by_employee_id(self, employee_id: UUID) -> list[dict]:
        query = """
            SELECT id, employee_id, prefix, token_hash, expires_at, revoked_at, last_used_at, created_at
            FROM user_tokens
            WHERE employee_id = %s
            ORDER BY created_at DESC;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (employee_id,))
            return cur.fetchall()

    def revoke(self, id: UUID, revoked_at: datetime | None = None) -> dict | None:
        """Revoke a token by setting revoked_at timestamp."""
        query = """
            UPDATE user_tokens
            SET revoked_at = COALESCE(%s, NOW())
            WHERE id = %s
            RETURNING id, employee_id, prefix, token_hash, expires_at, revoked_at, last_used_at, created_at;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (revoked_at, id))
            return cur.fetchone()

    def update_last_used(self, id: UUID, last_used_at: datetime | None = None) -> dict | None:
        """Update last_used_at timestamp for a token."""
        query = """
            UPDATE user_tokens
            SET last_used_at = COALESCE(%s, NOW())
            WHERE id = %s
            RETURNING id, employee_id, prefix, token_hash, expires_at, revoked_at, last_used_at, created_at;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (last_used_at, id))
            return cur.fetchone()

    def revoke_all_for_employee(
        self,
        employee_id: UUID,
        exclude_token_id: UUID | None = None,
    ) -> int:
        """Revoke all active tokens for an employee, optionally excluding one token."""
        if exclude_token_id is not None:
            query = """
                UPDATE user_tokens
                SET revoked_at = NOW()
                WHERE employee_id = %s AND revoked_at IS NULL AND id <> %s;
            """
            params = (employee_id, exclude_token_id)
        else:
            query = """
                UPDATE user_tokens
                SET revoked_at = NOW()
                WHERE employee_id = %s AND revoked_at IS NULL;
            """
            params = (employee_id,)
        with self.conn.cursor() as cur:
            cur.execute(query, params)
            return cur.rowcount
