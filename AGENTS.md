# Agent Rules (OpenClaw Employee Activity Agent)

Applies to Gemini 3.8 Flash (`low`). Keep answers short and work in small steps.

1. At the start of every session, read `PROGRESS.md`, then `GRAPH_REPORT.md` (in `graphify-out/` if present), before opening any other file.
2. Never scan, read or index `.venv/`, `node_modules/`, `.next/`, `__pycache__/`, `.pytest_cache/`, `.git/`, or `*.log` files.
3. Do one task per prompt. For anything larger than a small change, propose a short plan and wait for approval.
4. Keep diffs minimal: change only what the task needs. No reformatting, renaming or drive-by refactors.
5. Never edit an applied Alembic migration. Add a new revision instead.
6. Do not add or upgrade dependencies without asking. Pin any approved package in `backend/requirements.txt`.
7. Never commit `.env` or secrets. Read config through `pydantic-settings` environment variables.
8. Privacy: never log, store or transmit raw file contents, window titles or credentials. Use synthetic data in tests.
9. Add or update tests with every change and run `pytest` from `backend/` before saying a task is done.
10. Use type hints and keep functions small.
11. If requirements are unclear, ask one concise question instead of guessing.
12. At the end of each task, update `PROGRESS.md` with what changed and what is next.
13. Treat `contracts/` and `fixtures/` as a locked API contract. Change the JSON Schemas, `backend/app/schemas/eval_contract.py`, the fixtures and the contract tests together, and never in a drive-by edit.
14. LLM boundary: Python computes every fact and renders every factual line. The LLM only writes short narrative or answers grounded in retrieved text. Every LLM output passes a grounding validator, and failure degrades to facts-only output.
15. Ollama is the only LLM backend. Target is a CPU-only 8 GB PC: model `qwen2.5:1.5b`, `num_ctx` 4096, one LLM call at a time. Never call a real Ollama server from tests.
16. Privacy model: employee private lists (folders, apps, websites) stay on the employee PC and are never sent to the server. Org policy is set by management on the server, and org-mandated denies always win. Browser data is hostname only; never read incognito, titles, paths or queries. Local control APIs bind to 127.0.0.1, require a bearer secret and reject any request with an Origin header.