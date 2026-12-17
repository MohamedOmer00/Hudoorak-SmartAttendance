"""PostgreSQL behavior tests for the global identity migration.

These tests require the disposable, allow-listed PostgreSQL database configured
by Backend Attendance CI. Every fixture is enclosed in a transaction and rolled
back; they never target an arbitrary remote database.
"""
from __future__ import annotations

import os
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError


ADMIN_DATABASE_URL = os.getenv("HUDOORAK_TEST_ADMIN_DATABASE_URL")
ALLOWED_DATABASES = {
    item.strip()
    for item in os.getenv("HUDOORAK_TENANT_TEST_ALLOWED_DATABASES", "hudoorak_test").split(",")
    if item.strip()
}


@unittest.skipUnless(
    ADMIN_DATABASE_URL,
    "requires HUDOORAK_TEST_ADMIN_DATABASE_URL for PostgreSQL migration behavior tests",
)
class IdentityMigrationPostgreSQLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        url = make_url(ADMIN_DATABASE_URL)
        if url.host not in {"localhost", "127.0.0.1", "::1"}:
            raise RuntimeError("Identity migration tests require a local disposable PostgreSQL host.")
        if url.database not in ALLOWED_DATABASES:
            raise RuntimeError("Identity migration tests database is not explicitly allow-listed.")
        cls.engine = create_engine(ADMIN_DATABASE_URL, pool_pre_ping=True)
        with cls.engine.connect() as connection:
            if connection.scalar(text("SELECT current_database()")) not in ALLOWED_DATABASES:
                raise RuntimeError("Connected database is not explicitly allow-listed.")
            revision = connection.scalar(text("SELECT version_num FROM public.alembic_version"))
            if revision != "20261217_idn01":
                raise RuntimeError(
                    f"Expected identity migration revision 20261217_idn01, got {revision!r}."
                )
        cls.addClassCleanup(cls.engine.dispose)

    def setUp(self) -> None:
        self.connection = self.engine.connect()
        self.transaction = self.connection.begin()
        self.marker = uuid4().hex[:12]
        self.org_a = self._create_organization("A")
        self.org_b = self._create_organization("B")
        self.branch_a1 = self._create_branch(self.org_a, "A1")
        self.branch_a2 = self._create_branch(self.org_a, "A2")
        self.branch_b1 = self._create_branch(self.org_b, "B1")

    def tearDown(self) -> None:
        self.transaction.rollback()
        self.connection.close()

    def _create_organization(self, suffix: str) -> int:
        return self.connection.scalar(
            text(
                """
                INSERT INTO public.organizations (name, code, status)
                VALUES (:name, :code, 'active')
                RETURNING id
                """
            ),
            {
                "name": f"Identity migration test {suffix} {self.marker}",
                "code": f"IDN-{suffix}-{self.marker}",
            },
        )

    def _create_branch(self, organization_id: int, suffix: str) -> int:
        return self.connection.scalar(
            text(
                """
                INSERT INTO public.branches (organization_id, name, code, status)
                VALUES (:organization_id, :name, :code, 'active')
                RETURNING id
                """
            ),
            {
                "organization_id": organization_id,
                "name": f"Identity branch {suffix} {self.marker}",
                "code": f"IDN-{suffix}-{self.marker}",
            },
        )

    def _create_user(self):
        user_id = uuid4()
        self.connection.execute(
            text("INSERT INTO public.users (id) VALUES (:id)"),
            {"id": str(user_id)},
        )
        return user_id

    def _create_membership(
        self,
        user_id,
        organization_id: int,
        branch_id: int | None,
        *,
        status: str = "active",
    ):
        membership_id = uuid4()
        now = datetime.now(timezone.utc)
        params = {
            "id": str(membership_id),
            "user_id": str(user_id),
            "organization_id": organization_id,
            "branch_id": branch_id,
            "status": status,
            "ended_at": now if status == "ended" else None,
            "suspended_at": now if status == "suspended" else None,
        }
        self.connection.execute(
            text(
                """
                INSERT INTO public.memberships (
                    id, user_id, organization_id, branch_id,
                    status, ended_at, suspended_at
                )
                VALUES (
                    :id, :user_id, :organization_id, :branch_id,
                    :status, :ended_at, :suspended_at
                )
                """
            ),
            params,
        )
        return membership_id

    def _assert_sqlstate(self, statement: str, params: dict, expected: str) -> None:
        savepoint = self.connection.begin_nested()
        try:
            self.connection.execute(text(statement), params)
        except DBAPIError as exc:
            savepoint.rollback()
            actual = getattr(exc.orig, "sqlstate", None)
            self.assertEqual(actual, expected, f"Expected SQLSTATE {expected}, got {actual}: {exc}")
        else:
            savepoint.rollback()
            self.fail(f"Expected PostgreSQL SQLSTATE {expected}, but statement succeeded.")

    def test_exclusion_blocks_duplicate_and_organization_wide_overlap(self) -> None:
        user_id = self._create_user()
        self._create_membership(user_id, self.org_a, self.branch_a1)

        self._assert_sqlstate(
            """
            INSERT INTO public.memberships (id, user_id, organization_id, branch_id)
            VALUES (:id, :user_id, :organization_id, :branch_id)
            """,
            {
                "id": str(uuid4()),
                "user_id": str(user_id),
                "organization_id": self.org_a,
                "branch_id": self.branch_a1,
            },
            "23P01",
        )
        self._assert_sqlstate(
            """
            INSERT INTO public.memberships (id, user_id, organization_id, branch_id)
            VALUES (:id, :user_id, :organization_id, NULL)
            """,
            {
                "id": str(uuid4()),
                "user_id": str(user_id),
                "organization_id": self.org_a,
            },
            "23P01",
        )

        # Adjacent branch scopes are disjoint and can coexist for one User.
        self._create_membership(user_id, self.org_a, self.branch_a2)

        # The same branch may be assigned to a different User.
        other_user = self._create_user()
        self._create_membership(other_user, self.org_a, self.branch_a1)

        # A single User may hold a scope in a different Organization.
        self._create_membership(user_id, self.org_b, self.branch_b1)

    def test_organization_wide_scope_blocks_branch_scope_in_reverse_order(self) -> None:
        user_id = self._create_user()
        self._create_membership(user_id, self.org_a, None)

        self._assert_sqlstate(
            """
            INSERT INTO public.memberships (id, user_id, organization_id, branch_id)
            VALUES (:id, :user_id, :organization_id, :branch_id)
            """,
            {
                "id": str(uuid4()),
                "user_id": str(user_id),
                "organization_id": self.org_a,
                "branch_id": self.branch_a2,
            },
            "23P01",
        )

    def test_ended_scope_releases_overlap_but_suspended_scope_does_not(self) -> None:
        user_id = self._create_user()
        ended_id = self._create_membership(
            user_id, self.org_a, self.branch_a1, status="ended"
        )
        active_id = self._create_membership(user_id, self.org_a, self.branch_a1)

        self._assert_sqlstate(
            """
            UPDATE public.memberships
               SET status = 'active', ended_at = NULL
             WHERE id = :ended_id
            """,
            {"ended_id": str(ended_id)},
            "23P01",
        )

        suspended_user = self._create_user()
        self._create_membership(
            suspended_user, self.org_a, self.branch_a2, status="suspended"
        )
        self._assert_sqlstate(
            """
            INSERT INTO public.memberships (id, user_id, organization_id, branch_id)
            VALUES (:id, :user_id, :organization_id, :branch_id)
            """,
            {
                "id": str(uuid4()),
                "user_id": str(suspended_user),
                "organization_id": self.org_a,
                "branch_id": self.branch_a2,
            },
            "23P01",
        )

    def test_composite_branch_and_session_membership_foreign_keys(self) -> None:
        user_a = self._create_user()
        user_b = self._create_user()
        membership_a = self._create_membership(user_a, self.org_a, self.branch_a1)

        self._assert_sqlstate(
            """
            INSERT INTO public.memberships (id, user_id, organization_id, branch_id)
            VALUES (:id, :user_id, :organization_id, :branch_id)
            """,
            {
                "id": str(uuid4()),
                "user_id": str(user_a),
                "organization_id": self.org_a,
                "branch_id": self.branch_b1,
            },
            "23503",
        )

        now = datetime.now(timezone.utc)
        session_values = {
            "id": str(uuid4()),
            "user_id": str(user_b),
            "credential_hash": b"x" * 32,
            "assurance_context": "password+mfa",
            "active_membership_id": str(membership_a),
            "expires_at": now + timedelta(hours=1),
        }
        self._assert_sqlstate(
            """
            INSERT INTO public.identity_sessions (
                id, user_id, credential_hash, assurance_context, active_membership_id, expires_at
            ) VALUES (
                :id, :user_id, :credential_hash, :assurance_context, :active_membership_id, :expires_at
            )
            """,
            session_values,
            "23503",
        )

        # The matching owner can select the Membership successfully.
        self.connection.execute(
            text(
                """
                INSERT INTO public.identity_sessions (
                    id, user_id, credential_hash, assurance_context, active_membership_id, expires_at
                ) VALUES (:id, :user_id, :credential_hash, :assurance_context, :active_membership_id, :expires_at)
                """
            ),
            {
                **session_values,
                "id": str(uuid4()),
                "user_id": str(user_a),
            },
        )

    def test_session_digest_and_context_version_checks(self) -> None:
        user_id = self._create_user()
        now = datetime.now(timezone.utc)
        base = {
            "id": str(uuid4()),
            "user_id": str(user_id),
            "credential_hash": b"x" * 32,
            "assurance_context": "password",
            "expires_at": now + timedelta(hours=1),
        }

        self._assert_sqlstate(
            """
            INSERT INTO public.identity_sessions (id, user_id, credential_hash, assurance_context, expires_at, context_version)
            VALUES (:id, :user_id, :credential_hash, :assurance_context, :expires_at, 0)
            """,
            base,
            "23514",
        )
        self._assert_sqlstate(
            """
            INSERT INTO public.identity_sessions (id, user_id, credential_hash, assurance_context, expires_at)
            VALUES (:id, :user_id, :credential_hash, :assurance_context, :expires_at)
            """,
            {**base, "id": str(uuid4()), "credential_hash": b"x" * 31},
            "23514",
        )

        self._assert_sqlstate(
            """
            INSERT INTO public.identity_sessions (
                id, user_id, credential_hash, assurance_context, expires_at
            ) VALUES (
                :id, :user_id, :credential_hash, '   ', :expires_at
            )
            """,
            {**base, "id": str(uuid4())},
            "23514",
        )

        self._assert_sqlstate(
            """
            INSERT INTO public.identity_sessions (
                id, user_id, credential_hash, expires_at
            ) VALUES (:id, :user_id, :credential_hash, :expires_at)
            """,
            {**base, "id": str(uuid4())},
            "23502",
        )

    def test_concurrent_overlapping_membership_inserts_allow_at_most_one_commit(self) -> None:
        # Make the common parent fixtures visible to both independent transactions.
        # The method explicitly removes the committed fixtures in its finally block.
        self.transaction.commit()
        self.transaction = self.connection.begin()
        user_id = self._create_user()
        self.transaction.commit()

        first_connection = self.engine.connect()
        first_transaction = first_connection.begin()
        second_started = threading.Event()
        second_result: dict[str, object] = {}
        second_membership_id = str(uuid4())
        first_membership_id = str(uuid4())

        first_insert = text(
            """
            INSERT INTO public.memberships (id, user_id, organization_id, branch_id)
            VALUES (:id, :user_id, :organization_id, :branch_id)
            """
        )
        first_params = {
            "id": first_membership_id,
            "user_id": str(user_id),
            "organization_id": self.org_a,
            "branch_id": self.branch_a1,
        }
        second_params = {
            "id": second_membership_id,
            "user_id": str(user_id),
            "organization_id": self.org_a,
            "branch_id": self.branch_a1,
        }

        def insert_from_second_connection() -> None:
            with self.engine.connect() as second_connection:
                second_transaction = second_connection.begin()
                try:
                    second_result["pid"] = second_connection.scalar(
                        text("SELECT pg_backend_pid()")
                    )
                    second_started.set()
                    second_connection.execute(first_insert, second_params)
                    second_transaction.commit()
                    second_result["outcome"] = "committed"
                except DBAPIError as exc:
                    second_transaction.rollback()
                    second_result["sqlstate"] = getattr(exc.orig, "sqlstate", None)
                except BaseException as exc:
                    second_transaction.rollback()
                    second_result["error"] = repr(exc)

        worker = threading.Thread(
            target=insert_from_second_connection,
            name="hudoorak-membership-overlap-race",
            daemon=True,
        )
        try:
            first_connection.execute(first_insert, first_params)
            worker.start()
            self.assertTrue(
                second_started.wait(timeout=5),
                "Second PostgreSQL transaction did not start.",
            )

            # Observe PostgreSQL waiting on the uncommitted conflicting row.
            # This proves the two inserts overlapped in time rather than merely
            # executing one after the other.
            backend_pid = second_result["pid"]
            deadline = time.monotonic() + 10
            observed_lock_wait = False
            while time.monotonic() < deadline:
                with self.engine.connect() as monitor:
                    wait_type = monitor.scalar(
                        text(
                            "SELECT wait_event_type FROM pg_stat_activity "
                            "WHERE pid = :pid"
                        ),
                        {"pid": backend_pid},
                    )
                if wait_type == "Lock":
                    observed_lock_wait = True
                    break
                if not worker.is_alive():
                    break
                time.sleep(0.05)

            self.assertTrue(
                observed_lock_wait,
                "The second insert never waited on the first transaction; "
                "the test did not establish a real concurrent exclusion check.",
            )

            first_transaction.commit()
            worker.join(timeout=10)
            self.assertFalse(worker.is_alive(), "Second insert did not finish after first commit.")
            self.assertEqual(
                second_result.get("sqlstate"),
                "23P01",
                f"Expected exclusion violation 23P01, got {second_result!r}.",
            )
            self.assertNotIn("error", second_result)
        finally:
            if first_transaction.is_active:
                first_transaction.rollback()
            if worker.is_alive():
                worker.join(timeout=10)
            first_connection.close()

            # The shared fixture parent rows were committed to make them visible
            # across sessions. Remove all committed rows, even on assertion failure.
            with self.connection.begin():
                self.connection.execute(
                    text("DELETE FROM public.identity_sessions WHERE user_id = :user_id"),
                    {"user_id": str(user_id)},
                )
                self.connection.execute(
                    text("DELETE FROM public.memberships WHERE user_id = :user_id"),
                    {"user_id": str(user_id)},
                )
                self.connection.execute(
                    text("DELETE FROM public.user_contacts WHERE user_id = :user_id"),
                    {"user_id": str(user_id)},
                )
                self.connection.execute(
                    text("DELETE FROM public.users WHERE id = :user_id"),
                    {"user_id": str(user_id)},
                )
                self.connection.execute(
                    text("DELETE FROM public.branches WHERE id IN (:a1, :a2, :b1)"),
                    {
                        "a1": self.branch_a1,
                        "a2": self.branch_a2,
                        "b1": self.branch_b1,
                    },
                )
                self.connection.execute(
                    text("DELETE FROM public.organizations WHERE id IN (:a, :b)"),
                    {"a": self.org_a, "b": self.org_b},
                )
            self.transaction = self.connection.begin()

    def test_verified_contact_uniqueness_and_pending_duplicates(self) -> None:
        user_a = self._create_user()
        user_b = self._create_user()
        now = datetime.now(timezone.utc)
        normalized = f"identity-{self.marker}@example.test"

        self.connection.execute(
            text(
                """
                INSERT INTO public.user_contacts (
                    id, user_id, channel, value_raw, value_normalized, verified_at
                ) VALUES (:id, :user_id, 'email', :value, :normalized, :verified_at)
                """
            ),
            {
                "id": str(uuid4()),
                "user_id": str(user_a),
                "value": normalized,
                "normalized": normalized,
                "verified_at": now,
            },
        )
        # Pending duplicates are intentionally allowed before an atomic claim.
        self.connection.execute(
            text(
                """
                INSERT INTO public.user_contacts (
                    id, user_id, channel, value_raw, value_normalized
                ) VALUES (:id, :user_id, 'email', :value, :normalized)
                """
            ),
            {
                "id": str(uuid4()),
                "user_id": str(user_b),
                "value": normalized,
                "normalized": normalized,
            },
        )

        self._assert_sqlstate(
            """
            INSERT INTO public.user_contacts (
                id, user_id, channel, value_raw, value_normalized, verified_at
            ) VALUES (:id, :user_id, 'email', :value, :normalized, :verified_at)
            """,
            {
                "id": str(uuid4()),
                "user_id": str(user_b),
                "value": normalized,
                "normalized": normalized,
                "verified_at": now,
            },
            "23505",
        )

        # A User can have only one current verified primary per channel.
        self.connection.execute(
            text(
                """
                INSERT INTO public.user_contacts (
                    id, user_id, channel, value_raw, value_normalized,
                    verified_at, is_primary
                ) VALUES (:id, :user_id, 'phone', :value, :normalized, :verified_at, true)
                """
            ),
            {
                "id": str(uuid4()),
                "user_id": str(user_a),
                "value": "+12025550101",
                "normalized": "+12025550101",
                "verified_at": now,
            },
        )
        self._assert_sqlstate(
            """
            INSERT INTO public.user_contacts (
                id, user_id, channel, value_raw, value_normalized,
                verified_at, is_primary
            ) VALUES (:id, :user_id, 'phone', :value, :normalized, :verified_at, true)
            """,
            {
                "id": str(uuid4()),
                "user_id": str(user_a),
                "value": "+12025550102",
                "normalized": "+12025550102",
                "verified_at": now,
            },
            "23505",
        )


if __name__ == "__main__":
    unittest.main()
