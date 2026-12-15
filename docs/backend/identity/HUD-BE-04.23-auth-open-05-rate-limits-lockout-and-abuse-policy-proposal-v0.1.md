# HUD-BE-04.23 — AUTH-OPEN-05 Rate Limits, Lockout and Abuse Policy Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / R-05 / AUTH-OPEN-05 |
| Version | 0.1 |
| Status | SECURITY DESIGN RECOMMENDATION — NUMERIC POLICY / SECURITY ACCEPTANCE REQUIRED |
| Branch | `feature/hudoorak-identity-domain-model-proposal` |
| Related ports | RateLimitPolicyPort, AuditWriterPort |
| Related decisions | AUTH-OPEN-01/03/04/05/07/08/12/14/15 |
| Implementation boundary | No rate-limit adapter, counter store, CAPTCHA provider or middleware implemented |

## 1. Purpose

The accepted design requires anti-brute-force and abuse controls across sign-in, MFA, recovery, contact verification and staff invitations. Numeric thresholds and lockout response remain open under AUTH-OPEN-05.

This proposal defines how controls should be layered and how the RateLimitPolicyPort should fail closed. It deliberately does not invent thresholds before pilot traffic, provider capacity and operations are known.

## 2. Recommended layered rate-limit model

Use independent policy buckets, not one counter keyed only by the pair `IP + username`.

| Request family | Recommended rate-limit dimensions |
|---|---|
| Password sign-in | Canonical account identifier (keyed digest), trusted source IP/subnet, endpoint-wide/global burst |
| MFA challenge | User/session, challenge ID, source IP, endpoint/global burst |
| Password recovery request | Canonical account/contact keyed digest, trusted source IP, endpoint/global burst |
| Recovery completion | Recovery proof/challenge ID, account digest, source IP |
| Contact verification start/confirm | User or pre-auth registration correlation, channel digest, challenge ID, source IP, purpose |
| Staff invitation create/resend/accept | Inviter identity + institution scope, invitee contact digest, invitation ID, source IP |
| Public student registration/claim | Registration correlation, normalized account/contact digest, source IP, institutional source workload controls |
| Authenticated sensitive operations | User/session, operation class, and applicable institution/branch scope |

The system checks multiple independent buckets. A request must satisfy every required bucket; it is not enough for the IP+account pair to be under a single pair-specific threshold.

### 2.1 Account-key privacy

- Never put raw email, phone, student number, national identifier or password in a rate-limit key or metrics label.
- Derive account/contact bucket keys from a keyed HMAC of the approved canonical identifier, using a dedicated secret with a defined rotation process.
- A keyed digest remains potentially linkable operational data; restrict access and retention.
- For pre-auth flows, use the same canonicalization rules as AUTH-OPEN-07, but do not reveal whether a contact/user exists.
- Do not use student_code or name as an account lockout key or identity proof.

### 2.2 Trusted source IP

The client cannot select its own source IP for rate-limiting. Use only the source IP resolved from the trusted Nginx reverse-proxy chain:
- Nginx removes/overwrites client-supplied forwarded headers;
- FastAPI trusts forwarded headers only from explicitly configured proxy addresses;
- direct application ingress remains blocked;
- if the proxy chain is missing or invalid, use the socket peer or reject the untrusted forwarded value; do not trust arbitrary `X-Forwarded-For`.

This depends on the AUTH-OPEN-14 proxy-trust decision and the approved pilot network configuration.

## 3. Algorithms and state sharing

Recommended engineering approach:
- use token-bucket or sliding-window algorithms for burst and sustained rate control;
- avoid naive fixed-window counters that allow large bursts at window boundaries;
- use shared server-side state across all application processes/replicas;
- do not rely on process-local in-memory counters for a security gate;
- store enough metadata to enforce cooldowns and detect repeated abuse without retaining raw credentials or contact values.

The backing store/adapter is not selected by this proposal. PostgreSQL, a dedicated shared cache, or another reviewed implementation must meet atomicity, availability, eviction and fail-closed requirements. A cache may improve performance but must not become an implicit allow path when its policy state is missing.

## 4. Progressive throttling and account-lockout behavior

Recommended policy characteristics:
- use progressive delay or temporary cooldown after repeated failures;
- distinguish challenge failure, password failure, provider outage and malformed requests;
- protect a targeted account across many IP addresses through an account-level bucket;
- protect the service against broad credential-stuffing sweeps through source/network and endpoint/global buckets;
- avoid permanent account lockout caused solely by failed remote attempts;
- avoid a lockout design that lets an attacker deny service to a victim by deliberately submitting wrong passwords;
- permit secure recovery procedures while normal login is throttled, subject to their own rate limits and anti-enumeration behavior;
- allow security/operations to impose a justified temporary emergency block only under a documented incident policy, with accountable review and expiry.

A successful password login does not erase all abuse history instantly; decay/reset rules must be part of the approved policy. A successful MFA completion clears only the applicable challenge bucket according to the approved state machine.

## 5. Generic response and anti-enumeration behavior

For sign-in, password recovery, contact-verification initiation and public registration:
- responses must not reveal whether the account, phone, email, student reference or invitation exists;
- use a generic response envelope and avoid distinguishable content/timing where practical;
- if throttled, return the approved generic `429 RateLimited` response without disclosing whether the account-specific or IP bucket fired;
- do not disclose exact remaining attempts, account-lock duration, internal bucket name or policy threshold;
- `Retry-After` metadata, if retained in the accepted shared error contract, must be coarse and must not reveal a per-account threshold or allow attackers to schedule precise retries;
- never return “account disabled”, “user does not exist”, or “factor not enrolled” to an unauthenticated attacker when a generic response is required.

The existing OpenAPI `RateLimited` response remains the contract boundary; this proposal does not modify its schema.

## 6. CAPTCHA and anti-automation signals

CAPTCHA is optional defense in depth, not the primary control:
- trigger only after risk thresholds or suspicious behavior, not for every user by default;
- provide an accessible alternative and preserve screen-reader/keyboard usability;
- do not treat CAPTCHA success as an authentication factor or bypass MFA;
- never make a third-party CAPTCHA provider mandatory without provider/privacy/cost review;
- keep login and recovery behavior generic to avoid user enumeration.

Device/browser fingerprints, ASN/geo signals and bot heuristics may inform risk decisions but do not establish identity or authorization and must undergo privacy/data-minimization review.

## 7. Fail-closed and dependency-unavailable behavior

The accepted RateLimitPolicyPort contract should fail closed when the policy service or shared counter state is unavailable for security-sensitive routes:
- no sign-in, MFA, recovery, verification, invitation or protected mutation proceeds without its required rate-limit decision;
- no fallback to “allow all” or process-local counters;
- health checks and read-only public content are not automatically blocked by the authentication rate-limit policy;
- dependency outage returns a generic service-unavailable/rate-limited error without leaking account state;
- record a safe operational incident metric and alert; do not log secrets or raw PII.

The exact distinction between 429 policy rejection and 503 policy dependency outage must match the approved API error contract and operations runbook.

## 8. Monitoring and operational review

Monitor, at minimum:
- aggregate failed login/MFA/recovery/contact attempts;
- account-bucket and source-bucket throttling counts;
- credential-stuffing/password-spraying patterns;
- provider and rate-limit dependency health;
- lockout/cooldown distribution and false-positive support contacts;
- abuse by endpoint/tenant at aggregate scope.

Avoid metrics labels that contain raw account identifiers, phone, email, student_code, IP address or any high-cardinality personal data. Security investigation logs use a protected correlation ID and keyed pseudonymous reference with documented retention.

Thresholds must be reviewed after pilot traffic and false-positive analysis; they are not copied unchanged from OWASP examples or assumed to fit the OIU campus network.

## 9. Required threshold-setting inputs

Before numeric values are approved, obtain:
- expected legitimate concurrency for student registration, start-of-term activity and examination periods;
- expected login/recovery volumes by user type;
- OIU campus NAT/shared Wi-Fi behavior and public egress addresses;
- SMS/email provider throughput and delivery limits after provider selection;
- number of application workers and rate-limit state-store capacity;
- incident-response and support capability for false positive and recovery cases;
- threat model for credential stuffing, password spraying, MFA brute force, challenge replay and account-targeted denial of service.

No numeric attempt count, lockout duration or IP rate is approved in this document.

## 10. Traceability to current contract

| Operation group | Existing interface(s) | Related requirements/security | UI |
|---|---|---|---|
| Sign-in / MFA | `createAuthenticationSession`, `verifyMfaChallenge` | REQ-001/002; AUTH-OPEN-01/02/03/05 | HUD-03.6 |
| Recovery | `requestPasswordRecovery`, `completePasswordRecovery` | REQ-004/005; AUTH-OPEN-04/05/06/14/16 | HUD-03.6 |
| Contact verification | `startContactVerification`, `confirmContactVerification` | REQ-006/013; AUTH-OPEN-04/05/07/15 | HUD-03.6 / HUD-03.16 |
| Student onboarding/review | `claimPreloadedStudentAdmission`, `submitStudentRegistration`, `decideStudentRegistration` | REQ-007..009; AUTH-OPEN-09/10/12 | HUD-03.6 / reviewer proposal |
| Staff invitations | `createStaffInvitation`, `acceptStaffInvitation` | REQ-010/011; AUTH-OPEN-04/05/07/08/11/12 | HUD-03.17 / HUD-03.6 |
| Sensitive account/security mutations | `changeMyPassword`, MFA factor operations and membership/RBAC operations | AUTH-OPEN-02/03/05/12/14/16 | HUD-03.16 / HUD-03.17 / HUD-03.18 |

No new operationId, IF identifier or permission key is created. Existing `x-authz: TBD` remains fail-closed.

## 11. Required test obligations

| Test ID | Required invariant |
|---|---|
| RATE-T01 | Login has independent account and trusted-source rate-limit buckets |
| RATE-T02 | A single account's attempts are throttled across multiple source IPs |
| RATE-T03 | A single source IP/network's sweep across many accounts is throttled |
| RATE-T04 | Pair-only `IP + account` counting cannot bypass independent buckets |
| RATE-T05 | MFA challenge brute force is limited by User/session/challenge and source dimensions |
| RATE-T06 | Recovery/contact/invitation abuse limits are purpose-specific |
| RATE-T07 | Raw PII/secrets are absent from bucket keys, metrics and logs |
| RATE-T08 | Keyed pseudonymous bucket identifiers cannot be used to enumerate accounts |
| RATE-T09 | Generic authentication/recovery responses do not reveal account existence/state |
| RATE-T10 | Throttling response does not disclose which bucket fired or exact attempt counts |
| RATE-T11 | Progressive cooldown cannot create permanent account lockout through remote failed attempts alone |
| RATE-T12 | Secure recovery remains available under the approved recovery abuse policy |
| RATE-T13 | CAPTCHA/risk challenge does not bypass MFA or authorization and remains accessible |
| RATE-T14 | Missing/unavailable RateLimitPolicyPort fails closed for protected/authentication operations |
| RATE-T15 | Multiple workers share atomic counters; no process-local permissive fallback exists |
| RATE-T16 | Boundary-window/concurrent bursts respect token-bucket/sliding-window semantics |
| RATE-T17 | Trusted source IP is taken only from the approved proxy chain |
| RATE-T18 | Metrics/alerts redact raw account/contact identifiers and high-cardinality PII |
| RATE-T19 | Provider outage and rate-limit-store outage return the approved safe error contract |
| RATE-T20 | Successful login/MFA state transitions update the appropriate abuse counters only as approved |

These are proposal-local tests, not canonical AC IDs and not executed.

## 12. References

1. OWASP Cheat Sheet Series, **Authentication Cheat Sheet** — https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html (reviewed 2026-12-14). It recommends generic authentication errors, account-associated throttling and care to avoid denial of service through lockout.
2. OWASP Cheat Sheet Series, **Credential Stuffing Prevention Cheat Sheet** — https://cheatsheetseries.owasp.org/cheatsheets/Credential_Stuffing_Prevention_Cheat_Sheet.html (reviewed 2026-12-14). It recommends layered, risk-based mitigation and multiple signals rather than relying solely on IP blocking.
3. OWASP Cheat Sheet Series, **Bot Management and Anti-Automation Cheat Sheet** — https://cheatsheetseries.owasp.org/cheatsheets/Bot_Management_and_Anti-Automation_Cheat_Sheet.html (reviewed 2026-12-14). It describes independent account and IP buckets and token-bucket/sliding-window approaches.

## 13. Review conclusion

**RECOMMEND LAYERED DISTRIBUTED RATE LIMITS, ACCOUNT-LEVEL + SOURCE-LEVEL BUCKETS, PROGRESSIVE COOLDOWNS, GENERIC RESPONSES AND FAIL-CLOSED POLICY DEPENDENCIES.**

Numeric thresholds remain explicitly unapproved until OIU pilot traffic, network/NAT conditions, provider limits and operations capacity are known. AUTH-OPEN-05 remains OPEN; no rate-limit adapter or production control is implemented.
