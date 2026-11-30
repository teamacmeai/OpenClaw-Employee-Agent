"""0004_llm_runs: llm_runs table for auditing Ollama requests

Revision ID: 0004_llm_runs
Revises: 0003_windows
Create Date: 2026-11-30 12:00:00.000000

"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004_llm_runs"
down_revision: str | None = "0003_windows"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE llm_runs (
            id UUID PRIMARY KEY,
            employee_id UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
            day DATE NOT NULL,
            purpose TEXT NOT NULL,
            model TEXT NOT NULL,
            status TEXT NOT NULL,
            latency_ms INTEGER NOT NULL DEFAULT 0,
            load_ms INTEGER NOT NULL DEFAULT 0,
            prompt_tokens INTEGER,
            output_tokens INTEGER,
            error TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT ck_llm_runs_purpose CHECK (
                purpose IN ('eod_narrative', 'playbook_draft', 'instructor_answer', 'teach_me')
            ),
            CONSTRAINT ck_llm_runs_status CHECK (
                status IN ('ok', 'invalid', 'failed', 'skipped')
            )
        );

        CREATE INDEX idx_llm_runs_employee_day ON llm_runs(employee_id, day);
        CREATE INDEX idx_llm_runs_purpose ON llm_runs(purpose);
        CREATE INDEX idx_llm_runs_status ON llm_runs(status);
        CREATE INDEX idx_llm_runs_created_at ON llm_runs(created_at);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS llm_runs CASCADE;
        """
    )
