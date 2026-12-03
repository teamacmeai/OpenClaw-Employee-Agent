"""View-model for collector connection state and status summary."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional

from oc_desktop.api.errors import CollectorNotRunningError, DesktopApiError
from oc_desktop.api.local import CollectorStatus


class ConnectionState(str, Enum):
    COLLECTOR_NOT_RUNNING = "collector_not_running"
    NOT_ENROLLED = "not_enrolled"
    PAUSED = "paused"
    REVOKED = "revoked"
    OUTSIDE_WORKING_HOURS = "outside_working_hours"
    CONNECTED = "connected"


_STATE_LABELS: dict[ConnectionState, str] = {
    ConnectionState.COLLECTOR_NOT_RUNNING: "Collector not running",
    ConnectionState.NOT_ENROLLED: "Not enrolled",
    ConnectionState.PAUSED: "Paused",
    ConnectionState.REVOKED: "Device revoked",
    ConnectionState.OUTSIDE_WORKING_HOURS: "Outside working hours",
    ConnectionState.CONNECTED: "Connected",
}


@dataclass
class StatusViewModel:
    """Computes UI-ready status state from collector responses or errors."""

    state: ConnectionState = ConnectionState.COLLECTOR_NOT_RUNNING
    last_status: Optional[CollectorStatus] = None
    error_message: Optional[str] = None

    @property
    def status_label(self) -> str:
        return _STATE_LABELS[self.state]

    @property
    def is_paused(self) -> bool:
        return self.state == ConnectionState.PAUSED

    @property
    def can_toggle_pause(self) -> bool:
        return self.state in (
            ConnectionState.CONNECTED,
            ConnectionState.PAUSED,
            ConnectionState.OUTSIDE_WORKING_HOURS,
        )

    def apply_status(self, status: CollectorStatus) -> ConnectionState:
        self.last_status = status
        self.error_message = None
        if status.revoked:
            self.state = ConnectionState.REVOKED
        elif not status.enrolled:
            self.state = ConnectionState.NOT_ENROLLED
        elif status.paused:
            self.state = ConnectionState.PAUSED
        elif status.outside_working_hours:
            self.state = ConnectionState.OUTSIDE_WORKING_HOURS
        else:
            self.state = ConnectionState.CONNECTED
        return self.state

    def apply_error(self, error: Exception) -> ConnectionState:
        if isinstance(error, CollectorNotRunningError):
            self.state = ConnectionState.COLLECTOR_NOT_RUNNING
            self.error_message = error.user_message
        elif isinstance(error, DesktopApiError):
            self.error_message = error.user_message
        else:
            self.state = ConnectionState.COLLECTOR_NOT_RUNNING
            self.error_message = "Unexpected error communicating with collector."
        return self.state
