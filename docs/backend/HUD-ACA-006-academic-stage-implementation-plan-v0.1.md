# HUD-ACA-006 — Academic Stage Implementation Plan v0.2

**Status:** Runtime implementation is in progress on an isolated feature branch. The migration preserves unmapped historical rows and has not been applied to any operational database. No academic records are seeded by this change.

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

The runtime branch now introduces AcademicStage and nullable stage/year scope through terms, levels, groups, student term enrolments, course offerings, course-offering group links, and student-course enrolments. Existing records remain explicitly unmapped (NULL); no stage is inferred from sequence numbers or historical codes. The migration also preserves legacy uniqueness for unmapped terms while allowing repeated semester codes across different stages.

LectureSession remains tied to one stage-specific AcademicTerm. One actual session can be linked to multiple course offerings within that same term, which is the approved shared-lecture pattern across specializations in one stage. Cross-stage or cross-term session sharing is not introduced.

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
1. Keep each LectureSession attached to one stage-specific AcademicTerm.
2. Allow one actual session to link to multiple CourseOfferings in that same term, including the three specializations mapped to the same stage. A session cannot be linked to a different stage/term.
3. Preserve LectureAttendance as one fact per student term enrolment and actual lecture session. Its stage is derived through the term enrolment and session term; duplicate attendance remains blocked by the existing unique key.
4. Keep manual attendance, biometric eligibility, reports, and attendance authorization behavior unchanged except for enforcing the same term/stage context.
5. Do not modify camera, PAD, or face-recognition behavior as part of this academic change.

### Phase D — API, authorization, and UI
1. Expose AcademicStage through the existing academic resource API and academic admin screen.
2. Require an explicit stage when creating new terms and StudyLevels; the three specializations mapped to one stage reuse the same two term rows.
3. Derive stage/year values server-side for groups, term enrolments, course offerings, offering-group links, and course enrolments. Reject mismatched stage/year combinations.
4. Continue using the existing `academic.structure.manage` permission for academic structure and calendar resources. Do not add or assign `academic.calendar.manage` unless that separate permission is formally approved.
5. Display stage/year context in academic groups and course delivery views. No official calendar dates, department names, courses, or student data are fabricated.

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

## 7. Current implementation scope

The isolated runtime branch contains the AcademicStage model and migration, stage-aware academic APIs, stage/year integrity across groups and course delivery, academic/course UI updates, and focused API/migration tests. Historical stage fields remain NULL until a separately reviewed explicit mapping is performed. The branch includes a dedicated CI workflow that validates the migration chain on disposable PostgreSQL and SQLite databases and runs the relevant permission, persistence, course, shared-lecture, and attendance tests.

This work has not changed the user's local `attendance.db`, has not seeded the university structure or calendar, and has not altered camera/PAD/face-recognition code. Merge and deployment remain separate approval steps.
