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


def upgrade() -> None:
    # Keep the new links nullable so all existing institutional profiles remain valid.
    op.add_column(
        "students",
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey(
                "users.id",
                name="fk_students_user",
                ondelete="RESTRICT",
            ),
            nullable=True,
        ),
    )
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

    op.add_column(
        "employees",
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey(
                "users.id",
                name="fk_employees_user",
                ondelete="RESTRICT",
            ),
            nullable=True,
        ),
    )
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
    if bind.execute(sa.text("SELECT 1 FROM students WHERE user_id IS NOT NULL LIMIT 1")).first():
        raise RuntimeError(
            "Cannot remove student account links while linked student profiles exist."
        )
    if bind.execute(sa.text("SELECT 1 FROM employees WHERE user_id IS NOT NULL LIMIT 1")).first():
        raise RuntimeError(
            "Cannot remove employee account links while linked employee profiles exist."
        )

    op.drop_index("ix_employees_user_id", table_name="employees")
    op.drop_index("uq_employees_branch_user", table_name="employees")
    op.drop_column("employees", "user_id")

    op.drop_index("ix_students_user_id", table_name="students")
    op.drop_index("uq_students_org_user", table_name="students")
    op.drop_column("students", "user_id")
