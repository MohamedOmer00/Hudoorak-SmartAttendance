"""Allow course enrollment links to reflect temporary term-enrollment suspension.

Revision ID: 20261231_course_enrollment_freeze
Revises: 20261230_academic_term_stage
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261231_course_enrollment_freeze"
down_revision: Union[str, Sequence[str], None] = "20261230_academic_term_stage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("student_course_enrollments") as batch_op:
        batch_op.drop_constraint("ck_student_course_enrollments_status", type_="check")
        batch_op.create_check_constraint(
            "ck_student_course_enrollments_status",
            "status IN ('enrolled', 'frozen', 'withdrawn', 'completed')",
        )


def downgrade() -> None:
    bind = op.get_bind()
    frozen_count = bind.execute(
        sa.text("SELECT COUNT(*) FROM student_course_enrollments WHERE status = 'frozen'")
    ).scalar_one()
    if frozen_count:
        raise RuntimeError(
            "Cannot downgrade while frozen student course enrollments exist. "
            "Resume or otherwise resolve those records before retrying."
        )

    with op.batch_alter_table("student_course_enrollments") as batch_op:
        batch_op.drop_constraint("ck_student_course_enrollments_status", type_="check")
        batch_op.create_check_constraint(
            "ck_student_course_enrollments_status",
            "status IN ('enrolled', 'withdrawn', 'completed')",
        )
