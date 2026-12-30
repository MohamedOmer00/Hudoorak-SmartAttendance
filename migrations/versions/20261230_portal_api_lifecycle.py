"""Persist the open/close lifecycle of each actual lecture session."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261230_portal_api_lifecycle"
down_revision: Union[str, Sequence[str], None] = "20261230_identity_provisioning_roles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        columns = {
            item["name"]
            for item in sa.inspect(bind).get_columns("lecture_sessions")
        }
        if "opened_at" not in columns:
            op.execute(
                'ALTER TABLE "lecture_sessions" ADD COLUMN "opened_at" DATETIME'
            )
        if "closed_at" not in columns:
            op.execute(
                'ALTER TABLE "lecture_sessions" ADD COLUMN "closed_at" DATETIME'
            )
        return

    op.add_column(
        "lecture_sessions",
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "lecture_sessions",
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    bind = op.get_bind()
    existing = bind.execute(
        sa.text(
            "SELECT 1 FROM lecture_sessions "
            "WHERE opened_at IS NOT NULL OR closed_at IS NOT NULL LIMIT 1"
        )
    ).first()
    if existing:
        raise RuntimeError(
            "Cannot remove lecture session lifecycle timestamps after sessions have been opened or closed."
        )

    if bind.dialect.name == "sqlite":
        version = tuple(
            int(part)
            for part in bind.exec_driver_sql("SELECT sqlite_version()")
            .scalar_one()
            .split(".")[:3]
        )
        if version < (3, 35, 0):
            raise RuntimeError(
                "SQLite 3.35.0 or newer is required to safely remove lecture lifecycle columns."
            )
        op.execute('ALTER TABLE "lecture_sessions" DROP COLUMN "closed_at"')
        op.execute('ALTER TABLE "lecture_sessions" DROP COLUMN "opened_at"')
        return

    op.drop_column("lecture_sessions", "closed_at")
    op.drop_column("lecture_sessions", "opened_at")
