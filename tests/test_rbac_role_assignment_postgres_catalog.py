"""Static checks for the PostgreSQL RoleAssignment conformance catalogue."""
from __future__ import annotations

import json
import unittest
from pathlib import Path
from typing import Any

TESTS_ROOT = Path(__file__).resolve().parent
CATALOG_PATH = TESTS_ROOT / "contracts" / "rbac_role_assignment_postgres_contracts.json"
FIXTURE_PATH = TESTS_ROOT / "fixtures" / "rbac_role_assignment_postgres.sql"
TEST_PATH = TESTS_ROOT / "integration" / "test_rbac_role_assignment_postgres.py"

REQUIRED_CATEGORIES = {
    "connection_security", "relational_integrity", "scope_compatibility",
    "uniqueness", "composition", "exact_set", "separation_of_duties",
    "approval", "lifecycle", "membership_cascade", "atomicity",
    "audit_evidence", "immutability", "permission_provenance",
    "concurrency", "fixture_safety", "publication",
}
REQUIRED_TITLES = {
    "Direct app assertions use hudoorak_app login",
    "Membership/User composite key rejects foreign ownership",
    "The pilot maximum of two current assignments is enforced",
    "The exact Doctor plus Supervisor set can activate in approved synthetic fixture",
    "Missing organization-specific combination approval is denied",
    "Hard incompatibility overrides a mistakenly published combination",
    "Membership suspension suspends active RoleAssignments",
    "Membership ending terminally revokes all current RoleAssignments",
    "RoleAssignment event write failure rolls back state change",
    "Permission union only uses RoleAssignments on the selected Membership",
    "Concurrent conflicting additions cannot commit an unapproved set",
    "Direct app login cannot create objects in the prototype schema",
    "Published combination members and approvals cannot be mutated",
    "A policy version cannot publish without a published exact combination",
    "RoleAssignment event journal rejects update and delete",
}


def load_catalogue() -> dict[str, Any]:
    if not CATALOG_PATH.is_file():
        raise AssertionError(f"RBAC PostgreSQL test catalogue not found: {CATALOG_PATH}")
    with CATALOG_PATH.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise AssertionError("RBAC PostgreSQL catalogue root must be an object.")
    return data


class RbacRoleAssignmentPostgresCatalogueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalogue = load_catalogue()
        cls.cases = cls.catalogue.get("cases", [])
        cls.fixture = FIXTURE_PATH.read_text(encoding="utf-8")
        cls.test_source = TEST_PATH.read_text(encoding="utf-8")

    def test_catalogue_metadata_is_explicit(self) -> None:
        self.assertEqual(self.catalogue.get("catalog_id"), "HUD-SEC-03-TESTS")
        self.assertEqual(self.catalogue.get("status"), "SPECIFIED_AND_EXECUTED_IN_DISPOSABLE_POSTGRESQL_CI_ONLY")
        self.assertEqual(self.catalogue.get("database"), "PostgreSQL 18.7 disposable GitHub Actions service")
        self.assertEqual(self.catalogue.get("application_login"), "hudoorak_app direct LOGIN")
        self.assertEqual(self.catalogue.get("production_scope"), "No production identity/RBAC schema, DDL, ORM or migration is modified.")

    def test_case_ids_are_unique_and_contiguous(self) -> None:
        ids = [case.get("id") for case in self.cases]
        self.assertEqual(len(self.cases), self.catalogue.get("functional_cases_total"))
        self.assertEqual(len(set(ids)), len(ids))
        self.assertEqual(ids, [f"RBAC-PG-{n:03d}" for n in range(1, len(ids) + 1)])

    def test_every_case_has_complete_given_when_then_and_identity(self) -> None:
        required = {"id", "title", "category", "given", "when", "then", "execution_identity", "status"}
        for case in self.cases:
            with self.subTest(case=case.get("id")):
                self.assertTrue(required.issubset(case))
                for key in ("title", "given", "when", "then"):
                    self.assertTrue(case[key].strip())
                self.assertIn(case["execution_identity"], {
                    "hudoorak_app_direct_login",
                    "separate_admin_fixture_setup",
                    "admin_fixture_or_app_path",
                })

    def test_required_security_scenarios_are_covered(self) -> None:
        titles = {case["title"] for case in self.cases}
        self.assertTrue(REQUIRED_TITLES.issubset(titles))
        categories = {case["category"] for case in self.cases}
        self.assertTrue(REQUIRED_CATEGORIES.issubset(categories))

    def test_postgresql_application_cases_require_direct_app_login(self) -> None:
        app_cases = [case for case in self.cases if case["execution_identity"] == "hudoorak_app_direct_login"]
        self.assertGreaterEqual(len(app_cases), 20)
        self.assertEqual(self.catalogue.get("fixture_identity"), "separate admin connection for create/drop/fixtures only")

    def test_fixture_uses_separate_schema_and_limits_app_schema_privileges(self) -> None:
        self.assertIn("CREATE SCHEMA rbac_trial", self.fixture)
        self.assertIn("REVOKE ALL ON SCHEMA rbac_trial FROM PUBLIC", self.fixture)
        self.assertIn("GRANT USAGE ON SCHEMA rbac_trial TO hudoorak_app", self.fixture)
        self.assertIn("GRANT SELECT ON ALL TABLES IN SCHEMA rbac_trial TO hudoorak_app", self.fixture)
        self.assertIn("GRANT INSERT,UPDATE ON rbac_trial.role_assignments TO hudoorak_app", self.fixture)
        self.assertIn("GRANT UPDATE (membership_state", self.fixture)
        self.assertIn("lock_version BIGINT NOT NULL DEFAULT 1", self.fixture)
        self.assertIn("GRANT UPDATE (lock_version) ON rbac_trial.users TO hudoorak_app", self.fixture)
        self.assertNotIn("GRANT UPDATE ON rbac_trial.users", self.fixture)
        self.assertNotIn("GRANT CREATE ON SCHEMA rbac_trial TO hudoorak_app", self.fixture)

    def test_fixture_contains_composite_membership_fk_and_two_role_cap(self) -> None:
        self.assertIn("FOREIGN KEY (user_id,membership_id)", self.fixture)
        self.assertIn("pilot cap is two current RoleAssignments per Membership", self.fixture)
        self.assertIn("uq_trial_role_assignment_current_role", self.fixture)

    def test_fixture_defers_exact_set_validation_to_transaction_end(self) -> None:
        self.assertIn("CREATE CONSTRAINT TRIGGER trg_trial_exact_role_set", self.fixture)
        self.assertIn("DEFERRABLE INITIALLY DEFERRED", self.fixture)
        self.assertIn("complete active RoleTemplate set does not match", self.fixture)

    def test_fixture_contains_membership_state_propagation_and_event_atomicity(self) -> None:
        self.assertIn("trg_trial_membership_role_cascade", self.fixture)
        self.assertIn("synthetic assignment event write failure", self.fixture)
        self.assertIn("trg_trial_role_assignment_event", self.fixture)
        self.assertIn("event_seq BIGINT GENERATED ALWAYS AS IDENTITY UNIQUE", self.fixture)
        self.assertIn("ORDER BY event_seq", self.test_source)

    def test_test_module_uses_direct_login_and_admin_only_fixture_operations(self) -> None:
        self.assertIn('EXPECTED_APP_LOGIN = "hudoorak_app"', self.test_source)
        self.assertIn("current_user", self.test_source)
        self.assertIn("self.app_engine", self.test_source)
        self.assertIn("self.admin_engine", self.test_source)
        self.assertNotIn("SET ROLE", self.test_source)
        self.assertIn("DROP SCHEMA IF EXISTS rbac_trial CASCADE", self.test_source)

    def test_all_contract_cases_have_successful_disposable_ci_evidence(self) -> None:
        self.assertEqual(
            self.catalogue.get("status"),
            "SPECIFIED_AND_EXECUTED_IN_DISPOSABLE_POSTGRESQL_CI_ONLY",
        )
        for case in self.cases:
            with self.subTest(case=case["id"]):
                self.assertEqual(
                    case["status"], "EXECUTED_PASS_POSTGRESQL_18_7_DISPOSABLE_CI"
                )
                self.assertIsInstance(case["workflow_run_id"], int)
                self.assertGreater(case["workflow_run_id"], 0)
                self.assertIsInstance(case["job_id"], int)
                self.assertGreater(case["job_id"], 0)
                self.assertEqual(case["executed_at"], "2026-12-15")
        evidence = self.catalogue["latest_validation"]
        self.assertEqual(evidence["workflow_run_id"], 49573925459)
        self.assertEqual(evidence["job_id"], 152646653660)
        self.assertEqual(evidence["workflow_conclusion"], "success")
        self.assertEqual(evidence["postgres_tests_passed"], 25)
        self.assertEqual(evidence["static_catalogue_tests_passed"], 12)

    def test_catalogue_does_not_claim_production_or_real_identity_integration(self) -> None:
        self.assertIn("No production identity/RBAC schema", self.catalogue.get("production_scope", ""))


if __name__ == "__main__":
    unittest.main()
