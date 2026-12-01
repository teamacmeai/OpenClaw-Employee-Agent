from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.api.routes.enrollment import _enroll_rate_limiter
from app.core.security import hash_enrollment_code
from app.repositories.consent_repo import ConsentRepository
from app.repositories.employee_repo import EmployeeRepository
from app.services.enrollment_service import create_enrollment_code


@pytest.fixture(autouse=True)
def _reset_enroll_rate_limiter():
    _enroll_rate_limiter.reset()
    yield
    _enroll_rate_limiter.reset()


def _create_admin_and_enroll(client, db_conn) -> dict:
    emp = EmployeeRepository(db_conn).create(
        id=uuid4(),
        external_ref=f"admin-{uuid4().hex[:8]}@example.com",
        display_name="Admin User",
        role_id="admin",
        access_role="admin",
    )
    code_info = create_enrollment_code(
        conn=db_conn,
        employee_id=emp["id"],
        kind="user_only",
        access_role="admin",
    )
    res = client.post("/v1/enroll", json={"code": code_info["code"]})
    assert res.status_code == 200
    data = res.json()
    assert data["kind"] == "user_only"
    assert data["device_token"] is None
    assert data["user_token"].startswith("ocu_")
    return data


def test_notice_and_enrollment_single_use_and_token_kinds(client, db_conn):
    notice_res = client.get("/v1/notice")
    assert notice_res.status_code == 200
    notice = notice_res.json()
    assert "version" in notice and "markdown" in notice

    admin_data = _create_admin_and_enroll(client, db_conn)
    admin_headers = {"Authorization": f"Bearer {admin_data['user_token']}"}

    # Admin creates employee and device enrollment code
    emp_res = client.post(
        "/v1/admin/employees",
        json={"name": "Alice", "email": f"alice-{uuid4().hex[:8]}@example.com", "access_role": "employee"},
        headers=admin_headers,
    )
    assert emp_res.status_code == 201
    emp_id = emp_res.json()["id"]

    code_res = client.post(
        "/v1/admin/enrollment-codes",
        json={"employee_id": emp_id, "kind": "device"},
        headers=admin_headers,
    )
    assert code_res.status_code == 201
    code = code_res.json()["code"]
    assert len(code) == 14 and code[4] == "-" and code[9] == "-"

    # Notice mismatch fails
    bad_notice = client.post(
        "/v1/enroll",
        json={
            "code": code,
            "hostname": "laptop-1",
            "os": "Windows",
            "collector_version": "0.1.0",
            "accepted_notice_version": "999.0",
        },
    )
    assert bad_notice.status_code == 400
    assert bad_notice.json()["error"]["code"] == "notice_version_mismatch"

    # Valid device enrollment succeeds
    enroll_res = client.post(
        "/v1/enroll",
        json={
            "code": code,
            "hostname": "laptop-1",
            "os": "Windows",
            "collector_version": "0.1.0",
            "accepted_notice_version": notice["version"],
        },
    )
    assert enroll_res.status_code == 200
    enrolled = enroll_res.json()
    assert enrolled["kind"] == "device"
    assert enrolled["device_token"].startswith("ocl_")
    assert enrolled["user_token"].startswith("ocu_")
    assert enrolled["org_policy"]["policy"]["browser_tracking_enabled"] is False

    # Single-use: second attempt fails
    reuse_res = client.post(
        "/v1/enroll",
        json={
            "code": code,
            "hostname": "laptop-1",
            "os": "Windows",
            "collector_version": "0.1.0",
            "accepted_notice_version": notice["version"],
        },
    )
    assert reuse_res.status_code == 409
    assert reuse_res.json()["error"]["code"] == "enrollment_code_used"


def test_enrollment_expiry_and_lockout(client, db_conn):
    emp = EmployeeRepository(db_conn).create(
        id=uuid4(),
        external_ref=f"bob-{uuid4().hex[:8]}@example.com",
        display_name="Bob",
        role_id="employee",
        access_role="employee",
    )
    expired = create_enrollment_code(
        conn=db_conn,
        employee_id=emp["id"],
        kind="device",
        access_role="employee",
        ttl_hours=-1,
    )
    res_exp = client.post("/v1/enroll", json={"code": expired["code"]})
    assert res_exp.status_code == 410

    locked_code = create_enrollment_code(
        conn=db_conn,
        employee_id=emp["id"],
        kind="device",
        access_role="employee",
    )
    for _ in range(5):
        r = client.post("/v1/enroll", json={"code": locked_code["code"]})
        assert r.status_code == 400
    r_locked = client.post("/v1/enroll", json={"code": locked_code["code"]})
    assert r_locked.status_code == 423


def test_policy_versioning_etag_and_device_status(client, db_conn):
    admin_data = _create_admin_and_enroll(client, db_conn)
    admin_headers = {"Authorization": f"Bearer {admin_data['user_token']}"}

    emp_res = client.post(
        "/v1/admin/employees",
        json={"name": "Carol", "email": f"carol-{uuid4().hex[:8]}@example.com", "access_role": "employee"},
        headers=admin_headers,
    )
    emp_id = emp_res.json()["id"]
    code = client.post(
        "/v1/admin/enrollment-codes",
        json={"employee_id": emp_id, "kind": "device"},
        headers=admin_headers,
    ).json()["code"]
    notice_ver = client.get("/v1/notice").json()["version"]
    enrolled = client.post(
        "/v1/enroll",
        json={
            "code": code,
            "hostname": "carol-pc",
            "os": "Windows",
            "collector_version": "0.1.0",
            "accepted_notice_version": notice_ver,
        },
    ).json()
    dev_headers = {"Authorization": f"Bearer {enrolled['device_token']}"}

    # Update org policy
    put_res = client.put(
        "/v1/admin/policy",
        json={
            "work_domains": ["example.com"],
            "denied_domains": ["social.example"],
            "denied_apps": ["games.exe"],
            "browser_tracking_enabled": False,
            "working_hours": {"days": ["mon", "tue"], "start": "09:00", "end": "17:00", "timezone": "UTC"},
            "notice_version": notice_ver,
        },
        headers=admin_headers,
    )
    assert put_res.status_code == 200
    version = put_res.json()["version"]

    # Device policy with ETag
    p1 = client.get("/v1/device/policy", headers=dev_headers)
    assert p1.status_code == 200
    etag = p1.headers["ETag"]
    p2 = client.get("/v1/device/policy", headers={**dev_headers, "If-None-Match": etag})
    assert p2.status_code == 304

    # Device status updates last_seen_at
    st = client.post(
        "/v1/device/status",
        json={"collector_version": "0.2.0", "spool_depth": 0},
        headers=dev_headers,
    )
    assert st.status_code == 200
    assert st.json()["last_seen_at"] is not None

    # Admin computers & ingest-health (no payloads)
    comps = client.get("/v1/admin/computers", headers=admin_headers)
    assert comps.status_code == 200
    assert any(c["id"] == enrolled["workstation_id"] for c in comps.json())

    health = client.get("/v1/admin/ingest-health", headers=admin_headers)
    assert health.status_code == 200
    assert set(health.json().keys()) == {"batches_24h", "accepted_events_24h", "status_counts"}


def test_revoke_blocks_ingest_and_consent_gating(client, db_conn):
    admin_data = _create_admin_and_enroll(client, db_conn)
    admin_headers = {"Authorization": f"Bearer {admin_data['user_token']}"}

    emp_res = client.post(
        "/v1/admin/employees",
        json={"name": "Dave", "email": f"dave-{uuid4().hex[:8]}@example.com", "access_role": "employee"},
        headers=admin_headers,
    )
    emp_id = emp_res.json()["id"]
    code = client.post(
        "/v1/admin/enrollment-codes",
        json={"employee_id": emp_id, "kind": "device"},
        headers=admin_headers,
    ).json()["code"]
    notice_ver = client.get("/v1/notice").json()["version"]
    enrolled = client.post(
        "/v1/enroll",
        json={
            "code": code,
            "hostname": "dave-pc",
            "os": "Windows",
            "collector_version": "0.1.0",
            "accepted_notice_version": notice_ver,
        },
    ).json()
    dev_headers = {"Authorization": f"Bearer {enrolled['device_token']}"}
    user_headers = {"Authorization": f"Bearer {enrolled['user_token']}"}

    # Withdraw activity_capture consent -> ingest returns 403 consent_required
    wd = client.post(
        "/v1/me/consents",
        json={"scope": "activity_capture", "action": "withdraw"},
        headers=user_headers,
    )
    assert wd.status_code == 200

    sample_event = {
        "source_type": "app_focus",
        "source_name": "editor",
        "payload": {"app": "code.exe", "duration_seconds": 10},
    }
    sent_at = datetime.now(timezone.utc).isoformat()

    ingest_res = client.post(
        "/v1/ingest",
        json={"batch_id": str(uuid4()), "sent_at": sent_at, "events": [sample_event]},
        headers=dev_headers,
    )
    assert ingest_res.status_code == 403
    assert ingest_res.json()["error"]["code"] == "consent_required"

    # Re-grant consent, then revoke computer -> ingest returns 401
    gr = client.post(
        "/v1/me/consents",
        json={"scope": "activity_capture", "action": "grant"},
        headers=user_headers,
    )
    assert gr.status_code == 200

    rev = client.post(f"/v1/me/computers/{enrolled['workstation_id']}/revoke", headers=user_headers)
    assert rev.status_code == 200
    assert rev.json()["status"] == "revoked"

    ingest_after_rev = client.post(
        "/v1/ingest",
        json={"batch_id": str(uuid4()), "sent_at": sent_at, "events": [sample_event]},
        headers=dev_headers,
    )
    assert ingest_after_rev.status_code == 401
