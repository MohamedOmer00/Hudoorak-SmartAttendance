# HUD-BE-04.6 — RG-03 Student Registration Read API Contract Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-03 |
| Version | 0.1 |
| Status | CONTRACT PROPOSAL — NOT ADDED TO ACCEPTED OPENAPI; AUTHORIZATION AND SOURCE-OF-TRUTH GATES OPEN |
| Branch | feature/hudoorak-identity-ui-coverage |
| Related screen | HUD-03-23, reviewer frame `82:1803` |
| Related design records | HUD-BE-04.3, HUD-BE-04.4, HUD-BE-04.5 |
| Requirements / criteria | REQ-009; AC-009-A..D; HUD-FR-USER-002; HUD-FR-USER-004; HUD-FR-AUD-002 |
| Security dependencies | AUTH-OPEN-09, AUTH-OPEN-10, AUTH-OPEN-12; AUTH-OPEN-05 for rate-limit policy; AUTH-OPEN-13 for final identifier alignment |

## 1. Purpose and change boundary

This proposal completes the read-side API design needed by the student registration reviewer workflow:
1. list pending registration requests in the caller's authorized institution scope;
2. search and paginate that queue;
3. read a selected request's minimum review details.

The accepted OpenAPI already defines `POST /student-registration-requests` (`submitStudentRegistration`) and `POST /student-registration-requests/{registration_id}/decision` (`decideStudentRegistration`). The proposal adds a **GET method** to the existing collection path and a separate **GET detail path**. It does not modify either existing POST operation.

This document is proposal-only. It does not:
- change the accepted OpenAPI YAML or the strict CI inventory;
- assign canonical logical interface IDs to the new read operations;
- create permission keys, role mappings, effective grants or reviewer assignments;
- resolve AUTH-OPEN-09, AUTH-OPEN-10 or AUTH-OPEN-12;
- expose admission-source records or approve a student identity match;
- implement routes, database queries/models, migrations, frontend behavior or tests.

The current accepted inventory remains 34 HTTP operations and 22 logical interface IDs. If both read operations are accepted as separate logical interfaces, the projected inventory becomes 36 operations and 24 logical interface IDs. These are projected counts only; the strict checker and expected inventory must change in the same reviewed OpenAPI amendment, not in this proposal.

## 2. Design decisions recommended for the contract

| Concern | Recommended contract rule | Rationale / boundary |
|---|---|---|
| Queue population | Return only `pending_review` requests | Keeps the review queue purpose-specific; do not expose historical/all statuses through this endpoint |
| Institution scope | Resolve from the authenticated User and validated active Membership on the server | Client organization/branch selectors must not expand or override authority |
| Admission-review scope | Institution-wide for the pilot | Admissions ownership belongs to the institution; branch is not a client-selected filter |
| Search | Search only the opaque registration ID and submitted applicant display name | Do not search phone, email, student reference or admission-source fields |
| Department/program filters | Exclude for now | Their authoritative values and eligibility meaning depend on AUTH-OPEN-10 |
| Ordering | Oldest pending request first, then opaque registration ID as a stable tie-breaker | Fair queue order and deterministic cursor pagination |
| Pagination | Existing opaque `cursor` and `limit` conventions; default 25, maximum 100 | Reuses existing OpenAPI parameter components without changing their semantics |
| Queue projection | Registration ID, applicant display name, submission time and pending status only | Data minimization |
| Detail projection | Minimum submitted request snapshot; contact values masked; no admission lookup result | AUTH-OPEN-10 remains unresolved |
| Read versus decision authority | Model read access separately from approve/reject authority | Enables read-only review/triage without implicitly granting state-changing decisions; canonical keys remain unassigned |
| Caching | `Cache-Control: private, no-store` on both responses | Prevents shared/intermediary caching of student request data |
| Authorization | `x-authz: TBD`, `x-required-permission: TBD`; fail closed | AUTH-OPEN-12 is not closed |
| Audit | Record access metadata and decisions without copying request payloads or sensitive values into logs | Accountability without unnecessary PII exposure |

### 2.1 Important correction to the proposed UI behavior

The current Figma reviewer proposal depicts a status filter. The read contract below intentionally returns only pending requests and has no client-controlled status parameter. Therefore:
- the initial reviewer screen should present a fixed “Pending review” queue context rather than a status filter that implies access to approved/rejected history;
- a future historical/all-status search is a separate product/API capability and must have its own authorization, data projection, retention and tests;
- the screen's department/program filter should remain disabled/removed until AUTH-OPEN-10 and the academic data contract are resolved.

This is a screen-contract alignment item; the Figma frame has not yet been modified by this document.

## 3. Candidate operations

The operation IDs and paths below continue the candidates already recorded in HUD-BE-04.3. They are not canonical until the contract amendment is accepted.

| Action | Candidate method/path | Candidate operationId | Requirement | Logical interface ID |
|---|---|---|---|---|
| List/search pending queue | `GET /student-registration-requests` | `listPendingStudentRegistrationRequests` | REQ-009 | Not assigned; allocate through approved interface registry |
| Read one request | `GET /student-registration-requests/{registration_id}` | `readStudentRegistrationRequest` | REQ-009 | Not assigned; allocate through approved interface registry |

Both operations use the existing session-cookie security scheme. A read capability is required independently of the decision capability. No canonical permission key is named here.

## 4. Queue-list contract

### 4.1 Request

Candidate query parameters:

| Parameter | Required | Candidate constraints | Meaning |
|---|---:|---|---|
| `query` | No | Trimmed Unicode string, 2–100 characters | Search exact/prefix opaque registration ID or normalized applicant display name |
| `cursor` | No | Opaque string | Continue the same authorized, filtered and sorted result set |
| `limit` | No | Integer 1–100; default 25 | Maximum number of results in this page |

The endpoint must not accept `organization_reference`, `branch_reference`, arbitrary `status`, `department`, `program`, `student_reference`, phone or email filters. A client cannot choose the institution or widen the queue by changing query parameters.

Search rules:
- use parameterized database queries;
- trim and normalize input consistently; use Unicode normalization without lossy Arabic-letter folding;
- search only the registration's opaque `registration_id` and the applicant display-name snapshot;
- do not apply wildcard matching supplied by the caller;
- require at least two characters for name search; exact full registration ID lookup may be accepted at any valid length;
- never reveal whether a matching request exists outside the caller's institution.

### 4.2 Ordering and cursor invariants

Use keyset pagination with stable ordering:
1. `submitted_at ASC`;
2. `registration_id ASC` as the unique tie-breaker.

The opaque cursor must be integrity-protected and bound server-side to:
- authenticated User and validated active Membership context;
- institution scope resolved by the server;
- the effective reviewer-read authorization context/policy version;
- normalized query;
- fixed queue state and ordering;
- page boundary.

A cursor issued for another user, membership, institution, query or ordering must be rejected. Do not place raw tenant IDs, personal data or unsigned database offsets in a client-editable cursor. Cursor expiry duration remains an implementation/security configuration decision; an invalid, malformed, expired or mismatched cursor must produce a generic validation error without disclosing data.

### 4.3 Response projection

Candidate successful response:

```json
{
  "items": [
    {
      "registration_id": "opaque-registration-reference",
      "applicant_display_name": "Example Applicant",
      "submitted_at": "2026-12-14T08:30:00Z",
      "status": "pending_review"
    }
  ],
  "page": {
    "next_cursor": "opaque-signed-cursor",
    "has_more": true
  }
}
```

The example values are illustrative. The response must not include phone, email, student/admission reference, password, password hash, challenge identifiers/proofs, User credentials, session information, or admission-record details.

The `registration_id` is the opaque reference already returned by `submitStudentRegistration`; do not create a sequential public request number or expose a database sequence. Its exact storage format is an implementation detail governed by AUTH-OPEN-13.

An empty queue is a successful `200` response with `items: []` and `page.has_more: false`; it is not a 404.

## 5. Request-detail contract

### 5.1 Request

Candidate route: `GET /student-registration-requests/{registration_id}`.

The path parameter is the opaque registration ID returned by the existing submission operation. No institution or branch parameter is accepted.

### 5.2 Response projection

Candidate successful response:

```json
{
  "registration_id": "opaque-registration-reference",
  "applicant_display_name": "Example Applicant",
  "status": "pending_review",
  "submitted_at": "2026-12-14T08:30:00Z",
  "contacts": {
    "phone_masked": "+249 ******123",
    "phone_verified": true,
    "email_masked": null,
    "email_verified": false
  },
  "student_reference_provided": true
}
```

The example is illustrative. The detail response must:
- return only a request within the caller's server-derived institution scope;
- expose the applicant display-name snapshot and submission/status metadata;
- return verified-contact state and masked contact display only;
- indicate whether the applicant supplied a student/admission reference, but not return its actual value while the AUTH-OPEN-10 handling/reveal policy is unresolved;
- omit raw phone/email, student reference, passwords, password hashes, challenge IDs/proofs, session material, tokens, biometric data, admission-source records and internal reconciliation notes;
- not disclose global User IDs or Student record IDs unless a later approved domain/read contract explicitly requires them;
- never treat the applicant-supplied student reference as proof of identity or as a resolved student record.

The reviewer design may later require more detail or controlled field reveal. That is a separate privacy/authorization decision and must not be inferred from a Figma label or existing decision endpoint.

### 5.3 Unknown and out-of-scope behavior

For a syntactically valid registration ID, an unknown request and a request outside the caller's authorized institution scope must have the same externally observable `404 Not Found` response shape and equivalent disclosure behavior. The API must not reveal that another institution owns the supplied ID.

A request inside scope but already decided may be returned with its current approved lifecycle status, if retained and visible under the final policy. The list endpoint still returns pending requests only. The decision endpoint must re-check current state transactionally and reject stale/already-decided attempts with `409 Conflict`.

## 6. Authorization, privacy, caching and audit

### 6.1 Authorization boundary

- Require an authenticated server-managed session.
- Resolve the User and active Membership from trusted server-side context; revalidate that the Membership remains active.
- Enforce institution scope in the data-access query itself, not only in frontend guards or a post-query filter.
- Require an explicitly approved reviewer-read capability before returning any data.
- Keep read capability distinct from the decision capability used by `decideStudentRegistration`.
- Do not infer authority from job title, role label, Institution Admin workspace visibility, Figma navigation, request headers or client-supplied tenant IDs.
- If the policy is missing, Draft, stale or unavailable, fail closed.
- No branch filtering is exposed in the pilot contract. A future branch-delegated admission workflow requires a separate approved scope policy.

The canonical permission keys and exact role mapping remain AUTH-OPEN-12. The institutional reviewer assignment and workflow remain AUTH-OPEN-09. The admission-source and identity resolution dependency remains AUTH-OPEN-10.

### 6.2 Data access and audit

For queue and detail reads, the server should record the actor User/Membership, server-resolved institution scope, operation, outcome, timestamp and correlation/request ID. For detail access, include the opaque target registration reference. Do not log the raw search string, request payload, phone/email, supplied student reference, passwords, challenge proofs, cookies or tokens.

Decision auditing remains governed by IF-IDENTITY-003 and HUD-FR-AUD-002. A failed audit write for a state-changing decision must prevent the decision from committing; read logging failure behavior must follow the approved security/availability policy without returning unredacted diagnostic details.

### 6.3 HTTP response controls

- Both GET responses: `Cache-Control: private, no-store`.
- No shared caching, public CDN caching or browser persistent cache of request data.
- GET is read-only and does not require a CSRF token; cookie/session protections and origin policy remain governed by AUTH-OPEN-14.
- Rate limiting and abuse monitoring apply under AUTH-OPEN-05; exact numeric thresholds are not invented here.
- Responses must use the existing generic error envelope and must not contain stack traces, SQL details, raw identity data or internal authorization-policy details.

## 7. Candidate error behavior

| HTTP status | List endpoint | Detail endpoint | Required privacy behavior |
|---|---|---|---|
| 200 | Queue page, including empty page | Minimum authorized detail | No fields outside approved projection |
| 401 | No valid authenticated session | No valid authenticated session | Generic unauthenticated response |
| 403 | No active reviewer-read authority or policy unavailable | No active reviewer-read authority or policy unavailable | No request data returned |
| 404 | Not applicable to collection | Unknown or out-of-scope registration ID | Same response for both cases |
| 422 | Invalid query, limit or cursor | Invalid path identifier syntax, if validation is exposed | Generic validation envelope; no existence disclosure |
| 429 | Rate limit exceeded, when configured | Rate limit exceeded, when configured | No data; retry metadata only if approved |
| 5xx | Generic service failure | Generic service failure | No stack trace or sensitive diagnostics |

Use the existing `Unauthorized`, `Forbidden`, `NotFound`, `ValidationError`, `RateLimited` and `UnexpectedError` response components when the approved OpenAPI amendment is prepared. A collection request with a missing reviewer policy must not silently return an empty queue; it must fail closed with an authorization response.

## 8. Traceability and test obligations

These test IDs are proposal-local, not canonical AC/IF IDs. None is claimed as implemented or executed.

| Test ID | Requirement / decision link | Expected outcome |
|---|---|---|
| API-RVW-LIST-01 | REQ-009; AUTH-OPEN-12 | Missing, Draft or unavailable reviewer-read policy denies and returns no queue data |
| API-RVW-LIST-02 | REQ-009; AUTH-OPEN-09/12 | Authorized reviewer receives only pending requests for the server-derived institution |
| API-RVW-LIST-03 | REQ-009; tenant isolation | Client-supplied tenant/branch/status/department/program parameters are rejected with 422; none can widen or change the server-derived scope |
| API-RVW-LIST-04 | REQ-009 | Query searches only opaque registration ID and applicant display name; no contact/student-reference search |
| API-RVW-LIST-05 | REQ-009; privacy | Queue projection contains only approved fields and no contact/secret/admission details |
| API-RVW-LIST-06 | REQ-009 | Cursor is bound to user, membership, institution, query, ordering and policy context; tampering or cross-scope reuse is rejected |
| API-RVW-LIST-07 | REQ-009 | Oldest-pending-first order is deterministic across page boundaries, including identical timestamps |
| API-RVW-LIST-08 | REQ-009 | Empty queue returns 200 with an empty page, not fake/demo records |
| API-RVW-DETAIL-01 | REQ-009; AUTH-OPEN-09/12 | Authorized reviewer reads a request only within server-derived institution scope |
| API-RVW-DETAIL-02 | REQ-009; tenant isolation | Unknown and out-of-scope IDs return indistinguishable 404 behavior |
| API-RVW-DETAIL-03 | REQ-009; privacy | Contact values are masked and unapproved student reference/credentials/challenge proofs are absent |
| API-RVW-DETAIL-04 | AUTH-OPEN-10 | Supplied student reference is not returned as proof and no admission record is implicitly resolved |
| API-RVW-DETAIL-05 | AUTH-OPEN-12 | Read-only reviewer can view only; read capability alone cannot approve/reject |
| API-RVW-DETAIL-06 | AUTH-OPEN-01/14 | Expired session, inactive Membership or stale context fails closed |
| API-RVW-DETAIL-07 | HUD-FR-AUD-002; privacy | Access audit records metadata only and never stores the response payload or secrets |
| API-RVW-CACHE-01 | security/privacy | Both responses include private/no-store and are not cached by a shared intermediary |
| API-RVW-CONTRACT-01 | OpenAPI 3.1 | Unique operationIds, approved logical IF IDs, REQ links, security annotations, response schemas and strict inventory counts validate |
| API-RVW-UI-01 | AC-009-D; HUD-03-23 | UI status filter is aligned to pending-only queue; unsupported department/program filters are not presented as functional |
| API-RVW-UI-02 | AC-009-D; HUD-03-23 | Queue/detail loading, empty, denied, expired, not-found, conflict, offline and service-error states are implemented and tested |

These tests supplement, not replace, AC-009-A..D. The existing 38 identity scaffold tests do not cover these API/UI scenarios.

## 9. OpenAPI amendment checklist — only after approval

When the contract is promoted, the reviewed change must:
1. Add `GET` to the existing `/student-registration-requests` path without changing the existing `submitStudentRegistration` POST.
2. Add `GET /student-registration-requests/{registration_id}` without changing the existing `decideStudentRegistration` POST route.
3. Assign two canonical logical interface IDs through the interface registry without renumbering existing IDs.
4. Add `x-requirement-ids` with REQ-009 and relevant HUD-FR IDs; add `x-authz` and `x-required-permission` only after AUTH-OPEN-12 is approved.
5. Keep decision authority separate from read authority; do not remove the decision operation's current fail-closed/TBD state prematurely.
6. Add the response/request schemas and response components described here, with no extra sensitive fields.
7. Update the strict OpenAPI validator's expected counts from 34 to 36 operations and from 22 to the final approved logical-interface count (projected 24 if each new operation receives a distinct interface ID).
8. Add negative, cross-tenant, privacy, cursor, cache and contract tests; run OpenAPI 3.1 validation, duplicate YAML-key check, project-specific contract checker and CI.
9. Update the screen-action traceability, canonical acceptance/test mapping and HUD-03-23 status in the same reviewed change.
10. Do not enable routes for real data until AUTH-OPEN-09/12 are approved. Approval of read operations alone does not unblock admission matching/approval under AUTH-OPEN-10.

## 10. Dependencies and task-3 completion status

| Dependency / deliverable | Status after this proposal |
|---|---|
| Candidate queue route/method/operationId | Defined as proposal |
| Candidate request-detail route/method/operationId | Defined as proposal |
| Query and cursor parameters | Defined as proposal, aligned with existing cursor/limit components |
| Response schemas and privacy projection | Defined as proposal |
| Institution scope and read-vs-decision authority boundary | Defined; no effective permission is assigned |
| Error, cache and audit behavior | Defined as proposal |
| REQ-009 traceability and API/UI test obligations | Mapped; no new canonical IDs issued |
| Accepted OpenAPI YAML | Unchanged; remains 34 operations / 22 interfaces |
| AUTH-OPEN-09 / AUTH-OPEN-12 | OPEN; block live reviewer access |
| AUTH-OPEN-10 | OPEN/CRITICAL; blocks admission-source matching and approval |
| Pending-only queue and field-projection alignment in Figma | Structurally applied; final visual review and residual reference consistency fix remain open |
| API/React implementation and executed tests | Not started |

**Task 3 is complete as a read-contract design proposal and traceability artifact. It is not an accepted OpenAPI amendment or a runtime implementation. RG-03 remains PARTIAL.**

No production code, local database, schema, migration, accepted OpenAPI operation, permission key or live reviewer capability was changed.


## 11. Contract wording correction — 2026-12-14

The unsupported-query-parameter behavior is now explicit: the proposed list endpoint returns `422 ValidationError` when the caller supplies unsupported tenant, branch, status-history, department or program filters. The API will not silently ignore unsupported filters, which could otherwise lead the UI or caller to believe a constraint was applied when it was not.

The Figma reviewer screen has been structurally changed to remove the status and department/program filter controls and present fixed pending-only and server-derived institution context instead. Final screenshot inspection is still outstanding; see `HUD-BE-04.7-rg03-reviewer-screen-contract-alignment-review-v0.1.md`.
