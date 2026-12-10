import logging
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.passwords import (
    PasswordPolicyError,
    dummy_verify,
    hash_password,
    normalize_username,
    validate_password_policy,
    verify_password,
)
from app.main import app
from app.services.auth_service import UserIdentity

client = TestClient(app)


def test_password_hashing_and_policy():
    pw = "correct-horse-battery-staple"
    hashed = hash_password(pw)
    assert hashed != pw
    assert hashed.startswith("$argon2id$")
    assert verify_password(pw, hashed) is True
    assert verify_password("wrong-password-123", hashed) is False
    dummy_verify("any-password")

    assert normalize_username("  Alice.Admin_1 ") == "alice.admin_1"
    for bad_user in ("ab", "a" * 33, "bad user!"):
        try:
            normalize_username(bad_user)
            assert False, f"Expected PasswordPolicyError for {bad_user}"
        except PasswordPolicyError:
            pass

    for bad_pw in ("short", "a" * 129, "alice.admin", "Alice Admin", "password1234"):
        try:
            validate_password_policy(bad_pw, username="alice.admin", display_name="Alice Admin")
            assert False, f"Expected PasswordPolicyError for {bad_pw}"
        except PasswordPolicyError:
            pass


def test_openapi_has_both_security_schemes():
    resp = client.get("/openapi.json")
    assert resp.status_code == 200
    schemes = resp.json()["components"]["securitySchemes"]
    assert "OAuth2PasswordBearer" in schemes
    assert "HTTPBearer" in schemes
    assert schemes["OAuth2PasswordBearer"]["type"] == "oauth2"
    assert schemes["HTTPBearer"]["type"] == "http"


def test_login_uniform_401_and_lockout_and_rate_limit(caplog):
    from app.api.routes import password_auth as pa_route

    pa_route._login_ip_limiter._buckets.clear()
    emp_id = uuid4()
    pw = "ValidPassword!2026"
    pw_hash = hash_password(pw)

    base_record = {
        "employee_id": emp_id,
        "username": "alice",
        "password_hash": pw_hash,
        "must_change_password": False,
        "failed_attempts": 0,
        "locked_until": None,
        "disabled_at": None,
        "display_name": "Alice",
        "access_role": "admin",
        "employee_status": "active",
    }

    @contextmanager
    def fake_conn():
        yield MagicMock()

    with caplog.at_level(logging.DEBUG):
        with (
            patch("app.api.routes.password_auth.connection", fake_conn),
            patch("app.services.password_auth_service.UserCredentialsRepository") as MockCreds,
            patch("app.services.password_auth_service.UserTokenRepository") as MockTokens,
        ):
            creds = MockCreds.return_value
            tokens = MockTokens.return_value

            # 1. Unknown user -> 401 invalid_credentials
            creds.get_by_username.return_value = None
            r = client.post("/v1/auth/login", json={"username": "nobody", "password": pw})
            assert r.status_code == 401
            assert r.json() == {"error": {"code": "invalid_credentials"}}

            # 2. Employee role -> 401 invalid_credentials
            creds.get_by_username.return_value = {**base_record, "access_role": "employee"}
            r = client.post("/v1/auth/login", json={"username": "alice", "password": pw})
            assert r.status_code == 401
            assert r.json() == {"error": {"code": "invalid_credentials"}}

            # 3. Disabled account -> 401 invalid_credentials
            creds.get_by_username.return_value = {**base_record, "disabled_at": datetime.now(UTC)}
            r = client.post("/v1/auth/login", json={"username": "alice", "password": pw})
            assert r.status_code == 401
            assert r.json() == {"error": {"code": "invalid_credentials"}}

            # 4. Locked account -> 401 invalid_credentials
            creds.get_by_username.return_value = {
                **base_record,
                "locked_until": datetime.now(UTC) + timedelta(minutes=10),
            }
            r = client.post("/v1/auth/login", json={"username": "alice", "password": pw})
            assert r.status_code == 401
            assert r.json() == {"error": {"code": "invalid_credentials"}}

            # 5. Wrong password -> 401 and records failed attempt
            creds.get_by_username.return_value = dict(base_record)
            r = client.post("/v1/auth/login", json={"username": "alice", "password": "wrong-password-123"})
            assert r.status_code == 401
            assert r.json() == {"error": {"code": "invalid_credentials"}}
            creds.record_failed_attempt.assert_called_once()

            # 6. Success -> 200 with user_token
            r = client.post("/v1/auth/login", json={"username": "alice", "password": pw})
            assert r.status_code == 200
            body = r.json()
            assert body["user_token"]
            assert body["employee"]["username"] == "alice"
            assert body["must_change_password"] is False
            tokens.create.assert_called_once()

            # 7. Swagger OAuth2 form login -> 200 access_token
            r = client.post("/v1/auth/token", data={"username": "alice", "password": pw})
            assert r.status_code == 200
            assert r.json()["token_type"] == "bearer"
            assert r.json()["access_token"]

            # 8. IP rate limit (20/min) -> 429 with Retry-After
            for _ in range(14):
                client.post("/v1/auth/login", json={"username": "nobody", "password": pw})
            r = client.post("/v1/auth/login", json={"username": "nobody", "password": pw})
            assert r.status_code == 429
            assert "Retry-After" in r.headers

    # No password or token in logs
    for rec in caplog.records:
        msg = rec.getMessage()
        assert pw not in msg


def test_must_change_password_enforcement_and_change_password():
    emp_id = uuid4()
    tok_id = uuid4()
    old_pw = "TempPassword!2026"
    new_pw = "NewStrongPassword!2026"

    @contextmanager
    def fake_conn():
        yield MagicMock()

    forced_identity = UserIdentity(
        employee_id=emp_id,
        access_role="manager",
        display_name="Bob",
        status="active",
        token_id=tok_id,
        must_change_password=True,
    )

    with (
        patch("app.api.deps.connection", fake_conn),
        patch("app.api.deps.UserAuthService") as MockAuth,
    ):
        MockAuth.return_value.authenticate.return_value = forced_identity
        # Blocked on other routes
        r = client.get("/v1/admin/staff", headers={"Authorization": "Bearer tok"})
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "password_change_required"

        # Allowed on /v1/auth/logout
        with patch("app.api.routes.password_auth.connection", fake_conn), patch(
            "app.api.routes.password_auth.logout_token"
        ) as mock_logout:
            r = client.post("/v1/auth/logout", headers={"Authorization": "Bearer tok"})
            assert r.status_code == 200
            mock_logout.assert_called_once()

        # Allowed on /v1/auth/change-password, revokes other tokens
        with (
            patch("app.api.routes.password_auth.connection", fake_conn),
            patch("app.services.password_auth_service.UserCredentialsRepository") as MockCreds,
            patch("app.services.password_auth_service.EmployeeRepository") as MockEmp,
            patch("app.services.password_auth_service.UserTokenRepository") as MockTok,
        ):
            MockCreds.return_value.get_by_employee_id.return_value = {
                "employee_id": emp_id,
                "username": "bob",
                "password_hash": hash_password(old_pw),
                "disabled_at": None,
            }
            MockEmp.return_value.get_by_id.return_value = {"id": emp_id, "display_name": "Bob"}
            r = client.post(
                "/v1/auth/change-password",
                headers={"Authorization": "Bearer tok"},
                json={"old_password": old_pw, "new_password": new_pw},
            )
            assert r.status_code == 200
            MockCreds.return_value.set_password.assert_called_once()
            MockTok.return_value.revoke_all_for_employee.assert_called_once_with(
                emp_id, exclude_token_id=tok_id
            )


def test_admin_staff_management_rules():
    admin_id = uuid4()
    target_id = uuid4()
    admin_identity = UserIdentity(
        employee_id=admin_id,
        access_role="admin",
        display_name="Admin",
        status="active",
        token_id=uuid4(),
        must_change_password=False,
    )

    @contextmanager
    def fake_conn():
        yield MagicMock()

    with (
        patch("app.api.deps.connection", fake_conn),
        patch("app.api.deps.UserAuthService") as MockAuth,
        patch("app.api.routes.admin_staff.connection", fake_conn),
    ):
        MockAuth.return_value.authenticate.return_value = admin_identity

        # Cannot disable self
        r = client.post(f"/v1/admin/staff/{admin_id}/disable", headers={"Authorization": "Bearer tok"})
        assert r.status_code == 400

        # Cannot demote self
        r = client.put(
            f"/v1/admin/staff/{admin_id}/role",
            headers={"Authorization": "Bearer tok"},
            json={"access_role": "manager"},
        )
        assert r.status_code == 400

        # Create staff returns temp_password once; list_staff does not
        with (
            patch("app.services.password_auth_service.UserCredentialsRepository") as MockCreds,
            patch("app.services.password_auth_service.EmployeeRepository") as MockEmp,
            patch("app.services.password_auth_service.AuditLogRepository"),
        ):
            MockCreds.return_value.get_by_username.return_value = None
            MockEmp.return_value.create.return_value = {
                "id": target_id,
                "display_name": "Mgr",
                "access_role": "manager",
            }
            MockCreds.return_value.create.return_value = {"username": "mgr1"}
            r = client.post(
                "/v1/admin/staff",
                headers={"Authorization": "Bearer tok"},
                json={"username": "mgr1", "display_name": "Mgr", "access_role": "manager"},
            )
            assert r.status_code == 201
            assert r.json()["temp_password"]

            MockCreds.return_value.list_staff.return_value = [
                {
                    "employee_id": target_id,
                    "username": "mgr1",
                    "display_name": "Mgr",
                    "access_role": "manager",
                    "must_change_password": True,
                    "failed_attempts": 0,
                    "locked_until": None,
                    "last_login_at": None,
                    "disabled_at": None,
                    "created_at": datetime.now(UTC),
                }
            ]
            r = client.get("/v1/admin/staff", headers={"Authorization": "Bearer tok"})
            assert r.status_code == 200
            assert "temp_password" not in r.json()["staff"][0]
            assert "password_hash" not in r.json()["staff"][0]
