# HUD-BE-04.47 — Authentication Security Policy Resolution

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / Authentication |
| Version | 0.1 |
| Status | ENGINEERING BASELINE COMPLETE — NOT FORMAL SECURITY / INSTITUTIONAL APPROVAL |
| Branch | feature/hudoorak-auth-policy-resolution |
| Parent | feature/hudoorak-session-runtime-adapters @ db1027be82a1375230617b7410e65a121b8c865c |
| Date | 2026-12-17 |

## 1. Purpose and authority boundary

This work item converts the existing AUTH-OPEN proposal set into an actionable register. It distinguishes engineering decisions from matters requiring Security, Product, institution, Legal/Privacy or Deployment authority. This document is not a security certification, legal determination, institutional approval, production-readiness declaration, or authorization to activate authentication routes.

Statuses:
- ENGINEERING-RESOLVED: technical boundary selected within engineering authority.
- PARTIAL: engineering boundary selected; policy values or external evidence remain.
- EXTERNAL-AUTHORITY-REQUIRED: engineering cannot close the decision without named authority or evidence.

## 2. Adopted engineering principles

1. Fail closed when required authentication, authorization, MFA or tenant-context state is missing, invalid or unverifiable.
2. Never infer permissions from UI labels, job titles, client state or a browser-supplied Membership identifier.
3. Retain opaque server-side sessions; issue raw credentials once and persist only digests.
4. Do not replace revocable server-side sessions with long-lived bearer JWTs.
5. Separate authentication, authorization and tenant scope.
6. Never use attendance face recognition, face embeddings or attendance biometric consent as an MFA factor.
7. Email/SMS contact verification is not MFA.
8. Do not introduce a real provider, production hostname, proxy trust list, role catalogue, legal-retention rule or institutional data source without the relevant authority and evidence.
9. Security thresholds must be configuration-backed, bounded, observable and tested; never silently hard-code production values.
10. Protected business routes remain disabled until RBAC, trusted tenant context and tenant-isolation gates pass.

## 3. AUTH-OPEN-01..16 decision register

| ID | Engineering baseline | Remaining approval / evidence | Status |
|---|---|---|---|
| 01 Session lifetime/revocation | Opaque server-side sessions; explicit expiry supplied by use case; no implicit expiry or sliding renewal; server revocation authoritative; Membership changes use CAS/version discipline. | Security approval for idle/absolute lifetime, renewal, concurrency, stale-access bound and suspension/end effects. | PARTIAL |
| 02 MFA enforcement | Enforce by effective server-side privilege and operation risk, never displayed role. Manager MFA and sensitive-operation step-up remain mandatory baseline. Missing proof denies. | Security + Product + institution approve permission mapping, operation catalogue, enrollment deadline, exceptions and break-glass governance. | PARTIAL |
| 03 MFA factors/recovery | Prefer WebAuthn/passkeys; TOTP only as an approved fallback; recovery codes single-use and stored as verifiers. Email/SMS and attendance biometrics are not MFA. | Security approves assurance target, RP ID/origins, TOTP parameters, recovery-code format/count, lost-device proof and reset authority. | PARTIAL |
| 04 Contact challenge provider | Provider-neutral, purpose-bound, one-time challenge; keyed verifier rather than raw code; outbox delivery boundary. | Product, ICTC, Legal/Privacy, Security and Operations approve provider/channel, Sudan coverage, cost/SLA, data processing, retry policy and secret operations. | PARTIAL |
| 05 Rate limits/abuse | Layer account, source, purpose and global limits; shared state across instances; progressive delay; generic responses; avoid permanent account lockout as primary defense. | Security + Operations approve numeric thresholds, windows, cooldowns, NAT allowances, shared-store SLO and incident procedure using pilot measurements. | PARTIAL |
| 06 Password hashing/rules | Argon2id; OWASP minimum (19 MiB, 2 iterations, parallelism 1) is a benchmark floor, not an untested production setting. Benchmark actual pilot host and bounded concurrency. Support managers/paste, Unicode NFC, blocklists, no composition rules and no arbitrary periodic rotation. | Security + Operations approve benchmarked parameters/rehash. Product/SRS owner must reconcile accepted 12-character rule with NIST SP 800-63B-4: 15 minimum for single-factor; 8 minimum when used only within MFA. Do not silently rewrite SRS. | PARTIAL — SRS CONFLICT |
| 07 Contact uniqueness/release | Normalized verified current contacts globally unique and claimed transactionally. Never auto-merge by name or recycled contact. | Security + Product + Registrar approve release proof, old-channel recovery, collision cleanup and recycled-number retention/tombstone. | PARTIAL |
| 08 Staff invitations | Recipient-bound one-time hashed tokens; revalidate inviter authority at acceptance; rotate/revoke old token on resend. | Institution + Security + Product approve expiry, resend/cooldown, cancellation, role-request rules and delivery. Proposed seven-day expiry is not approved. | PARTIAL |
| 09 Student reviewer | Reviewer actions unavailable until explicit independently governed reviewer authority exists; retain decision provenance and conflict controls. | Institution/Registrar appoint reviewer and approve self-review/conflict rules and workflow evidence. | EXTERNAL |
| 10 Admission source | No scraping or guessed portal integration. Use only institution-authorized source, stable external key, field allowlist and auditable import. | OIU Registrar/Admissions + ICTC identify authoritative source/API/export, eligible statuses, ownership proof and correction/exception authority. | EXTERNAL |
| 11 Employee lifecycle | Employee remains distinct from User and Membership; staff onboarding invitation-only until employment authority is confirmed. | Institution HR/Registrar approve employee reference, rehiring/appointments, retention and termination-to-access revocation. | EXTERNAL |
| 12 RBAC/delegation | Membership-bound authorization; no permission union across memberships; role names grant nothing; deny by default; grants server-validated and scoped. | Security + Product + institution approve permission catalogue, role mappings, grant/approval authority, delegation ceiling/expiry and separation of duties. Blocks protected business routes. | PARTIAL |
| 13 Identifier strategy | UUIDv4/native PostgreSQL UUID for new identity keys; legacy Organization/Branch integer identifiers remain internal pending additive public-reference mapping. | Backend/DB owner approves API exposure inventory, backfill and compatibility tests. | PARTIAL |
| 14 Cookie/CSRF/Origin/proxy | Browser direction: same-origin host-only cookie, Secure + HttpOnly + SameSite=Lax; synchronizer CSRF on unsafe methods; exact Origin validation; trust forwarded headers only from configured proxy hops. | Security + Deployment approve hostname, cookie name, TLS/HSTS, origins, CSRF bootstrap/rotation, Nginx chain, direct-ingress controls and tests. | PARTIAL |
| 15 Account linking/notifications | Contact changes authenticated and step-up protected; notify old/new verified channels where possible; prove exact Student record ownership; no name-only merge. | Product + Security + Registrar approve lost-old-channel flow, collision support, cooldown, notification failure and exceptions. | PARTIAL |
| 16 Password change/recovery | Recommended: password change rotates current session and revokes all others; recovery revokes all sessions and requires fresh sign-in. Credential/session effects must be atomic or safely recoverable. | Security owner accepts exact session semantics, recovery proof/MFA, notifications and concurrency tests. | PARTIAL |

## 4. Password policy conflict — explicit hold

The accepted SRS currently specifies a 12-character minimum. NIST SP 800-63B-4 distinguishes 15 characters for single-factor passwords and 8 characters when the password is used only as part of MFA. Engineering recommends aligning with this distinction, supporting at least 64 characters, spaces and Unicode, NFC normalization, no composition rules, blocklist checks, and no silent truncation. The accepted SRS is not changed here. Final validation policy is BLOCKED until Product/Security change control resolves the conflict.

## 5. Numeric values deliberately not guessed

Idle/absolute session lifetime, renewal, concurrent-session ceiling, MFA freshness, enrollment deadline, rate-limit thresholds/windows/cooldowns, invitation expiry/resend, TOTP drift, recovery-code count, contact challenge expiry/retries, and production Argon2id parameters remain unapproved. Implementations must require validated configuration with safe bounds and explicit ownership. Production startup must reject missing required security configuration rather than silently use weak defaults.

## 6. Implementation sequence and gates

| Sequence | Work item | Entry condition | Exit evidence |
|---:|---|---|---|
| 1 | HUD-BE-04.47 policy resolution | This register and authority dependencies recorded | Decision register, traceability and explicit OPEN/PARTIAL states |
| 2 | HUD-BE-04.48 password hasher boundary | Password-policy conflict resolved; pilot host benchmark available | Argon2id adapter, benchmark, bounded concurrency and tests |
| 3 | HUD-BE-04.49 credential verification | 04.48 complete; account lookup/privacy approved | Generic failure, timing review, blocklist/rate-limit ports and tests |
| 4 | HUD-BE-04.50 login use case/session issuance | Session lifetime and MFA policy approved | Login use case on existing UoW/session adapters; no public route before web-security gate |
| 5 | HUD-BE-04.51 MFA challenge/verifier | AUTH-OPEN-02/03 profile approved | One-time, bound, replay-resistant challenge/verifier |
| 6 | HUD-BE-04.52 factor enrollment/recovery | Factor proof and supervised reset authority approved | Enrollment, removal, recovery codes and audit tests |
| 7 | HUD-BE-04.53 browser cookie/CSRF/Origin | AUTH-OPEN-14 deployment inputs approved | Browser integration and CSRF/proxy negative tests |
| 8 | HUD-BE-04.54 password change/recovery/session management | AUTH-OPEN-04/05/16 and recovery authority resolved | Atomic credential/session transitions, notification contract and E2E tests |

Items after 04.47 are planning identifiers, not claims of completed work.

## 7. Mandatory release gates

- No password-login route before password policy, Argon2id benchmark, rate limiting and safe account lookup are approved and tested.
- No privileged session before effective-privilege-to-MFA policy is available and server-verified.
- No cookie-authenticated mutation before CSRF, Origin, TLS and trusted-proxy controls pass.
- No protected Organization/Branch business route before RBAC and trusted tenant isolation pass.
- No production contact delivery before provider, data processing, secrets, retries/abuse and institutional authority are approved.
- Unit tests, fakes, documentation or isolated green CI do not alone authorize production activation.

## 8. Evidence and references

HUD-BE-04.33 remains the canonical traceability matrix. This document does not mark any external-authority decision RESOLVED and does not claim execution of the 397 proposal-local test obligations.

Technical references reviewed:
1. NIST SP 800-63B-4 (July 2025): https://pages.nist.gov/800-63-4/sp800-63b.html
2. NIST SP 800-63B-4 FAQ: https://pages.nist.gov/800-63-4/Implementation-Resources/faqs/
3. OWASP Password Storage Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
4. OWASP Authentication Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html
5. OWASP Session Management Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
6. OWASP Multifactor Authentication Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html

## 9. Verdict

**HUD-BE-04.47 ESTABLISHES AN ENGINEERING RESOLUTION BASELINE. AUTH-OPEN-01..16 ARE NOT FORMALLY CLOSED BY THIS DOCUMENT.** Technical boundaries are selected where engineering authority is sufficient; Security, institutional, Legal/Privacy and Deployment approvals remain explicit blockers. No runtime code, database, migration, role grant, provider integration, production configuration or protected route is changed.


## 10. Existing implementation inventory — verified on the policy branch

A source review of the current branch confirms that several password-authentication foundations already exist. Avoid duplicating these contracts:

| Existing component | Verified state | Consequence for next implementation |
|---|---|---|
| `PasswordHasherPort` in `backend/modules/identity/ports/contracts.py` | Already defines `hash`, `verify` and `needs_rehash`. | HUD-BE-04.48 should implement an infrastructure adapter; do not add a second port. |
| `PasswordHash` value object | Exists and excludes its value from repr. | Preserve this typed boundary; strengthen construction/validation only if a reviewed requirement demands it. |
| `UserAuthenticationRecord` | Exists; password hash is hidden from repr and nullable. | Authentication use cases should consume this restricted projection, not general User/profile responses. |
| `UserRepositoryPort.get_for_authentication` | Exists and retrieves an authentication projection by User ID. | Login identifier resolution (verified email/phone to one User) is a separate prerequisite and must not be guessed or implemented as name matching. |
| SQLAlchemy User model | Has nullable `password_hash` column. | Persistence storage exists, but no password creation/verification policy or credential lifecycle is implied by the column. |
| Identity repositories | Map stored hash to `PasswordHash` and expose the authentication lookup. | Confirm exact status/credential-state behavior in the login use-case review before wiring authentication. |
| Runtime session adapters | Session creation accepts explicit expiry and assurance context. | Login must supply policy-derived expiry and assurance; it must not invent defaults. |

The repository tree on this branch has no root `requirements.txt`, `pyproject.toml` or lockfile. Existing GitHub workflows install selected dependencies directly. When the Argon2id adapter is authorized, its pinned/ranged dependency must be added to the controlled CI installation and runtime dependency management strategy; do not assume the library is installed because the interface exists.

### 10.1 Implementation readiness findings

1. The next password work is an Argon2id infrastructure adapter behind the existing port, not a new application contract.
2. The adapter must accept a validated immutable configuration object. Missing, malformed, below-floor or unbounded parameters must fail startup/construction; there must be no silent production fallback.
3. Hashing and verification must be bounded by a concurrency control outside the database transaction. Never hold a SQL transaction open while Argon2id consumes CPU/memory.
4. Verification must safely reject malformed or unsupported encoded hashes without exposing parsing details to callers.
5. `needs_rehash` must compare encoded algorithm/version/cost parameters against the currently configured policy, not simply compare string formats.
6. Do not add peppering in this first implementation unless a separately governed secret-storage and rotation design is approved. A hard-coded pepper is worse than omitting one.
7. Password length/normalization/blocklist policy is a separate input-validation concern and remains blocked by the accepted SRS conflict. The hasher must not silently normalize, trim, truncate or otherwise mutate the supplied password.
8. The current authentication repository lookup by User ID is not yet a login-by-email/phone flow. Contact normalization, verified-contact selection and anti-enumeration behavior must be resolved before a public login use case is connected.

### 10.2 Current gate decision

**HUD-BE-04.48 implementation remains NOT STARTED / BLOCKED.** The engineering boundary is clear, but the accepted password-length requirement conflict must be resolved through SRS/Product/Security change control, and the actual pilot host/container resource envelope must be identified for the benchmark. This work item does not authorize a development laptop benchmark to be treated as production evidence.


## 11. Verification and engineering closure record — 2026-12-17

The policy-resolution work item is closed as an **engineering baseline and traceability deliverable**. This is not closure of the AUTH-OPEN decisions themselves and does not authorize runtime authentication or production activation.

### 11.1 CI evidence

All recorded runs below are GitHub Actions executions on this feature branch:

| Workflow | Run | Commit | Result | Scope verified |
|---|---:|---|---|---|
| Identity Contract and Foundation Tests | [50116611455](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50116611455) | `950959156a607ac6299f50d2b7622e4226c6325d` | SUCCESS | Identity contract invariants, OpenAPI 3.1 validation, Python compile, identity foundation unit tests, tenant-context contract-catalog validation |
| Backend Attendance Tests | [50116611209](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50116611209) | `950959156a607ac6299f50d2b7622e4226c6325d` | SUCCESS | Backend compile, offline migration SQL artifact, restricted migrator upgrade, ORM/schema drift check, unit and PostgreSQL integration tests, disposable-database downgrade/re-upgrade and Alembic check |
| Identity Request Context API Tests | [50116541900](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50116541900) | `0375a73adede15e14bd592e000f60d394ebd979b` | SUCCESS | Identity architecture/foundation tests, FastAPI request-context API tests, tenant-context contract-catalog validation |

The first two runs completed successfully on the exact documentation head `9509591`. The Request Context API workflow is path-filtered to identity/API source, tests and its workflow file; it was not triggered by the documentation-only final commit. Its recorded successful run is on the preceding implementation commit in this same feature branch. Do not represent that run as execution on `9509591`.

### 11.2 Closure statement

- HUD-BE-04.47: **CLOSED — engineering policy baseline, source inventory, gate definition and CI verification recorded.**
- AUTH-OPEN-01..16: **NOT CLOSED**; retain OPEN/PARTIAL/EXTERNAL states as shown in the decision register and canonical matrix.
- HUD-BE-04.48 Argon2id adapter: **NOT STARTED / BLOCKED** by the password-policy change-control conflict and missing pilot host/container resource envelope.
- No login/password/MFA runtime route, database mutation, migration application to a persistent database, role grant, production provider, production security configuration or protected business route was added or activated.
- Feature branch remains isolated and unmerged. CI success is evidence for the tested code/contracts only; it is not security certification or production authorization.
