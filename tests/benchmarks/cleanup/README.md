# Isolated cleanup scale, replica, and Vacuum benchmarks

## Isolation

All runs use disposable PostgreSQL 18.7 instances in GitHub Actions. No
production database, application runtime, production DDL, grants, scheduler
configuration, or live service is accessed or changed. The Primary and
Streaming Replica are separate PostgreSQL processes with separate data
directories and ports, hosted inside one disposable CI container. This proves
streaming behavior, not multi-host HA or network-failure resilience.

## Scale/load stage

See `test_cleanup_scale_load.py` for the existing 10k/100k backlog and
concurrent Bootstrap measurements. The 100k case uses a test-only candidate
index and is not a production index recommendation.

## Primary / Streaming Replica / Vacuum stage

The dedicated workflow
`.github/workflows/hudoorak-cleanup-replica-vacuum-benchmark.yml`:

1. Starts a disposable Primary with WAL replication enabled.
2. Creates a replication-only login and runs `pg_basebackup -R` to initialize
   a second PostgreSQL data directory as a physical Streaming Replica.
3. Verifies `pg_stat_replication.state = 'streaming'`.
4. Seeds a 10,000-row eligible backlog and five recent rows.
5. Captures table statistics before cleanup.
6. Drains the backlog with batch ceiling 10 while sampling replay lag.
7. Waits for replay through the cleanup LSN and captures statistics after
   cleanup but before Vacuum.
8. Runs `VACUUM (ANALYZE)` on the disposable Primary, waits for replay through
   the Vacuum WAL position, and captures post-Vacuum statistics.

Autovacuum is disabled only on the disposable benchmark table to avoid racing
the observations. `ANALYZE` runs after deletion and before explicit Vacuum to
refresh estimates without reclaiming dead tuples.

## Metrics and limits

- Maximum sampled replay lag in bytes and PostgreSQL-reported milliseconds.
- Replica replay wait after cleanup and after Vacuum.
- `n_live_tup`, `n_dead_tup`, insert/delete counters, heap bytes, and exact
  live-row count at all three stages.
- Cleanup duration, throughput, batch p50/p95/max, and Vacuum duration.

`n_live_tup` and `n_dead_tup` are PostgreSQL estimates, not exact tuple
counts. Exact live rows are counted separately. Normal VACUUM makes dead space
reusable but does not promise to shrink the relation file; this benchmark
intentionally does not use `VACUUM FULL`. A single CI host is not a production
SLA or scheduler-policy proof.

No production cleanup batch size, TTL, scheduler cadence, or index is approved
by these measurements.


## Latest successful replica / Vacuum sample

GitHub Actions run [#49732942600](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/49732942600)
passed on PostgreSQL 18.7. One 10,000-row cleanup scenario completed:

| Observation | Result |
|---|---:|
| Cleanup backlog / batch ceiling | 10,000 / 10 |
| Cleanup drain time / throughput | 1.6154 s / 6,190.49 rows/s |
| Cleanup batch p50 / p95 / max | 1.327 / 1.927 / 6.221 ms |
| Replica max replay distance sampled during cleanup | 600 bytes |
| PostgreSQL-reported max replay lag sampled | 0.447 ms |
| Replica catch-up after cleanup / after Vacuum | 0.0006 / 0.0006 s |
| Explicit VACUUM (ANALYZE) duration | 0.0019 s |
| Estimated dead tuples: before / after cleanup / after Vacuum | 0 / 5,060 / 0 |
| Heap size: before / after cleanup / after Vacuum | 1,499,136 / 1,499,136 / 1,499,136 bytes |
| Exact live rows: before / after cleanup / after Vacuum | 10,005 / 5 / 5 |

The dead-tuple value is PostgreSQL's `n_dead_tup` estimate, not an exact
physical tuple count. Exact live-row counts were queried separately. The
unchanged heap size is expected: ordinary VACUUM makes dead space reusable
but does not compact or shrink the relation file. The Primary and Replica are
separate server processes/data directories on the same disposable CI host;
these very low lag measurements are not representative of cross-host latency,
network impairment, or production HA.


## Controlled network impairment and recovery (HUD-BE-04.56)

The dedicated workflow
`.github/workflows/hudoorak-cleanup-replica-network-benchmark.yml`
runs `tests/benchmarks/cleanup/test_replica_network_impairment.py` in a
separate disposable PostgreSQL 18.7 environment.

- Confirms the physical Primary/Streaming Replica link is active before testing.
- Applies Linux `tc netem` to the disposable container's loopback WAL path:
  100 ms delay, 20 ms jitter, and 1% packet loss.
- Generates approximately 4 MiB of WAL-producing test payload and samples
  replay distance / PostgreSQL-reported replay lag.
- Applies a second `tc netem loss 100%` profile to create a real packet-drop
  partition on the loopback path, confirms packets were dropped, writes more
  data on Primary, and verifies Replica does not replay the partition target.
- Removes impairment, waits for replay, then verifies row-count equality and
  exact Primary/Replica LSN convergence.
- A `finally` cleanup removes the qdisc even if the test fails; the workflow
  destroys the disposable PostgreSQL container.

Latest successful run: GitHub Actions
[#49741463337](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/49741463337),
commit `fadc1f591f894e3f74646ee44480a650857f40c1`.

| Measurement | Observed result |
|---|---:|
| Injected delay / jitter / packet loss | 100 ms / 20 ms / 1% |
| Samples during impaired replication | 3 |
| Maximum sampled replay distance | 130,144 bytes |
| Maximum PostgreSQL-reported replay lag | 1.896 ms |
| Replay wait to impairment target | 0.0006 s |
| Full-drop partition duration | 7.055 s |
| Packets dropped by 100% netem profile | 11 |
| Replica LSN during partition | `0/31BE260` |
| Primary partition target LSN | `0/31C58A8` |
| Recovery wait after removing impairment | 0.8114 s |
| Primary / Replica rows after recovery | 640 / 640 |
| Final Primary / Replica LSN | `0/31C58E0` / `0/31C58E0` |

Interpretation and limitations:

- This is a successful controlled impairment and reconnect proof for one
  disposable same-host topology, not a multi-host network or production HA
  guarantee.
- The initial impairment phase produced only three lag samples; its observed
  maxima are descriptive, not statistically robust percentiles.
- The full-drop phase proves that the Replica stopped at an older replay LSN
  while WAL advanced on Primary, then caught up after the path was restored.
- The measured 1.0129 s is this run's recovery wait for this small workload;
  it is not an RTO/SLA.
- No production batch size, scheduler cadence, TTL, or index is approved.
- No production database, schema, grants, runtime, API auth, or scheduler
  configuration was accessed or changed. PR #26/#27/#28 remain Draft and
  unmerged; RBAC remains inactive; Gate B remains open.


## Long-outage Replica recovery and WAL-slot exhaustion (HUD-BE-04.57)

The dedicated workflow
`.github/workflows/hudoorak-cleanup-replica-recovery-benchmark.yml`
runs `tests/benchmarks/cleanup/test_replica_recovery.py` against a disposable
PostgreSQL 18.7 Primary and physical Streaming Replica. The Replica uses a
dedicated physical replication slot. Both PostgreSQL processes and data
directories are isolated inside one disposable CI host/container.

Verified successful run:
[#49745952069](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/49745952069),
commit `0aa29d388597f0c085470e01ba929699ccfa98e9`. One end-to-end test passed.

### Phase A — recoverable 20-second network outage

A real `tc netem loss 100%` packet partition was applied to the loopback
Primary/Replica WAL path. Primary generated 1,024 logged rows with
approximately 8 KiB incompressible payloads per row.

| Measurement | Observed result |
|---|---:|
| Deliberate full packet-drop period | 20 seconds |
| Packets dropped by netem | 20 |
| Slot state while disconnected | `active=false`, `wal_status=reserved` |
| WAL retained behind slot restart LSN | 9,438,864 bytes |
| Elapsed from partition start through replay convergence | 23.5196 s |
| Replay wait after restoring the path | 2.8974 s |
| Primary / Replica rows | 1,024 / 1,024 |
| Primary / Replica data digest | Exact match |
| Slot after recovery | `active=true`, `wal_status=reserved` |
| Reinitialization required | No |

This demonstrates ordinary catch-up when the slot preserves all required WAL.

### Phase B — retention exhaustion and rebuild boundary

The Replica process was stopped. On the disposable Primary only, the
retention ceiling was changed to `max_slot_wal_keep_size=1MB`. The test
generated 74,395,472 bytes of WAL, then issued `CHECKPOINT`.

| Measurement | Observed result |
|---|---:|
| Disposable slot-retention ceiling | 1 MB |
| WAL generated while Replica was offline | 74,395,472 bytes |
| Slot state after checkpoint | `wal_status=lost` |
| Slot restart LSN | `NULL` |
| Reinitialization method | New physical slot + fresh `pg_basebackup` |
| Base backup and Replica start | 2.0005 s |
| Replay wait after reinitialization | 0.0064 s |
| Primary / Replica rows after rebuild | 9,216 / 9,216 |
| Primary / Replica data digest | Exact match |
| New slot | `active=true`, `wal_status=reserved` |

The rebuild included a fresh base backup; the 0.0064-second replay wait is
only the additional wait to the recorded target LSN, not the total rebuild
time. The 2.0005-second base-backup/start measurement is specific to this
small same-host CI run and is not an RTO/SLA.

### Recovery decision boundary

- **Ordinary recovery is viable** when the physical slot still exists, is not
  marked `lost`, and every WAL segment required by the Replica remains
  available. The receiver can reconnect, replay retained WAL, and converge.
- **Reinitialization is required in this tested no-archive setup** when the
  slot becomes `lost` and the required WAL has already been removed. A fresh
  physical base backup and a new slot establish a new consistent starting
  point. A complete external WAL archive could provide another recovery
  route, but archive-based recovery was not part of this test.
- Replication slots can retain WAL while inactive; that protects catch-up but
  can increase Primary disk usage. Slot retention limits therefore require
  monitoring and operational safeguards. This benchmark does not select a
  production retention limit.

### Scope and limitations

- One controlled same-host CI topology, one 20-second outage and one forced
  slot-loss scenario; not a cross-host network, multi-zone, failover, or
  production HA/SLA proof.
- The 1 MB retention ceiling is an intentional test-only fault injection,
  not a recommended production setting.
- No production database, schema, grants, runtime, API authentication, or
  scheduler configuration was accessed or changed.
- No production batch size, scheduler cadence, TTL, or index is approved.
  PR #26/#27/#28 remain Draft and unmerged; RBAC remains inactive; Gate B
  remains open.
