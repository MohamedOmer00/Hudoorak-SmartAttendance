"""Trusted PostgreSQL password lookup and verified Session issuance.

The application verifies Argon2id before asking PostgreSQL to issue a Session.
Only password hashes and SHA-256 credential verifiers cross the persistence boundary.
"""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from backend.modules.identity.domain.errors import DependencyUnavailable, Unauthenticated
from backend.modules.identity.domain.value_objects import PasswordHash


@dataclass(frozen=True, slots=True)
class LoginCredentialRecord:
    user_id: UUID
    account_state: str
    credential_version: int
    password_hash: PasswordHash = field(repr=False)


@dataclass(frozen=True, slots=True)
class LoginThrottleDecision:
    is_blocked: bool
    retry_after_seconds: int


@dataclass(frozen=True, slots=True)
class IssuedLoginSession:
    session_id: UUID
    session_secret: str = field(repr=False)
    csrf_token: str = field(repr=False)
    idle_expires_at: object
    absolute_expires_at: object


class SqlAlchemyPostgresLoginStore:
    """Pre-auth lookup plus server-verified Session issuance for hudoorak_app."""

    _LOOKUP = text(
        """
        SELECT resolved_user_id, resolved_account_state,
               resolved_credential_version, resolved_password_hash
        FROM identity.lookup_login_credential(:identifier)
        """
    )
    _ISSUE = text(
        """
        SELECT issued_session_id, issued_idle_expires_at, issued_absolute_expires_at
        FROM identity.issue_verified_session(
            :user_id, :credential_version, :session_id,
            :session_secret_digest, :csrf_token_digest,
            :session_policy_version, :idle_seconds, :absolute_seconds,
            :identifier_digest
        )
        """
    )

    def __init__(
        self,
        session_factory: sessionmaker,
        *,
        session_policy_version: str,
        idle_seconds: int = 1800,
        absolute_seconds: int = 28800,
    ) -> None:
        if not isinstance(session_policy_version, str) or not session_policy_version.strip():
            raise ValueError("An explicit Session policy version is required.")
        if not 60 <= idle_seconds <= 86400:
            raise ValueError("Session idle lifetime is outside the supported bound.")
        if not idle_seconds <= absolute_seconds <= 2592000:
            raise ValueError("Session absolute lifetime is outside the supported bound.")
        self._session_factory = session_factory
        self._policy_version = session_policy_version
        self._idle_seconds = idle_seconds
        self._absolute_seconds = absolute_seconds

    @staticmethod
    def normalize_identifier(identifier: str) -> str:
        if not isinstance(identifier, str):
            raise ValueError("A login identifier is required.")
        normalized = identifier.strip().lower()
        if not 3 <= len(normalized) <= 254:
            raise ValueError("Login identifier must contain 3 to 254 characters.")
        if "@" in normalized:
            local, separator, domain = normalized.partition("@")
            if not separator or not local or "." not in domain or any(ch.isspace() for ch in normalized):
                raise ValueError("Enter a valid email address.")
        else:
            # Phone identifiers must be canonical E.164; local country-specific
            # numbers are not guessed or rewritten by the authentication layer.
            if not normalized.startswith("+") or not normalized[1:].isdigit() or not 8 <= len(normalized[1:]) <= 15:
                raise ValueError("Enter a phone number in international E.164 format.")
        return normalized

    def begin_login_attempt(self, identifier: str) -> LoginThrottleDecision:
        normalized = self.normalize_identifier(identifier)
        digest = hashlib.sha256(normalized.encode("utf-8")).digest()
        try:
            with self._session_factory.begin() as session:
                row = session.execute(
                    text(
                        """
                        SELECT is_blocked, retry_after_seconds
                        FROM identity.begin_login_attempt(:identifier_digest)
                        """
                    ),
                    {"identifier_digest": digest},
                ).mappings().one()
        except SQLAlchemyError:
            raise DependencyUnavailable(
                "Identity persistence is temporarily unavailable."
            ) from None
        return LoginThrottleDecision(
            is_blocked=bool(row["is_blocked"]),
            retry_after_seconds=max(0, int(row["retry_after_seconds"])),
        )

    def lookup(self, identifier: str) -> LoginCredentialRecord | None:
        normalized = self.normalize_identifier(identifier)
        try:
            with self._session_factory() as session:
                row = session.execute(
                    self._LOOKUP, {"identifier": normalized}
                ).mappings().one_or_none()
        except SQLAlchemyError:
            raise DependencyUnavailable(
                "Identity persistence is temporarily unavailable."
            ) from None
        if row is None:
            return None
        try:
            return LoginCredentialRecord(
                user_id=UUID(str(row["resolved_user_id"])),
                account_state=str(row["resolved_account_state"]),
                credential_version=int(row["resolved_credential_version"]),
                password_hash=PasswordHash(str(row["resolved_password_hash"])),
            )
        except (KeyError, TypeError, ValueError):
            raise DependencyUnavailable(
                "Identity credential data is unavailable."
            ) from None

    def issue_verified_session(
        self, credential: LoginCredentialRecord, identifier: str
    ) -> IssuedLoginSession:
        session_secret = secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(32)
        session_id = uuid4()
        params = {
            "user_id": credential.user_id,
            "credential_version": credential.credential_version,
            "session_id": session_id,
            "session_secret_digest": hashlib.sha256(session_secret.encode("utf-8")).digest(),
            "csrf_token_digest": hashlib.sha256(csrf_token.encode("utf-8")).digest(),
            "session_policy_version": self._policy_version,
            "idle_seconds": self._idle_seconds,
            "absolute_seconds": self._absolute_seconds,
            "identifier_digest": hashlib.sha256(
                self.normalize_identifier(identifier).encode("utf-8")
            ).digest(),
        }
        try:
            with self._session_factory.begin() as session:
                row = session.execute(self._ISSUE, params).mappings().one_or_none()
        except SQLAlchemyError:
            raise DependencyUnavailable(
                "Identity persistence is temporarily unavailable."
            ) from None
        if row is None:
            raise Unauthenticated("The account is no longer eligible for a new Session.")
        try:
            return IssuedLoginSession(
                session_id=UUID(str(row["issued_session_id"])),
                session_secret=session_secret,
                csrf_token=csrf_token,
                idle_expires_at=row["issued_idle_expires_at"],
                absolute_expires_at=row["issued_absolute_expires_at"],
            )
        except (KeyError, TypeError, ValueError):
            raise DependencyUnavailable(
                "Identity Session issuance returned an invalid result."
            ) from None
