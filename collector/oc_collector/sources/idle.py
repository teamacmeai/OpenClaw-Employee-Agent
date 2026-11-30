from datetime import datetime, timezone
import logging
import threading
import time
from typing import Optional

from oc_collector.config import CollectorConfig
from oc_collector.models import build_raw_event
from oc_collector.platform.base import IdleProbe
from oc_collector.policy import is_within_working_hours
from oc_collector.sources.base import EmitFn, Source

logger = logging.getLogger("oc_collector.sources.idle")


class IdleSource(Source):
    """Detects idle blocks (no_keyboard_mouse_input or screen_locked) above idle_threshold_seconds.

    Default threshold is 300 s. Emits an idle_block event with reason and duration when the user
    returns to active state or upon shutdown.
    """

    def __init__(
        self,
        config: CollectorConfig,
        idle_probe: IdleProbe,
        poll_interval_seconds: Optional[float] = None,
    ) -> None:
        self.config = config
        self.idle_probe = idle_probe
        self.poll_interval = poll_interval_seconds or float(
            config.sampling_intervals.get("idle", 5)
        )
        self.threshold = float(config.idle_threshold_seconds)
        self._stop_event = threading.Event()

        self._in_idle_block = False
        self._idle_block_start: Optional[datetime] = None
        self._idle_block_reason: str = "no_keyboard_mouse_input"

    @property
    def name(self) -> str:
        return "idle"

    def _flush_idle_block(self, emit: EmitFn, end_time: datetime) -> None:
        if not self._in_idle_block or not self._idle_block_start:
            self._in_idle_block = False
            self._idle_block_start = None
            return

        duration = max(0.0, (end_time - self._idle_block_start).total_seconds())
        if duration >= self.threshold and is_within_working_hours(
            self.config.working_hours, self._idle_block_start
        ):
            event = build_raw_event(
                event_kind="idle_block",
                occurred_at=self._idle_block_start.isoformat(),
                source_type="generic",
                source_name="idle-tracker",
                duration_seconds=duration,
                metrics={"duration": float(duration)},
                attributes={"reason": self._idle_block_reason},
            )
            emit(event)

        self._in_idle_block = False
        self._idle_block_start = None

    def start(self, emit: EmitFn) -> None:
        logger.info("Starting IdleSource with threshold=%s s", self.threshold)
        while not self._stop_event.is_set():
            time.sleep(self.poll_interval)
            now = datetime.now(timezone.utc)

            try:
                idle_secs = self.idle_probe.get_idle_seconds()
                is_locked = self.idle_probe.is_screen_locked()
            except Exception as exc:
                logger.debug("Error querying idle probe: %s", exc)
                idle_secs = 0.0
                is_locked = False

            is_idle = is_locked or (idle_secs >= self.threshold)

            if is_idle:
                reason = "screen_locked" if is_locked else "no_keyboard_mouse_input"
                if not self._in_idle_block:
                    self._in_idle_block = True
                    # If idle_secs exceeded threshold, estimate block start time
                    self._idle_block_start = datetime.fromtimestamp(
                        now.timestamp() - (0.0 if is_locked else idle_secs),
                        tz=timezone.utc,
                    )
                    self._idle_block_reason = reason
                else:
                    if is_locked:
                        self._idle_block_reason = "screen_locked"
            else:
                if self._in_idle_block:
                    self._flush_idle_block(emit, now)

    def stop(self) -> None:
        self._stop_event.set()

    def flush_on_exit(self, emit: EmitFn) -> None:
        """Called upon collector shutdown to emit any ongoing qualified idle block."""
        now = datetime.now(timezone.utc)
        self._flush_idle_block(emit, now)
