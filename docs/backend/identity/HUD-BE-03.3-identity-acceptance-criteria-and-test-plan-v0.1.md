# HUD-BE-03.3 — Identity Acceptance Criteria and Test Plan

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-03 — Identity and Membership Foundation |
| Stage | 3 of 5 — Given/When/Then acceptance criteria and test plan |
| Version | 0.1 |
| Status | ACCEPTED — ACCEPTANCE AND TEST SPECIFICATION BASELINE; NO PRODUCTION CODE |
| Parent baseline | HUD-SRS-001 v1.0; HUD-BE-03.1 traceability; HUD-BE-03.2 OpenAPI contracts |
| Branch | feature/hudoorak-identity-foundation-spec |

## 1. Purpose and boundary

Define observable acceptance criteria for every Stage 1 identity action and a layered test plan against the Stage 2 OpenAPI contract. This is a specification artifact only. It does not implement routes, authentication, persistence, cryptography, authorization, migrations, or UI.

Canonical `HUD-FR-*` identifiers remain unchanged. The 21 logical actions are REQ-001..REQ-016 and REQ-021..REQ-025. Open security decisions remain open; tests must assert fail-closed behavior where a required policy/provider is not configured rather than inventing policy values.

## 2. Cross-cutting acceptance rules

1. **Identity ownership:** authenticated User identity comes from trusted server-side session context, never a caller-supplied user ID.
2. **Tenant scope:** institution/branch scope and membership status are revalidated server-side for every protected operation. Out-of-scope resources must not be disclosed.
3. **No enumeration:** authentication, recovery and contact-verification initiation responses must not disclose whether an account/contact exists where the baseline requires generic responses.
4. **Secret hygiene:** passwords, OTPs, MFA proofs/secrets, recovery codes, session cookies, invitation tokens and CSRF tokens never appear in response bodies, logs, audit metadata or error details.
5. **Audit:** every successful sensitive state change creates safe audit evidence in the same transaction as the change. Failed/denied attempts follow the approved security-event policy; exact retention and event taxonomy remain open.
6. **Idempotency:** operations marked required in OpenAPI replay the original outcome for the same key and same canonical request; reuse with a different payload returns conflict. No duplicate side effect is allowed.
7. **Session/CSRF:** protected session operations reject missing, invalid or revoked sessions. Cookie-authenticated state-changing operations reject missing/invalid CSRF proof. Exact cookie/CSRF policy remains AUTH-OPEN-14.
8. **Authorization:** unresolved permission mappings, unconfigured authorization provider, or draft role matrix never result in permissive access; return the documented fail-closed outcome.
9. **Pagination:** default limit is 25 and maximum is 100; reject values outside 1..100. Cursor is opaque and bound to caller scope and filters.
10. **No policy invention:** MFA factors/recovery, OTP lifetime, rate thresholds, session TTL, invitation expiry, password hash cost parameters, identifier format and retention are not asserted as fixed numeric values by this stage.

## 3. Given/When/Then acceptance criteria

### REQ-001 — Authenticate account (IF-AUTH-001)
- **AC-001-A:** Given a valid account and correct password with no additional MFA requirement, when credentials are submitted, then the server establishes a revocable session and returns only the authenticated user's safe profile summary.
- **AC-001-B:** Given an unknown account or incorrect password, when sign-in is attempted, then the response is generic and does not reveal account existence.
- **AC-001-C:** Given a manager or a sensitive-operation context requiring MFA, when primary credentials are valid, then only a pending purpose-bound challenge is issued and no authenticated session is established before MFA succeeds.
- **AC-001-D:** Given an unconfigured rate-limit or session-security dependency, when sign-in is attempted, then the system fails safely and does not bypass the required control.

### REQ-002 — Verify MFA (IF-AUTH-002)
- **AC-002-A:** Given a valid unused challenge bound to the same User and authentication purpose, when valid factor proof is submitted, then the challenge is consumed once and authentication may complete.
- **AC-002-B:** Given an expired, consumed, mismatched-purpose or wrong-account challenge, when proof is submitted, then authentication is denied without creating a session.
- **AC-002-C:** Given invalid proof, when verification is attempted, then no secret or proof is echoed or logged and retry controls are applied through the policy port.

### REQ-003 — Resolve active membership (IF-AUTH-003)
- **AC-003-A:** Given a User with multiple memberships, when memberships are listed, then only that User's memberships are returned.
- **AC-003-B:** Given a membership selected by the User, when it is active and within permitted scope, then the server binds it to the session context.
- **AC-003-C:** Given a forged, inactive, foreign-tenant or unauthorized membership reference, when selected or reused, then access is denied and no scope is adopted.

### REQ-004 — Request account recovery (IF-AUTH-004)
- **AC-004-A:** Given an eligible verified recovery channel, when recovery is requested, then the response is generic and a purpose-bound challenge is initiated through the verification port.
- **AC-004-B:** Given an unknown account, unverified channel or ineligible channel, when recovery is requested, then the public response remains non-enumerating and no usable challenge is issued.
- **AC-004-C:** Given delivery/provider failure, when recovery is requested, then no false success state or secret disclosure occurs.

### REQ-005 — Complete account recovery (IF-AUTH-005)
- **AC-005-A:** Given a valid, unused, unexpired recovery challenge, when a policy-compliant password is submitted, then the password is replaced and the challenge is consumed atomically.
- **AC-005-B:** Given a reused, invalid, expired or wrong-purpose challenge, when completion is attempted, then the password remains unchanged.
- **AC-005-C:** Given a weak/common/known-compromised password, when submitted, then validation rejects it without silent truncation.
- **AC-005-D:** Given password replacement, when session consequences are not configured, then the system does not silently assume a permissive session policy; the operation follows an explicit fail-closed policy outcome.

### REQ-006 — Verify contact channel (IF-AUTH-006)
- **AC-006-A:** Given a challenge issued for a specific User, channel and purpose, when the correct proof is submitted, then only that channel-purpose pair is marked verified.
- **AC-006-B:** Given proof for another channel, User or purpose, when submitted, then verification is rejected.
- **AC-006-C:** Given an expired, replayed or malformed proof, when submitted, then no verification state changes.
- **AC-006-D:** Given a student, phone verification is required while email may be absent; given staff/admin onboarding, both email and phone must be verified before activation.

### REQ-007 — Resolve admission and link student (IF-IDENTITY-001)
- **AC-007-A:** Given an eligible preloaded admission record and verified phone ownership, when the student claims it, then the correct student record is linked to the single global User.
- **AC-007-B:** Given an ambiguous identity collision or record already owned by another User, when claim is attempted, then no automatic merge or reassignment occurs and the case is routed to the approved exception process.
- **AC-007-C:** Given a student number alone without required ownership proof, when a claim is attempted, then linking is denied.

### REQ-008 — Submit student registration (IF-IDENTITY-002)
- **AC-008-A:** Given valid registration data and verified phone ownership, when a student submits self-registration, then a pending registration request is created.
- **AC-008-B:** Given no phone verification, when submission is attempted, then the request is rejected.
- **AC-008-C:** Given a pending request, when no reviewer decision exists, then no active student membership is created.

### REQ-009 — Review student registration (IF-IDENTITY-003)
- **AC-009-A:** Given a pending request and an authorized reviewer within the institution scope, when approval is recorded, then User ownership and student-record resolution are validated before membership activation and the decision is audited.
- **AC-009-B:** Given an unauthorized reviewer, cross-tenant request or already-decided request, when a decision is attempted, then it is denied without changing registration state.
- **AC-009-C:** Given rejection, when a valid reason is recorded, then the request becomes rejected and safe actor/time/reason evidence is retained.
- **AC-009-D:** Given the missing reviewer-screen design gap, when UI acceptance is assessed, then API acceptance is not treated as proof that the required reviewer UI exists.

### REQ-010 — Create staff invitation (IF-IDENTITY-004)
- **AC-010-A:** Given an authorized inviter and an allowed target scope/role request, when invitation is created, then a single-use invitation reference is issued and the action is audited.
- **AC-010-B:** Given requested scope or role exceeds inviter authority, when invitation is attempted, then it is denied.
- **AC-010-C:** Given the role-permission matrix is still Draft or authorization policy is unavailable, when a privilege-bearing invitation is attempted, then it fails closed rather than granting effective rights.

### REQ-011 — Accept staff invitation (IF-IDENTITY-005)
- **AC-011-A:** Given a valid unused invitation and verified invitee ownership of required contacts, when accepted, then the invite is consumed and the correct User/membership association is created.
- **AC-011-B:** Given expired, revoked, reused or mismatched invitation ownership, when accepted, then no membership is activated.
- **AC-011-C:** Given an existing User, when invitation is accepted, then account linking occurs only after ownership proof; no duplicate User is created to bypass a collision.
- **AC-011-D:** Staff activation requires both email and phone verified.

### REQ-012 — Read user profile (IF-USER-001)
- **AC-012-A:** Given an authenticated User, when profile is read, then only that User's account-owned fields and permitted membership summary are returned.
- **AC-012-B:** Given a caller-supplied different User ID or domain-record identifier, when profile access is attempted, then it cannot override authenticated identity or expand access.
- **AC-012-C:** Profile output contains no password, verification proof, MFA secret, session secret or biometric data.

### REQ-013 — Update user profile (IF-USER-002)
- **AC-013-A:** Given an authenticated User, when an allowed account-owned profile field is changed, then the change is persisted and audited.
- **AC-013-B:** Given a phone/email change, when new-channel verification is incomplete, then the contact is not marked verified or used as a verified login/recovery channel.
- **AC-013-C:** Given a request to mutate student/employee academic or employment identity through the account-profile endpoint, when submitted, then it is rejected.
- **AC-013-D:** Given another User's identifier in the payload, when submitted, then the caller cannot update that User.

### REQ-014 — List active sessions (IF-AUTH-007)
- **AC-014-A:** Given an authenticated User, when sessions are listed, then only sessions owned by that User are returned.
- **AC-014-B:** Given any session record, when represented in the response, then cookies, bearer tokens and other session secrets are excluded.
- **AC-014-C:** Given a revoked or foreign User session context, when listing is attempted, then access is denied.

### REQ-015 — Revoke sessions (IF-AUTH-008)
- **AC-015-A:** Given a session owned by the authenticated User, when revocation succeeds, then subsequent protected requests using it are rejected and revocation is audited.
- **AC-015-B:** Given a session owned by another User, when revocation is attempted, then it is denied without state change.
- **AC-015-C:** Given repeated revocation of an already-revoked session, when retried, then the result is deterministic and no duplicate side effect occurs.
- **AC-015-D:** Revocation propagation must be verified against the chosen session-store architecture; no untested cache assumption is accepted.

### REQ-016 — Manage account security (IF-AUTH-009)
- **AC-016-A:** Given a valid authenticated User and required re-authentication/MFA assurance, when password or MFA settings are changed, then the change is persisted and audited without recording secrets.
- **AC-016-B:** Given missing required assurance, when a sensitive security change is attempted, then it is denied.
- **AC-016-C:** Given recovery material rotation, when completed, then superseded recovery material is invalidated and never returned again in plaintext.
- **AC-016-D:** Password-change impact on other sessions remains AUTH-OPEN-16 and must not be hard-coded before approval.

### REQ-021 — List/read memberships (IF-MEM-001)
- **AC-021-A:** Given an authorized institution administrator, when memberships are listed, then only memberships within the caller's approved institution/branch scope are returned.
- **AC-021-B:** Given a membership reference outside that scope, when read, then it is not disclosed.
- **AC-021-C:** Removing a membership must never delete the global User; the mutation endpoint/workflow remains an explicit design gap and is not covered as implemented by IF-MEM-001.
- **AC-021-D:** Pagination defaults to 25, caps at 100, and cursors cannot be replayed across users/scopes/filters.

### REQ-022 — List role templates (IF-RBAC-001)
- **AC-022-A:** Given an authorized caller, when role templates are listed, then only templates applicable to the approved scope are returned.
- **AC-022-B:** Given a role display label, when presented to a client, then it is never treated as an effective permission grant.
- **AC-022-C:** Given an unapproved role mapping, when a role is requested for assignment, then the system fails closed.

### REQ-023 — Read permission matrix (IF-RBAC-002)
- **AC-023-A:** Given the matrix remains Draft, when it is read, then response metadata explicitly identifies draft/non-operational status and placeholder entries.
- **AC-023-B:** Given a placeholder matrix cell, when authorization is evaluated, then that cell has no allow/deny effect.
- **AC-023-C:** The API must not imply that reading the matrix approves or activates its contents.

### REQ-024 — Assign role to membership (IF-RBAC-003)
- **AC-024-A:** Given an approved permission catalogue and authorized grantor, when a scoped role assignment is requested, then target membership, role and scope are validated against grantor authority.
- **AC-024-B:** Given a requested role/scope exceeds grantor rights or crosses platform/institution boundary, when submitted, then it is denied.
- **AC-024-C:** Given permission policy is Draft/unconfigured, when assignment is attempted, then the API returns the documented fail-closed response and grants no access.
- **AC-024-D:** Successful assignment is audited atomically and supports idempotent retry.

### REQ-025 — Manage permission delegation (IF-RBAC-004)
- **AC-025-A:** Given a delegation request, when submitted, then requested permissions and scope cannot exceed grantor authority and the request remains pending until approved.
- **AC-025-B:** Given an authorized approver, when approved, then effective delegation is limited to the approved permission/scope and policy-approved expiry.
- **AC-025-C:** Given rejection or revocation, when recorded, then the state transition is audited and subsequent authorization no longer relies on the revoked delegation.
- **AC-025-D:** Given the delegable-permission or expiry policy is unapproved, when an effective grant would be required, then the system fails closed.

## 4. Contract and test coverage matrix

| REQ | Primary contract operation(s) | Unit tests | Integration tests | Negative/security tests |
|---|---|---|---|---|
| 001 | create session | credential result, generic error mapping, MFA branch | session persistence and retrieval | enumeration, brute-force port unavailable, no session before MFA |
| 002 | verify MFA challenge | purpose binding, one-time consume | challenge persistence/consume transaction | replay, wrong user/purpose, expired, invalid proof |
| 003 | list/select membership | membership policy | session context binding | foreign/inactive membership, stale context |
| 004 | request recovery | generic response policy | challenge creation and delivery port | unknown/unverified channel, provider failure, enumeration |
| 005 | complete recovery | password policy, challenge validation | atomic password update + challenge consume | replay, expired, weak/common password, session-policy gap |
| 006 | verify contact | channel/purpose validation | verified-state persistence | wrong channel/user/purpose, replay, unverified staff contacts |
| 007 | claim admission | eligibility and ownership rules | link existing User to student record | collision, duplicate claim, student number alone |
| 008 | submit registration | input validation | pending request persistence | no verified phone, duplicate/pending request |
| 009 | review registration | reviewer policy/state machine | decision + membership + audit atomicity | unauthorized/cross-tenant, duplicate decision, UI gap |
| 010 | create invitation | inviter scope/role policy | invitation persistence and audit | privilege escalation, draft RBAC, replay |
| 011 | accept invitation | token/ownership rules | consume invite + membership transaction | expired/revoked/reused, contact mismatch, duplicate User |
| 012 | read profile | output schema/redaction | account-scoped read | IDOR, cross-user, secret/biometric leakage |
| 013 | update profile | field allowlist/contact verification | profile update + audit | unverified contact, cross-user, domain-record mutation |
| 014 | list sessions | owner filter/redaction | session-store query | cross-user access, secret leakage |
| 015 | revoke sessions | ownership/state rules | revocation and subsequent request rejection | cross-user, repeated revoke, propagation |
| 016 | account security | re-auth/MFA policy ports | credential/MFA update + audit | missing assurance, secret leakage, recovery replay |
| 021 | list/read memberships | scope filter/pagination | scoped repository query | cross-tenant, cursor reuse, User deletion invariant |
| 022 | list role templates | scope/template status | scoped template read | draft role not grant |
| 023 | read permission matrix | draft-state serialization | policy metadata read | placeholder never authorizes |
| 024 | assign membership role | grantor ceiling/policy state | assignment + audit | elevation, tenant boundary, policy unconfigured |
| 025 | delegation lifecycle | state machine/permission ceiling | request/decision/revoke transaction | excess scope, unauthorized approver, expired/revoked |

## 5. Test layers and execution strategy

### 5.1 OpenAPI contract tests
- Parse the YAML as OpenAPI 3.1 and fail on duplicate YAML keys, unresolved references, invalid schema constructs, duplicate operationIds and missing response definitions.
- Assert every operation has the expected `x-logical-interface-id`, canonical `HUD-FR-*` references and `REQ-*` references.
- Assert all protected operations declare session security and the intended CSRF/idempotency requirements.
- Assert all error responses use the shared ErrorEnvelope where specified.
- Assert pagination bounds/default exactly match the accepted Stage 2 values: default 25, maximum 100.
- Assert no literal placeholder cookie name is accepted for deployment; it remains a design placeholder.

### 5.2 Unit tests
- Use isolated fakes for identity context, membership context, authorization, contact verification, password hashing, MFA, session store, invitation tokens, registration review, audit and rate-limit policy.
- Test each domain rule and state transition independently, including valid, invalid, boundary, replay and conflict cases.
- Verify secret redaction by inspecting captured logs/audit payloads as well as response serialization.
- Verify all unconfigured mandatory policy ports fail closed.

### 5.3 Integration tests
- Use disposable PostgreSQL matching the approved pilot major version (PostgreSQL 18.x) for transaction, uniqueness, foreign-key, row-lock and concurrent-request tests.
- Test atomicity: business state and audit evidence commit together or both roll back.
- Test idempotency under sequential and concurrent retries.
- Test tenant isolation with at least two organizations and multiple branches.
- Test session revocation against a subsequent protected request.
- Test invitation and registration one-time state transitions under concurrent submissions.
- Never use real student data, real contact channels or production secrets in CI.

### 5.4 Security and abuse tests
- Authentication/account enumeration; password spraying/rate-limit port behavior; challenge replay; cross-user and cross-tenant object access; membership-context tampering; CSRF missing/invalid; session fixation/revocation; privilege escalation; role/delegation scope escalation; secret leakage; mass assignment; cursor tampering.
- Test that draft RBAC, missing authorization provider and unknown permission keys never grant access.
- Numeric abuse thresholds and TTLs are not asserted until approved; tests assert that the configured policy is invoked and that missing policy fails closed.

### 5.5 UI acceptance and accessibility tests
- Map each API action to its accepted screen/flow in HUD-03.6, HUD-03.16, HUD-03.17 and HUD-03.18.
- Verify loading, success, validation, denied, expired, conflict, offline/network failure and retry states.
- Verify Arabic RTL and English LTR, keyboard operation, focus handling, accessible labels and WCAG 2.2 AA target.
- REQ-009 cannot pass end-to-end UI acceptance until the reviewer-screen gap is resolved.
- Membership removal cannot pass UI acceptance until its interface and workflow are explicitly designed.

## 6. Test data and environment

- Use synthetic users: one student, one staff member, two institution administrators with distinct scopes, one platform administrator, and at least two organizations with multiple branches.
- Include users with zero, one and multiple memberships; active, suspended and removed memberships; verified/unverified contact combinations; pending/approved/rejected registration requests; valid/revoked/consumed invitations; active/revoked sessions; draft/approved role templates; pending/approved/rejected/revoked delegations.
- Use fake email/SMS delivery and deterministic clocks in unit tests. Use isolated disposable PostgreSQL for integration tests.
- Keep passwords and all challenge/token material synthetic and ephemeral. Do not store real face images or embeddings in identity tests.

## 7. Entry and exit criteria

### Entry
- HUD-BE-03.1 traceability approved.
- HUD-BE-03.2 OpenAPI contract baseline approved.
- Test fixtures and fakes can be designed without inventing unresolved security policy.
- Stage 2 schema and route definitions are available to the test author.

### Exit
- All 21 logical actions have explicit Given/When/Then criteria.
- Every action has positive, negative and relevant security/tenant-scope coverage.
- Contract tests cover every OpenAPI operation and shared schema.
- Unit/integration/security/UI test cases are mapped to the requirements.
- Every unresolved product/security/UI gap remains explicit with an owner/trigger; none is silently treated as passed.
- No production identity implementation is authorized by this test specification alone; each real adapter remains gated by the applicable AUTH-OPEN decision.

## 8. Open issues carried forward

| ID | Issue | Impact on tests | Required resolution |
|---|---|---|---|
| AUTH-OPEN-01..16 | Security policy details listed in HUD-BE-03.1 | Policy-specific boundary values cannot be asserted | Resolve before implementation or before the affected security gate |
| AUTH-OPEN-09 / REQ-009 | Reviewer screen missing | API contract tests possible; UI E2E incomplete | Add screen or approve mapping to existing workspace |
| HUD-FR-LIFE-002 | Membership removal interface absent | Read/list tests only; removal workflow cannot be accepted | Design explicit mutation interface and lifecycle |
| AUTH-OPEN-12 | RBAC permission catalogue/mapping is Draft | Assignment/delegation must fail closed | Approve permission keys, role mappings and delegation policy |
| AUTH-OPEN-14 | Cookie/CSRF specifics unresolved | Test required CSRF enforcement through policy boundary; exact token mechanics open | Approve concrete browser/session security policy |
| AUTH-OPEN-16 | Password-change session consequence | Do not assert unspecified session-revocation behavior | Decide before account-security implementation |

## 9. Explicit non-deliverables

This stage does not implement production code, database schema/migrations, authentication/session middleware, password hashing, MFA, OTP delivery, authorization rules, membership removal, reviewer UI, or real integration with email/SMS providers. It does not mark any test as executed or passed.

## 10. Review decision

- Status: **ACCEPTED — SPECIFICATION BASELINE ONLY** by project owner.
- The Given/When/Then criteria and layered test strategy are accepted for the 21 logical actions.
- No identity implementation tests are claimed as executed or passed. OpenAPI validation is recorded separately from runtime contract, unit, integration, security and UI tests.
- The reviewer-screen and membership-removal gaps and AUTH-OPEN decisions remain release blockers for their affected paths.
