"""Create courses, term offerings, student course links and shared lecture sessions.

Revision ID: 20261221_hud03c_courses
Revises: 20261221_hud03b_lifecycle
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "20261221_hud03c_courses"
down_revision: Union[str, Sequence[str], None] = "20261221_hud03b_lifecycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "uq_student_term_enrollments_org_branch_term_id",
        "student_term_enrollments",
        ["organization_id", "branch_id", "academic_term_id", "id"],
        unique=True,
    )
    op.create_table(
        "courses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("department_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "department_id"], ["departments.organization_id", "departments.id"], ondelete="RESTRICT", name="fk_courses_department_scope"),
        sa.UniqueConstraint("organization_id", "code", name="uq_courses_org_code"),
        sa.UniqueConstraint("organization_id", "id", name="uq_courses_org_id"),
        sa.CheckConstraint("status IN ('active', 'inactive', 'archived')", name="ck_courses_status"),
    )
    op.create_index("ix_courses_organization_id", "courses", ["organization_id"])
    op.create_index("ix_courses_department_id", "courses", ["department_id"])

    op.create_table(
        "course_offerings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("academic_term_id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("specialization_id", sa.Integer(), nullable=False),
        sa.Column("study_level_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), server_default=sa.text("'planned'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"], ondelete="RESTRICT", name="fk_course_offerings_branch_scope"),
        sa.ForeignKeyConstraint(["organization_id", "academic_term_id"], ["academic_terms.organization_id", "academic_terms.id"], ondelete="RESTRICT", name="fk_course_offerings_term_scope"),
        sa.ForeignKeyConstraint(["organization_id", "specialization_id"], ["specializations.organization_id", "specializations.id"], ondelete="RESTRICT", name="fk_course_offerings_specialization_scope"),
        sa.ForeignKeyConstraint(["organization_id", "specialization_id", "study_level_id"], ["study_levels.organization_id", "study_levels.specialization_id", "study_levels.id"], ondelete="RESTRICT", name="fk_course_offerings_level_scope"),
        sa.ForeignKeyConstraint(["organization_id", "course_id"], ["courses.organization_id", "courses.id"], ondelete="RESTRICT", name="fk_course_offerings_course_scope"),
        sa.UniqueConstraint("organization_id", "branch_id", "id", name="uq_course_offerings_org_branch_id"),
        sa.UniqueConstraint("organization_id", "branch_id", "academic_term_id", "id", name="uq_course_offerings_org_branch_term_id"),
        sa.UniqueConstraint("organization_id", "branch_id", "academic_term_id", "specialization_id", "study_level_id", "course_id", name="uq_course_offerings_academic_context"),
        sa.CheckConstraint("status IN ('planned', 'active', 'closed', 'cancelled')", name="ck_course_offerings_status"),
    )
    op.create_index("ix_course_offerings_organization_id", "course_offerings", ["organization_id"])
    op.create_index("ix_course_offerings_branch_id", "course_offerings", ["branch_id"])
    op.create_index("ix_course_offerings_academic_term_id", "course_offerings", ["academic_term_id"])
    op.create_index("ix_course_offerings_course_id", "course_offerings", ["course_id"])
    op.create_index("ix_course_offerings_specialization_id", "course_offerings", ["specialization_id"])

    op.create_table(
        "course_offering_groups",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("academic_term_id", sa.Integer(), nullable=False),
        sa.Column("course_offering_id", sa.Integer(), nullable=False),
        sa.Column("academic_group_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id", "branch_id", "academic_term_id", "course_offering_id"], ["course_offerings.organization_id", "course_offerings.branch_id", "course_offerings.academic_term_id", "course_offerings.id"], ondelete="RESTRICT", name="fk_course_offering_groups_offering_scope"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id", "academic_group_id"], ["academic_groups.organization_id", "academic_groups.branch_id", "academic_groups.id"], ondelete="RESTRICT", name="fk_course_offering_groups_group_scope"),
        sa.UniqueConstraint("organization_id", "branch_id", "academic_term_id", "course_offering_id", "academic_group_id", name="uq_course_offering_groups_link"),
    )
    op.create_index("ix_course_offering_groups_organization_id", "course_offering_groups", ["organization_id"])
    op.create_index("ix_course_offering_groups_branch_id", "course_offering_groups", ["branch_id"])
    op.create_index("ix_course_offering_groups_academic_term_id", "course_offering_groups", ["academic_term_id"])
    op.create_index("ix_course_offering_groups_course_offering_id", "course_offering_groups", ["course_offering_id"])
    op.create_index("ix_course_offering_groups_academic_group_id", "course_offering_groups", ["academic_group_id"])

    op.create_table(
        "student_course_enrollments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("academic_term_id", sa.Integer(), nullable=False),
        sa.Column("student_term_enrollment_id", sa.Integer(), nullable=False),
        sa.Column("course_offering_id", sa.Integer(), nullable=False),
        sa.Column("academic_group_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), server_default=sa.text("'enrolled'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id", "branch_id", "academic_term_id", "student_term_enrollment_id"], ["student_term_enrollments.organization_id", "student_term_enrollments.branch_id", "student_term_enrollments.academic_term_id", "student_term_enrollments.id"], ondelete="RESTRICT", name="fk_student_course_enrollments_term_scope"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id", "academic_term_id", "course_offering_id", "academic_group_id"], ["course_offering_groups.organization_id", "course_offering_groups.branch_id", "course_offering_groups.academic_term_id", "course_offering_groups.course_offering_id", "course_offering_groups.academic_group_id"], ondelete="RESTRICT", name="fk_student_course_enrollments_eligible_group"),
        sa.UniqueConstraint("organization_id", "branch_id", "id", name="uq_student_course_enrollments_org_branch_id"),
        sa.UniqueConstraint("organization_id", "branch_id", "student_term_enrollment_id", "course_offering_id", name="uq_student_course_enrollments_term_offering"),
        sa.CheckConstraint("status IN ('enrolled', 'withdrawn', 'completed')", name="ck_student_course_enrollments_status"),
    )
    op.create_index("ix_student_course_enrollments_organization_id", "student_course_enrollments", ["organization_id"])
    op.create_index("ix_student_course_enrollments_branch_id", "student_course_enrollments", ["branch_id"])
    op.create_index("ix_student_course_enrollments_academic_term_id", "student_course_enrollments", ["academic_term_id"])
    op.create_index("ix_student_course_enrollments_student_term_enrollment_id", "student_course_enrollments", ["student_term_enrollment_id"])
    op.create_index("ix_student_course_enrollments_course_offering_id", "student_course_enrollments", ["course_offering_id"])
    op.create_index("ix_student_course_enrollments_academic_group_id", "student_course_enrollments", ["academic_group_id"])

    op.create_table(
        "lecture_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("academic_term_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), server_default=sa.text("'scheduled'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"], ondelete="RESTRICT", name="fk_lecture_sessions_branch_scope"),
        sa.ForeignKeyConstraint(["organization_id", "academic_term_id"], ["academic_terms.organization_id", "academic_terms.id"], ondelete="RESTRICT", name="fk_lecture_sessions_term_scope"),
        sa.UniqueConstraint("organization_id", "branch_id", "id", name="uq_lecture_sessions_org_branch_id"),
        sa.UniqueConstraint("organization_id", "branch_id", "academic_term_id", "id", name="uq_lecture_sessions_org_branch_term_id"),
        sa.CheckConstraint("status IN ('scheduled', 'completed', 'cancelled')", name="ck_lecture_sessions_status"),
        sa.CheckConstraint("ends_at > starts_at", name="ck_lecture_sessions_dates"),
    )
    op.create_index("ix_lecture_sessions_organization_id", "lecture_sessions", ["organization_id"])
    op.create_index("ix_lecture_sessions_branch_id", "lecture_sessions", ["branch_id"])
    op.create_index("ix_lecture_sessions_academic_term_id", "lecture_sessions", ["academic_term_id"])

    op.create_table(
        "lecture_session_offerings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("academic_term_id", sa.Integer(), nullable=False),
        sa.Column("lecture_session_id", sa.Integer(), nullable=False),
        sa.Column("course_offering_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id", "branch_id", "academic_term_id", "lecture_session_id"], ["lecture_sessions.organization_id", "lecture_sessions.branch_id", "lecture_sessions.academic_term_id", "lecture_sessions.id"], ondelete="RESTRICT", name="fk_lecture_session_offerings_session_scope"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id", "academic_term_id", "course_offering_id"], ["course_offerings.organization_id", "course_offerings.branch_id", "course_offerings.academic_term_id", "course_offerings.id"], ondelete="RESTRICT", name="fk_lecture_session_offerings_offering_scope"),
        sa.UniqueConstraint("organization_id", "branch_id", "lecture_session_id", "course_offering_id", name="uq_lecture_session_offerings_link"),
    )
    op.create_index("ix_lecture_session_offerings_organization_id", "lecture_session_offerings", ["organization_id"])
    op.create_index("ix_lecture_session_offerings_branch_id", "lecture_session_offerings", ["branch_id"])
    op.create_index("ix_lecture_session_offerings_academic_term_id", "lecture_session_offerings", ["academic_term_id"])
    op.create_index("ix_lecture_session_offerings_lecture_session_id", "lecture_session_offerings", ["lecture_session_id"])
    op.create_index("ix_lecture_session_offerings_course_offering_id", "lecture_session_offerings", ["course_offering_id"])

    op.create_table(
        "lecture_attendance",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("academic_term_id", sa.Integer(), nullable=False),
        sa.Column("lecture_session_id", sa.Integer(), nullable=False),
        sa.Column("student_term_enrollment_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("marked_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id", "branch_id", "academic_term_id", "lecture_session_id"], ["lecture_sessions.organization_id", "lecture_sessions.branch_id", "lecture_sessions.academic_term_id", "lecture_sessions.id"], ondelete="RESTRICT", name="fk_lecture_attendance_session_scope"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id", "academic_term_id", "student_term_enrollment_id"], ["student_term_enrollments.organization_id", "student_term_enrollments.branch_id", "student_term_enrollments.academic_term_id", "student_term_enrollments.id"], ondelete="RESTRICT", name="fk_lecture_attendance_enrollment_scope"),
        sa.UniqueConstraint("organization_id", "branch_id", "lecture_session_id", "student_term_enrollment_id", name="uq_lecture_attendance_session_student"),
        sa.CheckConstraint("status IN ('present', 'late', 'excused')", name="ck_lecture_attendance_status"),
        sa.CheckConstraint("source IN ('face', 'manual', 'device')", name="ck_lecture_attendance_source"),
    )
    op.create_index("ix_lecture_attendance_organization_id", "lecture_attendance", ["organization_id"])
    op.create_index("ix_lecture_attendance_branch_id", "lecture_attendance", ["branch_id"])
    op.create_index("ix_lecture_attendance_academic_term_id", "lecture_attendance", ["academic_term_id"])
    op.create_index("ix_lecture_attendance_lecture_session_id", "lecture_attendance", ["lecture_session_id"])
    op.create_index("ix_lecture_attendance_student_term_enrollment_id", "lecture_attendance", ["student_term_enrollment_id"])


def downgrade() -> None:
    op.drop_table("lecture_attendance")
    op.drop_table("lecture_session_offerings")
    op.drop_table("lecture_sessions")
    op.drop_table("student_course_enrollments")
    op.drop_table("course_offering_groups")
    op.drop_table("course_offerings")
    op.drop_table("courses")
    op.drop_index("uq_student_term_enrollments_org_branch_term_id", table_name="student_term_enrollments")
