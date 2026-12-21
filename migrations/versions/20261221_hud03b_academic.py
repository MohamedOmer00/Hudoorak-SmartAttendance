"""Create the unified academic hierarchy and term enrollments.

Revision ID: 20261221_hud03b_academic
Revises: 20261221_hud03a_accounts
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "20261221_hud03b_academic"
down_revision: Union[str, Sequence[str], None] = "20261221_hud03a_accounts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "faculties",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("status", sa.String(20), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("organization_id", "code", name="uq_faculties_org_code"),
        sa.UniqueConstraint("organization_id", "id", name="uq_faculties_org_id_id"),
        sa.CheckConstraint("status IN ('active', 'inactive')", name="ck_faculties_status"),
    )
    op.create_index("ix_faculties_organization_id", "faculties", ["organization_id"])

    op.create_table(
        "departments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("faculty_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("status", sa.String(20), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "faculty_id"], ["faculties.organization_id", "faculties.id"], ondelete="RESTRICT", name="fk_departments_faculty_scope"),
        sa.UniqueConstraint("organization_id", "code", name="uq_departments_org_code"),
        sa.UniqueConstraint("organization_id", "faculty_id", "id", name="uq_departments_org_faculty_id"),
        sa.CheckConstraint("status IN ('active', 'inactive')", name="ck_departments_status"),
    )
    op.create_index("ix_departments_organization_id", "departments", ["organization_id"])

    op.create_table(
        "specializations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("department_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("status", sa.String(20), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "department_id"], ["departments.organization_id", "departments.id"], ondelete="RESTRICT", name="fk_specializations_department_scope"),
        sa.UniqueConstraint("organization_id", "code", name="uq_specializations_org_code"),
        sa.UniqueConstraint("organization_id", "department_id", "id", name="uq_specializations_org_department_id"),
        sa.CheckConstraint("status IN ('active', 'inactive')", name="ck_specializations_status"),
    )
    op.create_index("ix_specializations_organization_id", "specializations", ["organization_id"])

    op.create_table(
        "academic_years",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(30), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("status", sa.String(20), server_default=sa.text("'planned'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("organization_id", "code", name="uq_academic_years_org_code"),
        sa.UniqueConstraint("organization_id", "id", name="uq_academic_years_org_id"),
        sa.CheckConstraint("status IN ('planned', 'active', 'frozen', 'completed')", name="ck_academic_years_status"),
        sa.CheckConstraint("ends_on > starts_on", name="ck_academic_years_dates"),
    )
    op.create_index("ix_academic_years_organization_id", "academic_years", ["organization_id"])

    op.create_table(
        "academic_terms",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("academic_year_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(30), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("status", sa.String(20), server_default=sa.text("'planned'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "academic_year_id"], ["academic_years.organization_id", "academic_years.id"], ondelete="RESTRICT", name="fk_academic_terms_year_scope"),
        sa.UniqueConstraint("academic_year_id", "code", name="uq_academic_terms_year_code"),
        sa.UniqueConstraint("organization_id", "academic_year_id", "id", name="uq_academic_terms_org_year_id"),
        sa.CheckConstraint("status IN ('planned', 'active', 'frozen', 'completed')", name="ck_academic_terms_status"),
        sa.CheckConstraint("ends_on > starts_on", name="ck_academic_terms_dates"),
    )
    op.create_index("ix_academic_terms_organization_id", "academic_terms", ["organization_id"])

    op.create_table(
        "study_levels",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("specialization_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(30), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "specialization_id"], ["specializations.organization_id", "specializations.id"], ondelete="RESTRICT", name="fk_study_levels_specialization_scope"),
        sa.UniqueConstraint("organization_id", "specialization_id", "code", name="uq_study_levels_specialization_code"),
        sa.UniqueConstraint("organization_id", "specialization_id", "id", name="uq_study_levels_org_specialization_id"),
        sa.CheckConstraint("status IN ('active', 'inactive')", name="ck_study_levels_status"),
        sa.CheckConstraint("sequence_no > 0", name="ck_study_levels_sequence"),
    )
    op.create_index("ix_study_levels_organization_id", "study_levels", ["organization_id"])

    op.create_table(
        "academic_groups",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("academic_year_id", sa.Integer(), nullable=False),
        sa.Column("specialization_id", sa.Integer(), nullable=False),
        sa.Column("study_level_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("status", sa.String(20), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"], ondelete="RESTRICT", name="fk_academic_groups_branch_scope"),
        sa.ForeignKeyConstraint(["organization_id", "academic_year_id"], ["academic_years.organization_id", "academic_years.id"], ondelete="RESTRICT", name="fk_academic_groups_year_scope"),
        sa.ForeignKeyConstraint(["organization_id", "specialization_id"], ["specializations.organization_id", "specializations.id"], ondelete="RESTRICT", name="fk_academic_groups_specialization_scope"),
        sa.ForeignKeyConstraint(["organization_id", "specialization_id", "study_level_id"], ["study_levels.organization_id", "study_levels.specialization_id", "study_levels.id"], ondelete="RESTRICT", name="fk_academic_groups_level_scope"),
        sa.UniqueConstraint("organization_id", "branch_id", "academic_year_id", "specialization_id", "study_level_id", "code", name="uq_academic_groups_context_code"),
        sa.UniqueConstraint("organization_id", "branch_id", "id", name="uq_academic_groups_org_branch_id"),
        sa.CheckConstraint("status IN ('active', 'inactive', 'archived')", name="ck_academic_groups_status"),
    )
    op.create_index("ix_academic_groups_organization_id", "academic_groups", ["organization_id"])
    op.create_index("ix_academic_groups_branch_id", "academic_groups", ["branch_id"])

    op.create_table(
        "student_term_enrollments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("academic_term_id", sa.Integer(), nullable=False),
        sa.Column("academic_group_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), server_default=sa.text("'enrolled'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id", "student_id"], ["students.organization_id", "students.branch_id", "students.id"], ondelete="RESTRICT", name="fk_student_term_enrollments_student_scope"),
        sa.ForeignKeyConstraint(["organization_id", "academic_term_id"], ["academic_terms.organization_id", "academic_terms.id"], ondelete="RESTRICT", name="fk_student_term_enrollments_term_scope"),
        sa.ForeignKeyConstraint(["organization_id", "branch_id", "academic_group_id"], ["academic_groups.organization_id", "academic_groups.branch_id", "academic_groups.id"], ondelete="RESTRICT", name="fk_student_term_enrollments_group_scope"),
        sa.UniqueConstraint("organization_id", "student_id", "academic_term_id", name="uq_student_term_enrollments_student_term"),
        sa.CheckConstraint("status IN ('enrolled', 'frozen', 'withdrawn', 'completed')", name="ck_student_term_enrollments_status"),
    )
    op.create_index("ix_student_term_enrollments_organization_id", "student_term_enrollments", ["organization_id"])
    op.create_index("ix_student_term_enrollments_branch_id", "student_term_enrollments", ["branch_id"])
    op.create_index("ix_student_term_enrollments_student_id", "student_term_enrollments", ["student_id"])
    op.create_index("ix_student_term_enrollments_academic_term_id", "student_term_enrollments", ["academic_term_id"])


def downgrade() -> None:
    op.drop_table("student_term_enrollments")
    op.drop_table("academic_groups")
    op.drop_table("study_levels")
    op.drop_table("academic_terms")
    op.drop_table("academic_years")
    op.drop_table("specializations")
    op.drop_table("departments")
    op.drop_table("faculties")
