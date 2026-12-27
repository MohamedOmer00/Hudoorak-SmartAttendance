"""Add reviewed historical academic mapping batches and immutable row audit."""

from alembic import op
import sqlalchemy as sa


revision = "20261227_hud05c_historical_mapping"
down_revision = "20261227_hud05b_academic_integrity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "academic_historical_mapping_batches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=False),
        sa.Column("reviewed_by", sa.String(64), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("mapping_payload", sa.Text(), nullable=False),
        sa.Column("preview_payload", sa.Text(), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("mapped_rows", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "organization_id", "branch_id", "id",
            name="uq_academic_historical_mapping_batches_scope_id",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_academic_historical_mapping_batches_branch_scope",
        ),
        sa.CheckConstraint(
            "status IN ('ready', 'blocked', 'applied', 'stale')",
            name="ck_academic_historical_mapping_batches_status",
        ),
        sa.CheckConstraint(
            "reviewed_by IS NULL OR reviewed_by <> created_by",
            name="ck_academic_historical_mapping_batches_two_person",
        ),
    )
    op.create_index(
        "ix_academic_historical_mapping_batches_org_branch",
        "academic_historical_mapping_batches",
        ["organization_id", "branch_id"],
    )
    op.create_index(
        "ix_academic_historical_mapping_batches_status",
        "academic_historical_mapping_batches",
        ["status"],
    )

    op.create_table(
        "academic_historical_mapping_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("source_table", sa.String(40), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("before_values", sa.Text(), nullable=False),
        sa.Column("after_values", sa.Text(), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id", "batch_id"],
            [
                "academic_historical_mapping_batches.organization_id",
                "academic_historical_mapping_batches.branch_id",
                "academic_historical_mapping_batches.id",
            ],
            ondelete="RESTRICT",
            name="fk_academic_historical_mapping_events_batch_scope",
        ),
        sa.UniqueConstraint(
            "batch_id", "source_table", "source_id",
            name="uq_academic_historical_mapping_events_source",
        ),
        sa.CheckConstraint(
            "source_table IN ('study_levels', 'academic_terms', 'academic_groups', "
            "'student_term_enrollments', 'course_offerings', 'course_offering_groups', "
            "'student_course_enrollments')",
            name="ck_academic_historical_mapping_events_source",
        ),
    )
    op.create_index(
        "ix_academic_historical_mapping_events_batch",
        "academic_historical_mapping_events",
        ["batch_id"],
    )
    op.create_index(
        "ix_academic_historical_mapping_events_org",
        "academic_historical_mapping_events",
        ["organization_id"],
    )


def downgrade() -> None:
    event_count = op.get_bind().execute(
        sa.text("SELECT COUNT(*) FROM academic_historical_mapping_events")
    ).scalar_one()
    if event_count:
        raise RuntimeError(
            "Cannot downgrade while historical academic mapping audit events exist."
        )

    batch_count = op.get_bind().execute(
        sa.text("SELECT COUNT(*) FROM academic_historical_mapping_batches")
    ).scalar_one()
    if batch_count:
        raise RuntimeError(
            "Cannot downgrade while historical academic mapping batches exist."
        )

    op.drop_index(
        "ix_academic_historical_mapping_events_org",
        table_name="academic_historical_mapping_events",
    )
    op.drop_index(
        "ix_academic_historical_mapping_events_batch",
        table_name="academic_historical_mapping_events",
    )
    op.drop_table("academic_historical_mapping_events")
    op.drop_index(
        "ix_academic_historical_mapping_batches_status",
        table_name="academic_historical_mapping_batches",
    )
    op.drop_index(
        "ix_academic_historical_mapping_batches_org_branch",
        table_name="academic_historical_mapping_batches",
    )
    op.drop_table("academic_historical_mapping_batches")
