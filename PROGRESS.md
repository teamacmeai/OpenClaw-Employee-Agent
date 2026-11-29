# Progress

Alembic Head: 0003_windows
Locked Contracts: eval_request v1.0, eval_response v1.0, day_facts v1.0

## Current phase
PH-06: Processing windows and day facts (Completed, pending user verification)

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
