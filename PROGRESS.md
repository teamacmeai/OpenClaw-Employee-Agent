# Progress

Alembic Head: 0009_user_credentials
Locked Contracts: eval_request v1.0, eval_response v1.0, day_facts v1.0

## Current phase
CR-03 M1: Password login for admins and managers (backend complete; awaiting user verification)

## CR-03 Summary
- **Milestone reached:** M1 (backend)
- **What changed:** Added `0009_user_credentials` migration; `argon2-cffi` password hashing/policy (`app/core/passwords.py`); `UserCredentialsRepository` and `UserTokenRepository.revoke_all_for_employee`; `login_with_password` (5-attempt 15-min lockout, uniform `401 invalid_credentials`), `logout_token`, `change_password` (revokes other tokens, clears `must_change_password`), and admin-only audited staff management (`create`, `list`, `reset-password`, `disable`/`enable`, `role`); `OAuth2PasswordBearer` + `HTTPBearer` in `deps.py` with `403 password_change_required` gate; `cli.py` `create-admin` and `reset-password` (no code printing).
- **Key files:** `backend/requirements.txt`, `backend/migrations/versions/0009_user_credentials.py`, `backend/app/core/passwords.py`, `backend/app/repositories/{user_credentials_repo,user_token_repo}.py`, `backend/app/services/{auth_service,password_auth_service}.py`, `backend/app/api/{deps,router}.py`, `backend/app/api/routes/{password_auth,admin_staff}.py`, `backend/app/cli.py`, `backend/tests/test_password_auth.py`.
- **New settings:** None.
- **Verification commands:** `alembic -c backend/alembic.ini upgrade head`; `cd backend && pytest tests/test_password_auth.py tests/test_web_login.py`
- **Known gaps:** M2 (web portal) and M3 (scripts/docs) pending.

## PH-19 Summary
- **Status:** Implemented (tests not run per user instruction; awaiting user verification)
- **What was built:** Added PH-19 web portal API types/client methods and 8 role-gated pages (`MyReportsPage` with safe Markdown renderer, `MyAccountPage` for computers & consents, `EmployeesPage` for creating employees & one-time enrollment codes, `ComputersPage` with status & admin revoke, `OrgPolicyPage` with validation & confirmation, `TeamSummaryPage` with aggregate-only team & employee summaries, `IngestHealthPage`, and `AuditLogPage`); added `ServerClient.create_web_login_code` and the **Open web portal** button in `desktop/oc_desktop/ui/shell.py`; added Vitest and pytest unit tests.
- **Key files:**
  - `web/src/api/{types.ts,client.ts}`: Added report, account, employee, enrollment, computer, policy, team summary, ingest health, and audit log types/client calls.
  - `web/src/pages/{MyReportsPage,MyAccountPage,EmployeesPage,ComputersPage,OrgPolicyPage,TeamSummaryPage,IngestHealthPage,AuditLogPage}.tsx`: Implemented all PH-19 portal pages.
  - `web/src/{App.tsx,components/Layout.tsx}`: Wired role-gated routes and sidebar navigation.
  - `web/src/test/portal_pages.test.tsx`: Role-gating, one-time code display (no logging), and policy validation tests.
  - `desktop/oc_desktop/{api/server.py,ui/shell.py}` & `desktop/tests/test_ph19_open_portal.py`: Added `create_web_login_code`, **Open web portal** button, and fake-API test.
- **Interfaces / Routes / Tables:** Consumes existing `/v1/me/reports*`, `/v1/me/computers*`, `/v1/me/consents`, `/v1/me/web-login-code`, `/v1/team/*`, and `/v1/admin/*` routes. No backend, contract, or migration changes.
- **New environment variables:** None
- **Verification commands:** `cd web && npm run lint && npm run test && npm run build`; `cd desktop && pytest tests/test_ph19_open_portal.py`
- **Notes for next phase:** Ready for PH-20 (Docker server stack) after user verification.

## PH-18 Summary
- **Status:** Completed (`web/`: `npm run lint`, `npm run test` 5 passed, `npm run build` passed; backend `pytest tests/test_web_login.py` launched)
- **What was built:** Migration `0008_web_login` (`web_login_codes` table); `WebLoginRepository`, `web_login_service` (120s single-use hashed codes, IP lockout, also accepts `user_only` enrollment codes); routes `GET /v1/me`, `POST /v1/me/web-login-code`, `POST /v1/web/login`; SPA static serving from `WEB_DIST_DIR` with `/v1/*` JSON 404 and security headers (`CSP`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` on `index.html`); React + TypeScript + Vite portal in `web/` with API client (401 sign-out, `X-Request-ID`), `sessionStorage`/`localStorage` auth, login page (`?code=` + `history.replaceState`), role-gated router/sidebar, error boundary, 404/loading/empty states, and safe `renderSafeMarkdown` (no `innerHTML`).
- **Key files:**
  - `backend/migrations/versions/0008_web_login.py`, `backend/app/repositories/web_login_repo.py`
  - `backend/app/schemas/web_login.py`, `backend/app/services/web_login_service.py`, `backend/app/api/routes/web_login.py`
  - `backend/app/api/portal.py`, `backend/app/main.py`, `backend/app/config.py`, `backend/app/api/router.py`
  - `backend/tests/test_web_login.py`
  - `web/package.json`, `web/tsconfig.json`, `web/vite.config.ts`, `web/eslint.config.js`, `web/index.html`, `web/README.md`
  - `web/src/api/{types.ts,authStorage.ts,client.ts}`, `web/src/lib/markdown.ts`
  - `web/src/{App.tsx,main.tsx,index.css}`, `web/src/components/{ErrorBoundary.tsx,Layout.tsx,States.tsx}`, `web/src/pages/{LoginPage.tsx,NotFoundPage.tsx,PlaceholderPage.tsx}`
  - `web/src/test/{setup.ts,portal.test.tsx}`
- **Interfaces / Routes / Tables:** Table `web_login_codes`; Routes `GET /v1/me`, `POST /v1/me/web-login-code`, `POST /v1/web/login`, SPA catch-all `GET /{full_path:path}` when `WEB_DIST_DIR` is set.
- **New environment variables:** `WEB_DIST_DIR` (optional path to built `web/dist` directory)
- **Verification commands:** `alembic -c backend/alembic.ini upgrade head`, `cd backend && pytest tests/test_web_login.py`, `cd web && npm install && npm run lint && npm run test && npm run build`
- **Notes for next phase:** Ready for PH-19 (Web portal: reports and management console).

## CR-01 Summary
- **Status:** Completed (`pytest tests/test_browser_bridge.py` 6 passed; `node --test` 4 passed)
- **What changed:** Confirmed via bridge request logging that extension `GET /browser/policy` sends `origin_scheme=absent` (and no `OPTIONS` preflight). Replaced Origin-only gate with `Host` (`127.0.0.1:<port>`) -> `Authorization: Bearer <pairing_secret>` -> optional `Origin` (`chrome-extension://` + `allowed_extension_ids`) -> rate limit -> `browser_tracking_enabled`. Added `browser_bridge_port` (default `18765`), last rejection tracking in `/status` and `oc_collector status`, extension **Test connection** button + `!` badge + 5-min backoff on `tracking_disabled`/`unauthorized`, and desktop privacy screen display.
- **Key files:** `collector/oc_collector/sources/browser_bridge.py`, `config.py`, `control/server.py`, `cli.py`, `extension/lib/connection.js`, `background.js`, `popup.html`, `popup.js`, `desktop/oc_desktop/viewmodels/privacy_vm.py`, `ui/screens/privacy_screen.py`, `docs/EXTENSION.md`, `collector/tests/test_browser_bridge.py`, `extension/tests/extension.test.js`.
- **Error codes:** `unauthorized` (401), `forbidden_origin` (403), `extension_not_allowed` (403), `forbidden_host` (403), `tracking_disabled` (403), `rate_limited` (429), `payload_invalid` (400).
- **Port setting:** `browser_bridge_port` (`COLLECTOR_BROWSER_BRIDGE_PORT`, default `18765`).
- **Verification:** `cd collector && pytest tests/test_browser_bridge.py`, `cd extension && node --test`.
- **Known gaps:** Manual verification of Test connection states, 3-site browsing check, and `http://localhost:9999` safety check pending user run.
- **Note:** `backend/app/services/day_facts.py` and `backend/app/reporting/renderer.py` already consume `browser_activity` events into `Activity Summary` (`Chrome peak` and `Longest Chrome session`) once spooled events are uploaded and processed.

## PH-17 Summary
- **Status:** Completed (pending user `pytest` verification)
- **What was built:** Employee desktop screens and view-models: enrollment wizard (`GET /v1/notice` + `POST /enroll`), status screen with pause (1h, until tomorrow, resume) and diagnostics export, activity log (Pending/Sent tabs, kind/day filters, "this is exactly what is sent" & "what is never captured" panels), privacy lists (folder picker via `tkinter.filedialog`, ignored apps from running processes, private websites, org-locked entries disabled, browser pairing code copy), PowerShell terminal capture hook (snippet preview, `.ps1.bak` backup, begin/end markers, confirmation dialog), consent notice & withdrawal, and read-only Markdown report viewer.
- **Key files:**
  - `desktop/oc_desktop/api/local.py`, `server.py`: Added `enroll`, `get_settings`/`update_settings`, `get_events`, `get_processes`, `export_diagnostics`, `get_browser_pairing_code`, `fetch_notice`, `get_notice`, `withdraw_consent`, `get_reports`, `get_report`
  - `desktop/oc_desktop/viewmodels/`: `shell_vm.py`, `enrollment_vm.py`, `activity_vm.py`, `privacy_vm.py`, `terminal_vm.py`, `reports_vm.py`, `consent_vm.py`
  - `desktop/oc_desktop/ui/screens/`: `status_screen.py`, `enrollment_screen.py`, `activity_screen.py`, `privacy_screen.py`, `terminal_screen.py`, `reports_screen.py`, `consent_screen.py`
  - `desktop/oc_desktop/ui/shell.py`: Wired all employee screens into `MainShell`
  - `desktop/tests/test_ph17_employee_screens.py`: Unit tests for enrollment, activity filters, privacy lists & org locks, terminal hook backup/markers, Markdown parsing, and consent withdrawal
- **Interfaces / Routes / Contracts:** Consumes collector `/enroll`, `/settings`, `/events`, `/processes`, `/diagnostics/export`, `/browser/pairing-code`, `/pause`, `/resume`; server `/v1/notice`, `/v1/me/consents`, `/v1/me/reports`, `/v1/me/reports/{day}`. No backend or contract changes.
- **New environment variables:** None
- **Verification commands:** `cd desktop && pytest`
- **Notes for next phase:** Ready for PH-18 (Web portal foundation and web login).

## PH-16 Summary
- **Status:** Completed (pending user `pytest` verification)
- **What was built:** `desktop/` Python Tkinter app skeleton (`oc_desktop`): `LocalControlClient` (reads `control.json` and `control.secret`, polls `/status`, `/pause`, `/resume`, `/server-session`), `ServerClient` (uses `/server-session` without storing secrets), typed errors that never leak tokens, pure-Python `StatusViewModel` (6 states) and `ShellViewModel`, `MainShell` with sidebar navigation, status bar, error banner, loading state and placeholder screens, detached `pystray` tray (Open, Pause/Resume, Quit), `SingleInstanceGuard` (Windows named mutex + lock-file fallback), rotating file logger with secret redaction, and unit/smoke tests.
- **Key files:**
  - `desktop/pyproject.toml`, `desktop/requirements.txt`, `desktop/README.md`: Package metadata, pinned deps (`httpx`, `pystray`, `Pillow`, `pytest`), setup docs
  - `desktop/oc_desktop/config.py`, `logging_setup.py`, `single_instance.py`: Config, redacted file logging, single-instance guard
  - `desktop/oc_desktop/api/errors.py`, `local.py`, `server.py`: Typed errors, loopback control client, server client
  - `desktop/oc_desktop/viewmodels/status_vm.py`, `shell_vm.py`: Pure-Python view-models
  - `desktop/oc_desktop/ui/shell.py`, `widgets.py`, `screens/placeholder.py`: Tkinter shell, widgets, placeholder screens
  - `desktop/oc_desktop/tray.py`, `app.py`, `__main__.py`: Detached tray, background polling + `queue.Queue` hand-over, entry point
  - `desktop/tests/test_api_clients.py`, `test_viewmodels.py`, `test_queue_and_gui.py`: `MockTransport`, view-model, queue, and Tk smoke tests
- **Interfaces / Routes / Contracts:** Consumes collector `GET /status`, `POST /pause`, `POST /resume`, `GET /server-session`. No backend or contract changes.
- **New environment variables:** `OC_LOCAL_APP_DATA_DIR` (optional override for `%LOCALAPPDATA%\OpenClaw`)
- **Verification commands:** `cd desktop && pip install -r requirements.txt && pytest`
- **Notes for next phase:** Ready for PH-17 (Desktop app: employee screens).

## PH-15 Summary
- **Status:** Completed (pending user `node --test` and `pytest` verification)
- **What was built:** Manifest V3 Chromium extension (`extension/`) reporting hostnames and non-incognito tab counts only, with `work`/`private`/`other` classification, 60s `chrome.alarms` flush, `chrome.storage.session` accumulator, and pairing/marking popup; loopback `browser_bridge.py` with `chrome-extension://` Origin check, bearer pairing secret, rate limit, 64 KiB cap, tracking-disabled refusal, denylist defence-in-depth, and 120s `SessionStitcher`; `scripts/package_extension.ps1` zip + SHA-256 packager; `docs/EXTENSION.md` manual install/update guide and cross-browser checklist; and unit tests for both extension and bridge.
- **Key files:**
  - `extension/lib/domain.js`, `extension/lib/policy.js`, `extension/lib/aggregate.js`: Pure JS hostname, policy, and aggregation logic
  - `extension/manifest.json`, `extension/background.js`, `extension/popup.html`, `extension/popup.js`: MV3 service worker and popup UI
  - `collector/oc_collector/sources/browser_bridge.py`: Loopback bridge server (`SessionStitcher`, `BrowserBridgeState`, `create_browser_bridge_server`)
  - `scripts/package_extension.ps1`, `docs/EXTENSION.md`: Zip packaging with SHA-256 and manual install/cross-browser docs
  - `extension/tests/extension.test.js`, `collector/tests/test_browser_bridge.py`: `node --test` and `pytest` suites
- **Interfaces / Routes:** `GET /browser/policy`, `POST /browser/mark`, `POST /browser/events` on `127.0.0.1:18765` (requires `Origin: chrome-extension://*` and `Bearer <pairing_secret>`).
- **New environment variables:** None
- **Verification commands:** `cd extension && node --test`, `cd collector && pytest tests/test_browser_bridge.py`, `.\scripts\package_extension.ps1`
- **Notes for next phase:** Ready for PH-16 (Desktop app foundation, Python Tkinter).

## PH-14 Summary
- **Status:** Completed (pending user pytest verification)
- **What was built:** Loopback-only `ThreadingHTTPServer` control API on `127.0.0.1` (`control.json` port, per-user `control.secret` bearer auth, `Origin`/`Host` checks, 1 MiB body cap, rate limiting); Windows DPAPI token storage (`CryptProtectData`/`CryptUnprotectData` via `ctypes`) for `device_token` and `user_token`; `sent_log` SQLite table with 7-day/10k-row retention and `GET /events?state=pending|sent`; `PolicySyncer` (`If-None-Match`, offline cache, 401/403 revocation) and `merge_policy` (org denies & `browser_tracking_enabled` locked); `validate_allowlisted_root`; pairing code endpoint; diagnostics zip export; and `test_control_api.py`.
- **Key files:**
  - `collector/oc_collector/config.py`: Added `collector_version`, `local_app_data_dir`, `control_port`, `private_folders`, `private_apps`, `private_domains`
  - `collector/oc_collector/security_storage.py`: DPAPI token storage, restricted-ACL `control.secret`, `control.json`, `pairing.secret`
  - `collector/oc_collector/spool.py`: `sent_log` table, retention pruning, and `query_events`
  - `collector/oc_collector/policy.py`: `validate_allowlisted_root`, `merge_policy`, `PolicySyncer`
  - `collector/oc_collector/control/server.py`: Loopback control server and all PH-14 routes
  - `collector/tests/test_control_api.py`: Security, settings, policy merge, revocation, sent_log, DPAPI, and log-redaction tests
- **Interfaces / Routes:** `GET /status`, `POST /enroll`, `GET /server-session`, `POST /pause`, `POST /resume`, `POST /flush`, `GET/PUT /settings`, `GET /events`, `GET /processes`, `POST /diagnostics/export`, `POST /browser/pairing-code`.
- **New environment variables:** `COLLECTOR_COLLECTOR_VERSION`, `COLLECTOR_LOCAL_APP_DATA_DIR`, `COLLECTOR_CONTROL_PORT`
- **Verification commands:** `cd collector && pytest tests/test_control_api.py`
- **Notes for next phase:** Ready for PH-15 (Browser extension and collector browser bridge).

## PH-13 Summary
- **Status:** Completed (pending user pytest verification)
- **What was built:** Migration `0007_enrollment_policy` (`enrollment_codes`, `org_policy`, `consents`, `workstations` metadata); repositories `EnrollmentRepository`, `PolicyRepository`, `ConsentRepository`, and `WorkstationRepository` updates; `policy_service` and `enrollment_service` with single-use `XXXX-XXXX-XXXX` codes, lockout, notice version check, and versioned org policy (`browser_tracking_enabled` default `false`); surgical `activity_capture` consent gate in `IngestService`; routes `POST /v1/enroll`, `GET /v1/notice`, `GET /v1/device/policy` (`If-None-Match`), `POST /v1/device/status`, `/v1/admin/*` (employees, enrollment-codes, policy, computers, revoke, ingest-health), `/v1/me/*` (computers, revoke, consents); CLI `create-admin`; tests in `backend/tests/test_enrollment_policy.py`.
- **Key files:**
  - `backend/migrations/versions/0007_enrollment_policy.py`: Enrollment, policy, consents, workstation metadata migration
  - `backend/app/repositories/enrollment_repo.py`, `policy_repo.py`, `consent_repo.py`, `workstation_repo.py`: Data access
  - `backend/app/services/enrollment_service.py`, `policy_service.py`, `ingest_service.py`: Enrollment, policy, consent gate
  - `backend/app/api/routes/enrollment.py`, `admin_management.py`, `me_management.py`, `device.py`: API routes
  - `backend/app/schemas/enrollment_policy.py`: Pydantic request/response models
  - `backend/app/cli.py`: `create-admin` CLI command
  - `config/privacy_notice.md`: Default privacy notice file
  - `backend/tests/test_enrollment_policy.py`: PH-13 test suite
- **Interfaces / Routes / Tables:** Tables: `enrollment_codes`, `org_policy`, `consents`, `workstations` (extended); Policy fields: `work_domains`, `denied_domains`, `denied_apps`, `browser_tracking_enabled`, `working_hours`, `notice_version`; Routes: `/v1/enroll`, `/v1/notice`, `/v1/device/policy`, `/v1/device/status`, `/v1/admin/{policy,employees,enrollment-codes,computers,ingest-health}`, `/v1/me/{computers,consents}`.
- **New environment variables:** `NOTICE_FILE` (default `config/privacy_notice.md`), `USER_TOKEN_TTL_DAYS` (default `30`), `ENROLLMENT_CODE_TTL_HOURS` (default `24`), `ENROLLMENT_MAX_FAILED_ATTEMPTS` (default `5`), `ENROLL_RATE_LIMIT_PER_MINUTE` (default `10`).
- **Verification commands:** `alembic -c backend/alembic.ini upgrade head`, `pytest backend/tests/test_enrollment_policy.py`
- **Notes for next phase:** Ready for PH-14 (Collector control API, local policy and secure token storage).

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

## Decisions
- (record decisions D1-D6 here)
- 1: Python + Ollama replaces OpenClaw (team lead approved). See IMPLEMENTATION_PLAN.md and docs/DECISIONS.md.
