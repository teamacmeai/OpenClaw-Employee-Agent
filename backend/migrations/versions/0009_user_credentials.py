"""0009_user_credentials: user_credentials table for staff password login

Revision ID: 0009_user_credentials
Revises: 0008_web_login
Create Date: 2026-12-10 13:35:00.000000

"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0009_user_credentials"
down_revision: str | None = "0008_web_login"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE user_credentials (
            employee_id UUID PRIMARY KEY REFERENCES employees(id) ON DELETE CASCADE,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            must_change_password BOOLEAN NOT NULL DEFAULT TRUE,
            failed_attempts INTEGER NOT NULL DEFAULT 0,
            locked_until TIMESTAMPTZ NULL,
            password_changed_at TIMESTAMPTZ NULL,
            last_login_at TIMESTAMPTZ NULL,
            disabled_at TIMESTAMPTZ NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE UNIQUE INDEX uq_user_credentials_username_lower
            ON user_credentials (LOWER(username));
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP INDEX IF EXISTS uq_user_credentials_username_lower;
        DROP TABLE IF EXISTS user_credentials;
        """
    )
