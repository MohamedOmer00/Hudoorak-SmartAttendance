"""Grant least-privilege PostgreSQL access to the implemented attendance app.

Revision ID: 20261214_perm01
Revises: 20261214_scope01
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261214_perm01"
down_revision: Union[str, Sequence[str], None] = "20261214_scope01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_REQUIRED_ROLES = (
    "hudoorak_app",
    "hudoorak_runtime",
    "hudoorak_worker",
    "hudoorak_readonly",
)


def _require_roles(bind) -> None:
    missing = []
    for role_name in _REQUIRED_ROLES:
        exists = bind.execute(
            sa.text("SELECT 1 FROM pg_roles WHERE rolname = :role_name"),
            {"role_name": role_name},
        ).scalar_one_or_none()
        if exists is None:
            missing.append(role_name)
    if missing:
        raise RuntimeError(
            "Database role provisioning must run before this migration. "
            "Missing roles: " + ", ".join(missing)
        )


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        raise RuntimeError(
            "Runtime database role privileges are PostgreSQL-only. "
            "Keep the local SQLite prototype unchanged."
        )

    _require_roles(bind)

    # Application-originated audit and retention records are branch-scoped.
    # The application role cannot explicitly provide scope_type; PostgreSQL
    # supplies BRANCH. Owner-controlled services may still write wider scopes.
    op.alter_column(
        "audit_events",
        "scope_type",
        existing_type=sa.String(length=20),
        server_default=sa.text("'BRANCH'"),
        schema="audit",
    )
    op.alter_column(
        "retention_holds",
        "scope_type",
        existing_type=sa.String(length=20),
        server_default=sa.text("'BRANCH'"),
    )

    op.execute("GRANT USAGE ON SCHEMA public TO hudoorak_app")
    op.execute("GRANT USAGE ON SCHEMA audit TO hudoorak_app")

    # The branch-scoped application must not read or write wider-scope
    # audit/retention rows. These policies are a scope guard, not full
    # organization/branch isolation; tenant-context RLS remains a separate gate.
    op.execute("ALTER TABLE audit.audit_events ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY hudoorak_app_branch_scope_only
        ON audit.audit_events
        FOR ALL TO hudoorak_app
        USING (scope_type = 'BRANCH')
        WITH CHECK (scope_type = 'BRANCH')
        """
    )
    op.execute("ALTER TABLE public.retention_holds ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY hudoorak_app_branch_scope_only
        ON public.retention_holds
        FOR ALL TO hudoorak_app
        USING (scope_type = 'BRANCH')
        WITH CHECK (scope_type = 'BRANCH')
        """
    )

    # Read access needed by the current branch-scoped attendance services.
    op.execute(
        """
        GRANT SELECT ON TABLE
            public.organizations,
            public.branches,
            public.students,
            public.attendance_points,
            public.attendance_devices,
            public.gate_attendance_events,
            public.gate_attendance_states,
            public.gate_attendance_manual_events,
            public.gate_attendance_corrections,
            public.retention_holds,
            audit.audit_events
        TO hudoorak_app
        """
    )

    # Create/update device and attendance operations, without DELETE/TRUNCATE.
    op.execute(
        """
        GRANT INSERT ON TABLE
            public.attendance_points,
            public.attendance_devices,
            public.gate_attendance_events,
            public.gate_attendance_states,
            public.gate_attendance_manual_events,
            public.gate_attendance_corrections
        TO hudoorak_app
        """
    )
    op.execute(
        """
        GRANT UPDATE (
            credential_digest,
            credential_version,
            status,
            revoked_at,
            expires_at,
            updated_at
        ) ON TABLE public.attendance_devices TO hudoorak_app
        """
    )
    op.execute(
        """
        GRANT UPDATE (
            state,
            last_event_id,
            last_event_at,
            updated_at
        ) ON TABLE public.gate_attendance_states TO hudoorak_app
        """
    )

    # Only release fields are mutable through the application role.
    op.execute(
        """
        GRANT UPDATE (
            released_by,
            released_at,
            release_reason
        ) ON TABLE public.retention_holds TO hudoorak_app
        """
    )

    # Column-level INSERT omits scope_type. Its BRANCH default prevents the app
    # role from creating PLATFORM or ORGANIZATION audit evidence/holds.
    op.execute(
        """
        GRANT INSERT (
            audit_event_id,
            organization_id,
            branch_id,
            actor_type,
            actor_id,
            action,
            target_type,
            target_id,
            occurred_at,
            recorded_at,
            metadata_json
        ) ON TABLE audit.audit_events TO hudoorak_app
        """
    )
    op.execute(
        """
        GRANT INSERT (
            hold_id,
            organization_id,
            branch_id,
            record_type,
            record_id,
            reason,
            placed_by,
            placed_at,
            released_by,
            released_at,
            release_reason
        ) ON TABLE public.retention_holds TO hudoorak_app
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        raise RuntimeError("Runtime database role privileges are PostgreSQL-only.")

    _require_roles(bind)

    op.execute(
        "DROP POLICY hudoorak_app_branch_scope_only ON audit.audit_events"
    )
    op.execute("ALTER TABLE audit.audit_events DISABLE ROW LEVEL SECURITY")
    op.execute(
        "DROP POLICY hudoorak_app_branch_scope_only ON public.retention_holds"
    )
    op.execute("ALTER TABLE public.retention_holds DISABLE ROW LEVEL SECURITY")

    op.execute(
        """
        REVOKE INSERT (
            hold_id,
            organization_id,
            branch_id,
            record_type,
            record_id,
            reason,
            placed_by,
            placed_at,
            released_by,
            released_at,
            release_reason
        ) ON TABLE public.retention_holds FROM hudoorak_app
        """
    )
    op.execute(
        """
        REVOKE INSERT (
            audit_event_id,
            organization_id,
            branch_id,
            actor_type,
            actor_id,
            action,
            target_type,
            target_id,
            occurred_at,
            recorded_at,
            metadata_json
        ) ON TABLE audit.audit_events FROM hudoorak_app
        """
    )
    op.execute(
        """
        REVOKE UPDATE (
            released_by,
            released_at,
            release_reason
        ) ON TABLE public.retention_holds FROM hudoorak_app
        """
    )
    op.execute(
        """
        REVOKE UPDATE (
            state,
            last_event_id,
            last_event_at,
            updated_at
        ) ON TABLE public.gate_attendance_states FROM hudoorak_app
        """
    )
    op.execute(
        """
        REVOKE UPDATE (
            credential_digest,
            credential_version,
            status,
            revoked_at,
            expires_at,
            updated_at
        ) ON TABLE public.attendance_devices FROM hudoorak_app
        """
    )
    op.execute(
        """
        REVOKE INSERT ON TABLE
            public.attendance_points,
            public.attendance_devices,
            public.gate_attendance_events,
            public.gate_attendance_states,
            public.gate_attendance_manual_events,
            public.gate_attendance_corrections
        FROM hudoorak_app
        """
    )
    op.execute(
        """
        REVOKE SELECT ON TABLE
            public.organizations,
            public.branches,
            public.students,
            public.attendance_points,
            public.attendance_devices,
            public.gate_attendance_events,
            public.gate_attendance_states,
            public.gate_attendance_manual_events,
            public.gate_attendance_corrections,
            public.retention_holds,
            audit.audit_events
        FROM hudoorak_app
        """
    )
    op.execute("REVOKE USAGE ON SCHEMA audit FROM hudoorak_app")
    op.execute("REVOKE USAGE ON SCHEMA public FROM hudoorak_app")

    op.alter_column(
        "retention_holds",
        "scope_type",
        existing_type=sa.String(length=20),
        server_default=None,
    )
    op.alter_column(
        "audit_events",
        "scope_type",
        existing_type=sa.String(length=20),
        server_default=None,
        schema="audit",
    )
