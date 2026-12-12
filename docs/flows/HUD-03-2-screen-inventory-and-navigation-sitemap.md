# HUD-03.2 — Screen Inventory and Navigation Sitemap

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.2 |
| Version | 2.0 |
| Status | ACCEPTED — expanded HUD-03.21 biometric and HUD-03.22 operational/mobile routes |
| Date | 2026-12-12 |
| Related requirements | HUD-01 — Roles, Memberships, Tenant Isolation, Academic Operations, Attendance, Reports, Biometric Consent |
| Related architecture | ADR-HUD-002-001, ADR-HUD-002-002, ADR-HUD-002-003 |
| Related flow specification | HUD-03.1 — Identity and Onboarding User Flows |

## 1. Purpose

Define the screen inventory and navigation route catalogue for the Hudoorak web application. The design uses one web application with shared public/authentication routes and role-aware authenticated workspaces. It does not create separate applications for the six role groups.

The route inventory is a UI navigation contract. A route name, hidden menu item, or frontend guard does not grant authorization. FastAPI remains authoritative for every protected resource and operation.

## 2. Navigation principles

1. One Hudoorak web application serves all six role groups.
2. An authenticated user may have more than one membership or role context.
3. The active organization and branch context must be visible wherever it affects the scope of the displayed data.
4. Navigation is derived from the verified active membership and granted permissions, not from a role name supplied by the browser.
5. Every API operation independently checks authentication, permission, organization scope, branch scope, and resource visibility in the backend.
6. Directly opening a URL, changing a route parameter, or editing browser state cannot bypass backend authorization.
7. Student self-service routes expose only the student's own records and permitted actions.
8. Shared layouts, breadcrumbs, loading states, errors, and notification surfaces are reused across the application.
9. Page components are loaded lazily by feature/route where appropriate.
10. Route parameters identify requested resources; the backend validates that each resource belongs to the active authorized scope.

## 3. Application route hierarchy

The conceptual hierarchy is:

- Public and onboarding routes.
- Authentication and account recovery routes.
- Invitation acceptance routes.
- Shared authenticated shell.
- Platform administration workspace.
- Institution administration workspace.
- Branch administration workspace.
- Doctor workspace.
- Supervisor workspace.
- Student workspace.
- System error and maintenance routes.

### 3.1 Public, authentication, and shared routes

| Route | Screen | Access and purpose |
|---|---|---|
| `/auth/sign-in` | Sign in | Public; authenticate using email or phone and password |
| `/auth/forgot-password` | Forgot password | Public; start approved account recovery |
| `/auth/reset-password` | Reset password | Public through a valid recovery challenge |
| `/auth/verify-contact` | Verify contact | Public through a valid verification challenge |
| `/auth/mfa` | Multi-factor verification | Public only within a valid pending authentication challenge |
| `/invite/:token` | Accept invitation | Public entry point; backend validates one-time invitation token |
| `/register/student` | Student registration | Public; submit a student registration request or begin preloaded-record linking |
| `/register/student/status` | Registration status | Applicant access after verifying the required contact/challenge |
| `/403` | Access denied | Shared error route |
| `/404` | Not found | Shared error route |
| `/maintenance` | Maintenance | Shared service-state route |

### 3.2 Shared authenticated routes

All shared routes require an authenticated session and a verified active membership context appropriate to the requested operation.

| Route | Screen | Purpose |
|---|---|---|
| `/app` | Role-aware dashboard entry | Redirect to the default dashboard allowed by the active membership; do not show an unscoped generic data view |
| `/app/profile` | My profile | View/update permitted personal details |
| `/app/security` | Account security | Password, MFA, contact verification, and security settings |
| `/app/security/sessions` | Active sessions | Review and revoke the user's own authenticated sessions |
| `/app/notifications` | Notifications | Shared notification center |
| `/app/help` | Help and support | Help articles, current support requests, and support entry |
| `/app/help/new` | Create support request | Submit a support ticket under the authenticated user's account |\n| `/app/help/tickets/:ticketId` | Support ticket detail | Review the user's own support request and its authorized conversation; platform support has a separate purpose-limited view |
| `/app/settings/language` | Language settings | Arabic/English preference and RTL/LTR display setting |

The common shell includes the active user/account control, active organization/branch context where relevant, primary navigation, notification access, breadcrumbs, and a consistent error/loading region.

## 4. Role-specific screen inventory

These are the baseline route paths. The active membership, permissions, and resource scope determine whether an item appears in navigation and whether the backend grants the requested operation.

### 4.1 Platform administrator

| Route | Screen |
|---|---|
| `/platform/dashboard` | Platform overview |
| `/platform/organizations` | Institution directory and institution details |
| `/platform/organizations/new` | Create an institution through the authorized platform administration workflow |
| `/platform/organizations/:organizationId` | Institution detail and permitted platform-level configuration |
| `/platform/subscriptions` | Plans, subscriptions, entitlements, and renewal administration |
| `/platform/users` | Platform-level account administration and authorized support access |
| `/platform/system-health` | Application/service health and operational status |
| `/platform/audit` | Global platform audit and security-event review |
| `/platform/support` | Support request queue for users with an explicit platform support grant |
| `/platform/settings` | Platform-wide configuration |

Platform administration is the only workspace intended for genuinely platform-wide operations. The support queue is available only to a user with an explicit support grant; its presence does not create a new default system role. Support access to institution data must be purpose-limited, explicitly authorized, least-privilege, and audited. A support grant does not imply full access to attendance or biometric data.

### 4.2 Institution administrator

| Route | Screen |
|---|---|
| `/institution/dashboard` | Institution overview |
| `/institution/branches` | Branch management |
| `/institution/branches/new` | Create a branch within the active institution |
| `/institution/branches/:branchId` | Branch details and permitted branch configuration |
| `/institution/users` | Institution users, invitations, and memberships |
| `/institution/users/invitations/new` | Create an invitation for an eligible staff member |
| `/institution/users/:userId/memberships/:membershipId` | Review a user's institution membership and explicitly granted permissions |
| `/institution/users/:userId/memberships/:membershipId/permissions` | Review and assign the permitted role and scope for this membership; inspect resulting effective permissions |
| `/institution/access-control/roles` | Institution role catalogue |
| `/institution/access-control/matrix` | Review the institution role-to-permission matrix; policy remains Draft until formally approved |
| `/institution/access-control/roles/:roleId` | Review a role's permission template and its change history |
| `/institution/access-control/delegations` | Review scoped permission-delegation requests and active/revoked grants |
| `/institution/access-control/delegations/new` | Submit a request for a limited permission delegation |
| `/institution/access-control/delegations/:delegationId` | Inspect, review, or revoke a delegation within the caller's authority |
| `/institution/academic` | Academic structure management |
| `/institution/courses` | Courses and subject management |
| `/institution/rooms` | Rooms and facilities |
| `/institution/rooms/new` | Create a room within an authorized institution branch |
| `/institution/rooms/:roomId` | Room details, status, capacity, equipment, and schedule associations |
| `/institution/rooms/:roomId/edit` | Edit room attributes after backend scope and schedule-conflict validation |
| `/institution/schedules` | Academic timetables and scheduling |
| `/institution/attendance` | Institution attendance oversight |
| `/institution/attendance/excuses` | Review attendance-excuse requests for memberships with an explicit review permission |
| `/institution/devices` | Approved devices and camera management |
| `/institution/reports` | Institution reports and exports entry point |
| `/institution/reports/attendance` | Attendance analytics, date/branch/attendance-type filters, and status summaries |
| `/institution/reports/attendance/preview` | Detailed attendance report preview before export |
| `/institution/reports/exports` | Export center for PDF/Excel jobs, processing states, and secure download availability |
| `/institution/audit` | Institution-scoped audit review |
| `/institution/announcements` | Institution announcements |
| `/institution/settings` | Institution settings and policies |

All data and actions must remain within the active institution and branches the administrator is authorized to manage. Role and permission management is also permission-based: role names and job titles do not automatically grant capabilities; membership assignments must be explicitly scoped, and the backend calculates and enforces effective permissions. The institution role matrix is a reviewable policy artefact and must not become operational until formally approved. Delegation is limited to permissions and scopes the grantor is explicitly allowed to delegate; a grantor cannot extend their own authority by delegating. Platform-level roles and privileges are managed separately and are not part of the institution role matrix. The excuse-review route is capability/permission-based: its presence does not grant every institution administrator or a new default role the right to approve excuses. Only an explicitly authorized reviewer may list or decide requests within the granted scope.



### 4.2.1 Room and facility management flow (HUD-03.19)

The room-management journey consists of three connected screens:

1. `/institution/rooms` — search and filter rooms by code/name, branch, building/floor, and operational status; show capacity and current status.
2. `/institution/rooms/new` and `/institution/rooms/:roomId/edit` — create or update room code, name, branch, location, capacity, equipment, and operational status.
3. `/institution/rooms/:roomId` — inspect room details and schedule-derived availability.

Every room belongs to one institution and one branch. The backend must validate branch ownership, caller scope, code uniqueness, positive capacity, maintenance state, and timetable conflicts. Availability is derived from reservations and operational status; it is not an independently editable flag. Deactivation must preserve historical schedules, lectures, and attendance. Sample values in the Figma screens are illustrative, not live room inventory.

Figma frames: `65:1392` (directory), `65:1488` (create/edit), `65:1584` (details/availability). Full design specification: `docs/design/HUD-03-19-room-and-facility-management-screens.md`.

### 4.2.2 Institution and branch settings (HUD-03.20)

The settings journey uses three connected screens:

1. `/institution/settings` — institution profile, localization, configuration hierarchy, privacy/data governance, and settings categories.
2. `/institution/settings/policies` — review the accepted attendance rules, optional biometric consent, withdrawal/deletion behavior, and retention-policy status.
3. `/branch/settings` — branch-local profile and operational settings, inherited institution values, and only those local overrides permitted by policy.

Configuration precedence is Platform → Institution → Branch → Lecture. Lower scopes cannot weaken higher-level constraints. The backend remains authoritative for permission checks, tenant/branch isolation, validation, and effective configuration.

The policy screen reflects accepted rules: 30-minute lecture grace period; late after the grace period; absence only after lecture closure/end and pending-sync checks; no per-lecture checkout; optional face consent; and immediate deletion of the stored face template on consent withdrawal while retaining the consent audit record.

**Retention duration is not approved.** The interface must show it as pending and must not invent a numeric interval or enable automatic deletion based on an assumed value. The approved high-level requirement remains warning before automatic deletion and respecting approved legal/operational holds.

Figma frames: `69:1404` (institution settings), `69:1463` (attendance/privacy policies), and `69:1514` (branch settings). Full specification: `docs/design/HUD-03-20-institution-and-branch-settings-screens.md`.

### 4.3 Branch administrator

| Route | Screen |
|---|---|
| `/branch/dashboard` | Branch overview |
| `/branch/users` | Branch-scoped users and staff membership administration |
| `/branch/rooms` | Branch rooms and facilities |
| `/branch/devices` | Branch devices and cameras |
| `/branch/schedules` | Branch timetable view and permitted scheduling operations |
| `/branch/attendance` | Branch attendance oversight |
| `/branch/reports` | Branch reports |
| `/branch/settings` | Branch settings |

A branch administrator must not obtain institution-wide access merely because a route exists in the frontend. The backend must restrict the branch scope.

### 4.4 Doctor

| Route | Screen |
|---|---|
| `/doctor/dashboard` | Doctor overview |
| `/doctor/my-schedule` | Doctor's assigned timetable |
| `/doctor/courses` | Assigned courses |
| `/doctor/lectures/:lectureId` | Lecture detail |
| `/doctor/lectures/:lectureId/students` | Authorized lecture roster |
| `/doctor/lectures/:lectureId/attendance` | Lecture attendance |
| `/doctor/lectures/:lectureId/close` | Confirm lecture completion/closure |

The doctor can confirm lecture closure according to assigned permissions. There is no per-lecture student checkout route or action. Institution gate entry/exit remains separate.

### 4.5 Supervisor

| Route | Screen |
|---|---|
| `/supervisor/dashboard` | Supervisor overview |
| `/supervisor/gate` | Institution gate monitoring |
| `/supervisor/gate/events` | Entry/exit event history |
| `/supervisor/manual-verification` | Authorized manual identity/attendance verification |
| `/supervisor/exceptions` | Attendance and gate exceptions |
| `/supervisor/devices` | Assigned device status |
| `/supervisor/synchronization` | Offline synchronization status and pending/conflict review |

Manual attendance is a restricted operation. It requires a granted backend permission, an approved identity-verification method, a reason, and an audit record. Viewing the page does not grant the action.

### 4.6 Student

| Route | Screen |
|---|---|
| `/student/dashboard` | Student overview |
| `/student/profile` | Student profile |
| `/student/schedule` | Student timetable |
| `/student/attendance` | Student's own attendance records |
| `/student/requests` | Student requests |
| `/student/excuses` | Student excuse list, statuses, and supporting submissions |
| `/student/excuses/new` | Submit an absence/late-arrival excuse linked to an eligible attendance record or lecture |
| `/student/biometric-consent` | Biometric settings and consent status | Review current consent/enrollment status, notice version, and withdrawal entry |\n| `/student/biometric-consent/notice` | Face consent disclosure | Explain purpose, processing, rights, optional participation, and manual alternative before requesting consent |\n| `/student/biometric-consent/enroll/prepare` | Face enrollment preparation | Explain camera permission and preparation; camera access starts only after explicit consent and user action |\n| `/student/biometric-consent/enroll/capture` | Face capture and liveness | Capture sample and show distinct permission, quality, and liveness states |\n| `/student/biometric-consent/enroll/result` | Face enrollment result | Show success only after service confirmation; failure/camera-denied are explicit states |\n| `/student/biometric-consent/manual-alternative` | Manual attendance alternative | Explain authorized supervisor verification using university card or student number |\n| `/student/biometric-consent/withdraw/confirm` | Confirm consent withdrawal | Explain immediate disable/invalidation/deletion and require explicit confirmation |\n| `/student/biometric-consent/withdraw/status` | Withdrawal/deletion status | Show pending, confirmed, or unconfirmed deletion outcome without false success |
| `/student/notifications` | Student notifications |
| `/student/security` | Account security and sessions |

Student pages must never expose other students' records, class rosters, face embeddings, staff-only notes, or institution-wide reports.

### 4.6.1 Biometric consent and enrollment journey (HUD-03.21)

The biometric journey uses the existing student route family and keeps the choice independent from account creation and ordinary sign-in:

1. `/student/biometric-consent` — status and settings.
2. `/student/biometric-consent/notice` — explicit consent disclosure; unchecked by default.
3. `/student/biometric-consent/enroll/prepare` — preparation and camera-permission explanation.
4. `/student/biometric-consent/enroll/capture` — capture, quality, and liveness states.
5. `/student/biometric-consent/enroll/result` — service-confirmed enrollment result.
6. `/student/biometric-consent/manual-alternative` — authorized staff-assisted attendance alternative.
7. `/student/biometric-consent/withdraw/confirm` — explicit withdrawal confirmation.
8. `/student/biometric-consent/withdraw/status` — pending, confirmed, or unconfirmed deletion state.

Camera-denied, quality/liveness failure, and retry are states within the enrollment journey. They do not require separate public routes. The same applies to the withdrawal status variants.

Figma frames:
- Consent and enrollment: `73:1404`, `73:1433`, `73:1459`, `73:1486`, `73:1513`.
- Manual alternative and settings: `73:1539`, `73:1562`, `73:1636`.
- Withdrawal and deletion: `73:1587`, `73:1612`, `74:1566`, `74:1583`, `74:1544`.

The flow is optional. Declining or withdrawing consent does not block manual attendance. Temporary capture material is deleted after the embedding operation. The backend must not mark enrollment complete until the protected template and consent association are confirmed. Withdrawal immediately disables face verification, invalidates the associated template, and starts deletion. Consent/audit evidence remains without retaining the deleted embedding. A deletion timeout/error must not re-enable face verification.

Exact quality thresholds, liveness technique, model acceptance threshold, legal copy, and retention durations remain deferred; the interface must not invent these values.

### 4.7 Operational and responsive screen coverage (HUD-03.22)

The route catalogue includes the following completed design references:

| Area | Screen references |
|---|---|
| Platform subscriptions | `77:1578` |
| Platform system health | `77:1652` |
| Platform users | `77:1720` |
| Supervisor gate event history | `77:1799` |
| Supervisor attendance exceptions | `77:1868` |
| Support ticket detail | `77:1926` |
| Language preferences — mobile | `77:1978` |
| Shared 403 / 404 / maintenance | `77:2001`, `77:2014`, `77:2025` |
| Student schedule / attendance / notifications / excuse — mobile | `77:2036`, `77:2059`, `77:2082`, `77:2105` |
| Supervisor gate — mobile | `77:2128` |
| Doctor lecture attendance — mobile | `77:2151` |

Mobile views are responsive presentation references for the existing role routes; they do not create a separate mobile authorization model. Platform/system-health data and subscription values are illustrative until connected to approved services. Support access remains purpose-limited and does not confer general attendance or biometric access. The doctor confirms lecture completion only; no per-lecture checkout is introduced.

## 5. Route and layout behavior

### 5.1 Layouts

| Layout | Use |
|---|---|
| PublicLayout | Public informational/registration routes |
| AuthLayout | Sign-in, contact verification, recovery, and MFA |
| InvitationLayout | Invitation acceptance and invite validation |
| AppShell | Authenticated pages with active membership context |
| Workspace navigation | Role/permission-aware menus inside AppShell |
| ErrorLayout | 403, 404, and unexpected application errors |
| MaintenanceLayout | Planned maintenance or service interruption |
| Loading fallback | Lazy-loaded page and route-level loading experience |

A role-specific page may use a common AppShell and a role-aware navigation configuration. Do not duplicate the whole application shell for every role.

### 5.2 Route parameters

- `:lectureId` identifies a lecture requested by the browser. The backend must verify lecture ownership, assigned doctor, institution, branch, and access permission.
- `:token` is an invitation token. It must be one-time, expiring, revocable, and validated server-side; it must not act as a permanent account credential.
- Any later `:studentId`, `:branchId`, or other resource identifier follows the same rule: identifier possession is not authorization.

### 5.3 Fallback and redirect behavior

- Unauthenticated access to a private route redirects to sign-in while preserving only a safe return path.
- An authenticated user without a valid active membership must select or resolve an eligible membership before entering a scoped workspace.
- A user with multiple memberships may switch context only among verified active memberships.
- An unavailable or unauthorized resource returns a safe 404/403 response according to the backend's resource-disclosure policy.
- The `/app` entry route selects a default dashboard based on the active membership's actual grants; it does not trust a client-supplied role string.
- Unknown routes resolve to `/404`; invalid sessions are handled through the authentication flow.

## 6. Navigation structure

### 6.1 Primary navigation

Each workspace uses a small number of primary navigation groups rather than exposing every route at the same level.

- Platform administrator: Overview, Institutions, Subscriptions, Users, System Health, Audit, Settings.
- Institution administrator: Overview, Organization, Academic, Rooms and Schedules, Attendance and Devices, Reports and Governance, Settings.
- Branch administrator: Overview, Users, Facilities, Schedules, Attendance, Reports, Settings.
- Doctor: Overview, My Schedule, Courses/Lectures.
- Supervisor: Overview, Gate, Manual Verification, Exceptions, Devices, Synchronization.
- Student: Overview, Profile, Schedule, Attendance, Requests/Excuses, Biometric Consent, Notifications, Security.

Menus may be further filtered by granular permissions. These groups are navigation aids, not permission bundles.

### 6.2 Active context selector

When a user belongs to more than one institution or branch, provide an explicit context selector. Changing context must:
1. Ask the backend to validate the target membership.
2. Update the server-side session/context according to the authentication design.
3. Invalidate cached organization/branch-scoped queries in the frontend.
4. Reload context-dependent navigation and data.
5. Never preserve data from the previous tenant in a newly selected context.

## 7. Global screen states

Every data-driven screen must define the following states:

| State | Required behavior |
|---|---|
| Loading | Skeleton or progress indicator without false data |
| Success | Display current authorized data |
| Empty | Explain that no records match and provide a permitted next action |
| Validation error | Map field/domain errors to accessible messages |
| Unauthenticated / 401 | Restore session only through the approved backend flow or return to sign-in |
| Forbidden / 403 | Show access denied; do not rely only on hiding navigation |
| Not found / 404 | Show safe not-found state without exposing cross-tenant existence |
| Conflict / 409 | Explain that the requested operation conflicts with current state |
| Rate limited / 429 | Show retry guidance without rapid automatic retries |
| Network loss / timeout | Show connection status and safe retry; don't imply unsaved operations succeeded |
| Server unavailable / 5xx | Show recoverable error and correlation reference where safe |
| Maintenance | Show maintenance status and safe return guidance |

## 8. Accessibility and responsive behavior

- Support Arabic and English with RTL/LTR direction.
- Target WCAG 2.2 AA.
- Provide semantic headings, labels, focus indicators, keyboard navigation, and screen-reader status announcements.
- Status must not be communicated by color alone.
- Test layouts at phone, tablet, and desktop widths.
- Large admin tables need a deliberate small-screen behavior (responsive columns, row cards, or contained scrolling).
- Student and supervisor workflows should remain usable on a phone; administration tables may be optimized for wider screens without removing essential access.

## 9. Acceptance criteria

| ID | Acceptance criterion | Expected evidence |
|---|---|---|
| HUD-NAV-01 | All listed public and authentication routes resolve | Route smoke tests |
| HUD-NAV-02 | Each of the six role groups has a defined workspace route inventory | Route inventory review |
| HUD-NAV-03 | Shared authenticated routes require a valid session | Authentication route tests |
| HUD-NAV-04 | Multi-membership context selection is validated by backend | Integration test |
| HUD-NAV-05 | Organization/branch-scoped queries are invalidated on context switch | Frontend integration test |
| HUD-NAV-06 | Hiding a menu item does not bypass backend authorization | API authorization test |
| HUD-NAV-07 | Student routes expose only the student's own data | Tenant/ownership test |
| HUD-NAV-08 | Doctor closure route does not create a lecture checkout | Domain contract test |
| HUD-NAV-09 | Manual verification requires permission, reason, and audit | Authorization/audit test |
| HUD-NAV-10 | Invalid lecture or invitation parameters are safely rejected | Route/API tests |
| HUD-NAV-11 | Global loading, empty, 401, 403, 404, 409, 422, 429, 5xx, and offline states are defined | Component and E2E tests |
| HUD-NAV-12 | Arabic/English and RTL/LTR work across all layouts | Locale and visual tests |
| HUD-NAV-13 | Critical paths are operable by keyboard and screen readers | Accessibility test report |
| HUD-NAV-14 | All role workspaces are usable on supported screen widths | Responsive test report |

These are implementation acceptance criteria. They are not claims that route code or browser tests have already been implemented.

## 10. Figma sitemap and route diagrams

Figma file: https://www.figma.com/board/jkGakErjj7kCn0JNPeAFmI

Reviewed maps:
- Public, Authentication and Shared Routes (Reviewed v1.1).
- Platform Administrator Route Detail.
- Institution Administrator Route Detail.
- Branch Administrator Route Detail.
- Doctor Route Detail.
- Supervisor Route Detail.
- Student Route Detail.

Two wider diagrams are retained as overview summaries:
- Administration and Institution Routes (Overview Summary; see role detail maps).
- Academic, Student and Operations Routes (Overview Summary; see role detail maps).

The summary diagrams are not the primary review reference; the six role-level maps provide the detailed route inventory.

## 11. Scope boundaries and deferred implementation decisions

This document specifies a navigational screen inventory. It does not:
- Create React route files, components, or page layouts.
- Implement API endpoints or backend permissions.
- Define the full visual design system or final page content.
- Define every granular permission key or all possible custom institutional roles.
- Claim that every listed route is present in the current FastAPI backend.

Before implementation, the frontend route catalogue must be reconciled with the approved permission matrix and backend OpenAPI contracts. If the backend design reveals a route naming adjustment, update this catalogue and diagrams in the same change.

## 12. Completion status

HUD-03.2 — Screen Inventory and Navigation Sitemap is complete and accepted as a design baseline.

The public/shared route map and six role-level maps were visually reviewed. The two wide diagrams are explicitly identified as overview summaries. HUD-03.21 adds the complete optional biometric consent/enrollment/withdrawal route family; HUD-03.22 adds the remaining operational screens, support ticket detail, and key mobile presentation references. The route inventory and acceptance criteria are documented.

This approval covers route and navigation design only. It does not mean the frontend has been implemented or that the listed routes currently exist in the backend. Biometric and mobile screens are design references, not working camera flows or responsive application code.


## 13. RG-03 proposed UI coverage delta — HUD-03-23 (not yet accepted)

A proposed visual addition is available for review in Figma:
- Student Registration Review — Authorized Reviewer / RTL (node `82:1803`): https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7/?node-id=82-1803
- Membership Lifecycle — Proposal / Institution Admin / RTL (node `82:2006`): https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7/?node-id=82-2006

The proposed reviewer screen addresses the visual gap for REQ-009 / IF-IDENTITY-003. However, the accepted OpenAPI contract currently contains the approve/reject decision operation only; a pending-registration queue/read interface and the detail-read behavior are not yet defined. The new visual entry is therefore **proposed**, not an accepted route or permission grant.

The proposed membership lifecycle dialog extends the existing user/membership administration context. It displays unresolved lifecycle decisions and leaves final confirmation disabled. `IF-MEM-001` remains list/read only; `IF-MEM-002-PROPOSAL` and `proposeMembershipRemoval` remain explicitly proposed and non-executable until the lifecycle, session, authorization, audit and historical-data semantics are approved.

This delta does not change the accepted HUD-03.2 route inventory, does not assign a final route URL, does not create a new canonical REQ/IF identifier, and does not authorize backend or frontend implementation. See `docs/design/HUD-03-23-rg03-student-review-and-membership-lifecycle-ui-proposal-v0.1.md` for screen-to-action-to-interface-to-test traceability and the remaining RG-03 exit blockers.

## 13.1. RG-03 admission-source management screen — owner-approved direction, UI proposal

Following the owner decision on 2026-12-12, the design now includes a candidate screen:
- Admission Data Sources — Institution Admin / RTL (Figma node `86:1882`): https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7/?node-id=86-1882

The screen presents the two approved source types: institution-authorized CSV/XLSX import and integration with an existing academic/admissions system. Either may be enabled separately or both may be configured concurrently. It also surfaces institution/branch scope, per-field source precedence, stable source identifiers and conflict quarantine.

The frame is a **proposal**, not an accepted route or executable permission. No canonical route URL or IF identifier is assigned. The academic-system vendor/protocol, source authority by field, eligible admission statuses, stable cross-source matching key and exception authority remain open under AUTH-OPEN-10. The English LTR state, owner visual acceptance, action contracts, security mapping and UI tests remain outstanding.

This is an additive proposal only. The accepted HUD-03.2 screen/route baseline and the accepted OpenAPI contract are unchanged. No backend/frontend runtime behavior is authorized.
