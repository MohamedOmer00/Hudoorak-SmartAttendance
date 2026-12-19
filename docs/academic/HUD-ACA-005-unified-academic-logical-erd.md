# HUD-ACA-005 — Unified Academic ERD

**Version:** 0.1  
**Status:** LOGICAL DRAFT — derived from approved HUD-ACA-005 v1.0  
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
    STUDY_LEVEL ||--o{ ACADEMIC_GROUP : classifies
    SPECIALIZATION ||--o{ ACADEMIC_GROUP : organizes
    ACADEMIC_TERM ||--o{ ACADEMIC_GROUP : schedules
    STUDENT ||--o{ STUDENT_TERM_ENROLLMENT : has
    ACADEMIC_TERM ||--o{ STUDENT_TERM_ENROLLMENT : contains
    ACADEMIC_GROUP ||--o{ STUDENT_TERM_ENROLLMENT : assigns
    STUDENT ||--o{ ACADEMIC_YEAR_FREEZE : requests
    ACADEMIC_YEAR ||--o{ ACADEMIC_YEAR_FREEZE : freezes
    ACADEMIC_YEAR_FREEZE ||--o{ FREEZE_HISTORY : records
```

Rules:
- StudentTermEnrollment is the source of the student's effective group/term context.
- Group transfers preserve prior effective enrollment periods.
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

1. Exact Organization/Branch ownership keys for Student, Employee, AcademicGroup, and Room.
2. Branch composite uniqueness and composite foreign-key strategy.
3. Current `public` schema compatibility versus the `tenant` prototype.
4. Exact course-withdrawal and enrollment lifecycle columns.
5. Effective-dating strategy and constraints preventing overlapping enrollment periods.
6. Academic calendar source, institution timezone, and recurrence persistence.
7. Permission keys and production identity Gate B approval.

## 6. Review status

- Conceptual boundaries: ready for implementation planning.
- Logical relationships: draft for review and consistency checks.
- Physical ERD: not approved.
- ORM/migrations: not authorized by this document alone.
