# HUD-BE-04.48 — Argon2id Adapter Readiness and Benchmark Plan

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / Authentication |
| Version | 0.1 |
| Status | ARGON2ID INFRASTRUCTURE ADAPTER IMPLEMENTED — RUNTIME WIRING HELD |
| Branch | feature/hudoorak-argon2id-password-hasher |
| Date | 2026-12-17 |
| Depends on | AUTH-OPEN-06 / Issue #33; pilot deployment resource profile |
| Existing contract | PasswordHasherPort in backend/modules/identity/ports/contracts.py |

## 1. Purpose and current boundary

This document records the design, executable benchmark utility, and first infrastructure adapter implementation for HUD-BE-04.48. It preserves the existing identity contract and deliberately separates code implementation from production parameter selection and application activation.

**The Argon2id infrastructure adapter, component dependency declaration and focused tests are now present. The adapter is not instantiated by the FastAPI runtime, and no production configuration, login route, password-policy validation or production setting is active.** Application wiring and parameter selection remain gated on formal SRS/Product + Security approval and the actual pilot host/container resource envelope.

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
| Unit tests | Identity foundation, repository-contract and SQLAlchemy model test suites exist; 21 focused Argon2id adapter tests now exist in `tests/identity/test_argon2id_password_hasher.py`. | The adapter-specific tests execute in the identity CI workflow; they do not constitute login/MFA/production coverage. |
| Dependency configuration | No application-level root `requirements.txt`, `pyproject.toml`, Pipfile or lockfile was found. A separate `requirements-argon2-benchmark.txt` now pins `argon2-cffi` for the standalone benchmark tool only. | The benchmark utility is isolated from application runtime dependencies; full application dependency management remains open. |

## 3. Proposed adapter design

Implement a synchronous infrastructure adapter named `Argon2idPasswordHasher` (final module path to be confirmed against existing infrastructure conventions) that implements the existing `PasswordHasherPort`. Runtime implementation remains held; the benchmark tool created in this work is not that adapter.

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

The current repository does not have an application-level root runtime dependency manifest or lockfile. The benchmark harness has its own isolated developer/operations dependency file, and `requirements-identity-hasher.txt` pins the new adapter's dependency for component CI. Neither file is a complete FastAPI runtime dependency manifest. Before application wiring:

1. Confirm the intended packaging/deployment mechanism for backend runtime dependencies.
2. Add the selected Argon2 implementation through that mechanism, with a deliberate version range or pin and a reproducible CI installation.
3. Ensure production images and CI install the same supported library family.
4. Do not add a one-off install command to a single workflow while leaving deployed runtime dependency installation undefined.

`argon2-cffi==25.1.0` is now pinned only for the standalone benchmark harness. The upstream release documents support for Python 3.13 and 3.14. This does not approve that version for production runtime use: runtime dependency strategy, compatibility review and deployment packaging remain open. The benchmark report records the resolved `argon2-cffi-bindings` and `cffi` versions so measured results can be reproduced and compared.

## 5. Benchmark plan — pilot host only

The accepted deployment target is already defined by ADR-HUD-002-003: on-premises Al-Arda campus, Ubuntu Server 26.04.1 LTS amd64, Docker Engine/Compose v2, one FastAPI process and one separate private AI-inference process on the same host, CPU-first. Exact physical CPU/RAM, container memory/CPU limits and co-located workload reservations were deliberately deferred to procurement and representative load testing. The benchmark must therefore run on the selected campus server and inside the planned API container limits—not on the developer laptop by assumption.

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
| G2 — Pilot resource profile | Accepted target is Al-Arda on-premises Ubuntu 26.04.1 / Docker Compose; exact host CPU/RAM, API container limits, worker count and workload reservations still required | PARTIAL — deployment architecture known; hardware/resource envelope pending |
| G3 — Runtime dependency strategy | Application runtime/test dependency installation mechanism decided and reproducible | OPEN — no application-level manifest/lockfile; benchmark-only requirements file is not a runtime package strategy |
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


## 11. Executable benchmark harness — implemented, not yet run on the pilot host

A standalone tool now exists at `tools/argon2id_benchmark.py`, with six focused tests under `tools/tests/` and a dedicated GitHub Actions workflow.

Harness controls:
- It uses synthetic random secrets only; it accepts no real user password and never prints or persists a hash or plaintext secret.
- The operator must supply an environment label, Argon2 parameters, concurrency, sample count and an explicit memory budget, and must pass `--acknowledge-resource-use`.
- It rejects profiles below the two minimum candidates documented in HUD-BE-04.24: 19 MiB / 2 passes / 1 lane, or 46 MiB / 1 pass / 1 lane. A lower-memory profile requires a separately reviewed exception.
- It checks the estimate `memory_cost × concurrency` against the operator-supplied budget before starting expensive work.
- It records p50/p95/p99 hash and verify latency, throughput, Python/platform/CPU information, cgroup-v2 CPU/memory observations, process peak RSS, and resolved Argon2/CFFI package versions.
- JSON output is created with exclusive file creation; an existing report file is never overwritten.
- The report states that the environment label is operator-supplied and does not constitute hardware attestation.

The only dependency added is in `requirements-argon2-benchmark.txt`; it is a developer/operations tool dependency and is **not** installed by the FastAPI runtime or added to a production image.

### 11.1 Local functional verification

The harness was exercised in a non-pilot engineering container with `argon2-cffi 25.1.0`:
- 6/6 helper tests passed.
- One synthetic Argon2id hash and verification smoke test passed using 19,456 KiB / 2 passes / 1 lane.
- The smoke test is only functional evidence; its latency and resources are not used to select pilot parameters.

### 11.2 How to run after pilot resource approval

Install the standalone tool dependency in the approved benchmark environment:

```bash
python -m pip install -r requirements-argon2-benchmark.txt
```

Then run the harness with resource values explicitly approved for the selected API container:

```bash
python tools/argon2id_benchmark.py \
  --environment-label "Al-Arda pilot API container" \
  --memory-cost-kib 19456 --time-cost 2 --parallelism 1 \
  --concurrency <approved-concurrency> \
  --samples 20 --warmups 2 \
  --memory-budget-mib <approved-memory-budget> \
  --acknowledge-resource-use \
  --output argon2id-pilot-benchmark.json
```

The angle-bracket values are placeholders, not approved settings. Do not run the benchmark on the live production service or against real credentials. Run it in a controlled pilot/staging deployment with representative non-production application and AI load.
 
## 12. Newly verified pilot deployment boundary

The earlier implementation-readiness inventory had described the pilot host as unidentified. Reviewing the accepted runtime ADR corrects that wording: the hosting architecture and host OS are accepted; only the physical server/resource profile remains deferred.

- Site and model: Al-Arda on-premises, single active campus host with a cold spare.
- OS/architecture: Ubuntu Server 26.04.1 LTS, amd64.
- Orchestration: Docker Engine and Docker Compose v2; no Kubernetes for the first pilot.
- API/AI: one FastAPI process and one separate private AI-inference process/container, on the same host.
- Initial inference mode: CPU-first.
- Still required for this work: actual server CPU model, physical RAM, Docker CPU/memory limits, baseline RAM reservations, camera/AI concurrent workload, and approved peak password-operation workload.

These are distinct facts: **the deployment target is known; its procured/allocated hardware capacity is not yet established.**

## 13. Updated verdict

**BENCHMARK HARNESS AND ARGON2ID INFRASTRUCTURE ADAPTER IMPLEMENTED; APPLICATION RUNTIME WIRING AND PRODUCTION PARAMETER SELECTION REMAIN BLOCKED.** The adapter uses explicit injected configuration, bounded verification parsing and per-process concurrency control. Its implementation does not set any production cost profile or enforce the pending password-length policy. The component dependency is pinned for CI only; deployment packaging remains open. Formal AUTH-OPEN-06/SRS/Security approval and actual campus host/container resource limits are still required before runtime activation.


## 14. CI verification — 2026-12-17

The benchmark tooling commit `e90e6675e1ae7f1c68ce2134fb1d62bcfb36beba` passed all three workflows triggered on that exact commit:

| Workflow | Run | Result | Scope |
|---|---:|---|---|
| Argon2id Benchmark Harness Tests | [50120721482](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50120721482) | SUCCESS | Installs benchmark-only dependency, compiles tools, runs the six benchmark harness tests |
| Identity Contract and Foundation Tests | [50120721229](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50120721229) | SUCCESS | Identity contract/OpenAPI/foundation tests and tenant-context catalog validation |
| Backend Attendance Tests | [50120721325](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50120721325) | SUCCESS | Existing backend/PostgreSQL suite, migrations, schema parity and disposable downgrade/re-upgrade |

This CI result proves that the new benchmark harness and the existing regression suites pass in GitHub's CI environment. It does not constitute a performance benchmark on the Al-Arda pilot host, and it does not select production Argon2 parameters.


## 15. Infrastructure adapter implementation and CI verification — 2026-12-17

The first infrastructure implementation now exists at `backend/modules/identity/infrastructure/argon2_password_hasher.py` as `Argon2idPasswordHasher`, implementing the existing `PasswordHasherPort`. It is intentionally not wired into the FastAPI runtime or any login/password route.

### 15.1 Implemented controls

- Uses `argon2-cffi==25.1.0`, Argon2id type and the library's standard encoded PHC representation.
- The frozen `Argon2idPasswordHasherConfig` requires explicit hash costs, salt/hash sizes, encoded-hash verification ceilings, per-process operation limit, aggregate memory budget, bounded capacity wait, a profile identifier and a configuration version. No production configuration loader or fallback defaults exist. The adapter uses the library's supported Argon2 version 19 and Argon2id type; variant/version are not caller-selectable.
- New hash creation rejects configured costs below the OWASP minimum candidate (19 MiB / 2 passes). That is a construction floor, not a chosen production profile.
- Verification first checks the encoded PHC structure and Argon2id/version marker, then bounds memory, time, parallelism, salt/hash sizes and encoded length before invoking the Argon2 library. Verification memory budget accounts for the maximum accepted stored-hash cost multiplied by concurrent operations.
- The adapter uses a per-instance bounded semaphore for hash and verify, fails closed on exhausted capacity, releases permits on exceptions, and must be instantiated once per worker process when runtime wiring is eventually approved.
- `needs_rehash` uses the configured hasher's parameter comparison after the encoded hash has passed the bounded inspection.
- Password input is not trimmed, normalized, case-folded or truncated inside the hasher. NFC, minimum length, maximum request size, blocklist and other product policy remain separate application-boundary concerns.
- It contains no database calls and must be invoked outside a database Unit of Work. No pepper or external secret is introduced.

### 15.2 Test coverage

The dedicated suite `tests/identity/test_argon2id_password_hasher.py` contains 23 tests covering:
- immutable/validated configuration and explicit resource bounds;
- port compatibility, Argon2id PHC output, random salts and exact-input verification;
- wrong-password behavior, malformed hash rejection and oversized stored-hash parameter rejection before expensive verification;
- legacy lower-cost Argon2id rehash behavior and rejection of non-Argon2id encodings;
- hash secrecy in repr, Unicode non-normalization, bounded concurrency and safe exception wrapping.

CI evidence for the adapter source/tests on commit `1212e7ebacfd1b9a0126265af3a89fb0c8b4fb4f`, with later benchmark-tool hardening on `d3eb91f06d9348a963eb692418540ec9a43380ef`:

| Workflow | Run | Result |
|---|---:|---|
| Identity Contract and Foundation Tests | [50123945763](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50123945763) | SUCCESS — 111 tests, 7 skipped; includes all 23 adapter tests |
| Identity Request Context API Tests | [50123945818](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50123945818) | SUCCESS |
| Backend Attendance Tests | [50124048678](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50124048678) | SUCCESS — existing PostgreSQL/migration regression job |
| Argon2id Benchmark Harness Tests | [50124048604](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50124048604) | SUCCESS — 8 benchmark harness tests |

### 15.3 Deliberately not implemented

- No FastAPI runtime factory imports or instantiates the adapter.
- No environment-variable-to-production-config mapping is created.
- No password enrollment/change/login route or credential lifecycle is exposed.
- No 15-character policy validator or NFC normalization layer is activated; formal SRS/Product + Security approval is still pending in Issue #33.
- No Al-Arda pilot benchmark has been run. CI tests prove correctness of the adapter contracts, not performance suitability of the physical campus host.
- No persistent DB, migration, user credential, role, production image or production secret was changed.

**Current work item state:** infrastructure adapter implemented and CI-verified; deployment wiring and production parameter selection remain BLOCKED.


## 16. Benchmark-harness resource-bound hardening — 2026-12-17

The standalone benchmark tool was hardened after review:
- Maximum accepted parallelism is bounded at 16.
- Memory cost is bounded at 1 GiB per operation.
- Memory must be at least 8 KiB per lane.
- The harness rejects an estimated Argon2 working-set larger than a detected cgroup-v2 memory limit before starting operations.
- Tests now cover the parallelism and per-operation memory hard ceilings.

The benchmark harness workflow was enabled on the dedicated adapter branch. Its final run [#50124048604](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50124048604) passed all 8 tests. The backend regression run [#50124048678](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50124048678) also passed on the corresponding branch head.

The benchmark still requires an operator-supplied explicit memory budget and acknowledgement. It has not been run on the Al-Arda pilot host, and does not select production parameters.


## 17. Configuration review corrections and latest CI verification — 2026-12-17

A focused review of the new adapter identified two configuration edge cases and corrected them on the PR branch:

1. **Encoded-hash length consistency:** the configuration now computes the minimum PHC string length required by its selected Argon2id parameters, salt length and hash length. Construction fails when `max_encoded_hash_length` is too small to accept a hash the adapter itself would create. This prevents a misconfiguration that could create password hashes which the same adapter would immediately reject during verification.
2. **OWASP candidate consistency:** new-hash configuration accepts either of the two documented OWASP minimum candidates used by the project benchmark plan: 19 MiB / 2 passes / 1 lane, or 46 MiB / 1 pass / 1 lane. A profile below both candidates is rejected. Neither candidate is thereby selected as a production profile.

Two focused tests were added for these cases. The identity adapter suite now contains **25 tests**.

### 17.1 Final CI evidence on commit `347ae3a6598b87c5789115bd44d1db886972ac81`

| Workflow | Run | Result |
|---|---:|---|
| Identity Contract and Foundation Tests | [50125621726](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50125621726) | SUCCESS — 113 tests, 7 skipped; all 25 Argon2id adapter tests passed |
| Identity Request Context API Tests | [50125621719](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50125621719) | SUCCESS |
| Backend Attendance Tests | [50125621735](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50125621735) | SUCCESS — existing backend/PostgreSQL migration and integration regression suite |

The separate benchmark-harness tests remain verified by run [50124048604](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50124048604) (8 tests); the benchmark tool itself was unchanged in the latest adapter-only commits.

**Updated implementation status:** adapter code and 25 focused tests are implemented and CI-verified in Draft PR #34. It remains uninstantiated by FastAPI, and no application login route, production cost profile, password policy, or production image is activated. No pilot-host performance benchmark has been run.
