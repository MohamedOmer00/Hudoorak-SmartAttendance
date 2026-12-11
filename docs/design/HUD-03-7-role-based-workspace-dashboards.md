# HUD-03.7 — Role-Based Workspace Dashboards

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.7 |
| Version | 1.0 |
| Status | ACCEPTED — role dashboard screen-design baseline |
| Date | 2026-12-11 |
| Figma Design file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |
| Figma page | Components & Screens |
| Related navigation | HUD-03.2 — Screen Inventory and Navigation Sitemap |
| Related layouts | HUD-03.3 — Layout and Page Template Catalogue |
| Related foundations | HUD-03.4 — Design System Foundations v1.1 |
| Related components | HUD-03.5 — Core Components Library |
| Related authentication screens | HUD-03.6 — Authentication and Registration Screens |

## 1. Purpose and scope

This specification defines the first desktop workspace dashboard screens for the six Hudoorak role groups. Each dashboard reuses the same AppShell structure while presenting role-appropriate navigation, context, KPIs, activity, and quick actions.

The dashboards are designed for the 1440×960 desktop canvas in the current Figma file. They are screen-design baselines, not complete operational modules and not frontend implementation.

## 2. Shared dashboard shell

All six dashboards share the following structure:

1. **Top header** — Hudoorak identity, active institution/branch context, language control, and account/user label.
2. **Main workspace** — role-specific title and description, three KPI cards, an activity/overview panel, and a quick-actions panel.
3. **Right-side navigation** — Arabic RTL navigation with an active item and role-specific routes.
4. **Scope indication** — active institution/branch or personal account context is displayed where it affects the visible data.

The dashboard shell is one shared design pattern; the contents and route permissions differ by active membership.

### 2.1 Reused component assets

The dashboards reuse the HUD-03.5 component library:
- `Card` for KPI summaries.
- `NavigationItem` for sidebar entries and active-route state.
- `Badge` for applicable student attendance and request statuses.

The Figma audit found 57 component instances across the six dashboards:
- 18 Card instances (three per dashboard).
- 37 NavigationItem instances.
- 2 Badge instances in the Student dashboard.

## 3. Dashboard inventory

| Role | Figma frame ID | Dimensions | Navigation items |
|---|---|---:|---:|
| Platform administrator | `31:174` | 1440×960 | 7 |
| Institution administrator | `31:239` | 1440×960 | 7 |
| Branch administrator | `31:306` | 1440×960 | 7 |
| Doctor | `31:373` | 1440×960 | 4 |
| Supervisor | `31:432` | 1440×960 | 6 |
| Student | `31:497` | 1440×960 | 6 |

All six frames were re-read from Figma. Each has a shared header, workspace body, main content region, right navigation sidebar, three KPI cards, and detail panels.

## 4. Role-specific content

### 4.1 Platform administrator

Purpose: cross-platform oversight without bypassing institution-specific boundaries.

KPI examples:
- Active institutions.
- Active accounts.
- Overall service health.

Activity panel:
- Recent institution updates.
- Subscription renewal follow-up.
- System service checks.

Quick actions:
- Add institution.
- Manage subscriptions.
- Review global audit events.

Navigation:
- Overview.
- Institutions.
- Subscriptions.
- Users.
- System Health.
- Audit Log.
- Settings.

Any support access to institution data must remain purpose-limited, explicitly authorized, and audited. A platform dashboard must not be treated as unrestricted access to every institution's private records.

### 4.2 Institution administrator

Purpose: manage the institution and its authorized branches.

KPI examples:
- Registered students.
- Branch count.
- Attendance indicators.

Activity panel:
- Branch operational status.
- Academic structure and timetable readiness.
- Approved attendance-device connectivity.

Quick actions:
- Manage branches.
- Manage users and invitations.
- Prepare schedules.
- Institution reports.

Navigation:
- Overview.
- Branches.
- Users.
- Academic Structure.
- Schedules.
- Attendance.
- Reports.

All data must be restricted to the active institution and branches the administrator is authorized to manage.

### 4.3 Branch administrator

Purpose: monitor and manage day-to-day operations within the active branch.

KPI examples:
- Branch students.
- Connected devices.
- Attendance exceptions.

Activity panel:
- Main entry gate/device status.
- Today's schedule.
- Pending synchronization activity.

Quick actions:
- Manage branch users.
- Manage rooms and devices.
- Monitor attendance.
- Branch reports.

Navigation:
- Overview.
- Users.
- Rooms.
- Devices.
- Schedules.
- Attendance.
- Reports.

A branch administrator must not receive institution-wide permissions merely because the same web shell is reused.

### 4.4 Doctor

Purpose: display assigned courses, lectures, rosters, and lecture attendance.

KPI examples:
- Lectures today.
- Expected students according to assigned rosters.
- Lectures awaiting closure.

Activity panel:
- Today's assigned lectures with time and room.
- Current or upcoming lecture state.

Quick actions:
- View schedule.
- Open lecture roster.
- Confirm lecture completion.

The lecture-completion action closes the lecture workflow only. It must not create a per-lecture student checkout event. Institution gate entry/exit remains separate.

Navigation:
- Overview.
- My Schedule.
- Courses.
- My Lectures.

### 4.5 Supervisor

Purpose: monitor the institution gate and operational attendance exceptions.

KPI examples:
- Current inside count, based on recorded state.
- Gate events today.
- Exceptions requiring review.

Activity panel:
- Gate/device status.
- Manual attendance verification events requiring reason and audit.
- Synchronization backlog/conflicts.

Quick actions:
- Monitor gate.
- Manual verification.
- Review exceptions.
- Review synchronization status.

Navigation:
- Overview.
- Institution Gate.
- Manual Verification.
- Exceptions.
- Devices.
- Synchronization.

Manual verification is restricted. The backend must verify permission, approved identity evidence, reason, and audit requirements. The dashboard must not imply that opening the manual-verification page grants permission to write attendance.

### 4.6 Student

Purpose: show personal schedule, attendance, requests, and notifications.

KPI examples:
- Personal attendance summary.
- Upcoming lectures.
- Personal request statuses.

Activity panel:
- Next assigned lecture.
- Latest personal attendance state.
- Latest personal request.

Quick actions:
- My Schedule.
- My Attendance.
- My Requests and Excuses.
- Optional Face Consent.

Navigation:
- Overview.
- My Schedule.
- My Attendance.
- My Requests.
- Notifications.
- Security.

Students must only see their own authorized records. The Student dashboard must not reveal another student's profile, attendance history, staff-only notes, biometric records, or institution-wide reports.

## 5. Data and content treatment

All numerical values and named records visible in the Figma dashboard screens are illustrative design content only. They are not live database values and must not be copied into production as defaults.

At implementation time:
- KPI values are fetched from authorized backend endpoints.
- Every query is scoped by the verified active membership and organization/branch context.
- Student queries are restricted to the authenticated student's own records.
- Device, synchronization, and service-health states must show last-updated/connection context so stale data is not presented as current.
- Attendance decisions and lecture closure states come from backend domain rules, not from frontend calculations.

## 6. Visual review and structural validation

All six dashboard frames were rendered and visually reviewed.

| Check | Result |
|---|---|
| Role dashboards | 6 |
| Shared top header | Present in all 6 |
| Main workspace + right sidebar | Present in all 6 |
| KPI card row | 3 reusable Card instances per dashboard |
| Activity/overview panel | Present in all 6 |
| Quick-actions panel | Present in all 6 |
| Role-specific navigation | 37 NavigationItem instances |
| Status examples | 2 Badge instances in Student dashboard |
| Total reusable component instances | 57 |
| Frame dimensions | 1440×960 for all dashboards |
| Structural audit | Passed for all six frames |

The six screenshots were individually inspected. The desktop layouts showed no major clipping or overlap in the main title, KPI cards, side navigation, and activity/action panels.

## 7. Accessibility, localization, and responsive boundaries

- Arabic is displayed RTL with Noto Sans Arabic.
- English remains available through the shared language control.
- Status examples include readable labels, not color alone.
- Navigation indicates the active section.
- Role names and active institutional context are visible.
- The design targets the HUD-03.4 WCAG 2.2 AA foundation, but full component/keyboard/screen-reader conformance must be tested during implementation.
- These six dashboards are desktop designs. Responsive tablet/mobile dashboard layouts are not included in HUD-03.7 and must be designed in a later responsive workspace task before frontend production acceptance.

## 8. Security and authorization invariants

1. The active membership and tenant context are established and verified by the backend.
2. Sidebar visibility is a navigation aid, not a permission boundary.
3. Every dashboard data request is independently authorized by FastAPI.
4. Platform, institution, and branch scopes remain separate.
5. Doctor access is limited to assigned courses, lectures, and rosters.
6. Supervisor operations require explicit permissions and audit evidence.
7. Student pages and summaries are restricted to the student's own data.
8. A dashboard must not expose internal error details or sensitive biometric data.

## 9. Acceptance criteria

| ID | Acceptance criterion | Evidence |
|---|---|---|
| HUD-DASH-01 | Six role-specific dashboard designs exist | Figma frames 31:174 through 31:497 |
| HUD-DASH-02 | All dashboards share one visual AppShell pattern | Structural audit |
| HUD-DASH-03 | Every dashboard contains three KPI cards | 18 Card instances |
| HUD-DASH-04 | Every role has distinct navigation content | 37 NavigationItem instances |
| HUD-DASH-05 | Doctor panel preserves lecture-only closure | Doctor quick-action content and rule in this spec |
| HUD-DASH-06 | Supervisor panel represents gate, manual verification, exceptions, and sync | Supervisor frame |
| HUD-DASH-07 | Student panel represents own attendance, upcoming lectures, and requests | Student frame |
| HUD-DASH-08 | Student status examples have text labels | Badge instances and screenshot |
| HUD-DASH-09 | Frames pass structural review | Six-frame audit |
| HUD-DASH-10 | Screens are visually inspected | Six Figma screenshots |
| HUD-DASH-11 | Illustrative data is not presented as live data | Content/data treatment section |
| HUD-DASH-12 | Frontend implementation is not claimed | Boundaries in this specification |

## 10. Completion status and boundaries

HUD-03.7 — Role-Based Workspace Dashboards is complete and accepted as a desktop Figma design baseline for all six role groups.

The Figma file contains six 1440×960 dashboard frames using the shared HUD-03.5 component library. The designs are static and illustrative. They do not implement routing, responsive tablet/mobile dashboards, API integration, live KPIs, permission checks, or business workflows.

The next role-specific design tasks can proceed into operational feature screens (attendance, lecture management, gate monitoring, reports, and student self-service). Production frontend implementation remains a separate engineering phase.
