from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import threading
import time

from oc_collector.models import RawEvent
from oc_collector.sources.base import EmitFn, Source

import sys

try:
    from log_to_events import log_to_raw_events
except ImportError:
    try:
        from eval.log_to_events import log_to_raw_events
    except ImportError:
        # If running from collector/ directory, dynamically resolve repo root
        repo_root = Path(__file__).resolve().parent.parent.parent.parent
        eval_path = repo_root / "eval"
        if eval_path.is_dir() and str(eval_path) not in sys.path:
            sys.path.insert(0, str(eval_path))
        if str(repo_root) not in sys.path:
            sys.path.insert(0, str(repo_root))
        try:
            from log_to_events import log_to_raw_events
        except ImportError:
            from eval.log_to_events import log_to_raw_events


class ReplaySource(Source):
    """Source that replays an eval log file by converting it to RawEvents."""

    def __init__(
        self,
        log_path: Path | str,
        speed: float = 0.0,  # 0.0 means instant emission (as fast as possible)
        name: str = "replay",
    ) -> None:
        self._log_path = Path(log_path)
        self._speed = speed
        self._name = name
        self._stop_event = threading.Event()

    @property
    def name(self) -> str:
        return self._name

    def start(self, emit: EmitFn) -> None:
        self._stop_event.clear()
        if not self._log_path.is_file():
            raise FileNotFoundError(f"Replay log not found: {self._log_path}")

        log_text = self._log_path.read_text(encoding="utf-8")
        event_dicts: List[Dict[str, Any]] = log_to_raw_events(log_text)

        last_time: Optional[datetime] = None
        for ed in event_dicts:
            if self._stop_event.is_set():
                break

            occurred_at_str = ed["payload"].get("occurred_at")
            if self._speed > 0 and occurred_at_str:
                curr_time = datetime.fromisoformat(occurred_at_str.replace("Z", "+00:00"))
                if last_time is not None:
                    delta_seconds = (curr_time - last_time).total_seconds()
                    if delta_seconds > 0:
                        sleep_seconds = delta_seconds / self._speed
                        if self._stop_event.wait(timeout=sleep_seconds):
                            break
                last_time = curr_time

            raw_event = RawEvent(
                source_type=ed["source_type"],
                source_name=ed["source_name"],
                payload=ed["payload"],
            )
            emit(raw_event)

    def stop(self) -> None:
        self._stop_event.set()
