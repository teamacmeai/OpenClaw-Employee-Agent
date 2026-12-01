from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from psycopg import Connection

from app.config import get_settings
from app.repositories.audit_repo import AuditLogRepository
from app.repositories.policy_repo import PolicyRepository

DEFAULT_ORG_POLICY: dict = {
    "work_domains": [],
    "denied_domains": [],
    "denied_apps": [],
    "browser_tracking_enabled": False,
    "working_hours": {
        "days": ["mon", "tue", "wed", "thu", "fri"],
        "start": "09:00",
        "end": "18:00",
        "timezone": "Asia/Dhaka",
    },
    "notice_version": "1.0",
}


def get_notice() -> dict[str, str]:
    """Read privacy notice markdown and version from NOTICE_FILE."""
    settings = get_settings()
    candidates = [
        Path(settings.notice_file),
        Path(__file__).resolve().parent.parent.parent.parent / settings.notice_file,
    ]
    markdown = "# Privacy Notice\n\nVersion: 1.0\n"
    for path in candidates:
        if path.is_file():
            markdown = path.read_text(encoding="utf-8")
            break

    version = "1.0"
    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("version:"):
            parsed = stripped.split(":", 1)[1].strip()
            if parsed:
                version = parsed
            break
    return {"version": version, "markdown": markdown}


def get_current_policy(conn: Connection) -> dict:
    """Return the latest org_policy row or the default v1 policy."""
    row = PolicyRepository(conn).get_latest()
    if row is None:
        return {
            "version": 1,
            "policy": dict(DEFAULT_ORG_POLICY),
            "updated_at": datetime.now(timezone.utc),
        }
    return {
        "version": row["version"],
        "policy": row["policy"],
        "updated_at": row["created_at"],
    }


def update_policy(
    conn: Connection,
    policy_data: dict,
    updated_by: UUID,
) -> dict:
    """Insert a new versioned org_policy row and record an audit log entry."""
    repo = PolicyRepository(conn)
    latest = repo.get_latest()
    next_version = (latest["version"] + 1) if latest else 1
    row = repo.insert_version(
        id=uuid4(),
        version=next_version,
        policy=policy_data,
        updated_by=updated_by,
    )
    AuditLogRepository(conn).log(
        id=uuid4(),
        actor_employee_id=updated_by,
        action="org_policy_updated",
        resource=f"org_policy:v{next_version}",
    )
    return {
        "version": row["version"],
        "policy": row["policy"],
        "updated_at": row["created_at"],
    }
