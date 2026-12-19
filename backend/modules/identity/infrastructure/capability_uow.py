"""Capability-bound SQLAlchemy UnitOfWork for HUD-REM-001.

Unlike the legacy GUC binder, this UnitOfWork never accepts a User/Membership/scope
object from application code. PostgreSQL Bootstrap creates the private capability.
All protected repositories must receive this UnitOfWork's Session.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.modules.identity.domain.errors import (
    DependencyUnavailable,
    ValidationFailed,
)
from backend.modules.identity.domain.value_objects import SessionCredential
from backend.modules.identity.infrastructure.postgres_bootstrap import (
    BootstrapSessionContext,
    SqlAlchemyPostgresIdentityBootstrap,
)


class SqlAlchemyCapabilityUnitOfWork:
    """One pinned Session/Connection/transaction and one DB-issued capability."""

    def __init__(
        self,
        session_factory: Callable[[], Session],
        bootstrap_adapter: SqlAlchemyPostgresIdentityBootstrap | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._bootstrap_adapter = bootstrap_adapter or SqlAlchemyPostgresIdentityBootstrap()
        self._session: Session | None = None
        self._transaction: Any = None
        self._connection: Connection | None = None
        self._context: BootstrapSessionContext | None = None
        self._state = "new"

    def __enter__(self) -> "SqlAlchemyCapabilityUnitOfWork":
        if self._state != "new":
            raise RuntimeError("A capability UnitOfWork instance cannot be reused.")
        session: Session | None = None
        try:
            session = self._session_factory()
            transaction = session.begin()
            connection = session.connection()
        except SQLAlchemyError:
            if session is not None:
                session.close()
            self._state = "closed"
            raise DependencyUnavailable(
                "Identity persistence is temporarily unavailable."
            ) from None
        except Exception:
            if session is not None:
                session.close()
            self._state = "closed"
            raise
        self._session = session
        self._transaction = transaction
        self._connection = connection
        self._state = "active"
        return self

    def _ensure_active(self) -> None:
        if (
            self._state != "active"
            or self._session is None
            or self._transaction is None
            or not self._transaction.is_active
        ):
            raise RuntimeError("The capability UnitOfWork has no active transaction.")

    @property
    def session(self) -> Session:
        self._ensure_active()
        if self._context is None:
            raise RuntimeError("Protected repositories are unavailable before Bootstrap.")
        assert self._session is not None
        return self._session

    @property
    def connection(self) -> Connection:
        self._ensure_active()
        if self._context is None:
            raise RuntimeError("The database capability has not been established.")
        assert self._connection is not None
        return self._connection

    @property
    def context(self) -> BootstrapSessionContext | None:
        return self._context

    def acquire_platform_lifecycle_gate(self) -> None:
        """Take the fixed exclusive lifecycle lock before establishing a capability."""
        self._ensure_active()
        if self._context is not None:
            raise RuntimeError("The lifecycle gate must be acquired before Bootstrap.")
        assert self._connection is not None
        try:
            self._connection.execute(
                text(
                    "SELECT pg_advisory_xact_lock("
                    "pg_catalog.hashtextextended('hudoorak:identity:lifecycle', 20261215))"
                )
            )
        except SQLAlchemyError:
            raise DependencyUnavailable(
                "Identity persistence is temporarily unavailable."
            ) from None

    def bootstrap(self, credential: SessionCredential) -> BootstrapSessionContext:
        self._ensure_active()
        if self._context is not None:
            raise ValidationFailed("A capability may be established only once per transaction.")
        assert self._session is not None
        assert self._connection is not None
        try:
            context = self._bootstrap_adapter.bootstrap(self._session, credential)
            if self._session.connection() is not self._connection:
                raise RuntimeError("Bootstrap changed the UnitOfWork's enlisted Connection.")
            self._context = context
            return context
        except BaseException:
            # Fail closed even if an upstream dependency catches the exception.
            assert self._transaction is not None
            if self._transaction.is_active:
                self._transaction.rollback()
            self._state = "failed"
            raise

    def commit(self) -> None:
        self._ensure_active()
        if self._context is None:
            raise RuntimeError("Cannot commit a capability UnitOfWork before Bootstrap.")
        assert self._transaction is not None
        try:
            self._transaction.commit()
        except SQLAlchemyError:
            if self._transaction.is_active:
                self._transaction.rollback()
            self._state = "failed"
            raise DependencyUnavailable(
                "Identity persistence is temporarily unavailable."
            ) from None
        self._state = "committed"

    def rollback(self) -> None:
        self._ensure_active()
        assert self._transaction is not None
        self._transaction.rollback()
        self._state = "rolled_back"

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        try:
            if self._state == "active" and self._transaction is not None:
                if exc_type is None and self._context is not None:
                    try:
                        self._transaction.commit()
                    except SQLAlchemyError:
                        if self._transaction.is_active:
                            self._transaction.rollback()
                        self._state = "failed"
                        raise DependencyUnavailable(
                            "Identity persistence is temporarily unavailable."
                        ) from None
                    self._state = "committed"
                else:
                    self._transaction.rollback()
                    self._state = "rolled_back"
                    if exc_type is None:
                        raise RuntimeError(
                            "Capability UnitOfWork exited without successful Bootstrap."
                        )
        finally:
            if self._session is not None:
                self._session.close()
            self._session = None
            self._connection = None
            self._transaction = None
            self._context = None
            if self._state != "failed":
                self._state = "closed"
        return False


class SqlAlchemyCapabilityUnitOfWorkFactory:
    def __init__(
        self,
        session_factory: Callable[[], Session],
        bootstrap_adapter: SqlAlchemyPostgresIdentityBootstrap | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._bootstrap_adapter = bootstrap_adapter

    def __call__(self) -> SqlAlchemyCapabilityUnitOfWork:
        return SqlAlchemyCapabilityUnitOfWork(
            self._session_factory,
            bootstrap_adapter=self._bootstrap_adapter,
        )
