from datetime import datetime
from uuid import UUID

from psycopg import Connection
from psycopg.rows import dict_row


class WorkstationRepository:
    """Data access repository for workstations."""

    def __init__(self, conn: Connection) -> None:
        self.conn = conn

    def create(
        self,
        id: UUID,
        employee_id: UUID,
        name: str,
        created_at: datetime | None = None,
        hostname: str | None = None,
        os: str | None = None,
        collector_version: str | None = None,
    ) -> dict:
        query = """
            INSERT INTO workstations (
                id, employee_id, name, created_at, hostname, os, collector_version
            )
            VALUES (%s, %s, %s, COALESCE(%s, NOW()), %s, %s, %s)
            RETURNING id, employee_id, name, created_at, revoked_at,
                      hostname, os, collector_version, last_seen_at, last_batch_at;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                query,
                (id, employee_id, name, created_at, hostname, os, collector_version),
            )
            return cur.fetchone()

    def get_by_id(self, id: UUID) -> dict | None:
        query = """
            SELECT id, employee_id, name, created_at, revoked_at
            FROM workstations
            WHERE id = %s;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (id,))
            return cur.fetchone()

    def list_by_employee_id(self, employee_id: UUID) -> list[dict]:
        query = """
            SELECT id, employee_id, name, created_at, revoked_at
            FROM workstations
            WHERE employee_id = %s
            ORDER BY created_at DESC;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (employee_id,))
            return cur.fetchall()

    def list_all(self, limit: int = 100, offset: int = 0) -> list[dict]:
        query = """
            SELECT id, employee_id, name, created_at, revoked_at
            FROM workstations
            ORDER BY created_at DESC
            LIMIT %s OFFSET %s;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (limit, offset))
            return cur.fetchall()

    def revoke(self, id: UUID, revoked_at: datetime | None = None) -> dict | None:
        """Revoke a workstation and its active device tokens."""
        query = """
            UPDATE workstations
            SET revoked_at = COALESCE(%s, NOW())
            WHERE id = %s
            RETURNING id, employee_id, name, created_at, revoked_at,
                      hostname, os, collector_version, last_seen_at, last_batch_at;
        """
        revoke_tokens_q = """
            UPDATE api_tokens
            SET revoked_at = COALESCE(%s, NOW())
            WHERE workstation_id = %s AND revoked_at IS NULL;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (revoked_at, id))
            row = cur.fetchone()
            if row is not None:
                cur.execute(revoke_tokens_q, (revoked_at, id))
            return row

    def update_status(self, id: UUID, collector_version: str | None = None) -> dict | None:
        query = """
            UPDATE workstations
            SET last_seen_at = NOW(),
                collector_version = COALESCE(%s, collector_version)
            WHERE id = %s
            RETURNING id, employee_id, name, hostname, os, collector_version,
                      last_seen_at, last_batch_at, revoked_at;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (collector_version, id))
            return cur.fetchone()

    def update_last_batch_at(self, id: UUID) -> None:
        query = """
            UPDATE workstations
            SET last_batch_at = NOW()
            WHERE id = %s;
        """
        with self.conn.cursor() as cur:
            cur.execute(query, (id,))

    def list_computers(self, employee_id: UUID | None = None) -> list[dict]:
        """List workstations with 24h event counts, optionally filtered by employee_id."""
        where_clause = "WHERE w.employee_id = %s" if employee_id is not None else ""
        query = f"""
            SELECT
                w.id,
                w.employee_id,
                e.display_name AS employee_name,
                e.external_ref AS employee_email,
                w.name,
                w.hostname,
                w.os,
                w.collector_version,
                w.created_at,
                w.last_seen_at,
                w.last_batch_at,
                w.revoked_at,
                COALESCE(ev.events_24h, 0) AS events_24h
            FROM workstations w
            JOIN employees e ON e.id = w.employee_id
            LEFT JOIN (
                SELECT workstation_id, COALESCE(SUM(event_count), 0)::int AS events_24h
                FROM ingest_batches
                WHERE received_at >= NOW() - INTERVAL '24 hours'
                GROUP BY workstation_id
            ) ev ON ev.workstation_id = w.id
            {where_clause}
            ORDER BY w.created_at DESC;
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            if employee_id is not None:
                cur.execute(query, (employee_id,))
            else:
                cur.execute(query)
            return cur.fetchall()
