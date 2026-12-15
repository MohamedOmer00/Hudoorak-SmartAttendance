"""Direct-login tests for the synthetic trusted PostgreSQL request-context proof.

The fixture creates only synthetic schemas in a disposable PostgreSQL 18 CI database.
Application-path assertions always connect directly as hudoorak_app; never SET ROLE.
"""
from __future__ import annotations

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import psycopg
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

APP_URL = os.getenv("HUDOORAK_TRUSTED_CONTEXT_TEST_APP_DATABASE_URL")
ADMIN_URL = os.getenv("HUDOORAK_TRUSTED_CONTEXT_TEST_ADMIN_DATABASE_URL")
EXPECTED_LOGIN = "hudoorak_app"
ALLOWED_DATABASES = {"hudoorak_trusted_context_test"}
ALLOWED_HOSTS = {"localhost", "127.0.0.1", "::1"}
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "trusted_postgres_context.sql"

DIGEST_A = bytes.fromhex("a1" * 32)
DIGEST_B = bytes.fromhex("b2" * 32)
DIGEST_REVOKED = bytes.fromhex("c3" * 32)
DIGEST_EXPIRED = bytes.fromhex("d4" * 32)
DIGEST_STALE_CREDENTIAL = bytes.fromhex("e5" * 32)
DIGEST_DISABLED_USER = bytes.fromhex("f6" * 32)
DIGEST_INACTIVE_ORG = bytes.fromhex("17" * 32)
DIGEST_INACTIVE_BRANCH = bytes.fromhex("18" * 32)
DIGEST_ABSOLUTE_EXPIRED = bytes.fromhex("2b" * 32)
DIGEST_NONE_CONTEXT = bytes.fromhex("2c" * 32)
DIGEST_PLATFORM_CONTEXT = bytes.fromhex("2d" * 32)


def as_libpq_url(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


@unittest.skipUnless(
    APP_URL and ADMIN_URL,
    "requires disposable PostgreSQL admin and direct hudoorak_app URLs",
)
class TrustedPostgreSQLContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        app = make_url(APP_URL)
        admin = make_url(ADMIN_URL)
        for url, label in ((app, "application"), (admin, "admin")):
            if url.get_backend_name() != "postgresql":
                raise RuntimeError(f"{label} test URL must use PostgreSQL.")
            if url.host not in ALLOWED_HOSTS or url.database not in ALLOWED_DATABASES:
                raise RuntimeError(f"Refusing {label} URL outside disposable local CI allowlist.")
        if app.username != EXPECTED_LOGIN:
            raise RuntimeError("Application assertions require a direct hudoorak_app LOGIN.")
        if admin.username != "postgres":
            raise RuntimeError("Fixture setup/cleanup requires the isolated CI postgres admin.")

        fixture_sql = FIXTURE.read_text(encoding="utf-8")
        with psycopg.connect(as_libpq_url(ADMIN_URL), autocommit=True) as admin_connection:
            identity = admin_connection.execute(
                "SELECT current_user, current_database()"
            ).fetchone()
            if identity != ("postgres", "hudoorak_trusted_context_test"):
                raise RuntimeError("Refusing to provision outside the exact disposable CI database.")
            # One simple-query batch preserves PL/pgSQL bodies and transaction boundaries.
            admin_connection.execute(fixture_sql, prepare=False)

        cls.engine = create_engine(
            APP_URL,
            pool_pre_ping=True,
            pool_size=2,
            max_overflow=0,
            connect_args={"connect_timeout": 5},
        )
        with cls.engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT current_user, session_user, current_database(),
                           r.rolsuper, r.rolcreatedb, r.rolcreaterole,
                           r.rolreplication, r.rolbypassrls
                    FROM pg_roles AS r
                    WHERE r.rolname = current_user
                    """
                )
            ).one()
            if tuple(row[:3]) != (
                "hudoorak_app", "hudoorak_app", "hudoorak_trusted_context_test"
            ):
                raise AssertionError("Application test connection is not a direct hudoorak_app login.")
            if tuple(row[3:]) != (False, False, False, False, False):
                raise AssertionError("hudoorak_app has an elevated PostgreSQL role attribute.")
            connection.rollback()

    @classmethod
    def tearDownClass(cls) -> None:
        if hasattr(cls, "engine"):
            cls.engine.dispose()
        if ADMIN_URL:
            with psycopg.connect(as_libpq_url(ADMIN_URL), autocommit=True) as admin_connection:
                admin_connection.execute(
                    """
                    DROP SCHEMA IF EXISTS app_data CASCADE;
                    DROP SCHEMA IF EXISTS private_auth CASCADE;
                    DROP SCHEMA IF EXISTS identity CASCADE;
                    DROP SCHEMA IF EXISTS tenant CASCADE;
                    """
                )
                remaining = admin_connection.execute(
                    """
                    SELECT nspname
                    FROM pg_namespace
                    WHERE nspname IN ('app_data', 'private_auth', 'identity', 'tenant')
                    """
                ).fetchall()
                if remaining:
                    raise AssertionError(f"Synthetic schemas remain after cleanup: {remaining!r}")

    @staticmethod
    def bootstrap(connection, digest: bytes):
        return connection.execute(
            text("SELECT * FROM identity.resolve_session_bootstrap(:digest)"),
            {"digest": digest},
        ).mappings().all()

    @staticmethod
    def records(connection) -> list[str]:
        return list(
            connection.execute(
                text(
                    "SELECT event_label FROM app_data.attendance_records "
                    "ORDER BY attendance_id"
                )
            ).scalars()
        )

    def assert_no_context(self, connection) -> None:
        token = connection.execute(
            text("SELECT current_setting('app.request_context_id', true)")
        ).scalar_one()
        self.assertIn(token, (None, ""))

    def test_direct_application_login_is_nonprivileged(self) -> None:
        with self.engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT current_user, session_user,
                           rolsuper, rolcreatedb, rolcreaterole,
                           rolreplication, rolbypassrls
                    FROM pg_roles WHERE rolname = current_user
                    """
                )
            ).one()
            self.assertEqual(tuple(row[:2]), ("hudoorak_app", "hudoorak_app"))
            self.assertEqual(tuple(row[2:]), (False, False, False, False, False))
            connection.rollback()

    def test_only_narrow_function_paths_are_granted_not_identity_table_reads(self) -> None:
        with self.engine.connect() as connection:
            grants = connection.execute(
                text(
                    """
                    SELECT
                      has_function_privilege(
                        current_user,
                        'identity.resolve_session_bootstrap(bytea)',
                        'EXECUTE'
                      ),
                      has_function_privilege(
                        current_user,
                        'private_auth.current_request_context()',
                        'EXECUTE'
                      ),
                      has_table_privilege(current_user, 'identity.users', 'SELECT'),
                      has_table_privilege(current_user, 'identity.sessions', 'SELECT'),
                      has_table_privilege(current_user, 'identity.memberships', 'SELECT'),
                      has_table_privilege(current_user, 'private_auth.request_contexts', 'SELECT'),
                      has_table_privilege(current_user, 'private_auth.request_contexts', 'INSERT')
                    """
                )
            ).one()
            self.assertEqual(tuple(grants), (True, True, False, False, False, False, False))
            connection.rollback()

    def test_direct_reads_of_identity_and_private_context_tables_are_denied(self) -> None:
        statements = (
            "SELECT * FROM identity.users",
            "SELECT * FROM identity.sessions",
            "SELECT * FROM identity.memberships",
            "SELECT * FROM tenant.organizations",
            "SELECT * FROM tenant.branches",
            "SELECT * FROM private_auth.request_contexts",
        )
        for statement in statements:
            with self.subTest(statement=statement):
                with self.engine.connect() as connection:
                    with self.assertRaises(DBAPIError):
                        connection.execute(text(statement))
                    connection.rollback()

    def test_valid_session_binds_one_branch_and_rls_returns_only_selected_membership_scope(self) -> None:
        with self.engine.begin() as connection:
            backend_pid = connection.execute(text("SELECT pg_backend_pid()")).scalar_one()
            transaction_id = connection.execute(text("SELECT pg_current_xact_id()")).scalar_one()
            result = self.bootstrap(connection, DIGEST_A)
            self.assertEqual(len(result), 1)
            row = result[0]
            self.assertEqual(set(row.keys()), {
                "resolved_session_id", "resolved_user_id", "resolved_membership_id",
                "resolved_scope_kind", "resolved_organization_id", "resolved_branch_id",
                "resolved_context_version",
            })
            self.assertEqual(str(row["resolved_membership_id"]), "00000000-0000-4000-8000-000000000101")
            self.assertEqual(row["resolved_scope_kind"], "branch")
            self.assertEqual(row["resolved_organization_id"], 10)
            self.assertEqual(row["resolved_branch_id"], 101)
            self.assertEqual(row["resolved_context_version"], 7)
            self.assertEqual(connection.execute(text("SELECT pg_backend_pid()")).scalar_one(), backend_pid)
            self.assertEqual(connection.execute(text("SELECT pg_current_xact_id()")).scalar_one(), transaction_id)
            self.assertEqual(self.records(connection), ["branch-A-record"])

    def test_forged_organization_and_branch_gucs_do_not_widen_rls(self) -> None:
        with self.engine.begin() as connection:
            self.bootstrap(connection, DIGEST_A)
            connection.execute(
                text("SELECT set_config('app.organization_id', '20', true)")
            )
            connection.execute(text("SELECT set_config('app.branch_id', '202', true)"))
            connection.execute(text("SELECT set_config('app.scope_kind', 'branch', true)"))
            self.assertEqual(self.records(connection), ["branch-A-record"])

    def test_arbitrary_request_context_guc_without_database_capability_denies_all_rows(self) -> None:
        with self.engine.begin() as connection:
            connection.execute(
                text(
                    "SELECT set_config('app.request_context_id', "
                    "'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', true)"
                )
            )
            connection.execute(text("SELECT set_config('app.organization_id', '20', true)"))
            connection.execute(text("SELECT set_config('app.branch_id', '202', true)"))
            self.assertEqual(self.records(connection), [])

    def test_malformed_request_context_guc_fails_closed_without_cast_error(self) -> None:
        with self.engine.begin() as connection:
            connection.execute(
                text("SELECT set_config('app.request_context_id', 'not-a-uuid', true)")
            )
            self.assertEqual(self.records(connection), [])

    def test_context_capability_replay_in_a_later_transaction_is_rejected(self) -> None:
        with self.engine.begin() as connection:
            self.bootstrap(connection, DIGEST_A)
            token = connection.execute(
                text("SELECT current_setting('app.request_context_id', true)")
            ).scalar_one()
            self.assertTrue(token)

        with self.engine.begin() as connection:
            connection.execute(
                text("SELECT set_config('app.request_context_id', :token, true)"),
                {"token": token},
            )
            self.assertEqual(self.records(connection), [])

    def test_a_transaction_cannot_switch_to_a_second_membership(self) -> None:
        with self.engine.connect() as connection:
            transaction = connection.begin()
            self.bootstrap(connection, DIGEST_A)
            with self.assertRaises(DBAPIError):
                self.bootstrap(connection, DIGEST_B)
            transaction.rollback()

    def test_unknown_null_and_wrong_length_digest_return_no_context(self) -> None:
        with self.engine.begin() as connection:
            self.assertEqual(self.bootstrap(connection, bytes.fromhex("99" * 32)), [])
            self.assertEqual(self.bootstrap(connection, b"short"), [])
            self.assertEqual(
                connection.execute(
                    text("SELECT * FROM identity.resolve_session_bootstrap(NULL::bytea)")
                ).all(),
                [],
            )
            self.assert_no_context(connection)

    def test_revoked_expired_and_credential_stale_sessions_return_no_context(self) -> None:
        for digest in (DIGEST_REVOKED, DIGEST_EXPIRED, DIGEST_ABSOLUTE_EXPIRED, DIGEST_STALE_CREDENTIAL):
            with self.subTest(digest_prefix=digest[:1].hex()):
                with self.engine.begin() as connection:
                    self.assertEqual(self.bootstrap(connection, digest), [])
                    self.assertEqual(self.records(connection), [])
                    self.assert_no_context(connection)

    def test_suspended_user_and_inactive_parent_tenant_states_fail_closed(self) -> None:
        for digest in (DIGEST_DISABLED_USER, DIGEST_INACTIVE_ORG, DIGEST_INACTIVE_BRANCH):
            with self.subTest(digest_prefix=digest[:1].hex()):
                with self.engine.begin() as connection:
                    self.assertEqual(self.bootstrap(connection, digest), [])
                    self.assertEqual(self.records(connection), [])
                    self.assert_no_context(connection)

    def test_second_membership_of_same_user_is_not_union_authority(self) -> None:
        with self.engine.begin() as connection:
            self.bootstrap(connection, DIGEST_A)
            self.assertEqual(self.records(connection), ["branch-A-record"])
            self.assertNotIn("branch-B-record", self.records(connection))

    def test_temporary_object_shadowing_cannot_change_schema_qualified_bootstrap(self) -> None:
        with self.engine.begin() as connection:
            connection.execute(text("CREATE TEMP TABLE sessions (session_secret_digest BYTEA)"))
            connection.execute(
                text("INSERT INTO pg_temp.sessions VALUES (:digest)"),
                {"digest": DIGEST_B},
            )
            result = self.bootstrap(connection, DIGEST_A)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]["resolved_branch_id"], 101)
            self.assertEqual(self.records(connection), ["branch-A-record"])

    def test_application_cannot_set_role_to_a_function_owner(self) -> None:
        with self.engine.connect() as connection:
            with self.assertRaises(DBAPIError):
                connection.execute(text("SET ROLE hudoorak_bootstrap_fn_owner"))
            connection.rollback()

    def test_application_cannot_insert_or_mutate_private_context_rows(self) -> None:
        with self.engine.connect() as connection:
            with self.assertRaises(DBAPIError):
                connection.execute(
                    text(
                        """
                        INSERT INTO private_auth.request_contexts
                            (capability_id, backend_pid, transaction_id, session_id,
                             user_id, membership_id, scope_kind, organization_id, branch_id)
                        VALUES
                            ('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', pg_backend_pid(),
                             pg_current_xact_id(), '00000000-0000-4000-8000-000000000201',
                             '00000000-0000-4000-8000-000000000001',
                             '00000000-0000-4000-8000-000000000101', 'branch', 10, 101)
                        """
                    )
                )
            connection.rollback()



    def test_none_and_platform_sessions_cannot_enter_tenant_scope(self) -> None:
        for digest in (DIGEST_NONE_CONTEXT, DIGEST_PLATFORM_CONTEXT):
            with self.subTest(context_digest=digest[:1].hex()):
                with self.engine.begin() as connection:
                    self.assertEqual(self.bootstrap(connection, digest), [])
                    self.assertEqual(self.records(connection), [])
                    self.assert_no_context(connection)

    def test_function_owners_are_nonlogin_nonprivileged_and_do_not_own_tables(self) -> None:
        with psycopg.connect(as_libpq_url(ADMIN_URL)) as admin:
            roles = admin.execute(
                """
                SELECT rolname, rolcanlogin, rolsuper, rolcreatedb, rolcreaterole,
                       rolreplication, rolbypassrls,
                       (SELECT count(*) FROM pg_auth_members m WHERE m.member = r.oid)
                FROM pg_roles r
                WHERE rolname IN (
                    'hudoorak_bootstrap_fn_owner',
                    'hudoorak_context_fn_owner'
                )
                ORDER BY rolname
                """
            ).fetchall()
            self.assertEqual(len(roles), 2)
            for role in roles:
                self.assertEqual(tuple(role[1:]), (False, False, False, False, False, False, 0))

            owners = admin.execute(
                """
                SELECT n.nspname, c.relname, pg_catalog.pg_get_userbyid(c.relowner)
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE (n.nspname, c.relname) IN (
                    ('identity', 'users'),
                    ('identity', 'memberships'),
                    ('identity', 'sessions'),
                    ('tenant', 'organizations'),
                    ('tenant', 'branches'),
                    ('private_auth', 'request_contexts'),
                    ('app_data', 'attendance_records')
                )
                """
            ).fetchall()
            self.assertEqual(len(owners), 7)
            self.assertNotIn("hudoorak_bootstrap_fn_owner", {row[2] for row in owners})
            self.assertNotIn("hudoorak_context_fn_owner", {row[2] for row in owners})

    def test_function_owner_privileges_are_column_limited_and_write_minimal(self) -> None:
        with psycopg.connect(as_libpq_url(ADMIN_URL)) as admin:
            row = admin.execute(
                """
                SELECT
                  has_table_privilege('hudoorak_bootstrap_fn_owner', 'identity.users', 'SELECT'),
                  has_table_privilege('hudoorak_bootstrap_fn_owner', 'identity.users', 'INSERT'),
                  has_table_privilege('hudoorak_bootstrap_fn_owner', 'identity.users', 'UPDATE'),
                  has_table_privilege('hudoorak_bootstrap_fn_owner', 'identity.users', 'DELETE'),
                  has_column_privilege('hudoorak_bootstrap_fn_owner', 'identity.users', 'user_id', 'SELECT'),
                  has_column_privilege('hudoorak_bootstrap_fn_owner', 'identity.users', 'credential_version', 'SELECT'),
                  has_table_privilege('hudoorak_bootstrap_fn_owner', 'private_auth.request_contexts', 'UPDATE'),
                  has_table_privilege('hudoorak_bootstrap_fn_owner', 'private_auth.request_contexts', 'DELETE'),
                  has_column_privilege('hudoorak_bootstrap_fn_owner', 'private_auth.request_contexts', 'capability_id', 'INSERT'),
                  has_column_privilege('hudoorak_context_fn_owner', 'private_auth.request_contexts', 'capability_id', 'SELECT'),
                  has_table_privilege('hudoorak_context_fn_owner', 'private_auth.request_contexts', 'INSERT')
                """
            ).fetchone()
            self.assertEqual(
                tuple(row),
                (False, False, False, False, True, True, False, False, True, True, False),
            )

            policies = admin.execute(
                """
                SELECT count(*)
                FROM pg_policies
                WHERE (schemaname, tablename, policyname, cmd) IN (
                    ('identity', 'users', 'bootstrap_reads_users', 'SELECT'),
                    ('identity', 'memberships', 'bootstrap_reads_memberships', 'SELECT'),
                    ('identity', 'sessions', 'bootstrap_reads_sessions', 'SELECT'),
                    ('tenant', 'organizations', 'bootstrap_reads_organizations', 'SELECT'),
                    ('tenant', 'branches', 'bootstrap_reads_branches', 'SELECT'),
                    ('private_auth', 'request_contexts', 'bootstrap_inserts_request_context', 'INSERT'),
                    ('private_auth', 'request_contexts', 'context_reader_reads_request_context', 'SELECT')
                )
                """
            ).fetchone()[0]
            self.assertEqual(policies, 7)

    def test_security_definer_functions_are_owned_and_search_path_hardened(self) -> None:
        with psycopg.connect(as_libpq_url(ADMIN_URL)) as admin:
            functions = admin.execute(
                """
                SELECT p.proname, p.prosecdef, pg_catalog.pg_get_userbyid(p.proowner),
                       p.proconfig, pg_catalog.pg_get_function_identity_arguments(p.oid),
                       p.prosrc
                FROM pg_proc p
                JOIN pg_namespace n ON n.oid = p.pronamespace
                WHERE (n.nspname, p.proname) IN (
                    ('identity', 'resolve_session_bootstrap'),
                    ('private_auth', 'current_request_context')
                )
                ORDER BY p.proname
                """
            ).fetchall()
            self.assertEqual(len(functions), 2)
            for name, security_definer, owner, config, args, source in functions:
                self.assertTrue(security_definer)
                expected_owner = (
                    "hudoorak_bootstrap_fn_owner"
                    if name == "resolve_session_bootstrap"
                    else "hudoorak_context_fn_owner"
                )
                self.assertEqual(owner, expected_owner)
                self.assertIn("search_path=pg_catalog, pg_temp", config)
                self.assertNotIn("EXECUTE ", source.upper())
                self.assertNotIn("FORMAT(", source.upper())
                if name == "resolve_session_bootstrap":
                    self.assertIn("bytea", args.lower())
                    self.assertIn("session_user", source)
                    self.assertIn("pg_advisory_xact_lock", source)

    def test_application_worker_and_readonly_roles_have_only_approved_function_execute(self) -> None:
        with psycopg.connect(as_libpq_url(ADMIN_URL)) as admin:
            rows = admin.execute(
                """
                SELECT
                  has_function_privilege('hudoorak_app', 'identity.resolve_session_bootstrap(bytea)', 'EXECUTE'),
                  has_function_privilege('hudoorak_app', 'private_auth.current_request_context()', 'EXECUTE'),
                  has_function_privilege('hudoorak_worker', 'identity.resolve_session_bootstrap(bytea)', 'EXECUTE'),
                  has_function_privilege('hudoorak_worker', 'private_auth.current_request_context()', 'EXECUTE'),
                  has_function_privilege('hudoorak_readonly', 'identity.resolve_session_bootstrap(bytea)', 'EXECUTE'),
                  has_function_privilege('hudoorak_readonly', 'private_auth.current_request_context()', 'EXECUTE')
                """
            ).fetchone()
            self.assertEqual(tuple(rows), (True, True, False, False, False, False))

    def test_session_digest_is_unique_and_bootstrap_returns_at_most_one_row(self) -> None:
        with psycopg.connect(as_libpq_url(ADMIN_URL)) as admin:
            unique_index = admin.execute(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM pg_constraint c
                    JOIN pg_class t ON t.oid = c.conrelid
                    JOIN pg_namespace n ON n.oid = t.relnamespace
                    WHERE n.nspname = 'identity'
                      AND t.relname = 'sessions'
                      AND c.contype = 'u'
                      AND pg_catalog.pg_get_constraintdef(c.oid) = 'UNIQUE (session_secret_digest)'
                )
                """
            ).fetchone()[0]
            self.assertTrue(unique_index)

        with self.engine.begin() as connection:
            self.assertEqual(len(self.bootstrap(connection, DIGEST_A)), 1)

    def test_membership_suspension_serializes_after_an_inflight_bootstrap(self) -> None:
        bootstrap_ready = Event()
        allow_commit = Event()

        def hold_authenticated_request() -> list[str]:
            with self.engine.begin() as connection:
                resolved = self.bootstrap(connection, DIGEST_A)
                if len(resolved) != 1:
                    raise AssertionError("Expected exactly one active context before suspension.")
                bootstrap_ready.set()
                if not allow_commit.wait(timeout=10):
                    raise TimeoutError("Test did not release the request transaction.")
                return self.records(connection)

        with ThreadPoolExecutor(max_workers=1) as executor:
            request_future = executor.submit(hold_authenticated_request)
            self.assertTrue(bootstrap_ready.wait(timeout=10))

            user_lock_key = "hudoorak:identity:user:00000000-0000-4000-8000-000000000001"
            with psycopg.connect(as_libpq_url(ADMIN_URL)) as admin:
                lock_available = admin.execute(
                    "SELECT pg_try_advisory_xact_lock(pg_catalog.hashtextextended(%s, %s))",
                    (user_lock_key, 20261215),
                ).fetchone()[0]
                admin.rollback()
            self.assertFalse(lock_available, "Bootstrap must hold the User lock until its transaction ends.")

            allow_commit.set()
            self.assertEqual(request_future.result(timeout=10), ["branch-A-record"])

        with psycopg.connect(as_libpq_url(ADMIN_URL)) as admin:
            with admin.transaction():
                lock_keys = (
                    ("hudoorak:identity:user:00000000-0000-4000-8000-000000000001", 20261215),
                    ("hudoorak:identity:membership:00000000-0000-4000-8000-000000000101", 20261215),
                    ("hudoorak:identity:session:00000000-0000-4000-8000-000000000201", 20261215),
                )
                for lock_key, seed in lock_keys:
                    admin.execute(
                        "SELECT pg_advisory_xact_lock(pg_catalog.hashtextextended(%s, %s))",
                        (lock_key, seed),
                    )
                admin.execute(
                    """
                    UPDATE identity.memberships
                    SET membership_state = 'suspended'
                    WHERE membership_id = '00000000-0000-4000-8000-000000000101'
                    """
                )

        try:
            with self.engine.begin() as connection:
                self.assertEqual(self.bootstrap(connection, DIGEST_A), [])
                self.assertEqual(self.records(connection), [])
        finally:
            # Restore the synthetic parent row so this test remains isolated
            # from other tests that share the disposable fixture.
            with psycopg.connect(as_libpq_url(ADMIN_URL)) as admin:
                admin.execute(
                    """
                    UPDATE identity.memberships
                    SET membership_state = 'active'
                    WHERE membership_id = '00000000-0000-4000-8000-000000000101'
                    """
                )

if __name__ == "__main__":
    unittest.main()
