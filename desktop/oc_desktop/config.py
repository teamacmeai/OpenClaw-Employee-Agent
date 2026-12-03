"""Configuration for the OpenClaw desktop application."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def default_local_app_data_dir() -> Path:
    """Return the per-user local app data directory for OpenClaw."""
    env_override = os.environ.get("OC_LOCAL_APP_DATA_DIR")
    if env_override:
        return Path(env_override)
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "OpenClaw"
    return Path.home() / ".local" / "share" / "OpenClaw"


@dataclass(frozen=True)
class DesktopConfig:
    """Runtime configuration for the desktop app."""

    local_app_data_dir: Path
    poll_interval_seconds: float = 5.0
    request_timeout_seconds: float = 5.0
    app_name: str = "OpenClaw Activity Agent"

    @property
    def control_json_path(self) -> Path:
        return self.local_app_data_dir / "control.json"

    @property
    def control_secret_path(self) -> Path:
        return self.local_app_data_dir / "control.secret"

    @property
    def log_file_path(self) -> Path:
        return self.local_app_data_dir / "logs" / "desktop.log"

    @classmethod
    def from_env(cls) -> DesktopConfig:
        return cls(local_app_data_dir=default_local_app_data_dir())
