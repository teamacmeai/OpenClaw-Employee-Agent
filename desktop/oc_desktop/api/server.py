"""Client for the backend server API using sessions from /server-session."""

from __future__ import annotations

from typing import Any, Callable, Optional

import httpx

from .errors import ServerApiError
from .local import ServerSession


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
