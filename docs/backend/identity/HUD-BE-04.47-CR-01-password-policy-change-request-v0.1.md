# HUD-BE-04.47-CR-01 — Password Policy Change Request

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / Authentication |
| Version | 0.1 |
| Status | PROJECT-OWNER ACCEPTED RECOMMENDATION — FORMAL SRS / SECURITY APPROVAL PENDING |
| Branch | feature/hudoorak-auth-policy-resolution |
| Created | 2026-12-17 |
| Related decision | AUTH-OPEN-06 |
| Related implementation gate | HUD-BE-04.48 |

## 1. Purpose

Request a controlled amendment to the accepted password requirement before password login is implemented. The current SRS specifies a 12-character minimum. HUD-BE-04.47 records that this is below the NIST SP 800-63B-4 minimum for a password used as a single authentication factor.

This document is a change request only. It does not amend HUD-SRS-001, does not approve a policy, and does not authorize password or login runtime implementation.

## 2. Recommended decision

**Adopt a uniform minimum of 15 Unicode code points for every password-enabled Hudoorak account.**

Do not use the shorter MFA-only minimum as the default. Hudoorak does not yet have a fully approved and enforced MFA policy for every account and every password-authentication path. A context-dependent 8-character exception would be safe only where MFA is mandatory and cannot be bypassed by recovery, exception, enrollment, reset or alternate login paths. That condition is not currently established.

A uniform 15-character policy is simpler to communicate, test and enforce, and it satisfies the NIST single-factor minimum even where MFA is not yet mandatory.

## 3. Proposed SRS replacement requirement

Replace the current 12-character minimum requirement with the following proposed requirements:

| Area | Proposed requirement |
|---|---|
| Minimum length | At least 15 Unicode code points for all password-enabled accounts |
| Maximum length | Accept passwords of at least 64 characters; do not silently truncate |
| Character support | Accept spaces, printable characters and Unicode |
| Normalization | Apply Unicode NFC normalization at the credential-policy boundary before hashing; keep normalization outside the low-level PasswordHasher adapter |
| Blocklist | Reject commonly used, expected and known-compromised passwords during password creation and change |
| Composition | Do not require arbitrary mixtures of uppercase, lowercase, digits or symbols |
| Password managers | Permit paste, autofill and password-manager use |
| Expiration | Do not require periodic password changes without evidence of compromise or a security event requiring rotation |
| Recovery | Never use knowledge-based security questions as password-recovery proof |

The proposed minimum is an application-wide product rule, not a claim that NIST mandates 15 characters for every MFA-protected password. NIST SP 800-63B-4 requires 15 for single-factor passwords and allows a lower minimum of 8 only where the password is used solely as part of MFA. NIST also recommends allowing at least 64 characters, requires checking new passwords against a blocklist, disallows composition rules, and says the entire submitted password must be verified without truncation.

## 4. Options considered

| Option | Description | Assessment |
|---|---|---|
| A — Uniform 15 (recommended) | All password-enabled accounts use a 15-character minimum, regardless of current MFA state. | Clear, enforceable and compatible with single-factor sign-in. Avoids policy branching before MFA is fully approved. |
| B — Context-dependent 15 / 8 | 15 for single-factor accounts; 8 only where MFA is mandatory for every authentication path. | Potentially consistent with NIST, but requires a mature and formally approved MFA enforcement, recovery and exception model that Hudoorak does not yet have. |
| C — Keep 12 | Preserve the currently accepted SRS minimum. | Not recommended for a system where a password can be the only authentication factor; leaves the documented single-factor policy conflict unresolved. |

## 5. Impact and implementation notes

- The current identity model has a nullable password-hash field and a PasswordHasherPort, but no password-creation use case, login route or production authentication runtime is active.
- Resolving this request before password onboarding should avoid a user-password migration. Do not assume that this makes the change risk-free: re-check the actual database and enrollment state before implementation.
- Add password validation and NFC normalization at a clearly named application boundary. The hasher itself must receive the already-prepared secret and must not trim, truncate or independently normalize it.
- Support at least 64 characters end-to-end, including API validation, database handling and tests. Avoid byte-based limits that unexpectedly reject valid Unicode passwords.
- A breached/common-password blocklist needs an explicit source, update process, privacy boundary and failure behavior. Do not add a third-party lookup provider without a separate privacy/security review.
- Do not introduce peppering until secret storage, access control, rotation and recovery are designed and approved.

## 6. Approval and change-control record

The following decisions are required before implementation:

| Decision | Required authority | Current status |
|---|---|---|
| Approve a change from 12 to 15 characters | Product / SRS owner | PENDING |
| Accept the uniform policy for all password-enabled account types | Product owner; Security review | PENDING |
| Approve Unicode NFC and blocklist requirements | Security owner | PENDING |
| Confirm the final SRS revision and requirement IDs | SRS owner / requirements control | PENDING |
| Confirm any institution-specific password-policy constraints | Institution, where applicable | NOT EVIDENCED |

No approval is inferred from this proposal, engineering delegation, a green CI run or the absence of existing login routes. Update the SRS and traceability matrix only after the actual decision is recorded by its accountable owner.

## 7. Entry criteria for HUD-BE-04.48

After the policy change is approved:

1. Update the SRS requirement and traceability mapping under controlled change.
2. Identify the actual pilot deployment host/container profile: CPU allocation, memory limit, worker/process count, expected concurrent password operations and available monitoring.
3. Benchmark supported Argon2id configurations on that target environment. OWASP lists multiple equivalent minimum profiles; treat 19 MiB / 2 iterations / 1 lane as one minimum candidate, not as an automatically approved production setting.
4. Set explicit bounded concurrency outside database transactions; test memory-pressure behavior and authentication latency under expected concurrent load.
5. Implement the adapter behind the existing PasswordHasherPort, with malformed-hash rejection, verify and needs_rehash tests, plus a dependency pinned through the repository's approved dependency-management strategy.

The developer laptop is not accepted as a substitute for the pilot host benchmark unless it is formally selected as the pilot host.

## 8. References

1. NIST SP 800-63B-4, *Digital Identity Guidelines: Authentication and Authenticator Management*, July 2025: https://pages.nist.gov/800-63-4/sp800-63b.html
2. NIST SP 800-63B-4 Implementation Resources — FAQ: https://pages.nist.gov/800-63-4/Implementation-Resources/faqs/
3. OWASP Password Storage Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html

## 9. Verdict

**PROPOSED — NOT APPROVED.** Engineering recommends Option A (uniform 15-character minimum) as the clearest policy for the current architecture. AUTH-OPEN-06 remains PARTIAL and HUD-BE-04.48 remains NOT STARTED / BLOCKED until the SRS/Product/Security decision and pilot-host benchmark inputs are available.


## 10. Project-owner decision and submission status — 2026-12-17

The Project Owner accepted the engineering recommendation to use a uniform 15-character minimum for all password-enabled Hudoorak accounts and authorized this change request to be raised for formal SRS/Product and Security review.

This acceptance records the Project Owner's decision to sponsor the proposal. It is **not** a substitute for the approval of the accountable SRS/Product owner or Security authority, and it does not amend the accepted SRS. The proposal remains pending until those authorities record an explicit decision and the approved SRS revision/requirement IDs are updated.

Implementation gate remains unchanged: HUD-BE-04.48 must not begin until the policy change is formally approved and the pilot host/container resource envelope is identified for Argon2id benchmarking.


Tracking: GitHub Issue [#33 — AUTH-OPEN-06 password-policy review](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/issues/33). The issue is open and awaits the accountable SRS/Product and Security review.