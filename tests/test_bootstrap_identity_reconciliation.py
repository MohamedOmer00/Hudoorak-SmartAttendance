"""Guard against treating separate Bootstrap and Identity fixtures as integrated."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BOOTSTRAP = ROOT / "fixtures" / "trusted_postgres_context.sql"
IDENTITY = ROOT / "fixtures" / "identity_role_assignment_postgres.sql"


def table_body(sql: str, qualified_name: str) -> str:
    match = re.search(
        rf"CREATE TABLE {re.escape(qualified_name)}\s*\((.*?)\n\);",
        sql,
        re.DOTALL | re.IGNORECASE,
    )
    if not match:
        raise AssertionError(f"Missing table definition: {qualified_name}")
    return match.group(1)


class BootstrapIdentityReconciliationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bootstrap = BOOTSTRAP.read_text(encoding="utf-8")
        cls.identity = IDENTITY.read_text(encoding="utf-8")
        cls.bootstrap_membership = table_body(cls.bootstrap, "identity.memberships")
        cls.identity_membership = table_body(cls.identity, "identity.memberships")
        cls.bootstrap_session = table_body(cls.bootstrap, "identity.sessions")
        cls.identity_session = table_body(cls.identity, "identity.sessions")

    def test_both_fixtures_are_independent_and_not_one_shared_schema(self) -> None:
        # Explicitly record the present state; this test prevents accidental
        # claims of integration until the canonical fixture is unified.
        self.assertIn("CREATE TABLE identity.users", self.bootstrap)
        self.assertIn("CREATE TABLE identity.users", self.identity)
        self.assertIn("CREATE TABLE identity.memberships", self.bootstrap)
        self.assertIn("CREATE TABLE identity.memberships", self.identity)

    def test_membership_scope_name_mismatch_is_detected(self) -> None:
        self.assertIn("scope_kind TEXT", self.bootstrap_membership)
        self.assertIn("scope_type TEXT", self.identity_membership)
        self.assertNotEqual(
            "scope_kind" in self.bootstrap_membership,
            "scope_kind" in self.identity_membership,
        )

    def test_session_lifecycle_representation_mismatch_is_detected(self) -> None:
        self.assertIn("session_state TEXT", self.bootstrap_session)
        self.assertNotIn("session_state TEXT", self.identity_session)
        self.assertIn("revoked_at TIMESTAMPTZ", self.bootstrap_session)
        self.assertIn("revoked_at TIMESTAMPTZ", self.identity_session)

    def test_identity_session_has_security_metadata_not_in_bootstrap_fixture(self) -> None:
        for column in (
            "csrf_token_digest",
            "session_policy_version",
            "secret_version",
            "last_secret_rotated_at",
            "last_activity_at",
        ):
            with self.subTest(column=column):
                self.assertIn(column, self.identity_session)
                self.assertNotIn(column, self.bootstrap_session)

    def test_branch_key_names_differ_but_pair_shape_is_present(self) -> None:
        self.assertIn("branch_id INTEGER PRIMARY KEY", self.bootstrap)
        self.assertIn("id INTEGER PRIMARY KEY", self.identity)
        self.assertIn("FOREIGN KEY (organization_id, branch_id)", self.bootstrap_membership)
        self.assertIn("FOREIGN KEY (organization_id, branch_id)", self.identity_membership)

    def test_roleassignment_fixture_does_not_yet_include_trusted_capability_objects(self) -> None:
        self.assertNotIn("CREATE TABLE private_auth.request_contexts", self.identity)
        self.assertNotIn("CREATE FUNCTION identity.resolve_session_bootstrap", self.identity)
        self.assertNotIn("CREATE FUNCTION private_auth.current_request_context", self.identity)

    def test_bootstrap_fixture_does_not_include_roleassignment_storage(self) -> None:
        self.assertNotIn("CREATE TABLE security_trial.role_assignments", self.bootstrap)


    def test_canonical_contract_decision_is_explicit_and_blocks_production(self) -> None:
        decision = (
            ROOT.parent / "docs" / "backend" / "identity"
            / "HUD-BE-04.51-canonical-identity-contract-decision-v0.1.md"
        )
        self.assertTrue(decision.exists())
        content = decision.read_text(encoding="utf-8")
        for required in (
            "`scope_type`",
            "`membership_state`",
            "`revoked_at`",
            "`revocation_reason`",
            "`csrf_token_digest`",
            "`secret_version`",
            "`tenant.branches.id`",
            "Gate B",
            "production DDL",
            "allowlist remains empty",
        ):
            with self.subTest(required=required):
                self.assertIn(required, content)
        self.assertNotIn("APPROVED FOR PRODUCTION", content)

    def test_review_document_keeps_production_implementation_blocked(self) -> None:
        review = (
            ROOT.parent / "docs" / "backend" / "identity"
            / "HUD-BE-04.50-bootstrap-identity-contract-reconciliation-v0.1.md"
        )
        self.assertTrue(review.exists())
        content = review.read_text(encoding="utf-8")
        self.assertIn("BLOCKED — confirmed field/lifecycle mismatches", content)
        self.assertIn("NOT AUTHORIZED", content)
