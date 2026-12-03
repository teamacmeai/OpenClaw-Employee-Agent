"""Activity log screen: Pending and Sent tabs, filters, and transparency panels."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from oc_desktop.viewmodels.activity_vm import NEVER_CAPTURED_ITEMS, ActivityLogViewModel


class ActivityScreen(ttk.Frame):
    """Displays Pending/Sent activity metadata with filters and privacy transparency."""

    def __init__(
        self,
        parent: tk.Misc,
        vm: ActivityLogViewModel,
        on_refresh: Optional[Callable[[str], None]] = None,
    ) -> None:
        super().__init__(parent, padding=16)
        self.vm = vm
        self._on_refresh = on_refresh

        ttk.Label(self, text="Activity Log", font=("TkDefaultFont", 14, "bold")).pack(
            anchor=tk.W, pady=(0, 4)
        )
        ttk.Label(
            self,
            text="This is exactly what is sent to the server (metadata only).",
            foreground="#1d4ed8",
        ).pack(anchor=tk.W, pady=(0, 8))

        tabs = ttk.Frame(self)
        tabs.pack(fill=tk.X, pady=(0, 6))
        ttk.Button(tabs, text="Pending", command=lambda: self._switch_tab("pending")).pack(
            side=tk.LEFT, padx=(0, 6)
        )
        ttk.Button(tabs, text="Sent", command=lambda: self._switch_tab("sent")).pack(
            side=tk.LEFT, padx=(0, 12)
        )

        ttk.Label(tabs, text="Kind:").pack(side=tk.LEFT)
        self._kind_var = tk.StringVar(value=vm.kind_filter)
        ttk.Entry(tabs, textvariable=self._kind_var, width=14).pack(side=tk.LEFT, padx=(4, 8))

        ttk.Label(tabs, text="Day (YYYY-MM-DD):").pack(side=tk.LEFT)
        self._day_var = tk.StringVar(value=vm.day_filter)
        ttk.Entry(tabs, textvariable=self._day_var, width=12).pack(side=tk.LEFT, padx=(4, 8))

        ttk.Button(tabs, text="Apply", command=self._apply_filters).pack(side=tk.LEFT)

        columns = ("occurred_at", "source_type", "event_kind", "subject")
        self._tree = ttk.Treeview(self, columns=columns, show="headings", height=10)
        for col, heading in [
            ("occurred_at", "Time (UTC)"),
            ("source_type", "Source"),
            ("event_kind", "Kind"),
            ("subject", "Subject"),
        ]:
            self._tree.heading(col, text=heading)
            self._tree.column(col, width=140, anchor=tk.W)
        self._tree.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        never_frame = ttk.LabelFrame(self, text="What is never captured", padding=8)
        never_frame.pack(fill=tk.X)
        ttk.Label(
            never_frame,
            text=" • ".join(NEVER_CAPTURED_ITEMS),
            wraplength=540,
            justify=tk.LEFT,
        ).pack(anchor=tk.W)

    def _switch_tab(self, tab: str) -> None:
        self.vm.set_tab(tab)
        if self._on_refresh:
            self._on_refresh(self.vm.active_tab)

    def _apply_filters(self) -> None:
        self.vm.set_filters(self._kind_var.get(), self._day_var.get())
        self.render()

    def render(self) -> None:
        for row_id in self._tree.get_children():
            self._tree.delete(row_id)
        for item in self.vm.filtered_items:
            self._tree.insert(
                "",
                tk.END,
                values=(item.occurred_at, item.source_type, item.event_kind, item.subject),
            )
