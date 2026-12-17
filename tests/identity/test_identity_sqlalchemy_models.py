from __future__ import annotations

import unittest
from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Index
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateTable

import backend.models  # noqa: F401
from backend.database import Base
from backend.modules.identity.infrastructure.sqlalchemy_models import (
    IdentitySession,
    Membership,
    User,
    UserContact,
)


class IdentityOrmRegistrationTests(unittest.TestCase):
    def test_all_four_identity_tables_are_registered_on_shared_metadata(self) -> None:
        expected = {
            "users",
            "memberships",
            "identity_sessions",
            "user_contacts",
        }
        self.assertTrue(expected.issubset(Base.metadata.tables.keys()))

    def test_existing_organization_and_branch_identifiers_remain_integer(self) -> None:
        self.assertEqual(Base.metadata.tables["organizations"].c.id.type.python_type, int)
        self.assertEqual(Base.metadata.tables["branches"].c.id.type.python_type, int)

    def test_relationship_mappers_configure_without_ambiguity(self) -> None:
        configure_mappers()
        self.assertIn("memberships", User.__mapper__.relationships)
        self.assertIn("sessions", User.__mapper__.relationships)
        self.assertIn("contacts", User.__mapper__.relationships)
        self.assertIn("branch", Membership.__mapper__.relationships)
        self.assertIn("membership", IdentitySession.__mapper__.relationships)


class IdentityOrmConstraintTests(unittest.TestCase):
    def test_membership_has_both_organization_and_composite_branch_foreign_keys(self) -> None:
        constraints = [
            c for c in Membership.__table__.constraints
            if isinstance(c, ForeignKeyConstraint)
        ]
        column_sets = {tuple(element.parent.name for element in c.elements) for c in constraints}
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

    def test_session_has_positive_context_version_and_digest_storage(self) -> None:
        checks = {
            c.name: str(c.sqltext)
            for c in IdentitySession.__table__.constraints
            if isinstance(c, CheckConstraint)
        }
        self.assertIn("ck_identity_sessions_context_version_positive", checks)
        self.assertIn("credential_hash", IdentitySession.__table__.c)
        self.assertEqual(
            IdentitySession.__table__.c.credential_hash.type.__class__.__name__,
            "LargeBinary",
        )

    def test_contacts_have_verified_global_claim_and_primary_indexes(self) -> None:
        indexes = {index.name: index for index in UserContact.__table__.indexes}
        self.assertIn("uq_user_contacts_verified_email", indexes)
        self.assertIn("uq_user_contacts_verified_phone", indexes)
        self.assertIn("uq_user_contacts_primary_per_channel", indexes)
        self.assertIn("ix_user_contacts_user_channel", indexes)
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


if __name__ == "__main__":
    unittest.main()
