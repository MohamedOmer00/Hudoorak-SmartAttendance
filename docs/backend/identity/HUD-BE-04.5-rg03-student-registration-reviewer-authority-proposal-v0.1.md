# HUD-BE-04.5 — Student Registration Reviewer Authority Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-03 |
| Version | 0.1 |
| Status | PROPOSAL — NOT AN EFFECTIVE RBAC POLICY; OWNER / INSTITUTION OPERATIONS REVIEW REQUIRED |
| Branch | feature/hudoorak-identity-ui-coverage |
| Related decisions | AUTH-OPEN-09, AUTH-OPEN-10, AUTH-OPEN-12 |
| Requirements / interfaces | REQ-009; IF-IDENTITY-003; HUD-FR-USER-002; HUD-FR-USER-004; HUD-FR-AUD-002; AC-009-A..D |

## 1. Purpose and non-negotiable boundary

This proposal defines the least-privilege authority model for the student self-registration review workflow. It is intended to resolve the product/security questions in AUTH-OPEN-09 and provide a narrowly scoped input to AUTH-OPEN-12.

This document does **not** approve a canonical permission key, role identifier, role-to-permission mapping, effective grant, reviewer assignment, API authorization annotation, or live workflow. The HUD-03.18 matrix remains Draft. Unknown or unconfigured authorization continues to deny access. No production behavior may be enabled from this proposal alone.

## 2. Recommended authority model

### 2.1 Principal and scope

- A reviewer must be an authenticated staff User with an active Membership in the institution whose requests are being reviewed.
- Reviewer authority is an explicit capability assigned to that Membership; it is not inferred from the labels “Institution Admin”, “Supervisor”, “Doctor”, or from access to the institution workspace.
- Default review scope is exactly one institution. The server derives the institution from the authenticated, currently selected and validated Membership context; the client may not submit or override the tenant scope.
- For the first pilot, the institution is the College of Human Development and the operational branch is Al-Arda. The review queue is institution-scoped because admission eligibility belongs to the institution, not to an arbitrary branch. Branch filtering may be introduced only if the institution formally delegates admission review by branch and the server enforces that assigned scope.
- Platform administrators do not receive student-registration review authority merely because they administer the platform. Cross-institution review requires a separately approved, exceptional support policy and is outside this pilot proposal.

### 2.2 Assignment and separation of duties

- An institution's formally designated registrar/admissions owner is accountable for nominating reviewers.
- A privileged institution administrator may provision a reviewer only after that nomination is recorded and the grant is made through an approved, audited authorization workflow. The grantor must already hold the specific future-approved grant authority and may never grant beyond their own scope or privilege ceiling.
- The same person must not approve their own reviewer grant. A second authorized institutional approver must confirm activation of the reviewer capability (two-person control for privilege assignment).
- A requester must not review or decide their own registration request. Where the reviewer is the applicant, submitter, or has a recorded conflict of interest, the request is routed to another authorized reviewer.
- Reviewer assignment is revocable. Revocation must prevent new review actions immediately after the authorization state is committed; session/context invalidation behavior must follow the separately approved session policy (AUTH-OPEN-01/16).

### 2.3 Allowed actions — proposed

A reviewer may only:
1. Open the institution-scoped registration review workspace.
2. List pending requests and read the minimum details/evidence needed for review.
3. Search, filter and paginate within the same server-enforced institution scope.
4. Approve or reject an eligible pending request through the decision operation.
5. Provide a mandatory reason for rejection and a structured reason/evidence note when escalating an ambiguity.
6. View the result of their own decision and its audit reference.

Approval is conditional on successful resolution of the authoritative admission record and ownership checks required by AUTH-OPEN-10. An unresolved, duplicate, conflicting or ambiguous record must be held/escalated; the reviewer must not force-link or activate a Membership.

### 2.4 Explicitly forbidden actions

Reviewer authority does not include:
- reviewing requests from another institution or changing tenant context;
- reviewing/deciding the reviewer's own request or a conflicted request;
- creating, editing, importing or deleting admission-source records or field mappings;
- resolving identity collisions by name similarity or student number alone;
- merging global User accounts, reassigning Student records, or manually activating Memberships outside the approved decision workflow;
- assigning roles, granting/delegating permissions, appointing other reviewers, or approving their own privilege grant;
- changing institution/branch policies, authentication settings, audit records, retention settings or security controls;
- bypassing required evidence, contact ownership verification, eligibility checks, state/version checks or audit writes.

A reviewer cannot use a UI action, direct API call, modified request body, or stale client context to exceed these restrictions.

## 3. Decision and escalation rules

| Situation | Required behavior |
|---|---|
| Request is pending, eligible and all ownership/admission checks pass | Authorized reviewer may approve; server performs atomic state transition and audit write |
| Rejection selected | Non-empty reason required by both UI and API; reason is retained under approved data-retention policy |
| Request already decided, stale or concurrently changed | Return conflict; do not create a second decision |
| Admission source missing, record ambiguous, duplicate or conflicting | Hold/escalate to institution registrar/data owner; no approval or Membership activation |
| Request belongs to another institution | Deny without disclosing whether the request exists |
| Reviewer has no active membership, explicit grant, or valid selected context | Deny by default |
| Reviewer is the applicant/submitter or has a conflict | Deny decision and route to another reviewer |
| Audit or required transaction dependency fails | Roll back the decision; never report success without durable state and audit evidence |
| Session expires or reviewer grant is revoked | Require re-authentication/re-authorized context; do not rely on stale UI state |

## 4. Audit and privacy minimum

For every view that exposes a request and every decision attempt, the server-side audit design must capture only necessary evidence:
- actor User and active Membership identifiers;
- institution scope resolved by the server;
- target registration request identifier;
- action, decision, outcome and reason where applicable;
- timestamp, correlation/request identifier and relevant state/version;
- authorization result and denial/conflict category.

Do not log passwords, tokens, session cookies, MFA/OTP secrets, full identity documents, biometric images/embeddings, or unnecessary contact data. Audit access itself remains separately permission-controlled. Failed authorization attempts should be recorded without leaking request existence or sensitive fields to the caller.

## 5. Interface and requirement impact

| Logical action | Existing mapping | Required disposition |
|---|---|---|
| Decide registration | `decideStudentRegistration`, `POST /student-registration-requests/{registration_id}/decision`, `IF-IDENTITY-003`, REQ-009 | Existing contract remains non-live until authorization and AUTH-OPEN-10 are resolved |
| Queue/search/filter/paginate | No accepted operation | Design a new read contract; do not invent operationId, path, IF ID or permission key in this proposal |
| Read request details | No accepted operation | Decide minimum detail response vs separate read operation as part of read-contract review |
| Assign/revoke reviewer capability | RBAC design exists only as Draft | Requires approved permission catalogue and audited two-person grant workflow under AUTH-OPEN-12 |
| Escalate identity/admission conflict | AUTH-OPEN-10 dependency | Registrar/data-owner workflow and source-of-truth contract required |

Canonical requirement and interface identifiers are unchanged. This proposal does not create new IDs.

## 6. Required security and acceptance tests

These are proposed obligations, not executed tests:

- AUTH-RVW-01: no grant or unknown permission → deny by default.
- AUTH-RVW-02: active reviewer in institution A cannot list/read/decide requests in institution B, including by tampering with path, query, headers or selected context.
- AUTH-RVW-03: reviewer cannot decide their own request or a conflicted request.
- AUTH-RVW-04: reviewer cannot grant, delegate or revoke reviewer authority for another person.
- AUTH-RVW-05: reviewer grant requires nomination, independent approval, valid grantor ceiling and audit evidence.
- AUTH-RVW-06: revoked/inactive membership or grant cannot perform a new decision.
- AUTH-RVW-07: ambiguous, duplicate or unresolved admission record cannot be approved or linked.
- AUTH-RVW-08: rejection without a reason is rejected by the API.
- AUTH-RVW-09: stale/concurrent decisions return conflict and never duplicate a decision.
- AUTH-RVW-10: decision and audit are atomic; audit failure rolls back the state transition.
- AUTH-RVW-11: denied cross-tenant reads do not reveal request existence or protected fields.
- AUTH-RVW-12: audit output excludes credentials, secrets, biometric material and unnecessary PII.
- AUTH-RVW-13: role/permission changes are tested against the effective server-side policy, not UI visibility alone.

The existing 38 identity scaffold tests do not cover these reviewer authorization scenarios. No test is claimed as executed by this proposal.

## 7. Open decisions and approval gate

The following remain open and block live reviewer activation:
1. Institution operations must confirm the accountable registrar/admissions owner and nominate the initial reviewer(s).
2. The security/product owners must approve the canonical permission catalogue entry and role mapping under AUTH-OPEN-12.
3. The institution must approve the two-person reviewer-grant control and conflict-of-interest handling.
4. AUTH-OPEN-10 must define authoritative admission sources, eligible statuses, ownership proof, and escalation resolution.
5. The missing queue/detail read contract must be approved and added to OpenAPI with canonical traceability.
6. The existing decision operation must receive a finalized server-side authorization declaration and audit semantics.
7. The full authorization, tenant-isolation, transaction, UI and accessibility tests must be implemented and pass.

### Recommended disposition

Accept the above as the **recommended design direction only**. Keep AUTH-OPEN-09 and AUTH-OPEN-12 OPEN until the accountable institutional/security approvals and the linked contract/test work are complete. Keep all reviewer endpoints and UI actions disabled for real data in the meantime.

## 8. Implementation boundary

No production route, permission key, role mapping, reviewer assignment, database schema, migration, React implementation or runtime authorization behavior is introduced here. No SQLite or local project files are changed. This is a GitHub feature-branch documentation proposal only.

## 9. Read-versus-decision capability separation — 2026-12-14

The read API proposal in `HUD-BE-04.6-rg03-student-registration-read-api-contract-proposal-v0.1.md` refines the authority model:

- Reading/listing queue requests and reading a request detail are separate, non-mutating capabilities.
- Approving/rejecting a registration remains a separate state-changing capability on `decideStudentRegistration`.
- A read-only reviewer/triage assignment may inspect permitted requests but must not approve or reject them.
- No canonical permission key, role label mapping, reviewer grant or scope grant is created by this distinction. AUTH-OPEN-12 remains OPEN until the permission catalogue and grant governance are approved.
- Institution scope is server-derived. Cross-institution list/detail disclosure is denied; unknown and out-of-scope detail IDs must be indistinguishable.

This is a design refinement only; it does not supersede the institutional nomination, two-person privilege approval, self-review prohibition, AUTH-OPEN-09 workflow decision or AUTH-OPEN-10 admission-resolution gate.
