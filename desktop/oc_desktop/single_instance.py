"""Single-instance guard using Windows named mutex with lock-file fallback."""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path
from typing import Optional


class SingleInstanceGuard:
    """Ensures only one instance of the desktop app runs per user."""

    def __init__(
        self,
        mutex_name: str = "Local\\OpenClawDesktopAppMutex",
        lock_file: Optional[Path] = None,
    ) -> None:
        self.mutex_name = mutex_name
        self.lock_file = lock_file
        self._mutex_handle: Optional[int] = None
        self._lock_fd: Optional[int] = None

    def acquire(self) -> bool:
        """Try to acquire the single-instance lock. Returns False if already running."""
        if sys.platform == "win32":
            return self._acquire_windows_mutex()
        return self._acquire_lock_file()

    def _acquire_windows_mutex(self) -> bool:
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.CreateMutexW(None, False, self.mutex_name)
        if not handle:
            return self._acquire_lock_file()
        last_error = kernel32.GetLastError()
        error_already_exists = 183
        if last_error == error_already_exists:
            kernel32.CloseHandle(handle)
            return False
        self._mutex_handle = handle
        return True

    def _acquire_lock_file(self) -> bool:
        if self.lock_file is None:
            return True
        self.lock_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(
                str(self.lock_file),
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )
            os.write(fd, str(os.getpid()).encode("ascii"))
            self._lock_fd = fd
            return True
        except FileExistsError:
            return False

    def release(self) -> None:
        """Release the acquired mutex or lock file."""
        if self._mutex_handle is not None and sys.platform == "win32":
            ctypes.windll.kernel32.CloseHandle(self._mutex_handle)  # type: ignore[attr-defined]
            self._mutex_handle = None
        if self._lock_fd is not None:
            try:
                os.close(self._lock_fd)
            finally:
                self._lock_fd = None
                if self.lock_file and self.lock_file.exists():
                    try:
                        self.lock_file.unlink()
                    except OSError:
                        pass
