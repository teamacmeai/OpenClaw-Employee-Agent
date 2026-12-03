"""Enrollment wizard screen."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from oc_desktop.viewmodels.enrollment_vm import EnrollmentViewModel


class EnrollmentScreen(ttk.Frame):
    """Server URL, one-time code, privacy notice review, and enrollment submission."""

    def __init__(
        self,
        parent: tk.Misc,
        vm: EnrollmentViewModel,
        on_fetch_notice: Optional[Callable[[str], None]] = None,
        on_enroll: Optional[Callable[[str, str, str], None]] = None,
    ) -> None:
        super().__init__(parent, padding=16)
        self.vm = vm
        self._on_fetch_notice = on_fetch_notice
        self._on_enroll = on_enroll

        ttk.Label(self, text="Device Enrollment", font=("TkDefaultFont", 14, "bold")).pack(
            anchor=tk.W, pady=(0, 8)
        )

        form = ttk.Frame(self)
        form.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(form, text="Server URL:", width=16).grid(row=0, column=0, sticky=tk.W, pady=4)
        self._url_var = tk.StringVar(value=vm.server_url)
        ttk.Entry(form, textvariable=self._url_var, width=42).grid(
            row=0, column=1, sticky=tk.EW, pady=4
        )
        ttk.Button(form, text="Load Notice", command=self._handle_fetch_notice).grid(
            row=0, column=2, padx=(8, 0), pady=4
        )

        ttk.Label(form, text="Enrollment code:", width=16).grid(row=1, column=0, sticky=tk.W, pady=4)
        self._code_var = tk.StringVar(value=vm.code)
        ttk.Entry(form, textvariable=self._code_var, width=24).grid(
            row=1, column=1, sticky=tk.W, pady=4
        )

        ttk.Label(self, text="Privacy Notice", font=("TkDefaultFont", 11, "bold")).pack(
            anchor=tk.W, pady=(4, 4)
        )
        self._notice_text = tk.Text(self, height=10, state=tk.DISABLED, wrap=tk.WORD)
        self._notice_text.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        self._accept_var = tk.BooleanVar(value=vm.accepted)
        ttk.Checkbutton(
            self,
            text="I have read and accept the privacy notice",
            variable=self._accept_var,
            command=self._sync_vm,
        ).pack(anchor=tk.W, pady=(0, 8))

        self._msg_var = tk.StringVar(value="")
        ttk.Label(self, textvariable=self._msg_var).pack(anchor=tk.W, pady=(0, 6))

        self._enroll_btn = ttk.Button(self, text="Enroll Device", command=self._handle_enroll)
        self._enroll_btn.pack(anchor=tk.W)

    def _sync_vm(self) -> None:
        self.vm.server_url = self._url_var.get().strip()
        self.vm.code = self._code_var.get().strip()
        self.vm.accepted = bool(self._accept_var.get())

    def _handle_fetch_notice(self) -> None:
        self._sync_vm()
        if not self.vm.can_fetch_notice():
            self._msg_var.set("Server URL is required.")
            return
        if self._on_fetch_notice:
            self._on_fetch_notice(self.vm.server_url)

    def _handle_enroll(self) -> None:
        self._sync_vm()
        err = self.vm.validate_for_enroll()
        if err:
            self._msg_var.set(err)
            return
        if self._on_enroll:
            self._on_enroll(self.vm.server_url, self.vm.code, self.vm.notice_version)

    def render(self) -> None:
        self._notice_text.configure(state=tk.NORMAL)
        self._notice_text.delete("1.0", tk.END)
        self._notice_text.insert("1.0", self.vm.notice_markdown or "Click 'Load Notice' to review.")
        self._notice_text.configure(state=tk.DISABLED)
        self._accept_var.set(self.vm.accepted)
        if self.vm.enrolled:
            self._msg_var.set("Device enrolled successfully.")
        elif self.vm.error_message:
            self._msg_var.set(self.vm.error_message)
