"""Tenant-isolation probes using the real hudoorak_app PostgreSQL login.

The class creates disposable synthetic fixtures through an administrative
connection and reads them through a separate hudoorak_app LOGIN connection.
It never uses SET ROLE to impersonate the application.

Known-gap assertions are marked expectedFailure until an approved tenant
context and RLS/application authorization implementation exists. An
unexpected success means the specific isolation assertion now passes and the
marker should be removed after review.
"""
from __future__ import annotations

import os
import unittest
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError


ADMIN_DATABASE_URL = os.getenv("HUDOORAK_TEST_ADMIN_DATABASE_URL")
APP_DATABASE_URL = os.getenv("HUDOORAK_TEST_APP_DATABASE_URL")
ALLOWED_DATABASES = {
    name.strip()
    for name in os.getenv(
        "HUDOORAK_TENANT_TEST_ALLOWED_DATABASES",
        "hudoorak_migration_test,hudoorak_test",
    ).split(",")
    if name.strip()
}
# The disposable CI database now applies the identity persistence candidate as head.
EXPECTED_ALEMBIC_REVISION = "20261217_idn01"
TENANT_TABLES = ("organizations", "branches", "students")


@unittest.skipUnless(
    ADMIN_DATABASE_URL and APP_DATABASE_URL,
    "requires separate admin and real hudoorak_app PostgreSQL URLs",
)
class TenantIsolationPostgreSQLTests(unittest.TestCase):
    """Synthetic cross-organization and cross-branch PostgreSQL probes."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.marker = uuid4().hex[:10].upper()
        cls.admin_url = make_url(ADMIN_DATABASE_URL)
        cls.app_url = make_url(APP_DATABASE_URL)

        # This suite is intentionally restricted to local disposable databases.
        for label, url in (("admin", cls.admin_url), ("app", cls.app_url)):
            if url.host not in {"localhost", "127.0.0.1", "::1"}:
                raise RuntimeError(
                    f"{label} connection must target a local disposable PostgreSQL host."
                )
            if url.database not in ALLOWED_DATABASES:
                raise RuntimeError(
                    f"{label} database {url.database!r} is not in "
                    "HUDOORAK_TENANT_TEST_ALLOWED_DATABASES."
                )

        if (
            cls.admin_url.host != cls.app_url.host
            or cls.admin_url.port != cls.app_url.port
            or cls.admin_url.database != cls.app_url.database
        ):
            raise RuntimeError(
                "Admin and app URLs must target the same local database instance."
            )
        if cls.app_url.username != "hudoorak_app":
            raise RuntimeError(
                "APP_DATABASE_URL must authenticate directly as hudoorak_app; "
                "SET ROLE is not accepted as a substitute."
            )
        if cls.admin_url.username == "hudoorak_app":
            raise RuntimeError("The fixture setup URL must use a separate admin login.")

        cls.admin_engine = create_engine(ADMIN_DATABASE_URL, pool_pre_ping=True)
        cls.app_engine = create_engine(APP_DATABASE_URL, pool_pre_ping=True)
        # unittest executes class cleanups in LIFO order: remove fixture rows
        # before disposing either connection pool.
        cls.addClassCleanup(cls.admin_engine.dispose)
        cls.addClassCleanup(cls.app_engine.dispose)
        cls.addClassCleanup(cls._cleanup_fixtures)

        cls._verify_database_and_logins()
        cls._create_fixtures()

    @classmethod
    def _verify_database_and_logins(cls) -> None:
        with cls.admin_engine.connect() as connection:
            database_name = connection.scalar(text("SELECT current_database()"))
            admin_is_superuser = connection.scalar(
                text(
                    "SELECT rolsuper FROM pg_roles "
                    "WHERE rolname = current_user"
                )
            )
            revision = connection.scalar(
                text("SELECT version_num FROM public.alembic_version")
            )
        if database_name not in ALLOWED_DATABASES:
            raise RuntimeError("Connected database is not explicitly allowlisted.")
        if not admin_is_superuser:
            raise RuntimeError(
                "The fixture setup login must be a disposable-database superuser."
            )
        if revision != EXPECTED_ALEMBIC_REVISION:
            raise RuntimeError(
                f"Expected Alembic head {EXPECTED_ALEMBIC_REVISION}, got {revision!r}."
            )

        with cls.app_engine.connect() as connection:
            identity = connection.execute(
                text(
                    """
                    SELECT session_user, current_user,
                           role.rolsuper, role.rolcreatedb,
                           role.rolcreaterole, role.rolreplication,
                           role.rolbypassrls
                    FROM pg_roles AS role
                    WHERE role.rolname = session_user
                    """
                )
            ).one()
            if identity.session_user != "hudoorak_app":
                raise RuntimeError("The app connection did not use hudoorak_app.")
            if identity.current_user != "hudoorak_app":
                raise RuntimeError("The app login is not the effective current_user.")
            if any(
                (
                    identity.rolsuper,
                    identity.rolcreatedb,
                    identity.rolcreaterole,
                    identity.rolreplication,
                    identity.rolbypassrls,
                )
            ):
                raise RuntimeError(
                    "hudoorak_app must be non-superuser, non-admin and NOBYPASSRLS."
                )

            for table in (
                "public.organizations",
                "public.branches",
                "public.students",
                "public.retention_holds",
                "audit.audit_events",
            ):
                allowed = connection.scalar(
                    text(
                        "SELECT has_table_privilege("
                        "'hudoorak_app', :table_name, 'SELECT')"
                    ),
                    {"table_name": table},
                )
                if not allowed:
                    raise RuntimeError(
                        f"hudoorak_app lacks the expected SELECT grant on {table}."
                    )

    @classmethod
    def _create_fixtures(cls) -> None:
        cls.organization_codes = {
            "A": f"TISO-A-{cls.marker}",
            "B": f"TISO-B-{cls.marker}",
        }
        cls.branch_codes = {
            "A1": f"TISO-A1-{cls.marker}",
            "A2": f"TISO-A2-{cls.marker}",
            "B1": f"TISO-B1-{cls.marker}",
            "B2": f"TISO-B2-{cls.marker}",
        }
        cls.student_codes = {
            "A1": f"TISO-AS1-{cls.marker}",
            "A2": f"TISO-AS2-{cls.marker}",
            "B1": f"TISO-BS1-{cls.marker}",
            "B2": f"TISO-BS2-{cls.marker}",
        }
        cls.audit_targets = {
            key: f"TISO-AUDIT-{key}-{cls.marker}" for key in cls.branch_codes
        }
        cls.hold_records = {
            key: f"TISO-HOLD-{key}-{cls.marker}" for key in cls.branch_codes
        }
        cls.organization_ids: dict[str, int] = {}
        cls.branch_ids: dict[str, int] = {}

        with cls.admin_engine.begin() as connection:
            for key in ("A", "B"):
                cls.organization_ids[key] = connection.scalar(
                    text(
                        """
                        INSERT INTO public.organizations (name, code, status)
                        VALUES (:name, :code, 'active')
                        RETURNING id
                        """
                    ),
                    {
                        "name": f"Synthetic Tenant {key} {cls.marker}",
                        "code": cls.organization_codes[key],
                    },
                )

            branch_owners = {
                "A1": "A",
                "A2": "A",
                "B1": "B",
                "B2": "B",
            }
            for branch_key, organization_key in branch_owners.items():
                cls.branch_ids[branch_key] = connection.scalar(
                    text(
                        """
                        INSERT INTO public.branches
                            (organization_id, name, code, status)
                        VALUES (:organization_id, :name, :code, 'active')
                        RETURNING id
                        """
                    ),
                    {
                        "organization_id": cls.organization_ids[organization_key],
                        "name": f"Synthetic Branch {branch_key} {cls.marker}",
                        "code": cls.branch_codes[branch_key],
                    },
                )

            for branch_key, organization_key in branch_owners.items():
                connection.execute(
                    text(
                        """
                        INSERT INTO public.students
                            (organization_id, branch_id, student_code, full_name, status)
                        VALUES
                            (:organization_id, :branch_id, :student_code, :full_name, 'active')
                        """
                    ),
                    {
                        "organization_id": cls.organization_ids[organization_key],
                        "branch_id": cls.branch_ids[branch_key],
                        "student_code": cls.student_codes[branch_key],
                        "full_name": f"Synthetic Student {branch_key} {cls.marker}",
                    },
                )

                audit_id = str(uuid4())
                connection.execute(
                    text(
                        """
                        INSERT INTO audit.audit_events (
                            audit_event_id, scope_type, organization_id, branch_id,
                            actor_type, actor_id, action, target_type, target_id,
                            metadata_json
                        ) VALUES (
                            :audit_event_id, 'BRANCH', :organization_id, :branch_id,
                            'TEST', :actor_id, 'tenant_probe.fixture',
                            'TEST_FIXTURE', :target_id, CAST(:metadata AS jsonb)
                        )
                        """
                    ),
                    {
                        "audit_event_id": audit_id,
                        "organization_id": cls.organization_ids[organization_key],
                        "branch_id": cls.branch_ids[branch_key],
                        "actor_id": f"tenant-probe-{cls.marker}",
                        "target_id": cls.audit_targets[branch_key],
                        "metadata": "{}",
                    },
                )

                connection.execute(
                    text(
                        """
                        INSERT INTO public.retention_holds (
                            hold_id, scope_type, organization_id, branch_id,
                            record_type, record_id, reason, placed_by
                        ) VALUES (
                            :hold_id, 'BRANCH', :organization_id, :branch_id,
                            'AUDIT_EVENT', :record_id, :reason, :placed_by
                        )
                        """
                    ),
                    {
                        "hold_id": str(uuid4()),
                        "organization_id": cls.organization_ids[organization_key],
                        "branch_id": cls.branch_ids[branch_key],
                        "record_id": cls.hold_records[branch_key],
                        "reason": "Synthetic tenant-isolation test fixture",
                        "placed_by": f"tenant-probe-{cls.marker}",
                    },
                )

    @classmethod
    def _cleanup_fixtures(cls) -> None:
        admin_engine = getattr(cls, "admin_engine", None)
        if admin_engine is None or not hasattr(cls, "marker"):
            return

        # Each predicate is unique to this run. Cleanup is idempotent and
        # runs through the fixture-only administrative connection.
        with admin_engine.begin() as connection:
            marker = cls.marker
            connection.execute(
                text(
                    "DELETE FROM public.retention_holds "
                    "WHERE record_id LIKE :prefix"
                ),
                {"prefix": f"TISO-HOLD-%-{marker}"},
            )
            connection.execute(
                text(
                    "DELETE FROM audit.audit_events "
                    "WHERE target_id LIKE :prefix"
                ),
                {"prefix": f"TISO-AUDIT-%-{marker}"},
            )
            connection.execute(
                text(
                    "DELETE FROM public.students WHERE student_code LIKE :prefix"
                ),
                {"prefix": f"TISO-%-{marker}"},
            )
            connection.execute(
                text("DELETE FROM public.branches WHERE code LIKE :prefix"),
                {"prefix": f"TISO-%-{marker}"},
            )
            connection.execute(
                text("DELETE FROM public.organizations WHERE code LIKE :prefix"),
                {"prefix": f"TISO-%-{marker}"},
            )

    @classmethod
    def _fixture_rows(cls, table: str, column: str, values: list[str]) -> set[str]:
        allowed_columns = {
            "public.organizations": {"code"},
            "public.branches": {"code"},
            "public.students": {"student_code"},
            "audit.audit_events": {"target_id"},
            "public.retention_holds": {"record_id"},
        }
        if table not in allowed_columns or column not in allowed_columns[table]:
            raise ValueError("Unexpected fixture table or column.")
        placeholders = ", ".join(f":value_{index}" for index in range(len(values)))
        parameters = {f"value_{index}": value for index, value in enumerate(values)}
        with cls.app_engine.connect() as connection:
            transaction = connection.begin()
            try:
                rows = connection.execute(
                    text(
                        f"SELECT {column} FROM {table} "
                        f"WHERE {column} IN ({placeholders})"
                    ),
                    parameters,
                ).scalars().all()
                transaction.commit()
                return set(rows)
            except Exception:
                transaction.rollback()
                raise

    @classmethod
    def _set_candidate_context(
        cls, connection, organization_id: int | None, branch_id: int | None
    ) -> None:
        # These names follow the HUD-DB-02 candidate context proposal. Setting
        # them in a test does NOT prove that a real request establishes trusted
        # context or that custom GUCs defend against arbitrary SQL.
        connection.execute(
            text(
                "SELECT set_config('app.organization_id', :value, true)"
            ),
            {"value": "" if organization_id is None else str(organization_id)},
        )
        connection.execute(
            text("SELECT set_config('app.branch_id', :value, true)"),
            {"value": "" if branch_id is None else str(branch_id)},
        )

    def test_database_contains_two_organizations_and_four_branches(self) -> None:
        with self.admin_engine.connect() as connection:
            organization_count = connection.scalar(
                text(
                    "SELECT count(*) FROM public.organizations "
                    "WHERE code IN (:a, :b)"
                ),
                {"a": self.organization_codes["A"], "b": self.organization_codes["B"]},
            )
            branch_count = connection.scalar(
                text(
                    "SELECT count(*) FROM public.branches "
                    "WHERE code IN (:a1, :a2, :b1, :b2)"
                ),
                {
                    "a1": self.branch_codes["A1"],
                    "a2": self.branch_codes["A2"],
                    "b1": self.branch_codes["B1"],
                    "b2": self.branch_codes["B2"],
                },
            )
            student_count = connection.scalar(
                text(
                    "SELECT count(*) FROM public.students "
                    "WHERE student_code IN (:a1, :a2, :b1, :b2)"
                ),
                {
                    "a1": self.student_codes["A1"],
                    "a2": self.student_codes["A2"],
                    "b1": self.student_codes["B1"],
                    "b2": self.student_codes["B2"],
                },
            )
        self.assertEqual(organization_count, 2)
        self.assertEqual(branch_count, 4)
        self.assertEqual(student_count, 4)

    def test_connection_is_the_real_non_privileged_app_login(self) -> None:
        with self.app_engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT session_user, current_user, rolsuper, rolbypassrls
                    FROM pg_roles
                    JOIN (SELECT session_user AS login_name) AS login
                      ON pg_roles.rolname = login.login_name
                    """
                )
            ).one()
        self.assertEqual(row.session_user, "hudoorak_app")
        self.assertEqual(row.current_user, "hudoorak_app")
        self.assertFalse(row.rolsuper)
        self.assertFalse(row.rolbypassrls)

    def test_baseline_exposes_all_fixture_rows_to_app_without_context(self) -> None:
        # This is a passing baseline probe, not a security success: it records
        # the current cross-tenant exposure so it cannot be mistaken for isolation.
        visible = {
            "organizations": self._fixture_rows(
                "public.organizations", "code", list(self.organization_codes.values())
            ),
            "branches": self._fixture_rows(
                "public.branches", "code", list(self.branch_codes.values())
            ),
            "students": self._fixture_rows(
                "public.students", "student_code", list(self.student_codes.values())
            ),
            "audit": self._fixture_rows(
                "audit.audit_events", "target_id", list(self.audit_targets.values())
            ),
            "holds": self._fixture_rows(
                "public.retention_holds", "record_id", list(self.hold_records.values())
            ),
        }
        self.assertEqual(visible["organizations"], set(self.organization_codes.values()))
        self.assertEqual(visible["branches"], set(self.branch_codes.values()))
        self.assertEqual(visible["students"], set(self.student_codes.values()))
        self.assertEqual(visible["audit"], set(self.audit_targets.values()))
        self.assertEqual(visible["holds"], set(self.hold_records.values()))

    @unittest.expectedFailure
    def test_missing_tenant_context_must_fail_closed(self) -> None:
        visible = {
            "organizations": self._fixture_rows(
                "public.organizations", "code", list(self.organization_codes.values())
            ),
            "branches": self._fixture_rows(
                "public.branches", "code", list(self.branch_codes.values())
            ),
            "students": self._fixture_rows(
                "public.students", "student_code", list(self.student_codes.values())
            ),
            "audit": self._fixture_rows(
                "audit.audit_events", "target_id", list(self.audit_targets.values())
            ),
            "holds": self._fixture_rows(
                "public.retention_holds", "record_id", list(self.hold_records.values())
            ),
        }
        self.assertEqual(visible, {
            "organizations": set(),
            "branches": set(),
            "students": set(),
            "audit": set(),
            "holds": set(),
        })

    @unittest.expectedFailure
    def test_organization_context_must_hide_the_other_organization(self) -> None:
        with self.app_engine.connect() as connection:
            with connection.begin():
                self._set_candidate_context(
                    connection, self.organization_ids["A"], None
                )
                organizations = set(
                    connection.execute(
                        text(
                            "SELECT code FROM public.organizations "
                            "WHERE code IN (:a, :b)"
                        ),
                        {
                            "a": self.organization_codes["A"],
                            "b": self.organization_codes["B"],
                        },
                    ).scalars()
                )
                branches = set(
                    connection.execute(
                        text(
                            "SELECT code FROM public.branches "
                            "WHERE code IN (:a1, :a2, :b1, :b2)"
                        ),
                        {
                            "a1": self.branch_codes["A1"],
                            "a2": self.branch_codes["A2"],
                            "b1": self.branch_codes["B1"],
                            "b2": self.branch_codes["B2"],
                        },
                    ).scalars()
                )
                students = set(
                    connection.execute(
                        text(
                            "SELECT student_code FROM public.students "
                            "WHERE student_code IN (:a1, :a2, :b1, :b2)"
                        ),
                        {
                            "a1": self.student_codes["A1"],
                            "a2": self.student_codes["A2"],
                            "b1": self.student_codes["B1"],
                            "b2": self.student_codes["B2"],
                        },
                    ).scalars()
                )
        self.assertEqual(
            {
                "organizations": organizations,
                "branches": branches,
                "students": students,
            },
            {
                "organizations": {self.organization_codes["A"]},
                "branches": {self.branch_codes["A1"], self.branch_codes["A2"]},
                "students": {self.student_codes["A1"], self.student_codes["A2"]},
            },
        )

    @unittest.expectedFailure
    def test_branch_context_must_hide_sibling_and_foreign_branch_rows(self) -> None:
        with self.app_engine.connect() as connection:
            with connection.begin():
                self._set_candidate_context(
                    connection,
                    self.organization_ids["A"],
                    self.branch_ids["A1"],
                )
                branches = set(
                    connection.execute(
                        text(
                            "SELECT code FROM public.branches "
                            "WHERE code IN (:a1, :a2, :b1, :b2)"
                        ),
                        {
                            "a1": self.branch_codes["A1"],
                            "a2": self.branch_codes["A2"],
                            "b1": self.branch_codes["B1"],
                            "b2": self.branch_codes["B2"],
                        },
                    ).scalars()
                )
                students = set(
                    connection.execute(
                        text(
                            "SELECT student_code FROM public.students "
                            "WHERE student_code IN (:a1, :a2, :b1, :b2)"
                        ),
                        {
                            "a1": self.student_codes["A1"],
                            "a2": self.student_codes["A2"],
                            "b1": self.student_codes["B1"],
                            "b2": self.student_codes["B2"],
                        },
                    ).scalars()
                )
                audit_rows = set(
                    connection.execute(
                        text(
                            "SELECT target_id FROM audit.audit_events "
                            "WHERE target_id IN (:a1, :a2, :b1, :b2)"
                        ),
                        {
                            "a1": self.audit_targets["A1"],
                            "a2": self.audit_targets["A2"],
                            "b1": self.audit_targets["B1"],
                            "b2": self.audit_targets["B2"],
                        },
                    ).scalars()
                )
                hold_rows = set(
                    connection.execute(
                        text(
                            "SELECT record_id FROM public.retention_holds "
                            "WHERE record_id IN (:a1, :a2, :b1, :b2)"
                        ),
                        {
                            "a1": self.hold_records["A1"],
                            "a2": self.hold_records["A2"],
                            "b1": self.hold_records["B1"],
                            "b2": self.hold_records["B2"],
                        },
                    ).scalars()
                )
        self.assertEqual(
            {
                "branches": branches,
                "students": students,
                "audit": audit_rows,
                "holds": hold_rows,
            },
            {
                "branches": {self.branch_codes["A1"]},
                "students": {self.student_codes["A1"]},
                "audit": {self.audit_targets["A1"]},
                "holds": {self.hold_records["A1"]},
            },
        )

    @unittest.expectedFailure
    def test_student_branch_must_belong_to_the_same_organization(self) -> None:
        # Current Student metadata has separate Organization and Branch FKs.
        # The composite tenant relationship must reject this mismatch.
        with self.admin_engine.connect() as connection:
            transaction = connection.begin()
            savepoint = connection.begin_nested()
            rejected = False
            try:
                connection.execute(
                    text(
                        """
                        INSERT INTO public.students (
                            organization_id, branch_id, student_code,
                            full_name, status
                        ) VALUES (
                            :organization_id, :foreign_branch_id,
                            :student_code, :full_name, 'active'
                        )
                        """
                    ),
                    {
                        "organization_id": self.organization_ids["A"],
                        "foreign_branch_id": self.branch_ids["B1"],
                        "student_code": f"TISO-MISMATCH-{self.marker}",
                        "full_name": f"Synthetic mismatched student {self.marker}",
                    },
                )
            except DBAPIError:
                rejected = True
                savepoint.rollback()
            else:
                savepoint.rollback()
            finally:
                transaction.rollback()
        self.assertTrue(
            rejected,
            "The database accepted a Student whose Organization differs "
            "from the selected Branch's Organization.",
        )


if __name__ == "__main__":
    unittest.main()
