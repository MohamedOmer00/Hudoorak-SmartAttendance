# HUD-ACA-006 — Academic Stage Implementation Plan

**Status:** Implementation plan opened for review. This document does not seed academic records or authorize deployment to the local SQLite database.

## 1. Product structure to preserve

The approved pilot structure is:

- One institution context and the selected active branch.
- One Faculty: كلية التنمية البشرية.
- Three specializations: تقنية المعلومات، نظم المعلومات، التجارة الإلكترونية.
- Three stable academic stages: السنة الأولى، السنة الثانية، السنة الثالثة.
- Each stage is shared by the three specializations.
- Each specialization has one specialization-specific StudyLevel mapped to each of the three shared stages (nine StudyLevel rows).
- One institution-scoped AcademicYear is shared by all three stages.
- Each stage has two AcademicTerms (six term rows in total). The three specializations mapped to the same stage share those same two term rows.
- One initial AcademicGroup for each specialization/stage combination (nine groups). A group is not duplicated for semester two.

AcademicStage is stable across successive AcademicYears. AcademicYear and its stage-specific terms are calendar records and are managed independently from the permanent stage definitions.

## 2. Important hierarchy dependency — do not invent a department

The current schema requires:
`Faculty -> Department -> Specialization`, and the approved domain contract scopes AcademicStage to a Department.

The product owner has confirmed the faculty and the three specializations, but has not confirmed a department name or whether the faculty has one department or several. Therefore:
- Do not create a guessed department such as "قسم الحاسوب".
- Do not seed specializations or stages until their required department parent is confirmed.
- Keep the existing department relationship unless the product owner explicitly approves a different hierarchy.

The often-quoted total of 33 records assumes exactly one department row. It is not an unconditional seed count until that department decision is confirmed.

## 3. Existing implementation gap

The current implementation has no AcademicStage model/table. StudyLevel currently points only to Specialization; AcademicTerm points only to AcademicYear; AcademicGroup and StudentTermEnrollment do not carry the derived stage/year scope needed to prove that a term and group belong to the same stage and year.

The gap is cross-cutting. A migration limited to the academic structure tables would leave course delivery and lecture attendance capable of combining inconsistent stages.

## 4. Required implementation phases

### Phase A — schema and migration design
1. Add department-scoped AcademicStage with organization/department-scoped uniqueness for code, sequence number, and id.
2. Add the derived department/stage mapping to StudyLevel. The API derives department_id from the selected Specialization; clients cannot choose an inconsistent department or stage.
3. Extend AcademicTerm with AcademicStage and stage-scoped uniqueness. Enforce term dates inside the AcademicYear and non-overlap for terms within the same year/stage.
4. Extend AcademicGroup with derived AcademicStage and composite constraints tying its year, specialization, level, and stage together.
5. Extend StudentTermEnrollment with derived AcademicYear and AcademicStage scope. Composite constraints must reject a term/group pair from different years or stages.
6. Use expand/backfill/contract migration steps. Existing rows must be mapped explicitly; never infer ambiguous stage mappings. Preserve all historical enrolments and attendance.

### Phase B — course-delivery integrity
1. Extend CourseOffering with derived AcademicYear and AcademicStage scope, and validate that its term and StudyLevel agree.
2. Extend CourseOfferingGroup with the parent-derived scope required to prove that the selected offering and group match on organization, branch, year, stage, specialization, and level.
3. Preserve StudentCourseEnrollment as historical links; keep synchronization idempotent and ensure transfers do not leave obsolete active offering links.
4. Add database and service-level tests for cross-stage and cross-year rejection.

### Phase C — shared lectures and attendance
1. Move the actual LectureSession's academic scope to AcademicYear (rather than requiring one AcademicTerm on the session).
2. Keep term identity on each LectureSessionOffering link so one real lecture can serve multiple stages in the same year only when each linked offering's term covers the session time.
3. Update LectureAttendance to retain the student's own term/year/stage scope derived from StudentTermEnrollment.
4. Review manual attendance, biometric eligibility, reports, duplicate prevention, and all queries that currently assume LectureSession.academic_term_id.
5. Preserve the invariant of one attendance fact per student term enrolment and actual lecture session. Do not modify camera, PAD, or face-recognition behavior as part of this academic change.

### Phase D — API, authorization, and UI
1. Add AcademicStage to the academic resource API and UI.
2. Make term creation and listing stage-aware; all three specializations for a stage use the same two AcademicTerm rows.
3. Derive stage and year values server-side for groups, enrolments, offerings, and attendance; reject client-supplied inconsistent scope values.
4. Add the approved candidate permission `academic.calendar.manage` to the formal permission catalogue and role matrix before assigning it. Calendar management must be institution-scoped; no role receives it implicitly.
5. Update the academic admin screen to guide the user through Faculty/Department/Specialization, shared stages, year calendars, stage terms, specialization levels, and branch groups. Display names in Arabic using UTF-8 responses.

### Phase E — validation and release
1. Run Alembic upgrade and downgrade checks on disposable SQLite and PostgreSQL databases.
2. Run FK/integrity checks and verify historical data preservation.
3. Add API, permission, tenant/branch-scope, stage mismatch, year mismatch, shared-lecture, attendance duplicate, and course-enrolment synchronization tests.
4. Do not run migrations against the user's local `attendance.db` as part of GitHub work. Deployment requires a separate explicit go-ahead after review and successful isolated tests.

## 5. Calendar values and seed policy

The 2026–2027 academic year and proposed semester dates are demonstration values only, not official university dates. The year and dates must remain editable through the academic-affairs UI. No production dates, department names, courses, student records, or enrolments are to be fabricated or seeded by this implementation plan.

## 6. Acceptance criteria

- Three stable AcademicStages exist per confirmed department and are reused across AcademicYears.
- The three specializations map to the same three stages through nine specialization-specific StudyLevels.
- Exactly six stage-specific term rows are created per AcademicYear (two per stage), shared by all specializations mapped to each stage.
- Nine initial groups are possible for one branch/year (one per specialization/stage), without duplicating groups per semester.
- A StudentTermEnrollment cannot combine a term and group from different years or stages.
- Course offerings and shared lecture sessions cannot cross invalid stage/year boundaries.
- Previous enrolments, attendance facts, and audit history remain intact.
- No camera/PAD/recognition code is changed by this work.
- No local or production database is changed until a separately approved deployment step.

## 7. Current scope of this PR

This PR records the implementation sequence and safety boundaries only. It deliberately does not add a partial migration that would leave course and attendance tables inconsistent, and it does not create academic data. The implementation should proceed in the phases above, with tests at each phase.
