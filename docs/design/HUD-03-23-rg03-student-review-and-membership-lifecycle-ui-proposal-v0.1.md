# HUD-03-23 — RG-03 Student Review and Membership Lifecycle UI Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-03 — Screen and workflow completeness |
| Version | 0.1 |
| Status | DESKTOP RTL DESIGNS OWNER-ACCEPTED — API, LIFECYCLE AND RESPONSIVE GAPS OPEN |
| Design surface | Figma Design / Components & Screens |
| Figma file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7/ |
| Reviewer screen | Node `82:1803` — Student Registration Review — Authorized Reviewer / RTL |
| Membership screen | Node `82:2006` — Membership Lifecycle — Proposal / Institution Admin / RTL |
| Base | HUD-SRS-001 v1.0; HUD-03.17; HUD-BE-03.1..03.5; HUD-BE-04 accepted |

## 1. Purpose and status

This proposal adds visual coverage for two previously documented RG-03 gaps:
1. The institution reviewer experience for approving/rejecting self-registration requests (REQ-009).
2. The membership-removal lifecycle experience while preserving the global User and historical records (HUD-FR-LIFE-002).

The two Figma frames were added to the existing Components & Screens page and composed from the existing Institution Admin shell and local Hudoorak component sets. Arabic RTL is the primary presentation; the screens retain the existing language control and must receive an English LTR state review before UI acceptance.

**This is not an approval of the missing API contract, reviewer role, RBAC permission, membership lifecycle, or production behavior.** The screen is intentionally marked as a proposal. The current OpenAPI contract is not modified by this document.

## 2. Student Registration Review — proposed reviewer screen

Figma node: `82:1803`

The screen contains:
- Institution-admin application shell and a proposed “طلبات التسجيل” navigation destination.
- A visible warning that the reviewer authority and RBAC matrix must be approved before enabling the page or its actions.
- Static context cards identify institution scope, pending-only queue state and oldest-first ordering. They are explanatory context, not live KPI counts or historical status totals.
- Search by opaque request reference or applicant display name only. The reviewer queue is pending-only; status-history and department/program filters are not part of this screen.
- A pending-request queue with clearly synthetic `REG-DEMO-*` identifiers.
- Selected-request details show applicant display name, masked contact state and whether an admission reference was supplied. The raw student/admission reference and department/program data are not displayed.
- Approve/reject controls and the rejection-reason field are visually disabled in this proposal until reviewer authority and admission-source resolution are approved. Rejection requires a reason; approval requires User ownership and eligible student-record resolution.
- A footer note listing loading, empty, denied, expired-session, conflict, and offline states that must be implemented and tested.

### 2.1 Traceability and API boundary

| User action | Requirement / interface | Current API contract | Status |
|---|---|---|---|
| Display pending requests | New read/list action required; canonical REQ/IF mapping must be reviewed before adding it | No operation currently lists pending student-registration requests | **OPEN GAP — blocks complete queue implementation** |
| Search/filter pending requests | Same proposed registration-queue read interface | No approved operation defines search/filter fields or pagination for this queue | **OPEN GAP** |
| Open a request and read its details | Request detail must be supplied by an approved read contract or explicitly included in the queue response | No approved request-detail operation is currently defined | **OPEN GAP** |
| Approve or reject a pending request | REQ-009; IF-IDENTITY-003; HUD-FR-USER-002, HUD-FR-USER-004, HUD-FR-AUD-002; AC-009-A..D | `decideStudentRegistration` — `POST /student-registration-requests/{registration_id}/decision` | Contract exists; `x-authz` and required permission remain TBD |
| Record rejection reason | REQ-009; IF-IDENTITY-003; AC-009-C | `decideStudentRegistration` request body requires a reason for rejection | Contract exists; UI field is shown |
| Validate reviewer authority and institution scope | AUTH-OPEN-09 and AUTH-OPEN-12; AC-009-A/B | OpenAPI declares `x-authz: TBD` and `x-required-permission: TBD` | **Fail closed; no reviewer grant is approved** |

The current OpenAPI file also has the extension `x-screen-gap: reviewer-screen-not-yet-approved` on `decideStudentRegistration`. This proposal supplies a candidate visual screen, but that extension must not be removed until the screen and the missing queue/detail read contract are reviewed and accepted.

Do not silently create an operation ID, canonical REQ ID, permission key, reviewer role, or route path for the missing queue. Propose those as a separately versioned contract change and update traceability, acceptance criteria, security links, and tests together.

### 2.2 Reviewer UI test obligations

The following test IDs are proposal-local identifiers, not newly approved canonical REQ/IF identifiers.

| Test ID | Given / When / Then outcome |
|---|---|
| UI-RVW-01 | Given a reviewer with no approved permission policy, when the page is requested, then access is denied/fails closed and no request data is disclosed. |
| UI-RVW-02 | Given an authorized reviewer and a supported queue-read contract, when the queue loads, then only requests inside the server-derived institution scope are shown. |
| UI-RVW-03 | Given no pending requests, when the queue is loaded, then a clear empty state is shown without synthetic sample counts being presented as real data. |
| UI-RVW-04 | Given a selected request, when its details are opened, then only the minimum authorized fields are displayed and sensitive contact/identity details are masked where appropriate. |
| UI-RVW-05 | Given a valid pending request and approved reviewer authority, when approval is submitted, then User ownership and student-record resolution are verified before membership activation, with audit evidence. |
| UI-RVW-06 | Given a pending request, when rejection is attempted without a reason, then the UI blocks submission and the API rejects the invalid request. |
| UI-RVW-07 | Given a stale, already-decided, or concurrently updated request, when a decision is submitted, then conflict is shown and no duplicate decision is created. |
| UI-RVW-08 | Given expired session, denied access, network failure, or service outage, when the workflow is used, then the appropriate state appears and no optimistic approval is displayed. |
| UI-RVW-09 | Given Arabic RTL and English LTR, when the screen is rendered and operated by keyboard/screen reader, then focus order, labels, contrast, validation, and WCAG 2.2 AA target are verified. |

AC-009-A..D remain the canonical acceptance criteria. UI-RVW tests supplement them; they do not replace them. None of these UI tests has been executed because the React frontend and runtime reviewer endpoints are not implemented.

## 3. Membership Lifecycle — proposed screen and non-executable review dialog

Figma node: `82:2006`

The screen extends the existing institution membership directory context and contains:
- A membership directory and selected-membership summary.
- A visible warning: the lifecycle policy is not yet approved.
- A preservation invariant: membership removal must not delete the global User, Student/Employee identity records, or historical academic/attendance records that are independently governed.
- A “Review membership removal” action which opens a proposal dialog.
- A decision list showing unresolved lifecycle semantics: action type, effective time, active-session consequences, reactivation/branch-transfer behavior, notifications, and history preservation.
- The final “Confirm removal” action is deliberately disabled. The preview can be closed without mutating state.

The only approved current behavior in `IF-MEM-001` is listing and reading institution memberships. The OpenAPI document includes a separate `proposeMembershipRemoval` operation, but it is explicitly marked `IF-MEM-002-PROPOSAL` with `x-contract-status: GAP_PROPOSAL`; it is not an approved executable mutation contract.

### 3.1 Traceability and unresolved lifecycle decisions

| User action | Requirement / interface | Current API contract | Status |
|---|---|---|---|
| List/search memberships | REQ-021; IF-MEM-001; HUD-FR-AUTH-001/002; HUD-FR-TEN-007 | `listInstitutionMemberships` — `GET /institution/memberships` | Existing accepted read interface |
| Read selected membership | REQ-021; IF-MEM-001 | `readInstitutionMembership` — `GET /institution/memberships/{membership_id}` | Existing accepted read interface |
| Open removal review | HUD-FR-LIFE-002; proposed IF-MEM-002 | `proposeMembershipRemoval` — `POST /institution/memberships/{membership_id}:remove` | Proposal only; `GAP_PROPOSAL` |
| Confirm a final membership state change | HUD-FR-LIFE-002; new lifecycle semantics required | No approved final mutation contract | **OPEN GAP — final action disabled** |

Before a final membership-removal workflow can be approved, the product and security owners must decide:
1. Whether the action means temporary suspension, deactivation, or permanent end of the institution membership.
2. The membership state transitions, effective time, and whether future-dated actions are allowed.
3. The effect on active sessions and the currently selected membership context (AUTH-OPEN-01 and AUTH-OPEN-16 where applicable).
4. Who may propose, approve, execute, reverse, or reactivate the membership (AUTH-OPEN-12).
5. Whether and how branch transfer interacts with a membership that is active or currently selected.
6. Who is notified and when; failure/retry behavior.
7. Audit evidence and reason requirements.
8. Preservation and visibility of academic records, attendance, audit history, and the global User. The global User must not be deleted by a membership operation.

No temporary assumption is made for the unresolved lifecycle state machine or session effects. The screen therefore presents the pending decisions and blocks confirmation.

### 3.2 Membership UI test obligations

| Test ID | Given / When / Then outcome |
|---|---|
| UI-MEM-01 | Given an authorized institution administrator, when memberships are listed/read, then only the server-authorized institution/branch scope is visible. |
| UI-MEM-02 | Given the lifecycle policy is unresolved, when the removal review dialog opens, then it clearly shows pending decisions and the final action remains disabled. |
| UI-MEM-03 | Given the dialog is closed, when the user exits the preview, then no membership state or session is changed. |
| UI-MEM-04 | Given a membership proposal only, when the workflow is inspected, then it is not represented as a completed removal or as an approved mutation. |
| UI-MEM-05 | Given a future approved lifecycle, when a removal operation is implemented, then it does not delete the global User or erase independently retained Student/Employee and historical attendance/academic records. |
| UI-MEM-06 | Given missing or Draft authorization policy, when a protected lifecycle action is attempted, then the backend denies/fails closed and records no state transition. |
| UI-MEM-07 | Given an approved future policy and a stale membership version, when an operation is submitted, then it returns a conflict and does not overwrite a concurrent state change. |
| UI-MEM-08 | Given an approved future lifecycle action, when it succeeds, then the approved reason, actor, scope, effective time and audit evidence are recorded atomically. |
| UI-MEM-09 | Given Arabic RTL and English LTR, when the screen and dialog are rendered/operated, then focus, keyboard, accessible names, warning semantics and WCAG 2.2 AA target are verified. |

These UI-MEM tests are obligations for the future approved workflow; none are runtime tests and none is claimed as executed.

## 4. Shared design and privacy constraints

- Both frames reuse the existing Institution Admin shell and local Hudoorak component sets (buttons, inputs, cards, badges, alerts and navigation).
- Both screens use the product's existing Noto Sans Arabic typography and established neutral/primary/status palette.
- Sample identifiers and counts are expressly illustrative. Do not load real student data into design prototypes.
- Student identifiers and phone numbers are masked in the reviewer detail panel.
- No password, OTP proof, MFA secret, session cookie, CSRF token, invitation secret, biometric image, or embedding is displayed or logged.
- The reviewer interface does not grant a reviewer role or permission. AUTH-OPEN-12 and the Draft permission matrix remain non-operational.
- The membership screen does not authorize suspension, removal, deletion, or session revocation. Its final action remains disabled.
- The existing global User/Membership/Student/Employee separation is preserved.

## 5. Figma structural and visual verification

The two frames were created on the existing `Components & Screens` page:
- Reviewer: `82:1803`, 1440×960.
- Membership lifecycle: `82:2006`, 1440×960.

The inherited institution workspace uses an explicit desktop layout grid. The reviewer screen's queue and detail panels, filters, warning, KPI cards, and footer fit within the frame. The membership modal is centered within the workspace; the warning message is nested inside its amber alert panel; the final action remains visibly disabled.

The latest screenshots were visually inspected after the final layout correction. This is visual/design verification only; it is not React implementation, UI automation, screen-reader testing, or browser accessibility testing.

## 6. RG-03 remaining blockers and exit assessment

| Check | Result |
|---|---|
| Student reviewer screen added to Figma | PROPOSED DESIGN ADDED |
| Reviewer decision action mapped to REQ-009 / IF-IDENTITY-003 / operationId | YES — existing decision operation |
| Reviewer queue and request-detail read operations | **OPEN — not present in accepted OpenAPI** |
| Reviewer role/permission approved | **NO — AUTH-OPEN-09 and AUTH-OPEN-12 remain open** |
| Membership directory/read screens | EXISTING — IF-MEM-001 |
| Membership-removal lifecycle proposal displayed | PROPOSED — confirmation disabled |
| Membership-removal interface approved | **NO — IF-MEM-002-PROPOSAL only** |
| Membership state/session/notification semantics approved | **NO — remain open** |
| Screen states and test obligations documented | YES — design/test obligations only |
| React/UI E2E/axe/screen-reader tests executed | NO — frontend implementation is not started |

**RG-03 status: PARTIAL — PROPOSED DESIGN ADDED; NOT READY TO CLOSE.**

To close RG-03:
1. Review/accept the reviewer screen design and decide whether its queue/read operation should be added as a new approved interface.
2. Approve the membership lifecycle state machine and corresponding interface/workflow, or explicitly defer membership removal from the pilot while keeping the requirement and reminder.
3. Update the accepted screen inventory, traceability, OpenAPI contract, AC/test links, and security-decision register in the same reviewed change.
4. Complete the per-frame visual review and establish UI E2E/accessibility test plans for the accepted final flows.

No API contract, permission policy, production code, schema, migration, or database was changed as part of this proposal.

## 7. RG-03 contract-design addendum — proposal only

A separate design proposal now records candidate read-side contracts and unresolved lifecycle choices:
- `docs/backend/identity/HUD-BE-04.3-rg03-reviewer-read-contract-and-membership-lifecycle-proposals-v0.1.md`
- Candidate reviewer queue/read operations are documented as proposals only. They are not added to the accepted OpenAPI YAML and no canonical IF identifiers or permission keys are assigned.
- The proposal also identifies a further dependency: the accepted decision operation requires a resolved `student_record_reference`, but no eligible admission-record search/read operation is approved. This remains governed by AUTH-OPEN-10.
- Membership mutation remains non-executable. The proposal recommends a non-destructive lifecycle for pilot review, but leaves reversible deactivation versus permanent ending for owner/institution approval.
- RG-03 remains PARTIAL. No security decision, API contract, database schema, route or production behavior is approved by this addendum.

## 8. Owner decision addendum — configurable admission sources (2026-12-12)

The project owner approved a configurable dual-source approach for institutional admission data:
- structured CSV/XLSX import supplied by the authorized admissions office;
- integration with an existing academic/admissions system;
- either source may be enabled independently, or both may operate together.

Authorized institutional administrators must be able to maintain source activation, scope, versioned field mappings, supported synchronization/import settings and an explicit precedence policy without changing application code. The interface must show source health, last successful import/synchronization and reconciliation conflicts. Connector secrets must never be displayed in the UI.

This decision establishes source flexibility, not an automatic merge policy. Stable source identifiers and approved matching rules are required. Duplicate, ambiguous or conflicting records must be held for authorized review. Neither source may silently overwrite protected values, merge global Users, reassign Student records, or activate memberships. A successful import/synchronization is not proof of the applicant's identity or contact ownership.

The actual academic-system vendor/protocol, per-field authoritative source, eligible admission statuses, stable cross-source key, conflict-resolution authority and freshness/retention limits remain open under AUTH-OPEN-10. Student number alone remains insufficient proof.

A candidate source-management/settings screen has been added to Figma at node `86:1882` (Admission Data Sources — Institution Admin / RTL). It remains proposed pending owner review, English LTR review and mapping through screen → action → interface → requirements → security decisions → tests. The proposed SRC-01..SRC-08 obligations in HUD-BE-04.3 are not executed tests or canonical test IDs.

No accepted OpenAPI operation, production code, database schema, migration, source connector or permission grant is introduced by this addendum. RG-03 remains PARTIAL.


## 9. RG-03 reviewer-screen action traceability — 2026-12-14

The first RG-03 execution task produced the focused traceability record:
`docs/backend/identity/HUD-BE-04.4-rg03-student-review-screen-action-traceability-v0.1.md`.

It maps the reviewer screen's access, queue, search/filter, pagination, detail, approve/reject, rejection-reason, audit and UI-state actions to existing canonical requirements, the one existing decision operation, AUTH-OPEN security dependencies and UI-RVW-01..09 obligations. It explicitly identifies the missing queue/detail read contract and the admission-record-resolution dependency under AUTH-OPEN-10.

No new canonical IF identifier, operationId, route, permission key, API operation, production code, schema or migration was created. UI-RVW tests remain planned obligations and were not executed. Reviewer authority remains fail closed. RG-03 remains PARTIAL.


## 10. Reviewer screen alignment with read API proposal — 2026-12-14

The reviewer frame `82:1803` on Components & Screens page `10:14` was structurally updated against `HUD-BE-04.6`:

- The header and role context now say “مسؤول مراجعة (مقترح)” rather than implying the Institution Admin role itself grants reviewer authority.
- The previous pending/approved/rejected KPI count cards were replaced with static context messages for institution scope, pending-only queue state and oldest-first ordering. They no longer imply historical counters or an aggregate-count API.
- The search hint now maps only to the opaque request reference or applicant display name.
- The interactive-looking status and department/program input instances were removed (old nodes `82:1929` and `82:1938`). They were replaced with non-filter context labels and badges: pending-only and current institution scope.
- The queue name column no longer includes department/program data. The four synthetic sample rows are arranged oldest-first with a stable ascending request-reference order for equal dates.
- Detail fields no longer display a student/admission reference value or department/program. They show a supplied-but-unverified admission-reference indicator, masked phone/verification state, and non-verified/unavailable email state.
- Approve/reject controls and rejection reason are visibly dimmed and labelled as non-operational pending AUTH-OPEN approvals and AUTH-OPEN-10 admission resolution.
- The footer test-state summary includes empty, denied, not-found, conflict, validation, rate-limit, expired-session, offline and service-error cases.

### 10.1 Structural verification evidence

A Figma read-back after the structural edits confirmed:
- frame `82:1803` exists and remains 1440×960;
- 107 descendants were present after the update;
- old status and department filter instances no longer resolve;
- new context badges/text nodes exist at the recorded positions;
- no visible text matches the previous historical KPI, status filter, department/program or student-number wording;
- decision controls retain reduced opacity (0.42); rejection field reduced opacity (0.55).

### 10.2 Remaining visual and consistency corrections

The alignment is **not visually closed**. The Figma MCP call quota was reached before the post-edit screenshot could be inspected. Read-back identified one content consistency defect to correct: the selected detail heading still says `REG-DEMO-003`, while the first selected/oldest queue row is `REG-DEMO-001`. The three static context-card layer names also retain old KPI-oriented names even though their visible content was changed.

The next Figma edit must change the selected-detail reference to `REG-DEMO-001`, rename the three card layers to static context names, verify the context badge text is not clipped, and inspect one full-frame post-fix screenshot. The screen also still requires English LTR review and responsive variants/reviews at 390×844 and 834×1194 under HUD-ADR-UI-001.

These are design defects/verification gaps, not API behavior. No UI automation, accessibility, browser, API or runtime tests were executed. The screen remains a proposal and its controls must not be connected to live endpoints.


## 11. Owner acceptance record — desktop Arabic RTL designs (2026-12-14)

The project owner explicitly confirmed that they personally reviewed and accepted both existing desktop Arabic RTL frames:

| Screen | Figma frame | Desktop size | Owner decision |
|---|---:|---:|---|
| Student Registration Review | `82:1803` | 1440×960 | ACCEPTED — desktop Arabic RTL design baseline |
| Membership Lifecycle | `82:2006` | 1440×960 | ACCEPTED — desktop Arabic RTL design baseline |

This is acceptance of the current design presentation, not approval of reviewer authority, RBAC permissions, registration/admission matching, membership-removal semantics, or executable API behavior.

The owner acceptance does not imply that this assistant performed an independent post-edit screenshot inspection in this conversation. English LTR, tablet (834×1194), phone (390×844), keyboard/focus/screen-reader and WCAG 2.2 AA reviews remain outstanding. Synthetic demo data must be kept internally consistent when the screens are prepared for runtime integration.

**RG-03 remains PARTIAL.** The design baseline is owner-accepted, while the contract, authorization, lifecycle, responsive, accessibility and implementation gates remain open.
