from typing import Optional, Protocol, Tuple


class ForegroundProbe(Protocol):
    """Protocol for probing foreground application info."""

    def get_foreground_process(self) -> Tuple[Optional[str], Optional[int]]:
        """Return (process_name, pid) of the foreground window.

        Window titles are NEVER read, probed, or returned.
        """
        ...


class IdleProbe(Protocol):
    """Protocol for probing user idle time and screen lock state."""

    def get_idle_seconds(self) -> float:
        """Return elapsed seconds since the last user input (keyboard/mouse)."""
        ...

    def is_screen_locked(self) -> bool:
        """Return True if the user desktop or session is locked."""
        ...
