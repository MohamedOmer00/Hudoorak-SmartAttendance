"""Create the local SQLite gate-attendance runtime schema.

Revision ID: 20261219_sqlite_gate
Revises: 20261212_ret01

PostgreSQL gate migrations are no-ops on SQLite. This revision creates the
portable local runtime tables without touching the existing student rows.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261219_sqlite_gate"
down_revision: Union[str, Sequence[str], None] = "20261212_ret01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        return

    # SQLite requires unique parent keys for the composite tenant-scope FKs.
    op.create_index(
        "uq_branches_org_id_id", "branches",
        ["organization_id", "id"], unique=True,
    )
    op.create_index(
        "uq_students_org_branch_id_id", "students",
        ["organization_id", "branch_id", "id"], unique=True,
    )

    op.create_table(
        "gate_attendance_events",
        sa.Column("event_id", sa.String(64), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("device_id", sa.String(128), nullable=False),
        sa.Column("attendance_point_id", sa.String(128), nullable=False),
        sa.Column("event_type", sa.String(10), nullable=False),
        sa.Column("device_sequence", sa.BigInteger(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload_digest", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("event_type IN ('ENTRY', 'EXIT')", name="ck_gate_events_type"),
        sa.CheckConstraint("device_sequence > 0", name="ck_gate_events_sequence_positive"),
        sa.CheckConstraint("length(event_id) BETWEEN 1 AND 64", name="ck_gate_events_event_id_length"),
        sa.CheckConstraint("length(payload_digest) = 64", name="ck_gate_events_digest_length"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"],
                                name="fk_gate_events_organization", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id"],
                                ["branches.organization_id", "branches.id"],
                                name="fk_gate_events_branch_scope", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id", "student_id"],
                                ["students.organization_id", "students.branch_id", "students.id"],
                                name="fk_gate_events_student_scope", ondelete="RESTRICT"),
    )
    op.create_index(
        "ix_gate_events_scope_student_time", "gate_attendance_events",
        ["organization_id", "branch_id", "student_id", "occurred_at"],
    )
    op.create_index(
        "ix_gate_events_device_time", "gate_attendance_events",
        ["device_id", "occurred_at"],
    )

    op.create_table(
        "gate_attendance_states",
        sa.Column("organization_id", sa.Integer(), primary_key=True),
        sa.Column("branch_id", sa.Integer(), primary_key=True),
        sa.Column("student_id", sa.Integer(), primary_key=True),
        sa.Column("state", sa.String(10), server_default=sa.text("'OUTSIDE'"), nullable=False),
        sa.Column("last_event_id", sa.String(64), nullable=True),
        sa.Column("last_event_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("state IN ('INSIDE', 'OUTSIDE')", name="ck_gate_states_value"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id"],
                                ["branches.organization_id", "branches.id"],
                                name="fk_gate_states_branch_scope", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id", "student_id"],
                                ["students.organization_id", "students.branch_id", "students.id"],
                                name="fk_gate_states_student_scope", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["last_event_id"], ["gate_attendance_events.event_id"],
                                name="fk_gate_states_last_event", ondelete="RESTRICT",
                                deferrable=True, initially="DEFERRED"),
    )

    op.create_table(
        "attendance_points",
        sa.Column("attendance_point_id", sa.String(64), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("status", sa.String(20), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('active', 'inactive', 'suspended')", name="ck_attendance_points_status"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"],
                                name="fk_attendance_points_organization", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id"],
                                ["branches.organization_id", "branches.id"],
                                name="fk_attendance_points_branch_scope", ondelete="RESTRICT"),
        sa.UniqueConstraint("organization_id", "branch_id", "code",
                            name="uq_attendance_points_branch_code"),
        sa.UniqueConstraint("organization_id", "branch_id", "attendance_point_id",
                            name="uq_attendance_points_scope_id"),
    )

    op.create_table(
        "attendance_devices",
        sa.Column("device_id", sa.String(64), primary_key=True),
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
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"],
                                name="fk_attendance_devices_organization", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id"],
                                ["branches.organization_id", "branches.id"],
                                name="fk_attendance_devices_branch_scope", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id", "attendance_point_id"],
                                ["attendance_points.organization_id", "attendance_points.branch_id",
                                 "attendance_points.attendance_point_id"],
                                name="fk_attendance_devices_point_scope", ondelete="RESTRICT"),
    )
    op.create_index(
        "ix_attendance_devices_scope_status", "attendance_devices",
        ["organization_id", "branch_id", "status"],
    )

    op.create_table(
        "local_gate_audit_events",
        sa.Column("audit_event_id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=True),
        sa.Column("actor_type", sa.String(30), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=False),
        sa.Column("action", sa.String(120), nullable=False),
        sa.Column("target_type", sa.String(80), nullable=False),
        sa.Column("target_id", sa.String(128), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"],
                                name="fk_local_gate_audit_org", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"],
                                name="fk_local_gate_audit_branch", ondelete="RESTRICT"),
    )
    op.create_index(
        "ix_local_gate_audit_events_scope_recorded", "local_gate_audit_events",
        ["organization_id", "branch_id", "recorded_at"],
    )
    op.create_index(
        "ix_local_gate_audit_events_action_recorded", "local_gate_audit_events",
        ["action", "recorded_at"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        return

    op.drop_index("ix_local_gate_audit_events_action_recorded", table_name="local_gate_audit_events")
    op.drop_index("ix_local_gate_audit_events_scope_recorded", table_name="local_gate_audit_events")
    op.drop_table("local_gate_audit_events")
    op.drop_index("ix_attendance_devices_scope_status", table_name="attendance_devices")
    op.drop_table("attendance_devices")
    op.drop_table("attendance_points")
    op.drop_table("gate_attendance_states")
    op.drop_index("ix_gate_events_device_time", table_name="gate_attendance_events")
    op.drop_index("ix_gate_events_scope_student_time", table_name="gate_attendance_events")
    op.drop_table("gate_attendance_events")
    op.drop_index("uq_students_org_branch_id_id", table_name="students")
    op.drop_index("uq_branches_org_id_id", table_name="branches")
