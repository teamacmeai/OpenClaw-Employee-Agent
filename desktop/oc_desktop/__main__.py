"""Entry point for `python -m oc_desktop`."""

from __future__ import annotations

import sys

from oc_desktop.api.local import LocalControlClient
from oc_desktop.app import DesktopApp
from oc_desktop.config import DesktopConfig
from oc_desktop.logging_setup import setup_logging
from oc_desktop.single_instance import SingleInstanceGuard


def main() -> int:
    config = DesktopConfig.from_env()
    logger = setup_logging(config.log_file_path)

    guard = SingleInstanceGuard(
        lock_file=config.local_app_data_dir / "desktop.lock",
    )
    if not guard.acquire():
        logger.info("Another instance of OpenClaw desktop app is already running.")
        return 0

    try:
        local_client = LocalControlClient(
            control_json_path=config.control_json_path,
            control_secret_path=config.control_secret_path,
            timeout_seconds=config.request_timeout_seconds,
        )
        app = DesktopApp(config=config, local_client=local_client)
        app.run()
    finally:
        guard.release()
    return 0


if __name__ == "__main__":
    sys.exit(main())
