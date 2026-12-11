# HUD-03.8 — Attendance, Gate and Lecture Operations Screens

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.8 |
| Version | 1.0 |
| Status | ACCEPTED — attendance operations screen-design baseline |
| Date | 2026-12-11 |
| Figma Design file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |
| Figma page | Components & Screens |
| Related flows | HUD-02.3 — Data Flow & Component Interaction; HUD-03.1 — Identity and Onboarding User Flows |
| Related navigation | HUD-03.2 — Screen Inventory and Navigation Sitemap |
| Related layouts | HUD-03.3 — Layout and Page Template Catalogue |
| Related components | HUD-03.5 — Core Components Library |
| Related role dashboards | HUD-03.7 — Role-Based Workspace Dashboards |

## 1. Purpose and scope

This work item designs the principal screens for operational attendance workflows:
- Institution gate monitoring.
- Authorized manual attendance verification.
- Doctor lecture attendance and closure.
- Student personal attendance history.

The designs preserve the distinction between daily institution entry/exit and per-lecture attendance. They reflect the previously accepted attendance policies and use the shared Hudoorak AppShell and local Figma components.

These are desktop Figma screen designs. They do not implement attendance processing, device integration, camera recognition, offline synchronization, backend permissions, or real records.

## 2. Screen inventory

| Screen ID | Screen | Figma frame ID | Role | Dimensions |
|---|---|---|---|---:|
| ATT-01 | Gate Monitoring | `33:255` | Supervisor | 1440×960 |
| ATT-02 | Manual Attendance Verification | `33:322` | Supervisor | 1440×960 |
| ATT-03 | Lecture Attendance | `33:382` | Doctor | 1440×960 |
| ATT-04 | My Attendance | `33:451` | Student | 1440×960 |

All four frame IDs were re-read from the Figma file. Each frame contains the shared top header, role navigation, main workspace, and reusable component instances. No flattened image nodes are present in these frames.

## 3. ATT-01 — Gate Monitoring

Route:
- `/supervisor/gate`
- Related event history: `/supervisor/gate/events`

The screen provides:
- Current institution occupancy based on the last confirmed entry/exit state.
- Daily gate movement summary.
- Open attendance exceptions.
- Recent gate event list.
- Quick access to manual verification, exception review, and device/synchronization status.

The example event list includes:
- A recorded entry.
- A recorded exit.
- An entry without a corresponding registered exit, shown as an exception requiring review.

A missing exit must not be replaced with an assumed time. The system keeps the state unresolved and makes the exception visible to authorized supervisory staff.

The example values and student labels are illustrative. They are not actual campus attendance records.

## 4. ATT-02 — Manual Attendance Verification

Route:
- `/supervisor/manual-verification`

The screen organizes the restricted manual attendance workflow:

1. Enter the student's university number.
2. Select the approved identity evidence method: university card or student-number match.
3. Review the student's current institution gate state.
4. Select the operation: institution entry or institution exit.
5. Enter the reason for manual verification.
6. Submit the manual attendance operation.

The guidance panel reminds the operator to:
- Verify identity against the institution record.
- Review the current state to prevent invalid entry/exit transitions.
- Record a clear reason.
- Preserve the staff identity, action, timestamp, and reason in the audit trail.

The screen explicitly warns that manual attendance requires an authorized permission. Displaying the page does not grant the ability to record attendance.

The design shows an illustrative state in which the student is outside the institution. The implementation must derive the real state from the backend and must reject invalid transitions, including exit without a preceding entry.

## 5. ATT-03 — Lecture Attendance

Route:
- `/doctor/lectures/:lectureId/attendance`
- Lecture closure: `/doctor/lectures/:lectureId/close`

The screen contains:
- Lecture name, assigned room, time, and roster context.
- Student count and attendance indicators.
- Student list with readable attendance badges.
- Quick closure panel for the doctor.

The displayed rule is consistent with the accepted product policy:
- A student who arrives within the first 30 minutes from lecture start is present.
- Arrival after that grace period is late.
- The final absence state is not established until lecture end/closure and pending synchronization events have been considered.
- The doctor confirms lecture completion according to the assigned permission.

There is no per-lecture student checkout. The screen explicitly states that institution gate entry/exit is responsible for registering students' exits from the institution.

The student rows and times are illustrative examples only.

## 6. ATT-04 — My Attendance

Route:
- `/student/attendance`

The student view explicitly separates two records:

### 6.1 Daily institution attendance

This panel displays the student's own gate entry and exit history for the institution. It can show:
- Completed entry/exit pairs.
- An entry without a registered exit, marked for review.
- Multiple entry/exit cycles on the same day where applicable.

A missing exit remains unresolved. The UI must not invent an exit time or report an unverified completion.

### 6.2 Lecture attendance

This panel displays a separate attendance record for each lecture, with statuses such as present or late. It does not add a lecture checkout record.

A privacy message reminds the student that only their own records are visible. Backend ownership checks remain authoritative; the frontend must not rely on UI hiding to enforce this restriction.

## 7. Shared component and token usage

The screens reuse HUD-03.5 components:
- Card for summary indicators and content panels.
- NavigationItem for role navigation and active route.
- Badge for appropriate attendance states.
- Alert for exceptions, security, and attendance-rule guidance.
- Input and Button for restricted manual operations.

They use the HUD-03.4 semantic color, typography, spacing, and radius foundations. Attendance statuses include text labels and are not conveyed by color alone.

## 8. Attendance policy and security invariants

1. Institution gate attendance and lecture attendance are distinct event types and views.
2. Gate entry/exit can occur more than once during a day, subject to correct state transitions.
3. Exit without a valid preceding entry must be rejected and recorded as an exception.
4. Missing exit time is not fabricated; the record remains unresolved for supervisory handling.
5. Manual verification requires permission, approved identity evidence, a reason, and an audit record.
6. The backend is authoritative for tenant/branch scope, identity, and attendance state.
7. Duplicate event delivery must not create duplicate attendance records; the idempotency rules defined in HUD-02.3 remain applicable.
8. Offline events must preserve event time, received time, device identity, and synchronization status according to HUD-02.3.
9. A doctor may confirm lecture closure but does not create per-lecture checkout.
10. Absence must not become final until the lecture has ended/been closed and pending synchronization has been reviewed.
11. Student attendance views are restricted to the authenticated student's own records.
12. Images, embeddings, raw biometric payloads, and unnecessary personal data must not appear in general UI logs or unrestricted views.

## 9. Visual review and structural validation

The four screens were rendered and individually reviewed.

| Check | Result |
|---|---|
| Gate Monitoring | Rendered and visually reviewed |
| Manual Verification | Rendered, corrected for bottom-button clipping, and re-reviewed |
| Lecture Attendance | Rendered and visually reviewed |
| Student My Attendance | Rendered and visually reviewed |
| Shared header and role navigation | Present in all four |
| Role-specific screen content | Present in all four |
| Reusable components | Used across all four |
| Frame dimensions | 1440×960 for all |
| Component instances | 47 across the four frames |
| Flattened/image nodes | 0 across the four frames |
| Manual verification submit button | Confirmed within the resized form panel |
| Doctor no-checkout rule | Explicitly represented |
| Daily gate vs lecture distinction | Explicitly represented |

The manual-verification panel was initially too short and clipped its final button. The form and guidance panels were resized, and the corrected screen was rendered again. The submit button is now fully visible within the panel.

## 10. Acceptance criteria

| ID | Acceptance criterion | Evidence |
|---|---|---|
| HUD-ATT-01 | Supervisor can inspect gate status and recent events | ATT-01 |
| HUD-ATT-02 | Missing exit is shown as an exception without an invented time | ATT-01, ATT-04 |
| HUD-ATT-03 | Manual verification captures student identity evidence and reason | ATT-02 |
| HUD-ATT-04 | Manual verification is presented as a restricted action | ATT-02 |
| HUD-ATT-05 | Doctor can inspect the assigned lecture roster and attendance state | ATT-03 |
| HUD-ATT-06 | The 30-minute grace rule is visible in lecture attendance context | ATT-03 |
| HUD-ATT-07 | Lecture closure is separate from student checkout | ATT-03 |
| HUD-ATT-08 | Student's daily gate attendance and lecture attendance are separate | ATT-04 |
| HUD-ATT-09 | Student attendance view is limited to own records | ATT-04 |
| HUD-ATT-10 | All four screens pass structural checks | Figma audit |
| HUD-ATT-11 | All four screens are visually reviewed | Figma screenshots |
| HUD-ATT-12 | Static Figma design is not misrepresented as implemented functionality | This specification |

## 11. Completion status and boundaries

HUD-03.8 — Attendance, Gate and Lecture Operations Screens is complete and accepted as a desktop Figma screen-design baseline.

The Figma file contains the four reviewed screens and their reusable component instances. They are static design assets. They do not connect to FastAPI, read live attendance records, operate cameras/devices, run offline synchronization, perform manual verification, calculate attendance, or write audit records.

Mobile versions, detailed data tables/filters, exception-resolution dialogs, real API integration, and operational frontend behavior remain future design/engineering work.
