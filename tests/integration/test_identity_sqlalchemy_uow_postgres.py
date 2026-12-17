"""PostgreSQL integration tests for the real identity SQLAlchemy UnitOfWork."""
from __future__ import annotations

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from backend.modules.identity.domain.errors import Conflict, ValidationFailed
from backend.modules.identity.domain.value_objects import (
    ActiveMembershipContext,
    AuthorizationSubject,
    OpaqueReference,
    ResourceScope,
    SessionPrincipal,
    UserPrincipal,
)
from backend.modules.identity.infrastructure.sqlalchemy_uow import (
    SqlAlchemyIdentityUnitOfWorkFactory,
)


DATABASE_URL = os.getenv("HUDOORAK_IDENTITY_REPO_TEST_DATABASE_URL")
ALLOWED_HOSTS = {"localhost", "127.0.0.1", "::1"}
ALLOWED_DATABASES = {"hudoorak_test", "hudoorak_migration_test"}
EXPECTED_LOGIN = "hudoorak_identity_repo_test"
CONTEXT_KEYS = (
    "app.user_id",
    "app.session_id",
    "app.membership_id",
    "app.context_version",
    "app.scope_type",
    "app.organization_id",
    "app.branch_id",
)


def ref(value: str) -> OpaqueReference:
    return OpaqueReference(value)


def make_subject(
    suffix: str,
    scope: ResourceScope | None = None,
    context_version: int = 3,
) -> AuthorizationSubject:
    user_id = f"synthetic-user-{suffix}"
    session_id = f"synthetic-session-{suffix}"
    membership_id = f"synthetic-membership-{suffix}"
    user = UserPrincipal(ref(user_id), "test-assurance")
    session = SessionPrincipal(
        ref(session_id),
        ref(user_id),
        ref(membership_id),
        context_version=context_version,
    )
    membership = ActiveMembershipContext(
        ref(membership_id),
        ref(user_id),
        scope or ResourceScope.branch(
            ref(f"synthetic-org-{suffix}"),
            ref(f"synthetic-branch-{suffix}"),
        ),
        "active",
    )
    return AuthorizationSubject(user=user, session=session, membership=membership)


class _SyntheticRollback(Exception):
    pass


@unittest.skipUnless(
    DATABASE_URL,
    "requires a direct hudoorak_identity_repo_test LOGIN to an allowlisted disposable local PostgreSQL database",
)
class SqlAlchemyIdentityUnitOfWorkPostgreSQLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        url = make_url(DATABASE_URL)
        if url.get_backend_name() != "postgresql":
            raise RuntimeError("Identity UnitOfWork integration tests require PostgreSQL.")
        if url.host not in ALLOWED_HOSTS:
            raise RuntimeError("Refusing a non-local PostgreSQL host.")
        if url.database not in ALLOWED_DATABASES:
            raise RuntimeError("Refusing a database outside the disposable-test allowlist.")
        if url.username != EXPECTED_LOGIN:
            raise RuntimeError("Tests require a direct hudoorak_app LOGIN, never SET ROLE.")

        cls.engine = create_engine(
            DATABASE_URL,
            pool_pre_ping=True,
            pool_size=2,
            max_overflow=0,
            pool_use_lifo=True,
            connect_args={"connect_timeout": 5},
        )
        cls.SessionFactory = sessionmaker(
            bind=cls.engine,
            autoflush=False,
            expire_on_commit=False,
        )
        cls.uow_factory = SqlAlchemyIdentityUnitOfWorkFactory(cls.SessionFactory)

        with cls.engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT current_user,
                           current_database(),
                           r.rolsuper,
                           r.rolcreatedb,
                           r.rolcreaterole,
                           r.rolreplication,
                           r.rolbypassrls
                    FROM pg_roles AS r
                    WHERE r.rolname = current_user
                    """
                )
            ).one()
            if row[0] != EXPECTED_LOGIN or row[1] not in ALLOWED_DATABASES:
                raise AssertionError("Connected identity/database differs from the explicit test allowlist.")
            if tuple(row[2:]) != (False, False, False, False, False):
                raise AssertionError("hudoorak_identity_repo_test must not have elevated PostgreSQL attributes.")
            connection.rollback()

    @classmethod
    def tearDownClass(cls) -> None:
        if hasattr(cls, "engine"):
            cls.engine.dispose()

    @staticmethod
    def read_setting(executor, key: str) -> str | None:
        return executor.execute(
            text("SELECT current_setting(:setting_name, true)"),
            {"setting_name": key},
        ).scalar_one()

    def assert_context_cleared(self, executor) -> None:
        for key in CONTEXT_KEYS:
            self.assertIn(
                self.read_setting(executor, key),
                (None, ""),
                msg=f"{key} leaked after the transaction ended.",
            )

    def test_subject_is_validated_and_context_is_bound_to_session_connection(self) -> None:
        subject = make_subject("same-connection")
        with self.uow_factory() as uow:
            self.assertTrue(uow._session.in_transaction())
            self.assertTrue(uow._connection.in_transaction())
            connection_pid = uow._connection.execute(
                text("SELECT pg_backend_pid()")
            ).scalar_one()
            session_pid = uow._session.execute(
                text("SELECT pg_backend_pid()")
            ).scalar_one()
            self.assertEqual(connection_pid, session_pid)

            uow.bind_tenant_context(subject)
            self.assertEqual(uow.bound_subject, subject)
            self.assertEqual(
                self.read_setting(uow._connection, "app.user_id"),
                subject.user.user_id.value,
            )
            self.assertEqual(
                self.read_setting(uow._session, "app.session_id"),
                subject.session.session_id.value,
            )
            self.assertEqual(
                self.read_setting(uow._session, "app.membership_id"),
                subject.membership.membership_id.value,
            )
            self.assertEqual(
                self.read_setting(uow._connection, "app.context_version"),
                str(subject.session.context_version),
            )

    def test_all_explicit_scope_kinds_are_mapped_to_postgresql(self) -> None:
        cases = (
            (
                "organization",
                ResourceScope.organization(ref("synthetic-org-only")),
                ("ORGANIZATION", "synthetic-org-only", ""),
            ),
            (
                "branch",
                ResourceScope.branch(ref("synthetic-org-branch"), ref("synthetic-branch")),
                ("BRANCH", "synthetic-org-branch", "synthetic-branch"),
            ),
            (
                "platform",
                ResourceScope.platform(),
                ("PLATFORM", "", ""),
            ),
        )
        for suffix, scope, expected in cases:
            with self.subTest(scope=suffix):
                with self.uow_factory() as uow:
                    uow.bind_tenant_context(make_subject(suffix, scope))
                    actual = tuple(
                        self.read_setting(uow._connection, key)
                        for key in (
                            "app.scope_type",
                            "app.organization_id",
                            "app.branch_id",
                        )
                    )
                    self.assertEqual(actual, expected)

    def test_membership_mismatch_and_inactive_membership_are_rejected_before_guc_write(self) -> None:
        valid = make_subject("invalid-subject")
        invalid = object.__new__(AuthorizationSubject)
        object.__setattr__(invalid, "user", valid.user)
        object.__setattr__(
            invalid,
            "session",
            SessionPrincipal(
                ref("synthetic-session-invalid"),
                valid.user.user_id,
                ref("a-different-membership"),
                context_version=valid.session.context_version,
            ),
        )
        object.__setattr__(invalid, "membership", valid.membership)

        inactive = object.__new__(AuthorizationSubject)
        object.__setattr__(inactive, "user", valid.user)
        object.__setattr__(inactive, "session", valid.session)
        object.__setattr__(
            inactive,
            "membership",
            ActiveMembershipContext(
                valid.membership.membership_id,
                valid.membership.user_id,
                valid.membership.scope,
                "suspended",
            ),
        )

        with self.uow_factory() as uow:
            with self.assertRaises(ValidationFailed):
                uow.bind_tenant_context(invalid)
            with self.assertRaises(ValidationFailed):
                uow.bind_tenant_context(inactive)
            for key in CONTEXT_KEYS:
                self.assertIn(self.read_setting(uow._connection, key), (None, ""))

    def test_zero_context_version_is_rejected_before_guc_write(self) -> None:
        valid = make_subject("zero-context-version")
        malformed_session = object.__new__(SessionPrincipal)
        object.__setattr__(malformed_session, "session_id", valid.session.session_id)
        object.__setattr__(malformed_session, "user_id", valid.session.user_id)
        object.__setattr__(
            malformed_session, "active_membership_id",
            valid.session.active_membership_id,
        )
        object.__setattr__(malformed_session, "context_version", 0)
        malformed_subject = object.__new__(AuthorizationSubject)
        object.__setattr__(malformed_subject, "user", valid.user)
        object.__setattr__(malformed_subject, "session", malformed_session)
        object.__setattr__(malformed_subject, "membership", valid.membership)

        with self.uow_factory() as uow:
            with self.assertRaises(ValidationFailed):
                uow.bind_tenant_context(malformed_subject)
            for key in CONTEXT_KEYS:
                self.assertIn(self.read_setting(uow._connection, key), (None, ""))

    def test_tenant_context_cannot_be_replaced_during_one_transaction(self) -> None:
        first = make_subject("immutable-a")
        second = make_subject("immutable-b")
        with self.uow_factory() as uow:
            uow.bind_tenant_context(first)
            before = self.read_setting(uow._connection, "app.organization_id")
            with self.assertRaises(Conflict):
                uow.bind_tenant_context(second)
            self.assertEqual(
                self.read_setting(uow._connection, "app.organization_id"),
                before,
            )
            self.assertEqual(uow.bound_subject, first)

    def test_commit_clears_context_when_same_backend_returns_to_pool(self) -> None:
        subject = make_subject("commit")
        with self.uow_factory() as uow:
            uow.bind_tenant_context(subject)
            backend_pid = uow._connection.execute(
                text("SELECT pg_backend_pid()")
            ).scalar_one()

        with self.engine.connect() as connection:
            self.assertEqual(
                connection.execute(text("SELECT pg_backend_pid()")).scalar_one(),
                backend_pid,
            )
            self.assert_context_cleared(connection)
            connection.rollback()

    def test_exception_rollback_clears_context_when_backend_returns_to_pool(self) -> None:
        subject = make_subject("rollback")
        backend_pid = None
        with self.assertRaises(_SyntheticRollback):
            with self.uow_factory() as uow:
                uow.bind_tenant_context(subject)
                backend_pid = uow._connection.execute(
                    text("SELECT pg_backend_pid()")
                ).scalar_one()
                raise _SyntheticRollback()

        with self.engine.connect() as connection:
            self.assertEqual(
                connection.execute(text("SELECT pg_backend_pid()")).scalar_one(),
                backend_pid,
            )
            self.assert_context_cleared(connection)
            connection.rollback()

    def test_explicit_rollback_closes_unit_of_work_without_committing(self) -> None:
        subject = make_subject("explicit-rollback")
        with self.uow_factory() as uow:
            uow.bind_tenant_context(subject)
            uow.rollback()
            with self.assertRaises(RuntimeError):
                _ = uow.users

    def test_concurrent_tenant_units_of_work_never_share_context(self) -> None:
        barrier = Barrier(2)

        def run(suffix: str):
            subject = make_subject(suffix)
            with self.uow_factory() as uow:
                uow.bind_tenant_context(subject)
                pid = uow._connection.execute(
                    text("SELECT pg_backend_pid()")
                ).scalar_one()
                barrier.wait(timeout=10)
                values = (
                    self.read_setting(uow._session, "app.user_id"),
                    self.read_setting(uow._connection, "app.organization_id"),
                    self.read_setting(uow._session, "app.branch_id"),
                )
                return pid, values, subject

        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(run, "pool-a")
            second = executor.submit(run, "pool-b")
            first_result = first.result(timeout=20)
            second_result = second.result(timeout=20)

        self.assertNotEqual(first_result[0], second_result[0])
        self.assertEqual(
            first_result[1],
            (
                first_result[2].user.user_id.value,
                first_result[2].membership.scope.organization_id.value,
                first_result[2].membership.scope.branch_id.value,
            ),
        )
        self.assertEqual(
            second_result[1],
            (
                second_result[2].user.user_id.value,
                second_result[2].membership.scope.organization_id.value,
                second_result[2].membership.scope.branch_id.value,
            ),
        )

    def test_new_unit_of_work_on_reused_connection_starts_without_previous_context(self) -> None:
        first = make_subject("reuse-first")
        backend_pid = None
        with self.uow_factory() as uow:
            uow.bind_tenant_context(first)
            backend_pid = uow._connection.execute(
                text("SELECT pg_backend_pid()")
            ).scalar_one()

        with self.uow_factory() as uow:
            self.assertEqual(
                uow._connection.execute(text("SELECT pg_backend_pid()")).scalar_one(),
                backend_pid,
            )
            self.assert_context_cleared(uow._connection)
            uow.bind_tenant_context(make_subject("reuse-second"))
            self.assertEqual(
                self.read_setting(uow._connection, "app.user_id"),
                "synthetic-user-reuse-second",
            )


if __name__ == "__main__":
    unittest.main()
