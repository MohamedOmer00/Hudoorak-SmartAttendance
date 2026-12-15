"""PostgreSQL integration tests for transaction-local tenant-context mechanics.

These tests exercise PostgreSQL and SQLAlchemy connection-pool behavior through a
direct hudoorak_app LOGIN. They do NOT test a Hudoorak identity adapter, an RLS
policy, or a trusted membership resolver (those do not exist yet).

Set HUDOORAK_TENANT_CONTEXT_TEST_APP_DATABASE_URL to a disposable local PostgreSQL
database. The test refuses non-local hosts, non-allowlisted databases, and any
login other than hudoorak_app. It performs only SELECTs and transaction-local
set_config() calls; no persistent schema or row changes are made.
"""
from __future__ import annotations

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


DATABASE_URL = os.getenv("HUDOORAK_TENANT_CONTEXT_TEST_APP_DATABASE_URL")
ALLOWED_HOSTS = {"localhost", "127.0.0.1", "::1"}
ALLOWED_DATABASES = {"hudoorak_test", "hudoorak_migration_test"}
EXPECTED_LOGIN = "hudoorak_app"
CONTEXT_KEYS = (
    "app.user_id",
    "app.session_id",
    "app.membership_id",
    "app.organization_id",
    "app.scope_type",
    "app.branch_id",
)


class _SyntheticRollback(Exception):
    """Used to prove rollback cleanup without changing persistent database state."""


@unittest.skipUnless(
    DATABASE_URL,
    "requires a direct hudoorak_app LOGIN to an allowlisted disposable local PostgreSQL database",
)
class PostgreSQLTenantContextMechanicsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        url = make_url(DATABASE_URL)
        if url.get_backend_name() != "postgresql":
            raise RuntimeError("Tenant-context mechanics tests require PostgreSQL.")
        if url.host not in ALLOWED_HOSTS:
            raise RuntimeError("Refusing a non-local PostgreSQL host for this test suite.")
        if url.database not in ALLOWED_DATABASES:
            raise RuntimeError("Refusing a database that is not on the disposable-test allowlist.")
        if url.username != EXPECTED_LOGIN:
            raise RuntimeError("The test must connect using a direct hudoorak_app LOGIN.")

        cls.engine = create_engine(
            DATABASE_URL,
            pool_pre_ping=True,
            pool_size=2,
            max_overflow=0,
            connect_args={"connect_timeout": 5},
        )
        with cls.engine.connect() as connection:
            identity = connection.execute(
                text(
                    """
                    SELECT current_user AS login_name,
                           current_database() AS database_name,
                           role.rolsuper,
                           role.rolcreatedb,
                           role.rolcreaterole,
                           role.rolreplication,
                           role.rolbypassrls
                    FROM pg_roles AS role
                    WHERE role.rolname = current_user
                    """
                )
            ).mappings().one()
            if identity["login_name"] != EXPECTED_LOGIN:
                raise AssertionError("PostgreSQL did not authenticate as hudoorak_app.")
            if identity["database_name"] not in ALLOWED_DATABASES:
                raise AssertionError("Connected database is outside the test allowlist.")
            elevated = (
                identity["rolsuper"],
                identity["rolcreatedb"],
                identity["rolcreaterole"],
                identity["rolreplication"],
                identity["rolbypassrls"],
            )
            if any(elevated):
                raise AssertionError("hudoorak_app must not have elevated PostgreSQL role attributes.")
            connection.rollback()

    @classmethod
    def tearDownClass(cls) -> None:
        if hasattr(cls, "engine"):
            cls.engine.dispose()

    @staticmethod
    def set_local_context(connection, **values: str) -> None:
        allowed = {
            "user_id",
            "session_id",
            "membership_id",
            "organization_id",
            "scope_type",
            "branch_id",
        }
        unknown = set(values) - allowed
        if unknown:
            raise ValueError(f"Unknown tenant context keys: {sorted(unknown)}")
        for key, value in values.items():
            connection.execute(
                text("SELECT set_config(:setting_name, :setting_value, true)"),
                {
                    "setting_name": f"app.{key}",
                    "setting_value": value,
                },
            )

    @staticmethod
    def current_setting(connection, setting_name: str) -> str | None:
        return connection.execute(
            text("SELECT current_setting(:setting_name, true)"),
            {"setting_name": setting_name},
        ).scalar_one()

    def assert_context_cleared(self, connection) -> None:
        for setting_name in CONTEXT_KEYS:
            value = self.current_setting(connection, setting_name)
            self.assertIn(
                value,
                (None, ""),
                msg=f"{setting_name} leaked beyond its transaction: {value!r}",
            )

    def test_login_is_direct_hudoorak_app_and_not_privileged(self) -> None:
        with self.engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT current_user,
                           rolsuper,
                           rolcreatedb,
                           rolcreaterole,
                           rolreplication,
                           rolbypassrls
                    FROM pg_roles
                    WHERE rolname = current_user
                    """
                )
            ).one()
            self.assertEqual(row[0], EXPECTED_LOGIN)
            self.assertEqual(tuple(row[1:]), (False, False, False, False, False))
            connection.rollback()

    def test_transaction_local_context_is_visible_then_cleared_after_commit_on_same_backend(self) -> None:
        with self.engine.connect() as connection:
            backend_pid = connection.execute(text("SELECT pg_backend_pid()")).scalar_one()
            connection.rollback()

            with connection.begin():
                self.set_local_context(
                    connection,
                    user_id="synthetic-user-a",
                    session_id="synthetic-session-a",
                    membership_id="synthetic-membership-a",
                    organization_id="synthetic-org-a",
                    scope_type="BRANCH",
                    branch_id="synthetic-branch-a",
                )
                self.assertEqual(
                    self.current_setting(connection, "app.organization_id"),
                    "synthetic-org-a",
                )
                self.assertEqual(
                    self.current_setting(connection, "app.membership_id"),
                    "synthetic-membership-a",
                )

            with connection.begin():
                self.assertEqual(
                    connection.execute(text("SELECT pg_backend_pid()")).scalar_one(),
                    backend_pid,
                    "The same physical PostgreSQL backend should be reused in this checkout.",
                )
                self.assert_context_cleared(connection)

    def test_rollback_clears_transaction_local_context(self) -> None:
        with self.engine.connect() as connection:
            with self.assertRaises(_SyntheticRollback):
                with connection.begin():
                    self.set_local_context(
                        connection,
                        organization_id="synthetic-org-rollback",
                        scope_type="ORGANIZATION",
                    )
                    self.assertEqual(
                        self.current_setting(connection, "app.organization_id"),
                        "synthetic-org-rollback",
                    )
                    raise _SyntheticRollback()

            with connection.begin():
                self.assert_context_cleared(connection)

    def test_savepoint_rollback_restores_outer_transaction_context(self) -> None:
        with self.engine.connect() as connection:
            with connection.begin():
                self.set_local_context(
                    connection,
                    organization_id="synthetic-org-parent",
                    scope_type="ORGANIZATION",
                )
                try:
                    with connection.begin_nested():
                        self.set_local_context(
                            connection,
                            organization_id="synthetic-org-nested",
                            scope_type="ORGANIZATION",
                        )
                        self.assertEqual(
                            self.current_setting(connection, "app.organization_id"),
                            "synthetic-org-nested",
                        )
                        raise _SyntheticRollback()
                except _SyntheticRollback:
                    pass

                self.assertEqual(
                    self.current_setting(connection, "app.organization_id"),
                    "synthetic-org-parent",
                    "Rolling back a savepoint must restore the outer context.",
                )

    def test_two_pooled_connections_do_not_share_transaction_local_context(self) -> None:
        barrier = Barrier(2)

        def request(organization_id: str, branch_id: str):
            with self.engine.begin() as connection:
                backend_pid = connection.execute(
                    text("SELECT pg_backend_pid()")
                ).scalar_one()
                self.set_local_context(
                    connection,
                    organization_id=organization_id,
                    branch_id=branch_id,
                    scope_type="BRANCH",
                )
                barrier.wait(timeout=10)
                observed = (
                    self.current_setting(connection, "app.organization_id"),
                    self.current_setting(connection, "app.branch_id"),
                )
                return backend_pid, observed

        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(request, "synthetic-org-a", "synthetic-branch-a")
            second = executor.submit(request, "synthetic-org-b", "synthetic-branch-b")
            first_result = first.result(timeout=20)
            second_result = second.result(timeout=20)

        self.assertNotEqual(first_result[0], second_result[0])
        self.assertEqual(first_result[1], ("synthetic-org-a", "synthetic-branch-a"))
        self.assertEqual(second_result[1], ("synthetic-org-b", "synthetic-branch-b"))

    def test_direct_app_login_can_set_arbitrary_custom_guc(self) -> None:
        """Document the shared-credential threat boundary; this is NOT a security pass."""
        with self.engine.begin() as connection:
            value = connection.execute(
                text("SELECT set_config('app.organization_id', :value, true)"),
                {"value": "synthetic-forged-org"},
            ).scalar_one()
            self.assertEqual(value, "synthetic-forged-org")
            self.assertEqual(
                self.current_setting(connection, "app.organization_id"),
                "synthetic-forged-org",
            )


if __name__ == "__main__":
    unittest.main()
