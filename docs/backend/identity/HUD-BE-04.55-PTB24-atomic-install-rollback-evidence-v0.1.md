# HUD-BE-04.55 — PTB-24 Atomic Install/Rollback Evidence

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / Gate B |
| Version | 0.1 |
| Status | IMPLEMENTED TEST; CI VALIDATION PENDING |
| Requirement | PTB-24 |
| Test | `test_ptb24_atomic_install_failure_rolls_back_function_acl_and_grant` |
| Environment | Disposable PostgreSQL 18.7 fixture only |

## 1. Change

Added a PostgreSQL integration test to
`tests/integration/test_unified_identity_bootstrap_rbac_postgres.py`.
The test uses the disposable identity fixture and a direct administrator
connection restricted by the existing local-host and database allowlists.

It executes the candidate installation sequence in one transaction:

1. Create a fixed-purpose `SECURITY DEFINER` function with a fixed safe
   `search_path`.
2. Assign the dedicated `NOLOGIN` context-function owner.
3. Revoke all function privileges from `PUBLIC`.
4. Grant `EXECUTE` only to `hudoorak_app`.

A deliberately invalid role grant is then injected after those statements.
The test expects PostgreSQL to abort the transaction and verifies that
`to_regprocedure()` returns NULL: no partially installed function remains.

A positive control reruns the same ordered installation statements without
the injected failure, then verifies the owner, the intended application
`EXECUTE` grant, and absence of `PUBLIC EXECUTE`. The probe function is
dropped in a `finally` block.

## 2. Evidence interpretation

This test is designed to establish PostgreSQL transactional DDL/ACL rollback
for the candidate installation ordering. It is not evidence that a production
migration or deployment runner currently exists, and it does not authorize
production DDL, grants, role changes, or schema changes.

The test uses a synthetic probe function rather than extracting and executing
the complete bootstrap DDL as a deployable installer. A production migration
must still preserve the same single-transaction create/owner/revoke/grant
sequence and must be tested through its actual deployment entry point.

## 3. Gate disposition

PTB-24 now has an executable synthetic fault-injection test. Its disposition
may be recorded as `PASS_SYNTHETIC` only after the PostgreSQL 18.7 CI run for
this branch succeeds. Until then, the test implementation is present but
validation is pending.

Gate B remains OPEN / BLOCKED. No production identity schema, migration,
application role, GRANT/REVOKE, RLS policy, or `hudoorak_dev` database was
changed by this work.
