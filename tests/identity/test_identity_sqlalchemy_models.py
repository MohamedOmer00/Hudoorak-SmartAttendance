from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, create_engine, event
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, configure_mappers
from sqlalchemy.schema import CreateTable

import backend.models  # noqa: F401
from backend.database import Base
from backend.models.branch import Branch
from backend.models.organization import Organization
from backend.modules.identity.infrastructure.sqlalchemy_models import (
    IdentitySession,
    Membership,
    User,
    UserContact,
)


IDENTITY_TEST_TABLES = [
    Organization.__table__,
    Branch.__table__,
    User.__table__,
    Membership.__table__,
    IdentitySession.__table__,
    UserContact.__table__,
]


class IdentityOrmRegistrationTests(unittest.TestCase):
    def test_all_four_identity_tables_are_registered_on_shared_metadata(self) -> None:
        expected = {"users", "memberships", "identity_sessions", "user_contacts"}
        self.assertTrue(expected.issubset(Base.metadata.tables.keys()))

    def test_existing_organization_and_branch_identifiers_remain_integer(self) -> None:
        self.assertIs(Base.metadata.tables["organizations"].c.id.type.python_type, int)
        self.assertIs(Base.metadata.tables["branches"].c.id.type.python_type, int)

    def test_relationship_mappers_configure_without_ambiguity(self) -> None:
        configure_mappers()
        self.assertIn("memberships", User.__mapper__.relationships)
        self.assertIn("sessions", User.__mapper__.relationships)
        self.assertIn("contacts", User.__mapper__.relationships)
        self.assertIn("branch", Membership.__mapper__.relationships)
        self.assertIn("membership", IdentitySession.__mapper__.relationships)


class IdentityOrmConstraintTests(unittest.TestCase):
    def test_membership_has_organization_and_composite_branch_foreign_keys(self) -> None:
        constraints = [
            c for c in Membership.__table__.constraints
            if isinstance(c, ForeignKeyConstraint)
        ]
        column_sets = {
            tuple(element.parent.name for element in c.elements)
            for c in constraints
        }
        self.assertIn(("user_id",), column_sets)
        self.assertIn(("organization_id",), column_sets)
        self.assertIn(("organization_id", "branch_id"), column_sets)

    def test_session_membership_foreign_key_is_composite(self) -> None:
        constraints = [
            c for c in IdentitySession.__table__.constraints
            if isinstance(c, ForeignKeyConstraint)
        ]
        self.assertTrue(any(
            tuple(element.parent.name for element in c.elements)
            == ("user_id", "active_membership_id")
            for c in constraints
        ))

    def test_membership_scope_exclusion_is_postgresql_only(self) -> None:
        exclusion = next(
            c for c in Membership.__table__.constraints
            if isinstance(c, ExcludeConstraint)
        )
        pg_sql = str(CreateTable(Membership.__table__).compile(dialect=postgresql.dialect()))
        sqlite_sql = str(CreateTable(Membership.__table__).compile(dialect=sqlite.dialect()))
        self.assertIn("EXCLUDE USING gist", pg_sql)
        self.assertIn("int8range", pg_sql)
        self.assertIn("status IN ('active', 'suspended')", pg_sql)
        self.assertNotIn("EXCLUDE USING gist", sqlite_sql)
        self.assertIsNotNone(exclusion)

    def test_session_has_positive_context_version_and_sha256_digest_length(self) -> None:
        checks = {
            c.name: str(c.sqltext)
            for c in IdentitySession.__table__.constraints
            if isinstance(c, CheckConstraint)
        }
        self.assertIn("ck_identity_sessions_context_version_positive", checks)
        self.assertIn("ck_identity_sessions_assurance_context_nonempty", checks)
        self.assertIn("ck_identity_sessions_credential_hash_sha256_length", checks)
        assurance = IdentitySession.__table__.c.assurance_context
        self.assertFalse(assurance.nullable)
        self.assertEqual(assurance.type.length, 64)
        self.assertEqual(
            IdentitySession.__table__.c.credential_hash.type.__class__.__name__,
            "LargeBinary",
        )

    def test_contact_partial_unique_indexes_are_registered(self) -> None:
        indexes = {index.name: index for index in UserContact.__table__.indexes}
        for name in (
            "uq_user_contacts_verified_email",
            "uq_user_contacts_verified_phone",
            "uq_user_contacts_primary_per_channel",
            "ix_user_contacts_user_channel",
        ):
            self.assertIn(name, indexes)
        for name in (
            "uq_user_contacts_verified_email",
            "uq_user_contacts_verified_phone",
            "uq_user_contacts_primary_per_channel",
        ):
            self.assertTrue(indexes[name].unique)

    def test_membership_scope_query_indexes_are_registered(self) -> None:
        names = {index.name for index in Membership.__table__.indexes}
        self.assertIn("ix_memberships_user_status", names)
        self.assertIn("ix_memberships_org_branch_status", names)


class IdentityOrmSqlitePersistenceTests(unittest.TestCase):
    """Exercise portable FK/CHECK/partial-index behavior, not PostgreSQL GiST."""

    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:")

        @event.listens_for(self.engine, "connect")
        def enable_foreign_keys(connection, record) -> None:
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        Base.metadata.create_all(self.engine, tables=IDENTITY_TEST_TABLES)
        self.session = Session(self.engine)
        self.org_a = Organization(name="Org A", code=f"A-{uuid4().hex[:8]}")
        self.org_b = Organization(name="Org B", code=f"B-{uuid4().hex[:8]}")
        self.session.add_all([self.org_a, self.org_b])
        self.session.flush()
        self.branch_a = Branch(
            organization_id=self.org_a.id,
            name="Branch A",
            code=f"BA-{uuid4().hex[:8]}",
        )
        self.user_a = User()
        self.user_b = User()
        self.session.add_all([self.branch_a, self.user_a, self.user_b])
        self.session.flush()

    def tearDown(self) -> None:
        self.session.close()
        self.engine.dispose()

    def test_membership_rejects_branch_from_another_organization(self) -> None:
        self.session.add(Membership(
            user_id=self.user_a.id,
            organization_id=self.org_b.id,
            branch_id=self.branch_a.id,
        ))
        with self.assertRaises(IntegrityError):
            self.session.flush()
        self.session.rollback()

    def test_session_rejects_membership_owned_by_another_user(self) -> None:
        membership = Membership(
            user_id=self.user_a.id,
            organization_id=self.org_a.id,
            branch_id=self.branch_a.id,
        )
        self.session.add(membership)
        self.session.flush()
        self.session.add(IdentitySession(
            user_id=self.user_b.id,
            active_membership_id=membership.id,
            credential_hash=b"x" * 32,
            assurance_context="password+mfa",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ))
        with self.assertRaises(IntegrityError):
            self.session.flush()
        self.session.rollback()

    def test_session_rejects_non_sha256_digest_length(self) -> None:
        self.session.add(IdentitySession(
            user_id=self.user_a.id,
            credential_hash=b"short",
            assurance_context="password",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ))
        with self.assertRaises(IntegrityError):
            self.session.flush()
        self.session.rollback()

    def test_pending_contact_duplicates_can_coexist(self) -> None:
        self.session.add_all([
            UserContact(
                user_id=self.user_a.id,
                channel="email",
                value_raw="same@example.test",
                value_normalized="same@example.test",
            ),
            UserContact(
                user_id=self.user_b.id,
                channel="email",
                value_raw="same@example.test",
                value_normalized="same@example.test",
            ),
        ])
        self.session.flush()

    def test_verified_email_cannot_be_claimed_by_two_users(self) -> None:
        now = datetime.now(timezone.utc)
        self.session.add(UserContact(
            user_id=self.user_a.id,
            channel="email",
            value_raw="claimed@example.test",
            value_normalized="claimed@example.test",
            verified_at=now,
        ))
        self.session.flush()
        self.session.add(UserContact(
            user_id=self.user_b.id,
            channel="email",
            value_raw="claimed@example.test",
            value_normalized="claimed@example.test",
            verified_at=now,
        ))
        with self.assertRaises(IntegrityError):
            self.session.flush()
        self.session.rollback()

    def test_only_one_verified_primary_contact_per_user_and_channel(self) -> None:
        now = datetime.now(timezone.utc)
        self.session.add(UserContact(
            user_id=self.user_a.id,
            channel="email",
            value_raw="one@example.test",
            value_normalized="one@example.test",
            verified_at=now,
            is_primary=True,
        ))
        self.session.flush()
        self.session.add(UserContact(
            user_id=self.user_a.id,
            channel="email",
            value_raw="two@example.test",
            value_normalized="two@example.test",
            verified_at=now,
            is_primary=True,
        ))
        with self.assertRaises(IntegrityError):
            self.session.flush()
        self.session.rollback()


if __name__ == "__main__":
    unittest.main()
