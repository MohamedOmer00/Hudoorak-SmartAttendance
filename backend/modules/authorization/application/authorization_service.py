from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.user import User
from backend.models.branch import Branch
from backend.models.organization import Organization
from backend.models.membership import Membership
from backend.models.membership_role import MembershipRole
from backend.models.role import Role
from backend.models.role_permission import RolePermission
from backend.models.permission import Permission


class AuthorizationError(Exception):
    """Base exception for authorization operations."""


class PermissionDeniedError(AuthorizationError):
    """Raised when a principal does not possess a required permission."""


class AuthorizationContextError(AuthorizationError):
    """Raised when the requested organization or branch context is invalid."""


def _as_utc(value: datetime) -> datetime:
    """Treat naive database datetimes as UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _is_expired(value: datetime | None, now: datetime) -> bool:
    if value is None:
        return False
    return _as_utc(value) <= now


def resolve_permissions(
    db: Session,
    user_id: int,
    organization_id: int,
    branch_id: int,
) -> frozenset[str]:
    """
    Resolve permissions for one user in one organization and branch.

    This function fails closed:
    - inactive or missing users receive no permissions;
    - inactive or missing memberships receive no permissions;
    - expired memberships and assignments are ignored;
    - revoked assignments are ignored;
    - inactive roles are ignored;
    - organization roles cannot cross organization boundaries;
    - branch-scoped roles apply only to their assigned branch.

    A global role definition may be assigned to a membership, but the
    resulting assignment remains scoped to that membership's organization.
    """

    now = datetime.now(timezone.utc)

    user = db.get(User, user_id)

    if user is None or not user.is_active:
        return frozenset()

    organization = db.get(Organization, organization_id)

    if organization is None or organization.status != "active":
        return frozenset()

    branch = db.get(Branch, branch_id)

    if (
        branch is None
        or branch.organization_id != organization_id
        or branch.status != "active"
    ):
        return frozenset()

    membership = db.scalar(
        select(Membership).where(
            Membership.user_id == user_id,
            Membership.organization_id == organization_id,
            Membership.status == "active",
        )
    )

    if membership is None:
        return frozenset()

    if _is_expired(membership.expires_at, now):
        return frozenset()

    statement = (
        select(
            Permission.code,
            MembershipRole.expires_at,
            MembershipRole.branch_id,
            Role.organization_id,
        )
        .select_from(MembershipRole)
        .join(
            Role,
            Role.id == MembershipRole.role_id,
        )
        .join(
            RolePermission,
            RolePermission.role_id == Role.id,
        )
        .join(
            Permission,
            Permission.id == RolePermission.permission_id,
        )
        .where(
            MembershipRole.membership_id == membership.id,
            MembershipRole.organization_id == organization_id,
            MembershipRole.revoked_at.is_(None),
            Role.is_active.is_(True),
            (
                (Role.organization_id.is_(None))
                | (Role.organization_id == organization_id)
            ),
        )
    )

    rows = db.execute(statement).all()

    permissions: set[str] = set()

    for code, assignment_expires_at, assigned_branch_id, role_org_id in rows:
        if _is_expired(assignment_expires_at, now):
            continue

        if assigned_branch_id is not None and assigned_branch_id != branch_id:
            continue

        if role_org_id is not None and role_org_id != organization_id:
            continue

        permissions.add(code)

    return frozenset(permissions)


def has_permission(
    db: Session,
    user_id: int,
    organization_id: int,
    branch_id: int,
    permission_code: str,
) -> bool:
    """Return whether the user has one permission in the requested scope."""

    if not isinstance(permission_code, str) or not permission_code.strip():
        return False

    permissions = resolve_permissions(
        db=db,
        user_id=user_id,
        organization_id=organization_id,
        branch_id=branch_id,
    )

    return permission_code in permissions


def require_permission(
    db: Session,
    user_id: int,
    organization_id: int,
    branch_id: int,
    permission_code: str,
) -> None:
    """Raise PermissionDeniedError unless the requested permission exists."""

    if not has_permission(
        db=db,
        user_id=user_id,
        organization_id=organization_id,
        branch_id=branch_id,
        permission_code=permission_code,
    ):
        raise PermissionDeniedError(
            "The user does not have the required permission."
        )
