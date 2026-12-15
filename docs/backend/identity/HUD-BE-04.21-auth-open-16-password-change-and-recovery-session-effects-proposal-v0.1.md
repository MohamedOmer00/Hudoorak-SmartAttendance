# HUD-BE-04.21 — AUTH-OPEN-16 Password Change and Recovery Session Effects Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / R-05 / AUTH-OPEN-16 |
| Version | 0.1 |
| Status | SECURITY DESIGN RECOMMENDATION — OWNER / SECURITY ACCEPTANCE REQUIRED |
| Branch | `feature/hudoorak-identity-domain-model-proposal` |
| Related policies | HUD-BE-04.19 session lifetime/revocation; HUD-BE-04.20 cookie/CSRF/origin |
| Related decisions | AUTH-OPEN-01/03/05/06/14/16 |
| Implementation boundary | No password/session adapter, recovery provider, table, middleware or route implemented |

## 1. Purpose and existing API boundary

The accepted identity contract already separates:
- `changeMyPassword` — an authenticated User changes their password;
- `requestPasswordRecovery` — a public, anti-enumeration recovery request;
- `completePasswordRecovery` — a one-time recovery completion flow;
- `listMySessions`, `revokeMySession`, `revokeOtherMySessions` — session inventory and user-initiated revocation.

AUTH-OPEN-16 remains open because the contract does not decide which sessions survive an authenticated password change, how the current session rotates, or whether recovery has stronger revocation behavior.

This proposal makes those effects explicit without changing the accepted API contract.

## 2. Recommended policy distinction

### 2.1 Authenticated password change

When a User changes their password while signed in:
1. Require current authenticated session and successful reauthentication/step-up under the approved policy.
2. Verify the current password using the approved password-hashing configuration; AUTH-OPEN-06 parameters and compromised/common-password screening remain prerequisites.
3. Persist the new password hash and credential version atomically with the required audit event.
4. Revoke all other active sessions for that User.
5. Rotate the current session identifier and CSRF token; the old session and CSRF token must no longer work.
6. Preserve the newly rotated current session only if the password change was completed with the required authentication assurance and all audit/session writes succeeded.
7. Notify the User through the approved verified contact channel; exact notification provider/failure handling remains AUTH-OPEN-04/15.

If current session rotation or audit persistence fails, fail closed: do not leave the old credential/session state in an ambiguous partially updated condition.

**Recommendation:** revoke all other sessions and retain only a newly rotated current session after a successful authenticated password change.

### 2.2 Password recovery completion

Recovery is a higher-risk path because the requester may not possess an authenticated pre-existing session.

On successful recovery:
1. Validate the one-time recovery proof and its purpose, expiry, attempt and replay status.
2. Validate the approved ownership/recovery evidence; do not rely on contact equality or account existence disclosure.
3. Persist the new password hash and credential version with the audit event.
4. Revoke all sessions for the User, including any session associated with the recovery browser.
5. Invalidate the consumed recovery proof and any outstanding recovery challenges/tokens for the same account according to the approved recovery transaction.
6. Require a fresh sign-in; do not automatically establish an authenticated session merely because the password was reset.
7. Notify the prior verified channel(s) according to the approved contact-change/recovery policy.

**Recommendation:** password recovery revokes every existing session and requires a completely fresh authentication flow, including MFA whenever the account policy requires it. Do not preserve the browser that completed recovery.

### 2.3 Administrator-initiated credential reset

A support/administrator-driven reset is not the same action as the User changing their own password.

Recommended boundary:
- no administrator can view or choose a User's password;
- a reset may only initiate a one-time recovery/activation process;
- reset authority, proof, approvals, notification, audit and session revocation require a separate approved support/administration workflow;
- no new admin reset operation or permission is invented here.

## 3. Session, challenge and credential versioning

To prevent stale credential/session state:
- Maintain an authoritative credential version or security epoch for each User.
- Each session is bound to the credential/security version at creation.
- Successful password change/recovery increments that version.
- Any session with an older version is invalid, even if a revocation event was delayed.
- The authoritative server-side check must be consistent with the actual deployment and not depend on a long-lived process-local cache.
- Recovery challenges are one-time and purpose-bound; successful completion invalidates the used challenge and other recovery attempts according to the approved policy.
- MFA factors are not silently removed/re-enrolled by a password reset. Factor recovery/removal remains AUTH-OPEN-03 and requires its own approved evidence.

A credential version is a proposed implementation mechanism, not a substitute for session records, transaction atomicity or authorization checks.

## 4. Atomicity and audit requirements

For authenticated password change, one authoritative transaction should include:
- password hash / credential version update;
- revocation of other sessions;
- current-session rotation record, if session storage participates in the same database transaction;
- audit event recording the action and non-secret metadata.

For recovery completion, the transaction should include:
- recovery proof consumption;
- password hash / credential version update;
- revocation of all sessions;
- invalidation of related recovery challenges;
- required audit event.

Any mandatory audit or session-state write failure must roll back the credential change. External notification delivery must use a transactional outbox and must not expose whether the account exists to an unauthenticated caller.

Audit metadata must never contain the old/new password, password hash, recovery secret, challenge proof, CSRF token, session secret or raw contact values. Record only event identifiers, server-side actor type, action, target User reference, outcome category and approved minimal metadata.

If the audit-scope issue AUD-ERD-01 remains unresolved, global password recovery events must not be assigned a fabricated Organization. The chosen platform audit scope must be approved before these global writes are enabled.

## 5. User experience and notifications

- Before an authenticated password change, explain that other devices/sessions will be signed out.
- After success, the current browser receives a newly rotated session; other sessions must fail on their next request.
- After recovery, show a neutral completion message and require normal sign-in; do not reveal which other sessions or channels exist to an unauthenticated requester.
- Notify the prior verified contact channel(s) of a completed password change/recovery where the approved contact policy allows it.
- Notification failure must be recorded as a delivery failure and retried according to approved policy, but it must not roll back a successfully committed password reset.
- A notification must not include the password or a reusable recovery secret.

The exact UI copy and contact channel are subject to the existing HUD-03.6/HUD-03.16 screens and AUTH-OPEN-04/15; no new screen is created by this proposal.

## 6. Traceability to current interfaces

| Action | Existing interface | Requirements/security links | UI |
|---|---|---|---|
| Authenticated password change | `changeMyPassword` / IF-AUTH-009 | REQ-016; AUTH-OPEN-05/06/14/16 | HUD-03.16 account security |
| Public recovery request | `requestPasswordRecovery` / IF-AUTH-004 | REQ-004; AUTH-OPEN-04/05/14 | HUD-03.6 recovery |
| Recovery completion | `completePasswordRecovery` / IF-AUTH-005 | REQ-005; AUTH-OPEN-01/04/05/06/14/16 | HUD-03.6 recovery completion |
| List/revoke sessions | `listMySessions`, `revokeMySession`, `revokeOtherMySessions` | REQ-014/015; AUTH-OPEN-01/14/16 | HUD-03.16 active sessions |
| Audit credential change | Existing AuditWriterPort boundary | HUD-FR-AUD-002; AUD-ERD-01 | System audit surface; no new read API here |

No new operationId, IF ID, permission or endpoint is created.

## 7. Required test obligations

| Test ID | Required invariant |
|---|---|
| PWD-T01 | Authenticated password change requires current valid session and required step-up |
| PWD-T02 | Wrong current password does not modify password, session or audit state |
| PWD-T03 | Successful password change persists new credential version atomically with audit |
| PWD-T04 | All other sessions are revoked after authenticated password change |
| PWD-T05 | Current session is rotated; prior session secret and CSRF token are rejected |
| PWD-T06 | Password-change audit/session write failure rolls back the credential update |
| PWD-T07 | Recovery request remains anti-enumerating for existing/non-existing accounts |
| PWD-T08 | Recovery proof is purpose-bound, expiring and one-time |
| PWD-T09 | Successful recovery revokes all sessions, including the recovery browser's previous session |
| PWD-T10 | Recovery completion requires fresh sign-in; no authenticated session is issued by default |
| PWD-T11 | Recovery completion atomically consumes proof, updates credential version, revokes sessions and writes audit |
| PWD-T12 | Recovery audit/session failure rolls back the credential update and proof consumption |
| PWD-T13 | Stale sessions with an old credential version are rejected even if an event/cache invalidation is delayed |
| PWD-T14 | MFA enrollment/factor state is not silently reset by password recovery |
| PWD-T15 | Notification failure does not leak account existence or roll back a committed credential change |
| PWD-T16 | Audit/log output excludes hashes, passwords, proofs, CSRF values, session secrets and raw contacts |
| PWD-T17 | Platform/global recovery audit event uses the approved audit scope, not a fabricated Organization |
| PWD-T18 | Concurrent password change/recovery attempts produce one valid credential transition and no stale surviving session |
| PWD-T19 | Support/administrator cannot read or choose the User's password |
| PWD-T20 | Password-change and recovery flows preserve privacy and accessibility states in HUD-03.6/HUD-03.16 |

These are proposal-local tests, not canonical AC IDs and not executed.

## 8. Decisions and dependencies

| Decision | Authority | Effect |
|---|---|---|
| AUTH-OPEN-16 session consequences | Security owner + product owner | Decide retain-current-after-rotation for authenticated change; revoke-all for recovery |
| AUTH-OPEN-01 session store and revocation consistency | Security owner + backend/database architect | Must support immediate server-side revocation/version check |
| AUTH-OPEN-03 MFA factors/recovery | Security owner | Determines which recovery/password actions require MFA and how lost factors are handled |
| AUTH-OPEN-05 throttling/lockout | Security owner + operations | Controls brute-force/recovery abuse |
| AUTH-OPEN-06 Argon2id parameters | Security + operations | Must be benchmarked before real password storage |
| AUTH-OPEN-14 cookies/CSRF/origin | Security + deployment owner | Governs cookie-authenticated password mutation |
| AUTH-OPEN-04/15 notifications and contact change | Product/security owner | Defines verified channel and delivery failure handling |
| AUD-ERD-01 global audit scope | Security/audit owner | Required for global credential/recovery audit events |

## 9. References

1. OWASP Cheat Sheet Series, **Session Management Cheat Sheet** — https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html (reviewed 2026-12-14).
2. NIST, **SP 800-63B-4, Digital Identity Guidelines: Authentication and Authenticator Management**, July 2025 — https://pages.nist.gov/800-63-4/sp800-63b/session/.

## 10. Review conclusion

**RECOMMEND: AUTHENTICATED PASSWORD CHANGE REVOKES ALL OTHER SESSIONS AND ROTATES THE CURRENT SESSION; PASSWORD RECOVERY REVOKES ALL SESSIONS AND REQUIRES FRESH SIGN-IN.**

AUTH-OPEN-16 remains OPEN until Security/Owner acceptance, related session behavior and transaction tests are approved. No password/session adapter, recovery provider, data model, route, permission or runtime implementation is authorized by this proposal.
