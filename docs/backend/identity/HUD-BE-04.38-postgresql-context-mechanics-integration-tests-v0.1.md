# HUD-BE-04.38 — PostgreSQL Tenant Context Mechanics Integration Tests

| Field | Value |
|---|---|
| Version | 0.1 |
| Date | 2026-12-15 |
| Status | LOW-LEVEL POSTGRESQL INTEGRATION TESTS IMPLEMENTED; APPLICATION INTEGRATION NOT YET POSSIBLE |
| Parent | HUD-BE-04.37 |
| Scope | PostgreSQL transaction-local custom settings, rollback/savepoint behavior, connection pooling and direct app login |

## 1. Why this is the first integration-test slice

The Test-only Contracts & Fakes layer passed locally (49 identity tests + 8 test-catalog integrity tests) and in CI. The identity module currently contains framework-free domain value objects and Protocols only. It has no production SessionStore, Membership resolver, Authorization provider, SQLAlchemy UnitOfWork, tenant-context middleware, or identity API routes.

Therefore a genuine end-to-end identity integration test cannot yet exercise an application implementation that does not exist. This first integration slice tests the PostgreSQL/SQLAlchemy mechanics that a future UnitOfWork must use, without pretending that it verifies the future adapter.

## 2. What this slice executes

The suite connects as a direct hudoorak_app LOGIN, not as postgres followed by SET ROLE. It refuses:
- non-PostgreSQL URLs;
- hosts other than localhost, 127.0.0.1 or ::1;
- database names other than hudoorak_test and hudoorak_migration_test;
- any login except hudoorak_app;
- PostgreSQL roles with SUPERUSER, CREATEDB, CREATEROLE, REPLICATION or BYPASSRLS.

The tests exercise:
1. Context values are visible only inside the transaction where set_config(..., true) is called.
2. Commit clears transaction-local context on the same physical backend.
3. Rollback clears transaction-local context.
4. Savepoint rollback restores the parent transaction context.
5. Two simultaneous pooled connections keep distinct synthetic tenant context values.
6. The direct app login can set arbitrary custom GUC values.

The final case is intentionally a threat-boundary demonstration, not a passing tenant-isolation control. A custom GUC is caller-settable by the shared app database credential; it is not cryptographic proof of the authenticated Membership.

The suite performs only SELECT statements and transaction-local set_config calls. It does not create tables, insert rows, modify schema, or change database privileges.

## 3. What this slice does NOT prove

It does not test:
- a Hudoorak SQLAlchemy UnitOfWork adapter (not implemented);
- that FastAPI resolves the authenticated Session and selected Membership;
- that a request cannot forge trusted context;
- RLS row visibility or per-table permissions;
- application authorization decisions;
- API responses, CSRF, session CAS persistence or membership revocation;
- a production pool configuration.

Do not mark TCTX API, RLS, or full isolation contracts as passed based on these mechanics tests.

## 4. CI design

The dedicated workflow starts a disposable PostgreSQL 18.7 service. A postgres administrator connection provisions a test-only, non-privileged hudoorak_app LOGIN. All integration assertions connect separately using that direct app login. The admin connection is never used for application test queries.

## 5. Local execution

Set HUDOORAK_TENANT_CONTEXT_TEST_APP_DATABASE_URL to a URL for a direct hudoorak_app login on a local disposable database named hudoorak_test or hudoorak_migration_test, then run:

~~~powershell
& "C:\SmartAttendance-venv\Scripts\python.exe" -m unittest discover -s tests -p "test_tenant_context_postgres_mechanics.py" -t . -v
~~~

Never place a password directly in a committed file or command history. Clear the environment variable after the test run.

## 6. Next integration gate

Only after these low-level mechanics tests pass should the project implement and test the actual SQLAlchemy UnitOfWork context binder and trusted Membership bootstrap/resolver. Those tests must use the production adapter, a direct app login, and a disposable database. API integration remains blocked until the Session/Membership/Authorization use cases and their approved HTTP contracts exist. No RLS or GRANT change is authorized by this test slice.


## 7. Initial CI execution evidence

The dedicated workflow passed on PostgreSQL 18.7 using a direct, non-privileged hudoorak_app LOGIN:
- push run #5 passed;
- pull-request run #6 passed;
- all six mechanics integration tests passed with no skips;
- the test role was confirmed non-superuser, non-createdb, non-createrole, non-replication and NOBYPASSRLS;
- transaction commit, rollback, savepoint rollback and concurrent pool separation checks passed;
- the arbitrary custom-GUC test passed as a documented residual-risk demonstration, not as tenant isolation.

The corresponding workflow is Tenant Context PostgreSQL Mechanics. This proves the tested PostgreSQL 18.7/SQLAlchemy mechanics in CI only. The local Windows run remains pending. It does not prove a Hudoorak application UnitOfWork, Membership resolver, API authorization or RLS isolation.


## 8. Local Windows verification

On 2026-12-15, the project owner ran the exact suite locally on Windows 11 / Python 3.13.17 against the existing local PostgreSQL 18.7 database `hudoorak_migration_test`, using a direct `hudoorak_app` login. The password was supplied through a hidden PowerShell SecureString prompt and the environment URL was cleared in a `finally` block.

Result:
- 6 tests run;
- 6 passed;
- 0 failures;
- 0 errors;
- 0 skipped;
- elapsed time 0.587 seconds.

The six test names were:
- `test_direct_app_login_can_set_arbitrary_custom_guc`;
- `test_login_is_direct_hudoorak_app_and_not_privileged`;
- `test_rollback_clears_transaction_local_context`;
- `test_savepoint_rollback_restores_outer_transaction_context`;
- `test_transaction_local_context_is_visible_then_cleared_after_commit_on_same_backend`;
- `test_two_pooled_connections_do_not_share_transaction_local_context`.

The custom-GUC case is a passing threat-demonstration test: it confirms that a shared app credential can set arbitrary custom settings. It is not evidence of secure tenant-context provenance or tenant isolation.

This local result, together with CI push run #5/#7 and pull-request run #6/#8, closes verification of the PostgreSQL transaction-context mechanics test slice. It does not close application UnitOfWork, Membership bootstrap, API authorization, RLS or full tenant-isolation work.
