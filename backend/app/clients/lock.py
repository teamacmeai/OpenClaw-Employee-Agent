from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from typing import Generator, Optional

from psycopg import Connection
from psycopg.rows import dict_row

from app.clients.ollama import LLMBusyError

# Constant advisory lock key for Ollama single-execution serialization
OLLAMA_ADVISORY_LOCK_KEY = 998_877_665

# In-process lock shared by threads in this runtime process
_PROCESS_LOCK = threading.Lock()


@contextmanager
def acquire_llm_lock(
    conn: Optional[Connection] = None,
    timeout_seconds: float = 60.0,
    poll_interval: float = 0.5,
) -> Generator[None, None, None]:
    """Acquire both an in-process Lock and an optional DB advisory lock.

    Guarantees 'one LLM call at a time' across threads and across database-connected workers.
    Raises LLMBusyError if the lock cannot be acquired within timeout_seconds.
    """
    deadline = time.time() + timeout_seconds

    # 1. Acquire in-process lock with timeout
    acquired_thread = _PROCESS_LOCK.acquire(timeout=timeout_seconds)
    if not acquired_thread:
        raise LLMBusyError(f"LLM is busy: could not acquire process lock within {timeout_seconds}s")

    acquired_db = False
    try:
        # 2. Acquire DB advisory lock if connection is provided
        if conn is not None:
            while time.time() < deadline:
                try:
                    with conn.cursor(row_factory=dict_row) as cur:
                        cur.execute(
                            "SELECT pg_try_advisory_lock(%s) AS acquired;",
                            (OLLAMA_ADVISORY_LOCK_KEY,),
                        )
                        res = cur.fetchone()
                        if res and res["acquired"]:
                            acquired_db = True
                            break
                except Exception as e:
                    raise LLMBusyError(f"Error querying advisory lock: {e}") from e

                time.sleep(poll_interval)

            if not acquired_db:
                raise LLMBusyError(
                    f"LLM is busy: could not acquire database advisory lock within {timeout_seconds}s"
                )

        yield
    finally:
        if acquired_db and conn is not None:
            try:
                with conn.cursor(row_factory=dict_row) as cur:
                    cur.execute(
                        "SELECT pg_advisory_unlock(%s) AS released;",
                        (OLLAMA_ADVISORY_LOCK_KEY,),
                    )
            except Exception:
                pass
        _PROCESS_LOCK.release()
