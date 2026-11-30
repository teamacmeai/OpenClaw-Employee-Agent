from __future__ import annotations

import logging
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import UUID

from psycopg import Connection

from app.clients.lock import acquire_llm_lock
from app.clients.ollama import FakeLLMClient, LLMBusyError, LLMClient, OllamaClient
from app.config import Settings, get_settings
from app.repositories.llm_run_repo import LLMRunRepository
from app.schemas.day_facts import DayFacts

try:
    from eval.narrative_guard import validate_narrative
except ModuleNotFoundError:
    repo_root = Path(__file__).resolve().parent.parent.parent.parent
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    from eval.narrative_guard import validate_narrative

logger = logging.getLogger(__name__)


@dataclass
class NarrativeResult:
    narrative: Optional[str]
    status: str  # 'ok', 'invalid', 'failed', 'skipped'
    llm_run_id: Optional[UUID] = None
    error: Optional[str] = None


class NarrativeService:
    """Service to generate grounded daily narratives via Ollama.

    Builds prompt with strictly formatted facts, invokes LLM under concurrency lock,
    validates output with validate_narrative, retries once on invalid, and records runs.
    """

    def __init__(
        self,
        conn: Optional[Connection] = None,
        client: Optional[LLMClient] = None,
        settings: Optional[Settings] = None,
    ) -> None:
        self.conn = conn
        self.settings = settings or get_settings()
        self.client = client or OllamaClient(self.settings)
        self.repo = LLMRunRepository(conn) if conn is not None else None

    def build_prompt(self, facts: DayFacts) -> str:
        """Format ground truth facts into prompt instructions for 3-5 sentences."""
        lines = [
            "You are an assistant summarizing an employee's workday based solely on provided facts.",
            "Write 3 to 5 sentences. Use ONLY these facts. Copy numbers and names exactly. Do NOT use headings or lists.",
            "",
            "FACTS:",
            f"- Employee: {facts.employee or 'Employee'}",
            f"- Date: {facts.date}",
            f"- Active Time: {facts.active_sec // 3600}h {(facts.active_sec % 3600) // 60}m ({facts.active_sec} seconds)",
            f"- Idle Time: {facts.idle_sec // 3600}h {(facts.idle_sec % 3600) // 60}m ({facts.idle_sec} seconds)",
            f"- Total Commits: {facts.total_commits}",
            f"- Test Failures Fixed: {facts.total_fixed}, Open: {facts.total_open}",
        ]

        if facts.projects:
            lines.append("- Projects:")
            for p_name, p in facts.projects.items():
                p_lines = [
                    f"  * {p_name}: added {p.added}, removed {p.removed}, net {p.net} lines",
                    f"    commits: {len(p.commits)}, fixed: {p.failures_fixed}, open: {p.failures_open}",
                ]
                if p.commits:
                    for c in p.commits:
                        p_lines.append(f"    commit {c.hash} ({c.branch}): {c.message}")
                if p.files:
                    p_lines.append(f"    files: {', '.join(sorted(p.files.keys())[:5])}")
                lines.extend(p_lines)

        if facts.apps:
            top_apps = sorted(facts.apps, key=lambda a: a.seconds, reverse=True)[:3]
            app_strs = [f"{a.app_name} ({round(a.seconds / 60)}m)" for a in top_apps]
            lines.append(f"- Top Apps: {', '.join(app_strs)}")

        if facts.chrome:
            lines.append(f"- Peak browser tabs: {facts.peak_tabs or 0}")

        lines.extend([
            "",
            "Write only the short 3-5 sentence narrative below:",
        ])
        return "\n".join(lines)

    def generate(
        self,
        facts: DayFacts,
        *,
        employee_id: Optional[UUID] = None,
        day: Optional[date] = None,
    ) -> NarrativeResult:
        """Generate, validate, and record narrative."""
        if not self.settings.narrative_enabled:
            return NarrativeResult(narrative=None, status="skipped")

        # Determine employee_id and day
        target_emp_id = employee_id
        if target_emp_id is None and facts.employee_id:
            try:
                target_emp_id = UUID(facts.employee_id)
            except Exception:
                pass

        target_day = day
        if target_day is None and facts.date:
            try:
                target_day = datetime.strptime(facts.date, "%Y-%m-%d").date()
            except Exception:
                target_day = date.today()

        prompt = self.build_prompt(facts)
        max_attempts = self.settings.narrative_max_attempts

        last_error: Optional[str] = None
        last_run_id: Optional[UUID] = None

        for attempt in range(max_attempts):
            try:
                with acquire_llm_lock(self.conn, timeout_seconds=self.settings.ollama_timeout_seconds):
                    resp = self.client.generate(prompt)

                text = resp.text.strip()
                errors = validate_narrative(text, facts)

                if not errors:
                    # Valid grounded narrative!
                    if self.repo and target_emp_id and target_day:
                        last_run_id = self.repo.record_run(
                            employee_id=target_emp_id,
                            day=target_day,
                            purpose="eod_narrative",
                            model=resp.model,
                            status="ok",
                            latency_ms=resp.latency_ms,
                            load_ms=resp.load_ms,
                            prompt_tokens=resp.prompt_tokens,
                            output_tokens=resp.output_tokens,
                        )
                    return NarrativeResult(narrative=text, status="ok", llm_run_id=last_run_id)

                # Invalid output - validation errors
                last_error = "; ".join(errors)
                logger.warning("Narrative attempt %d invalid: %s", attempt + 1, last_error)
                if self.repo and target_emp_id and target_day:
                    last_run_id = self.repo.record_run(
                        employee_id=target_emp_id,
                        day=target_day,
                        purpose="eod_narrative",
                        model=resp.model,
                        status="invalid",
                        latency_ms=resp.latency_ms,
                        load_ms=resp.load_ms,
                        prompt_tokens=resp.prompt_tokens,
                        output_tokens=resp.output_tokens,
                        error=last_error,
                    )

            except LLMBusyError as exc:
                last_error = f"LLM busy: {exc}"
                logger.error(last_error)
                if self.repo and target_emp_id and target_day:
                    last_run_id = self.repo.record_run(
                        employee_id=target_emp_id,
                        day=target_day,
                        purpose="eod_narrative",
                        model=self.settings.ollama_model,
                        status="failed",
                        error=last_error,
                    )
                return NarrativeResult(narrative=None, status="failed", llm_run_id=last_run_id, error=last_error)
            except Exception as exc:
                last_error = f"LLM generation failed: {exc}"
                logger.error(last_error)
                if self.repo and target_emp_id and target_day:
                    last_run_id = self.repo.record_run(
                        employee_id=target_emp_id,
                        day=target_day,
                        purpose="eod_narrative",
                        model=self.settings.ollama_model,
                        status="failed",
                        error=last_error,
                    )

        # Retries exhausted without valid output
        return NarrativeResult(
            narrative=None,
            status="invalid" if "Ungrounded" in (last_error or "") or "exceeds" in (last_error or "") else "failed",
            llm_run_id=last_run_id,
            error=last_error,
        )
