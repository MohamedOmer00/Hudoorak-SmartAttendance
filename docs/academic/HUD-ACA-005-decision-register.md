# HUD-ACA-005 — Decision Register

**Version:** 1.1  
**Status:** T-001..T-009 resolved for MVP functional/logical design; T-010 remains OPEN / BLOCKED  
**Contract:** [HUD-ACA-005 Unified Integration Contract](./HUD-ACA-005-unified-identity-membership-academic-integration.md)

| ID | Decision | Source | Status / boundary |
|---|---|---|---|
| D-001 | User is separate from Student and Employee | HUD-BE-04.47, HUD-BE-04.51 | Approved identity principle |
| D-002 | Membership represents a User's institutional/branch relationship | HUD-BE-04.41, HUD-BE-04.51 | Approved prototype contract; Gate B open |
| D-003 | Membership scope is organization or branch | HUD-BE-04.51 | Approved prototype contract |
| D-004 | Membership states are pending, active, suspended, ended | HUD-BE-04.51 | Approved prototype contract |
| D-005 | Only active Membership is eligible to authorize tenant access | HUD-BE-04.46, HUD-BE-04.51 | Functional rule; production security approval open |
| D-006 | Tenant session selects one Membership in tenant_membership context | HUD-BE-04.51 | Approved prototype contract |
| D-007 | Membership is not academic enrollment | HUD-03.9, HUD-03.9.1, HUD-BE-04.47 | Approved |
| D-008 | StudentTermEnrollment records term and group enrollment | HUD-03.9.1 | Approved logical basis |
| D-009 | CourseOffering represents a course offered in a specific term | HUD-03.9.1 | Approved logical basis |
| D-010 | One LectureSession can link to multiple CourseOfferings | HUD-03.9.1, HUD-ACA-004 | Approved |
| D-011 | Shared actual lecture produces one attendance event per student/session | HUD-ACA-004 | Approved |
| D-012 | Room belongs to one Organization and Branch | HUD-03.19 | Approved design baseline |
| D-013 | Room capacity is a positive integer | HUD-03.19 | Approved design baseline |
| D-014 | Room capacity cannot be exceeded; no override | HUD-ACA-004 | Approved |
| D-015 | Doctor, group, student, and room overlaps are hard blockers | HUD-ACA-004 | Approved |
| D-016 | Preparer cannot approve/publish own timetable plan | HUD-ACA-004 | Approved |
| D-017 | Postponed lecture is retained as cancelled and linked to a replacement | HUD-ACA-004 | Approved |
| D-018 | Historical attendance is not rewritten by timetable changes | HUD-ACA-004 | Approved |
| D-019 | NotificationOutbox records notification delivery and retry state | HUD-ACA-004 | Approved |
| D-020 | Keep current Organization/Branch compatibility baseline; no move to tenant schema yet | Repository review | Compatibility safeguard; production schema decision open |
| D-021 | One person may be Student and Employee with one User and separate records | Project owner | Approved |
| D-022 | Primary teaching assignment is on CourseOffering; individual lecture allocation is supported | Project owner | Approved |
| D-023 | StudentTermEnrollment is authoritative for term/group; transfers preserve prior periods | Project owner | Approved |
| D-024 | Student may initiate course withdrawal, academic-year freeze, group transfer, and resumption | Project owner | Approved |
| D-025 | Student-requested operations execute automatically on submission without employee approval | Project owner | Approved functional rule |
| D-026 | Freeze applies to the full academic year and all its applicable course/term enrollments | Project owner | Approved |
| D-027 | Student may resume at any time; resumption is automatic on submission | Project owner | Approved |
| D-028 | Resumption restores the same pre-freeze course/group context; unavailable context requires explicit resolution, never silent reassignment | Project owner | Approved |

## T-001..T-010 — MVP adjudication

The following decisions were adjudicated under the owner's MVP decision delegation. T-001 through T-009 are resolved at the functional/logical level. Their physical database encoding remains deferred until the logical model is reviewed and separately approved.

| ID | Adjudicated MVP decision | Status |
|---|---|---|
| T-001 | Student belongs to Organization; Branch is optional. StudentTermEnrollment is the academic term/group placement authority. | RESOLVED — logical |
| T-002 | AcademicGroup is defined by StudyLevel + Specialization + cohort/context, not by AcademicTerm. StudentTermEnrollment relates the student to the applicable group each term. Pilot: one group per level/specialization/cohort context; no A/B sections. | RESOLVED — logical |
| T-003 | Course withdrawal is independent of year freeze. Attempts/results are append-only; retake creates a new StudentCourseAttempt; prior failures are not overwritten. OutstandingCourse remains until a passing attempt. Administrative progression and next-level registration eligibility are separate. | RESOLVED — logical |
| T-004 | Organization owns academic calendar and IANA timezone. Branch overrides require explicit institutional policy. | RESOLVED — functional |
| T-005 | Room belongs to one Organization and Branch; branch-local room-code uniqueness; positive capacity; unavailable rooms and conflicts/capacity overflow are hard blockers. Shared-course students count once. | RESOLVED — functional |
| T-006 | Keep the current public-schema compatibility baseline for MVP; no tenant-schema move or shadow identity/organization tables. | RESOLVED — compatibility |
| T-007 | Deny by default. Server-side permission and Organization/Branch scope validation on every protected action. Caller-supplied actor/tenant/membership/role IDs are untrusted. | RESOLVED — security rule; Gate B proof open |
| T-008 | One responsible doctor, one time, one room per actual lecture session. A shared lecture is one session linked to multiple CourseOfferings of the same StudyLevel; one attendance per student/session. | RESOLVED — functional |
| T-009 | Email and WhatsApp notifications use a durable outbox and separate provider adapters. Delivery failure does not roll back academic/attendance transactions. Provider and operational configuration remain deployment work. | RESOLVED — functional |
| T-010 | Identity Gate B / production RBAC: current-head evidence, real credential-to-session integration, lifecycle authorization and concurrency, PostgreSQL/RLS/PgBouncer/FastAPI checks, operational controls, and Security/Database/Operations sign-off. | OPEN / BLOCKED |

### Gate B closure checklist

- [ ] Verified login flow proves real credential lookup + Argon2id verification + database-backed session issuance in one integrated test.
- [ ] Account-only context cannot read or mutate tenant rows.
- [ ] Every tenant request resolves exactly one active Membership for the authenticated User and permitted scope.
- [ ] Cross-Organization and unauthorized cross-Branch reads/writes are denied at application and database layers.
- [ ] Session secret storage, rotation, revocation, CSRF, expiry, and replay handling are tested.
- [ ] User, Organization, Branch, Membership, and Session lifecycle commands are authorized and concurrency-safe.
- [ ] Current-head PostgreSQL, RLS, PgBouncer, and FastAPI integration CI passes on the relevant branches.
- [ ] Production grants/RLS, secrets, logs/APM, monitoring, migration/rollback preflight, incident response, and recovery are reviewed.
- [ ] Security, Database, and Operations sign-off is recorded.

A passing synthetic/unit suite is useful evidence but does not check the production-readiness items above.

## Implementation boundary

The initial programming increment may implement pure domain rules and tests that do not depend on unresolved physical schema, production authorization, or institution-specific calendar configuration. ORM models and migrations remain blocked until the physical ERD and relevant approvals are complete.
