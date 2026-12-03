"""Tests for pure-Python StatusViewModel and ShellViewModel."""

from __future__ import annotations

from oc_desktop.api.errors import CollectorAuthError, CollectorNotRunningError
from oc_desktop.api.local import CollectorStatus
from oc_desktop.viewmodels.shell_vm import ScreenId, ShellViewModel
from oc_desktop.viewmodels.status_vm import ConnectionState, StatusViewModel


def test_status_vm_all_states() -> None:
    vm = StatusViewModel()
    assert vm.state == ConnectionState.COLLECTOR_NOT_RUNNING

    assert vm.apply_status(CollectorStatus(enrolled=False, paused=False, revoked=False)) == ConnectionState.NOT_ENROLLED
    assert vm.can_toggle_pause is False

    assert vm.apply_status(CollectorStatus(enrolled=True, paused=False, revoked=True)) == ConnectionState.REVOKED
    assert vm.can_toggle_pause is False

    assert vm.apply_status(CollectorStatus(enrolled=True, paused=True, revoked=False)) == ConnectionState.PAUSED
    assert vm.is_paused is True
    assert vm.can_toggle_pause is True

    assert (
        vm.apply_status(
            CollectorStatus(enrolled=True, paused=False, revoked=False, outside_working_hours=True)
        )
        == ConnectionState.OUTSIDE_WORKING_HOURS
    )
    assert vm.can_toggle_pause is True

    assert vm.apply_status(CollectorStatus(enrolled=True, paused=False, revoked=False)) == ConnectionState.CONNECTED
    assert vm.is_paused is False
    assert vm.can_toggle_pause is True


def test_status_vm_errors() -> None:
    vm = StatusViewModel()
    vm.apply_status(CollectorStatus(enrolled=True, paused=False, revoked=False))
    vm.apply_error(CollectorNotRunningError("down"))
    assert vm.state == ConnectionState.COLLECTOR_NOT_RUNNING
    assert vm.error_message == "down"

    vm.apply_error(CollectorAuthError("bad secret"))
    assert vm.error_message == "bad secret"


def test_shell_vm_navigation_and_banner() -> None:
    vm = ShellViewModel()
    assert vm.active_screen == ScreenId.STATUS
    vm.select_screen(ScreenId.PRIVACY)
    assert vm.active_screen == ScreenId.PRIVACY

    vm.set_loading(True)
    assert vm.is_loading is True
    vm.set_error("Something went wrong")
    assert vm.banner_error == "Something went wrong"
    vm.clear_error()
    assert vm.banner_error is None
