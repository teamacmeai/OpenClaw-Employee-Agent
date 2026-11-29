import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4

from oc_collector.models import RawEvent


class SpoolStorage:
    """SQLite-backed event and batch spool with size-cap oldest-first eviction."""

    def __init__(self, db_path: Path | str, size_cap: int = 50000) -> None:
        self.db_path = str(db_path)
        self.size_cap = max(1, size_cap)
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
        """Mark batch as sent and prune its events from the spool."""
        with self._lock, self._get_connection() as conn:
            conn.execute("UPDATE batches SET status = 'sent' WHERE batch_id = ?;", (batch_id,))
            conn.execute("DELETE FROM events WHERE batch_id = ?;", (batch_id,))
            conn.commit()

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
