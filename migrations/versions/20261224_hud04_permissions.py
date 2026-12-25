"""Add dedicated identity and academic administration permissions.

Revision ID: 20261224_hud04_permissions
Revises: 20261221_hud03f_camera_capture_devices
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261224_hud04_permissions"
down_revision: Union[str, Sequence[str], None] = "20261221_hud03f_camera_capture_devices"
branch_labels = None
depends_on = None


NEW_PERMISSIONS = (
    {
        "code": "identity.users.manage",
        "name": "Manage user accounts",
        "description": "Create, list, activate, and deactivate user accounts.",
    },
    {
        "code": "identity.memberships.manage",
        "name": "Manage organization memberships",
        "description": "Create, list, suspend, resume, and revoke organization memberships.",
    },
    {
        "code": "academic.structure.manage",
        "name": "Manage academic structure",
        "description": "Manage faculties, departments, specializations, years, terms, levels, and groups.",
    },
    {
        "code": "academic.students.manage",
        "name": "Manage student records",
        "description": "Create, update, list, and import student records within the authorized branch.",
    },
    {
        "code": "academic.enrollments.manage",
        "name": "Manage academic term enrollments",
        "description": "Create, list, suspend, resume, transfer, and review student term enrollments.",
    },
    {
        "code": "academic.courses.manage",
        "name": "Manage course catalogue and offerings",
        "description": "Manage courses, term offerings, group links, and course enrollment views.",
    },
    {
        "code": "academic.schedule.manage",
        "name": "Manage academic schedule",
        "description": "Manage employees, rooms, lecture sessions, and course-to-session links.",
    },
    {
        "code": "academic.lecture_attendance.manual",
        "name": "Manage manual lecture attendance",
        "description": "Record and review staff-entered lecture attendance separately from gate events.",
    },
)


def upgrade() -> None:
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
    )
    role_permissions = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Integer()),
        sa.column("permission_id", sa.Integer()),
    )

    op.bulk_insert(permissions, list(NEW_PERMISSIONS))

    bind = op.get_bind()
    permission_rows = bind.execute(
        sa.select(permissions.c.code, permissions.c.id).where(
            permissions.c.code.in_([item["code"] for item in NEW_PERMISSIONS])
        )
    ).all()
    permission_ids = {code: permission_id for code, permission_id in permission_rows}

    bootstrap_role_ids = bind.execute(
        sa.select(roles.c.id).where(
            roles.c.code == "bootstrap_branch_admin",
            roles.c.organization_id.is_not(None),
            roles.c.is_system.is_(False),
        )
    ).scalars().all()

    if not bootstrap_role_ids or not permission_ids:
        return

    existing_links = set(
        bind.execute(
            sa.select(
                role_permissions.c.role_id,
                role_permissions.c.permission_id,
            ).where(
                role_permissions.c.role_id.in_(bootstrap_role_ids),
                role_permissions.c.permission_id.in_(list(permission_ids.values())),
            )
        ).all()
    )
    new_links = [
        {"role_id": role_id, "permission_id": permission_id}
        for role_id in bootstrap_role_ids
        for permission_id in permission_ids.values()
        if (role_id, permission_id) not in existing_links
    ]
    if new_links:
        op.bulk_insert(role_permissions, new_links)


def downgrade() -> None:
    permissions = sa.table(
        "permissions",
        sa.column("id", sa.Integer()),
        sa.column("code", sa.String(length=120)),
    )
    role_permissions = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Integer()),
        sa.column("permission_id", sa.Integer()),
    )
    bind = op.get_bind()
    permission_ids = bind.execute(
        sa.select(permissions.c.id).where(
            permissions.c.code.in_([item["code"] for item in NEW_PERMISSIONS])
        )
    ).scalars().all()
    if permission_ids:
        bind.execute(
            role_permissions.delete().where(
                role_permissions.c.permission_id.in_(permission_ids)
            )
        )
    bind.execute(
        permissions.delete().where(
            permissions.c.code.in_([item["code"] for item in NEW_PERMISSIONS])
        )
    )
