"""Add scoped legal-hold records.

Revision ID: 20261212_ret01
Revises: 20261212_cor01
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text


revision: str = "20261212_ret01"
down_revision: Union[str, Sequence[str], None] = "20261212_cor01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        return
    if bind.dialect.name != "postgresql":
        raise RuntimeError(
            "This migration supports PostgreSQL or the local SQLite no-op path."
        )

    op.create_table(
        "retention_holds",
        sa.Column("hold_id", sa.String(36), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("record_type", sa.String(32), nullable=False),
        sa.Column("record_id", sa.String(128), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("placed_by", sa.String(128), nullable=False),
        sa.Column("placed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("released_by", sa.String(128), nullable=True),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("release_reason", sa.String(500), nullable=True),
        sa.CheckConstraint(
            "record_type IN ('GATE_EVENT', 'GATE_MANUAL_EVENT', 'GATE_CORRECTION', 'AUDIT_EVENT')",
            name="ck_retention_holds_record_type",
        ),
        sa.CheckConstraint("length(reason) BETWEEN 1 AND 500", name="ck_retention_holds_reason_length"),
        sa.CheckConstraint(
            "(released_at IS NULL AND released_by IS NULL AND release_reason IS NULL) OR "
            "(released_at IS NOT NULL AND released_by IS NOT NULL AND release_reason IS NOT NULL)",
            name="ck_retention_holds_release_state",
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name="fk_retention_holds_organization", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"], name="fk_retention_holds_branch_scope", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("hold_id"),
    )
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


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        return
    op.drop_index("ix_retention_holds_scope_created", table_name="retention_holds")
    op.drop_index("uq_retention_holds_one_active_target", table_name="retention_holds")
    op.drop_table("retention_holds")
