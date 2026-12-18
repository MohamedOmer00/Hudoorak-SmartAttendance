"""Contract tests for ORM mappings of the disposable Bootstrap SQL schema."""
from __future__ import annotations

import unittest

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

from backend.modules.identity.infrastructure.bootstrap_models import (
    IdentityMembership,
    IdentitySession,
    IdentityUser,
    TenantBranch,
    TenantOrganization,
)


class BootstrapIdentityOrmContractTests(unittest.TestCase):
    def test_models_target_only_the_canonical_schema_names(self) -> None:
        expected = {
            "identity.users",
            "identity.memberships",
            "identity.sessions",
            "tenant.organizations",
            "tenant.branches",
        }
        actual = {
            model.__table__.fullname
            for model in (
                IdentityUser,
                IdentityMembership,
                IdentitySession,
                TenantOrganization,
                TenantBranch,
            )
        }
        self.assertEqual(actual, expected)
        self.assertNotIn("public.users", actual)
        self.assertNotIn("public.identity_sessions", actual)

    def test_user_columns_match_bootstrap_identity_users(self) -> None:
        self.assertEqual(
            set(IdentityUser.__table__.columns.keys()),
            {
                "user_id", "account_state", "credential_version", "created_at",
                "updated_at", "suspended_at", "disabled_at",
            },
        )
        self.assertIsInstance(IdentityUser.__table__.c.user_id.type, PG_UUID)

    def test_membership_columns_and_scope_shape_match_bootstrap(self) -> None:
        table = IdentityMembership.__table__
        self.assertEqual(
            set(table.columns.keys()),
            {
                "membership_id", "user_id", "organization_id", "scope_type",
                "branch_id", "membership_state", "created_at", "updated_at",
                "ended_at",
            },
        )
        checks = {str(item.sqltext) for item in table.constraints if isinstance(item, CheckConstraint)}
        self.assertTrue(any("scope_type = 'organization'" in item and "branch_id IS NULL" in item for item in checks))
        self.assertTrue(any("membership_state = 'ended'" in item and "ended_at IS NOT NULL" in item for item in checks))
        foreign_keys = [
            item for item in table.constraints if isinstance(item, ForeignKeyConstraint)
        ]
        self.assertTrue(any(
            [element.target_fullname for element in item.elements]
            == ["tenant.branches.organization_id", "tenant.branches.id"]
            for item in foreign_keys
        ))

    def test_session_uses_bootstrap_digest_and_expiry_contract(self) -> None:
        table = IdentitySession.__table__
        self.assertEqual(
            set(table.columns.keys()),
            {
                "session_id", "user_id", "session_secret_digest", "csrf_token_digest",
                "credential_version", "selected_context_kind", "selected_membership_id",
                "context_version", "session_policy_version", "issued_at",
                "last_activity_at", "idle_expires_at", "absolute_expires_at",
                "last_reauthenticated_at", "last_secret_rotated_at", "secret_version",
                "revoked_at", "revocation_reason", "created_at", "updated_at",
            },
        )
        self.assertEqual(table.c.session_secret_digest.type.__class__.__name__, "LargeBinary")
        checks = {item.name: str(item.sqltext) for item in table.constraints if isinstance(item, CheckConstraint)}
        self.assertIn("ck_bootstrap_session_secret_digest_length", checks)
        self.assertIn("ck_bootstrap_session_context_shape", checks)
        self.assertIn("ck_bootstrap_session_expiry", checks)
        self.assertTrue(any(
            isinstance(item, UniqueConstraint)
            and tuple(column.name for column in item.columns) == ("session_secret_digest",)
            for item in table.constraints
        ))

    def test_tenant_branch_has_organization_pair_candidate_key(self) -> None:
        table = TenantBranch.__table__
        self.assertTrue(any(
            isinstance(item, UniqueConstraint)
            and tuple(column.name for column in item.columns) == ("organization_id", "id")
            for item in table.constraints
        ))


if __name__ == "__main__":
    unittest.main()
