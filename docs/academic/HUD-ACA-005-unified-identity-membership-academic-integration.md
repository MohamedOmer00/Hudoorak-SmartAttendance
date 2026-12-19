# HUD-ACA-005 — Unified Identity, Membership & Academic Structure Integration Contract

| Field | Value |
|---|---|
| Project | Hudoorak SmartAttendance |
| Work item | HUD-ACA-005 |
| Version | 1.1 |
| Status | APPROVED FUNCTIONAL MVP BASELINE — logical integration reconciled; physical schema and identity Gate B remain unapproved |
| Approval | Project owner approval in conversation, 2026-12-19 |
| Implementation branch | feature/hud-aca-005-integration-and-enrollment-domain |
| Depends on | HUD-BE-04.41, HUD-BE-04.46, HUD-BE-04.47, HUD-BE-04.51, HUD-03.9, HUD-03.9.1, HUD-03.19, HUD-ACA-004 |

## 1. Purpose

This contract establishes the integration boundaries between identity, institutional membership, student and employee records, academic structure, academic enrollment, teaching assignments, rooms, timetable plans, and actual lecture sessions. It is the approved functional basis for the unified ERD and the first implementation increments.

Approval of this contract does not constitute production security approval, physical-schema approval, or permission to merge changes into `main`.

## 2. Normative principles

1. Identity, institutional membership, employment, student status, and academic enrollment are separate concepts.
2. A person may simultaneously hold one User account, a Student record, and an Employee record.
3. Membership is an access/institutional relationship; it is never a substitute for academic enrollment.
4. Only an active membership is eligible to authorize tenant access, subject to the still-open formal Gate B security approval and approved permission allowlist.
5. Academic history is append-preserving. Changes create dated history; they do not rewrite past attendance or erase prior enrollment periods.
6. Shared teaching sessions are represented by one actual LectureSession linked to multiple CourseOfferings where applicable.
7. Scheduling conflicts and room capacity rules in HUD-ACA-004 remain hard blockers without administrative override.
8. The physical database schema, tenant schema strategy, and production authorization catalogue remain subject to separate technical/security approval.

## 3. Identity and institutional membership

### 3.1 User, Student, Employee

- `User` is the platform identity/account.
- `Student` is the institutional student record.
- `Employee` is the institutional employment record.
- A single person may have both Student and Employee records linked to the same User account.
- Student and Employee remain separate records with their own institutional identifiers, lifecycle, and domain data.
- Similar names or contact details alone must never cause automatic identity merging.

### 3.2 Membership

The current canonical identity prototype decision in HUD-BE-04.51 defines:

- `scope_type`: `organization` or `branch`.
- `membership_state`: `pending`, `active`, `suspended`, or `ended`.
- Only `active` membership is eligible to authorize tenant access.
- `ended_at` is null for pending/active/suspended and required for ended.
- Session revocation uses `revoked_at` and `revocation_reason` together; no parallel session-state field.
- A tenant session selects one Membership only when its context is `tenant_membership`; platform context remains distinct.
- Composite ownership constraints must ensure the selected membership belongs to the authenticated User.

These are canonical prototype decisions, not a declaration that Gate B or production security approval is closed.

## 4. Academic structure and enrollment

### 4.1 Academic structure

The logical academic model uses the following concepts:

- `StudyLevel`
- `AcademicYear`
- `AcademicTerm`
- `Specialization`
- `AcademicGroup`
- `Course`
- `CourseOffering`
- `CourseOfferingGroup`
- `StudentTermEnrollment`

The academic structure documents HUD-03.9 and HUD-03.9.1 are the design baseline. Exact physical keys and constraints are to be defined in the approved ERD and reconciled with the current repository schema.

### 4.2 Student and employee relationship

**D-021 — APPROVED:** One person may be both a student and an employee, using one User account and separate Student and Employee records.

### 4.3 StudentTermEnrollment

**D-023 — APPROVED:** `StudentTermEnrollment` is the authoritative record for a student's enrollment in an academic term and group. A group transfer creates a new effective enrollment period and preserves the previous period. Historical attendance and grades are not rewritten.

Membership does not imply enrollment, and enrollment does not itself grant platform permissions.

### 4.4 Student-requested enrollment changes

**D-024 — APPROVED:** A student may initiate withdrawal from a course, academic-year freeze, group transfer, and resumption where applicable.

**D-025 — APPROVED:** These student-requested operations are executed automatically upon submission; no employee approval step is required by this functional contract. Each operation must be authenticated, validated against the current enrollment state, recorded in the audit history, and applied atomically. This rule does not authorize bypassing system integrity constraints.

### 4.5 Academic-year freeze

**D-026 — APPROVED:** A freeze applies to the student's entire academic year, not to one course or one term. It suspends all applicable course/term participation for that academic year. Existing attendance, grades, and enrollment history remain preserved. No new academic attendance is accepted for the frozen academic year while the freeze is effective.

The freeze record must identify the student, academic year, submission/effective timestamp, and lifecycle state. The system must retain the prior active enrollment/group context so that resumption can restore it without reconstructing or guessing.

### 4.6 Resumption

**D-027 — APPROVED:** The student may request resumption at any time. Resumption takes effect automatically upon submission and does not require waiting for the next academic year.

**D-028 — APPROVED:** Resumption restores the same course and group context held immediately before the freeze. If that exact context is no longer available, the system must not silently transfer the student. It must preserve the prior context and create an explicit exception requiring academic resolution. Historical records remain unchanged. Resumption must not fabricate attendance or create retroactive lecture participation.

### 4.7 Enrollment lifecycle integrity

- A withdrawal applies to the relevant course enrollment only; it must not implicitly freeze the whole academic year.
- A year freeze applies across all relevant course/term enrollments in that academic year.
- A group transfer changes the effective group from its effective timestamp and preserves the previous period.
- Duplicate, stale, or contradictory state-transition requests must be rejected safely.
- Every accepted transition records actor, student, academic year/term/course/group context, action, effective time, submission time, and correlation/audit reference.
- Attendance and grades already recorded remain immutable through ordinary enrollment transitions.

## 5. Teaching assignment and shared lectures

**D-022 — APPROVED:** The primary teaching assignment is linked to `CourseOffering` (a course offered in a particular academic term). The model also supports a doctor-specific assignment to an individual LectureSession when an occurrence needs a specific allocation or replacement. Assignment changes retain prior history, actor, reason, and effective period.

A person's Employee record alone does not authorize teaching. The person must have an applicable academic teaching assignment and the required active institutional access/permissions.

A shared actual lecture is one `LectureSession` linked to multiple `CourseOffering` records through `LectureSessionOffering`. A student attending that actual session receives one attendance record for that session, while course-specific reporting retains its offering context.

## 6. Rooms and branches

The HUD-03.19 design baseline states:

- Each Room belongs to one Organization and one Branch.
- Room code is unique within its branch.
- Capacity is a positive integer.
- Availability is derived from schedule reservations and room status.
- Inactive, unavailable, or maintenance rooms cannot be scheduled.

HUD-ACA-004 further establishes that exceeding room capacity is always rejected, without administrative override. A student appearing through multiple linked course contexts is counted once for physical capacity.

## 7. Timetabling and lecture lifecycle

HUD-ACA-004 remains the binding functional contract for scheduling:

- Weekly recurring schedules are bounded by an AcademicTerm and academic calendar.
- Real doctor, group, student, and room overlaps are hard blockers.
- Half-open time intervals are used; exact adjacency is allowed.
- Capacity is checked against unique expected students.
- A delegated academic employee prepares a plan; an authorized manager approves and publishes it; the preparer cannot approve their own plan.
- Publication repeats validation atomically.
- A postponed occurrence is retained as cancelled with its reason; a replacement LectureSession is created and linked to it.
- Historical attendance is never modified by schedule changes.
- NotificationOutbox records delivery intent and retry state.

## 8. Logical entities and source of truth

| Entity | Responsibility | Authoritative domain |
|---|---|---|
| User / UserContact / IdentitySession | Account, verified contacts, sessions | Identity |
| Organization / Branch | Institutional tenant and branch | Organization administration |
| Membership / RoleAssignment | Institutional relationship and authorization assignment | Access management |
| Student | Student institutional record | Student administration |
| Employee | Employment record | Employee administration |
| StudyLevel / Specialization / AcademicGroup | Academic structure | Academic administration |
| AcademicYear / AcademicTerm | Academic calendar periods | Academic calendar |
| StudentTermEnrollment | Student's effective term/group enrollment | Enrollment |
| AcademicYearFreeze / FreezeHistory | Whole-year freeze/resumption lifecycle | Enrollment |
| Course / CourseOffering / CourseOfferingGroup | Course catalogue and term-specific offering | Course administration |
| AcademicTeachingAssignment | Teaching allocation | Academic administration |
| Room | Branch-scoped room and capacity | Facilities |
| SchedulePlan / ScheduleSlot | Timetable plan and recurrence | Scheduling |
| LectureSession / LectureSessionOffering | Actual dated lecture and linked offerings | Lecture management |
| LectureAttendance | Student attendance for actual lecture | Attendance |
| ScheduleChange / AuditEvent | Change and audit history | Audit |
| NotificationOutbox | Durable notification delivery state | Notifications |

Names are logical domain names. Physical table names and schemas are subject to ERD and database approval.

## 9. G1 reconciliation — MVP decision adjudication

The owner authorized functional adjudication of the MVP decisions. The following items are resolved at the functional/logical level. This does not pre-approve their physical SQL representation, indexes, foreign keys, or migrations.

| ID | MVP decision | Status and physical boundary |
|---|---|---|
| T-001 | `Student` is owned by `Organization`; `Branch` affiliation is optional. A student’s term-specific academic placement is represented by `StudentTermEnrollment`, not by Membership. | RESOLVED functionally; physical keys/FKs deferred. |
| T-002 | `AcademicGroup` is a durable academic group defined by `StudyLevel`, `Specialization`, and cohort/context. It is not owned by `AcademicTerm`. Each `StudentTermEnrollment` records the group applicable to that student in that term. The pilot uses one group per level/specialization/cohort context and no A/B sections. | RESOLVED functionally; physical uniqueness/effective-dating constraints deferred. |
| T-003 | Course withdrawal is independent of academic-year freeze. Each course attempt/result is preserved append-only; a retake creates a new `StudentCourseAttempt` and never overwrites a previous failure or result. Outstanding courses remain outstanding until a later passing attempt. Administrative progression decisions are distinct from course-registration eligibility. | RESOLVED functionally; exact status codes and persistence deferred. |
| T-004 | `Organization` owns the academic calendar and IANA timezone. A `Branch` may override calendar/timezone only through an explicit institutional policy. The resolved effective timezone must be explicit; never infer it from the server or browser. | RESOLVED functionally; configuration and persistence deferred. |
| T-005 | Each `Room` belongs to one `Organization` and one `Branch`; room code is unique within that branch; capacity is a positive integer. Unavailable/maintenance rooms and conflicting/capacity-exceeding reservations are rejected. Shared-course participants are counted by unique student identity. | RESOLVED functionally; composite FK/index implementation deferred. |
| T-006 | Preserve the current `public` schema compatibility baseline for the MVP. Do not move to `tenant`, create shadow identity tables, or duplicate Organization/Branch records as part of G1. | RESOLVED as compatibility policy; any future schema move requires a separate approved migration plan. |
| T-007 | Authorization is deny-by-default and enforced server-side on every protected action. The authenticated User and one permitted active Membership determine Organization/Branch scope. Caller-supplied user, actor, membership, organization, branch, or role identifiers are untrusted. | RESOLVED as a security rule; formal Gate B proof/approval remains open. |
| T-008 | One responsible doctor, one time, and one room per actual lecture session in the MVP. A shared lecture is one session linked to multiple CourseOfferings of the same StudyLevel; attendance is unique per student/session. | RESOLVED functionally; physical constraints and service tests deferred. |
| T-009 | Email and WhatsApp are required notification channels. Domain actions persist durable notification intent in an outbox; provider adapters are separate, and delivery failure does not roll back the underlying academic/attendance transaction. Provider, credentials, consent, and SLA remain deployment configuration. | RESOLVED functionally; provider selection/configuration deferred. |
| T-010 | Identity Gate B and production RBAC/security approval. | OPEN / BLOCKED. Synthetic and unit tests do not replace current-head integration evidence, deployment controls, or Security/Database/Operations sign-off. |

### 9.1 Academic course and progression contract

- `StudentCourseEnrollment` represents the student's enrollment in a term-specific `CourseOffering`; withdrawal changes that enrollment's lifecycle without freezing the academic year.
- `StudentCourseAttempt` is append-only. Each retry is a new attempt; prior results remain queryable and immutable through ordinary operations.
- `CourseResult` belongs to one attempt and records the result and its authorized academic approval metadata.
- `OutstandingCourse` is a derived/maintained academic projection of requirements not yet passed; it is not a destructive replacement of earlier attempts.
- `StudentProgressionDecision` records the authorized administrative decision to progress/repeat. `CourseRegistrationEligibility` is a separate rule outcome and prevents registration in the next level while required prior courses remain outstanding.
- Enrollment eligibility and administrative promotion are not interchangeable.

### 9.2 Gate B remains a hard security boundary

No tenant access is permitted without a verified identity context and exactly one valid active Membership for the requested tenant scope. Account-only context does not authorize tenant data. Cross-Organization and unauthorized cross-Branch access must be denied at application and database boundaries. Session issuance must follow real credential verification; raw session secrets must never be stored or logged. Session rotation/revocation, CSRF, lifecycle authorization/concurrency, current-head PostgreSQL/RLS/PgBouncer/FastAPI tests, migration/rollback preflight, operational monitoring/recovery, and formal Security/Database/Operations approvals remain required before Gate B can close.

## 10. Compatibility and migration safeguards

- Preserve the existing Organization and Branch tables in the current `public` schema during the compatibility phase.
- Do not create shadow copies of User, Membership, Session, Organization, or Branch.
- Do not adopt the older membership-resolver ORM candidate unchanged; reconcile it to HUD-BE-04.51.
- Evaluate a composite unique key `(organization_id, id)` on Branch and matching composite foreign keys before physical migration.
- Do not migrate data from `public` to `tenant` without a separately approved migration plan.
- Do not create production migrations until the physical ERD and database/security decisions are approved.

## 11. Acceptance criteria

HUD-ACA-005 is functionally accepted when:

- D-021 through D-028 are reflected consistently in the identity/enrollment/teaching model.
- Membership and academic enrollment remain separate.
- Student year freeze affects the full academic year and preserves all historical data.
- Resumption is immediate on request and restores the same prior course/group context, with no silent reassignment.
- Shared lectures are modeled once with multiple offering links.
- HUD-ACA-004 constraints remain intact.
- Remaining technical decisions are tracked and not silently assumed.

**Approval boundary:** This contract is approved as the functional integration baseline and is ready for ERD. It does not itself approve production database migrations, close identity Gate B, or authorize merging into `main`.
