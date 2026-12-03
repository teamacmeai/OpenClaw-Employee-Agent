"""Consent screen: view privacy notice and withdraw consent."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable, Optional

from oc_desktop.viewmodels.consent_vm import ConsentViewModel


class ConsentScreen(ttk.Frame):
    """Displays the current privacy notice and allows consent withdrawal."""

    def __init__(
        self,
        parent: tk.Misc,
        vm: ConsentViewModel,
        on_refresh: Optional[Callable[[], None]] = None,
        on_withdraw: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent, padding=16)
        self.vm = vm
        self._on_refresh = on_refresh
        self._on_withdraw = on_withdraw

        header = ttk.Frame(self)
        header.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(header, text="Privacy Notice & Consent", font=("TkDefaultFont", 14, "bold")).pack(
            side=tk.LEFT
        )
        ttk.Button(
            header,
            text="Refresh",
            command=lambda: self._on_refresh and self._on_refresh(),
        ).pack(side=tk.RIGHT)

        self._version_var = tk.StringVar(value="Notice version: -")
        ttk.Label(self, textvariable=self._version_var).pack(anchor=tk.W, pady=(0, 6))

        self._notice_text = tk.Text(self, height=12, state=tk.DISABLED, wrap=tk.WORD)
        self._notice_text.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        self._withdraw_btn = ttk.Button(
            self, text="Withdraw Consent", command=self._handle_withdraw
        )
        self._withdraw_btn.pack(anchor=tk.W)

        self._status_var = tk.StringVar(value="")
        ttk.Label(self, textvariable=self._status_var).pack(anchor=tk.W, pady=(6, 0))

    def _handle_withdraw(self) -> None:
        confirmed = messagebox.askyesno(
            "Withdraw Consent",
            "Withdrawing consent will stop activity capture on this device. Continue?",
            parent=self,
        )
        if confirmed and self._on_withdraw:
            self._on_withdraw()

    def render(self) -> None:
        self._version_var.set(f"Notice version: {self.vm.notice_version or '-'}")
        self._notice_text.configure(state=tk.NORMAL)
        self._notice_text.delete("1.0", tk.END)
        self._notice_text.insert("1.0", self.vm.notice_markdown or "No notice loaded.")
        self._notice_text.configure(state=tk.DISABLED)
        if self.vm.withdrawn:
            self._status_var.set("Consent withdrawn. Activity capture is stopped.")
            self._withdraw_btn.configure(state=tk.DISABLED)
        else:
            self._status_var.set("")
            self._withdraw_btn.configure(state=tk.NORMAL)
