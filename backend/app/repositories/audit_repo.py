from datetime import datetime
from uuid import UUID

from psycopg import Connection
from psycopg.rows import dict_row


class AuditLogRepository:
    """Data access repository for audit_log table."""

    def __init__(self, conn: Connection) -> None:
        self.conn = conn

    def log(
        self,
        id: UUID,
        actor_employee_id: UUID,
        action: str,
        resource: str,
        target_employee_id: UUID | None = None,
        occurred_at: datetime | None = None,
    ) -> dict:
        query = """
            INSERT INTO audit_log (id, actor_employee_id, action, target_employee_id, resource, occurred_at)
            VALUES (%s, %s, %s, %s, %s, COALESCE(%s, NOW()))
            RETURNING id, actor_employee_id, action, target_employee_id, resource, occurred_at;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                query,
                (id, actor_employee_id, action, target_employee_id, resource, occurred_at),
            )
            return cur.fetchone()

    def list_logs(
        self,
        actor_employee_id: UUID | None = None,
        target_employee_id: UUID | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        conditions = []
        params = []

        if actor_employee_id is not None:
            conditions.append("actor_employee_id = %s")
            params.append(actor_employee_id)
        if target_employee_id is not None:
            conditions.append("target_employee_id = %s")
            params.append(target_employee_id)

        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        query = f"""
            SELECT id, actor_employee_id, action, target_employee_id, resource, occurred_at
            FROM audit_log
            {where_clause}
            ORDER BY occurred_at DESC
            LIMIT %s OFFSET %s;
        """
        params.extend([limit, offset])

        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, tuple(params))
            return cur.fetchall()
