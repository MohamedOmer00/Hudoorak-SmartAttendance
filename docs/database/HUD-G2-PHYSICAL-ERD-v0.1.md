# HUD-G2 — PostgreSQL Physical ERD and Persistence Design

| Field | Value |
|---|---|
| Project | Hudoorak SmartAttendance |
| Work item | G2 — Physical ERD |
| Version | 0.2 |
| Date | 2026-12-19 |
| Status | PROJECT-OWNER APPROVED PHYSICAL DESIGN BASELINE — NOT DDL / ORM / MIGRATION APPROVAL |
| Database baseline | PostgreSQL 18.x; ADR-HUD-002-003 currently names 18.7 as the pilot baseline |
| Parent | G1 closure and G2 entry record |
| Logical source | HUD-ACA-005 v1.1 and reconciled logical ERD v0.2 |
| Identity/security sources | HUD-DB-01, HUD-DB-02, HUD-BE-04.41–04.52, HUD-SEC-02, HUD-SEC-03 |

> This document defines a proposed physical structure. It does not authorize database changes. Existing records and primary keys must remain compatible. Production identity Gate B remains open.

## 1. Purpose and design principles

This physical model translates the approved MVP logical contract into PostgreSQL table families, key strategy, relationships, constraints, and tenant-boundary rules.

The model follows these principles:

1. Preserve existing public-schema Organization, Branch, Student, attendance, and biometric records. Do not rename or copy legacy tables.
2. Store new global identity records in the proposed `identity` schema.
3. Store new academic-domain records in the proposed `academic` schema. The creation of this schema is included in the owner-approved physical design; actual database changes remain subject to the separate implementation and security gates.
4. Keep role/permission persistence separate in a proposed `security` schema; the permission catalogue and exact role-combination allowlist are not active grants.
5. Keep notification delivery as an outbox integration boundary; provider secrets and provider-specific execution stay outside academic transaction logic.
6. Every new tenant-owned row carries an explicit `organization_id INTEGER` unless a reviewed global-identity boundary requires otherwise.
7. Branch relationships must prove that the Branch belongs to the same Organization. A raw Branch ID is never enough.
8. Academic, attendance, and audit history is append-preserving. Routine business actions do not delete or rewrite past records.
9. Foreign keys default to `ON DELETE RESTRICT`; lifecycle changes are modeled as state transitions. Cascading deletion is not the default for identity, academic, attendance, or audit history.
10. Database constraints protect integrity; server-side authorization and RLS protect access. Neither substitutes for the other.
11. Use UUIDv4 for proposed new domain-owned identifiers. Preserve existing INTEGER identifiers for legacy Organization, Branch, and Student rows.
12. Use `TIMESTAMPTZ` for event instants, `DATE` for academic/calendar dates, and local `TIME` values only for recurring wall-clock timetable slots interpreted using an explicit institutional timezone.

## 2. Schema ownership decision

### 2.1 Existing objects retained in public

The current `main` branch source models and migration chain show:

| Existing table | Existing key | Existing tenant relationship | G2 treatment |
|---|---|---|---|
| `public.organizations` | `id INTEGER PK` | Organization root | Preserve table and key |
| `public.branches` | `id INTEGER PK` | `organization_id INTEGER FK → organizations.id` | Preserve table and key |
| `public.students` | `id INTEGER PK` | `organization_id INTEGER FK; nullable `branch_id` | Preserve table and key; Branch remains optional |
| Existing attendance and biometric objects | Existing project keys | Existing Gate Attendance ownership | Retain; reconcile separately before adding any overlapping attendance table |
| Existing audit objects, including `audit.audit_events` where present in the reviewed branch | Existing audit key | Current audit schema is Organization/Branch oriented | Do not create a duplicate audit ledger; resolve global identity-event scope separately |

The current main branch migration tree contains the original Organization/Branch/Student migration and the biometric consent/face embedding migration. It does not contain a production identity or academic migration. A previous design note describing additional composite candidate keys is not a substitute for verifying the current database catalog.

### 2.2 New schema proposal

| Schema | Proposed ownership | Status |
|---|---|---|
| `public` | Existing Organization, Branch, Student, and legacy Gate Attendance compatibility surface | PRESERVE |
| `identity` | Global User, contact, Membership, Employee, Student identity link, Session | PROPOSED; Gate B blocks production |
| `academic` | Academic year/term, groups, enrollment, courses, timetable, lecture sessions, lecture attendance, academic results | PROPOSED; subject to physical-design approval |
| `security` | Permission definitions, RoleTemplates, combinations, approvals, RoleAssignments | PROPOSED; AUTH-OPEN-12 and formal approval remain open |
| `audit` | Existing audit ledger and approved append-only events | PRESERVE; scope extension requires separate audit review |
| `integration` | Durable notification outbox and provider delivery state | PROPOSED; provider secrets remain external |

### 2.3 T-006 compatibility ruling

The latest owner decision in the HUD-ACA-005 decision register is to keep the existing `public` compatibility baseline. Therefore:

- Production canonical foreign keys from new identity/academic tables target `public.organizations(id)`, `public.branches(organization_id,id)`, and `public.students(organization_id,id)`.
- Do not create production duplicates named `tenant.organizations` or `tenant.branches`.
- The `tenant.*` tables in the PR #41 disposable Bootstrap fixture remain a synthetic test harness only. They must not be copied as production ownership tables.
- The accepted REM-001 identity runtime fixture/ADR must be reconciled to these legacy `public` parent objects before any ORM/migration integration. G2 does not change the fixture or that branch.
- No production schema move or shadow-table synchronization is authorized.

This is the physical-design interpretation of T-006 and supersedes the earlier `tenant.*` parent-table location for the production MVP compatibility path. It does not invalidate the fixture's isolated test results.

## 3. Key and type strategy

| Data family | Proposed key/type |
|---|---|
| Existing Organization / Branch / Student | Preserve INTEGER primary keys |
| New User, Membership, Employee, StudentIdentityLink, Session | UUIDv4 stored as PostgreSQL UUID |
| New academic entities | UUIDv4 stored as PostgreSQL UUID |
| Permission / role definitions | Stable versioned identifiers; UUID for entity rows, text key for immutable permission key |
| Event timestamps | TIMESTAMPTZ |
| Academic-year / term boundaries | DATE |
| Recurring weekly timetable | SMALLINT weekday + TIME WITHOUT TIME ZONE + DATE validity window |
| Actual lecture occurrence | TIMESTAMPTZ scheduled/actual instants |
| Scores and points | NUMERIC(8,2), bounded by CHECK constraints |
| Counts / attempt / sequence | INTEGER or SMALLINT with positive/range checks |
| Session verifier and CSRF verifier | BYTEA digest only; raw secrets are never stored |
| Structured notification payload | JSONB only when versioned/schema-validated and free of raw credentials or unnecessary PII |

Do not infer a User, Student, Employee, Branch, or RoleAssignment identity from display names or client-supplied IDs. UUID format is not authorization.

## 4. Physical relationship diagram — legacy and identity

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ BRANCHES : contains
    ORGANIZATIONS ||--o{ STUDENTS : owns
    BRANCHES o|--o{ STUDENTS : optional_home_branch

    USERS ||--o{ USER_CONTACTS : owns
    USERS ||--o{ MEMBERSHIPS : holds
    ORGANIZATIONS ||--o{ MEMBERSHIPS : scopes
    BRANCHES o|--o{ MEMBERSHIPS : limits
    USERS ||--o{ EMPLOYEES : person
    ORGANIZATIONS ||--o{ EMPLOYEES : employs
    USERS ||--o{ STUDENT_IDENTITY_LINKS : links
    STUDENTS ||--o{ STUDENT_IDENTITY_LINKS : linked_record
    USERS ||--o{ IDENTITY_SESSIONS : opens
    MEMBERSHIPS o|--o{ IDENTITY_SESSIONS : selected_context
    MEMBERSHIPS ||--o{ ROLE_ASSIGNMENTS : receives
```

### 4.1 Identity relationship rules

- `User` is global and has no Organization or Branch foreign key.
- A person may have one User with both a Student link and an Employee record in the same Organization.
- Student and Employee records are not subtypes of User.
- Membership belongs to one User and one Organization, and has either Organization scope or one exact Branch scope.
- Membership is not academic enrollment.
- StudentIdentityLink proves which existing Student record is associated with a User; it does not create or replace the Student row.
- A Session belongs to one User and may select one Membership. A composite FK proves that the selected Membership belongs to that same User.
- A Session with `context_kind = none` has no selected Membership and no tenant authority. `platform` is not a tenant Membership and requires a distinct platform-authority path.
- Employee affiliation alone does not create a permission. Teaching requires an active teaching assignment and the relevant authorization.

## 5. Physical relationship diagram — academic structure and enrollment

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ ACADEMIC_YEARS : owns
    ACADEMIC_YEARS ||--o{ ACADEMIC_TERMS : contains
    ORGANIZATIONS ||--o{ STUDY_LEVELS : defines
    ORGANIZATIONS ||--o{ SPECIALIZATIONS : defines
    STUDY_LEVELS ||--o{ ACADEMIC_GROUPS : classifies
    SPECIALIZATIONS ||--o{ ACADEMIC_GROUPS : organizes
    STUDENTS ||--o{ STUDENT_TERM_ENROLLMENTS : enrolls
    ACADEMIC_TERMS ||--o{ STUDENT_TERM_ENROLLMENTS : places_in
    ACADEMIC_GROUPS ||--o{ STUDENT_TERM_ENROLLMENTS : group_context

    ORGANIZATIONS ||--o{ COURSES : defines
    COURSES ||--o{ COURSE_OFFERINGS : offered_as
    ACADEMIC_TERMS ||--o{ COURSE_OFFERINGS : term
    STUDY_LEVELS ||--o{ COURSE_OFFERINGS : level
    COURSE_OFFERINGS ||--o{ COURSE_OFFERING_GROUPS : available_to
    ACADEMIC_GROUPS ||--o{ COURSE_OFFERING_GROUPS : eligible_group
    STUDENT_TERM_ENROLLMENTS ||--o{ STUDENT_COURSE_ENROLLMENTS : course_context
    COURSE_OFFERINGS ||--o{ STUDENT_COURSE_ENROLLMENTS : registered_for
    STUDENT_COURSE_ENROLLMENTS ||--o{ STUDENT_COURSE_ATTEMPTS : attempts
    STUDENT_COURSE_ATTEMPTS ||--o{ COURSE_RESULTS : receives
    STUDENTS ||--o{ STUDENT_PROGRESSION_DECISIONS : progression_history
    STUDENTS ||--o{ ACADEMIC_YEAR_FREEZES : requests
    ACADEMIC_YEARS ||--o{ ACADEMIC_YEAR_FREEZES : freezes
    ACADEMIC_YEAR_FREEZES ||--o{ FREEZE_TERM_CONTEXTS : snapshots
    ACADEMIC_YEAR_FREEZES ||--o{ FREEZE_COURSE_CONTEXTS : snapshots
```

### 5.1 Academic ownership and placement rules

- AcademicYear and AcademicTerm belong to an Organization.
- Each AcademicTerm belongs to one AcademicYear. Term dates must be inside the containing academic year's date range.
- StudyLevel and Specialization are Organization-scoped catalogues.
- AcademicGroup is a stable cohort/group identity formed from Organization + StudyLevel + Specialization + cohort/context. It is not owned by an AcademicTerm.
- StudentTermEnrollment is the authoritative dated placement of a Student into an AcademicTerm and AcademicGroup.
- A group transfer ends the previous effective enrollment period and creates a new period. Do not overwrite the old group assignment.
- A Student's optional home Branch does not imply academic group membership or Membership access.
- CourseOffering represents one Course offered in one AcademicTerm for one StudyLevel. Groups eligible for the offering are linked through CourseOfferingGroup.
- StudentCourseEnrollment references the relevant StudentTermEnrollment and an eligible CourseOfferingGroup context. It is not a substitute for StudentTermEnrollment.
- Course withdrawal changes only that course enrollment. It does not freeze the academic year.
- Each repeat creates a new StudentCourseAttempt with a new attempt number. Prior attempts and results are retained.
- OutstandingCourse is a derived view/projection from required courses and passing attempts; it is not a second source of truth.
- StudentProgressionDecision is an auditable administrative decision. CourseRegistrationEligibility is a separate calculated rule outcome; a promotion decision does not bypass outstanding-course requirements.
- AcademicYearFreeze applies to the entire academic year and its term/course participation. It preserves prior context in normalized child rows.
- Resumption restores the exact prior course/group context. If any component is no longer available, the state becomes `resolution_required`; no silent reassignment or fabricated attendance is permitted.

## 6. Physical relationship diagram — timetable, rooms, actual lectures and attendance

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ ROOMS : owns
    BRANCHES ||--o{ ROOMS : contains
    ACADEMIC_TERMS ||--o{ SCHEDULE_PLANS : bounds
    BRANCHES ||--o{ SCHEDULE_PLANS : schedules_at
    SCHEDULE_PLANS ||--o{ SCHEDULE_SLOTS : contains
    SCHEDULE_SLOTS ||--o{ SLOT_COURSE_OFFERINGS : covers
    COURSE_OFFERINGS ||--o{ SLOT_COURSE_OFFERINGS : scheduled
    SCHEDULE_SLOTS ||--o{ SLOT_GROUPS : includes
    ACADEMIC_GROUPS ||--o{ SLOT_GROUPS : scheduled
    EMPLOYEES ||--o{ SCHEDULE_SLOTS : responsible_doctor
    ROOMS ||--o{ SCHEDULE_SLOTS : reserved
    SCHEDULE_SLOTS ||--o{ LECTURE_SESSIONS : generates
    LECTURE_SESSIONS ||--o{ LECTURE_SESSION_OFFERINGS : covers
    COURSE_OFFERINGS ||--o{ LECTURE_SESSION_OFFERINGS : taught
    LECTURE_SESSIONS ||--o{ LECTURE_ATTENDANCE : attendance
    STUDENTS ||--o{ LECTURE_ATTENDANCE : attends
    LECTURE_ATTENDANCE ||--o{ ATTENDANCE_COURSE_CONTEXTS : contextualized
    STUDENT_COURSE_ENROLLMENTS ||--o{ ATTENDANCE_COURSE_CONTEXTS : course_context
    ATTENDANCE_COURSE_CONTEXTS ||--o{ LECTURE_ATTENDANCE_SCORES : scored
```

### 6.1 Scheduling and shared lecture rules

- Each Room belongs to exactly one Organization and one Branch.
- Room code is unique within the Branch; capacity must be a positive integer.
- A Room in inactive or maintenance state cannot be reserved.
- Each recurring ScheduleSlot has one responsible Doctor/Employee and one Room in the MVP.
- A slot may link several CourseOfferings and AcademicGroups for one actual shared teaching session.
- All CourseOfferings attached to one shared session must have the same StudyLevel. Validate this within the scheduling transaction; a simple independent FK cannot enforce the cross-row condition.
- Room capacity is checked against distinct expected Students, not the sum of linked course rosters.
- Weekly slots use half-open intervals [start,end), so exact adjacency is allowed.
- Time comparisons use the Organization's IANA timezone, with an explicitly approved Branch override only where configured.
- Conflicts for Doctor, Room, Group, and Student are hard blockers. There is no administrative override path.
- Concurrent plan publication must repeat all conflict/capacity checks inside a transaction under a common scheduling lock strategy.
- A published schedule plan records the preparer and a separate approving actor. The preparer cannot approve/publish the same plan.
- A postponed occurrence remains recorded as cancelled with a reason and is linked to its replacement occurrence.
- LectureSession is the actual occurrence, not the recurring timetable definition. Store its scheduled instants and status so later timetable edits do not rewrite history.

### 6.2 One attendance event for one actual shared lecture

- `UNIQUE (organization_id, lecture_session_id, student_id)` is the core attendance uniqueness rule.
- A student attending a shared LectureSession creates one LectureAttendance row, even when that session covers multiple CourseOfferings.
- AttendanceCourseContext records the student's eligible course-enrollment context for each linked offering.
- Course-specific attendance points are stored in AttendanceScore snapshots for each relevant context; do not duplicate the attendance event.
- Present/late scoring follows the instructor's versioned policy. At the MVP boundary, arrival at or before scheduled start + 30 minutes is present; arrival after that threshold is late.
- Absence is not finalized before the actual LectureSession ends or is explicitly closed by an authorized workflow.
- A missed institution exit record is never assigned a guessed checkout time. Existing Gate Attendance policy remains authoritative for general campus entry/exit.

## 7. Calendar, timezone and local timetable representation

Use a one-to-one Organization calendar settings relation rather than placing unreviewed calendar columns directly on the legacy Organization table:

- `academic.organization_calendar_settings`: one row per Organization, IANA timezone name, week-start convention, and calendar policy version.
- `academic.branch_calendar_overrides`: optional explicit Branch override with effective dates and the exact override fields approved by the Organization's policy.
- An absent Branch override means inherit the Organization setting; it does not mean infer timezone from a browser, server, or user location.
- AcademicYear and AcademicTerm use `DATE` for institutional calendar boundaries.
- Recurring weekly ScheduleSlot uses local time-of-day and weekday, evaluated in the effective Organization/Branch timezone.
- Actual LectureSession uses resolved `TIMESTAMPTZ` instants. DST gaps/overlaps must be resolved by a documented calendar policy at occurrence generation; never silently shift an event.

## 8. Physical relationship diagram — notification and authorization boundaries

```mermaid
erDiagram
    USERS ||--o{ NOTIFICATION_OUTBOX : recipient
    ORGANIZATIONS ||--o{ NOTIFICATION_OUTBOX : tenant_scope
    PERMISSIONS ||--o{ ROLE_TEMPLATE_PERMISSIONS : catalogue
    ROLE_TEMPLATES ||--o{ ROLE_TEMPLATE_PERMISSIONS : grants
    ROLE_TEMPLATES ||--o{ ROLE_COMBINATION_MEMBERS : member
    ROLE_POLICY_VERSIONS ||--o{ ROLE_COMBINATIONS : versions
    ROLE_COMBINATIONS ||--o{ ROLE_COMBINATION_MEMBERS : contains
    ROLE_COMBINATIONS ||--o{ ROLE_COMBINATION_APPROVALS : approved_by
    MEMBERSHIPS ||--o{ ROLE_ASSIGNMENTS : assigned
    ROLE_TEMPLATES ||--o{ ROLE_ASSIGNMENTS : uses
    ROLE_ASSIGNMENTS ||--o{ ROLE_ASSIGNMENT_EVENTS : history
```

### 8.1 RBAC is not activated by this ERD

The security table family is a candidate only:

- Permission definitions are immutable/versioned.
- RoleTemplates are immutable after publication.
- A RoleAssignment attaches to one specific Membership and a reviewed RoleTemplate version.
- Role combinations must match an exact published allowlist for the Membership's scope and Organization.
- A Branch Membership never widens to Organization or Platform scope.
- Permissions are not unioned across different Memberships.
- Platform Administrator is a separate authority domain, never an ordinary tenant RoleTemplate.
- The real published role-combination allowlist remains empty. Candidate roles in HUD-SEC-02/03 are not effective grants.
- AUTH-OPEN-12, institution-specific appointment/approval, Security review, and formal grant activation remain open. Every protected operation must fail closed until these conditions are met.

### 8.2 Notification outbox boundary

- Domain changes requiring notification insert a durable outbox row in the same database transaction.
- Email and WhatsApp delivery occurs after commit through separate provider adapters.
- Delivery retries, dead-letter/terminal outcomes, idempotency, and provider correlation are recorded independently.
- Provider failure does not roll back attendance, enrollment, grading, or Membership transitions.
- Do not store provider API secrets, OTPs, session secrets, face images, embeddings, or unredacted credential material in the outbox payload.
- JSONB payloads are versioned and schema-validated; they are not an unrestricted substitute for domain columns.

## 9. Core physical constraints and indexes

### 9.1 Legacy candidate keys required by new composite references

The current main-branch model/migration inspection confirms global INTEGER primary keys but does not show the required composite unique candidate keys in the current two-revision migration chain. Before a composite FK can be added, the target relation needs an exact unique key on the referenced columns.

Candidate additive constraints for review:

```sql
-- DESIGN ONLY — DO NOT EXECUTE
ALTER TABLE public.branches
  ADD CONSTRAINT uq_branches_organization_id_id
  UNIQUE (organization_id, id);

ALTER TABLE public.students
  ADD CONSTRAINT uq_students_organization_id_id
  UNIQUE (organization_id, id);
```

These keys do not re-key the legacy tables. They make the Organization/Branch and Organization/Student pairing referenceable by composite FKs. They are not authorized migrations.

Required preflight before approval:

- verify there are no Organization or Branch ownership inconsistencies;
- identify any Student whose non-null Branch belongs to a different Organization;
- confirm all existing FKs are validated;
- verify the proposed candidate key names do not duplicate an existing equivalent constraint;
- assess index build/lock behavior against the approved dataset and maintenance window.

A composite Branch FK may then be proposed for Memberships, Rooms, and other Branch-owned rows. For Student home-Branch consistency, the current optional value remains nullable; no automatic Branch assignment is permitted. Any added composite Student-to-Branch integrity FK must be preceded by a read-only data preflight and an approved remediation plan for mismatches.

### 9.2 Identity constraints

- User: immutable UUID primary key; controlled account state and positive credential version.
- UserContact: globally unique canonical contact across verified, non-retired rows; at most one primary verified contact per User/channel; verified state iff verified timestamp is present; primary implies verified and not retired.
- Membership: scope is `organization` or `branch`; Organization scope requires null Branch; Branch scope requires Branch; same-Organization composite FK; scope ownership is immutable.
- Membership states: `pending`, `active`, `suspended`, `ended`. Only active may authorize; pending/active/suspended reserve their current scope; ended is terminal and has `ended_at`.
- Current uniqueness: one current Organization Membership per User/Organization and one current Branch Membership per User/Organization/Branch, where current means `ended_at IS NULL`. Organization and Branch memberships may coexist.
- Session: composite User/Membership FK; exactly one of `none`, `tenant_membership`, or `platform`; Session secret and CSRF stored as 32-byte digests; positive credential and secret versions; context version non-negative; valid expiry ordering; revocation metadata both null or both non-null.
- Do not add a second `session_state` column; the canonical revocation representation is `revoked_at + revocation_reason`.

### 9.3 Academic constraints

- Every tenant-owned academic entity has `organization_id INTEGER NOT NULL`.
- Composite FKs carry Organization scope on references to Students, Branches, AcademicYears, Terms, Groups, Offerings, Rooms, and Employee records wherever both sides are tenant-owned.
- AcademicYear code is unique per Organization; AcademicTerm code/sequence is unique within its AcademicYear.
- AcademicTerm dates must fall within its AcademicYear; the cross-row check is enforced in the application transaction or by a reviewed trigger, not by a plain CHECK.
- AcademicGroup uniqueness is based on Organization + StudyLevel + Specialization + cohort/context; it has no AcademicTerm foreign key.
- StudentTermEnrollment has an effective interval with `effective_to > effective_from` when closed; at most one current placement per Student/Term. Historical intervals are preserved.
- Prevent overlapping effective enrollment intervals transactionally using a Student/Term serialization strategy. A PostgreSQL exclusion constraint is a possible future implementation only if extension/lock requirements are approved.
- StudentCourseEnrollment must reference a StudentTermEnrollment and a CourseOfferingGroup that agree on Organization, AcademicTerm and AcademicGroup.
- Attempt number is positive and unique per StudentCourseEnrollment. Attempts are append-only.
- CourseResult values are bounded, immutable after posting, and associated with one attempt; corrections use a new revision/event, not silent overwrite.
- Room capacity > 0; room code unique within Branch; Room Branch and Organization must match.
- ScheduleSlot start < end; all recurring conflict rules are evaluated as half-open ranges.
- LectureSession generated occurrence is unique for one slot and scheduled start instant.
- LectureAttendance is unique by Organization + LectureSession + Student.
- AttendanceCourseContext and AttendanceScore preserve course-specific context without duplicating a shared attendance event.
- Notification outbox idempotency key is unique within its defined tenant/event boundary.

## 10. Tenant isolation and security boundary

Every tenant-owned business table in `academic`, and every tenant-scoped object in `identity`/`security`/`integration`, must have an explicit row access boundary.

Design requirements:

1. Tenant request requires a verified authenticated User and one active server-resolved Membership context.
2. Account-only context and `context_kind = none` grant no tenant access.
3. Membership scope must match the target Organization/Branch exactly, subject to the approved operation-specific permission.
4. Caller-supplied User, Membership, Organization, Branch, actor, role, or permission IDs are untrusted.
5. Runtime authorization is server-side and deny-by-default; role labels do not grant rights.
6. RLS is required for approved tenant-scoped relations where direct application table privileges exist. Enable/Force policy decisions, SELECT vs write policies, and every INSERT/UPDATE `WITH CHECK` must be reviewed table-by-table.
7. Missing or invalid context denies access. The application runtime role is not table owner, SUPERUSER, or BYPASSRLS.
8. Set any transaction context only after trusted authentication and Membership resolution, within the same transaction used for protected SQL. Pooled connections must not retain session-global tenant context.
9. Custom PostgreSQL GUC values are not cryptographic identity evidence; parameterized SQL, minimal grants, restricted network access, and a separately reviewed trusted-bootstrap boundary remain mandatory.
10. Identity Gate B is still OPEN / BLOCKED. Synthetic PR #41 tests do not prove production RLS for all legacy `public` and proposed `academic` tables.

No RLS policy, database role, or grant is created by this document.

## 11. Audit and history boundary

- Preserve the existing audit schema and ledger; do not create a competing audit event store.
- Audit events must include server-derived actor, Organization/Branch scope where relevant, action, target reference, timestamp, reason/correlation reference, and allowlisted metadata.
- Never store passwords, raw session/CSRF/verification tokens, face images, embeddings, or provider secrets in audit metadata.
- Identity-level events can be global and may have no Organization. The currently reviewed audit table shape is Organization-oriented; this mismatch must be resolved through a separate audit physical-design review before global identity lifecycle becomes production-operational.
- Academic lifecycle events (group transfer, withdrawal, freeze/resumption, grade posting/correction, timetable publication/postponement) must be immutable/auditable. Domain history tables remain the authoritative academic record where applicable.
- Audit writes for security-sensitive state transitions must be atomic with the state change where the operation's contract requires it. If mandatory audit persistence fails, the state transition must roll back.

## 12. Explicitly deferred physical objects and policy decisions

The following are intentionally excluded from the G2 approval boundary:

- `auth.password_credentials`, MFA factors/recovery secrets, verification challenges, invitation secrets and contact-release workflows pending their dedicated AUTH-OPEN decisions.
- Production use of `identity.sessions`, bootstrap functions, trusted request capabilities, cookies, CSRF, Origin/proxy trust, rotation, cleanup policy and rate-limit infrastructure until Gate B review.
- Effective role/permission catalogue, published RoleTemplates, exact combination allowlist, delegations, and platform administration.
- New global audit-ledger structure or scope changes.
- AI biometric storage/retention, gate-camera device policy, and any duplicate Gate Attendance model.
- Final database schema owner roles, grants, RLS policies, migration deployment principal, backup credentials, and operational runbooks.
- Automatic timetable recurrence generation, concurrency implementation, notification provider delivery, and all production-specific secrets.

## 13. Review status

| Review item | Result |
|---|---|
| Logical-to-physical mapping | REVIEWED — key domains and boundaries represented |
| Legacy `public` compatibility | REVIEWED — no shadow Organization/Branch/Student tables |
| Identity/session shape | REVIEWED as proposal; Gate B remains open |
| Academic enrollment/history | REVIEWED as proposal |
| Shared lecture attendance uniqueness | REVIEWED as proposal |
| RBAC and notification boundaries | REVIEWED as non-operational proposals |
| Composite key/data preflight | OPEN — current main migration chain lacks the required exact candidate keys |
| Audit global-event compatibility | OPEN — separate audit design needed |
| ORM / migration / DDL approval | NOT GRANTED |
| Production security/operations approval | NOT GRANTED |

**G2 ERD: APPROVED BY THE PROJECT OWNER on 2026-12-19 through the explicit approval in this conversation and PR #44. This accepts the physical design baseline only; it does not authorize DDL, ORM, Alembic migrations, grants, RLS, or production deployment. No database object has been created or modified.**
