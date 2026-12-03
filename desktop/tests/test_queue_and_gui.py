"""Tests for queue polling hand-over, single-instance lock, and Tk smoke test."""

from __future__ import annotations

import queue
import tkinter as tk
from pathlib import Path

import pytest

from oc_desktop.api.errors import CollectorNotRunningError
from oc_desktop.api.local import CollectorStatus
from oc_desktop.app import UiEvent, drain_ui_queue
from oc_desktop.single_instance import SingleInstanceGuard
from oc_desktop.ui.shell import MainShell
from oc_desktop.viewmodels.shell_vm import ShellViewModel
from oc_desktop.viewmodels.status_vm import ConnectionState


def test_drain_ui_queue_updates_viewmodel() -> None:
    q: queue.Queue[UiEvent] = queue.Queue()
    vm = ShellViewModel()
    shown = []
    quit_called = []

    q.put(UiEvent("loading", True))
    q.put(UiEvent("status", CollectorStatus(enrolled=True, paused=False, revoked=False)))
    q.put(UiEvent("show"))

    changed = drain_ui_queue(
        q,
        vm,
        on_show=lambda: shown.append(True),
        on_quit=lambda: quit_called.append(True),
    )
    assert changed is True
    assert vm.status_vm.state == ConnectionState.CONNECTED
    assert vm.is_loading is False
    assert vm.banner_error is None
    assert shown == [True]
    assert quit_called == []

    q.put(UiEvent("error", CollectorNotRunningError("offline")))
    changed = drain_ui_queue(q, vm)
    assert changed is True
    assert vm.status_vm.state == ConnectionState.COLLECTOR_NOT_RUNNING
    assert vm.banner_error == "offline"


def test_single_instance_lock_file_fallback(tmp_path: Path) -> None:
    lock_path = tmp_path / "desktop.lock"
    g1 = SingleInstanceGuard(lock_file=lock_path)
    g2 = SingleInstanceGuard(lock_file=lock_path)
    assert g1._acquire_lock_file() is True
    assert g2._acquire_lock_file() is False
    g1.release()
    assert g2._acquire_lock_file() is True
    g2.release()


def test_tk_shell_smoke() -> None:
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"No display available for Tk smoke test: {exc}")
    try:
        root.withdraw()
        vm = ShellViewModel()
        shell = MainShell(root, vm)
        shell.pack()
        shell.render()
    finally:
        root.destroy()
