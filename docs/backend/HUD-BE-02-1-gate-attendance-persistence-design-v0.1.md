# HUD-BE-02.1 — Gate Attendance Persistence Design

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | Backend pilot core |
| Version | 0.1 |
| Status | PROPOSED — REVIEW REQUIRED; NO DATABASE CHANGE |
| Target | PostgreSQL 18.x, Al-Arda campus pilot |
| Related | ADR-HUD-002-003; HUD-BE-02 gate application slice |

## 1. Purpose and scope

This document defines the minimum persistence design needed to move the isolated gate-attendance application slice toward a PostgreSQL adapter. It is deliberately limited to institution gate entry/exit. Lecture attendance, manual attendance, offline batch synchronization, biometric enrollment, reports, and general device-management screens are outside this slice.

No ORM model, Alembic migration, database write, or production adapter is introduced by this document.

## 2. Existing-schema facts that constrain the design

The current prototype schema is not the production target:

- organizations.id, branches.id, and students.id are integer primary keys.
- students.organization_id is non-null, while students.branch_id is nullable.
- branches.organization_id identifies the owning institution.
- The current isolated application domain represents student, organization, branch, device, and attendance-point identifiers as strings.
- There is no approved production device/attendance-point model or final audit schema yet.
- The selected pilot database is PostgreSQL 18.x; SQLite remains prototype/local-test only.

**Compatibility issue to resolve in the adapter:** database integer IDs must be mapped explicitly to canonical string identifiers at the application boundary (and parsed/validated on writes). Do not silently change existing primary-key types or assume that arbitrary strings are valid database IDs.

## 3. Proposed logical model

### 3.1 Entities

| Entity | Purpose | Pilot requirement |
|---|---|---|
| attendance_devices | Registered device identity and institution/branch scope | Required before device-originated events |
| attendance_points | Physical gate/point and permitted direction(s) | Required; a device must be bound to an active point |
| gate_attendance_events | Append-only record of each accepted ENTRY/EXIT event | Required |
| student_gate_states | Current inside/outside projection used for atomic state transition | Required |
| gate_event_idempotency | Canonical payload digest and prior result for retry safety | Required |
| gate_visit_sessions | Optional derived interval joining an entry to its matching exit | Defer unless the pilot requires duration/visit reporting |

The device and attendance-point tables are new proposed concepts, not claims that corresponding approved ORM models already exist.

### 3.2 Relationships

- Organization 1 — N Branch.
- Organization 1 — N Student.
- Branch 1 — N Student (a student must have an assigned branch to use that branch's gate).
- Organization 1 — N Attendance Device.
- Branch 1 — N Attendance Device.
- Attendance Point 1 — N Attendance Device (or 1 — N if multiple cameras/devices serve one point).
- Student 1 — N Gate Attendance Event.
- Device 1 — N Gate Attendance Event.
- Attendance Point 1 — N Gate Attendance Event.
- One current-state row per (organization, branch, student).
- One idempotency row per event_id.

### 3.3 Proposed table fields

#### attendance_devices

| Field | Type | Rules |
|---|---|---|
| id | UUID | Primary key |
| organization_id | BIGINT | Required; FK to organizations |
| branch_id | BIGINT | Required; composite FK to branches(organization_id,id) |
| attendance_point_id | UUID | Required; FK to attendance_points |
| device_code | VARCHAR(80) | Unique within organization |
| status | VARCHAR(20) | CHECK: pending, active, suspended, revoked |
| allowed_directions | normalized child rows or constrained array | ENTRY and/or EXIT; explicit |
| credential_reference | UUID or opaque key reference | Reference only; never raw secret |
| created_at, updated_at | TIMESTAMPTZ | UTC instants |

Device credential storage, rotation, revocation, and proof protocol remain security decisions. Do not store plaintext secrets or include proof material in logs.

#### attendance_points

| Field | Type | Rules |
|---|---|---|
| id | UUID | Primary key |
| organization_id | BIGINT | Required |
| branch_id | BIGINT | Required; composite FK to branches(organization_id,id) |
| code | VARCHAR(80) | Unique within branch |
| name | VARCHAR(160) | Required |
| status | VARCHAR(20) | CHECK: active, inactive |
| created_at, updated_at | TIMESTAMPTZ | UTC instants |

For the first pilot, a point represents a logical gate location, not a camera. Camera inventory and device health remain in the device-management module.

#### gate_attendance_events

| Field | Type | Rules |
|---|---|---|
| id | UUID | Internal primary key |
| event_id | UUID | Client-generated idempotency identity; globally unique |
| organization_id | BIGINT | Required |
| branch_id | BIGINT | Required |
| student_id | BIGINT | Required |
| device_id | UUID | Required |
| attendance_point_id | UUID | Required |
| event_type | VARCHAR(10) | CHECK: ENTRY, EXIT |
| device_sequence | BIGINT | Positive |
| occurred_at | TIMESTAMPTZ | Device-reported event time, normalized to UTC |
| received_at | TIMESTAMPTZ | Server receipt time, normalized to UTC |
| payload_digest | CHAR(64) | SHA-256 of canonical payload; no credential included |
| created_at | TIMESTAMPTZ | Database insertion time |

Constraints:
- UNIQUE(event_id).
- UNIQUE(device_id, device_sequence) to prevent sequence reuse by a device.
- Composite foreign keys enforce that student, branch, organization, device, and point belong to the same tenant/branch scope.
- No face image, face embedding, raw device proof, or password/token is stored here.
- Accepted events are append-only at the application permission layer. Corrections must be separate audited actions, not mutation of original evidence.

#### student_gate_states

| Field | Type | Rules |
|---|---|---|
| organization_id | BIGINT | Required |
| branch_id | BIGINT | Required |
| student_id | BIGINT | Required |
| state | VARCHAR(10) | CHECK: INSIDE, OUTSIDE |
| last_event_id | UUID | FK to gate_attendance_events |
| last_event_at | TIMESTAMPTZ | UTC |
| version | BIGINT | Non-negative optimistic concurrency version |
| updated_at | TIMESTAMPTZ | UTC |

Primary key: (organization_id, branch_id, student_id).

Initial state is OUTSIDE, represented either by a row created on first accepted event or by an explicit seed policy. The adapter must use one consistent strategy. For the first entry, create/lock the state row safely, then transition it to INSIDE. Exit requires INSIDE and transitions to OUTSIDE.

#### gate_event_idempotency

| Field | Type | Rules |
|---|---|---|
| event_id | UUID | Primary key and FK to gate_attendance_events after successful commit |
| payload_digest | CHAR(64) | Required |
| response_status | SMALLINT | Accepted HTTP/application status |
| response_body | JSONB | Minimal stable replay response; no secrets or biometric data |
| created_at | TIMESTAMPTZ | UTC |
| expires_at | TIMESTAMPTZ | Nullable until idempotency retention policy is approved |

Idempotency insertion and event/state/audit writes must occur in the same transaction. A concurrent insert collision must load the canonical committed result and compare the digest: same digest replays; different digest conflicts. Retention duration is deliberately open; do not delete records until a policy is approved.

### 3.4 Audit transaction

The existing application slice expects the audit write to participate in the same Unit of Work. Before implementation, identify the approved audit table/schema and its FK/transaction boundary. Do not create a second competing audit store.

A successful event transaction must atomically commit:
1. the immutable gate event;
2. the current-state transition;
3. the idempotency result;
4. the required audit event.

If any required write fails, the entire transaction rolls back. Operational logs are not a substitute for the audit record.

## 4. State transition and concurrency protocol

Within one PostgreSQL transaction:

1. Authenticate the device and derive organization, branch, attendance point, and allowed direction from server-side device registration.
2. Check event_id for an existing canonical result. If found, compare payload digest and replay or return conflict.
3. Resolve the student using organization_id + branch_id + student_id; do not reveal cross-tenant existence.
4. Create the state row if absent using a race-safe insert (INSERT ... ON CONFLICT DO NOTHING), then select it FOR UPDATE.
5. Re-check state under the lock.
6. ENTRY is valid only from OUTSIDE; EXIT is valid only from INSIDE.
7. Insert the event, update state/version, insert idempotency result, and write audit.
8. Commit; only then return accepted.

A process-local lock or fake repository is not a substitute for PostgreSQL row locking/unique constraints. Test two simultaneous ENTRY requests for the same student and prove exactly one succeeds.

## 5. Indexes and constraints

Minimum proposed indexes:
- UNIQUE gate_attendance_events(event_id).
- UNIQUE gate_attendance_events(device_id, device_sequence).
- INDEX gate_attendance_events(organization_id, branch_id, student_id, occurred_at DESC).
- INDEX gate_attendance_events(organization_id, branch_id, received_at DESC).
- INDEX gate_attendance_events(device_id, occurred_at DESC).
- PRIMARY KEY student_gate_states(organization_id, branch_id, student_id).
- INDEX attendance_devices(organization_id, branch_id, status).

Use composite foreign keys (and matching UNIQUE constraints on referenced parent key pairs) to prevent cross-organization or cross-branch references. The current prototype schema may need additive unique constraints on parent tables; assess these against existing data before migration.

## 6. Decisions intentionally deferred

| ID | Decision | Why deferred | Reminder trigger |
|---|---|---|---|
| GATE-DB-OPEN-01 | UUID vs integer public identifiers | Current prototype uses integer PKs while new application slice uses strings; resolve in canonical ID policy | Before first PostgreSQL adapter |
| GATE-DB-OPEN-02 | Final device credential protocol and key storage | Security review and device inventory required | Before enabling any real device |
| GATE-DB-OPEN-03 | Device clock drift threshold and quarantine behavior | Requires field test and operational policy | Before offline/device rollout |
| GATE-DB-OPEN-04 | Idempotency retention duration | Depends on maximum offline retry window and retention policy | Before production sync |
| GATE-DB-OPEN-05 | Audit schema/table and immutability controls | Must align with global audit design | Before PostgreSQL adapter |
| GATE-DB-OPEN-06 | Gate point topology and direction rules | Need actual campus gate/device survey | Before registering real devices |
| GATE-DB-OPEN-07 | Whether visit sessions are required | Not necessary for basic entry/exit and unresolved-exit status | Before visit-duration reports |
| GATE-DB-OPEN-08 | Handling branch transfers while a student is INSIDE | Requires institution policy; do not silently reset state | Before student branch-transfer workflow |
| GATE-DB-OPEN-09 | Event correction/administrative reversal workflow | Requires permission catalogue and audit contract | Before manual correction feature |

## 7. Explicit pilot boundary

Included in the first gate slice:
- one institution and the Al-Arda branch;
- registered, approved gate devices;
- ENTRY and EXIT;
- multiple entry/exit cycles per day;
- no duplicate event acceptance;
- no EXIT without an open ENTRY;
- unresolved open entry remains visible as "no exit recorded"; never fabricate an exit time;
- tenant/branch scoping;
- atomic audit and idempotency;
- UTC event and receipt timestamps.

Deferred:
- visit duration analytics and session reporting;
- offline batch upload/sequence reconciliation;
- multi-branch device fleet management;
- biometric capture/recognition;
- manual attendance corrections;
- advanced device telemetry and dashboards.

Deferral does not remove the relevant approved product requirement; it postpones implementation until its trigger.

## 8. Acceptance checklist before adapter coding

- [ ] Canonical ID policy resolves the string/integer mismatch.
- [ ] Existing Organization/Branch/Student relationships and composite scope constraints are inspected.
- [ ] Device and attendance-point ownership/lifecycle is approved.
- [ ] Audit table and transaction contract are identified.
- [ ] PostgreSQL schema and migration are reviewed against the production baseline.
- [ ] Race test proves one winner for simultaneous ENTRY and one valid EXIT.
- [ ] Same event_id/same payload replay test passes across independent DB sessions.
- [ ] Same event_id/different payload returns conflict.
- [ ] Audit failure rolls back event, state, and idempotency writes.
- [ ] Cross-tenant and cross-branch FK/query tests pass.
- [ ] Existing SQLite prototype DB remains untouched.

## 9. Next step

After this logical model is reviewed, create SQLAlchemy models and Alembic migration only on the feature branch, first against a disposable PostgreSQL 18 test database. Do not point the migration at the existing SQLite file or live pilot data. Then implement the PostgreSQL Unit of Work and concurrency/integration tests before adding any FastAPI route.
