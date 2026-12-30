"""Link login accounts to student and employee profiles.

Revision ID: 20261230_identity_profile_links
Revises: 20261224_hud04_permissions
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261230_identity_profile_links"
down_revision: Union[str, Sequence[str], None] = "20261224_hud04_permissions"
branch_labels = None
depends_on = None


def _add_user_link_column(table_name: str, constraint_name: str) -> None:
    bind = op.get_bind()

    if bind.dialect.name == "sqlite":
        # SQLite can add a nullable REFERENCES column in-place. Avoid batch
        # table recreation because other academic/biometric tables reference
        # these profile tables and may already contain real historical rows.
        op.execute(
            f'ALTER TABLE "{table_name}" '
            'ADD COLUMN "user_id" INTEGER '
            'REFERENCES "users" ("id") ON DELETE RESTRICT'
        )
        return

    op.add_column(
        table_name,
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey(
                "users.id",
                name=constraint_name,
                ondelete="RESTRICT",
            ),
            nullable=True,
        ),
    )


def upgrade() -> None:
    # Nullable links preserve all profiles that existed before login accounts.
    # Profile-to-account assignment is performed later through an authorized API.
    _add_user_link_column("students", "fk_students_user")
    op.create_index(
        "uq_students_org_user",
        "students",
        ["organization_id", "user_id"],
        unique=True,
    )
    op.create_index(
        "ix_students_user_id",
        "students",
        ["user_id"],
        unique=False,
    )

    _add_user_link_column("employees", "fk_employees_user")
    op.create_index(
        "uq_employees_branch_user",
        "employees",
        ["organization_id", "branch_id", "user_id"],
        unique=True,
    )
    op.create_index(
        "ix_employees_user_id",
        "employees",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.execute(
        sa.text("SELECT 1 FROM students WHERE user_id IS NOT NULL LIMIT 1")
    ).first():
        raise RuntimeError(
            "Cannot remove student account links while linked student profiles exist."
        )
    if bind.execute(
        sa.text("SELECT 1 FROM employees WHERE user_id IS NOT NULL LIMIT 1")
    ).first():
        raise RuntimeError(
            "Cannot remove employee account links while linked employee profiles exist."
        )

    op.drop_index("ix_employees_user_id", table_name="employees")
    op.drop_index("uq_employees_branch_user", table_name="employees")
    op.drop_index("ix_students_user_id", table_name="students")
    op.drop_index("uq_students_org_user", table_name="students")

    if bind.dialect.name == "sqlite":
        version = tuple(
            int(part) for part in bind.exec_driver_sql("SELECT sqlite_version()").scalar_one().split(".")[:3]
        )
        if version < (3, 35, 0):
            raise RuntimeError(
                "SQLite 3.35.0 or newer is required to safely downgrade profile-link columns."
            )
        op.execute('ALTER TABLE "employees" DROP COLUMN "user_id"')
        op.execute('ALTER TABLE "students" DROP COLUMN "user_id"')
    else:
        op.drop_column("employees", "user_id")
        op.drop_column("students", "user_id")
