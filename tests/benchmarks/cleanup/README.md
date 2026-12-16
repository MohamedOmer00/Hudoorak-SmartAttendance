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


## HUD-BE-04.58 — Fair repeated cleanup index comparison

The dedicated workflow
`.github/workflows/hudoorak-cleanup-fair-index-benchmark.yml`
ran successfully twice against the same code commit
`e93e0e473319f9df2e79589174c66473773b33d0` on PostgreSQL 18.7:

- Push run [#49763889905](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/49763889905):
  success; one benchmark test passed in 1,458.233 s.
- Pull-request run [#49763901228](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/49763901228):
  success; one benchmark test passed in 1,458.747 s.

Each independent CI run contains 12 scenarios: 10,000 and 50,000 eligible rows,
with and without the candidate B-tree, repeated three times per size/mode.
The two workflow runs are reported separately rather than pooled because they
ran on independent CI environments and their absolute baseline timings differ.

### Controlled comparison method

Every scenario used a fresh disposable fixture and the same row count,
fixture seeding/distribution, PostgreSQL 18.7 topology, cleanup batch ceiling
10, eight concurrent Bootstrap workers, and a fixed 120-second Bootstrap
exposure. The only intended paired-mode change is the test-only B-tree
`(issued_at, capability_id)` on `private_auth.request_contexts`.
Pair order alternated by repetition. Five recent rows were retained; eligible
backlog timestamps were aged by 48 hours in the fixture (timestamp simulation,
not a real 48-hour scheduler outage). A physical Streaming Replica was present;
Primary and Replica are separate processes/data directories inside the same
disposable CI container.

### Cleanup performance

Values below are medians of three repetitions per run. Parentheses show the
minimum–maximum observed range across those three repetitions.

| CI run | Backlog | Mode | Cleanup time (s) | Throughput (rows/s) | Batch p95 (ms) |
|---|---:|---|---:|---:|---:|
| Push | 10,000 | No index | 5.750 (4.734–5.791) | 1,739.13 | 6.064 |
| Push | 10,000 | Test-only B-tree | 2.646 (2.625–2.658) | 3,779.38 | 2.265 |
| Push | 50,000 | No index | 98.108 (98.033–98.968) | 509.64 | 20.864 |
| Push | 50,000 | Test-only B-tree | 13.114 (13.114–13.240) | 3,812.66 | 2.276 |
| PR | 10,000 | No index | 4.060 (3.066–4.131) | 2,462.92 | 4.192 |
| PR | 10,000 | Test-only B-tree | 1.798 (1.749–1.806) | 5,561.44 | 1.623 |
| PR | 50,000 | No index | 60.360 (60.097–66.476) | 828.36 | 12.465 |
| PR | 50,000 | Test-only B-tree | 9.010 (8.913–9.047) | 5,549.40 | 1.584 |

Within each independent CI run, the candidate index reduced median cleanup
time by 54.0–55.7% at 10k and 85.1–86.6% at 50k. Median throughput increased
by 117.3–125.8% at 10k and 569.9–648.1% at 50k. Median cleanup batch p95
fell by 61.3–62.6% at 10k and 87.3–89.1% at 50k. The direction of the effect
was consistent in both CI runs; absolute timing is runner-dependent.

### WAL, Bootstrap, resource, and Replica observations

| CI run | Backlog | Cleanup WAL no-index → indexed (MB) | WAL over equal 120 s no-index → indexed (MB) | Approx. total WAL / successful Bootstrap no-index → indexed (bytes) |
|---|---:|---:|---:|---:|
| Push | 10,000 | 3.252 → 2.052 | 73.467 → 86.749 | 513.77 → 608.12 |
| Push | 50,000 | 54.369 → 12.044 | 69.411 → 86.342 | 548.44 → 619.00 |
| PR | 10,000 | 3.670 → 2.109 | 109.205 → 129.352 | 510.07 → 609.31 |
| PR | 50,000 | 56.726 → 12.827 | 108.853 → 127.504 | 534.71 → 608.60 |

Cleanup-window WAL totals were lower in the indexed cases, but those windows
also ended sooner. The equal 120-second window is the more comparable exposure:
its total WAL was 17.1–24.4% higher in indexed cases, while successful
Bootstrap counts and overall work also differed. The last column is only a
rough normalization (all WAL in the window divided by successful Bootstrap
requests); it is not an attribution of WAL to an individual request. These
measurements do not prove that the index reduces total WAL.

| CI run | Backlog | Bootstrap p95 during cleanup, no-index → indexed (ms) | Bootstrap p95 after cleanup, no-index → indexed (ms) | Container CPU average, no-index → indexed (%) | Container memory average, no-index → indexed (MB) |
|---|---:|---:|---:|---:|---:|
| Push | 10,000 | 11.176 → 10.055 | 7.542 → 7.665 | 113.548 → 112.441 | 251.8 → 243.5 |
| Push | 50,000 | 9.486 → 10.001 | 7.876 → 7.767 | 171.501 → 112.171 | 294.1 → 290.8 |
| PR | 10,000 | 6.007 → 6.293 | 4.905 → 4.950 | 105.589 → 103.999 | 315.0 → 292.3 |
| PR | 50,000 | 5.722 → 6.411 | 4.921 → 4.955 | 145.114 → 105.794 | 352.5 → 349.8 |

No Bootstrap failures occurred in any of the 24 scenario executions. Bootstrap
p95 during cleanup moved only modestly (approximately -10.0% to +12.0%
depending on the pair); after-cleanup p95 remained approximately 4.9–7.8 ms
in these CI runs. Thus the clear measured benefit is cleanup throughput, not a
demonstrated improvement in Bootstrap latency.

Replica replay converged and the Primary/Replica row-count+digest signature
matched in every scenario. Median maximum sampled replay lag ranged from
2,768 to 30,488 bytes in the Push run and 4,240 to 31,104 bytes in the PR run.
Median PostgreSQL-reported maximum lag was 0.769–2.463 ms; median replay wait
was 0.001 s except for one 5.404 s outlier in a single 10k no-index PR
repetition (the other two repetitions were 0.001 s). This is a same-host
disposable replica observation, not a cross-host replication guarantee.

The candidate-index scenarios recorded PostgreSQL temporary-file activity
(approximately 0.36 MB at 10k and 1.81 MB at 50k); no-index scenarios recorded
zero temporary bytes/files in these runs. This counter covers the whole
concurrent fixture workload and does not isolate the query responsible, so
the activity must not be attributed to the candidate index without query-plan
and statement-level follow-up. PostgreSQL block read/write time deltas were
reported as zero; the benchmark did not capture host-level disk I/O.

### Interpretation, limitations, and decision

- The repeated results support a strong performance benefit for this specific
  cleanup query and fixture when the test-only B-tree is present, especially
  at 50k rows. They do not establish production performance or production
  suitability.
- The eight Bootstrap workers use seeded sessions from the fixture and do not
  represent a realistic multi-user workload. The CI runs also used independent
  hosted environments, which explains why absolute latency, CPU, memory, and
  Bootstrap throughput differ between Push and PR runs.
- Resource measurements are Docker-container CPU/memory for the combined
  disposable Primary/Replica and workload, not isolated per-process resource
  profiles. Host disk I/O, production concurrency, query plans under realistic
  data distributions, insert/update overhead, index maintenance cost, and
  long-term table growth were not evaluated.
- The test-only candidate index is not part of production schema or runtime.
  No production index, cleanup policy, batch size, TTL, scheduler cadence,
  database migration, or resource target is approved by this benchmark.
- No production database, DDL, grants, RLS, API/runtime authentication, or
  scheduler configuration was accessed or changed. PR #26/#27/#28 remain
  Draft and unmerged; RBAC remains inactive; Gate B remains open.
