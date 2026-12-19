"""Add branch-scoped attendance points and registered gate devices.

Revision ID: 20261212_dev01
Revises: 20261211_gate01
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261212_dev01"
down_revision: Union[str, Sequence[str], None] = "20261211_gate01"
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
        "attendance_points",
        sa.Column("attendance_point_id", sa.String(64), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("status", sa.String(20), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('active', 'inactive', 'suspended')", name="ck_attendance_points_status"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name="fk_attendance_points_organization", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"], name="fk_attendance_points_branch_scope", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("attendance_point_id"),
        sa.UniqueConstraint("organization_id", "branch_id", "code", name="uq_attendance_points_branch_code"),
        sa.UniqueConstraint("organization_id", "branch_id", "attendance_point_id", name="uq_attendance_points_scope_id"),
    )

    op.create_table(
        "attendance_devices",
        sa.Column("device_id", sa.String(64), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("attendance_point_id", sa.String(64), nullable=False),
        sa.Column("credential_digest", sa.String(64), nullable=False),
        sa.Column("credential_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("status", sa.String(20), server_default=sa.text("'active'"), nullable=False),
        sa.Column("allows_entry", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("allows_exit", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('active', 'inactive', 'revoked')", name="ck_attendance_devices_status"),
        sa.CheckConstraint("credential_version > 0", name="ck_attendance_devices_credential_version"),
        sa.CheckConstraint("length(credential_digest) = 64", name="ck_attendance_devices_digest_length"),
        sa.CheckConstraint("allows_entry OR allows_exit", name="ck_attendance_devices_allowed_direction"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name="fk_attendance_devices_organization", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"], name="fk_attendance_devices_branch_scope", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id", "attendance_point_id"],
            ["attendance_points.organization_id", "attendance_points.branch_id", "attendance_points.attendance_point_id"],
            name="fk_attendance_devices_point_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("device_id"),
    )
    op.create_index(
        "ix_attendance_devices_scope_status",
        "attendance_devices",
        ["organization_id", "branch_id", "status"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        return
    op.drop_index("ix_attendance_devices_scope_status", table_name="attendance_devices")
    op.drop_table("attendance_devices")
    op.drop_table("attendance_points")
