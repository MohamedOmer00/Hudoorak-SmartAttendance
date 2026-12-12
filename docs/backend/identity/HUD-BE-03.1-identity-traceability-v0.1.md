# HUD-BE-03.1 — Identity, Account and Membership Traceability

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-03 — Identity and Membership Foundation |
| Stage | 1 of 5 — Screen/action/requirement/interface traceability |
| Version | 0.1 |
| Status | PROPOSED — REVIEW REQUIRED; NO PRODUCTION CODE |
| Parent baseline | HUD-SRS-001 v1.0; HUD-BE-01 traceability baseline |
| Related designs | HUD-03.6, HUD-03.16, HUD-03.17, HUD-03.18 |
| Branch | feature/hudoorak-identity-foundation-spec |

## 1. Purpose and boundary

This document covers Stage 1 for the identity and membership foundation: trace authentication, onboarding, profile, session, membership and access-control actions to canonical requirements, designed screens or explicit gaps, existing logical interface IDs, and server-side invariants.

It does not approve endpoint paths or request/response schemas, data types, cryptographic/session details, a permission matrix, or role-to-permission mappings. Those belong to later design stages and remain subject to their own review gates.

No runtime model, migration, route, authentication service, or authorization policy is added by this document.

## 2. Source baselines and authority

The traceability baseline is:
- HUD-SRS-001 v1.0. Its `HUD-FR-*` identifiers are canonical and frozen.
- The existing HUD-BE-01 screen-to-interface register, retaining `REQ-001..REQ-016`, `REQ-021..REQ-025` and all existing `IF-*` identifiers without renumbering.
- HUD-03.6 authentication and registration screens.
- HUD-03.16 unified profile, account security and active sessions.
- HUD-03.17 organization, branch and membership administration.
- HUD-03.18 roles, permissions and delegation.

The HUD-03.18 role-permission matrix is explicitly Draft and non-operational. Role labels or job titles must not be converted into effective permissions. Authorization remains server-side and must fail closed until the permission catalogue and role mappings are formally approved.

## 3. Identity design invariants inherited from approved decisions

1. One person has one unified Hudoorak User account.
2. User account, organization/branch Membership, Role/Permission assignments, and Student/Employee domain records are separate concepts.
3. A person may have multiple memberships. Any active membership context is explicitly selected and revalidated by the backend.
4. A browser-supplied membership ID is only a selection request, never proof of access.
5. Sign-in accepts email or phone plus password.
6. Phone is required and verified for the student onboarding path. A student email may be absent.
7. Staff/administrative onboarding is invitation-only; staff email and phone must be verified before activation.
8. A preloaded student admission record may be linked to an existing or new unified User only after ownership verification.
9. Student self-registration remains pending until authorized institutional review.
10. Existing accounts are not merged based on similar names, student numbers alone, or fuzzy matching. Account linking requires proof of ownership and an auditable decision.
11. Passwords use Argon2id, require at least 12 characters, reject common/known-compromised passwords, and must not be silently truncated. Passwords and verification codes are never logged or included in audit metadata.
12. MFA is required for institution/platform managers and sensitive operations under the approved security baseline. A final protected session is not established until required MFA succeeds. Any additional account categories, factor/recovery specifics and challenge policy remain open.
13. Session listing/revocation is restricted to the authenticated account owner.
14. Contact changes require verification of the new contact channel.
15. Platform-level privileges are separate from institution/branch memberships. Platform administration does not automatically grant access to institution student or biometric data.

## 4. Traceability matrix — REQ-001..REQ-016 and REQ-021..REQ-025

The existing logical interface IDs are retained. The paths below are current screen/flow route labels or provisional interface labels; final HTTP path and method decisions belong to Stage 2.

| REQ | Screen / user action | Logical interface | Canonical requirements | Server-side invariant / acceptance boundary |
|---|---|---|---|---|
| REQ-001 | HUD-03.6 — sign in using email or phone and password | IF-AUTH-001 AuthenticateAccount | HUD-FR-AUTH-001..003, HUD-FR-AUTH-006, HUD-FR-AUTH-009, HUD-FR-AUTH-013; HUD-FR-SEC-003..010 | Resolve one global User account; do not reveal account existence in authentication errors; enforce anti-brute-force protection; create safe authentication audit evidence and trigger the approved new-device alert; do not establish a final session until required MFA is satisfied. |
| REQ-002 | HUD-03.6 — MFA verification | IF-AUTH-002 VerifySecondFactor | HUD-FR-AUTH-007, 008, 012; HUD-FR-SEC-006, 007, 010 | Verify only a pending challenge bound to the account and purpose; enforce one-time use and attempt policy; no final session before success. The manager/sensitive-operation MFA requirement is approved; factor and recovery specifics remain open. |
| REQ-003 | HUD-03.1 — load and select active membership | IF-AUTH-003 ResolveActiveMembership | HUD-FR-AUTH-002; HUD-FR-TEN-007 | Return only memberships belonging to the current User. Revalidate membership status, organization/branch scope and required permissions server-side on selection and every protected request. |
| REQ-004 | HUD-03.6 — request password recovery | IF-AUTH-004 RequestAccountRecovery | HUD-FR-AUTH-005, 006 | Return a generic response that does not disclose whether the account exists. Do not issue a recovery challenge to an unverified or ineligible channel. |
| REQ-005 | HUD-03.6 — complete password recovery | IF-AUTH-005 CompleteAccountRecovery | HUD-FR-AUTH-005, 012 | Require a valid, unexpired, unused recovery challenge; prevent replay; enforce password policy; trigger the approved session-security policy after credential replacement. Challenge expiry and revocation policy remain open. |
| REQ-006 | HUD-03.6 — verify phone or email ownership | IF-AUTH-006 VerifyContactChannel | HUD-FR-AUTH-004 | Verify ownership of the target channel before treating it as verified. Student phone is required; student email is optional; staff/admin require verified phone and email. Provider, expiry, retry and rate-limit policy remain open. |
| REQ-007 | HUD-03.6 — preloaded student admission path | IF-IDENTITY-001 ResolveAdmissionAndLinkStudent | HUD-FR-USER-001, 004; HUD-FR-TEN-008..010 | Resolve the eligible student record in the intended institution; verify phone ownership and any existing User ownership; link records explicitly; never create a second User to bypass an identity collision. |
| REQ-008 | HUD-03.6 — student self-registration | IF-IDENTITY-002 SubmitStudentRegistration | HUD-FR-USER-002, 004 | Require phone verification; email may be omitted; create a pending registration request; do not activate a student membership before authorized review. |
| REQ-009 | SRS review action — approve/reject student registration | IF-IDENTITY-003 ReviewStudentRegistration | HUD-FR-USER-002, 004; HUD-FR-AUD-002 | Only authorized institution reviewers may decide; approval must resolve User ownership and the student record before membership activation; rejection must retain a safe reason and audit evidence. A dedicated reviewer screen is not identified in the current approved screen inventory. |
| REQ-010 | HUD-03.17 — create staff invitation with scope and requested role | IF-IDENTITY-004 CreateStaffInvitation | HUD-FR-USER-003; HUD-FR-SEC-006; HUD-FR-AUD-003 | Staff onboarding is invite-only. Validate the inviter's authority over both target scope and requested role; a requested role or invitation token does not grant permissions on its own. Invitation expiry, resend and token rules remain open. |
| REQ-011 | HUD-03.6 — accept staff invitation | IF-IDENTITY-005 AcceptStaffInvitation | HUD-FR-USER-003; HUD-FR-AUTH-004, 013 | Invitation must be valid, unexpired, unrevoked and unused; prove invitee contact ownership; revalidate role/scope at acceptance; link an existing User only after ownership proof. |
| REQ-012 | HUD-03.16 — read unified profile | IF-USER-001 ReadUserProfile | HUD-FR-AUTH-001, 002; HUD-FR-USER-004 | Read only the authenticated User's account profile and permitted membership summary; do not substitute student or employee domain data for account identity. |
| REQ-013 | HUD-03.16 — update permitted profile/contact details | IF-USER-002 UpdateUserProfile | HUD-FR-AUTH-004; HUD-FR-USER-004, 005; HUD-FR-AUD-002 | Update only account-owned profile fields; changing phone/email requires fresh ownership verification; do not mutate academic/employment identity or merge accounts implicitly. |
| REQ-014 | HUD-03.16 — list active sessions | IF-AUTH-007 ListActiveSessions | HUD-FR-AUTH-010, 013 | A User can inspect only sessions belonging to that same User; never return session secrets, cookie values, bearer tokens or MFA secrets. |
| REQ-015 | HUD-03.16 — revoke one or other active sessions | IF-AUTH-008 RevokeSessions | HUD-FR-AUTH-011, 013; HUD-FR-AUD-001 | Revoke only sessions owned by the authenticated User; revocation must invalidate subsequent protected requests and create safe audit evidence. Propagation/cache behavior remains open. |
| REQ-016 | HUD-03.16 — change password / manage MFA and recovery methods | IF-AUTH-009 ManageAccountSecurity | HUD-FR-AUTH-007, 008, 012, 013 | Sensitive changes require re-authentication and applicable MFA; protect authenticator secrets and recovery codes; audit the operation without logging secrets. Exact policy and session consequences remain open. |

| REQ-021 | HUD-03.17 — list users and inspect a selected membership/scope | IF-MEM-001 ListAndReadMemberships | HUD-FR-AUTH-001, 002; HUD-FR-TEN-007; HUD-FR-LIFE-002 | Keep User, Membership, Role and Student separate; return only the caller's permitted institution/branch scope. Removing a membership must never delete the global User account. The existing logical interface covers list/read only; a dedicated membership-removal operation is not yet identified. |
| REQ-022 | HUD-03.18 — read available institutional role templates | IF-RBAC-001 ListRoleTemplates | HUD-FR-SEC-006; HUD-FR-AUD-003 | Return only role templates applicable to the institution/branch scope; a role label or job title is not itself an authorization grant. |
| REQ-023 | HUD-03.18 — review the role-to-permission matrix | IF-RBAC-002 ReadPermissionMatrix | HUD-FR-SEC-006; HUD-FR-AUD-003 | The Figma matrix is Draft only. The API may expose approved policy metadata for review, but must not treat placeholder cells as allow/deny grants or as an effective permission policy. |
| REQ-024 | HUD-03.18 — assign an approved role/scope to an existing membership | IF-RBAC-003 AssignMembershipRole | HUD-FR-SEC-006, 026; HUD-FR-AUD-003 | Validate the target membership, role and scope against the caller's own approved authority; prevent elevation beyond grantor rights; platform-level privilege is a separate boundary. |
| REQ-025 | HUD-03.18 — request, review, approve, list or revoke a scoped delegation | IF-RBAC-004 ManagePermissionDelegation | HUD-FR-SEC-006; HUD-FR-AUD-003 | A delegation cannot exceed the grantor's permission or scope; it does not create a role; each material action is audited. Delegable permission keys, approval rules and expiry remain open. |

## 5. Screen and workflow coverage findings

| Coverage area | Result | Notes |
|---|---|---|
| Unified sign-in and MFA | Covered | HUD-03.6 screens. |
| Student preloaded and self-registration | Covered | HUD-03.6 desktop/mobile. |
| Student registration review | GAP | REQ-009 exists in SRS and logical interface mapping, but no dedicated reviewer screen is identified. This must be resolved in design or explicitly recorded as an existing-screen workflow before API implementation. |
| Staff invitation creation and acceptance | Covered | HUD-03.17 invitation entry point plus HUD-03.6 acceptance screens. |
| User profile/contact and account security | Covered | HUD-03.16. |
| Active-session listing/revocation | Covered | HUD-03.16. |
| Membership administration | Partial / GAP | HUD-03.17 covers listing and membership inspection. `HUD-FR-LIFE-002` also requires removing a membership without deleting the global User; the current `IF-MEM-001` logical interface is read-only, so that mutation needs an explicit interface and approved workflow. |
| Role assignment and delegation UI | Covered as design only | HUD-03.18. Permission matrix remains Draft/non-operational; it is not an approved authorization policy. |

## 6. Cross-cutting controls and ports required by every interface

| Control / port | Applies to | Required invariant |
|---|---|---|
| IdentityContextPort | All authenticated actions | Resolve immutable User ID and authentication assurance from a verified server-side session; never trust a User ID in the request body. |
| MembershipContextPort | REQ-003, 007..013, 021, 024..025 and institution-scoped operations | Resolve active membership and organization/branch scope from trusted storage; membership deactivation must not delete the User account. |
| AuthorizationPort | REQ-003, 009, 010, 013, 016, 021..025 and all protected APIs | Use explicit approved permission keys and resource scope. Keep `x-authz: TBD` until the permission catalogue and role mappings are approved. Role template labels do not grant permission. |
| ContactVerificationPort | REQ-006..011, 013 | Verify phone/email ownership without logging challenge codes or revealing account existence. |
| PasswordHasherPort | REQ-001, 005, 016 | Argon2id; minimum 12 characters; reject common/known-compromised values and do not silently truncate; parameter calibration and rehash strategy remain open. |
| MfaVerifierPort | REQ-002, 016 | Complete only a purpose-bound pending MFA challenge; protect shared secrets and recovery codes. |
| SessionStorePort | REQ-001..003, 014..016 | Server-side revocable sessions; membership context bound to session only after validation; enforce central expiry and revocation policy. |
| InvitationTokenPort | REQ-010..011 | Store a verifier/digest rather than a raw long-lived secret; single-use, expiring and revocable. |
| RegistrationReviewPort | REQ-008..009 | Pending student request cannot activate membership until authorized review resolves the student record and identity ownership. |
| AuditWriterPort | REQ-009..016, 021..025 and all sensitive identity mutations | Atomic audit evidence for approval/rejection, invitation, linking, contact, membership changes, role assignment, delegation, password, MFA and session actions; no passwords, OTPs, MFA secrets, cookies or tokens. |
| RateLimitPolicyPort | REQ-001..006, 010..011 | Enforce anti-brute-force and rate-limit controls; exact thresholds, lockout/recovery and alert policy remain open. |
| CsrfPolicyPort | Cookie-authenticated state-changing requests | Cookie transport must include a separately verified CSRF control; exact token pattern and same-site policy remain open. |

## 7. Open gaps and security decisions — must not be guessed

| ID | Open decision / gap | Interfaces affected | What must be decided before implementation |
|---|---|---|---|
| AUTH-OPEN-01 / SEC-TBD-01 | Session absolute lifetime, idle timeout, renewal and revocation propagation | IF-AUTH-001..009; IF-USER-001..002 | Approve session lifetime, idle behavior, renewal, password-change session handling, concurrent-session rules and revocation propagation. No TTL is assumed here. |
| AUTH-OPEN-02 | MFA enforcement by account category/role | IF-AUTH-001, 002, 009 | Retain the approved requirement for managers and sensitive operations. Decide whether any additional account categories require MFA and how exceptions, factor reset and re-enrollment are governed. |
| AUTH-OPEN-03 | MFA factor/recovery lifecycle | IF-AUTH-002, 009 | Confirm authenticator-app protocol, enrollment confirmation, recovery-code count/format, regeneration, reset and lost-device handling. |
| AUTH-OPEN-04 | Phone/email OTP provider and lifecycle | IF-AUTH-006, IF-IDENTITY-001..005, IF-USER-002 | Select delivery provider/fallback; approve code lifetime, attempts, resend windows, delivery failure behavior and anti-enumeration response. |
| AUTH-OPEN-05 / SEC-TBD-11 | Rate limits, lockout and abuse thresholds | IF-AUTH-001..006, IF-IDENTITY-004..005 | Implement anti-brute-force controls as required; define per-IP/per-account/per-contact/device thresholds, lockout/recovery and alerting. |
| AUTH-OPEN-06 | Argon2id implementation parameters | IF-AUTH-001, 005, 009 | Retain Argon2id/minimum 12; benchmark memory/time/parallelism on the approved pilot host; decide rehash-on-login policy. |
| AUTH-OPEN-07 | Phone and email normalization / uniqueness | All account and contact interfaces | Approve phone normalization and country-code handling; enforce global uniqueness without merging accounts based on names or similarity. Student email remains optional; staff/admin email and phone remain verified requirements. |
| AUTH-OPEN-08 | Invitation expiry, resend and cancellation policy | IF-IDENTITY-004..005 | Approve expiry duration, resend limits, revocation behavior, contact delivery channel and inviter revalidation at acceptance. |
| AUTH-OPEN-09 | Student registration reviewer screen | IF-IDENTITY-003 | Add a dedicated reviewer screen or formally map the review action to an existing approved screen/workspace. Do not silently invent a screen. |
| AUTH-OPEN-10 | Student admission eligibility and identity collision workflow | IF-IDENTITY-001..003 | Define source fields/status for an eligible preloaded admission record and an auditable exception process for ambiguous ownership. |
| AUTH-OPEN-11 | Employee domain record | IF-IDENTITY-004..005, IF-USER-001 | Decide which employee/staff record fields and identifiers exist; do not conflate an employee record with User or Membership. |
| AUTH-OPEN-12 | Role/permission matrix semantics | IF-AUTH-003, IF-IDENTITY-004, IF-IDENTITY-005, all protected APIs | HUD-03.18 matrix remains Draft. Approve permission keys, role mappings, platform/institution separation, combined-role behavior, deny semantics, delegation and elevated-role process before activating AuthorizationPort. |
| AUTH-OPEN-13 | User and membership identifier strategy | All identity interfaces | Align new identity IDs with the final ERD/global identifier decision. No existing domain IDs are rekeyed by this traceability document. |
| AUTH-OPEN-14 | Session cookie and CSRF specifics | IF-AUTH-001..003, IF-AUTH-007..009, IF-USER-001..002 | Confirm cookie name/domain/path, Secure/HttpOnly/SameSite values, CSRF token pattern, allowed origins and proxy trust. Preserve the accepted HttpOnly/Secure/SameSite + CSRF target. |
| AUTH-OPEN-15 | Account linking and contact-change notification | IF-IDENTITY-001, 005; IF-USER-002 | Define ownership proof for linking an existing account and whether old contact channels receive change notifications. Never auto-merge by a matching display name. |
| AUTH-OPEN-16 | Password-change session consequence | IF-AUTH-009 | Decide whether all other sessions are revoked immediately, whether MFA is re-required, and what audit event confirms the action. |

Existing SEC-TBD-01 and SEC-TBD-11 records remain open and authoritative; this identity workstream does not close them. The approved baseline further requires MFA for managers and sensitive operations, password screening against common/known-compromised values, and no silent password truncation; only detailed implementation settings remain open.

## 8. Stage 1 completion gate

| Check | Result |
|---|---|
| REQ-001..REQ-016 and REQ-021..REQ-025 each linked to a logical interface | PASS — 21/21; membership removal is explicitly flagged as an interface gap |
| Canonical HUD-FR IDs retained | PASS — no renaming or renumbering |
| Designed screens cited | PASS, with REQ-009 reviewer-screen gap explicitly raised |
| Account / membership / role / domain-record boundaries preserved | PASS |
| Security decisions silently guessed or closed | NO |
| Role-permission matrix treated as operational | NO |
| Production code or database schema changed by this work item | NO |

Stage 1 is complete as an identity/membership-specific traceability proposal. Stage 2 (detailed OpenAPI 3.1 contracts), Stage 3 (Given/When/Then and test plan), Stage 4 (ports/fakes/test-first skeleton) and Stage 5 (security deferred-decision integration) must follow their own review gates. No production identity code is authorized by this document.

## 9. Next required engineering order

1. Review and approve this 21-action traceability mapping, including the REQ-009 student-review screen gap and the missing membership-removal operation.
2. Produce operation-specific OpenAPI 3.1 contracts using IF-AUTH-001..009, IF-IDENTITY-001..005 and IF-USER-001..002; preserve the existing logical IDs.
3. Bind Given/When/Then acceptance criteria and negative/security tests to each interface.
4. Only after the identity contract and required security decisions are approved, create persistence models, migrations, ports and production services.
5. Keep admin attendance endpoints fail-closed until a trusted, approved AuthorizationPort supplies identity, membership scope and effective permissions.
