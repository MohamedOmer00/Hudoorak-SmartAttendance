from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models.user import User
from backend.models.branch import Branch
from backend.models.membership import Membership
from backend.models.role import Role
from backend.models.membership_role import MembershipRole
from backend.models.role_permission import RolePermission
from backend.models.permission import Permission
from backend.modules.authorization.application.authorization_service import (
    PermissionDeniedError,
    require_permission,
    resolve_permissions,
)


class RoleAssignmentError(Exception):
    """Base exception for role assignment operations."""


class RoleAssignmentValidationError(RoleAssignmentError):
    """Invalid role assignment or scope."""


class RoleAssignmentNotFoundError(RoleAssignmentError):
    """Membership, role, branch, or assignment was not found."""


class RoleAssignmentConflictError(RoleAssignmentError):
    """An active assignment already exists or conflicts with constraints."""


def _require_actor_scope(
    db: Session,
    actor_user_id: int,
    organization_id: int,
    actor_branch_id: int,
    target_branch_id: int | None,
) -> frozenset[str]:
    if min(actor_user_id, organization_id, actor_branch_id) < 1:
        raise PermissionDeniedError("A valid actor and administrative scope are required.")

    require_permission(
        db, actor_user_id, organization_id, actor_branch_id, "roles.assign"
    )

    if target_branch_id is not None and target_branch_id != actor_branch_id:
        raise PermissionDeniedError(
            "An administrator may assign roles only within the branch in their authenticated context."
        )

    if target_branch_id is None:
        # Organization-wide assignments require an organization-wide grant
        # of roles.assign; a branch-scoped permission is not sufficient.
        actor_membership = db.scalar(
            select(Membership).where(
                Membership.user_id == actor_user_id,
                Membership.organization_id == organization_id,
                Membership.status == "active",
            )
        )
        if actor_membership is None:
            raise PermissionDeniedError("An active organization membership is required.")

        org_wide_permission = db.scalar(
            select(Permission.id)
            .select_from(MembershipRole)
            .join(Role, Role.id == MembershipRole.role_id)
            .join(RolePermission, RolePermission.role_id == Role.id)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .where(
                MembershipRole.membership_id == actor_membership.id,
                MembershipRole.organization_id == organization_id,
                MembershipRole.branch_id.is_(None),
                MembershipRole.revoked_at.is_(None),
                (MembershipRole.expires_at.is_(None))
                | (MembershipRole.expires_at > datetime.now(timezone.utc)),
                Role.is_active.is_(True),
                (Role.organization_id.is_(None))
                | (Role.organization_id == organization_id),
                Permission.code == "roles.assign",
            )
        )
        if org_wide_permission is None:
            raise PermissionDeniedError(
                "Organization-wide role assignment requires organization-wide roles.assign permission."
            )

    return resolve_permissions(
        db, actor_user_id, organization_id, actor_branch_id
    )


def grant_role(
    db: Session,
    membership_id: int,
    role_id: int,
    branch_id: int | None = None,
    granted_by: int | None = None,
    expires_at: datetime | None = None,
    *,
    actor_user_id: int,
    organization_id: int,
    actor_branch_id: int,
) -> MembershipRole:
    """Grant a role only when the authenticated actor is authorized in scope."""

    actor_permissions = _require_actor_scope(
        db, actor_user_id, organization_id, actor_branch_id, branch_id
    )

    if granted_by != actor_user_id:
        raise PermissionDeniedError("Grantor identity must match the authenticated actor.")

    membership = db.get(Membership, membership_id)
    if membership is None or membership.organization_id != organization_id:
        raise RoleAssignmentNotFoundError("Membership was not found in this organization.")
    if membership.status != "active":
        raise RoleAssignmentValidationError("Roles can only be granted to active memberships.")

    role = db.get(Role, role_id)
    if role is None:
        raise RoleAssignmentNotFoundError("Role was not found.")
    if not role.is_active:
        raise RoleAssignmentValidationError("An inactive role cannot be assigned.")
    if role.organization_id is not None and role.organization_id != organization_id:
        raise RoleAssignmentValidationError("Role belongs to a different organization.")

    # Prevent privilege escalation: the actor cannot grant permissions
    # they do not themselves hold in the authenticated context.
    target_permission_codes = set(
        db.scalars(
            select(Permission.code)
            .select_from(RolePermission)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .where(RolePermission.role_id == role.id)
        ).all()
    )
    if not target_permission_codes.issubset(actor_permissions):
        raise PermissionDeniedError(
            "The actor cannot grant a role containing permissions they do not possess."
        )

    if branch_id is not None:
        branch = db.get(Branch, branch_id)
        if branch is None or branch.organization_id != organization_id:
            raise RoleAssignmentNotFoundError("Branch was not found in this organization.")
        if branch.status != "active":
            raise RoleAssignmentValidationError("Role cannot be assigned to an inactive branch.")

    existing_query = select(MembershipRole).where(
        MembershipRole.membership_id == membership.id,
        MembershipRole.organization_id == organization_id,
        MembershipRole.role_id == role.id,
        MembershipRole.revoked_at.is_(None),
    )
    if branch_id is None:
        existing_query = existing_query.where(MembershipRole.branch_id.is_(None))
    else:
        existing_query = existing_query.where(MembershipRole.branch_id == branch_id)
    if db.scalar(existing_query) is not None:
        raise RoleAssignmentConflictError("This role is already assigned in the requested scope.")

    assignment = MembershipRole(
        membership_id=membership.id,
        organization_id=organization_id,
        role_id=role.id,
        branch_id=branch_id,
        granted_by=actor_user_id,
        expires_at=expires_at,
    )
    try:
        with db.begin_nested():
            db.add(assignment)
            db.flush()
    except IntegrityError as exc:
        raise RoleAssignmentConflictError(
            "Role assignment conflicts with an existing assignment."
        ) from exc
    return assignment


def revoke_role(
    db: Session,
    assignment_id: int,
    *,
    actor_user_id: int,
    organization_id: int,
    actor_branch_id: int,
) -> MembershipRole:
    """Revoke a role within the authenticated organization/branch scope."""

    assignment = db.scalar(
        select(MembershipRole).where(
            MembershipRole.id == assignment_id,
            MembershipRole.organization_id == organization_id,
        )
    )
    if assignment is None:
        raise RoleAssignmentNotFoundError("Role assignment was not found in this organization.")

    _require_actor_scope(
        db, actor_user_id, organization_id, actor_branch_id, assignment.branch_id
    )

    if assignment.revoked_at is not None:
        raise RoleAssignmentValidationError("Role assignment has already been revoked.")

    assignment.revoked_at = datetime.now(timezone.utc)
    db.flush()
    return assignment
