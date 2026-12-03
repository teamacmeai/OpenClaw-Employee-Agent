"""Main application shell with sidebar navigation, status bar, and error banner."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from oc_desktop.viewmodels.shell_vm import SCREEN_TITLES, ScreenId, ShellViewModel
from .screens.placeholder import PlaceholderScreen
from .widgets import ErrorBanner, StatusBar

_PLACEHOLDER_DESCRIPTIONS: dict[ScreenId, str] = {
    ScreenId.STATUS: "Live collector connection status and quick controls (PH-17).",
    ScreenId.ENROLLMENT: "Enter an enrollment code and review the privacy notice (PH-17).",
    ScreenId.PRIVACY: "Manage local private folders, apps, and websites (PH-17).",
    ScreenId.ACTIVITY: "Inspect pending and sent activity metadata (PH-17).",
    ScreenId.SETTINGS: "Desktop and collector preferences (PH-17).",
}


class MainShell(ttk.Frame):
    """Top-level Tk frame containing sidebar, content area, error banner, and status bar."""

    def __init__(
        self,
        parent: tk.Misc,
        view_model: ShellViewModel,
        on_toggle_pause: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent)
        self.vm = view_model
        self._on_toggle_pause = on_toggle_pause
        self._nav_buttons: dict[ScreenId, ttk.Button] = {}
        self._screens: dict[ScreenId, ttk.Frame] = {}

        self._build_layout()
        self.render()

    def _build_layout(self) -> None:
        body = ttk.Frame(self)
        body.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        sidebar = ttk.Frame(body, width=160, padding=8)
        sidebar.pack(side=tk.LEFT, fill=tk.Y)

        for screen_id in ScreenId:
            btn = ttk.Button(
                sidebar,
                text=SCREEN_TITLES[screen_id],
                command=lambda sid=screen_id: self._select_screen(sid),
            )
            btn.pack(side=tk.TOP, fill=tk.X, pady=2)
            self._nav_buttons[screen_id] = btn

        self._pause_btn = ttk.Button(
            sidebar,
            text="Pause",
            command=self._handle_pause_click,
        )
        self._pause_btn.pack(side=tk.BOTTOM, fill=tk.X, pady=(8, 0))

        right_pane = ttk.Frame(body)
        right_pane.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self._error_banner = ErrorBanner(right_pane, on_dismiss=self.vm.clear_error)
        self._content_area = ttk.Frame(right_pane)
        self._content_area.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        for screen_id in ScreenId:
            frame = PlaceholderScreen(
                self._content_area,
                title=SCREEN_TITLES[screen_id],
                description=_PLACEHOLDER_DESCRIPTIONS[screen_id],
            )
            self._screens[screen_id] = frame

        self._status_bar = StatusBar(self)
        self._status_bar.pack(side=tk.BOTTOM, fill=tk.X)

    def _select_screen(self, screen_id: ScreenId) -> None:
        self.vm.select_screen(screen_id)
        self.render()

    def _handle_pause_click(self) -> None:
        if self._on_toggle_pause:
            self._on_toggle_pause()

    def render(self) -> None:
        for sid, frame in self._screens.items():
            if sid == self.vm.active_screen:
                frame.pack(fill=tk.BOTH, expand=True)
            else:
                frame.pack_forget()

        if self.vm.banner_error:
            self._error_banner.show(self.vm.banner_error)
        else:
            self._error_banner.hide()

        self._status_bar.set_status(self.vm.status_vm.status_label)
        self._status_bar.set_loading(self.vm.is_loading)

        if self.vm.status_vm.can_toggle_pause:
            self._pause_btn.configure(
                state=tk.NORMAL,
                text="Resume" if self.vm.status_vm.is_paused else "Pause",
            )
        else:
            self._pause_btn.configure(state=tk.DISABLED, text="Pause")
