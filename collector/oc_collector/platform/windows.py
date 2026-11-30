import ctypes
from ctypes import wintypes
import logging
from pathlib import Path
from typing import Optional, Tuple

from oc_collector.platform.base import ForegroundProbe, IdleProbe

logger = logging.getLogger("oc_collector.platform.windows")

# Constants
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010
DESKTOP_SWITCHDESKTOP = 0x0100


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("dwTime", wintypes.DWORD),
    ]


class WindowsForegroundProbe(ForegroundProbe):
    """Windows implementation of ForegroundProbe using ctypes and Win32 APIs.

    Reads only foreground process name and PID.
    WINDOW TITLES ARE NEVER READ OR SENT.
    """

    def __init__(self) -> None:
        self.user32 = ctypes.windll.user32
        self.kernel32 = ctypes.windll.kernel32

    def get_foreground_process(self) -> Tuple[Optional[str], Optional[int]]:
        hwnd = self.user32.GetForegroundWindow()
        if not hwnd:
            return None, None

        pid = wintypes.DWORD()
        self.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        pid_val = pid.value
        if not pid_val or pid_val <= 0:
            return None, None

        # Query process image path using QueryFullProcessImageNameW
        # Try PROCESS_QUERY_LIMITED_INFORMATION (0x1000) first, then PROCESS_QUERY_INFORMATION
        h_proc = self.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid_val)
        if not h_proc:
            h_proc = self.kernel32.OpenProcess(PROCESS_QUERY_INFORMATION, False, pid_val)

        if not h_proc:
            # Fallback to psutil if installed and available
            try:
                import psutil
                proc = psutil.Process(pid_val)
                return proc.name().lower(), pid_val
            except Exception:
                return None, pid_val

        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            success = self.kernel32.QueryFullProcessImageNameW(h_proc, 0, buf, ctypes.byref(size))
            if success and buf.value:
                exe_name = Path(buf.value).name.lower()
                return exe_name, pid_val
        except Exception as exc:
            logger.debug("Failed to query full process image name: %s", exc)
        finally:
            self.kernel32.CloseHandle(h_proc)

        # Fallback to psutil if query failed
        try:
            import psutil
            proc = psutil.Process(pid_val)
            return proc.name().lower(), pid_val
        except Exception:
            return None, pid_val


class WindowsIdleProbe(IdleProbe):
    """Windows implementation of IdleProbe using ctypes.

    Uses GetLastInputInfo and OpenInputDesktop / SwitchDesktop to detect user idle and locked session.
    """

    def __init__(self) -> None:
        self.user32 = ctypes.windll.user32
        self.kernel32 = ctypes.windll.kernel32

    def get_idle_seconds(self) -> float:
        lii = LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if not self.user32.GetLastInputInfo(ctypes.byref(lii)):
            return 0.0

        tick_count = self.kernel32.GetTickCount()
        millis = (tick_count - lii.dwTime) & 0xFFFFFFFF
        return max(0.0, millis / 1000.0)

    def is_screen_locked(self) -> bool:
        """Check if desktop is locked or switched away.

        OpenInputDesktop with DESKTOP_SWITCHDESKTOP access fails or SwitchDesktop fails when locked.
        """
        hdesk = self.user32.OpenInputDesktop(0, False, DESKTOP_SWITCHDESKTOP)
        if not hdesk:
            err = self.kernel32.GetLastError()
            # 5 is ERROR_ACCESS_DENIED, typical when workstation is locked
            return True

        try:
            can_switch = bool(self.user32.SwitchDesktop(hdesk))
            return not can_switch
        except Exception:
            return False
        finally:
            self.user32.CloseDesktop(hdesk)
