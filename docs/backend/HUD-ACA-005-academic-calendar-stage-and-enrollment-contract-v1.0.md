# HUD-ACA-005 — Academic Calendar, Stage, Enrolment and Lecture Domain Contract

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Work item | HUD-ACA-005 |
| Version | 1.0 |
| Status | APPROVED — design baseline for migration planning; implementation and database changes are not authorized by this approval |
| Date | 2026-12-25 |
| Repository branch reviewed | feature/hudoorak-admin-dashboard-auth |
| Product/UI baseline | HUD-03.2 and HUD-03.9 |
| Backend traceability baseline | HUD-BE-01, especially REQ-026, REQ-027 and REQ-031 |
| Related biometric contract | HUD-BIO-ATT-001 |
| Architecture constraint | Modular Monolith; FastAPI remains authoritative for validation and authorization |

## 1. Purpose

This contract adapts the accepted Hudoorak academic-structure and timetable design to the academic model required by the first institutional pilot. It defines the target relationships among:

- Academic years and stage-specific semesters.
- Department-level academic stages and specialization-specific study levels.
- Academic groups and student term enrolments.
- Course offerings and eligible groups.
- Actual lecture sessions, shared teaching, and lecture attendance.
- Calendar administration, authorization, history, and migration safeguards.

The goal is to let an authorized academic-affairs administrator configure each new academic year and its dates through the application. A new year must not require a code change.

This is a data/domain contract. It does not claim that the Figma screens, backend APIs, database migrations, or automatic biometric attendance have been updated or implemented.

## 2. Source documents and precedence

This contract is based on the repository's existing accepted and draft artefacts:

1. **HUD-03.9 — Academic Structure, Courses and Scheduling Screens**: accepted desktop UI baseline for academic structure, courses, timetable planning, and doctor schedule.
2. **HUD-03.2 — Screen Inventory and Navigation Sitemap**: institution-scoped navigation and server-authoritative authorization.
3. **HUD-BE-01 — Screen-to-Interface Traceability**: canonical requirement traceability. REQ-026 covers academic structure and academic years/terms; REQ-027 covers courses and assignments; REQ-031 covers timetable sessions and conflicts.
4. **HUD-03.18 — Roles, Permission Matrix and Delegation Screens**: role labels and job titles do not grant permissions; the permission matrix remains Draft.
5. **HUD-BIO-ATT-001 — Biometric Lecture Attendance Contract**: a shared lecture is one actual session and a student must not receive duplicate attendance because several offerings are linked to that session.
6. Current branch source reviewed: backend/models/academic.py, backend/models/courses.py, backend/modules/dashboard/academic_admin_api.py, backend/modules/dashboard/course_admin_api.py, backend/modules/courses/enrollment_sync.py, and backend/modules/biometric_attendance.

Where this contract proposes a new domain relationship, it does not renumber or replace any canonical HUD-FR requirement. Exact HTTP methods, paths, payload schemas, and response codes remain a later OpenAPI/Phase 2 task under HUD-BE-01.

## 3. Pilot academic structure

The pilot structure supplied by the product owner is:

- Institution: جامعة أمدرمان الإسلامية.
- Branch: الثورة العرضة.
- Faculty: التنمية البشرية.
- Department: الحاسوب.
- Specializations:
  1. تقنية المعلومات.
  2. نظم المعلومات.
  3. تجارة إلكترونية.

Each specialization has three study levels. The levels in the three specializations map to the same three department-level academic stages:

| Stage | Department-level stage | Specialization-specific levels |
|---|---|---|
| 1 | السنة الأولى | المستوى الأول في التخصصات الثلاثة |
| 2 | السنة الثانية | المستوى الثاني في التخصصات الثلاثة |
| 3 | السنة الثالثة | المستوى الثالث في التخصصات الثلاثة |

There is one shared AcademicYear for the three stages. Each stage has two terms in the pilot. The two term records for a stage are shared by all specializations mapped to that stage. Do not create a separate copy of the semester for each specialization.

## 4. Decision register

### 4.1 Product-owner decisions already supplied

| ID | Decision | State |
|---|---|---|
| PO-ACA-01 | One academic year is shared by the three stages in this pilot. | CONFIRMED |
| PO-ACA-02 | The three specializations each contain levels one, two, and three. | CONFIRMED |
| PO-ACA-03 | Each stage has two semesters in the pilot. | CONFIRMED |
| PO-ACA-04 | Specializations mapped to the same stage share that stage's two semester dates. | CONFIRMED |
| PO-ACA-05 | Academic-affairs administration must manage years, stage terms, and dates in the UI without developer intervention. | CONFIRMED |
| PO-ACA-06 | The proposed 2026–2027 dates are demonstration data only, not official university dates. | CONFIRMED |

### 4.2 Engineering decisions approved by the product owner

The product owner approved the following engineering defaults on 2026-12-25. These decisions define the v1.0 design baseline. They authorize documentation and migration planning only; they do not authorize schema changes, application changes, database writes, or production rollout.

| ID | Approved rule | Reason |
|---|---|---|
| ENG-ACA-01 | AcademicStage definitions are stable department-level entities reused by successive AcademicYears. | A stage such as السنة الأولى is not recreated every year. Only its yearly term records and dates change. |
| ENG-ACA-02 | A StudyLevel belongs to one specialization and maps to exactly one AcademicStage. | This maps each specialization's المستوى الأول/الثاني/الثالث to the shared stage. |
| ENG-ACA-03 | A LectureSession may serve offerings from different stages when they belong to the same AcademicYear, branch, and organization, and each linked term period covers the session time. Server-side eligibility and conflict validation is mandatory. | This supports genuine shared lectures without duplicating the actual session. |
| ENG-ACA-04 | A student's progression or specialization change becomes effective through a new term enrolment in the target term; previous term enrolments and attendance are retained. | Student is not assigned one permanently mutable level on the Student row. |
| ENG-ACA-05 | Planned calendars are editable. Ordinary edits to active calendars are blocked; exceptional active-calendar corrections require separate authorization, reason, impact validation, and audit. Frozen/completed calendars are immutable. | Prevents silent changes to historical and current attendance context. |
| ENG-ACA-06 | `academic.calendar.manage` is the approved candidate granular permission key, institution-scoped. It must be added to the formal permission catalogue and role matrix before assignment; no role receives it implicitly from its job title. | Separates calendar administration from general academic-structure management. |

## 5. Target domain model

### 5.1 AcademicYear — السنة الأكاديمية

Retain the existing organization-scoped AcademicYear concept. It represents the institution-wide academic-year window, for example 2026–2027.

It contains:
- Code and display name.
- Inclusive start and end dates.
- Lifecycle status: planned, active, frozen, completed.

The AcademicYear is not duplicated per specialization or per stage. In this pilot, all three stages refer to the same AcademicYear.

Proposed invariants:
- End date must be later than start date.
- All stage terms must fall inside the AcademicYear.
- There must be at most one active AcademicYear per institution under this pilot calendar model.
- A frozen or completed year is read-only.
- Academic years for the same institution must not overlap under this single-calendar model. Supporting concurrent calendars would require a separate calendar-scope decision.

### 5.2 AcademicStage — المرحلة الدراسية

Add a new department-scoped entity named AcademicStage.

It represents the stable academic progression stage:
- Stage 1: السنة الأولى.
- Stage 2: السنة الثانية.
- Stage 3: السنة الثالثة.

It is not an academic year and is not a semester. It is reused by later AcademicYears.

Proposed fields:
- id
- organization_id
- department_id
- code
- name
- sequence_no
- status
- created_at / updated_at

Proposed constraints:
- Unique code within organization and department.
- Unique sequence number within organization and department.
- Composite uniqueness for organization, department, and stage id so dependent records can use scoped foreign keys.
- Status is active or inactive.
- Deactivation must not delete or invalidate historical terms, groups, courses, or attendance.

### 5.3 StudyLevel — المستوى الدراسي داخل التخصص

Keep StudyLevel as a specialization-specific level, but add its mapping to AcademicStage.

For strict department consistency, the target row should carry the owning department_id as a derived, non-user-editable scope key, in addition to specialization_id and academic_stage_id. The service derives it from the selected specialization.

The target relationship is:
- One Specialization has one StudyLevel mapped to each applicable AcademicStage in this pilot.
- One AcademicStage is shared by the three specializations in the same department.
- A StudyLevel must map to a stage belonging to the same department as its specialization.

Proposed constraints:
- Unique (organization_id, specialization_id, academic_stage_id) for the pilot's one-level-per-stage mapping.
- Composite foreign keys must ensure the specialization and stage share the same department.
- Once referenced by a group, offering, enrolment, or attendance history, the stage mapping must not be silently reassigned. Structural changes use a new level/program version or a controlled future structure-versioning design.

The existing sequence_no remains the order within the specialization. For this pilot it must agree with the mapped stage sequence (1, 2, or 3).

### 5.4 AcademicTerm — السمستر داخل المرحلة والسنة

Extend AcademicTerm so each term belongs to both:
- One AcademicYear.
- One AcademicStage.

Target fields include:
- id, organization_id
- academic_year_id
- academic_stage_id
- code, name
- sequence_no
- starts_on, ends_on
- status
- timestamps

The existing uniqueness rule on (academic_year_id, code) is insufficient after terms become stage-specific. Replace it with uniqueness scoped to the year and stage, such as:
- Unique (organization_id, academic_year_id, academic_stage_id, code).
- Composite unique key for (organization_id, id, academic_year_id, academic_stage_id), to support consistency foreign keys.

Rules:
1. The term's start and end dates are inclusive.
2. The term must be fully inside its AcademicYear.
3. Terms within the same stage and year must not overlap.
4. Terms from different stages may overlap; their calendars are intentionally independent.
5. The schema must not hard-code the number two as a permanent global limit. The pilot activation policy requires two configured terms per stage; future programs may configure a different count without changing code.
6. Specializations mapped to the same stage select the same AcademicTerm records. They do not create duplicate semester rows.
7. A term's stage and year are immutable after dependent course offerings, enrolments, sessions, or attendance exist.

### 5.5 AcademicGroup — المجموعة الدراسية

Retain AcademicGroup as a branch-scoped cohort for a specific AcademicYear, specialization, and StudyLevel.

Add academic_stage_id as a derived scope key copied from the selected StudyLevel. The user must not be able to choose an inconsistent stage independently.

A group therefore represents:
- One branch.
- One AcademicYear.
- One specialization.
- One StudyLevel.
- The AcademicStage mapped to that StudyLevel.

One AcademicGroup may be used by both terms of its stage during the same AcademicYear. Do not create a second group solely because the semester changes.

Proposed constraints:
- Composite FK from (organization, specialization, academic_stage, study_level) to the matching StudyLevel.
- Composite unique key containing organization, branch, year, stage and group id for StudentTermEnrollment consistency.
- Existing unique group-code scope is retained and expanded to include academic_stage_id if needed.
- A group's year, specialization, level and stage are immutable once enrolments or attendance history reference it.

### 5.6 Student and StudentTermEnrollment — الطالب والتسجيل الفصلي

Keep Student as the identity/demographic student record. Do not add a single permanently authoritative specialization, stage, or study level to Student; those facts change over time.

StudentTermEnrollment remains the authoritative record of one student's registration for one term and one group.

For declarative consistency, add academic_year_id and academic_stage_id to the enrolment as derived scope keys. They are populated from the selected term and must not be independently editable.

Composite relationship rules:
- The enrolment's (organization, term, year, stage) must identify one AcademicTerm.
- The enrolment's (organization, branch, group, year, stage) must identify one AcademicGroup.
- Therefore the term and group must belong to the same year and stage.
- The Student must belong to the same organization and branch.
- Retain the uniqueness rule preventing duplicate enrolment for the same student and term.

Progression and specialization changes:
- Moving from one semester to the next creates a new StudentTermEnrollment for the target term. It does not overwrite the previous term's group or level.
- Moving from the third stage of one year to the first term of the next stage/year creates a new term enrolment and leaves all earlier records intact.
- A specialization change is effective in a target term and creates a new term enrolment using the destination specialization's group. Previous term enrolments remain unchanged.
- Where the institution needs to record the academic decision (promotion, repetition, specialization change, reinstatement), add an append-only StudentAcademicTransitionEvent referencing the previous and target enrolments, transition type, reason, actor, and timestamp. The event must not replace the enrolment records themselves.
- Mid-term group transfers remain a separate controlled operation. Before enabling them, the transfer service must retire the old course-enrolment links and synchronize the new group without deleting prior attendance or audit history. The current implementation must be checked for this behavior before the feature is considered complete.

The existing StudentEnrollmentStatusEvent is useful for suspension, resumption, and group-transfer history. It is not by itself a complete academic promotion/specialization-transition record.

### 5.7 Course catalogue and CourseOffering — دليل المقررات وطرح المقرر

Keep the current separation:
- Course: institution-level catalogue entry owned by a department.
- CourseOffering: one term-specific delivery of a catalogue course to a specialization and study level, within a branch.

Add academic_year_id and academic_stage_id to CourseOffering as derived consistency keys. The term and level must independently agree with those values.

A CourseOffering must satisfy:
- Its AcademicTerm belongs to its stated year and stage.
- Its StudyLevel belongs to its stated specialization and stage.
- The Course's department equals the Specialization's department.
- The branch, organization, and status are valid.
- One course is not duplicated in the same branch, term, specialization, and level.

### 5.8 CourseOfferingGroup and StudentCourseEnrollment

CourseOfferingGroup remains the authoritative relation between a course offering and a group allowed to study it.

The relation must prove that both sides match on:
- organization and branch;
- AcademicYear and AcademicStage;
- specialization and StudyLevel;
- AcademicTerm (through the offering).

The link must carry these parent-derived scope columns to support composite foreign keys: academic_year_id, academic_stage_id, specialization_id, and study_level_id, in addition to its current organization, branch, term, offering, and group identifiers. Such columns are populated by the service, not supplied as independent user decisions. Composite foreign keys must bind the tuple to both the selected CourseOffering and AcademicGroup.

StudentCourseEnrollment remains a historical link between a StudentTermEnrollment and an eligible CourseOfferingGroup. Preserve the current design principle:
- enrolment must be active;
- the group must be linked to the offering;
- term, organization and branch must match;
- syncing course enrolments must be idempotent;
- transferring a student must not leave old offerings incorrectly active.

### 5.9 LectureSession, LectureSessionOffering and LectureAttendance

#### LectureSession

The current model gives LectureSession one mandatory academic_term_id. That prevents one actual lecture session from being linked to offerings in different stages when their term periods overlap.

Under proposed ENG-ACA-03, make the actual session belong to:
- organization;
- branch;
- AcademicYear;
- title, starts_at, ends_at;
- instructor, room and lifecycle status.

It must not have one mandatory AcademicTerm as its only term identity. A shared session can serve multiple term-specific offerings from different stages within the same AcademicYear.

Recommended lifecycle:
- draft: created but not ready for attendance;
- scheduled: at least one valid offering is attached and conflict checks pass;
- completed;
- cancelled.

A session cannot become scheduled or accept attendance without at least one valid offering. Cancellation must retain its reason/actor/time according to the accepted audit requirements and must not create absences.

#### LectureSessionOffering

Keep this as the bridge between one actual LectureSession and one or more CourseOfferings.

Each bridge row identifies the specific offering and its AcademicTerm. Its target scope columns are organization_id, branch_id, academic_year_id, academic_stage_id, academic_term_id, lecture_session_id, and course_offering_id. It must ensure:
- the session and offering belong to the same organization, branch, and AcademicYear;
- the offering's term/stage are retained on the link;
- different stages can be linked to one session;
- the session time is inside the date range of every linked term;
- an offering cannot be attached twice to the same session.

A session that serves several courses in one stage, or several stages, remains one actual session.

#### LectureAttendance

Retain one attendance fact per student term enrolment and actual lecture session. Keep academic_term_id and add academic_year_id and academic_stage_id as derived consistency keys from that student's StudentTermEnrollment. These values must not be supplied independently by the client. The student's term/year/stage are not taken from a single term stored on LectureSession.

The target foreign keys should therefore:
- scope the session by organization, branch, and AcademicYear;
- scope the enrolment by organization, branch, AcademicYear, AcademicStage, AcademicTerm, and enrolment id;
- retain unique (organization, branch, lecture_session_id, student_term_enrollment_id).

Manual and biometric attendance must use the same eligibility rule: the student must have an active term enrolment and an active StudentCourseEnrollment for at least one offering linked to the actual session.

One student does not receive another attendance record merely because the same session contains several of their eligible offerings. The existing biometric contract's fail-closed, consent, provenance, and no-raw-frame-persistence rules remain unchanged.

### 5.10 Shared lecture scheduling and conflicts

Server-side checks remain authoritative. The timetable workflow must check:
- instructor overlap;
- room overlap and room/branch availability;
- student-group overlap for every group made eligible by the attached offerings;
- session date/time against every linked term;
- offering/group specialization, level, year and stage consistency;
- the institution's approved room-capacity rule.

The current create-session path checks instructor and room overlap. Group-overlap and multi-stage term-window checks must be added to the target workflow; the UI warning is not a substitute for server validation.


### 5.11 Logical ERD

The following diagram is the target logical relationship map. It describes the intended domain; it is not the current database schema.

```mermaid
erDiagram
    DEPARTMENT ||--o{ ACADEMIC_STAGE : defines
    DEPARTMENT ||--o{ SPECIALIZATION : contains
    SPECIALIZATION ||--o{ STUDY_LEVEL : has
    ACADEMIC_STAGE ||--o{ STUDY_LEVEL : maps
    ACADEMIC_YEAR ||--o{ ACADEMIC_TERM : contains
    ACADEMIC_STAGE ||--o{ ACADEMIC_TERM : schedules
    ACADEMIC_YEAR ||--o{ ACADEMIC_GROUP : organizes
    SPECIALIZATION ||--o{ ACADEMIC_GROUP : classifies
    STUDY_LEVEL ||--o{ ACADEMIC_GROUP : defines
    STUDENT ||--o{ STUDENT_TERM_ENROLLMENT : registers
    ACADEMIC_TERM ||--o{ STUDENT_TERM_ENROLLMENT : term
    ACADEMIC_GROUP ||--o{ STUDENT_TERM_ENROLLMENT : group
    COURSE ||--o{ COURSE_OFFERING : delivered_as
    ACADEMIC_TERM ||--o{ COURSE_OFFERING : term
    STUDY_LEVEL ||--o{ COURSE_OFFERING : level
    COURSE_OFFERING ||--o{ COURSE_OFFERING_GROUP : eligible_for
    ACADEMIC_GROUP ||--o{ COURSE_OFFERING_GROUP : eligible_group
    STUDENT_TERM_ENROLLMENT ||--o{ STUDENT_COURSE_ENROLLMENT : has
    COURSE_OFFERING ||--o{ STUDENT_COURSE_ENROLLMENT : enrols_in
    ACADEMIC_YEAR ||--o{ LECTURE_SESSION : scopes
    LECTURE_SESSION ||--o{ LECTURE_SESSION_OFFERING : includes
    COURSE_OFFERING ||--o{ LECTURE_SESSION_OFFERING : taught_as
    LECTURE_SESSION ||--o{ LECTURE_ATTENDANCE : records
    STUDENT_TERM_ENROLLMENT ||--o{ LECTURE_ATTENDANCE : attends
    STUDENT_TERM_ENROLLMENT ||--o{ STUDENT_ACADEMIC_TRANSITION_EVENT : from_enrolment
    STUDENT_TERM_ENROLLMENT ||--o{ STUDENT_ACADEMIC_TRANSITION_EVENT : to_enrolment
```

A shared LectureSession may be linked through LectureSessionOffering to multiple CourseOfferings from different AcademicStages, but all linked offerings must belong to the same AcademicYear and their own term date ranges must cover the session.

### 5.12 Relational key and constraint matrix

The following is the target key/constraint checklist. Exact constraint names will be fixed in the migration design; the relationship rules themselves are required.

| Table | Candidate unique keys | Required foreign-key / check rules |
|---|---|---|
| AcademicStage | (organization_id, department_id, code); (organization_id, department_id, sequence_no); (organization_id, department_id, id) | Department must belong to the same organization; status active/inactive. |
| StudyLevel | (organization_id, specialization_id, academic_stage_id); (organization_id, specialization_id, academic_stage_id, id) | Specialization and stage must belong to the same department and organization; sequence_no > 0. |
| AcademicYear | (organization_id, code); (organization_id, id) | ends_on > starts_on; valid lifecycle status; no overlapping year ranges under the pilot single-calendar rule. |
| AcademicTerm | (organization_id, academic_year_id, academic_stage_id, code); (organization_id, id, academic_year_id, academic_stage_id) | Parent year and stage must belong to the same organization; ends_on > starts_on; term dates inside year; no overlap within one stage/year. |
| AcademicGroup | (organization_id, branch_id, academic_year_id, specialization_id, study_level_id, code); (organization_id, branch_id, id, academic_year_id, academic_stage_id) | Branch and year scope valid; specialization, stage and level must map consistently; group stage must equal its StudyLevel stage. |
| StudentTermEnrollment | (organization_id, student_id, academic_term_id); (organization_id, branch_id, academic_year_id, academic_stage_id, academic_term_id, id) | Student/branch scope valid; composite term FK and group FK must agree on the same year and stage; allowed status only. |
| CourseOffering | (organization_id, branch_id, academic_term_id, specialization_id, study_level_id, course_id); (organization_id, branch_id, academic_year_id, academic_stage_id, academic_term_id, specialization_id, study_level_id, id) | Term year/stage and StudyLevel stage must match; course department must match specialization department; valid branch and status. |
| CourseOfferingGroup | (organization_id, branch_id, academic_term_id, course_offering_id, academic_group_id) | Offering and group must match organization, branch, year, stage, specialization and level; offering term is the term of the link. |
| StudentCourseEnrollment | (organization_id, branch_id, student_term_enrollment_id, course_offering_id) | The student term enrolment and offering-group link must match on organization, branch, term and group; allowed status only. |
| LectureSession | (organization_id, branch_id, academic_year_id, id) | AcademicYear and branch scope valid; ends_at > starts_at; lifecycle status valid; instructor and room belong to the same branch. |
| LectureSessionOffering | (organization_id, branch_id, lecture_session_id, course_offering_id) | Session and offering must match organization, branch and year; term/stage are taken from the offering; no duplicate link. |
| LectureAttendance | (organization_id, branch_id, lecture_session_id, student_term_enrollment_id) | Session year must match the enrolment year; enrolment term/stage retained on attendance; allowed attendance status/source; one attendance fact per enrolment/session. |
| StudentAcademicTransitionEvent | Unique transition target/action as approved by the event policy | From/to enrolments must belong to the same student and institution; append-only; reason, actor and timestamp required. |

For critical same-year/same-stage relationships, prefer composite foreign keys using the parent scope keys described above. API validation must still re-check the relationships inside the write transaction. A service-only check must not be used to compensate for an avoidable tenant-scope foreign-key gap.

## 6. Calendar lifecycle and date rules

### 6.1 AcademicYear lifecycle

- planned: editable; stage terms can be prepared.
- active: used for current operations; ordinary date edits are blocked or routed to an audited correction workflow.
- frozen: read-only; no new term enrolments, offerings or sessions.
- completed: historical and immutable.

### 6.2 AcademicTerm lifecycle

Use the same lifecycle vocabulary where supported. A term can be activated only when its year is active or otherwise explicitly opened under the approved workflow. Frozen/completed terms cannot accept new enrolments, offerings, sessions, or attendance writes except specifically approved corrections.

### 6.3 Date validation

- End date is strictly after start date.
- Term dates are within the parent AcademicYear.
- Terms within one stage/year do not overlap.
- Different stages are allowed to have different start/end dates and may overlap.
- The institution's timezone is used when validating a scheduled session against date-only term boundaries. The pilot default is Africa/Khartoum; do not infer a permanent global timezone from this pilot.
- Changes to active dates require reason, actor, timestamp, audit, and checks for affected sessions/attendance. Historical attendance rows are never deleted or silently reclassified.

## 7. Pilot demonstration calendar — illustrative only

These dates are approved only as demonstration data for the isolated demo database. They are not official University dates.

AcademicYear 2026–2027:
- Start: 2026-09-01.
- End: 2027-08-31.

| Stage | Term | Start | End |
|---|---|---|---|
| السنة الأولى | السمستر الأول | 2026-10-04 | 2027-01-07 |
| السنة الأولى | السمستر الثاني | 2027-02-14 | 2027-05-20 |
| السنة الثانية | السمستر الأول | 2026-09-20 | 2026-12-24 |
| السنة الثانية | السمستر الثاني | 2027-01-31 | 2027-05-06 |
| السنة الثالثة | السمستر الأول | 2026-09-06 | 2026-12-10 |
| السنة الثالثة | السمستر الثاني | 2027-01-17 | 2027-04-22 |

The three specializations mapped to a given stage use the same two rows for that stage. Do not multiply the six AcademicTerm rows by three specializations.

Expected pilot records in the academic-structure tables, once populated:
- 1 Faculty.
- 1 Department.
- 3 Specializations.
- 3 AcademicStages.
- 1 AcademicYear.
- 6 AcademicTerms.
- 9 StudyLevels.
- 9 initial AcademicGroups (one per specialization/stage combination).

Expected total: 33 rows across these eight academic-structure tables, assuming the nine initial AcademicGroups are created. This excludes students, courses, offerings, rooms, employees, lectures, and enrolments. Do not treat a record count as proof of correct relationships.

## 8. Administration and UI contract

The existing ACAD-01 Academic Structure screen remains the visual starting point in HUD-03.9. Its current Figma frame is static and does not prove that calendar editing works.

The target academic workspace must expose, within the institution's authorized scope:

1. Academic-year list and selected-year details.
2. Three stage cards for this pilot.
3. Two term records per stage, each showing start date, end date, status, and editability.
4. A clear indication that all specializations mapped to a stage share those term dates.
5. Create-year and configure-stage-terms actions.
6. Preview/validation before activating a year.
7. Freeze/complete actions with confirmation and audit reason where applicable.
8. An explicit "بيانات تجريبية" label for the demo calendar.

Do not create a second term editor for each specialization. The user edits the stage calendar once and the specializations consume the same records.

The current ACAD-01 frame may need a visual extension or a dedicated calendar-management frame in Figma. No Figma frame was changed as part of this contract update.

## 9. Permissions and audit

Calendar operations require an explicit backend permission. The proposed permission key is academic.calendar.manage, scoped to the institution because AcademicYear and AcademicTerm are institution-level records.

Important:
- A job title such as مسؤول الشؤون الأكاديمية does not itself authorize an operation.
- The role-to-permission assignment must be approved through the formal permission catalogue and matrix.
- HUD-03.18 and HUD-BE-01 state that this policy remains Draft; do not grant the proposed key to a role or membership until approval.
- Structure management remains separate from calendar management.
- Every create, date change, activation, freeze, completion, and exceptional correction must be audited with actor, institution, action, target record, reason where required, and timestamp.
- Audit records must not contain passwords, session tokens, face images, embeddings, or other secrets.

The current academic API places AcademicYear and AcademicTerm resources behind academic.structure.manage. The target implementation must separate calendar operations from general structure operations after the granular permission is formally approved.

## 10. Current-code gap assessment

| Area | Current implementation | Required target change |
|---|---|---|
| Academic stages | No AcademicStage model/table. | Add department-scoped AcademicStage and map each StudyLevel to it. |
| StudyLevel | Linked to specialization only. | Add stage mapping and same-department validation. |
| AcademicTerm | Linked to AcademicYear only. | Add AcademicStage and stage-scoped uniqueness. |
| AcademicGroup | Stores year, specialization, and StudyLevel. | Add/derive stage and enforce year/stage compatibility with terms. |
| StudentTermEnrollment | Links student, term, and group. | Enforce term/group year and stage match using derived scope keys and composite constraints. |
| Enrollment transfer | Event history exists; group transfer updates the current enrolment row. | Verify and correct course-enrolment retirement/sync behavior; retain historical attendance and event history. |
| CourseOffering | Links term, specialization, and StudyLevel. | Enforce that term stage equals level stage and all organization/branch/year scopes match. |
| CourseOfferingGroup | API checks year, specialization, and level. | Add stage checks and target composite scope constraints. |
| LectureSession | Has one mandatory AcademicTerm. | For cross-stage shared sessions, scope the session to AcademicYear and move term identity to each offering link. |
| LectureSessionOffering | Requires session and offering to share the same term. | Permit different stages/terms within one AcademicYear while validating each offering's own term. |
| Manual attendance | Reads the session's AcademicTerm to find the student's enrolment. | Resolve eligibility through the linked offerings and the student's own term enrolment. |
| Biometric eligibility | Filters enrolments using lecture.academic_term_id. | Resolve eligible enrolments across all terms represented by the session's linked offerings; preserve consent/PAD/matcher gates. |
| Biometric attendance write | Copies academic_term_id from LectureSession. | Write the candidate enrolment's term/year/stage; session itself has no single term. |
| Permission | Years and terms use academic.structure.manage. | Separate calendar permission after formal catalogue approval. |

Relevant files requiring review during implementation include:
- backend/models/academic.py
- backend/models/courses.py
- backend/modules/dashboard/academic_admin_api.py
- backend/modules/dashboard/course_admin_api.py
- backend/modules/courses/enrollment_sync.py
- backend/modules/biometric_attendance/eligibility.py
- backend/modules/biometric_attendance/application.py
- their existing and new tests

## 11. Migration and rollout plan — not authorized or executed

No schema or data changes are authorized by this document alone. After owner approval, the implementation plan should be:

1. Re-read the target branch, current Alembic head, migration graph, and all usages of AcademicTerm/LectureSession before drafting a migration.
2. Confirm the existing records in the designated demo database and separately inspect any non-demo database only under an explicit read-only scope.
3. Create a migration design with staged additions, backfill, composite constraints, and rollback considerations.
4. Add AcademicStage records and map every existing StudyLevel to one stage. Do not infer ambiguous mappings.
5. Map every existing AcademicTerm to a stage. If existing data does not identify its stage unambiguously, require an owner-approved mapping rather than guessing.
6. Backfill derived year/stage keys on groups, enrolments, offerings, and link tables.
7. Transform existing LectureSession term relationships to the year-scoped session and term-specific offering links. Sessions without a safe term/offering mapping must be reported for manual resolution, not silently assigned.
8. Update manual and biometric eligibility/write paths together with their schema changes.
9. Add constraints only after data validation passes.
10. Apply and test on a copy of attendance_demo.db only. Do not touch the main attendance.db or a live/production database.
11. Run migration upgrade/downgrade checks, FK checks, API tests, tenant-scope tests, attendance duplicate tests, shared-lecture tests, and historical-data regression tests.
12. Record evidence and a commit only after the implementation is tested and the owner authorizes the repository write.

The demo database is expected to be used for validation. The primary database and production deployment are explicitly out of scope.

## 12. Acceptance criteria for the target design

The design is ready to move into migration planning only when the owner accepts the unresolved engineering decisions in Section 4.2 and the following are demonstrable in tests:

- A new AcademicYear can be configured through the UI without code changes.
- Three stable AcademicStages are reused across successive AcademicYears.
- Each stage has its configured terms; the pilot requires two per stage.
- All specializations mapped to the same stage use the same term rows and dates.
- A term cannot be linked to a level, group, or offering from another stage.
- A StudentTermEnrollment cannot combine a term and group from different years or stages.
- A student advancing or changing specialization in a later term retains all earlier enrolments and attendance.
- A course offering can only target the specialization/level/stage that its term supports.
- A group can only be linked to a matching course offering.
- A shared lecture can connect offerings from more than one stage in the same AcademicYear when all term-date and conflict rules pass.
- Manual and biometric attendance resolve each student's eligibility through the student's own term enrolment and linked offerings.
- One actual lecture remains one LectureSession, and a student receives no duplicate attendance because several offerings are attached.
- Calendar operations require an explicitly approved permission and produce audit history.
- The isolated demo database passes foreign-key, migration, API, and historical regression tests.

## 13. Product-owner decisions and remaining implementation gates

The product owner approved the following decisions on 2026-12-25:

1. **Stage stability:** AcademicStage definitions are stable department-level entities reused across successive AcademicYears.
2. **Cross-stage shared lectures:** One actual LectureSession may link offerings from different stages within the same AcademicYear and branch, provided every linked term covers the session time and all eligibility, room, instructor, and group-conflict checks pass.
3. **Student progression:** Promotion and specialization changes take effect through a new StudentTermEnrollment. Previous enrolments, attendance, and academic history remain immutable. Transition events are append-only.
4. **Calendar permission:** `academic.calendar.manage` is the approved permission key and is institution-scoped. It must be registered in the formal permission catalogue and role matrix before assignment. The target job role is the authorized academic-affairs administrator; the role name itself grants no permission.
5. **Mid-term specialization change:** Prohibited as a normal workflow in the first pilot. Exceptional cases require a separately authorized, reasoned, audited workflow with an effective date and controlled retirement/creation of affected enrolments. Historical attendance is retained.
6. **Transition-event vocabulary:** `promotion`, `repeat`, `specialization_change`, `reinstatement`, and `correction` are the approved event types. Each event records source/target enrolments where applicable, actor, effective date, reason, and timestamp.
7. **Branch calendar scope:** The first pilot uses one institution-scoped AcademicYear/AcademicTerm calendar shared across branches. Branch-specific calendars are a future extension and are not part of v1.0.

### Remaining implementation gates (not design-owner decisions)

- Verify the exact existing permission catalogue and role-matrix document paths and update them during implementation planning; do not grant the permission until formally registered.
- Specify and test exceptional mid-term transfer mechanics, including StudentCourseEnrollment retirement/synchronization and preservation of attendance/audit history.
- Complete the detailed composite-FK and migration/backfill design against the actual Alembic graph and every current AcademicTerm/LectureSession usage.
- Define branch-level room, instructor, and group conflict behavior for cross-stage shared sessions.
- Confirm institution timezone configuration and daylight-saving/time-boundary behavior before API implementation.

These are implementation design tasks, not unresolved product-owner choices. This v1.0 contract is approved as the domain-design baseline; it does not itself authorize a migration, application code change, demo database modification, or production change.

## 14. Approval

| Reviewer | Decision | Date | Notes |
|---|---|---|---|
| Product owner | APPROVED | 2026-12-25 | Approved the engineering decisions in Sections 4.2 and 13 for the v1.0 domain-design baseline. |
| Engineering | Prepared | 2026-12-25 | Based on accepted docs and current branch source. Approval is limited to design and migration planning; no migration or application change is authorized. |
