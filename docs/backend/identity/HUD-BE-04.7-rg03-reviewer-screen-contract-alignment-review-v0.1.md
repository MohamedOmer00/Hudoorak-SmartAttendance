# HUD-BE-04.7 — RG-03 Reviewer Screen / Read API Contract Alignment Review

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-03 |
| Version | 0.1 |
| Status | OWNER-ACCEPTED DESKTOP RTL BASELINE — RESPONSIVE / ACCESSIBILITY / CONTRACT GAPS REMAIN |
| Branch | feature/hudoorak-identity-ui-coverage |
| Figma file/page/frame | `EHrrWJU5FVvyfRFmquG9F7` / `10:14` / `82:1803` |
| Contract proposal | HUD-BE-04.6 |
| Traceability | HUD-BE-04.4 |
| Security decisions | AUTH-OPEN-09, AUTH-OPEN-10, AUTH-OPEN-12 |

## 1. Purpose

This review audits the earlier RG-03 screen and read-contract work for mismatches, records structural corrections applied to Figma, and identifies the remaining corrections that prevent visual acceptance.

It is not an approval of the reviewer workflow, RBAC permission, admission matching policy, accepted OpenAPI amendment, or production implementation.

## 2. Review of prior artifacts and defects found

| Prior artifact / screen area | Defect or mismatch found | Required correction |
|---|---|---|
| HUD-03-23 reviewer screen proposal | Status and department/program filters were shown although the proposed read contract returns pending requests only and defines neither filter | Remove those controls; show the fixed pending-only queue and institution scope |
| Reviewer summary cards | Pending/approved/rejected counts implied aggregate/history data not provided by the queue contract | Replace counts with static institution-scope, pending-only and ordering context |
| Queue table | Applicant column included department/program | Show applicant display name only |
| Request detail | Masked student number and department were shown although the proposed contract deliberately does not return the admission reference or academic program | Show only whether a reference was supplied, clearly marked unverified; remove program/department |
| Role/header context | “مدير المؤسسة” risked implying that the Institution Admin role automatically includes reviewer power | Change visible identity to “مسؤول مراجعة (مقترح)” |
| Decision controls | Approval/rejection looked enabled while AUTH-OPEN-09/12 and AUTH-OPEN-10 were still open | Visually disable decision and rejection controls; retain explicit dependency warning |
| Read API proposal — API-RVW-LIST-03 | Unsupported parameter behavior said “reject or ignore,” leaving the contract ambiguous | Make it explicit: reject unsupported tenant/branch/status/department/program query parameters with 422 |
| Sample ordering | Original sample order was newest-first, while the read proposal recommends oldest-first | Arrange illustrative dates oldest-first and IDs ascending for equal timestamps |

## 3. Figma corrections applied

The changes were made to the existing screen; no new screen frame was created.

### 3.1 Identity and authorization context

- Header role and context now identify a proposed reviewer workspace, not an effective Institution Admin grant.
- The warning states that enabling reviewer access requires AUTH-OPEN-09 and AUTH-OPEN-12, while approval additionally requires resolving AUTH-OPEN-10.
- This is a visual/documentary control only; backend authorization remains mandatory and fail-closed.

### 3.2 Queue contract alignment

- The search hint now reflects the two supported search fields: opaque registration reference and applicant display name.
- Old input instances `82:1929` (status filter) and `82:1938` (department/program filter) were removed.
- They were replaced by static queue-state and institution-scope badges/text: new node IDs `126:1902`, `126:1904`, `126:1906`, `126:1907`, `126:1908`, and `126:1909`.
- The queue column heading is “اسم المتقدم”; applicant rows no longer include department/program text.
- The four demo rows were placed in oldest-first date order; entries with the same date are shown in ascending request-reference order.
- The queue status column remains a constant “قيد المراجعة” label because the endpoint is pending-only, not a client-controlled status filter.

### 3.3 Detail projection alignment

- The raw/masked student identifier display was replaced by “مرجع القبول: مُقدّم (غير مُتحقّق)”, representing the boolean `student_reference_provided` only.
- Phone remains masked and may display the phone-verification state.
- Email is represented as unverified/unavailable; no raw email value is displayed.
- Department/program is no longer displayed.
- The detail note clarifies that the submitted admission reference is not proof of identity.

### 3.4 Non-operational proposal controls

- Approval and rejection buttons (`82:1999`, `82:2002`) were set to 0.42 opacity.
- The rejection-reason field (`82:1994`) was set to 0.55 opacity and its helper text was changed to proposal-only wording.
- These opacity changes do not implement or replace disabled state in React/API. The live frontend must use explicit backend authorization and non-operational UI state until the gates are closed.

### 3.5 Test-state summary

The screen footer now calls out loading, empty, 401/403, 404, 409, 422, 429, expired session, network loss, service failure and concurrency conflict.

## 4. Structural verification completed

A Figma read-back after the structural mutation confirmed:
- target frame `82:1803` exists, is a FRAME and remains 1440×960;
- the frame had 107 descendants after changes;
- removed filter nodes `82:1929` and `82:1938` no longer resolve;
- replacement badges/text nodes exist at the expected positions;
- the prior status/department/student-number/historical KPI wording was not found in the visible text inventory;
- decision button opacities are 0.42 and rejection field opacity is 0.55;
- the new queue/detail text values were present on read-back.

This evidence verifies Figma structure and text values only. It does not establish pixel-perfect layout, no clipping, component variant correctness, keyboard accessibility, LTR correctness, responsive behavior or runtime functionality.

## 5. Remaining defects and incomplete verification

The project owner explicitly confirmed on 2026-12-14 that they personally reviewed and accepted the two existing desktop Arabic RTL designs: reviewer frame `82:1803` and membership lifecycle frame `82:2006`. This records owner acceptance of those desktop RTL design baselines. It is not a claim that this assistant independently inspected a post-edit screenshot, nor does it approve responsive variants, accessibility, API contracts, RBAC, reviewer authority, or membership lifecycle behavior.

1. **Demo selection consistency:** the last recorded Figma read-back showed detail heading `82:1984` as `REG-DEMO-003` while the first queue row was `REG-DEMO-001`. The owner has accepted the desktop RTL design baseline, but this synthetic-data mismatch remains a content-quality correction before connecting the screen to real queue data. The selected row and detail panel must always refer to the same request.
2. **Layer-name cleanup:** card nodes `82:1911`, `82:1914`, and `82:1917` still have old KPI-oriented layer names even though their visible content is static context. Rename to `Review Scope Context`, `Pending Queue State Context`, and `Queue Ordering Context`.
3. **Badge clipping:** the context badge text widths were not confirmed visually after resizing. Inspect both badges in the final screenshot and adjust the badge width/text sizing if needed.
4. **Independent post-edit screenshot evidence:** the Figma MCP call quota was reached before this assistant could inspect a post-edit screenshot. The owner's explicit visual review is recorded as the acceptance evidence for the two desktop RTL frames; independent pixel-level inspection by this assistant remains unperformed.
5. **Responsive coverage:** only the 1440×960 desktop frame is present in this review. English LTR plus 834×1194 tablet and 390×844 phone variants remain to be designed/reviewed under HUD-ADR-UI-001.
6. **Accessibility and behavior:** no keyboard/focus review, WCAG/axe review, screen-reader check, browser test, React UI test or API integration test was executed.

## 6. Corrected read-contract rule

For the candidate `GET /student-registration-requests` operation:
- supported query parameters are `query`, `cursor`, and `limit`;
- the caller cannot supply institution, branch, status-history, department or program filters;
- unsupported parameters should be rejected with `422 ValidationError`, rather than silently ignored;
- institution scope is derived from authenticated server-side Membership context;
- the queue contains pending requests only, with oldest-first stable ordering.

The accepted OpenAPI YAML remains unchanged at 34 operations / 22 logical interfaces. The two read operations remain proposals and have no canonical logical interface IDs or permission keys assigned.

## 7. Security and implementation boundary

- AUTH-OPEN-09 remains OPEN pending formal institution/product approval of the reviewer workflow and accountable institutional reviewer appointment.
- AUTH-OPEN-12 remains OPEN pending canonical permission catalogue, role mapping, grant governance and delegation semantics.
- AUTH-OPEN-10 remains OPEN/CRITICAL pending admission source, eligible status, ownership proof and identity-collision resolution rules.
- Read access and approve/reject authority are separate capabilities in the proposal; neither is effectively granted.
- All routes remain unavailable for real student data until the relevant gates are approved and implemented.
- No production code, React frontend, API route, ORM model, schema, migration, database, SQLite record, permission grant or local project file was changed in this task.
- No UI/API test is claimed executed.

## 8. Completion verdict and next correction gate

**Task 4: PARTIAL — DESKTOP ARABIC RTL DESIGNS ACCEPTED BY OWNER; RESPONSIVE, ACCESSIBILITY AND CONTENT-CONSISTENCY VERIFICATION OPEN.**

Before Task 4 can close:
1. Correct `82:1984` to match the first queue row (`REG-DEMO-001`).
2. Rename the three static context-card nodes.
3. Inspect the full 1440×960 screenshot and fix any clipping/overlap, especially the two context badges.
4. Add/review English LTR, 834×1194 tablet and 390×844 phone screen variants.
5. Complete visual accessibility review and record the required screen states against the API tests.
6. Update HUD-03-23, HUD-BE-04.4 and HUD-BE-04 readiness evidence with final screenshot and responsive verification.

Do not close RG-03 from this document. The reviewer workflow and membership lifecycle gaps remain separate from this screen-alignment task.


## 9. Owner acceptance record — desktop Arabic RTL designs (2026-12-14)

The project owner stated: “اعتمدها انا راجعتها” (“Approved; I reviewed them”) after being offered export/review options. This is recorded as explicit owner acceptance of the two current desktop Arabic RTL designs:

- Student Registration Review — frame `82:1803`, 1440×960.
- Membership Lifecycle — frame `82:2006`, 1440×960.

The acceptance applies to the current desktop Arabic RTL design baseline only. No screenshot files were uploaded in this conversation, and no new Figma read-back or visual inspection by this assistant was performed for this acceptance record.

The following remain open and are not waived by this owner decision:
- English LTR and responsive review at 834×1194 tablet and 390×844 phone;
- keyboard, focus, screen-reader and WCAG 2.2 AA verification;
- the synthetic selected-row/detail reference consistency correction noted in Section 5;
- all API, reviewer-authority, admission-resolution, RBAC and membership-lifecycle blockers;
- implementation and automated test obligations.

Accordingly, owner acceptance of the desktop design baseline does **not** close RG-03 or authorize production behavior.
