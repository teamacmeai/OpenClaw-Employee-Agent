from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import threading
import time
from typing import Dict, List, Optional, Set

from oc_collector.config import CollectorConfig
from oc_collector.containers import CollectorContainerResolver
from oc_collector.models import build_raw_event
from oc_collector.policy import is_within_working_hours
from oc_collector.redaction import scrub_string
from oc_collector.sources.base import EmitFn, Source

logger = logging.getLogger("oc_collector.sources.terminal")

ALLOWLISTED_COMMANDS: Set[str] = {
    "npm",
    "pnpm",
    "yarn",
    "pytest",
    "go",
    "cargo",
    "make",
    "dotnet",
    "mvn",
    "gradle",
}


def normalize_command(cmd_str: str) -> Optional[str]:
    """Normalize command string: verify base command is allow-listed, keep up to 3 tokens."""
    tokens = [t for t in cmd_str.strip().split() if t]
    if not tokens:
        return None

    raw_base = tokens[0]
    base_name = Path(raw_base).stem.lower()

    if base_name not in ALLOWLISTED_COMMANDS:
        return None

    # Keep up to 3 tokens (e.g. 'pytest backend/tests -v' -> 'pytest backend/tests -v')
    normalized_tokens = tokens[:3]
    # Redact any accidental secret in arguments
    scrubbed_tokens = [scrub_string(t) for t in normalized_tokens]
    return " ".join(scrubbed_tokens)


class TerminalSource(Source):
    """Tails a local JSON-lines spool file written by shell hooks.

    Maps allow-listed commands to command_run events with normalized command
    (up to 3 tokens), PASS or FAIL status, and container from working directory.
    """

    def __init__(
        self,
        config: CollectorConfig,
        spool_path: Optional[Path | str] = None,
        resolver: Optional[CollectorContainerResolver] = None,
        poll_interval_seconds: Optional[float] = None,
    ) -> None:
        self.config = config
        self.spool_path = Path(spool_path or config.terminal_hook_spool_path or "terminal_spool.jsonl")
        self.resolver = resolver or CollectorContainerResolver(
            config.container_rules, config.allowlisted_roots or [str(Path.cwd())]
        )
        self.poll_interval = poll_interval_seconds or 2.0
        self._stop_event = threading.Event()
        self._file_offset: int = 0

    @property
    def name(self) -> str:
        return "terminal"

    def process_line(self, line: str, emit: EmitFn) -> None:
        if not line or not line.strip():
            return

        try:
            record = json.loads(line)
        except Exception as exc:
            logger.debug("Failed to parse terminal spool line: %s", exc)
            return

        cmd = record.get("cmd", "")
        norm_cmd = normalize_command(cmd)
        if not norm_cmd:
            return

        exit_code = record.get("exit_code", 0)
        status = "PASS" if exit_code == 0 else "FAIL"
        cwd = record.get("cwd", "")
        ts_val = record.get("ts") or datetime.now(timezone.utc).isoformat()

        try:
            dt = datetime.fromisoformat(ts_val.replace("Z", "+00:00"))
        except Exception:
            dt = datetime.now(timezone.utc)

        if not is_within_working_hours(self.config.working_hours, dt):
            return

        # Container from cwd
        container = self.resolver.resolve(cwd) if cwd else None

        event = build_raw_event(
            event_kind="command_run",
            occurred_at=dt.isoformat(),
            source_type="generic",
            source_name="developer-cli",
            duration_seconds=0.0,
            subject=norm_cmd,
            container=container,
            metrics={"exit_code": float(exit_code)},
            attributes={
                "command": norm_cmd,
                "status": status,
            },
        )
        emit(event)

    def tail_spool(self, emit: EmitFn) -> None:
        if not self.spool_path.is_file():
            return

        try:
            with open(self.spool_path, "r", encoding="utf-8", errors="replace") as f:
                f.seek(self._file_offset)
                while True:
                    line = f.readline()
                    if not line:
                        break
                    self.process_line(line, emit)
                self._file_offset = f.tell()
        except Exception as exc:
            logger.debug("Error reading terminal spool file: %s", exc)

    def start(self, emit: EmitFn) -> None:
        logger.info("Starting TerminalSource tailing %s", self.spool_path)
        # Advance offset to end if file exists on startup to avoid replaying history unless configured
        if self.spool_path.is_file():
            try:
                self._file_offset = self.spool_path.stat().st_size
            except Exception:
                self._file_offset = 0

        while not self._stop_event.is_set():
            time.sleep(self.poll_interval)
            self.tail_spool(emit)

    def stop(self) -> None:
        self._stop_event.set()
