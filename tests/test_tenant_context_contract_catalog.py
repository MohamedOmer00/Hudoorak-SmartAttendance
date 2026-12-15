"""Executable structural checks for the tenant-context test contract catalog.

These checks validate the test specification itself. They do not execute
production authorization or PostgreSQL tenant isolation behavior.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path
from typing import Any


CATALOG_PATH = (
    Path(__file__).resolve().parent
    / "contracts"
    / "tenant_context_contracts.json"
)
EXPECTED_CASE_COUNT = 44
EXPECTED_LAYERS = {
    "unit_reference",
    "contract",
    "api_integration",
    "postgres_integration",
    "concurrency",
    "adversarial_security",
    "frontend_e2e",
    "architecture",
}
EXPECTED_IDENTITIES = {
    "deterministic_test_fake",
    "authenticated_app_session",
    "hudoorak_app_direct_login",
    "separate_admin_fixture_setup",
    "browser_playwright",
    "static_check",
}
REQUIRED_SECURITY_CASES = {
    "TCTX-004",  # foreign Membership selection
    "TCTX-006",  # concurrent/stale context switch
    "TCTX-011",  # exact Branch allow
    "TCTX-012",  # sibling Branch deny
    "TCTX-013",  # no implicit parent Organization access
    "TCTX-017",  # no Membership permission union
    "TCTX-018",  # Membership-bound AuthorizationPort
    "TCTX-023",  # bootstrap query boundary
    "TCTX-026",  # Membership revocation race
    "TCTX-027",  # permission revocation race
    "TCTX-029",  # no-context direct app login
    "TCTX-030",  # pool reset after commit
    "TCTX-031",  # pool reset after rollback
    "TCTX-034",  # audit atomicity
    "TCTX-035",  # composite tenant constraint
    "TCTX-036",  # shared GUC threat demonstration
    "TCTX-044",  # concurrent pooled tenants
}


def load_catalog() -> dict[str, Any]:
    if not CATALOG_PATH.is_file():
        raise AssertionError(f"Tenant-context contract catalog not found: {CATALOG_PATH}")
    with CATALOG_PATH.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise AssertionError("Catalog root must be a JSON object.")
    return payload


class TenantContextContractCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = load_catalog()
        cases = cls.catalog.get("cases")
        if not isinstance(cases, list):
            raise AssertionError("Catalog 'cases' must be a JSON array.")
        cls.cases = cases
        cls.by_id = {
            case.get("id"): case
            for case in cases
            if isinstance(case, dict)
        }

    def test_catalog_metadata_is_explicitly_specification_only(self) -> None:
        self.assertEqual(self.catalog.get("catalog_id"), "HUD-BE-04.36")
        self.assertEqual(self.catalog.get("schema_version"), "1.0")
        self.assertEqual(
            self.catalog.get("status"),
            "SPECIFICATION_ONLY_FUNCTIONAL_TESTS_NOT_EXECUTED",
        )
        self.assertEqual(
            self.catalog.get("functional_cases_total"),
            EXPECTED_CASE_COUNT,
        )

    def test_all_case_ids_are_unique_and_contiguous(self) -> None:
        ids = [case.get("id") for case in self.cases]
        self.assertEqual(len(ids), EXPECTED_CASE_COUNT)
        self.assertEqual(len(set(ids)), EXPECTED_CASE_COUNT)
        expected = [f"TCTX-{number:03d}" for number in range(1, EXPECTED_CASE_COUNT + 1)]
        self.assertEqual(ids, expected)

    def test_every_case_has_complete_given_when_then_contract(self) -> None:
        required = {
            "id",
            "title",
            "layer",
            "given",
            "when",
            "then",
            "execution_identity",
            "gate_dependencies",
            "status",
        }
        for case in self.cases:
            with self.subTest(case=case.get("id")):
                self.assertTrue(required.issubset(case.keys()))
                for field in ("id", "title", "given", "when", "then"):
                    self.assertIsInstance(case[field], str)
                    self.assertTrue(case[field].strip(), f"{field} must not be empty")
                self.assertIsInstance(case["gate_dependencies"], list)
                self.assertTrue(case["gate_dependencies"])

    def test_contract_catalog_covers_all_required_execution_layers(self) -> None:
        layers = {case.get("layer") for case in self.cases}
        self.assertTrue(EXPECTED_LAYERS.issubset(layers))

    def test_execution_identities_are_explicit_and_known(self) -> None:
        identities = {case.get("execution_identity") for case in self.cases}
        self.assertTrue(identities.issubset(EXPECTED_IDENTITIES))
        self.assertTrue(EXPECTED_IDENTITIES.issubset(identities))

    def test_security_critical_cases_are_present(self) -> None:
        self.assertTrue(REQUIRED_SECURITY_CASES.issubset(self.by_id.keys()))

    def test_only_the_guc_threat_case_uses_demonstration_status(self) -> None:
        special = {
            case["id"]
            for case in self.cases
            if case.get("status") == "THREAT_LIMITATION_DEMONSTRATION"
        }
        self.assertEqual(special, {"TCTX-036"})
        for case in self.cases:
            if case["id"] != "TCTX-036":
                self.assertEqual(case["status"], "SPECIFIED_NOT_EXECUTED")

    def test_postgresql_isolation_cases_require_direct_app_login(self) -> None:
        for case in self.cases:
            if case.get("layer") == "postgres_integration":
                with self.subTest(case=case["id"]):
                    self.assertEqual(
                        case.get("execution_identity"),
                        "hudoorak_app_direct_login",
                    )


if __name__ == "__main__":
    unittest.main()
