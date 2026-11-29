import time
from pathlib import Path
from oc_collector.containers import CollectorContainerResolver
from oc_collector.models import RawEvent
from oc_collector.sources.files import (
    FileLRUCache,
    FileChangeAccumulator,
    compute_line_deltas,
)


def test_line_deltas_computation():
    old = ["line 1", "line 2", "line 3"]
    new = ["line 1", "line 2 modified", "line 3", "line 4"]
    added, removed = compute_line_deltas(old, new)
    assert added == 2
    assert removed == 1

    # Brand new file (old is None)
    added, removed = compute_line_deltas(None, ["a", "b", "c"])
    assert added == 3
    assert removed == 0


def test_lru_cache_bounds():
    cache = FileLRUCache(capacity=3)
    cache.put("f1", ["1"])
    cache.put("f2", ["2"])
    cache.put("f3", ["3"])
    assert cache.get("f1") == ["1"]

    # Insert f4, should evict f2 (since f1 was recently accessed)
    cache.put("f4", ["4"])
    assert cache.get("f2") is None
    assert cache.get("f1") == ["1"]
    assert cache.get("f3") == ["3"]
    assert cache.get("f4") == ["4"]


def test_file_change_accumulator_and_redaction(tmp_path):
    emitted = []

    def fake_emit(ev: RawEvent):
        emitted.append(ev)

    resolver = CollectorContainerResolver(allowlisted_roots=[str(tmp_path)])
    lru = FileLRUCache(capacity=50)
    accumulator = FileChangeAccumulator(
        emit=fake_emit,
        resolver=resolver,
        lru=lru,
        denylist=[".git", "node_modules", ".env", "*.pem"],
        debounce_seconds=0.1,
    )

    # 1. Normal file create and edit
    app_file = tmp_path / "app.py"
    app_file.write_text("print('hello')\n")
    accumulator.record_change(app_file, "create")

    # Coalesced modify
    app_file.write_text("print('hello')\nprint('world')\n")
    accumulator.record_change(app_file, "modify")

    # 2. Denylisted file (.env)
    env_file = tmp_path / ".env"
    env_file.write_text("SECRET=12345\n")
    accumulator.record_change(env_file, "create")

    # 3. Denylisted folder file (node_modules/pkg/index.js)
    nm_file = tmp_path / "node_modules" / "pkg" / "index.js"
    nm_file.parent.mkdir(parents=True, exist_ok=True)
    nm_file.write_text("// js\n")
    accumulator.record_change(nm_file, "create")

    # Force flush
    time.sleep(0.15)
    accumulator.flush_expired(force=True)

    # Check emitted events
    # Expected: 1 project_open, 1 file_change for app.py
    kinds = [e.payload["event_kind"] for e in emitted]
    assert "project_open" in kinds
    assert "file_change" in kinds

    file_events = [e for e in emitted if e.payload["event_kind"] == "file_change"]
    assert len(file_events) == 1

    ev = file_events[0]
    payload = ev.payload
    assert payload["subject"] == "app.py"
    assert payload["metrics"]["edit_count"] == 2.0
    assert payload["metrics"]["lines_added"] == 2.0
    assert payload["metrics"]["lines_removed"] == 0.0

    # Ensure NO content field exists in payload
    assert "content" not in payload
    assert "lines" not in payload
    assert "text" not in payload
    assert "raw" not in payload

    # Ensure .env or node_modules never emitted
    for e in emitted:
        assert ".env" not in (e.payload.get("subject") or "")
        assert "node_modules" not in (e.payload.get("subject") or "")
