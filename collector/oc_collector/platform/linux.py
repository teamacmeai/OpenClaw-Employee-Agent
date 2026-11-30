from oc_collector.platform.base import ForegroundProbe, IdleProbe


class LinuxForegroundProbe(ForegroundProbe):
    def get_foreground_process(self):
        raise NotImplementedError("Linux foreground probe is not implemented yet (pilot OS is Windows).")


class LinuxIdleProbe(IdleProbe):
    def get_idle_seconds(self) -> float:
        raise NotImplementedError("Linux idle probe is not implemented yet (pilot OS is Windows).")

    def is_screen_locked(self) -> bool:
        raise NotImplementedError("Linux idle probe is not implemented yet (pilot OS is Windows).")
