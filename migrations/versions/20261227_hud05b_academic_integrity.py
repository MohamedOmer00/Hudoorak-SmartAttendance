"""Harden academic scope constraints, calendar serialization and course history."""

from alembic import op
import sqlalchemy as sa


revision = "20261227_hud05b_academic_integrity"
down_revision = "20261227_hud05a_academic_stages"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "academic_calendar_locks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("academic_year_id", sa.Integer(), nullable=False),
        sa.Column("academic_stage_id", sa.Integer(), nullable=False),
        sa.Column("lock_version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.UniqueConstraint(
            "organization_id", "academic_year_id", "academic_stage_id",
            name="uq_academic_calendar_locks_pair",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "academic_year_id"],
            ["academic_years.organization_id", "academic_years.id"],
            ondelete="RESTRICT",
            name="fk_academic_calendar_locks_year_scope",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "academic_stage_id"],
            ["academic_stages.organization_id", "academic_stages.id"],
            ondelete="RESTRICT",
            name="fk_academic_calendar_locks_stage_scope",
        ),
        sa.CheckConstraint("lock_version >= 0", name="ck_academic_calendar_locks_version"),
    )
    op.create_index("ix_academic_calendar_locks_organization_id", "academic_calendar_locks", ["organization_id"])
    op.create_index("ix_academic_calendar_locks_academic_year_id", "academic_calendar_locks", ["academic_year_id"])
    op.create_index("ix_academic_calendar_locks_academic_stage_id", "academic_calendar_locks", ["academic_stage_id"])

    with op.batch_alter_table("study_levels") as batch:
        batch.create_check_constraint(
            "ck_study_levels_stage_scope_pair",
            "((department_id IS NULL AND academic_stage_id IS NULL) OR "
            "(department_id IS NOT NULL AND academic_stage_id IS NOT NULL))",
        )

    with op.batch_alter_table("student_term_enrollments") as batch:
        batch.create_check_constraint(
            "ck_student_term_enrollments_year_stage_pair",
            "((academic_year_id IS NULL AND academic_stage_id IS NULL) OR "
            "(academic_year_id IS NOT NULL AND academic_stage_id IS NOT NULL))",
        )

    with op.batch_alter_table("course_offerings") as batch:
        batch.create_check_constraint(
            "ck_course_offerings_year_stage_pair",
            "((academic_year_id IS NULL AND academic_stage_id IS NULL) OR "
            "(academic_year_id IS NOT NULL AND academic_stage_id IS NOT NULL))",
        )

    with op.batch_alter_table("course_offering_groups") as batch:
        batch.create_check_constraint(
            "ck_course_offering_groups_year_stage_pair",
            "((academic_year_id IS NULL AND academic_stage_id IS NULL) OR "
            "(academic_year_id IS NOT NULL AND academic_stage_id IS NOT NULL))",
        )

    with op.batch_alter_table("student_course_enrollments") as batch:
        batch.add_column(sa.Column("withdrawal_reason", sa.String(30), nullable=True))
        batch.create_check_constraint(
            "ck_student_course_enrollments_year_stage_pair",
            "((academic_year_id IS NULL AND academic_stage_id IS NULL) OR "
            "(academic_year_id IS NOT NULL AND academic_stage_id IS NOT NULL))",
        )
        batch.create_check_constraint(
            "ck_student_course_enrollments_withdrawal_reason",
            "withdrawal_reason IS NULL OR (status = 'withdrawn' AND "
            "withdrawal_reason IN ('group_transfer', 'manual', 'administrative'))",
        )

    op.create_table(
        "student_course_enrollment_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("student_course_enrollment_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("from_status", sa.String(20), nullable=False),
        sa.Column("to_status", sa.String(20), nullable=False),
        sa.Column("academic_group_id", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("actor_id", sa.String(64), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id", "student_course_enrollment_id"],
            ["student_course_enrollments.organization_id", "student_course_enrollments.branch_id", "student_course_enrollments.id"],
            ondelete="RESTRICT",
            name="fk_student_course_enrollment_events_enrollment_scope",
        ),
        sa.CheckConstraint(
            "action IN ('withdrawn_for_group_transfer', 'reactivated_after_group_return')",
            name="ck_student_course_enrollment_events_action",
        ),
        sa.CheckConstraint("from_status IN ('enrolled', 'withdrawn')", name="ck_student_course_enrollment_events_from_status"),
        sa.CheckConstraint("to_status IN ('enrolled', 'withdrawn')", name="ck_student_course_enrollment_events_to_status"),
    )
    op.create_index(
        "ix_student_course_enrollment_events_enrollment",
        "student_course_enrollment_events",
        ["student_course_enrollment_id"],
    )
    op.create_index(
        "ix_student_course_enrollment_events_org",
        "student_course_enrollment_events",
        ["organization_id"],
    )


def downgrade() -> None:
    event_count = op.get_bind().execute(
        sa.text("SELECT COUNT(*) FROM student_course_enrollment_events")
    ).scalar_one()
    if event_count:
        raise RuntimeError(
            "Cannot downgrade academic integrity hardening while course-enrolment "
            "withdrawal/reactivation history exists."
        )

    op.drop_index("ix_student_course_enrollment_events_org", table_name="student_course_enrollment_events")
    op.drop_index("ix_student_course_enrollment_events_enrollment", table_name="student_course_enrollment_events")
    op.drop_table("student_course_enrollment_events")

    with op.batch_alter_table("student_course_enrollments") as batch:
        batch.drop_constraint("ck_student_course_enrollments_withdrawal_reason", type_="check")
        batch.drop_constraint("ck_student_course_enrollments_year_stage_pair", type_="check")
        batch.drop_column("withdrawal_reason")

    with op.batch_alter_table("course_offering_groups") as batch:
        batch.drop_constraint("ck_course_offering_groups_year_stage_pair", type_="check")

    with op.batch_alter_table("course_offerings") as batch:
        batch.drop_constraint("ck_course_offerings_year_stage_pair", type_="check")

    with op.batch_alter_table("student_term_enrollments") as batch:
        batch.drop_constraint("ck_student_term_enrollments_year_stage_pair", type_="check")

    with op.batch_alter_table("study_levels") as batch:
        batch.drop_constraint("ck_study_levels_stage_scope_pair", type_="check")

    op.drop_index("ix_academic_calendar_locks_academic_stage_id", table_name="academic_calendar_locks")
    op.drop_index("ix_academic_calendar_locks_academic_year_id", table_name="academic_calendar_locks")
    op.drop_index("ix_academic_calendar_locks_organization_id", table_name="academic_calendar_locks")
    op.drop_table("academic_calendar_locks")
