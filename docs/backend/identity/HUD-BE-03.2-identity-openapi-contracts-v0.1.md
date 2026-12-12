# HUD-BE-03.2 — Identity and Membership OpenAPI Contract Catalogue

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-03 — Identity and Membership Foundation |
| Stage | 2 of 5 — Detailed API contracts |
| Version | 0.1 |
| Status | ACCEPTED — OPENAPI CONTRACT BASELINE; NO PRODUCTION CODE |
| Parent | HUD-BE-03.1 Stage 1 traceability (accepted by project owner) |
| Contract format | OpenAPI 3.1 |
| API base | `/api/v1` |
| Branch | `feature/hudoorak-identity-foundation-spec` |

## 1. Purpose and gate

This stage translates the 21 accepted Stage 1 logical interface mappings into HTTP operations, request/response shapes, error behavior, versioning, pagination and retry conventions. The machine-readable contract is `hudoorak-identity-v1.openapi.yaml`.

This is a design contract only. It does not add FastAPI routes, ORM models, migrations, authentication services, authorization policy, session storage, or production secrets. Stage 3 acceptance criteria and test plans, Stage 4 ports/fakes/skeletons, and Stage 5 security-decision closure remain separate stages.

The canonical `HUD-FR-*` identifiers and existing REQ/IF identifiers remain unchanged. No new approved requirement is created in this document.

## 2. Contract conventions

### 2.1 Resource and version conventions

- All paths are rooted at `/api/v1`. Breaking contract changes require a new major API prefix; additive compatible fields may be introduced within v1.
- JSON request/response bodies use UTF-8 and `application/json`.
- Timestamps are RFC 3339 date-time values with an explicit offset; persisted event timestamps should be normalized to UTC.
- Identifiers are opaque strings at the API boundary. Their physical format (UUID or another strategy) remains open under AUTH-OPEN-13; clients must not parse or construct IDs.
- The current-user resource is always derived from the authenticated server-side identity. No endpoint accepts a client-supplied `user_id` as authority for a self-service action.
- Organization/branch scope is derived from the verified active membership and trusted server-side context. A path, query or body scope value is a selector only and must be authorized by the server.

### 2.2 Authentication and authorization contract markers

- Public onboarding/authentication operations are explicitly marked unauthenticated.
- Protected operations use the OpenAPI cookie security placeholder `SESSION_COOKIE_NAME_TBD`. This is a contract placeholder, not the literal production cookie name.
- Session cookie attributes, domain/path, SameSite value, CSRF construction, allowed origins and trusted-proxy rules remain open under AUTH-OPEN-14. For a cookie-authenticated state-changing operation, the contract requires a separately validated `X-CSRF-Token`; exact issuance/validation mechanics are not decided here.
- Protected operations carry `x-authz: TBD` and, where relevant, `x-required-permission: TBD`. This is intentional: the HUD-03.18 permission matrix is Draft and non-operational. No role label, job title, role template or placeholder matrix cell grants an effective permission.
- The backend must resolve identity and active membership from trusted storage and revalidate status, tenant scope and permission on every protected request. A browser-provided membership ID is not proof of access.
- Platform-level authority and institution/branch authority remain separate. Platform administration does not automatically grant access to institution student, attendance or biometric data.

### 2.3 Idempotency and retry behavior

- `Idempotency-Key` is required on retry-sensitive create/decision operations identified in the YAML. It is an opaque client-generated key scoped by authenticated actor (or verified pre-authentication flow), operation and tenant context.
- Same key + same canonical request payload returns the original outcome without repeating side effects. Same key + different payload returns `409 IDEMPOTENCY_KEY_REUSED`.
- Idempotency retention duration is not specified until AUTH-OPEN-04/related retention policy decisions are approved. No duration is invented here.
- Do not automatically retry credential verification, password reset, MFA proof, or other one-time security proofs after an ambiguous outcome. Re-read the resulting resource or restart the challenge flow.
- Audit writes for a sensitive mutation must be transactionally coupled to that mutation where the persistence design supports it. Audit records must not contain passwords, one-time codes, MFA secrets, raw invitations, cookies, session tokens, or recovery tokens.

### 2.4 Pagination

Directory/list operations use cursor pagination:
- `cursor`: opaque continuation token; omit on the first page.
- `limit`: requested page size.
- Response `page`: `next_cursor` and `has_more`.

[ASSUMPTION — CONTRACT DEFAULT ONLY] The proposed default is 25 and proposed maximum is 100. These are API ergonomics, not an approved product requirement, and must be confirmed before Stage 3. A cursor must be bound to the caller's authorized scope and filter/sort context; it must not grant access to another tenant.

### 2.5 Unified error envelope

Errors use the same shape:

```json
{
  "error": {
    "code": "VALIDATION_FAILED",
    "message": "The request could not be processed.",
    "trace_id": "opaque-correlation-id",
    "field_errors": [
      { "field": "phone", "code": "INVALID_FORMAT", "message": "Enter a valid phone number." }
    ]
  }
}
```

- `code` is a stable machine-readable code; `message` is safe for the caller and must not expose secrets or internal details.
- `trace_id` is a correlation identifier, not an authorization token.
- `field_errors` is optional and contains only safe field-level feedback.
- Authentication and recovery responses must not disclose whether an account exists.
- Return 401 when authentication is missing/invalid, 403 when authenticated but unauthorized, 404 when a resource is not visible in the caller's scope, 409 for state/idempotency conflicts, 410 for expired/consumed challenges, 422 for semantic validation failures, 429 for rate limiting, and 5xx for service failures.
- For security-sensitive flows, the implementation may intentionally collapse otherwise distinguishable 404/409 responses to prevent account or resource enumeration, as specified per operation.

## 3. Interface-to-operation catalogue

| Logical interface | REQ | HTTP operation(s) | Contract purpose | Status |
|---|---|---|---|---|
| IF-AUTH-001 | REQ-001 | `POST /auth/sessions` | Password authentication with email or phone identifier; either establish a session or return an MFA-pending challenge | Proposed |
| IF-AUTH-002 | REQ-002 | `POST /auth/mfa-challenges/{challenge_id}/verify` | Verify a purpose-bound second-factor proof; establish final session only after success | Proposed; factor details open |
| IF-AUTH-003 | REQ-003 | `GET /me/memberships`, `PUT /me/membership-context` | List only the current User's memberships and select/revalidate active context | Proposed |
| IF-AUTH-004 | REQ-004 | `POST /auth/recovery-requests` | Request recovery with a generic anti-enumeration response | Proposed |
| IF-AUTH-005 | REQ-005 | `POST /auth/password-resets` | Consume a valid single-use recovery proof and replace password | Proposed; recovery lifetime open |
| IF-AUTH-006 | REQ-006 | `POST /auth/contact-verifications`, `POST /auth/contact-verifications/{verification_id}/confirm` | Start and confirm a purpose-bound phone/email ownership challenge | Proposed; provider and challenge policy open |
| IF-AUTH-007 | REQ-014 | `GET /me/sessions` | List only sessions owned by the current User, never their secrets | Proposed |
| IF-AUTH-008 | REQ-015 | `DELETE /me/sessions/{session_id}`, `POST /me/sessions:revoke-others` | Revoke one owned session or all other owned sessions | Proposed; propagation policy open |
| IF-AUTH-009 | REQ-016 | `GET /me/security`, password change, MFA enrollment/factor operations, `POST /me/security/recovery-codes:regenerate` | Account security summary, password change, and recovery-code rotation | Partial contract; MFA/recovery details open |
| IF-IDENTITY-001 | REQ-007 | `POST /student-admission-claims` | Resolve and claim a preloaded admission record only after ownership proof | Proposed; eligibility/collision policy open |
| IF-IDENTITY-002 | REQ-008 | `POST /student-registration-requests` | Submit student self-registration as pending; no active membership yet | Proposed |
| IF-IDENTITY-003 | REQ-009 | `POST /student-registration-requests/{registration_id}/decision` | Authorized review decision for a pending student registration | API contract proposed; reviewer-screen gap remains open |
| IF-IDENTITY-004 | REQ-010 | `POST /staff-invitations` | Create invitation for staff within inviter's validated scope and authority | Proposed; expiry/resend open |
| IF-IDENTITY-005 | REQ-011 | `POST /staff-invitations/{invitation_id}/accept` | Accept a valid invitation after proof of contact ownership and account linking checks | Proposed; token lifecycle open |
| IF-USER-001 | REQ-012 | `GET /me` | Read unified current User profile and permitted membership summary | Proposed |
| IF-USER-002 | REQ-013 | `PATCH /me` | Update account-owned fields; new contacts remain pending until verified | Proposed |
| IF-MEM-001 | REQ-021 | `GET /institution/memberships`, `GET /institution/memberships/{membership_id}` | List and read memberships within current institution/branch authorization | Proposed; read only |
| IF-RBAC-001 | REQ-022 | `GET /institution/role-templates` | Read available role templates for the authorized scope | Proposed |
| IF-RBAC-002 | REQ-023 | `GET /institution/permission-matrix` | Read policy-design metadata only; current matrix is Draft and grants nothing | Proposed; non-operational |
| IF-RBAC-003 | REQ-024 | `POST /institution/memberships/{membership_id}/role-assignments` | Request/perform a role assignment only when approved policy and server authorization permit it | Contract proposed; operational grant blocked |
| IF-RBAC-004 | REQ-025 | delegation collection, decision and revoke operations | Request, review, list and revoke scoped delegations | Contract proposed; effective permission semantics open |

### 3.1 Unmapped lifecycle mutation — explicit gap

`HUD-FR-LIFE-002` requires membership removal without deleting the unified User account. Stage 1 deliberately left this as a gap because `IF-MEM-001` is read-only and the removal lifecycle semantics were not fully specified.

This Stage 2 catalogue records a **proposed, non-approved** operation:
- `POST /api/v1/institution/memberships/{membership_id}:remove`
- Proposed logical ID: `IF-MEM-002` (new ID proposal only; not an accepted existing IF identifier).
- Proposed request: required reason and optional expected resource version.
- Required invariant: remove/deactivate only the target Membership; never delete or merge the global User.
- Blocked questions: whether removal is soft deactivation or another lifecycle transition; how existing sessions/context are revoked; effects on historical records and reactivation; approval/delegation rule; dedicated UI action and confirmation behavior.
- This path is marked `x-contract-status: GAP_PROPOSAL` in OpenAPI. It must not be implemented until those questions and UI traceability are approved.

### 3.2 Student registration reviewer-screen gap

The API for REQ-009 is documented because the requirement already exists in the accepted SRS and Stage 1 mapping. It is not implementation-ready until the action is mapped to a newly approved reviewer screen or a formally approved existing workspace. Do not treat API design as closure of the screen gap.

## 4. Operation-level contract rules

### 4.1 Authentication and challenge flows

**IF-AUTH-001 — create session**
- Request: `identifier` (email or phone), `password`.
- Response: either 201 authenticated session (session cookie set by the server) or 202 `MFA_REQUIRED` with a purpose-bound `challenge_id`; the response must not contain the final session credential before MFA success.
- Invalid credentials use a generic 401 response. Account existence, contact verification state and password correctness must not be distinguishable.
- Argon2id, minimum 12 characters for new/replaced passwords, common/known-compromised password rejection and no silent truncation are inherited requirements. Hash parameters remain open.

**IF-AUTH-002 — verify MFA**
- Request: opaque `proof` object; exact factor-specific schema is deferred to AUTH-OPEN-03.
- Challenge must belong to the pending authentication flow, be purpose-bound, one-time and subject to an approved attempt policy.
- Success establishes the session; failed/expired/consumed challenges do not. Secrets/proofs are never logged.
- No final authentication session is issued before required MFA succeeds.

**IF-AUTH-003 — membership context**
- `GET /me/memberships` returns only memberships belonging to the authenticated User.
- `PUT /me/membership-context` accepts a membership selector. Backend checks active state, organization/branch scope and permissions before binding the context to the session.
- A stale, suspended or unauthorized membership cannot remain active merely because the client cached it.

**IF-AUTH-004/005 — password recovery**
- Request response is generic regardless of account existence.
- Completion requires an unexpired, unused, purpose-bound recovery proof and enforces password policy.
- Recovery proof lifetime, delivery channel, retry controls and post-reset session revocation remain open; no TTL or provider is assumed.

**IF-AUTH-006 — contact verification**
- Start request identifies channel, value and purpose. Purposes are limited to registration, contact change or invitation acceptance.
- Confirm request supplies the proof. A channel becomes verified only after server-side proof validation.
- A student phone is required and verified; student email may be absent. Staff/admin email and phone must both be verified before activation.
- Provider, code format/lifetime, resend and retry/rate-limit limits remain open. The start/confirm operations support either a public challenge flow or a session-bound contact-change flow; the server requires CSRF validation for the latter.

### 4.2 Identity onboarding and staff invitations

**IF-IDENTITY-001 — preloaded admission claim**
- Request includes institution-scoped admission reference and verified contact-challenge reference.
- Student number/admission reference is a lookup selector, not proof of identity by itself.
- Server must resolve exactly one eligible record and verify contact ownership and existing User ownership before linking.
- Ambiguous matches, an already-owned record or a conflicting User produce a safe conflict/manual-review outcome; never auto-merge by name or fuzzy match.

**IF-IDENTITY-002 — student self-registration**
- Request includes the minimum student registration details, verified-phone challenge reference, and account credential input if creating a new User.
- Student email is optional. Phone is required and must be verified.
- Response is a pending registration request. No active student membership is granted at submission.
- Duplicate/collision handling must not expose another person's account or admission data.

**IF-IDENTITY-003 — review**
- Request includes `decision` (`approve` or `reject`), required reason for rejection, and the resolved student-record reference when approving.
- Only an authorized reviewer may decide within the correct institution.
- Approval resolves the User/admission ownership and student domain record before membership activation. Rejection leaves an auditable decision and safe reason.
- The reviewer-screen trace gap remains an explicit release blocker.

**IF-IDENTITY-004/005 — staff invitation**
- Create is invitation-only and requires verified inviter identity, permission to invite within target scope, and authority to request the selected role template.
- Requested role/scope does not itself grant permissions. Effective access is evaluated against approved authorization policy after acceptance.
- Acceptance requires a valid, unused, unexpired, unrevoked invitation, contact ownership proof, inviter/role/scope revalidation and safe linking to an existing User only after proof.
- Invitation secret is never returned again after initial issuance and is never stored in raw form or audit logs. Expiry, resend, cancellation and token algorithm remain open.

### 4.3 Profile, sessions and account security

**IF-USER-001/002 — profile**
- `GET /me` returns account-owned profile fields and a permitted membership summary; it does not collapse Student/Employee records into User.
- `PATCH /me` accepts only allowed account profile/contact fields. New contact values enter a pending verification state; they are not marked verified on receipt.
- Academic/employment records, roles and membership ownership cannot be changed through this self-service profile endpoint.

**IF-AUTH-007/008 — sessions**
- Session list includes safe metadata only: opaque ID, current-session flag, created/last-seen times and non-authoritative device summary.
- Never return cookie values, bearer tokens, session secrets, MFA seeds or recovery codes.
- Revoke operations affect only sessions owned by the authenticated User. Subsequent protected requests using a revoked session must fail according to centrally enforced revocation policy.
- Propagation/cache guarantees and password-change session consequences remain open.

**IF-AUTH-009 — security management**
- `GET /me/security` returns verification/MFA status and safe method metadata, never secret material.
- Password change requires current credential or approved step-up authentication, applicable MFA and the password policy.
- MFA enrollment/factor removal operations are represented as pending/verified factor resources, but exact schemas, algorithms, recovery-code lifecycle, lost-device process and factor reset policy remain blocked by AUTH-OPEN-03. Do not implement these paths from placeholders alone.

### 4.4 Membership, roles and delegation

**IF-MEM-001 — directory and detail**
- List/detail are scoped from the caller's active authorized membership. Search and filters never widen scope.
- Response separates User summary, Membership state/scope, role-assignment summary, and optional Student/Employee reference metadata. Sensitive biometric data is never included.
- Cursor tokens are bound to authorized scope and filter context.

**IF-RBAC-001/002 — role templates and permission matrix**
- Role templates are descriptive configuration records, not direct proof of authority.
- Permission matrix response carries an explicit `draft` policy status until formally approved. Placeholder cells are not allow/deny grants.
- Consumers must not infer effective privileges from a role name or matrix display value.

**IF-RBAC-003 — role assignment**
- Request identifies a membership, role-template reference and scope. Server validates the target, caller authority, tenant boundaries and no-escalation rule.
- Because role/permission catalogue and mappings are not approved, the operation must fail closed or remain unavailable in deployment until those policy prerequisites are signed off. The spec does not activate RBAC.

**IF-RBAC-004 — delegation**
- Request/decision/revoke operations are explicit and audited.
- Delegation cannot exceed the grantor's own permission or scope and does not create a role.
- Permission keys, approver model, expiry and effective semantics remain open. The contract may store a pending request, but must not grant effective access from unapproved permission references.

## 5. Screen-to-interface consistency checks

| Screen source | Contract coverage | Outstanding issue |
|---|---|---|
| HUD-03.6 Authentication and registration | IF-AUTH-001..006; IF-IDENTITY-001..005 | Registration reviewer screen missing; challenge/provider policies open |
| HUD-03.16 Profile, security, sessions | IF-USER-001..002; IF-AUTH-007..009 | MFA/recovery/session policies open |
| HUD-03.17 Organization, branch, memberships | IF-IDENTITY-004; IF-MEM-001; proposed IF-MEM-002 | Removal workflow/action still needs approved design |
| HUD-03.18 Roles, permissions, delegation | IF-RBAC-001..004 | Permission matrix is Draft/non-operational; no effective grants allowed |

No API operation in this document is evidence that the corresponding Figma screen is functional, implemented, accessible, or tested.

## 6. Security and privacy deferred-decision linkage

| Open decision | Interface impact | Contract treatment |
|---|---|---|
| AUTH-OPEN-01 session TTL/idle/renewal/revocation | IF-AUTH-001..003, 007..009, IF-USER-001..002 | Session response shape exists; no TTL/propagation values chosen |
| AUTH-OPEN-02 MFA scope | IF-AUTH-001, 002, 009 | Managers and sensitive operations retain approved MFA baseline; further categories open |
| AUTH-OPEN-03 MFA factor/recovery | IF-AUTH-002, 009 | Generic proof/factor placeholders only; no factor protocol or recovery-code format invented |
| AUTH-OPEN-04 OTP provider/lifecycle | IF-AUTH-006, IF-IDENTITY-001..005, IF-USER-002 | Generic challenge resource only; provider, expiry, retries and resend open |
| AUTH-OPEN-05 rate limiting/lockout | IF-AUTH-001..006, IF-IDENTITY-004..005 | 429 contract included; numeric thresholds not selected |
| AUTH-OPEN-06 Argon2id parameters | IF-AUTH-001, 005, 009 | Algorithm requirement retained; parameters to be benchmarked on pilot host |
| AUTH-OPEN-07 contact normalization/uniqueness | All contact/account interfaces | Format semantics are intentionally not over-specified |
| AUTH-OPEN-08 invitation lifecycle | IF-IDENTITY-004..005 | Invitation is single-use and revocable; expiry/resend values open |
| AUTH-OPEN-09 reviewer screen | IF-IDENTITY-003 | API is proposed; screen gap remains open |
| AUTH-OPEN-10 admission eligibility/collision | IF-IDENTITY-001..003 | Generic admission reference and safe conflict result; exact source/exception process open |
| AUTH-OPEN-11 employee domain record | IF-IDENTITY-004..005, IF-USER-001 | Employee record is not collapsed into User; field contract remains outside this stage |
| AUTH-OPEN-12 RBAC semantics | IF-AUTH-003, IF-IDENTITY-004..005, IF-MEM-001, IF-RBAC-001..004 | `x-authz: TBD`; fail closed; Draft matrix has no effect |
| AUTH-OPEN-13 identifier strategy | All identity interfaces | IDs are opaque strings; storage format not chosen |
| AUTH-OPEN-14 cookie/CSRF/origin/proxy | All cookie-authenticated operations | Cookie name is a placeholder; CSRF required; exact mechanics open |
| AUTH-OPEN-15 account linking/contact notifications | IF-IDENTITY-001, 005; IF-USER-002 | Proof required; no implicit merge; old-contact notification policy open |
| AUTH-OPEN-16 password-change session consequence | IF-AUTH-009 | Requires step-up; session revocation consequence open |

These decisions remain linked to the affected operations and must be rechecked before Stage 3, before Stage 4 implementation, and at the pilot security gate. No decision is silently closed by having a placeholder in OpenAPI.

## 7. OpenAPI validation and traceability checklist

Before Stage 2 can be accepted, verify:

1. OpenAPI document parses as OpenAPI 3.1.
2. All 21 Stage 1 logical interface IDs appear exactly where their actions are represented; existing REQ and HUD-FR IDs are not renumbered.
3. Every operation has an operationId, logical-interface extension, request schema where applicable, success response, and standardized error response.
4. Every protected operation declares session authentication, authorization placeholder and relevant tenant/scope rules.
5. Every cookie-authenticated state-changing operation declares CSRF protection.
6. Authentication/recovery responses do not enable account enumeration.
7. Password, OTP, MFA, invitation and recovery secrets are excluded from response and audit schemas.
8. Pagination, idempotency, API versioning, timestamps and conflict behavior are consistent.
9. The reviewer-screen and membership-removal gaps remain explicit.
10. No endpoint path or schema is treated as executable authorization policy while HUD-03.18 remains Draft.

### Current verification result

- Stage 1 trace accepted by project owner.
- Draft contract catalogue created for 21 logical interfaces.
- Additional membership-removal endpoint recorded only as an unapproved gap proposal.
- No identity code, database model, migration or route changed.
- OpenAPI 3.1 validation workflow passed on the reviewed branch commit; latest confirmed run: https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/48952174473.
- Project owner accepted Stage 2. Contract validation does not prove runtime implementation or runtime behavior.

## 8. Acceptance record and remaining design gaps

Stage 2 has been accepted by the project owner. The following are not silently approved by that acceptance and remain tracked in HUD-BE-03.5/HUD-BE-04:
1. The operation grouping and contract details are the accepted design baseline; any later incompatible changes require versioned review.
2. Cursor pagination remains at the documented proposed bounds (default 25, max 100) as an accepted contract convention; production implementation must enforce the contract and tests.
3. MFA/contact challenge abstractions are accepted as boundary contracts only; real factors, providers, expiry and retry policies remain open.
4. Membership removal remains a separate proposed IF-MEM-002 operation; its lifecycle, user/session effects and UI require explicit design.
5. REQ-009 student-registration review still needs a dedicated or formally mapped reviewer screen.

The accepted OpenAPI document is a contract, not an implemented API, authorization policy, security configuration or runtime test result.
