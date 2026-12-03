"""API clients and typed errors for the OpenClaw desktop app."""

from .errors import (
    CollectorAuthError,
    CollectorNotRunningError,
    DesktopApiError,
    ServerApiError,
    ServerSessionUnavailableError,
)
from .local import CollectorStatus, LocalControlClient, ServerSession, SpoolCounts
from .server import ServerClient

__all__ = [
    "CollectorAuthError",
    "CollectorNotRunningError",
    "CollectorStatus",
    "DesktopApiError",
    "LocalControlClient",
    "ServerApiError",
    "ServerClient",
    "ServerSession",
    "ServerSessionUnavailableError",
    "SpoolCounts",
]
