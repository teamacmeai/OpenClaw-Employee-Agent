"""Main application shell with sidebar navigation, status bar, and error banner."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from oc_desktop.viewmodels.activity_vm import ActivityLogViewModel
from oc_desktop.viewmodels.consent_vm import ConsentViewModel
from oc_desktop.viewmodels.enrollment_vm import EnrollmentViewModel
from oc_desktop.viewmodels.privacy_vm import PrivacyListsViewModel
from oc_desktop.viewmodels.reports_vm import ReportsViewModel
from oc_desktop.viewmodels.shell_vm import SCREEN_TITLES, ScreenId, ShellViewModel
from oc_desktop.viewmodels.terminal_vm import TerminalCaptureViewModel
from .screens.activity_screen import ActivityScreen
from .screens.consent_screen import ConsentScreen
from .screens.enrollment_screen import EnrollmentScreen
from .screens.placeholder import PlaceholderScreen
from .screens.privacy_screen import PrivacyScreen
from .screens.reports_screen import ReportsScreen
from .screens.status_screen import StatusScreen
from .screens.terminal_screen import TerminalScreen
from .widgets import ErrorBanner, StatusBar

_PLACEHOLDER_DESCRIPTIONS: dict[ScreenId, str] = {
    ScreenId.SETTINGS: "Desktop and collector preferences.",
}


class MainShell(ttk.Frame):
    """Top-level Tk frame containing sidebar, content area, error banner, and status bar."""

    def __init__(
        self,
        parent: tk.Misc,
        view_model: ShellViewModel,
        on_toggle_pause: Optional[Callable[[], None]] = None,
        callbacks: Optional[dict[str, Callable[..., None]]] = None,
    ) -> None:
        super().__init__(parent)
        self.vm = view_model
        self._on_toggle_pause = on_toggle_pause
        self._callbacks = callbacks or {}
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

        cb = self._callbacks
        for screen_id in ScreenId:
            if screen_id == ScreenId.STATUS:
                frame: ttk.Frame = StatusScreen(
                    self._content_area,
                    on_pause_1h=cb.get("pause_1h"),
                    on_pause_tomorrow=cb.get("pause_tomorrow"),
                    on_resume=cb.get("resume"),
                    on_export_diagnostics=cb.get("export_diagnostics"),
                )
            elif screen_id == ScreenId.ENROLLMENT:
                frame = EnrollmentScreen(
                    self._content_area,
                    EnrollmentViewModel(),
                    on_fetch_notice=cb.get("fetch_notice"),
                    on_enroll=cb.get("enroll"),
                )
            elif screen_id == ScreenId.ACTIVITY:
                frame = ActivityScreen(
                    self._content_area,
                    ActivityLogViewModel(),
                    on_refresh=cb.get("refresh_activity"),
                )
            elif screen_id == ScreenId.PRIVACY:
                frame = PrivacyScreen(
                    self._content_area,
                    PrivacyListsViewModel(),
                    on_save=cb.get("save_privacy"),
                    on_generate_pairing_code=cb.get("generate_pairing_code"),
                    on_refresh_processes=cb.get("refresh_processes"),
                )
            elif screen_id == ScreenId.TERMINAL:
                frame = TerminalScreen(self._content_area, TerminalCaptureViewModel.create_default())
            elif screen_id == ScreenId.REPORTS:
                frame = ReportsScreen(
                    self._content_area,
                    ReportsViewModel(),
                    on_refresh=cb.get("refresh_reports"),
                    on_select_day=cb.get("select_report_day"),
                )
            elif screen_id == ScreenId.CONSENT:
                frame = ConsentScreen(
                    self._content_area,
                    ConsentViewModel(),
                    on_refresh=cb.get("refresh_consent"),
                    on_withdraw=cb.get("withdraw_consent"),
                )
            else:
                frame = PlaceholderScreen(
                    self._content_area,
                    title=SCREEN_TITLES[screen_id],
                    description=_PLACEHOLDER_DESCRIPTIONS.get(screen_id, ""),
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

        status_screen = self._screens.get(ScreenId.STATUS)
        if isinstance(status_screen, StatusScreen):
            status_screen.render(self.vm.status_vm)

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
