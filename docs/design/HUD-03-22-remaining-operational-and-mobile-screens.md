# HUD-03.22 — Remaining Operational Screens and Mobile Journeys

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.22 |
| Version | 1.0 |
| Status | ACCEPTED — screen coverage baseline; functional and per-frame visual verification remain implementation/review tasks |
| Date | 2026-12-12 |
| Related work | HUD-03.8 Attendance Operations; HUD-03.10 Devices; HUD-03.14 Support; HUD-03.15 Excuses; HUD-03.16 Profile; HUD-03.21 Biometric Journey |
| Figma file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |

## 1. Purpose

Close high-value route-coverage gaps found in the comprehensive design review. The goal is to make required journeys understandable and traceable, not to maximize the number of screens.

The additional screens use the existing Hudoorak type, color, navigation, card, alert, badge, and button patterns. They are editable Figma design assets; they do not implement APIs or actual data operations.

## 2. New desktop operational screens

| Screen | Figma frame | Purpose / key boundary |
|---|---|---|
| Platform Subscriptions and Plans | 77:1578 | Plans and institution subscriptions; financial/sample values explicitly illustrative pending billing integration |
| Platform System Health | 77:1652 | API, database, AI engine, sync, devices, notifications; status is not live until connected to monitoring sources |
| Platform User Directory | 77:1720 | Account-level platform administration; separates account from memberships and limits support access |
| Supervisor Gate Event History | 77:1799 | Filter/review gate entry and exit events and sync status; no inferred checkout timestamps |
| Supervisor Attendance Exceptions | 77:1868 | Human review of missing exit, duplicate/conflicting events, late sync, and identity exceptions |
| Support Ticket Detail | 77:1926 | Ticket context, conversation, reply, least-privilege support boundary |

## 3. New shared and mobile screens

| Screen | Figma frame | Purpose / mapped route |
|---|---|---|
| Language Preferences — Mobile | 77:1978 | /app/settings/language |
| Access Denied 403 | 77:2001 | /403 |
| Not Found 404 | 77:2014 | /404 |
| Maintenance Mode | 77:2025 | /maintenance |
| Student Weekly Schedule — Mobile | 77:2036 | /student/schedule |
| My Attendance — Mobile | 77:2059 | /student/attendance |
| Student Notifications — Mobile | 77:2082 | /student/notifications |
| Student Attendance Excuse — Mobile | 77:2105 | /student/excuses/new |
| Supervisor Gate Monitoring — Mobile | 77:2128 | /supervisor/gate |
| Doctor Lecture Attendance — Mobile | 77:2151 | /doctor/lectures/:lectureId/attendance |

These mobile screens are 390×844. Desktop administration pages remain optimized for larger working areas; the most frequent student, supervisor, and doctor journeys now have dedicated mobile design references.

## 4. Critical behavior represented

### 4.1 Platform subscription and user administration

- Platform-only operations are separated from institution workspaces.
- Subscription cards and rows are sample content only; prices, dates, and plan entitlements must be loaded from an approved subscription service.
- Platform user account management does not imply unrestricted visibility into institution attendance or biometric data.
- Support access remains explicit, purpose-limited, scope-limited, least-privilege, and audited.

### 4.2 System health

The screen separates monitoring domains: API, database, biometric engine, offline synchronization, devices/cameras, and notification provider. The design explicitly labels the state as illustrative/not connected until live monitoring sources are implemented.

### 4.3 Gate events and exceptions

- The event history distinguishes event type, attendance point, device, and sync status.
- Duplicate/conflicting and delayed events require sequence/idempotency review; the UI must not invent or silently adjust event times.
- “Entry without recorded exit” is an exception, not an inferred exit. No default checkout time is generated.
- Exception decisions require permission, reason, scope checks, and an audit record.

### 4.4 Support tickets

- The support agent receives only the minimum context required for the ticket.
- Support does not have automatic access to biometric samples, embeddings, or unrestricted attendance histories.
- Replies must not request passwords, authentication tokens, raw face images, or biometric templates.
- Support grant and access scope remain backend-authorized and auditable.

### 4.5 Mobile student/supervisor/doctor journeys

- Student schedule displays published timetable information only.
- Student attendance is restricted to the authenticated student's own records.
- Gate monitoring distinguishes confirmed events, device/sync state, and exceptions.
- Student excuse submission is a request; submission is not approval.
- Doctor mobile attendance shows assigned lecture context and roster. Doctor confirms lecture completion only; this does not add a per-lecture checkout operation.
- Language preference changes the user's UI direction and language; mixed-direction fields such as phone numbers and identifiers retain deliberate direction handling.

### 4.6 Shared error states

- 403 does not disclose protected resource details or substitute for backend authorization.
- 404 safely represents an unavailable/non-disclosable resource.
- Maintenance mode explains that unsaved/uncertain attendance actions must be reconciled before retry; it does not imply a failed event was recorded.
- Shared error pages remain neutral and do not expose tenant data.

## 5. Structural verification

The full Figma page currently contains 89 top-level screen frames and 10 component sets. The post-repair audit covered all frames and found:
- zero empty or generic placeholder text nodes;
- zero image-filled nodes;
- zero orphan component instances;
- zero remaining nested-boundary overflow findings;
- all 16 frames in this work item remain editable and use existing reusable component instances.

The new frames are primarily native editable Figma text, frames, and component instances. Sample values and status indicators are illustrative; they are not live operational data.

### Visual verification limitation

The Figma MCP screenshot quota was reached before individual screenshots of every newly added screen could be rendered. Visual review was therefore sampled on available screenshots from the biometric consent/capture/withdrawal journey and the HUD-03.20 screens. The remaining new frames have structural verification; a final screenshot-by-screenshot visual pass remains to be completed when the Figma screenshot quota is available again. This document does not claim every frame has individually passed visual review.

## 6. Acceptance criteria

| ID | Criterion |
|---|---|
| HUD-GAP-01 | Platform subscriptions, system health, and platform user screens exist |
| HUD-GAP-02 | Supervisor gate event history and exception review screens exist |
| HUD-GAP-03 | Support ticket detail preserves limited support access boundaries |
| HUD-GAP-04 | Shared 403, 404, and maintenance states are represented |
| HUD-GAP-05 | Student has dedicated mobile schedule, attendance, notifications, and excuse journeys |
| HUD-GAP-06 | Supervisor has a dedicated mobile gate-monitoring experience |
| HUD-GAP-07 | Doctor has a dedicated mobile lecture-attendance experience |
| HUD-GAP-08 | New routes are included in HUD-03.2 |
| HUD-GAP-09 | Sample operational data is not presented as live/confirmed data |
| HUD-GAP-10 | No route presence or hidden menu item is described as authorization |
| HUD-GAP-11 | Structural audit passes with no placeholders, images, orphan instances, or nested overflow |

## 7. Deferred implementation and non-goals

- Billing and subscription service integration.
- Live health telemetry/monitoring.
- Live gate-event ingestion and synchronization.
- Support ticket persistence, assignment, and message delivery.
- Data-backed timetable/attendance/notification/exception API integration.
- Functional camera, biometric, and manual attendance operations.
- Interactive Figma prototype wiring and full device/browser responsive testing.
- Complete WCAG 2.2 AA conformance assessment of an interactive implementation.

## 8. Completion boundary

HUD-03.22 is accepted as a screen-coverage design baseline with the visual-verification limitation above. It does not claim backend routes, APIs, React screens, live data, or working interactions have been implemented.
