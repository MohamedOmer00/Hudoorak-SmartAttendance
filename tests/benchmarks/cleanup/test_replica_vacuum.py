"""Isolated Primary/Streaming Replica and dead-tuple/VACUUM benchmark."""
from __future__ import annotations
import json, os, threading, time, unittest
from sqlalchemy import create_engine, text
import tests.integration.test_unified_identity_bootstrap_rbac_postgres as fixture_module

class CleanupReplicaVacuumBenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not fixture_module.APP_URL:
            raise unittest.SkipTest("Requires isolated disposable PostgreSQL URLs.")
        replica_url = os.environ.get("HUDOORAK_BENCHMARK_REPLICA_DATABASE_URL")
        if not replica_url:
            raise unittest.SkipTest("Requires the disposable streaming replica URL.")
        fixture_module.PostgreSQLRoleAssignmentPersistenceTests.setUpClass()
        cls.fixture = fixture_module.PostgreSQLRoleAssignmentPersistenceTests("runTest")
        cls.admin_engine = fixture_module.PostgreSQLRoleAssignmentPersistenceTests.admin_engine
        cls.replica_engine = create_engine(replica_url, pool_pre_ping=True, connect_args={"connect_timeout": 5})

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "replica_engine"): cls.replica_engine.dispose()
        if hasattr(fixture_module.PostgreSQLRoleAssignmentPersistenceTests, "admin_engine"):
            fixture_module.PostgreSQLRoleAssignmentPersistenceTests.tearDownClass()

    def _primary_lsn(self):
        with self.admin_engine.connect() as c:
            value = c.execute(text("SELECT pg_current_wal_lsn()::text")).scalar_one()
            c.rollback()
        return value

    def _wait_for_replay(self, target_lsn, timeout_seconds=60.0):
        started, deadline = time.perf_counter(), time.perf_counter() + timeout_seconds
        while time.perf_counter() < deadline:
            with self.replica_engine.connect() as c:
                caught_up = c.execute(text(
                    "SELECT pg_last_wal_replay_lsn() >= CAST(:target AS pg_lsn)"
                ), {"target": target_lsn}).scalar_one()
                c.rollback()
            if caught_up: return round(time.perf_counter() - started, 4)
            time.sleep(0.05)
        raise AssertionError(f"Replica failed to replay {target_lsn}; replay LSN={self._replica_lsn()}")

    def _replica_lsn(self):
        with self.replica_engine.connect() as c:
            value = c.execute(text("SELECT pg_last_wal_replay_lsn()::text")).scalar_one()
            c.rollback()
        return value

    def _seed(self, rows):
        with self.admin_engine.begin() as c:
            c.execute(text("DELETE FROM private_auth.request_contexts"))
            c.execute(text("ALTER TABLE private_auth.request_contexts SET (autovacuum_enabled=false)"))
        seeded, _ = self.fixture._seed_cleanup_scheduler_backlog(rows, recent_rows=5)
        self.assertEqual(seeded, rows)
        with self.admin_engine.begin() as c:
            c.execute(text("ANALYZE private_auth.request_contexts"))

    def _table_metrics(self, stage):
        with self.admin_engine.connect() as c:
            row = c.execute(text("""
                SELECT s.n_live_tup, s.n_dead_tup, s.n_tup_ins, s.n_tup_del,
                       s.last_autovacuum, s.last_vacuum,
                       pg_catalog.pg_relation_size('private_auth.request_contexts') AS heap_bytes,
                       (SELECT count(*) FROM private_auth.request_contexts) AS exact_live_rows
                FROM pg_catalog.pg_stat_user_tables s
                WHERE s.schemaname='private_auth' AND s.relname='request_contexts'
            """)).mappings().one()
            c.rollback()
        return {
            "stage": stage, "estimated_live_tuples": row["n_live_tup"],
            "estimated_dead_tuples": row["n_dead_tup"], "cumulative_inserts": row["n_tup_ins"],
            "cumulative_deletes": row["n_tup_del"],
            "last_autovacuum": str(row["last_autovacuum"]) if row["last_autovacuum"] else None,
            "last_vacuum": str(row["last_vacuum"]) if row["last_vacuum"] else None,
            "heap_bytes": row["heap_bytes"], "exact_live_rows": row["exact_live_rows"],
        }

    def _sample_lag(self):
        stop, samples = threading.Event(), []
        def sample():
            while not stop.is_set():
                try:
                    with self.admin_engine.connect() as c:
                        row = c.execute(text("""
                            SELECT COALESCE(pg_catalog.pg_wal_lsn_diff(
                                pg_catalog.pg_current_wal_lsn(), replay_lsn),0)::bigint AS lag_bytes,
                                   COALESCE(EXTRACT(EPOCH FROM replay_lag)*1000,0) AS lag_ms
                            FROM pg_catalog.pg_stat_replication LIMIT 1
                        """)).mappings().first()
                        c.rollback()
                    if row: samples.append({"lag_bytes": int(row["lag_bytes"]), "lag_ms": float(row["lag_ms"])})
                except Exception: pass
                stop.wait(0.05)
        thread = threading.Thread(target=sample, daemon=True)
        thread.start()
        return stop, thread, samples

    def _cleanup(self, batch):
        deleted_total, latencies = 0, []
        with self.admin_engine.connect() as c:
            while True:
                tx = c.begin()
                try:
                    c.execute(text("SET LOCAL ROLE hudoorak_context_cleanup_executor"))
                    started = time.perf_counter()
                    deleted = c.execute(
                        text("SELECT private_auth.cleanup_expired_request_contexts(:n)"), {"n": batch}
                    ).scalar_one()
                    tx.commit()
                    elapsed = (time.perf_counter()-started)*1000
                except Exception:
                    tx.rollback()
                    raise
                if deleted == 0: break
                self.assertGreaterEqual(deleted, 0)
                self.assertLessEqual(deleted, batch)
                deleted_total += deleted
                latencies.append(elapsed)
        return deleted_total, latencies

    @staticmethod
    def _pct(values, p):
        ordered = sorted(values)
        return round(ordered[max(0, (p*len(ordered)+99)//100-1)], 3) if ordered else 0.0

    def test_primary_replica_cleanup_dead_tuples_and_vacuum(self):
        rows, batch = 10_000, 10
        self._seed(rows)
        self._wait_for_replay(self._primary_lsn())
        before = self._table_metrics("before_cleanup")
        stop, sampler, lag = self._sample_lag()
        started = time.perf_counter()
        try:
            deleted, batch_ms = self._cleanup(batch)
        finally:
            cleanup_seconds = time.perf_counter()-started
            stop.set()
            sampler.join(timeout=10)
        self.assertEqual(deleted, rows)
        self.assertTrue(lag, "No pg_stat_replication samples; lag measurement invalid.")
        cleanup_lsn = self._primary_lsn()
        cleanup_replay_wait = self._wait_for_replay(cleanup_lsn)
        # ANALYZE refreshes estimates but does not reclaim dead tuples.
        with self.admin_engine.begin() as c:
            c.execute(text("ANALYZE private_auth.request_contexts"))
        after_cleanup = self._table_metrics("after_cleanup_before_vacuum")
        self.assertEqual(after_cleanup["exact_live_rows"], 5)
        vacuum_started = time.perf_counter()
        with self.admin_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
            c.execute(text("VACUUM (ANALYZE) private_auth.request_contexts"))
        vacuum_seconds = time.perf_counter()-vacuum_started
        vacuum_lsn = self._primary_lsn()
        vacuum_replay_wait = self._wait_for_replay(vacuum_lsn)
        after_vacuum = self._table_metrics("after_vacuum_analyze")
        self.assertEqual(after_vacuum["exact_live_rows"], 5)
        self.assertEqual(self._replica_lsn(), vacuum_lsn)
        result = {
            "backlog_rows": rows, "batch_size": batch, "cleanup_batches": len(batch_ms),
            "cleanup_seconds": round(cleanup_seconds,4),
            "cleanup_rows_per_second": round(deleted/max(cleanup_seconds,0.000001),2),
            "cleanup_batch_p50_ms": self._pct(batch_ms,50),
            "cleanup_batch_p95_ms": self._pct(batch_ms,95),
            "cleanup_batch_max_ms": round(max(batch_ms),3),
            "replica_lag_samples_during_cleanup": len(lag),
            "replica_max_replay_lag_bytes": max(x["lag_bytes"] for x in lag),
            "replica_max_reported_replay_lag_ms": round(max(x["lag_ms"] for x in lag),3),
            "replica_replay_wait_after_cleanup_seconds": cleanup_replay_wait,
            "vacuum_analyze_seconds": round(vacuum_seconds,4),
            "replica_replay_wait_after_vacuum_seconds": vacuum_replay_wait,
            "table_metrics": [before, after_cleanup, after_vacuum],
            "cleanup_target_lsn": cleanup_lsn, "vacuum_target_lsn": vacuum_lsn,
            "replica_replay_lsn_after_vacuum": self._replica_lsn(),
        }
        print("HUDOORAK_REPLICA_VACUUM_BENCHMARK="+json.dumps(result,sort_keys=True),flush=True)

if __name__ == "__main__": unittest.main(verbosity=2)
