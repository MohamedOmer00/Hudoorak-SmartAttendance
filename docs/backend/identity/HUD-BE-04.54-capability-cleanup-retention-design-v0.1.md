# HUD-BE-04.54 — Capability Cleanup and Retention Design

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / Gate B |
| Version | 0.3 |
| Date | 2026-12-16 |
| Status | THREE-SCALE OUTAGE BACKLOG BENCHMARK VERIFIED IN CI — PRODUCTION VALUES OPEN |
| Prerequisite | HUD-BE-04.53 — Backend PID / XID8 lifecycle proof |
| Branch | `feature/hudoorak-unified-identity-bootstrap-rbac-postgres` |
| Production status | NOT APPROVED; NO PRODUCTION CHANGE |

## 1. Objective

Define the retention and cleanup policy for `private_auth.request_contexts`, then record the disposable PostgreSQL proof. The cleanup routine, restricted roles and RLS policies described in Section 8 exist only in the isolated CI fixture. No production database, production schema, production role, production privilege, scheduler or runtime service has been changed or approved.

## 2. Table contract and implementation boundary

The disposable PostgreSQL fixture defines `private_auth.request_contexts` with:

- `capability_id UUID PRIMARY KEY`;
- `backend_pid INTEGER NOT NULL`;
- `transaction_id XID8 NOT NULL`;
- Session, User, Membership, Organization and Branch references;
- `issued_at TIMESTAMPTZ NOT NULL DEFAULT pg_catalog.clock_timestamp()`;
- `UNIQUE (backend_pid, transaction_id)`.

The fixture's trusted-context controls include:

- `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY`.
- A narrow INSERT policy for `hudoorak_bootstrap_fn_owner`.
- A narrow SELECT policy for `hudoorak_context_fn_owner`.
- No direct SELECT, INSERT, UPDATE or DELETE privilege for `hudoorak_app`.
- The test-only cleanup owner, executor, policies and SECURITY DEFINER function documented in Section 8.
- No `issued_at` index; the existing indexes are the primary key on `capability_id` and unique key on `(backend_pid, transaction_id)`.

The fixture sets `issued_at` inside PostgreSQL at INSERT time. The app does not control the timestamp or insert rows directly. These facts describe the disposable fixture, not an approved production schema.

## 3. Key transaction-safety finding

Bootstrap inserts the capability row in the same PostgreSQL transaction in which the protected RLS operations execute, and sets `app.request_context_id` transaction-locally.

Under PostgreSQL MVCC at the default READ COMMITTED isolation level, other transactions cannot see rows written by a transaction that has not committed. A separate cleanup transaction therefore cannot select or delete a capability row while the request transaction that inserted it is still in flight.

The row becomes visible to another transaction only after the request transaction commits. At that point, the transaction-bound capability is no longer valid for a new transaction: `current_request_context()` requires the original top-level XID, and a later transaction has a different XID. If the request transaction rolls back, the inserted row rolls back with it.

Consequently, the cleaner does not need to infer liveness from backend PID, `pg_stat_activity`, or `pg_xact_status()` to protect an ordinary in-flight Bootstrap transaction. The transaction visibility boundary is the primary safety property. Prepared transactions / two-phase commit are not currently part of the application contract and must remain explicitly unsupported or separately analyzed before any implementation.

## 4. Proposed retention model

Treat `request_contexts` as short-lived authorization support state, not as an audit log.

- A committed capability row is no longer useful for authorizing subsequent transactions.
- An uncommitted row remains invisible to a separate cleanup transaction and is rolled back if the request aborts.
- Retention duration should be selected for operational diagnosis, security incident response, and data minimization; it must not be represented as an authorization lifetime.
- No numeric TTL is approved in this draft. Security, Database, Privacy, Audit and Operations owners must set the value before implementation.
- Audit evidence must be written to a separate append-only audit facility if required. Do not retain capability tokens or repurpose this table as an audit history.

## 5. Proposed cleanup mechanism

### 5.1 Dedicated maintenance boundary

For a future production adaptation only, consider a dedicated non-login role for a fixed-purpose SECURITY DEFINER cleanup routine. The disposable fixture counterpart is test-only:

- Role: proposed `hudoorak_context_cleanup_fn_owner`.
- It must be `NOLOGIN`, `NOSUPERUSER`, `NOBYPASSRLS`, `NOCREATEDB`, `NOCREATEROLE`, and have no interactive membership path from `hudoorak_app`.
- Grant only the table privileges required for selecting eligible rows and deleting those rows.
- Because RLS is forced, add separate RLS policies for that role; do not disable RLS or rely on table ownership bypass.
- Revoke function EXECUTE from PUBLIC and `hudoorak_app`.
- Grant EXECUTE only to a separately authenticated maintenance scheduler identity after the operational design and secret handling have been approved.
- The function must use a fixed `search_path`, schema-qualified references, static SQL, and no caller-controlled dynamic SQL.

### 5.2 Bounded batch deletion

Use a fixed-purpose routine that deletes only rows older than the approved retention cutoff and limits the number of rows handled in one transaction.

Candidate SQL shape for later review (not executed):

```sql
-- Serialize the single designated cleanup worker.
SELECT pg_catalog.pg_advisory_xact_lock(
    pg_catalog.hashtextextended(
        'hudoorak:private_auth:request_contexts:cleanup',
        20261215
    )
);

WITH candidates AS (
    SELECT capability_id
    FROM private_auth.request_contexts
    WHERE issued_at < :approved_cutoff
    ORDER BY issued_at, capability_id
    LIMIT :bounded_batch_size
)
DELETE FROM private_auth.request_contexts AS context
USING candidates
WHERE context.capability_id = candidates.capability_id
RETURNING context.capability_id;
```

The eventual routine must validate the batch-size ceiling and cutoff policy internally. The application must not supply arbitrary cutoffs or batch sizes. This draft selects one scheduled cleaner and serializes invocations with a transaction-level advisory lock. It intentionally avoids `FOR UPDATE SKIP LOCKED`: PostgreSQL requires UPDATE privilege for a locking SELECT, while the proposed cleanup role should remain limited to SELECT and DELETE. If multiple maintenance workers are later required, design and review a separate concurrency model rather than silently granting UPDATE.

### 5.3 Index decision

The current fixture has no `issued_at` index. Before adding one, measure expected row count, growth rate, and delete cadence.

If the table size justifies it, the candidate index is:

```sql
CREATE INDEX ix_private_auth_request_contexts_issued_at
    ON private_auth.request_contexts (issued_at, capability_id);
```

This index is a proposal only. The write amplification and disk cost of maintaining the index on every Bootstrap insert must be compared with the cleanup scan cost. Do not add it to production or the fixture until the measured need and exact DDL are approved.

## 6. Required adversarial tests before implementation approval

1. **In-flight transaction protection:** Begin Bootstrap and hold the request transaction open. A concurrent cleaner must not see or delete the uncommitted capability. The request must still read only its authorized Branch before commit.
2. **Post-commit pruning:** Commit an old capability row, run the cleaner, and verify that the eligible row is removed.
3. **Recent-row retention:** A committed row newer than the cutoff remains until a later sweep.
4. **Replay after pruning:** Replaying the deleted capability GUC remains denied; cleanup must never create a path that increases access.
5. **Rollback safety:** A cleanup transaction rollback restores rows selected for deletion.
6. **Batch bound:** One invocation cannot delete more than its configured hard maximum.
7. **Concurrent invocations:** Two calls to the single-worker routine serialize on the same transaction-level advisory lock; the second proceeds after the first completes, with no UPDATE privilege on the table.
8. **RLS and privilege boundary:** `hudoorak_app` cannot call the cleanup routine, SELECT/DELETE the table, or assume the cleanup owner role.
9. **Maintenance role hardening:** Verify NOLOGIN, NOBYPASSRLS, no superuser attributes, fixed search_path, PUBLIC EXECUTE revocation, and exact scheduler EXECUTE grant.
10. **Foreign-key behavior:** After eligible context rows are deleted, normal Session/Membership retention or deletion rules still operate only under their own approved lifecycle controls.
11. **Failure observability:** Record run time, deleted-row count, outcome and error category without logging capability tokens or exposing personal/session details unnecessarily.
12. **Load and bloat:** Measure batch duration, lock waits, table/index growth, dead tuples, and vacuum behavior under realistic synthetic request volume.

## 7. Risks and decisions still open

- **Retention duration:** Not selected. Requires Security, Privacy, Audit and Operations input.
- **Cleanup cadence:** Not selected. Depends on retention duration and observed row growth.
- **Batch maximum:** Not selected. Must be tuned by disposable load tests.
- **Scheduler identity:** Not selected. It must be separate from the application login and use an approved secret/credential mechanism.
- **Index:** Not approved; measure first.
- **Prepared transactions:** Not in current app contract. If two-phase commit is ever enabled, its interaction with capability rows requires a dedicated proof.
- **Backup/restore/clone:** HUD-BE-04.55 now verifies logical restore, physical base backup, PITR and sibling physical-clone database proofs in disposable CI. This does not approve a production restore hook or cleanup-on-restore policy. External generation authority, ingress fencing and HA promotion policy remain open; restore-time invalidation is separate from periodic age-based pruning.
- **Audit:** Capability rows are not an audit journal. Any required historical evidence must be preserved separately under the approved retention schedule.


### 7.1 Review framework for retention and scheduling

The owners should choose operational values from measured request volume, security/privacy requirements and recovery objectives. No value is selected by this document.

**Retention TTL is not authorization lifetime.** A capability becomes unusable for a later transaction because the resolver checks the original transaction XID8. TTL exists for bounded storage, diagnosis and incident-response needs. It must not be advertised as the duration for which a capability grants access.

Use these measured inputs:

- `R`: successful Bootstrap transactions per second, preferably with peak and sustained distributions.
- `T`: approved post-issue retention duration, selected by Security, Privacy, Audit and Operations.
- `C`: cleanup schedule interval and maximum tolerated scheduler outage/backlog.
- `B`: hard maximum rows per cleanup transaction, selected from load tests.
- `D`: measured storage footprint per row including indexes, TOAST where applicable and operational overhead.

A first-order capacity estimate is:

`Expected retained rows ≈ measured Bootstrap issuance rate × retention duration`

For non-uniform load, calculate from actual hourly/daily issuance counts across the retention window rather than assuming a constant rate. Add an explicit allowance for the cleanup interval, retry backlog and approved incident hold process. Do not use the estimate as an authorization control.

The cleanup SLO should define the maximum permitted over-retention after the TTL cutoff. With a periodic schedule, the maximum delay is not just the nominal interval: it also includes scheduler outage, retries, lock contention and backlog drain time. The chosen schedule must demonstrate that the defined over-retention bound can be met during normal operation and after an outage.

Select the batch ceiling from disposable load tests that measure:
- p50/p95/p99 duration per batch and total catch-up time;
- rows scanned versus rows deleted and index scan behaviour;
- WAL volume, replica lag, lock waits and transaction age;
- dead tuples, vacuum response, table/index bloat and storage growth;
- effect on concurrent Bootstrap latency and connection-pool pressure.

Prefer bounded transactions and repeatable batches over one unbounded deletion transaction. The worker must report progress and resume safely after interruption. The five existing cleanup tests prove the core deletion and privilege semantics, but do **not** yet prove concurrent invocation serialization, production catch-up behaviour or recovery from scheduler outages.

**Scheduler identity** must be separate from `hudoorak_app` and from the SECURITY DEFINER function owner. The production design must specify how the scheduler authenticates, how it receives only the right to invoke the fixed-purpose cleanup path, where credentials live, how rotation/revocation work, and how accidental privilege inheritance is prevented. A NOLOGIN function owner is not itself a scheduler login.

**Observability** should record execution time, batch count, deleted-row count, oldest eligible row age, outcome, retry/backlog state, lock wait and error category. Do not log capability UUIDs, session secrets, opaque request tokens, or unnecessary personal identifiers.

**Audit and legal retention** must remain separate. If incident, legal or audit requirements need longer-lived evidence, preserve a minimal event in an approved append-only audit system; do not retain request Capability tokens or turn `request_contexts` into an audit journal. Define who can place and release a hold and how a hold affects normal pruning.

**Index decision** must be supported by measurements. Compare the cost of a candidate `(issued_at, capability_id)` index on every Bootstrap insert with the cleaner's scan cost at realistic row counts. Do not add the index solely because the query filters on `issued_at`.

The decision record must name each approving owner, the measured workload, the selected value, the rationale, the maximum tolerated delay, alert thresholds and the rollback/disable procedure. Until then, TTL, cadence, batch limit, scheduler credentials and index remain OPEN.

### 7.2 Decision review — what can be settled now

The review separates architectural controls from numeric production settings. The following design directions are suitable to carry forward as the basis for a future production proposal, but they do not authorize production deployment:

| Area | Review finding | Decision status |
|---|---|---|
| Purpose of the table | Short-lived authorization support state, not audit history. | Design direction confirmed |
| Eligibility | A committed row is no longer useful to authorize a later transaction; an uncommitted row is invisible to a separate cleaner under the tested MVCC boundary. | Fixture-proven; production policy pending |
| TTL value | Set only to the minimum period justified by diagnostics, incident response, privacy and audit needs. | OPEN — no numeric value |
| Sweep cadence | Define a maximum over-retention SLO first, then derive cadence and outage/backlog allowance. | OPEN — no schedule |
| Batch ceiling | Use one bounded transaction per batch; select the ceiling from load and WAL/replica/vacuum measurements. | OPEN — fixture ceiling is not a candidate default |
| Worker concurrency | Prefer one scheduled worker with a transaction-level advisory lock as the simplest initial architecture, unless measured volume requires a different design. | Provisional design preference; not approved |
| Maintenance privileges | Keep function owner NOLOGIN and separate from the authenticated scheduler/executor. Application login must never receive cleanup privileges. | Security boundary confirmed in fixture; production identity open |
| Index | Do not add an issued_at index before measurement. | No index approved |
| Audit | Store required historical events in a separate approved append-only audit system. | Boundary confirmed; audit retention separately open |

The initial single-worker preference is not a production throughput decision. It is a conservative starting architecture because the current fixture already serializes the cleanup routine with a transaction-level advisory lock and does not grant UPDATE or table-owner privileges to the maintenance principal. If measured backlog cannot be drained within the approved SLO, the concurrency model must be redesigned and tested rather than adding workers and broader privileges informally.

### 7.3 Cadence and outage calculation

Let:

- I = nominal interval between successful cleanup starts;
- O = maximum scheduler outage assumed by the operations policy;
- R = retry and recovery delay after the scheduler returns;
- Q = time required to drain the accumulated eligible-row backlog;
- S = approved maximum over-retention SLO after a row crosses the TTL cutoff.

A conservative bound is:

Maximum over-retention ≈ I + O + R + Q

The policy must demonstrate I + O + R + Q ≤ S under the agreed load and outage assumptions. This is a design inequality, not a selected schedule. The current repository has no measured production issuance rate, scheduler outage distribution or catch-up benchmark, so neither I nor S can responsibly be assigned yet.

A production load test must model both steady-state issuance and a stopped-scheduler interval, then verify that bounded cleanup batches can drain the backlog without violating Bootstrap latency, replica-lag, WAL, lock-wait or vacuum limits. An alert should fire before the oldest eligible row exceeds the approved over-retention SLO.

### 7.4 Production decision inputs still missing

The current test fixture establishes correctness and privilege boundaries, not production sizing. Before numeric settings are approved, the owners need:

1. Expected and peak Bootstrap issuance rates, including hourly/day-of-week variation and pilot growth assumptions.
2. Measured row and index footprint, expected database storage headroom, and the effect of adding an issued_at index on every Bootstrap insert.
3. Acceptable diagnostic/incident-response window and written Security, Privacy, Legal and Audit requirements for this non-audit table.
4. Maximum cleanup over-retention SLO, scheduler availability assumptions, retry policy and target backlog-drain time.
5. Load-test evidence for candidate batch sizes: p95/p99 execution time, WAL generation, replica lag, lock waits, dead tuples, vacuum behaviour and impact on request latency.
6. The production scheduler authentication mechanism, credential storage, rotation/revocation procedure, monitoring owner and on-call escalation path.

No production traffic baseline or approved retention obligation is available in this workstream. Consequently, this review does not select a TTL, cadence, batch count, scheduler credential, alert threshold or index. The fixture's 24-hour age threshold and 10-row batch maximum remain test-only constants and must not be copied into production by default.

### 7.5 Proposed acceptance record before Gate B closure

A production policy proposal must include a filled and approved record for every item below:

| Decision record | Required evidence | Approver(s) | Current state |
|---|---|---|---|
| Retention TTL | Data minimization rationale, incident diagnostic window, privacy/audit obligations | Security, Privacy, Audit, Operations | OPEN |
| Cleanup cadence and over-retention SLO | Scheduler availability, outage/retry assumptions and backlog-drain test | Operations, Database, Security | OPEN |
| Batch ceiling | Load test with WAL, lag, locks, vacuum and request-latency results | Database, Operations | OPEN |
| Scheduler identity | Authentication, secret storage, rotation/revocation, least-privilege review | Security, Operations | OPEN |
| Index strategy | Insert overhead vs measured cleanup scan benefit | Database | OPEN |
| Monitoring and incident response | Dashboard, alert thresholds, failure runbook, on-call owner | Operations, Security | OPEN |
| Audit separation / legal hold | Event schema, access, separate retention schedule and hold/release authority | Audit, Legal, Privacy | OPEN |

The cleanup implementation cannot be considered production-ready until these values and owners are approved, the chosen settings are represented as configuration or controlled policy, and the complete operational failure/recovery path passes disposable load and adversarial tests.


## 8. Disposable PostgreSQL cleanup proof — implementation and results

The design was translated into a test-only cleanup routine in \`tests/fixtures/unified_identity_bootstrap_rbac_postgres.sql\`. This is disposable CI fixture code only.

### 8A.1 Test-only implementation

- Function: \`private_auth.cleanup_expired_request_contexts(INTEGER)\`.
- Dedicated function owner: \`hudoorak_context_cleanup_fn_owner\`, provisioned as \`NOLOGIN\`, \`NOSUPERUSER\`, \`NOBYPASSRLS\`, and \`NOINHERIT\`.
- Dedicated executor: \`hudoorak_context_cleanup_executor\`, also \`NOLOGIN\`; it receives EXECUTE on the fixed-purpose function only.
- Function owner receives column-level SELECT on \`capability_id, issued_at\` and DELETE on the table, constrained by separate RLS SELECT and DELETE policies.
- The function owner receives temporary CREATE on the private schema only to assume function ownership; CREATE is revoked immediately after ownership transfer.
- \`hudoorak_app\` receives no direct table SELECT/DELETE and no function EXECUTE.
- A transaction-level advisory lock serializes cleanup calls.
- Batch size is validated between 1 and 10.
- The disposable fixture uses a 24-hour age threshold and a 10-row maximum solely to make tests deterministic. Neither value is an approved production retention or batch policy.
- No \`issued_at\` index was added; index selection remains measurement-driven.

### 8A.2 Verified tests

Six new PostgreSQL cleanup tests passed:

1. \`test_cleanup_does_not_delete_uncommitted_inflight_capability\`: an open Bootstrap transaction remains usable; the separate cleaner sees no uncommitted row and deletes zero; after the request commits, the row exists.
2. \`test_cleanup_deletes_old_committed_capability_and_replay_is_denied\`: an old committed capability is deleted; replaying its old opaque token in a new transaction exposes no Attendance or RoleAssignment rows.
3. \`test_cleanup_retains_recent_rows_and_enforces_hard_batch_limit\`: a batch of three deletes exactly three; the next batch removes the remaining eligible rows; the recent row remains; a requested batch of eleven is rejected.
4. \`test_cleanup_transaction_rollback_restores_deleted_capability\`: deletion is visible within the cleanup transaction and the row returns after rollback.
5. \`test_cleanup_function_and_table_remain_unavailable_to_application_login\`: the app has no direct SELECT/DELETE, no function EXECUTE, no membership in the executor role; the cleanup owner has no UPDATE and remains non-login/non-superuser/non-BYPASSRLS.
6. \`test_cleanup_scheduler_outage_backlog_recovers_at_three_scales\`: synthetic 48-hour backlog recovery at 100 / 1,000 / 3,000 eligible rows with batch sizes 5 / 10; one in-flight Bootstrap remains protected and recent rows remain. It records drain time, throughput, batch latency and WAL bytes.

The rollback test initially attempted to inspect the table while still using the executor role. CI correctly denied that direct SELECT. The test was corrected to reset to the disposable administrator role for the assertion; no SELECT privilege was added to the executor.

### 8A.3 CI evidence

GitHub Actions run **49714122341** (run number 82), job **153141557375**, commit **82b6a75cacd246ebfadddaaa0f20d1cabaf700fd**:

- Static catalogue: **8/8 passed**.
- PostgreSQL integration: **68/68 passed**.
- Total: **76/76 passed**, **0 skipped**, **0 failed**.
- PostgreSQL **18.7** and PgBouncer **1.26.1** provisioned; cleanup and disposable container shutdown succeeded.

This proves the cleanup behavior in the disposable PostgreSQL fixture. It does not approve a production cleanup role, function, schedule, TTL, index, or any production schema change.


### 8A.4 Scheduler-outage backlog benchmark — three scales, two batch sizes

A new integration benchmark, `test_cleanup_scheduler_outage_backlog_recovers_at_three_scales`, exercises a synthetic scheduler pause followed by cleanup resumption at three backlog sizes and two candidate batch sizes.

**Test model**

- Eligible backlog sizes: **100, 1,000 and 3,000 Capability rows**.
- Candidate batch sizes: **5 and 10**; the fixture hard maximum remains 10.
- The test creates eight real committed application Bootstrap capabilities per scenario while cleanup is paused. Remaining rows are synthetic fixture records to scale the backlog, with the same valid identity/session references.
- A **48-hour outage is represented by deterministic `issued_at` timestamps moved back by 48 hours**. The test does not wait 48 hours and does not stop or restart a production scheduler process; no production scheduler exists in this fixture.
- Five newer rows are inserted and must remain untouched.
- While resumed cleanup runs, a real `hudoorak_app` Bootstrap transaction remains open. The cleaner runs in a separate transaction for every batch. The in-flight Capability is invisible to the cleaner, the request continues to read only its intended Branch, and the Capability remains after the request commits.
- The test records per-batch elapsed time, batch p50/p95/max, total drain time, rows per second, number of batches, and WAL bytes using `pg_current_wal_insert_lsn()` and `pg_wal_lsn_diff()`.
- Each scenario asserts that exactly the eligible backlog is removed, each batch respects its configured ceiling, all five recent rows remain, and the in-flight Capability remains. The six benchmark cases therefore check the deletion and safety properties as well as performance.

**Measured results**

Each cell reports Push run #144 / PR run #145 on the documentation-updated head. Drain time is in seconds; WAL is in bytes; batch p95 is in milliseconds. The two CI runs use separate disposable PostgreSQL 18.7 instances, so timing variation is expected.

| Backlog rows | Batch | Drain time (Push / PR) | Rows per second (Push / PR) | WAL bytes (Push / PR) | Batch p95 ms (Push / PR) | Batches per run |
|---:|---:|---:|---:|---:|---:|---:|
| 100 | 5 | 0.0177 / 0.0279 | 5,658.30 / 3,580.27 | 6,424 / 6,424 | 0.930 / 1.420 | 20 |
| 100 | 10 | 0.0097 / 0.0158 | 10,327.76 / 6,341.70 | 6,024 / 6,024 | 0.944 / 1.522 | 10 |
| 1,000 | 5 | 0.1709 / 0.2916 | 5,852.62 / 3,428.93 | 64,168 / 64,192 | 1.019 / 1.658 | 200 |
| 1,000 | 10 | 0.0831 / 0.1578 | 12,031.56 / 6,337.00 | 60,168 / 60,168 | 1.055 / 1.720 | 100 |
| 3,000 | 5 | 0.6860 / 1.1343 | 4,373.26 / 2,644.89 | 192,552 / 192,576 | 1.435 / 2.367 | 600 |
| 3,000 | 10 | 0.3266 / 0.5769 | 9,185.00 / 5,200.21 | 180,528 / 180,528 | 1.428 / 2.395 | 300 |

Across both final-head CI runs, batch size 10 drained these fixture backlogs in roughly half the time of batch size 5 and generated about 6% less WAL for the same row counts. Each of the six cases deleted its complete eligible backlog and retained exactly six recent/in-flight rows after completion. Batch p95 varied between the two runners and is evidence of CI-runner variability, not a production latency SLO.

**CI evidence**

Documentation-updated head commit **`091ccd219898af958a3ebc20ef1a3a2f7496eb62`**:

- Push run **49724221638** (run #144), job **153174797657** — success.
- PR run **49724230842** (run #145), job **153174827914** — success.
- Static catalogue: **11/11 passed**.
- Direct `hudoorak_app` PostgreSQL integration: **71/71 passed**.
- Total: **82/82 passed**, **0 skipped**, **0 failed**.
- PostgreSQL **18.7** and PgBouncer **1.26.1**; test container and pooler cleanup completed.

**What these numbers do and do not establish**

The results support batch size 10 as a candidate for the next, larger test; they do **not** approve 10 as the production batch ceiling. The benchmark uses only up to 3,000 eligible rows, one cleanup executor at a time, synthetic clock aging, eight real Bootstrap rows per scenario and synthetic filler records for scale. It does not measure a real 48-hour scheduler outage, external scheduler recovery, concurrent cleaner workers, realistic production request concurrency, replica lag, vacuum/bloat, filesystem pressure, or production infrastructure. WAL bytes describe the measured LSN range in this disposable cluster; they do not provide a replica-lag or backup-impact measurement.

No numeric TTL, schedule, batch ceiling, scheduler credential, alert threshold, or index is approved by this benchmark. A production proposal still requires representative workload volumes, a larger scale test, concurrency and failure-recovery tests, replica/vacuum measurements, a scheduler outage/retry runbook and the required owner approvals.
## 9. Final disposition and safety boundary

The cleanup routine, two restricted test roles, two RLS policies and five associated integration tests have been implemented and verified only in the disposable PostgreSQL fixture. This is evidence that the proposed deletion pattern can be tested safely under the fixture's MVCC and privilege boundaries.

The six cleanup tests now include a three-scale synthetic scheduler-outage backlog benchmark with two batch sizes. They do not prove real scheduler authentication/recovery, concurrent-worker behaviour, production retention suitability, index benefit, replica lag, vacuum/bloat behaviour or production-scale request concurrency. Cross-cluster database recovery/clone fencing is separately proved in the HUD-BE-04.55 disposable fixture; external generation authority, ingress fencing and HA policy remain separate acceptance items.

No production ORM, Alembic, DDL, grants, RLS policies, SECURITY DEFINER functions, runtime jobs, scheduler identities, retention TTL, batch setting, index or application permissions have been changed or approved. Gate B remains OPEN. PR #27 remains Draft and unmerged.

**Next step:** extend the benchmark beyond 3,000 rows using representative production-scale synthetic volumes and concurrent Bootstrap traffic; then measure replica lag, vacuum/bloat, scheduler retry/catch-up and partial-failure recovery. Use those measurements with the diagnostic-retention requirements to prepare a TTL/cadence/batch proposal for Security, Privacy, Audit, Database and Operations approval. HUD-BE-04.55 has the database-level logical/physical recovery and clone proofs; its external generation authority, ingress fence and HA decisions remain separate. Do not infer a production value from the fixture's 24-hour or 10-row test constants.
