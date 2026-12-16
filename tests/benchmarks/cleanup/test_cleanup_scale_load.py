"""Isolated scale + concurrent Bootstrap benchmark for test-only cleanup proof.

This suite reuses the existing disposable PostgreSQL conformance fixture. It
never connects to a production host/database, and does not alter production
DDL, grants, application code, or scheduler configuration.

10k scenarios retain the fixture's no-index baseline. The 100k scenario adds
one explicitly test-only B-tree candidate index to keep a 10k-transaction
drain practical; this is a measurement variant, not an index recommendation.
"""
from __future__ import annotations

import json
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import create_engine, text

import tests.integration.test_unified_identity_bootstrap_rbac_postgres as fixture_module


class CleanupScaleLoadBenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not fixture_module.APP_URL:
            raise unittest.SkipTest("Requires the isolated direct hudoorak_app PostgreSQL URL.")
        # Provision the exact same disposable fixture used by the conformance suite.
        fixture_module.PostgreSQLRoleAssignmentPersistenceTests.setUpClass()
        cls.fixture = fixture_module.PostgreSQLRoleAssignmentPersistenceTests("runTest")
        cls.admin_engine = fixture_module.PostgreSQLRoleAssignmentPersistenceTests.admin_engine
        cls.load_engine = create_engine(
            fixture_module.APP_URL,
            pool_pre_ping=True,
            pool_size=12,
            max_overflow=4,
            pool_timeout=10,
            connect_args={"connect_timeout": 5},
        )

    @classmethod
    def tearDownClass(cls) -> None:
        if hasattr(cls, "load_engine"):
            cls.load_engine.dispose()
        if hasattr(fixture_module.PostgreSQLRoleAssignmentPersistenceTests, "admin_engine"):
            fixture_module.PostgreSQLRoleAssignmentPersistenceTests.tearDownClass()

    def _clear_contexts(self) -> None:
        with self.admin_engine.begin() as connection:
            connection.execute(text("DELETE FROM private_auth.request_contexts"))

    def _create_candidate_index(self) -> None:
        # This index exists only in the disposable benchmark database.
        with self.admin_engine.begin() as connection:
            connection.execute(text(
                "CREATE INDEX hudoorak_benchmark_request_contexts_issued_at "
                "ON private_auth.request_contexts (issued_at, capability_id)"
            ))

    def _index_mode(self) -> str:
        with self.admin_engine.connect() as connection:
            found = connection.execute(text("""
                SELECT count(*)
                FROM pg_catalog.pg_indexes
                WHERE schemaname='private_auth'
                  AND tablename='request_contexts'
                  AND indexname='hudoorak_benchmark_request_contexts_issued_at'
            """)).scalar_one()
            connection.rollback()
        return "candidate_btree_test_only" if found else "fixture_no_issued_at_index"

    @staticmethod
    def _percentile(values: list[float], percentile: int) -> float:
        ordered = sorted(values)
        index = max(0, (percentile * len(ordered) + 99) // 100 - 1)
        return round(ordered[index], 3)

    def _run_cleanup_batches(self, batch_size: int) -> tuple[int, list[float]]:
        deleted_total = 0
        batch_latencies_ms: list[float] = []
        # One admin connection is reused, but every deletion batch commits
        # independently, matching the cleanup function's transaction boundary.
        with self.admin_engine.connect() as connection:
            while True:
                transaction = connection.begin()
                try:
                    connection.execute(text("SET LOCAL ROLE hudoorak_context_cleanup_executor"))
                    started = time.perf_counter()
                    deleted = connection.execute(
                        text("SELECT private_auth.cleanup_expired_request_contexts(:batch_size)"),
                        {"batch_size": batch_size},
                    ).scalar_one()
                    transaction.commit()
                    elapsed_ms = (time.perf_counter() - started) * 1000
                except Exception:
                    transaction.rollback()
                    raise

                if deleted == 0:
                    break
                if deleted < 0 or deleted > batch_size:
                    raise AssertionError(
                        f"Cleanup exceeded its hard batch ceiling: {deleted} > {batch_size}"
                    )
                deleted_total += deleted
                batch_latencies_ms.append(elapsed_ms)
        return deleted_total, batch_latencies_ms

    def _run_scenario(self, dataset_rows: int, batch_size: int, use_candidate_index: bool) -> dict:
        self._clear_contexts()
        seeded_rows, _recent_tokens = self.fixture._seed_cleanup_scheduler_backlog(
            dataset_rows, recent_rows=5
        )
        self.assertEqual(seeded_rows, dataset_rows)

        if use_candidate_index:
            self._create_candidate_index()
        index_mode = self._index_mode()

        with self.admin_engine.connect() as connection:
            before = connection.execute(text("""
                SELECT
                    count(*) FILTER (
                        WHERE issued_at < pg_catalog.clock_timestamp()-INTERVAL '24 hours'
                    ),
                    count(*) FILTER (
                        WHERE issued_at >= pg_catalog.clock_timestamp()-INTERVAL '24 hours'
                    )
                FROM private_auth.request_contexts
            """)).one()
            connection.rollback()
        self.assertEqual(before, (dataset_rows, 5))

        worker_count = 8
        stop = threading.Event()
        start_barrier = threading.Barrier(worker_count + 1)
        latency_lock = threading.Lock()
        bootstrap_latencies_ms: list[float] = []
        bootstrap_failures: list[str] = []
        bootstrap_successes = [0]

        def bootstrap_worker(worker_number: int) -> None:
            digest = bytes.fromhex(("a1" if worker_number % 2 == 0 else "b2") * 32)
            start_barrier.wait(timeout=30)
            while not stop.is_set():
                started = time.perf_counter()
                try:
                    with self.load_engine.begin() as connection:
                        rows = self.fixture._bootstrap(connection, digest)
                        if len(rows) != 1:
                            raise AssertionError(f"Bootstrap returned {len(rows)} rows, expected one.")
                    elapsed_ms = (time.perf_counter() - started) * 1000
                    with latency_lock:
                        bootstrap_latencies_ms.append(elapsed_ms)
                        bootstrap_successes[0] += 1
                except Exception as exc:  # recorded and asserted after all workers stop
                    with latency_lock:
                        bootstrap_failures.append(f"{type(exc).__name__}: {exc}")
                    return

        executor = ThreadPoolExecutor(max_workers=worker_count)
        futures = [
            executor.submit(bootstrap_worker, worker_number)
            for worker_number in range(worker_count)
        ]
        start_barrier.wait(timeout=30)

        cleanup_started = time.perf_counter()
        try:
            deleted_total, batch_latencies_ms = self._run_cleanup_batches(batch_size)
        finally:
            cleanup_seconds = time.perf_counter() - cleanup_started
            stop.set()
            for future in futures:
                future.result(timeout=120)
            executor.shutdown(wait=True, cancel_futures=True)

        self.assertEqual(deleted_total, dataset_rows)
        self.assertGreater(bootstrap_successes[0], 0)
        self.assertEqual(
            bootstrap_failures, [],
            f"Concurrent Bootstrap errors observed during cleanup: {bootstrap_failures[:5]}",
        )

        with self.admin_engine.connect() as connection:
            after = connection.execute(text("""
                SELECT
                    count(*) FILTER (
                        WHERE issued_at < pg_catalog.clock_timestamp()-INTERVAL '24 hours'
                    ),
                    count(*) FILTER (
                        WHERE issued_at >= pg_catalog.clock_timestamp()-INTERVAL '24 hours'
                    )
                FROM private_auth.request_contexts
            """)).one()
            connection.rollback()

        self.assertEqual(after[0], 0, "All eligible outage-backlog rows must be drained.")
        self.assertEqual(
            after[1], 5 + bootstrap_successes[0],
            "Recent rows and every successful concurrent Bootstrap capability must remain.",
        )
        self.assertTrue(batch_latencies_ms)

        return {
            "dataset_rows": dataset_rows,
            "batch_size": batch_size,
            "index_mode": index_mode,
            "cleanup_batches": len(batch_latencies_ms),
            "rows_deleted": deleted_total,
            "cleanup_drain_seconds": round(cleanup_seconds, 4),
            "cleanup_rows_per_second": round(deleted_total / max(cleanup_seconds, 0.000001), 2),
            "cleanup_batch_p50_ms": self._percentile(batch_latencies_ms, 50),
            "cleanup_batch_p95_ms": self._percentile(batch_latencies_ms, 95),
            "cleanup_batch_max_ms": round(max(batch_latencies_ms), 3),
            "bootstrap_workers": worker_count,
            "bootstrap_successes_during_cleanup": bootstrap_successes[0],
            "bootstrap_failures": len(bootstrap_failures),
            "bootstrap_p50_ms": self._percentile(bootstrap_latencies_ms, 50),
            "bootstrap_p95_ms": self._percentile(bootstrap_latencies_ms, 95),
            "bootstrap_max_ms": round(max(bootstrap_latencies_ms), 3),
            "bootstrap_requests_per_cleanup_second": round(
                bootstrap_successes[0] / max(cleanup_seconds, 0.000001), 2
            ),
            "eligible_rows_remaining": after[0],
            "recent_and_new_rows_retained": after[1],
        }

    def test_10k_and_100k_cleanup_with_concurrent_bootstrap(self) -> None:
        results = [
            self._run_scenario(10_000, 5, use_candidate_index=False),
            self._run_scenario(10_000, 10, use_candidate_index=False),
            self._run_scenario(100_000, 10, use_candidate_index=True),
        ]
        print(
            "HUDOORAK_CLEANUP_SCALE_LOAD_BENCHMARK="
            + json.dumps(results, sort_keys=True),
            flush=True,
        )
        self.assertEqual(len(results), 3)
        self.assertEqual(
            [item["dataset_rows"] for item in results],
            [10_000, 10_000, 100_000],
        )
        self.assertTrue(all(item["bootstrap_failures"] == 0 for item in results))


if __name__ == "__main__":
    unittest.main(verbosity=2)
