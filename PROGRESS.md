# Progress

Alembic Head: 0006_access
Locked Contracts: eval_request v1.0, eval_response v1.0, day_facts v1.0

## Current phase
PH-12: Reporting API, RBAC and audit (Completed, pending user verification)

## PH-12 Summary
- **Status:** Completed
- **What was built:** Migration `0006_access` adding `employees.access_role` (`employee|manager|admin`), `user_tokens` table with expiration/revocation, and `audit_log` table; repositories `UserTokenRepository` and `AuditLogRepository`, with updates to `EmployeeRepository` and `DailyReportRepository`; CLI command `issue-user-token` and `--access-role` flag for `register-employee`; FastAPI security dependencies `require_user` and `require_role(...)`; stable Pydantic OpenAPI schemas for reports and audit logs in `app/schemas/reporting_api.py`; routes `GET /v1/me/reports` (paginated own reports), `GET /v1/me/reports/{day}` (own full report), `GET /v1/team/summary` (manager/admin aggregated metrics only without file paths/commit messages), `GET /v1/team/employees/{id}/report` (manager/admin summary view without raw events/commits/files, audited on read), and `GET /v1/admin/audit` (admin audit log); test suite covering RBAC across all 3 roles, token expiration/revocation, audit logging, and guardrails against sensitive data leakage.
- **Key files:**
  - `backend/migrations/versions/0006_access.py`: Alembic migration for access roles, user tokens, audit log
  - `backend/app/repositories/user_token_repo.py`: User token data access
  - `backend/app/repositories/audit_repo.py`: Audit log data access
  - `backend/app/repositories/employee_repo.py`: Added access_role column & update method
  - `backend/app/repositories/report_repo.py`: Added count_reports for pagination
  - `backend/app/core/security.py`: User token generation (`ocu_*`)
  - `backend/app/services/auth_service.py`: UserAuthService and UserIdentity
  - `backend/app/api/deps.py`: `require_user` and `require_role(...)` dependencies
  - `backend/app/schemas/reporting_api.py`: Pydantic response models for reporting & audit
  - `backend/app/api/routes/reports.py`: Own reports, team summary, employee summary, and audit endpoints
  - `backend/app/cli.py`: Admin CLI `issue-user-token` and employee registration role option
  - `backend/tests/test_rbac_reporting.py`: RBAC, aggregation privacy guardrail, and audit verification tests
- **Interfaces / Routes / Tables:** Tables: `employees` (column `access_role`), `user_tokens`, `audit_log`; Routes: `GET /v1/me/reports`, `GET /v1/me/reports/{day}`, `GET /v1/team/summary`, `GET /v1/team/employees/{id}/report`, `GET /v1/admin/audit`; CLI: `python -m app.cli issue-user-token --employee-id <UUID> [--expires-at <ISO>]`
- **New environment variables:** None
- **Verification commands:**
  - `alembic -c backend/alembic.ini upgrade head`
  - `pytest backend/tests/test_rbac_reporting.py`
  - `python -m backend.app.cli --help` (or from `backend/`: `python -m app.cli --help`)
- **Assumptions and open questions:** Manager reading own summary view also writes audit row cleanly for consistency. Default access_role for new employees is 'employee'.
- **Notes for next phase:** Ready for PH-13 (Enrollment, org policy and device management).

## PH-11 Summary
- **Status:** Completed
- **What was built:** Migration `0005_reports` adding `daily_reports` table; `DailyReportRepository`; deterministic Markdown renderer; `ReportService`; `WorkerScheduler` and CLI runner with periodic tasks; test suite verifying truth and end-to-end pipeline.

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
