"""Add staff-verified manual gate attendance events.

Revision ID: 20261212_man01
Revises: 20261212_dev01
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261212_man01"
down_revision: Union[str, Sequence[str], None] = "20261212_dev01"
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
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("event_type IN ('ENTRY', 'EXIT')", name="ck_gate_manual_events_type"),
        sa.CheckConstraint(
            "verification_method IN ('UNIVERSITY_CARD', 'STUDENT_NUMBER')",
            name="ck_gate_manual_events_verification",
        ),
        sa.CheckConstraint("length(reason) BETWEEN 1 AND 500", name="ck_gate_manual_events_reason_length"),
        sa.CheckConstraint("length(payload_digest) = 64", name="ck_gate_manual_events_digest_length"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name="fk_gate_manual_events_organization", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"], name="fk_gate_manual_events_branch_scope", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id", "student_id"],
            ["students.organization_id", "students.branch_id", "students.id"],
            name="fk_gate_manual_events_student_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("manual_event_id"),
    )
    op.create_index(
        "ix_gate_manual_events_scope_student_time",
        "gate_attendance_manual_events",
        ["organization_id", "branch_id", "student_id", "occurred_at"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        return
    op.drop_index(
        "ix_gate_manual_events_scope_student_time",
        table_name="gate_attendance_manual_events",
    )
    op.drop_table("gate_attendance_manual_events")
