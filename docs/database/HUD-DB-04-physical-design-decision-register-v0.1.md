# HUD-DB-04 — Physical Design Decision Register

**Version:** 0.1  
**Parent:** HUD-DB-03 Physical ERD v0.1  
**Status:** Proposed decisions; physical DDL is not authorized  
**Target:** PostgreSQL 18.7, existing `public` schema compatibility

This register separates already-approved product decisions from physical database choices that still require technical review. The physical proposal is not an implicit approval.

| ID | Topic | Proposed MVP decision | Status | Acceptance / evidence |
|---|---|---|---|---|
| DB-T01 | Schema strategy | Keep current `public` schema; no tenant schema move or shadow tables | BASELINE | Confirm existing object compatibility before DDL |
| DB-T02 | Primary keys | UUID primary keys consistently | PROPOSED | Select application or DB generation authority; verify all existing PK/FK types |
| DB-T03 | Time | `timestamptz` for instants, `date` for academic dates, explicit IANA timezone | PROPOSED | Validate serialization, DST and branch override behavior |
| DB-T04 | Tenant ownership | Explicit organization_id and composite organization-aware FKs on tenant-owned relationships | PROPOSED | Schema-level positive/negative FK tests |
| DB-T05 | Branch ownership | Composite FK (organization_id, branch_id) to branch(organization_id,id); nullable only where domain allows | PROPOSED | Test null semantics and cross-org branch rejection |
| DB-T06 | Identity link cardinality | User may link separate Student and Employee records; uniqueness within organization needs explicit cardinality decision | OPEN | Confirm whether one User can hold multiple student records or employee records in one organization |
| DB-T07 | Membership scope | organization scope => branch_id null; branch scope => branch_id non-null | BASELINE | CHECK constraints and lifecycle tests |
| DB-T08 | Membership reactivation | Preserve membership history; reactivation may update same row or create new row only after lifecycle policy selected | OPEN | Decide overlapping active membership behavior and partial unique indexes |
| DB-T09 | Role assignment | RoleAssignment belongs to Membership; permission allowlist is server-controlled | BASELINE | Permission catalogue and deny-by-default integration tests |
| DB-T10 | Identity sessions | Store secret digests only; tenant session binds one membership; account-only binds none | BASELINE | Session issue/rotate/revoke/CSRF integration tests |
| DB-T11 | AcademicGroup | Stable group by StudyLevel + Specialization + cohort/context; no term FK | BASELINE | Composite unique and same-organization FK tests |
| DB-T12 | StudentTermEnrollment | Effective-dated history; one active placement per student/term | PROPOSED | Exclusion/locking strategy and concurrent transfer tests |
| DB-T13 | Course attempts | Append-only attempts; unique attempt_number per enrollment | BASELINE | Concurrent attempt allocation and immutability tests |
| DB-T14 | Course results | One result per attempt; corrections are explicit audited amendments, not overwrite | PROPOSED | Define grade correction authorization and audit structure |
| DB-T15 | OutstandingCourse | Derived view/projection first; materialize only after measured performance need | PROPOSED | Query plan and reporting benchmark |
| DB-T16 | Academic calendar | Organization owns timezone/calendar; branch override only by explicit policy | BASELINE | Precedence, effective dates and IANA validation tests |
| DB-T17 | Room | Organization + Branch ownership; positive capacity; branch-local code uniqueness | BASELINE | Composite FK, uniqueness and capacity tests |
| DB-T18 | Schedule conflict | Hard-block overlapping room/doctor/group/student allocations | BASELINE | Transaction-safe concurrent publish/reservation tests |
| DB-T19 | Shared lecture | One LectureSession linked to multiple same-StudyLevel offerings; unique attendance per student/session | BASELINE | Cross-offering study-level validation and duplicate attendance test |
| DB-T20 | Attendance source device | Reference approved device table only after current device schema is reconciled | OPEN | Inspect authoritative device model and branch/location scope |
| DB-T21 | RLS | Enable and FORCE policies on tenant-bearing tables, least-privilege non-owner app role | REQUIRED SECURITY DESIGN | Full inventory and real-role PostgreSQL/PgBouncer probes |
| DB-T22 | Tenant context | Trusted transaction-local context set only after verified User + active Membership resolution | REQUIRED SECURITY DESIGN | Pool reuse/leakage and account-only denial tests |
| DB-T23 | Outbox | Durable outbox row in same transaction; separate provider adapter and delivery attempts | BASELINE | Idempotency, retries, dead-letter and redaction tests |
| DB-T24 | Outbox payload | Store minimum necessary payload; no credentials or unnecessary sensitive data | REQUIRED | Retention, redaction and access policy |
| DB-T25 | Audit | Append-only audit with tenant scope, actor, correlation ID; redact secrets | REQUIRED | Application role cannot UPDATE/DELETE; log inspection |
| DB-T26 | Biometric records | Keep biometric consent/template data in dedicated restricted tables, never in academic JSON payloads | REQUIRED | Reconcile with existing biometric schema and privacy retention policy |
| DB-T27 | UUID generator | Prefer app-generated UUID unless DB extension ownership is approved | PROPOSED | Verify application library and consistency |
| DB-T28 | JSONB usage | Use only for bounded snapshots/audit metadata/outbox payload; normalized columns remain source of truth | PROPOSED | Document schema/version and PII redaction per JSONB column |
| DB-T29 | Enrollment freeze | Freeze/resume full academic year atomically, preserve pre-freeze context and event history | BASELINE | Concurrency and exact-context restoration tests |
| DB-T30 | Migration strategy | Expand/contract, reversible migration where feasible, preflight and restore rehearsal | REQUIRED BEFORE DDL | Staging migration and rollback evidence; production sign-off separate |

## 1. Mandatory constraints

- Never use a nullable branch_id to mean “all branches.” Organization-scope and branch-scope are explicit.
- Never trust organization_id, branch_id, user_id, membership_id, actor_id, or role_code supplied by a client.
- Every tenant-owned child row must be protected against cross-organization parent references.
- No hard deletion of academic attempts, results, attendance, freeze history, or audit events through normal workflows.
- No attendance duplicate across multiple offerings of one shared lecture.
- No database migration until this register and HUD-DB-03 are reviewed and explicitly approved.

## 2. Review and sign-off

| Reviewer role | Name / identity | Decision | Date | Evidence |
|---|---|---|---|---|
| Project owner | Pending | Pending | — | — |
| Database reviewer | Pending | Pending | — | — |
| Security reviewer | Pending | Pending | — | — |
| Operations reviewer | Pending | Pending | — | — |

Do not populate reviewer names or approvals without an actual review submission or signed evidence.

## 3. Exit criteria for G2 design

G2 can be marked design-complete when:
1. The physical mapping and relationship constraints have been reviewed.
2. All OPEN decisions above have either a selected MVP resolution or a clearly scoped deferral that does not block design integrity.
3. The data dictionary, index plan, concurrency rules, and security plan agree.
4. A logical-to-physical traceability matrix exists.
5. The design has no contradictions with HUD-ACA-005 and HUD-ACA-004.

Physical DDL and migrations remain a separate implementation gate and are not automatically authorized by G2 design completion.
