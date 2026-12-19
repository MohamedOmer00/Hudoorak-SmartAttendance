# HUD-G2 — Physical Design Review, Decisions and Acceptance Gates

| Field | Value |
|---|---|
| Project | Hudoorak SmartAttendance |
| Work item | G2 — Physical ERD review gates |
| Version | 0.2 |
| Date | 2026-12-19 |
| Status | G2 CLOSED — PROJECT OWNER ACCEPTED THE PHYSICAL DESIGN; SPECIALIST / PRODUCTION GATES REMAIN OPEN |
| Branch | `feature/hud-g2-physical-erd` |

## 1. G2 package

| Artifact | Purpose | Status |
|---|---|---|
| HUD-G1-CLOSURE-AND-G2-ENTRY-v1.0 | Records G1 logical closure and separates production Gate B | Prepared |
| HUD-G2-PHYSICAL-ERD-v0.1 | Schema boundaries, entity relationships, keys, tenant rules, exclusions | Owner-approved design baseline |
| HUD-G2-PHYSICAL-DATA-DICTIONARY-v0.1 | Proposed columns, PostgreSQL types, keys, constraints, indexes | Owner-approved design baseline |
| HUD-G2-REVIEW-AND-GATES-v0.1 | Reconciliation decisions, open dependencies, acceptance criteria | This document |

No ORM, Alembic migration, SQL DDL, role grant, RLS policy, or production database object is part of this package.

## 2. Reconciled conflicts and final G2 recommendations

### G2-D01 — Legacy schema compatibility

**Conflict:** Earlier REM-001 identity runtime artifacts use a disposable `tenant.organizations` / `tenant.branches` parent schema, while the latest HUD-ACA-005 decision T-006 requires preserving the existing `public` compatibility baseline.

**G2 decision:** Production physical FKs target the existing `public.organizations`, `public.branches`, and `public.students`. No production duplicate/shadow tenant parents are created. The `tenant.*` identity fixture is test-only and must be reconciled separately before ORM/migration integration.

**Status:** RESOLVED FOR DESIGN.

### G2-D02 — Legacy key types and composite candidate keys

**Finding:** Existing main-branch Organization, Branch, and Student primary keys are INTEGER. The current inspected main migration chain has no explicit UNIQUE candidate key on exactly `(organization_id,id)` for Branch or Student.

**G2 decision:** Preserve all existing INTEGER PKs. Propose additive UNIQUE candidate keys on `public.branches(organization_id,id)` and `public.students(organization_id,id)` only after target catalog inspection and data preflight. New composite FKs must reference those exact candidate keys.

**Status:** DESIGN RESOLVED; TARGET PRE-FLIGHT REQUIRED BEFORE DDL.

### G2-D03 — Optional Student Branch

**Decision:** `public.students.branch_id` remains nullable. A student with no Branch remains valid at the institutional Student level. No automatic branch assignment is permitted.

**Required follow-up:** If the project adds composite Branch ownership enforcement to the existing Student row, perform a read-only mismatch preflight first and obtain approval for any data correction. Do not silently null, reassign, or delete mismatched references.

**Status:** RESOLVED FOR DESIGN; DATA QUALITY EVIDENCE OPEN.

### G2-D04 — Identity schema and session shape

**Decision:** Proposed `identity` tables use UUIDv4; Organization/Branch/Student continue INTEGER. Membership persists lower-case `scope_type` and `membership_state`. Session ownership is enforced by composite (User, Membership) FK. Session revocation is represented only by the paired `revoked_at` and `revocation_reason` fields.

**Status:** RECONCILED AS PROPOSAL; GATE B OPEN.

### G2-D05 — Academic schema ownership

**Decision:** Use a proposed `academic` schema for newly designed academic structures. Every tenant-owned academic row carries `organization_id INTEGER`; existing public Student/Organization/Branch rows are referenced by composite FKs as appropriate.

**Boundary:** The schema name and actual object ownership are subject to the owner’s physical ERD acceptance. No academic schema is created by this phase.

**Status:** PROPOSED — OWNER ACCEPTANCE REQUIRED.

### G2-D06 — Group and term placement

**Decision:** AcademicGroup is a stable Organization + StudyLevel + Specialization + cohort/context entity. It has no AcademicTerm FK. StudentTermEnrollment is the effective-dated term/group placement. Historical periods are preserved on transfer.

**Status:** RESOLVED FROM T-001/T-002.

### G2-D07 — Course history and progression

**Decision:** StudentCourseEnrollment is independent of year freeze; course attempts/results are append-preserving; every retake adds an attempt; OutstandingCourse is derived; progression decision and registration eligibility remain separate.

**Status:** RESOLVED FROM T-003.

### G2-D08 — Shared lecture and attendance uniqueness

**Decision:** One actual LectureSession may cover multiple CourseOfferings at the same StudyLevel, but each Student has one LectureAttendance row per actual session. Course-specific score/context rows preserve linked offerings without duplicate attendance.

**Status:** RESOLVED FROM T-008.

### G2-D09 — Timetable and rooms

**Decision:** Rooms are Branch-owned within one Organization, with positive capacity and branch-local code uniqueness. One responsible Doctor and one Room per recurring slot/session in MVP. All Doctor/Room/Group/Student overlap and capacity conflicts are hard blockers. Timezone comes from Organization with explicit Branch override only.

**Status:** RESOLVED FROM T-004/T-005/T-008 and HUD-ACA-004.

### G2-D10 — RBAC and audit boundaries

**Decision:** Security tables remain a draft proposal; no effective role combination exists. Existing audit ledger is preserved; its Organization-oriented shape does not yet fully represent global User events without Organization scope.

**Status:** RBAC GATE OPEN; AUDIT SCOPE REVIEW OPEN.

### G2-D11 — Notification outbox

**Decision:** Domain transactions append a durable outbox intent. Email and WhatsApp provider adapters deliver asynchronously after commit. Provider failure does not roll back the domain transaction. Provider secrets remain outside the database.

**Status:** RESOLVED FROM T-009 AT ARCHITECTURAL LEVEL.

## 3. Outstanding facts and approvals

The following items are not questions about MVP behavior. They are evidence or approvals that must exist before their dependent implementation can safely begin.

| ID | Required item | Owner/evidence source | Blocks |
|---|---|---|---|
| G2-R01 | Owner acceptance of the physical ERD, schema ownership, key strategy, and dictionary | Project owner | G2 closure and ORM design |
| G2-R02 | Fresh target PostgreSQL catalog inventory for exact PK/unique/FK/index state | Authorized Database operator | Legacy composite-key migration |
| G2-R03 | Student/Branch Organization mismatch preflight and reviewed remediation if needed | Institution data owner + Database operator | Composite Student/Branch enforcement |
| G2-R04 | Final global identity audit-event scope model | Security/Audit/Privacy review | Production global identity lifecycle |
| G2-R05 | AUTH-OPEN-06 credential persistence and recovery contract | Identity engineering + Security | Production credential persistence |
| G2-R06 | AUTH-OPEN-12 permission catalogue and exact role-combination governance | Project owner + institution Security/Operations | Effective RBAC grants |
| G2-R07 | Membership/Session lifecycle, cookie, CSRF, Origin/proxy and capability approval | Security + Database | Production identity runtime |
| G2-R08 | Production RLS/grants and direct application-principal cross-tenant evidence | Database + Security | Production tenant access |
| G2-R09 | Migration and rollback rehearsal on an approved disposable/staging target | Database + Operations | Production DDL release |
| G2-R10 | Operations approval: secrets, monitoring, rate limiting, backup/restore, incident runbooks | Operations + Security | Production deployment |

Do not request or store any database password in the repository. Read-only environment evidence must be generated by an authorized operator using an approved service identity; credentials are not included in the report.

## 4. G2 acceptance checklist

### Design consistency

- [x] Public legacy Organization/Branch/Student ownership is preserved.
- [x] No production `tenant.*` shadow Organization/Branch table is proposed.
- [x] Legacy INTEGER keys are preserved.
- [x] New identity/academic IDs have a consistent UUIDv4 proposal.
- [x] User, Student, Employee, Membership, enrollment, and permission boundaries are distinct.
- [x] AcademicGroup is not term-owned.
- [x] Course withdrawal and whole-year freeze are separate.
- [x] Shared LectureSession has one attendance row per Student/session.
- [x] Organization timezone and Branch override are explicit.
- [x] Security/RLS/audit/outbox boundaries are represented and caveated.

### Requires target/operator evidence before implementation

- [ ] Verify exact `(organization_id,id)` candidate keys on Branch and Student in the authorized target database.
- [ ] Verify legacy foreign-key validation and Student/Branch cross-Organization integrity.
- [ ] Verify existing attendance, audit, and biometric table families against the proposed relationship map.
- [ ] Reconcile the `tenant.*` synthetic identity runtime fixture with the public legacy parent table contract.
- [ ] Complete the separate Gate B production evidence register and human reviews.
- [ ] Approve the migration/rollback and data-preflight plans.

### Approval

| Approval domain | Person / role | Date | Evidence reference | State |
|---|---|---|---|---|
| Project owner — Physical ERD | Pending | — | — | PENDING |
| Database design review | Pending | — | — | PENDING |
| Security / tenant-isolation review | Pending | — | — | PENDING |
| Audit / Privacy review | Pending | — | — | PENDING |
| Operations review | Pending | — | — | PENDING |

The blank approval rows are intentional. No approval is inferred or self-issued by this document.

## 5. Test and implementation plan after G2 acceptance

The next implementation stage must be planned as one cohesive work package after physical design acceptance:

1. Reconcile the canonical production model with the synthetic identity Bootstrap fixture and the existing public-schema models.
2. Create disposable PostgreSQL 18.x fixtures using the exact proposed schema, without importing real institutional data.
3. Add catalog tests for every PK, composite FK, CHECK, partial unique index, and deletion rule.
4. Add transaction/concurrency tests for StudentTermEnrollment transfers, course withdrawal/attempt creation, freeze/resumption, timetable publication, and unique lecture attendance.
5. Add direct non-owner runtime principal tests for every tenant table and RLS boundary; never use table-owner or superuser assertions as application-path evidence.
6. Run current-head CI across the G2 branch and its parent dependencies.
7. Only after implementation design review, propose Alembic migrations and migration/rollback rehearsals. Do not run them against production from a development task.

Any test suite must refuse a false-green outcome when no tests are discovered. Synthetic passes must be labeled synthetic.

## 6. Prohibited actions until their separate implementation gates are approved

- No DDL execution.
- No SQLAlchemy ORM implementation based on this draft.
- No Alembic revision or live migration.
- No branch or data backfill in a live environment.
- No GRANT/REVOKE, role creation, SECURITY DEFINER, RLS enablement, policy or default-privilege change.
- No production credentials or secrets in source control.
- No merge to `main`, no branch rebase, no forced ref update.
- No effective RBAC enablement or role assignment.
- No copying `tenant.*` fixture tables into production.

## 7. G2 disposition

The Project Owner explicitly accepted the physical ERD and data dictionary on 2026-12-19. **G2 is CLOSED for physical design acceptance.** This acceptance does not represent Database, Security, Audit/Privacy, Operations, or institutional approval, and it does not authorize ORM, migrations, DDL, grants, RLS, or production deployment.

G2 approval does not close production Gate B. Gate B remains a separate prerequisite for production DDL, identity rollout, cross-tenant data access, and deployment.


## 8. Project-owner approval record — 2026-12-19

| Approval domain | Person / role | Date | Evidence reference | State |
|---|---|---|---|---|
| Project owner — Physical ERD and data dictionary | Project Owner (explicit decision in this conversation) | 2026-12-19 | PR #44; approval recorded in this document revision 0.2 | ACCEPTED |
| Database design review | Authorized Database reviewer | — | Not supplied | PENDING |
| Security / tenant-isolation review | Authorized Security reviewer | — | Not supplied | PENDING |
| Audit / Privacy review | Authorized Audit / Privacy reviewers | — | Not supplied | PENDING |
| Operations review | Authorized Operations reviewer | — | Not supplied | PENDING |

The Project Owner approval accepts the physical model and data dictionary as the design baseline. It does not impersonate or replace any specialist or institutional sign-off. No external reviewer approval is inferred.
