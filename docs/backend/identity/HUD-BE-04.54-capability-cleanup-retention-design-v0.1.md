# HUD-BE-04.54 — Capability Cleanup and Retention Design

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / Gate B |
| Version | 0.1 |
| Date | 2026-12-15 |
| Status | DESIGN DRAFT — NO CLEANUP IMPLEMENTATION OR DDL |
| Prerequisite | HUD-BE-04.53 — Backend PID / XID8 lifecycle proof |
| Branch | `feature/hudoorak-unified-identity-bootstrap-rbac-postgres` |
| Production status | NOT APPROVED; NO PRODUCTION CHANGE |

## 1. Objective

Define a safe retention and cleanup design for `private_auth.request_contexts`. This document is a design only. It does not create a cleanup function, add privileges, add an index, delete rows, or change any production or disposable fixture schema.

## 2. Current state observed

The disposable PostgreSQL fixture defines `private_auth.request_contexts` with:

- `capability_id UUID PRIMARY KEY`;
- `backend_pid INTEGER NOT NULL`;
- `transaction_id XID8 NOT NULL`;
- Session, User, Membership, Organization and Branch references;
- `issued_at TIMESTAMPTZ NOT NULL DEFAULT pg_catalog.clock_timestamp()`;
- `UNIQUE (backend_pid, transaction_id)`.

Current controls:

- `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` are active.
- A narrow INSERT policy is assigned to `hudoorak_bootstrap_fn_owner`.
- A narrow SELECT policy is assigned to `hudoorak_context_fn_owner`.
- The application login `hudoorak_app` has no direct SELECT, INSERT, UPDATE or DELETE privilege on this table.
- There is no index on `issued_at` in the current fixture.
- There is no cleanup function or dedicated cleanup-owner role in the current fixture.
- Existing indexes are the primary key on `capability_id` and the unique key on `(backend_pid, transaction_id)`.

The current `issued_at` value is set by PostgreSQL at INSERT time. The app does not control the timestamp or create these rows directly.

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

Use a dedicated non-login role for a fixed-purpose SECURITY DEFINER cleanup routine:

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
- **Backup/restore/clone:** HUD-BE-04.53 did not verify cross-cluster capability invalidation. Restore procedures should invalidate outstanding request-context rows or advance an explicitly designed deployment/cluster generation before the restored service accepts traffic.
- **Audit:** Capability rows are not an audit journal. Any required historical evidence must be preserved separately under the approved retention schedule.

## 8. Disposition and safety boundary

This is a design proposal only. No cleanup SQL has been executed, no role or policy has been created, no index has been added, and no capability rows have been deleted.

No production ORM, Alembic, DDL, grants, RLS policies, SECURITY DEFINER functions, runtime jobs, or application permissions are changed or approved. Gate B remains OPEN. PR #27 remains Draft and unmerged.

**Next step:** after reviewing the proposed semantics and obtaining the retention/operational decisions, implement the cleanup proof only inside the disposable PostgreSQL fixture, run the adversarial tests above, and document the exact results before considering any production adaptation.
