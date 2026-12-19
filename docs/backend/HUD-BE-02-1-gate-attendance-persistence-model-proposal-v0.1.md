# HUD-BE-02.1 — Gate Attendance Persistence Model (Proposal)

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | Backend pilot core |
| Version | 0.1 |
| Status | PROPOSED — REVIEW REQUIRED |
| Target | PostgreSQL 18.x (pilot baseline from ADR-HUD-002-003) |
| Scope | Institution gate entry/exit only |
| Explicit exclusions | Lecture attendance, face recognition, manual attendance, offline batch sync, production device credentials |

## 1. Purpose and boundary

This document defines the smallest persistence model needed to connect the isolated gate-attendance application slice to PostgreSQL without changing the existing SQLite prototype or legacy attendance table.

It is a design proposal, not an approved migration. No ORM model, Alembic revision, database write, or production adapter is created by this document.

The application slice currently expects one transaction boundary containing:
- a gate event write;
- the student's current gate-state update;
- an idempotency record;
- an audit record.

The production adapter must preserve that atomic boundary and enforce concurrency rules in PostgreSQL, not only in Python.

## 2. Existing model facts and constraints

The current repository contains:
- `organizations` with integer primary key and unique organization code;
- `branches` with integer primary key, organization foreign key, and unique (organization_id, code);
- `students` with integer primary key, organization_id, nullable branch_id, organization-scoped student_code, and status values active/inactive/graduated/suspended;
- SQLite as the current default database URL.

The new application-layer types currently use string identifiers for organization_id, branch_id and student_id. The existing ORM uses integer IDs. This mismatch must be resolved in the adapter boundary; do not change existing primary-key types merely to match the domain dataclasses.

**Proposal:** use integer database foreign keys internally and convert to canonical string IDs at the application boundary only if the API contract requires opaque string IDs. Prefer stable string UUIDs only for externally generated event IDs, not for replacing existing organization/student PKs.

## 3. Proposed minimum logical tables

### 3.1 `gate_attendance_states` — current state projection

One row per (organization, branch, student) representing whether the student currently has an open gate visit.

| Column | Type (PostgreSQL) | Null | Rule |
|---|---|---:|---|
| organization_id | BIGINT | no | FK organizations.id |
| branch_id | BIGINT | no | FK branches.id |
| student_id | BIGINT | no | FK students.id |
| state | VARCHAR(10) | no | OUTSIDE or INSIDE |
| last_event_id | UUID | yes | FK gate_attendance_events.event_id, deferred FK if circular |
| last_event_at | TIMESTAMPTZ | yes | Last accepted device event time |
| updated_at | TIMESTAMPTZ | no | Server UTC timestamp |

Primary key: (organization_id, branch_id, student_id).

The composite scope must be enforced, not merely trusted from application code. Before adding composite foreign keys, referenced parent tables need matching unique constraints (for example students (organization_id, branch_id, id)); the existing schema does not currently provide all required composite keys. A migration must add and validate these constraints deliberately.

State rows may be created lazily on first accepted event. Missing row means OUTSIDE. Concurrent first-entry requests must serialize safely using INSERT ... ON CONFLICT followed by SELECT ... FOR UPDATE, or an equivalent proven strategy.

### 3.2 `gate_attendance_events` — immutable accepted event ledger

One row per accepted gate event. This is the authoritative history; state is a projection that can be rebuilt from accepted events.

| Column | Type (PostgreSQL) | Null | Rule |
|---|---|---:|---|
| id | BIGINT GENERATED ... | no | Internal PK |
| event_id | UUID | no | UNIQUE, globally idempotent key |
| organization_id | BIGINT | no | FK organizations.id |
| branch_id | BIGINT | no | FK branches.id |
| student_id | BIGINT | no | FK students.id |
| device_id | UUID or BIGINT | no | FK to future approved device registry; exact type pending |
| attendance_point_id | UUID or BIGINT | no | FK to future attendance-point registry; exact type pending |
| event_type | VARCHAR(10) | no | ENTRY or EXIT |
| device_sequence | BIGINT | no | Positive; device-local monotonic sequence |
| occurred_at | TIMESTAMPTZ | no | Device-reported event time normalized to UTC |
| received_at | TIMESTAMPTZ | no | Server receipt time in UTC |
| payload_digest | CHAR(64) | no | SHA-256 of canonical event payload |
| created_at | TIMESTAMPTZ | no | Server insertion timestamp |

Constraints and indexes:
- UNIQUE(event_id).
- UNIQUE(device_id, device_sequence) is proposed to prevent a device sequence being reused for a different event; confirm whether the device protocol guarantees monotonic unique sequence numbers before enforcing.
- CHECK(event_type IN ('ENTRY','EXIT')).
- CHECK(device_sequence > 0).
- Index (organization_id, branch_id, student_id, occurred_at DESC).
- Index (device_id, occurred_at DESC).
- No raw device proof, face image, face embedding, or biometric payload is stored in this table.
- Accepted rows are append-only at the application permission layer. Corrections must be separate audited correction events; no silent UPDATE/DELETE.

### 3.3 `audit_events` — audit evidence

The current repository does not yet contain a production audit model. The gate use case requires an audit write in the same transaction as attendance and idempotency.

Minimum logical fields for this use case:
- audit_event_id (UUID PK);
- organization_id, branch_id (scope);
- actor_type (DEVICE for this use case);
- actor_id (registered device identifier);
- action (attendance.gate_event.recorded);
- target_type (GATE_ATTENDANCE_EVENT);
- target_id (event_id);
- occurred_at / recorded_at (TIMESTAMPTZ);
- metadata JSONB allow-listed to non-secret identifiers and event type.

Never write raw credentials, proof bytes, face images, embeddings, passwords, tokens, or secret material to audit metadata.

**Architecture reconciliation required:** the runtime architecture calls for a logically separate audit store, while this use case requires attendance + audit + idempotency to commit atomically. A separate database cannot participate in an ordinary local PostgreSQL transaction. For the pilot, the safe minimal option is an audit table in the same PostgreSQL database with separate schema/role and append-only permissions, then export/replicate it to a separate protected audit destination. If a physically separate audit database is mandatory at pilot launch, this design must change to a transactional outbox and explicitly accept asynchronous audit delivery; the application must not claim the external audit copy is committed synchronously. This is an architectural decision, not an implementation detail.

### 3.4 Idempotency storage

Do not create a separate idempotency table in the first migration unless the API contract requires a reusable idempotency subsystem across multiple modules.

For this use case, `gate_attendance_events.event_id UNIQUE` plus `payload_digest` and a deterministic response reconstructed from the accepted event are sufficient for same-ID/same-payload replay and same-ID/different-payload conflict.

If response bodies later become richer or must be byte-for-byte replayed, add a dedicated idempotency table with key, scope, payload digest, response status/body, created_at and expires_at. That is deferred; do not add expiry until retention policy is approved.

## 4. Transaction and concurrency algorithm

The PostgreSQL unit of work must execute the following in one transaction:

1. Authenticate device using the approved credential adapter; derive organization, branch, attendance point and allowed event types from the server-side device record.
2. Begin transaction.
3. Look up event_id. If found:
   - same payload_digest: return the canonical accepted result with replayed=true;
   - different payload_digest: return conflict.
4. Validate student in the authenticated organization and branch; active status required.
5. Ensure a gate-state row exists for (organization, branch, student).
6. Lock that state row using SELECT ... FOR UPDATE.
7. Re-read the canonical state after acquiring the lock.
8. ENTRY allowed only when OUTSIDE; EXIT allowed only when INSIDE.
9. Insert immutable event row with occurred_at and received_at.
10. Update state projection and last_event fields.
11. Insert audit evidence in the same transaction.
12. Commit; only after successful commit return accepted=true.

Database unique constraints remain the final defense against concurrent duplicate event IDs and device sequence reuse. On unique-constraint races, the adapter must roll back, re-read the canonical row in a new transaction, and return replay/conflict as appropriate.

Do not implement a process-local lock as a substitute for PostgreSQL row locking.

## 5. State and event invariants

- A student cannot have two simultaneously open gate visits for the same organization and branch.
- ENTRY transitions OUTSIDE -> INSIDE.
- EXIT transitions INSIDE -> OUTSIDE.
- Multiple entry/exit cycles per day are allowed.
- No EXIT can be accepted without an open ENTRY.
- No second ENTRY can be accepted while INSIDE.
- A missing EXIT remains unresolved; do not fabricate an exit timestamp.
- The database stores device occurred_at separately from server received_at.
- All persisted timestamps are timezone-aware UTC.
- Cross-organization or cross-branch student lookup returns not-found at the application boundary.
- An inactive, graduated or suspended student is not eligible for a new gate event unless an explicit later policy says otherwise.
- The state projection must be rebuildable from the immutable event ledger and must be reconciled by a periodic integrity check.

## 6. Decisions and deferrals

| ID | Item | Proposed handling | Revisit trigger |
|---|---|---|---|
| DB-GATE-01 | Existing integer PKs vs string application IDs | Keep existing DB PKs; map at adapter boundary | Before SQLAlchemy adapter |
| DB-GATE-02 | Device registry table and credential format | Do not invent; define approved device registry contract first | Before production device authentication |
| DB-GATE-03 | Attendance-point registry | Reference future device/point model; exact FK deferred | Before device onboarding |
| DB-GATE-04 | Branch assignment on students is nullable | Require a valid branch for gate attendance; data cleanup/backfill plan needed | Before migration |
| DB-GATE-05 | Composite tenant FKs | Add parent composite unique keys and child FKs after ERD review | Before migration |
| DB-GATE-06 | Audit store physical separation vs atomic transaction | Recommend same-DB append-only audit schema + protected export for pilot | Before persistence adapter |
| DB-GATE-07 | Device sequence uniqueness | Enforce only after device protocol confirms sequence semantics | Before device protocol |
| DB-GATE-08 | Offline ordering and clock drift | Keep occurred_at/received_at; do not add conflict policy yet | Before offline sync |
| DB-GATE-09 | Event retention/partitioning | Keep simple indexed table initially; retention period not assumed | Before pilot data-retention approval |
| DB-GATE-10 | Correction/override workflow | No direct event edits; add separate audited correction workflow later | Before manual correction feature |

## 7. Migration plan (not executed)

Migration must be additive and reversible where practical:

1. Confirm target ERD and the audit transaction decision.
2. Confirm device and attendance-point identifiers and registry ownership.
3. Decide how to handle students with NULL branch_id; do not silently assign them.
4. Add composite uniqueness to parent tables only after checking existing duplicate data.
5. Create audit_events, gate_attendance_events and gate_attendance_states.
6. Add constraints and indexes.
7. Verify FK integrity, unique constraints, state transition concurrency, rollback on audit failure, and event replay behavior against PostgreSQL 18.x.
8. Keep the existing SQLite prototype and legacy attendance table untouched. Do not migrate production code until tests pass.

Rollback policy: because this is an additive, not-yet-populated pilot module, rollback may drop only the newly created gate tables after verifying they contain no retained pilot events. Once real attendance exists, use forward-fix/data-preserving recovery, not destructive rollback.

## 8. Required tests before adapter acceptance

- First ENTRY creates state INSIDE and one event.
- EXIT after ENTRY creates state OUTSIDE.
- Multiple ENTRY/EXIT cycles are accepted sequentially.
- Duplicate event_id + same digest returns the original result without a second event/audit.
- Duplicate event_id + different digest conflicts.
- Two concurrent ENTRY requests for one student result in exactly one accepted event.
- Two concurrent EXIT requests for one open visit result in exactly one accepted event.
- ENTRY and EXIT race is serialized and produces a valid single ordering or a documented conflict.
- Device sequence reuse with a different event is rejected if DB-GATE-07 is approved.
- Student from another organization/branch is not found.
- Inactive student is rejected.
- Audit insert failure rolls back event and state.
- Unique-constraint race is translated to deterministic replay/conflict.
- Timezone-naive timestamps are rejected at the application boundary.
- State projection can be rebuilt and reconciled from the event ledger.

## 9. Acceptance gate

This proposal is ready for technical review, not migration approval.

Required approvals before coding the PostgreSQL adapter:
- Confirm DB-GATE-06 audit strategy.
- Confirm whether device sequence is guaranteed unique per device.
- Confirm device_id and attendance_point_id target identifiers or approve a temporary FK-free boundary with later migration.
- Approve the nullable student branch handling rule.
- Review the proposed state/event tables and composite tenant constraints.

No production endpoint, Alembic migration, or schema mutation is authorized by this proposal alone.
