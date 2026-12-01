from datetime import datetime, timedelta, timezone
import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4

from oc_collector.models import RawEvent


class SpoolStorage:
    """SQLite-backed event and batch spool with size-cap oldest-first eviction."""

    def __init__(
        self,
        db_path: Path | str,
        size_cap: int = 50000,
        sent_log_retention_days: int = 7,
        sent_log_cap: int = 10000,
    ) -> None:
        self.db_path = str(db_path)
        self.size_cap = max(1, size_cap)
        self.sent_log_retention_days = max(1, sent_log_retention_days)
        self.sent_log_cap = max(1, sent_log_cap)
        self._lock = threading.Lock()
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_db(self) -> None:
        with self._lock, self._get_connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT,
                    source_type TEXT NOT NULL,
                    source_name TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    batch_id TEXT DEFAULT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_events_batch_id ON events(batch_id);
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS batches (
                    batch_id TEXT PRIMARY KEY,
                    sent_at TEXT NOT NULL,
                    status TEXT NOT NULL, -- 'pending', 'sent'
                    retry_count INTEGER DEFAULT 0,
                    last_attempt_at TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS repo_state (
                    repo_path TEXT PRIMARY KEY,
                    last_commit_hash TEXT NOT NULL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS session_checkpoints (
                    session_id TEXT PRIMARY KEY,
                    start_time TEXT NOT NULL,
                    last_checkpoint_time TEXT NOT NULL,
                    active_seconds REAL NOT NULL DEFAULT 0.0,
                    idle_seconds REAL NOT NULL DEFAULT 0.0,
                    status TEXT NOT NULL DEFAULT 'open' -- 'open', 'closed'
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sent_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT,
                    source_type TEXT NOT NULL,
                    source_name TEXT NOT NULL,
                    event_kind TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    subject TEXT,
                    container TEXT,
                    sent_at TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_sent_log_sent_at ON sent_log(sent_at);
                """
            )
            conn.commit()

    def get_open_session_checkpoint(self) -> Optional[Dict[str, Any]]:
        """Fetch the most recent unclosed session checkpoint, if any."""
        with self._lock, self._get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT session_id, start_time, last_checkpoint_time, active_seconds, idle_seconds, status
                FROM session_checkpoints
                WHERE status = 'open'
                ORDER BY last_checkpoint_time DESC
                LIMIT 1;
                """
            )
            row = cursor.fetchone()
            if not row:
                return None
            return {
                "session_id": row[0],
                "start_time": row[1],
                "last_checkpoint_time": row[2],
                "active_seconds": float(row[3]),
                "idle_seconds": float(row[4]),
                "status": row[5],
            }

    def save_session_checkpoint(
        self,
        session_id: str,
        start_time: str,
        last_checkpoint_time: str,
        active_seconds: float,
        idle_seconds: float,
        status: str = "open",
    ) -> None:
        """Upsert a session checkpoint."""
        with self._lock, self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO session_checkpoints (
                    session_id, start_time, last_checkpoint_time, active_seconds, idle_seconds, status
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    last_checkpoint_time = excluded.last_checkpoint_time,
                    active_seconds = excluded.active_seconds,
                    idle_seconds = excluded.idle_seconds,
                    status = excluded.status;
                """,
                (session_id, start_time, last_checkpoint_time, active_seconds, idle_seconds, status),
            )
            conn.commit()

    def close_session_checkpoint(self, session_id: str, end_time: Optional[str] = None) -> None:
        """Mark a session checkpoint as closed."""
        with self._lock, self._get_connection() as conn:
            if end_time:
                conn.execute(
                    """
                    UPDATE session_checkpoints
                    SET status = 'closed', last_checkpoint_time = ?
                    WHERE session_id = ?;
                    """,
                    (end_time, session_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE session_checkpoints
                    SET status = 'closed'
                    WHERE session_id = ?;
                    """,
                    (session_id,),
                )
            conn.commit()

    def get_repo_last_hash(self, repo_path: str) -> Optional[str]:
        """Fetch the last seen commit hash for a repository."""
        with self._lock, self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT last_commit_hash FROM repo_state WHERE repo_path = ?;",
                (str(repo_path),),
            )
            row = cursor.fetchone()
            return row[0] if row else None

    def set_repo_last_hash(self, repo_path: str, commit_hash: str) -> None:
        """Record the last seen commit hash for a repository."""
        with self._lock, self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO repo_state (repo_path, last_commit_hash, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(repo_path) DO UPDATE SET
                    last_commit_hash = excluded.last_commit_hash,
                    updated_at = CURRENT_TIMESTAMP;
                """,
                (str(repo_path), str(commit_hash)),
            )
            conn.commit()

    def append_event(self, event: RawEvent) -> int:
        """Insert a single RawEvent atomically into the spool, enforcing size cap."""
        payload_json = json.dumps(event.payload)
        event_id = str(event.payload.get("event_id") or uuid4())

        with self._lock, self._get_connection() as conn:
            # Check size cap and evict oldest unbatched events if needed
            cursor = conn.execute("SELECT COUNT(*) FROM events WHERE batch_id IS NULL;")
            count = cursor.fetchone()[0]

            if count >= self.size_cap:
                excess = count - self.size_cap + 1
                conn.execute(
                    """
                    DELETE FROM events WHERE id IN (
                        SELECT id FROM events WHERE batch_id IS NULL ORDER BY id ASC LIMIT ?
                    );
                    """,
                    (excess,),
                )

            cursor = conn.execute(
                """
                INSERT INTO events (event_id, source_type, source_name, payload)
                VALUES (?, ?, ?, ?);
                """,
                (event_id, event.source_type, event.source_name, payload_json),
            )
            inserted_id = cursor.lastrowid or 0
            conn.commit()
            return inserted_id

    def count_unbatched_events(self) -> int:
        with self._lock, self._get_connection() as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM events WHERE batch_id IS NULL;")
            return cursor.fetchone()[0]

    def count_total_events(self) -> int:
        with self._lock, self._get_connection() as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM events;")
            return cursor.fetchone()[0]

    def count_pending_batches(self) -> int:
        with self._lock, self._get_connection() as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM batches WHERE status = 'pending';")
            return cursor.fetchone()[0]

    def get_oldest_pending_batch(self) -> Optional[Tuple[str, str, int, List[RawEvent]]]:
        """Returns (batch_id, sent_at, retry_count, events) for the oldest pending batch."""
        with self._lock, self._get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT batch_id, sent_at, retry_count
                FROM batches
                WHERE status = 'pending'
                ORDER BY created_at ASC, rowid ASC
                LIMIT 1;
                """
            )
            row = cursor.fetchone()
            if not row:
                return None
            batch_id, sent_at, retry_count = row

            ev_cursor = conn.execute(
                """
                SELECT source_type, source_name, payload
                FROM events
                WHERE batch_id = ?
                ORDER BY id ASC;
                """,
                (batch_id,),
            )
            raw_events: List[RawEvent] = []
            for st, sn, payload_str in ev_cursor.fetchall():
                raw_events.append(
                    RawEvent(
                        source_type=st,
                        source_name=sn,
                        payload=json.loads(payload_str),
                    )
                )
            return (batch_id, sent_at, retry_count, raw_events)

    def create_batch(self, batch_id: str, sent_at_str: str, max_events: int = 500) -> Optional[List[RawEvent]]:
        """Assign up to max_events unbatched events to batch_id atomically and insert pending batch row."""
        with self._lock, self._get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT id, source_type, source_name, payload
                FROM events
                WHERE batch_id IS NULL
                ORDER BY id ASC
                LIMIT ?;
                """,
                (max_events,),
            )
            rows = cursor.fetchall()
            if not rows:
                return None

            event_ids = [r[0] for r in rows]
            placeholders = ",".join("?" for _ in event_ids)
            conn.execute(
                f"UPDATE events SET batch_id = ? WHERE id IN ({placeholders});",
                [batch_id] + event_ids,
            )

            conn.execute(
                """
                INSERT INTO batches (batch_id, sent_at, status, retry_count)
                VALUES (?, ?, 'pending', 0);
                """,
                (batch_id, sent_at_str),
            )
            conn.commit()

            raw_events: List[RawEvent] = []
            for _, st, sn, payload_str in rows:
                raw_events.append(
                    RawEvent(
                        source_type=st,
                        source_name=sn,
                        payload=json.loads(payload_str),
                    )
                )
            return raw_events

    def mark_batch_sent(self, batch_id: str) -> None:
        """Mark batch as sent, record events in sent_log, and prune them from the spool."""
        now_iso = datetime.now(timezone.utc).isoformat()
        cutoff_iso = (datetime.now(timezone.utc) - timedelta(days=self.sent_log_retention_days)).isoformat()
        with self._lock, self._get_connection() as conn:
            rows = conn.execute(
                "SELECT event_id, source_type, source_name, payload FROM events WHERE batch_id = ?;",
                (batch_id,),
            ).fetchall()
            for ev_id, st, sn, payload_str in rows:
                payload = json.loads(payload_str)
                conn.execute(
                    """
                    INSERT INTO sent_log (
                        event_id, source_type, source_name, event_kind, occurred_at, subject, container, sent_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        ev_id or payload.get("event_id"),
                        st,
                        sn,
                        payload.get("event_kind", ""),
                        payload.get("occurred_at", now_iso),
                        payload.get("subject"),
                        payload.get("container"),
                        now_iso,
                    ),
                )
            conn.execute("UPDATE batches SET status = 'sent' WHERE batch_id = ?;", (batch_id,))
            conn.execute("DELETE FROM events WHERE batch_id = ?;", (batch_id,))
            conn.execute("DELETE FROM sent_log WHERE sent_at < ?;", (cutoff_iso,))
            conn.execute(
                """
                DELETE FROM sent_log
                WHERE id NOT IN (
                    SELECT id FROM sent_log ORDER BY id DESC LIMIT ?
                );
                """,
                (self.sent_log_cap,),
            )
            conn.commit()

    def count_sent_log(self) -> int:
        with self._lock, self._get_connection() as conn:
            row = conn.execute("SELECT COUNT(*) FROM sent_log;").fetchone()
            return int(row[0]) if row else 0

    def query_events(
        self,
        state: str = "pending",
        kind: Optional[str] = None,
        limit: int = 50,
        cursor: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Query pending or sent events with optional event_kind filter and keyset cursor."""
        limit = max(1, min(limit, 200))
        with self._lock, self._get_connection() as conn:
            items: List[Dict[str, Any]] = []
            if state == "sent":
                sql = "SELECT id, event_id, source_type, source_name, event_kind, occurred_at, subject, container, sent_at FROM sent_log WHERE 1=1"
                params: List[Any] = []
                if kind:
                    sql += " AND event_kind = ?"
                    params.append(kind)
                if cursor is not None:
                    sql += " AND id < ?"
                    params.append(cursor)
                sql += " ORDER BY id DESC LIMIT ?;"
                params.append(limit + 1)
                rows = conn.execute(sql, params).fetchall()
                has_more = len(rows) > limit
                for r in rows[:limit]:
                    items.append(
                        {
                            "id": r[0],
                            "event_id": r[1],
                            "source_type": r[2],
                            "source_name": r[3],
                            "event_kind": r[4],
                            "occurred_at": r[5],
                            "subject": r[6],
                            "container": r[7],
                            "sent_at": r[8],
                            "state": "sent",
                        }
                    )
            else:
                sql = "SELECT id, event_id, source_type, source_name, payload, created_at FROM events WHERE 1=1"
                params = []
                if cursor is not None:
                    sql += " AND id < ?"
                    params.append(cursor)
                sql += " ORDER BY id DESC;"
                rows = conn.execute(sql, params).fetchall()
                for r in rows:
                    payload = json.loads(r[4])
                    ev_kind = payload.get("event_kind", "")
                    if kind and ev_kind != kind:
                        continue
                    items.append(
                        {
                            "id": r[0],
                            "event_id": r[1] or payload.get("event_id"),
                            "source_type": r[2],
                            "source_name": r[3],
                            "event_kind": ev_kind,
                            "occurred_at": payload.get("occurred_at"),
                            "subject": payload.get("subject"),
                            "container": payload.get("container"),
                            "created_at": r[5],
                            "state": "pending",
                        }
                    )
                    if len(items) > limit:
                        break
                has_more = len(items) > limit
                items = items[:limit]

            next_cursor = items[-1]["id"] if (has_more and items) else None
            return {"events": items, "next_cursor": next_cursor}

    def record_batch_retry(self, batch_id: str) -> None:
        with self._lock, self._get_connection() as conn:
            conn.execute(
                """
                UPDATE batches
                SET retry_count = retry_count + 1, last_attempt_at = CURRENT_TIMESTAMP
                WHERE batch_id = ?;
                """,
                (batch_id,),
            )
            conn.commit()

    def get_preview_events(self, limit: int = 50) -> List[RawEvent]:
        """Fetch oldest events for preview."""
        with self._lock, self._get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT source_type, source_name, payload
                FROM events
                ORDER BY id ASC
                LIMIT ?;
                """,
                (limit,),
            )
            rows = cursor.fetchall()
            result: List[RawEvent] = []
            for st, sn, payload_str in rows:
                result.append(
                    RawEvent(
                        source_type=st,
                        source_name=sn,
                        payload=json.loads(payload_str),
                    )
                )
            return result
