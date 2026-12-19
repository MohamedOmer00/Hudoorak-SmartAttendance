"""Add PostgreSQL gate attendance ledger, state projection and audit evidence.

Revision ID: 20261211_gate01
Revises: e24deb8c7079
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "20261211_gate01"
down_revision: Union[str, Sequence[str], None] = "e24deb8c7079"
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

    # These composite candidate keys let child rows prove tenant and branch scope.
    op.create_unique_constraint(
        "uq_branches_org_id_id", "branches", ["organization_id", "id"]
    )
    op.create_unique_constraint(
        "uq_students_org_branch_id_id",
        "students",
        ["organization_id", "branch_id", "id"],
    )

    op.execute("CREATE SCHEMA IF NOT EXISTS audit")

    op.create_table(
        "gate_attendance_events",
        sa.Column("event_id", sa.String(length=64), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("device_id", sa.String(length=128), nullable=False),
        sa.Column("attendance_point_id", sa.String(length=128), nullable=False),
        sa.Column("event_type", sa.String(length=10), nullable=False),
        sa.Column("device_sequence", sa.BigInteger(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload_digest", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "event_type IN ('ENTRY', 'EXIT')", name="ck_gate_events_type"
        ),
        sa.CheckConstraint(
            "device_sequence > 0", name="ck_gate_events_sequence_positive"
        ),
        sa.CheckConstraint(
            "length(event_id) BETWEEN 1 AND 64",
            name="ck_gate_events_event_id_length",
        ),
        sa.CheckConstraint(
            "length(payload_digest) = 64",
            name="ck_gate_events_digest_length",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_gate_events_organization",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_gate_events_branch_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id", "student_id"],
            ["students.organization_id", "students.branch_id", "students.id"],
            name="fk_gate_events_student_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("event_id"),
    )
    op.create_index(
        "ix_gate_events_scope_student_time",
        "gate_attendance_events",
        ["organization_id", "branch_id", "student_id", "occurred_at"],
    )
    op.create_index(
        "ix_gate_events_device_time",
        "gate_attendance_events",
        ["device_id", "occurred_at"],
    )

    op.create_table(
        "gate_attendance_states",
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column(
            "state",
            sa.String(length=10),
            server_default=sa.text("'OUTSIDE'"),
            nullable=False,
        ),
        sa.Column("last_event_id", sa.String(length=64), nullable=True),
        sa.Column("last_event_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "state IN ('INSIDE', 'OUTSIDE')", name="ck_gate_states_value"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_gate_states_branch_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id", "student_id"],
            ["students.organization_id", "students.branch_id", "students.id"],
            name="fk_gate_states_student_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["last_event_id"],
            ["gate_attendance_events.event_id"],
            name="fk_gate_states_last_event",
            deferrable=True,
            initially="DEFERRED",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "organization_id", "branch_id", "student_id",
            name="pk_gate_attendance_states",
        ),
    )

    op.create_table(
        "audit_events",
        sa.Column("audit_event_id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=True),
        sa.Column("actor_type", sa.String(length=30), nullable=False),
        sa.Column("actor_id", sa.String(length=128), nullable=False),
        sa.Column("action", sa.String(length=120), nullable=False),
        sa.Column("target_type", sa.String(length=80), nullable=False),
        sa.Column("target_id", sa.String(length=128), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_audit_events_organization",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_audit_events_branch_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("audit_event_id"),
        schema="audit",
    )
    op.create_index(
        "ix_audit_events_scope_recorded",
        "audit_events",
        ["organization_id", "branch_id", "recorded_at"],
        schema="audit",
    )
    op.create_index(
        "ix_audit_events_action_recorded",
        "audit_events",
        ["action", "recorded_at"],
        schema="audit",
    )
    op.create_index(
        "ix_audit_events_target",
        "audit_events",
        ["target_type", "target_id"],
        schema="audit",
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        return
    # Preserve the audit schema itself; other modules may own additional objects.
    op.drop_index(
        "ix_audit_events_target", table_name="audit_events", schema="audit"
    )
    op.drop_index(
        "ix_audit_events_action_recorded", table_name="audit_events", schema="audit"
    )
    op.drop_index(
        "ix_audit_events_scope_recorded", table_name="audit_events", schema="audit"
    )
    op.drop_table("audit_events", schema="audit")
    op.drop_table("gate_attendance_states")
    op.drop_index("ix_gate_events_device_time", table_name="gate_attendance_events")
    op.drop_index("ix_gate_events_scope_student_time", table_name="gate_attendance_events")
    op.drop_table("gate_attendance_events")
    op.drop_constraint("uq_students_org_branch_id_id", "students", type_="unique")
    op.drop_constraint("uq_branches_org_id_id", "branches", type_="unique")
