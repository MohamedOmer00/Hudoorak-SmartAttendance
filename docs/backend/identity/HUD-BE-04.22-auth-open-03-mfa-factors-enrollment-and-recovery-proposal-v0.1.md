# HUD-BE-04.22 — AUTH-OPEN-03 MFA Factors, Enrollment and Recovery Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / R-05 / AUTH-OPEN-03 |
| Version | 0.1 |
| Status | SECURITY DESIGN RECOMMENDATION — OWNER / SECURITY ACCEPTANCE REQUIRED |
| Branch | `feature/hudoorak-identity-domain-model-proposal` |
| Related decisions | AUTH-OPEN-01/02/03/04/05/12/14/16 |
| Related proposals | HUD-BE-04.19 session policy; HUD-BE-04.20 browser CSRF/proxy policy |
| Implementation boundary | No MFA verifier, secret storage, enrollment route, recovery adapter or factor table implemented |

## 1. Purpose and accepted minimum

The accepted product requirement already makes MFA mandatory for:
- institution and platform managers;
- sensitive operations, once the sensitive-operation catalogue is approved.

AUTH-OPEN-03 remains open for factor types, enrollment proof, challenge binding/expiry/attempts, recovery-code lifecycle, lost-device recovery, factor removal/reset, and support escalation.

This proposal recommends a pilot factor strategy without assigning Hudoorak a NIST Authentication Assurance Level (AAL) or claiming standards conformance.

## 2. Factor options and recommendation

| Factor option | Security property | Pilot recommendation |
|---|---|---|
| FIDO2/WebAuthn passkey or security key | Verifier-name/origin binding; phishing-resistant when correctly implemented | Preferred factor for managers and high-risk operations; make available as the preferred option |
| TOTP authenticator app | Possession-based OTP; replay controls required; manual OTP is not phishing-resistant | Acceptable fallback for the pilot where WebAuthn enrollment/device support is unavailable |
| SMS or voice OTP | Exposed to SIM swap, number porting and telecom interception; not phishing-resistant | Do not use as a manager MFA factor or as the default step-up factor |
| Email code | Uses the same contact channel that may be used for recovery/notifications; not an independent strong factor | Do not count as MFA |
| Push approval | Can be vulnerable to MFA fatigue unless challenge-response/number matching is used | Defer from pilot unless a reviewed provider and number-matching flow are approved |
| Hudoorak face recognition | Biometric attendance identity matching is not automatically a remote authentication factor; distinct consent and processing purpose | Do not reuse attendance face embeddings/images as MFA; any biometric authenticator requires separate privacy/security/legal review |

**Recommended pilot combination:** WebAuthn/passkey as the preferred phishing-resistant factor, with TOTP as an alternate factor for accounts/devices that cannot use WebAuthn. Recovery codes and supervised recovery are recovery mechanisms, not normal MFA factors.

The service must not silently downgrade a manager or sensitive operation from a required MFA challenge to password-only because a factor provider is unavailable.

## 3. NIST assurance context and password-length compatibility finding

NIST SP 800-63B-4 (July 2025) distinguishes AALs and factor types. Its summary states that:
- AAL2 requires multi-factor authentication and requires phishing resistance to be available, though its use is recommended rather than universally mandatory for every transaction;
- AAL3 requires phishing-resistant authentication;
- manually entered OTP is not phishing-resistant.

Hudoorak has not completed an AAL selection or assurance assessment. Do not label the pilot “AAL2” or “AAL3” merely because MFA is required for managers.

### 3.1 Password minimum review finding

The accepted Hudoorak SRS currently specifies a minimum password length of 12 characters.

NIST SP 800-63B-4 specifies a minimum of 15 characters when a password is used as a single-factor authentication mechanism, and permits a minimum of 8 when it is used only as part of an MFA process. The existing 12-character Hudoorak rule is between those two cases.

This is a standards-alignment issue requiring product/security review:
- do not silently change the accepted SRS requirement;
- do not claim alignment with NIST password requirements until the product determines whether all relevant password flows are always MFA-protected or whether the minimum should be raised to 15 for single-factor accounts;
- preserve the existing prohibition on silent truncation and common/compromised-password screening.

The final choice belongs in the canonical password policy/requirement record, not only in an MFA implementation note.

## 4. Factor enrollment lifecycle

Recommended enrollment sequence:
1. Require an already authenticated session and fresh reauthentication using an existing approved factor or a supervised bootstrap process.
2. Create a purpose-bound pending enrollment challenge.
3. For WebAuthn, validate challenge, origin, RP ID, credential ownership and user-verification flags against the approved WebAuthn profile.
4. For TOTP, generate a unique random secret and display it once through an authenticated, no-store enrollment response or QR representation; do not log it and do not mark it active yet.
5. Require the user to complete a valid proof for the pending enrollment.
6. Atomically mark the factor active and write an audit event. If audit persistence fails, the factor must remain unbound.
7. Generate and display single-use recovery codes only after successful factor activation.
8. Notify the user through the approved verified contact channel without including secrets.

The factor is not active when merely requested, displayed or pending. A pending factor cannot satisfy MFA.

## 5. TOTP requirements if enabled

- Use a reviewed standards-compliant TOTP implementation and cryptographically secure secret generation.
- The TOTP secret is a long-lived authentication secret and must be encrypted at rest with an approved key-management strategy; plaintext secret is never stored or logged.
- Use a narrow, explicitly approved time-step tolerance; prevent reuse of a successfully accepted time-step for the same factor.
- Bind each challenge to the User, factor, purpose and pending/final session state.
- Challenge expiry, attempt limits, rate limiting and replay detection are mandatory.
- Secret display is one-time and protected by authenticated no-store responses.
- A lost TOTP device must follow the separately approved recovery process; support staff never retrieve or display the original secret.

The exact time-step, accepted clock drift, attempt count, retry backoff and secret-encryption implementation are intentionally not assigned numeric values here; they require security review, testing and host-time behavior verification.

## 6. WebAuthn / passkey requirements if enabled

- Use the standards-based WebAuthn registration and authentication ceremony.
- Configure an explicit trusted RP ID and exact expected origins for the deployed Hudoorak domain.
- Validate challenge, origin, RP ID hash, credential ID, user presence and user verification according to the selected assurance profile.
- Bind the credential to the authenticated User and factor record; a credential ID is not accepted as proof without signature verification.
- Use fresh, single-use challenges and prevent replay.
- Do not accept arbitrary origins, wildcard RP configuration or credentials registered for another environment.
- Decide whether attestation is required; do not require or store broad device-identifying attestation data without a documented security need and privacy review.
- Provide a documented authenticator replacement/recovery flow. Losing a passkey must not cause silent downgrade to an unverified email code.

Exact WebAuthn libraries, attestation policy and supported browser/platform baseline remain implementation choices after security architecture acceptance.

## 7. Recovery-code lifecycle

Recommended:
- Generate a set of high-entropy, single-use recovery codes after MFA enrollment or approved regeneration.
- Show each set once; the system cannot reveal previously issued raw codes.
- Store only a one-way verifier for each code and its consumed/revoked state.
- A code is invalidated atomically after one successful use.
- Regenerating a new set invalidates every unused code in the prior set.
- Recovery codes are rate-limited and purpose-bound; repeated failures trigger the approved abuse controls.
- Recovery-code use is audited as a security event without recording the code itself.
- Recovery codes are not a way to bypass privileged-account MFA policy; their assurance and permitted operations must be defined.

The number, exact entropy encoding and presentation/download format are not fixed until the UX and security review confirms usability and storage requirements.

## 8. Lost-device recovery, factor removal and reset

These are the highest-risk parts of MFA lifecycle.

Recommended recovery hierarchy:
1. User proves control of another already-enrolled independent factor; then enrolls replacement and removes the lost factor after step-up.
2. If no independent factor remains, use a supervised identity-recovery process with a documented identity-proofing method, accountable authorized reviewer, separation of duties and complete audit.
3. A verified email or phone contact alone must not automatically authorize removal of the only MFA factor for a manager or privileged User.
4. Support staff cannot bypass MFA by changing a database value, issuing an informal reset, or transferring a contact.
5. Factor removal/reset invalidates sessions that relied on the removed factor and requires fresh authentication/re-enrollment as defined by session policy.
6. Suspected factor compromise triggers immediate factor revocation and the approved all-session revocation behavior.
7. An administrator can initiate a supervised recovery case only if that role and permission are approved by AUTH-OPEN-12; no effective support permission is invented here.

Two-person approval is recommended for privileged-account MFA reset or recovery when the institution can support it, but the exact roles, exception process and emergency route are institution/security decisions.

## 9. Anti-replay, rate-limit and downgrade controls

- OTP proofs are single-use, purpose-bound and short-lived.
- Enrollment challenges, login MFA challenges, recovery proofs and step-up proofs are distinct purposes and cannot be substituted for one another.
- Apply centrally governed RateLimitPolicyPort controls; AUTH-OPEN-05 owns numeric limits and lockout/unlock policy.
- Missing/unavailable MFA verifier or unknown factor status fails closed.
- Legacy or fallback paths cannot bypass required MFA.
- A TOTP factor may be used only where the accepted assurance policy permits its non-phishing-resistant property; high-risk operations may require WebAuthn step-up.
- Push approval, if ever introduced, must use challenge-response/number matching and abuse controls.
- Factor enrollment, removal, recovery, regeneration and failed high-risk attempts are auditable; never log secrets/proofs.

## 10. Traceability to existing contract and UI

| Action | Existing interface | Requirement/security links | UI |
|---|---|---|---|
| MFA challenge during sign-in | `verifyMfaChallenge` / IF-AUTH-002 | REQ-002; AUTH-OPEN-01/02/03/05/14 | HUD-03.6 MFA challenge |
| Read security/factor inventory | `readMySecuritySettings` | REQ-016; AUTH-OPEN-03/14 | HUD-03.16 security |
| Start factor enrollment | `startMfaEnrollment` | REQ-016; AUTH-OPEN-02/03/05 | HUD-03.16 enrollment |
| Verify factor enrollment | `verifyMfaEnrollment` | REQ-016; AUTH-OPEN-03/05 | HUD-03.16 enrollment proof |
| Remove factor | `removeMyMfaFactor` | REQ-016; AUTH-OPEN-01/03/12/14/16 | HUD-03.16 factor management |
| Regenerate recovery codes | `regenerateMyRecoveryCodes` | REQ-016; AUTH-OPEN-03/05/12/14 | HUD-03.16 recovery codes |
| Supervised lost-factor recovery | No fully approved workflow/permission currently exists | AUTH-OPEN-03/09/12/15 | HUD-03.16 proposal only; institution authority and audit workflow required |

The current OpenAPI factor proof schema remains intentionally abstract. No new operationId, IF ID, permission or effective support role is created by this document.

## 11. Required test obligations

| Test ID | Required invariant |
|---|---|
| MFA-T01 | Manager authentication cannot complete without a verified active MFA factor |
| MFA-T02 | A sensitive operation cannot bypass required step-up MFA |
| MFA-T03 | A pending factor cannot satisfy an MFA challenge |
| MFA-T04 | WebAuthn challenge is single-use and bound to exact User, origin, RP ID and purpose |
| MFA-T05 | Invalid WebAuthn origin/RP ID/signature/user-verification state is rejected |
| MFA-T06 | TOTP secrets are cryptographically generated, encrypted at rest and never logged |
| MFA-T07 | A successfully accepted TOTP time-step cannot be replayed |
| MFA-T08 | OTP challenge expiry, attempts and rate limits are enforced |
| MFA-T09 | OTP challenge for one purpose cannot be used for another purpose |
| MFA-T10 | MFA proof cannot be replayed across Users or sessions |
| MFA-T11 | Recovery codes are high-entropy, single-use and stored only as verifiers |
| MFA-T12 | Regeneration invalidates all prior unused recovery codes |
| MFA-T13 | Lost factor cannot be removed based solely on email/phone possession |
| MFA-T14 | Supervised recovery requires the approved authority, separation of duties and audit |
| MFA-T15 | Factor removal revokes sessions whose assurance relied on that factor |
| MFA-T16 | Compromised factor reset follows the approved session revocation policy |
| MFA-T17 | Missing/unavailable MFA provider fails closed for mandatory MFA operations |
| MFA-T18 | Legacy or fallback paths cannot downgrade a required MFA session |
| MFA-T19 | Recovery/factor error responses do not enumerate account/factor existence to unauthorized callers |
| MFA-T20 | Audit failure rolls back factor enrollment/removal/recovery state changes |
| MFA-T21 | No password, OTP, TOTP secret, WebAuthn private material, recovery code or proof is written to logs/audit |
| MFA-T22 | Existing accepted password-length policy is not silently altered; single-factor/NIST alignment is reviewed separately |

These are proposal-local test obligations, not canonical AC IDs and not executed.

## 12. Decisions and dependencies

| Item | Authority | Effect |
|---|---|---|
| Factor profile for managers/sensitive operations | Security owner + product owner | AUTH-OPEN-02/03 |
| Passkey/WebAuthn availability and assurance target | Security owner + backend architect | Determines phishing-resistance claims and browser support |
| TOTP acceptance and parameters | Security owner | Determines non-phishing-resistant fallback limits |
| Recovery codes count/format/storage | Security owner + product/UX owner | Blocks recovery-code implementation |
| Lost-device recovery roles/proof/separation | Institution management + security owner | Blocks factor reset/removal for privileged accounts |
| Numeric retry/rate controls | Security/operations | AUTH-OPEN-05 |
| Password minimum alignment with NIST AAL target | Product/security owner | Must reconcile accepted 12-character SRS rule before claiming NIST alignment |
| Session revocation after factor changes | Security owner | AUTH-OPEN-01/16/19 |
| Audit and platform scope | Security/audit owner | AUD-ERD-01/02 and AUTH-OPEN-12 |

## 13. References

1. OWASP Cheat Sheet Series, **Multifactor Authentication Cheat Sheet** — https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html (reviewed 2026-12-14). It recommends phishing-resistant authenticators, one-time recovery codes, robust factor replacement, and avoidance of SMS/voice where stronger factors are available.
2. NIST, **SP 800-63B-4, Digital Identity Guidelines: Authentication and Authenticator Management**, July 2025 — https://pages.nist.gov/800-63-4/sp800-63b.html and https://pages.nist.gov/800-63-4/sp800-63b/authenticators/.
3. NIST, SP 800-63B-4 AAL summary — phishing resistance is recommended and must be available at AAL2, and required at AAL3. Hudoorak has not selected an AAL.

## 14. Review conclusion

**RECOMMEND WEBAUTHN/PASSKEY AS THE PREFERRED MANAGER FACTOR, TOTP AS A CONTROLLED FALLBACK, SINGLE-USE RECOVERY CODES, AND SUPERVISED LOST-FACTOR RECOVERY.**

Do not count email/phone verification as MFA, do not reuse attendance face biometrics as an authenticator, and do not allow factor-reset support to bypass approved authorization. AUTH-OPEN-03 remains OPEN pending Security/Institution approval; no MFA runtime, secret storage, API, permission or factor table is implemented.
