from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.security import generate_user_token, hash_token
from app.main import app
from app.repositories.audit_repo import AuditLogRepository
from app.repositories.employee_repo import EmployeeRepository
from app.repositories.report_repo import DailyReportRepository
from app.repositories.user_token_repo import UserTokenRepository


@pytest.fixture
def api_client():
    return TestClient(app)


def test_cli_issue_user_token_and_auth(db_conn):
    """Test user token generation, storage in user_tokens, and authentication."""
    emp_repo = EmployeeRepository(db_conn)
    user_tok_repo = UserTokenRepository(db_conn)

    emp_id = uuid4()
    emp = emp_repo.create(
        id=emp_id,
        external_ref=f"test-emp-{emp_id.hex[:6]}",
        display_name="Test Alice",
        role_id="dev",
        access_role="employee",
    )

    raw_token, prefix, token_hash = generate_user_token()
    token_id = uuid4()
    tok_record = user_tok_repo.create(
        id=token_id,
        employee_id=emp_id,
        prefix=prefix,
        token_hash=token_hash,
    )
    assert tok_record["employee_id"] == emp_id
    assert tok_record["prefix"] == prefix

    # Test lookup
    found = user_tok_repo.get_by_hash(token_hash)
    assert found is not None
    assert found["id"] == token_id


def test_rbac_and_reporting_endpoints(api_client, db_conn):
    """Test RBAC enforcement across employee, manager, admin roles and audit logging."""
    emp_repo = EmployeeRepository(db_conn)
    user_tok_repo = UserTokenRepository(db_conn)
    report_repo = DailyReportRepository(db_conn)
    audit_repo = AuditLogRepository(db_conn)

    # 1. Setup Employees: 1 regular employee, 1 manager, 1 admin
    today = date(2026, 11, 28)

    emp_id = uuid4()
    emp_repo.create(
        id=emp_id,
        external_ref=f"emp-{emp_id.hex[:6]}",
        display_name="Emp Alice",
        role_id="engineer",
        access_role="employee",
    )
    emp_tok, _, emp_hash = generate_user_token()
    user_tok_repo.create(id=uuid4(), employee_id=emp_id, prefix="ocu", token_hash=emp_hash)

    mgr_id = uuid4()
    emp_repo.create(
        id=mgr_id,
        external_ref=f"mgr-{mgr_id.hex[:6]}",
        display_name="Mgr Bob",
        role_id="manager",
        access_role="manager",
    )
    mgr_tok, _, mgr_hash = generate_user_token()
    user_tok_repo.create(id=uuid4(), employee_id=mgr_id, prefix="ocu", token_hash=mgr_hash)

    admin_id = uuid4()
    emp_repo.create(
        id=admin_id,
        external_ref=f"admin-{admin_id.hex[:6]}",
        display_name="Admin Charlie",
        role_id="admin",
        access_role="admin",
    )
    admin_tok, _, admin_hash = generate_user_token()
    user_tok_repo.create(id=uuid4(), employee_id=admin_id, prefix="ocu", token_hash=admin_hash)

    # 2. Seed a report for Emp Alice
    facts = {
        "date": "2026-11-28",
        "employee": "Emp Alice",
        "active_sec": 7200,
        "idle_sec": 1800,
        "total_commits": 3,
        "total_open": 1,
        "total_fixed": 2,
        "projects": {
            "checkout-web": {
                "name": "checkout-web",
                "net": 120,
                "failures_open": 1,
                "failures_fixed": 2,
                "commits": [
                    {"hash": "c111", "branch": "main", "message": "secret commit message 1"},
                    {"hash": "c222", "branch": "feat", "message": "secret commit message 2"},
                ],
                "files": {
                    "src/secret_path.py": {"added": 120, "removed": 0, "edits": 1}
                },
            }
        },
    }
    report_repo.upsert_report(
        id=uuid4(),
        employee_id=emp_id,
        day=today,
        facts=facts,
        report_md="# Alice EOD Report\nSensitive markdown details",
        narrative="Alice worked on checkout-web shipping feature flags.",
        narrative_status="ok",
    )

    # --- Test 1: GET /v1/me/reports and /v1/me/reports/{day} ---
    # Employee Alice accesses her own reports
    resp = api_client.get("/v1/me/reports", headers={"Authorization": f"Bearer {emp_tok}"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1
    assert data["items"][0]["day"] == "2026-11-28"
    assert data["items"][0]["report_md"] == "# Alice EOD Report\nSensitive markdown details"

    resp = api_client.get(f"/v1/me/reports/{today.isoformat()}", headers={"Authorization": f"Bearer {emp_tok}"})
    assert resp.status_code == 200
    assert resp.json()["narrative"] == "Alice worked on checkout-web shipping feature flags."

    # --- Test 2: RBAC - Employee forbidden from accessing manager / admin endpoints ---
    resp = api_client.get(f"/v1/team/summary?date={today.isoformat()}", headers={"Authorization": f"Bearer {emp_tok}"})
    assert resp.status_code == 403

    resp = api_client.get(f"/v1/team/employees/{emp_id}/report?day={today.isoformat()}", headers={"Authorization": f"Bearer {emp_tok}"})
    assert resp.status_code == 403

    resp = api_client.get("/v1/admin/audit", headers={"Authorization": f"Bearer {emp_tok}"})
    assert resp.status_code == 403

    # --- Test 3: Manager access to /v1/team/summary ---
    resp = api_client.get(f"/v1/team/summary?date={today.isoformat()}", headers={"Authorization": f"Bearer {mgr_tok}"})
    assert resp.status_code == 200
    summary_data = resp.json()
    assert summary_data["date"] == "2026-11-28"
    emp_summary = next((s for s in summary_data["summaries"] if s["employee_id"] == str(emp_id)), None)
    assert emp_summary is not None
    assert emp_summary["active_hours"] == 2.0  # 7200 sec
    assert emp_summary["net_lines"] == 120
    assert emp_summary["open_failures"] == 1
    assert emp_summary["narrative"] == "Alice worked on checkout-web shipping feature flags."

    # Guardrail verification: manager summary contains NO file paths, commit messages or raw events
    raw_text = resp.text
    assert "secret_path.py" not in raw_text
    assert "secret commit message" not in raw_text

    # Manager summary with container filter
    resp = api_client.get(f"/v1/team/summary?date={today.isoformat()}&container=checkout-web", headers={"Authorization": f"Bearer {mgr_tok}"})
    assert resp.status_code == 200
    assert len(resp.json()["summaries"]) >= 1

    resp = api_client.get(f"/v1/team/summary?date={today.isoformat()}&container=non-existent", headers={"Authorization": f"Bearer {mgr_tok}"})
    assert resp.status_code == 200
    assert len(resp.json()["summaries"]) == 0

    # --- Test 4: Manager access to /v1/team/employees/{id}/report (audited) ---
    resp = api_client.get(f"/v1/team/employees/{emp_id}/report?day={today.isoformat()}", headers={"Authorization": f"Bearer {mgr_tok}"})
    assert resp.status_code == 200
    rep_summary = resp.json()
    assert rep_summary["employee_id"] == str(emp_id)
    assert rep_summary["active_hours"] == 2.0
    assert rep_summary["idle_hours"] == 0.5  # 1800 sec
    assert rep_summary["total_commits"] == 3
    assert rep_summary["total_net_lines"] == 120
    assert rep_summary["total_failures_open"] == 1
    assert rep_summary["total_failures_fixed"] == 2
    assert len(rep_summary["containers"]) == 1
    assert rep_summary["containers"][0]["container"] == "checkout-web"
    assert rep_summary["containers"][0]["commits_count"] == 2
    assert rep_summary["containers"][0]["net_lines"] == 120

    # Guardrail verification: summary view has NO file paths, commit messages or markdown
    raw_text = resp.text
    assert "secret_path.py" not in raw_text
    assert "secret commit message" not in raw_text
    assert "# Alice EOD Report" not in raw_text

    # Manager forbidden from admin audit
    resp = api_client.get("/v1/admin/audit", headers={"Authorization": f"Bearer {mgr_tok}"})
    assert resp.status_code == 403

    # --- Test 5: Admin access to /v1/admin/audit ---
    resp = api_client.get("/v1/admin/audit", headers={"Authorization": f"Bearer {admin_tok}"})
    assert resp.status_code == 200
    audit_data = resp.json()
    assert audit_data["total"] >= 1
    # Check that Manager's read of Alice's report was audited
    audit_entry = next((a for a in audit_data["items"] if a["target_employee_id"] == str(emp_id)), None)
    assert audit_entry is not None
    assert audit_entry["actor_employee_id"] == str(mgr_id)
    assert audit_entry["action"] == "read_employee_report"
    assert f"/v1/team/employees/{emp_id}/report" in audit_entry["resource"]


def test_user_token_expiry_and_revocation(api_client, db_conn):
    """Test expired, revoked, and malformed user tokens return 401."""
    emp_repo = EmployeeRepository(db_conn)
    user_tok_repo = UserTokenRepository(db_conn)

    emp_id = uuid4()
    emp_repo.create(
        id=emp_id,
        external_ref=f"test-rev-{emp_id.hex[:6]}",
        display_name="Revoke Test",
        role_id="dev",
        access_role="employee",
    )

    # Expired token
    exp_tok, _, exp_hash = generate_user_token()
    user_tok_repo.create(
        id=uuid4(),
        employee_id=emp_id,
        prefix="ocu",
        token_hash=exp_hash,
        expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
    )

    resp = api_client.get("/v1/me/reports", headers={"Authorization": f"Bearer {exp_tok}"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"
    assert resp.json()["error"]["message"] == "Invalid or missing authentication token"

    # Revoked token
    rev_tok, _, rev_hash = generate_user_token()
    rev_tok_id = uuid4()
    user_tok_repo.create(
        id=rev_tok_id,
        employee_id=emp_id,
        prefix="ocu",
        token_hash=rev_hash,
    )
    user_tok_repo.revoke(rev_tok_id)

    resp = api_client.get("/v1/me/reports", headers={"Authorization": f"Bearer {rev_tok}"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"
    assert resp.json()["error"]["message"] == "Invalid or missing authentication token"

    # Missing and malformed tokens
    resp = api_client.get("/v1/me/reports")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"

    resp = api_client.get("/v1/me/reports", headers={"Authorization": "Bearer bad-token-xyz"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"
