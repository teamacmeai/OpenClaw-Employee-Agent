"""Terminal capture screen: PowerShell profile hook preview and confirmed install."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from oc_desktop.viewmodels.terminal_vm import TerminalCaptureViewModel


class TerminalScreen(ttk.Frame):
    """Shows the exact PowerShell hook snippet and installs/removes it with confirmation."""

    def __init__(self, parent: tk.Misc, vm: TerminalCaptureViewModel) -> None:
        super().__init__(parent, padding=16)
        self.vm = vm

        ttk.Label(self, text="Terminal Capture (PowerShell)", font=("TkDefaultFont", 14, "bold")).pack(
            anchor=tk.W, pady=(0, 8)
        )
        ttk.Label(self, text=f"Profile path: {vm.profile_path}").pack(anchor=tk.W, pady=(0, 6))

        self._snippet_text = tk.Text(self, height=8, state=tk.DISABLED, wrap=tk.NONE)
        self._snippet_text.pack(fill=tk.X, pady=(0, 8))
        self._snippet_text.configure(state=tk.NORMAL)
        self._snippet_text.insert("1.0", vm.snippet)
        self._snippet_text.configure(state=tk.DISABLED)

        btns = ttk.Frame(self)
        btns.pack(fill=tk.X, pady=(0, 8))
        self._install_btn = ttk.Button(
            btns, text="Backup & Install Hook", command=self._handle_install
        )
        self._install_btn.pack(side=tk.LEFT, padx=(0, 8))
        self._remove_btn = ttk.Button(btns, text="Remove Hook", command=self._handle_remove)
        self._remove_btn.pack(side=tk.LEFT)

        self._status_var = tk.StringVar(value="")
        ttk.Label(self, textvariable=self._status_var).pack(anchor=tk.W)
        self.render()

    def _handle_install(self) -> None:
        confirmed = messagebox.askyesno(
            "Confirm PowerShell Profile Edit",
            f"Back up and append the OpenClaw terminal hook to:\n{self.vm.profile_path}?",
            parent=self,
        )
        if not confirmed:
            return
        backup = self.vm.install_with_backup()
        self._status_var.set(
            f"Hook installed. Backup: {backup}" if backup else "Hook installed."
        )
        self.render()

    def _handle_remove(self) -> None:
        if self.vm.remove_hook():
            self._status_var.set("Hook removed from PowerShell profile.")
        else:
            self._status_var.set("Hook was not found in PowerShell profile.")
        self.render()

    def render(self) -> None:
        installed = self.vm.is_installed()
        self._install_btn.configure(state=tk.DISABLED if installed else tk.NORMAL)
        self._remove_btn.configure(state=tk.NORMAL if installed else tk.DISABLED)
