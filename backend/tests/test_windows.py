"""Tests for WindowBuilder, window deduplication, aggregation, capping, and processor worker."""

from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.services.window_builder import WindowBuilder
from app.workers.processor import employee_lock_key


def test_align_window_start() -> None:
    builder = WindowBuilder(window_minutes=15)
    dt1 = datetime(2026, 11, 29, 10, 14, 30, tzinfo=timezone.utc)
    aligned1 = builder.align_window_start(dt1)
    assert aligned1 == datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc)

    dt2 = datetime(2026, 11, 29, 10, 45, 0, tzinfo=timezone.utc)
    aligned2 = builder.align_window_start(dt2)
    assert aligned2 == datetime(2026, 11, 29, 10, 45, 0, tzinfo=timezone.utc)

    dt3 = datetime(2026, 11, 29, 10, 59, 59, tzinfo=timezone.utc)
    aligned3 = builder.align_window_start(dt3)
    assert aligned3 == datetime(2026, 11, 29, 10, 45, 0, tzinfo=timezone.utc)


def test_deduplicate_events() -> None:
    builder = WindowBuilder(window_minutes=15, dedup_seconds=5.0)

    t0 = datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 11, 29, 10, 0, 2, tzinfo=timezone.utc)
    t2 = datetime(2026, 11, 29, 10, 0, 8, tzinfo=timezone.utc)

    events = [
        # Repeated file change within 2s -> should deduplicate
        {
            "occurred_at": t0,
            "source_type": "file_activity",
            "source_name": "editor",
            "event_kind": "file_change",
            "subject": "app.py",
            "container": "backend",
            "duration_seconds": 1.0,
        },
        {
            "occurred_at": t1,
            "source_type": "file_activity",
            "source_name": "editor",
            "event_kind": "file_change",
            "subject": "app.py",
            "container": "backend",
            "duration_seconds": 1.0,
        },
        # Same event 8s later -> should keep
        {
            "occurred_at": t2,
            "source_type": "file_activity",
            "source_name": "editor",
            "event_kind": "file_change",
            "subject": "app.py",
            "container": "backend",
            "duration_seconds": 1.0,
        },
        # Commit at t1 -> commits are never deduplicated
        {
            "occurred_at": t1,
            "source_type": "generic",
            "source_name": "git",
            "event_kind": "commit",
            "subject": "h1",
            "container": "backend",
            "duration_seconds": 0.0,
        },
        {
            "occurred_at": t1,
            "source_type": "generic",
            "source_name": "git",
            "event_kind": "commit",
            "subject": "h2",
            "container": "backend",
            "duration_seconds": 0.0,
        },
    ]

    deduped = builder.deduplicate(events)
    assert len(deduped) == 4
    file_changes = [e for e in deduped if e["event_kind"] == "file_change"]
    assert len(file_changes) == 2
    assert file_changes[0]["occurred_at"] == t0
    assert file_changes[1]["occurred_at"] == t2


def test_window_aggregation_and_capping() -> None:
    builder = WindowBuilder(window_minutes=15, max_items=200)

    t0 = datetime(2026, 11, 29, 10, 5, 0, tzinfo=timezone.utc)
    events = [
        {
            "occurred_at": t0,
            "source_type": "file_activity",
            "source_name": "editor",
            "event_kind": "file_change",
            "subject": "main.py",
            "container": "repo",
            "duration_seconds": 10.0,
            "metrics": {"lines_added": 5, "lines_removed": 1},
            "attributes": {"lang": "python"},
        },
        {
            "occurred_at": datetime(2026, 11, 29, 10, 10, 0, tzinfo=timezone.utc),
            "source_type": "file_activity",
            "source_name": "editor",
            "event_kind": "file_change",
            "subject": "main.py",
            "container": "repo",
            "duration_seconds": 20.0,
            "metrics": {"lines_added": 3, "lines_removed": 2},
            "attributes": {"lang": "python"},
        },
        {
            "occurred_at": datetime(2026, 11, 29, 10, 12, 0, tzinfo=timezone.utc),
            "source_type": "generic",
            "source_name": "git",
            "event_kind": "commit",
            "subject": "abc1234",
            "container": "repo",
            "duration_seconds": 0.0,
            "metrics": {},
            "attributes": {"hash": "abc1234", "branch": "main", "message": "feat: init"},
        },
    ]

    windows = builder.build_windows(events)
    assert len(windows) == 1
    w = windows[0]
    assert w.window_start == datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc)
    assert w.window_end == datetime(2026, 11, 29, 10, 15, 0, tzinfo=timezone.utc)
    assert w.active_seconds == 30.0
    assert w.idle_seconds == 0.0
    assert len(w.items) == 2

    file_change_item = next(it for it in w.items if it["event_kind"] == "file_change")
    assert file_change_item["count"] == 2
    assert file_change_item["duration_seconds"] == 30.0
    assert file_change_item["metrics"]["lines_added"] == 8.0
    assert file_change_item["metrics"]["lines_removed"] == 3.0


def test_window_capping() -> None:
    builder = WindowBuilder(window_minutes=15, max_items=5)
    events = [
        {
            "occurred_at": datetime(2026, 11, 29, 10, 1, i, tzinfo=timezone.utc),
            "source_type": "generic",
            "source_name": "git",
            "event_kind": "commit",
            "subject": f"hash_{i}",
            "container": "repo",
            "duration_seconds": 1.0,
            "metrics": {},
            "attributes": {"hash": f"hash_{i}"},
        }
        for i in range(10)
    ]
    windows = builder.build_windows(events)
    assert len(windows) == 1
    assert len(windows[0].items) == 5  # Capped at 5


def test_employee_lock_key() -> None:
    emp_id = uuid4()
    key = employee_lock_key(emp_id)
    assert isinstance(key, int)
    assert -2147483648 <= key <= 2147483647
