import sys
from oc_collector.platform.base import ForegroundProbe, IdleProbe


def get_platform_probes() -> tuple[ForegroundProbe, IdleProbe]:
    """Factory returning platform-specific probes or raising NotImplementedError."""
    if sys.platform == "win32":
        from oc_collector.platform.windows import WindowsForegroundProbe, WindowsIdleProbe
        return WindowsForegroundProbe(), WindowsIdleProbe()
    elif sys.platform.startswith("linux"):
        from oc_collector.platform.linux import LinuxForegroundProbe, LinuxIdleProbe
        return LinuxForegroundProbe(), LinuxIdleProbe()
    elif sys.platform == "darwin":
        from oc_collector.platform.darwin import MacForegroundProbe, MacIdleProbe
        return MacForegroundProbe(), MacIdleProbe()
    else:
        raise NotImplementedError(f"Platform {sys.platform} is not supported.")
