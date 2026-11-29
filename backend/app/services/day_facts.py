from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import Any, Dict, List, Optional, Tuple, Union
from uuid import UUID
from zoneinfo import ZoneInfo

from psycopg import Connection
from psycopg.rows import dict_row

from app.schemas.day_facts import (
    AppUsageModel,
    BrowserEntryModel,
    CommitModel,
    DayFacts,
    FileStatModel,
    IdleBlockModel,
    ProjectFactsModel,
)


def compute_day_facts(
    employee_id: UUID,
    day: Union[str, date],
    tz: str = "UTC",
    conn: Optional[Connection] = None,
    events: Optional[List[Dict[str, Any]]] = None,
    employee_name: Optional[str] = None,
) -> DayFacts:
    """Compute ground-truth DayFacts for an employee over a whole day of events.

    Events can be passed directly (for in-memory evaluation) or queried from the DB via conn.
    Rules:
    - per container files (added, removed, edits), net lines
    - commits (hash, branch, message)
    - test/build runs keyed by (container, command): FAIL followed later by PASS counts as fixed,
      FAIL with no later PASS counts as open
    - browser / chrome: peak tabs, peak domain, longest session
    - idle blocks
    - active & idle seconds from session-end totals if present, else session span minus idle
    """
    if isinstance(day, str):
        day_date = date.fromisoformat(day)
        day_str = day
    else:
        day_date = day
        day_str = day.isoformat()

    try:
        zone = ZoneInfo(tz)
    except Exception:
        zone = timezone.utc

    day_start = datetime.combine(day_date, time.min, tzinfo=zone)
    day_end = datetime.combine(day_date, time.max, tzinfo=zone)

    if events is None:
        if conn is None:
            raise ValueError("Either events or conn must be provided to compute_day_facts")

        query = """
            SELECT id, ingest_batch_id, employee_id, source_type, source_name,
                   event_kind, occurred_at, duration_seconds, subject, container,
                   metrics, attributes, late
            FROM activity_events
            WHERE employee_id = %s AND occurred_at >= %s AND occurred_at <= %s
            ORDER BY occurred_at ASC;
        """
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (employee_id, day_start, day_end))
            day_events = cur.fetchall()

        if employee_name is None:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT display_name FROM employees WHERE id = %s;", (employee_id,))
                emp_row = cur.fetchone()
                employee_name = emp_row["display_name"] if emp_row else ""
    else:
        day_events = events
        if employee_name is None:
            employee_name = ""

    # Sort events chronologically
    def get_occurred_at(e: Dict[str, Any]) -> datetime:
        dt = e["occurred_at"]
        if isinstance(dt, str):
            dt = datetime.fromisoformat(dt.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt

    sorted_events = sorted(day_events, key=get_occurred_at)

    projects: Dict[str, ProjectFactsModel] = {}
    failing: Dict[Tuple[str, str], bool] = {}
    chrome: List[BrowserEntryModel] = []
    idle_blocks: List[IdleBlockModel] = []
    apps_map: Dict[Tuple[str, Optional[str]], int] = {}

    session_start_time: Optional[datetime] = None
    session_end_time: Optional[datetime] = None
    explicit_active_sec: Optional[int] = None
    explicit_idle_sec: Optional[int] = None
    current_idle_reason: str = ""

    def get_or_create_project(name: str) -> ProjectFactsModel:
        if name not in projects:
            projects[name] = ProjectFactsModel(name=name)
        return projects[name]

    for ev in sorted_events:
        kind = ev.get("event_kind")
        occurred = get_occurred_at(ev)
        time_str = occurred.astimezone(zone).strftime("%H:%M:%S")
        dur = int(float(ev.get("duration_seconds", 0.0) or 0.0))
        container = ev.get("container") or ""
        subject = ev.get("subject") or ""
        metrics = ev.get("metrics") or {}
        attrs = ev.get("attributes") or {}

        if kind == "session_start":
            if session_start_time is None:
                session_start_time = occurred
            user_attr = attrs.get("user")
            if user_attr and not employee_name:
                employee_name = str(user_attr)

        elif kind == "session_end":
            session_end_time = occurred
            if "total_active_sec" in attrs:
                explicit_active_sec = int(attrs["total_active_sec"])
            elif "total_active_sec" in metrics:
                explicit_active_sec = int(metrics["total_active_sec"])

            if "total_idle_sec" in attrs:
                explicit_idle_sec = int(attrs["total_idle_sec"])
            elif "total_idle_sec" in metrics:
                explicit_idle_sec = int(metrics["total_idle_sec"])

        elif kind == "ide_open":
            # container or subject indicates project
            proj_name = container or subject or attrs.get("project")
            if proj_name:
                get_or_create_project(proj_name)

        elif kind == "file_change":
            proj_name = container or attrs.get("project") or ""
            if proj_name:
                p = get_or_create_project(proj_name)
                fstat = p.files.setdefault(subject, FileStatModel())
                added = int(metrics.get("lines_added", 0.0))
                removed = int(metrics.get("lines_removed", 0.0))
                fstat.added += added
                fstat.removed += removed
                fstat.edits += 1

        elif kind == "commit":
            proj_name = container or attrs.get("project") or ""
            if proj_name:
                p = get_or_create_project(proj_name)
                c_hash = str(attrs.get("hash", ""))
                c_branch = str(attrs.get("branch", ""))
                c_msg = str(attrs.get("message", ""))
                p.commits.append(CommitModel(hash=c_hash, branch=c_branch, message=c_msg))

        elif kind == "command_run":
            proj_name = container or attrs.get("project") or ""
            if proj_name:
                p = get_or_create_project(proj_name)
                cmd = str(attrs.get("command", "") or attrs.get("cmd", ""))
                status = str(attrs.get("status", "")).upper()
                cmd_key = (p.name, cmd)

                if status == "FAIL":
                    if not failing.get(cmd_key):
                        failing[cmd_key] = True
                elif status == "PASS" and failing.get(cmd_key):
                    failing[cmd_key] = False
                    p.failures_fixed += 1
                    p.fixed_cmds.append(cmd)

        elif kind == "browser_activity":
            domain = str(attrs.get("domain", ""))
            title = str(attrs.get("title", ""))
            tabs_raw = metrics.get("active_tabs") or attrs.get("active_tabs") or metrics.get("tab_count") or attrs.get("tab_count")
            tabs = int(tabs_raw) if tabs_raw is not None else None
            chrome.append(
                BrowserEntryModel(
                    time=time_str,
                    domain=domain,
                    title=title,
                    tabs=tabs,
                    duration=dur,
                )
            )

        elif kind == "idle_start":
            current_idle_reason = str(attrs.get("reason", ""))

        elif kind == "idle_end":
            idle_dur = int(metrics.get("duration_sec", dur)) if "duration_sec" in metrics else dur
            reason = str(attrs.get("reason", current_idle_reason))
            idle_blocks.append(IdleBlockModel(reason=reason, duration=idle_dur))
            current_idle_reason = ""

        elif kind == "idle_block":
            reason = str(attrs.get("reason", ""))
            idle_blocks.append(IdleBlockModel(reason=reason, duration=dur))

        elif kind == "app_focus":
            app_name = str(attrs.get("app_name", "") or subject)
            if app_name:
                tag = attrs.get("context_tag")
                app_key = (app_name, str(tag) if tag else None)
                apps_map[app_key] = apps_map.get(app_key, 0) + dur

    # Resolve open failures
    for (pname, cmd), is_failing in failing.items():
        if is_failing and pname in projects:
            projects[pname].failures_open += 1
            projects[pname].open_cmds.append(cmd)

    # Compute line totals for projects
    for p in projects.values():
        p.added = sum(f.added for f in p.files.values())
        p.removed = sum(f.removed for f in p.files.values())
        p.net = p.added - p.removed

    # Active / idle time calculations
    if explicit_idle_sec is not None:
        idle_sec = explicit_idle_sec
    else:
        idle_sec = sum(b.duration for b in idle_blocks)

    if explicit_active_sec is not None:
        active_sec = explicit_active_sec
    else:
        if session_start_time and session_end_time:
            total_span = int((session_end_time - session_start_time).total_seconds())
            active_sec = max(0, total_span - idle_sec)
        elif sorted_events:
            total_span = int((get_occurred_at(sorted_events[-1]) - get_occurred_at(sorted_events[0])).total_seconds())
            active_sec = max(0, total_span - idle_sec)
        else:
            active_sec = 0

    # Browser peak and longest session
    peak_entry = max(chrome, key=lambda c: (c.tabs or 0)) if chrome else None
    longest_session = max(chrome, key=lambda c: (c.duration or 0)) if chrome else None

    # App usage list
    apps_list = (
        [
            AppUsageModel(app_name=k[0], context_tag=k[1], seconds=v)
            for k, v in apps_map.items()
        ]
        if apps_map
        else None
    )

    return DayFacts(
        schema_version="1.0",
        employee_id=str(employee_id),
        employee=employee_name or "",
        date=day_str,
        active_sec=active_sec,
        idle_sec=idle_sec,
        projects=projects,
        chrome=chrome if chrome else None,
        apps=apps_list,
        idle_blocks=idle_blocks,
        total_commits=sum(len(p.commits) for p in projects.values()),
        total_fixed=sum(p.failures_fixed for p in projects.values()),
        total_open=sum(p.failures_open for p in projects.values()),
        peak_tabs=peak_entry.tabs if peak_entry else None,
        peak_domain=peak_entry.domain if peak_entry else None,
        longest_session_domain=longest_session.domain if longest_session else None,
        longest_session_title=longest_session.title if longest_session else None,
        longest_session_duration=longest_session.duration if longest_session else None,
    )
