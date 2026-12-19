# HUD-ACA-005 — Unified Academic ERD

**Version:** 0.2  
**Status:** RECONCILED LOGICAL DRAFT — MVP decisions T-001..T-009 adjudicated; physical ERD not approved  
**Purpose:** Review entity boundaries and relationships before physical schema design.

> This is a logical ERD. It intentionally does not prescribe SQL types, schema names, physical foreign-key names, or migrations. Those remain subject to the open technical decisions in the HUD-ACA-005 decision register.

## 1. Identity and membership

```mermaid
erDiagram
    USER ||--o| STUDENT : "may have"
    USER ||--o| EMPLOYEE : "may have"
    USER ||--o{ USER_CONTACT : owns
    USER ||--o{ IDENTITY_SESSION : opens
    USER ||--o{ MEMBERSHIP : holds
    ORGANIZATION ||--o{ BRANCH : contains
    ORGANIZATION ||--o{ MEMBERSHIP : scopes
    BRANCH o|--o{ MEMBERSHIP : scopes
    MEMBERSHIP ||--o{ ROLE_ASSIGNMENT : receives
```

Rules:
- A person may have both Student and Employee records under one User.
- Membership scope is organization or branch; a branch-scoped membership must reference a branch belonging to the same organization.
- A tenant session selects one Membership only in tenant-membership context.
- RoleAssignment is attached to Membership, not inferred from job title.
- These relationships do not close identity Gate B.

## 2. Academic structure and enrollment

```mermaid
erDiagram
    ORGANIZATION ||--o{ ACADEMIC_YEAR : owns
    ACADEMIC_YEAR ||--o{ ACADEMIC_TERM : contains
    ORGANIZATION ||--o{ SPECIALIZATION : defines
    ORGANIZATION ||--o{ STUDENT : owns
    BRANCH o|--o{ STUDENT : optional_home_branch
    STUDY_LEVEL ||--o{ ACADEMIC_GROUP : classifies
    SPECIALIZATION ||--o{ ACADEMIC_GROUP : organizes
    STUDENT ||--o{ STUDENT_TERM_ENROLLMENT : has
    ACADEMIC_TERM ||--o{ STUDENT_TERM_ENROLLMENT : contains
    ACADEMIC_GROUP ||--o{ STUDENT_TERM_ENROLLMENT : assigns
    STUDENT ||--o{ STUDENT_COURSE_ENROLLMENT : enrolls
    COURSE_OFFERING ||--o{ STUDENT_COURSE_ENROLLMENT : offers
    STUDENT_COURSE_ENROLLMENT ||--o{ STUDENT_COURSE_ATTEMPT : attempts
    STUDENT_COURSE_ATTEMPT ||--o| COURSE_RESULT : assessed_by
    EMPLOYEE ||--o{ COURSE_RESULT : approves
    STUDENT ||--o{ STUDENT_PROGRESSION_DECISION : receives
    STUDY_LEVEL ||--o{ STUDENT_PROGRESSION_DECISION : level_decision
    STUDENT ||--o{ ACADEMIC_YEAR_FREEZE : requests
    ACADEMIC_YEAR ||--o{ ACADEMIC_YEAR_FREEZE : freezes
    ACADEMIC_YEAR_FREEZE ||--o{ FREEZE_HISTORY : records
```

Rules:
- A Student belongs to one Organization; Branch affiliation is optional and does not replace Organization ownership.
- AcademicGroup is defined by StudyLevel, Specialization, and cohort/context; it is not owned by AcademicTerm.
- StudentTermEnrollment is the source of the student's effective group/term context and links one student to the applicable group for each term.
- Group transfers preserve prior effective enrollment periods.
- The pilot uses one group per level/specialization/cohort context and has no A/B sections.
- AcademicYearFreeze applies across the full academic year and its applicable term enrollments.
- Resumption restores the same pre-freeze course/group context.
- If that context is unavailable, create an explicit unresolved academic exception; do not silently reassign.
- Course withdrawal is separate from academic-year freeze.

## 3. Courses, teaching assignments, rooms, and sessions

```mermaid
erDiagram
    COURSE ||--o{ COURSE_OFFERING : offered_as
    ACADEMIC_TERM ||--o{ COURSE_OFFERING : contains
    COURSE_OFFERING ||--o{ COURSE_OFFERING_GROUP : includes
    ACADEMIC_GROUP ||--o{ COURSE_OFFERING_GROUP : eligible_for
    EMPLOYEE ||--o{ ACADEMIC_TEACHING_ASSIGNMENT : receives
    COURSE_OFFERING ||--o{ ACADEMIC_TEACHING_ASSIGNMENT : assigned_for
    ORGANIZATION ||--o{ ROOM : owns
    BRANCH ||--o{ ROOM : contains
    SCHEDULE_PLAN ||--o{ SCHEDULE_SLOT : defines
    ACADEMIC_TERM ||--o{ SCHEDULE_PLAN : bounds
    BRANCH ||--o{ SCHEDULE_PLAN : scopes
    SCHEDULE_SLOT ||--o{ SLOT_COURSE_OFFERING : links
    COURSE_OFFERING ||--o{ SLOT_COURSE_OFFERING : scheduled_in
    SCHEDULE_SLOT ||--o{ SLOT_GROUP : includes
    ACADEMIC_GROUP ||--o{ SLOT_GROUP : scheduled
    EMPLOYEE ||--o{ SLOT_DOCTOR : assigned
    SCHEDULE_SLOT ||--o| SLOT_DOCTOR : responsible
    ROOM ||--o{ SLOT_ROOM : reserved
    SCHEDULE_SLOT ||--o| SLOT_ROOM : uses
    SCHEDULE_SLOT ||--o{ LECTURE_SESSION : generates
    LECTURE_SESSION ||--o{ LECTURE_SESSION_OFFERING : covers
    COURSE_OFFERING ||--o{ LECTURE_SESSION_OFFERING : taught_in
    LECTURE_SESSION ||--o{ LECTURE_ATTENDANCE : records
    STUDENT ||--o{ LECTURE_ATTENDANCE : attends
    LECTURE_SESSION ||--o{ SCHEDULE_CHANGE : changes
```

Rules:
- The primary teaching assignment is on CourseOffering; a lecture-specific allocation may override for a particular occurrence while preserving history.
- One actual LectureSession can link to multiple CourseOfferings.
- One student has at most one attendance record per actual LectureSession.
- Room capacity counts unique students across all linked offering/group contexts.
- Current HUD-ACA-004 release: one responsible doctor and one room per recurring slot.
- Conflicts and capacity violations are hard blockers.

## 3. Course registration, attempts, results, and progression

The course lifecycle is separate from whole-year freeze:

- `StudentCourseEnrollment` links a Student to a term-specific `CourseOffering`. Its lifecycle supports withdrawal without freezing other terms or courses.
- `StudentCourseAttempt` is append-only. Every retake creates a new attempt; no later result overwrites a prior failed/passed attempt.
- `CourseResult` belongs to one attempt and retains result/approval metadata, including the approving doctor/employee and timestamp where applicable.
- `OutstandingCourse` is a derived or maintained projection of courses still required to be passed; it does not replace attempt history.
- `StudentProgressionDecision` records the administrative progression/repeat decision. `CourseRegistrationEligibility` is a distinct rules outcome and blocks next-level registration while required outstanding courses remain.
- Promotion approval does not automatically make an academically ineligible student eligible for the next-level course registrations.

```mermaid
erDiagram
    STUDENT ||--o{ STUDENT_COURSE_ENROLLMENT : registers
    COURSE_OFFERING ||--o{ STUDENT_COURSE_ENROLLMENT : receives
    STUDENT_COURSE_ENROLLMENT ||--o{ STUDENT_COURSE_ATTEMPT : has
    STUDENT_COURSE_ATTEMPT ||--o| COURSE_RESULT : receives
    EMPLOYEE ||--o{ COURSE_RESULT : approves
    STUDENT ||--o{ STUDENT_PROGRESSION_DECISION : progression_history
```

## 4. Freeze and resumption lifecycle


```mermaid
stateDiagram-v2
    [*] --> Active
    Active --> Frozen: Student submits year-freeze request
    Frozen --> Active: Student submits resume request
    Frozen --> ResolutionRequired: Prior group/course context unavailable
    ResolutionRequired --> Active: Explicit academic resolution restores valid context
```

Both student-requested transitions execute automatically on submission. The state machine must be enforced transactionally and audited. A transition never deletes attendance, grades, or prior enrollment periods.

## 5. Physical-design questions intentionally deferred

The MVP functional decisions below are resolved, but their physical database representation is not approved:

1. Student-to-Organization ownership and optional Branch FK/index strategy.
2. AcademicGroup composite identity/uniqueness over StudyLevel, Specialization, and cohort/context.
3. Effective-dated StudentTermEnrollment uniqueness and non-overlap constraints.
4. StudentCourseEnrollment withdrawal state representation, attempt numbering, and immutable result constraints.
5. Persistence or derivation strategy for OutstandingCourse and CourseRegistrationEligibility.
6. Organization academic calendar/timezone configuration and explicit Branch override precedence.
7. Room composite Organization/Branch FK, branch-local room-code uniqueness, capacity/status constraints.
8. Current public-schema compatibility; no move to tenant schema is authorized.
9. Production permission identifiers, RLS policy and session-lifecycle security evidence.
10. Email/WhatsApp provider configuration, secrets, consent and delivery policy.

## 6. Review status

- Conceptual boundaries: reconciled against MVP T-001..T-009.
- Logical relationships: reconciled draft; course withdrawal/attempt/progression and AcademicGroup ownership are explicit.
- Identity Gate B: OPEN / BLOCKED pending security/runtime evidence and sign-off.
- Physical ERD: NOT APPROVED.
- ORM/migrations: NOT AUTHORIZED by this document; require separate physical design approval.
