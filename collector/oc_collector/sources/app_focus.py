from datetime import datetime, timezone
import logging
from pathlib import Path
import threading
import time
from typing import Dict, List, Optional, Set

from oc_collector.config import CollectorConfig
from oc_collector.models import build_raw_event
from oc_collector.platform.base import ForegroundProbe
from oc_collector.policy import is_within_working_hours
from oc_collector.sources.base import EmitFn, Source

logger = logging.getLogger("oc_collector.sources.app_focus")

DEFAULT_APP_CATEGORIES: Dict[str, str] = {
    # IDEs
    "code.exe": "IDE",
    "devenv.exe": "IDE",
    "idea64.exe": "IDE",
    "pycharm64.exe": "IDE",
    "webstorm64.exe": "IDE",
    "sublime_text.exe": "IDE",
    "notepad++.exe": "IDE",
    # CLI
    "cmd.exe": "CLI",
    "powershell.exe": "CLI",
    "pwsh.exe": "CLI",
    "windowsterminal.exe": "CLI",
    "alacritty.exe": "CLI",
    "wezterm-gui.exe": "CLI",
    "bash.exe": "CLI",
    "mintty.exe": "CLI",
    # Browser
    "chrome.exe": "browser",
    "msedge.exe": "browser",
    "firefox.exe": "browser",
    "brave.exe": "browser",
    # Comms
    "slack.exe": "comms",
    "teams.exe": "comms",
    "ms-teams.exe": "comms",
    "discord.exe": "comms",
    "outlook.exe": "comms",
    "thunderbird.exe": "comms",
    # Design
    "figma.exe": "design",
    "photoshop.exe": "design",
    "illustrator.exe": "design",
}


def categorize_app(process_name: str) -> str:
    name = process_name.lower()
    return DEFAULT_APP_CATEGORIES.get(name, "other")


class AppFocusSource(Source):
    """Samples the foreground app periodically (default 30s) and aggregates focus duration per app.

    Attributes emitted: process name, context tag (IDE, CLI, browser, comms, design, other), duration.
    WINDOW TITLES ARE NEVER READ OR SENT.
    Ignored apps (configured by process name) are dropped completely.
    Respects working_hours.
    """

    def __init__(
        self,
        config: CollectorConfig,
        foreground_probe: ForegroundProbe,
        poll_interval_seconds: Optional[float] = None,
        flush_interval_seconds: Optional[float] = None,
    ) -> None:
        self.config = config
        self.foreground_probe = foreground_probe
        self.poll_interval = poll_interval_seconds or float(
            config.sampling_intervals.get("app_focus", 30)
        )
        self.flush_interval = flush_interval_seconds or self.poll_interval
        self._stop_event = threading.Event()

        self.ignored_apps: Set[str] = {
            app.lower().strip() for app in config.ignored_apps if app.strip()
        }
        # Buffer to accumulate seconds per app: {app_name: duration_seconds}
        self._accumulated: Dict[str, float] = {}
        self._lock = threading.Lock()

    @property
    def name(self) -> str:
        return "app_focus"

    def flush_accumulated(self, emit: EmitFn) -> None:
        with self._lock:
            items = list(self._accumulated.items())
            self._accumulated.clear()

        now = datetime.now(timezone.utc)
        if not is_within_working_hours(self.config.working_hours, now):
            return

        for app_name, duration in items:
            if duration <= 0.0:
                continue
            context_tag = categorize_app(app_name)
            # Emit app_focus event formatted for app_focus source adapter
            event = build_raw_event(
                event_kind="app_focus",
                occurred_at=now.isoformat(),
                source_type="app_focus",
                source_name="desktop-window-tracker",
                duration_seconds=duration,
                subject=app_name,
                attributes={
                    "app_name": app_name,
                    "context_tag": context_tag,
                },
            )
            emit(event)

    def start(self, emit: EmitFn) -> None:
        logger.info("Starting AppFocusSource with poll_interval=%s s", self.poll_interval)
        last_flush = time.monotonic()

        while not self._stop_event.is_set():
            time.sleep(self.poll_interval)
            now = datetime.now(timezone.utc)

            if is_within_working_hours(self.config.working_hours, now):
                try:
                    proc_name, _ = self.foreground_probe.get_foreground_process()
                except Exception as exc:
                    logger.debug("Error probing foreground process: %s", exc)
                    proc_name = None

                if proc_name:
                    cleaned_name = proc_name.lower().strip()
                    # Check ignored_apps
                    if cleaned_name not in self.ignored_apps:
                        with self._lock:
                            self._accumulated[cleaned_name] = (
                                self._accumulated.get(cleaned_name, 0.0) + self.poll_interval
                            )

            current_time = time.monotonic()
            if (current_time - last_flush) >= self.flush_interval:
                self.flush_accumulated(emit)
                last_flush = current_time

    def stop(self) -> None:
        self._stop_event.set()

    def flush_on_exit(self, emit: EmitFn) -> None:
        self.flush_accumulated(emit)
