# HUD-BE-04.4 — RG-03 Student Registration Review Screen Traceability

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-03 |
| Version | 0.1 |
| Status | TRACEABILITY BASELINE — DESIGN ONLY; READ API AND AUTHORIZATION GAPS OPEN |
| Branch | feature/hudoorak-identity-ui-coverage |
| Figma frame | `82:1803` — Student Registration Review — Authorized Reviewer / RTL |
| Canonical baseline | HUD-SRS-001 v1.0; HUD-BE-03.1..03.5; HUD-03-23 |
| Related security decisions | AUTH-OPEN-09, AUTH-OPEN-10, AUTH-OPEN-12 |

## 1. Purpose and boundary

This document maps the student-registration reviewer screen's visible actions to the existing requirements, OpenAPI operations, security decisions and proposal-local UI test obligations. It is a design traceability artifact only.

It does not approve a reviewer role, permission key, queue/detail route, new canonical IF identifier, admission-record lookup operation, production API, React implementation, database change or migration. Missing interfaces are explicitly marked as gaps. Do not infer or implement them from candidate paths in this document.

## 2. Screen-to-action-to-interface traceability

| Screen area / user action | API/interface mapping | Canonical requirements / acceptance | Security and scope | Test obligation | Readiness |
|---|---|---|---|---|---|
| Enter reviewer screen / resolve workspace | No approved reviewer-page access policy or queue-read operation yet | REQ-009; AC-009-A..D | AUTH-OPEN-09 and AUTH-OPEN-12; fail closed; no role/permission inferred from screen label | UI-RVW-01, UI-RVW-09 | BLOCKED |
| Load pending-request queue | Missing read/list interface; no approved operationId, path, IF ID or permission key | REQ-009; canonical identity/user requirements require confirmation during contract change | Institution scope must be derived and enforced server-side; AUTH-OPEN-09/12 | UI-RVW-02, UI-RVW-03, UI-RVW-08 | OPEN API GAP |
| Search by request number/name; filter by status/department/program | Candidate query behavior belongs to the missing queue-read contract; parameter names and pagination must be designed, not assumed | REQ-009; AC-009-A..D where applicable | Search results must remain within server-derived institution scope; avoid account/request enumeration | UI-RVW-02, UI-RVW-08 | OPEN API GAP |
| Paginate or refresh queue | No approved cursor/pagination semantics specific to registration queue | REQ-009 | Cursor must be opaque and bound to authorized scope and filters; stale cursor behavior to be specified | UI-RVW-02, UI-RVW-07, UI-RVW-08 | OPEN API GAP |
| Open selected request / read details | No approved request-detail read operation; determine whether a separate operation is needed or minimum detail is included in queue response | REQ-009; AC-009-A..D | Minimize returned fields; mask contact and student identifiers; AUTH-OPEN-09/10/12 | UI-RVW-04, UI-RVW-08 | OPEN API GAP |
| Approve a pending request | Existing `decideStudentRegistration`: `POST /student-registration-requests/{registration_id}/decision`; `IF-IDENTITY-003` | REQ-009; HUD-FR-USER-002; HUD-FR-USER-004; HUD-FR-AUD-002; AC-009-A..D | Current OpenAPI has `x-authz: TBD` and `x-required-permission: TBD`; AUTH-OPEN-09/12; admission-record resolution under AUTH-OPEN-10 | UI-RVW-05, UI-RVW-07, UI-RVW-08 | CONTRACT EXISTS; NOT AUTHORIZED FOR LIVE USE |
| Reject a pending request | Same existing `decideStudentRegistration` operation and `IF-IDENTITY-003` | REQ-009; HUD-FR-AUD-002; AC-009-C | Reviewer authority remains TBD; rejection reason required by request contract | UI-RVW-06, UI-RVW-07, UI-RVW-08 | CONTRACT EXISTS; NOT AUTHORIZED FOR LIVE USE |
| Display rejection reason validation | Client-side required-field validation plus server-side validation on existing decision operation | REQ-009; AC-009-C | Never trust client validation as a security boundary | UI-RVW-06 | DESIGN OBLIGATION |
| Show audit outcome / decision result | Audit requirement is referenced by decision contract; no separate audit-read operation is approved by this screen mapping | HUD-FR-AUD-002; AC-009-A..D | Record actor, institution scope, target request, decision, reason where applicable, time and outcome server-side; no secrets or unnecessary PII in logs | UI-RVW-05, UI-RVW-07 | SERVER CONTRACT DETAILS TO VERIFY |
| Empty, loading, expired, denied, conflict, offline and service-error states | No additional endpoint implied; map each state to responses from approved operations once read contract exists | REQ-009; AC-009-A..D | No optimistic approval; no data disclosure on denied/expired states | UI-RVW-03, UI-RVW-07, UI-RVW-08 | DESIGN/TEST OBLIGATION |
| Arabic RTL / English LTR and keyboard operation | Frontend presentation behavior; not a backend operation | HUD-SRS-001 non-functional accessibility/localization requirements; exact NFR IDs must be cross-checked before final RTM closure | WCAG 2.2 AA target; focus order, accessible names, contrast and validation | UI-RVW-09 | DESIGN/TEST OBLIGATION |

## 3. Existing API operation boundary

The only mapped decision operation currently present is:

- operationId: `decideStudentRegistration`
- method/path: `POST /student-registration-requests/{registration_id}/decision`
- logical interface: `IF-IDENTITY-003`
- requirements: `REQ-009`, `HUD-FR-USER-002`, `HUD-FR-USER-004`, `HUD-FR-AUD-002`
- request decision: approve or reject; rejection requires a reason.
- security annotations: `x-authz: TBD`, `x-required-permission: TBD`.
- screen annotation currently records the reviewer-screen gap; it must not be removed until the queue/read experience and authority policy are accepted.

This operation is not safe for live activation while reviewer authorization and student-record resolution remain unresolved. A screen button does not grant authority.

## 4. Missing read contract — design requirements, not approved API

The screen requires a server-side way to:
1. List pending registration requests for the caller's authorized institution scope.
2. Search and filter the list using approved, privacy-minimized fields.
3. Paginate results safely.
4. Read sufficient details for an authorized decision, either through a separate read operation or a deliberately bounded queue response.

Before adding the contract, the design review must settle:
- canonical requirement coverage and whether existing REQ-009 fully covers these read actions;
- new logical interface identifier allocation without renumbering existing IDs;
- operationId and path naming;
- query fields, pagination, sorting and filter semantics;
- minimum response fields and masking;
- not-found versus forbidden behavior to avoid cross-institution disclosure;
- authorization policy key and server-derived institution scope;
- rate limiting, audit requirements, caching/no-store behavior and stale-request handling;
- acceptance criteria and contract/security tests.

No candidate route, operationId, IF ID or permission key is assigned here.

## 5. Admission-record resolution dependency

The existing approval contract depends on resolving a valid student record reference. The approved contract set does not yet provide an approved admission-record search/read operation for the reviewer flow. This dependency remains under AUTH-OPEN-10.

The later contract must define eligible admission statuses, authoritative source per field, stable source identifiers, duplicate/collision handling and authorized conflict review. Neither student number alone nor name similarity is sufficient proof. Importing a CSV/XLSX file or synchronizing an academic system does not by itself prove identity, merge global User accounts, reassign Student records or activate memberships.

The owner's configurable dual-source decision (authorized CSV/XLSX import and academic-system integration) is a product direction only; actual connector, matching and precedence policy remain open.

## 6. UI test mapping and execution status

The following proposal-local test IDs are retained; they are not canonical REQ/IF identifiers:

| Test ID | Main trace target | Required evidence |
|---|---|---|
| UI-RVW-01 | Screen access / reviewer authority | Deny-by-default and no request data disclosure |
| UI-RVW-02 | Queue read / institution scope | Only server-authorized institution requests returned |
| UI-RVW-03 | Empty queue | Honest empty state; no sample data shown as live |
| UI-RVW-04 | Request detail | Minimum fields and appropriate masking |
| UI-RVW-05 | Approval | Ownership and eligible student-record resolution before membership activation; audit evidence |
| UI-RVW-06 | Rejection | Reason required in UI and API |
| UI-RVW-07 | Stale or concurrent decision | Conflict; no duplicate decision |
| UI-RVW-08 | Session/network/service failure | Correct state; no optimistic success |
| UI-RVW-09 | RTL/LTR/accessibility | Keyboard, focus, accessible labels, contrast and WCAG 2.2 AA review |

**Execution status:** NONE EXECUTED. These are obligations only. The React frontend and reviewer queue/read runtime APIs are not implemented. Existing 38 identity unit tests and OpenAPI contract validation do not execute these UI scenarios.

## 7. Implementation gate

The reviewer screen is not implementation-ready until all of the following are complete:
- queue/detail read contract approved and added to OpenAPI with canonical traceability;
- reviewer authority and permission policy approved (AUTH-OPEN-09/12);
- admission-record resolution policy and interface dependency resolved (AUTH-OPEN-10);
- decision operation's authorization annotations and audit semantics finalized;
- screen actions mapped to accepted operations and canonical requirements;
- UI tests implemented and executed, including accessibility and tenant-isolation coverage;
- English LTR and responsive phone/tablet/desktop review completed under HUD-ADR-UI-001.

Until then, the screen remains a design proposal. RG-03 remains PARTIAL and no live reviewer workflow may be enabled.


## 8. Reviewer-authority proposal cross-reference — 2026-12-14

The second RG-03 task produced:
`docs/backend/identity/HUD-BE-04.5-rg03-student-registration-reviewer-authority-proposal-v0.1.md`.

It proposes an explicitly assigned, institution-scoped staff reviewer capability; server-derived tenant scope; registrar/admissions nomination; two-person approval for granting reviewer authority; self-review/conflict prohibition; narrow approve/reject/read scope; admission-source conflict escalation; audit/privacy minimums; and deny-by-default behavior.

This is a recommended design direction only. No canonical permission key, role mapping, effective grant, reviewer assignment or live authorization is approved. AUTH-OPEN-09 and AUTH-OPEN-12 remain OPEN; AUTH-OPEN-10 remains a critical dependency. The queue/detail read API gap remains unresolved. The test IDs in the proposal are obligations and have not been executed.

## 9. Read API contract proposal cross-reference — 2026-12-14

The third RG-03 task produced:
`docs/backend/identity/HUD-BE-04.6-rg03-student-registration-read-api-contract-proposal-v0.1.md`.

The proposed GET operations are `listPendingStudentRegistrationRequests` at `GET /student-registration-requests` and `readStudentRegistrationRequest` at `GET /student-registration-requests/{registration_id}`. The first is a GET method on the existing self-registration collection path and does not alter `submitStudentRegistration` POST.

The proposal maps queue list/search/pagination and selected-request detail to REQ-009; defines a minimal queue projection, masked detail projection, institution scope enforced by the server, cursor-bound scope/filter/order, and non-enumerating 404 behavior. It also identifies the Figma status-filter mismatch: this endpoint returns only pending requests; history/status filtering and department/program filtering are not part of this contract.

No canonical interface IDs, permission keys or accepted operations were assigned. The accepted OpenAPI and strict CI inventory remain unchanged (34 operations / 22 interfaces). Read authority is conceptually separated from decision authority, with AUTH-OPEN-12 still open. API-RVW and UI-RVW obligations remain unexecuted. Task 3 is complete as a proposal only; RG-03 remains PARTIAL.

## 10. Reviewer screen/API alignment review — 2026-12-14

The screen was structurally aligned with the pending-only read contract in `HUD-BE-04.6`. Unsupported status and department/program filters were removed from the Figma frame and replaced with static pending-only and institution-scope context. Queue rows now show applicant display name only; detail no longer shows the submitted student/admission-reference value or department/program. Contact display remains masked. Decision controls are visually disabled until the reviewer/security and admission-source gates are approved.

The detailed correction inventory and structural evidence are recorded in `docs/backend/identity/HUD-BE-04.7-rg03-reviewer-screen-contract-alignment-review-v0.1.md`.

**Task 4 status: PARTIAL.** Figma structural read-back passed, but the final screenshot review was blocked by the Figma MCP call quota. The selected-detail reference still mismatches the first queue row (`REG-DEMO-003` vs `REG-DEMO-001`), the three context-card layer names still contain old KPI wording, the context badge text needs visual clipping review, and LTR/responsive phone/tablet variants remain outstanding. UI/API/browser/accessibility tests have not been executed. The screen remains proposal-only; no live endpoints may be enabled.
