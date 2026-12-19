from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIXTURE = ROOT / "fixtures" / "unified_identity_bootstrap_rbac_postgres.sql"
INTEGRATION = ROOT / "integration" / "test_unified_identity_bootstrap_rbac_postgres.py"
WORKFLOW = ROOT.parent / ".github" / "workflows" / "unified-identity-bootstrap-rbac-postgres.yml"


class UnifiedIdentityBootstrapRbacCatalogueTests(unittest.TestCase):
    def test_fixture_has_one_canonical_copy_of_each_parent_table(self) -> None:
        sql = FIXTURE.read_text(encoding="utf-8")
        expected = (
            "tenant.organizations",
            "tenant.branches",
            "identity.users",
            "identity.memberships",
            "identity.sessions",
        )
        for table in expected:
            with self.subTest(table=table):
                self.assertEqual(len(re.findall(rf"CREATE TABLE\s+{re.escape(table)}\s*\(", sql, re.I)), 1)

    def test_canonical_contract_has_no_legacy_session_or_membership_columns(self) -> None:
        sql = FIXTURE.read_text(encoding="utf-8")
        membership = sql.split("CREATE TABLE identity.memberships", 1)[1].split("CREATE OR REPLACE FUNCTION identity.reject_membership_identity_change", 1)[0]
        session = sql.split("CREATE TABLE identity.sessions", 1)[1].split("ALTER TABLE identity.sessions OWNER", 1)[0]
        self.assertIn("scope_type TEXT", membership)
        self.assertNotIn("scope_kind TEXT", membership)
        self.assertIn("revocation_reason TEXT", session)
        self.assertIn("ck_identity_session_revocation_pair", session)
        self.assertNotIn("session_state TEXT", session)

    def test_bootstrap_is_transaction_backend_bound_and_uses_persisted_capability(self) -> None:
        sql = FIXTURE.read_text(encoding="utf-8")
        self.assertIn("pg_backend_pid()", sql)
        self.assertIn("pg_current_xact_id()", sql)
        self.assertIn("pg_current_xact_id_if_assigned()", sql)
        self.assertIn("app.request_context_id", sql)
        self.assertIn("session_user <> 'hudoorak_app'", sql)
        self.assertIn("one identity context is already bound to this transaction", sql)

    def test_force_rls_and_roleassignment_schema_are_in_same_fixture(self) -> None:
        sql = FIXTURE.read_text(encoding="utf-8")
        for required in (
            "ALTER TABLE identity.users FORCE ROW LEVEL SECURITY",
            "ALTER TABLE identity.memberships FORCE ROW LEVEL SECURITY",
            "ALTER TABLE identity.sessions FORCE ROW LEVEL SECURITY",
            "ALTER TABLE app_data.attendance_records FORCE ROW LEVEL SECURITY",
            "CREATE TABLE security_trial.role_assignments",
            "ALTER TABLE security_trial.role_assignments ENABLE ROW LEVEL SECURITY",
            "ALTER TABLE security_trial.role_assignments FORCE ROW LEVEL SECURITY",
            "CREATE POLICY role_assignment_selected_branch_boundary",
            "private_auth.role_assignment_target_in_current_branch",
            "CREATE TABLE private_auth.request_contexts",
            "CREATE FUNCTION identity.resolve_session_bootstrap",
            "CREATE FUNCTION private_auth.current_request_context",
        ):
            with self.subTest(required=required):
                self.assertIn(required, sql)

    def test_pool_reuse_and_transaction_pooling_are_exercised(self) -> None:
        tests = INTEGRATION.read_text(encoding="utf-8")
        for required in (
            "test_sqlalchemy_single_connection_pool_reuse_rejects_stale_committed_context",
            "test_sqlalchemy_single_connection_pool_rollback_discards_uncommitted_capability",
            "test_pgbouncer_transaction_pooling_reuses_backend_without_reusing_request_context",
            "prepare_threshold",
            "pg_backend_pid()",
            "pg_current_xact_id()",
        ):
            with self.subTest(required=required):
                self.assertIn(required, tests)

        workflow = WORKFLOW.read_text(encoding="utf-8")
        for required in (
            "edoburu/pgbouncer:v1.26.1-p1",
            "pool_mode = transaction",
            "default_pool_size = 1",
            "6432:5432",
            "HUDOORAK_UNIFIED_TEST_POOLER_APP_DATABASE_URL",
        ):
            with self.subTest(workflow_required=required):
                self.assertIn(required, workflow)

    def test_integrated_suite_exercises_bootstrap_rls_roleassignment_and_adversarial_cases(self) -> None:
        tests = INTEGRATION.read_text(encoding="utf-8")
        for required in (
            "test_roleassignment_rls_fails_closed_without_trusted_context",
            "test_roleassignment_rls_denies_cross_branch_target_membership",
            "test_bootstrap_then_rls_read_then_roleassignment_write_in_one_transaction",
            "test_forged_gucs_without_private_capability_return_no_rows",
            "test_capability_replay_after_commit_fails_in_new_transaction",
            "test_secret_rotation_invalidates_old_digest_and_accepts_only_new_digest",
            "test_revocation_pair_is_enforced_and_revoked_session_fails_closed",
            "test_user_membership_and_session_locks_are_held_until_request_commit",
            "test_membership_suspension_invalidates_future_bootstrap",
            "test_savepoint_rollback_removes_capability_and_restores_transaction_local_guc",
            "test_transaction_rollback_and_cross_backend_capability_replay_are_denied",
            "test_user_credential_version_change_invalidates_existing_session",
            "test_bootstrap_security_definer_owner_search_path_and_execute_grants",
            "test_roleassignment_insert_and_event_are_rolled_back_with_request_transaction",
            "test_session_revocation_serializes_after_inflight_bootstrap",
        ):
            with self.subTest(required=required):
                self.assertIn(required, tests)


    def test_backend_pid_and_xid8_lifecycle_cases_are_exercised(self) -> None:
        sql = FIXTURE.read_text(encoding="utf-8")
        self.assertRegex(
            sql,
            r"transaction_id\s+XID8\s+NOT NULL",
        )
        self.assertIn("pg_current_xact_id()", sql)
        self.assertIn("pg_current_xact_id_if_assigned()", sql)

        tests = INTEGRATION.read_text(encoding="utf-8")
        for required in (
            "from sqlalchemy.pool import NullPool",
            "test_physical_disconnect_and_reconnect_rejects_previous_capability",
            "test_synthetic_backend_pid_collision_with_different_xid_is_denied",
            "test_unassigned_xid_cannot_authorize_even_with_matching_backend_pid",
            "test_xid8_type_and_values_across_32_bit_xid_boundary",
            "test_xid8_function_returns_top_level_xid_inside_savepoint",
            "pg_stat_activity",
            "pg_current_xact_id_if_assigned",
            "4294967295",
            "4294967296",
        ):
            with self.subTest(required=required):
                self.assertIn(required, tests)


    def test_capability_cleanup_proof_is_present_and_least_privileged(self) -> None:
        sql = FIXTURE.read_text(encoding="utf-8")
        for required in (
            "hudoorak_context_cleanup_fn_owner",
            "hudoorak_context_cleanup_executor",
            "cleanup_reads_expired_request_contexts",
            "cleanup_deletes_expired_request_contexts",
            "cleanup_expired_request_contexts",
            "pg_advisory_xact_lock",
            "INTERVAL '24 hours'",
            "p_batch_size > 10",
            "GRANT DELETE ON private_auth.request_contexts TO hudoorak_context_cleanup_fn_owner",
        ):
            with self.subTest(required=required):
                self.assertIn(required, sql)

        tests = INTEGRATION.read_text(encoding="utf-8")
        for required in (
            "test_cleanup_does_not_delete_uncommitted_inflight_capability",
            "test_cleanup_deletes_old_committed_capability_and_replay_is_denied",
            "test_cleanup_retains_recent_rows_and_enforces_hard_batch_limit",
            "test_cleanup_transaction_rollback_restores_deleted_capability",
            "test_cleanup_function_and_table_remain_unavailable_to_application_login",
            "SET LOCAL ROLE hudoorak_context_cleanup_executor",
            "cleanup_expired_request_contexts",
        ):
            with self.subTest(required=required):
                self.assertIn(required, tests)

        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('"hudoorak_context_cleanup_fn_owner"', workflow)
        self.assertIn('"hudoorak_context_cleanup_executor"', workflow)



    def test_cross_cluster_restore_fence_is_generation_bound_and_two_cluster_proven(self) -> None:
        sql = FIXTURE.read_text(encoding="utf-8")
        for required in (
            "CREATE TABLE private_auth.deployment_gate",
            "deployment_generation UUID NOT NULL",
            "CREATE POLICY restore_manages_deployment_gate",
            "CREATE POLICY restore_invalidates_request_contexts",
            "g.generation_id = c.deployment_generation",
            "g.admission_state = 'active'",
            "GRANT SELECT, INSERT, UPDATE ON private_auth.deployment_gate TO hudoorak_restore_operator",
        ):
            with self.subTest(fixture_required=required):
                self.assertIn(required, sql)

        tests = INTEGRATION.read_text(encoding="utf-8")
        for required in (
            "test_logical_restore_copies_old_capability_but_generation_fence_denies_replay",
            "--exclude-table-data=private_auth.deployment_gate",
            "pg_dump",
            "pg_restore",
            "pg_control_system()",
            "synthetic PID/XID8 collision",
            "hudoorak_restore_operator",
            "new Bootstrap should succeed only after restore admission is established",
        ):
            with self.subTest(test_required=required):
                self.assertIn(required, tests)

        workflow = WORKFLOW.read_text(encoding="utf-8")
        for required in (
            "postgres_restore:",
            "5433:5432",
            "HUDOORAK_UNIFIED_TEST_RESTORE_ADMIN_DATABASE_URL",
            "HUDOORAK_UNIFIED_TEST_RESTORE_APP_DATABASE_URL",
            "HUDOORAK_SOURCE_PG_CONTAINER",
            "HUDOORAK_RESTORE_PG_CONTAINER",
            '"hudoorak_restore_operator"',
        ):
            with self.subTest(workflow_required=required):
                self.assertIn(required, workflow)


    def test_physical_basebackup_pitr_and_sibling_clone_generation_proof_is_exercised(self) -> None:
        tests = INTEGRATION.read_text(encoding="utf-8")
        for required in (
            "test_physical_basebackup_pitr_and_sibling_clones_get_distinct_generations",
            "pg_basebackup",
            "global/pg_control",
            "system_identifier",
            "archive_mode = 'on'",
            "archive_command",
            "pg_switch_wal",
            "recovery.signal",
            "postgresql.auto.conf",
            "configured_restore_command",
            "recovery_target_lsn",
            "recovery_target_action = 'promote'",
            "pg_is_in_recovery",
            "_physical_rotate_generation_and_prove_denial",
            'if input_text is not None:\n            command.append("-i")',
            "SET SESSION AUTHORIZATION hudoorak_app",
            "hudoorak_restore_operator",
            "_physical_bootstrap_as_application",
            "bootstrap_rows=1",
            "after_context=0",
        ):
            with self.subTest(required=required):
                self.assertIn(required, tests)


    def test_cleanup_outage_benchmark_covers_three_scales_and_safe_recovery(self) -> None:
        tests = INTEGRATION.read_text(encoding="utf-8")
        for required in (
            "test_cleanup_scheduler_outage_backlog_recovers_at_three_scales",
            "dataset_sizes = (100, 1000, 3000)",
            "batch_sizes = (5, 10)",
            "outage_hours_simulated = 48",
            "_seed_cleanup_scheduler_backlog",
            "generate_series(1, :row_count)",
            "issued_at=pg_catalog.clock_timestamp()-INTERVAL '48 hours'",
            "batch_p50_ms",
            "batch_p95_ms",
            "rows_per_second",
            "pg_current_wal_insert_lsn()",
            "pg_wal_lsn_diff(",
            '"wal_bytes"',
            "HUDOORAK_CLEANUP_OUTAGE_BENCHMARK=",
            "inflight_capability_retained",
            "recent_rows_retained",
            "self.assertLessEqual(",
        ):
            with self.subTest(required=required):
                self.assertIn(required, tests)

        sql = FIXTURE.read_text(encoding="utf-8")
        self.assertIn("p_batch_size > 10", sql)
        self.assertIn("pg_advisory_xact_lock", sql)
        self.assertNotIn(
            "CREATE INDEX ix_private_auth_request_contexts_issued_at",
            sql,
            "The benchmark must not silently introduce the unapproved issued_at index.",
        )



if __name__ == "__main__":
    unittest.main()
