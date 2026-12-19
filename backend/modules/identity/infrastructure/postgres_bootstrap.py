"""Session digest and PostgreSQL Bootstrap adapter for the REM-001 contract.

This adapter deliberately does not bind caller-supplied identity GUCs. The only
request-context locator is written by the SECURITY DEFINER Bootstrap function.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any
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
class BootstrapSessionContext:
    session_id: UUID
    user_id: UUID
    membership_id: UUID
    scope_type: str
    organization_id: int
    branch_id: int
    context_version: int


class Sha256SessionDigestAdapter:
    """Matches the existing opaque-session issuance adapter's SHA-256 encoding."""

    def digest(self, credential: SessionCredential) -> bytes:
        if not isinstance(credential, SessionCredential):
            raise TypeError("A SessionCredential is required.")
        digest = hashlib.sha256(credential.value.encode("utf-8")).digest()
        if len(digest) != 32:
            raise RuntimeError("Session verifier digest has an invalid length.")
        return digest


class SqlAlchemyPostgresIdentityBootstrap:
    """Resolve the session and verify the DB-issued capability on one Session."""

    _BOOTSTRAP_SQL = text(
        """
        SELECT
            resolved_session_id,
            resolved_user_id,
            resolved_membership_id,
            resolved_scope_type,
            resolved_organization_id,
            resolved_branch_id,
            resolved_context_version
        FROM identity.resolve_session_bootstrap(:session_secret_digest)
        """
    )
    _CAPABILITY_SQL = text(
        """
        SELECT scope_type, organization_id, branch_id
        FROM private_auth.current_request_context()
        """
    )

    def __init__(self, digest_adapter: Sha256SessionDigestAdapter | None = None) -> None:
        self._digest_adapter = digest_adapter or Sha256SessionDigestAdapter()

    def bootstrap(
        self,
        session: Session,
        credential: SessionCredential,
    ) -> BootstrapSessionContext:
        if not callable(getattr(session, "in_transaction", None)) or not callable(
            getattr(session, "connection", None)
        ):
            raise TypeError("A SQLAlchemy Session is required.")
        if not session.in_transaction():
            raise RuntimeError("Bootstrap requires an already active UnitOfWork transaction.")

        # This exact enlisted Connection remains pinned for later protected queries.
        connection = session.connection()
        digest = self._digest_adapter.digest(credential)
        try:
            row = connection.execute(
                self._BOOTSTRAP_SQL,
                {"session_secret_digest": digest},
            ).mappings().one_or_none()
        except SQLAlchemyError:
            # Do not propagate SQLAlchemy StatementError/DBAPI details through the
            # identity boundary; engine logging must also use hide_parameters=True.
            raise DependencyUnavailable(
                "Identity persistence is temporarily unavailable."
            ) from None

        if row is None:
            raise Unauthenticated("The session is invalid, expired, revoked or not eligible.")

        try:
            context = BootstrapSessionContext(
                session_id=self._uuid(row["resolved_session_id"]),
                user_id=self._uuid(row["resolved_user_id"]),
                membership_id=self._uuid(row["resolved_membership_id"]),
                scope_type=str(row["resolved_scope_type"]),
                organization_id=int(row["resolved_organization_id"]),
                branch_id=int(row["resolved_branch_id"]),
                context_version=int(row["resolved_context_version"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValidationFailed("PostgreSQL Bootstrap returned an invalid context.") from exc

        # The disposable Bootstrap fixture currently supports branch scope only.
        # Organization scope is deliberately left for REM-003.
        if context.scope_type != "branch" or context.branch_id <= 0:
            raise ValidationFailed("The current Bootstrap contract supports branch scope only.")

        try:
            capability = connection.execute(self._CAPABILITY_SQL).mappings().one_or_none()
        except SQLAlchemyError:
            raise DependencyUnavailable(
                "Identity persistence is temporarily unavailable."
            ) from None
        if capability is None:
            raise Unauthenticated("PostgreSQL did not establish a valid request capability.")

        try:
            capability_scope = (
                str(capability["scope_type"]),
                int(capability["organization_id"]),
                int(capability["branch_id"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValidationFailed("PostgreSQL capability context is malformed.") from exc

        expected_scope = (
            context.scope_type,
            context.organization_id,
            context.branch_id,
        )
        if capability_scope != expected_scope:
            raise ValidationFailed("Bootstrap result and database capability do not match.")

        # No app.user_id, app.membership_id, app.organization_id or app.branch_id
        # GUC is set here. The DB-issued app.request_context_id is only a locator.
        return context

    @staticmethod
    def _uuid(value: Any) -> UUID:
        if isinstance(value, UUID):
            return value
        return UUID(str(value))
