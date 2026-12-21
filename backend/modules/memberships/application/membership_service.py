from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models.user import User
from backend.models.organization import Organization
from backend.models.membership import Membership


class MembershipError(Exception):
    """Base exception for membership operations."""


class MembershipValidationError(MembershipError):
    """Invalid membership input or state."""


class MembershipNotFoundError(MembershipError):
    """Membership, user, or organization was not found."""


class MembershipConflictError(MembershipError):
    """Membership already exists or conflicts with database rules."""


MEMBERSHIP_STATUSES = {
    "pending",
    "active",
    "suspended",
    "revoked",
}


def create_membership(
    db: Session,
    user_id: int,
    organization_id: int,
    status: str = "pending",
    expires_at: datetime | None = None,
) -> Membership:
    """Create one membership for a user in an organization."""

    if status not in MEMBERSHIP_STATUSES:
        raise MembershipValidationError("Invalid membership status.")

    user = db.get(User, user_id)
    organization = db.get(Organization, organization_id)

    if user is None:
        raise MembershipNotFoundError("User was not found.")

    if organization is None:
        raise MembershipNotFoundError("Organization was not found.")

    if not user.is_active:
        raise MembershipValidationError(
            "An inactive user cannot receive a membership."
        )

    if organization.status != "active":
        raise MembershipValidationError(
            "Membership cannot be created for an inactive organization."
        )

    existing = db.scalar(
        select(Membership).where(
            Membership.user_id == user_id,
            Membership.organization_id == organization_id,
        )
    )

    if existing is not None:
        raise MembershipConflictError(
            "User already has a membership in this organization."
        )

    now = datetime.now(timezone.utc)

    membership = Membership(
        user_id=user_id,
        organization_id=organization_id,
        status=status,
        joined_at=now if status == "active" else None,
        expires_at=expires_at,
    )

    try:
        with db.begin_nested():
            db.add(membership)
            db.flush()
    except IntegrityError as exc:
        raise MembershipConflictError(
            "Membership conflicts with an existing record."
        ) from exc

    return membership


def change_membership_status(
    db: Session,
    membership_id: int,
    new_status: str,
) -> Membership:
    """Change membership status without changing its organization scope."""

    if new_status not in MEMBERSHIP_STATUSES:
        raise MembershipValidationError("Invalid membership status.")

    membership = db.get(Membership, membership_id)

    if membership is None:
        raise MembershipNotFoundError("Membership was not found.")

    if membership.status == "revoked":
        raise MembershipValidationError(
            "A revoked membership cannot be reactivated."
        )

    membership.status = new_status

    if new_status == "active" and membership.joined_at is None:
        membership.joined_at = datetime.now(timezone.utc)

    db.flush()
    return membership
