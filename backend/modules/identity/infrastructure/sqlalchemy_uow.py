"""SQLAlchemy Unit of Work for trusted identity tenant-context binding.

The adapter binds a validated AuthorizationSubject to transaction-local PostgreSQL
settings on the exact Connection enlisted by its SQLAlchemy Session. Repositories
must use this UnitOfWork's Session; opening an independent Engine connection bypasses
the binding and is an architectural error.

A shared PostgreSQL application credential can still set arbitrary custom GUC values.
This adapter guarantees same-transaction binding and lifecycle cleanup; it does not
make custom GUC values cryptographically trustworthy or protect against arbitrary SQL
execution under the shared credential.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

from backend.modules.identity.domain.errors import Conflict, ValidationFailed
from backend.modules.identity.domain.value_objects import (
    AuthorizationSubject,
    ScopeKind,
)
from backend.modules.identity.infrastructure.sqlalchemy_repositories import (
    SqlAlchemyIdentitySessionRepository,
    SqlAlchemyMembershipRepository,
    SqlAlchemyUserContactRepository,
    SqlAlchemyUserRepository,
)
from backend.modules.identity.ports.repositories import (
    IdentityPersistenceUnitOfWorkPort,
    IdentitySessionRepositoryPort,
    MembershipRepositoryPort,
    UserContactRepositoryPort,
    UserRepositoryPort,
)


_CONTEXT_SETTINGS = (
    "app.user_id",
    "app.session_id",
    "app.membership_id",
    "app.context_version",
    "app.scope_type",
    "app.organization_id",
    "app.branch_id",
)


class SqlAlchemyIdentityUnitOfWork(IdentityPersistenceUnitOfWorkPort):
    """One SQLAlchemy Session/transaction and one immutable tenant context."""

    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory
        self._session: Session | None = None
        self._transaction: Any = None
        self._connection: Connection | None = None
        self._subject: AuthorizationSubject | None = None
        self._users: UserRepositoryPort | None = None
        self._memberships: MembershipRepositoryPort | None = None
        self._sessions: IdentitySessionRepositoryPort | None = None
        self._contacts: UserContactRepositoryPort | None = None
        self._state = "new"

    def __enter__(self) -> "SqlAlchemyIdentityUnitOfWork":
        if self._state != "new":
            raise RuntimeError("A UnitOfWork instance cannot be entered more than once.")

        session = self._session_factory()
        try:
            transaction = session.begin()
            # Force connection checkout now and pin it for the complete UoW.
            connection = session.connection()
        except Exception:
            session.close()
            self._state = "closed"
            raise

        self._session = session
        self._transaction = transaction
        self._connection = connection
        self._users = SqlAlchemyUserRepository(session)
        self._memberships = SqlAlchemyMembershipRepository(session)
        self._sessions = SqlAlchemyIdentitySessionRepository(session)
        self._contacts = SqlAlchemyUserContactRepository(session)
        self._state = "active"
        return self


    def _require_repository(self, repository):
        self._ensure_active()
        if repository is None:
            raise RuntimeError("The identity repositories are unavailable outside an active UnitOfWork.")
        return repository

    @property
    def users(self) -> UserRepositoryPort:
        return self._require_repository(self._users)

    @property
    def memberships(self) -> MembershipRepositoryPort:
        return self._require_repository(self._memberships)

    @property
    def sessions(self) -> IdentitySessionRepositoryPort:
        return self._require_repository(self._sessions)

    @property
    def contacts(self) -> UserContactRepositoryPort:
        return self._require_repository(self._contacts)

    def flush(self) -> None:
        self._ensure_active()
        assert self._session is not None
        self._session.flush()

    @property
    def bound_subject(self) -> AuthorizationSubject | None:
        return self._subject

    def _ensure_active(self) -> None:
        if (
            self._state != "active"
            or self._session is None
            or self._transaction is None
            or not self._transaction.is_active
        ):
            raise RuntimeError("The UnitOfWork has no active transaction.")

    @staticmethod
    def _validate_subject(subject: AuthorizationSubject) -> dict[str, str]:
        if not isinstance(subject, AuthorizationSubject):
            raise ValidationFailed("A trusted AuthorizationSubject is required.")

        try:
            user_id = subject.user.user_id.value
            session_id = subject.session.session_id.value
            session_user_id = subject.session.user_id.value
            selected_membership_id = (
                subject.session.active_membership_id.value
                if subject.session.active_membership_id is not None
                else None
            )
            membership_id = subject.membership.membership_id.value
            membership_user_id = subject.membership.user_id.value
            membership_status = subject.membership.status
            context_version = subject.session.context_version
            scope = subject.membership.scope
            scope_kind = scope.kind
            organization_id = (
                scope.organization_id.value
                if scope.organization_id is not None
                else None
            )
            branch_id = (
                scope.branch_id.value if scope.branch_id is not None else None
            )
        except (AttributeError, TypeError) as exc:
            raise ValidationFailed("AuthorizationSubject is structurally invalid.") from exc

        if not user_id or user_id != session_user_id or user_id != membership_user_id:
            raise ValidationFailed("User, Session and Membership ownership must match.")
        if not membership_id or selected_membership_id != membership_id:
            raise ValidationFailed("The selected Membership must match the Session context.")
        if membership_status != "active":
            raise ValidationFailed("Only an active Membership may establish tenant context.")
        if isinstance(context_version, bool) or not isinstance(context_version, int):
            raise ValidationFailed("Session context version must be an integer.")
        if context_version < 1:
            raise ValidationFailed("Session context version must be a positive integer.")

        if scope_kind is ScopeKind.PLATFORM:
            if organization_id is not None or branch_id is not None:
                raise ValidationFailed("PLATFORM scope cannot include tenant identifiers.")
        elif scope_kind is ScopeKind.ORGANIZATION:
            if organization_id is None or branch_id is not None:
                raise ValidationFailed("ORGANIZATION scope requires only an Organization.")
        elif scope_kind is ScopeKind.BRANCH:
            if organization_id is None or branch_id is None:
                raise ValidationFailed("BRANCH scope requires Organization and Branch.")
        else:
            raise ValidationFailed("A recognized explicit ResourceScope is required.")

        return {
            "app.user_id": user_id,
            "app.session_id": session_id,
            "app.membership_id": membership_id,
            "app.context_version": str(context_version),
            "app.scope_type": scope_kind.value,
            "app.organization_id": organization_id or "",
            "app.branch_id": branch_id or "",
        }

    def bind_tenant_context(self, subject: AuthorizationSubject) -> None:
        self._ensure_active()
        if self._subject is not None:
            raise Conflict("Tenant context is immutable for the lifetime of a UnitOfWork.")

        values = self._validate_subject(subject)
        connection = self._connection
        assert connection is not None

        # PostgreSQL's third set_config argument=true makes each value transaction-local.
        # Execute using the already-enlisted Connection, never Engine.connect().
        for setting_name in _CONTEXT_SETTINGS:
            connection.execute(
                text("SELECT set_config(:setting_name, :setting_value, true)"),
                {
                    "setting_name": setting_name,
                    "setting_value": values[setting_name],
                },
            )

        self._subject = subject

    def commit(self) -> None:
        self._ensure_active()
        assert self._transaction is not None
        self._transaction.commit()
        self._state = "committed"

    def rollback(self) -> None:
        self._ensure_active()
        assert self._transaction is not None
        self._transaction.rollback()
        self._state = "rolled_back"

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        try:
            if self._state == "active" and self._transaction is not None:
                if exc_type is None:
                    self._transaction.commit()
                    self._state = "committed"
                else:
                    self._transaction.rollback()
                    self._state = "rolled_back"
        finally:
            if self._session is not None:
                self._session.close()
            self._session = None
            self._connection = None
            self._transaction = None
            self._subject = None
            self._users = None
            self._memberships = None
            self._sessions = None
            self._contacts = None
            self._state = "closed"
        return False


class SqlAlchemyIdentityUnitOfWorkFactory:
    """Create a fresh identity UnitOfWork/Session for every application operation."""

    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory

    def __call__(self) -> SqlAlchemyIdentityUnitOfWork:
        return SqlAlchemyIdentityUnitOfWork(self._session_factory)
