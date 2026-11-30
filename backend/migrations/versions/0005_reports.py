"""0005_reports: daily_reports table for EOD reports

Revision ID: 0005_reports
Revises: 0004_llm_runs
Create Date: 2026-11-30 15:00:00.000000

"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005_reports"
down_revision: str | None = "0004_llm_runs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE daily_reports (
            id UUID PRIMARY KEY,
            employee_id UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
            day DATE NOT NULL,
            facts JSONB NOT NULL,
            report_md TEXT NOT NULL,
            narrative TEXT NULL,
            narrative_status TEXT NOT NULL,
            llm_run_id UUID NULL REFERENCES llm_runs(id) ON DELETE SET NULL,
            generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_daily_reports_employee_day UNIQUE (employee_id, day),
            CONSTRAINT ck_daily_reports_narrative_status CHECK (
                narrative_status IN ('ok', 'skipped_invalid', 'disabled', 'failed')
            )
        );

        CREATE INDEX idx_daily_reports_day ON daily_reports(day);
        CREATE INDEX idx_daily_reports_employee_id ON daily_reports(employee_id);
        CREATE INDEX idx_daily_reports_generated_at ON daily_reports(generated_at);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS daily_reports CASCADE;
        """
    )
