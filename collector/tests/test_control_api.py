from datetime import datetime, timedelta, timezone
import json
import logging
from pathlib import Path
import sys
import urllib.error
import urllib.request
import pytest
import httpx

from oc_collector.config import CollectorConfig
from oc_collector.consent import ConsentGate
from oc_collector.control.server import ControlServer, ControlState
from oc_collector.models import RawEvent
from oc_collector.policy import PolicySyncer, merge_policy, validate_allowlisted_root
from oc_collector.security_storage import SecureTokenStore, dpapi_protect, dpapi_unprotect
from oc_collector.spool import SpoolStorage


def _make_raw_event(event_id: str, kind: str = "app_focus") -> RawEvent:
    return RawEvent(
        source_type="app",
        source_name="test",
        payload={
            "event_id": event_id,
            "source_type": "app",
            "source_name": "test",
            "event_kind": kind,
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            "duration_seconds": 10,
            "subject": "code.exe",
            "container": "workspace",
            "metrics": {},
            "attributes": {},
        },
    )


def _request(
    port: int,
    method: str,
    path: str,
    token: str | None = None,
    body: dict | None = None,
    extra_headers: dict | None = None,
):
    url = f"http://127.0.0.1:{port}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    if data is not None:
        headers["Content-Type"] = "application/json"
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


@pytest.fixture
def control_env(tmp_path: Path):
    app_dir = tmp_path / "appdata"
    config = CollectorConfig(
        backend_url="http://localhost:8000",
        spool_db_path=str(tmp_path / "spool.db"),
        consent_file_path=str(tmp_path / "consent.json"),
        local_app_data_dir=str(app_dir),
    )
    spool = SpoolStorage(config.spool_db_path)
    consent = ConsentGate(config.consent_file_path)
    token_store = SecureTokenStore(app_dir)
    state = ControlState(
        config=config,
        spool=spool,
        consent=consent,
        token_store=token_store,
        process_lister=lambda: ["code.exe", "python.exe"],
    )
    server = ControlServer(state, port=0)
    server.start()
    try:
        yield server, state
    finally:
        server.stop()


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows-only")
def test_dpapi_round_trip():
    secret = b"ocd_test_secret_token_12345"
    encrypted = dpapi_protect(secret)
    assert encrypted != secret
    assert dpapi_unprotect(encrypted) == secret


def test_control_security_auth_origin_and_host(control_env):
    server, _ = control_env
    port = server.port
    secret = server.bearer_secret

    # Missing auth -> 401
    code, _ = _request(port, "GET", "/status", token=None)
    assert code == 401

    # Wrong auth -> 401
    code, _ = _request(port, "GET", "/status", token="wrong-secret")
    assert code == 401

    # Origin header -> 403
    code, body = _request(port, "GET", "/status", token=secret, extra_headers={"Origin": "https://evil.example"})
    assert code == 403
    assert body["error"] == "origin_forbidden"

    # Bad Host header -> 403
    code, body = _request(port, "GET", "/status", token=secret, extra_headers={"Host": "evil.example:80"})
    assert code == 403
    assert body["error"] == "invalid_host"

    # Valid request -> 200
    code, body = _request(port, "GET", "/status", token=secret)
    assert code == 200
    assert "collector_version" in body


def test_settings_locked_org_entries_and_root_validation(control_env, tmp_path: Path):
    server, state = control_env
    port = server.port
    secret = server.bearer_secret

    state.policy_syncer.org_policy = {
        "version": 3,
        "denied_apps": ["org_blocked.exe"],
        "denied_domains": ["social.example"],
        "work_domains": ["corp.example"],
        "browser_tracking_enabled": False,
    }

    valid_dir = tmp_path / "projects"
    valid_dir.mkdir()

    # Invalid root (non-existent) -> 400
    code, body = _request(
        port,
        "PUT",
        "/settings",
        token=secret,
        body={"allowlisted_roots": [str(tmp_path / "does_not_exist")]},
    )
    assert code == 400
    assert body["error"] == "invalid_allowlisted_root"

    # Valid update attempting to drop org-locked entry
    code, body = _request(
        port,
        "PUT",
        "/settings",
        token=secret,
        body={
            "allowlisted_roots": [str(valid_dir)],
            "ignored_apps": ["spotify.exe"],
            "private_domains": ["bank.example"],
        },
    )
    assert code == 200
    denied_apps = {x["value"]: x["locked"] for x in body["denied_apps"]}
    assert denied_apps["org_blocked.exe"] is True
    assert denied_apps["spotify.exe"] is False
    assert body["browser_tracking_enabled"] is False


def test_policy_merge_precedence():
    org = {
        "version": 2,
        "denied_apps": ["games.exe"],
        "denied_domains": ["video.example"],
        "browser_tracking_enabled": False,
    }
    local = {
        "ignored_apps": ["games.exe", "music.exe"],
        "private_domains": ["video.example", "personal.example"],
        "allowlisted_roots": [],
        "private_folders": [],
        "private_apps": [],
    }
    merged = merge_policy(org, local)
    assert merged["browser_tracking_enabled"] is False
    assert merged["denied_apps"] == [
        {"value": "games.exe", "locked": True},
        {"value": "music.exe", "locked": False},
    ]


def test_policy_sync_revoked_device(control_env, tmp_path: Path):
    server, state = control_env
    state.source_states["app_focus"] = {"state": "active", "reason": "ok"}

    transport = httpx.MockTransport(lambda req: httpx.Response(401, json={"detail": "revoked"}))
    client = httpx.Client(transport=transport)
    syncer = PolicySyncer(
        backend_url="http://localhost:8000",
        token_loader=lambda: "ocd_fake",
        cache_path=tmp_path / "org_policy.json",
        client=client,
        on_revoked=state.mark_revoked,
    )
    state.policy_syncer = syncer
    result = syncer.sync_once()
    assert result == "revoked"
    assert state.revoked is True
    assert state.source_states["app_focus"]["state"] == "stopped"

    code, body = _request(server.port, "GET", "/status", token=server.bearer_secret)
    assert code == 200
    assert body["revoked"] is True


def test_sent_log_retention_and_events_query(control_env):
    server, state = control_env
    ev1 = _make_raw_event("ev-1", "app_focus")
    ev2 = _make_raw_event("ev-2", "file_edit")
    state.spool.append_event(ev1)
    state.spool.append_event(ev2)

    # Pending query
    code, body = _request(server.port, "GET", "/events?state=pending&kind=app_focus", token=server.bearer_secret)
    assert code == 200
    assert len(body["events"]) == 1
    assert body["events"][0]["event_id"] == "ev-1"

    # Mark batch sent -> moves to sent_log
    state.spool.create_batch("b-1", datetime.now(timezone.utc).isoformat(), max_events=10)
    state.spool.mark_batch_sent("b-1")
    assert state.spool.count_sent_log() == 2

    code, body = _request(server.port, "GET", "/events?state=sent&kind=file_edit", token=server.bearer_secret)
    assert code == 200
    assert len(body["events"]) == 1
    assert body["events"][0]["event_id"] == "ev-2"


def test_pairing_code_and_no_secrets_in_logs(control_env, caplog):
    server, state = control_env
    caplog.set_level(logging.DEBUG, logger="oc_collector")

    # Pairing code create & rotate
    code, body1 = _request(server.port, "POST", "/browser/pairing-code", token=server.bearer_secret, body={})
    assert code == 200
    code, body2 = _request(server.port, "POST", "/browser/pairing-code", token=server.bearer_secret, body={"rotate": True})
    assert code == 200
    assert body1["pairing_code"] != body2["pairing_code"]

    # Enroll with mock backend
    enroll_code = "ABCD-EFGH-JKLM"
    device_tok = "ocd_super_secret_device"
    user_tok = "ocu_super_secret_user"
    transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "device_token": device_tok,
                "user_token": user_tok,
                "policy": {"version": 1, "browser_tracking_enabled": False},
            },
        )
    )
    state.enroll_client = httpx.Client(transport=transport)

    # Mock DPAPI on non-Windows if needed
    if sys.platform != "win32":
        saved = {}
        state.token_store.save_token = lambda k, v: saved.__setitem__(k, v)
        state.token_store.load_token = lambda k: saved.get(k)

    code, body = _request(
        server.port,
        "POST",
        "/enroll",
        token=server.bearer_secret,
        body={"server_url": "http://localhost:8000", "code": enroll_code, "accepted_notice_version": "1.0"},
    )
    assert code == 200
    assert body["enrolled"] is True

    # Ensure no secret appears in any log line
    all_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert enroll_code not in all_logs
    assert device_tok not in all_logs
    assert user_tok not in all_logs
    assert server.bearer_secret not in all_logs
