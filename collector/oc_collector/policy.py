from datetime import datetime, time, timezone
import json
import os
from pathlib import Path
from typing import Optional, Set


DAY_MAP = {
    "mon": 0, "monday": 0,
    "tue": 1, "tuesday": 1,
    "wed": 2, "wednesday": 2,
    "thu": 3, "thursday": 3,
    "fri": 4, "friday": 4,
    "sat": 5, "saturday": 5,
    "sun": 6, "sunday": 6,
}


def is_within_working_hours(
    working_hours_spec: Optional[str],
    dt: Optional[datetime] = None,
) -> bool:
    """Check if the given datetime is within working hours.

    Format of working_hours_spec:
      - None or empty string: always True (no restrictions)
      - "08:00-19:00" -> applied Monday to Friday (weekdays by default)
      - "08:00-19:00:mon,tue,wed,thu,fri" -> explicit days
      - "09:00-17:00:all" -> every day
    """
    if not working_hours_spec or not working_hours_spec.strip():
        return True

    if dt is None:
        dt = datetime.now(timezone.utc)
    else:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)

    spec = working_hours_spec.strip().lower()
    days_spec: Optional[str] = None
    if spec.count(":") >= 3:
        # e.g. "08:00-19:00:all" or "08:00-19:00:mon,tue,wed"
        time_part, days_spec = spec.rsplit(":", 1)
    elif spec.count(":") == 2:
        # "08:00-19:00" -> time range only (no days_spec)
        time_part = spec
    elif spec.count(":") == 1:
        # e.g. "9-17:all" or single time
        if any(c in spec.split(":")[-1] for c in ("all", "mon", "tue", "wed", "thu", "fri", "sat", "sun", "week")):
            time_part, days_spec = spec.rsplit(":", 1)
        else:
            time_part = spec
    else:
        time_part = spec

    # Default days: Monday (0) to Friday (4)
    allowed_days: Set[int] = {0, 1, 2, 3, 4}
    if days_spec:
        if days_spec in ("all", "*"):
            allowed_days = {0, 1, 2, 3, 4, 5, 6}
        elif days_spec in ("weekdays", "weekday"):
            allowed_days = {0, 1, 2, 3, 4}
        elif days_spec in ("weekends", "weekend"):
            allowed_days = {5, 6}
        else:
            custom_days = set()
            for d in days_spec.split(","):
                d = d.strip()
                if d in DAY_MAP:
                    custom_days.add(DAY_MAP[d])
            if custom_days:
                allowed_days = custom_days

    # Check weekday
    if dt.weekday() not in allowed_days:
        return False

    # Check time range
    if "-" in time_part:
        start_str, end_str = time_part.split("-", 1)
        start_t = datetime.strptime(start_str.strip(), "%H:%M").time()
        end_t = datetime.strptime(end_str.strip(), "%H:%M").time()

        current_t = dt.time()
        if start_t <= end_t:
            return start_t <= current_t <= end_t
        else:
            # Over midnight
            return current_t >= start_t or current_t <= end_t

    return True


_OS_FORBIDDEN_POSIX = {
    "/", "/bin", "/boot", "/dev", "/etc", "/lib", "/lib64",
    "/proc", "/root", "/run", "/sbin", "/sys", "/usr", "/var",
    "/system", "/library", "/applications",
}

_OS_FORBIDDEN_WIN_NAMES = {
    "windows", "program files", "program files (x86)", "programdata",
    "system volume information", "$recycle.bin", "recovery",
}


def validate_allowlisted_root(path_str: str) -> str:
    """Validate an allowlisted root directory.

    Must exist, be a directory, and not be a drive root or OS system folder.
    Returns the resolved string path or raises ValueError.
    """
    p = Path(path_str).expanduser()
    if not p.exists() or not p.is_dir():
        raise ValueError(f"Allowlisted root does not exist or is not a directory: {path_str}")

    resolved = p.resolve()
    # Drive root check (e.g. C:\ or /)
    if resolved == resolved.parent:
        raise ValueError(f"Allowlisted root cannot be a drive or filesystem root: {path_str}")

    norm_lower = str(resolved).replace("\\", "/").rstrip("/").lower()
    if norm_lower in _OS_FORBIDDEN_POSIX:
        raise ValueError(f"Allowlisted root cannot be an OS folder: {path_str}")

    # Windows system folder check (e.g. C:\Windows, C:\Program Files)
    parts = resolved.parts
    if len(parts) >= 2 and parts[1].lower() in _OS_FORBIDDEN_WIN_NAMES:
        raise ValueError(f"Allowlisted root cannot be an OS folder: {path_str}")

    return str(resolved)


def merge_policy(org_policy: dict, local_settings: dict) -> dict:
    """Merge server org policy with local employee settings.

    Org-mandated denies and browser_tracking_enabled always win.
    Org entries are returned with locked=True so they cannot be removed locally.
    """
    org_denied_apps = list(org_policy.get("denied_apps") or [])
    org_denied_domains = list(org_policy.get("denied_domains") or [])
    org_work_domains = list(org_policy.get("work_domains") or [])

    local_ignored_apps = [a for a in (local_settings.get("ignored_apps") or []) if a not in org_denied_apps]
    local_private_apps = [a for a in (local_settings.get("private_apps") or []) if a not in org_denied_apps]
    local_private_domains = [d for d in (local_settings.get("private_domains") or []) if d not in org_denied_domains]
    local_private_folders = list(local_settings.get("private_folders") or [])
    allowlisted_roots = list(local_settings.get("allowlisted_roots") or [])

    return {
        "policy_version": org_policy.get("version"),
        "notice_version": org_policy.get("notice_version"),
        "browser_tracking_enabled": bool(org_policy.get("browser_tracking_enabled", False)),
        "working_hours": org_policy.get("working_hours") or local_settings.get("working_hours"),
        "work_domains": [{"value": d, "locked": True} for d in org_work_domains],
        "denied_apps": (
            [{"value": a, "locked": True} for a in org_denied_apps]
            + [{"value": a, "locked": False} for a in local_ignored_apps]
        ),
        "private_apps": (
            [{"value": a, "locked": True} for a in org_denied_apps]
            + [{"value": a, "locked": False} for a in local_private_apps]
        ),
        "private_domains": (
            [{"value": d, "locked": True} for d in org_denied_domains]
            + [{"value": d, "locked": False} for d in local_private_domains]
        ),
        "private_folders": [{"value": f, "locked": False} for f in local_private_folders],
        "allowlisted_roots": [{"value": r, "locked": False} for r in allowlisted_roots],
    }


class PolicySyncer:
    """Pulls GET /v1/device/policy with If-None-Match and handles revocation/offline."""

    def __init__(
        self,
        backend_url: str,
        token_loader,
        cache_path: Path,
        client=None,
        on_revoked=None,
    ) -> None:
        self.backend_url = backend_url.rstrip("/")
        self.token_loader = token_loader
        self.cache_path = Path(cache_path)
        self.client = client
        self.on_revoked = on_revoked
        self.revoked = False
        self.org_policy: dict = self._load_cache()

    def _load_cache(self) -> dict:
        if self.cache_path.is_file():
            try:
                return json.loads(self.cache_path.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def _save_cache(self, policy: dict) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.cache_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(policy), encoding="utf-8")
        os.replace(tmp, self.cache_path)

    def sync_once(self) -> str:
        """Perform one policy sync. Returns 'updated', 'not_modified', 'revoked', 'unauthenticated', or 'offline'."""
        token = self.token_loader()
        if not token:
            return "unauthenticated"

        headers = {"Authorization": f"Bearer {token}"}
        version = self.org_policy.get("version")
        if version is not None:
            headers["If-None-Match"] = f'"{version}"'

        import httpx
        client = self.client if self.client is not None else httpx.Client(timeout=10.0)
        should_close = self.client is None
        try:
            resp = client.get(f"{self.backend_url}/v1/device/policy", headers=headers)
            if resp.status_code == 304:
                return "not_modified"
            if resp.status_code in (401, 403):
                self.revoked = True
                if self.on_revoked:
                    self.on_revoked()
                return "revoked"
            if resp.status_code == 200:
                data = resp.json()
                self.org_policy = data
                self._save_cache(data)
                return "updated"
            return "offline"
        except Exception:
            return "offline"
        finally:
            if should_close:
                client.close()
