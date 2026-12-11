# HUD-03.3 — Layout and Page Template Catalogue

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.3 |
| Version | 1.0 |
| Status | ACCEPTED — layout and page-template baseline |
| Date | 2026-12-11 |
| Related architecture | ADR-HUD-002-002 — Web Frontend Architecture |
| Related navigation | HUD-03.2 — Screen Inventory and Navigation Sitemap |
| Related flows | HUD-03.1 — Identity and Onboarding User Flows |

## 1. Purpose

Define the reusable layout system and page-template catalogue for the Hudoorak web application. The objective is to give all six role workspaces a consistent interaction model while avoiding duplicated applications and duplicated page structures.

This document establishes layout responsibilities, page-template patterns, responsive navigation behavior, and shared states. It is a structural design specification, not a pixel-perfect visual design system and not an implementation record.

## 2. Design principles

1. One React application serves all six role groups.
2. Public, authentication, invitation/registration, and authenticated workspaces have distinct layout responsibilities.
3. Authenticated workspaces share one AppShell; navigation content is generated from the verified active membership and granted permissions.
4. Reusable page templates are preferred over one-off page layouts.
5. Data scope and action authorization are enforced by FastAPI, not by layout or navigation visibility.
6. Arabic and English must work across all layouts, including RTL and LTR direction.
7. The same route tree and active membership context apply on desktop, tablet, and phone.
8. Responsive behavior changes presentation, not permissions or route identity.
9. Every data-driven page provides consistent loading, empty, error, access-denied, and retry behavior.
10. Accessibility and keyboard operation are requirements of shared layout components, not optional page-level enhancements.

## 3. Application layout architecture

### 3.1 PublicLayout

Used for pages that do not require an authenticated session, such as public entry/help pages where available.

Responsibilities:
- Present the Hudoorak public identity and minimal navigation.
- Provide a clear route to sign-in.
- Keep the layout lightweight and responsive.
- Avoid exposing authenticated navigation or private user data.

### 3.2 AuthLayout

Used for sign-in, password recovery, contact verification, and MFA challenge screens.

Responsibilities:
- Provide a focused form container with minimal surrounding navigation.
- Support clear field labels, validation messages, and recovery guidance.
- Display safe, generic authentication failures.
- Preserve only safe return-route information after sign-in.
- Prevent multiple form submissions while a request is pending.
- Support RTL/LTR and keyboard use.

### 3.3 Invitation and Registration Layout

Used for staff invitation acceptance and student registration.

Responsibilities:
- Explain the current step and required evidence.
- Distinguish student registration from staff invitation acceptance.
- Display pending/review/accepted/rejected states.
- Avoid exposing account-existence details before identity verification.
- Provide an accessible progress and error experience.
- Keep invitation tokens one-time and backend-validated; the layout does not itself grant access.

### 3.4 Authenticated AppShell

All private workspaces use a shared authenticated application shell.

Core regions:
- Header: user account menu, notification access, and global utilities.
- Active context area: verified organization and branch selector when applicable.
- Workspace navigation: permission-aware navigation for the current active membership.
- Breadcrumbs: current location within the route tree.
- Main content region: route-specific page template.
- Global feedback region: notifications/toasts, connectivity status, and recoverable messages.
- Footer or compact system information where useful.

Responsibilities:
- Display current user and verified context clearly.
- Let eligible users switch only among memberships the backend confirms are active.
- Recompute context-dependent navigation after a successful context change.
- Invalidate cached tenant/branch-scoped frontend data on context change.
- Keep layout and navigation consistent across all six role groups.
- Never treat a hidden link or disabled control as a substitute for backend authorization.

### 3.5 ErrorLayout

Used for:
- 403 Access Denied.
- 404 Not Found.
- Unexpected application errors.
- Safe request failure pages where a full content layout is not appropriate.

Responsibilities:
- Explain the problem without disclosing hidden cross-tenant resources.
- Provide a safe return path.
- Show a request/correlation reference where available and safe.
- Avoid displaying stack traces, internal server paths, or sensitive details.

### 3.6 MaintenanceLayout

Used when the service or a defined subsystem is intentionally unavailable for maintenance.

Responsibilities:
- Communicate the service state and expected next action without promising an unsupported recovery time.
- Preserve accessible typography, contrast, and language direction.
- Distinguish full platform maintenance from a degraded optional capability such as face recognition.

### 3.7 Loading fallback

Used for route-level lazy loading and data transitions.

Responsibilities:
- Show a lightweight progress indicator or skeleton consistent with the page template.
- Reserve layout space where possible to reduce visual movement.
- Never display stale or cached data as though it were current after a failed refresh.
- Respect reduced-motion preferences where animation is used.

## 4. Authenticated navigation behavior

### 4.1 Desktop — 1024 CSS px and wider

- Persistent sidebar for primary workspace navigation.
- Top header for account, notification, language, and active context controls.
- Main content uses a constrained, readable working width when suitable.
- Dense administrative tables may use the available horizontal workspace.
- Sidebar may collapse to icon-only mode only if labels remain available to assistive technology and keyboard users.

### 4.2 Tablet — 640 to 1023 CSS px

- Collapsible sidebar.
- Compact header.
- Main content uses a narrower responsive grid.
- Filters and action groups may wrap or move into a dedicated filter panel.
- Tables use responsive column priority or contained horizontal scrolling.

### 4.3 Phone — below 640 CSS px

- Compact header.
- Navigation drawer opened through an accessible menu control.
- Primary content is arranged in a single-column flow.
- Forms stack fields and actions vertically.
- Tables switch to a deliberate responsive representation or contained scrolling.
- Important actions remain reachable without relying on hover.
- The same route tree and active membership context are preserved.

The breakpoint values are design baselines for implementation and must be validated against real devices and content. They are not authorization boundaries.

## 5. Reusable page-template catalogue

### 5.1 Dashboard Template

Structure:
- Page title and active scope.
- Primary KPI cards.
- Trends or charts when they add useful information.
- Recent activity or important exceptions.
- Scoped filters and date range controls.

Used by:
- Platform administrator dashboard.
- Institution administrator dashboard.
- Branch administrator dashboard.
- Doctor dashboard.
- Supervisor dashboard.
- Student dashboard.

KPI values must be derived from authorized backend data and reflect the active tenant/branch context.

### 5.2 Management List Template

Structure:
- Page title and primary action.
- Search and filters.
- Table on wide screens or responsive cards/contained scroll on narrow screens.
- Status indicators with text labels.
- Pagination or controlled incremental loading.
- Per-row action menu based on actual grants.
- Empty, loading, error, and no-results states.

Used by:
- Users, branches, courses, rooms, devices, subscriptions, reports, audit events, and other administrative collections.

Bulk actions must be confirmed and authorized server-side for the selected records.

### 5.3 Record Detail Template

Structure:
- Breadcrumb and record title.
- Main status and contextual summary.
- Tabs or grouped information sections where needed.
- History/activity region when permitted.
- Explicit actions with clear confirmation for sensitive operations.

Used by:
- Institution, branch, user, student, course, room, device, lecture, and subscription details.

The backend validates resource visibility and membership scope even when the route parameter is valid.

### 5.4 Create and Edit Form Template

Structure:
- Page title and context.
- Grouped form sections.
- Persistent labels and field descriptions.
- Inline validation and form-level errors.
- Save/submit and cancel actions.
- Unsaved-change warning for long forms where appropriate.

Used by:
- Account/profile updates, academic records, schedules, rooms, devices, settings, requests, and administrative forms.

Client validation improves usability; backend validation remains authoritative.

### 5.5 Schedule and Calendar Template

Structure:
- Date range and navigation.
- Calendar/list view switch.
- Filters for course, branch, room, or assigned person as permitted.
- Session/lecture detail panel.
- Conflict and unavailable-state messaging.

Used by:
- Institution and branch scheduling.
- Doctor timetable.
- Student timetable.

The template must handle narrow screens without making schedule details inaccessible.

### 5.6 Operational Monitoring Template

Structure:
- Operational status summary.
- Event or work queue.
- Filters and date/time range.
- Device/synchronization state where relevant.
- Exceptions needing review.
- Restricted actions with reason and confirmation.
- Clear last-updated/connection state.

Used by:
- Supervisor gate monitoring.
- Entry/exit event history.
- Manual verification.
- Exception management.
- Device health and synchronization.
- Institution/platform operational oversight where granted.

The UI must distinguish current server-confirmed status from stale or cached information.

### 5.7 Student Self-service Template

Structure:
- Personal context and current status.
- Personal records and permitted requests.
- Simple single-column presentation on mobile.
- Clear request status and next action.
- Privacy-sensitive data omitted unless needed for the student's own task.

Used by:
- Student profile, attendance, excuses, requests, biometric consent, notifications, and security pages.

Students may view only their own permitted records. This restriction is enforced by the backend.

## 6. Template-to-workspace mapping

| Workspace | Primary templates |
|---|---|
| Platform administrator | Dashboard, Management List, Record Detail, Create/Edit Form, Operational Monitoring |
| Institution administrator | Dashboard, Management List, Record Detail, Create/Edit Form, Schedule/Calendar, Operational Monitoring |
| Branch administrator | Dashboard, Management List, Record Detail, Create/Edit Form, Schedule/Calendar, Operational Monitoring |
| Doctor | Dashboard, Schedule/Calendar, Record Detail, Operational Monitoring for assigned lecture attendance |
| Supervisor | Dashboard, Operational Monitoring, Record Detail, restricted verification forms |
| Student | Dashboard, Student Self-service, Record Detail, Create/Edit Form for permitted requests |

Pages may combine more than one template, but the shared shell and global states remain consistent.

## 7. Shared interaction and component regions

The following regions are shared layout concerns and will later be represented by reusable React components:
- Application header.
- Active organization/branch context selector.
- Primary sidebar and mobile navigation drawer.
- Breadcrumbs.
- Page header and action area.
- Filter/search toolbar.
- KPI/statistic card region.
- Data table and responsive list region.
- Status badge with text.
- Pagination.
- Form field, help text, and validation message.
- Confirmation dialog.
- Toast/alert region.
- Loading skeleton.
- Empty state.
- Error/retry state.
- Permission-denied state.
- Connectivity indicator.

The final component API, variants, and visual tokens belong to the UI component/design-system work. This catalogue defines structural responsibility only.

## 8. Accessibility and localization invariants

- All layout regions must support Arabic RTL and English LTR.
- Navigation must be keyboard-operable with visible focus.
- The mobile navigation drawer must support focus management, escape/close behavior, and return focus to its trigger.
- Headings must follow a logical hierarchy.
- Form controls must have programmatic labels and understandable error associations.
- Notifications and status changes must be announced appropriately to assistive technology.
- Color must not be the only status indicator.
- Contrast, zoom, reflow, target size, and reduced-motion considerations must satisfy the WCAG 2.2 AA target.

## 9. Global state handling

Every template inherits shared handling for:
- Loading and background refresh.
- Empty data and empty search result.
- Validation failure.
- Authentication failure and expired session.
- Access denied and not found.
- Conflict and rate-limit response.
- Network loss and timeout.
- Backend unavailable/degraded capability.
- Maintenance.

A biometric/AI subsystem failure must not make unrelated account, academic, or reporting pages appear unavailable when their own dependencies are healthy.

## 10. Figma diagrams

The following diagrams have been added to the existing Hudoorak FigJam file and visually reviewed:

1. HUD-03.3 — Application Layout Architecture.
2. HUD-03.3 — Responsive Workspace Navigation.
3. HUD-03.3 — Reusable Page Template Catalogue.

FigJam file: https://www.figma.com/board/jkGakErjj7kCn0JNPeAFmI

## 11. Acceptance criteria

| ID | Acceptance criterion | Expected evidence |
|---|---|---|
| HUD-LAYOUT-01 | Public, authentication, invitation/registration, authenticated, error, and maintenance layouts have distinct responsibilities | Layout review |
| HUD-LAYOUT-02 | All six workspaces reuse one authenticated AppShell | Component architecture review |
| HUD-LAYOUT-03 | Active organization/branch context is visible where it affects data | Context-switch design test |
| HUD-LAYOUT-04 | Context switching invalidates tenant/branch-scoped cached queries | Frontend integration test |
| HUD-LAYOUT-05 | Desktop, tablet, and phone have defined navigation behavior | Responsive prototype/test |
| HUD-LAYOUT-06 | Seven reusable page-template patterns are defined | Template review |
| HUD-LAYOUT-07 | Every template supports loading, empty, error, and permission states | Component tests |
| HUD-LAYOUT-08 | RTL/LTR works in shared layouts and templates | Localization test |
| HUD-LAYOUT-09 | Navigation drawer supports keyboard and focus behavior | Accessibility test |
| HUD-LAYOUT-10 | Backend remains authoritative for every protected action | API authorization tests |
| HUD-LAYOUT-11 | Student self-service pages expose only own records | Ownership/tenant test |
| HUD-LAYOUT-12 | Responsive tables/forms retain access to primary information and actions | Visual/responsive tests |

These are acceptance criteria for future implementation; they are not results of executed frontend tests.

## 12. Completion status

HUD-03.3 — Layout and Page Template Catalogue is complete and accepted as a structural design baseline.

The three FigJam diagrams were reviewed for hierarchy, readable labels, and non-overlapping flow. The document distinguishes reusable layout/template structure from the final visual design system and from implementation.

No React source, UI components, styling packages, or application routes have been created or installed as part of this work item.
