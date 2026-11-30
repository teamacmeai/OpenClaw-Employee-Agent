from datetime import datetime, timezone
import logging
import threading
import time
from typing import Optional
from uuid import uuid4

from oc_collector.config import CollectorConfig
from oc_collector.models import build_raw_event
from oc_collector.platform.base import IdleProbe
from oc_collector.policy import is_within_working_hours
from oc_collector.sources.base import EmitFn, Source
from oc_collector.spool import SpoolStorage

logger = logging.getLogger("oc_collector.sources.session")


class SessionSource(Source):
    """Manages workstation session lifecycle.

    Emits session_start and session_end events.
    Maintains a checkpoint every 60 s with active_seconds and idle_seconds.
    Active seconds are sampling intervals not counted as idle.
    On start, recovers and closes any previously unclosed session from its last checkpoint.
    """

    def __init__(
        self,
        config: CollectorConfig,
        spool: SpoolStorage,
        idle_probe: IdleProbe,
        poll_interval_seconds: Optional[float] = None,
        checkpoint_interval_seconds: Optional[float] = None,
    ) -> None:
        self.config = config
        self.spool = spool
        self.idle_probe = idle_probe
        self.poll_interval = poll_interval_seconds or 5.0
        self.checkpoint_interval = checkpoint_interval_seconds or float(
            config.sampling_intervals.get("session_checkpoint", 60)
        )
        self._stop_event = threading.Event()
        self.current_session_id = f"sess-{uuid4().hex[:12]}"
        self.session_start_time: Optional[datetime] = None
        self.active_seconds: float = 0.0
        self.idle_seconds: float = 0.0

    @property
    def name(self) -> str:
        return "session"

    def recover_previous_session(self, emit: EmitFn) -> None:
        """Check for any unclosed session in spool and close it using its last checkpoint."""
        prev = self.spool.get_open_session_checkpoint()
        if not prev:
            return

        session_id = prev["session_id"]
        start_iso = prev["start_time"]
        last_cp_iso = prev["last_checkpoint_time"]
        active_secs = prev["active_seconds"]
        idle_secs = prev["idle_seconds"]

        logger.info(
            "Found unclosed session %s from checkpoint %s. Closing recovered session.",
            session_id,
            last_cp_iso,
        )

        try:
            t0 = datetime.fromisoformat(start_iso)
            t1 = datetime.fromisoformat(last_cp_iso)
            total_duration = max(0.0, (t1 - t0).total_seconds())
        except Exception:
            total_duration = active_secs + idle_secs

        # Emit recovered session_end event
        close_event = build_raw_event(
            event_kind="session_end",
            occurred_at=last_cp_iso,
            source_type="generic",
            source_name="session-tracker",
            duration_seconds=total_duration,
            metrics={
                "total_seconds": float(total_duration),
                "active_seconds": float(active_secs),
                "idle_seconds": float(idle_secs),
            },
            attributes={
                "session_id": session_id,
                "action": "recovered_close",
                "reason": "crash_or_shutdown_recovery",
            },
        )
        emit(close_event)
        self.spool.close_session_checkpoint(session_id, last_cp_iso)

    def start(self, emit: EmitFn) -> None:
        logger.info("Starting SessionSource (session_id=%s)", self.current_session_id)
        # 1. Crash/shutdown recovery for any abandoned session
        self.recover_previous_session(emit)

        # 2. Check working hours before emitting session_start
        now = datetime.now(timezone.utc)
        self.session_start_time = now
        start_iso = now.isoformat()

        if is_within_working_hours(self.config.working_hours, now):
            start_event = build_raw_event(
                event_kind="session_start",
                occurred_at=start_iso,
                source_type="generic",
                source_name="session-tracker",
                duration_seconds=0.0,
                attributes={
                    "session_id": self.current_session_id,
                    "action": "start",
                },
            )
            emit(start_event)

        # Record initial checkpoint
        self.spool.save_session_checkpoint(
            session_id=self.current_session_id,
            start_time=start_iso,
            last_checkpoint_time=start_iso,
            active_seconds=0.0,
            idle_seconds=0.0,
            status="open",
        )

        last_tick = time.monotonic()
        last_checkpoint_time = last_tick

        while not self._stop_event.is_set():
            time.sleep(self.poll_interval)
            current_tick = time.monotonic()
            elapsed = max(0.0, current_tick - last_tick)
            last_tick = current_tick

            # Sample idle state
            try:
                idle_now = self.idle_probe.get_idle_seconds()
                locked = self.idle_probe.is_screen_locked()
                is_idle = locked or (idle_now >= float(self.config.idle_threshold_seconds))
            except Exception as exc:
                logger.debug("Error probing idle state in session source: %s", exc)
                is_idle = False

            if is_idle:
                self.idle_seconds += elapsed
            else:
                self.active_seconds += elapsed

            # Checkpoint every 60 s
            if (current_tick - last_checkpoint_time) >= self.checkpoint_interval:
                cp_now_iso = datetime.now(timezone.utc).isoformat()
                self.spool.save_session_checkpoint(
                    session_id=self.current_session_id,
                    start_time=start_iso,
                    last_checkpoint_time=cp_now_iso,
                    active_seconds=self.active_seconds,
                    idle_seconds=self.idle_seconds,
                    status="open",
                )
                last_checkpoint_time = current_tick

    def stop(self) -> None:
        self._stop_event.set()

    def close_current_session(self, emit: EmitFn) -> None:
        """Called upon clean collector stop to emit session_end and mark checkpoint closed."""
        if not self.session_start_time:
            return

        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        total_duration = max(0.0, (now - self.session_start_time).total_seconds())

        if is_within_working_hours(self.config.working_hours, now):
            end_event = build_raw_event(
                event_kind="session_end",
                occurred_at=now_iso,
                source_type="generic",
                source_name="session-tracker",
                duration_seconds=total_duration,
                metrics={
                    "total_seconds": float(total_duration),
                    "active_seconds": float(self.active_seconds),
                    "idle_seconds": float(self.idle_seconds),
                },
                attributes={
                    "session_id": self.current_session_id,
                    "action": "end",
                },
            )
            emit(end_event)

        self.spool.close_session_checkpoint(self.current_session_id, now_iso)
