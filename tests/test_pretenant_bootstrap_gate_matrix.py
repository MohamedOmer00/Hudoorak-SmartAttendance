"""Static integrity checks for the PTB-01..24 Gate B disposition matrix."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MATRIX = ROOT / "contracts" / "pretenant_bootstrap_gate_matrix.json"
DOC = ROOT.parent / "docs" / "backend" / "identity" / "HUD-BE-04.50-pretenant-bootstrap-test-disposition-matrix-v0.1.md"
BOOTSTRAP_TESTS = ROOT / "integration" / "test_trusted_postgres_context.py"
IDENTITY_TESTS = ROOT / "integration" / "test_identity_role_assignment_postgres.py"


class PretenantBootstrapGateMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.matrix = json.loads(MATRIX.read_text(encoding="utf-8"))
        cls.doc = DOC.read_text(encoding="utf-8")
        cls.bootstrap_tests = BOOTSTRAP_TESTS.read_text(encoding="utf-8")
        cls.identity_tests = IDENTITY_TESTS.read_text(encoding="utf-8")

    def test_matrix_contains_exactly_ptb_01_to_24(self) -> None:
        contracts = self.matrix["contracts"]
        ids = [item["id"] for item in contracts]
        self.assertEqual(len(ids), 24)
        self.assertEqual(ids, [f"PTB-{index:02d}" for index in range(1, 25)])

    def test_statuses_use_only_the_three_explicit_dispositions(self) -> None:
        allowed = {"PASS_SYNTHETIC", "PARTIAL_SYNTHETIC", "OPEN"}
        self.assertTrue(all(item["status"] in allowed for item in self.matrix["contracts"]))
        self.assertEqual(self.matrix["status"], "PARTIAL_SYNTHETIC_PROOF_GATE_OPEN")

    def test_every_claimed_executable_method_exists_in_its_named_test_file(self) -> None:
        for item in self.matrix["contracts"]:
            for evidence in item["evidence"]:
                source = (
                    self.bootstrap_tests
                    if evidence["file"] == "tests/integration/test_trusted_postgres_context.py"
                    else self.identity_tests
                )
                with self.subTest(contract=item["id"], method=evidence["method"]):
                    self.assertIn(f"def {evidence['method']}(", source)

    def test_every_contract_has_an_explicit_remaining_gap(self) -> None:
        for item in self.matrix["contracts"]:
            with self.subTest(contract=item["id"]):
                self.assertTrue(item["remaining_gap"].strip())

    def test_non_ptb_blockers_are_preserved(self) -> None:
        self.assertGreaterEqual(len(self.matrix["non_ptb_blockers"]), 8)
        for phrase in (
            "Stale capability row cleanup",
            "RoleAssignment RLS",
            "Security and Database approval",
            "User -> Membership -> Session -> RoleAssignment",
        ):
            self.assertIn(phrase, "\\n".join(self.matrix["non_ptb_blockers"]))

    def test_document_keeps_gate_b_and_production_implementation_blocked(self) -> None:
        self.assertIn("Gate B remains OPEN / BLOCKED", self.doc)
        self.assertIn("No production identity DDL", self.doc)
        self.assertIn("No RBAC permission", self.doc)
