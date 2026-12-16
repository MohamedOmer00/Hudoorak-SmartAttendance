"""Fair repeated comparison of cleanup with and without a test-only B-tree index.

Every paired run uses the same backlog size, fixture distribution, cleanup
batch ceiling, eight-worker Bootstrap load, PostgreSQL topology, and measurement
window. All database objects are confined to disposable CI PostgreSQL.
"""
from __future__ import annotations

import json
import os
import re
import statistics
import subprocess
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import create_engine, text

import tests.integration.test_unified_identity_bootstrap_rbac_postgres as fixture_module


INDEX_NAME = "hudoorak_benchmark_request_contexts_issued_at"
SCALES = (10_000, 50_000)
REPEATS = 3
BATCH_SIZE = 10
WORKER_COUNT = 8
RECENT_ROWS = 5
# Equal wall-clock Bootstrap exposure for every paired scenario.
LOAD_WINDOW_SECONDS = 120.0


class CleanupFairIndexComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not fixture_module.APP_URL:
            raise unittest.SkipTest("Requires the isolated direct hudoorak_app PostgreSQL URL.")
        replica_url = os.environ.get("HUDOORAK_BENCHMARK_REPLICA_DATABASE_URL")
        cls.source_container = os.environ.get("SOURCE_PG_CONTAINER")
        if not replica_url or not cls.source_container:
            raise unittest.SkipTest(
                "Requires the disposable physical Replica URL and PostgreSQL Docker container."
            )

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
        cls.replica_engine = create_engine(
            replica_url, pool_pre_ping=True, connect_args={"connect_timeout": 5}
        )

    @classmethod
    def tearDownClass(cls) -> None:
        if hasattr(cls, "replica_engine"):
            cls.replica_engine.dispose()
        if hasattr(cls, "load_engine"):
            cls.load_engine.dispose()
        if hasattr(fixture_module.PostgreSQLRoleAssignmentPersistenceTests, "admin_engine"):
            fixture_module.PostgreSQLRoleAssignmentPersistenceTests.tearDownClass()

    def _exec_admin(self, statement: str) -> None:
        with self.admin_engine.begin() as connection:
            connection.execute(text(statement))

    def _primary_lsn(self) -> str:
        with self.admin_engine.connect() as connection:
            value = connection.execute(
                text("SELECT pg_catalog.pg_current_wal_lsn()::text")
            ).scalar_one()
            connection.rollback()
        return value

    def _replica_lsn(self) -> str:
        with self.replica_engine.connect() as connection:
            value = connection.execute(
                text("SELECT pg_catalog.pg_last_wal_replay_lsn()::text")
            ).scalar_one()
            connection.rollback()
        return value

    def _wait_for_replay(self, target_lsn: str, timeout_seconds: float = 120.0) -> float:
        started = time.perf_counter()
        deadline = started + timeout_seconds
        while time.perf_counter() < deadline:
            with self.replica_engine.connect() as connection:
                caught_up = connection.execute(
                    text(
                        "SELECT pg_catalog.pg_last_wal_replay_lsn() "
                        ">= CAST(:target AS pg_lsn)"
                    ),
                    {"target": target_lsn},
                ).scalar_one()
                connection.rollback()
            if caught_up:
                return round(time.perf_counter() - started, 4)
            time.sleep(0.05)
        raise AssertionError(
            f"Replica did not replay {target_lsn}; current replay LSN={self._replica_lsn()}."
        )

    def _index_exists(self) -> bool:
        with self.admin_engine.connect() as connection:
            exists = connection.execute(
                text(
                    """
                    SELECT EXISTS (
                        SELECT 1 FROM pg_catalog.pg_indexes
                        WHERE schemaname='private_auth'
                          AND tablename='request_contexts'
                          AND indexname=:index_name
                    )
                    """
                ),
                {"index_name": INDEX_NAME},
            ).scalar_one()
            connection.rollback()
        return bool(exists)

    def _configure_index(self, enabled: bool) -> None:
        if self._index_exists():
            self._exec_admin(f"DROP INDEX private_auth.{INDEX_NAME}")
        if enabled:
            self._exec_admin(
                f"CREATE INDEX {INDEX_NAME} "
                "ON private_auth.request_contexts (issued_at, capability_id)"
            )
        self.assertEqual(self._index_exists(), enabled)

    def _database_counters(self) -> dict[str, int | float]:
        with self.admin_engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT blks_read, blks_hit, temp_bytes, temp_files,
                           blk_read_time, blk_write_time, xact_commit
                    FROM pg_catalog.pg_stat_database
                    WHERE datname = pg_catalog.current_database()
                    """
                )
            ).mappings().one()
            connection.rollback()
        return {
            "blks_read": int(row["blks_read"]),
            "blks_hit": int(row["blks_hit"]),
            "temp_bytes": int(row["temp_bytes"]),
            "temp_files": int(row["temp_files"]),
            "blk_read_time_ms": float(row["blk_read_time"]),
            "blk_write_time_ms": float(row["blk_write_time"]),
            "xact_commit": int(row["xact_commit"]),
        }

    def _table_metrics(self) -> dict[str, int]:
        with self.admin_engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT
                        pg_catalog.pg_relation_size(
                            'private_auth.request_contexts'
                        )::bigint AS heap_bytes,
                        pg_catalog.pg_indexes_size(
                            'private_auth.request_contexts'
                        )::bigint AS index_bytes,
                        pg_catalog.pg_total_relation_size(
                            'private_auth.request_contexts'
                        )::bigint AS total_bytes,
                        count(*) FILTER (
                            WHERE issued_at < pg_catalog.clock_timestamp()
                                - INTERVAL '24 hours'
                        )::bigint AS eligible_rows,
                        count(*) FILTER (
                            WHERE issued_at >= pg_catalog.clock_timestamp()
                                - INTERVAL '24 hours'
                        )::bigint AS recent_rows
                    FROM private_auth.request_contexts
                    """
                )
            ).mappings().one()
            connection.rollback()
        return {key: int(value) for key, value in row.items()}

    def _replica_data_signature(self) -> tuple[int, str]:
        with self.replica_engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT count(*)::bigint,
                           md5(COALESCE(
                               string_agg(capability_id::text, ',' ORDER BY capability_id),
                               ''
                           ))
                    FROM private_auth.request_contexts
                    """
                )
            ).one()
            connection.rollback()
        return int(row[0]), str(row[1])

    def _primary_data_signature(self) -> tuple[int, str]:
        with self.admin_engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT count(*)::bigint,
                           md5(COALESCE(
                               string_agg(capability_id::text, ',' ORDER BY capability_id),
                               ''
                           ))
                    FROM private_auth.request_contexts
                    """
                )
            ).one()
            connection.rollback()
        return int(row[0]), str(row[1])

    @staticmethod
    def _percentile(values: list[float], percentile: int) -> float:
        ordered = sorted(values)
        index = max(0, (percentile * len(ordered) + 99) // 100 - 1)
        return round(ordered[index], 3)

    @staticmethod
    def _parse_memory_bytes(value: str) -> int:
        match = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*(B|KiB|MiB|GiB|TiB|kB|MB|GB|TB)", value)
        if not match:
            raise ValueError(f"Unable to parse Docker memory usage: {value!r}")
        number = float(match.group(1))
        unit = match.group(2)
        multipliers = {
            "B": 1, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3, "TiB": 1024**4,
            "kB": 1000, "MB": 1000**2, "GB": 1000**3, "TB": 1000**4,
        }
        return int(number * multipliers[unit])

    def _sample_container_resources(
        self, stop: threading.Event, samples: list[dict[str, float | int]],
        errors: list[str],
    ) -> None:
        while not stop.is_set():
            try:
                result = subprocess.run(
                    [
                        "docker", "stats", "--no-stream",
                        "--format", "{{.CPUPerc}}|{{.MemUsage}}",
                        self.source_container,
                    ],
                    capture_output=True, text=True, timeout=10, check=True,
                )
                output = result.stdout.strip()
                cpu_text, memory_text = output.split("|", 1)
                cpu_percent = float(cpu_text.strip().rstrip("%"))
                memory_used = memory_text.split("/", 1)[0].strip()
                samples.append({
                    "cpu_percent": cpu_percent,
                    "memory_used_bytes": self._parse_memory_bytes(memory_used),
                })
            except Exception as exc:
                errors.append(f"{type(exc).__name__}: {exc}")
            stop.wait(1.0)

    def _sample_replica_lag(
        self, stop: threading.Event, samples: list[dict[str, float | int]],
        errors: list[str],
    ) -> None:
        while not stop.is_set():
            try:
                with self.admin_engine.connect() as connection:
                    row = connection.execute(
                        text(
                            """
                            SELECT
                                COALESCE(
                                    pg_catalog.pg_wal_lsn_diff(
                                        pg_catalog.pg_current_wal_lsn(),
                                        COALESCE(replay_lsn, '0/0'::pg_lsn)
                                    ), 0
                                )::bigint AS lag_bytes,
                                COALESCE(
                                    EXTRACT(EPOCH FROM replay_lag) * 1000, 0
                                )::double precision AS lag_ms
                            FROM pg_catalog.pg_stat_replication
                            ORDER BY application_name
                            LIMIT 1
                            """
                        )
                    ).mappings().first()
                    connection.rollback()
                if row:
                    samples.append({
                        "lag_bytes": int(row["lag_bytes"]),
                        "lag_ms": float(row["lag_ms"]),
                    })
            except Exception as exc:
                errors.append(f"{type(exc).__name__}: {exc}")
            stop.wait(0.1)

    def _cleanup_batches(self) -> tuple[int, list[float]]:
        deleted_total = 0
        batch_latencies_ms: list[float] = []
        with self.admin_engine.connect() as connection:
            while True:
                transaction = connection.begin()
                try:
                    connection.execute(
                        text("SET LOCAL ROLE hudoorak_context_cleanup_executor")
                    )
                    started = time.perf_counter()
                    deleted = connection.execute(
                        text(
                            "SELECT private_auth.cleanup_expired_request_contexts(:batch_size)"
                        ),
                        {"batch_size": BATCH_SIZE},
                    ).scalar_one()
                    transaction.commit()
                    elapsed_ms = (time.perf_counter() - started) * 1000
                except Exception:
                    transaction.rollback()
                    raise

                if deleted == 0:
                    break
                if deleted < 0 or deleted > BATCH_SIZE:
                    raise AssertionError(
                        f"Cleanup exceeded its hard batch ceiling: {deleted} > {BATCH_SIZE}"
                    )
                deleted_total += deleted
                batch_latencies_ms.append(elapsed_ms)
        return deleted_total, batch_latencies_ms

    def _run_scenario(
        self, rows: int, indexed: bool, repetition: int
    ) -> dict[str, object]:
        # Rebuild a fresh dataset for each paired measurement. The eligible
        # backlog is 48h old; five recent rows must survive. Eight real
        # Bootstrap capabilities plus synthetic rows preserve the fixture's
        # exact row shape at both scales.
        self._configure_index(False)
        with self.admin_engine.begin() as connection:
            connection.execute(text("DELETE FROM private_auth.request_contexts"))

        seeded, _ = self.fixture._seed_cleanup_scheduler_backlog(
            rows, recent_rows=RECENT_ROWS
        )
        self.assertEqual(seeded, rows)
        self._configure_index(indexed)
        with self.admin_engine.begin() as connection:
            connection.execute(text("ANALYZE private_auth.request_contexts"))

        pre_cleanup_lsn = self._primary_lsn()
        seed_replay_wait = self._wait_for_replay(pre_cleanup_lsn)
        before = self._table_metrics()
        self.assertEqual(before["eligible_rows"], rows)
        self.assertEqual(before["recent_rows"], RECENT_ROWS)
        counters_before = self._database_counters()
        start_lsn = self._primary_lsn()

        stop_workers = threading.Event()
        start_barrier = threading.Barrier(WORKER_COUNT + 1)
        latency_lock = threading.Lock()
        bootstrap_latencies_ms: list[tuple[float, float]] = []
        bootstrap_failures: list[str] = []
        bootstrap_successes = [0]
        load_window_deadline = time.perf_counter() + LOAD_WINDOW_SECONDS

        def bootstrap_worker(worker_number: int) -> None:
            digest = bytes.fromhex(("a1" if worker_number % 2 == 0 else "b2") * 32)
            start_barrier.wait(timeout=30)
            while not stop_workers.is_set() and time.perf_counter() < load_window_deadline:
                started = time.perf_counter()
                try:
                    with self.load_engine.begin() as connection:
                        result = self.fixture._bootstrap(connection, digest)
                        if len(result) != 1:
                            raise AssertionError(
                                f"Bootstrap returned {len(result)} rows, expected one."
                            )
                    elapsed_ms = (time.perf_counter() - started) * 1000
                    with latency_lock:
                        bootstrap_latencies_ms.append((started, elapsed_ms))
                        bootstrap_successes[0] += 1
                except Exception as exc:
                    with latency_lock:
                        bootstrap_failures.append(f"{type(exc).__name__}: {exc}")
                    return

        executor = ThreadPoolExecutor(max_workers=WORKER_COUNT)
        futures = [
            executor.submit(bootstrap_worker, worker_number)
            for worker_number in range(WORKER_COUNT)
        ]
        start_barrier.wait(timeout=30)

        stop_samples = threading.Event()
        lag_samples: list[dict[str, float | int]] = []
        resource_samples: list[dict[str, float | int]] = []
        sampler_errors: list[str] = []
        lag_thread = threading.Thread(
            target=self._sample_replica_lag,
            args=(stop_samples, lag_samples, sampler_errors),
            daemon=True,
        )
        resource_thread = threading.Thread(
            target=self._sample_container_resources,
            args=(stop_samples, resource_samples, sampler_errors),
            daemon=True,
        )
        lag_thread.start()
        resource_thread.start()

        cleanup_started = time.perf_counter()
        try:
            deleted_total, batch_latencies_ms = self._cleanup_batches()
            cleanup_seconds = time.perf_counter() - cleanup_started
            cleanup_end_time = time.perf_counter()
            cleanup_end_lsn = self._primary_lsn()
            # Keep the same eight-worker Bootstrap exposure in every scenario,
            # even when indexed cleanup finishes much earlier than unindexed cleanup.
            remaining_window = load_window_deadline - time.perf_counter()
            if remaining_window > 0:
                time.sleep(remaining_window)
        finally:
            stop_samples.set()
            lag_thread.join(timeout=15)
            resource_thread.join(timeout=15)
            stop_workers.set()
            for future in futures:
                future.result(timeout=180)
            executor.shutdown(wait=True, cancel_futures=True)

        self.assertEqual(deleted_total, rows)
        self.assertGreater(bootstrap_successes[0], 0)
        self.assertGreaterEqual(time.perf_counter() - cleanup_started, LOAD_WINDOW_SECONDS - 1.0)
        self.assertEqual(
            bootstrap_failures, [],
            f"Concurrent Bootstrap failures: {bootstrap_failures[:5]}",
        )
        self.assertTrue(batch_latencies_ms, "No cleanup batches were measured.")
        self.assertTrue(lag_samples, "No Streaming Replica lag samples were captured.")
        self.assertTrue(resource_samples, "No Docker CPU/memory samples were captured.")
        self.assertEqual(sampler_errors, [], f"Sampler errors: {sampler_errors[:5]}")

        with self.admin_engine.connect() as connection:
            after = connection.execute(
                text(
                    """
                    SELECT
                        count(*) FILTER (
                            WHERE issued_at < pg_catalog.clock_timestamp()
                                - INTERVAL '24 hours'
                        )::bigint AS eligible_rows,
                        count(*) FILTER (
                            WHERE issued_at >= pg_catalog.clock_timestamp()
                                - INTERVAL '24 hours'
                        )::bigint AS retained_rows
                    FROM private_auth.request_contexts
                    """
                )
            ).mappings().one()
            connection.rollback()
        self.assertEqual(int(after["eligible_rows"]), 0)
        self.assertEqual(
            int(after["retained_rows"]), RECENT_ROWS + bootstrap_successes[0]
        )

        end_lsn = self._primary_lsn()
        replica_replay_wait = self._wait_for_replay(end_lsn)
        primary_signature = self._primary_data_signature()
        replica_signature = self._replica_data_signature()
        self.assertEqual(
            replica_signature, primary_signature,
            "Primary and Replica capability-row count/digest must match after catch-up.",
        )
        counters_after = self._database_counters()
        after_table = self._table_metrics()

        with self.admin_engine.connect() as connection:
            cleanup_wal_bytes = connection.execute(
                text(
                    "SELECT pg_catalog.pg_wal_lsn_diff("
                    "CAST(:end_lsn AS pg_lsn), CAST(:start_lsn AS pg_lsn))::bigint"
                ),
                {"start_lsn": start_lsn, "end_lsn": cleanup_end_lsn},
            ).scalar_one()
            wal_bytes = connection.execute(
                text(
                    "SELECT pg_catalog.pg_wal_lsn_diff("
                    "CAST(:end_lsn AS pg_lsn), CAST(:start_lsn AS pg_lsn))::bigint"
                ),
                {"start_lsn": start_lsn, "end_lsn": end_lsn},
            ).scalar_one()
            connection.rollback()

        during_cleanup_latencies = [latency for started, latency in bootstrap_latencies_ms if started <= cleanup_end_time]
        after_cleanup_latencies = [latency for started, latency in bootstrap_latencies_ms if started > cleanup_end_time]
        all_bootstrap_latencies = [latency for _, latency in bootstrap_latencies_ms]
        resource_cpu = [float(item["cpu_percent"]) for item in resource_samples]
        resource_memory = [int(item["memory_used_bytes"]) for item in resource_samples]
        result: dict[str, object] = {
            "scale_rows": rows,
            "index_mode": "test_only_candidate_btree" if indexed else "no_index",
            "repetition": repetition,
            "batch_size": BATCH_SIZE,
            "worker_count": WORKER_COUNT,
            "seed_replica_replay_wait_seconds": seed_replay_wait,
            "cleanup_batches": len(batch_latencies_ms),
            "cleanup_drain_seconds": round(cleanup_seconds, 4),
            "cleanup_rows_per_second": round(rows / max(cleanup_seconds, 0.000001), 2),
            "cleanup_batch_p50_ms": self._percentile(batch_latencies_ms, 50),
            "cleanup_batch_p95_ms": self._percentile(batch_latencies_ms, 95),
            "cleanup_batch_max_ms": round(max(batch_latencies_ms), 3),
            "bootstrap_successes_fixed_window": bootstrap_successes[0],
            "bootstrap_successes_during_cleanup": len(during_cleanup_latencies),
            "bootstrap_failures": len(bootstrap_failures),
            "bootstrap_window_seconds": LOAD_WINDOW_SECONDS,
            "bootstrap_during_cleanup_p50_ms": self._percentile(during_cleanup_latencies, 50),
            "bootstrap_during_cleanup_p95_ms": self._percentile(during_cleanup_latencies, 95),
            "bootstrap_during_cleanup_max_ms": round(max(during_cleanup_latencies), 3),
            "bootstrap_after_cleanup_p95_ms": self._percentile(after_cleanup_latencies, 95) if after_cleanup_latencies else 0.0,
            "bootstrap_p50_ms": self._percentile(all_bootstrap_latencies, 50),
            "bootstrap_p95_ms": self._percentile(all_bootstrap_latencies, 95),
            "bootstrap_max_ms": round(max(all_bootstrap_latencies), 3),
            "wal_bytes_during_cleanup": int(cleanup_wal_bytes),
            "wal_bytes_cleanup_plus_bootstrap": int(wal_bytes),
            "replica_lag_sample_count": len(lag_samples),
            "replica_max_lag_bytes": max(int(item["lag_bytes"]) for item in lag_samples),
            "replica_max_reported_lag_ms": round(
                max(float(item["lag_ms"]) for item in lag_samples), 3
            ),
            "replica_replay_wait_seconds": replica_replay_wait,
            "container_cpu_average_percent": round(statistics.mean(resource_cpu), 3),
            "container_cpu_max_percent": round(max(resource_cpu), 3),
            "container_memory_average_bytes": int(statistics.mean(resource_memory)),
            "container_memory_max_bytes": max(resource_memory),
            "database_blks_read_delta": counters_after["blks_read"] - counters_before["blks_read"],
            "database_blks_hit_delta": counters_after["blks_hit"] - counters_before["blks_hit"],
            "database_temp_bytes_delta": counters_after["temp_bytes"] - counters_before["temp_bytes"],
            "database_temp_files_delta": counters_after["temp_files"] - counters_before["temp_files"],
            "database_blk_read_time_ms_delta": round(
                counters_after["blk_read_time_ms"] - counters_before["blk_read_time_ms"], 3
            ),
            "database_blk_write_time_ms_delta": round(
                counters_after["blk_write_time_ms"] - counters_before["blk_write_time_ms"], 3
            ),
            "database_xact_commit_delta": counters_after["xact_commit"] - counters_before["xact_commit"],
            "heap_bytes_before": before["heap_bytes"],
            "index_bytes_before": before["index_bytes"],
            "total_relation_bytes_after": after_table["total_bytes"],
            "eligible_rows_remaining": int(after["eligible_rows"]),
            "recent_and_new_rows_retained": int(after["retained_rows"]),
            "primary_replica_signature_match": primary_signature == replica_signature,
        }
        return result

    @staticmethod
    def _median_summary(results: list[dict[str, object]]) -> dict[str, object]:
        numeric_keys = (
            "cleanup_drain_seconds", "cleanup_rows_per_second",
            "cleanup_batch_p50_ms", "cleanup_batch_p95_ms",
            "bootstrap_successes_during_cleanup", "bootstrap_successes_fixed_window",
            "bootstrap_during_cleanup_p95_ms", "bootstrap_after_cleanup_p95_ms", "bootstrap_p95_ms",
            "wal_bytes_during_cleanup", "wal_bytes_cleanup_plus_bootstrap", "replica_max_lag_bytes",
            "replica_max_reported_lag_ms", "replica_replay_wait_seconds",
            "container_cpu_average_percent", "container_cpu_max_percent",
            "container_memory_average_bytes", "container_memory_max_bytes",
            "database_blks_read_delta", "database_blks_hit_delta",
            "database_temp_bytes_delta", "database_temp_files_delta",
            "database_blk_read_time_ms_delta", "database_blk_write_time_ms_delta",
        )
        summary: dict[str, object] = {
            "scale_rows": results[0]["scale_rows"],
            "index_mode": results[0]["index_mode"],
            "repetitions": len(results),
        }
        for key in numeric_keys:
            values = [float(result[key]) for result in results]
            summary[f"median_{key}"] = round(statistics.median(values), 3)
            summary[f"min_{key}"] = round(min(values), 3)
            summary[f"max_{key}"] = round(max(values), 3)
        return summary

    def test_fair_repeated_index_comparison_with_bootstrap_and_replica(self) -> None:
        raw_results: list[dict[str, object]] = []
        for scale in SCALES:
            for repetition in range(1, REPEATS + 1):
                # Alternate paired order between repetitions to reduce fixed
                # order/cache bias; every pair has identical row count and load.
                modes = (False, True) if repetition % 2 else (True, False)
                for indexed in modes:
                    raw_results.append(
                        self._run_scenario(scale, indexed, repetition)
                    )

        summaries = []
        for scale in SCALES:
            for indexed in (False, True):
                matched = [
                    result for result in raw_results
                    if result["scale_rows"] == scale
                    and result["index_mode"] == (
                        "test_only_candidate_btree" if indexed else "no_index"
                    )
                ]
                self.assertEqual(len(matched), REPEATS)
                summaries.append(self._median_summary(matched))

        self.assertEqual(len(raw_results), len(SCALES) * REPEATS * 2)
        self.assertTrue(
            all(result["bootstrap_failures"] == 0 for result in raw_results)
        )
        self.assertTrue(
            all(result["primary_replica_signature_match"] for result in raw_results)
        )
        report = {
            "method": {
                "postgresql_major": 18,
                "scales": list(SCALES),
                "repetitions_per_scale_and_mode": REPEATS,
                "index_modes": ["no_index", "test_only_candidate_btree"],
                "candidate_index": "(issued_at, capability_id)",
                "batch_size": BATCH_SIZE,
                "bootstrap_workers": WORKER_COUNT,
                "recent_rows": RECENT_ROWS,
                "outage_backlog_age": "48 hours (timestamp simulation)",
                "paired_order": "alternating by repetition",
                "wal_scope": "equal 120-second eight-worker Bootstrap window; separate WAL through cleanup completion",
                "bootstrap_window_seconds": LOAD_WINDOW_SECONDS,
                "resource_scope": "Docker container hosting disposable Primary and Replica",
            },
            "summaries_median_min_max": summaries,
            "raw_runs": raw_results,
        }
        print(
            "HUDOORAK_FAIR_INDEX_COMPARISON="
            + json.dumps(report, sort_keys=True),
            flush=True,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
