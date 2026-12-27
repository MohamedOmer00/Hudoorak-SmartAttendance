"""Add stable academic stages and map terms/levels to their stage.

Revision ID: 20261226_hud05_academic_stages
Revises: 20261224_hud04_permissions

Legacy terms and levels remain nullable until an administrator maps them.
The pilot seed endpoint creates fully mapped records idempotently.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261226_hud05_academic_stages"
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
        sa.Column("name", sa.String(120), nullable=False),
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
        sa.UniqueConstraint("organization_id", "id", name="uq_academic_stages_org_id"),
        sa.CheckConstraint("status IN ('active', 'inactive')", name="ck_academic_stages_status"),
        sa.CheckConstraint("sequence_no > 0", name="ck_academic_stages_sequence"),
    )
    op.create_index("ix_academic_stages_organization_id", "academic_stages", ["organization_id"])
    op.create_index("ix_academic_stages_department_id", "academic_stages", ["department_id"])

    with op.batch_alter_table("academic_terms") as batch:
        batch.drop_constraint("uq_academic_terms_year_code", type_="unique")
        batch.add_column(sa.Column("academic_stage_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_academic_terms_stage_scope",
            "academic_stages",
            ["organization_id", "academic_stage_id"],
            ["organization_id", "id"],
            ondelete="RESTRICT",
        )
        batch.create_unique_constraint(
            "uq_academic_terms_year_stage_code",
            ["organization_id", "academic_year_id", "academic_stage_id", "code"],
        )
        batch.create_index("ix_academic_terms_academic_stage_id", ["academic_stage_id"])

    with op.batch_alter_table("study_levels") as batch:
        batch.add_column(sa.Column("academic_stage_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_study_levels_stage_scope",
            "academic_stages",
            ["organization_id", "academic_stage_id"],
            ["organization_id", "id"],
            ondelete="RESTRICT",
        )
        batch.create_unique_constraint(
            "uq_study_levels_specialization_stage",
            ["organization_id", "specialization_id", "academic_stage_id"],
        )
        batch.create_index("ix_study_levels_academic_stage_id", ["academic_stage_id"])


def downgrade() -> None:
    with op.batch_alter_table("study_levels") as batch:
        batch.drop_index("ix_study_levels_academic_stage_id")
        batch.drop_constraint("uq_study_levels_specialization_stage", type_="unique")
        batch.drop_constraint("fk_study_levels_stage_scope", type_="foreignkey")
        batch.drop_column("academic_stage_id")

    with op.batch_alter_table("academic_terms") as batch:
        batch.drop_index("ix_academic_terms_academic_stage_id")
        batch.drop_constraint("uq_academic_terms_year_stage_code", type_="unique")
        batch.drop_constraint("fk_academic_terms_stage_scope", type_="foreignkey")
        batch.drop_column("academic_stage_id")
        batch.create_unique_constraint(
            "uq_academic_terms_year_code",
            ["academic_year_id", "code"],
        )

    op.drop_index("ix_academic_stages_department_id", table_name="academic_stages")
    op.drop_index("ix_academic_stages_organization_id", table_name="academic_stages")
    op.drop_table("academic_stages")
