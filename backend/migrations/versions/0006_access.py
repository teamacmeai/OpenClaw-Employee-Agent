"""0006_access: employees.access_role, user_tokens, audit_log

Revision ID: 0006_access
Revises: 0005_reports
Create Date: 2026-11-30 16:00:00.000000

"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006_access"
down_revision: str | None = "0005_reports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        -- 1. Add access_role to employees table
        ALTER TABLE employees
        ADD COLUMN access_role TEXT NOT NULL DEFAULT 'employee';

        ALTER TABLE employees
        ADD CONSTRAINT ck_employees_access_role CHECK (
            access_role IN ('employee', 'manager', 'admin')
        );

        -- 2. Create user_tokens table
        CREATE TABLE user_tokens (
            id UUID PRIMARY KEY,
            employee_id UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
            prefix TEXT NOT NULL,
            token_hash TEXT NOT NULL UNIQUE,
            expires_at TIMESTAMPTZ NULL,
            revoked_at TIMESTAMPTZ NULL,
            last_used_at TIMESTAMPTZ NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE INDEX idx_user_tokens_employee_id ON user_tokens(employee_id);
        CREATE INDEX idx_user_tokens_prefix ON user_tokens(prefix);

        -- 3. Create audit_log table
        CREATE TABLE audit_log (
            id UUID PRIMARY KEY,
            actor_employee_id UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
            action TEXT NOT NULL,
            target_employee_id UUID NULL REFERENCES employees(id) ON DELETE SET NULL,
            resource TEXT NOT NULL,
            occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE INDEX idx_audit_log_actor ON audit_log(actor_employee_id);
        CREATE INDEX idx_audit_log_target ON audit_log(target_employee_id);
        CREATE INDEX idx_audit_log_occurred_at ON audit_log(occurred_at);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS audit_log CASCADE;
        DROP TABLE IF EXISTS user_tokens CASCADE;
        ALTER TABLE employees DROP CONSTRAINT IF EXISTS ck_employees_access_role;
        ALTER TABLE employees DROP COLUMN IF EXISTS access_role;
        """
    )
