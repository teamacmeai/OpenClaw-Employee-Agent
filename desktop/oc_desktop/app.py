"""Main desktop application, background polling, and queue hand-over."""

from __future__ import annotations

import logging
import queue
import threading
import tkinter as tk
from dataclasses import dataclass
from typing import Any, Optional

from oc_desktop.api.local import CollectorStatus, LocalControlClient
from oc_desktop.config import DesktopConfig
from oc_desktop.tray import TrayController
from oc_desktop.ui.shell import MainShell
from oc_desktop.viewmodels.shell_vm import ShellViewModel

logger = logging.getLogger("oc_desktop.app")


@dataclass(frozen=True)
class UiEvent:
    """Message passed from background/tray threads to the main Tk thread."""

    kind: str  # "status" | "error" | "loading" | "show" | "toggle_pause" | "quit"
    payload: Any = None


def drain_ui_queue(
    ui_queue: queue.Queue[UiEvent],
    view_model: ShellViewModel,
    on_show: Optional[Any] = None,
    on_toggle_pause: Optional[Any] = None,
    on_quit: Optional[Any] = None,
) -> bool:
    """Process all pending UiEvents on the main thread. Returns True if UI should re-render."""
    changed = False
    while True:
        try:
            event = ui_queue.get_nowait()
        except queue.Empty:
            break

        if event.kind == "status" and isinstance(event.payload, CollectorStatus):
            view_model.status_vm.apply_status(event.payload)
            view_model.clear_error()
            view_model.set_loading(False)
            changed = True
        elif event.kind == "error" and isinstance(event.payload, Exception):
            view_model.status_vm.apply_error(event.payload)
            view_model.set_error(view_model.status_vm.error_message)
            view_model.set_loading(False)
            changed = True
        elif event.kind == "loading":
            view_model.set_loading(bool(event.payload))
            changed = True
        elif event.kind == "show" and on_show is not None:
            on_show()
        elif event.kind == "toggle_pause" and on_toggle_pause is not None:
            on_toggle_pause()
        elif event.kind == "quit" and on_quit is not None:
            on_quit()
    return changed


class DesktopApp:
    """Coordinates Tk window, background status polling, and system tray."""

    def __init__(self, config: DesktopConfig, local_client: LocalControlClient) -> None:
        self.config = config
        self.local_client = local_client
        self.view_model = ShellViewModel()
        self.ui_queue: queue.Queue[UiEvent] = queue.Queue()
        self._stop_event = threading.Event()
        self._poll_thread: Optional[threading.Thread] = None

        self.root = tk.Tk()
        self.root.title(config.app_name)
        self.root.geometry("760x480")
        self.root.protocol("WM_DELETE_WINDOW", self._hide_to_tray)

        self.shell = MainShell(
            self.root,
            self.view_model,
            on_toggle_pause=self._request_toggle_pause,
        )
        self.shell.pack(fill=tk.BOTH, expand=True)

        self.tray = TrayController(
            app_name=config.app_name,
            on_open=lambda: self.ui_queue.put(UiEvent("show")),
            on_toggle_pause=lambda: self.ui_queue.put(UiEvent("toggle_pause")),
            on_quit=lambda: self.ui_queue.put(UiEvent("quit")),
            is_paused_provider=lambda: self.view_model.status_vm.is_paused,
        )

    def _hide_to_tray(self) -> None:
        self.root.withdraw()

    def _show_window(self) -> None:
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _request_toggle_pause(self) -> None:
        if not self.view_model.status_vm.can_toggle_pause:
            return
        currently_paused = self.view_model.status_vm.is_paused
        self.ui_queue.put(UiEvent("loading", True))

        def _worker() -> None:
            try:
                if currently_paused:
                    self.local_client.resume()
                else:
                    self.local_client.pause()
                status = self.local_client.get_status()
                self.ui_queue.put(UiEvent("status", status))
            except Exception as exc:  # noqa: BLE001
                logger.warning("Pause/resume failed: %s", type(exc).__name__)
                self.ui_queue.put(UiEvent("error", exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _poll_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                status = self.local_client.get_status()
                self.ui_queue.put(UiEvent("status", status))
            except Exception as exc:  # noqa: BLE001
                self.ui_queue.put(UiEvent("error", exc))
            self._stop_event.wait(self.config.poll_interval_seconds)

    def _process_queue(self) -> None:
        if self._stop_event.is_set():
            return
        if drain_ui_queue(
            self.ui_queue,
            self.view_model,
            on_show=self._show_window,
            on_toggle_pause=self._request_toggle_pause,
            on_quit=self.quit,
        ):
            self.shell.render()
        self.root.after(150, self._process_queue)

    def run(self) -> None:
        self.tray.start()
        self._poll_thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._poll_thread.start()
        self.root.after(100, self._process_queue)
        try:
            self.root.mainloop()
        finally:
            self.quit()

    def quit(self) -> None:
        if not self._stop_event.is_set():
            self._stop_event.set()
            self.tray.stop()
            try:
                self.root.quit()
                self.root.destroy()
            except tk.TclError:
                pass
