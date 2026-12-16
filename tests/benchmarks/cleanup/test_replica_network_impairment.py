"""Real loopback-netem and TCP-partition proof for disposable Primary/Replica."""
from __future__ import annotations
import json, os, subprocess, time, unittest
from sqlalchemy import create_engine, text
import tests.integration.test_unified_identity_bootstrap_rbac_postgres as fixture_module

CONTAINER = os.environ.get("HUDOORAK_BENCHMARK_CONTAINER", "hudoorak-replica-network-benchmark")

def docker_exec(*args):
    return subprocess.run(["docker", "exec", CONTAINER, *args], check=True,
                          text=True, capture_output=True, timeout=30).stdout.strip()

class ReplicaNetworkImpairmentBenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not fixture_module.APP_URL:
            raise unittest.SkipTest("Requires isolated disposable PostgreSQL URLs.")
        replica_url = os.environ.get("HUDOORAK_BENCHMARK_REPLICA_DATABASE_URL")
        if not replica_url:
            raise unittest.SkipTest("Requires disposable streaming replica URL.")
        fixture_module.PostgreSQLRoleAssignmentPersistenceTests.setUpClass()
        cls.admin_engine = fixture_module.PostgreSQLRoleAssignmentPersistenceTests.admin_engine
        cls.replica_engine = create_engine(replica_url, pool_pre_ping=True,
                                           connect_args={"connect_timeout": 5})

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "replica_engine"):
            cls.replica_engine.dispose()
        if hasattr(fixture_module.PostgreSQLRoleAssignmentPersistenceTests, "admin_engine"):
            fixture_module.PostgreSQLRoleAssignmentPersistenceTests.tearDownClass()

    def _primary(self, sql, params=None):
        with self.admin_engine.begin() as c:
            result = c.execute(text(sql), params or {})
            return result.scalar() if result.returns_rows else None

    def _replica(self, sql, params=None):
        with self.replica_engine.connect() as c:
            value = c.execute(text(sql), params or {}).scalar()
            c.rollback()
            return value

    def _primary_lsn(self):
        return self._primary("SELECT pg_current_wal_lsn()::text")

    def _replica_lsn(self):
        return self._replica("SELECT pg_last_wal_replay_lsn()::text")

    def _wait_replay(self, target, timeout=120):
        started = time.perf_counter()
        while time.perf_counter() - started < timeout:
            if self._replica("SELECT pg_last_wal_replay_lsn() >= CAST(:x AS pg_lsn)", {"x": target}):
                return round(time.perf_counter() - started, 4)
            time.sleep(0.1)
        raise AssertionError(f"Replica failed to replay {target}; current={self._replica_lsn()}")

    def _snapshot(self):
        with self.admin_engine.connect() as c:
            row = c.execute(text("""
                SELECT state,
                  COALESCE(pg_wal_lsn_diff(pg_current_wal_lsn(), replay_lsn),0)::bigint lag_bytes,
                  COALESCE(EXTRACT(EPOCH FROM replay_lag)*1000,0) lag_ms
                FROM pg_stat_replication LIMIT 1
            """)).mappings().first()
            c.rollback()
        return dict(row) if row else None

    def test_netem_delay_loss_and_tcp_partition_recovery(self):
        qdisc = firewall = False
        report = {"network_profile": {"delay_ms": 100, "jitter_ms": 20, "loss_percent": 1}}
        try:
            self._primary("""
                CREATE TABLE IF NOT EXISTS public.hudoorak_replica_network_probe
                (id bigserial PRIMARY KEY, payload text NOT NULL)
            """)
            self._primary("TRUNCATE public.hudoorak_replica_network_probe RESTART IDENTITY")
            self._wait_replay(self._primary_lsn())

            # netem is applied to the isolated container loopback, the actual
            # Replica -> Primary 127.0.0.1:5432 WAL receiver connection.
            docker_exec("tc", "qdisc", "replace", "dev", "lo", "root", "netem",
                        "delay", "100ms", "20ms", "loss", "1%")
            qdisc = True
            impaired = []
            self._primary("""
                INSERT INTO public.hudoorak_replica_network_probe(payload)
                SELECT repeat('n',8192) FROM generate_series(1,512)
            """)
            impaired_target = self._primary_lsn()
            deadline = time.perf_counter() + 20
            while time.perf_counter() < deadline:
                snap = self._snapshot()
                if snap:
                    impaired.append(snap)
                if self._replica("SELECT pg_last_wal_replay_lsn() >= CAST(:x AS pg_lsn)",
                                 {"x": impaired_target}):
                    break
                time.sleep(0.1)
            impaired_replay = self._wait_replay(impaired_target, 90)
            report["netem"] = {
                "samples": len(impaired),
                "max_replay_distance_bytes": max((int(x["lag_bytes"]) for x in impaired), default=0),
                "max_reported_replay_lag_ms": round(max((float(x["lag_ms"]) for x in impaired), default=0), 3),
                "replay_to_target_seconds": impaired_replay,
                "target_lsn": impaired_target,
            }
            docker_exec("tc", "qdisc", "del", "dev", "lo", "root")
            qdisc = False

            # Apply a real 100% packet drop to the isolated loopback path.
            # Both PostgreSQL processes use 127.0.0.1 for WAL streaming;
            # host-to-container benchmark queries use the separate Docker bridge.
            docker_exec("tc", "qdisc", "replace", "dev", "lo", "root", "netem", "loss", "100%")
            qdisc = True
            partition_started = time.perf_counter()
            self._primary("""
                INSERT INTO public.hudoorak_replica_network_probe(payload)
                SELECT repeat('p',8192) FROM generate_series(1,128)
            """)
            partition_target = self._primary_lsn()
            time.sleep(7)
            replica_during_partition = self._replica_lsn()
            qdisc_stats = docker_exec("tc", "-s", "qdisc", "show", "dev", "lo")
            self.assertNotEqual(replica_during_partition, partition_target,
                                "Replica replayed the target while loopback packets were fully dropped.")
            self.assertIn("dropped", qdisc_stats)
            partition_seconds = round(time.perf_counter() - partition_started, 3)
            docker_exec("tc", "qdisc", "del", "dev", "lo", "root")
            qdisc = False

            recovery_seconds = self._wait_replay(partition_target, 120)
            primary_count = int(self._primary("SELECT count(*) FROM public.hudoorak_replica_network_probe"))
            replica_count = int(self._replica("SELECT count(*) FROM public.hudoorak_replica_network_probe"))
            self.assertEqual(primary_count, 640)
            self.assertEqual(replica_count, primary_count)
            primary_lsn, replica_lsn = self._primary_lsn(), self._replica_lsn()
            self.assertEqual(primary_lsn, replica_lsn)
            report["partition_recovery"] = {
                "partition_observation_seconds": partition_seconds,
                "primary_lsn_at_partition_end": partition_target,
                "replica_lsn_during_partition": replica_during_partition,\n                "partition_qdisc_stats": qdisc_stats,
                "recovery_to_target_seconds": recovery_seconds,
                "primary_rows": primary_count, "replica_rows": replica_count,
                "final_primary_lsn": primary_lsn, "final_replica_lsn": replica_lsn,
                "lsn_converged": primary_lsn == replica_lsn,
            }
            print("HUDOORAK_REPLICA_NETWORK_BENCHMARK=" + json.dumps(report, sort_keys=True), flush=True)
        finally:
            if firewall:
                subprocess.run(["docker","exec",CONTAINER,"iptables","-D","OUTPUT","-p","tcp",
                                "--dport","5432","-j","DROP"], check=False, capture_output=True)
            if qdisc:
                subprocess.run(["docker","exec",CONTAINER,"tc","qdisc","del","dev","lo","root"],
                               check=False, capture_output=True)

if __name__ == "__main__":
    unittest.main(verbosity=2)
