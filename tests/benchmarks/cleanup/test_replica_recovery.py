"""Long-outage physical Replica recovery and WAL-slot exhaustion proof.

All destructive operations are restricted to the dedicated disposable CI
container and database. No application or production database is imported.
"""
from __future__ import annotations
import json
import os
import subprocess
import time
import unittest
import psycopg

CONTAINER = os.environ.get("HUDOORAK_BENCHMARK_CONTAINER", "hudoorak-replica-recovery")
PRIMARY_DSN = os.environ["HUDOORAK_UNIFIED_TEST_ADMIN_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)
REPLICA_DSN = os.environ["HUDOORAK_BENCHMARK_REPLICA_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)
SLOT = "hudoorak_replica_recovery_slot"
DATA_DIR = "/tmp/hudoorak-replica-data"
REPLICA_LOG = "/tmp/hudoorak-replica-recovery.log"

def docker_exec(*args: str, timeout: int = 60) -> str:
    result = subprocess.run(["docker", "exec", CONTAINER, *args], check=True,
                            text=True, capture_output=True, timeout=timeout)
    return result.stdout.strip()

def docker_as_postgres(script: str, timeout: int = 240) -> str:
    result = subprocess.run(
        ["docker", "exec", "--user", "postgres", CONTAINER, "bash", "-ceu", script],
        check=True, text=True, capture_output=True, timeout=timeout
    )
    return result.stdout.strip()

class ReplicaRecoveryAfterOutageTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(self._clear_qdisc)

    def _clear_qdisc(self):
        subprocess.run(["docker", "exec", CONTAINER, "tc", "qdisc", "del", "dev", "lo", "root"],
                       check=False, capture_output=True)

    def _primary(self, sql: str, params=None):
        with psycopg.connect(PRIMARY_DSN, autocommit=True) as conn:
            cur = conn.execute(sql, params or ())
            return cur.fetchone() if cur.description else None

    def _replica(self, sql: str, params=None):
        with psycopg.connect(REPLICA_DSN, autocommit=True, connect_timeout=5) as conn:
            cur = conn.execute(sql, params or ())
            return cur.fetchone() if cur.description else None

    def _wait_until(self, callback, timeout: float, description: str):
        started, deadline, last = time.perf_counter(), time.perf_counter() + timeout, None
        while time.perf_counter() < deadline:
            try:
                last = callback()
                if last:
                    return round(time.perf_counter() - started, 4)
            except Exception:
                pass
            time.sleep(0.2)
        raise AssertionError(f"Timed out waiting for {description}; last={last!r}")

    def _primary_lsn(self):
        return self._primary("SELECT pg_current_wal_lsn()::text")[0]

    def _wait_replay(self, target_lsn: str, timeout: float = 180):
        return self._wait_until(
            lambda: self._replica("SELECT pg_last_wal_replay_lsn() >= %s::pg_lsn", (target_lsn,))[0],
            timeout, f"Replica replay to {target_lsn}")

    def _slot_snapshot(self):
        row = self._primary("""
            SELECT active, restart_lsn::text, wal_status, safe_wal_size,
                   pg_wal_lsn_diff(pg_current_wal_lsn(), restart_lsn)::bigint
            FROM pg_replication_slots WHERE slot_name=%s
        """, (SLOT,))
        self.assertIsNotNone(row, "Physical replication slot disappeared.")
        return {"active": row[0], "restart_lsn": row[1], "wal_status": row[2],
                "safe_wal_size": row[3], "retained_wal_bytes": row[4]}

    def _write_rows(self, phase: str, first_id: int, count: int, payload_bytes: int = 8192):
        self._primary("""
            INSERT INTO public.hudoorak_replica_recovery_probe(phase,id,payload)
            SELECT %s, ids.g,
                   string_agg(md5(ids.g::text || ':' || chunks.s::text || ':' || random()::text),
                              '' ORDER BY chunks.s)
            FROM generate_series(%s::bigint,%s::bigint) AS ids(g)
            CROSS JOIN generate_series(1,%s::integer) AS chunks(s)
            GROUP BY ids.g
        """, (phase, first_id, first_id + count - 1, payload_bytes // 32))

    def _table_digest(self, dsn: str):
        with psycopg.connect(dsn, autocommit=True, connect_timeout=5) as conn:
            return conn.execute("""
                SELECT count(*)::bigint,
                       md5(COALESCE(string_agg(id::text||':'||phase||':'||md5(payload),',' ORDER BY id),''))
                FROM public.hudoorak_replica_recovery_probe
            """).fetchone()

    def _stop_replica(self):
        docker_as_postgres(f"pg_ctl -D {DATA_DIR} -m fast -w stop", timeout=60)

    def _reinitialize_replica(self):
        docker_as_postgres(f"""
            rm -rf {DATA_DIR}
            install -d -m 700 {DATA_DIR}
            psql -U postgres -v ON_ERROR_STOP=1 -c "SELECT pg_drop_replication_slot('{SLOT}')"
            psql -U postgres -v ON_ERROR_STOP=1 -c "SELECT pg_create_physical_replication_slot('{SLOT}')"
            PGPASSWORD=replica_ci_only_password pg_basebackup -h 127.0.0.1 -p 5432 \\
              -U replicator -D {DATA_DIR} -Fp -Xs -P -R -S {SLOT}
            printf "\\nport=5433\\nhot_standby=on\\nprimary_slot_name={SLOT}\\n" >> {DATA_DIR}/postgresql.auto.conf
            pg_ctl -D {DATA_DIR} -l {REPLICA_LOG} -o "-p 5433 -h 0.0.0.0" -w start
        """, timeout=300)
        self._wait_until(
            lambda: "accepting connections" in docker_exec("pg_isready","-h","127.0.0.1","-p","5433","-U","postgres","-d","hudoorak_unified_authz_test"),
            60, "reinitialized Replica accepting connections")

    def test_long_outage_slot_retention_recovery_and_reinitialization_boundary(self):
        report = {"topology": "two PostgreSQL processes/data directories on one disposable CI host"}
        self._primary("""
            CREATE TABLE IF NOT EXISTS public.hudoorak_replica_recovery_probe(
                phase text NOT NULL,id bigint PRIMARY KEY,payload text NOT NULL)
        """)
        self._primary("TRUNCATE public.hudoorak_replica_recovery_probe")
        self._wait_until(
            lambda: self._primary("SELECT state='streaming' FROM pg_stat_replication LIMIT 1")[0],
            60, "initial Streaming Replica")
        self._wait_replay(self._primary_lsn())
        initial_slot = self._slot_snapshot()
        self.assertTrue(initial_slot["active"])
        self.assertNotEqual(initial_slot["wal_status"], "lost")

        # Phase A: a real 20-second packet partition with unlimited slot retention.
        docker_exec("tc","qdisc","replace","dev","lo","root","netem","loss","100%")
        outage_started = time.perf_counter()
        self._write_rows("recoverable_outage",1,1024)
        phase_a_target = self._primary_lsn()
        time.sleep(20)
        self._wait_until(lambda: not self._slot_snapshot()["active"],20,
                         "replication slot becoming inactive after receiver timeout")
        phase_a_slot = self._slot_snapshot()
        self.assertNotEqual(phase_a_slot["wal_status"],"lost")
        self.assertGreater(phase_a_slot["retained_wal_bytes"],0)
        partition_stats = docker_exec("tc","-s","qdisc","show","dev","lo")
        docker_exec("tc","qdisc","del","dev","lo","root")
        phase_a_recovery = self._wait_replay(phase_a_target,180)
        phase_a_elapsed = round(time.perf_counter()-outage_started,4)
        phase_a_primary_digest = self._table_digest(PRIMARY_DSN)
        phase_a_replica_digest = self._table_digest(REPLICA_DSN)
        self.assertEqual(phase_a_replica_digest,phase_a_primary_digest)
        phase_a_after = self._slot_snapshot()
        self.assertTrue(phase_a_after["active"])
        report["recoverable_outage"] = {
            "outage_observation_seconds":phase_a_elapsed,"primary_target_lsn":phase_a_target,
            "slot_while_disconnected":phase_a_slot,"slot_after_recovery":phase_a_after,
            "recovery_wait_seconds":phase_a_recovery,"packet_drop_qdisc":partition_stats,
            "primary_count_digest":phase_a_primary_digest,"replica_count_digest":phase_a_replica_digest,
            "data_integrity_match":phase_a_primary_digest==phase_a_replica_digest,
            "reinitialization_required":False}

        # Phase B: prove the boundary when the physical slot loses required WAL.
        self._stop_replica()
        self._primary("ALTER SYSTEM SET max_slot_wal_keep_size='1MB'")
        reload_result = self._primary("SELECT pg_reload_conf()")[0]
        self._wait_until(
            lambda: self._primary("SHOW max_slot_wal_keep_size")[0] == "1MB",
            15, "Primary applying the 1MB disposable WAL-slot retention ceiling")
        configured_limit = self._primary("SHOW max_slot_wal_keep_size")[0]
        self.assertEqual(configured_limit,"1MB", f"pg_reload_conf returned {reload_result!r}")
        wal_before_exhaustion = self._primary_lsn()
        self._write_rows("slot_retention_exhaustion",2000,8192)
        exhausted_target = self._primary_lsn()
        wal_generated_bytes = self._primary(
            "SELECT pg_wal_lsn_diff(%s::pg_lsn,%s::pg_lsn)::bigint",
            (exhausted_target, wal_before_exhaustion))[0]
        self._primary("CHECKPOINT")
        lost_slot = self._slot_snapshot()
        self.assertEqual(lost_slot["wal_status"],"lost",
                         f"Expected slot invalidation after exceeding 1MB; got {lost_slot!r}")
        report["wal_retention_exhaustion"] = {
            "max_slot_wal_keep_size":configured_limit,"primary_target_lsn":exhausted_target,
            "wal_generated_bytes":wal_generated_bytes,
            "slot_after_checkpoint":lost_slot,
            "expected_recovery_path":"reinitialize physical Replica from a fresh base backup"}

        # A lost slot cannot supply missing WAL. Rebuild from a new snapshot and slot.
        self._primary("ALTER SYSTEM SET max_slot_wal_keep_size='-1'")
        self._primary("SELECT pg_reload_conf()")
        reinitialize_started = time.perf_counter()
        self._reinitialize_replica()
        reinitialize_seconds = round(time.perf_counter()-reinitialize_started,4)
        reinit_replay = self._wait_replay(exhausted_target,240)
        final_primary_digest = self._table_digest(PRIMARY_DSN)
        final_replica_digest = self._table_digest(REPLICA_DSN)
        self.assertEqual(final_replica_digest,final_primary_digest)
        self._wait_until(
            lambda:self._primary("SELECT state='streaming' FROM pg_stat_replication LIMIT 1")[0],
            60,"reinitialized Replica returning to streaming")
        final_slot = self._slot_snapshot()
        self.assertTrue(final_slot["active"])
        report["reinitialized_replica"] = {
            "reinitialization_basebackup_and_start_seconds":reinitialize_seconds,
            "replay_wait_after_reinitialization_seconds":reinit_replay,
            "primary_count_digest":final_primary_digest,
            "replica_count_digest":final_replica_digest,
            "data_integrity_match":final_primary_digest==final_replica_digest,
            "streaming_slot":final_slot,"reinitialization_required":True}
        print("HUDOORAK_REPLICA_RECOVERY_BENCHMARK="+json.dumps(report,sort_keys=True),flush=True)

if __name__=="__main__":
    unittest.main(verbosity=2)
