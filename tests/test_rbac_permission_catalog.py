"""Static contract checks for the draft Hudoorak RBAC catalogue.

These tests validate catalogue structure and policy invariants only. They do
not execute production authorization or prove PostgreSQL security.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
CATALOG_PATH = ROOT.parent / "docs" / "security" / "hudoorak-permission-catalogue-v0.1.json"
CONTRACT_PATH = ROOT / "contracts" / "rbac_permission_catalog_contracts.json"

EXPECTED_PERMISSION_COUNT = 85
EXPECTED_CONTRACT_CASE_COUNT = 92
EXPECTED_TENANT_ROLES = {
    "ROLE-INSTITUTION-ADMIN",
    "ROLE-BRANCH-ADMIN",
    "ROLE-DOCTOR",
    "ROLE-SUPERVISOR",
    "ROLE-STUDENT",
}
EXPECTED_LAYERS = {
    "policy_unit",
    "api_integration",
    "postgres_integration",
    "concurrency",
    "frontend_e2e",
    "architecture",
}
EXPECTED_EXECUTION_IDENTITIES = {
    "deterministic_test_fake",
    "authenticated_app_session",
    "hudoorak_app_direct_login",
    "browser_playwright",
    "static_check",
}
REQUIRED_SECURITY_CASES = {
    "RBAC-C004",  # no permission union across memberships
    "RBAC-C006",  # branch cannot widen to organization
    "RBAC-C007",  # organization membership does not grant branch operations
    "RBAC-C009",  # exact branch isolation
    "RBAC-C017",  # manual verification evidence and reason
    "RBAC-C022",  # no self approval
    "RBAC-C025",  # platform cannot read tenant data
    "RBAC-C032",  # two-person privileged assignment
    "RBAC-C034",  # last administrator guard
    "RBAC-C035",  # atomic session revocation
    "RBAC-C038",  # scope immutability
    "RBAC-C042",  # audit failure rollback
    "RBAC-C046",  # direct app cannot read protected identity
    "RBAC-C047",  # direct app cannot assume privileged function-owner role
    "RBAC-C049",  # frontend hiding is not authorization
    "RBAC-C051",  # exact approved role set
    "RBAC-C052",  # same Membership permission union only
    "RBAC-C053",  # no transitive composition
    "RBAC-C054",  # two-person composition approval
    "RBAC-C055",  # Student/staff incompatibility
    "RBAC-C056",  # Platform separation
    "RBAC-C057",  # provenance-aware role revocation
    "RBAC-C058",  # concurrency of role additions
    "RBAC-C059",  # no duplicate assignment
    "RBAC-C060",  # role provenance
}


def load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise AssertionError(f"Required catalogue file is missing: {path}")
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise AssertionError(f"JSON root must be an object: {path}")
    return value


class RbacPermissionCatalogueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = load_json(CATALOG_PATH)
        cls.contracts = load_json(CONTRACT_PATH)
        cls.permissions = cls.catalog.get("permissions", [])
        cls.by_permission_id = {
            item.get("permission_id"): item
            for item in cls.permissions
            if isinstance(item, dict)
        }
        cls.by_key = {
            item.get("key"): item
            for item in cls.permissions
            if isinstance(item, dict)
        }
        cls.roles = cls.catalog.get("roles", [])
        cls.role_by_id = {role.get("role_id"): role for role in cls.roles}
        cls.cases = cls.contracts.get("cases", [])
        cls.case_by_id = {
            case.get("id"): case
            for case in cls.cases
            if isinstance(case, dict)
        }

    def test_catalogue_is_explicitly_draft_and_non_operational(self) -> None:
        self.assertEqual(self.catalog.get("catalog_id"), "HUD-SEC-02")
        self.assertEqual(self.catalog.get("version"), "0.3")
        self.assertFalse(self.catalog.get("canonical"))
        self.assertEqual(self.catalog.get("effective_grants_activated"), 0)
        self.assertEqual(
            self.catalog.get("status"),
            "DRAFT_REVIEW_BASELINE_NO_EFFECTIVE_GRANTS",
        )

    def test_permission_ids_and_keys_are_unique_and_sequential(self) -> None:
        self.assertEqual(len(self.permissions), EXPECTED_PERMISSION_COUNT)
        ids = [item.get("permission_id") for item in self.permissions]
        keys = [item.get("key") for item in self.permissions]
        self.assertEqual(len(set(ids)), EXPECTED_PERMISSION_COUNT)
        self.assertEqual(len(set(keys)), EXPECTED_PERMISSION_COUNT)
        expected = [
            f"HUD-PERM-{number:03d}"
            for number in range(1, EXPECTED_PERMISSION_COUNT + 1)
        ]
        self.assertEqual(ids, expected)

    def test_each_permission_has_complete_security_metadata(self) -> None:
        required = {
            "permission_id", "key", "resource", "action", "scope",
            "relationship_predicate", "data_sensitivity", "step_up",
            "delegable", "grantable_by", "approval", "audit_required", "status",
        }
        allowed_scopes = {
            "SELF", "ORGANIZATION", "BRANCH", "ASSIGNED_RESOURCE", "PLATFORM"
        }
        for permission in self.permissions:
            with self.subTest(permission=permission.get("key")):
                self.assertTrue(required.issubset(permission))
                self.assertIn(permission["scope"], allowed_scopes)
                self.assertTrue(permission["key"].strip())
                self.assertTrue(permission["relationship_predicate"].strip())
                self.assertIsInstance(permission["grantable_by"], list)
                self.assertIsInstance(permission["delegable"], bool)
                self.assertIsInstance(permission["audit_required"], bool)

    def test_catalogue_does_not_enable_delegation_or_direct_grants(self) -> None:
        policy = self.catalog["policy"]
        self.assertEqual(policy["default_decision"], "DENY")
        self.assertFalse(policy["permission_union_across_memberships"])
        self.assertTrue(policy["role_stacking_per_membership"])
        self.assertTrue(policy["permission_union_within_selected_membership"])
        self.assertFalse(policy["permission_union_across_memberships"])
        self.assertFalse(policy["direct_user_permission_grants_in_pilot"])
        self.assertFalse(policy["delegation_enabled_in_pilot"])
        self.assertFalse(policy["all_permissions_delegable"])
        self.assertFalse(policy["role_template_editing_by_tenant"])
        self.assertTrue(all(not item["delegable"] for item in self.permissions))

    def test_exactly_five_tenant_roles_and_separate_platform_principal(self) -> None:
        self.assertEqual(set(self.role_by_id), EXPECTED_TENANT_ROLES)
        platform = self.catalog["platform_role_separate"]
        self.assertEqual(platform["scope"], "PLATFORM")
        self.assertNotIn(platform["role_id"], self.role_by_id)
        self.assertEqual(
            platform["assignment_policy"],
            "SEPARATE_PLATFORM_PRINCIPAL_NOT_A_TENANT_MEMBERSHIP",
        )

    def test_role_references_exist_and_each_role_assignment_is_valid(self) -> None:
        for role in self.roles:
            with self.subTest(role=role["role_id"]):
                refs = role["permissions"]
                self.assertEqual(len(refs), len(set(refs)))
                self.assertTrue(set(refs).issubset(self.by_permission_id))

    def test_multi_role_composition_requires_an_exact_approved_set(self) -> None:
        policy = self.catalog["policy"]
        combos = self.catalog["role_combinations"]
        self.assertTrue(policy["role_stacking_per_membership"])
        self.assertEqual(policy["max_active_role_templates_per_membership"], 2)
        self.assertEqual(combos["max_roles_per_membership"], 2)
        self.assertIn("EXACT_VERSIONED_ALLOWLIST", policy["role_composition_allowlist"])
        self.assertEqual(combos["approved_sets"], [])
        self.assertEqual(len(combos["candidate_sets"]), 1)
        candidate = combos["candidate_sets"][0]
        self.assertEqual(
            set(candidate["role_ids"]), {"ROLE-DOCTOR", "ROLE-SUPERVISOR"}
        )
        self.assertEqual(candidate["status"], "PROPOSED_NOT_APPROVED")

    def test_multi_role_permission_union_is_only_within_selected_membership(self) -> None:
        policy = self.catalog["policy"]
        self.assertTrue(policy["permission_union_within_selected_membership"])
        self.assertFalse(policy["permission_union_across_memberships"])
        self.assertIn("EXACTLY_ONE_SERVER_RESOLVED_ACTIVE_MEMBERSHIP", policy["selected_membership_context"])

    def test_role_composition_has_hard_incompatibilities(self) -> None:
        combos = self.catalog["role_combinations"]
        hard_pairs = [set(item["role_ids"]) for item in combos["hard_incompatibilities"]]
        self.assertIn({"ROLE-INSTITUTION-ADMIN", "ROLE-BRANCH-ADMIN"}, hard_pairs)
        self.assertTrue(any("ROLE-STUDENT" in pair for pair in hard_pairs))
        self.assertTrue(any("ROLE-PLATFORM-ADMIN-SEPARATE-PRINCIPAL" in pair for pair in hard_pairs))

    def test_role_assignment_provenance_is_explicit(self) -> None:
        fields = self.catalog["policy"]["role_assignment_audit_fields"]
        required = {
            "user_id", "membership_id", "role_template_id",
            "role_template_version", "grantor_user_id", "approver_user_id",
            "reason_code", "authorization_policy_version",
        }
        self.assertTrue(required.issubset(fields))
        self.assertIn("TWO_DISTINCT_AUTHORIZED_INSTITUTION_ADMINISTRATORS",
                      self.catalog["role_combinations"]["candidate_sets"][0]["assignment_approval"])

    def test_role_assignment_limit_and_single_membership_binding_are_explicit(self) -> None:
        policy = self.catalog["policy"]
        self.assertTrue(policy["role_stacking_per_membership"])
        self.assertEqual(policy["max_active_role_templates_per_membership"], 2)
        self.assertIn("ONE_INDEPENDENT_ROLE_ASSIGNMENT_ROW", policy["role_assignment_model"])
        self.assertFalse(policy["permission_union_across_memberships"])
        self.assertTrue(policy["permission_union_within_selected_membership"])

    def test_only_exact_doctor_supervisor_pair_is_a_candidate_and_not_approved(self) -> None:
        combinations = self.catalog["role_combinations"]
        self.assertEqual(combinations["approved_sets"], [])
        self.assertEqual(len(combinations["candidate_sets"]), 1)
        pair = combinations["candidate_sets"][0]
        self.assertEqual(set(pair["role_ids"]), {"ROLE-DOCTOR", "ROLE-SUPERVISOR"})
        self.assertEqual(pair["scope"], "BRANCH")
        self.assertEqual(pair["status"], "PROPOSED_NOT_APPROVED")
        self.assertIn("INSTITUTION_OPERATIONS", pair["required_approvals"])
        self.assertIn("SECURITY", pair["required_approvals"])
        self.assertFalse(pair["target_self_approval_allowed"])

    def test_branch_admin_supervisor_is_hard_incompatible(self) -> None:
        hard_pairs = [
            set(item["role_ids"])
            for item in self.catalog["role_combinations"]["hard_incompatibilities"]
        ]
        self.assertIn({"ROLE-BRANCH-ADMIN", "ROLE-SUPERVISOR"}, hard_pairs)

    def test_branch_admin_doctor_pair_is_deferred_not_implicitly_allowed(self) -> None:
        combinations = self.catalog["role_combinations"]
        deferred = combinations["deferred_sets"]
        self.assertEqual(len(deferred), 1)
        pair = deferred[0]
        self.assertEqual(set(pair["role_ids"]), {"ROLE-BRANCH-ADMIN", "ROLE-DOCTOR"})
        self.assertEqual(pair["status"], "NOT_ALLOWED_IN_PILOT_PENDING_CONFLICT_CONTROLS")
        self.assertNotIn(
            {"ROLE-BRANCH-ADMIN", "ROLE-DOCTOR"},
            [set(item["role_ids"]) for item in combinations["candidate_sets"]],
        )

    def test_role_templates_declare_membership_scope_compatibility(self) -> None:
        compatibility = {
            role["role_id"]: set(role["membership_scope_compatibility"])
            for role in self.roles
        }
        self.assertEqual(compatibility["ROLE-INSTITUTION-ADMIN"], {"ORGANIZATION"})
        self.assertEqual(compatibility["ROLE-BRANCH-ADMIN"], {"BRANCH"})
        self.assertEqual(compatibility["ROLE-DOCTOR"], {"BRANCH"})
        self.assertEqual(compatibility["ROLE-SUPERVISOR"], {"BRANCH"})
        self.assertEqual(compatibility["ROLE-STUDENT"], {"ORGANIZATION", "BRANCH"})

    def test_role_assignment_state_machine_is_explicit_and_terminal(self) -> None:
        transitions = self.catalog["policy"]["role_assignment_transitions"]
        self.assertEqual(
            transitions["allowed"],
            {
                "pending": ["active", "revoked", "expired"],
                "active": ["suspended", "revoked", "expired"],
                "suspended": ["active", "revoked", "expired"],
                "revoked": [],
                "expired": [],
            },
        )
        self.assertEqual(set(transitions["terminal_states"]), {"revoked", "expired"})
        self.assertIn("does not reactivate", transitions["membership_reactivation"].lower())

    def test_membership_suspension_and_ending_propagate_to_role_assignments(self) -> None:
        transitions = self.catalog["policy"]["role_assignment_transitions"]
        self.assertIn("suspended", transitions["membership_suspension"])
        self.assertIn("revoked", transitions["membership_ending"])
        self.assertIn("does not reactivate", transitions["membership_reactivation"].lower())

    def test_role_assignment_mutations_serialize_on_membership_lock(self) -> None:
        policy = self.catalog["policy"]
        self.assertIn("LOCK MEMBERSHIP ROW FIRST", policy["role_assignment_lock_order"])
        self.assertIn("count and exact-set validation", policy["max_role_assignments_is_enforced_transactionally"])
        self.assertIn("atomic", policy["role_combination_change"])

    def test_role_permission_sources_are_preserved_and_hard_denies_override(self) -> None:
        policy = self.catalog["policy"]
        self.assertIn("RoleAssignment IDs", policy["permission_source_tracking"])
        self.assertIn("HARD_DENY_CHECKS", policy["role_permission_evaluation"])
        self.assertTrue(policy["role_union_hard_denies"])
        self.assertFalse(policy["permission_union_across_memberships"])

    def test_branch_admin_has_no_organization_or_privileged_role_authority(self) -> None:
        keys = {
            self.by_permission_id[item]["key"]
            for item in self.role_by_id["ROLE-BRANCH-ADMIN"]["permissions"]
        }
        forbidden = {
            "membership.directory.read.organization",
            "membership.lifecycle.activate.organization",
            "membership.lifecycle.suspend.organization",
            "student.registration.review.organization",
            "role.assignment.assign.standard.organization",
            "role.assignment.assign.privileged.organization",
            "platform.organizations.read",
        }
        self.assertTrue(keys.isdisjoint(forbidden))
        self.assertIn("attendance.devices.manage", keys)
        self.assertIn("attendance.points.manage", keys)

    def test_doctor_is_limited_to_assigned_academic_resources(self) -> None:
        keys = {
            self.by_permission_id[item]["key"]
            for item in self.role_by_id["ROLE-DOCTOR"]["permissions"]
        }
        self.assertTrue(any(key.startswith("doctor.assigned_") for key in keys))
        self.assertTrue(any(key.startswith("lecture.") for key in keys))
        self.assertFalse(any(key.startswith("gate.") for key in keys))
        self.assertNotIn("attendance.gate.manual", keys)
        self.assertNotIn("attendance.devices.manage", keys)
        self.assertFalse(any(key.startswith("membership.lifecycle.") for key in keys))

    def test_supervisor_cannot_manage_memberships_or_device_credentials(self) -> None:
        keys = {
            self.by_permission_id[item]["key"]
            for item in self.role_by_id["ROLE-SUPERVISOR"]["permissions"]
        }
        self.assertIn("attendance.gate.manual", keys)
        self.assertIn("gate.dashboard.read.branch", keys)
        self.assertNotIn("attendance.devices.manage", keys)
        self.assertNotIn("attendance.points.manage", keys)
        self.assertFalse(any(key.startswith("membership.") for key in keys))
        self.assertFalse(any(key.startswith("role.assignment.") for key in keys))

    def test_student_template_contains_only_self_scope_permissions(self) -> None:
        role = self.role_by_id["ROLE-STUDENT"]
        for permission_id in role["permissions"]:
            with self.subTest(permission=permission_id):
                self.assertEqual(self.by_permission_id[permission_id]["scope"], "SELF")

    def test_reserved_sensitive_permissions_have_no_role_assignment(self) -> None:
        assigned = {
            permission_id
            for role in self.roles
            for permission_id in role["permissions"]
        }
        assigned.update(self.catalog["platform_role_separate"]["permissions"])
        reserved = {
            "attendance.gate.correct",
            "gate.exceptions.resolve.branch",
            "retention.holds.manage",
            "audit.events.read.organization",
            "audit.events.read.branch",
            "platform.audit.read",
            "delegation.request.organization",
            "delegation.decide.organization",
            "delegation.revoke.organization",
        }
        for key in reserved:
            with self.subTest(key=key):
                self.assertNotIn(self.by_key[key]["permission_id"], assigned)

    def test_high_impact_assignments_have_independent_approval(self) -> None:
        privileged = self.by_key["role.assignment.assign.privileged.organization"]
        self.assertEqual(
            privileged["approval"], "two_person_distinct_institution_admins"
        )
        self.assertEqual(
            privileged["grantable_by"], ["institution_admin"]
        )
        for key in (
            "attendance.gate.correct",
            "retention.holds.manage",
            "audit.events.read.organization",
        ):
            self.assertEqual(self.by_key[key]["grantable_by"], [])

    def test_known_legacy_route_literals_are_preserved(self) -> None:
        expected = {
            "attendance.gate.manual",
            "attendance.gate.correct",
            "attendance.points.manage",
            "attendance.devices.manage",
            "retention.holds.manage",
        }
        actual = {
            item.get("legacy_literal")
            for item in self.permissions
            if item.get("legacy_literal")
        }
        self.assertEqual(actual, expected)

    def test_contract_catalogue_has_ninety_two_unique_complete_cases(self) -> None:
        self.assertEqual(self.contracts.get("catalog_id"), "HUD-SEC-02-TESTS")
        self.assertEqual(
            self.contracts.get("status"),
            "SPECIFICATION_ONLY_FUNCTIONAL_TESTS_NOT_EXECUTED",
        )
        self.assertEqual(len(self.cases), EXPECTED_CONTRACT_CASE_COUNT)
        ids = [case.get("id") for case in self.cases]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(
            ids, [f"RBAC-C{number:03d}" for number in range(1, EXPECTED_CONTRACT_CASE_COUNT + 1)]
        )
        required = {
            "id", "title", "layer", "given", "when", "then",
            "execution_identity", "gate_dependencies", "status",
        }
        for case in self.cases:
            with self.subTest(case=case["id"]):
                self.assertTrue(required.issubset(case))
                for field in ("title", "given", "when", "then"):
                    self.assertTrue(case[field].strip())
                self.assertTrue(case["gate_dependencies"])
                self.assertEqual(case["status"], "SPECIFIED_NOT_EXECUTED")

    def test_contract_catalogue_covers_all_layers_and_execution_identities(self) -> None:
        layers = {case["layer"] for case in self.cases}
        identities = {case["execution_identity"] for case in self.cases}
        self.assertTrue(EXPECTED_LAYERS.issubset(layers))
        self.assertTrue(identities.issubset(EXPECTED_EXECUTION_IDENTITIES))
        self.assertTrue(EXPECTED_EXECUTION_IDENTITIES.issubset(identities))

    def test_postgresql_contracts_require_direct_hudoorak_app_login(self) -> None:
        for case in self.cases:
            if case["layer"] == "postgres_integration":
                with self.subTest(case=case["id"]):
                    self.assertEqual(
                        case["execution_identity"], "hudoorak_app_direct_login"
                    )
                    self.assertEqual(
                        case.get("fixture_setup_identity"), "separate_admin_fixture_setup"
                    )

    def test_critical_negative_and_privileged_cases_are_present(self) -> None:
        self.assertTrue(REQUIRED_SECURITY_CASES.issubset(self.case_by_id))
