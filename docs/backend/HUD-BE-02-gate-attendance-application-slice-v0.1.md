# HUD-BE-02 — Gate Attendance Application Slice

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | Backend build — pilot core |
| Version | 0.1 |
| Status | IMPLEMENTED AS AN ISOLATED APPLICATION SLICE — NOT PRODUCTION |
| Architecture | Modular Monolith; Python + FastAPI |
| Pilot scope | Institution gate entry/exit at Al-Arda campus |

## 1. What was built

A framework-independent application service for recording device-originated institution gate entry/exit events.

The slice includes:
- Domain types for entry/exit events and INSIDE/OUTSIDE state.
- Ports for opaque device authentication, scoped student lookup, attendance event persistence, idempotency, audit and server clock.
- A use-case service that validates input and approved device scope.
- A single unit-of-work boundary for attendance event, audit record and idempotency record.
- In-memory fakes used only by standard-library unit tests.
- Thirteen unit tests for core state, security-scope, duplicate and failure behavior.

## 2. Rules enforced by this slice

1. A device must authenticate and must be approved for the requested event type.
2. Tenant/branch/attendance-point scope is derived from the authenticated device principal, not trusted from client-supplied organization IDs.
3. Student lookup is filtered by the authenticated device scope; a student outside that scope is indistinguishable from an unknown student at this service boundary.
4. Inactive students cannot record gate events.
5. Entry is allowed only while the student is OUTSIDE.
6. Exit is allowed only while the student is INSIDE.
7. Multiple daily entry/exit cycles are allowed.
8. Event IDs are idempotent: same ID and same canonical payload replays the original result; same ID with changed payload conflicts.
9. Server receipt time is stored separately from device event time.
10. Attendance, audit and idempotency writes share one unit-of-work transaction. Audit failure must roll back the attendance and idempotency writes.
11. Device proof and face data are not included in audit metadata. The opaque device proof is hidden from dataclass representations.

## 3. What was deliberately not built

- No FastAPI route, HTTP method/path or OpenAPI binding. This remains separate until the endpoint contract is approved.
- No SQLAlchemy/PostgreSQL adapter, ORM model, migration or schema change.
- No change to existing SQLite prototype records or legacy attendance module.
- No real device credential protocol. The authenticator is a port; the fake uses a test-only local proof.
- No user-session authorization mapping for device operations. Human/manual attendance is a separate use case and must use a human actor plus explicit permission/audit checks.
- No offline batch synchronizer. This use case processes one event at a time; sequence ordering, clock drift and cross-device conflict resolution remain deferred decisions.
- No biometric capture or recognition integration.
- No final retention, immutability, encryption/key-management or backup deletion implementation.

## 4. Production adapter requirements

Before connecting PostgreSQL, the production unit-of-work adapter must:
- Wrap attendance, audit and idempotency writes in one database transaction.
- Enforce unique event_id at the database level.
- Lock/recheck the student's gate-state row, or use an equivalent serializable/optimistic strategy, so concurrent entry requests cannot both succeed.
- Scope all student and event queries by organization and branch on the server.
- Preserve occurred_at and received_at as separate timezone-aware UTC values.
- Keep device credentials outside logs and never persist raw proof in the event or audit record.
- Ensure the audit store is transactionally consistent with the attendance write.

The fake transaction is test scaffolding, not evidence that PostgreSQL concurrency or durability has been validated.

## 5. Verification

Run from the repository root:

```powershell
python -m unittest discover -s tests -v
python -m compileall -q backend/modules/attendance
```

Expected local result: 13 tests pass; compileall completes without syntax errors. These tests exercise the isolated application layer only and do not verify FastAPI, SQLAlchemy, PostgreSQL, migrations, camera devices or production security.

## 6. Next implementation boundary

The next safe step is to finalize the gate attendance persistence mapping against the approved target ERD/data dictionary, then implement a PostgreSQL repository and unit-of-work adapter with transaction and concurrency tests. Only after that should this use case be bound to a versioned FastAPI route.

Do not merge this branch into main or deploy it to the pilot host until its tests, adapter contract, schema and security review are accepted.
