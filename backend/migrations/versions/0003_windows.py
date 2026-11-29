"""0003_windows: activity_windows table and late flag on activity_events

Revision ID: 0003_windows
Revises: 0002_ingest
Create Date: 2026-11-29 09:30:00.000000

"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_windows"
down_revision: str | None = "0002_ingest"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE activity_events
        ADD COLUMN late BOOLEAN NOT NULL DEFAULT FALSE;

        CREATE TABLE activity_windows (
            id UUID PRIMARY KEY,
            employee_id UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
            window_start TIMESTAMPTZ NOT NULL,
            window_end TIMESTAMPTZ NOT NULL,
            active_seconds DOUBLE PRECISION NOT NULL DEFAULT 0.0,
            idle_seconds DOUBLE PRECISION NOT NULL DEFAULT 0.0,
            items JSONB NOT NULL DEFAULT '[]'::jsonb,
            status TEXT NOT NULL DEFAULT 'ready',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_activity_windows_employee_window_start UNIQUE (employee_id, window_start)
        );

        CREATE INDEX idx_activity_windows_employee_start ON activity_windows(employee_id, window_start);
        CREATE INDEX idx_activity_windows_status ON activity_windows(status);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS activity_windows CASCADE;

        ALTER TABLE activity_events
        DROP COLUMN IF EXISTS late;
        """
    )
