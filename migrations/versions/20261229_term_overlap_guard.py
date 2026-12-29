"""Prevent overlapping inclusive date ranges between semesters in the same shared stage.

Revision ID: 20261229_term_overlap_guard
Revises: 20261231_course_enrollment_freeze
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261229_term_overlap_guard"
down_revision: Union[str, Sequence[str], None] = "20261231_course_enrollment_freeze"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    terms = sa.table(
        "academic_terms",
        sa.column("id", sa.Integer()),
        sa.column("organization_id", sa.Integer()),
        sa.column("academic_year_id", sa.Integer()),
        sa.column("academic_stage_id", sa.Integer()),
        sa.column("starts_on", sa.Date()),
        sa.column("ends_on", sa.Date()),
    )
    other = terms.alias("other_term")
    overlap = sa.and_(
        terms.c.organization_id == other.c.organization_id,
        terms.c.academic_year_id == other.c.academic_year_id,
        terms.c.academic_stage_id == other.c.academic_stage_id,
        terms.c.id < other.c.id,
        terms.c.starts_on <= other.c.ends_on,
        terms.c.ends_on >= other.c.starts_on,
    )
    conflict = bind.execute(
        sa.select(terms.c.id, other.c.id).select_from(terms.join(other, overlap)).limit(1)
    ).first()
    if conflict:
        raise RuntimeError(
            "Cannot install the semester overlap guard: existing academic terms overlap "
            f"within the same year and shared stage (term ids {conflict[0]} and {conflict[1]}). "
            "Resolve the date conflict before retrying."
        )

    if bind.dialect.name == "postgresql":
        op.execute("""
            CREATE OR REPLACE FUNCTION hudoorak_prevent_academic_term_overlap()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                -- Serialize writes within an organization and shared stage so concurrent
                -- inserts/updates cannot both pass the overlap check.
                PERFORM pg_advisory_xact_lock(NEW.organization_id, NEW.academic_stage_id);

                IF EXISTS (
                    SELECT 1
                    FROM academic_terms existing
                    WHERE existing.organization_id = NEW.organization_id
                      AND existing.academic_year_id = NEW.academic_year_id
                      AND existing.academic_stage_id = NEW.academic_stage_id
                      AND existing.id <> NEW.id
                      AND existing.starts_on <= NEW.ends_on
                      AND existing.ends_on >= NEW.starts_on
                ) THEN
                    RAISE EXCEPTION 'academic term date overlap within the same year and shared stage'
                        USING ERRCODE = '23P01';
                END IF;
                RETURN NEW;
            END;
            $$;
        """)
        op.execute("""
            CREATE TRIGGER trg_academic_terms_no_overlap
            BEFORE INSERT OR UPDATE OF organization_id, academic_year_id, academic_stage_id, starts_on, ends_on
            ON academic_terms
            FOR EACH ROW
            EXECUTE FUNCTION hudoorak_prevent_academic_term_overlap();
        """)
    elif bind.dialect.name == "sqlite":
        op.execute("""
            CREATE TRIGGER trg_academic_terms_no_overlap_insert
            BEFORE INSERT ON academic_terms
            FOR EACH ROW
            WHEN EXISTS (
                SELECT 1 FROM academic_terms existing
                WHERE existing.organization_id = NEW.organization_id
                  AND existing.academic_year_id = NEW.academic_year_id
                  AND existing.academic_stage_id = NEW.academic_stage_id
                  AND existing.starts_on <= NEW.ends_on
                  AND existing.ends_on >= NEW.starts_on
            )
            BEGIN
                SELECT RAISE(ABORT, 'academic term date overlap within the same year and shared stage');
            END;
        """)
        op.execute("""
            CREATE TRIGGER trg_academic_terms_no_overlap_update
            BEFORE UPDATE OF organization_id, academic_year_id, academic_stage_id, starts_on, ends_on
            ON academic_terms
            FOR EACH ROW
            WHEN EXISTS (
                SELECT 1 FROM academic_terms existing
                WHERE existing.organization_id = NEW.organization_id
                  AND existing.academic_year_id = NEW.academic_year_id
                  AND existing.academic_stage_id = NEW.academic_stage_id
                  AND existing.id <> NEW.id
                  AND existing.starts_on <= NEW.ends_on
                  AND existing.ends_on >= NEW.starts_on
            )
            BEGIN
                SELECT RAISE(ABORT, 'academic term date overlap within the same year and shared stage');
            END;
        """)
    else:
        raise RuntimeError(
            f"Unsupported database dialect for academic term overlap protection: {bind.dialect.name}"
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_academic_terms_no_overlap ON academic_terms")
        op.execute("DROP FUNCTION IF EXISTS hudoorak_prevent_academic_term_overlap()")
    elif bind.dialect.name == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_academic_terms_no_overlap_insert")
        op.execute("DROP TRIGGER IF EXISTS trg_academic_terms_no_overlap_update")
