"""Reports screen: list by day and read-only Markdown report viewer."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from oc_desktop.viewmodels.reports_vm import ReportsViewModel


class ReportsScreen(ttk.Frame):
    """Displays daily reports list and renders Markdown using Tk text tags."""

    def __init__(
        self,
        parent: tk.Misc,
        vm: ReportsViewModel,
        on_refresh: Optional[Callable[[], None]] = None,
        on_select_day: Optional[Callable[[str], None]] = None,
    ) -> None:
        super().__init__(parent, padding=16)
        self.vm = vm
        self._on_refresh = on_refresh
        self._on_select_day = on_select_day

        header = ttk.Frame(self)
        header.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(header, text="Daily Reports", font=("TkDefaultFont", 14, "bold")).pack(
            side=tk.LEFT
        )
        ttk.Button(
            header,
            text="Refresh",
            command=lambda: self._on_refresh and self._on_refresh(),
        ).pack(side=tk.RIGHT)

        paned = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(paned, width=160)
        self._days_lb = tk.Listbox(left, width=18)
        self._days_lb.pack(fill=tk.BOTH, expand=True)
        self._days_lb.bind("<<ListboxSelect>>", self._handle_select)
        paned.add(left, weight=1)

        right = ttk.Frame(paned)
        self._viewer = tk.Text(right, state=tk.DISABLED, wrap=tk.WORD, padx=8, pady=8)
        self._viewer.tag_configure("h1", font=("TkDefaultFont", 14, "bold"))
        self._viewer.tag_configure("h2", font=("TkDefaultFont", 12, "bold"))
        self._viewer.tag_configure("h3", font=("TkDefaultFont", 10, "bold"))
        self._viewer.tag_configure("bold", font=("TkDefaultFont", 10, "bold"))
        self._viewer.tag_configure("code", font=("TkFixedFont", 9), background="#f3f4f6")
        self._viewer.tag_configure("bullet", lmargin1=12, lmargin2=24)
        self._viewer.pack(fill=tk.BOTH, expand=True)
        paned.add(right, weight=3)

    def _handle_select(self, _event: tk.Event) -> None:
        sel = self._days_lb.curselection()
        if not sel:
            return
        day = self._days_lb.get(sel[0])
        if self._on_select_day:
            self._on_select_day(day)

    def render(self) -> None:
        self._days_lb.delete(0, tk.END)
        for report in self.vm.reports:
            self._days_lb.insert(tk.END, report.report_day)

        self._viewer.configure(state=tk.NORMAL)
        self._viewer.delete("1.0", tk.END)
        for line_segments in self.vm.parsed_lines:
            for seg in line_segments:
                if seg.tag:
                    self._viewer.insert(tk.END, seg.text, (seg.tag,))
                else:
                    self._viewer.insert(tk.END, seg.text)
            self._viewer.insert(tk.END, "\n")
        self._viewer.configure(state=tk.DISABLED)
