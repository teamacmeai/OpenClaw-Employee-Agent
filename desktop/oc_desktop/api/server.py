"""Client for the backend server API using sessions from /server-session."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional

import httpx

from .errors import ServerApiError
from .local import ServerSession


@dataclass(frozen=True)
class NoticeResponse:
    version: str
    markdown: str


@dataclass(frozen=True)
class ReportSummary:
    report_day: str
    status: str = ""
    summary: str = ""


@dataclass(frozen=True)
class ReportDetail:
    report_day: str
    markdown: str


def fetch_notice(
    server_url: str,
    timeout_seconds: float = 5.0,
    transport: Optional[httpx.BaseTransport] = None,
) -> NoticeResponse:
    """Fetch the public privacy notice from GET /v1/notice before enrollment."""
    base = server_url.strip().rstrip("/")
    if not base:
        raise ServerApiError("Server URL is required.")
    try:
        with httpx.Client(base_url=base, timeout=timeout_seconds, transport=transport) as client:
            resp = client.get("/v1/notice")
    except httpx.HTTPError as exc:
        raise ServerApiError("Unable to reach the server.") from exc

    if resp.status_code >= 400:
        raise ServerApiError(
            f"Unable to fetch privacy notice (HTTP {resp.status_code}).",
            status_code=resp.status_code,
        )
    try:
        data = resp.json()
    except ValueError as exc:
        raise ServerApiError("Server returned invalid JSON.", status_code=resp.status_code) from exc
    return NoticeResponse(
        version=str(data.get("version") or ""),
        markdown=str(data.get("markdown") or ""),
    )


class ServerClient:
    """Talks to the backend server using a session provider (no stored secrets)."""

    def __init__(
        self,
        session_provider: Callable[[], ServerSession],
        timeout_seconds: float = 5.0,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self._session_provider = session_provider
        self.timeout_seconds = timeout_seconds
        self._transport = transport

    def _request(self, method: str, path: str, json_body: Optional[dict[str, Any]] = None) -> Any:
        session = self._session_provider()
        headers = {"Authorization": f"Bearer {session.user_token}"}
        try:
            with httpx.Client(
                base_url=session.server_url.rstrip("/"),
                timeout=self.timeout_seconds,
                transport=self._transport,
            ) as client:
                resp = client.request(method, path, headers=headers, json=json_body)
        except httpx.HTTPError as exc:
            raise ServerApiError("Unable to reach the server.") from exc

        if resp.status_code == 401:
            raise ServerApiError("Server session expired or invalid.", status_code=401)
        if resp.status_code == 403:
            raise ServerApiError("Access denied by server.", status_code=403)
        if resp.status_code >= 400:
            raise ServerApiError(
                f"Server request failed (HTTP {resp.status_code}).",
                status_code=resp.status_code,
            )
        if resp.status_code == 204 or not resp.content:
            return None
        try:
            return resp.json()
        except ValueError as exc:
            raise ServerApiError("Server returned invalid JSON.", status_code=resp.status_code) from exc

    def get_health(self) -> dict[str, Any]:
        """Fetch basic server health/status."""
        result = self._request("GET", "/health")
        return result if isinstance(result, dict) else {}

    def get_notice(self) -> NoticeResponse:
        """Fetch the current privacy notice."""
        data = self._request("GET", "/v1/notice")
        if not isinstance(data, dict):
            return NoticeResponse(version="", markdown="")
        return NoticeResponse(
            version=str(data.get("version") or ""),
            markdown=str(data.get("markdown") or ""),
        )

    def withdraw_consent(self, scope: str = "activity_capture") -> None:
        """Withdraw consent for the given scope."""
        self._request("POST", "/v1/me/consents", json_body={"scope": scope, "granted": False})

    def get_reports(self, limit: int = 30, offset: int = 0) -> list[ReportSummary]:
        """Fetch the employee's daily report list."""
        data = self._request("GET", f"/v1/me/reports?limit={limit}&offset={offset}")
        items = data.get("items") if isinstance(data, dict) else (data if isinstance(data, list) else [])
        reports: list[ReportSummary] = []
        for row in items or []:
            if not isinstance(row, dict):
                continue
            day = str(row.get("report_day") or row.get("day") or "")
            reports.append(
                ReportSummary(
                    report_day=day,
                    status=str(row.get("status") or ""),
                    summary=str(row.get("summary") or ""),
                )
            )
        return reports

    def get_report(self, day: str) -> ReportDetail:
        """Fetch a single daily report's Markdown."""
        data = self._request("GET", f"/v1/me/reports/{day}")
        if not isinstance(data, dict):
            return ReportDetail(report_day=day, markdown="")
        return ReportDetail(
            report_day=str(data.get("report_day") or data.get("day") or day),
            markdown=str(data.get("report_md") or data.get("markdown") or data.get("report_markdown") or ""),
        )

    def create_web_login_code(self) -> str:
        """Request a short-lived single-use web login code."""
        data = self._request("POST", "/v1/me/web-login-code")
        if not isinstance(data, dict) or not data.get("code"):
            raise ValueError("Server did not return a web login code")
        return str(data["code"])
