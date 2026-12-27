"""Introduce department-scoped academic stages without guessing historical mappings.

Revision ID: 20261227_hud05a_academic_stages
Revises: 20261224_hud04_permissions
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261227_hud05a_academic_stages"
down_revision: Union[str, Sequence[str], None] = "20261224_hud04_permissions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "academic_stages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("department_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "department_id"],
            ["departments.organization_id", "departments.id"],
            ondelete="RESTRICT",
            name="fk_academic_stages_department_scope",
        ),
        sa.UniqueConstraint("organization_id", "department_id", "code", name="uq_academic_stages_department_code"),
        sa.UniqueConstraint("organization_id", "department_id", "sequence_no", name="uq_academic_stages_department_sequence"),
        sa.UniqueConstraint("organization_id", "department_id", "id", name="uq_academic_stages_department_id"),
        sa.UniqueConstraint("organization_id", "id", name="uq_academic_stages_org_id"),
        sa.CheckConstraint("sequence_no > 0", name="ck_academic_stages_sequence"),
        sa.CheckConstraint("status IN ('active', 'inactive')", name="ck_academic_stages_status"),
    )
    op.create_index("ix_academic_stages_organization_id", "academic_stages", ["organization_id"])
    op.create_index("ix_academic_stages_department_id", "academic_stages", ["department_id"])

    # Nullable expansion is deliberate: historical rows remain unmapped until
    # an administrator supplies an explicit, verified stage mapping.
    with op.batch_alter_table("academic_terms") as batch:
        batch.drop_constraint("uq_academic_terms_year_code", type_="unique")
        batch.add_column(sa.Column("academic_stage_id", sa.Integer(), nullable=True))
        batch.create_unique_constraint("uq_academic_terms_org_year_stage_id", ["organization_id", "academic_year_id", "academic_stage_id", "id"])
        batch.create_foreign_key(
            "fk_academic_terms_stage_scope",
            "academic_stages",
            ["organization_id", "academic_stage_id"],
            ["organization_id", "id"],
            ondelete="RESTRICT",
        )
        batch.create_index("ix_academic_terms_academic_stage_id", ["academic_stage_id"])

    op.create_index(
        "uq_academic_terms_year_stage_code", "academic_terms",
        ["academic_year_id", "academic_stage_id", "code"], unique=True,
        postgresql_where=sa.text("academic_stage_id IS NOT NULL"),
        sqlite_where=sa.text("academic_stage_id IS NOT NULL"),
    )
    op.create_index(
        "uq_academic_terms_legacy_year_code", "academic_terms",
        ["academic_year_id", "code"], unique=True,
        postgresql_where=sa.text("academic_stage_id IS NULL"),
        sqlite_where=sa.text("academic_stage_id IS NULL"),
    )

    with op.batch_alter_table("specializations") as batch:
        batch.create_unique_constraint(
            "uq_specializations_org_department_id",
            ["organization_id", "department_id", "id"],
        )

    with op.batch_alter_table("study_levels") as batch:
        batch.add_column(sa.Column("department_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("academic_stage_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_study_levels_department_specialization_scope",
            "specializations",
            ["organization_id", "department_id", "specialization_id"],
            ["organization_id", "department_id", "id"],
            ondelete="RESTRICT",
        )
        batch.create_foreign_key(
            "fk_study_levels_department_stage_scope",
            "academic_stages",
            ["organization_id", "department_id", "academic_stage_id"],
            ["organization_id", "department_id", "id"],
            ondelete="RESTRICT",
        )
        batch.create_foreign_key(
            "fk_study_levels_stage_scope",
            "academic_stages",
            ["organization_id", "academic_stage_id"],
            ["organization_id", "id"],
            ondelete="RESTRICT",
        )
        batch.create_unique_constraint(
            "uq_study_levels_org_spec_stage_id",
            ["organization_id", "specialization_id", "academic_stage_id", "id"],
        )
        batch.create_unique_constraint(
            "uq_study_levels_specialization_stage",
            ["organization_id", "specialization_id", "academic_stage_id"],
        )
        batch.create_index("ix_study_levels_department_id", ["department_id"])
        batch.create_index("ix_study_levels_academic_stage_id", ["academic_stage_id"])

    with op.batch_alter_table("academic_groups") as batch:
        batch.add_column(sa.Column("academic_stage_id", sa.Integer(), nullable=True))
        batch.create_unique_constraint(
            "uq_academic_groups_org_branch_stage_id",
            ["organization_id", "branch_id", "academic_stage_id", "id"],
        )
        batch.create_unique_constraint(
            "uq_academic_groups_org_branch_year_stage_id",
            ["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "id"],
        )
        batch.create_foreign_key(
            "fk_academic_groups_stage_scope",
            "academic_stages",
            ["organization_id", "academic_stage_id"],
            ["organization_id", "id"],
            ondelete="RESTRICT",
        )
        batch.create_foreign_key(
            "fk_academic_groups_level_stage_scope",
            "study_levels",
            ["organization_id", "specialization_id", "academic_stage_id", "study_level_id"],
            ["organization_id", "specialization_id", "academic_stage_id", "id"],
            ondelete="RESTRICT",
        )
        batch.create_index("ix_academic_groups_academic_stage_id", ["academic_stage_id"])

    with op.batch_alter_table("student_term_enrollments") as batch:
        batch.add_column(sa.Column("academic_year_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("academic_stage_id", sa.Integer(), nullable=True))
        batch.create_unique_constraint(
            "uq_student_term_enrollments_year_stage_scope",
            ["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "id"],
        )
        batch.create_unique_constraint(
            "uq_student_term_enrollments_year_stage_term_scope",
            ["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_term_id", "id"],
        )
        batch.create_foreign_key(
            "fk_student_term_enrollments_term_stage_scope",
            "academic_terms",
            ["organization_id", "academic_year_id", "academic_stage_id", "academic_term_id"],
            ["organization_id", "academic_year_id", "academic_stage_id", "id"],
            ondelete="RESTRICT",
        )
        batch.create_foreign_key(
            "fk_student_term_enrollments_group_year_stage_scope",
            "academic_groups",
            ["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_group_id"],
            ["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "id"],
            ondelete="RESTRICT",
        )
        batch.create_index("ix_student_term_enrollments_academic_year_id", ["academic_year_id"])
        batch.create_index("ix_student_term_enrollments_academic_stage_id", ["academic_stage_id"])

    with op.batch_alter_table("course_offerings") as batch:
        batch.add_column(sa.Column("academic_year_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("academic_stage_id", sa.Integer(), nullable=True))
        batch.create_unique_constraint(
            "uq_course_offerings_stage_scope",
            ["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_term_id", "id"],
        )
        batch.create_foreign_key(
            "fk_course_offerings_term_stage_scope",
            "academic_terms",
            ["organization_id", "academic_year_id", "academic_stage_id", "academic_term_id"],
            ["organization_id", "academic_year_id", "academic_stage_id", "id"],
            ondelete="RESTRICT",
        )
        batch.create_foreign_key(
            "fk_course_offerings_level_stage_scope",
            "study_levels",
            ["organization_id", "specialization_id", "academic_stage_id", "study_level_id"],
            ["organization_id", "specialization_id", "academic_stage_id", "id"],
            ondelete="RESTRICT",
        )
        batch.create_index("ix_course_offerings_academic_year_id", ["academic_year_id"])
        batch.create_index("ix_course_offerings_academic_stage_id", ["academic_stage_id"])

    with op.batch_alter_table("course_offering_groups") as batch:
        batch.add_column(sa.Column("academic_year_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("academic_stage_id", sa.Integer(), nullable=True))
        batch.create_unique_constraint(
            "uq_course_offering_groups_stage_link",
            ["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_term_id", "course_offering_id", "academic_group_id"],
        )
        batch.create_foreign_key(
            "fk_course_offering_groups_offering_stage_scope",
            "course_offerings",
            ["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_term_id", "course_offering_id"],
            ["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_term_id", "id"],
            ondelete="RESTRICT",
        )
        batch.create_foreign_key(
            "fk_course_offering_groups_group_year_stage_scope",
            "academic_groups",
            ["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_group_id"],
            ["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "id"],
            ondelete="RESTRICT",
        )
        batch.create_index("ix_course_offering_groups_academic_year_id", ["academic_year_id"])
        batch.create_index("ix_course_offering_groups_academic_stage_id", ["academic_stage_id"])

    with op.batch_alter_table("student_course_enrollments") as batch:
        batch.drop_constraint("uq_student_course_enrollments_term_offering", type_="unique")
        batch.add_column(sa.Column("academic_year_id", sa.Integer(), nullable=True))
        batch.create_unique_constraint(
            "uq_student_course_enrollments_term_offering_group",
            ["organization_id", "branch_id", "student_term_enrollment_id", "course_offering_id", "academic_group_id"],
        )
        batch.add_column(sa.Column("academic_stage_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_student_course_enrollments_term_stage_scope",
            "student_term_enrollments",
            ["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_term_id", "student_term_enrollment_id"],
            ["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_term_id", "id"],
            ondelete="RESTRICT",
        )
        batch.create_foreign_key(
            "fk_student_course_enrollments_eligible_stage_group",
            "course_offering_groups",
            ["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_term_id", "course_offering_id", "academic_group_id"],
            ["organization_id", "branch_id", "academic_year_id", "academic_stage_id", "academic_term_id", "course_offering_id", "academic_group_id"],
            ondelete="RESTRICT",
        )
        batch.create_index("ix_student_course_enrollments_academic_year_id", ["academic_year_id"])
        batch.create_index("ix_student_course_enrollments_academic_stage_id", ["academic_stage_id"])


def downgrade() -> None:
    # A transfer can now preserve one course-enrolment row per group. The old
    # schema's narrower unique key cannot represent that history; refuse a
    # destructive downgrade rather than deleting or merging those records.
    duplicate_transfer_history = op.get_bind().execute(sa.text("""
        SELECT organization_id, branch_id, student_term_enrollment_id, course_offering_id
        FROM student_course_enrollments
        GROUP BY organization_id, branch_id, student_term_enrollment_id, course_offering_id
        HAVING COUNT(*) > 1
        LIMIT 1
    """)).first()
    if duplicate_transfer_history is not None:
        raise RuntimeError(
            "Cannot downgrade academic stages: student course-enrolment group-transfer history "
            "contains multiple rows for the same term enrolment and offering."
        )

    with op.batch_alter_table("student_course_enrollments") as batch:
        batch.drop_index("ix_student_course_enrollments_academic_stage_id")
        batch.drop_index("ix_student_course_enrollments_academic_year_id")
        batch.drop_constraint("fk_student_course_enrollments_eligible_stage_group", type_="foreignkey")
        batch.drop_constraint("fk_student_course_enrollments_term_stage_scope", type_="foreignkey")
        batch.drop_constraint("uq_student_course_enrollments_term_offering_group", type_="unique")
        batch.drop_column("academic_stage_id")
        batch.create_unique_constraint("uq_student_course_enrollments_term_offering", ["organization_id", "branch_id", "student_term_enrollment_id", "course_offering_id"])
        batch.drop_column("academic_year_id")

    with op.batch_alter_table("course_offering_groups") as batch:
        batch.drop_index("ix_course_offering_groups_academic_stage_id")
        batch.drop_index("ix_course_offering_groups_academic_year_id")
        batch.drop_constraint("fk_course_offering_groups_group_year_stage_scope", type_="foreignkey")
        batch.drop_constraint("fk_course_offering_groups_offering_stage_scope", type_="foreignkey")
        batch.drop_constraint("uq_course_offering_groups_stage_link", type_="unique")
        batch.drop_column("academic_stage_id")
        batch.drop_column("academic_year_id")

    with op.batch_alter_table("course_offerings") as batch:
        batch.drop_index("ix_course_offerings_academic_stage_id")
        batch.drop_index("ix_course_offerings_academic_year_id")
        batch.drop_constraint("fk_course_offerings_level_stage_scope", type_="foreignkey")
        batch.drop_constraint("fk_course_offerings_term_stage_scope", type_="foreignkey")
        batch.drop_constraint("uq_course_offerings_stage_scope", type_="unique")
        batch.drop_column("academic_stage_id")
        batch.drop_column("academic_year_id")

    with op.batch_alter_table("student_term_enrollments") as batch:
        batch.drop_index("ix_student_term_enrollments_academic_stage_id")
        batch.drop_index("ix_student_term_enrollments_academic_year_id")
        batch.drop_constraint("fk_student_term_enrollments_group_year_stage_scope", type_="foreignkey")
        batch.drop_constraint("fk_student_term_enrollments_term_stage_scope", type_="foreignkey")
        batch.drop_constraint("uq_student_term_enrollments_year_stage_term_scope", type_="unique")
        batch.drop_constraint("uq_student_term_enrollments_year_stage_scope", type_="unique")
        batch.drop_column("academic_stage_id")
        batch.drop_column("academic_year_id")

    with op.batch_alter_table("academic_groups") as batch:
        batch.drop_index("ix_academic_groups_academic_stage_id")
        batch.drop_constraint("fk_academic_groups_level_stage_scope", type_="foreignkey")
        batch.drop_constraint("fk_academic_groups_stage_scope", type_="foreignkey")
        batch.drop_constraint("uq_academic_groups_org_branch_year_stage_id", type_="unique")
        batch.drop_constraint("uq_academic_groups_org_branch_stage_id", type_="unique")
        batch.drop_column("academic_stage_id")

    op.drop_index("uq_academic_terms_legacy_year_code", table_name="academic_terms")
    op.drop_index("uq_academic_terms_year_stage_code", table_name="academic_terms")

    with op.batch_alter_table("study_levels") as batch:
        batch.drop_index("ix_study_levels_academic_stage_id")
        batch.drop_index("ix_study_levels_department_id")
        batch.drop_constraint("fk_study_levels_department_stage_scope", type_="foreignkey")
        batch.drop_constraint("fk_study_levels_department_specialization_scope", type_="foreignkey")
        batch.drop_constraint("fk_study_levels_stage_scope", type_="foreignkey")
        batch.drop_constraint("uq_study_levels_specialization_stage", type_="unique")
        batch.drop_constraint("uq_study_levels_org_spec_stage_id", type_="unique")
        batch.drop_column("department_id")
        batch.drop_column("academic_stage_id")

    with op.batch_alter_table("specializations") as batch:
        batch.drop_constraint("uq_specializations_org_department_id", type_="unique")

    with op.batch_alter_table("academic_terms") as batch:
        batch.drop_index("ix_academic_terms_academic_stage_id")
        batch.drop_constraint("fk_academic_terms_stage_scope", type_="foreignkey")
        batch.drop_constraint("uq_academic_terms_org_year_stage_id", type_="unique")
        batch.drop_column("academic_stage_id")
        batch.create_unique_constraint("uq_academic_terms_year_code", ["academic_year_id", "code"])

    op.drop_index("ix_academic_stages_department_id", table_name="academic_stages")
    op.drop_index("ix_academic_stages_organization_id", table_name="academic_stages")
    op.drop_table("academic_stages")
