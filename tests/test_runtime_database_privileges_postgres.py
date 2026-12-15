"""PostgreSQL checks for least-privilege application database access.

The test suite uses the disposable HUDOORAK_TEST_DATABASE_URL database after
all Alembic migrations have been applied. It never connects to hudoorak_dev.
"""
from __future__ import annotations

import os
import unittest
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError


DATABASE_URL = os.getenv("HUDOORAK_TEST_DATABASE_URL")

APP_READ_TABLES = (
    "public.organizations",
    "public.branches",
    "public.students",
    "public.attendance_points",
    "public.attendance_devices",
    "public.gate_attendance_events",
    "public.gate_attendance_states",
    "public.gate_attendance_manual_events",
    "public.gate_attendance_corrections",
    "public.retention_holds",
    "audit.audit_events",
)

APP_INSERT_TABLES = (
    "public.attendance_points",
    "public.attendance_devices",
    "public.gate_attendance_events",
    "public.gate_attendance_states",
    "public.gate_attendance_manual_events",
    "public.gate_attendance_corrections",
)

NO_TABLE_ACCESS_ROLES = (
    "hudoorak_runtime",
    "hudoorak_worker",
    "hudoorak_readonly",
    "hudoorak_migrator",
)

ALL_PROTECTED_TABLES = APP_READ_TABLES + (
    "public.biometric_consents",
    "public.face_embeddings",
    "public.alembic_version",
)


@unittest.skipUnless(DATABASE_URL, "requires disposable PostgreSQL test database")
class RuntimeDatabasePrivilegePostgreSQLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_engine(DATABASE_URL, pool_pre_ping=True)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.engine.dispose()

    @staticmethod
    def _has_table_privilege(connection, role: str, table: str, privilege: str) -> bool:
        return bool(
            connection.scalar(
                text(
                    "SELECT has_table_privilege("
                    ":role_name, :table_name, :privilege_name)"
                ),
                {
                    "role_name": role,
                    "table_name": table,
                    "privilege_name": privilege,
                },
            )
        )

    @staticmethod
    def _has_column_privilege(
        connection, role: str, table: str, column: str, privilege: str
    ) -> bool:
        return bool(
            connection.scalar(
                text(
                    "SELECT has_column_privilege("
                    ":role_name, :table_name, :column_name, :privilege_name)"
                ),
                {
                    "role_name": role,
                    "table_name": table,
                    "column_name": column,
                    "privilege_name": privilege,
                },
            )
        )

    def test_app_has_only_the_implemented_read_and_insert_surface(self) -> None:
        with self.engine.connect() as connection:
            for table in APP_READ_TABLES:
                with self.subTest(table=table, privilege="SELECT"):
                    self.assertTrue(
                        self._has_table_privilege(
                            connection, "hudoorak_app", table, "SELECT"
                        )
                    )

            for table in APP_INSERT_TABLES:
                with self.subTest(table=table, privilege="INSERT"):
                    self.assertTrue(
                        self._has_table_privilege(
                            connection, "hudoorak_app", table, "INSERT"
                        )
                    )

            for table in APP_READ_TABLES:
                with self.subTest(table=table, privilege="DELETE"):
                    self.assertFalse(
                        self._has_table_privilege(
                            connection, "hudoorak_app", table, "DELETE"
                        )
                    )

            for table in (
                "public.biometric_consents",
                "public.face_embeddings",
                "public.alembic_version",
            ):
                for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                    with self.subTest(table=table, privilege=privilege):
                        self.assertFalse(
                            self._has_table_privilege(
                                connection, "hudoorak_app", table, privilege
                            )
                        )

    def test_column_grants_keep_audit_and_hold_scope_immutable(self) -> None:
        with self.engine.connect() as connection:
            self.assertTrue(
                self._has_column_privilege(
                    connection,
                    "hudoorak_app",
                    "audit.audit_events",
                    "audit_event_id",
                    "INSERT",
                )
            )
            self.assertFalse(
                self._has_column_privilege(
                    connection,
                    "hudoorak_app",
                    "audit.audit_events",
                    "scope_type",
                    "INSERT",
                )
            )
            self.assertTrue(
                self._has_column_privilege(
                    connection,
                    "hudoorak_app",
                    "public.retention_holds",
                    "record_id",
                    "INSERT",
                )
            )
            self.assertFalse(
                self._has_column_privilege(
                    connection,
                    "hudoorak_app",
                    "public.retention_holds",
                    "scope_type",
                    "INSERT",
                )
            )
            self.assertTrue(
                self._has_column_privilege(
                    connection,
                    "hudoorak_app",
                    "public.retention_holds",
                    "released_at",
                    "UPDATE",
                )
            )
            self.assertFalse(
                self._has_column_privilege(
                    connection,
                    "hudoorak_app",
                    "public.retention_holds",
                    "scope_type",
                    "UPDATE",
                )
            )
            self.assertFalse(
                self._has_column_privilege(
                    connection,
                    "hudoorak_app",
                    "public.retention_holds",
                    "organization_id",
                    "UPDATE",
                )
            )

    def test_rls_is_enabled_for_branch_only_audit_and_holds(self) -> None:
        with self.engine.connect() as connection:
            rows = connection.execute(
                text(
                    """
                    SELECT n.nspname AS schema_name, c.relname AS table_name,
                           c.relrowsecurity AS rls_enabled
                    FROM pg_class c
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE (n.nspname, c.relname) IN (
                        ('audit', 'audit_events'),
                        ('public', 'retention_holds')
                    )
                    """
                )
            ).all()
            self.assertEqual(
                {(row.schema_name, row.table_name, row.rls_enabled) for row in rows},
                {
                    ("audit", "audit_events", True),
                    ("public", "retention_holds", True),
                },
            )

    def test_worker_readonly_runtime_and_migrator_have_no_table_grants(self) -> None:
        with self.engine.connect() as connection:
            for role in NO_TABLE_ACCESS_ROLES:
                for table in ALL_PROTECTED_TABLES:
                    for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                        with self.subTest(
                            role=role, table=table, privilege=privilege
                        ):
                            self.assertFalse(
                                self._has_table_privilege(
                                    connection, role, table, privilege
                                )
                            )

            self.assertTrue(
                connection.scalar(
                    text(
                        "SELECT has_schema_privilege("
                        "'hudoorak_app', 'audit', 'USAGE')"
                    )
                )
            )
            self.assertFalse(
                connection.scalar(
                    text(
                        "SELECT has_schema_privilege("
                        "'hudoorak_worker', 'audit', 'USAGE')"
                    )
                )
            )
            self.assertFalse(
                connection.scalar(
                    text(
                        "SELECT has_schema_privilege("
                        "'hudoorak_readonly', 'audit', 'USAGE')"
                    )
                )
            )

    def test_app_insert_defaults_scope_and_cannot_choose_platform_scope(self) -> None:
        suffix = uuid4().hex[:12]
        with self.engine.connect() as connection:
            transaction = connection.begin()
            try:
                organization_id = connection.scalar(
                    text(
                        "INSERT INTO public.organizations (name, code, status) "
                        "VALUES (:name, :code, 'active') RETURNING id"
                    ),
                    {
                        "name": f"Privilege Test {suffix}",
                        "code": f"PT-{suffix}",
                    },
                )
                branch_id = connection.scalar(
                    text(
                        "INSERT INTO public.branches "
                        "(organization_id, name, code, status) "
                        "VALUES (:organization_id, :name, :code, 'active') "
                        "RETURNING id"
                    ),
                    {
                        "organization_id": organization_id,
                        "name": f"Privilege Branch {suffix}",
                        "code": f"PB-{suffix}",
                    },
                )

                platform_audit_id = str(uuid4())
                organization_audit_id = str(uuid4())
                platform_hold_id = str(uuid4())
                organization_hold_id = str(uuid4())

                connection.execute(
                    text(
                        """
                        INSERT INTO audit.audit_events (
                            audit_event_id, scope_type, organization_id, branch_id,
                            actor_type, actor_id, action, target_type, target_id,
                            metadata_json
                        ) VALUES
                            (
                                :platform_id, 'PLATFORM', NULL, NULL,
                                'TEST', 'privilege-test', 'test.platform',
                                'TEST', 'platform-target', '{}'::jsonb
                            ),
                            (
                                :organization_id, 'ORGANIZATION', :org_id, NULL,
                                'TEST', 'privilege-test', 'test.organization',
                                'TEST', 'organization-target', '{}'::jsonb
                            )
                        """
                    ),
                    {
                        "platform_id": platform_audit_id,
                        "organization_id": organization_audit_id,
                        "org_id": organization_id,
                    },
                )
                connection.execute(
                    text(
                        """
                        INSERT INTO public.retention_holds (
                            hold_id, scope_type, organization_id, branch_id,
                            record_type, record_id, reason, placed_by
                        ) VALUES
                            (
                                :platform_id, 'PLATFORM', NULL, NULL,
                                'AUDIT_EVENT', 'platform-target',
                                'Privilege test', 'privilege-test'
                            ),
                            (
                                :organization_id, 'ORGANIZATION', :org_id, NULL,
                                'AUDIT_EVENT', 'organization-target',
                                'Privilege test', 'privilege-test'
                            )
                        """
                    ),
                    {
                        "platform_id": platform_hold_id,
                        "organization_id": organization_hold_id,
                        "org_id": organization_id,
                    },
                )

                connection.execute(text("SET LOCAL ROLE hudoorak_app"))

                for table, row_id, column in (
                    ("audit.audit_events", platform_audit_id, "audit_event_id"),
                    ("audit.audit_events", organization_audit_id, "audit_event_id"),
                    ("public.retention_holds", platform_hold_id, "hold_id"),
                    ("public.retention_holds", organization_hold_id, "hold_id"),
                ):
                    visible_count = connection.scalar(
                        text(f"SELECT count(*) FROM {table} WHERE {column} = :row_id"),
                        {"row_id": row_id},
                    )
                    self.assertEqual(visible_count, 0)

                audit_id = str(uuid4())
                audit_scope = connection.scalar(
                    text(
                        """
                        INSERT INTO audit.audit_events (
                            audit_event_id, organization_id, branch_id,
                            actor_type, actor_id, action, target_type,
                            target_id, metadata_json
                        ) VALUES (
                            :audit_event_id, :organization_id, :branch_id,
                            'TEST', 'privilege-test', 'test.insert',
                            'TEST', :target_id, '{}'::jsonb
                        )
                        RETURNING scope_type
                        """
                    ),
                    {
                        "audit_event_id": audit_id,
                        "organization_id": organization_id,
                        "branch_id": branch_id,
                        "target_id": audit_id,
                    },
                )
                self.assertEqual(audit_scope, "BRANCH")

                hold_scope = connection.scalar(
                    text(
                        """
                        INSERT INTO public.retention_holds (
                            hold_id, organization_id, branch_id, record_type,
                            record_id, reason, placed_by
                        ) VALUES (
                            :hold_id, :organization_id, :branch_id,
                            'AUDIT_EVENT', :record_id,
                            'Privilege test', 'privilege-test'
                        )
                        RETURNING scope_type
                        """
                    ),
                    {
                        "hold_id": str(uuid4()),
                        "organization_id": organization_id,
                        "branch_id": branch_id,
                        "record_id": audit_id,
                    },
                )
                self.assertEqual(hold_scope, "BRANCH")

                for statement, parameters in (
                    (
                        """
                        INSERT INTO audit.audit_events (
                            audit_event_id, scope_type, actor_type, actor_id,
                            action, target_type, target_id, metadata_json
                        ) VALUES (
                            :audit_event_id, 'PLATFORM', 'TEST',
                            'privilege-test', 'test.platform',
                            'TEST', 'platform-target', '{}'::jsonb
                        )
                        """,
                        {"audit_event_id": str(uuid4())},
                    ),
                    (
                        """
                        INSERT INTO public.retention_holds (
                            hold_id, scope_type, record_type, record_id,
                            reason, placed_by
                        ) VALUES (
                            :hold_id, 'PLATFORM', 'AUDIT_EVENT',
                            'platform-target', 'Privilege test',
                            'privilege-test'
                        )
                        """,
                        {"hold_id": str(uuid4())},
                    ),
                ):
                    savepoint = connection.begin_nested()
                    try:
                        connection.execute(text(statement), parameters)
                    except DBAPIError:
                        savepoint.rollback()
                    else:
                        savepoint.rollback()
                        self.fail(
                            "hudoorak_app unexpectedly supplied PLATFORM scope."
                        )
            finally:
                transaction.rollback()


if __name__ == "__main__":
    unittest.main()
