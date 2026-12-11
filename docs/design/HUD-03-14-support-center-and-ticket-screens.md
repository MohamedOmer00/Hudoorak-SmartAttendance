# HUD-03.14 — Help Center and Support Ticket Screens

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.14 |
| Version | 1.0 |
| Status | ACCEPTED — help and support screen-design baseline |
| Date | 2026-12-11 |
| Figma Design file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |
| Figma page | Components & Screens |
| Related navigation | HUD-03.2 — Screen Inventory and Navigation Sitemap v1.2 |
| Related requirements | HUD-01 — Support, Account Security, Attendance Corrections, Least Privilege, Audit |
| Related design system | HUD-03.4 — Design System Foundations |
| Related components | HUD-03.5 — Core Components Library |
| Related audit design | HUD-03.12 — Audit and Security Event Screens |
| Related announcements | HUD-03.13 — Announcements and Notifications |

## 1. Purpose and scope

This work item defines the help/support experience for an authenticated student and the support-request review workspace available to authorized support users.

It includes:
- Help topics and searchable guidance.
- A student's own support requests and current statuses.
- Submission of a new support request.
- A support queue for authorized platform support users.
- Clear boundaries between support assistance and privileged changes to attendance, account, device, or institutional records.

The design uses the existing role-aware Hudoorak application shell. It does not create a new unrestricted support role. Support functionality is granted through explicit permissions to an authorized user and must remain scoped to the approved support purpose and data.

The screens are static Figma design assets. They do not create real tickets, send replies, assign work, or modify production records.

## 2. Screen inventory and routes

| Screen ID | Screen | Route | Audience | Figma frame |
|---|---|---|---|---|
| HELP-01 | Help Center | `/app/help` | Authenticated user; student view shown | `49:775` |
| HELP-02 | New Support Request | `/app/help/new` | Authenticated user; student view shown | `49:858` |
| HELP-03 | Authorized Support Queue | `/platform/support` | Platform administrator or explicitly support-granted user | `49:941` |

The routes are recorded in HUD-03.2 — Screen Inventory and Navigation Sitemap v1.2.

The support queue route does not create a new default role or grant access to all institution records. The backend must check a specific support permission and scope for every query and operation.

## 3. HELP-01 — Help Center

### 3.1 Purpose

Provide a searchable entry point for guidance and a clear view of the authenticated user's own support requests.

### 3.2 Help search and topic list

The design includes a search field and five example help topics:
- Sign-in and verification.
- Attendance registration and status review.
- Timetables and lectures.
- Optional face-recognition consent and withdrawal.
- Absence-excuse requests.

The help content should explain the approved product workflow. It must not suggest that a student can directly edit attendance records or bypass an authorized review process.

### 3.3 My support requests

The right-side panel shows the current user's own requests with:
- Ticket identifier.
- Short subject.
- Category and submission date.
- Current ticket state.

The examples demonstrate:
- In Progress.
- Answered.
- Closed.

The interface must never return another student's ticket by changing the URL or supplying another ticket identifier. Ownership must be checked server-side for both list and detail operations.

### 3.4 Privacy reminder

The help center warns users not to include passwords, verification codes, or face images in a support ticket.

Support content must not become a secondary channel for collecting authentication secrets or biometric data.

## 4. HELP-02 — New Support Request

### 4.1 Purpose

Allow an authenticated user to report a problem with enough context for the authorized support team to investigate, without collecting unnecessary personal or confidential information.

### 4.2 Request fields

The screen represents:
- A short request subject.
- Problem category: account, attendance, timetable, or other.
- Suggested priority: normal or urgent.
- Problem description.
- Optional related reference, such as a lecture number or another non-secret request identifier.

The suggested priority is not the final service priority. An authorized support user applies the actual triage priority according to policy, impact, and available evidence.

### 4.3 Submission and lifecycle

The request form supports:
- Save as draft.
- Submit support request.

The intended ticket lifecycle is:
1. **New** — the request has been accepted and awaits triage.
2. **In Progress** — an authorized support user is actively investigating.
3. **Answered** — a response or proposed resolution has been added for the requester.
4. **Closed** — the request is considered resolved/complete according to the support workflow.

The final implementation may add an explicit Awaiting User state if it proves necessary, but this design does not assume that it is already an approved status.

After successful submission, the backend creates a unique ticket reference and the requester can follow the ticket from Help Center. The user must not see a successful-submission confirmation until the backend has persisted the ticket.

### 4.4 Attendance corrections are separate operations

The form states that support must not be used as a shortcut to edit an attendance event.

If a support request reveals an attendance error:
- The issue is referred to the approved correction/exception workflow.
- A user with the required permission performs the correction.
- The correction requires an authorized reason and an audit event.
- The support ticket can reference the approved correction result, but does not itself grant the ability to change the attendance record.

### 4.5 No secret collection

The form must reject or warn against including:
- Passwords.
- One-time verification codes.
- MFA codes.
- Session cookies or tokens.
- Face images or embeddings.
- Device provisioning secrets.
- Other students' private information.

The Figma version does not add file attachments. Any future attachment capability requires a separate design and security review covering file type allow-lists, size limits, malware scanning, access scope, storage protection, and retention.

## 5. HELP-03 — Authorized Support Queue

### 5.1 Purpose

Provide a scoped queue for authorized support users to triage requests, review basic ticket context, and route the request to the appropriate support workflow.

### 5.2 Queue filters

The screen includes:
- Ticket state.
- Institution within the user's granted support scope.
- Ticket category or identifier.

The displayed counters are illustrative:
- 12 new requests.
- 27 in progress.
- 3 urgent-priority requests.

These values are examples for the UI and are not operational service metrics.

### 5.3 Ticket list

The queue shows:
- Ticket reference.
- Request subject.
- Institution and relevant branch/context.
- Category and time.
- Current state.

The list does not expose all records or personal data by default. A support-granted user sees only the minimum information required to assess and route each request.

### 5.4 Selected-ticket preview

The selected-ticket panel provides:
- Ticket reference and state.
- Short problem summary.
- Institution/branch context.
- A link to open the permitted ticket details.

The screen includes an access-boundary notice: viewing ticket metadata does not imply permission to inspect unrelated institutional attendance, student, or biometric records.

### 5.5 Support permission model

This work item deliberately does not add a new global role.

Access to the support queue is granted through an explicit permission assigned to an authorized platform/support user. The backend must determine:
- Whether the requester may access support functions.
- Which institutions or tickets are in scope.
- Which ticket fields may be viewed.
- Whether the user may assign, respond, change state, or close a request.
- Whether a specific support session or data-access purpose is required.

Access to an institution's private records outside the ticket's minimum necessary context requires separate explicit authorization and must be audited. Support permission alone is not blanket institution access.

## 6. Security, privacy and audit invariants

1. Help Center content may be public to authenticated users, but user ticket data is always recipient-owned.
2. A user may list and access only their own support requests unless a separate, explicit support grant allows a specific ticket to be reviewed.
3. The support queue requires a backend permission and a defined institutional/ticket scope.
4. The presence of a support link or route does not grant support authority.
5. Support access must not automatically grant full attendance, account, academic, or biometric data access.
6. Any sensitive institution-data access for support must be purpose-limited, least-privilege, and audited.
7. A support user cannot bypass attendance correction rules or edit attendance merely by changing a ticket state.
8. Any attendance correction remains a separate authorized and audited operation.
9. Passwords, verification codes, MFA values, session secrets, device provisioning secrets, face images, and embeddings must not be stored in ordinary ticket descriptions or rendered in support views.
10. Ticket responses must avoid disclosing data about other students or unrelated institutional users.
11. Ticket state changes, assignments, replies, and access to sensitive context must be auditable according to the approved event policy.
12. The user must receive a stable ticket reference after successful persistence; client-side form completion is not proof of ticket creation.
13. No service-level response time or resolution promise may be shown until an approved support policy and operating model define it.

## 7. Reusable component integration

The three screens reuse Hudoorak components:
- Input for help search, request fields, and support filters.
- Badge for ticket state.
- Card for queue summary metrics.
- Alert for privacy and access guidance.
- Button/Primary and Button/Secondary for request submission, draft saving, and permitted navigation.
- NavigationItem for the student and authorized platform-support workspaces.

The design uses the HUD-03.4 semantic color tokens and Arabic/Latin text styles. No flattened images or rasterized screenshots are used in the frames.

## 8. Visual and structural validation

All three screens were rendered and visually reviewed.

| Check | Help Center | New Support Request | Support Queue |
|---|---:|---:|---:|
| Frame size | 1440×960 | 1440×960 | 1440×960 |
| Descendant nodes | 82 | 82 | 95 |
| Frames | 21 | 19 | 21 |
| Component instances | 14 | 16 | 18 |
| Image-filled nodes | 0 | 0 | 0 |
| Direct-child overflow findings | 0 | 0 | 0 |

Corrections made:
- The Help Center search field was initially clipped by a container that was shorter than the shared Input component. The container was increased to 104 px, and the content panels were reduced to 640 px while remaining within the workspace.
- The ticket rows and help-step cards in narrow right-side columns initially used a 660 px width. They were resized to the actual 356 px inner column width, with their text containers adjusted to fit.
- The three final frames were rendered again after the corrections.

Final bounds:
- Help Center search: 104 px high; input fully visible.
- Help Center main content panel: y=234, height=640, bottom=874 within the 888 px workspace.
- Ticket rows and support-process cards: 356 px wide within their side panels.
- Support Request panels: y=116, height=760, bottom=876 within the workspace.
- Support Queue panels: y=342, height=470, bottom=812 within the workspace.

The final structural audit passed: all three screens have 1440×960 dimensions and a header/main/sidebar shell, no image-filled nodes, and zero direct-child overflow findings.

## 9. Acceptance criteria

| ID | Acceptance criterion | Evidence |
|---|---|---|
| HUD-HELP-01 | Help Center has a searchable help entry point | HELP-01 |
| HUD-HELP-02 | Help topics cover sign-in, attendance, schedules, biometric consent, and excuses | HELP-01 |
| HUD-HELP-03 | User can see only their own support requests | HELP-01 and this specification |
| HUD-SUP-01 | Support request captures subject, category, suggested priority, description, and optional safe reference | HELP-02 |
| HUD-SUP-02 | Support request warns against submitting passwords and secrets | HELP-02 |
| HUD-SUP-03 | Draft and submit actions are distinct | HELP-02 |
| HUD-SUP-04 | Attendance correction remains a separate audited workflow | HELP-02 |
| HUD-SUP-05 | Authorized support queue supports state, institution-scope, and category/ID filters | HELP-03 |
| HUD-SUP-06 | Support access requires an explicit permission; no new default global role is created | HELP-03 and this specification |
| HUD-SUP-07 | Ticket list and selected-ticket preview show minimum necessary context | HELP-03 |
| HUD-SUP-08 | Sensitive institution-data access is purpose-limited and audited | This specification |
| HUD-HELP-04 | All three Figma frames pass structural checks | Figma audit |
| HUD-HELP-05 | All three final screens are visually reviewed | Figma screenshots |
| HUD-HELP-06 | No flattened screenshots are present | Figma image-node audit |

These are design acceptance criteria. They do not mean ticket APIs, ticket persistence, assignment, replies, role grants, or real support workflows have been implemented.

## 10. Completion status and boundaries

HUD-03.14 — Help Center and Support Ticket Screens is complete and accepted as a desktop Figma design baseline.

The Figma file contains three reviewed 1440×960 screens, 48 reusable component instances, no flattened images, and zero direct-child overflow findings.

The designs do not implement help-search indexing, ticket creation, ticket persistence, attachments, assignment, replies, email/push updates, service-level tracking, or support access grants. Those remain implementation work for the support, identity/authorization, audit, notifications, and frontend engineering tasks.
