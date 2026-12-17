# HUD-BE-04.48 review note — Argon2id parallelism floor

**Date:** 2026-12-17  
**Scope:** Static review correction on `feature/hudoorak-argon2id-password-hasher`  
**Status:** Implemented in the Draft PR branch; CI verification pending.

## Finding

The adapter and benchmark validator checked memory and time costs against the two documented OWASP minimum candidates, but still allowed a creation/benchmark profile with `parallelism > 1`. OWASP's documented minimum configurations specify `p=1`; the adapter's accepted creation profiles and the benchmark's advertised minimum candidates therefore did not fully match the reference.

## Correction

- New password hashes now require `parallelism=1` in `Argon2idPasswordHasherConfig`.
- The standalone benchmark rejects any candidate whose parallelism is not exactly `1`, so it cannot report a non-baseline `p` value as one of the documented minimum candidates.
- Verification continues to accept previously stored Argon2id hashes up to the independently configured verification ceiling (`max_verify_parallelism`), subject to memory/time/hash-length bounds. Tests confirm a legacy synthetic `p=2` hash verifies and is marked for rehash to the current configured profile.
- No production cost profile is selected; the Al-Arda host benchmark remains blocked on the recorded host-resource and approval gates.

## Verification

The focused regression coverage adds:
- rejection of new-hash configuration with `p=2`;
- acceptance for verification, followed by `needs_rehash=True`, of a synthetic legacy `p=2` hash;
- rejection of a benchmark candidate with `p=2`.

CI results will be recorded against the resulting branch commit after the workflow runs complete. This note does not claim a pilot benchmark, policy approval, runtime integration, or production activation.

## Reference

OWASP Password Storage Cheat Sheet — Argon2id minimum configurations specify `p=1`:  
https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
