"""Main application shell with sidebar navigation, status bar, and error banner."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk, font 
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

_PALETTE = {
    "bg_app": "#f1f5f9",
    "bg_surface": "#ffffff",
    "bg_sidebar": "#0b1120",
    "bg_nav_idle": "#0b1120",
    "bg_nav_hover": "#1e293b",
    "bg_nav_active": "#1d4ed8",
    "bg_pause_idle": "#1e293b",
    "bg_pause_hover": "#334155",
    "fg_primary": "#0f172a",
    "fg_muted": "#64748b",
    "fg_sidebar": "#e2e8f0",
    "fg_sidebar_muted": "#94a3b8",
    "fg_white": "#ffffff",
    "border": "#e2e8f0",
    "border_sidebar": "#1e293b",
    "accent": "#2563eb",
    "accent_hover": "#1d4ed8",
}


def _resolve_font_family() -> str:
    for family in ("Segoe UI", "SF Pro Text", "Ubuntu", "Helvetica"):
        if family.lower() in {f.lower() for f in tk.font.families()}:
            return family
    return "TkDefaultFont"


class MainShell(ttk.Frame):
    """Top-level Tk frame containing sidebar, content area, error banner, and status bar."""

    def __init__(
        self,
        parent: tk.Misc,
        view_model: ShellViewModel,
        on_toggle_pause: Optional[Callable[[], None]] = None,
        callbacks: Optional[dict[str, Callable[..., None]]] = None,
    ) -> None:
        super().__init__(parent, style="App.TFrame")
        self.vm = view_model
        self._on_toggle_pause = on_toggle_pause
        self._callbacks = callbacks or {}
        self._nav_buttons: dict[ScreenId, ttk.Button] = {}
        self._screens: dict[ScreenId, ttk.Frame] = {}

        self._configure_styles()
        self._build_layout()
        self.render()

    def _configure_styles(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        font_family = _resolve_font_family()
        p = _PALETTE

        style.configure("App.TFrame", background=p["bg_app"])
        style.configure("TFrame", background=p["bg_app"])
        style.configure("Surface.TFrame", background=p["bg_surface"])
        style.configure(
            "TLabel",
            background=p["bg_app"],
            foreground=p["fg_primary"],
            font=(font_family, 10),
        )
        style.configure(
            "HeaderTitle.TLabel",
            background=p["bg_surface"],
            foreground=p["fg_primary"],
            font=(font_family, 14, "bold"),
        )
        style.configure(
            "HeaderSub.TLabel",
            background=p["bg_surface"],
            foreground=p["fg_muted"],
            font=(font_family, 9),
        )
        style.configure(
            "TLabelframe",
            background=p["bg_surface"],
            bordercolor=p["border"],
            relief="solid",
            borderwidth=1,
        )
        style.configure(
            "TLabelframe.Label",
            background=p["bg_surface"],
            foreground=p["fg_primary"],
            font=(font_family, 10, "bold"),
        )
        style.configure(
            "TButton",
            padding=(14, 8),
            font=(font_family, 9),
            relief="flat",
            borderwidth=0,
            focusthickness=0,
            focuscolor="none",
        )

        # Sidebar styles
        style.configure("Sidebar.TFrame", background=p["bg_sidebar"])
        style.configure("SidebarDivider.TFrame", background=p["border_sidebar"])
        style.configure(
            "Sidebar.TLabel",
            background=p["bg_sidebar"],
            foreground=p["fg_white"],
            font=(font_family, 13, "bold"),
        )
        style.configure(
            "SidebarSub.TLabel",
            background=p["bg_sidebar"],
            foreground=p["fg_sidebar_muted"],
            font=(font_family, 8),
        )
        style.configure(
            "SidebarNav.TButton",
            background=p["bg_nav_idle"],
            foreground=p["fg_sidebar"],
            borderwidth=0,
            relief="flat",
            focusthickness=0,
            focuscolor="none",
            padding=(12, 9),
            anchor="w",
            font=(font_family, 9),
        )
        style.map(
            "SidebarNav.TButton",
            background=[("active", p["bg_nav_hover"]), ("pressed", p["bg_nav_hover"])],
            foreground=[("active", p["fg_white"])],
        )
        style.configure(
            "SidebarNavActive.TButton",
            background=p["bg_nav_active"],
            foreground=p["fg_white"],
            borderwidth=0,
            relief="flat",
            focusthickness=0,
            focuscolor="none",
            padding=(12, 9),
            anchor="w",
            font=(font_family, 9, "bold"),
        )
        style.map(
            "SidebarNavActive.TButton",
            background=[("active", p["accent_hover"]), ("pressed", p["accent_hover"])],
            foreground=[("active", p["fg_white"])],
        )

        # Action buttons
        style.configure(
            "Secondary.TButton",
            background=p["bg_pause_idle"],
            foreground=p["fg_sidebar"],
            borderwidth=0,
            relief="flat",
            focusthickness=0,
            focuscolor="none",
            padding=(12, 8),
            font=(font_family, 9),
        )
        style.map(
            "Secondary.TButton",
            background=[
                ("active", p["bg_pause_hover"]),
                ("disabled", p["bg_sidebar"]),
            ],
            foreground=[("disabled", p["fg_sidebar_muted"])],
        )
        style.configure(
            "Primary.TButton",
            background=p["accent"],
            foreground=p["fg_white"],
            borderwidth=0,
            relief="flat",
            focusthickness=0,
            focuscolor="none",
            padding=(12, 9),
            font=(font_family, 9, "bold"),
        )
        style.map(
            "Primary.TButton",
            background=[("active", p["accent_hover"]), ("pressed", p["accent_hover"])],
        )

    def _build_layout(self) -> None:
        body = ttk.Frame(self, style="App.TFrame")
        body.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        sidebar = ttk.Frame(body, width=210, padding=(12, 16), style="Sidebar.TFrame")
        sidebar.pack(side=tk.LEFT, fill=tk.Y)
        sidebar.pack_propagate(False)

        ttk.Label(sidebar, text="OpenClaw", style="Sidebar.TLabel").pack(
            side=tk.TOP, anchor="w"
        )
        ttk.Label(sidebar, text="Desktop Collector", style="SidebarSub.TLabel").pack(
            side=tk.TOP, anchor="w", pady=(2, 12)
        )
        ttk.Frame(sidebar, height=1, style="SidebarDivider.TFrame").pack(
            side=tk.TOP, fill=tk.X, pady=(0, 10)
        )

        for screen_id in ScreenId:
            btn = ttk.Button(
                sidebar,
                text=SCREEN_TITLES[screen_id],
                style="SidebarNav.TButton",
                command=lambda sid=screen_id: self._select_screen(sid),
            )
            btn.pack(side=tk.TOP, fill=tk.X, pady=2)
            self._nav_buttons[screen_id] = btn

        self._portal_btn = ttk.Button(
            sidebar,
            text="Open web portal",
            style="Primary.TButton",
            command=self._handle_open_portal_click,
        )
        self._portal_btn.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0))

        self._pause_btn = ttk.Button(
            sidebar,
            text="Pause",
            style="Secondary.TButton",
            command=self._handle_pause_click,
        )
        self._pause_btn.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0))

        ttk.Frame(sidebar, height=1, style="SidebarDivider.TFrame").pack(
            side=tk.BOTTOM, fill=tk.X, pady=(12, 6)
        )

        right_pane = ttk.Frame(body, style="App.TFrame")
        right_pane.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        header = ttk.Frame(right_pane, padding=(20, 14), style="Surface.TFrame")
        header.pack(side=tk.TOP, fill=tk.X)
        self._screen_title_lbl = ttk.Label(
            header, text="", style="HeaderTitle.TLabel"
        )
        self._screen_title_lbl.pack(side=tk.LEFT, anchor="w")

        ttk.Frame(right_pane, height=1, style="SidebarDivider.TFrame").pack(
            side=tk.TOP, fill=tk.X
        )

        self._error_banner = ErrorBanner(right_pane, on_dismiss=self.vm.clear_error)
        self._content_area = ttk.Frame(right_pane, padding=16, style="App.TFrame")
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
                frame = TerminalScreen(
                    self._content_area, TerminalCaptureViewModel.create_default()
                )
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

    def _sync_nav_state(self) -> None:
        active = self.vm.active_screen
        self._screen_title_lbl.configure(text=SCREEN_TITLES.get(active, ""))
        for sid, btn in self._nav_buttons.items():
            btn.configure(
                style="SidebarNavActive.TButton" if sid == active else "SidebarNav.TButton"
            )

    def _sync_pause_button(self) -> None:
        if self.vm.status_vm.can_toggle_pause:
            self._pause_btn.configure(
                state=tk.NORMAL,
                text="Resume" if self.vm.status_vm.is_paused else "Pause",
            )
        else:
            self._pause_btn.configure(state=tk.DISABLED, text="Pause")

    def render(self) -> None:
        self._sync_nav_state()
        self._sync_pause_button()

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

    def _handle_open_portal_click(self) -> None:
        cb = self._callbacks.get("open_web_portal")
        if cb is not None:
            cb()