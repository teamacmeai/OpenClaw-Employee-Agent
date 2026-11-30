# Progress

Alembic Head: 0003_windows
Locked Contracts: eval_request v1.0, eval_response v1.0, day_facts v1.0

## Current phase
PH-09: Collector sources: session, idle, apps, terminal (Windows first) (Completed, pending user verification)

## PH-09 Summary
- **Status:** Completed
- **What was built:** OS platform abstraction with Windows `ctypes` implementation (`WindowsForegroundProbe`, `WindowsIdleProbe`) and Linux/macOS stubs; session source with 60s checkpoints and crash/shutdown recovery; idle source tracking `no_keyboard_mouse_input` and `screen_locked` blocks >= threshold (default 300s); app-focus source sampling foreground app, categorizing with context tags (IDE, CLI, browser, comms, design, other), and dropping `ignored_apps` without ever reading or sending window titles; `working_hours` policy enforcement; terminal source tailing shell hook JSON-lines spool with command normalization (up to 3 tokens) and allowlist (`npm`, `pnpm`, `yarn`, `pytest`, `go`, `cargo`, `make`, `dotnet`, `mvn`, `gradle`); PowerShell and bash shell hook scripts with `hook-snippet` CLI command.
- **Key files:**
  - `collector/requirements.txt`: Added approved dependency `psutil==7.0.0`
  - `collector/oc_collector/config.py`: Added `ignored_apps`, `working_hours`, `terminal_hook_spool_path`, `idle_threshold_seconds`
  - `collector/oc_collector/policy.py`: Working hours validation logic
  - `collector/oc_collector/platform/base.py`, `windows.py`, `linux.py`, `darwin.py`, `__init__.py`: OS probe abstraction and implementations
  - `collector/oc_collector/spool.py`: Added SQLite `session_checkpoints` table with upsert, query, and close helpers
  - `collector/oc_collector/sources/session.py`: Session lifecycle tracking with 60s checkpoints and crash recovery
  - `collector/oc_collector/sources/idle.py`: Idle blocks and screen lock tracking
  - `collector/oc_collector/sources/app_focus.py`: Foreground app focus sampling, context categorization, and aggregation
  - `collector/oc_collector/sources/terminal.py`: Shell spool tailer, command allowlist and normalization
  - `collector/oc_collector/hooks/powershell_hook.ps1`, `bash_hook.sh`: Shell hooks
  - `collector/oc_collector/cli.py`: Added `hook-snippet` command and wired sources into `run`
  - `collector/tests/test_sources_os.py`: Unit tests for probes, working hours, sessions, idle, apps, and terminal tailer
- **Interfaces / Routes / Tables:** Spool table `session_checkpoints`; CLI commands `oc_collector hook-snippet --shell powershell|bash`, `oc_collector run --source session|idle|app_focus|terminal|all`
- **New environment variables:** None (`COLLECTOR_WORKING_HOURS`, `COLLECTOR_IGNORED_APPS` supported via standard `COLLECTOR_` prefix)
- **Verification commands:**
  - `pip install -r collector/requirements.txt`
  - `pytest collector/tests`
- **Assumptions and open questions:** Default working hours allow 24/7 if unspecified; idle threshold default is 300 s; terminal hooks spool to `~/.openclaw/terminal_spool.jsonl` unless overridden by `OPENCLAW_TERMINAL_SPOOL`.
- **Notes for next phase:** Ready for PH-10 (Ollama client, narrative guard and eval harness).

## PH-08 Summary
- **Status:** Completed
- **What was built:** File-watcher source (`FileWatcherSource`) using watchdog observer with 2s debounce and coalescing into `file_change` events; in-memory LRU cache (capped at 200 files, text files <= 1 MB) computing local line deltas (contents never stored or transmitted); denylist and secret scrubbing rules shared with backend (`fixtures/redaction_cases.json`); container resolution hierarchy (config rules -> git repo name -> first folder under root -> parent name) emitting initial `project_open` event; git commit source (`GitCommitSource`) polling every 30s via `subprocess` for new commits since last hash, truncating messages to 100 chars, scrubbing secrets, and persisting repository state in SQLite spool table `repo_state`.
- **Key files:**
  - `collector/requirements.txt`: Added approved dependency `watchdog==6.0.0`
  - `fixtures/redaction_cases.json`: Shared test cases for sensitive subjects, allowed subjects, denylists, and secret patterns
  - `backend/tests/test_adapters.py`: Updated to assert against shared `fixtures/redaction_cases.json`
  - `collector/oc_collector/redaction.py`: Collector denylist checking, sensitive subject detection, and secret scrubbing
  - `collector/oc_collector/containers.py`: Collector container resolution, relative path calculation, and active container tracking
  - `collector/oc_collector/spool.py`: Added `repo_state` table and `get_repo_last_hash` / `set_repo_last_hash`
  - `collector/oc_collector/sources/files.py`: File watcher source with in-memory LRU and line deltas
  - `collector/oc_collector/sources/git.py`: Git commit poller source with secret scrubbing and spool hash persistence
  - `collector/oc_collector/sources/__init__.py`: Exported `FileWatcherSource` and `GitCommitSource`
  - `collector/oc_collector/cli.py`: Wired `--source files|git|all` into CLI runner
  - `collector/tests/test_sources_redaction.py`, `test_sources_files.py`, `test_sources_git.py`: Unit tests
- **Interfaces / Routes / Tables:** SQLite table `repo_state`; CLI `python -m oc_collector run --source files|git|all`
- **New environment variables:** None
- **Verification commands:**
  - `pip install -r collector/requirements.txt`
  - `pytest backend/tests/test_adapters.py`
  - `pytest collector/tests`
- **Assumptions and open questions:** Default LRU cap is 200 files; diffs computed only for files <= 1 MB; git poller seeds the current HEAD upon encountering an unmonitored repo to avoid flooding historical commits.
- **Notes for next phase:** Ready for PH-09 (Collector sources: session, idle, apps, terminal).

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

## Next
- PH-09: Collector sources: session, idle, apps, terminal (Windows first)

## Decisions
- (record decisions D1-D6 here)
- 1: Python + Ollama replaces OpenClaw (team lead approved). See IMPLEMENTATION_PLAN.md and docs/DECISIONS.md.
