"""Placeholder screen for PH-16 (real screens implemented in PH-17)."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk


class PlaceholderScreen(ttk.Frame):
    """Simple placeholder screen showing the section title and description."""

    def __init__(self, parent: tk.Misc, title: str, description: str) -> None:
        super().__init__(parent, padding=16)
        ttk.Label(self, text=title, font=("TkDefaultFont", 14, "bold")).pack(
            anchor=tk.W, pady=(0, 8)
        )
        ttk.Label(self, text=description, wraplength=460).pack(anchor=tk.W)
