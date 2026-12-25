# HUD-03.9 — Academic Structure, Courses and Scheduling Screens

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.9 |
| Version | 1.0 |
| Status | ACCEPTED — academic and scheduling screen-design baseline |
| Date | 2026-12-11 |
| Figma Design file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |
| Figma page | Components & Screens |
| Related navigation | HUD-03.2 — Screen Inventory and Navigation Sitemap |
| Related layouts | HUD-03.3 — Layout and Page Template Catalogue |
| Related components | HUD-03.5 — Core Components Library |
| Related role dashboards | HUD-03.7 — Role-Based Workspace Dashboards |
| Related backend domain contract | [HUD-ACA-005 — Academic Calendar and Stage Contract](../backend/HUD-ACA-005-academic-calendar-stage-and-enrollment-contract-v0.1.md) — DRAFT |

## 1. Purpose and scope

This work item defines the first desktop screens for institutional academic structure, course/subject management, timetable planning, and the doctor's weekly schedule.

The screens build on the approved academic requirements and use the shared Hudoorak AppShell and local Figma component library. They provide the design baseline for later academic and scheduling frontend implementation.

These are static Figma screens. They do not create academic records, assign doctors, reserve rooms, detect real scheduling conflicts, or save timetable changes in the running system.

## 2. Screen inventory

| Screen ID | Screen | Figma frame ID | Primary role | Dimensions |
|---|---|---|---|---:|
| ACAD-01 | Academic Structure | `34:326` | Institution administrator | 1440×960 |
| ACAD-02 | Courses and Subjects | `34:401` | Institution administrator | 1440×960 |
| ACAD-03 | Timetable Planner | `34:477` | Institution administrator | 1440×960 |
| ACAD-04 | Doctor Weekly Schedule | `34:556` | Doctor | 1440×960 |

All four frames were re-read from the Figma file. Each uses the shared header, main workspace, and right-side role navigation. The structural audit found 47 reusable component instances and no flattened image nodes.

## 3. ACAD-01 — Academic Structure

Route:
- `/institution/academic`

Purpose: manage the hierarchical academic structure under the active institution.

The screen represents:
- Active academic year.
- Academic semesters.
- Institution/college structure.
- Departments.
- Academic levels.
- Groups/sections.

The hierarchy panel presents the relationship between the Human Development College, an academic department, a level, and a student group. The example names are illustrative.

The quick-actions panel provides entry points to search the academic hierarchy, add an academic year, manage semesters, and add a college or department.

The screen carries an important historical-data warning: changes to the current academic structure must not rewrite historical attendance, enrolment, or lecture records. Structural changes must be versioned or effective-dated where needed by the data model.

All displayed structure and actions are restricted to the active institution and authorized scope.

## 4. ACAD-02 — Courses and Subjects

Route:
- `/institution/courses`

Purpose: manage the course/subject catalogue and its academic assignments.

The screen contains:
- Summary cards for registered courses, assigned doctors, and courses that still need scheduling.
- A catalogue list showing course name, course code, and academic level.
- Search by course name or code.
- Filters by department and academic level.
- An add-course action.

The sample catalogue contains illustrative entries such as Management Principles, Communication Skills, Computer Fundamentals, and Introduction to Networks. Course codes and assignments shown are sample design content, not verified records.

The production workflow must validate:
- Course code uniqueness within the applicable academic scope.
- Department and level ownership.
- Course activation and academic-year/semester applicability.
- Doctor assignment validity.
- Any institutional rules for credits, contact hours, or prerequisites that are approved in the academic data model.

## 5. ACAD-03 — Timetable Planner

Route:
- `/institution/schedules`

Purpose: assign approved courses to doctors, rooms, student groups, and time slots.

The screen shows the planning context:
- Academic year.
- Semester.
- Academic level.
- Student group.

The scheduled-session panel lists illustrative lecture sessions with day, course, time, assigned doctor, and room.

The planning panel accepts the key scheduling inputs:
- Course.
- Doctor.
- Room.

The interface emphasizes conflict checking before the schedule is approved. The backend/domain service must reject or hold scheduling operations when any applicable constraint is violated, including:
- Doctor time overlap.
- Student group time overlap.
- Room time overlap.
- Room/branch mismatch or room unavailability.
- Course or doctor not valid for the active institution/branch/term.
- Incomplete or inconsistent scheduling context.

The conflict panel is a visual warning and not evidence that a real conflict engine has been implemented.

The screen also distinguishes the institution-level schedule-management permission from the doctor's read/operate permissions over assigned lectures.

## 6. ACAD-04 — Doctor Weekly Schedule

Route:
- `/doctor/my-schedule`

Purpose: show the doctor only the lectures assigned to the authenticated doctor within the active membership context.

The screen contains:
- Summary cards for weekly lectures, assigned rooms, and today's lectures.
- A weekly lecture list with day, course, time, and room.
- A clear scope note stating that only lectures assigned to this doctor are displayed.
- A scheduling notice that changes to a time or room are subject to institution permissions and conflict checks.

The doctor view is not an institution-wide schedule editor. It does not provide unrestricted assignment or room-management actions.

## 7. Shared shell and component usage

The four screens reuse:
- `Card` for summary metrics and content panels.
- `NavigationItem` for role-aware sidebar navigation.
- `Badge` for scheduled/review status.
- `Alert` for historical-data and scheduling-conflict guidance.
- `Input` and `Button` for search, scheduling and management actions.

The screens use the HUD-03.4 semantic tokens, Arabic typography, and shared corner-radius and spacing foundations.

## 8. Scope, history, and authorization requirements

1. Academic records are institution-scoped.
2. Branch-scoped courses, rooms, and schedules are visible only to authorized users within the active institution/branch context.
3. A user cannot access another institution's academic structure by changing a URL or request parameter.
4. Historical attendance and lecture records must remain interpretable after academic-year, semester, department, course, or group changes.
5. Doctor schedules are limited to the authenticated doctor's assigned lectures.
6. Timetable validation is server-side and must recheck the doctor, group, room, time, and branch context on save.
7. The frontend's conflict warning is advisory; the backend performs the authoritative conflict check.
8. Course and timetable changes must be audited according to the accepted audit requirements.

## 9. Data and content treatment

All values and records rendered in these Figma screens are illustrative. They are not connected to the university's actual academic data and must not be treated as approved course codes, doctor assignments, room reservations, or schedule entries.

At implementation time, the application must load academic structure, course details, room availability, doctor assignment, and timetable records from authorized backend endpoints.

## 10. Visual review and structural validation

All four screens were rendered and individually inspected.

| Check | Result |
|---|---|
| Academic Structure | Rendered and visually reviewed |
| Courses and Subjects | Rendered and visually reviewed |
| Timetable Planner | Rendered and visually reviewed |
| Doctor Weekly Schedule | Rendered and visually reviewed |
| Shared header and right navigation | Present in all 4 |
| Role-aware navigation | Present |
| Reusable component instances | 47 total |
| Flattened/image nodes | 0 |
| Frame dimensions | 1440×960 for all 4 |
| Structural audit | Passed for all 4 frames |

## 11. Acceptance criteria

| ID | Acceptance criterion | Evidence |
|---|---|---|
| HUD-ACAD-01 | Academic hierarchy is represented | ACAD-01 |
| HUD-ACAD-02 | Courses can be reviewed and filtered by academic scope | ACAD-02 |
| HUD-ACAD-03 | Course code, level, and department context are visible | ACAD-02 |
| HUD-ACAD-04 | Timetable planning identifies doctor, room, course, and group context | ACAD-03 |
| HUD-ACAD-05 | Doctor/group/room conflict check is visible before approval | ACAD-03 |
| HUD-ACAD-06 | Doctor sees an assigned weekly schedule | ACAD-04 |
| HUD-ACAD-07 | Academic scope and permissions remain institution/branch aware | All four screens |
| HUD-ACAD-08 | Reusable shared components are used | 47 component instances |
| HUD-ACAD-09 | Four frames pass structural checks | Figma audit |
| HUD-ACAD-10 | Four frames are visually reviewed | Four Figma screenshots |
| HUD-ACAD-11 | Illustrative data is not represented as live academic data | This specification |

## 12. Completion status and boundaries

HUD-03.9 — Academic Structure, Courses and Scheduling Screens is complete and accepted as a desktop Figma screen-design baseline.

The Figma file contains four role-scoped desktop screens with reusable local component instances. They are not connected to FastAPI, do not persist academic changes, and do not run real schedule-conflict validation. Mobile layouts, detailed course editing forms, room availability calendars, drag-and-drop scheduling, and conflict-resolution workflows remain future design or implementation tasks.


## 13. Academic calendar domain-contract alignment

The academic data relationships and calendar lifecycle are specified in [HUD-ACA-005 — Academic Calendar, Stage, Enrolment and Lecture Domain Contract v0.1](../backend/HUD-ACA-005-academic-calendar-stage-and-enrollment-contract-v0.1.md).

The contract refines the meaning of the academic hierarchy shown in ACAD-01:
- Academic stages are shared at department level and reused across academic years.
- Each AcademicYear has separate term records for each stage.
- Specializations mapped to the same stage use the same term records and dates.
- Groups, student term enrolments, and course offerings must match both the term's year and stage.
- A shared actual lecture may be linked to offerings from different stages within the same year, subject to term-date and timetable validation.

This is a backend/domain alignment note. The existing four Figma frames and their frame IDs have not been modified or re-audited. A calendar-management visual extension remains a separate design task before frontend implementation.
