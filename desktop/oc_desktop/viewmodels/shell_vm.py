"""View-model for the main window shell (navigation, loading, error banner)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from .status_vm import StatusViewModel


class ScreenId(str, Enum):
    STATUS = "status"
    ENROLLMENT = "enrollment"
    ACTIVITY = "activity"
    PRIVACY = "privacy"
    TERMINAL = "terminal"
    REPORTS = "reports"
    CONSENT = "consent"
    SETTINGS = "settings"


SCREEN_TITLES: dict[ScreenId, str] = {
    ScreenId.STATUS: "Status",
    ScreenId.ENROLLMENT: "Enrollment",
    ScreenId.ACTIVITY: "Activity Log",
    ScreenId.PRIVACY: "Privacy Lists",
    ScreenId.TERMINAL: "Terminal Capture",
    ScreenId.REPORTS: "Reports",
    ScreenId.CONSENT: "Consent",
    ScreenId.SETTINGS: "Settings",
}


@dataclass
class ShellViewModel:
    """Manages active screen, loading indicator, error banner, and status."""

    active_screen: ScreenId = ScreenId.STATUS
    is_loading: bool = False
    banner_error: Optional[str] = None
    status_vm: StatusViewModel = field(default_factory=StatusViewModel)

    def select_screen(self, screen: ScreenId) -> None:
        self.active_screen = screen

    def set_loading(self, loading: bool) -> None:
        self.is_loading = loading

    def set_error(self, message: Optional[str]) -> None:
        self.banner_error = message

    def clear_error(self) -> None:
        self.banner_error = None
