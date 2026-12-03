"""Status screen: connection, upload, pause controls, and diagnostics export."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from oc_desktop.viewmodels.status_vm import ConnectionState, StatusViewModel


class StatusScreen(ttk.Frame):
    """Displays collector status, per-source state, pause controls, and diagnostics export."""

    def __init__(
        self,
        parent: tk.Misc,
        on_pause_1h: Optional[Callable[[], None]] = None,
        on_pause_tomorrow: Optional[Callable[[], None]] = None,
        on_resume: Optional[Callable[[], None]] = None,
        on_export_diagnostics: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent, padding=16)
        self._on_pause_1h = on_pause_1h
        self._on_pause_tomorrow = on_pause_tomorrow
        self._on_resume = on_resume
        self._on_export_diagnostics = on_export_diagnostics

        ttk.Label(self, text="Collector Status", font=("TkDefaultFont", 14, "bold")).pack(
            anchor=tk.W, pady=(0, 8)
        )

        self._banner_label = ttk.Label(self, text="", foreground="#b91c1c")
        self._banner_label.pack(anchor=tk.W, pady=(0, 8))

        info = ttk.Frame(self)
        info.pack(fill=tk.X, pady=(0, 12))

        self._state_var = tk.StringVar(value="Unknown")
        self._last_upload_var = tk.StringVar(value="Never")
        self._pending_var = tk.StringVar(value="0")
        self._hours_var = tk.StringVar(value="Unknown")

        for row, (label, var) in enumerate(
            [
                ("Connection:", self._state_var),
                ("Last upload:", self._last_upload_var),
                ("Pending events:", self._pending_var),
                ("Working hours:", self._hours_var),
            ]
        ):
            ttk.Label(info, text=label, width=16).grid(row=row, column=0, sticky=tk.W, pady=2)
            ttk.Label(info, textvariable=var).grid(row=row, column=1, sticky=tk.W, pady=2)

        ttk.Label(self, text="Sources", font=("TkDefaultFont", 11, "bold")).pack(
            anchor=tk.W, pady=(4, 4)
        )
        self._sources_text = tk.Text(self, height=6, state=tk.DISABLED, wrap=tk.WORD)
        self._sources_text.pack(fill=tk.X, pady=(0, 12))

        controls = ttk.Frame(self)
        controls.pack(fill=tk.X)
        self._pause_1h_btn = ttk.Button(
            controls, text="Pause 1 hour", command=lambda: self._on_pause_1h and self._on_pause_1h()
        )
        self._pause_1h_btn.pack(side=tk.LEFT, padx=(0, 6))

        self._pause_tmrw_btn = ttk.Button(
            controls,
            text="Pause until tomorrow",
            command=lambda: self._on_pause_tomorrow and self._on_pause_tomorrow(),
        )
        self._pause_tmrw_btn.pack(side=tk.LEFT, padx=(0, 6))

        self._resume_btn = ttk.Button(
            controls, text="Resume", command=lambda: self._on_resume and self._on_resume()
        )
        self._resume_btn.pack(side=tk.LEFT, padx=(0, 12))

        ttk.Button(
            controls,
            text="Export diagnostics",
            command=lambda: self._on_export_diagnostics and self._on_export_diagnostics(),
        ).pack(side=tk.RIGHT)

        self._diag_var = tk.StringVar(value="")
        ttk.Label(self, textvariable=self._diag_var).pack(anchor=tk.W, pady=(8, 0))

    def set_diagnostics_message(self, msg: str) -> None:
        self._diag_var.set(msg)

    def render(self, vm: StatusViewModel) -> None:
        last = vm.last_status
        self._state_var.set(vm.status_label)
        self._last_upload_var.set((last.last_upload if last else None) or "Never")
        pending = (last.spool_counts.unbatched + last.spool_counts.pending_batches) if last else 0
        self._pending_var.set(str(pending))
        self._hours_var.set(
            "Outside working hours" if (last and last.outside_working_hours) else "Active"
        )

        if vm.state == ConnectionState.REVOKED:
            self._banner_label.configure(text="Device revoked by organization. Capture is stopped.")
        elif vm.is_paused:
            self._banner_label.configure(text="Capture is currently paused.")
        else:
            self._banner_label.configure(text="")

        self._sources_text.configure(state=tk.NORMAL)
        self._sources_text.delete("1.0", tk.END)
        if last and last.sources:
            for name, state in last.sources.items():
                self._sources_text.insert(tk.END, f"• {name}: {state}\n")
        else:
            self._sources_text.insert(tk.END, "No source details available.")
        self._sources_text.configure(state=tk.DISABLED)

        can_toggle = vm.can_toggle_pause
        self._pause_1h_btn.configure(state=tk.NORMAL if can_toggle and not vm.is_paused else tk.DISABLED)
        self._pause_tmrw_btn.configure(state=tk.NORMAL if can_toggle and not vm.is_paused else tk.DISABLED)
        self._resume_btn.configure(state=tk.NORMAL if can_toggle and vm.is_paused else tk.DISABLED)
