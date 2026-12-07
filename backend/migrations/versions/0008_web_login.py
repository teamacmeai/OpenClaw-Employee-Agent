"""0008_web_login: web_login_codes table

Revision ID: 0008_web_login
Revises: 0007_enrollment_policy
Create Date: 2026-12-06 16:46:00.000000

"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008_web_login"
down_revision: str | None = "0007_enrollment_policy"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE web_login_codes (
            id UUID PRIMARY KEY,
            code_hash TEXT NOT NULL UNIQUE,
            employee_id UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            expires_at TIMESTAMPTZ NOT NULL,
            used_at TIMESTAMPTZ NULL
        );

        CREATE INDEX ix_web_login_codes_employee_id ON web_login_codes (employee_id);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP INDEX IF EXISTS ix_web_login_codes_employee_id;
        DROP TABLE IF EXISTS web_login_codes;
        """
    )
