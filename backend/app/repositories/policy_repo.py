import json
from uuid import UUID

from psycopg import Connection
from psycopg.rows import dict_row


class PolicyRepository:
    """Data access repository for versioned org_policy."""

    def __init__(self, conn: Connection) -> None:
        self.conn = conn

    def get_latest(self) -> dict | None:
        query = """
            SELECT id, version, policy, updated_by, created_at
            FROM org_policy
            ORDER BY version DESC
            LIMIT 1;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query)
            return cur.fetchone()

    def insert_version(
        self,
        id: UUID,
        version: int,
        policy: dict,
        updated_by: UUID | None = None,
    ) -> dict:
        query = """
            INSERT INTO org_policy (id, version, policy, updated_by)
            VALUES (%s, %s, %s::jsonb, %s)
            RETURNING id, version, policy, updated_by, created_at;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (id, version, json.dumps(policy), updated_by))
            return cur.fetchone()
