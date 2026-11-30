from oc_collector.platform.base import ForegroundProbe, IdleProbe


class MacForegroundProbe(ForegroundProbe):
    def get_foreground_process(self):
        raise NotImplementedError("macOS foreground probe is not implemented yet (pilot OS is Windows).")


class MacIdleProbe(IdleProbe):
    def get_idle_seconds(self) -> float:
        raise NotImplementedError("macOS idle probe is not implemented yet (pilot OS is Windows).")

    def is_screen_locked(self) -> bool:
        raise NotImplementedError("macOS idle probe is not implemented yet (pilot OS is Windows).")
