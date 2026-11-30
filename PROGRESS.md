# Progress

Alembic Head: 0004_llm_runs
Locked Contracts: eval_request v1.0, eval_response v1.0, day_facts v1.0

## Current phase
PH-10: Ollama client, narrative guard and eval harness (Completed, pending user verification)

## PH-10 Summary
- **Status:** Completed
- **What was built:** Alembic migration `0004_llm_runs` creating the `llm_runs` audit table with constraints and indices; `LLMRunRepository` for logging prompt metadata, token usage, latency, and errors; `app/clients/ollama.py` with `LLMClient` protocol, `OllamaClient` (httpx with non-streaming `/api/generate`, timeout, bounded retry, and timing parsers), and `FakeLLMClient`; concurrency lock in `app/clients/lock.py` combining in-process thread serialization with PostgreSQL advisory locks (`998877665`) enforcing one LLM call at a time; strict narrative grounding validator `eval/narrative_guard.py` (`validate_narrative`) enforcing <= 120 words, no headings or lists, and exact grounding of numbers, hashes, files, containers, and times against `DayFacts`; `NarrativeService` for prompt construction, lock acquisition, generation, validation, retry, and run logging; evaluation harness `eval/eval_narrative.py` (`run`, `report`, `revalidate`); `docs/DECISIONS.md` recording ADR-001 (Python + Ollama pipeline and benchmark results).
- **Key files:**
  - `backend/migrations/versions/0004_llm_runs.py`: Alembic migration for `llm_runs` table
  - `backend/app/config.py`: Added Ollama settings (`OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_NUM_CTX`, etc.)
  - `backend/app/clients/ollama.py`, `lock.py`, `__init__.py`: Ollama client, fake client, and locking utilities
  - `backend/app/repositories/llm_run_repo.py`, `__init__.py`: Repository for `llm_runs` table
  - `backend/app/services/narrative_service.py`, `__init__.py`: Grounded narrative generation service
  - `eval/narrative_guard.py`: Grounding validator and fact extraction
  - `eval/eval_narrative.py`: Narrative evaluation CLI harness
  - `docs/DECISIONS.md`: Architectural decision record ADR-001
  - `backend/tests/test_narrative.py`: Tests for Ollama client, lock serialization, and service
  - `eval/test_narrative_guard.py`: Mutation tests and no-false-positive tests for validator
- **Interfaces / Routes / Tables:** Table `llm_runs`; CLI `python eval/eval_narrative.py run|report|revalidate`
- **New environment variables:** `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_NUM_CTX`, `OLLAMA_NUM_THREAD`, `OLLAMA_TEMPERATURE`, `OLLAMA_NUM_PREDICT`, `OLLAMA_KEEP_ALIVE`, `OLLAMA_TIMEOUT_SECONDS`, `NARRATIVE_ENABLED`, `NARRATIVE_MAX_ATTEMPTS`
- **Verification commands:**
  - `alembic -c backend/alembic.ini upgrade head`
  - `pytest backend/tests/test_narrative.py`
  - `pytest eval/test_narrative_guard.py`
  - `python eval/eval_narrative.py report eval/results/` (or `python eval/eval_narrative.py run --model qwen2.5:1.5b`)
- **Assumptions and open questions:** Default model is `qwen2.5:1.5b`; Ollama base URL defaults to `http://localhost:11434`; narrative generation degrades gracefully to facts-only reports on validation failure or LLM errors.
- **Notes for next phase:** Ready for PH-11 (Daily reports and scheduler).

## PH-09 Summary
- **Status:** Completed
- **What was built:** OS platform abstraction with Windows `ctypes` implementation (`WindowsForegroundProbe`, `WindowsIdleProbe`) and Linux/macOS stubs; session source with 60s checkpoints and crash/shutdown recovery; idle source tracking `no_keyboard_mouse_input` and `screen_locked` blocks >= threshold (default 300s); app-focus source sampling foreground app, categorizing with context tags (IDE, CLI, browser, comms, design, other), and dropping `ignored_apps` without ever reading or sending window titles; `working_hours` policy enforcement; terminal source tailing shell hook JSON-lines spool with command normalization (up to 3 tokens) and allowlist (`npm`, `pnpm`, `yarn`, `pytest`, `go`, `cargo`, `make`, `dotnet`, `mvn`, `gradle`); PowerShell and bash shell hook scripts with `hook-snippet` CLI command.

## PH-08 Summary
- **Status:** Completed
- **What was built:** File-watcher source (`FileWatcherSource`) using watchdog observer with 2s debounce and coalescing into `file_change` events; in-memory LRU cache (capped at 200 files, text files <= 1 MB) computing local line deltas (contents never stored or transmitted); denylist and secret scrubbing rules shared with backend (`fixtures/redaction_cases.json`); container resolution hierarchy (config rules -> git repo name -> first folder under root -> parent name) emitting initial `project_open` event; git commit source (`GitCommitSource`) polling every 30s via `subprocess` for new commits since last hash, truncating messages to 100 chars, scrubbing secrets, and persisting repository state in SQLite spool table `repo_state`.

## PH-07 Summary
- **Status:** Completed
- **What was built:** The workstation collector client (`collector/` package) with TOML/env config, thread-based `Source` protocol, SQLite atomic spool storage with size-cap oldest-first eviction, batcher & uploader delivering to `POST /v1/ingest` with retries/exponential backoff/jitter, employee consent gate (`accept`, `pause`, `resume`), CLI commands (`consent`, `pause`, `resume`, `status`, `preview`, `flush`, `doctor`, `run`), `ReplaySource` mapping eval log files to `RawEvent` streams, and a test suite covering spool eviction, retry idempotency, backoff maths, consent gate, and replay fidelity.

## PH-06 Summary
- **Status:** Completed
- **What was built:** Migration `0003_windows`, `WindowRepository` with advisory locks, `WindowBuilder`, `ProcessorWorker`, `compute_day_facts` service, `contracts/day_facts.schema.json` v1.0, `DayFacts` model, and test suite with 100-seed truth tests.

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
- PH-07: Collector core, delivery and replay
- PH-08: Collector sources: files and git
- PH-09: Collector sources: session, idle, apps, terminal (Windows first)
- PH-10: Ollama client, narrative guard and eval harness

## Next
- PH-11: Daily reports and scheduler

## Decisions
- (record decisions D1-D6 here)
- 1: Python + Ollama replaces OpenClaw (team lead approved). See IMPLEMENTATION_PLAN.md and docs/DECISIONS.md.
