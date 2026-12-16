# HUD-BE-04.53 — Backend PID Reuse and XID8 Lifecycle Analysis

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / Gate B |
| Version | 0.1 |
| Date | 2026-12-15 |
| Status | DISPOSABLE POSTGRESQL LIFECYCLE TESTS VERIFIED — GATE B OPEN |
| Parent proof | HUD-BE-04.52 |
| Branch | `feature/hudoorak-unified-identity-bootstrap-rbac-postgres` |
| Production status | NOT APPROVED; NO PRODUCTION CHANGE |

## 1. Objective and scope

This task reviews the existing trusted-context binding and adds adversarial tests for physical backend disconnect/reconnect, backend PID collision, unassigned transaction IDs, the 32-bit XID boundary, and top-level XID behavior inside a savepoint.

The work is limited to the disposable PostgreSQL 18.7 integration fixture and its tests. It does not change production ORM models, Alembic migrations, runtime code, application authorization, database grants, or production DDL.

## 2. Existing binding reviewed

The disposable fixture stores a capability in `private_auth.request_contexts` with:

- `capability_id UUID PRIMARY KEY`;
- `backend_pid INTEGER NOT NULL`;
- `transaction_id XID8 NOT NULL`;
- associated Session, User, Membership, and Branch scope;
- `issued_at TIMESTAMPTZ`;
- `UNIQUE (backend_pid, transaction_id)`.

The `private_auth.current_request_context()` function accepts a context only when all three predicates match:

1. `capability_id` equals the opaque value in `app.request_context_id`;
2. `backend_pid` equals `pg_backend_pid()`;
3. `transaction_id` equals `pg_current_xact_id_if_assigned()`.

The request GUC is not authority by itself. The function reads the private capability row through its fixed-purpose SECURITY DEFINER owner. The application login has no direct read or write privilege on `private_auth.request_contexts`.

## 3. Added PostgreSQL integration tests

Five new tests were added to `tests/integration/test_unified_identity_bootstrap_rbac_postgres.py` and required by the static catalogue test.

### 3.1 Physical disconnect and reconnect

Test: `test_physical_disconnect_and_reconnect_rejects_previous_capability`

- Uses SQLAlchemy `NullPool`, so closing the SQLAlchemy connection closes the physical client socket instead of returning it to a reusable application pool.
- Bootstraps a capability and records the old backend PID and XID.
- Confirms through the administrator connection and `pg_stat_activity` that the old `hudoorak_app` backend is no longer active after close.
- Opens a fresh physical connection, starts a new transaction, replays the old capability GUC, and verifies that Attendance and RoleAssignment rows remain invisible.

The test deliberately does not require the operating system to recycle the old PID. If the new PID happens to equal the old number, the test still requires the old capability to fail because the new transaction has a different XID. An uncontrolled OS PID recycle is not reported as having occurred unless observed.

### 3.2 Synthetic PID collision with a different XID

Test: `test_synthetic_backend_pid_collision_with_different_xid_is_denied`

- Creates a valid committed capability.
- Opens a fresh physical backend and records its current PID and XID.
- Through the disposable fixture's administrator connection only, changes the old capability row's `backend_pid` to the fresh backend PID while retaining the original XID.
- Replays the old capability from the fresh backend.
- Confirms protected Attendance and RoleAssignment rows remain invisible.
- Restores the original fixture PID in a `finally` block to avoid contaminating later tests.

This is a deterministic adversarial simulation of PID equality. It is not evidence that the operating system actually recycled a PostgreSQL backend PID.

### 3.3 No assigned XID

Test: `test_unassigned_xid_cannot_authorize_even_with_matching_backend_pid`

- Creates an old valid capability.
- Opens a fresh physical backend and confirms `pg_current_xact_id_if_assigned()` is NULL.
- Rebinds the old fixture row's PID to the fresh backend PID without changing its old XID.
- Replays the capability GUC and reads the RLS-protected Attendance table.
- Confirms no protected rows are visible and `pg_current_xact_id_if_assigned()` remains NULL after the read.
- Restores the original PID.

This verifies the fail-closed behavior when the current transaction has no assigned XID; the read-only check does not force XID allocation.

### 3.4 XID8 type and the 32-bit XID boundary

Test: `test_xid8_type_and_values_across_32_bit_xid_boundary`

- Confirms `pg_current_xact_id_if_assigned()` returns type `xid8`.
- Confirms it is initially NULL in a transaction without an assigned XID.
- Compares the synthetic values `4294967295` and `4294967296` as `xid8`, and confirms the full values remain ordered and distinct across the 32-bit boundary.
- Confirms constant-only comparisons and `pg_current_xact_id_if_assigned()` do not allocate an XID.
- Assigns the transaction XID with `pg_current_xact_id()` and confirms the IF_ASSIGNED form then returns the same value.

These are synthetic boundary values. The test does not change PostgreSQL's actual transaction counter or attempt a real wraparound.

### 3.5 Top-level XID inside a savepoint

Test: `test_xid8_function_returns_top_level_xid_inside_savepoint`

Confirms that `pg_current_xact_id()` returns the same top-level XID from the outer transaction and from a nested SQLAlchemy transaction/savepoint.

## 4. Verified CI evidence

GitHub Actions run **49656010300**, job **152941477864**, commit **cb0104efcc390952193c40a33384513d8e556a39**:

- Static catalogue: **7/7 passed**.
- Direct `hudoorak_app` PostgreSQL integration suite: **63/63 passed**.
- Total: **70/70 passed**, **0 skipped**, **0 failed**.
- PostgreSQL **18.7** and PgBouncer **1.26.1** were provisioned successfully.
- All five new lifecycle tests passed.
- PgBouncer cleanup and disposable container cleanup completed successfully.

This CI run verifies the test implementation and behavior in the stated disposable PostgreSQL setup. It does not prove that an operating-system PID recycle happened during the physical reconnect test.

## 5. Technical interpretation

PostgreSQL 18 documents that the internal `xid` is 32 bits and wraps around, while the full `xid8` value includes the epoch and does not wrap around during the lifetime of a PostgreSQL installation. PostgreSQL also documents that `pg_current_xact_id()` returns `xid8` and assigns an XID when needed, whereas `pg_current_xact_id_if_assigned()` returns NULL without assigning one when the current transaction has no XID.

Accordingly:

- The ordinary 32-bit XID wraparound is not, by itself, a reason for two different full `xid8` transaction identifiers to become equal.
- PID equality by itself is insufficient to authorize a stored capability.
- The current `(capability_id, backend_pid, transaction_id)` check fails closed in the tested same-installation lifecycle cases, including a synthetic PID collision and an unassigned-XID read.
- The results do not justify changing the current test prototype solely because of 32-bit XID wraparound or possible PID reuse within one running PostgreSQL installation.

## 6. Explicit limitations and remaining analysis

The following are not proven by this task:

- An actual operating-system PID recycle between two PostgreSQL backend processes was not required or guaranteed. The deterministic PID collision test is synthetic and is labelled as such.
- A real 64-bit XID8 wraparound was not attempted. PostgreSQL documentation states that XID8 does not wrap during the lifetime of an installation.
- Backup/restore, physical cloning, logical dump/restore, cluster replacement, and cross-cluster capability invalidation were not exercised. The current capability row does not store a cluster-generation or deployment-generation identifier. Before production adaptation, define a restore/clone policy that invalidates or safely re-epochs all outstanding request contexts; consider whether a cluster identity or explicit deployment generation is required.
- Capability row retention and cleanup remain unimplemented and untested. The committed capability rows intentionally remain in the disposable schema until fixture teardown.
- Production pooler topology, production reset configuration, organization-scope context, all lifecycle races, application permission checks, and approvals remain outside this task.

Do not claim these untested scenarios closed. The next separate work item is HUD-BE-04.54 — Capability Cleanup and Retention Design, after the restore/clone invalidation question is recorded for review.

## 7. Production boundary and disposition

No production ORM, Alembic, DDL, grants, RLS policies, SECURITY DEFINER functions, API authorization wiring, runtime services, or effective permissions were changed or approved. No production database was accessed.

**Disposition:** physical disconnect/reconnect replay denial, deterministic PID-collision denial, no-XID fail-closed behavior, XID8 typing/boundary behavior, and top-level XID behavior within a savepoint are verified in the disposable CI environment. Gate B remains OPEN. PR #27 must remain Draft and unmerged; do not merge it independently of PR #26 and its parent chain.

## 8. References

- PostgreSQL 18, [System Information Functions and Operators — Transaction ID and Snapshot Information Functions](https://www.postgresql.org/docs/18/functions-info.html).
- PostgreSQL 18, [Cumulative Statistics System — backend PID and activity information](https://www.postgresql.org/docs/18/monitoring-stats.html).
