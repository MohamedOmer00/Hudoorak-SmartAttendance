# HUD-G3 — Persistence Contract and PostgreSQL Verification

| Field | Value |
|---|---|
| Project | Hudoorak SmartAttendance |
| Work item | G3 |
| Revision | 0.1 |
| Date | 2026-12-19 |
| Implementation branch | \`feature/hud-g3-persistence-contract-postgres\` |
| Status | PARTIAL G3 IMPLEMENTATION — 20 TEST CASES PASS ON IMPLEMENTATION HEAD; REMAINING CONTRACT COVERAGE OPEN |
| Database target | Disposable PostgreSQL 18.7 only |

## 1. Purpose and boundaries

This package begins the executable persistence contract from the Project-Owner-approved G2 Physical ERD and Data Dictionary. It does not replace the accepted documents and does not activate the proposed schemas in the running application.

All new mappings are isolated under \`tests/persistence_contract\`. They use an independent SQLAlchemy 2.x Declarative Base and are not imported by \`backend/main.py\`, \`backend/models\`, or the active Alembic environment. The active attendance/biometric prototype metadata is therefore not changed by this package.

The PostgreSQL fixture is destructive by design, but it refuses to run unless all conditions are met:
- PostgreSQL backend, major version 18;
- loopback host only;
- database name exactly \`hudoorak_g3_contract_test\`;
- database user \`postgres\`;
- explicit \`HUDOORAK_G3_ALLOW_RESET=YES\` opt-in.

GitHub Actions provisions this database as a temporary PostgreSQL 18.7 service. The CI password is a synthetic workflow-only value; no project or production credential is used.

## 2. Implemented mapping surface

| Domain | Current test-only mapping |
|---|---|
| Legacy compatibility | \`public.organizations\`, \`public.branches\`, \`public.students\`; INTEGER primary keys; Organization-qualified candidate keys |
| Identity | User, Membership, Session, StudentIdentityLink, Employee |
| Academic calendar/catalog | AcademicYear, AcademicTerm, StudyLevel, Specialization, AcademicGroup |
| Registration | StudentTermEnrollment, Course, CourseOffering, CourseOfferingGroup, StudentCourseEnrollment |
| Academic history | StudentCourseAttempt, versioned CourseResult, AcademicYearFreeze, FreezeTermContext |
| Timetable/attendance slice | Room, LectureSession, LectureSessionOffering, LectureSessionGroup, LectureAttendance |

The fixture deliberately contains no \`tenant.organizations\` or \`tenant.branches\` objects. Composite foreign keys bind identity and academic rows to the accepted \`public\` parent tables.

## 3. Current automated contract checks

The test module currently contains 20 pytest test cases covering:
- catalog evidence for legacy INTEGER keys, UUID identity keys, composite candidate keys, foreign-key names, partial unique indexes, and exclusion constraints;
- optional Student Branch assignment and rejection of cross-Organization Branch references;
- Membership scope ownership and Session-to-Membership ownership;
- Session context and revocation-shape checks;
- Student identity links bound to the exact Organization/Student pair;
- cross-Organization academic reference rejection;
- one current StudentTermEnrollment per Student/Term and append-preserving transfer history;
- exact StudentTermEnrollment / CourseOffering / eligible-group matching for course registration;
- attempt-number uniqueness, append-only attempt/result enforcement, result-version correction, and score bounds;
- freeze snapshot binding to the exact historical term/group placement and context preservation after resumption;
- course withdrawal remaining separate from whole-year freeze;
- one shared LectureSession across multiple offerings only when their StudyLevel matches;
- database-level Room, responsible Employee, and AcademicGroup overlap rejection, including adjacent non-overlapping time ranges;
- room-capacity calculation across unique students and shared offerings;
- one LectureAttendance per Student/actual LectureSession;
- concurrent duplicate-attendance and conflicting-room insertion races, each requiring exactly one winner.

Append-only triggers for attempts/results and PostgreSQL GiST exclusion constraints are created only inside the disposable test database. They are not production DDL.

## 4. G3 task disposition at this revision

| ID | Work item | State | Evidence / remaining work |
|---|---|---|---|
| G3-01 | Public legacy parent reconciliation | 🟡 | Test-only fixture uses the accepted public parent names and integer key types; exact production target catalog remains unavailable and unverified |
| G3-02 | SQLAlchemy persistence mapping | 🟡 | Isolated SQLAlchemy 2.x mappings created for the listed slice; full dictionary coverage and specialist mapping review remain |
| G3-03 | Composite-key/FK/catalog proof | 🟡 | Named catalog assertions and constraint tests added; exact-head PostgreSQL CI must pass |
| G3-04 | Identity ownership constraints | 🟡 | User/Membership/Session/Student link/Employee test models and adversarial checks added; contacts and remaining lifecycle evidence are not covered yet |
| G3-05 | Academic integrity | 🟡 | Calendar/catalog, placement, course registration, attempt/result and term-freeze context slice added; progression decisions, full freeze-course contexts and some interval rules remain |
| G3-06 | Scheduling/shared lecture | 🟡 | Room/Employee/Group overlaps, room capacity and shared-offering level checks added; SchedulePlan/Slot publication, timezone validation and full student-overlap reservation coverage remain |
| G3-07 | History/concurrency | 🟡 | Transfer, withdrawal, result-version, freeze/resumption and concurrent uniqueness/conflict tests added; atomic schedule publication and additional concurrency interleavings remain |
| G3-08 | CI and evidence | 🟡 | Fail-closed run #29 passed on implementation head `4d568a6a554e5a98faa4f9838b8476aa164c99da`: PostgreSQL 18.7, 20 tests passed; G3-wide coverage remains incomplete until the outstanding dictionary areas are tested |
| G3-09 | Implementation review/migration decision | ☐ | No Alembic revision is proposed in this package. A separate disposable migration/rehearsal work package is not yet ready for approval |

A yellow status means the artifact or test was authored, not that it has passed. No task is marked complete solely because a file exists. The 20 test cases passed on implementation commit `4d568a6a554e5a98faa4f9838b8476aa164c99da` in GitHub Actions run `50489053307` (job `155787437650`). PostgreSQL reported `server_version_num=180007` (18.7); pytest reported `20 passed in 5.66s`. This is a passing result for the implemented slice, not a claim that all G3 dictionary coverage is complete.

## 5. Explicitly deferred from this implementation slice

The following accepted dictionary surfaces are not represented in the current isolated mapping slice:
- UserContact and full contact verification/retirement uniqueness;
- organization calendar settings and branch calendar overrides;
- Academic progression decisions and full progression/eligibility rules;
- AcademicYearFreeze course-context snapshots;
- full schedule plans, recurring slots, publication approvals, and atomic publish/recheck behavior;
- attendance course contexts, scoring policy/rules/snapshots;
- notification outbox;
- complete transactional date-range overlap rules and all cross-row schedule/student concurrency cases.

These are open G3 implementation items, not approved removals from the project scope.

## 6. Migration and production decision

**G3 decision at revision 0.1: NOT READY to generate or rehearse an Alembic production migration.**

Reasons:
1. The current package is a disposable contract slice, not full coverage of the accepted dictionary.
2. The exact authorized target PostgreSQL catalog and legacy data-quality evidence are not available.
3. Database, Security, Audit/Privacy, Operations and institutional reviews remain pending.
4. Identity Gate B remains OPEN / BLOCKED.

No production DB connection, production preflight, schema creation, DDL, GRANT/REVOKE, RLS, role activation, Alembic revision, data backfill, or production deployment was performed or authorized.

## 7. Exit rule

G3 remains IN PROGRESS until all nine work items have their required evidence, the complete suite passes against the exact final branch head, and the implementation/migration review is documented. A synthetic pass is not production authorization and cannot close Identity Gate B.


## 8. Branch integration arrangement

The G3 implementation branch is stacked on the accepted G2 branch. Any G3 review pull request must therefore target `feature/hud-g2-physical-erd`, not `main`, so that the G2 changes are not duplicated in the G3 review diff. PR #44 remains the separate G2 review to `main`. Neither pull request authorizes a merge by itself.


## 9. Passing CI evidence for the implemented slice

| Item | Evidence |
|---|---|
| Workflow | `G3 PostgreSQL 18.7 persistence contract` |
| Run | `50489053307` (push run #29) |
| Job | `155787437650` — success |
| Tested commit | `4d568a6a554e5a98faa4f9838b8476aa164c99da` |
| PostgreSQL | `18.7`, `server_version_num=180007` |
| SQLAlchemy | `2.1.10` |
| Test discovery | 20 tests collected; fail-closed check passed |
| Test result | **20 passed in 5.66s** |

The earlier test runs found setup and test-fixture defects. Those defects were corrected, and the recorded successful run above is the first fully green result for all 20 current tests. This report revision also matches the workflow documentation path filter, so it will generate a fresh exact-head run. The branch must be checked again after that run completes.
