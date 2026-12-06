"""Loopback HTTP bridge for the Chromium browser extension."""

from __future__ import annotations

import hmac
import json
import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

MAX_BODY_BYTES = 64 * 1024
SESSION_GAP_SECONDS = 120

logger = logging.getLogger(__name__)


def _origin_scheme(origin: str | None) -> str:
    if not origin:
        return "absent"
    if "://" in origin:
        return origin.split("://", 1)[0].lower()
    return "invalid"


def _normalize_domain(domain: str) -> str:
    h = (domain or "").strip().lower().rstrip(".")
    if h.startswith("www."):
        h = h[4:]
    return h


def _matches_any(domain: str, patterns: list[str]) -> bool:
    for pat in patterns:
        norm = _normalize_domain(pat)
        if norm and (domain == norm or domain.endswith("." + norm)):
            return True
    return False


@dataclass
class _SessionState:
    start_ts: float
    last_ts: float
    duration_seconds: int = 0
    open_tabs: int = 0


class SessionStitcher:
    """Stitches per-minute browser intervals into sessions with up to 120s gap."""

    def __init__(self, gap_seconds: int = SESSION_GAP_SECONDS) -> None:
        self._gap = gap_seconds
        self._active: dict[str, _SessionState] = {}

    def ingest(
        self,
        now_ts: float,
        domains: dict[str, int],
        other_seconds: int,
        open_tabs: int,
    ) -> list[dict[str, Any]]:
        emitted: list[dict[str, Any]] = []
        seen_keys: set[str] = set()

        for dom, secs in domains.items():
            if secs <= 0:
                continue
            seen_keys.add(dom)
            self._update_key(dom, now_ts, int(secs), open_tabs, emitted)

        if other_seconds > 0:
            seen_keys.add("other")
            self._update_key("other", now_ts, int(other_seconds), open_tabs, emitted)

        for key in list(self._active.keys()):
            if key not in seen_keys and (now_ts - self._active[key].last_ts) > self._gap:
                emitted.append(self._to_event(key, self._active.pop(key)))

        return emitted

    def flush_all(self) -> list[dict[str, Any]]:
        emitted = [self._to_event(k, st) for k, st in self._active.items()]
        self._active.clear()
        return emitted

    def _update_key(
        self,
        key: str,
        now_ts: float,
        secs: int,
        open_tabs: int,
        emitted: list[dict[str, Any]],
    ) -> None:
        st = self._active.get(key)
        if st is not None and (now_ts - st.last_ts) <= self._gap:
            st.last_ts = now_ts
            st.duration_seconds += secs
            st.open_tabs = open_tabs
        else:
            if st is not None:
                emitted.append(self._to_event(key, st))
            self._active[key] = _SessionState(
                start_ts=now_ts,
                last_ts=now_ts,
                duration_seconds=secs,
                open_tabs=open_tabs,
            )

    @staticmethod
    def _to_event(key: str, st: _SessionState) -> dict[str, Any]:
        return {
            "event_type": "browser_activity",
            "ts": datetime.fromtimestamp(st.last_ts, tz=timezone.utc).isoformat(),
            "domain": key,
            "duration_seconds": st.duration_seconds,
            "open_tabs": st.open_tabs,
        }


@dataclass
class BrowserBridgeState:
    pairing_secret: str
    get_policy: Callable[[], dict[str, Any]]
    update_mark: Callable[[str, str], dict[str, Any]] | None = None
    on_events: Callable[[list[dict[str, Any]]], None] | None = None
    allowed_extension_ids: list[str] = field(default_factory=list)
    rate_limit_per_minute: int = 120
    stitcher: SessionStitcher = field(default_factory=SessionStitcher)
    last_rejection_code: str | None = None
    last_rejection_at: str | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _req_timestamps: list[float] = field(default_factory=list)

    def record_rejection(self, code: str) -> None:
        with self._lock:
            self.last_rejection_code = code
            self.last_rejection_at = datetime.now(timezone.utc).isoformat()

    def check_rate_limit(self, now: float) -> bool:
        with self._lock:
            cutoff = now - 60.0
            self._req_timestamps = [t for t in self._req_timestamps if t > cutoff]
            if len(self._req_timestamps) >= self.rate_limit_per_minute:
                return False
            self._req_timestamps.append(now)
            return True


class _BridgeHandler(BaseHTTPRequestHandler):
    server_version = "OpenClawBrowserBridge/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        return  # Never log headers, tokens, or request bodies.

    @property
    def state(self) -> BrowserBridgeState:
        return self.server.bridge_state  # type: ignore[attr-defined]

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        if status >= 400 and isinstance(payload.get("error"), str):
            self.state.record_rejection(payload["error"])
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _check_host(self) -> bool:
        expected = f"127.0.0.1:{self.server.server_port}"
        host = (self.headers.get("Host") or "").strip()
        if host != expected:
            self._send_json(403, {"error": "forbidden_host"})
            return False
        return True

    def _check_origin(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return True
        if not origin.startswith("chrome-extension://"):
            self._send_json(403, {"error": "forbidden_origin"})
            return False
        if self.state.allowed_extension_ids:
            ext_id = origin[len("chrome-extension://"):].split("/", 1)[0]
            if ext_id not in self.state.allowed_extension_ids:
                self._send_json(403, {"error": "extension_not_allowed"})
                return False
        return True

    def _check_auth(self) -> bool:
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            self._send_json(401, {"error": "unauthorized"})
            return False
        token = auth[len("Bearer "):]
        if not hmac.compare_digest(token, self.state.pairing_secret):
            self._send_json(401, {"error": "unauthorized"})
            return False
        return True

    def _check_common(self) -> dict[str, Any] | None:
        if not self._check_host():
            return None
        if not self._check_auth():
            return None
        if not self._check_origin():
            return None
        if not self.state.check_rate_limit(time.monotonic()):
            self._send_json(429, {"error": "rate_limited"})
            return None
        policy = self.state.get_policy()
        if not policy.get("browser_tracking_enabled", False):
            self._send_json(403, {"error": "tracking_disabled"})
            return None
        return policy

    def _read_json_body(self) -> dict[str, Any] | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"error": "payload_invalid"})
            return None
        if length < 0 or length > MAX_BODY_BYTES:
            self._send_json(413, {"error": "payload_too_large"})
            return None
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            self._send_json(400, {"error": "payload_invalid"})
            return None
        if not isinstance(data, dict):
            self._send_json(400, {"error": "payload_invalid"})
            return None
        return data

    def _log_request(self, method: str) -> None:
        route = self.path.split("?", 1)[0]
        scheme = _origin_scheme(self.headers.get("Origin"))
        logger.info("bridge request method=%s route=%s origin_scheme=%s", method, route, scheme)

    def do_GET(self) -> None:
        self._log_request("GET")
        policy = self._check_common()
        if policy is None:
            return
        if self.path == "/browser/policy":
            self._send_json(200, {
                "browser_tracking_enabled": bool(policy.get("browser_tracking_enabled", False)),
                "work_domains": list(policy.get("work_domains", [])),
                "private_domains": list(policy.get("private_domains", [])),
                "denied_domains": list(policy.get("denied_domains", [])),
            })
            return
        self._send_json(404, {"error": "not_found"})

    def do_POST(self) -> None:
        self._log_request("POST")
        policy = self._check_common()
        if policy is None:
            return
        body = self._read_json_body()
        if body is None:
            return

        if self.path == "/browser/mark":
            domain = _normalize_domain(str(body.get("domain", "")))
            mark = str(body.get("mark", "")).lower()
            if not domain or mark not in {"work", "private", "reset"}:
                self._send_json(400, {"error": "payload_invalid"})
                return
            if self.state.update_mark is not None:
                updated = self.state.update_mark(domain, mark)
            else:
                updated = policy
            self._send_json(200, {"ok": True, "policy": updated})
            return

        if self.path == "/browser/events":
            raw_domains = body.get("domains") or {}
            if not isinstance(raw_domains, dict):
                self._send_json(400, {"error": "payload_invalid"})
                return
            denied = list(policy.get("denied_domains", []))
            private = list(policy.get("private_domains", []))
            work = list(policy.get("work_domains", []))

            filtered_work: dict[str, int] = {}
            other_seconds = max(0, int(body.get("other_seconds", 0) or 0))
            open_tabs = max(0, int(body.get("open_tabs", 0) or 0))

            for raw_dom, secs in raw_domains.items():
                dom = _normalize_domain(str(raw_dom))
                sec_int = max(0, int(secs or 0))
                if not dom or sec_int <= 0:
                    continue
                if _matches_any(dom, denied) or _matches_any(dom, private):
                    continue  # Defence in depth: drop denied/private domains.
                if _matches_any(dom, work):
                    filtered_work[dom] = filtered_work.get(dom, 0) + sec_int
                else:
                    other_seconds += sec_int

            emitted = self.state.stitcher.ingest(
                time.time(),
                filtered_work,
                other_seconds,
                open_tabs,
            )
            if emitted and self.state.on_events is not None:
                self.state.on_events(emitted)
            self._send_json(200, {"ok": True, "emitted": len(emitted)})
            return

        self._send_json(404, {"error": "not_found"})


def create_browser_bridge_server(
    state: BrowserBridgeState,
    port: int = 18765,
) -> ThreadingHTTPServer:
    """Create a loopback-only ThreadingHTTPServer for the browser extension."""
    server = ThreadingHTTPServer(("127.0.0.1", port), _BridgeHandler)
    server.bridge_state = state  # type: ignore[attr-defined]
    return server
