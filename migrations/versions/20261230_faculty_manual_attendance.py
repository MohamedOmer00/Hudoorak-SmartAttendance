"""Add a dedicated permission for faculty to record manual attendance."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261230_faculty_manual_attendance"
down_revision: Union[str, Sequence[str], None] = "20261230_faculty_close_permission"
branch_labels = None
depends_on = None


PERMISSION_CODE = "faculty.attendance.manual"


def upgrade() -> None:
    bind = op.get_bind()
    permissions = sa.table(
        "permissions",
        sa.column("id", sa.Integer()),
        sa.column("code", sa.String(length=120)),
        sa.column("name", sa.String(length=150)),
        sa.column("description", sa.Text()),
    )
    roles = sa.table(
        "roles",
        sa.column("id", sa.Integer()),
        sa.column("organization_id", sa.Integer()),
        sa.column("code", sa.String(length=80)),
        sa.column("is_system", sa.Boolean()),
        sa.column("is_active", sa.Boolean()),
    )
    role_permissions = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Integer()),
        sa.column("permission_id", sa.Integer()),
    )

    permission_id = bind.execute(
        sa.select(permissions.c.id).where(permissions.c.code == PERMISSION_CODE)
    ).scalar_one_or_none()
    if permission_id is None:
        bind.execute(
            permissions.insert().values(
                code=PERMISSION_CODE,
                name="Record manual attendance for assigned lectures",
                description=(
                    "Allows faculty to record present, late, or excused attendance "
                    "for students enrolled in their own open lecture sessions."
                ),
            )
        )
        permission_id = bind.execute(
            sa.select(permissions.c.id).where(permissions.c.code == PERMISSION_CODE)
        ).scalar_one()

    faculty_role = bind.execute(
        sa.select(roles.c.id, roles.c.is_system, roles.c.is_active).where(
            roles.c.code == "faculty",
            roles.c.organization_id.is_(None),
        )
    ).first()
    if faculty_role is None or not faculty_role.is_system or not faculty_role.is_active:
        raise RuntimeError(
            "The active global faculty system role must exist before manual attendance is enabled."
        )

    linked = bind.execute(
        sa.select(role_permissions.c.role_id).where(
            role_permissions.c.role_id == faculty_role.id,
            role_permissions.c.permission_id == permission_id,
        )
    ).first()
    if linked is None:
        bind.execute(
            role_permissions.insert().values(
                role_id=faculty_role.id,
                permission_id=permission_id,
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    permissions = sa.table(
        "permissions",
        sa.column("id", sa.Integer()),
        sa.column("code", sa.String(length=120)),
    )
    roles = sa.table(
        "roles",
        sa.column("id", sa.Integer()),
        sa.column("organization_id", sa.Integer()),
        sa.column("code", sa.String(length=80)),
    )
    role_permissions = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Integer()),
        sa.column("permission_id", sa.Integer()),
    )
    membership_roles = sa.table(
        "membership_roles",
        sa.column("role_id", sa.Integer()),
    )

    faculty_role_id = bind.execute(
        sa.select(roles.c.id).where(
            roles.c.code == "faculty",
            roles.c.organization_id.is_(None),
        )
    ).scalar_one_or_none()
    if faculty_role_id is not None and bind.execute(
        sa.select(membership_roles.c.role_id)
        .where(membership_roles.c.role_id == faculty_role_id)
        .limit(1)
    ).first():
        raise RuntimeError(
            "Cannot remove the manual attendance permission while faculty accounts are assigned this role."
        )

    permission_id = bind.execute(
        sa.select(permissions.c.id).where(permissions.c.code == PERMISSION_CODE)
    ).scalar_one_or_none()
    if permission_id is None:
        return

    if faculty_role_id is not None:
        bind.execute(
            role_permissions.delete().where(
                role_permissions.c.role_id == faculty_role_id,
                role_permissions.c.permission_id == permission_id,
            )
        )

    still_referenced = bind.execute(
        sa.select(role_permissions.c.permission_id)
        .where(role_permissions.c.permission_id == permission_id)
        .limit(1)
    ).first()
    if still_referenced is None:
        bind.execute(
            permissions.delete().where(permissions.c.id == permission_id)
        )
