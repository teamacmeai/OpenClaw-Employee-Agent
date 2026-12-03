"""Typed API errors with user-friendly messages that never contain secrets."""

from __future__ import annotations

from typing import Optional


class DesktopApiError(Exception):
    """Base error for desktop API clients."""

    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.user_message = message
        self.status_code = status_code


class CollectorNotRunningError(DesktopApiError):
    """Raised when the local collector control API cannot be reached."""

    def __init__(self, detail: str = "Collector is not running.") -> None:
        super().__init__(detail, status_code=None)


class CollectorAuthError(DesktopApiError):
    """Raised when the local control secret is missing or rejected."""

    def __init__(
        self,
        detail: str = "Local collector authentication failed.",
        status_code: Optional[int] = 401,
    ) -> None:
        super().__init__(detail, status_code=status_code)


class ServerSessionUnavailableError(DesktopApiError):
    """Raised when the collector has no active server session."""

    def __init__(
        self,
        detail: str = "Server session is unavailable. Please enroll this device.",
        status_code: Optional[int] = None,
    ) -> None:
        super().__init__(detail, status_code=status_code)


class ServerApiError(DesktopApiError):
    """Raised when a request to the backend server fails."""

    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        super().__init__(message, status_code=status_code)
