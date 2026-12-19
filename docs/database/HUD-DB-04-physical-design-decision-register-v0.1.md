# HUD-DB-04 — Physical Design Decision Register

**Version:** 0.2 — schema-reconciled candidate  
**Parent:** HUD-DB-03 Physical ERD v0.2  
**Target:** PostgreSQL 18.7, existing `public` schema  
**Status:** Technical MVP decisions proposed/resolved for design review; NOT approved for DDL

This register records design choices based on the accepted product baseline and the verified source models. It does not grant migration, database, production, or merge authorization.

| ID | Topic | MVP decision | Status | Evidence / acceptance |
|---|---|---|---|---|
| DB-T01 | Schema strategy | Preserve `public`; no tenant schema move or shadow tables | BASELINE | Existing schema compatibility |
| DB-T02 | Primary keys | Preserve existing integer PKs; all new MVP tables use integer identity PKs | RESOLVED | Existing Organization/Branch/Student/biometric PKs are integer |
| DB-T03 | Time | timestamptz for instants; date for academic dates; time only with explicit Organization timezone | RESOLVED | Serialization/DST/timezone tests in implementation phase |
| DB-T04 | Tenant ownership | organization_id + composite tenant FKs for tenant-owned relationships | RESOLVED | Positive and cross-organization rejection tests |
| DB-T05 | Branch ownership | composite (organization_id,branch_id) FK; nullable only for explicit optional home/work branch or org-scope membership | RESOLVED | Student/Branch mismatch preflight; NULL is never wildcard |
| DB-T06 | User-record cardinality | One active Student and one active Employee record per (organization,user); a User may be both | RESOLVED | Partial unique indexes; no name/contact auto-linking |
| DB-T06A | User contacts | Persist email/phone in a separate user_contacts table; normalized active contact values are globally unique by type, and verified active contacts are eligible login identifiers | RESOLVED | Matches HUD-ACA-005 logical UserContact entity; no plaintext OTP |
| DB-T07 | Membership scope | organization scope requires branch_id NULL; branch scope requires branch_id NOT NULL | BASELINE | CHECK + exact-scope authorization tests |
| DB-T08 | Membership reactivation | Ended memberships are immutable history; reactivation creates a new row. At most one active row per exact user/org/scope/branch, enforced with separate partial unique indexes for organization scope and branch scope so NULL branch values cannot bypass uniqueness | RESOLVED | Partial unique index + serialized User-row lock |
| DB-T09 | Role assignment | RoleAssignment belongs to Membership; permission catalogue is server-controlled | BASELINE | Deny-by-default authorization tests |
| DB-T10 | Identity sessions | Digest-only secret storage; account-only has no membership; tenant session binds one active membership owned by User | BASELINE | Issue/rotate/revoke/CSRF and account-only denial tests |
| DB-T11 | AcademicGroup | Stable by StudyLevel + Specialization + cohort/context; no AcademicTerm FK | BASELINE | Same-organization composite FK and unique key |
| DB-T12 | StudentTermEnrollment | Effective-dated history; no overlapping periods per student/term | RESOLVED | PostgreSQL exclusion constraint with btree_gist; serialized-lock fallback only if extension cannot be approved |
| DB-T13 | Course attempts | Append-only attempts; unique attempt_number per course enrollment | BASELINE | Concurrent allocation and immutability tests |
| DB-T14 | Course results | One immutable initial result per attempt; corrections are explicit audited amendments, never overwrite | RESOLVED | Correction workflow and audit tests |
| DB-T14A | Result amendment history | Persist each correction in course_result_amendments with old/new values, reason, actor and time | RESOLVED | Append-only amendment history; no overwrite of initial result |
| DB-T15 | OutstandingCourse | Derived query/view first; materialize only after measured need | RESOLVED | Performance benchmark before materialization |
| DB-T16 | Academic calendar | Organization owns timezone/calendar; Branch override only by explicit policy | BASELINE | IANA validation and precedence tests |
| DB-T17 | Room | Organization + Branch ownership; positive capacity; branch-local room code uniqueness | BASELINE | Composite FK, CHECK, unique tests |
| DB-T18 | Schedule conflicts | Dated room/doctor/group reservations block overlaps; student conflict checks serialize affected student/group rows | RESOLVED | btree_gist exclusion constraints or proven lock strategy; concurrent tests |
| DB-T19 | Shared lecture | One actual LectureSession may link multiple offerings of the same StudyLevel; one attendance per student/session | BASELINE | Same-level validation and unique attendance test |
| DB-T20 | Approved device model | Introduce one `attendance_devices` table; device_kind distinguishes camera/mobile/tablet/terminal and attendance_point_type distinguishes entry/exit/lecture room | RESOLVED | No device/camera ORM or Alembic model exists in inspected source |
| DB-T21 | RLS | Table-by-table tenant policy design; enable + FORCE where applicable; non-owner least-privilege app role | REQUIRED SECURITY DESIGN | Actual role/RLS/PgBouncer tests remain Gate B evidence |
| DB-T22 | Tenant context | Transaction-local context only after verified User + exactly one active Membership resolution | REQUIRED SECURITY DESIGN | Pool reuse/leakage and account-only denial tests |
| DB-T23 | Outbox | Durable outbox intent in same domain transaction; provider delivery asynchronous | BASELINE | Idempotency, retries, dead-letter and redaction tests |
| DB-T24 | Outbox payload | Minimum necessary, versioned payload; no credentials or biometric data | RESOLVED | Retention and redaction tests |
| DB-T25 | Audit | Append-only audit events; tenant scope, actor, correlation ID; runtime role cannot UPDATE/DELETE | REQUIRED | Privilege and tamper-resistance tests |
| DB-T26 | Biometric records | Preserve existing biometric_consents and face_embeddings tables; add same-student composite consent FK; withdrawal deletes every face template row for the student/purpose in the same transaction | RESOLVED | Existing schema reconciliation and lifecycle tests |
| DB-T27 | ID generation | Integer identity for new tables; no UUID extension or UUID conversion | RESOLVED | Aligns with current ORM/migrations |
| DB-T28 | JSONB | Only bounded/versioned snapshots, audit metadata, and minimal outbox payloads | RESOLVED | Schema version and PII-redaction tests |
| DB-T29 | Enrollment freeze | Freeze/resume full academic year atomically; preserve prior context and append-only events | BASELINE | Concurrent freeze/resume and restoration tests |
| DB-T30 | Migration strategy | Expand, backfill, validate, constrain, switch, contract; no destructive auto-backfill | REQUIRED BEFORE DDL | Staging migration, rollback/restore evidence |
| DB-T31 | Legacy attendance table | Root attendance.py table is a SQLite script-created prototype, not canonical schema; no automatic name-based import | RESOLVED | Legacy rows require verified identity mapping and quarantine |
| DB-T32 | Alembic baseline | Source graph has two linear revisions ending e24deb8c7079; actual database heads must be queried read-only in the authorized implementation preflight | RESOLVED (SOURCE ONLY) | No live DB head inferred |
| DB-T33 | Organization timezone backfill | Add nullable first; require verified timezone before time-sensitive activation; enforce NOT NULL only after complete verified backfill | RESOLVED | No guessed timezone for unknown tenant |
| DB-T34 | Table naming | Preserve existing plural names; all new table names plural snake_case | RESOLVED | No renames in MVP |

## 1. Mandatory invariants

- Never use NULL branch_id to mean all branches.
- Never trust caller-supplied tenant, actor, membership, or role identifiers.
- Every tenant-owned child must reject cross-organization parent references at the database boundary.
- No hard deletion of academic attempts/results, attendance events, consent history, or audit events through ordinary workflows.
- No duplicate lecture attendance for one student/session, including shared lectures.
- No biometric template without a current matching consent for the same student and purpose.
- Withdrawal deletes active biometric templates immediately while retaining minimal consent audit.
- No legacy attendance import based only on student_name.
- No DDL, Alembic revision, extension, role/grant, RLS, or data change before explicit G2 approval and implementation authorization.

## 2. Deferred implementation choices (not design blockers)

| Topic | Deferred detail | Required before |
|---|---|---|
| PostgreSQL extension | Availability/ownership of btree_gist for exclusion constraints; if unavailable, prove serialized-lock alternative | Migration authoring |
| Grade precision/range | Institution grading policy, numeric precision and grade scale | Course result DDL |
| Email/WhatsApp providers | Provider choice, credentials, templates, retry ceilings | Integration implementation |
| Device hardware metadata | Vendor/model/firmware-specific columns beyond generic device inventory | Device onboarding implementation |
| Legacy attendance migration | Whether any prototype rows are worth preserving; exact verified student mapping | Separate data-migration approval |
| Production RLS roles | Exact deployed role names, grants, bypass and owner model | Gate B / production deployment |
| Audit/outbox retention | Retention schedule and purge authority consistent with policy | Operations/security approval |

These items are scoped deferrals. They do not authorize inventing defaults that affect security, identity, or historical data.

## 3. Sign-off

| Reviewer role | Name / identity | Decision | Date | Evidence |
|---|---|---|---|---|
| Project owner | Pending | Pending | — | — |
| Database reviewer | Pending | Pending | — | — |
| Security reviewer | Pending | Pending | — | — |
| Operations reviewer | Pending | Pending | — | — |

Do not populate names or approvals without an actual review submission or signed evidence.

## 4. G2 design exit criteria

1. Existing source tables, IDs, constraints, and Alembic source graph are reconciled.
2. Legacy attendance is not mistaken for the canonical MVP attendance domain.
3. Every logical entity maps to a physical table or documented projection.
4. Every FK, tenant composite key, nullability, delete action, unique/check rule, and index is specified.
5. Effective-period and scheduling concurrency rules are database-enforceable or have a proven serialized-lock design.
6. RLS context and table classes are explicit and fail closed.
7. Outstanding decisions are deferred only where they do not weaken design integrity.
8. Independent database/security review and project-owner approval are recorded.

G2 design completion is separate from migration execution and separate from production Gate B approval.
