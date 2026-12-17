# HUD-BE-04.48 — Argon2id Adapter Readiness and Benchmark Plan

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / Authentication |
| Version | 0.1 |
| Status | PREPARATION STARTED — RUNTIME IMPLEMENTATION HELD |
| Branch | feature/hudoorak-auth-policy-resolution |
| Date | 2026-12-17 |
| Depends on | AUTH-OPEN-06 / Issue #33; pilot deployment resource profile |
| Existing contract | PasswordHasherPort in backend/modules/identity/ports/contracts.py |

## 1. Purpose and current boundary

This document starts the technical preparation for HUD-BE-04.48. It records the implementation design and evidence required so that code can be built without duplicating the existing identity contract or selecting unmeasured production parameters.

**No Argon2 runtime adapter, dependency, password-login route, password policy enforcement or production setting is added by this preparation document.** The implementation gate remains closed until the password-policy change is formally approved by the accountable SRS/Product and Security authorities, and the pilot host/container resource envelope is documented.

Project Owner acceptance of the recommendation is recorded in HUD-BE-04.47-CR-01 and tracked by GitHub Issue #33. That is sponsorship of a proposed change, not formal approval of the SRS.

## 2. Verified repository baseline

The following were verified on branch `feature/hudoorak-auth-policy-resolution`:

| Existing element | Current state | Implementation consequence |
|---|---|---|
| `PasswordHasherPort` | Exists with `hash`, `verify`, `needs_rehash` | Implement this port; do not create a duplicate abstraction. |
| `PasswordHash` | Frozen value object; repr hides hash value | Continue using it as the hash boundary. |
| `UserAuthenticationRecord` | Authentication-only projection; password hash hidden from repr and nullable | Keep password hashes out of ordinary User/profile serialization. |
| `UserRepositoryPort.get_for_authentication` | Lookup is by User ID | A verified email/phone login identifier resolver remains separate and is not implied by this adapter. |
| SQLAlchemy User mapping | Nullable password-hash field and mapper exist | Persistence can hold a hash, but does not supply a credential creation, login or recovery flow. |
| Unit tests | Identity foundation, repository-contract and SQLAlchemy model test suites exist | Add adapter tests in a dedicated identity infrastructure test module when implementation is authorized. |
| Dependency configuration | No root `requirements.txt`, `pyproject.toml`, Pipfile or lockfile was found in the inspected repository tree; CI installs packages directly in workflow files. | Decide and document the runtime/test dependency-management approach before adding the Argon2 library. |

## 3. Proposed adapter design

Implement a synchronous infrastructure adapter named `Argon2idPasswordHasher` (final module path to be confirmed against existing infrastructure conventions) that implements the existing `PasswordHasherPort`.

The adapter must:

1. Use Argon2id (type ID) and a supported Argon2 version. The encoded PHC string is the persisted representation; do not invent a custom serialization format.
2. Receive an immutable, validated configuration object at construction. Do not read partial environment variables lazily during a password request.
3. Reject missing, malformed, unsupported, below-floor, or operationally unbounded parameters. Production must not fall back to development defaults.
4. Use configured parameters consistently for hashing, and compare the encoded hash algorithm/version/cost parameters against current configuration in `needs_rehash`.
5. Safely return verification failure for malformed, unsupported or mismatching hashes without leaking parser details, raw hashes or credential values to API responses/logs.
6. Never trim, truncate, case-fold or normalize the supplied password. Password validation and NFC normalization belong to the application password-policy boundary, not the low-level hasher.
7. Avoid holding an SQLAlchemy Unit of Work or database transaction while consuming Argon2 CPU and memory.
8. Bound concurrent hash and verify operations before entering Argon2. The bound must apply per process and be included in the total deployment budget across all application workers/containers.
9. Never introduce a hard-coded pepper. Peppering requires a separate secret storage, access and rotation design.

### 3.1 Configuration contract — fields required, values not selected

The immutable configuration design must carry at least:

- Argon2 variant and version;
- memory cost (KiB), time cost (iterations), and parallelism;
- salt and output/hash lengths;
- maximum supported encoded-hash parameter envelope for safe verification;
- maximum concurrent operations per process;
- bounded capacity-wait behavior;
- benchmark/profile identifier and configuration version.

All fields must be explicit and validated. Numeric upper limits and the per-process concurrency count are deployment-specific and must be derived from benchmarking and available memory, not guessed in this document. The security minimum remains a floor, not a production tuning profile.

### 3.2 Resource-boundary model

Argon2 memory consumption must be treated as an operational capacity constraint. At minimum, the capacity review must account for:

`peak_argon_memory ≈ memory_cost_per_operation × concurrent_operations_per_process × worker_processes`

The deployment budget must also reserve memory for the OS, Python workers, SQLAlchemy pools, the AI/face-recognition workload (if co-located), caches and other runtime services. Measure actual RSS and latency; the formula alone is not an acceptance test.

A per-process semaphore does not create a global limit across multiple worker processes. The chosen worker count and per-process permit count must therefore be evaluated together.

## 4. Dependency and packaging decision

The current repository does not have a root runtime dependency manifest or lockfile. Before the adapter is implemented:

1. Confirm the intended packaging/deployment mechanism for backend runtime dependencies.
2. Add the selected Argon2 implementation through that mechanism, with a deliberate version range or pin and a reproducible CI installation.
3. Ensure production images and CI install the same supported library family.
4. Do not add a one-off install command to a single workflow while leaving deployed runtime dependency installation undefined.

`argon2-cffi` is the candidate library to evaluate for the Python adapter; its exact version is intentionally not pinned here because dependency-management strategy and compatibility verification have not yet been completed.

## 5. Benchmark plan — pilot host only

The benchmark target must be the actual pilot host/container profile, not the developer laptop by assumption.

Record before benchmark:

- CPU model and allocated CPU quota;
- physical/container memory limit and reserved baseline;
- number of API worker processes and threads;
- whether the AI engine shares the same host/container or has a separate resource allocation;
- expected peak simultaneous sign-ins/password changes and operational burst;
- deployment runtime, Python version and Argon2 library version.

Benchmark at least the OWASP Argon2id minimum candidate (19 MiB, 2 iterations, parallelism 1) and higher cost candidates that fit the documented resource envelope. The minimum candidate is a floor/reference, not an automatic production selection.

For every candidate, record:

- successful hash and verify latency (p50/p95/p99);
- memory/RSS under concurrent load;
- CPU utilization and saturation;
- throughput and error rate;
- effect on other application endpoints and the AI workload;
- behavior at and above the configured concurrency limit;
- behavior when capacity wait is exhausted;
- repeatability across multiple runs and cold/warm process conditions.

Security and Operations must review the trade-off. Select the strongest configuration that meets the approved pilot latency and resource objectives with headroom. Store the chosen profile with measured evidence and an owner/date; do not copy a benchmark result from another machine.

## 6. Required automated tests when implementation starts

| Test group | Required assertions |
|---|---|
| Configuration | Missing values, invalid types, unsupported variant/version, below-floor parameters and invalid bounds fail fast. No silent defaults. |
| Hashing | Hash is not plaintext; encoded result identifies Argon2id/version/parameters; same input produces independently salted hashes. |
| Verification | Correct password succeeds; wrong password fails; malformed/unsupported encoded values fail safely. |
| Rehash | Current-cost hash does not need rehash; outdated cost/version/algorithm requires rehash; malformed hash returns safe failure. |
| Secret handling | Repr/log output excludes password/hash; adapter does not trim, truncate or normalize input. |
| Concurrency | Operations never exceed configured per-process permit count; timeout/capacity rejection is deterministic; permits release after exceptions. |
| Transaction boundary | Argon2 execution occurs outside the database transaction/Unit of Work. |
| Compatibility | Existing `PasswordHasherPort` runtime protocol is satisfied; no duplicate port/value object is introduced. |
| Integration | A hash can be stored and later verified through the existing authentication-only projection without exposing the hash in profile/API responses. |

Password length, NFC, blocklist, login identifier resolution, rate limiting, anti-enumeration and MFA are separate application/security work items; tests for the hasher must not be misrepresented as coverage for those controls.

## 7. Entry gates

| Gate | Required evidence | Current status |
|---|---|---|
| G1 — Password policy | Product/SRS owner and Security record formal decision; updated approved SRS version and requirement IDs | BLOCKED — Issue #33 open; no approval comment recorded |
| G2 — Pilot resource profile | Actual host/container CPU, memory, worker and AI co-location envelope documented | BLOCKED — not identified |
| G3 — Dependency strategy | Runtime/test dependency installation mechanism decided and reproducible | OPEN — no root manifest/lockfile found |
| G4 — Implementation review | Adapter configuration, transaction boundary and concurrency plan reviewed against G1-G3 | PREPARED — this document only |
| G5 — Benchmark | Candidate matrix, repeatable measurements, selected profile accepted by Security/Operations | NOT STARTED |

No production login route may be enabled by completion of this adapter alone. Login also requires safe verified-identifier resolution, anti-abuse controls, session/MFA policies and web security controls.

## 8. Immediate work sequence

1. Obtain the formal Product/SRS and Security decision tracked in [Issue #33](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/issues/33).
2. Record the actual pilot host/container envelope.
3. Settle the dependency-management strategy.
4. Implement the adapter and its configuration/concurrency controls behind the existing port.
5. Run unit and integration tests in CI.
6. Benchmark on the pilot host/container and submit evidence for Security/Operations review.
7. Only after those gates pass, mark HUD-BE-04.48 implemented; do not activate login or change production policy from the adapter task.

## 9. References

- OWASP Password Storage Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
- NIST SP 800-63B-4: https://pages.nist.gov/800-63-4/sp800-63b.html

## 10. Verdict

**PREPARATION STARTED. RUNTIME IMPLEMENTATION NOT STARTED.** The existing port and persistence projection are understood, the implementation shape and test plan are documented, and the hard gates are explicit. The password-policy approval, pilot host profile and dependency strategy remain prerequisites. No production behavior or persisted data has been changed.
