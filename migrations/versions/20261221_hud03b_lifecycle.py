"""Add append-only lifecycle events for student term enrollment.

Revision ID: 20261221_hud03b_lifecycle
Revises: 20261221_hud03b_academic
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "20261221_hud03b_lifecycle"
down_revision: Union[str, Sequence[str], None] = "20261221_hud03b_academic"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Required as the target key for the branch-scoped composite foreign key below.
    op.create_index(
        "uq_student_term_enrollments_org_branch_id",
        "student_term_enrollments",
        ["organization_id", "branch_id", "id"],
        unique=True,
    )
    op.create_table(
        "student_enrollment_status_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("enrollment_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("from_status", sa.String(20), nullable=False),
        sa.Column("to_status", sa.String(20), nullable=False),
        sa.Column("from_group_id", sa.Integer(), nullable=False),
        sa.Column("to_group_id", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("actor_id", sa.String(64), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id", "enrollment_id"],
            ["student_term_enrollments.organization_id", "student_term_enrollments.branch_id", "student_term_enrollments.id"],
            ondelete="RESTRICT",
            name="fk_enrollment_events_enrollment_scope",
        ),
        sa.CheckConstraint("action IN ('suspend', 'resume', 'transfer')", name="ck_enrollment_events_action"),
    )
    op.create_index("ix_student_enrollment_status_events_org", "student_enrollment_status_events", ["organization_id"])
    op.create_index("ix_student_enrollment_status_events_branch", "student_enrollment_status_events", ["branch_id"])
    op.create_index("ix_student_enrollment_status_events_enrollment", "student_enrollment_status_events", ["enrollment_id"])


def downgrade() -> None:
    op.drop_index("ix_student_enrollment_status_events_enrollment", table_name="student_enrollment_status_events")
    op.drop_index("ix_student_enrollment_status_events_branch", table_name="student_enrollment_status_events")
    op.drop_index("ix_student_enrollment_status_events_org", table_name="student_enrollment_status_events")
    op.drop_table("student_enrollment_status_events")
    op.drop_index("uq_student_term_enrollments_org_branch_id", table_name="student_term_enrollments")
