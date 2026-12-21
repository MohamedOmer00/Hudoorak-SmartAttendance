"""Register approved cameras bound to one room and local camera index.
Revision ID: 20261221_hud03f_camera_capture_devices
Revises: 20261221_hud03e_biometric_attendance
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261221_hud03f_camera_capture_devices"
down_revision: Union[str, Sequence[str], None] = "20261221_hud03e_biometric_attendance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "biometric_capture_devices",
        sa.Column("device_id", sa.String(length=64), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("room_id", sa.Integer(), nullable=False),
        sa.Column("camera_index", sa.Integer(), nullable=False),
        sa.Column("credential_digest", sa.String(length=64), nullable=False),
        sa.Column("credential_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_biometric_capture_devices_branch_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id", "room_id"],
            ["rooms.organization_id", "rooms.branch_id", "rooms.id"],
            name="fk_biometric_capture_devices_room_scope",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive', 'revoked')",
            name="ck_biometric_capture_devices_status",
        ),
        sa.CheckConstraint(
            "camera_index >= 0",
            name="ck_biometric_capture_devices_camera_index",
        ),
        sa.CheckConstraint(
            "credential_version > 0",
            name="ck_biometric_capture_devices_credential_version",
        ),
        sa.CheckConstraint(
            "length(credential_digest) = 64",
            name="ck_biometric_capture_devices_digest_length",
        ),
    )
    op.create_index(
        "ix_biometric_capture_devices_scope_status",
        "biometric_capture_devices",
        ["organization_id", "branch_id", "status"],
    )
    op.create_index(
        "uq_biometric_capture_devices_active_camera_index",
        "biometric_capture_devices",
        ["camera_index"],
        unique=True,
        sqlite_where=sa.text("status = 'active'"),
        postgresql_where=sa.text("status = 'active'"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_biometric_capture_devices_active_camera_index",
        table_name="biometric_capture_devices",
    )
    op.drop_index(
        "ix_biometric_capture_devices_scope_status",
        table_name="biometric_capture_devices",
    )
    op.drop_table("biometric_capture_devices")
