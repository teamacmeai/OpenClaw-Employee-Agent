"""0007_enrollment_policy: enrollment_codes, org_policy, consents, workstation metadata

Revision ID: 0007_enrollment_policy
Revises: 0006_access
Create Date: 2026-12-01 10:00:00.000000

"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0007_enrollment_policy"
down_revision: str | None = "0006_access"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        -- 1. enrollment_codes
        CREATE TABLE enrollment_codes (
            id UUID PRIMARY KEY,
            code_hash TEXT NOT NULL UNIQUE,
            employee_id UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
            kind TEXT NOT NULL CHECK (kind IN ('device', 'user_only')),
            access_role TEXT NOT NULL CHECK (access_role IN ('employee', 'manager', 'admin')),
            created_by UUID REFERENCES employees(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            expires_at TIMESTAMPTZ NOT NULL,
            used_at TIMESTAMPTZ NULL,
            workstation_id UUID NULL REFERENCES workstations(id) ON DELETE SET NULL,
            failed_attempts INTEGER NOT NULL DEFAULT 0
        );

        CREATE INDEX ix_enrollment_codes_employee_id ON enrollment_codes (employee_id);

        -- 2. org_policy (versioned, history kept)
        CREATE TABLE org_policy (
            id UUID PRIMARY KEY,
            version INTEGER NOT NULL UNIQUE,
            policy JSONB NOT NULL,
            updated_by UUID REFERENCES employees(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        -- 3. consents
        CREATE TABLE consents (
            id UUID PRIMARY KEY,
            employee_id UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
            scope TEXT NOT NULL CHECK (
                scope IN ('activity_capture', 'learning', 'documents', 'exit_interview')
            ),
            notice_version TEXT NOT NULL,
            granted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            withdrawn_at TIMESTAMPTZ NULL
        );

        CREATE INDEX ix_consents_employee_scope ON consents (employee_id, scope);

        -- 4. extend workstations
        ALTER TABLE workstations
            ADD COLUMN hostname TEXT NULL,
            ADD COLUMN os TEXT NULL,
            ADD COLUMN collector_version TEXT NULL,
            ADD COLUMN last_seen_at TIMESTAMPTZ NULL,
            ADD COLUMN last_batch_at TIMESTAMPTZ NULL;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE workstations
            DROP COLUMN IF EXISTS last_batch_at,
            DROP COLUMN IF EXISTS last_seen_at,
            DROP COLUMN IF EXISTS collector_version,
            DROP COLUMN IF EXISTS os,
            DROP COLUMN IF EXISTS hostname;

        DROP INDEX IF EXISTS ix_consents_employee_scope;
        DROP TABLE IF EXISTS consents;

        DROP TABLE IF EXISTS org_policy;

        DROP INDEX IF EXISTS ix_enrollment_codes_employee_id;
        DROP TABLE IF EXISTS enrollment_codes;
        """
    )
