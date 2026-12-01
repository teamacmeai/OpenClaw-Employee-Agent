from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

from oc_collector.sources.browser_bridge import (
    BrowserBridgeState,
    SessionStitcher,
    create_browser_bridge_server,
)


def _request(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: dict | None = None,
) -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=3) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def _start_server(state: BrowserBridgeState):
    server = create_browser_bridge_server(state, port=0)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server, f"http://127.0.0.1:{server.server_port}"


def test_origin_and_bearer_auth_enforced() -> None:
    policy = {"browser_tracking_enabled": True, "work_domains": ["github.com"], "private_domains": [], "denied_domains": []}
    state = BrowserBridgeState(pairing_secret="secret-123", get_policy=lambda: policy)
    server, base = _start_server(state)
    try:
        code, _ = _request(f"{base}/browser/policy", headers={"Authorization": "Bearer secret-123"})
        assert code == 403

        code, _ = _request(
            f"{base}/browser/policy",
            headers={"Origin": "https://evil.example", "Authorization": "Bearer secret-123"},
        )
        assert code == 403

        code, _ = _request(
            f"{base}/browser/policy",
            headers={"Origin": "chrome-extension://abcdef", "Authorization": "Bearer wrong"},
        )
        assert code == 401

        code, data = _request(
            f"{base}/browser/policy",
            headers={"Origin": "chrome-extension://abcdef", "Authorization": "Bearer secret-123"},
        )
        assert code == 200
        assert data["work_domains"] == ["github.com"]
    finally:
        server.shutdown()
        server.server_close()


def test_tracking_disabled_refuses_all_routes() -> None:
    policy = {"browser_tracking_enabled": False, "work_domains": [], "private_domains": [], "denied_domains": []}
    state = BrowserBridgeState(pairing_secret="secret-123", get_policy=lambda: policy)
    server, base = _start_server(state)
    headers = {"Origin": "chrome-extension://abcdef", "Authorization": "Bearer secret-123"}
    try:
        code, data = _request(f"{base}/browser/policy", headers=headers)
        assert code == 403
        assert data["error"] == "browser_tracking_disabled"

        code, _ = _request(f"{base}/browser/events", method="POST", headers=headers, body={"domains": {"github.com": 10}})
        assert code == 403
    finally:
        server.shutdown()
        server.server_close()


def test_rate_limit_enforced() -> None:
    policy = {"browser_tracking_enabled": True, "work_domains": [], "private_domains": [], "denied_domains": []}
    state = BrowserBridgeState(pairing_secret="secret-123", get_policy=lambda: policy, rate_limit_per_minute=2)
    server, base = _start_server(state)
    headers = {"Origin": "chrome-extension://abcdef", "Authorization": "Bearer secret-123"}
    try:
        assert _request(f"{base}/browser/policy", headers=headers)[0] == 200
        assert _request(f"{base}/browser/policy", headers=headers)[0] == 200
        code, data = _request(f"{base}/browser/policy", headers=headers)
        assert code == 429
        assert data["error"] == "rate_limited"
    finally:
        server.shutdown()
        server.server_close()


def test_denylist_defence_in_depth_and_session_stitching() -> None:
    emitted_batches: list[list[dict]] = []
    policy = {
        "browser_tracking_enabled": True,
        "work_domains": ["github.com"],
        "private_domains": ["mail.google.com"],
        "denied_domains": ["bank.example.com"],
    }
    state = BrowserBridgeState(
        pairing_secret="secret-123",
        get_policy=lambda: policy,
        on_events=lambda evs: emitted_batches.append(evs),
    )
    server, base = _start_server(state)
    headers = {"Origin": "chrome-extension://abcdef", "Authorization": "Bearer secret-123"}
    try:
        code, _ = _request(
            f"{base}/browser/events",
            method="POST",
            headers=headers,
            body={
                "domains": {
                    "github.com": 40,
                    "mail.google.com": 30,
                    "sub.bank.example.com": 20,
                    "unknown.org": 10,
                },
                "other_seconds": 5,
                "open_tabs": 4,
            },
        )
        assert code == 200
        flushed = state.stitcher.flush_all()
        by_domain = {e["domain"]: e for e in flushed}
        assert by_domain["github.com"]["duration_seconds"] == 40
        assert by_domain["other"]["duration_seconds"] == 15
        assert "mail.google.com" not in by_domain
        assert "sub.bank.example.com" not in by_domain
    finally:
        server.shutdown()
        server.server_close()


def test_session_stitcher_merges_within_120s_and_splits_after() -> None:
    stitcher = SessionStitcher(gap_seconds=120)
    assert stitcher.ingest(1000.0, {"github.com": 30}, 0, 3) == []
    assert stitcher.ingest(1060.0, {"github.com": 45}, 0, 4) == []
    emitted = stitcher.ingest(1250.0, {"github.com": 20}, 0, 2)
    assert len(emitted) == 1
    assert emitted[0]["domain"] == "github.com"
    assert emitted[0]["duration_seconds"] == 75
    rest = stitcher.flush_all()
    assert len(rest) == 1
    assert rest[0]["duration_seconds"] == 20
