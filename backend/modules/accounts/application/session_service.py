from __future__ import annotations

import hashlib
import secrets

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.models.user import User
from backend.models.user_session import UserSession


class SessionError(Exception):
    """Base exception for session operations."""


class SessionValidationError(SessionError):
    """Raised when session input is invalid."""


@dataclass(frozen=True, slots=True)
class SessionGrant:
    """Returned once when a new session token is issued."""

    session_id: str
    token: str
    expires_at: datetime


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _valid_token(token: object) -> bool:
    return (
        isinstance(token, str)
        and 20 <= len(token) <= 512
    )


def _new_token() -> str:
    return secrets.token_urlsafe(32)


def _get_active_user(db: Session, user_id: int) -> User | None:
    user = db.get(User, user_id)

    if user is None or not user.is_active:
        return None

    return user


def create_session(
    db: Session,
    user_id: int,
    lifetime: timedelta = timedelta(days=7),
) -> SessionGrant:
    """
    Create a session for an active user.

    Only the SHA-256 hash of the random token is persisted.
    The caller is responsible for committing the transaction.
    """

    if not isinstance(lifetime, timedelta) or lifetime.total_seconds() <= 0:
        raise SessionValidationError(
            "Session lifetime must be a positive duration."
        )

    if _get_active_user(db, user_id) is None:
        raise SessionValidationError(
            "An active user is required to create a session."
        )

    now = _utc_now()
    expires_at = now + lifetime
    token = _new_token()

    session = UserSession(
        user_id=user_id,
        token_hash=_token_hash(token),
        expires_at=expires_at,
    )

    db.add(session)
    db.flush()

    return SessionGrant(
        session_id=session.id,
        token=token,
        expires_at=expires_at,
    )


def authenticate_session(
    db: Session,
    token: str,
) -> UserSession | None:
    """
    Validate a session token and update last_used_at.

    Returns None for malformed, unknown, revoked, expired,
    or inactive-user sessions.
    """

    if not _valid_token(token):
        return None

    now = _utc_now()

    session = db.scalar(
        select(UserSession).where(
            UserSession.token_hash == _token_hash(token),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
    )

    if session is None:
        return None

    if _get_active_user(db, session.user_id) is None:
        return None

    session.last_used_at = now
    db.flush()

    return session


def rotate_session(
    db: Session,
    token: str,
    lifetime: timedelta = timedelta(days=7),
) -> SessionGrant | None:
    """
    Revoke the presented session and issue a replacement.

    The caller must commit the transaction for the rotation to take
    effect. If the transaction is rolled back, both changes are rolled
    back together.

    A row lock is requested for databases that support SELECT FOR UPDATE.
    """

    if not _valid_token(token):
        return None

    if not isinstance(lifetime, timedelta) or lifetime.total_seconds() <= 0:
        raise SessionValidationError(
            "Session lifetime must be a positive duration."
        )

    now = _utc_now()

    old_session = db.scalar(
        select(UserSession)
        .where(
            UserSession.token_hash == _token_hash(token),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
        .with_for_update()
    )

    if old_session is None:
        return None

    if _get_active_user(db, old_session.user_id) is None:
        return None

    new_token = _new_token()
    new_expiry = now + lifetime

    old_session.revoked_at = now

    replacement = UserSession(
        user_id=old_session.user_id,
        token_hash=_token_hash(new_token),
        expires_at=new_expiry,
    )

    db.add(replacement)
    db.flush()

    return SessionGrant(
        session_id=replacement.id,
        token=new_token,
        expires_at=new_expiry,
    )


def revoke_session(
    db: Session,
    user_id: int,
    session_id: str,
) -> bool:
    """Revoke one session belonging to the specified user."""

    if not isinstance(session_id, str) or not session_id:
        return False

    now = _utc_now()

    result = db.execute(
        update(UserSession)
        .where(
            UserSession.id == session_id,
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    return result.rowcount == 1


def revoke_all_sessions(
    db: Session,
    user_id: int,
) -> int:
    """Revoke every currently active session belonging to a user."""

    now = _utc_now()

    result = db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    return max(result.rowcount or 0, 0)
