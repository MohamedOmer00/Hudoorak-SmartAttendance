# HUD-03.9.1 — Academic Model and Student Progression Decisions

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Parent work item | HUD-03.9 — Academic Structure, Courses and Scheduling Screens |
| Type | Approved decision addendum |
| Version | 1.0 |
| Status | APPROVED DECISIONS — design baseline only; not an implementation authorization |
| Date | 2026-12-18 |
| Applies to | Academic structure, course offerings, shared lectures, enrolment, progression and outstanding courses |

## 1. Purpose

This addendum records the decisions confirmed during the review of the academic structure. It supplements HUD-03.9 and takes precedence where the earlier screen-design description is less specific. It defines product and domain rules; it does not authorize database migrations, backend implementation, or changes to the Figma file.

## 2. Academic structure

1. The programme spans three study levels (years): Level 1, Level 2 and Level 3.
2. Each study level contains the same three specializations:
   - Information Technology.
   - Information Systems.
   - E-Commerce.
3. There is one academic group for each specialization at each study level. No A/B sections are part of the approved current structure.
4. Each actual academic year (for example, 2026/2027) is separate from the study level (1, 2 or 3).
5. Each academic year contains two academic terms/semesters.
6. Students retain their specialization; student-initiated specialization changes are not supported by this approved policy.
7. A student's academic history is preserved. Progression creates a new term enrolment/history record rather than overwriting prior level, specialization, group, term or results.

## 3. Domain concepts and relationships

The design must distinguish these concepts:

- study_levels: programme levels 1–3; not calendar years.
- academic_years: actual academic years such as 2026/2027.
- academic_terms: semester 1 or 2 within an academic year.
- specializations: the three approved specializations.
- academic_groups: the single group for a specialization and study level (and applicable cohort/context); do not create artificial A/B groups.
- student_term_enrollments: the student's historical academic placement for a specific term, including the group and study level applicable at that time.
- courses: the specialization-specific course definition/catalogue entry.
- course_offerings: a course delivered for a particular academic term.
- course_offering_groups: the group or groups eligible for a course offering.
- lecture_sessions: an actual scheduled/operated lecture with one time, room and responsible doctor.
- lecture_session_offerings: a linking relation allowing one actual lecture session to serve multiple course offerings.

The model must not collapse course definition, term offering and actual lecture session into one record.

## 4. Shared lectures across specializations

1. A course remains separately defined for each specialization. A shared classroom lecture does not merge or replace the specialization-specific course records.
2. The responsible doctor decides whether eligible offerings from different specializations will be delivered together in one shared lecture, subject to the system's validation rules and the doctor's assignment permissions.
3. One shared lecture session has one responsible doctor, one scheduled time and one room.
4. A shared session may link to two or more course offerings through lecture_session_offerings; each offering retains its own course and specialization context.
5. The current approved shared-lecture case is restricted to groups from the same study level. The system must reject or require an authorized exception for cross-level combinations.
6. Attendance is recorded once per student for the actual lecture session. A student must not receive duplicate attendance rows merely because the session serves multiple offerings.
7. The student's specialization and course-offering context remain identifiable for reporting and grading. Shared delivery must not change the student's specialization or merge academic records.

## 5. Student progression and outstanding courses

### 5.1 Responsibilities

1. The doctor responsible for a course reviews and approves the results for that course.
2. The system consolidates approved course results and identifies failed/outstanding courses for each student.
3. The system presents the student's academic progression summary and outstanding-course list to the institution administrator.
4. The institution administrator makes the final manual approval decision for progression to the next study level.
5. The system records the decision, actor, timestamp and any required reason. A doctor does not directly promote a student to the next level.

### 5.2 Promotion versus eligibility to register for next-level courses

Promotion status and course-registration eligibility are separate concepts:

- A student may progress to the next study level even when one or more courses from the previous level were not passed, following the administrator's approval.
- Every failed course remains recorded as outstanding and must be retaken.
- The student must pass all outstanding courses from the previous level before the system permits registration in courses belonging to the next study level.
- Therefore, a student can have an approved progression record while being blocked from registering for next-level courses until the outstanding courses are passed.
- The system must never erase or overwrite the earlier failed attempt when a retake is recorded. Each attempt and its result remain part of the student's academic history.

### 5.3 Example

A student completes Level 1 and fails Programming while passing the other courses:

1. The doctor(s) approve the course results.
2. The system marks Programming as outstanding.
3. The administrator may approve the student's progression record to Level 2.
4. The student must retake and pass Programming.
5. Until Programming is passed, the system blocks registration in Level 2 courses.
6. Once the outstanding course is passed, the student becomes eligible to register for Level 2 courses.

The system must not interpret the progression approval itself as permission to bypass the outstanding-course registration block.

## 6. Required validation and audit rules

- A student must have no more than one active term-enrolment placement for the same academic term unless an explicitly approved repeat/exception workflow defines otherwise.
- A student's specialization cannot be changed through ordinary student self-service.
- A shared lecture must have a single responsible doctor, time and room.
- The system must validate that linked course offerings belong to the same study level for the approved shared-lecture case.
- A student is eligible for a lecture only through the applicable term enrolment and the groups linked to its course offering(s).
- Attendance uniqueness is enforced per student and actual lecture session, not per linked course offering.
- Course results, retakes, progression approvals and registration-block decisions must be auditable.
- Historical enrolments, course attempts, attendance and grades must remain interpretable after a student progresses.

## 7. Screen-design implications

HUD-03.9 screens and subsequent academic screens must support:

- Clear display of study level separately from actual academic year and semester.
- The three specialization groups at each of the three study levels, without A/B sections.
- Separate course definitions and term offerings.
- A doctor workflow for selecting eligible offerings to be delivered as one shared lecture.
- A shared-lecture roster that does not duplicate students.
- Student academic history by term, level, specialization and course attempt.
- Course-result approval by the responsible doctor.
- An administrator progression-review screen showing approved results, outstanding courses and the proposed progression decision.
- A visible registration restriction explaining which outstanding courses must be passed before next-level course registration is allowed.

## 8. Acceptance criteria

| ID | Acceptance criterion |
|---|---|
| HUD-ACAD-12 | Study level and actual academic year are distinct concepts. |
| HUD-ACAD-13 | The structure supports three study levels and three specializations, with one group per specialization/level and no A/B sections. |
| HUD-ACAD-14 | Each academic year contains two terms. |
| HUD-ACAD-15 | Student term enrolments preserve historical level, specialization and group placement. |
| HUD-ACAD-16 | Course definition, term offering and actual lecture session are separate concepts. |
| HUD-ACAD-17 | A doctor can configure a shared lecture across eligible specialization-specific offerings at the same study level. |
| HUD-ACAD-18 | A shared lecture has one doctor, one time and one room, and attendance is recorded once per student/session. |
| HUD-ACAD-19 | Doctors approve results for their courses; the institution administrator makes the final manual progression decision. |
| HUD-ACAD-20 | Students may be progressed with outstanding courses, but next-level course registration remains blocked until all prior-level outstanding courses are passed. |
| HUD-ACAD-21 | Failed attempts and retake attempts remain in the permanent academic history. |
| HUD-ACAD-22 | Progression, result approval, retakes and registration restrictions are auditable. |

## 9. Boundaries and unresolved policy details

This addendum does not define numeric grading thresholds, pass marks, maximum retake attempts, retake fees, or exceptional waivers. These must be supplied from the institution's approved academic regulations before implementation. It also does not authorize automatic promotion: the administrator's manual approval remains required.

No application code, database schema, migration, production data or Figma frame is changed by this addendum.
