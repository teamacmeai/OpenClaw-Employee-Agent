# Progress

Alembic Head: 0005_reports
Locked Contracts: eval_request v1.0, eval_response v1.0, day_facts v1.0

## Current phase
PH-11: Daily reports and scheduler (Completed, pending user verification)

## PH-11 Summary
- **Status:** Completed
- **What was built:** Migration `0005_reports` adding `daily_reports` table with unique constraint on `(employee_id, day)`, status checks, and indexes; `DailyReportRepository` with idempotent upsert, retrieval, listing, and daily LLM run counting; deterministic Markdown renderer in `app/reporting/renderer.py` matching eval ground-truth formatting and omitting missing data; `ReportService` computing `DayFacts`, checking capture consent, generating grounded narratives under Ollama/concurrency constraints, rendering Markdown, and upserting reports; `WorkerScheduler` and CLI runner (`python -m app.workers.run` / `python -m app.workers`) with 60s window processing, 2h facts-only heartbeat reports, 18:00 EOD narrative reports, and 09:00 late yesterday report regenerations; test suite verifying 100 seeds renderer truth and end-to-end ingest-generate-validate pipeline.
- **Key files:**
  - `backend/migrations/versions/0005_reports.py`: Alembic migration for `daily_reports` table
  - `backend/app/repositories/report_repo.py`, `__init__.py`: Repository for `daily_reports`
  - `backend/app/reporting/renderer.py`, `__init__.py`: Deterministic report renderer
  - `backend/app/services/report_service.py`, `__init__.py`: Report generation service
  - `backend/app/workers/scheduler.py`: Worker scheduler for periodic tasks
  - `backend/app/workers/run.py`, `__main__.py`: Worker CLI runner and daemon loop
  - `backend/app/config.py`: Added reporting and scheduler configuration settings
  - `backend/tests/test_reporting.py`: 100-seed truth and end-to-end integration tests
- **Interfaces / Routes / Tables:** Table `daily_reports`; CLI `python -m app.workers.run [--once heartbeat|eod|late|windows] [--loop] [--day YYYY-MM-DD] [--employee UUID]`
- **New environment variables:** `CONTAINER_LABEL`, `HEARTBEAT_INTERVAL_HOURS`, `EOD_TIME`, `EOD_TIMEZONE`, `DAILY_LLM_CAP_PER_EMPLOYEE`
- **Verification commands:**
  - `alembic -c backend/alembic.ini upgrade head`
  - `pytest backend/tests/test_reporting.py`
  - `python -m backend.app.workers.run --once heartbeat` (or from `backend/`: `python -m app.workers.run --once heartbeat`)
  - `python -m backend.app.workers.run --once eod` (or from `backend/`: `python -m app.workers.run --once eod`)
- **Assumptions and open questions:** Consents table is introduced in PH-13; until then, active employee status functions as consent gate. EOD defaults to 18:00 Asia/Dhaka.
- **Notes for next phase:** Ready for PH-12 (Reporting API, RBAC and audit).

## PH-10 Summary
- **Status:** Completed
- **What was built:** Migration `0004_llm_runs` for `llm_runs` table; `LLMRunRepository`; `OllamaClient` with timeouts and bounded retries; concurrency advisory lock (`998877665`); `eval/narrative_guard.py` grounding validator; `NarrativeService`; evaluation harness `eval/eval_narrative.py`; `docs/DECISIONS.md` ADR-001.

## PH-09 Summary
- **Status:** Completed
- **What was built:** Windows ctypes probes, session source with 60s checkpoints, idle tracking (300s), app-focus source with context tags, working_hours policy, terminal source and shell hooks for PowerShell/bash.

## PH-08 Summary
- **Status:** Completed
- **What was built:** File-watcher source with 2s debounce, local line deltas (contents never stored), secret scrubbing, and git commit source.

## PH-07 Summary
- **Status:** Completed
- **What was built:** Collector package with SQLite spool, retry/backoff uploader, consent gate, CLI commands, and ReplaySource.

## PH-06 Summary
- **Status:** Completed
- **What was built:** Migration `0003_windows`, `WindowRepository`, `WindowBuilder`, `ProcessorWorker`, `compute_day_facts`, `day_facts.schema.json` v1.0.

## PH-05 Summary
- **Status:** Completed
- **What was built:** Migration `0002_ingest`, `IngestRepository`, `IngestService`, and `POST /v1/ingest`.

## PH-04 Summary
- **Status:** Completed
- **What was built:** Canonical events, source adapters, redaction, container resolution, and fixture batches.

## PH-03 Summary
- **Status:** Completed
- **What was built:** Device token auth, rate limiting, admin CLI, whoami endpoint.

## PH-02 Summary
- **Status:** Completed
- **What was built:** Migration `0001_identity`, psycopg repositories, and tests.

## PH-01 Summary
- **Status:** Completed
- **What was built:** App skeleton, request-ID logging, error format, `/health`, `/health/db`.

## Done
- Repo guardrails: .gitignore, .graphifyignore, AGENTS.md
- Backend tooling files: requirements.txt, pyproject.toml
- Backend skeleton: config, DB pool, /health endpoint and test
- Evaluation contract v1.0: contracts/, Pydantic models, fixtures/sample_payloads.json, contract tests
- PH-01: Package layout, core logging/middleware/errors, /health/db, and test harness
- PH-02: Alembic setup, 0001_identity migration, psycopg repositories, and tests
- PH-03: Device authentication, rate limiting, admin CLI, and whoami endpoint
- PH-04: Canonical events, source adapter protocol and registry, generic & example adapters, redaction, container resolution, and 3-source fixture batches
- PH-05: Ingest API, event storage, duplicate rejection, and simulator script
- PH-06: Processing windows, day facts service, day_facts v1.0 contract, log_to_events converter, and truth tests
- PH-07: Collector core, delivery and replay
- PH-08: Collector sources: files and git
- PH-09: Collector sources: session, idle, apps, terminal (Windows first)
- PH-10: Ollama client, narrative guard and eval harness
- PH-11: Daily reports and scheduler

## Next
- PH-12: Reporting API, RBAC and audit

## Decisions
- (record decisions D1-D6 here)
- 1: Python + Ollama replaces OpenClaw (team lead approved). See IMPLEMENTATION_PLAN.md and docs/DECISIONS.md.
