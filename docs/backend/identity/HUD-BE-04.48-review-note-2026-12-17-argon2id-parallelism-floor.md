# HUD-BE-04.48 review note — Argon2id parallelism floor

**Date:** 2026-12-17  
**Scope:** Static review correction on `feature/hudoorak-argon2id-password-hasher`  
**Status:** Implemented, reviewed and CI-verified in the Draft PR branch; no pilot benchmark or production activation.

## Finding

The adapter and benchmark validator checked memory and time costs against the two documented OWASP minimum candidates, but still allowed a creation/benchmark profile with `parallelism > 1`. OWASP's documented minimum configurations specify `p=1`; the adapter's accepted creation profiles and the benchmark's advertised minimum candidates therefore did not fully match the reference.

## Correction

- New password hashes now require `parallelism=1` in `Argon2idPasswordHasherConfig`.
- The standalone benchmark rejects any candidate whose parallelism is not exactly `1`, so it cannot report a non-baseline `p` value as one of the documented minimum candidates.
- Verification continues to accept previously stored Argon2id hashes up to the independently configured verification ceiling (`max_verify_parallelism`), subject to memory/time/hash-length bounds. Tests confirm a legacy synthetic `p=2` hash verifies and is marked for rehash to the current configured profile.
- No production cost profile is selected; the Al-Arda host benchmark remains blocked on the recorded host-resource and approval gates.

## Additional review finding — cgroup memory headroom

A second review found that the benchmark preflight compared the Argon2 working-set estimate only with the cgroup memory limit. This could incorrectly allow a run when other processes already consumed much of that limit.

The harness now uses the cgroup-v2 preflight snapshot to check:

`memory.current + (memory_cost_kib × concurrency × 1024) <= memory.max`

When a finite cgroup memory limit exists but current usage cannot be read, the harness fails closed. A new test set verifies an over-limit projection is rejected, a workload within remaining headroom is accepted, unknown current usage is rejected, and an unlimited cgroup limit remains supported.

This is a preflight snapshot, not a memory reservation. It cannot prevent another process from consuming memory after the check; pilot benchmarking still requires an operator-approved resource budget and representative workload.

## Verification

The review added:
- rejection of new-hash configuration with `p=2`;
- acceptance for verification, followed by `needs_rehash=True`, of a synthetic legacy `p=2` hash;
- rejection of a benchmark candidate with `p=2`;
- rejection of excessive PHC time/parallelism values and malformed Base64 before Argon2 verification;
- verification-side capacity saturation and permit-release coverage;
- cgroup current-memory headroom checks.

Final relevant CI evidence:

| Workflow | Run | Tested revision | Result |
|---|---:|---|---|
| Identity Contract and Foundation Tests | [#50128171056](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50128171056) | `1dfa2b2a390205757a57ada0684dc162e013db9f` | SUCCESS — 119 tests, 7 skipped; includes 31 Argon2id adapter tests |
| Identity Request Context API Tests | [#50128171129](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50128171129) | `1dfa2b2a390205757a57ada0684dc162e013db9f` | SUCCESS |
| Backend Attendance Tests | [#50128356209](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50128356209) | `5b5486b4176413e6a0feee25dc9424d420ca8c83` | SUCCESS — 240 tests, 6 skipped, 4 expected failures |
| Argon2id Benchmark Harness Tests | [#50128355999](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50128355999) | `5b5486b4176413e6a0feee25dc9424d420ca8c83` | SUCCESS — 12 tests |

All newly introduced adapter and benchmark regression tests passed. Earlier intermediate workflow runs cancelled by subsequent pushes are not counted as verification; the successful runs above are the evidence recorded for the final tested code state.

This note does not claim a pilot benchmark, policy approval, runtime integration, or production activation.

## Reference

OWASP Password Storage Cheat Sheet — Argon2id minimum configurations specify `p=1`:  
https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
