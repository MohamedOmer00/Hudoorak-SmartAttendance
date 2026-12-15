# HUD-BE-03.5 — Security Deferred Decision Register and Release-Gate Integration

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-03 — Identity and Membership Foundation |
| Stage | 5 of 5 |
| Version | 0.1 |
| Status | ACCEPTED — DECISION REGISTER BASELINE |
| Branch | feature/hudoorak-identity-foundation-spec |
| Baselines | HUD-SRS-001 v1.0; HUD-BE-03.1 through HUD-BE-03.4; HUD-03.6, HUD-03.16, HUD-03.17, HUD-03.18 |
| Contract | `hudoorak-identity-v1.openapi.yaml` — 34 operationIds, OpenAPI 3.1 |

## 1. Purpose and control rule

This register consolidates the 16 unresolved AUTH-OPEN decisions and binds each to its canonical requirements, logical interfaces, exact OpenAPI operationIds, screens/flows, Stage 4 service ports, acceptance criteria/test obligations, accountable role and resolution gate.

It is a governance and traceability artifact only. It does **not** choose unresolved security settings, authorize production identity code, authorize database schema/migrations, activate RBAC, add missing UI, select providers, or enable protected attendance administration.

**Control rule:** no affected feature may move past its stated gate while its mandatory decision is unresolved. A placeholder, proposed value, successful contract validation, or fake-based unit test is not evidence that a production security policy has been approved or implemented.

## 2. Status vocabulary and gate definitions

- **OPEN — BLOCKS FEATURE IMPLEMENTATION:** the relevant real adapter or behavior cannot be implemented safely until the decision is approved.
- **OPEN — BLOCKS REAL DATA:** no real personal/student data may be processed by the affected path until the listed controls are approved, implemented and verified.
- **OPEN — BLOCKS PILOT:** the affected capability cannot be enabled in the Al-Arda pilot until its gate is passed.
- **OPEN — BLOCKS PRODUCTION:** production enablement remains blocked even if a restricted synthetic/local prototype exists.
- **RESOLVED:** only after a documented decision, implementation evidence where applicable, and passing tests are linked. No item is RESOLVED in this version.

Gate meanings:
1. **G0 — Contract/design:** before freezing an affected API/UI/service contract.
2. **G1 — Feature implementation:** before implementing the real security-sensitive adapter or behavior.
3. **G2 — Real-data enablement:** before real users, contacts, student records or institutional data enter the path.
4. **G3 — Pilot enablement:** before enabling the affected capability in the Al-Arda pilot.
5. **G4 — Production/release:** before production release or widening scope.

## 3. Decision register

### AUTH-OPEN-01 — Session lifetime, renewal and revocation propagation

| Field | Binding |
|---|---|
| Status / importance | OPEN; CRITICAL. Blocks real session implementation (G1), real-data access (G2), pilot authentication (G3), and production (G4). |
| Decision required | Absolute lifetime; idle timeout; renewal/rotation; concurrent-session policy; revocation propagation and maximum stale authorization window; behavior on password reset/change and account suspension. |
| Options to evaluate | Server-side opaque sessions with central lookup; server-side sessions with cache plus explicit invalidation; another reviewed design with equivalent immediate-revocation guarantees. No option is selected here. |
| Temporary assumption | Stage 2's server-side revocable session contract remains a design target only. No TTL or cache window is assumed. Fake clocks are test-only. |
| Requirements / interfaces | REQ-001..006, REQ-014..016; IF-AUTH-001..009; IF-USER-001..002. |
| OpenAPI operations | `createAuthenticationSession`, `verifyMfaChallenge`, `listMyMemberships`, `selectMyMembershipContext`, `requestPasswordRecovery`, `completePasswordRecovery`, `listMySessions`, `revokeMySession`, `revokeOtherMySessions`, `readMySecuritySettings`, `changeMyPassword`, `startMfaEnrollment`, `verifyMfaEnrollment`, `removeMyMfaFactor`, `regenerateMyRecoveryCodes`, `readMyProfile`, `updateMyProfile`. |
| Screens / flows | HUD-03.6 sign-in, MFA and recovery; HUD-03.16 account security and active sessions. |
| Ports | IdentityContextPort, SessionStorePort, UnitOfWorkPort, AuditWriterPort; API dependency boundary. |
| Acceptance / tests | AC-001-A..D, AC-002-A..D, AC-003-A..C, AC-005-A..C, AC-014-A..C, AC-015-A..D, AC-016-A..D; contract, session lifecycle, replay, ownership, revocation-followed-by-protected-request, concurrent revoke and propagation tests. |
| Accountable role / trigger | Security owner accountable; Backend architect responsible for design evidence. Decide before real session adapter work and before G2. Revalidate at G3/G4. |

### AUTH-OPEN-02 — MFA enforcement scope

| Field | Binding |
|---|---|
| Status / importance | OPEN; CRITICAL. The approved minimum is not open: MFA is required for institution/platform managers and sensitive operations. The remaining account-category and exception scope blocks G1/G2/G3. |
| Decision required | Identify any additional mandatory account categories, sensitive-operation catalogue, permitted exceptions, enrollment deadlines, reset/re-enrollment authority and assurance required for step-up. |
| Options to evaluate | Keep the approved minimum only; extend to additional categories/operations; risk-based step-up only where consistent with the mandatory minimum. Exceptions must be explicit, time-bound and audited. |
| Temporary assumption | Enforce the approved manager + sensitive-operation minimum. Never weaken it because a category is unspecified. |
| Requirements / interfaces | REQ-001, REQ-002, REQ-010, REQ-016, REQ-024, REQ-025; IF-AUTH-001, IF-AUTH-002, IF-AUTH-009, IF-IDENTITY-004, IF-IDENTITY-005, IF-RBAC-003, IF-RBAC-004. |
| OpenAPI operations | `createAuthenticationSession`, `verifyMfaChallenge`, `createStaffInvitation`, `acceptStaffInvitation`, `readMySecuritySettings`, `changeMyPassword`, `startMfaEnrollment`, `verifyMfaEnrollment`, `removeMyMfaFactor`, `regenerateMyRecoveryCodes`, `assignRoleToMembership`, `requestPermissionDelegation`, `decidePermissionDelegation`. |
| Screens / flows | HUD-03.6 authentication/MFA; HUD-03.16 security settings; HUD-03.17 staff invitations; HUD-03.18 role assignment/delegation. |
| Ports | MfaVerifierPort, AuthorizationPort, IdentityContextPort, SessionStorePort, AuditWriterPort. |
| Acceptance / tests | AC-001-A..D, AC-002-A..D, AC-010-A..C, AC-011-A..D, AC-016-A..D, AC-024-A..D, AC-025-A..D; category matrix, step-up assurance, bypass, exception expiry and reset authorization tests. |
| Accountable role / trigger | Security owner accountable with product owner approving scope. Decide before implementing real MFA and before manager/staff real-data access. |

### AUTH-OPEN-03 — MFA factors and recovery lifecycle

| Field | Binding |
|---|---|
| Status / importance | OPEN; CRITICAL. Blocks real MFA adapter and factor-management implementation (G1), manager access to real data (G2), and pilot (G3). |
| Decision required | Approved factor(s), enrollment proof, challenge binding/expiry/attempts, recovery-code format/count/storage, regeneration, lost-device recovery, factor removal/reset, recovery identity proof and support escalation. |
| Options to evaluate | TOTP authenticator; hardware-backed/WebAuthn factor; approved combinations and recovery paths. SMS/email must not be assumed to be an MFA factor merely because they are contact channels. |
| Temporary assumption | MFA is mandatory for the approved minimum scope; no factor or recovery method is selected. No final authenticated session after an unsatisfied MFA challenge. |
| Requirements / interfaces | REQ-002, REQ-016; IF-AUTH-002, IF-AUTH-009. |
| OpenAPI operations | `verifyMfaChallenge`, `readMySecuritySettings`, `changeMyPassword`, `startMfaEnrollment`, `verifyMfaEnrollment`, `removeMyMfaFactor`, `regenerateMyRecoveryCodes`. |
| Screens / flows | HUD-03.6 MFA challenge; HUD-03.16 security settings, enrollment, recovery and factor removal. |
| Ports | MfaVerifierPort, IdentityContextPort, SessionStorePort, AuditWriterPort, RateLimitPolicyPort. |
| Acceptance / tests | AC-002-A..D, AC-016-A..D; purpose binding, replay, enrollment ownership, recovery-code one-time use, regeneration invalidation, lost-device and unauthorized reset tests. |
| Accountable role / trigger | Security owner accountable; product owner approves recovery support process. Decide before any real factor enrollment or recovery implementation and before G2. |

### AUTH-OPEN-04 — Phone/email verification provider and challenge lifecycle

| Field | Binding |
|---|---|
| Status / importance | OPEN; HIGH. Blocks real provider integration (G1), real contact verification and student/staff onboarding (G2/G3). |
| Decision required | Provider and fallback; channel eligibility; challenge lifetime; retry/resend/cooldown; delivery failure behavior; cost/availability monitoring; generic anti-enumeration responses; provider-secret handling. |
| Options to evaluate | Approved SMS provider, email provider, or institution-controlled gateway with documented fallback and delivery observability. Provider selection is deferred. |
| Temporary assumption | Fakes only. Student phone verification remains mandatory; student email may be absent; staff/admin phone and email must both be verified. |
| Requirements / interfaces | REQ-004..011, REQ-013; IF-AUTH-004..006, IF-IDENTITY-001..005, IF-USER-002. |
| OpenAPI operations | `requestPasswordRecovery`, `completePasswordRecovery`, `startContactVerification`, `confirmContactVerification`, `claimPreloadedStudentAdmission`, `submitStudentRegistration`, `decideStudentRegistration`, `createStaffInvitation`, `acceptStaffInvitation`, `updateMyProfile`. |
| Screens / flows | HUD-03.6 recovery, phone/email verification, student onboarding, invitation acceptance; HUD-03.16 contact changes. |
| Ports | ContactVerificationPort, RateLimitPolicyPort, InvitationTokenPort, RegistrationReviewPort, AuditWriterPort, UnitOfWorkPort. |
| Acceptance / tests | AC-004-A..C, AC-005-A..C, AC-006-A..D, AC-007-A..C, AC-008-A..C, AC-009-A..D, AC-010-A..C, AC-011-A..D, AC-013-A..D; provider outage, replay, wrong-purpose, unverified-channel and enumeration tests. |
| Accountable role / trigger | Product owner accountable for provider choice/cost; security owner for challenge policy. Decide before real provider integration and before real onboarding (G2). |

### AUTH-OPEN-05 — Rate limits, lockout and abuse thresholds

| Field | Binding |
|---|---|
| Status / importance | OPEN; CRITICAL. Anti-brute-force protection is already mandatory; numeric policy and response remain open. Blocks real authentication/recovery/challenge implementation (G1) and G2/G3. |
| Decision required | Per-account, IP, contact, device and network thresholds; progressive delay/lockout; recovery/unlock; alerting; distributed rate-limit consistency; privacy-safe telemetry and denial-of-service trade-offs. |
| Options to evaluate | Layered rate limits with progressive throttling; temporary lockout with secure recovery; risk signals plus throttling. Exact values require threat review and pilot-host/provider capacity evidence. |
| Temporary assumption | Required RateLimitPolicyPort must fail closed when unavailable. No numeric threshold or permanent lockout is invented. |
| Requirements / interfaces | REQ-001..006, REQ-010..011; IF-AUTH-001..006, IF-IDENTITY-004..005. |
| OpenAPI operations | `createAuthenticationSession`, `verifyMfaChallenge`, `requestPasswordRecovery`, `completePasswordRecovery`, `startContactVerification`, `confirmContactVerification`, `createStaffInvitation`, `acceptStaffInvitation`. |
| Screens / flows | HUD-03.6 sign-in, MFA, recovery, contact verification and invitation acceptance. |
| Ports | RateLimitPolicyPort, ContactVerificationPort, MfaVerifierPort, InvitationTokenPort, AuditWriterPort. |
| Acceptance / tests | AC-001-A..D, AC-002-A..D, AC-004-A..C, AC-005-A..C, AC-006-A..D, AC-010-A..C, AC-011-A..D; distributed burst, enumeration, throttling, lockout recovery, dependency-unavailable and abuse-alert tests. |
| Accountable role / trigger | Security owner accountable; operations owner validates deployment capacity. Decide before real authentication/contact provider implementation and G2. |

### AUTH-OPEN-06 — Argon2id cost parameters and rehash strategy

| Field | Binding |
|---|---|
| Status / importance | OPEN; HIGH. Algorithm and minimum password length are approved; cost parameters must be benchmarked before real password storage (G1/G2). |
| Decision required | Memory, time and parallelism costs; maximum resource budget; rehash-on-login/versioning; migration behavior; denial-of-service protection around expensive verification. |
| Options to evaluate | Benchmark multiple Argon2id profiles on the approved pilot host and choose a profile balancing resistance, concurrency and available memory. |
| Temporary assumption | Argon2id remains mandatory, password minimum remains 12 characters, common/known-compromised values are rejected, and input is never silently truncated. No numeric Argon2 parameters are assumed. |
| Requirements / interfaces | REQ-001, REQ-005, REQ-016; IF-AUTH-001, IF-AUTH-005, IF-AUTH-009. |
| OpenAPI operations | `createAuthenticationSession`, `completePasswordRecovery`, `changeMyPassword`. |
| Screens / flows | HUD-03.6 sign-in/recovery; HUD-03.16 password change. |
| Ports | PasswordHasherPort, UnitOfWorkPort, RateLimitPolicyPort, AuditWriterPort. |
| Acceptance / tests | AC-001-A..D, AC-005-A..C, AC-016-A..D; benchmark record, hash verification, needs_rehash, weak/common password rejection, no truncation, concurrent verification resource tests. |
| Accountable role / trigger | Security owner accountable; backend/operations jointly run benchmark. Decide before storing any real password hash (G2). |

### AUTH-OPEN-07 — Phone/email normalization and uniqueness

| Field | Binding |
|---|---|
| Status / importance | OPEN; HIGH. Blocks identity/contact persistence rules (G1) and real account onboarding (G2). |
| Decision required | Canonical phone format and country handling; email normalization rules; global uniqueness scope; verified/unverified duplicate handling; historical data cleanup; safe collision resolution without account merging. |
| Owner-approved sub-decisions (2026-12-14) | Phone canonicalization uses E.164; national-format entry requires an explicitly selected region and the original display value is retained. Hudoorak email login/uniqueness is case-insensitive; retain the entered display form and do not strip plus-tags, remove dots, or collapse provider-specific aliases. Verified, non-retired phone/email ownership is globally unique across all Users, regardless of User account state; account suspension/disablement does not release a contact. |
| Remaining decision scope | Ownership proof and safe contact-release/recovery procedure; historical collision cleanup; verification transaction and race behavior; selected provider compatibility and operational policy. |
| Temporary assumption | No fuzzy/name-based account merge. Student email remains optional; staff/admin email and phone remain verified requirements. Do not treat unverified contact as a login/recovery channel. Preserve contact ownership until an explicitly approved, verified and audited retirement/release flow. |
| Requirements / interfaces | REQ-001, REQ-006..013; IF-AUTH-001, IF-AUTH-006, IF-IDENTITY-001..005, IF-USER-001..002. |
| OpenAPI operations | `createAuthenticationSession`, `startContactVerification`, `confirmContactVerification`, `claimPreloadedStudentAdmission`, `submitStudentRegistration`, `decideStudentRegistration`, `createStaffInvitation`, `acceptStaffInvitation`, `readMyProfile`, `updateMyProfile`. |
| Screens / flows | HUD-03.6 sign-in/onboarding/verification; HUD-03.16 profile/contact update; HUD-03.17 user/membership administration. |
| Ports | ContactVerificationPort, MembershipContextPort, RegistrationReviewPort, UnitOfWorkPort, AuditWriterPort; domain value objects. |
| Acceptance / tests | AC-001-A..D, AC-006-A..D, AC-007-A..C, AC-008-A..C, AC-009-A..D, AC-010-A..C, AC-011-A..D, AC-012-A..C, AC-013-A..D; normalization equivalence, uniqueness race, duplicate verified/unverified contact and collision-review tests. |
| Accountable role / trigger | Product/data owner accountable; security owner reviews account-takeover risk. Decide before identity schema constraints and G2. |

### AUTH-OPEN-08 — Staff invitation expiry, resend and cancellation

| Field | Binding |
|---|---|
| Status / importance | OPEN; HIGH. Blocks real invitation-token lifecycle (G1) and staff activation (G2/G3). |
| Decision required | Expiry duration; resend/cooldown limits; whether resend rotates the token; cancellation/revocation; inviter permission revalidation; invitee binding and delivery channel; audit events. |
| Options to evaluate | Single-use expiring invitation with token rotation on resend; explicit revocation and inviter revalidation; alternative only if equivalent replay protection is demonstrated. |
| Temporary assumption | Single-use, ownership-bound, expiring and revocable invitation semantics remain required. Duration and resend rules are not set. |
| Requirements / interfaces | REQ-010..011; IF-IDENTITY-004..005. |
| OpenAPI operations | `createStaffInvitation`, `acceptStaffInvitation`. |
| Screens / flows | HUD-03.17 staff invitation management; HUD-03.6 invitation acceptance. |
| Ports | InvitationTokenPort, ContactVerificationPort, AuthorizationPort, MembershipContextPort, AuditWriterPort, UnitOfWorkPort. |
| Acceptance / tests | AC-010-A..C, AC-011-A..D; expired/revoked/reused token, resend rotation, wrong invitee, inviter authority changed and concurrent acceptance tests. |
| Accountable role / trigger | Institution product owner accountable; security owner approves token lifecycle. Decide before real invitation service and staff activation (G2). |

### AUTH-OPEN-09 — Student-registration reviewer screen

| Field | Binding |
|---|---|
| Status / importance | OPEN; HIGH. Blocks end-to-end onboarding acceptance and student pilot activation (G0/G2/G3); API design alone does not close it. |
| Decision required | Add a dedicated reviewer screen or formally map the review action to an existing approved workspace; define reviewer queue, detail, evidence, approve/reject, reason, conflict and audit states. |
| Options to evaluate | Dedicated institution reviewer screen; explicitly approved extension of an existing institution administration workspace. No screen is silently assumed. |
| Temporary assumption | RegistrationReviewPort and API operation may be specified/tested with fakes, but no real student registration can be approved operationally without an approved reviewer UI and authorized reviewer workflow. |
| Requirements / interfaces | REQ-009; IF-IDENTITY-003. |
| OpenAPI operations | `decideStudentRegistration`. |
| Screens / flows | Current HUD-03.6 student self-registration is covered; dedicated reviewer screen is missing from accepted HUD-03.6/03.17 inventory. |
| Ports | RegistrationReviewPort, AuthorizationPort, MembershipContextPort, AuditWriterPort, UnitOfWorkPort. |
| Acceptance / tests | AC-009-A..D; API authorization/state tests plus UI E2E, accessibility and reviewer audit tests. AC-009-D explicitly prevents API-only sign-off. |
| Accountable role / trigger | Product owner accountable; UX/Figma designer responsible for screen proposal; institution operations approves reviewer role. Resolve at G0 before final UI/API acceptance and before student pilot activation (G3). |

### AUTH-OPEN-10 — Student admission eligibility and identity collision

| Field | Binding |
|---|---|
| Status / importance | OPEN; CRITICAL. Blocks real preloaded-record linking and self-registration reconciliation (G1/G2/G3). |
| Decision required | Authoritative admission source and eligible statuses; matching fields; ownership proof; duplicate/ambiguous record exception process; reassignment prohibition; reviewer escalation and audit evidence. |
| Options to evaluate | Exact source-record reference plus verified contact ownership; supervised institutional review for collisions; explicit correction workflow. Student number alone is insufficient. |
| Temporary assumption | Never merge/reassign by name, student number alone or fuzzy similarity. Ambiguous ownership is held for authorized review; no membership activation until resolved. |
| Requirements / interfaces | REQ-007..009; IF-IDENTITY-001..003. |
| OpenAPI operations | `claimPreloadedStudentAdmission`, `submitStudentRegistration`, `decideStudentRegistration`. |
| Screens / flows | HUD-03.6 preloaded admission claim and student self-registration; reviewer UI remains AUTH-OPEN-09 gap. |
| Ports | MembershipContextPort, RegistrationReviewPort, ContactVerificationPort, AuthorizationPort, AuditWriterPort, UnitOfWorkPort. |
| Acceptance / tests | AC-007-A..C, AC-008-A..C, AC-009-A..D; duplicate claim races, already-linked record, cross-institution record, student-number-only denial and supervised exception tests. |
| Accountable role / trigger | Institution registrar/data owner accountable; security owner reviews ownership proof. Decide before importing/using real admission data (G2). |

### AUTH-OPEN-11 — Employee/staff domain record

| Field | Binding |
|---|---|
| Status / importance | OPEN; HIGH. Blocks complete staff identity/domain persistence and some staff administration (G0/G1/G2). |
| Decision required | Employee record identifiers and minimum attributes; source of truth; employment status lifecycle; relation to global User and Membership; who can create/update; historical retention. |
| Options to evaluate | Separate Employee domain record linked to User and institution Membership; integrate an approved HR source later. Do not store employment fields in User or conflate Employee with Membership. |
| Temporary assumption | Staff invitation may establish an invitation/membership workflow only when required domain record rules are defined; no invented employee schema or attributes. |
| Requirements / interfaces | REQ-010..013, REQ-021; IF-IDENTITY-004..005, IF-USER-001..002, IF-MEM-001. |
| OpenAPI operations | `createStaffInvitation`, `acceptStaffInvitation`, `readMyProfile`, `updateMyProfile`, `listInstitutionMemberships`, `readInstitutionMembership`. |
| Screens / flows | HUD-03.17 user/membership administration; HUD-03.16 unified account profile; HUD-03.6 invitation acceptance. |
| Ports | MembershipContextPort, IdentityContextPort, AuthorizationPort, AuditWriterPort, UnitOfWorkPort; domain/application boundary. |
| Acceptance / tests | AC-010-A..C, AC-011-A..D, AC-012-A..C, AC-013-A..D, AC-021-A..D; separation tests proving User, Membership and Employee identities are not conflated. |
| Accountable role / trigger | Institution HR/registrar data owner accountable; product owner approves scope. Decide before employee schema/API implementation and before real staff onboarding (G2). |

### AUTH-OPEN-12 — RBAC permission catalogue, role mapping and delegation semantics

| Field | Binding |
|---|---|
| Status / importance | OPEN; CRITICAL. HUD-03.18 matrix is Draft/non-operational. Blocks effective authorization grants, role assignment/delegation implementation and enabling protected admin APIs (G1/G2/G3). |
| Decision required | Canonical permission keys; role-to-permission mapping; platform/institution/branch boundaries; deny/override semantics; combined roles; grantor ceiling; delegation eligibility/approval/expiry; sensitive-operation step-up. |
| Options to evaluate | Explicit permission catalogue with versioned, reviewed role templates and resource scopes; deny-by-default policy; separately governed platform and institution permissions. No role label is an authorization grant. |
| Temporary assumption | AuthorizationPort fails closed for unknown/unconfigured permissions and Draft mappings. Existing `x-authz: TBD` remains unresolved. No default allow, role-name inference or client-side authorization. |
| Requirements / interfaces | REQ-003, REQ-009..010, REQ-013, REQ-016, REQ-021..025; IF-AUTH-003, IF-IDENTITY-003..005, IF-USER-002, IF-MEM-001, IF-RBAC-001..004. |
| OpenAPI operations | `listMyMemberships`, `selectMyMembershipContext`, `decideStudentRegistration`, `createStaffInvitation`, `acceptStaffInvitation`, `updateMyProfile`, `listInstitutionMemberships`, `readInstitutionMembership`, `proposeMembershipRemoval`, `listInstitutionRoleTemplates`, `readInstitutionPermissionMatrix`, `assignRoleToMembership`, `listPermissionDelegations`, `requestPermissionDelegation`, `decidePermissionDelegation`, `revokePermissionDelegation`. |
| Screens / flows | HUD-03.17 users/memberships and invitations; HUD-03.18 role templates, Draft permission matrix, role assignment and delegation. |
| Ports | AuthorizationPort, MembershipContextPort, IdentityContextPort, AuditWriterPort, UnitOfWorkPort, MfaVerifierPort. |
| Acceptance / tests | AC-003-A..C, AC-009-A..D, AC-010-A..C, AC-011-A..D, AC-013-A..D, AC-016-A..D, AC-021-A..D, AC-022-A..C, AC-023-A..C, AC-024-A..D, AC-025-A..D; permission matrix state, unknown permission, privilege escalation, cross-tenant, delegation ceiling, revoked delegation and fail-closed tests. |
| Accountable role / trigger | Security owner accountable; platform and institution product owners approve their respective scopes. Decide before AuthorizationPort real adapter and before any protected admin route is enabled. |



**RG-07 design proposal link — 2026-12-14:** The engineering recommendation for the existing IF-RBAC-001..004 contract is recorded in `HUD-BE-04.27-auth-open-12-rbac-permission-role-assignment-and-delegation-proposal-v0.1.md`. It recommends Membership-bound RBAC with server-side resource/scope checks, deny-by-default, one selected Membership context per request, grant ceilings, independent approval for privileged grants, and bounded delegation. It deliberately assigns no canonical permission keys or effective role mappings. AUTH-OPEN-12 remains OPEN; all `x-authz: TBD` / `x-required-permission: TBD` declarations remain fail-closed.
### AUTH-OPEN-13 — User and Membership identifier strategy

| Field | Binding |
|---|---|
| Status / importance | OPEN; HIGH. Blocks identity persistence schema freeze and public contract finalization (G0/G1); must be settled before real-data migration (G2). |
| Decision required | Internal primary-key types; public opaque references; global uniqueness; tenant-scoped uniqueness where needed; migration/compatibility with existing Student/Organization/Branch identifiers; ID exposure and enumeration resistance. |
| Owner-approved sub-decision (2026-12-14) | Use UUIDv4 for newly created identity-owned entities and PostgreSQL native UUID columns for their primary keys. Preserve the existing INTEGER primary keys for Organization, Branch and Student; do not re-key prototype or Gate Attendance records. New identity API references use canonical UUID strings where the resource contract is approved. |
| Remaining decision scope | Opaque public-reference mapping for existing Organization/Branch/Student records; exact API compatibility mapping and migration/backfill approach; final inventory of which identity resources expose UUID references. |
| Temporary assumption | Use UUIDv4/native PostgreSQL UUID for new identity-owned entities as accepted. Existing Organization/Branch/Student INTEGER keys remain unchanged. UUIDs are identifiers, not authorization tokens; tenant and permission checks remain mandatory. |
| Requirements / interfaces | REQ-001..003, REQ-007..013, REQ-021..025; all 21 accepted logical interfaces plus proposed IF-MEM-002. |
| OpenAPI operations | All 34 operations in `hudoorak-identity-v1.openapi.yaml`; every path/body reference containing User, Membership, Student, Invitation, Session, Role or Delegation identifiers. |
| Screens / flows | HUD-03.6, HUD-03.16, HUD-03.17 and HUD-03.18 wherever identifiers are selected, displayed or submitted. |
| Ports | IdentityContextPort, MembershipContextPort, InvitationTokenPort, SessionStorePort, RegistrationReviewPort; domain value objects and repositories. |
| Acceptance / tests | All AC-001..016 and AC-021..025; identifier uniqueness, non-enumerability expectations, foreign-key consistency, tenant-bound reference rejection and migration compatibility tests. |
| Accountable role / trigger | Backend architect accountable; database architect reviews. Decide before identity ERD/schema approval and before any real-data migration (G2). |

### AUTH-OPEN-14 — Session cookie, CSRF, origin and proxy trust

| Field | Binding |
|---|---|
| Status / importance | OPEN; CRITICAL. Blocks browser session implementation and all cookie-authenticated state-changing operations (G1); blocks real-data access and pilot browser use (G2/G3). |
| Decision required | Cookie name/domain/path/Secure/HttpOnly/SameSite; session rotation; CSRF token issuance and validation; trusted origins; CORS; reverse-proxy header trust; TLS termination and forwarded-header handling. |
| Options to evaluate | Host-only secure HttpOnly cookie plus synchronizer/double-submit CSRF design, with explicit trusted-origin and reverse-proxy configuration. Exact pattern/values require deployment review. |
| Temporary assumption | Preserve accepted target: HttpOnly + Secure + SameSite and separate CSRF validation for cookie-authenticated mutations. OpenAPI cookie name is a placeholder and MUST NOT be deployed literally. No wildcard origin or untrusted forwarded-header trust. |
| Requirements / interfaces | REQ-001..003, REQ-013..016, REQ-021..025; protected session and mutation operations. |
| OpenAPI operations | All 34 operations using `SessionCookie`; especially `selectMyMembershipContext`, `completePasswordRecovery` when session-bound, `confirmContactVerification` when session-bound, `revokeMySession`, `revokeOtherMySessions`, `changeMyPassword`, MFA factor operations, `updateMyProfile`, membership/role/delegation mutations. |
| Screens / flows | HUD-03.6 browser auth/recovery; HUD-03.16 account/session management; HUD-03.17 administration; HUD-03.18 RBAC. |
| Ports | API dependencies, IdentityContextPort, SessionStorePort, CsrfPolicyPort, AuthorizationPort, AuditWriterPort. |
| Acceptance / tests | AC-001-A..D, AC-002-A..D, AC-003-A..C, AC-013-A..D, AC-014-A..C, AC-015-A..D, AC-016-A..D, AC-021-A..D, AC-024-A..D, AC-025-A..D; missing/invalid CSRF, cross-origin, cookie flags, proxy spoofing, session fixation and browser E2E tests. |
| Accountable role / trigger | Security owner accountable; deployment/network owner validates Nginx/TLS/proxy behavior. Decide before browser session adapter and before G2/G3. |

### AUTH-OPEN-15 — Account linking and contact-change notification

| Field | Binding |
|---|---|
| Status / importance | OPEN; HIGH. Blocks real linking/contact-change flows and safe recovery/identity continuity (G1/G2). |
| Decision required | Proof required to link a preloaded Student or existing User; step-up/re-authentication; notification to old and new channels; delivery failure handling; suspicious-change response; contact replacement cooldown and recovery. |
| Options to evaluate | Verify new channel and require current-account proof or supervised review for high-risk linking; notify prior verified channel where available; maintain an auditable exception process. Exact notification policy remains open. |
| Temporary assumption | Never auto-merge on display-name/student-number similarity. Require ownership proof before linking. Contact change is not considered verified until the new channel is verified. |
| Requirements / interfaces | REQ-006..007, REQ-011..013; IF-AUTH-006, IF-IDENTITY-001, IF-IDENTITY-005, IF-USER-002. |
| OpenAPI operations | `startContactVerification`, `confirmContactVerification`, `claimPreloadedStudentAdmission`, `acceptStaffInvitation`, `updateMyProfile`. |
| Screens / flows | HUD-03.6 student claim and invitation acceptance; HUD-03.16 profile/contact update and account security. |
| Ports | ContactVerificationPort, IdentityContextPort, MembershipContextPort, RegistrationReviewPort, AuditWriterPort, UnitOfWorkPort. |
| Acceptance / tests | AC-006-A..D, AC-007-A..C, AC-011-A..D, AC-013-A..D; linking to owned/unowned record, old-contact notification, verification failure, takeover attempt and audit tests. |
| Accountable role / trigger | Security owner accountable; product owner approves user-notification experience. Decide before account-linking/contact-change production flows and G2. |

### AUTH-OPEN-16 — Password-change consequences for existing sessions

| Field | Binding |
|---|---|
| Status / importance | OPEN; CRITICAL. Blocks password-change production behavior (G1) and account-security release (G2/G3). |
| Decision required | Revoke all other sessions or preserve selected trusted sessions; current session rotation; MFA re-challenge; behavior after recovery versus authenticated password change; notification and audit. |
| Options to evaluate | Revoke all sessions except a newly rotated current session; revoke all sessions including current and require sign-in; another explicit policy justified by risk. No option selected. |
| Temporary assumption | Do not hard-code session consequences. Password change must not silently bypass session-security policy; keep SessionStorePort operation injectable and fail closed when policy is unconfigured. |
| Requirements / interfaces | REQ-005, REQ-015..016; IF-AUTH-005, IF-AUTH-008, IF-AUTH-009. |
| OpenAPI operations | `completePasswordRecovery`, `revokeMySession`, `revokeOtherMySessions`, `changeMyPassword`. |
| Screens / flows | HUD-03.6 password recovery; HUD-03.16 password change and active sessions. |
| Ports | SessionStorePort, PasswordHasherPort, MfaVerifierPort, IdentityContextPort, AuditWriterPort, UnitOfWorkPort. |
| Acceptance / tests | AC-005-A..C, AC-015-A..D, AC-016-A..D; recovery-vs-change distinction, concurrent session use, revocation propagation, current-session behavior, MFA re-challenge and audit tests. |
| Accountable role / trigger | Security owner accountable; product owner approves user-facing session messaging. Decide before password-change/recovery production implementation and before G2. |

### Owner-approved sub-decisions — 2026-12-14

The owner accepted the following bounded decisions within AUTH-OPEN-07 and AUTH-OPEN-13:

- AUTH-OPEN-07: E.164 phone canonicalization with explicit region selection for national-format input; case-insensitive Hudoorak email login/uniqueness; preserve contact display values and do not collapse plus-tags/dot/provider aliases; globally reserve every verified non-retired contact to one User regardless of account state.
- AUTH-OPEN-13: UUIDv4/native PostgreSQL UUID for new identity-owned keys; preserve existing Organization/Branch/Student INTEGER primary keys; publish UUID strings for newly approved identity API resources.

These are accepted sub-decisions only. AUTH-OPEN-07 remains OPEN for contact ownership proof/release, historical collision handling and provider/transaction controls. AUTH-OPEN-13 remains OPEN for legacy public-reference mapping and API compatibility. No AUTH-OPEN item is marked RESOLVED by this addendum, and no schema or runtime change is authorized.

## 3.17 Current AUTH-OPEN proposal and evidence cross-reference — 2026-12-14

The following artifacts are supporting design proposals and evidence records. They do not close the corresponding security decision or authorize implementation.

| Decision | Current supporting artifact(s) | Closure still requires |
|---|---|---|
| AUTH-OPEN-01 | HUD-BE-04.19 session lifetime, renewal and revocation proposal | Security approval, selected expiry/concurrency/revocation policy, real session-store tests |
| AUTH-OPEN-02 | HUD-BE-04.22 MFA factor proposal; HUD-BE-04.31 enforcement-scope proposal | Final mandatory account categories, sensitive-operation catalogue, exceptions and enrollment deadlines |
| AUTH-OPEN-03 | HUD-BE-04.22 MFA factors, enrollment, recovery and reset proposal | Approved factor profile, recovery proof, lost-device authority and factor lifecycle tests |
| AUTH-OPEN-04 | HUD-BE-04.25 contact provider and challenge lifecycle proposal | Approved email/SMS provider or gateway, data-processing terms, Sudan reachability, delivery policy and secrets controls |
| AUTH-OPEN-05 | HUD-BE-04.23 rate-limits, lockout and abuse proposal | Numeric thresholds, OIU NAT/traffic evidence, provider throughput, operations capacity and abuse tests |
| AUTH-OPEN-06 | HUD-BE-04.24 Argon2id parameter and benchmark proposal | Actual pilot host, cgroup/concurrency benchmark, approved cost profile, rehash and resource tests |
| AUTH-OPEN-07 | HUD-BE-04.8/04.9 contact model; HUD-BE-04.29 contact release, collision and recovery proposal | Owner-approved release/recovery process, historical collision cleanup, recycled-number/retention policy and race tests |
| AUTH-OPEN-08 | HUD-BE-04.26 staff invitation lifecycle proposal | Approved expiry, resend/cooldown, cancellation authority, token rotation, inviter revalidation and delivery policy |
| AUTH-OPEN-09 | HUD-BE-04.4 action traceability; HUD-BE-04.5 reviewer authority; HUD-BE-04.6 read contract; HUD-BE-04.7 screen alignment; HUD-03-23 | Institution-approved reviewer appointment, authority/COI process, accepted read contract, complete responsive/accessibility evidence and end-to-end tests |
| AUTH-OPEN-10 | HUD-BE-04.8/04.10 domain and source model; HUD-BE-04.14 OIU public source discovery; HUD-BE-04.15 import row-history review | Written Registrar/ICTC source authority, supported API/export, external key, eligible status map, field allowlist, ownership evidence and conflict authority |
| AUTH-OPEN-11 | HUD-BE-04.8/04.9 Employee model; HUD-BE-04.17 pilot Employee lifecycle | Institution HR/Registrar confirmation of employment authority, employee reference, lifecycle, rehire, retention and access revocation |
| AUTH-OPEN-12 | HUD-BE-04.16 Membership scope; HUD-BE-04.27 RBAC/role assignment/delegation; HUD-BE-04.32 Gate Attendance authorizer integration | Approved permission catalogue/keys, role mappings, grant and delegation authority, separation of duties, trusted adapter and PostgreSQL/API authorization tests |
| AUTH-OPEN-13 | HUD-BE-04.8/04.9 identifier proposal; HUD-BE-04.30 legacy public-reference mapping | Backend/database acceptance of additive UUID public references, API exposure list, migration/backfill and legacy compatibility tests |
| AUTH-OPEN-14 | HUD-BE-04.20 cookie, CSRF, origin and proxy trust proposal | Approved cookie/CSRF bootstrap, public origin, TLS/HSTS, Nginx forwarded-header trust and browser/proxy tests |
| AUTH-OPEN-15 | HUD-BE-04.28 account linking and contact-change notification proposal; HUD-BE-04.29 contact release/recovery | Approved old-channel notification, lost-channel recovery, Student ownership evidence, collision support and provider failure policy |
| AUTH-OPEN-16 | HUD-BE-04.19 session policy; HUD-BE-04.21 password-change/recovery session effects | Security approval of current-session rotation, all-session recovery revocation, credential-version/transaction semantics and concurrency tests |

### Status control

- All 16 AUTH-OPEN decisions remain OPEN in whole or in part.
- The owner-approved bounded sub-decisions for AUTH-OPEN-07 (canonicalization and global verified-contact ownership) and AUTH-OPEN-13 (UUIDv4/native UUID for new identity keys while preserving legacy INTEGER keys) remain accepted but do not close either full decision.
- The proposals assign no final role mapping, canonical permission key, provider, NIST AAL, numeric rate-limit threshold, retention duration, or institution-specific admission/employment policy unless a separate owner decision is recorded.
- No proposal-local test ID is counted as executed evidence. The existing RG-02 38-test result remains separate and does not validate these proposals.
- Re-check this cross-reference whenever a proposal, canonical decision, accepted API, screen or implementation gate changes.

## 4. Cross-workstream release blockers and existing Gate Attendance dependency

The identity workstream is not isolated from the already-built Gate Attendance slice:

1. Gate Attendance administrative endpoints use a trusted server-side `app.state.attendance_admin_authorizer` provider and fail closed when it is absent.
2. The identity/Membership/Role authorization module is not implemented or wired. The HUD-03.18 role-permission matrix remains Draft.
3. Therefore all protected attendance administration endpoints must remain unavailable (fail closed) until AUTH-OPEN-12 is resolved, an approved permission catalogue/mapping exists, the trusted identity context is integrated, and cross-module authorization tests pass.
4. Do not use a fake authorization adapter in a deployed environment. Do not pass actor IDs, tenant IDs or permissions from client input.
5. Gate device bearer credentials are a separate machine identity boundary; they do not authenticate human administrators and do not substitute for the identity/session system.
6. Real student attendance data also requires the wider security/privacy/deployment controls in the HUD-BE-01 deferral register, including TLS, encryption at rest and backup, key management, approved retention/legal hold, incident response, restore evidence and least-privilege operations. This identity register does not close those separate controls.

## 5. Cross-cutting obligations that apply to every decision and interface

- **No secrets in logs/audit:** no passwords, password hashes, OTP proofs, MFA secrets/recovery codes, invitation secrets, session cookies, CSRF tokens, device credentials, face images or embeddings.
- **Tenant isolation:** server derives tenant/branch scope from trusted identity and membership context; client scope is only a selection request.
- **Fail closed:** missing policy/provider, unknown permission, Draft RBAC or unresolved mandatory security configuration must never grant access.
- **Atomic audit:** sensitive state changes and required audit evidence commit together or roll back together.
- **Anti-enumeration:** authentication/recovery/contact initiation must not reveal whether an account or contact exists.
- **No false assurance:** fakes, OpenAPI validation and unit tests do not prove provider security, production crypto configuration, distributed revocation, UI completeness or deployment readiness.
- **No unowned TBD:** each TBD must map to one or more AUTH-OPEN IDs, an accountable role, an affected interface and a release gate.

## 6. Global interface-to-test-to-security release checklist

A release reviewer must complete this checklist for the exact commit being considered.

| Check | Required evidence | Current status |
|---|---|---|
| Every user action has a designed screen or an explicit approved non-UI/system boundary | Screen/action inventory and traceability; gaps explicitly approved | PARTIAL — REQ-009 reviewer UI missing; membership removal workflow missing |
| Every logical action maps to canonical REQ, IF and HUD-FR | HUD-BE-03.1 traceability with no silent ID renumbering | PASS FOR CURRENT 21 ACTIONS; proposed membership-removal action remains separate |
| Every HTTP operation has operationId, logical interface, requirement annotations and security declaration | Automated OpenAPI lint/contract checks | DOCUMENTED; execution evidence belongs to the exact commit/CI run |
| Every operation has contract, positive, negative and relevant security tests | HUD-BE-03.3 matrix plus executed contract/unit/integration/security test results | SPECIFIED; NOT EXECUTED for identity implementation |
| Every screen has loading/success/validation/denied/expired/conflict/network states and accessibility coverage | Figma review plus UI E2E/axe evidence | NOT VERIFIED END-TO-END |
| Every security-sensitive operation maps to its relevant AUTH-OPEN decision(s) | This register's REQ/IF/operation/screen/port/AC links | DOCUMENTED; must be maintained as contracts change |
| Every AUTH-OPEN decision has an accountable role, trigger and gate | Section 3 decision records | PASS — all 16 have role and trigger/gate |
| Every unresolved `TBD` has an owner and blocks the appropriate gate | OpenAPI extension scan + this register | MUST BE RECHECKED on every contract change |
| Every authorization-sensitive endpoint fails closed if policy is absent or Draft | Integration/security tests with missing provider and unknown permission | REQUIRED; not yet verified against identity integration |
| Every identity/admin route obtains actor and tenant scope from trusted server-side context | Integration tests; no client-provided authority | REQUIRED; not yet implemented for identity |
| Audit and business changes are atomic; secrets are redacted | Failure-injection and log/audit inspection tests | REQUIRED; not yet executed for identity |
| Real-data prerequisites are approved and tested | TLS, encryption/key controls, retention/legal, incident response, backup/restore, least privilege | OPEN in separate security/operations registers |
| No stage is marked complete from design-only evidence | Review records and CI results for exact commit | REQUIRED |

### Mandatory per-operation review questions

For each OpenAPI operation and each screen action, answer all:
1. What approved screen or system actor initiates it?
2. Which canonical REQ/HUD-FR and logical IF govern it?
3. Which server-side permission, tenant scope and identity assurance are required?
4. Which AUTH-OPEN decision(s) affect it, and which gate must be passed?
5. Which Given/When/Then criteria and executed tests prove positive, negative, failure and abuse behavior?
6. What audit evidence is created, and how are secrets/biometric data excluded?
7. What happens if a mandatory provider, policy, database or audit dependency is unavailable?

Any unanswered question is a release blocker for that operation, not an implicit approval.

## 7. Trigger-based reminder register

Review the following items at the stated event; do not wait for a general annual review.

| Trigger / event | Re-open these decisions and controls |
|---|---|
| Before implementing real identity services | AUTH-OPEN-01..08, 10..16 as applicable; freeze affected service contracts and policy ports |
| Before identity database ERD/schema/migrations | AUTH-OPEN-07, 10, 11, 13, plus transaction/audit/retention design |
| Before student admission import or real student registration | AUTH-OPEN-04, 07, 09, 10, 15; privacy/consent and data-import controls |
| Before staff invitation or employee onboarding | AUTH-OPEN-02, 04, 05, 07, 08, 11, 12, 14 |
| Before activating role assignment/delegation or any protected admin route | AUTH-OPEN-02, 03, 12, 14, 16; require approved RBAC and trusted identity context |
| Before real password storage | AUTH-OPEN-05, 06, 14 and password screening policy |
| Before real browser sessions | AUTH-OPEN-01, 02, 03, 05, 14, 16; TLS/origin/proxy review |
| Before real contact channel integration | AUTH-OPEN-04, 05, 07, 15; provider secrets and data-processing review |
| Before Gate Attendance admin enablement | AUTH-OPEN-01, 02, 03, 05, 12, 14, 16; verify trusted authorizer integration and fail-closed tests |
| Before Al-Arda pilot | All applicable AUTH-OPEN items; resolve reviewer UI and membership-removal scope if included; close real-data, operational and restore gates |
| Before production or expanding to cloud/multiple institutions | Reassess all 16 decisions, threat model, tenancy isolation, incident response, key management, monitoring, DR and compliance evidence |

The project owner requested reminders when deferred items become due. This table is the controlling trigger list; the workstream owner must bring the relevant decision back for review at each trigger.

## 8. Stage 5 exit checklist

- [x] All 16 AUTH-OPEN decisions are listed separately and remain explicitly OPEN.
- [x] Each decision includes importance, decision question, options, safe temporary assumption (or no assumption), REQ/IF links, exact OpenAPI operationIds, screens/flows, ports, AC/test links, accountable role and trigger/gate.
- [x] Student reviewer UI and membership-removal gaps remain explicit.
- [x] Draft RBAC and `x-authz: TBD` remain non-operational and fail closed.
- [x] Gate Attendance authorizer dependency and fail-closed state are documented.
- [x] Real-data, pilot and production gates are distinguished.
- [x] Global screen→action→interface→test→security-decision checklist is defined.
- [x] Trigger-based reminder register is defined.
- [x] No security setting, provider, schema, migration or production behavior was invented or implemented.
- [x] Static cross-reference validation against the committed OpenAPI and Stage 4 port catalogue completed: 16/16 AUTH-OPEN IDs, 34/34 operationIds and 13/13 ports present.
- [x] OpenAPI 3.1 validation workflow passed on the branch commit that introduced this register.
- [x] User review and acceptance recorded in the project conversation.

## 9. Review decision

**ACCEPTED — DECISION REGISTER BASELINE.**

The project owner accepted HUD-BE-03.5. This closes the decision-register integration artifact only. It does not close any AUTH-OPEN decision, approve the missing UI, approve membership removal, authorize identity production implementation, merge PR #2, or enable Gate Attendance administration.

After acceptance, the five design stages HUD-BE-03.1 through HUD-BE-03.5 have completed their review sequence. The next work must be separately planned and gated: resolve implementation-blocking security decisions, complete missing screen/workflow design, then begin identity implementation tests-first. Do not start real identity adapters or schema/migrations merely because this register is accepted.


## 9. RG-03 reviewer-authority design proposal — 2026-12-14

A focused least-privilege reviewer-authority proposal is recorded at:
`docs/backend/identity/HUD-BE-04.5-rg03-student-registration-reviewer-authority-proposal-v0.1.md`.

The proposal recommends explicit institution-scoped reviewer capability, server-derived tenant context, registrar/admissions nomination, two-person approval for privilege grants, self-review/conflict prohibition, restricted reviewer actions, admission-record escalation, and audit/privacy safeguards.

**Decision status is unchanged:** AUTH-OPEN-09 and AUTH-OPEN-12 remain OPEN; AUTH-OPEN-10 remains OPEN/CRITICAL. The proposal does not establish a canonical permission key or role mapping and does not authorize any effective grant or live reviewer workflow. Formal institution operations and security approval plus the linked API/read-contract and test work are still required.

## 10. RG-03 read API proposal linked to security decisions — 2026-12-14

The detailed reviewer read API proposal is recorded at `HUD-BE-04.6-rg03-student-registration-read-api-contract-proposal-v0.1.md`.

Security links and current status:
- AUTH-OPEN-09: reviewer workspace, accountable institutional role, and review workflow still require formal institution/product approval.
- AUTH-OPEN-10: source-of-truth, eligible admission status, ownership proof and collision handling remain OPEN/CRITICAL; the read contract intentionally does not return the submitted student reference or resolve an admission record.
- AUTH-OPEN-12: separate read and decision capabilities are recommended, but canonical permission keys, role mapping and effective grants remain unapproved; fail closed.
- AUTH-OPEN-05: exact rate limits remain open; the proposed GET operations must use centrally governed abuse controls without inventing numeric thresholds.
- AUTH-OPEN-13: identifier finalization remains an implementation prerequisite; the proposal reuses the opaque registration ID already returned by the existing submit operation and does not invent a sequential request number.

The accepted OpenAPI remains unchanged. No security decision is closed by the read API proposal.
