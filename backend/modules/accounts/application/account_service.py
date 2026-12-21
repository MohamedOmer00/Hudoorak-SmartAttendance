from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.identity import (
    normalize_email,
    normalize_login_identifier,
    normalize_phone,
)
from backend.core.security import hash_password, verify_password
from backend.models.user import User


class AccountError(Exception):
    """Base exception for account operations."""


class AccountValidationError(AccountError):
    """Raised when account input is invalid."""


class AccountConflictError(AccountError):
    """Raised when an email or phone is already registered."""


def create_account(
    db: Session,
    password: str,
    email: str | None = None,
    phone: str | None = None,
) -> User:
    """
    Create an account using at least one normalized contact method.

    The insert is isolated in a nested transaction so an account
    uniqueness conflict does not roll back the caller's outer transaction.
    """

    try:
        normalized_email = normalize_email(email) if email is not None else None
        normalized_phone = normalize_phone(phone) if phone is not None else None
    except (TypeError, ValueError) as exc:
        raise AccountValidationError(
            "Email address or phone number is invalid."
        ) from exc

    if not normalized_email and not normalized_phone:
        raise AccountValidationError(
            "At least one valid email address or phone number is required."
        )

    if not isinstance(password, str) or not password:
        raise AccountValidationError(
            "Password must be a non-empty string."
        )

    conditions = []

    if normalized_email:
        conditions.append(User.email == normalized_email)

    if normalized_phone:
        conditions.append(User.phone == normalized_phone)

    existing_user = db.scalar(
        select(User).where(or_(*conditions))
    )

    if existing_user is not None:
        raise AccountConflictError(
            "Email address or phone number is already registered."
        )

    user = User(
        email=normalized_email,
        phone=normalized_phone,
        password_hash=hash_password(password),
        is_active=True,
    )

    try:
        with db.begin_nested():
            db.add(user)
            db.flush()
    except IntegrityError as exc:
        raise AccountConflictError(
            "Email address or phone number is already registered."
        ) from exc

    return user


def authenticate_account(
    db: Session,
    identifier: str,
    password: str,
) -> User | None:
    """
    Authenticate using an email address or phone number.

    Returns None for invalid credentials or inactive accounts.
    Updates last_login_at only after successful authentication.
    """

    if not isinstance(password, str) or not password:
        return None

    try:
        identifier_type, normalized_identifier = (
            normalize_login_identifier(identifier)
        )
    except (TypeError, ValueError):
        return None

    if identifier_type == "email":
        user = db.scalar(
            select(User).where(User.email == normalized_identifier)
        )
    else:
        user = db.scalar(
            select(User).where(User.phone == normalized_identifier)
        )

    if user is None or not user.is_active:
        return None

    if not verify_password(password, user.password_hash):
        return None

    user.last_login_at = datetime.now(timezone.utc)
    db.flush()

    return user
