from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Dict, List
from uuid import uuid4

LINE_RE = re.compile(r"^\[(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})\] (\w+)\s*(.*)$")
KV_RE = re.compile(r'(\w+)=(?:"([^"]*)"|(\S+))')


def log_to_raw_events(log_text: str) -> List[Dict[str, Any]]:
    """Convert an eval text log into RawEvent-compatible dicts using PH-04 canonical kinds.

    This allows tests to push synthetic days through the real ingest service / adapter registry.
    """
    raw_events: List[Dict[str, Any]] = []

    for raw in log_text.splitlines():
        m = LINE_RE.match(raw.strip())
        if not m:
            continue
        date_str, time_str, kind, rest = m.groups()
        dt_str = f"{date_str}T{time_str}Z"
        kv = {k: (q or v) for k, q, v in KV_RE.findall(rest)}

        if kind == "SESSION_START":
            raw_events.append(
                {
                    "source_type": "generic",
                    "source_name": "session-manager",
                    "payload": {
                        "event_kind": "session_start",
                        "occurred_at": dt_str,
                        "duration_seconds": 0.0,
                        "subject": kv.get("workstation"),
                        "container": None,
                        "metrics": {},
                        "attributes": {
                            "user": kv.get("user"),
                            "action": "login",
                        },
                    },
                }
            )
        elif kind == "SESSION_END":
            raw_events.append(
                {
                    "source_type": "generic",
                    "source_name": "session-manager",
                    "payload": {
                        "event_kind": "session_end",
                        "occurred_at": dt_str,
                        "duration_seconds": 0.0,
                        "subject": kv.get("user"),
                        "container": None,
                        "metrics": {
                            "total_active_sec": float(kv.get("total_active_sec", 0)),
                            "total_idle_sec": float(kv.get("total_idle_sec", 0)),
                        },
                        "attributes": {
                            "user": kv.get("user"),
                            "total_active_sec": int(kv.get("total_active_sec", 0)),
                            "total_idle_sec": int(kv.get("total_idle_sec", 0)),
                            "action": "logout",
                        },
                    },
                }
            )
        elif kind == "IDE_OPEN":
            raw_events.append(
                {
                    "source_type": "generic",
                    "source_name": "editor",
                    "payload": {
                        "event_kind": "ide_open",
                        "occurred_at": dt_str,
                        "duration_seconds": 0.0,
                        "subject": kv.get("project"),
                        "container": kv.get("project"),
                        "metrics": {},
                        "attributes": {
                            "project": kv.get("project"),
                            "action": "open_ide",
                        },
                    },
                }
            )
        elif kind == "FILE_EDIT":
            added = float(kv.get("lines_added", 0))
            removed = float(kv.get("lines_removed", 0))
            raw_events.append(
                {
                    "source_type": "file_activity",
                    "source_name": "code-editor",
                    "payload": {
                        "file_path": kv.get("file"),
                        "event_kind": "file_change",
                        "occurred_at": dt_str,
                        "duration_seconds": 0.0,
                        "lines_added": added,
                        "lines_removed": removed,
                        "lines_changed": added + removed,
                        "change_type": "modify",
                        "project": kv.get("project"),
                        "container": kv.get("project"),
                    },
                }
            )
        elif kind == "GIT_COMMIT":
            raw_events.append(
                {
                    "source_type": "generic",
                    "source_name": "git-vcs",
                    "payload": {
                        "event_kind": "commit",
                        "occurred_at": dt_str,
                        "duration_seconds": 0.0,
                        "subject": kv.get("hash"),
                        "container": kv.get("project"),
                        "metrics": {
                            "files_changed": float(kv.get("files_changed", 1)),
                        },
                        "attributes": {
                            "project": kv.get("project"),
                            "hash": kv.get("hash"),
                            "branch": kv.get("branch"),
                            "message": kv.get("message"),
                        },
                    },
                }
            )
        elif kind == "TERMINAL_RUN":
            raw_events.append(
                {
                    "source_type": "generic",
                    "source_name": "terminal",
                    "payload": {
                        "event_kind": "command_run",
                        "occurred_at": dt_str,
                        "duration_seconds": 0.0,
                        "subject": kv.get("cmd"),
                        "container": kv.get("project"),
                        "metrics": {
                            "exit_code": float(kv.get("exit_code", 0)),
                        },
                        "attributes": {
                            "project": kv.get("project"),
                            "command": kv.get("cmd"),
                            "status": kv.get("status"),
                        },
                    },
                }
            )
        elif kind == "BROWSER_ACTIVITY":
            tabs = float(kv.get("active_tabs", 0))
            dur = float(kv.get("duration_sec", 0))
            raw_events.append(
                {
                    "source_type": "generic",
                    "source_name": "browser",
                    "payload": {
                        "event_kind": "browser_activity",
                        "occurred_at": dt_str,
                        "duration_seconds": dur,
                        "subject": kv.get("domain"),
                        "container": None,
                        "metrics": {
                            "active_tabs": tabs,
                            "tab_count": tabs,
                        },
                        "attributes": {
                            "domain": kv.get("domain"),
                            "title": kv.get("title"),
                            "active_tabs": int(tabs),
                            "tab_count": int(tabs),
                        },
                    },
                }
            )
        elif kind == "IDLE_START":
            raw_events.append(
                {
                    "source_type": "generic",
                    "source_name": "idle-detector",
                    "payload": {
                        "event_kind": "idle_start",
                        "occurred_at": dt_str,
                        "duration_seconds": 0.0,
                        "subject": "idle",
                        "container": None,
                        "metrics": {},
                        "attributes": {
                            "reason": kv.get("reason"),
                        },
                    },
                }
            )
        elif kind == "IDLE_END":
            dur = float(kv.get("duration_sec", 0))
            raw_events.append(
                {
                    "source_type": "generic",
                    "source_name": "idle-detector",
                    "payload": {
                        "event_kind": "idle_end",
                        "occurred_at": dt_str,
                        "duration_seconds": dur,
                        "subject": "idle",
                        "container": None,
                        "metrics": {
                            "duration_sec": dur,
                        },
                        "attributes": {
                            "action": "resume",
                        },
                    },
                }
            )

    return raw_events
