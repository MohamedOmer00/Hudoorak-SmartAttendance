"""Persistence-backed SessionStore/SessionAuthenticator and Membership adapters.

These adapters are created inside an already active Identity UnitOfWork. They do not
open Sessions, commit, set cookies, parse HTTP headers, implement CSRF, or decide
session lifetime policy. Those choices remain behind their own open security gates.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime, timezone

from sqlalchemy.exc import SQLAlchemyError

from backend.modules.identity.domain.errors import (
    Conflict,
    DependencyUnavailable,
    NotFoundOrOutOfScope,
    Unauthenticated,
    ValidationFailed,
)
from backend.modules.identity.domain.records import (
    IdentitySessionRecord,
    IssuedSession,
    MembershipRecord,
    NewIdentitySession,
)
from backend.modules.identity.domain.value_objects import (
    ActiveMembershipContext,
    ConsumeOutcome,
    MembershipSummary,
    OpaqueReference,
    ResourceScope,
    SessionCredential,
    SessionDescriptor,
    SessionSummary,
)
from backend.modules.identity.application.session_credentials import (
    digest_session_credential,
    issue_session_credential,
)
from backend.modules.identity.ports.contracts import (
    MembershipContextPort,
    SessionAuthenticatorPort,
    SessionStorePort,
)
from backend.modules.identity.ports.repositories import IdentityPersistenceUnitOfWorkPort


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _aware_now(clock: Callable[[], datetime]) -> datetime:
    value = clock()
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValidationFailed("The identity clock must return a timezone-aware datetime.")
    return value


def _reference(value: str) -> OpaqueReference:
    if not isinstance(value, str):
        raise ValidationFailed("Identity reference must be a string.")
    try:
        return OpaqueReference(value)
    except ValueError as exc:
        raise ValidationFailed("Identity reference is invalid.") from exc


def _descriptor(record: IdentitySessionRecord) -> SessionDescriptor:
    return SessionDescriptor(
        session_id=record.session_id,
        user_id=record.user_id,
        assurance_context=record.assurance_context,
        active_membership_id=record.active_membership_id,
        context_version=record.context_version,
    )


def _scope(record: MembershipRecord) -> ResourceScope:
    if record.branch_id is None:
        return ResourceScope.organization(record.organization_id)
    return ResourceScope.branch(record.organization_id, record.branch_id)


def _map_database_failure(exc: SQLAlchemyError) -> DependencyUnavailable:
    # Do not expose SQL, table names, credentials, or database topology to callers.
    return DependencyUnavailable("The identity persistence service is unavailable.")


class SqlAlchemySessionAuthenticator(SessionAuthenticatorPort):
    """Verify a raw credential at the application edge and query by digest only."""

    def __init__(
        self,
        unit_of_work: IdentityPersistenceUnitOfWorkPort,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._uow = unit_of_work
        self._clock = clock
        # Accessing these properties also fails closed when the supplied UoW is inactive.
        _ = self._uow.sessions
        _ = self._uow.memberships

    def authenticate(self, credential: SessionCredential) -> SessionDescriptor | None:
        if not isinstance(credential, SessionCredential):
            return None
        try:
            now = _aware_now(self._clock)
            digest = digest_session_credential(credential)
            record = self._uow.sessions.get_active_by_digest(digest, now)
            if record is None:
                return None

            # A Session may exist before a Membership has been selected. Once a
            # Membership is selected, every protected request revalidates its live
            # User/Organization/Branch relationship in this same UnitOfWork.
            if record.active_membership_id is not None:
                membership = self._uow.memberships.get_eligible_for_user(
                    record.user_id, record.active_membership_id
                )
                if membership is None:
                    return None
            return _descriptor(record)
        except SQLAlchemyError as exc:
            raise _map_database_failure(exc) from exc
        except (TypeError, ValueError):
            # Malformed credentials and invalid persisted values are indistinguishable.
            return None


class SqlAlchemySessionStore(SessionStorePort):
    """Owner-scoped Session operations over the caller's active UnitOfWork."""

    def __init__(
        self,
        unit_of_work: IdentityPersistenceUnitOfWorkPort,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._uow = unit_of_work
        self._clock = clock
        _ = self._uow.users
        _ = self._uow.memberships
        _ = self._uow.sessions

    def create(
        self,
        user_id: str,
        assurance_context: str,
        expires_at: datetime,
        membership_context: str | None = None,
        device_summary: str | None = None,
    ) -> IssuedSession:
        now = _aware_now(self._clock)
        if not isinstance(expires_at, datetime) or expires_at.tzinfo is None or expires_at.utcoffset() is None:
            raise ValidationFailed("Session expiry must be timezone-aware.")
        if expires_at <= now:
            raise ValidationFailed("Session expiry must be later than the current server time.")

        # The raw random secret is returned exactly once to the trusted application
        # caller. Only its SHA-256 digest enters the repository/database.
        credential, digest = issue_session_credential()
        try:
            record = self._uow.sessions.add(
                NewIdentitySession(
                    user_id=_reference(user_id),
                    credential_digest=digest,
                    assurance_context=assurance_context,
                    expires_at=expires_at,
                    active_membership_id=(
                        _reference(membership_context)
                        if membership_context is not None
                        else None
                    ),
                    device_summary=device_summary,
                )
            )
            return IssuedSession(credential=credential, descriptor=_descriptor(record))
        except SQLAlchemyError as exc:
            raise _map_database_failure(exc) from exc
        except ValueError as exc:
            raise ValidationFailed("Session issuance data is invalid.") from exc

    def get_current(self, user_id: str, session_id: str) -> SessionDescriptor | None:
        now = _aware_now(self._clock)
        try:
            user = self._uow.users.get_by_id(_reference(user_id))
            if user is None or user.status != "active":
                return None
            record = self._uow.sessions.get_for_user(
                _reference(user_id), _reference(session_id)
            )
            if record is None or record.status != "active" or record.expires_at <= now:
                return None
            if record.active_membership_id is not None:
                membership = self._uow.memberships.get_eligible_for_user(
                    record.user_id, record.active_membership_id
                )
                if membership is None:
                    return None
            return _descriptor(record)
        except SQLAlchemyError as exc:
            raise _map_database_failure(exc) from exc

    def compare_and_set_membership_context(
        self,
        user_id: str,
        session_id: str,
        membership_id: str | None,
        expected_context_version: int,
    ) -> SessionDescriptor:
        now = _aware_now(self._clock)
        user_ref, session_ref = _reference(user_id), _reference(session_id)
        try:
            if membership_id is not None:
                eligible = self._uow.memberships.get_eligible_for_user(
                    user_ref, _reference(membership_id)
                )
                if eligible is None:
                    raise NotFoundOrOutOfScope("Membership is not available to this User.")

            record = self._uow.sessions.compare_and_set_membership_context(
                user_ref,
                session_ref,
                expected_context_version,
                _reference(membership_id) if membership_id is not None else None,
                now,
            )
            if record is not None:
                return _descriptor(record)

            current = self._uow.sessions.get_for_user(user_ref, session_ref)
            if current is None:
                raise NotFoundOrOutOfScope("Session is not available to this User.")
            if current.status != "active" or current.expires_at <= now:
                raise Unauthenticated("Session is no longer active.")
            raise Conflict("Session Membership context changed; reload and retry.")
        except SQLAlchemyError as exc:
            raise _map_database_failure(exc) from exc

    def list_active(
        self, user_id: str, current_session_id: str | None = None
    ) -> Sequence[SessionSummary]:
        now = _aware_now(self._clock)
        user_ref = _reference(user_id)
        try:
            user = self._uow.users.get_by_id(user_ref)
            if user is None or user.status != "active":
                return ()
            rows = self._uow.sessions.list_active_for_user(user_ref, now)
            return tuple(
                SessionSummary(
                    session_id=row.session_id,
                    user_id=row.user_id,
                    is_current=(
                        current_session_id is not None
                        and row.session_id.value == current_session_id
                    ),
                    created_at=row.created_at,
                    last_seen_at=row.last_seen_at,
                    device_summary=row.device_summary,
                )
                for row in rows
            )
        except SQLAlchemyError as exc:
            raise _map_database_failure(exc) from exc

    def revoke(self, user_id: str, session_id: str) -> ConsumeOutcome:
        now = _aware_now(self._clock)
        try:
            changed = self._uow.sessions.revoke_for_user(
                _reference(user_id), _reference(session_id), now
            )
            # Missing, foreign and already-revoked Sessions have the same safe result.
            return ConsumeOutcome(consumed=changed)
        except SQLAlchemyError as exc:
            raise _map_database_failure(exc) from exc

    def revoke_all(self, user_id: str, except_session_id: str | None = None) -> int:
        now = _aware_now(self._clock)
        try:
            return self._uow.sessions.revoke_all_for_user(
                _reference(user_id),
                now,
                _reference(except_session_id) if except_session_id is not None else None,
            )
        except SQLAlchemyError as exc:
            raise _map_database_failure(exc) from exc


class SqlAlchemyMembershipContext(MembershipContextPort):
    """MembershipContextPort implementation backed by the same request UnitOfWork."""

    def __init__(self, unit_of_work: IdentityPersistenceUnitOfWorkPort) -> None:
        self._uow = unit_of_work
        _ = self._uow.memberships

    def list_for_user(self, user_id: str) -> Sequence[MembershipSummary]:
        try:
            return tuple(
                MembershipSummary(
                    membership_id=row.membership_id,
                    user_id=row.user_id,
                    organization_id=row.organization_id,
                    branch_id=row.branch_id,
                    status=row.status,
                    role_labels=(),  # Membership itself does not grant RBAC roles.
                )
                for row in self._uow.memberships.list_for_user(_reference(user_id))
            )
        except SQLAlchemyError as exc:
            raise _map_database_failure(exc) from exc

    def resolve_active(
        self, user_id: str, membership_id: str
    ) -> ActiveMembershipContext:
        try:
            row = self._uow.memberships.get_eligible_for_user(
                _reference(user_id), _reference(membership_id)
            )
            if row is None:
                raise NotFoundOrOutOfScope("Membership is not available to this User.")
            return ActiveMembershipContext(
                membership_id=row.membership_id,
                user_id=row.user_id,
                scope=_scope(row),
                status=row.status,
            )
        except SQLAlchemyError as exc:
            raise _map_database_failure(exc) from exc

    def assert_scope(
        self, context: ActiveMembershipContext, resource_scope: ResourceScope
    ) -> None:
        if context.status != "active" or context.scope != resource_scope:
            raise NotFoundOrOutOfScope("Resource is not available in the selected Membership scope.")


class SqlAlchemyIdentityRequestPortsFactory:
    """Build request adapters from exactly the active request UnitOfWork."""

    def __init__(self, clock: Callable[[], datetime] = _utc_now) -> None:
        self._clock = clock

    def for_unit_of_work(
        self, unit_of_work: IdentityPersistenceUnitOfWorkPort
    ) -> tuple[SessionAuthenticatorPort, MembershipContextPort]:
        try:
            # Construction reads the UoW's public repository properties. It cannot
            # fall back to an Engine, create another Session, or switch transactions.
            authenticator = SqlAlchemySessionAuthenticator(unit_of_work, self._clock)
            membership = SqlAlchemyMembershipContext(unit_of_work)
            return authenticator, membership
        except (AttributeError, RuntimeError, TypeError) as exc:
            raise DependencyUnavailable(
                "The identity request UnitOfWork is unavailable."
            ) from exc
