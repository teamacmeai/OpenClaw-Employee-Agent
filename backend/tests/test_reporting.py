from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from psycopg import Connection

from app.adapters import get_default_registry
from app.clients.ollama import FakeLLMClient, LLMClient
from app.config import Settings
from app.reporting.renderer import render_report
from app.repositories.employee_repo import EmployeeRepository
from app.repositories.ingest_repo import IngestRepository
from app.repositories.report_repo import DailyReportRepository
from app.repositories.workstation_repo import WorkstationRepository
from app.schemas.day_facts import DayFacts
from app.schemas.events import CanonicalEvent, RawEvent
from app.services.day_facts import compute_day_facts
from app.services.report_service import ReportService
from app.workers.scheduler import WorkerScheduler

try:
    from eod_facts import parse_log, render_report as eval_render_report, validate_report
    from eod_synth import generate_log
    from log_to_events import log_to_raw_events
except ModuleNotFoundError:
    import sys
    eval_dir = Path(__file__).resolve().parent.parent.parent / "eval"
    if str(eval_dir) not in sys.path:
        sys.path.insert(0, str(eval_dir))
    from eod_facts import parse_log, render_report as eval_render_report, validate_report
    from eod_synth import generate_log
    from log_to_events import log_to_raw_events


def facts_to_day_facts(f) -> DayFacts:
    """Helper to convert eval/eod_facts.Facts into DayFacts model."""
    from app.schemas.day_facts import (
        BrowserEntryModel,
        CommitModel,
        FileStatModel,
        IdleBlockModel,
        ProjectFactsModel,
    )

    proj_models = {}
    for p_name, p in f.projects.items():
        files_dict = {
            fp: FileStatModel(added=s.added, removed=s.removed, edits=s.edits)
            for fp, s in p.files.items()
        }
        commits_list = [
            CommitModel(hash=c.hash, branch=c.branch, message=c.message)
            for c in p.commits
        ]
        proj_models[p_name] = ProjectFactsModel(
            name=p.name,
            files=files_dict,
            commits=commits_list,
            failures_fixed=p.failures_fixed,
            failures_open=p.failures_open,
            fixed_cmds=p.fixed_cmds,
            open_cmds=p.open_cmds,
            added=p.added,
            removed=p.removed,
            net=p.net,
        )

    chrome_models = [
        BrowserEntryModel(
            time=c.time,
            domain=c.domain,
            title=c.title,
            tabs=c.tabs,
            duration=c.duration,
        )
        for c in f.chrome
    ] if f.chrome else None

    idle_models = [
        IdleBlockModel(reason=b.reason, duration=b.duration)
        for b in f.idle_blocks
    ]

    pk = f.peak
    lg = max(f.chrome, key=lambda c: c.duration) if f.chrome else None

    return DayFacts(
        schema_version="1.0",
        employee=f.employee,
        date=f.date,
        active_sec=f.active_sec,
        idle_sec=f.idle_sec,
        projects=proj_models,
        chrome=chrome_models,
        idle_blocks=idle_models,
        total_commits=f.total_commits,
        total_fixed=f.total_fixed,
        total_open=f.total_open,
        peak_tabs=pk.tabs if pk else None,
        peak_domain=pk.domain if pk else None,
        longest_session_domain=lg.domain if lg else None,
        longest_session_title=lg.title if lg else None,
        longest_session_duration=lg.duration if lg else None,
    )


# --------------------------------------------------------------------------
# 1. Renderer output test against eval/eod_facts.render_report (100 seeds)
# --------------------------------------------------------------------------
@pytest.mark.parametrize("seed", range(100))
def test_renderer_output_equals_eval_render_report(seed: int) -> None:
    log, _ = generate_log(seed)
    f = parse_log(log)
    day_facts = facts_to_day_facts(f)

    app_report = render_report(day_facts)
    eval_report = eval_render_report(f)

    assert app_report == eval_report
    assert validate_report(app_report, f) == []


# --------------------------------------------------------------------------
# 2. Database & End-to-End Test: ingest, generate with FakeLLMClient, validate
# --------------------------------------------------------------------------
@pytest.mark.db
@pytest.mark.parametrize("seed", range(5))
def test_end_to_end_report_generation_and_validation(db_conn: Connection, seed: int) -> None:
    emp_repo = EmployeeRepository(db_conn)
    ws_repo = WorkstationRepository(db_conn)
    ingest_repo = IngestRepository(db_conn)
    report_repo = DailyReportRepository(db_conn)

    log, truth = generate_log(seed)
    raw_dicts = log_to_raw_events(log)

    emp_id = uuid4()
    ws_id = uuid4()
    emp_repo.create(
        id=emp_id,
        external_ref=f"emp-report-{seed}-{uuid4().hex[:6]}",
        display_name=truth["employee"],
        role_id="developer",
    )
    ws_repo.create(id=ws_id, employee_id=emp_id, name="DEV-WORKSTATION")

    # Ingest canonical events
    registry = get_default_registry()
    canonical_events = []
    for r in raw_dicts:
        raw_obj = RawEvent.model_validate(r)
        adapter = registry.get(raw_obj.source_type)
        for ce in adapter.normalize(raw_obj):
            if ce.attributes.get("project") and not ce.container:
                ce.container = ce.attributes["project"]
            canonical_events.append(ce)

    batch_size = 500
    for i in range(0, len(canonical_events), batch_size):
        chunk = canonical_events[i : i + batch_size]
        ingest_repo.insert_batch_with_events(
            batch_record_id=uuid4(),
            workstation_id=ws_id,
            employee_id=emp_id,
            batch_id=f"batch-report-{seed}-{i}",
            events=chunk,
        )

    # Fake grounded narrative that will pass validate_narrative
    # e.g.: "Nadia Karim worked on 2026-11-26. Active time was 7h 7m and idle time was 1h 17m. Nadia made 3 commits."
    emp_name = truth["employee"]
    day_str = truth["date"]
    act_hm = f"{truth['active_sec'] // 3600}h {(truth['active_sec'] % 3600) // 60}m"
    fake_narrative = (
        f"{emp_name} was active for {act_hm} on {day_str}. "
        f"A total of {truth['active_sec']} active seconds were logged. "
        f"Work included {sum(len(p['commits']) for p in truth['projects'].values())} commits across all projects."
    )
    fake_client = FakeLLMClient(canned_responses=[fake_narrative])

    settings = Settings(narrative_enabled=True, container_label="project")
    service = ReportService(db_conn, client=fake_client, settings=settings)

    # Generate report
    result = service.generate(
        employee_id=emp_id,
        day=truth["date"],
        tz="UTC",
        force=False,
    )

    assert result.employee_id == emp_id
    assert result.day == date.fromisoformat(truth["date"])
    assert result.facts.employee == truth["employee"]
    assert result.facts.active_sec == truth["active_sec"]
    assert result.facts.idle_sec == truth["idle_sec"]

    # Validate stored report against ground-truth facts from the raw log
    f = parse_log(log)
    errs = validate_report(result.report_md, f)
    assert errs == []

    # Check persistence in daily_reports
    stored = report_repo.get_report(emp_id, date.fromisoformat(truth["date"]))
    assert stored is not None
    assert stored["id"] == result.report_id
    assert stored["report_md"] == result.report_md

    # Re-running without force returns existing and creates no duplicates
    result2 = service.generate(
        employee_id=emp_id,
        day=truth["date"],
        tz="UTC",
        force=False,
    )
    assert result2.report_id == result.report_id
    all_reports = report_repo.list_reports(employee_id=emp_id)
    assert len(all_reports) == 1


# --------------------------------------------------------------------------
# 3. LLM failure degrades to complete facts-only report
# --------------------------------------------------------------------------
@pytest.mark.db
def test_llm_failure_degrades_to_facts_only(db_conn: Connection, monkeypatch) -> None:
    from app.config import get_settings
    monkeypatch.setenv("NARRATIVE_ENABLED", "true")
    get_settings.cache_clear()
    class FailingLLMClient(LLMClient):
        def generate(self, prompt: str, system: Optional[str] = None):
            raise RuntimeError("Ollama connection refused")

    emp_repo = EmployeeRepository(db_conn)
    ws_repo = WorkstationRepository(db_conn)
    ingest_repo = IngestRepository(db_conn)

    log, truth = generate_log(42)
    raw_dicts = log_to_raw_events(log)

    emp_id = uuid4()
    ws_id = uuid4()
    emp_repo.create(
        id=emp_id,
        external_ref=f"emp-fail-{uuid4().hex[:6]}",
        display_name=truth["employee"],
        role_id="developer",
    )
    ws_repo.create(id=ws_id, employee_id=emp_id, name="DEV-FAIL")

    registry = get_default_registry()
    canonical_events = []
    for r in raw_dicts:
        raw_obj = RawEvent.model_validate(r)
        adapter = registry.get(raw_obj.source_type)
        for ce in adapter.normalize(raw_obj):
            if ce.attributes.get("project") and not ce.container:
                ce.container = ce.attributes["project"]
            canonical_events.append(ce)

    ingest_repo.insert_batch_with_events(
        batch_record_id=uuid4(),
        workstation_id=ws_id,
        employee_id=emp_id,
        batch_id="batch-fail-test",
        events=canonical_events,
    )

    from app.repositories.consent_repo import ConsentRepository
    ConsentRepository(db_conn).grant(emp_id, "activity_capture", "1.0")

    settings = Settings(narrative_enabled=True)
    service = ReportService(db_conn, client=FailingLLMClient(), settings=settings)

    # Generate report with failing client
    res = service.generate(
        employee_id=emp_id,
        day=truth["date"],
        tz="UTC",
        force=True,
    )

    # Narrative status should be failed, but report_md is complete and valid
    assert res.narrative_status == "failed"
    assert res.narrative is None
    assert "## Highlights" not in res.report_md
    assert "## Projects & Code Changes" in res.report_md
    assert "## Activity Summary" in res.report_md
    assert "## Issues Resolved & Status" in res.report_md

    f = parse_log(log)
    assert validate_report(res.report_md, f) == []


# --------------------------------------------------------------------------
# 4. WorkerScheduler tests (heartbeat, EOD, late regeneration)
# --------------------------------------------------------------------------
@pytest.mark.db
def test_worker_scheduler_actions(db_conn: Connection) -> None:
    emp_repo = EmployeeRepository(db_conn)
    ws_repo = WorkstationRepository(db_conn)
    ingest_repo = IngestRepository(db_conn)
    report_repo = DailyReportRepository(db_conn)

    log, truth = generate_log(15)
    raw_dicts = log_to_raw_events(log)

    emp_id = uuid4()
    ws_id = uuid4()
    emp_repo.create(
        id=emp_id,
        external_ref=f"emp-sched-{uuid4().hex[:6]}",
        display_name=truth["employee"],
        role_id="developer",
    )
    ws_repo.create(id=ws_id, employee_id=emp_id, name="DEV-SCHED")

    registry = get_default_registry()
    canonical_events = []
    for r in raw_dicts:
        raw_obj = RawEvent.model_validate(r)
        adapter = registry.get(raw_obj.source_type)
        for ce in adapter.normalize(raw_obj):
            if ce.attributes.get("project") and not ce.container:
                ce.container = ce.attributes["project"]
            canonical_events.append(ce)

    ingest_repo.insert_batch_with_events(
        batch_record_id=uuid4(),
        workstation_id=ws_id,
        employee_id=emp_id,
        batch_id="batch-sched-test",
        events=canonical_events,
    )

    fake_client = FakeLLMClient(canned_responses=["Short narrative test."])
    settings = Settings(narrative_enabled=True, eod_timezone="UTC")
    scheduler = WorkerScheduler(settings=settings, client=fake_client)

    target_date = date.fromisoformat(truth["date"])

    # Test heartbeat (facts-only)
    count = scheduler.run_heartbeat(target_day=target_date, target_employee=emp_id)
    assert count == 1
    rep = report_repo.get_report(emp_id, target_date)
    assert rep is not None
    assert rep["narrative_status"] == "disabled"
    assert rep["narrative"] is None

    # Test EOD (with narrative)
    count = scheduler.run_eod(target_day=target_date, target_employee=emp_id)
    assert count == 1
    rep_eod = report_repo.get_report(emp_id, target_date)
    assert rep_eod is not None

    # Test late regeneration
    count = scheduler.run_late_regeneration(target_day=target_date, target_employee=emp_id)
    assert count == 1
