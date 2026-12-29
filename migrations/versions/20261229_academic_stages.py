"""Add institution-wide academic stages and bind specialization study levels.

Revision ID: 20261229_academic_stages
Revises: 20261224_hud04_permissions
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261229_academic_stages"
down_revision: Union[str, Sequence[str], None] = "20261224_hud04_permissions"
branch_labels = None
depends_on = None


def _stage_name(sequence_no: int) -> str:
    names = {
        1: "المستوى الأول",
        2: "المستوى الثاني",
        3: "المستوى الثالث",
    }
    return names.get(sequence_no, f"المستوى {sequence_no}")


def upgrade() -> None:
    bind = op.get_bind()
    existing_levels = sa.table(
        "study_levels",
        sa.column("id", sa.Integer()),
        sa.column("organization_id", sa.Integer()),
        sa.column("specialization_id", sa.Integer()),
        sa.column("sequence_no", sa.Integer()),
    )
    duplicates = bind.execute(
        sa.select(
            existing_levels.c.organization_id,
            existing_levels.c.specialization_id,
            existing_levels.c.sequence_no,
            sa.func.count().label("level_count"),
        )
        .group_by(
            existing_levels.c.organization_id,
            existing_levels.c.specialization_id,
            existing_levels.c.sequence_no,
        )
        .having(sa.func.count() > 1)
    ).all()
    if duplicates:
        raise RuntimeError(
            "Cannot create shared academic stages: duplicate study-level sequence numbers "
            f"exist within a specialization: {duplicates!r}. Resolve these records before retrying."
        )

    op.create_table(
        "academic_stages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(30), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("organization_id", "code", name="uq_academic_stages_org_code"),
        sa.UniqueConstraint("organization_id", "id", name="uq_academic_stages_org_id"),
        sa.UniqueConstraint("organization_id", "id", "sequence_no", name="uq_academic_stages_org_id_sequence"),
        sa.UniqueConstraint("organization_id", "sequence_no", name="uq_academic_stages_org_sequence"),
        sa.CheckConstraint("status IN ('active', 'inactive')", name="ck_academic_stages_status"),
        sa.CheckConstraint("sequence_no > 0", name="ck_academic_stages_sequence"),
    )
    op.create_index("ix_academic_stages_organization_id", "academic_stages", ["organization_id"])
    op.create_index(
        "uq_study_levels_org_spec_sequence",
        "study_levels",
        ["organization_id", "specialization_id", "sequence_no"],
        unique=True,
    )
    op.create_index(
        "uq_study_levels_org_spec_id_sequence",
        "study_levels",
        ["organization_id", "specialization_id", "id", "sequence_no"],
        unique=True,
    )

    op.create_table(
        "study_level_stages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("specialization_id", sa.Integer(), nullable=False),
        sa.Column("study_level_id", sa.Integer(), nullable=False),
        sa.Column("academic_stage_id", sa.Integer(), nullable=False),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "specialization_id", "study_level_id", "sequence_no"],
            ["study_levels.organization_id", "study_levels.specialization_id", "study_levels.id", "study_levels.sequence_no"],
            ondelete="CASCADE",
            name="fk_study_level_stages_level_scope",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "academic_stage_id", "sequence_no"],
            ["academic_stages.organization_id", "academic_stages.id", "academic_stages.sequence_no"],
            ondelete="RESTRICT",
            name="fk_study_level_stages_stage_scope",
        ),
        sa.UniqueConstraint(
            "organization_id", "specialization_id", "study_level_id",
            name="uq_study_level_stages_level",
        ),
        sa.CheckConstraint("sequence_no > 0", name="ck_study_level_stages_sequence"),
    )
    op.create_index("ix_study_level_stages_organization_id", "study_level_stages", ["organization_id"])
    op.create_index("ix_study_level_stages_specialization_id", "study_level_stages", ["specialization_id"])
    op.create_index("ix_study_level_stages_study_level_id", "study_level_stages", ["study_level_id"])
    op.create_index("ix_study_level_stages_academic_stage_id", "study_level_stages", ["academic_stage_id"])

    # Backfill one shared stage per institution and sequence number. Existing
    # specialization-specific StudyLevel rows are retained and linked in place.
    bind = op.get_bind()
    levels = sa.table(
        "study_levels",
        sa.column("id", sa.Integer()),
        sa.column("organization_id", sa.Integer()),
        sa.column("specialization_id", sa.Integer()),
        sa.column("sequence_no", sa.Integer()),
    )
    stages = sa.table(
        "academic_stages",
        sa.column("id", sa.Integer()),
        sa.column("organization_id", sa.Integer()),
        sa.column("code", sa.String(30)),
        sa.column("name", sa.String(120)),
        sa.column("sequence_no", sa.Integer()),
        sa.column("status", sa.String(20)),
    )
    assignments = sa.table(
        "study_level_stages",
        sa.column("organization_id", sa.Integer()),
        sa.column("specialization_id", sa.Integer()),
        sa.column("study_level_id", sa.Integer()),
        sa.column("academic_stage_id", sa.Integer()),
        sa.column("sequence_no", sa.Integer()),
    )

    distinct_stages = bind.execute(
        sa.select(levels.c.organization_id, levels.c.sequence_no)
        .distinct()
        .order_by(levels.c.organization_id, levels.c.sequence_no)
    ).all()

    for organization_id, sequence_no in distinct_stages:
        stage_code = f"LEVEL-{sequence_no}"
        bind.execute(stages.insert().values(
            organization_id=organization_id,
            code=stage_code,
            name=_stage_name(sequence_no),
            sequence_no=sequence_no,
            status="active",
        ))
        stage_id = bind.execute(
            sa.select(stages.c.id).where(
                stages.c.organization_id == organization_id,
                stages.c.sequence_no == sequence_no,
            )
        ).scalar_one()

        existing_levels = bind.execute(
            sa.select(levels.c.id, levels.c.specialization_id).where(
                levels.c.organization_id == organization_id,
                levels.c.sequence_no == sequence_no,
            )
        ).all()
        if existing_levels:
            bind.execute(assignments.insert(), [
                {
                    "organization_id": organization_id,
                    "specialization_id": specialization_id,
                    "study_level_id": study_level_id,
                    "academic_stage_id": stage_id,
                    "sequence_no": sequence_no,
                }
                for study_level_id, specialization_id in existing_levels
            ])


def downgrade() -> None:
    op.drop_index("ix_study_level_stages_academic_stage_id", table_name="study_level_stages")
    op.drop_index("ix_study_level_stages_study_level_id", table_name="study_level_stages")
    op.drop_index("ix_study_level_stages_specialization_id", table_name="study_level_stages")
    op.drop_index("ix_study_level_stages_organization_id", table_name="study_level_stages")
    op.drop_table("study_level_stages")
    op.drop_index("uq_study_levels_org_spec_id_sequence", table_name="study_levels")
    op.drop_index("uq_study_levels_org_spec_sequence", table_name="study_levels")
    op.drop_index("ix_academic_stages_organization_id", table_name="academic_stages")
    op.drop_table("academic_stages")
