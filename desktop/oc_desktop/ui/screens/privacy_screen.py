"""Privacy lists screen: watched folders, private lists, org-locked entries, and pairing."""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, ttk
from typing import Callable, Optional

from oc_desktop.viewmodels.privacy_vm import PrivacyListsViewModel


class PrivacyScreen(ttk.Frame):
    """Manage local privacy lists, org-locked entries, and browser extension pairing."""

    def __init__(
        self,
        parent: tk.Misc,
        vm: PrivacyListsViewModel,
        on_save: Optional[Callable[[dict], None]] = None,
        on_generate_pairing_code: Optional[Callable[[], None]] = None,
        on_refresh_processes: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent, padding=16)
        self.vm = vm
        self._on_save = on_save
        self._on_generate_pairing_code = on_generate_pairing_code
        self._on_refresh_processes = on_refresh_processes
        self._running_processes: list[str] = []

        ttk.Label(self, text="Privacy Lists", font=("TkDefaultFont", 14, "bold")).pack(
            anchor=tk.W, pady=(0, 8)
        )

        lists_row = ttk.Frame(self)
        lists_row.pack(fill=tk.BOTH, expand=True)

        # Watched folders
        wf_frame = ttk.LabelFrame(lists_row, text="Folders to watch", padding=6)
        wf_frame.grid(row=0, column=0, sticky=tk.NSEW, padx=(0, 6), pady=(0, 6))
        self._watched_lb = tk.Listbox(wf_frame, height=4)
        self._watched_lb.pack(fill=tk.BOTH, expand=True)
        wf_btns = ttk.Frame(wf_frame)
        wf_btns.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(wf_btns, text="Add folder...", command=self._add_watched_folder).pack(
            side=tk.LEFT, padx=(0, 4)
        )
        ttk.Button(wf_btns, text="Remove", command=self._remove_watched_folder).pack(side=tk.LEFT)

        # Private folders
        pf_frame = ttk.LabelFrame(lists_row, text="Private folders", padding=6)
        pf_frame.grid(row=0, column=1, sticky=tk.NSEW, pady=(0, 6))
        self._private_lb = tk.Listbox(pf_frame, height=4)
        self._private_lb.pack(fill=tk.BOTH, expand=True)
        pf_btns = ttk.Frame(pf_frame)
        pf_btns.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(pf_btns, text="Add folder...", command=self._add_private_folder).pack(
            side=tk.LEFT, padx=(0, 4)
        )
        ttk.Button(pf_btns, text="Remove", command=self._remove_private_folder).pack(side=tk.LEFT)

        # Ignored apps
        app_frame = ttk.LabelFrame(lists_row, text="Ignored apps", padding=6)
        app_frame.grid(row=1, column=0, sticky=tk.NSEW, padx=(0, 6))
        self._apps_lb = tk.Listbox(app_frame, height=4)
        self._apps_lb.pack(fill=tk.BOTH, expand=True)
        app_entry_row = ttk.Frame(app_frame)
        app_entry_row.pack(fill=tk.X, pady=(4, 0))
        self._app_var = tk.StringVar()
        self._app_combo = ttk.Combobox(app_entry_row, textvariable=self._app_var, width=18)
        self._app_combo.pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(app_entry_row, text="Add", command=self._add_app).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(app_entry_row, text="Remove", command=self._remove_app).pack(side=tk.LEFT)

        # Private websites
        dom_frame = ttk.LabelFrame(lists_row, text="Private websites", padding=6)
        dom_frame.grid(row=1, column=1, sticky=tk.NSEW)
        self._domains_lb = tk.Listbox(dom_frame, height=4)
        self._domains_lb.pack(fill=tk.BOTH, expand=True)
        dom_entry_row = ttk.Frame(dom_frame)
        dom_entry_row.pack(fill=tk.X, pady=(4, 0))
        self._domain_var = tk.StringVar()
        ttk.Entry(dom_entry_row, textvariable=self._domain_var, width=18).pack(
            side=tk.LEFT, padx=(0, 4)
        )
        ttk.Button(dom_entry_row, text="Add", command=self._add_domain).pack(
            side=tk.LEFT, padx=(0, 4)
        )
        ttk.Button(dom_entry_row, text="Remove", command=self._remove_domain).pack(side=tk.LEFT)

        lists_row.columnconfigure(0, weight=1)
        lists_row.columnconfigure(1, weight=1)
        lists_row.rowconfigure(0, weight=1)
        lists_row.rowconfigure(1, weight=1)

        # Browser pairing section
        pair_frame = ttk.LabelFrame(self, text="Browser Extension Pairing", padding=8)
        pair_frame.pack(fill=tk.X, pady=(8, 0))
        self._browser_state_var = tk.StringVar(value="Disconnected")
        ttk.Label(pair_frame, textvariable=self._browser_state_var).pack(side=tk.LEFT, padx=(0, 12))
        self._pairing_var = tk.StringVar(value="")
        ttk.Entry(pair_frame, textvariable=self._pairing_var, state="readonly", width=16).pack(
            side=tk.LEFT, padx=(0, 6)
        )
        ttk.Button(pair_frame, text="Copy", command=self._copy_pairing_code).pack(
            side=tk.LEFT, padx=(0, 6)
        )
        ttk.Button(
            pair_frame,
            text="New Pairing Code",
            command=lambda: self._on_generate_pairing_code and self._on_generate_pairing_code(),
        ).pack(side=tk.LEFT)
        self._bridge_info_var = tk.StringVar(value="Port: 18765 | Last rejection: none")
        ttk.Label(pair_frame, textvariable=self._bridge_info_var).pack(side=tk.LEFT, padx=(12, 0))

        self._status_var = tk.StringVar(value="")
        ttk.Label(self, textvariable=self._status_var).pack(anchor=tk.W, pady=(6, 0))

    def set_processes(self, processes: list[str]) -> None:
        self._running_processes = list(processes)
        self._app_combo["values"] = self._running_processes

    def _save(self) -> None:
        if self._on_save:
            self._on_save(self.vm.to_settings_payload())

    def _add_watched_folder(self) -> None:
        folder = filedialog.askdirectory(parent=self, title="Select folder to watch")
        if folder and self.vm.add_watched_folder(folder):
            self.render()
            self._save()

    def _remove_watched_folder(self) -> None:
        sel = self._watched_lb.curselection()
        if sel and self.vm.remove_watched_folder(self._watched_lb.get(sel[0])):
            self.render()
            self._save()

    def _add_private_folder(self) -> None:
        folder = filedialog.askdirectory(parent=self, title="Select private folder")
        if folder and self.vm.add_private_folder(folder):
            self.render()
            self._save()

    def _remove_private_folder(self) -> None:
        sel = self._private_lb.curselection()
        if sel and self.vm.remove_private_folder(self._private_lb.get(sel[0])):
            self.render()
            self._save()

    def _add_app(self) -> None:
        if self.vm.add_private_app(self._app_var.get()):
            self._app_var.set("")
            self.render()
            self._save()

    def _remove_app(self) -> None:
        sel = self._apps_lb.curselection()
        if not sel:
            return
        raw = self._apps_lb.get(sel[0])
        if raw.endswith(" (set by your organization)"):
            self._status_var.set("Org-mandated entries cannot be removed.")
            return
        if self.vm.remove_private_app(raw):
            self.render()
            self._save()

    def _add_domain(self) -> None:
        if self.vm.add_private_domain(self._domain_var.get()):
            self._domain_var.set("")
            self.render()
            self._save()

    def _remove_domain(self) -> None:
        sel = self._domains_lb.curselection()
        if not sel:
            return
        raw = self._domains_lb.get(sel[0])
        if raw.endswith(" (set by your organization)"):
            self._status_var.set("Org-mandated entries cannot be removed.")
            return
        if self.vm.remove_private_domain(raw):
            self.render()
            self._save()

    def _copy_pairing_code(self) -> None:
        code = self._pairing_var.get()
        if code:
            self.clipboard_clear()
            self.clipboard_append(code)
            self._status_var.set("Pairing code copied.")

    def render(self) -> None:
        self._watched_lb.delete(0, tk.END)
        for item in self.vm.allowlisted_roots:
            self._watched_lb.insert(tk.END, item)

        self._private_lb.delete(0, tk.END)
        for item in self.vm.private_folders:
            self._private_lb.insert(tk.END, item)

        self._apps_lb.delete(0, tk.END)
        for entry in self.vm.app_entries:
            label = f"{entry.value} (set by your organization)" if entry.locked_by_org else entry.value
            self._apps_lb.insert(tk.END, label)
            if entry.locked_by_org:
                self._apps_lb.itemconfigure(tk.END, fg="#6b7280")

        self._domains_lb.delete(0, tk.END)
        for entry in self.vm.domain_entries:
            label = f"{entry.value} (set by your organization)" if entry.locked_by_org else entry.value
            self._domains_lb.insert(tk.END, label)
            if entry.locked_by_org:
                self._domains_lb.itemconfigure(tk.END, fg="#6b7280")

        self._browser_state_var.set("Connected" if self.vm.browser_connected else "Disconnected")
        self._pairing_var.set(self.vm.pairing_code or "")
        rej = self.vm.last_rejection_code or "none"
        self._bridge_info_var.set(f"Port: {self.vm.bridge_port} | Last rejection: {rej}")
