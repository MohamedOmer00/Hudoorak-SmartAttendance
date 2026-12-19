# HUD-G2 — Closure and G3 Entry Record

| Field | Value |
|---|---|
| Project | Hudoorak SmartAttendance |
| Work item | G2 — PostgreSQL Physical ERD and Data Dictionary |
| Version | 1.0 |
| Date | 2026-12-19 |
| Status | CLOSED — PROJECT OWNER ACCEPTED THE PHYSICAL DESIGN BASELINE |
| Approval evidence | Explicit Project Owner decision in this conversation; PR #44 |
| Next phase | G3 — Persistence Contract and Disposable PostgreSQL Verification |
| G3 implementation branch | `feature/hud-g3-persistence-contract-postgres` (created from accepted G2 head `232be9c86968871f1de1519be4e604ded9435d50`) |

## 1. G2 closure

The Project Owner explicitly accepted the G2 Physical ERD and Physical Data Dictionary on 2026-12-19.

The accepted design baseline consists of:
- the physical schema boundaries and key strategy in `HUD-G2-PHYSICAL-ERD-v0.1.md` (approval recorded as document revision 0.2);
- the proposed PostgreSQL types, candidate keys, composite foreign keys, constraints, indexes and integrity rules in `HUD-G2-PHYSICAL-DATA-DICTIONARY-v0.1.md` (approval recorded as document revision 0.2);
- the reconciliation decisions and independent implementation gates in `HUD-G2-REVIEW-AND-GATES-v0.1.md` (approval recorded as document revision 0.2).

G2 is therefore **closed for Project Owner physical-design acceptance**.

This is not a claim that every object is ready to be deployed. The accepted physical design remains subject to the technical implementation and production gates below.

## 2. Accepted physical design decisions

1. Preserve the existing `public.organizations`, `public.branches`, and `public.students` tables and their INTEGER primary keys.
2. Do not create production `tenant.organizations` or `tenant.branches` shadow tables.
3. New identity-owned and academic-owned entity keys use UUIDv4 stored as PostgreSQL UUID.
4. Proposed `identity` and `academic` schema families are accepted as the physical design direction; creation still requires implementation review and approved migration planning.
5. Composite Organization-qualified foreign keys are the required tenant-integrity direction.
6. Student Branch assignment remains optional; no automatic branch assignment or live data correction is authorized.
7. StudentTermEnrollment remains the authority for term/group placement; AcademicGroup is not owned by AcademicTerm.
8. Course withdrawal and whole-year freeze remain separate lifecycles; course attempts/results and enrollment history are append-preserving.
9. Shared LectureSession remains one actual event with one LectureAttendance per Student/session, and course-specific score context is normalized separately.
10. Timetable and room conflicts remain hard blockers; timezone comes from Organization settings with explicit Branch override.
11. RBAC, global audit-event scope, credential persistence, production RLS, and notification-provider operations retain their separate approval dependencies.

## 3. Approvals recorded and not inferred

| Domain | State | Evidence |
|---|---|---|
| Project Owner — Physical ERD and Data Dictionary | ACCEPTED | Explicit decision in this conversation, 2026-12-19; recorded in G2 review document revision 0.2 |
| Database design specialist | PENDING | No independent review artifact supplied |
| Security / tenant isolation | PENDING | Identity Gate B evidence and human review remain open |
| Audit / Privacy | PENDING | Global audit scope and privacy review remain open |
| Operations | PENDING | Deployment, secret, backup/restore and incident readiness remain open |
| Institutional authorization | PENDING | No institutional appointment/approval evidence is inferred |

The Project Owner decision is not represented as approval by any of the independent specialist or institutional domains.

## 4. Production Gate B remains open

Identity Gate B remains OPEN / BLOCKED. G2 acceptance does not authorize:
- production ORM activation or Alembic rollout;
- production DDL, database roles, grants, SECURITY DEFINER functions or RLS policy changes;
- production identity/session enablement or effective RBAC grants;
- connection to a live institutional database or real student-data backfill;
- production deployment or live attendance processing.

Required production evidence remains tracked in `docs/security/HUD-G1-GATE-B-EVIDENCE-REGISTER.md` on the PR #41 identity branch, including authorized target inventory, full ACL/RLS probes, migration/rollback rehearsal, secret/log/APM review, abuse-capacity controls, operations recovery evidence, and accountable Security/Database/Operations sign-offs.

## 5. G3 — Persistence Contract and Disposable PostgreSQL Verification

### Objective

Translate the accepted physical design into an executable, reviewable persistence contract using synthetic/disposable PostgreSQL environments only. G3 must prove that the proposed schema shape, composite ownership constraints, and MVP domain invariants are enforceable before any production migration is proposed.

### G3 work package

| ID | Work item | Required outcome |
|---|---|---|
| G3-01 | Reconcile production parent tables with identity test fixtures | One disposable fixture uses the accepted `public` Organization/Branch/Student compatibility shape; no duplicate production-style `tenant.*` parents |
| G3-02 | Persistence mapping design | SQLAlchemy 2.x mapping plan aligned with the accepted dictionary; separate test fixture metadata from the active attendance prototype until reviewed |
| G3-03 | Composite-key and FK catalog proof | Direct PostgreSQL catalog assertions for all primary/composite candidate keys, FK targets, CHECKs and indexes |
| G3-04 | Identity ownership constraints | Test User–Membership–Session ownership, scope shapes, lifecycle fields and exact tenant boundaries on disposable PostgreSQL |
| G3-05 | Academic integrity constraints | Test AcademicYear/Term, StudyLevel/Specialization/Group, StudentTermEnrollment, course enrollment/attempt/result, freeze/resumption and progression boundaries |
| G3-06 | Scheduling and shared lecture integrity | Test Branch/Room/Employee/Offering scope, shared-session StudyLevel rule, schedule conflicts, capacity and one attendance row per Student/session |
| G3-07 | Append-preserving history and concurrency | Test transfers, withdrawal, freeze/resumption, result correction, schedule publication and duplicate attendance races |
| G3-08 | CI and evidence | A fail-closed GitHub Actions workflow must discover and execute the complete disposable PostgreSQL contract suite on the exact G3 head |
| G3-09 | Implementation review and migration decision | Publish a tested mapping/design report and explicitly decide whether a separate Alembic design/rehearsal work package is ready |

### G3 safety boundary

- Use synthetic fixtures; do not import real institutional/student records.
- Do not connect to a production database.
- Do not run production preflight queries or request/store credentials.
- Do not execute production DDL, GRANT/REVOKE, RLS rollout or identity activation.
- Do not alter `main`, merge PR #44, rebase stacked PR #41/#43, or copy the synthetic `tenant.*` fixture into production.
- Any Alembic revision produced for disposable verification must remain branch-only and must not be run against production. The G3 exit report must distinguish fixture migration tests from production readiness.
- Do not mark a task complete unless its tests ran successfully against the exact current commit and the results are recorded.

### G3 exit gate

G3 can close only when:
1. The accepted public-schema compatibility fixture is proven.
2. Composite FK/unique/check constraints pass against PostgreSQL 18.x.
3. The academic and scheduling invariants have passing adversarial and concurrency tests.
4. CI is green on the exact G3 head and refuses zero-test false greens.
5. The mapping and implementation review is documented.
6. Outstanding production-only Gate B conditions remain explicitly blocked, not silently treated as passed.

## 6. Transition result

**G1: CLOSED — functional/logical reconciliation.**  
**G2: CLOSED — Project Owner accepted the physical ERD and Data Dictionary.**  
**Identity Gate B: OPEN / BLOCKED — production evidence and independent approvals outstanding.**  
**G3: ENTERED — persistence contract and disposable PostgreSQL verification.**
