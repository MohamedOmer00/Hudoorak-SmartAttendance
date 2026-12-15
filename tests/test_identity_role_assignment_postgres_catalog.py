"""Static contract checks for identity-linked RoleAssignment PostgreSQL prototype."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONTRACTS = ROOT / "contracts" / "identity_role_assignment_postgres_contracts.json"
FIXTURE = ROOT / "fixtures" / "identity_role_assignment_postgres.sql"
INTEGRATION = ROOT / "integration" / "test_identity_role_assignment_postgres.py"
WORKFLOW = ROOT.parent / ".github" / "workflows" / "identity-role-assignment-postgres.yml"


class IdentityRoleAssignmentCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = json.loads(CONTRACTS.read_text(encoding="utf-8"))
        cls.fixture = FIXTURE.read_text(encoding="utf-8")
        cls.integration = INTEGRATION.read_text(encoding="utf-8")
        cls.workflow = WORKFLOW.read_text(encoding="utf-8")

    def test_contract_catalog_has_35_unique_stable_ids(self) -> None:
        items = self.catalog["contracts"]
        ids = [item["id"] for item in items]
        self.assertEqual(len(ids), 35)
        self.assertEqual(ids, [f"IRAS-PG-{n:03d}" for n in range(1, 36)])
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_contract_maps_to_a_real_integration_test(self) -> None:
        for item in self.catalog["contracts"]:
            with self.subTest(contract=item["id"]):
                self.assertIn(f"def {item['test_method']}(", self.integration)

    def test_contract_statuses_and_metadata_are_consistent(self) -> None:
        status = self.catalog["status"]
        self.assertIn(status, {
            "IMPLEMENTED_CI_PENDING",
            "EXECUTED_PASS_POSTGRESQL_18_7_DISPOSABLE_CI",
        })
        self.assertTrue(all(item["status"] == status for item in self.catalog["contracts"]))
        if status == "IMPLEMENTED_CI_PENDING":
            self.assertIsNone(self.catalog.get("workflow_run"))
            self.assertIsNone(self.catalog.get("workflow_job"))
        else:
            self.assertIsInstance(self.catalog.get("workflow_run"), int)
            self.assertIsInstance(self.catalog.get("workflow_job"), int)

    def test_rbac_fixture_has_no_shadow_user_or_membership_tables(self) -> None:
        self.assertIn("CREATE TABLE identity.users", self.fixture)
        self.assertIn("CREATE TABLE identity.memberships", self.fixture)
        self.assertNotIn("CREATE TABLE security_trial.users", self.fixture)
        self.assertNotIn("CREATE TABLE security_trial.memberships", self.fixture)
        self.assertNotIn("security_trial.users", self.fixture)
        self.assertNotIn("security_trial.memberships", self.fixture)
        self.assertNotIn("last_changed_by_user_id UUID NULL REFERENCES identity.users", self.fixture)
        self.assertNotIn("last_reason_code TEXT NULL", self.fixture)
        self.assertIn("private_identity.membership_lifecycle_events", self.fixture)
        self.assertIn("REVOKE ALL ON SCHEMA identity, tenant, security_trial FROM PUBLIC", self.fixture)

    def test_role_assignment_foreign_keys_reference_canonical_identity_tables(self) -> None:
        self.assertIn("REFERENCES identity.users(user_id)", self.fixture)
        self.assertIn(
            "FOREIGN KEY (user_id,membership_id)\n        REFERENCES identity.memberships(user_id,membership_id)",
            self.fixture,
        )
        self.assertIn("FOREIGN KEY (organization_id, branch_id)", self.fixture)
        self.assertIn("REFERENCES tenant.branches(organization_id, id)", self.fixture)

    def test_session_uses_same_user_membership_composite_foreign_key(self) -> None:
        self.assertIn("FOREIGN KEY (user_id, selected_membership_id)", self.fixture)
        self.assertIn("REFERENCES identity.memberships(user_id, membership_id)", self.fixture)
        self.assertIn("selected_context_kind = 'tenant_membership' AND selected_membership_id IS NOT NULL", self.fixture)
        self.assertIn("selected_context_kind IN ('none', 'platform') AND selected_membership_id IS NULL", self.fixture)

    def test_app_has_no_direct_identity_table_select_or_dml_grants(self) -> None:
        tail = self.fixture[self.fixture.rfind("REVOKE ALL ON SCHEMA identity, tenant, security_trial FROM PUBLIC;"):]
        self.assertIn("GRANT USAGE ON SCHEMA identity, security_trial TO hudoorak_app", tail)
        self.assertNotIn("GRANT SELECT ON identity.users", tail)
        self.assertNotIn("GRANT SELECT ON identity.memberships", tail)
        self.assertNotIn("GRANT SELECT ON identity.sessions", tail)
        self.assertNotIn("GRANT UPDATE ON identity.users", tail)
        self.assertNotIn("GRANT UPDATE ON identity.memberships", tail)

    def test_sensitive_parent_reads_are_inside_hardened_security_definer_functions(self) -> None:
        self.assertGreaterEqual(self.fixture.count("SECURITY DEFINER"), 5)
        self.assertGreaterEqual(self.fixture.count("SET search_path = pg_catalog, pg_temp"), 5)
        self.assertIn("GRANT INSERT ON private_identity.membership_lifecycle_events TO hudoorak_security_fn_owner", self.fixture)
        self.assertNotIn("cascade_membership_role_state", self.fixture)
        self.assertIn("ALTER FUNCTION identity.transition_membership_state(UUID, TEXT, UUID, TEXT)", self.fixture)
        self.assertIn("REVOKE ALL ON FUNCTION identity.transition_membership_state(UUID, TEXT, UUID, TEXT) FROM PUBLIC", self.fixture)

    def test_lock_order_is_user_then_membership_then_roleassignment(self) -> None:
        self.assertIn("'hudoorak:identity:user:'", self.fixture)
        self.assertIn("'hudoorak:identity:membership:'", self.fixture)
        fn = self.fixture[self.fixture.index("CREATE OR REPLACE FUNCTION security_trial.lock_and_guard_role_assignment()"):]
        user_lock = fn.index("'hudoorak:identity:user:'")
        membership_lock = fn.index("'hudoorak:identity:membership:'")
        membership_row_lock = fn.index("FOR UPDATE")
        self.assertLess(user_lock, membership_lock)
        self.assertLess(membership_lock, membership_row_lock)
        self.assertIn("ORDER BY ra.assignment_id", self.fixture)

    def test_workflow_uses_postgresql_18_7_and_direct_app_login(self) -> None:
        self.assertIn("image: postgres:18.7", self.workflow)
        self.assertIn("hudoorak_identity_rbac_test", self.workflow)
        self.assertIn("HUDOORAK_IDENTITY_RBAC_TEST_ADMIN_DATABASE_URL", self.workflow)
        self.assertIn("HUDOORAK_IDENTITY_RBAC_TEST_APP_DATABASE_URL", self.workflow)
        self.assertIn('EXPECTED_APP_LOGIN = "hudoorak_app"', self.integration)
        self.assertIn("current_user", self.integration)
        self.assertIn("current_database", self.integration)
