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

## 7. Owner decision — configurable dual admission-source strategy (2026-12-12)

**Decision status: ACCEPTED DIRECTION — detailed source, eligibility and matching policies remain open.**

The project owner approved supporting both of the following admission-data source types, with configuration adjustable by authorized institutional administrators:

1. **Structured file import:** CSV and Excel (XLSX) files supplied by the institution's authorized admissions/registration office.
2. **Academic-system integration:** a connector to an existing institutional academic/admissions system, subject to a technical and security assessment.

An institution may enable either source type or both concurrently. The product must not be hard-coded to a single source type or a single academic-system vendor.

### 7.1 Configuration boundary

The institutional configuration capability must allow authorized administrators to:
- enable, disable and inspect each configured source independently;
- configure the source's institution scope and, where operationally required, branch scope;
- maintain versioned field mappings and validation rules;
- select supported import/synchronization mode and frequency where the connector supports it;
- set an explicit source precedence policy for overlapping fields/records, after the institution identifies the authoritative source;
- inspect last successful synchronization/import, source health, rejected records and reconciliation conflicts.

Configuration changes must be permission-checked, audited with actor/time/changed fields, and take effect through a controlled versioned configuration. The UI must not expose connector credentials or secrets. Secret material must be stored through a protected server-side secret mechanism, not in browser-visible settings or ordinary audit logs.

“Editable” means authorized source configuration and mappings are maintainable without changing application code. It does not mean that imported academic facts can be freely edited to bypass the institution's authoritative source or admission controls.

### 7.2 Source processing and reconciliation invariants

- File imports must pass schema/column validation, type and value validation, duplicate detection, and a preview/review step before records become eligible for identity linking.
- CSV/XLSX uploads must be treated as untrusted input. Formula execution, macros and executable content are not part of the import path.
- Imports must be repeatable without duplicating the same source record. Each source record must retain a stable source identifier and provenance.
- Academic-system integration must use an approved connector/API or institution-authorized export mechanism. Direct database access is not assumed or approved.
- Each imported/synchronized record must retain source identity, source record key, source version or update marker where available, retrieval/import time and mapping version.
- When the same person or admission record appears in more than one source, the system must reconcile by approved stable identifiers and source rules. It must not merge Users, reassign a Student record, or activate a membership based on name similarity, student number alone, or fuzzy matching.
- Conflicting values, missing stable identifiers, ambiguous matches, or a source attempting to overwrite a protected field must be quarantined for authorized institutional review. No silent last-write-wins behavior is allowed.
- Importing or synchronizing an admission record does not itself create an authenticated User, prove contact ownership, approve self-registration, or activate a student membership.
- A source outage must not erase previously accepted admission records. Sync failures and stale-source status must be visible to authorized operators.

### 7.3 Decisions intentionally not made

This owner decision does not yet select:
- the actual academic-system product, vendor, API, protocol or export format;
- which source is authoritative for each data field or the global precedence order;
- the canonical admission statuses eligible for claiming/linking;
- the exact stable-key and cross-source identity-resolution policy;
- who may approve exceptions and resolve conflicting records;
- import size limits, file-retention duration, synchronization schedule/SLA or source freshness threshold.

These remain within AUTH-OPEN-10 and the associated institution/security review. Student number alone remains insufficient proof of identity.

### 7.4 Required follow-on design and tests

A candidate source-management screen has now been added to Figma: Admission Data Sources — Institution Admin / RTL, node `86:1882`. It is a design proposal only; owner review, English LTR review and action-to-contract-to-requirement-to-security-to-test mapping remain outstanding before acceptance.

Proposed acceptance/test obligations:
- **SRC-01:** an institution may configure file import, academic integration, or both without a code change.
- **SRC-02:** a user outside the authorized institution/branch scope cannot read or change source configuration.
- **SRC-03:** configuration changes create versioned audit evidence and never disclose connector secrets.
- **SRC-04:** invalid CSV/XLSX structure or unsafe content is rejected with a safe, actionable validation report.
- **SRC-05:** re-importing the same source file/record does not create duplicate admission records.
- **SRC-06:** source conflicts and ambiguous identity matches are quarantined; no automatic User merge, Student reassignment or membership activation occurs.
- **SRC-07:** connector outage preserves previously accepted records and exposes synchronization health.
- **SRC-08:** changing source precedence/mapping does not silently rewrite historical identity links; a controlled reconciliation is required.

These are proposal-local test IDs, not canonical test identifiers. No import service, connector, route, schema, permission grant or UI implementation is authorized by this decision record alone.

## 8. Current RG-03 status after owner decision

The admission-source strategy is now **partially decided**: both file import and academic-system integration are supported, and source configuration must be adjustable by authorized institutional administrators.

RG-03 remains **PARTIAL — NOT READY TO CLOSE**. AUTH-OPEN-10 remains open for authoritative source selection, eligible statuses, stable identifiers, collision handling and exception authority. The candidate source-management screen now exists at Figma node `86:1882`; owner review, LTR review and contract/permission/test traceability remain outstanding.

## 8. Detailed read API contract addendum — 2026-12-14

A field-level read API contract proposal is now recorded at:
`docs/backend/identity/HUD-BE-04.6-rg03-student-registration-read-api-contract-proposal-v0.1.md`.

It refines the two candidate operations already identified here:
- `GET /student-registration-requests` — `listPendingStudentRegistrationRequests`;
- `GET /student-registration-requests/{registration_id}` — `readStudentRegistrationRequest`.

The collection GET is proposed alongside the existing `submitStudentRegistration` POST on the same path; the existing POST operations are not changed. The proposal defines pending-only queue results, server-derived institution scope, limited search, stable cursor pagination, minimal/masked detail, identical 404 behavior for unknown/out-of-scope detail IDs, private/no-store caching, access audit metadata, error behavior and proposal-local contract/UI tests.

No canonical IF IDs or permission keys are assigned. The accepted OpenAPI remains unchanged at 34 operations / 22 logical interfaces. The reviewer read capability is conceptually separate from the approve/reject capability, but both remain unauthorized until AUTH-OPEN-12 is approved. AUTH-OPEN-09 and AUTH-OPEN-10 remain open. Task 3 is design-complete only; no route or test was implemented.
