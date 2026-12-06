from collections import deque
from datetime import datetime, timezone
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import os
from pathlib import Path
import platform
import socket
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import parse_qs, urlparse
import zipfile

import httpx

from oc_collector.config import CollectorConfig
from oc_collector.consent import ConsentGate
from oc_collector.policy import PolicySyncer, merge_policy, validate_allowlisted_root
from oc_collector.security_storage import SecureTokenStore, atomic_write_bytes
from oc_collector.spool import SpoolStorage
from oc_collector.uploader import BatchUploader

logger = logging.getLogger("oc_collector.control")

MAX_BODY_BYTES = 1_048_576  # 1 MiB


def _default_list_processes() -> List[str]:
    """Return sorted unique running process names without command-line arguments."""
    names: set[str] = set()
    try:
        if sys.platform == "win32":
            out = subprocess.check_output(
                ["tasklist", "/FO", "CSV", "/NH"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=5,
            )
            for line in out.splitlines():
                if line.startswith('"'):
                    name = line.split('"', 2)[1].strip()
                    if name:
                        names.add(name)
        else:
            out = subprocess.check_output(
                ["ps", "-eo", "comm="],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=5,
            )
            for line in out.splitlines():
                name = line.strip()
                if name:
                    names.add(name)
    except Exception:
        pass
    return sorted(names)


class ControlState:
    """Shared state for the collector control API."""

    def __init__(
        self,
        config: CollectorConfig,
        spool: SpoolStorage,
        consent: ConsentGate,
        token_store: SecureTokenStore,
        policy_syncer: Optional[PolicySyncer] = None,
        uploader: Optional[BatchUploader] = None,
        settings_path: Optional[Path] = None,
        log_dir: Optional[Path] = None,
        on_settings_reload: Optional[Callable[[Dict[str, Any]], None]] = None,
        process_lister: Optional[Callable[[], List[str]]] = None,
        enroll_client: Optional[httpx.Client] = None,
    ) -> None:
        self.config = config
        self.spool = spool
        self.consent = consent
        self.token_store = token_store
        self.policy_syncer = policy_syncer or PolicySyncer(
            backend_url=config.backend_url,
            token_loader=lambda: self.get_device_token(),
            cache_path=token_store.app_data_dir / "org_policy.json",
        )
        self.uploader = uploader
        self.settings_path = settings_path or (token_store.app_data_dir / "settings.json")
        self.log_dir = log_dir or (token_store.app_data_dir / "logs")
        self.on_settings_reload = on_settings_reload
        self.process_lister = process_lister or _default_list_processes
        self.browser_bridge_state: Optional[Any] = None
        self.browser_bridge_error: Optional[str] = None
        self.enroll_client = enroll_client

        self.lock = threading.Lock()
        self.last_upload_at: Optional[str] = None
        self.revoked: bool = False
        self.source_states: Dict[str, Dict[str, str]] = {}
        self.local_settings: Dict[str, Any] = self._load_local_settings()

    def _load_local_settings(self) -> Dict[str, Any]:
        if self.settings_path.is_file():
            try:
                return json.loads(self.settings_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {
            "allowlisted_roots": list(self.config.allowlisted_roots),
            "private_folders": list(self.config.private_folders),
            "private_apps": list(self.config.private_apps),
            "private_domains": list(self.config.private_domains),
            "ignored_apps": list(self.config.ignored_apps),
            "working_hours": self.config.working_hours,
        }

    def save_local_settings(self, new_settings: Dict[str, Any]) -> None:
        atomic_write_bytes(self.settings_path, json.dumps(new_settings, indent=2).encode("utf-8"))
        self.local_settings = new_settings
        if self.on_settings_reload:
            self.on_settings_reload(new_settings)

    def get_device_token(self) -> Optional[str]:
        try:
            tok = self.token_store.load_token("device_token")
            if tok:
                return tok
        except NotImplementedError:
            pass
        return self.config.device_token or None

    def get_user_token(self) -> Optional[str]:
        try:
            return self.token_store.load_token("user_token")
        except NotImplementedError:
            return None

    def mark_revoked(self) -> None:
        with self.lock:
            self.revoked = True
            for name in list(self.source_states.keys()):
                self.source_states[name] = {"state": "stopped", "reason": "revoked"}


class _RateLimiter:
    def __init__(self, max_requests: int = 120, window_seconds: float = 60.0) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._timestamps: deque[float] = deque()
        self._lock = threading.Lock()

    def allow(self) -> bool:
        now = time.monotonic()
        with self._lock:
            while self._timestamps and now - self._timestamps[0] > self.window_seconds:
                self._timestamps.popleft()
            if len(self._timestamps) >= self.max_requests:
                return False
            self._timestamps.append(now)
            return True


class ControlServer:
    """Loopback-only HTTP control server for the collector."""

    def __init__(self, state: ControlState, port: int = 0) -> None:
        self.state = state
        self.bearer_secret = state.token_store.get_or_create_bearer_secret()
        self.rate_limiter = _RateLimiter()
        self._server = ThreadingHTTPServer(("127.0.0.1", port), self._make_handler())
        self.port: int = self._server.server_address[1]
        state.token_store.write_control_info(self.port)
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        logger.info("Control server listening on 127.0.0.1:%d", self.port)

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _make_handler(self):
        server_ref = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: Any) -> None:
                # Never log raw paths/headers/bodies
                pass

            def _send_json(self, status: int, payload: Any) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def _check_security(self) -> bool:
                if "Origin" in self.headers:
                    self._send_json(403, {"error": "origin_forbidden"})
                    return False

                host = (self.headers.get("Host") or "").strip().lower()
                allowed_hosts = {f"127.0.0.1:{server_ref.port}", f"localhost:{server_ref.port}"}
                if host not in allowed_hosts:
                    self._send_json(403, {"error": "invalid_host"})
                    return False

                if not server_ref.rate_limiter.allow():
                    self._send_json(429, {"error": "rate_limited"})
                    return False

                auth = self.headers.get("Authorization") or ""
                if not auth.startswith("Bearer "):
                    self._send_json(401, {"error": "unauthorized"})
                    return False
                token = auth[len("Bearer "):]
                if not hmac.compare_digest(token.encode("utf-8"), server_ref.bearer_secret.encode("utf-8")):
                    self._send_json(401, {"error": "unauthorized"})
                    return False

                return True

            def _read_json_body(self) -> Optional[Dict[str, Any]]:
                cl_str = self.headers.get("Content-Length")
                if not cl_str:
                    return {}
                try:
                    length = int(cl_str)
                except ValueError:
                    self._send_json(400, {"error": "invalid_content_length"})
                    return None
                if length < 0 or length > MAX_BODY_BYTES:
                    self._send_json(413, {"error": "payload_too_large"})
                    return None
                if length == 0:
                    return {}
                raw = self.rfile.read(length)
                try:
                    data = json.loads(raw.decode("utf-8"))
                    if not isinstance(data, dict):
                        self._send_json(400, {"error": "expected_json_object"})
                        return None
                    return data
                except Exception:
                    self._send_json(400, {"error": "invalid_json"})
                    return None

            def do_GET(self) -> None:
                if not self._check_security():
                    return
                parsed = urlparse(self.path)
                path = parsed.path
                st = server_ref.state

                if path == "/status":
                    consent_st = st.consent.status()
                    revoked = st.revoked or st.policy_syncer.revoked
                    self._send_json(
                        200,
                        {
                            "enrolled": bool(st.get_device_token()),
                            "consent_version": consent_st.get("notice_version"),
                            "paused": bool(consent_st.get("paused")),
                            "revoked": revoked,
                            "last_upload": st.last_upload_at,
                            "spool_counts": {
                                "unbatched": st.spool.count_unbatched_events(),
                                "pending_batches": st.spool.count_pending_batches(),
                                "total": st.spool.count_total_events(),
                                "sent_log": st.spool.count_sent_log(),
                            },
                            "collector_version": st.config.collector_version,
                            "policy_version": st.policy_syncer.org_policy.get("version"),
                            "sources": st.source_states,
                            "browser_bridge": {
                                "port": st.config.browser_bridge_port,
                                "tracking_enabled": bool(
                                    st.policy_syncer.org_policy.get("policy", st.policy_syncer.org_policy).get(
                                        "browser_tracking_enabled", False
                                    )
                                ),
                                "last_rejection_code": (
                                    st.browser_bridge_state.last_rejection_code
                                    if st.browser_bridge_state is not None
                                    else None
                                ),
                                "last_rejection_at": (
                                    st.browser_bridge_state.last_rejection_at
                                    if st.browser_bridge_state is not None
                                    else None
                                ),
                                "error": st.browser_bridge_error,
                            },
                        },
                    )
                    return

                if path == "/server-session":
                    self._send_json(
                        200,
                        {
                            "server_url": st.config.backend_url,
                            "user_token": st.get_user_token(),
                        },
                    )
                    return

                if path == "/settings":
                    merged = merge_policy(st.policy_syncer.org_policy, st.local_settings)
                    self._send_json(200, merged)
                    return

                if path == "/events":
                    qs = parse_qs(parsed.query)
                    state_q = qs.get("state", ["pending"])[0]
                    kind_q = qs.get("kind", [None])[0]
                    try:
                        limit_q = int(qs.get("limit", ["50"])[0])
                    except ValueError:
                        limit_q = 50
                    cursor_raw = qs.get("cursor", [None])[0]
                    cursor_q = int(cursor_raw) if cursor_raw is not None else None
                    res = st.spool.query_events(state=state_q, kind=kind_q, limit=limit_q, cursor=cursor_q)
                    self._send_json(200, res)
                    return

                if path == "/processes":
                    self._send_json(200, {"processes": st.process_lister()})
                    return

                self._send_json(404, {"error": "not_found"})

            def do_POST(self) -> None:
                if not self._check_security():
                    return
                parsed = urlparse(self.path)
                path = parsed.path
                st = server_ref.state

                if path == "/pause":
                    st.consent.pause()
                    self._send_json(200, {"paused": True})
                    return

                if path == "/resume":
                    st.consent.resume()
                    self._send_json(200, {"paused": False})
                    return

                if path == "/flush":
                    flushed = 0
                    if st.uploader is not None:
                        while st.uploader.upload_one_batch():
                            flushed += 1
                        if flushed > 0:
                            st.last_upload_at = datetime.now(timezone.utc).isoformat()
                    self._send_json(200, {"flushed_batches": flushed})
                    return

                if path == "/enroll":
                    body = self._read_json_body()
                    if body is None:
                        return
                    server_url = (body.get("server_url") or "").strip().rstrip("/")
                    code = (body.get("code") or "").strip()
                    notice_version = body.get("accepted_notice_version")
                    if not server_url or not code or not notice_version:
                        self._send_json(400, {"error": "missing_enroll_fields"})
                        return

                    payload = {
                        "code": code,
                        "hostname": socket.gethostname(),
                        "os": platform.system().lower(),
                        "collector_version": st.config.collector_version,
                        "accepted_notice_version": notice_version,
                    }
                    client = st.enroll_client if st.enroll_client is not None else httpx.Client(timeout=15.0)
                    should_close = st.enroll_client is None
                    try:
                        resp = client.post(f"{server_url}/v1/enroll", json=payload)
                        if resp.status_code not in (200, 201):
                            self._send_json(resp.status_code, {"error": "enroll_failed"})
                            return
                        data = resp.json()
                        device_tok = data.get("device_token")
                        user_tok = data.get("user_token")
                        if device_tok:
                            st.token_store.save_token("device_token", device_tok)
                        if user_tok:
                            st.token_store.save_token("user_token", user_tok)
                        st.config.backend_url = server_url
                        if isinstance(data.get("policy"), dict):
                            st.policy_syncer.org_policy = data["policy"]
                            st.policy_syncer._save_cache(data["policy"])
                        st.consent.accept(version=notice_version)
                        logger.info("Collector enrolled successfully against %s", server_url)
                        self._send_json(200, {"enrolled": True, "server_url": server_url})
                    except Exception:
                        self._send_json(502, {"error": "backend_unreachable"})
                    finally:
                        if should_close:
                            client.close()
                    return

                if path == "/diagnostics/export":
                    st.log_dir.mkdir(parents=True, exist_ok=True)
                    out_zip = st.token_store.app_data_dir / "diagnostics.zip"
                    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                        for log_file in sorted(st.log_dir.glob("*.log")):
                            zf.write(log_file, arcname=log_file.name)
                    self._send_json(200, {"path": str(out_zip)})
                    return

                if path == "/browser/pairing-code":
                    body = self._read_json_body()
                    if body is None:
                        return
                    if body.get("rotate"):
                        code = st.token_store.rotate_pairing_code()
                    else:
                        code = st.token_store.get_or_create_pairing_code()
                    self._send_json(200, {"pairing_code": code})
                    return

                self._send_json(404, {"error": "not_found"})

            def do_PUT(self) -> None:
                if not self._check_security():
                    return
                parsed = urlparse(self.path)
                if parsed.path != "/settings":
                    self._send_json(404, {"error": "not_found"})
                    return

                body = self._read_json_body()
                if body is None:
                    return

                st = server_ref.state
                org_policy = st.policy_syncer.org_policy
                org_denied_apps = set(org_policy.get("denied_apps") or [])
                org_denied_domains = set(org_policy.get("denied_domains") or [])

                # Validate allowlisted_roots
                raw_roots = body.get("allowlisted_roots", st.local_settings.get("allowlisted_roots", []))
                validated_roots: List[str] = []
                for r in raw_roots:
                    val = r["value"] if isinstance(r, dict) else r
                    try:
                        validated_roots.append(validate_allowlisted_root(str(val)))
                    except ValueError as exc:
                        self._send_json(400, {"error": "invalid_allowlisted_root", "detail": str(exc)})
                        return

                def _extract_list(key: str, org_locked: set[str]) -> List[str]:
                    items = body.get(key, st.local_settings.get(key, []))
                    out: List[str] = []
                    for item in items:
                        val = item["value"] if isinstance(item, dict) else item
                        if val not in org_locked:
                            out.append(str(val))
                    return out

                new_settings = {
                    "allowlisted_roots": validated_roots,
                    "private_folders": _extract_list("private_folders", set()),
                    "private_apps": _extract_list("private_apps", org_denied_apps),
                    "private_domains": _extract_list("private_domains", org_denied_domains),
                    "ignored_apps": _extract_list("ignored_apps", org_denied_apps),
                    "working_hours": st.local_settings.get("working_hours"),
                }
                st.save_local_settings(new_settings)
                self._send_json(200, merge_policy(org_policy, new_settings))

        return Handler
