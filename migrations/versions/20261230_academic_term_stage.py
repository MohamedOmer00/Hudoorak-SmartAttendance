"""Bind academic terms to institution-wide shared study stages.

Revision ID: 20261230_academic_term_stage
Revises: 20261229_academic_stages
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261230_academic_term_stage"
down_revision: Union[str, Sequence[str], None] = "20261229_academic_stages"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    terms = sa.table(
        "academic_terms",
        sa.column("academic_year_id", sa.Integer()),
        sa.column("code", sa.String(30)),
    )
    existing_count = bind.execute(
        sa.select(sa.func.count()).select_from(terms)
    ).scalar_one()
    if existing_count:
        raise RuntimeError(
            "Cannot assign existing academic_terms to shared stages automatically. "
            f"Found {existing_count} existing term row(s). No schema changes were made. "
            "Map each existing term and its dependent course/enrollment records to the "
            "correct academic stage in a dedicated data migration before retrying."
        )

    # The stage cannot be inferred safely from a legacy term: it may have been
    # shared by offerings from several study levels. Require an explicit mapping
    # instead of assigning all historical terms to an arbitrary stage.
    with op.batch_alter_table("academic_terms") as batch_op:
        batch_op.drop_constraint("uq_academic_terms_year_code", type_="unique")
        batch_op.add_column(sa.Column("academic_stage_id", sa.Integer(), nullable=False))
        batch_op.create_foreign_key(
            "fk_academic_terms_stage_scope",
            "academic_stages",
            ["organization_id", "academic_stage_id"],
            ["organization_id", "id"],
            ondelete="RESTRICT",
        )
        batch_op.create_unique_constraint(
            "uq_academic_terms_year_stage_code",
            ["academic_year_id", "academic_stage_id", "code"],
        )
        batch_op.create_unique_constraint(
            "uq_academic_terms_org_year_stage_id",
            ["organization_id", "academic_year_id", "academic_stage_id", "id"],
        )

    op.create_index(
        "ix_academic_terms_academic_stage_id",
        "academic_terms",
        ["academic_stage_id"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    terms = sa.table(
        "academic_terms",
        sa.column("academic_year_id", sa.Integer()),
        sa.column("code", sa.String(30)),
    )
    duplicates = bind.execute(
        sa.select(
            terms.c.academic_year_id,
            terms.c.code,
            sa.func.count().label("term_count"),
        )
        .group_by(terms.c.academic_year_id, terms.c.code)
        .having(sa.func.count() > 1)
    ).all()
    if duplicates:
        raise RuntimeError(
            "Cannot downgrade academic term stages because term codes are repeated "
            "across stages in the same academic year: "
            f"{duplicates!r}. Resolve these records before retrying."
        )

    op.drop_index("ix_academic_terms_academic_stage_id", table_name="academic_terms")
    with op.batch_alter_table("academic_terms") as batch_op:
        batch_op.drop_constraint("uq_academic_terms_org_year_stage_id", type_="unique")
        batch_op.drop_constraint("uq_academic_terms_year_stage_code", type_="unique")
        batch_op.drop_constraint("fk_academic_terms_stage_scope", type_="foreignkey")
        batch_op.drop_column("academic_stage_id")
        batch_op.create_unique_constraint(
            "uq_academic_terms_year_code",
            ["academic_year_id", "code"],
        )
