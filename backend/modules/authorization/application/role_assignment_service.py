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


class RoleAssignmentError(Exception):
    """Base exception for role assignment operations."""


class RoleAssignmentValidationError(RoleAssignmentError):
    """Invalid role assignment or scope."""


class RoleAssignmentNotFoundError(RoleAssignmentError):
    """Membership, role, branch, or assignment was not found."""


class RoleAssignmentConflictError(RoleAssignmentError):
    """An active assignment already exists or conflicts with constraints."""


def grant_role(
    db: Session,
    membership_id: int,
    role_id: int,
    branch_id: int | None = None,
    granted_by: int | None = None,
    expires_at: datetime | None = None,
) -> MembershipRole:
    """
    Grant a role to an active membership.

    Organization scope is derived from the membership, never accepted
    from the caller. Global roles are allowed; organization roles must
    belong to the same organization as the membership.
    """

    membership = db.get(Membership, membership_id)

    if membership is None:
        raise RoleAssignmentNotFoundError("Membership was not found.")

    if membership.status != "active":
        raise RoleAssignmentValidationError(
            "Roles can only be granted to active memberships."
        )

    role = db.get(Role, role_id)

    if role is None:
        raise RoleAssignmentNotFoundError("Role was not found.")

    if not role.is_active:
        raise RoleAssignmentValidationError(
            "An inactive role cannot be assigned."
        )

    if role.organization_id is not None:
        if role.organization_id != membership.organization_id:
            raise RoleAssignmentValidationError(
                "Role belongs to a different organization."
            )

    if branch_id is not None:
        branch = db.get(Branch, branch_id)

        if branch is None:
            raise RoleAssignmentNotFoundError("Branch was not found.")

        if branch.organization_id != membership.organization_id:
            raise RoleAssignmentValidationError(
                "Branch belongs to a different organization."
            )

        if branch.status != "active":
            raise RoleAssignmentValidationError(
                "Role cannot be assigned to an inactive branch."
            )

    if granted_by is not None:
        grantor = db.get(User, granted_by)

        if grantor is None:
            raise RoleAssignmentNotFoundError(
                "Granting user was not found."
            )

        if not grantor.is_active:
            raise RoleAssignmentValidationError(
                "An inactive user cannot grant roles."
            )

    existing_query = select(MembershipRole).where(
        MembershipRole.membership_id == membership.id,
        MembershipRole.organization_id == membership.organization_id,
        MembershipRole.role_id == role.id,
        MembershipRole.revoked_at.is_(None),
    )

    if branch_id is None:
        existing_query = existing_query.where(
            MembershipRole.branch_id.is_(None)
        )
    else:
        existing_query = existing_query.where(
            MembershipRole.branch_id == branch_id
        )

    if db.scalar(existing_query) is not None:
        raise RoleAssignmentConflictError(
            "This role is already assigned in the requested scope."
        )

    assignment = MembershipRole(
        membership_id=membership.id,
        organization_id=membership.organization_id,
        role_id=role.id,
        branch_id=branch_id,
        granted_by=granted_by,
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
) -> MembershipRole:
    """Revoke an assignment without deleting its audit history."""

    assignment = db.get(MembershipRole, assignment_id)

    if assignment is None:
        raise RoleAssignmentNotFoundError(
            "Role assignment was not found."
        )

    if assignment.revoked_at is not None:
        raise RoleAssignmentValidationError(
            "Role assignment has already been revoked."
        )

    assignment.revoked_at = datetime.now(timezone.utc)
    db.flush()

    return assignment
