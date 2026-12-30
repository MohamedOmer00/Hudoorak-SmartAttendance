"""Seed fixed, least-privilege student and faculty system roles.

Revision ID: 20261230_identity_provisioning_roles
Revises: 20261230_identity_profile_links
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261230_identity_provisioning_roles"
down_revision: Union[str, Sequence[str], None] = "20261230_identity_profile_links"
branch_labels = None
depends_on = None


PERMISSIONS = (
    {
        "code": "student.profile.read",
        "name": "Read own student profile",
        "description": "Allows a student to read only the student profile linked to the authenticated account.",
    },
    {
        "code": "student.attendance.read",
        "name": "Read own attendance",
        "description": "Allows a student to read attendance records belonging to their own active enrollment.",
    },
    {
        "code": "faculty.lectures.read",
        "name": "Read assigned lectures",
        "description": "Allows faculty to read lecture sessions assigned to their linked employee profile.",
    },
    {
        "code": "faculty.lecture_sessions.open",
        "name": "Open assigned lecture sessions",
        "description": "Allows faculty to open lecture sessions assigned to their linked employee profile.",
    },
    {
        "code": "faculty.attendance.read",
        "name": "Read assigned lecture attendance",
        "description": "Allows faculty to read attendance only for their assigned lecture sessions.",
    },
)


ROLES = (
    {
        "code": "student",
        "name": "Student",
        "description": "Restricted student portal role. It cannot administer users, memberships, academic records, or roles.",
        "permissions": (
            "student.profile.read",
            "student.attendance.read",
        ),
    },
    {
        "code": "faculty",
        "name": "Faculty Member",
        "description": "Restricted faculty portal role. It cannot administer users, memberships, academic records, timetables, or roles.",
        "permissions": (
            "faculty.lectures.read",
            "faculty.lecture_sessions.open",
            "faculty.attendance.read",
        ),
    },
)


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
        sa.column("name", sa.String(length=120)),
        sa.column("description", sa.Text()),
        sa.column("is_system", sa.Boolean()),
        sa.column("is_active", sa.Boolean()),
    )
    role_permissions = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Integer()),
        sa.column("permission_id", sa.Integer()),
    )

    permission_ids: dict[str, int] = {}
    for item in PERMISSIONS:
        existing = bind.execute(
            sa.select(permissions.c.id).where(permissions.c.code == item["code"])
        ).scalar_one_or_none()
        if existing is None:
            bind.execute(permissions.insert().values(**item))
            existing = bind.execute(
                sa.select(permissions.c.id).where(permissions.c.code == item["code"])
            ).scalar_one()
        permission_ids[item["code"]] = int(existing)

    role_ids: dict[str, int] = {}
    for item in ROLES:
        existing = bind.execute(
            sa.select(
                roles.c.id,
                roles.c.is_system,
                roles.c.is_active,
            ).where(
                roles.c.code == item["code"],
                roles.c.organization_id.is_(None),
            )
        ).first()
        if existing is None:
            bind.execute(
                roles.insert().values(
                    organization_id=None,
                    code=item["code"],
                    name=item["name"],
                    description=item["description"],
                    is_system=True,
                    is_active=True,
                )
            )
            role_id = bind.execute(
                sa.select(roles.c.id).where(
                    roles.c.code == item["code"],
                    roles.c.organization_id.is_(None),
                )
            ).scalar_one()
        else:
            if not existing.is_system or not existing.is_active:
                raise RuntimeError(
                    f"Global role '{item['code']}' exists but is not an active system role."
                )
            role_id = existing.id
        role_ids[item["code"]] = int(role_id)

        for permission_code in item["permissions"]:
            permission_id = permission_ids[permission_code]
            already_linked = bind.execute(
                sa.select(role_permissions.c.role_id).where(
                    role_permissions.c.role_id == role_id,
                    role_permissions.c.permission_id == permission_id,
                )
            ).first()
            if already_linked is None:
                bind.execute(
                    role_permissions.insert().values(
                        role_id=role_id,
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

    role_ids = bind.execute(
        sa.select(roles.c.id).where(
            roles.c.organization_id.is_(None),
            roles.c.code.in_([item["code"] for item in ROLES]),
        )
    ).scalars().all()
    if role_ids:
        if bind.execute(
            sa.select(membership_roles.c.role_id)
            .where(membership_roles.c.role_id.in_(role_ids))
            .limit(1)
        ).first():
            raise RuntimeError(
                "Cannot remove student/faculty system roles while accounts are assigned to them."
            )
        bind.execute(
            role_permissions.delete().where(role_permissions.c.role_id.in_(role_ids))
        )
        bind.execute(roles.delete().where(roles.c.id.in_(role_ids)))

    permission_ids = bind.execute(
        sa.select(permissions.c.id).where(
            permissions.c.code.in_([item["code"] for item in PERMISSIONS])
        )
    ).scalars().all()
    if permission_ids:
        remaining_links = bind.execute(
            sa.select(role_permissions.c.permission_id)
            .where(role_permissions.c.permission_id.in_(permission_ids))
            .limit(1)
        ).first()
        if remaining_links:
            raise RuntimeError(
                "Cannot remove student/faculty permissions while another role references them."
            )
        bind.execute(
            permissions.delete().where(permissions.c.id.in_(permission_ids))
        )
