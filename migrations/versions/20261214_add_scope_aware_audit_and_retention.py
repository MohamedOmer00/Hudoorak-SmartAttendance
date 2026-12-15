"""Add scope-aware audit events and legal holds.

Revision ID: 20261214_scope01
Revises: 20261212_ret01
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text


revision: str = "20261214_scope01"
down_revision: Union[str, Sequence[str], None] = "20261212_ret01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        raise RuntimeError(
            "Scope-aware audit and legal holds are PostgreSQL-only. "
            "Keep the local SQLite prototype at its existing revision."
        )

    # Existing audit rows are organization-scoped when branch_id is NULL,
    # otherwise branch-scoped. The old schema could not represent platform rows.
    op.add_column(
        "audit_events",
        sa.Column("scope_type", sa.String(length=20), nullable=True),
        schema="audit",
    )
    op.execute(
        """
        UPDATE audit.audit_events
        SET scope_type = CASE
            WHEN branch_id IS NULL THEN 'ORGANIZATION'
            ELSE 'BRANCH'
        END
        """
    )
    op.alter_column(
        "audit_events", "organization_id",
        existing_type=sa.Integer(), nullable=True, schema="audit",
    )
    op.alter_column(
        "audit_events", "scope_type",
        existing_type=sa.String(length=20), nullable=False, schema="audit",
    )
    op.create_check_constraint(
        "ck_audit_events_scope_consistency",
        "audit_events",
        "("
        "scope_type = 'PLATFORM' AND organization_id IS NULL AND branch_id IS NULL"
        ") OR ("
        "scope_type = 'ORGANIZATION' AND organization_id IS NOT NULL AND branch_id IS NULL"
        ") OR ("
        "scope_type = 'BRANCH' AND organization_id IS NOT NULL AND branch_id IS NOT NULL"
        ")",
        schema="audit",
    )
    op.drop_index(
        "ix_audit_events_scope_recorded",
        table_name="audit_events",
        schema="audit",
    )
    op.create_index(
        "ix_audit_events_scope_recorded",
        "audit_events",
        ["scope_type", "organization_id", "branch_id", "recorded_at"],
        schema="audit",
    )

    # Existing legal holds are branch-scoped by definition in the prior schema.
    op.add_column(
        "retention_holds",
        sa.Column("scope_type", sa.String(length=20), nullable=True),
    )
    op.execute("UPDATE retention_holds SET scope_type = 'BRANCH'")
    op.alter_column(
        "retention_holds", "organization_id",
        existing_type=sa.Integer(), nullable=True,
    )
    op.alter_column(
        "retention_holds", "branch_id",
        existing_type=sa.Integer(), nullable=True,
    )
    op.alter_column(
        "retention_holds", "scope_type",
        existing_type=sa.String(length=20), nullable=False,
    )
    op.drop_constraint(
        "ck_retention_holds_record_type",
        "retention_holds",
        type_="check",
    )
    op.create_check_constraint(
        "ck_retention_holds_record_type",
        "retention_holds",
        "record_type IN ('GATE_EVENT', 'GATE_MANUAL_EVENT', 'GATE_CORRECTION', 'AUDIT_EVENT')",
    )
    op.create_check_constraint(
        "ck_retention_holds_scope_consistency",
        "retention_holds",
        "("
        "scope_type = 'BRANCH' AND organization_id IS NOT NULL AND branch_id IS NOT NULL "
        "AND record_type IN ('GATE_EVENT', 'GATE_MANUAL_EVENT', 'GATE_CORRECTION', 'AUDIT_EVENT')"
        ") OR ("
        "scope_type = 'ORGANIZATION' AND organization_id IS NOT NULL AND branch_id IS NULL "
        "AND record_type = 'AUDIT_EVENT'"
        ") OR ("
        "scope_type = 'PLATFORM' AND organization_id IS NULL AND branch_id IS NULL "
        "AND record_type = 'AUDIT_EVENT'"
        ")",
    )

    op.drop_index(
        "uq_retention_holds_one_active_target",
        table_name="retention_holds",
    )
    op.drop_index(
        "ix_retention_holds_scope_created",
        table_name="retention_holds",
    )
    op.create_index(
        "uq_retention_holds_branch_active_target",
        "retention_holds",
        ["organization_id", "branch_id", "record_type", "record_id"],
        unique=True,
        postgresql_where=text("released_at IS NULL AND scope_type = 'BRANCH'"),
    )
    op.create_index(
        "uq_retention_holds_organization_active_target",
        "retention_holds",
        ["organization_id", "record_type", "record_id"],
        unique=True,
        postgresql_where=text("released_at IS NULL AND scope_type = 'ORGANIZATION'"),
    )
    op.create_index(
        "uq_retention_holds_platform_active_target",
        "retention_holds",
        ["record_type", "record_id"],
        unique=True,
        postgresql_where=text("released_at IS NULL AND scope_type = 'PLATFORM'"),
    )
    op.create_index(
        "ix_retention_holds_scope_created",
        "retention_holds",
        ["scope_type", "organization_id", "branch_id", "placed_at"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        raise RuntimeError("Scope-aware audit and legal holds are PostgreSQL-only.")

    # Do not silently discard wider-scope holds if a downgrade is requested.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM retention_holds WHERE scope_type <> 'BRANCH'
            ) THEN
                RAISE EXCEPTION
                    'Cannot downgrade: organization/platform legal holds exist.';
            END IF;
            IF EXISTS (
                SELECT 1 FROM audit.audit_events WHERE scope_type = 'PLATFORM'
            ) THEN
                RAISE EXCEPTION
                    'Cannot downgrade: platform audit events exist.';
            END IF;
        END;
        $$;
        """
    )

    op.drop_index(
        "ix_retention_holds_scope_created",
        table_name="retention_holds",
    )
    op.drop_index(
        "uq_retention_holds_platform_active_target",
        table_name="retention_holds",
    )
    op.drop_index(
        "uq_retention_holds_organization_active_target",
        table_name="retention_holds",
    )
    op.drop_index(
        "uq_retention_holds_branch_active_target",
        table_name="retention_holds",
    )
    op.drop_constraint(
        "ck_retention_holds_scope_consistency",
        "retention_holds",
        type_="check",
    )
    op.alter_column(
        "retention_holds", "organization_id",
        existing_type=sa.Integer(), nullable=False,
    )
    op.alter_column(
        "retention_holds", "branch_id",
        existing_type=sa.Integer(), nullable=False,
    )
    op.drop_column("retention_holds", "scope_type")
    op.create_index(
        "uq_retention_holds_one_active_target",
        "retention_holds",
        ["organization_id", "branch_id", "record_type", "record_id"],
        unique=True,
        postgresql_where=text("released_at IS NULL"),
    )
    op.create_index(
        "ix_retention_holds_scope_created",
        "retention_holds",
        ["organization_id", "branch_id", "placed_at"],
    )

    op.drop_index(
        "ix_audit_events_scope_recorded",
        table_name="audit_events",
        schema="audit",
    )
    op.drop_constraint(
        "ck_audit_events_scope_consistency",
        "audit_events",
        type_="check",
        schema="audit",
    )
    op.alter_column(
        "audit_events", "organization_id",
        existing_type=sa.Integer(), nullable=False, schema="audit",
    )
    op.drop_column("audit_events", "scope_type", schema="audit")
    op.create_index(
        "ix_audit_events_scope_recorded",
        "audit_events",
        ["organization_id", "branch_id", "recorded_at"],
        schema="audit",
    )
