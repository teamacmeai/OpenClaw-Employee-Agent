# Progress

Alembic Head: 0003_windows
Locked Contracts: eval_request v1.0, eval_response v1.0, day_facts v1.0

## Current phase
PH-07: Collector core, delivery and replay (Completed, pending user verification)

## PH-07 Summary
- **Status:** Completed
- **What was built:** The workstation collector client (`collector/` package) with TOML/env config, thread-based `Source` protocol, SQLite atomic spool storage with size-cap oldest-first eviction, batcher & uploader delivering to `POST /v1/ingest` with retries/exponential backoff/jitter, employee consent gate (`accept`, `pause`, `resume`), CLI commands (`consent`, `pause`, `resume`, `status`, `preview`, `flush`, `doctor`, `run`), `ReplaySource` mapping eval log files to `RawEvent` streams, and a test suite covering spool eviction, retry idempotency, backoff maths, consent gate, and replay fidelity.
- **Key files:**
  - `collector/pyproject.toml`, `collector/requirements.txt`: Packaging & approved dependencies
  - `collector/oc_collector/config.py`: Collector settings loaded from `collector.toml` / env
  - `collector/oc_collector/models.py`: `RawEvent`, `IngestBatch`, and `build_raw_event` helper
  - `collector/oc_collector/sources/base.py`: `Source` protocol and `EmitFn` callback
  - `collector/oc_collector/sources/replay.py`: `ReplaySource` replaying eval text logs
  - `collector/oc_collector/spool.py`: SQLite event & batch spool with atomic ops and size cap
  - `collector/oc_collector/uploader.py`: Batch builder and `POST /v1/ingest` client with backoff
  - `collector/oc_collector/consent.py`: Notice version verification and pause/resume gate
  - `collector/oc_collector/cli.py`, `__main__.py`: CLI tool for running, doctor, preview, flush
  - `collector/tests/`: Tests for models, spool, consent, uploader, replay, and CLI
- **Interfaces / Routes / Tables:** CLI `oc_collector` (or `python -m oc_collector`), SQLite tables `events` & `batches`
- **New environment variables:** `COLLECTOR_BACKEND_URL`, `COLLECTOR_DEVICE_TOKEN`, `COLLECTOR_BATCH_INTERVAL_SECONDS`, `COLLECTOR_SPOOL_DB_PATH`, `COLLECTOR_SPOOL_SIZE_CAP`
- **Verification commands:** `pip install -r requirements.txt` (from `collector/`), `pytest` (from `collector/`), `python -m oc_collector status`
- **Assumptions and open questions:** Default spool cap set to 50,000 events; notice version defaults to 1.0; logging prints counts and identifiers only, never payloads or authorization headers.
- **Notes for next phase:** Ready for PH-08 (Collector sources: files and git).

## PH-06 Summary
- **Status:** Completed
- **What was built:** Migration `0003_windows` (`activity_windows` table and `late` column on `activity_events`), `WindowRepository` with pg advisory locks and window upserts, `WindowBuilder` (15m alignment, dedup, capping at 200 items, commit/command preservation), `ProcessorWorker` with CLI runner (`--once` / `--loop`), `compute_day_facts` service computing ground-truth facts from all daily events, contract `contracts/day_facts.schema.json` v1.0, Pydantic model `DayFacts`, fixtures `fixtures/day_facts_samples.json`, `eval/log_to_events.py` converter, and comprehensive test suite including 100-seed generator truth test.
- **Key files:**
  - `backend/migrations/versions/0003_windows.py`: Alembic migration for `activity_windows` & `late` flag
  - `backend/app/schemas/day_facts.py`: Pydantic models for DayFacts, ProjectFacts, and BrowserEntry
  - `contracts/day_facts.schema.json`: JSON Schema v1.0 for DayFacts
  - `backend/app/repositories/window_repo.py`: Window persistence and advisory locking repository
  - `backend/app/services/window_builder.py`: Window boundary alignment and item aggregation
  - `backend/app/services/day_facts.py`: In-memory & DB day facts calculation service
  - `backend/app/workers/processor.py`: Finalization worker with advisory lock & CLI
  - `eval/log_to_events.py`: Log-to-RawEvent converter for synthetic days
  - `backend/tests/test_windows.py`, `test_day_facts_fixtures.py`, `test_processor_and_day_facts.py`: Test suite
- **Interfaces / Routes / Tables:** Tables `activity_windows`, updated `activity_events`; CLI `python -m app.workers.processor --once|--loop`
- **New environment variables:** None
- **Verification commands:** `alembic upgrade head` (from `backend/`), `pytest tests/test_day_facts_fixtures.py tests/test_windows.py tests/test_processor_and_day_facts.py` (from `backend/`)
- **Assumptions and open questions:** Processor worker defaults to 15m windows and 900s grace period; late events arriving after window finalisation are marked late and excluded from finalised windows.
- **Notes for next phase:** Ready for PH-07 (Collector core, delivery and replay).

## PH-05 Summary
- **Status:** Completed
- **What was built:** Migration `0002_ingest`, `IngestRepository`, `IngestService`, `POST /v1/ingest` endpoint, simulator script, and tests.

## PH-04 Summary
- **Status:** Completed
- **What was built:** Canonical event schemas, `SourceAdapter` protocol, `AdapterRegistry`, `GenericAdapter`, example adapters, `ContainerResolver`, redaction utilities, and fixture batches.

## PH-03 Summary
- **Status:** Completed
- **What was built:** Device token authentication, rate limiting, admin CLI, and whoami endpoint.

## PH-02 Summary
- **Status:** Completed
- **What was built:** Alembic setup (`0001_identity`), psycopg `dict_row` repositories, and repository test suite.

## PH-01 Summary
- **Status:** Completed
- **What was built:** App skeleton, request-ID logging, error format, `/health`, `/health/db`, test harness.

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

## Next
- PH-07: Collector core, delivery and replay

## Decisions
- (record decisions D1-D6 here)
- 1: Python + Ollama replaces OpenClaw (team lead approved). See IMPLEMENTATION_PLAN.md and docs/DECISIONS.md.
