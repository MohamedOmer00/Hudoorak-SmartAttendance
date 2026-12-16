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
3. Verifies `pg_stat_replication.status = streaming`.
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
