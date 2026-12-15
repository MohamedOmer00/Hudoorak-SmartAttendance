"""Static catalogue and fixture checks for trusted PostgreSQL context proof."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONTRACTS = ROOT / "contracts" / "trusted_postgres_context_contracts.json"
FIXTURE = ROOT / "fixtures" / "trusted_postgres_context.sql"
INTEGRATION = ROOT / "integration" / "test_trusted_postgres_context.py"
WORKFLOW = ROOT.parent / ".github" / "workflows" / "trusted-postgres-context-conformance.yml"


class TrustedPostgreSQLContextCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = json.loads(CONTRACTS.read_text(encoding="utf-8"))
        cls.fixture = FIXTURE.read_text(encoding="utf-8")
        cls.integration = INTEGRATION.read_text(encoding="utf-8")
        cls.workflow = WORKFLOW.read_text(encoding="utf-8")

    def test_contract_catalog_has_twenty_three_unique_stable_ids(self) -> None:
        contracts = self.catalog["contracts"]
        ids = [item["id"] for item in contracts]
        self.assertEqual(len(ids), 23)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids, [f"TCAP-PG-{index:03d}" for index in range(1, 24)])

    def test_each_contract_maps_to_an_existing_integration_test(self) -> None:
        for item in self.catalog["contracts"]:
            with self.subTest(contract=item["id"]):
                self.assertIn(f"def test_{item['test_method']}(", self.integration)

    def test_all_contracts_reference_the_successful_postgresql_ci_execution(self) -> None:
        expected = "EXECUTED_PASS_POSTGRESQL_18_7_DISPOSABLE_CI"
        self.assertEqual(self.catalog["status"], expected)
        self.assertEqual(self.catalog["workflow_run"], 49585541254)
        self.assertEqual(self.catalog["workflow_job"], 152681344412)
        self.assertTrue(
            all(item["status"] == expected for item in self.catalog["contracts"])
        )

    def test_fixture_contains_fixed_purpose_security_definer_functions(self) -> None:
        self.assertIn("identity.resolve_session_bootstrap(p_session_secret_digest BYTEA)", self.fixture)
        self.assertIn("private_auth.current_request_context()", self.fixture)
        self.assertGreaterEqual(self.fixture.count("SECURITY DEFINER"), 2)
        self.assertGreaterEqual(self.fixture.count("SET search_path = pg_catalog, pg_temp"), 2)

    def test_fixture_revokes_public_and_grants_narrow_execute(self) -> None:
        self.assertIn("REVOKE ALL ON FUNCTION identity.resolve_session_bootstrap(BYTEA) FROM PUBLIC", self.fixture)
        self.assertIn("GRANT EXECUTE ON FUNCTION identity.resolve_session_bootstrap(BYTEA) TO hudoorak_app", self.fixture)
        self.assertIn("REVOKE ALL ON FUNCTION private_auth.current_request_context() FROM PUBLIC", self.fixture)
        self.assertIn("GRANT EXECUTE ON FUNCTION private_auth.current_request_context() TO hudoorak_app", self.fixture)

    def test_fixture_uses_private_backend_and_transaction_bound_capability(self) -> None:
        self.assertIn("UNIQUE (backend_pid, transaction_id)", self.fixture)
        self.assertIn("pg_catalog.pg_backend_pid()", self.fixture)
        self.assertIn("pg_catalog.pg_current_xact_id()", self.fixture)
        self.assertIn("pg_catalog.pg_current_xact_id_if_assigned()", self.fixture)
        self.assertIn("'app.request_context_id'", self.fixture)
        self.assertIn("pg_advisory_xact_lock", self.fixture)
        lock_order = [
            self.fixture.index("hudoorak:identity:user:"),
            self.fixture.index("hudoorak:identity:membership:"),
            self.fixture.index("hudoorak:identity:session:"),
        ]
        self.assertEqual(lock_order, sorted(lock_order))

    def test_rls_uses_trusted_helper_not_caller_tenant_gucs(self) -> None:
        self.assertIn("private_auth.current_request_context()", self.fixture)
        self.assertIn("trusted.organization_id = attendance_records.organization_id", self.fixture)
        self.assertIn("trusted.branch_id = attendance_records.branch_id", self.fixture)
        self.assertNotIn("current_setting('app.organization_id'", self.fixture)
        self.assertNotIn("current_setting('app.branch_id'", self.fixture)

    def test_fixture_has_forced_rls_and_non_login_function_owners(self) -> None:
        self.assertGreaterEqual(self.fixture.count("FORCE ROW LEVEL SECURITY"), 6)
        for role in (
            "hudoorak_identity_owner",
            "hudoorak_tenant_owner",
            "hudoorak_context_owner",
            "hudoorak_bootstrap_fn_owner",
            "hudoorak_context_fn_owner",
            "hudoorak_data_owner",
        ):
            self.assertIn(role, self.workflow)

    def test_integration_tests_enforce_direct_login_and_exact_database_allowlist(self) -> None:
        self.assertIn('EXPECTED_LOGIN = "hudoorak_app"', self.integration)
        self.assertIn('ALLOWED_DATABASES = {"hudoorak_trusted_context_test"}', self.integration)
        self.assertIn("session_user", self.integration)
        self.assertIn("SET ROLE", self.integration)

    def test_ci_uses_postgresql_18_7_and_separate_app_and_admin_urls(self) -> None:
        self.assertIn("image: postgres:18.7", self.workflow)
        self.assertIn("HUDOORAK_TRUSTED_CONTEXT_TEST_ADMIN_DATABASE_URL", self.workflow)
        self.assertIn("HUDOORAK_TRUSTED_CONTEXT_TEST_APP_DATABASE_URL", self.workflow)
        self.assertIn("python -m unittest discover -s tests", self.workflow)
