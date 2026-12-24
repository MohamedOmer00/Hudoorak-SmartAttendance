"""Dialect-aware transaction and locking helpers for gate write services."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session, sessionmaker

from backend.models.audit_event import AuditEvent
from backend.models.local_gate_audit_event import LocalGateAuditEvent


SUPPORTED_DIALECTS = frozenset({"postgresql", "sqlite"})


@contextmanager
def gate_write_transaction(session_factory: sessionmaker) -> Iterator[Session]:
    """Open an atomic gate write transaction with the correct database lock.

    PostgreSQL uses row locks and transaction-scoped advisory locks.
    SQLite acquires a RESERVED write lock before the first read so competing
    local writers cannot both validate against the same old gate state.
    """
    session = session_factory()
    transaction = None
    try:
        dialect_name = session.get_bind().dialect.name
        if dialect_name not in SUPPORTED_DIALECTS:
            raise RuntimeError(f"Unsupported gate-attendance database dialect: {dialect_name}")

        transaction = session.begin()
        if dialect_name == "sqlite":
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")

        yield session
        transaction.commit()
    except BaseException:
        if transaction is not None and transaction.is_active:
            transaction.rollback()
        raise
    finally:
        session.close()


def insert_for_session(session: Session, model: Any):
    """Return the dialect's native INSERT construct for supported gate stores."""
    dialect_name = session.get_bind().dialect.name
    if dialect_name == "postgresql":
        return pg_insert(model)
    if dialect_name == "sqlite":
        return sqlite_insert(model)
    raise RuntimeError(f"Unsupported gate-attendance database dialect: {dialect_name}")


def lock_idempotency_key(session: Session, *, namespace: str, identifier: str) -> None:
    """Serialize an idempotency key across concurrent writers."""
    dialect_name = session.get_bind().dialect.name
    if dialect_name == "postgresql":
        session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": f"{namespace}:{identifier}"},
        )
        return
    if dialect_name == "sqlite":
        # gate_write_transaction already holds SQLite's database-level write lock.
        return
    raise RuntimeError(f"Unsupported gate-attendance database dialect: {dialect_name}")


def lock_row_query_if_supported(session: Session, statement: Any):
    """Apply SELECT FOR UPDATE on PostgreSQL; SQLite is serialized by BEGIN IMMEDIATE."""
    dialect_name = session.get_bind().dialect.name
    if dialect_name == "postgresql":
        return statement.with_for_update()
    if dialect_name == "sqlite":
        return statement
    raise RuntimeError(f"Unsupported gate-attendance database dialect: {dialect_name}")


def audit_model_for_session(session: Session):
    """Select central or local audit evidence without weakening transaction atomicity."""
    dialect_name = session.get_bind().dialect.name
    if dialect_name == "postgresql":
        return AuditEvent
    if dialect_name == "sqlite":
        return LocalGateAuditEvent
    raise RuntimeError(f"Unsupported gate-attendance database dialect: {dialect_name}")
