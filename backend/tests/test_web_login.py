from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.portal import mount_web_portal
from app.api.router import api_router
from app.core.errors import register_exception_handlers
from app.core.security import hash_token
from app.main import app
from app.services import web_login_service
from app.services.auth_service import UserIdentity


def _make_employee(role: str = "employee") -> dict:
    return {
        "id": uuid4(),
        "display_name": "Alice Rahman",
        "access_role": role,
        "status": "active",
    }


def test_get_me_requires_auth() -> None:
    client = TestClient(app)
    resp = client.get("/v1/me")
    assert resp.status_code == 401


def test_get_me_returns_identity() -> None:
    emp_id = uuid4()
    from app.api.deps import require_user

    app.dependency_overrides[require_user] = lambda: UserIdentity(
        employee_id=emp_id,
        access_role="manager",
        display_name="Nadia Karim",
        status="active",
    )
    try:
        client = TestClient(app)
        resp = client.get("/v1/me")
        assert resp.status_code == 200
        assert resp.json() == {
            "employee_id": str(emp_id),
            "display_name": "Nadia Karim",
            "access_role": "manager",
        }
    finally:
        app.dependency_overrides.clear()


def test_web_login_code_single_use_and_expiry() -> None:
    emp = _make_employee("employee")
    stored: dict[str, dict] = {}
    tokens_created: list[dict] = []

    class FakeWebLoginRepo:
        def __init__(self, _conn):
            pass

        def create(self, *, id, code_hash, employee_id, expires_at):
            rec = {
                "id": id,
                "code_hash": code_hash,
                "employee_id": employee_id,
                "created_at": datetime.now(UTC),
                "expires_at": expires_at,
                "used_at": None,
            }
            stored[code_hash] = rec
            return rec

        def get_by_hash(self, code_hash):
            return stored.get(code_hash)

        def mark_used(self, code_id, used_at):
            for rec in stored.values():
                if rec["id"] == code_id and rec["used_at"] is None:
                    rec["used_at"] = used_at
                    return True
            return False

    class FakeEmployeeRepo:
        def __init__(self, _conn):
            pass

        def get_by_id(self, eid):
            return emp if eid == emp["id"] else None

    class FakeUserTokenRepo:
        def __init__(self, _conn):
            pass

        def create(self, **kwargs):
            tokens_created.append(kwargs)
            return kwargs

    conn = MagicMock()
    with (
        patch.object(web_login_service, "WebLoginRepository", FakeWebLoginRepo),
        patch.object(web_login_service, "EmployeeRepository", FakeEmployeeRepo),
        patch.object(web_login_service, "UserTokenRepository", FakeUserTokenRepo),
    ):
        web_login_service._failed_attempts_by_ip.clear()
        issued = web_login_service.create_web_login_code(conn=conn, employee_id=emp["id"])
        code = issued["code"]

        # First redemption succeeds
        res = web_login_service.redeem_web_login_code(conn=conn, code=code, client_ip="127.0.0.1")
        assert res["access_role"] == "employee"
        assert res["user_token"]
        assert len(tokens_created) == 1

        # Second redemption fails (single-use)
        try:
            web_login_service.redeem_web_login_code(conn=conn, code=code, client_ip="127.0.0.1")
            assert False, "Expected AppException for reused code"
        except Exception as exc:
            assert getattr(exc, "code", None) == "invalid_login_code"

        # Expired code fails
        issued2 = web_login_service.create_web_login_code(conn=conn, employee_id=emp["id"])
        stored[hash_token(issued2["code"])]["expires_at"] = datetime.now(UTC) - timedelta(seconds=1)
        try:
            web_login_service.redeem_web_login_code(
                conn=conn, code=issued2["code"], client_ip="127.0.0.1"
            )
            assert False, "Expected AppException for expired code"
        except Exception as exc:
            assert getattr(exc, "code", None) == "invalid_login_code"


def test_web_login_lockout() -> None:
    class EmptyRepo:
        def __init__(self, _conn):
            pass

        def get_by_hash(self, _h):
            return None

    conn = MagicMock()
    web_login_service._failed_attempts_by_ip.clear()
    with (
        patch.object(web_login_service, "WebLoginRepository", EmptyRepo),
        patch.object(web_login_service, "EnrollmentRepository", EmptyRepo),
    ):
        for _ in range(web_login_service._MAX_IP_FAILURES):
            try:
                web_login_service.redeem_web_login_code(
                    conn=conn, code="bad-code", client_ip="10.0.0.5"
                )
            except Exception as exc:
                assert getattr(exc, "code", None) == "invalid_login_code"

        try:
            web_login_service.redeem_web_login_code(
                conn=conn, code="bad-code", client_ip="10.0.0.5"
            )
            assert False, "Expected lockout"
        except Exception as exc:
            assert getattr(exc, "status_code", None) == 429
            assert getattr(exc, "code", None) == "web_login_locked"
    web_login_service._failed_attempts_by_ip.clear()


def test_spa_serving_security_headers_and_v1_404(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html><body>Portal</body></html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('ok');", encoding="utf-8")

    test_app = FastAPI()
    register_exception_handlers(test_app)
    test_app.include_router(api_router)
    mount_web_portal(test_app, str(dist))

    client = TestClient(test_app)

    # Root serves index.html with security headers + no-store
    r_root = client.get("/")
    assert r_root.status_code == 200
    assert "Portal" in r_root.text
    assert r_root.headers["X-Content-Type-Options"] == "nosniff"
    assert r_root.headers["Referrer-Policy"] == "no-referrer"
    assert r_root.headers["Cache-Control"] == "no-store"
    assert "default-src 'self'" in r_root.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in r_root.headers["Content-Security-Policy"]

    # SPA fallback for client-side route
    r_spa = client.get("/team/reports")
    assert r_spa.status_code == 200
    assert "Portal" in r_spa.text
    assert r_spa.headers["Cache-Control"] == "no-store"

    # Static asset served without no-store
    r_asset = client.get("/assets/app.js")
    assert r_asset.status_code == 200
    assert "console.log" in r_asset.text
    assert r_asset.headers["X-Content-Type-Options"] == "nosniff"

    # Unknown /v1/* returns JSON 404
    r_v1 = client.get("/v1/does-not-exist")
    assert r_v1.status_code == 404
    assert r_v1.headers["content-type"].startswith("application/json")
