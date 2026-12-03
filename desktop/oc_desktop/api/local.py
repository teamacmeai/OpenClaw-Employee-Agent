"""Client for the collector's loopback control API."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

import httpx

from .errors import (
    CollectorAuthError,
    CollectorNotRunningError,
    DesktopApiError,
    ServerSessionUnavailableError,
)


@dataclass(frozen=True)
class SpoolCounts:
    unbatched: int = 0
    pending_batches: int = 0
    total: int = 0
    sent_log: int = 0


@dataclass(frozen=True)
class CollectorStatus:
    enrolled: bool
    paused: bool
    revoked: bool
    consent_version: Optional[str] = None
    last_upload: Optional[str] = None
    spool_counts: SpoolCounts = field(default_factory=SpoolCounts)
    collector_version: Optional[str] = None
    policy_version: Optional[int] = None
    sources: Dict[str, Any] = field(default_factory=dict)
    outside_working_hours: bool = False


@dataclass(frozen=True)
class ServerSession:
    server_url: str
    user_token: str


@dataclass(frozen=True)
class LocalSettings:
    allowlisted_roots: list[str] = field(default_factory=list)
    private_folders: list[str] = field(default_factory=list)
    private_apps: list[str] = field(default_factory=list)
    private_domains: list[str] = field(default_factory=list)
    org_locked_apps: list[str] = field(default_factory=list)
    org_locked_domains: list[str] = field(default_factory=list)
    browser_tracking_enabled: bool = False
    browser_connected: bool = False


@dataclass(frozen=True)
class ActivityEventItem:
    event_id: str
    occurred_at: str
    source_type: str
    event_kind: str
    subject: str
    container: str = ""
    duration_seconds: Optional[float] = None


@dataclass(frozen=True)
class PairingCodeResult:
    code: str
    expires_at: Optional[str] = None


class LocalControlClient:
    """Reads control.json and control.secret and talks to 127.0.0.1:<port>."""

    def __init__(
        self,
        control_json_path: Path,
        control_secret_path: Path,
        timeout_seconds: float = 5.0,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self.control_json_path = control_json_path
        self.control_secret_path = control_secret_path
        self.timeout_seconds = timeout_seconds
        self._transport = transport

    def _load_connection_info(self) -> tuple[str, str]:
        if not self.control_json_path.exists():
            raise CollectorNotRunningError("Collector is not running (control.json missing).")
        try:
            data = json.loads(self.control_json_path.read_text(encoding="utf-8"))
            port = int(data["port"])
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
            raise CollectorNotRunningError("Collector control port is unavailable.") from exc

        if not self.control_secret_path.exists():
            raise CollectorAuthError("Local control secret is missing.", status_code=None)
        try:
            secret = self.control_secret_path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise CollectorAuthError("Unable to read local control secret.", status_code=None) from exc
        if not secret:
            raise CollectorAuthError("Local control secret is empty.", status_code=None)

        return f"http://127.0.0.1:{port}", secret

    def _request(self, method: str, path: str, json_body: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        base_url, secret = self._load_connection_info()
        headers = {"Authorization": f"Bearer {secret}"}
        try:
            with httpx.Client(
                base_url=base_url,
                timeout=self.timeout_seconds,
                transport=self._transport,
            ) as client:
                resp = client.request(method, path, headers=headers, json=json_body)
        except httpx.HTTPError as exc:
            raise CollectorNotRunningError("Collector is not reachable.") from exc

        if resp.status_code in (401, 403):
            raise CollectorAuthError(
                "Local collector rejected authentication.",
                status_code=resp.status_code,
            )
        if resp.status_code >= 400:
            raise DesktopApiError(
                f"Collector returned HTTP {resp.status_code}.",
                status_code=resp.status_code,
            )
        try:
            return resp.json()
        except ValueError as exc:
            raise DesktopApiError("Collector returned invalid JSON.", status_code=resp.status_code) from exc

    def get_status(self) -> CollectorStatus:
        data = self._request("GET", "/status")
        sc = data.get("spool_counts") or {}
        sources = data.get("sources") or {}
        outside_wh = bool(
            data.get("outside_working_hours")
            or (isinstance(sources, dict) and sources.get("outside_working_hours"))
        )
        return CollectorStatus(
            enrolled=bool(data.get("enrolled")),
            paused=bool(data.get("paused")),
            revoked=bool(data.get("revoked")),
            consent_version=data.get("consent_version"),
            last_upload=data.get("last_upload"),
            spool_counts=SpoolCounts(
                unbatched=int(sc.get("unbatched", 0)),
                pending_batches=int(sc.get("pending_batches", 0)),
                total=int(sc.get("total", 0)),
                sent_log=int(sc.get("sent_log", 0)),
            ),
            collector_version=data.get("collector_version"),
            policy_version=data.get("policy_version"),
            sources=sources,
            outside_working_hours=outside_wh,
        )

    def pause(self, seconds: Optional[int] = None, until: Optional[str] = None) -> None:
        body: dict[str, Any] = {}
        if seconds is not None:
            body["seconds"] = seconds
        if until is not None:
            body["until"] = until
        self._request("POST", "/pause", json_body=body or None)

    def resume(self) -> None:
        self._request("POST", "/resume")

    def enroll(self, server_url: str, code: str, accepted_notice_version: str) -> dict[str, Any]:
        return self._request(
            "POST",
            "/enroll",
            json_body={
                "server_url": server_url,
                "code": code,
                "accepted_notice_version": accepted_notice_version,
            },
        )

    def get_settings(self) -> LocalSettings:
        data = self._request("GET", "/settings")
        return LocalSettings(
            allowlisted_roots=list(data.get("allowlisted_roots") or []),
            private_folders=list(data.get("private_folders") or []),
            private_apps=list(data.get("private_apps") or []),
            private_domains=list(data.get("private_domains") or []),
            org_locked_apps=list(data.get("org_locked_apps") or data.get("denied_apps") or []),
            org_locked_domains=list(data.get("org_locked_domains") or data.get("denied_domains") or []),
            browser_tracking_enabled=bool(data.get("browser_tracking_enabled", False)),
            browser_connected=bool(data.get("browser_connected", False)),
        )

    def update_settings(self, settings: dict[str, Any]) -> LocalSettings:
        data = self._request("PUT", "/settings", json_body=settings)
        return LocalSettings(
            allowlisted_roots=list(data.get("allowlisted_roots") or []),
            private_folders=list(data.get("private_folders") or []),
            private_apps=list(data.get("private_apps") or []),
            private_domains=list(data.get("private_domains") or []),
            org_locked_apps=list(data.get("org_locked_apps") or data.get("denied_apps") or []),
            org_locked_domains=list(data.get("org_locked_domains") or data.get("denied_domains") or []),
            browser_tracking_enabled=bool(data.get("browser_tracking_enabled", False)),
            browser_connected=bool(data.get("browser_connected", False)),
        )

    def get_events(
        self,
        state: str = "pending",
        kind: Optional[str] = None,
        day: Optional[str] = None,
        limit: int = 200,
    ) -> list[ActivityEventItem]:
        params = [f"state={state}", f"limit={limit}"]
        if kind:
            params.append(f"kind={kind}")
        if day:
            params.append(f"day={day}")
        data = self._request("GET", f"/events?{'&'.join(params)}")
        raw_items = data.get("events") if isinstance(data, dict) else []
        items: list[ActivityEventItem] = []
        for row in raw_items or []:
            if not isinstance(row, dict):
                continue
            items.append(
                ActivityEventItem(
                    event_id=str(row.get("event_id") or ""),
                    occurred_at=str(row.get("occurred_at") or ""),
                    source_type=str(row.get("source_type") or ""),
                    event_kind=str(row.get("event_kind") or ""),
                    subject=str(row.get("subject") or ""),
                    container=str(row.get("container") or ""),
                    duration_seconds=row.get("duration_seconds"),
                )
            )
        return items

    def get_processes(self) -> list[str]:
        data = self._request("GET", "/processes")
        procs = data.get("processes") if isinstance(data, dict) else []
        return [str(p) for p in (procs or [])]

    def export_diagnostics(self) -> str:
        data = self._request("POST", "/diagnostics/export")
        return str(data.get("path") or "")

    def get_browser_pairing_code(self) -> PairingCodeResult:
        data = self._request("POST", "/browser/pairing-code")
        return PairingCodeResult(
            code=str(data.get("code") or data.get("pairing_code") or ""),
            expires_at=data.get("expires_at"),
        )

    def get_server_session(self) -> ServerSession:
        data = self._request("GET", "/server-session")
        server_url = (data.get("server_url") or "").strip()
        user_token = (data.get("user_token") or "").strip()
        if not server_url or not user_token:
            raise ServerSessionUnavailableError()
        return ServerSession(server_url=server_url, user_token=user_token)
