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
