# HUD-DB-TISO-001 — Synthetic PostgreSQL Tenant-Isolation Probes

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Version | 0.1 |
| Status | EXECUTABLE TEST PROPOSAL / KNOWN SECURITY GAP — NOT PASSED |
| Target | PostgreSQL 18.x |
| Related | HUD-DB-02; HUD-BE-04.18 TISO-T01..TISO-T21; PR #7 |

## 1. Purpose

This work adds disposable synthetic data and database integration probes before any further GRANT, REVOKE or RLS migration is proposed.

The tests connect to PostgreSQL twice:
- a separate administrative login creates and removes uniquely tagged fixture rows;
- the application connection authenticates directly as `hudoorak_app`.

The test suite does not use `SET ROLE hudoorak_app`. It verifies `session_user = current_user = hudoorak_app` and checks that this login is not SUPERUSER or BYPASSRLS.

## 2. Synthetic fixture

Every run creates rows with a random run marker:

| Entity | Fixture size | Relationship |
|---|---:|---|
| Organization A | 1 | Parent of Branch A1 and A2 |
| Organization B | 1 | Parent of Branch B1 and B2 |
| Branches | 4 | Two per Organization |
| Students | 4 | One in each Branch |
| Branch audit events | 4 | One per Branch |
| Branch retention holds | 4 | One per Branch |

No real student, staff, contact, biometric or institutional record is used. The suite removes only rows carrying its unique marker, in dependency-safe order. If the process is interrupted, the marker prefix allows a controlled manual cleanup after verifying the exact run marker.

## 3. Database safety gates

Before inserting any fixture, the suite requires:
- both URLs target the same local PostgreSQL host, port and database;
- the database name is explicitly allowlisted in `HUDOORAK_TENANT_TEST_ALLOWED_DATABASES`;
- the default allowlist is only `hudoorak_migration_test,hudoorak_test`;
- the administrative login is a superuser for that disposable database;
- the app URL username is exactly `hudoorak_app`;
- the app login is non-superuser, non-createdb, non-createrole, non-replication and NOBYPASSRLS;
- the migration revision is exactly `20261214_perm01`.

The suite rejects remote hosts, unlisted database names, any non-app login, and an unexpected migration revision. It does not connect to `hudoorak_dev` or a production database.

## 4. Current test behavior

The suite intentionally separates a passing exposure baseline from assertions that describe the required future security behavior.

| Probe | Expected today | Meaning |
|---|---|---|
| Fixture topology | PASS | Confirms 2 Organizations, 4 Branches and 4 Students were created |
| Actual app identity | PASS | Confirms a real `hudoorak_app` login, not impersonation |
| Baseline row visibility | PASS | Confirms the current app can see all marked tenant fixtures; this is evidence of exposure, not a security pass |
| No-context default deny | XFAIL | The app should see no protected tenant fixtures without trusted context; current policies do not provide this |
| Organization boundary | XFAIL | Organization A context should not expose Organization B or its Branches/Students |
| Branch boundary | XFAIL | Branch A1 context should not expose sibling Branch A2 or either Branch under Organization B |
| Audit/hold branch boundary | XFAIL | Existing BRANCH-only RLS must also filter by the selected Organization and Branch; current policies do not |
| Student/Branch consistency | XFAIL | A Student owned by Organization A must not reference a Branch owned by Organization B |

`expectedFailure` is used only for the known open assertions so CI can run the probes without changing database policies. An **unexpected success** means the particular assertion now passes and the marker should be removed after review. The passing baseline probe should then be changed to verify the fixed behavior; do not leave it asserting exposure after isolation is implemented.

These probes are a subset of the broader TISO-T01..TISO-T21 obligation list. They do not close that full test family.

## 5. Candidate context used by the probes

For diagnostic comparison only, the tests set transaction-local `app.organization_id` and `app.branch_id` values named by HUD-DB-02. They do not claim that production middleware establishes those values, that a Membership was authenticated, or that a custom PostgreSQL GUC is protected against arbitrary SQL executed with the shared app credential.

The test uses a transaction-local setting so it is discarded when the transaction commits or rolls back. A future implementation still needs tests for:
- User and Membership authentication/ownership/state validation before context establishment;
- institution and branch scope derivation from persisted Membership relationships;
- connection-pool reuse across tenant A, tenant B, rollback, exception and no-context requests;
- attempts to submit forged Organization/Branch identifiers from the browser;
- SQL-injection and compromised-runtime-credential threat boundaries;
- SELECT, INSERT, UPDATE and DELETE denial/allowance for each table family;
- audit and retention scope, and privileged platform paths.

## 6. Running locally

Use the local disposable database only, after applying the migrations on the test branch. The app URL must use the existing `hudoorak_app` login and its password; do not paste credentials into source control or chat.

Set these variables in the local PowerShell session:

- `HUDOORAK_TEST_ADMIN_DATABASE_URL`: PostgreSQL administrator URL for `hudoorak_migration_test`.
- `HUDOORAK_TEST_APP_DATABASE_URL`: direct login URL for `hudoorak_app` on the same database.
- `HUDOORAK_TENANT_TEST_ALLOWED_DATABASES`: `hudoorak_migration_test`.

Then run:

```powershell
Set-Location D:\SmartAttendance
& "C:\SmartAttendance-venv\Scripts\python.exe" -m unittest tests.test_tenant_isolation_postgres -v
```

Remove the three environment variables after the run. The two URLs must target the same local database. The suite will refuse an unapproved target.

## 7. Changes deliberately not made

This test-only branch does not:
- change any PostgreSQL role, password, GRANT or REVOKE in the user's local database;
- create, enable, force, alter or drop an RLS policy;
- add an ORM model, production endpoint, tenant middleware or Membership authorization;
- run migrations against `hudoorak_dev`;
- treat candidate GUC values as trusted authorization;
- claim that tenant isolation has passed.

## 8. Exit criteria

Do not propose the final RLS migration until:
1. the current exposure baseline is reproduced under the real app login;
2. the security owner approves the canonical request-context and Membership contract;
3. all required no-context, cross-organization, cross-branch, audit/hold, write, pool-reuse and privilege-escalation tests pass under `hudoorak_app`;
4. relational tenant constraints reject cross-organization Branch references;
5. the app can access only rows that the authenticated User's revalidated Membership and permission scope authorize;
6. the test suite is rerun on the exact migration head and CI evidence is attached.

**Current conclusion: tenant isolation is not established. Keep RG-04 BLOCKED and leave all database privileges and policies unchanged.**


## 9. GitHub Actions verification — 2026-12-15

The current test branch head was checked by the Backend Attendance Tests workflow:
- Push run #129: completed successfully.
- Pull-request run #130: completed successfully.
- Both runs executed the full test discovery suite: 102 tests total.
- The tenant probe baseline, synthetic fixture topology and direct `hudoorak_app` login checks passed.
- Four known-gap assertions were reported as expected failures: no-context default deny, Organization boundary, Branch/audit/hold boundary, and Student/Branch organization consistency.
- Alembic upgrade and ORM metadata check completed successfully in both workflow runs.

This is successful execution of the diagnostic test suite, **not** proof that tenant isolation passes. Four expected failures are explicit remaining security gaps. No RLS or GRANT change was applied by these runs; CI used its disposable `hudoorak_test` service database only.


## 10. Local Windows PostgreSQL verification — 2026-12-15

The user executed the same probe suite locally against the allowlisted disposable database `hudoorak_migration_test`, using the separate PostgreSQL administrator URL for fixture setup/cleanup and a direct `hudoorak_app` login for visibility checks.

Observed result:

```text
Ran 7 tests in 0.553s
OK (expected failures=4)
Tenant isolation test exit code: 0
```

Passed:
- the baseline exposure probe;
- direct non-privileged `hudoorak_app` login identity;
- synthetic fixture topology: 2 Organizations and 4 Branches (with 4 Students and 4 branch audit/hold fixtures created for the suite).

Expected failures:
- no-context default deny;
- Organization boundary;
- Branch/audit/hold boundary;
- Student/Branch same-Organization integrity.

The run exited with code 0 because these four known gaps are deliberately marked `expectedFailure`. This is **not** a tenant-isolation pass. It reproduces the CI finding on the user's local PostgreSQL 18.7 test database. No GRANT, REVOKE, role, RLS policy or migration was changed. The user's `hudoorak_dev` database remains out of scope.

The test's `finally` block removed the three connection/allowlist environment variables. Fixture cleanup is registered to run before disposing the administrative engine. The console output does not separately report cleanup row counts, so cleanup completion is supported by normal test teardown but not independently counted in this run.
