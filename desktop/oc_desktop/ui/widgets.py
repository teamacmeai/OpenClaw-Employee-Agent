"""Reusable Tkinter widgets: status bar, error banner, loading indicator."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional


class ErrorBanner(ttk.Frame):
    """Dismissible error banner at the top of the content area."""

    def __init__(self, parent: tk.Misc, on_dismiss: Optional[Callable[[], None]] = None) -> None:
        super().__init__(parent, padding=(8, 6))
        self._on_dismiss = on_dismiss
        self._label = ttk.Label(self, text="", foreground="#8b0000")
        self._label.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self._dismiss_btn = ttk.Button(self, text="Dismiss", command=self._handle_dismiss)
        self._dismiss_btn.pack(side=tk.RIGHT)

    def _handle_dismiss(self) -> None:
        self.hide()
        if self._on_dismiss:
            self._on_dismiss()

    def show(self, message: str) -> None:
        self._label.configure(text=message)
        if not self.winfo_ismapped():
            self.pack(side=tk.TOP, fill=tk.X, padx=8, pady=(8, 0))

    def hide(self) -> None:
        if self.winfo_ismapped():
            self.pack_forget()


class StatusBar(ttk.Frame):
    """Bottom status bar showing connection state and loading indicator."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, padding=(8, 4))
        self._status_label = ttk.Label(self, text="Connecting...")
        self._status_label.pack(side=tk.LEFT)
        self._loading_label = ttk.Label(self, text="")
        self._loading_label.pack(side=tk.RIGHT)

    def set_status(self, text: str) -> None:
        self._status_label.configure(text=text)

    def set_loading(self, loading: bool) -> None:
        self._loading_label.configure(text="Refreshing..." if loading else "")
