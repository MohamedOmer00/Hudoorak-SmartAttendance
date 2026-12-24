"""Create SQLite tables for staff gate corrections and manual events.

Revision ID: 20261224_sqlite_admin
Revises: 20261219_sqlite_gate

The PostgreSQL equivalents are created by the existing PostgreSQL migrations.
This revision adds only the local SQLite persistence tables.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261224_sqlite_admin"
down_revision: Union[str, Sequence[str], None] = "20261219_sqlite_gate"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        return

    op.create_table(
        "gate_attendance_manual_events",
        sa.Column("manual_event_id", sa.String(64), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(10), nullable=False),
        sa.Column("verification_method", sa.String(24), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=False),
        sa.Column("payload_digest", sa.String(64), nullable=False),
        sa.Column(
            "occurred_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
        sa.CheckConstraint(
            "event_type IN ('ENTRY', 'EXIT')",
            name="ck_gate_manual_events_type",
        ),
        sa.CheckConstraint(
            "verification_method IN ('UNIVERSITY_CARD', 'STUDENT_NUMBER')",
            name="ck_gate_manual_events_verification",
        ),
        sa.CheckConstraint(
            "length(reason) BETWEEN 1 AND 500",
            name="ck_gate_manual_events_reason_length",
        ),
        sa.CheckConstraint(
            "length(payload_digest) = 64",
            name="ck_gate_manual_events_digest_length",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"],
            name="fk_gate_manual_events_organization", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_gate_manual_events_branch_scope", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id", "student_id"],
            ["students.organization_id", "students.branch_id", "students.id"],
            name="fk_gate_manual_events_student_scope", ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("manual_event_id"),
    )
    op.create_index(
        "ix_gate_manual_events_scope_student_time",
        "gate_attendance_manual_events",
        ["organization_id", "branch_id", "student_id", "occurred_at"],
    )

    op.create_table(
        "gate_attendance_corrections",
        sa.Column("correction_id", sa.String(64), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("previous_state", sa.String(10), nullable=False),
        sa.Column("corrected_state", sa.String(10), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=False),
        sa.Column("payload_digest", sa.String(64), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
        sa.CheckConstraint(
            "previous_state IN ('INSIDE', 'OUTSIDE')",
            name="ck_gate_corrections_previous_state",
        ),
        sa.CheckConstraint(
            "corrected_state IN ('INSIDE', 'OUTSIDE')",
            name="ck_gate_corrections_corrected_state",
        ),
        sa.CheckConstraint(
            "length(reason) BETWEEN 1 AND 500",
            name="ck_gate_corrections_reason_length",
        ),
        sa.CheckConstraint(
            "length(payload_digest) = 64",
            name="ck_gate_corrections_digest_length",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"],
            name="fk_gate_corrections_organization", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_gate_corrections_branch_scope", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id", "student_id"],
            ["students.organization_id", "students.branch_id", "students.id"],
            name="fk_gate_corrections_student_scope", ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("correction_id"),
    )
    op.create_index(
        "ix_gate_corrections_scope_student_time",
        "gate_attendance_corrections",
        ["organization_id", "branch_id", "student_id", "created_at"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        return

    op.drop_index(
        "ix_gate_corrections_scope_student_time",
        table_name="gate_attendance_corrections",
    )
    op.drop_table("gate_attendance_corrections")
    op.drop_index(
        "ix_gate_manual_events_scope_student_time",
        table_name="gate_attendance_manual_events",
    )
    op.drop_table("gate_attendance_manual_events")
