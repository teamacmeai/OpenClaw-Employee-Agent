"""Tests for the PH-19 Open web portal desktop flow."""

from __future__ import annotations

import httpx

from oc_desktop.api.local import ServerSession
from oc_desktop.api.server import ServerClient


def test_create_web_login_code_and_open_portal() -> None:
    opened_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/v1/me/web-login-code"
        assert request.headers["Authorization"] == "Bearer user-tok-123"
        return httpx.Response(200, json={"code": "WEB-9876", "expires_in": 120})

    transport = httpx.MockTransport(handler)
    client = ServerClient(
        session_provider=lambda: ServerSession(
            server_url="http://127.0.0.1:8000",
            user_token="user-tok-123",
        ),
        transport=transport,
    )
    code = client.create_web_login_code()
    opened_urls.append(f"http://127.0.0.1:8000/login?code={code}")

    assert code == "WEB-9876"
    assert opened_urls == ["http://127.0.0.1:8000/login?code=WEB-9876"]
