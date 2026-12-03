"""Tests for LocalControlClient and ServerClient using httpx.MockTransport."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from oc_desktop.api.errors import (
    CollectorAuthError,
    CollectorNotRunningError,
    ServerApiError,
    ServerSessionUnavailableError,
)
from oc_desktop.api.local import LocalControlClient, ServerSession
from oc_desktop.api.server import ServerClient


def _write_control_files(tmp_path: Path, port: int = 19001, secret: str = "sec-xyz") -> tuple[Path, Path]:
    cjson = tmp_path / "control.json"
    csec = tmp_path / "control.secret"
    cjson.write_text(json.dumps({"port": port}), encoding="utf-8")
    csec.write_text(secret, encoding="utf-8")
    return cjson, csec


def test_local_client_missing_control_json(tmp_path: Path) -> None:
    client = LocalControlClient(tmp_path / "control.json", tmp_path / "control.secret")
    with pytest.raises(CollectorNotRunningError):
        client.get_status()


def test_local_client_missing_secret(tmp_path: Path) -> None:
    cjson = tmp_path / "control.json"
    cjson.write_text(json.dumps({"port": 19001}), encoding="utf-8")
    client = LocalControlClient(cjson, tmp_path / "control.secret")
    with pytest.raises(CollectorAuthError):
        client.get_status()


def test_local_client_get_status_and_auth_header(tmp_path: Path) -> None:
    cjson, csec = _write_control_files(tmp_path, port=19001, secret="super-secret-token")
    captured_auth: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_auth.append(request.headers.get("Authorization", ""))
        assert request.url.path == "/status"
        return httpx.Response(
            200,
            json={
                "enrolled": True,
                "paused": False,
                "revoked": False,
                "consent_version": "v1",
                "spool_counts": {"unbatched": 2, "pending_batches": 1, "total": 3, "sent_log": 5},
                "collector_version": "0.1.0",
                "policy_version": 4,
                "sources": {},
            },
        )

    client = LocalControlClient(cjson, csec, transport=httpx.MockTransport(handler))
    st = client.get_status()
    assert captured_auth == ["Bearer super-secret-token"]
    assert st.enrolled is True
    assert st.paused is False
    assert st.spool_counts.unbatched == 2
    assert st.policy_version == 4


def test_local_client_pause_resume(tmp_path: Path) -> None:
    cjson, csec = _write_control_files(tmp_path)
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(f"{request.method} {request.url.path}")
        return httpx.Response(200, json={"ok": True})

    client = LocalControlClient(cjson, csec, transport=httpx.MockTransport(handler))
    client.pause()
    client.resume()
    assert calls == ["POST /pause", "POST /resume"]


def test_local_client_server_session_unavailable(tmp_path: Path) -> None:
    cjson, csec = _write_control_files(tmp_path)

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"server_url": "http://127.0.0.1:8000", "user_token": None})

    client = LocalControlClient(cjson, csec, transport=httpx.MockTransport(handler))
    with pytest.raises(ServerSessionUnavailableError):
        client.get_server_session()


def test_server_client_never_leaks_token_in_error() -> None:
    secret_token = "ocu_very_secret_token_12345"

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"detail": "bad token"})

    client = ServerClient(
        session_provider=lambda: ServerSession("http://localhost:8000", secret_token),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ServerApiError) as exc_info:
        client.get_health()
    assert secret_token not in exc_info.value.user_message
    assert secret_token not in str(exc_info.value)
