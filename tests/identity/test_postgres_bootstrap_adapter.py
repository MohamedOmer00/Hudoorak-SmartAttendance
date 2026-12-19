"""Unit tests for digest/bootstrap boundaries and capability UnitOfWork lifecycle."""
from __future__ import annotations

import hashlib
import unittest
from uuid import UUID

from backend.modules.identity.domain.errors import (
    DependencyUnavailable,
    Unauthenticated,
    ValidationFailed,
)
from backend.modules.identity.domain.value_objects import SessionCredential
from backend.database import engine as application_engine
from sqlalchemy.exc import SQLAlchemyError
from backend.modules.identity.infrastructure.capability_uow import (
    SqlAlchemyCapabilityUnitOfWork,
)
from backend.modules.identity.infrastructure.postgres_bootstrap import (
    BootstrapSessionContext,
    Sha256SessionDigestAdapter,
    SqlAlchemyPostgresIdentityBootstrap,
)
from backend.modules.identity.infrastructure.session_lifecycle import (
    SqlAlchemyPostgresSessionLifecycle,
)


SESSION_ID = UUID("10000000-0000-0000-0000-000000000001")
USER_ID = UUID("20000000-0000-0000-0000-000000000002")
MEMBERSHIP_ID = UUID("30000000-0000-0000-0000-000000000003")
CONTEXT = BootstrapSessionContext(
    session_id=SESSION_ID,
    user_id=USER_ID,
    membership_id=MEMBERSHIP_ID,
    scope_type="branch",
    organization_id=17,
    branch_id=23,
    context_version=4,
    context_kind="tenant_membership",
)


class FakeMappings:
    def __init__(self, row):
        self.row = row

    def one_or_none(self):
        return self.row


class FakeResult:
    def __init__(self, row):
        self.row = row

    def mappings(self):
        return FakeMappings(self.row)


class FakeConnection:
    def __init__(self, bootstrap_row=None, capability_row=None, error=None):
        self.bootstrap_row = bootstrap_row
        self.capability_row = capability_row
        self.error = error
        self.calls = []

    def execute(self, statement, params=None):
        sql = str(statement)
        self.calls.append((sql, params))
        if self.error is not None:
            raise self.error
        if "identity.resolve_session_bootstrap" in sql:
            return FakeResult(self.bootstrap_row)
        if "private_auth.current_request_context" in sql:
            return FakeResult(self.capability_row)
        raise AssertionError("Unexpected SQL was executed.")


class FakeTransaction:
    def __init__(self):
        self.is_active = True
        self.commits = 0
        self.rollbacks = 0

    def commit(self):
        self.commits += 1
        self.is_active = False

    def rollback(self):
        self.rollbacks += 1
        self.is_active = False


class FakeSession:
    def __init__(self, connection):
        self._connection = connection
        self._transaction = None
        self.closed = False

    def begin(self):
        self._transaction = FakeTransaction()
        return self._transaction

    def connection(self):
        return self._connection

    def in_transaction(self):
        return self._transaction is not None and self._transaction.is_active

    def close(self):
        self.closed = True


class StubBootstrap:
    def __init__(self, result=CONTEXT, error=None):
        self.result = result
        self.error = error
        self.session_seen = None

    def bootstrap(self, session, credential):
        self.session_seen = session
        if self.error is not None:
            raise self.error
        return self.result


def bootstrap_row():
    return {
        "resolved_session_id": SESSION_ID,
        "resolved_user_id": USER_ID,
        "resolved_membership_id": MEMBERSHIP_ID,
        "resolved_scope_type": "branch",
        "resolved_organization_id": 17,
        "resolved_branch_id": 23,
        "resolved_context_version": 4,
        "resolved_context_kind": "tenant_membership",
    }


def capability_row():
    return {"context_kind": "tenant_membership", "scope_type": "branch", "organization_id": 17, "branch_id": 23}


class SessionDigestTests(unittest.TestCase):
    def test_application_engine_hides_bound_parameters(self):
        self.assertTrue(application_engine.hide_parameters)

    def test_bootstrap_database_error_is_replaced_with_safe_dependency_error(self):
        credential = SessionCredential("opaque-session-secret")
        digest = hashlib.sha256(credential.value.encode("utf-8")).digest()
        connection = FakeConnection(
            error=SQLAlchemyError(f"driver failure with sensitive digest {digest.hex()}")
        )
        session = FakeSession(connection)
        session.begin()

        with self.assertRaises(DependencyUnavailable) as caught:
            SqlAlchemyPostgresIdentityBootstrap().bootstrap(session, credential)

        self.assertEqual(
            str(caught.exception),
            "Identity persistence is temporarily unavailable.",
        )
        self.assertNotIn(credential.value, str(caught.exception))
        self.assertNotIn(digest.hex(), str(caught.exception))
    def test_digest_matches_utf8_sha256_and_is_32_bytes(self):
        credential = SessionCredential("opaque-session-secret")
        digest = Sha256SessionDigestAdapter().digest(credential)
        self.assertEqual(
            digest,
            hashlib.sha256(b"opaque-session-secret").digest(),
        )
        self.assertEqual(len(digest), 32)
        self.assertNotIn("opaque-session-secret", repr(credential))


class PostgreSQLBootstrapAdapterTests(unittest.TestCase):
    def test_bootstrap_passes_only_digest_and_verifies_database_capability(self):
        connection = FakeConnection(bootstrap_row(), capability_row())
        session = FakeSession(connection)
        session.begin()
        credential = SessionCredential("opaque-session-secret")

        result = SqlAlchemyPostgresIdentityBootstrap().bootstrap(session, credential)

        self.assertEqual(result, CONTEXT)
        self.assertEqual(len(connection.calls), 2)
        first_sql, first_params = connection.calls[0]
        self.assertIn("identity.resolve_session_bootstrap", first_sql)
        self.assertEqual(
            first_params,
            {"session_secret_digest": hashlib.sha256(b"opaque-session-secret").digest()},
        )
        self.assertIn("private_auth.current_request_context", connection.calls[1][0])
        self.assertNotIn("opaque-session-secret", repr(connection.calls))

    def test_invalid_or_missing_session_returns_unauthenticated(self):
        connection = FakeConnection(None, None)
        session = FakeSession(connection)
        session.begin()
        with self.assertRaises(Unauthenticated):
            SqlAlchemyPostgresIdentityBootstrap().bootstrap(
                session, SessionCredential("not-valid")
            )
        self.assertEqual(len(connection.calls), 1)

    def test_capability_scope_mismatch_fails_closed(self):
        wrong_capability = {
            "scope_type": "branch",
            "organization_id": 17,
            "branch_id": 99,
        }
        connection = FakeConnection(bootstrap_row(), wrong_capability)
        session = FakeSession(connection)
        session.begin()
        with self.assertRaises(ValidationFailed):
            SqlAlchemyPostgresIdentityBootstrap().bootstrap(
                session, SessionCredential("opaque-session-secret")
            )

    def test_organization_scope_is_supported_without_a_branch_identifier(self):
        row = bootstrap_row()
        row["resolved_scope_type"] = "organization"
        row["resolved_branch_id"] = None
        connection = FakeConnection(
            row,
            {"context_kind": "tenant_membership", "scope_type": "organization",
             "organization_id": 17, "branch_id": None},
        )
        session = FakeSession(connection)
        session.begin()
        result = SqlAlchemyPostgresIdentityBootstrap().bootstrap(
            session, SessionCredential("opaque-session-secret")
        )
        self.assertEqual(result.scope_type, "organization")
        self.assertIsNone(result.branch_id)

    def test_account_only_context_has_no_tenant_scope(self):
        row = bootstrap_row()
        row["resolved_membership_id"] = None
        row["resolved_scope_type"] = None
        row["resolved_organization_id"] = None
        row["resolved_branch_id"] = None
        row["resolved_context_kind"] = "account_only"
        capability = {"context_kind": "account_only", "scope_type": None,
                      "organization_id": None, "branch_id": None}
        connection = FakeConnection(row, capability)
        session = FakeSession(connection)
        session.begin()
        result = SqlAlchemyPostgresIdentityBootstrap().bootstrap(
            session, SessionCredential("opaque-session-secret")
        )
        self.assertEqual(result.context_kind, "account_only")
        self.assertIsNone(result.membership_id)
        self.assertIsNone(result.organization_id)
        self.assertIsNone(result.branch_id)


class CapabilityUnitOfWorkTests(unittest.TestCase):
    def test_protected_session_is_unavailable_until_bootstrap(self):
        connection = FakeConnection()
        session = FakeSession(connection)
        uow = SqlAlchemyCapabilityUnitOfWork(lambda: session, StubBootstrap())
        with uow:
            with self.assertRaises(RuntimeError):
                _ = uow.session
            self.assertEqual(uow.bootstrap(SessionCredential("secret")), CONTEXT)
            self.assertIs(uow.session, session)
            self.assertIs(uow.connection, connection)
        self.assertEqual(session._transaction.commits, 1)
        self.assertTrue(session.closed)

    def test_bootstrap_failure_rolls_back_and_closes(self):
        connection = FakeConnection()
        session = FakeSession(connection)
        uow = SqlAlchemyCapabilityUnitOfWork(
            lambda: session,
            StubBootstrap(error=Unauthenticated("invalid")),
        )
        with self.assertRaises(Unauthenticated):
            with uow:
                uow.bootstrap(SessionCredential("secret"))
        self.assertEqual(session._transaction.rollbacks, 1)
        self.assertTrue(session.closed)

    def test_exit_without_bootstrap_rolls_back_and_fails(self):
        connection = FakeConnection()
        session = FakeSession(connection)
        uow = SqlAlchemyCapabilityUnitOfWork(lambda: session, StubBootstrap())
        with self.assertRaises(RuntimeError):
            with uow:
                pass
        self.assertEqual(session._transaction.rollbacks, 1)
        self.assertTrue(session.closed)

    def test_unit_of_work_passes_its_exact_session_to_bootstrap(self):
        connection = FakeConnection()
        session = FakeSession(connection)
        bootstrap = StubBootstrap()
        uow = SqlAlchemyCapabilityUnitOfWork(lambda: session, bootstrap)
        with uow:
            uow.bootstrap(SessionCredential("secret"))
            self.assertIs(bootstrap.session_seen, session)
            self.assertIs(uow.connection, session.connection())



class SessionRotationAdapterTests(unittest.TestCase):
    def test_rotation_binds_only_sha256_digests_and_returns_new_opaque_tokens(self):
        class Result:
            def mappings(self):
                return self

            def one_or_none(self):
                return {
                    "rotated_session_id": SESSION_ID,
                    "rotated_secret_version": 2,
                }

        class RotationSession:
            def __init__(self):
                self.params = None

            def in_transaction(self):
                return True

            def execute(self, statement, params):
                self.params = params
                return Result()

        session = RotationSession()
        current = SessionCredential("current-secret")
        result = SqlAlchemyPostgresSessionLifecycle().rotate(
            session, current, "current-csrf"
        )
        self.assertEqual(result.session_id, SESSION_ID)
        self.assertEqual(result.secret_version, 2)
        self.assertNotEqual(result.session_secret, current.value)
        self.assertEqual(
            session.params["current_secret_digest"],
            hashlib.sha256(b"current-secret").digest(),
        )
        self.assertEqual(
            session.params["current_csrf_digest"],
            hashlib.sha256(b"current-csrf").digest(),
        )
        self.assertEqual(len(session.params["new_secret_digest"]), 32)
        self.assertEqual(len(session.params["new_csrf_digest"]), 32)
        self.assertNotIn(current.value, repr(session.params))
        self.assertNotIn(result.session_secret, repr(result))
        self.assertNotIn(result.csrf_token, repr(result))

    def test_rotation_requires_active_transaction_and_csrf_proof(self):
        class InactiveSession:
            def in_transaction(self):
                return False

        with self.assertRaises(RuntimeError):
            SqlAlchemyPostgresSessionLifecycle().rotate(
                InactiveSession(), SessionCredential("secret"), "csrf"
            )

        class ActiveSession:
            def in_transaction(self):
                return True

        with self.assertRaises(ValidationFailed):
            SqlAlchemyPostgresSessionLifecycle().rotate(
                ActiveSession(), SessionCredential("secret"), " "
            )

if __name__ == "__main__":
    unittest.main()
