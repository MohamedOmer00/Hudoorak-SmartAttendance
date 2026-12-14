# HUD-BE-04.24 — AUTH-OPEN-06 Argon2id Parameters and Benchmark Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / R-05 / AUTH-OPEN-06 |
| Version | 0.1 |
| Status | SECURITY / OPERATIONS BENCHMARK PLAN — PARAMETERS NOT SELECTED |
| Branch | `feature/hudoorak-identity-domain-model-proposal` |
| Related decisions | AUTH-OPEN-01/05/06/14/16 |
| Target environment | Al-Arda pilot host; Ubuntu Server 26.04.1 LTS / Docker / PostgreSQL 18.x target |
| Implementation boundary | No password hasher or credential adapter implemented |

## 1. Accepted baseline

The accepted design direction requires:
- Argon2id for password hashing;
- rejection of common/known-compromised passwords;
- no silent password truncation;
- a minimum password length of 12 characters in the current accepted SRS;
- no password stored in plaintext or reversible encryption.

AUTH-OPEN-06 remains OPEN because the production cost parameters, resource limits, rehash strategy and concurrency behavior must be benchmarked on the actual pilot host.

## 2. Current OWASP baseline and candidate starting point

OWASP's Password Storage Cheat Sheet currently recommends Argon2id and lists the following minimum configurations:
- m=19 MiB, t=2, p=1;
- m=46 MiB, t=1, p=1;
- alternative lower-memory / higher-pass configurations for constrained environments.

The **candidate benchmark starting point** should be m=19 MiB, t=2, p=1. This is a starting profile for measurement, not a final Hudoorak production parameter decision. A higher-memory profile should also be measured if the pilot host and concurrency budget support it.

Definitions:
- **m (memory_cost):** total memory in KiB used by each hash operation.
- **t (time_cost):** number of passes/iterations.
- **p (parallelism):** number of lanes/parallel execution degree.
- **salt:** unique random value automatically associated with each password hash.
- **hash length:** output length of the password verifier.

Use Argon2id, not Argon2i or Argon2d, under the accepted algorithm direction. Do not assume increasing p automatically increases resistance; measure the actual target host.

## 3. Benchmark target and why laptop numbers are insufficient

The approved runtime target for the first pilot is a dedicated on-premises Ubuntu Server at the Al-Arda campus. The user's Windows laptop is a development device, not the approved pilot authentication host.

Therefore:
- a laptop benchmark may help debug the procedure but cannot select production parameters;
- the final benchmark must run on the actual pilot server class, with the planned Docker/container CPU and memory limits;
- if the physical pilot host is not yet procured or identified, AUTH-OPEN-06 remains open and the production parameter cannot be finalized.

The benchmark must record exact CPU model/core count, RAM, OS/kernel, container limits, Python/runtime/library versions, and other co-located workloads. Do not benchmark against a host with unbounded memory and then deploy under a smaller cgroup limit.

## 4. Candidate profile matrix

Measure at least these profiles on the target host:

| Profile | m | t | p | Role |
|---|---:|---:|---:|---|
| OWASP minimum candidate | 19 MiB | 2 | 1 | Baseline candidate |
| Higher memory candidate | 46 MiB | 1 | 1 | Evaluate if memory budget allows |
| Memory-constrained OWASP alternatives | 12 MiB / 9 MiB / 7 MiB | 3 / 4 / 5 | 1 | Evaluate only if required by host constraints and documented security review |

Do not select a profile below the accepted OWASP starting profile only because it is faster. Any lower-memory choice requires a written risk acceptance from the security owner.

## 5. Benchmark method

Run a repeatable benchmark for password hash creation and verification using synthetic test passwords only. Do not use real User credentials.

For each profile:
1. Perform warm-up operations.
2. Measure at concurrency levels 1, 2, 4, 8 and the expected maximum simultaneous sign-in load for the pilot.
3. Record p50, p95 and p99 latency for hash creation and verification.
4. Record peak resident memory, CPU utilization, thread count and container/cgroup memory pressure.
5. Repeat under expected ordinary load and during competing application/database workload.
6. Measure behavior when the configured maximum number of concurrent Argon2 operations is reached.
7. Repeat the run to establish variance; report median and worst observed result across runs.
8. Preserve the benchmark configuration and raw non-sensitive measurements as evidence.

Candidate engineering performance objective for review: keep routine verification latency usable (target p95 below 500 ms under expected normal pilot load), while preserving the strongest memory/time profile that can be sustained under peak concurrency. This 500 ms value is a project usability target for review, not an OWASP/NIST mandatory threshold.

## 6. Memory and denial-of-service budget

Because Argon2id is deliberately memory-hard, the application must control concurrent expensive operations.

For example, an m=19 MiB profile running 40 concurrent verification operations consumes approximately 760 MiB of Argon2 working memory before process/runtime overhead and other application workloads. This simple multiplication is a capacity warning, not an exact resident-memory prediction.

Required design:
- apply AUTH-OPEN-05 rate limiting before expensive Argon2 operations;
- cap concurrent password hash/verify jobs with a bounded semaphore or equivalent worker pool;
- use a bounded queue and reject excess work safely rather than allowing unbounded memory growth;
- avoid holding database transactions or row locks while Argon2 computation is running;
- ensure cancellation/timeout does not leave unbounded worker threads;
- return generic authentication errors;
- do not downgrade to a weak hash when the strong profile is under load;
- if the password-hash subsystem is unavailable, fail closed for password authentication and password changes.

The exact concurrency cap is selected from the actual pilot benchmark and memory budget.

## 7. Hash format, salts and rehash policy

Recommended implementation properties:
- use a maintained Argon2id library with standard encoded hash format that includes algorithm version, cost parameters, salt and derived hash;
- generate a unique cryptographically random salt for every password;
- never reuse salts or store plaintext passwords;
- compare using the library's constant-time verification implementation;
- use `needs_rehash` or an explicit parameter-version check after successful authentication;
- when a valid legacy hash uses weaker parameters, rehash after successful password verification using the currently approved profile;
- store credential version/algorithm metadata so parameter changes are auditable;
- do not rehash on every failed login;
- never truncate password input; enforce the approved maximum request byte size as a denial-of-service control without changing the secret's value;
- if a pepper is later selected, keep it in a managed secret/key service outside the database; pepper management, rotation and recovery require a separate security decision.

Do not invent a pepper requirement merely because it is available as an optional defense-in-depth measure.

## 8. Password-length policy alignment finding

The current accepted SRS minimum is 12 characters. NIST SP 800-63B-4 distinguishes a 15-character minimum for passwords used as a single-factor authentication mechanism and a lower minimum when passwords are used only as part of MFA.

This project has not selected a NIST AAL, and not every User category is currently approved to require MFA. Do not claim NIST password-policy alignment based solely on Argon2id.

Before real password storage:
- product/security owners must decide whether the accepted 12-character policy remains the Hudoorak product rule or is revised;
- if some users authenticate with password as a single factor, explicitly assess the NIST single-factor minimum;
- if all relevant flows use MFA, document how that is enforced without a downgrade path;
- update the canonical SRS and password acceptance tests through formal change control if the requirement changes.

No silent SRS change is made by this proposal.

## 9. Traceability and dependencies

| Area | Existing contract / component | Requirement / security |
|---|---|---|
| Password sign-in | `createAuthenticationSession` | REQ-001; AUTH-OPEN-05/06 |
| Password change | `changeMyPassword` | REQ-016; AUTH-OPEN-05/06/14/16 |
| Recovery completion | `completePasswordRecovery` | REQ-005; AUTH-OPEN-04/05/06/14/16 |
| Session creation/revocation | Existing session operations and SessionStorePort | AUTH-OPEN-01/14/16 |
| Abuse protection | RateLimitPolicyPort; proposed HUD-BE-04.23 | AUTH-OPEN-05 |
| MFA assurance | Existing MFA operations; proposed HUD-BE-04.22 | AUTH-OPEN-02/03 |

No new operationId, IF ID, ORM model, credential field or adapter is created.

## 10. Required test obligations

| Test ID | Required invariant |
|---|---|
| ARGON-T01 | Password hash uses Argon2id, not a fast/general-purpose hash |
| ARGON-T02 | Every password hash has an independent random salt |
| ARGON-T03 | Hash string records algorithm version and approved cost parameters |
| ARGON-T04 | Correct password verifies and incorrect password fails |
| ARGON-T05 | Password values are never truncated or normalized in a way that changes the secret |
| ARGON-T06 | Common/compromised password screening is applied at enrollment/change |
| ARGON-T07 | Successful verification identifies hashes that require rehash |
| ARGON-T08 | Rehash after successful login preserves credential correctness and updates parameters |
| ARGON-T09 | Failed login does not trigger expensive rehash or change password hash |
| ARGON-T10 | Concurrent hash/verify load stays within approved memory/CPU budget |
| ARGON-T11 | Excess concurrent Argon2 work is bounded; queue exhaustion fails safely |
| ARGON-T12 | AUTH-OPEN-05 rate limiting runs before expensive password verification |
| ARGON-T13 | Hash subsystem unavailable does not fall back to plaintext or weak hashing |
| ARGON-T14 | Database transaction/row lock is not held while expensive Argon2 computation runs |
| ARGON-T15 | Benchmark records p50/p95/p99 and cgroup/host resource data for exact target host |
| ARGON-T16 | Parameter update rehashes old hashes on successful authentication according to policy |
| ARGON-T17 | Any pepper, if approved, is outside the database and can be rotated without password disclosure |
| ARGON-T18 | Password-length policy matches the formally accepted SRS and does not claim unsupported AAL conformance |

These are proposal-local obligations. No benchmark or test in this document has been executed.

## 11. References

1. OWASP Cheat Sheet Series, **Password Storage Cheat Sheet** — https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html (reviewed 2026-12-14). It recommends Argon2id and lists minimum cost profiles, including 19 MiB / 2 passes / 1 lane.
2. argon2-cffi documentation, **Choosing Parameters** — https://argon2-cffi.readthedocs.io/en/stable/parameters.html (reviewed 2026-12-14). It recommends choosing memory/time/parallelism based on actual hardware and measuring the result.
3. NIST, **SP 800-63B-4**, July 2025 — https://pages.nist.gov/800-63-4/sp800-63b/authenticators/ for password requirements and authenticator context.

## 12. Review conclusion

**RECOMMEND BENCHMARKING ARGON2ID FROM THE OWASP 19 MiB / 2 PASSES / 1 LANE PROFILE, THEN SELECTING THE STRONGEST PROFILE THAT PASSES PILOT-HOST CONCURRENCY AND MEMORY TESTS.**

No numeric production parameter is approved by this proposal. The actual Al-Arda host must be identified and benchmarked. AUTH-OPEN-06 remains OPEN; no password hashing adapter, database field, middleware or production credential behavior is implemented.
