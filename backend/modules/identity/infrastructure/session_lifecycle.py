"""Capability-bound session rotation for the canonical PostgreSQL identity store."""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.modules.identity.domain.errors import (
    DependencyUnavailable,
    Unauthenticated,
    ValidationFailed,
)
from backend.modules.identity.domain.value_objects import SessionCredential


@dataclass(frozen=True, slots=True)
class RotatedSessionCredentials:
    session_id: UUID
    secret_version: int
    session_secret: str = field(repr=False)
    csrf_token: str = field(repr=False)


class SqlAlchemyPostgresSessionLifecycle:
    """Rotate only the Session that established the current DB capability."""

    _ROTATE_SQL = text(
        """
        SELECT rotated_session_id, rotated_secret_version
        FROM identity.rotate_current_session_secret(
            :current_secret_digest,
            :current_csrf_digest,
            :new_secret_digest,
            :new_csrf_digest
        )
        """
    )

    def rotate(
        self,
        session: Session,
        current_credential: SessionCredential,
        current_csrf_token: str,
    ) -> RotatedSessionCredentials:
        if not session.in_transaction():
            raise RuntimeError("Session rotation requires the active capability transaction.")
        if not isinstance(current_credential, SessionCredential):
            raise TypeError("A SessionCredential is required.")
        if not isinstance(current_csrf_token, str) or not current_csrf_token.strip():
            raise ValidationFailed("A CSRF token is required for session rotation.")

        new_secret = secrets.token_urlsafe(32)
        new_csrf = secrets.token_urlsafe(32)
        params = {
            "current_secret_digest": hashlib.sha256(
                current_credential.value.encode("utf-8")
            ).digest(),
            "current_csrf_digest": hashlib.sha256(
                current_csrf_token.encode("utf-8")
            ).digest(),
            "new_secret_digest": hashlib.sha256(new_secret.encode("utf-8")).digest(),
            "new_csrf_digest": hashlib.sha256(new_csrf.encode("utf-8")).digest(),
        }
        try:
            row = session.execute(self._ROTATE_SQL, params).mappings().one_or_none()
        except SQLAlchemyError:
            raise DependencyUnavailable(
                "Identity persistence is temporarily unavailable."
            ) from None

        if row is None:
            raise Unauthenticated("The current session or CSRF proof is no longer valid.")
        try:
            return RotatedSessionCredentials(
                session_id=UUID(str(row["rotated_session_id"])),
                secret_version=int(row["rotated_secret_version"]),
                session_secret=new_secret,
                csrf_token=new_csrf,
            )
        except (KeyError, TypeError, ValueError):
            raise ValidationFailed("PostgreSQL returned an invalid session rotation result.") from None
