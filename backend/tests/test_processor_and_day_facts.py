"""Database and truth tests for WindowRepository, ProcessorWorker, and compute_day_facts."""

import json
from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from psycopg import Connection

from app.adapters import get_default_registry
from app.repositories.employee_repo import EmployeeRepository
from app.repositories.ingest_repo import IngestRepository
from app.repositories.window_repo import WindowRepository
from app.repositories.workstation_repo import WorkstationRepository
from app.schemas.events import CanonicalEvent, RawEvent
from app.services.day_facts import compute_day_facts
from app.workers.processor import ProcessorWorker, employee_lock_key

try:
    from eod_synth import generate_log
    from log_to_events import log_to_raw_events
except ModuleNotFoundError:
    import sys
    from pathlib import Path
    eval_dir = Path(__file__).resolve().parent.parent.parent / "eval"
    if str(eval_dir) not in sys.path:
        sys.path.insert(0, str(eval_dir))
    from eod_synth import generate_log
    from log_to_events import log_to_raw_events


@pytest.mark.db
def test_advisory_lock_and_idempotent_processor(db_conn: Connection) -> None:
    emp_repo = EmployeeRepository(db_conn)
    ws_repo = WorkstationRepository(db_conn)
    ingest_repo = IngestRepository(db_conn)
    window_repo = WindowRepository(db_conn)

    emp_id = uuid4()
    ws_id = uuid4()
    emp_repo.create(id=emp_id, external_ref="emp-001", display_name="Test User", role_id="dev")
    ws_repo.create(id=ws_id, employee_id=emp_id, name="DEV-01")

    # Lock test
    lock_key = employee_lock_key(emp_id)
    assert window_repo.try_advisory_lock(lock_key) is True
    # Can release
    assert window_repo.release_advisory_lock(lock_key) is True

    # Ingest some events
    t0 = datetime(2026, 11, 29, 8, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 11, 29, 8, 5, 0, tzinfo=timezone.utc)

    events = [
        CanonicalEvent(
            event_id=uuid4(),
            source_type="file_activity",
            source_name="editor",
            event_kind="file_change",
            occurred_at=t0,
            duration_seconds=10.0,
            subject="test.py",
            container="proj",
            metrics={"lines_added": 5.0},
            attributes={},
        ),
        CanonicalEvent(
            event_id=uuid4(),
            source_type="generic",
            source_name="git",
            event_kind="commit",
            occurred_at=t1,
            duration_seconds=0.0,
            subject="h1",
            container="proj",
            metrics={},
            attributes={"hash": "h1", "branch": "main", "message": "msg"},
        ),
    ]

    ingest_repo.insert_batch_with_events(
        batch_record_id=uuid4(),
        workstation_id=ws_id,
        employee_id=emp_id,
        batch_id="b-01",
        events=events,
    )

    worker = ProcessorWorker(window_minutes=15, grace_seconds=300)
    now = datetime(2026, 11, 29, 8, 20, 0, tzinfo=timezone.utc)

    # First pass
    count1 = worker.process_employee(emp_id, window_repo, now=now)
    assert count1 == 1

    windows1 = window_repo.list_windows(emp_id)
    assert len(windows1) == 1
    w1 = windows1[0]
    assert w1["status"] == "finalised"  # window_end is 08:15 <= 08:20 - 300s (08:15)

    # Idempotent re-run gives identical windows
    count2 = worker.process_employee(emp_id, window_repo, now=now)
    windows2 = window_repo.list_windows(emp_id)
    assert len(windows2) == 1
    assert windows2[0]["id"] == w1["id"]
    assert windows2[0]["items"] == w1["items"]


@pytest.mark.db
def test_late_event_flagging(db_conn: Connection) -> None:
    emp_repo = EmployeeRepository(db_conn)
    ws_repo = WorkstationRepository(db_conn)
    ingest_repo = IngestRepository(db_conn)
    window_repo = WindowRepository(db_conn)

    emp_id = uuid4()
    ws_id = uuid4()
    emp_repo.create(id=emp_id, external_ref="emp-002", display_name="Test User 2", role_id="dev")
    ws_repo.create(id=ws_id, employee_id=emp_id, name="DEV-02")

    # Ingest event and finalise window
    t0 = datetime(2026, 11, 29, 8, 5, 0, tzinfo=timezone.utc)
    ev0 = CanonicalEvent(
        event_id=uuid4(),
        source_type="file_activity",
        source_name="editor",
        event_kind="file_change",
        occurred_at=t0,
        subject="a.py",
        container="proj",
    )
    ingest_repo.insert_batch_with_events(
        batch_record_id=uuid4(),
        workstation_id=ws_id,
        employee_id=emp_id,
        batch_id="b-init",
        events=[ev0],
    )

    worker = ProcessorWorker(window_minutes=15, grace_seconds=0)
    worker.process_employee(emp_id, window_repo, now=datetime(2026, 11, 29, 8, 20, 0, tzinfo=timezone.utc))

    # Now ingest a late event occurring at 08:02 (before finalised window_end 08:15)
    late_event_id = uuid4()
    ev_late = CanonicalEvent(
        event_id=late_event_id,
        source_type="file_activity",
        source_name="editor",
        event_kind="file_change",
        occurred_at=datetime(2026, 11, 29, 8, 2, 0, tzinfo=timezone.utc),
        subject="late.py",
        container="proj",
    )
    ingest_repo.insert_batch_with_events(
        batch_record_id=uuid4(),
        workstation_id=ws_id,
        employee_id=emp_id,
        batch_id="b-late",
        events=[ev_late],
    )

    # Re-run processor
    worker.process_employee(emp_id, window_repo, now=datetime(2026, 11, 29, 8, 25, 0, tzinfo=timezone.utc))

    # Check that late event was marked late = TRUE
    with db_conn.cursor() as cur:
        cur.execute("SELECT late FROM activity_events WHERE id = %s;", (late_event_id,))
        row = cur.fetchone()
        assert row[0] is True


@pytest.mark.db
@pytest.mark.parametrize("seed", range(100))
def test_day_facts_truth_against_generator(db_conn: Connection, seed: int) -> None:
    """Truth test against synthetic log generator for 100 seeds.

    Tests that ingesting a synthetic day and calling compute_day_facts matches generator truth.
    """
    emp_repo = EmployeeRepository(db_conn)
    ws_repo = WorkstationRepository(db_conn)
    ingest_repo = IngestRepository(db_conn)

    log, truth = generate_log(seed)
    raw_dicts = log_to_raw_events(log)

    emp_id = uuid4()
    ws_id = uuid4()
    emp_repo.create(
        id=emp_id,
        external_ref=f"emp-truth-{seed}",
        display_name=truth["employee"],
        role_id="developer",
    )
    ws_repo.create(id=ws_id, employee_id=emp_id, name="DEV-WORKSTATION")

    # Ingest events via AdapterRegistry
    registry = get_default_registry()
    canonical_events = []
    for r in raw_dicts:
        raw_obj = RawEvent.model_validate(r)
        adapter = registry.get(raw_obj.source_type)
        for ce in adapter.normalize(raw_obj):
            if ce.attributes.get("project") and not ce.container:
                ce.container = ce.attributes["project"]
            canonical_events.append(ce)

    # Insert events in batches of 500
    batch_size = 500
    for i in range(0, len(canonical_events), batch_size):
        chunk = canonical_events[i : i + batch_size]
        ingest_repo.insert_batch_with_events(
            batch_record_id=uuid4(),
            workstation_id=ws_id,
            employee_id=emp_id,
            batch_id=f"batch-truth-{seed}-{i}",
            events=chunk,
        )

    # Compute day facts from DB
    day_facts = compute_day_facts(
        employee_id=emp_id,
        day=truth["date"],
        tz="UTC",
        conn=db_conn,
    )

    # Assert truth invariants
    assert day_facts.employee == truth["employee"]
    assert day_facts.date == truth["date"]
    assert day_facts.active_sec == truth["active_sec"]
    assert day_facts.idle_sec == truth["idle_sec"]
    assert [(b.reason, b.duration) for b in day_facts.idle_blocks] == truth["idle_blocks"]
    assert len(day_facts.projects) == len(truth["projects"])

    for p_name, pt in truth["projects"].items():
        assert p_name in day_facts.projects
        p = day_facts.projects[p_name]
        assert p.added == pt["added"]
        assert p.removed == pt["removed"]
        assert p.net == pt["net"]
        assert len(p.commits) == len(pt["commits"])
        assert [c.hash for c in p.commits] == pt["commits"]
        assert p.failures_fixed == pt["fixed"]
        assert p.failures_open == pt["open"]
        assert sorted(p.fixed_cmds) == sorted(pt["fixed_cmds"])
        assert sorted(p.open_cmds) == sorted(pt["open_cmds"])
