"""View-model for the main window shell (navigation, loading, error banner)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from .status_vm import StatusViewModel


class ScreenId(str, Enum):
    STATUS = "status"
    ENROLLMENT = "enrollment"
    PRIVACY = "privacy"
    ACTIVITY = "activity"
    SETTINGS = "settings"


SCREEN_TITLES: dict[ScreenId, str] = {
    ScreenId.STATUS: "Status",
    ScreenId.ENROLLMENT: "Enrollment",
    ScreenId.PRIVACY: "Privacy Lists",
    ScreenId.ACTIVITY: "Activity Log",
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
