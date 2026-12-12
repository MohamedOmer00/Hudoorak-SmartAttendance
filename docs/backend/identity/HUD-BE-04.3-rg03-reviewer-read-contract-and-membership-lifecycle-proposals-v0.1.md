# HUD-BE-04.3 — RG-03 Reviewer Read Contract and Membership Lifecycle Proposals

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-03 |
| Version | 0.1 |
| Status | PROPOSAL — NOT AN APPROVED API, POLICY OR LIFECYCLE |
| Branch | feature/hudoorak-identity-ui-coverage |
| Related design | HUD-03-23, Figma reviewer frame `82:1803`, membership frame `82:2006` |
| Baseline | HUD-SRS-001 v1.0; HUD-BE-03.1..03.5; accepted OpenAPI 3.1 contract |

## 1. Purpose and safety boundary

This proposal addresses the missing read side of the REQ-009 reviewer workflow and makes the unresolved membership-removal choices explicit.

It is a design proposal only. It does not:
- add operations to the accepted OpenAPI YAML;
- assign canonical IF identifiers or create new canonical REQ identifiers;
- approve a reviewer role, permission key, role mapping or authorization grant;
- decide AUTH-OPEN-09, AUTH-OPEN-10 or AUTH-OPEN-12;
- implement a route, service, database model, migration or UI behavior;
- make membership state changes executable.

The accepted contract remains at 34 HTTP operations and 22 logical interface identifiers, including the separately marked `IF-MEM-002-PROPOSAL`. The strict CI baseline must remain unchanged until a separately reviewed contract amendment is approved.

## 2. Student registration reviewer — supporting read contract proposal

### 2.1 Existing accepted action

The existing decision action remains:
- Requirement: `REQ-009`
- Logical interface: `IF-IDENTITY-003`
- Operation: `decideStudentRegistration`
- Route: `POST /student-registration-requests/{registration_id}/decision`
- Acceptance criteria: `AC-009-A..D`
- Security decisions: `AUTH-OPEN-09`, `AUTH-OPEN-10`, `AUTH-OPEN-12`

Its current `x-authz` and `x-required-permission` are still TBD. They must remain fail-closed. This proposal does not change them.

### 2.2 Candidate read operations

Two supporting read actions are proposed. Their operation IDs and route paths below are candidates only, not accepted contract identifiers.

| Action | Candidate operationId | Candidate route | Candidate logical mapping | Status |
|---|---|---|---|---|
| List the pending reviewer queue | `listPendingStudentRegistrationRequests` | `GET /student-registration-requests` | New IF identifier to be assigned only after approval; maps to existing `REQ-009` | GAP_PROPOSAL |
| Read one registration request | `readStudentRegistrationRequest` | `GET /student-registration-requests/{registration_id}` | New IF identifier to be assigned only after approval; maps to existing `REQ-009` | GAP_PROPOSAL |

No canonical IF-IDENTITY-006/007 identifiers are assigned by this proposal. No new REQ identifier is created. The owner must decide whether the supporting queue/detail actions are accepted as part of REQ-009 or require a controlled SRS amendment.

### 2.3 Proposed list contract

The list operation should:
- return only requests in `pending_review` state;
- derive institution and branch scope exclusively from trusted server-side session and membership context;
- reject or ignore no client-supplied tenant selector because no such selector should be accepted in the request;
- support a search term limited to registration reference or applicant display name;
- use the existing cursor-paging convention (default 25, maximum 100);
- bind opaque cursors to the authorized institution scope and active filter set;
- return a minimal queue projection: registration reference, applicant display name, submission timestamp and pending status;
- omit phone, email, student reference, password, verification challenge and other secret or unnecessary personal data from the queue list.

Department/program filters are intentionally excluded until the authoritative student-program data source and admission eligibility rules are resolved under AUTH-OPEN-10 and the identity data model is approved.

The default queue ordering (oldest pending first is recommended for operational fairness) must be confirmed before the response ordering is frozen. A stable tie-breaker is required for cursor pagination.

### 2.4 Proposed detail contract

The detail operation should:
- return only a request within the caller's server-derived institution scope;
- return the minimum request snapshot necessary for an authorized reviewer to assess the submitted request;
- expose contact values masked by default;
- treat the submitted student/admission reference as a lookup hint, never as proof of identity;
- exclude password, password hash, verified-phone challenge ID, OTP proof, session material, tokens and all other secrets;
- return the same not-found response for a nonexistent request and a request outside the caller's authorized scope, preventing cross-institution enumeration.

The exact unmasked fields, including whether a reviewer can reveal the submitted student reference or contact details, require a privacy/operations decision and must not be inferred from the visual design.

### 2.5 Separate unresolved admission-record resolution

The current decision operation requires `student_record_reference` for approval. The accepted OpenAPI does not define a search/read operation for eligible preloaded student records.

That is a separate gap governed by `AUTH-OPEN-10`: authoritative admission source, eligible statuses, matching fields, ownership proof and collision handling are not yet approved. This proposal therefore does not invent an admission-record lookup route or expose student records from the unapproved source.

Until that source and resolution interaction are approved, the approve action remains non-operational even if queue and request-detail reads are later accepted.

### 2.6 Candidate security and error behavior

| Concern | Proposed rule |
|---|---|
| Authentication | Existing server-managed session cookie; authenticated user only |
| Authorization | `x-authz: TBD`; `x-required-permission: TBD`; deny by default until AUTH-OPEN-12 is approved |
| Institution scope | Derived server-side from trusted active membership; no client tenant/branch authority |
| Missing policy | Fail closed; no reviewer data returned |
| Out-of-scope ID | Return the same not-found response as an unknown ID |
| CSRF | Read-only GET operations do not mutate state; the existing decision POST retains required CSRF protection |
| Idempotency | Not required for read-only GET; the existing decision POST retains required idempotency |
| Audit | Decision actions must preserve the existing actor/time/reason audit requirements; data-access audit detail remains subject to the institution privacy policy |
| Personal data | Minimize list projection; mask contact values in detail by default; never return credentials or challenge proofs |

No reviewer role name or permission key is proposed. Authorization remains blocked by AUTH-OPEN-12.

### 2.7 Proposed contract and UI test obligations

These identifiers are proposal-local and must not be confused with canonical AC or test IDs.

| Test ID | Expected outcome |
|---|---|
| API-RVW-LIST-01 | An authenticated user without an approved reviewer policy receives a fail-closed denial; no queue data is disclosed. |
| API-RVW-LIST-02 | An authorized reviewer sees only pending requests inside the server-derived institution scope. |
| API-RVW-LIST-03 | A client-supplied organization/branch selector cannot expand or change the server-derived scope. |
| API-RVW-LIST-04 | Search and cursor pagination preserve the authorized scope and deterministic ordering. |
| API-RVW-LIST-05 | Queue responses contain only the approved minimal projection and no contact or secret fields. |
| API-RVW-DETAIL-01 | A reviewer can read a request only inside the authorized institution scope. |
| API-RVW-DETAIL-02 | Unknown and out-of-scope registration IDs have indistinguishable not-found behavior. |
| API-RVW-DETAIL-03 | Contact fields are masked by default; no password, challenge ID, proof or session secret is returned. |
| API-RVW-DETAIL-04 | The applicant-supplied student reference is never treated as identity proof or as a resolved student record. |
| API-RVW-DETAIL-05 | Missing authorization policy, stale membership context or an unavailable policy dependency fails closed. |
| API-RVW-DETAIL-06 | Admission-record resolution remains blocked until AUTH-OPEN-10 and its supporting contract are approved. |

The existing UI-RVW-01..09 tests remain applicable. No API or UI test in this proposal is claimed as executed.

## 3. Membership lifecycle — decision options

### 3.1 Accepted invariant

Any membership lifecycle operation must preserve:
- the global User account;
- independently governed Student and Employee domain records;
- historical attendance, academic and audit records;
- institution and branch data ownership boundaries.

A membership operation must never be implemented as global User deletion or cascading deletion of independently retained records.

### 3.2 Decision options

| Option | Meaning | Benefits | Risks / unresolved details |
|---|---|---|---|
| A. Reversible deactivation (recommended for pilot review) | Change the target membership to a non-active state; preserve its identity and all history; allow a separately authorized reactivation | Reversible; avoids destructive data handling; suitable for correcting access without deleting history | The exact state name, who may act, effective time, reason, session-context handling, reactivation and notifications still need approval |
| B. Permanent membership end | Mark the membership as ended; preserve User and all history; later access requires a separately governed new/reactivation process | Clearer final administrative outcome | Must define whether/how reactivation is allowed, future-dated end, session effects and records that remain visible |
| C. Physical deletion | Delete the membership row | Superficially simple | Not recommended: weakens auditability, complicates historical references and risks accidental cascading deletion; conflicts with preservation and history requirements |

**Engineering recommendation:** do not physically delete memberships for the pilot. Prefer a non-destructive inactive/deactivated state, with an explicitly audited reason and a server-side authorization check. Whether this is reversible deactivation or permanent ending remains a product/institution decision; this proposal does not choose it on the owner's behalf.

### 3.3 Decisions required before a mutation contract

The following must be decided together before promoting `IF-MEM-002-PROPOSAL`:

1. The lifecycle meaning: reversible deactivation or permanent end.
2. Allowed state transitions, including whether reactivation is supported.
3. Who may request, approve and execute the action; AUTH-OPEN-12 remains the authority for permission semantics.
4. Effective time and mandatory reason.
5. What happens to the currently selected membership context and active requests. Every protected request must revalidate membership state; exact session revocation/propagation remains tied to AUTH-OPEN-01 and AUTH-OPEN-14.
6. Branch-transfer behavior for active and inactive memberships.
7. Notification, retry and failure behavior.
8. Audit event fields and retention.
9. Historical visibility and preservation rules.

The existing membership proposal UI must keep its final confirmation action disabled until these decisions and the mutation contract are approved.

### 3.4 Pilot recommendation for scope control

For the first college pilot, the recommended scope is:
- keep membership directory and detail reads as the accepted current behavior;
- do not expose a membership-removal mutation until lifecycle and authorization decisions are signed off;
- preserve the non-executable review dialog as a design placeholder only;
- revisit the mutation before pilot acceptance if the institution confirms that student/staff access termination is a necessary day-one operation.

This is a proposed scope recommendation, not an approved deferral of `HUD-FR-LIFE-002`. The requirement remains in the baseline and must retain an explicit revisit trigger.

## 4. Traceability and security-decision links

| Workflow action | Requirement / interface | Security decisions | Current status |
|---|---|---|---|
| Queue list | REQ-009; new supporting IF ID not yet assigned | AUTH-OPEN-09, AUTH-OPEN-12, AUTH-OPEN-13 | Proposal only |
| Request detail | REQ-009; new supporting IF ID not yet assigned | AUTH-OPEN-09, AUTH-OPEN-10, AUTH-OPEN-12, AUTH-OPEN-13, AUTH-OPEN-14 | Proposal only |
| Resolve eligible student record | REQ-009 / IF-IDENTITY-003 decision precondition | AUTH-OPEN-10, AUTH-OPEN-13 | Additional contract gap; no lookup operation approved |
| Approve/reject | REQ-009 / IF-IDENTITY-003 / decideStudentRegistration | AUTH-OPEN-09, AUTH-OPEN-10, AUTH-OPEN-12 | Existing decision operation; authorization TBD |
| Membership list/detail | REQ-021 / IF-MEM-001 | AUTH-OPEN-12, AUTH-OPEN-13 | Existing accepted read operations |
| Membership lifecycle mutation | HUD-FR-LIFE-002 / IF-MEM-002-PROPOSAL | AUTH-OPEN-01, AUTH-OPEN-12, AUTH-OPEN-13, AUTH-OPEN-14 | Proposal only; no final mutation contract |

## 5. Change and implementation gate

Before any candidate read operation is added to the accepted OpenAPI document, the same reviewed change must:
1. approve the queue/detail user actions and the field-level data projection;
2. decide whether the actions remain within REQ-009 or require an SRS amendment;
3. assign canonical IF identifiers without renumbering existing identifiers;
4. define the authorization evidence and scope resolution without inventing a permission key;
5. link the new operations to acceptance criteria, security decisions, screen actions and tests;
6. update the strict OpenAPI inventory and expected operation/interface counts;
7. pass the strict contract checker, OpenAPI 3.1 validation and CI.

Before a membership mutation is added, the lifecycle decision and authority mapping must be approved and traceable through screen → action → interface → requirements → security decisions → tests.

No code, schema, migration, route, permission grant or accepted OpenAPI operation is created by this proposal.

## 6. Current RG-03 status

**RG-03 remains PARTIAL — NOT READY TO CLOSE.**

Completed in proposal scope:
- reviewer and membership lifecycle Figma frames exist;
- the screen actions and states have design/test obligations;
- candidate queue/detail read contracts and membership lifecycle options are documented separately from the accepted API.

Still open:
- approve the reviewer design and candidate read contract;
- resolve AUTH-OPEN-09 reviewer workflow and AUTH-OPEN-12 reviewer authority/RBAC;
- resolve AUTH-OPEN-10 admission-source and student-record-resolution rules;
- decide membership deactivation versus permanent ending, authority and session consequences, or explicitly defer the mutation from the pilot with a recorded trigger;
- update canonical traceability/OpenAPI/AC and implement/tests only after those approvals.

No production or local SQLite database was touched.
