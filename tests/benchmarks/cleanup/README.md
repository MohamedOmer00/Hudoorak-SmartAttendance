# Isolated cleanup scale and Bootstrap-load benchmark

## Purpose

This is a separate, manually runnable / branch-scoped benchmark path. It reuses
the disposable PostgreSQL conformance fixture, but does not modify production
application code, production schemas, production grants, API authentication,
scheduler configuration, or any live database.

## Scenarios

| Backlog | Batch ceiling | Index mode |
|---:|---:|---|
| 10,000 | 5 | Existing fixture baseline; no `issued_at` index |
| 10,000 | 10 | Existing fixture baseline; no `issued_at` index |
| 100,000 | 10 | Benchmark-only B-tree on `(issued_at, capability_id)` |

The current fixture function enforces a hard maximum batch size of 10. This
benchmark does not change that ceiling. The 100,000-row scenario adds an index
only inside the disposable CI database because repeatedly sorting a 100k-row
backlog for 10,000 small transactions would make the first scale run
unnecessarily expensive. The index is an experimental comparison, not an
approved production schema change.

Each scenario seeds eight real Bootstrap-issued capabilities and uses
synthetic fixture rows to reach the target backlog size. It also retains five
recent rows. During cleanup, eight worker threads continuously issue real
Bootstrap calls through the direct `hudoorak_app` LOGIN using the two seeded
session digests. These requests share one seeded user and therefore include
same-user advisory-lock contention; they are not a representative multi-user
traffic distribution.

## Measurements

The test emits one JSON record per scenario containing:

- cleanup drain time, throughput, batch count, and batch latency p50/p95/max;
- concurrent Bootstrap success/failure count and latency p50/p95/max;
- successful Bootstrap requests per cleanup second;
- eligible backlog remaining and recent/new capability rows retained;
- index mode, explicitly identifying the test-only candidate index.

## Interpretation limits

- The 48-hour outage is simulated by aging `issued_at`; no scheduler process is
  stopped for 48 hours.
- This stage does not create a streaming replica and does not measure replica
  lag.
- This stage does not measure dead tuples, autovacuum, or manual VACUUM behavior.
- CI timings are comparative observations, not production SLAs.
- The 100k indexed result cannot be compared as if it were the same physical
  plan as the 10k no-index baseline.
- No production retention period, scheduler cadence, batch size, or index is
  approved by this benchmark.

## Run

The dedicated GitHub Actions workflow runs on pushes to the benchmark branch,
matching pull requests, or manual dispatch. It provisions a fresh PostgreSQL
18.7 service, runs the fixture and benchmark, and tears down the disposable
schemas at test completion.
