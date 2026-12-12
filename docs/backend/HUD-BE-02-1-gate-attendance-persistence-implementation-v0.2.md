# HUD-BE-02.1 — Gate Attendance Persistence Implementation

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Work item | HUD-BE-02.1 |
| Version | 0.2 |
| Status | IMPLEMENTED ON FEATURE BRANCH — PostgreSQL CI verification pending |
| Branch | feature/hudoorak-gate-attendance-core |
| Migration | 20261211_gate01 (after e24deb8c7079) |

## 1. Result

The persistence layer is implemented on the feature branch. It is not merged to main, not deployed, and has not been run against the existing SQLite prototype.

Included:
- SQLAlchemy models for the gate event ledger and gate-state projection.
- A shared audit evidence model in PostgreSQL schema audit.
- A PostgreSQL unit-of-work adapter and repositories.
- An additive Alembic migration.
- PostgreSQL 18 integration tests for tenant isolation, replay, concurrent entry, and rollback on audit failure.
- CI provisions a disposable PostgreSQL database, applies all migrations, and executes the tests.

## 2. Audit integration decision

The gate operation must commit the attendance event, current-state projection and audit evidence atomically. A physically separate audit database cannot participate in the same ordinary PostgreSQL local transaction.

Pilot decision:
- Store audit evidence in the same PostgreSQL database, in a separate audit schema.
- Production must use a separately privileged, append-only audit database role for this schema.
- Export/replicate audit evidence to a protected off-site destination as a separate resilience control.
- Do not claim that the off-site replica is synchronously committed with the attendance transaction.
- If a physically separate audit database becomes mandatory, replace the synchronous write with a transactional outbox and define the asynchronous delivery/acknowledgement contract before enabling that topology.

This reconciles atomic business/audit commit with logical audit separation. The migration creates the schema and table, but production role grants, immutable-role policy, off-site replication, retention and legal hold remain deployment/security tasks.

## 3. Persisted tables

### gate_attendance_events

Append-only accepted event ledger:
- event_id is the global idempotency key (string, maximum 64 characters).
- Existing organization/branch/student PKs remain integers.
- Device and attendance-point identifiers are bounded strings until their approved registry is implemented; no fake foreign keys are added.
- Stores ENTRY/EXIT, positive device sequence, device occurred_at, server received_at and SHA-256 payload digest.
- Primary key on event_id prevents duplicate accepted events.
- Device-sequence uniqueness is intentionally not enforced until the device protocol proves its scope and monotonicity.

### gate_attendance_states

One row per organization/branch/student:
- Composite primary key on organization_id, branch_id, student_id.
- State is INSIDE or OUTSIDE.
- last_event_id refers to the event ledger through a deferred foreign key.
- Lazily initialized in the transaction.
- PostgreSQL row lock serializes transitions for one student at one branch.

The event ledger is authoritative; the state is a rebuildable projection. No visit-session table or fabricated exit time is introduced.

### audit.audit_events

Shared audit evidence:
- Event UUID, institution/branch scope, actor type/identifier, action, target type/identifier, occurrence and recorded timestamps, and allow-listed JSONB metadata.
- Gate action attendance.gate_event.recorded is written in the same database transaction as the gate event and state update.
- Metadata accepts only event, student, event type, institution, branch, device and attendance-point identifiers.
- Device proof, passwords, tokens, images, face embeddings and other secrets are excluded.

## 4. Tenant integrity and legacy ID mapping

The current prototype uses integer primary keys. Domain/application ports use string identifiers. The persistence adapter maps positive decimal strings to those integer PKs and maps result IDs back to strings. It does not convert the existing database to UUIDs.

The migration adds candidate keys:
- UNIQUE (organization_id, id) on branches.
- UNIQUE (organization_id, branch_id, id) on students.

Gate events and states have composite foreign keys to the matching institution/branch/student tuples. Audit rows are also institution/branch scoped. A student whose branch_id is NULL cannot create a gate event; the scoped repository query does not match it. No silent branch assignment or historical data rewrite is performed.

## 5. Transaction and concurrency

One PostgreSQL transaction includes:
1. Event-key advisory transaction lock and existing-event lookup.
2. Student lookup scoped by organization and branch.
3. Race-safe gate-state row creation.
4. SELECT FOR UPDATE on the student's state row.
5. ENTRY/EXIT validation by the application service.
6. Event insert and state projection update.
7. Audit JSONB insert.
8. Flush of all writes before commit.

Same event ID plus same digest returns the stored result as replayed. Reuse of an event ID with a different digest returns conflict. A concurrent second ENTRY for the same student waits for the state row lock and then conflicts after observing INSIDE.

The event-key advisory lock serializes same-key requests even when no event row exists. The state-row lock serializes independent event IDs competing for one student's state. Correctness does not rely on process-local locks.

## 6. Verification in CI

The workflow provisions a disposable PostgreSQL 18.7 service, installs SQLAlchemy/Alembic/psycopg, applies migrations from the base revision, then runs:
- Existing application unit tests.
- Entry then exit persistence with one audit row per accepted event.
- Same-ID/same-payload replay with no duplicate writes.
- Two simultaneous ENTRY commands for one student: exactly one succeeds and one conflicts.
- Cross-tenant student lookup: not-found and no persisted side effects.
- A PostgreSQL trigger that deliberately fails audit insertion: event, state and audit writes all roll back.

A green CI run is the authority for PostgreSQL verification. Until the workflow completes successfully, status remains verification-pending.

## 7. Not included

- Device registry, credential format, secret rotation and device revocation.
- Attendance-point administration and its database FK.
- Device clock-drift and offline event-ordering policy.
- Manual attendance/correction workflows and gate visit-session materialization.
- Retention/partitioning, legal holds and production audit retention.
- Production database roles/grants, immutable audit permissions and off-site audit replication.
- API endpoint/OpenAPI binding and authentication/authorization integration.
- Production deployment, SQLite-to-PostgreSQL data migration and live institution data.

These remain separate gates; this bounded slice does not claim they are complete.
