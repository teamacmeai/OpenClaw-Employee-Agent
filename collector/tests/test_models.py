from datetime import datetime, timezone
import json
import pytest
from oc_collector.models import RawEvent, build_raw_event


def test_build_raw_event():
    ev = build_raw_event(
        event_kind="file_change",
        occurred_at=datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc),
        source_type="file_activity",
        source_name="editor",
        duration_seconds=1.5,
        subject="app/main.py",
        container="backend",
        metrics={"lines_added": 10.0, "lines_removed": 2.0},
        attributes={"language": "python", "status": "ok"},
    )
    assert ev.source_type == "file_activity"
    assert ev.source_name == "editor"
    assert ev.payload["event_kind"] == "file_change"
    assert ev.payload["occurred_at"] == "2026-11-29T10:00:00+00:00"
    assert ev.payload["duration_seconds"] == 1.5
    assert ev.payload["subject"] == "app/main.py"
    assert ev.payload["container"] == "backend"
    assert ev.payload["metrics"] == {"lines_added": 10.0, "lines_removed": 2.0}
    assert ev.payload["attributes"] == {"language": "python", "status": "ok"}


def test_build_raw_event_strips_invalid_metrics_and_attributes():
    ev = build_raw_event(
        event_kind="test_run",
        occurred_at="2026-11-29T10:00:00Z",
        metrics={"valid": 5, "invalid_str": "123", "invalid_bool": True},  # type: ignore
        attributes={"str_val": "hello", "int_val": 42, "nested": {"bad": 1}},  # type: ignore
    )
    assert ev.payload["metrics"] == {"valid": 5.0}
    assert ev.payload["attributes"] == {"str_val": "hello", "int_val": 42}
