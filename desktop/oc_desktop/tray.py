"""System tray integration using pystray (detached) and Pillow."""

from __future__ import annotations

from typing import Callable, Optional

import pystray
from PIL import Image, ImageDraw


def create_tray_icon_image(size: int = 64) -> Image.Image:
    """Create a simple in-memory icon image."""
    image = Image.new("RGBA", (size, size), (32, 96, 160, 255))
    draw = ImageDraw.Draw(image)
    margin = size // 6
    draw.ellipse(
        (margin, margin, size - margin, size - margin),
        fill=(255, 255, 255, 255),
    )
    return image


class TrayController:
    """Manages a detached pystray icon with Open, Pause/Resume, and Quit."""

    def __init__(
        self,
        app_name: str,
        on_open: Callable[[], None],
        on_toggle_pause: Callable[[], None],
        on_quit: Callable[[], None],
        is_paused_provider: Callable[[], bool],
    ) -> None:
        self._app_name = app_name
        self._on_open = on_open
        self._on_toggle_pause = on_toggle_pause
        self._on_quit = on_quit
        self._is_paused_provider = is_paused_provider
        self._icon: Optional[pystray.Icon] = None

    def _pause_label(self, _item: pystray.MenuItem) -> str:
        return "Resume" if self._is_paused_provider() else "Pause"

    def start(self) -> None:
        if self._icon is not None:
            return
        menu = pystray.Menu(
            pystray.MenuItem("Open", lambda _icon, _item: self._on_open(), default=True),
            pystray.MenuItem(self._pause_label, lambda _icon, _item: self._on_toggle_pause()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", lambda _icon, _item: self._on_quit()),
        )
        self._icon = pystray.Icon(
            name="openclaw_desktop",
            icon=create_tray_icon_image(),
            title=self._app_name,
            menu=menu,
        )
        self._icon.run_detached()

    def stop(self) -> None:
        if self._icon is not None:
            try:
                self._icon.stop()
            finally:
                self._icon = None
