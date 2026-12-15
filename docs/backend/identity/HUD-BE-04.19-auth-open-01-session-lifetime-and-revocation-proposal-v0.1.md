# HUD-BE-04.19 — AUTH-OPEN-01 Session Lifetime, Renewal and Revocation Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / R-05 / AUTH-OPEN-01 |
| Version | 0.1 |
| Status | SECURITY DESIGN RECOMMENDATION — OWNER / SECURITY ACCEPTANCE REQUIRED |
| Branch | `feature/hudoorak-identity-domain-model-proposal` |
| Related decisions | AUTH-OPEN-02, AUTH-OPEN-03, AUTH-OPEN-05, AUTH-OPEN-12, AUTH-OPEN-14, AUTH-OPEN-16 |
| Related architecture | FastAPI modular monolith; React SPA; server-side session target |
| Design-only boundary | No session adapter, table, cookie, middleware or route implemented |

## 1. Purpose and current accepted direction

HUD-BE-03.2 already defines cookie-authenticated session operations:
- `createAuthenticationSession`;
- `listMySessions`;
- `revokeMySession`;
- `revokeOtherMySessions`;
- membership context selection through `selectMyMembershipContext`.

The accepted architectural target is a server-side revocable session. Exact idle/absolute lifetime, renewal, concurrent-session and revocation propagation policy remain open under AUTH-OPEN-01. Cookie/CSRF/origin details remain under AUTH-OPEN-14. MFA factor and step-up proof remain under AUTH-OPEN-03.

This proposal makes a candidate policy recommendation. It does not assign an NIST Authentication Assurance Level (AAL), close AUTH-OPEN-01, authorize a production session store or approve cookie settings.

## 2. Session model recommendation

Use opaque, high-entropy, server-side sessions. The browser holds only the session secret in a cookie; the server-side record is authoritative for session state, User, selected Membership context, authentication time, MFA state, expiry and revocation.

Candidate design invariants:
- Generate a cryptographically random session secret with at least 256 bits of entropy.
- Never use User UUID, Membership UUID, sequential database keys or any public resource identifier as the session secret.
- Store only a one-way verifier/digest of the session secret server-side; compare safely and never log either value.
- Resolve the authenticated User and selected Membership context from the server-side session record.
- A client-supplied `membership_id` remains a selector only; every selection and protected request must revalidate User ownership, Membership state, tenant scope and permission.
- One HTTP request is authorized under exactly one selected current Membership. Permissions are not implicitly combined from unselected memberships.
- Session state must not be stored in localStorage or exposed to JavaScript.
- Session IDs and CSRF values must never appear in URLs, analytics, logs or audit metadata.

The exact session record schema is intentionally not defined in this policy proposal; it belongs in the physical identity model only after the relevant design decisions are accepted.

## 3. Recommended timeout profile for owner/security review

The following are recommended pilot starting values, not silently approved production settings:

| Session class | Idle timeout | Absolute timeout | Rationale |
|---|---:|---:|---|
| Student / general self-service | 30 minutes | 12 hours | Balances phone/browser usability with a bounded exposure period |
| Institution staff / doctor / supervisor | 15 minutes | 8 hours | More restrictive because these sessions may access multiple students and attendance administration |
| Institution/platform managers | 15 minutes | 8 hours | Privileged accounts already require MFA; sensitive actions additionally require step-up reauthentication |

Additional rules:
- Both timeouts are enforced server-side using server time, never a client clock or JavaScript countdown.
- Idle time is based on qualifying authenticated user activity, not health checks or silent background polling that would keep an abandoned session alive indefinitely.
- Successful reauthentication resets both inactivity and absolute timers, and is recorded with its assurance/factor outcome.
- Ordinary page navigation or a background request does not reset the absolute timeout.
- No “remember me” or persistent browser session extension is enabled for the first pilot.
- A warning may be shown before expiry, but a browser warning never extends the server-side session.
- The security owner must review these values against pilot usage, endpoint management, sensitivity and the final MFA assurance design before they are adopted.

### 3.1 Standards context — not automatic compliance

OWASP's Session Management Cheat Sheet recommends server-enforced idle and absolute expiration; it describes example idle intervals of 15–30 minutes for lower-risk applications and 2–5 minutes for high-value applications, while emphasizing risk and usability context.

NIST SP 800-63B-4 (July 2025) requires session reauthentication and describes overall and inactivity timeouts. Its upper bounds vary by AAL: for AAL2, the overall reauthentication timeout should be no more than 24 hours and inactivity should be no more than 1 hour; AAL3 has stricter limits. Hudoorak has not been assigned an AAL by this proposal. Do not claim NIST AAL conformance until an assurance-level assessment and all associated authenticator requirements are completed.

## 4. Session identifier rotation and renewal

Recommended:
1. Issue a new session secret after successful primary authentication and again after any required MFA challenge succeeds.
2. Rotate the session secret after privilege elevation, membership-context selection, password change and other approved authentication-boundary changes.
3. Set a renewal interval of 60 minutes as a candidate starting point; rotate the opaque secret without extending the absolute timeout.
4. The old secret must become invalid when the new cookie is accepted by the client. Avoid a long overlapping validity window that lets a stolen previous token race the legitimate browser.
5. A failed rotation or inability to persist the new server-side session must not leave an old, weaker session valid. Fail closed and require reauthentication.
6. Session fixation tests must prove that the pre-authentication identifier cannot be reused as the authenticated session secret.

The 60-minute renewal interval and exact client acknowledgement strategy require implementation threat review and browser testing before final approval.

## 5. Revocation policy recommendation

Revocation must be an authoritative server-side state change, not simply deletion of the browser cookie.

| Event | Recommended action |
|---|---|
| User logs out current session | Revoke that server-side session immediately and clear the cookie |
| User revokes another listed session | Revoke the selected session; the revoked session's next request fails |
| User changes password while authenticated | Revoke all other sessions; rotate the current session secret; require step-up authentication when policy says the operation is sensitive |
| Password recovery/reset completes | Revoke all existing sessions, including the recovering browser's previous session; require fresh authentication |
| User account is suspended/disabled | Revoke all sessions for the global User |
| Membership is suspended/ended | Revoke sessions bound to that Membership; all remaining requests must fail the selected-membership check |
| Role/permission assignment is removed or reduced | Re-evaluate authorization from the current policy for each protected request; invalidate any cached authorization snapshot |
| MFA factor is removed, reset or reported compromised | Revoke sessions whose policy assurance depends on that factor and require approved re-enrollment/reauthentication |
| Suspected session theft or support/security revocation | Revoke the identified session or all sessions according to incident authority and record a protected audit event |

The exact password-change exception for the current session is a joint AUTH-OPEN-16 decision. This proposal recommends revoking all other sessions and rotating the current one after successful step-up. Recovery is stronger: revoke all sessions and require fresh sign-in.

### 5.1 Revocation propagation and stale authorization

Recommended security target:
- Session active/revoked state and Membership lifecycle are checked against a strongly consistent authoritative store for every protected request.
- No long-lived process-local or browser authorization cache is authoritative.
- If a cache is later introduced, revocation invalidation must be explicit and the maximum stale-access window must be separately approved and tested; an unavailable/uncertain revocation state fails closed for sensitive operations.
- For platform/institution/branch administrative operations, do not accept a request based only on an old role/permission snapshot.
- Gate Attendance administrative routes remain fail-closed until the real trusted identity/RBAC resolver is approved and integrated.

This proposal recommends no stale authorization window by design, but the backend/database architecture and actual deployment topology must demonstrate the behavior in PostgreSQL integration tests before claiming that guarantee.

## 6. Concurrent sessions and session inventory

Recommended pilot direction:
- Allow a User to maintain more than one explicitly authenticated session (for example, phone and laptop) rather than silently terminating other sessions on every login.
- Each session has its own opaque secret, creation time, last activity, authentication/step-up state, and revoked/expired state.
- `listMySessions` returns only the authenticated User's own sessions, with minimal device summary and timestamps.
- `revokeMySession` cannot revoke another User's session.
- `revokeOtherMySessions` revokes all sessions except the current one after reauthentication/step-up where policy requires.
- Do not expose raw IP history, full user-agent values or device fingerprints in a routine UI without a separate privacy/security rationale.
- Maximum concurrent session count is left unset until pilot usage and abuse evidence justify a cap; do not invent a lockout threshold.

## 7. Cookie and CSRF dependencies

AUTH-OPEN-14 remains a separate decision. Candidate browser policy for review:
- host-only cookie; Secure; HttpOnly; Path=/; SameSite=Lax where the deployed app is same-site;
- use the `__Host-` cookie prefix if its required host-only/Secure/Path properties fit the final Nginx/frontend origin topology;
- synchronizer-token CSRF validation on every cookie-authenticated state-changing request;
- strict trusted-origin allowlist; no wildcard CORS with credentials;
- reverse-proxy forwarded headers are trusted only from the explicitly configured Nginx boundary;
- clear the cookie on logout and server-side expiry, while recognizing that server-side revocation is the security authority.

Do not freeze the cookie name, domain, SameSite value or CSRF token lifecycle until AUTH-OPEN-14 and the actual pilot origin/proxy configuration are accepted.

## 8. Reauthentication and sensitive operations

The accepted minimum already requires MFA for institution/platform managers and sensitive operations. The exact factor and recovery lifecycle remains AUTH-OPEN-03.

Recommended:
- require successful MFA or equivalent approved step-up immediately before high-risk operations such as permission grants, delegation approval, employee termination, changing verified contact ownership, contact release, recovery-factor removal, audit/legal-hold administration, and revoking another manager's access;
- treat successful step-up as fresh only for a short policy-controlled window; five minutes is a candidate value requiring Security Owner approval;
- re-check the required permission and current Membership context after step-up, not just before it;
- never allow a failed/unavailable MFA verifier to downgrade to password-only access for operations requiring step-up.

The sensitive-operation catalogue, permitted factors, recovery and exceptions must be approved under AUTH-OPEN-02/03/12.

## 9. Traceability to existing contracts and screens

| Action | Existing contract | Requirement/security links | UI surface |
|---|---|---|---|
| Create session / MFA challenge | `createAuthenticationSession`, `verifyMfaChallenge` | REQ-001/002; AUTH-OPEN-01/02/03/05/14 | HUD-03.6 sign-in/MFA |
| List current User memberships | `listMyMemberships` / IF-AUTH-003 | REQ-003; membership context, AUTH-OPEN-12 | HUD-03.6 membership context selector |
| Select active context | `selectMyMembershipContext` / IF-AUTH-003 | REQ-003; AUTH-OPEN-01/12/14 | HUD-03.6 context selection |
| List sessions | `listMySessions` | REQ-014; AUTH-OPEN-01/14 | HUD-03.16 sessions/security |
| Revoke one session | `revokeMySession` | REQ-015; AUTH-OPEN-01/14 | HUD-03.16 sessions/security |
| Revoke other sessions | `revokeOtherMySessions` | REQ-015; AUTH-OPEN-01/16 | HUD-03.16 sessions/security |
| Change password | `changeMyPassword` | REQ-016; AUTH-OPEN-05/06/14/16 | HUD-03.16 security |
| Complete password recovery | `completePasswordRecovery` | REQ-005; AUTH-OPEN-01/04/05/14/16 | HUD-03.6 recovery |

No new operationId, IF ID, permission or UI action is invented by this proposal. Existing `x-authz: TBD` remains fail-closed.

## 10. Required test obligations

| Test ID | Required invariant |
|---|---|
| SES-T01 | Every new session secret is cryptographically random and is not a User/Membership resource ID |
| SES-T02 | Only a one-way verifier/digest of the session secret is stored; raw secret is never logged |
| SES-T03 | Server-side idle timeout expires the session at the approved interval |
| SES-T04 | Server-side absolute timeout expires despite continuous activity |
| SES-T05 | Background health checks/polling cannot indefinitely extend an abandoned session |
| SES-T06 | Successful reauthentication resets the approved timers; ordinary activity does not reset absolute timeout |
| SES-T07 | Session ID rotates after authentication/MFA and invalidates the pre-authentication ID |
| SES-T08 | Renewal does not extend the absolute timeout and old session IDs cannot be replayed |
| SES-T09 | Logout revokes server-side state; cookie clearing alone is not treated as revocation |
| SES-T10 | `revokeMySession` affects only a session owned by the authenticated User |
| SES-T11 | `revokeOtherMySessions` leaves only the newly rotated current session active |
| SES-T12 | Password change revokes all other sessions and rotates current session under approved policy |
| SES-T13 | Password recovery revokes all sessions and requires fresh authentication |
| SES-T14 | User suspension/disablement invalidates all sessions |
| SES-T15 | Membership suspension/ending invalidates every session bound to that Membership |
| SES-T16 | Removed permission/role cannot be used through a stale cached authorization snapshot |
| SES-T17 | Missing/unavailable session or Membership state fails closed for protected operations |
| SES-T18 | Cookie flags, CSRF, trusted origin and proxy spoofing meet approved AUTH-OPEN-14 policy |
| SES-T19 | MFA step-up is enforced for every approved sensitive operation; factor failure does not downgrade |
| SES-T20 | Session inventory and revocation responses do not leak another User's sessions |
| SES-T21 | Concurrent requests during session renewal/revocation cannot resurrect a revoked identifier |
| SES-T22 | Audit failure rolls back session/security state changes that require atomic audit evidence |

These are proposal-local test obligations, not canonical AC IDs and not executed.

## 11. Decisions and gate impact

| Decision | Status after proposal |
|---|---|
| AUTH-OPEN-01 lifetime/renewal/revocation | Candidate timeout and revocation policy proposed; Security Owner acceptance and pilot usability review required |
| AUTH-OPEN-02 MFA scope | Approved minimum remains managers + sensitive operations; complete sensitive-operation catalogue/exceptions open |
| AUTH-OPEN-03 factors/recovery | Open; no factor or recovery mechanism selected |
| AUTH-OPEN-05 abuse thresholds | Open; no numeric login/session rate limits invented |
| AUTH-OPEN-12 RBAC | Open; selected Membership does not itself grant a permission |
| AUTH-OPEN-14 cookie/CSRF/origin/proxy | Candidate browser policy proposed; exact deployment settings open |
| AUTH-OPEN-16 password change/recovery effects | Recommendation recorded; owner/security approval required |

No production session store, adapter, table, cookie name, middleware or endpoint is implemented by this document.

## 12. References

1. OWASP Cheat Sheet Series, **Session Management Cheat Sheet** — https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html (reviewed 2026-12-14). It recommends server-side idle and absolute timeouts and active server-side invalidation; its example timeout ranges are risk/use-case dependent.
2. NIST, **SP 800-63B-4, Digital Identity Guidelines: Authentication and Authenticator Management**, July 2025 — https://pages.nist.gov/800-63-4/sp800-63b/session/ and https://pages.nist.gov/800-63-4/sp800-63b.html. Section 5/5.2 describes session termination, overall and inactivity timeouts, and reauthentication requirements.

These references inform the recommendation; Hudoorak's final session assurance level, legal applicability and deployed policy must be separately assessed.

## 13. Review conclusion

**RECOMMEND SERVER-SIDE OPAQUE, REVOCABLE SESSIONS WITH EXPLICIT IDLE/ABSOLUTE TIMEOUTS, ROTATION AND FAIL-CLOSED REVOCATION.**

The proposed pilot starting values are 30m idle / 12h absolute for student self-service and 15m idle / 8h absolute for staff/management, with separate short-lived step-up for sensitive actions. These are not yet approved. AUTH-OPEN-01 remains OPEN, and no session runtime or schema is authorized.
