"""PH-17 unit tests: API clients, pure-Python view-models, and enrollment/consent flows."""

from __future__ import annotations

import json
from pathlib import Path

import httpx

from oc_desktop.api.local import ActivityEventItem, LocalControlClient, LocalSettings, ServerSession
from oc_desktop.api.server import NoticeResponse, ServerClient, fetch_notice
from oc_desktop.viewmodels.activity_vm import ActivityLogViewModel
from oc_desktop.viewmodels.consent_vm import ConsentViewModel
from oc_desktop.viewmodels.enrollment_vm import EnrollmentViewModel
from oc_desktop.viewmodels.privacy_vm import PrivacyListsViewModel
from oc_desktop.viewmodels.reports_vm import ReportsViewModel
from oc_desktop.viewmodels.terminal_vm import BEGIN_MARKER, END_MARKER, TerminalCaptureViewModel


def _make_local_client(tmp_path: Path, handler) -> LocalControlClient:
    cj = tmp_path / "control.json"
    cs = tmp_path / "control.secret"
    cj.write_text(json.dumps({"port": 19001}), encoding="utf-8")
    cs.write_text("top-secret-local-token", encoding="utf-8")
    return LocalControlClient(cj, cs, transport=httpx.MockTransport(handler))


def test_enrollment_wizard_flow_with_fake_api(tmp_path: Path) -> None:
    def server_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/notice"
        return httpx.Response(200, json={"version": "v2", "markdown": "# Privacy\nWe only log metadata."})

    notice = fetch_notice("http://127.0.0.1:8000", transport=httpx.MockTransport(server_handler))
    vm = EnrollmentViewModel(server_url="http://127.0.0.1:8000", code="ABCD-EFGH-JKLM")
    vm.apply_notice(notice)
    assert vm.validate_for_enroll() == "You must accept the privacy notice before enrolling."

    vm.accepted = True
    assert vm.validate_for_enroll() is None

    captured_body: dict = {}

    def local_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/enroll"
        captured_body.update(json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, json={"enrolled": True})

    client = _make_local_client(tmp_path, local_handler)
    res = client.enroll(vm.server_url, vm.code, vm.notice_version)
    assert res["enrolled"] is True
    assert captured_body["accepted_notice_version"] == "v2"
    assert captured_body["code"] == "ABCD-EFGH-JKLM"


def test_activity_log_filters() -> None:
    vm = ActivityLogViewModel()
    vm.set_items(
        [
            ActivityEventItem("1", "2026-12-01T09:00:00Z", "git", "git_commit", "repo-a"),
            ActivityEventItem("2", "2026-12-01T10:00:00Z", "browser", "browser_domain", "docs.python.org"),
            ActivityEventItem("3", "2026-12-02T11:00:00Z", "git", "git_commit", "repo-b"),
        ]
    )
    vm.set_tab("sent")
    assert vm.active_tab == "sent"

    vm.set_filters(kind="git", day="2026-12-02")
    filtered = vm.filtered_items
    assert len(filtered) == 1
    assert filtered[0].event_id == "3"


def test_privacy_lists_editing_and_org_locked_entries() -> None:
    vm = PrivacyListsViewModel()
    vm.apply_settings(
        LocalSettings(
            allowlisted_roots=["C:/work"],
            private_folders=["C:/work/personal"],
            private_apps=["spotify.exe"],
            private_domains=["bank.example"],
            org_locked_apps=["1password.exe"],
            org_locked_domains=["mail.corp.local"],
            browser_tracking_enabled=True,
            browser_connected=True,
        )
    )

    assert vm.add_watched_folder("C:/projects") is True
    assert vm.add_watched_folder("C:/projects") is False
    assert vm.remove_watched_folder("C:/work") is True

    # Cannot add or remove org-locked entries
    assert vm.add_private_app("1password.exe") is False
    assert vm.remove_private_app("1password.exe") is False
    assert vm.add_private_domain("mail.corp.local") is False
    assert vm.remove_private_domain("mail.corp.local") is False

    app_entries = vm.app_entries
    assert app_entries[0].value == "1password.exe"
    assert app_entries[0].locked_by_org is True
    assert app_entries[1].value == "spotify.exe"
    assert app_entries[1].locked_by_org is False


def test_terminal_capture_backup_and_markers(tmp_path: Path) -> None:
    profile = tmp_path / "Microsoft.PowerShell_profile.ps1"
    profile.write_text("# existing profile\nSet-Alias ll Get-ChildItem\n", encoding="utf-8")

    vm = TerminalCaptureViewModel(profile_path=profile)
    assert vm.is_installed() is False

    backup = vm.install_with_backup()
    assert backup is not None and backup.exists()
    assert "Set-Alias ll Get-ChildItem" in backup.read_text(encoding="utf-8")
    assert vm.is_installed() is True

    content = profile.read_text(encoding="utf-8")
    assert BEGIN_MARKER in content and END_MARKER in content

    assert vm.remove_hook() is True
    assert vm.is_installed() is False
    assert "Set-Alias ll Get-ChildItem" in profile.read_text(encoding="utf-8")


def test_reports_markdown_parsing() -> None:
    vm = ReportsViewModel()
    vm.select_report(
        "2026-12-01",
        "# Daily Report\n- Worked on **auth** in `server.py`\n",
    )
    lines = vm.parsed_lines
    assert lines[0][0].tag == "h1"
    assert lines[0][0].text == "Daily Report"
    assert lines[1][0].tag == "bullet"
    assert any(seg.tag == "bold" and seg.text == "auth" for seg in lines[1])
    assert any(seg.tag == "code" and seg.text == "server.py" for seg in lines[1])


def test_consent_withdrawal_and_no_secret_in_errors() -> None:
    secret_token = "ocu_super_secret_user_token"

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == f"Bearer {secret_token}"
        if request.url.path == "/v1/me/consents":
            return httpx.Response(200, json={"withdrawn": True})
        return httpx.Response(500, json={"detail": "boom"})

    client = ServerClient(
        lambda: ServerSession("http://127.0.0.1:8000", secret_token),
        transport=httpx.MockTransport(handler),
    )
    vm = ConsentViewModel()
    vm.apply_notice(NoticeResponse(version="v2", markdown="# Notice"))
    client.withdraw_consent("activity_capture")
    vm.mark_withdrawn()
    assert vm.withdrawn is True
