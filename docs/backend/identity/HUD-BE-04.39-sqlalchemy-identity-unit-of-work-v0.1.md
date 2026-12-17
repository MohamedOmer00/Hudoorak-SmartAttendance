# HUD-BE-04.39 — SQLAlchemy Identity UnitOfWork and Tenant Context Binding

| Field | Value |
|---|---|
| Version | 0.1 |
| Date | 2026-12-15 |
| Status | IMPLEMENTED; CI PASSED; LOCAL WINDOWS VERIFICATION PENDING |
| Parent | HUD-BE-04.38 |
| Scope | SQLAlchemy Session/transaction lifecycle and PostgreSQL transaction-local identity context |

## 1. Objective

Implement the first production infrastructure adapter behind the accepted identity UnitOfWork port. The adapter binds one validated AuthorizationSubject to PostgreSQL transaction-local settings on the exact Connection enlisted by one SQLAlchemy Session.

## 2. Architecture

File: backend/modules/identity/infrastructure/sqlalchemy_uow.py

- Factory creates a fresh SQLAlchemy Session per unit of work.
- __enter__ starts one Session transaction and checks out/pins its Connection.
- bind_tenant_context revalidates the authenticated User, Session, selected Membership, active status, positive integer context version (minimum 1) and explicit scope shape.
- It writes seven PostgreSQL settings using parameterized set_config(name, value, true) calls on the pinned Connection:
  - app.user_id
  - app.session_id
  - app.membership_id
  - app.context_version
  - app.scope_type
  - app.organization_id
  - app.branch_id
- Session-backed repositories and the UoW's Connection share the same underlying transaction/physical PostgreSQL backend.
- A second context binding in the same UoW raises Conflict.
- Normal exit commits; exceptional exit rolls back; explicit rollback ends the transaction.
- Closing the Session returns the connection to the pool after transaction-local settings have been reset by PostgreSQL.

Optional Organization/Branch values are written as empty strings for scope kinds that do not carry them. PLATFORM is explicit; it is not inferred from null identifiers.

## 3. Trust boundary

The adapter validates the internal AuthorizationSubject shape. It assumes the subject was created by trusted application identity/session/membership resolution. It does not authenticate cookies, load Membership rows, query session revocation, check grants, or prove that the context version is still current.

PostgreSQL custom GUC values remain caller-settable by a shared database login. set_config(..., true) provides transaction-local lifetime and connection-pool cleanup; it is not cryptographic provenance and does not defend against arbitrary SQL execution with the shared application credential. Do not describe this adapter as complete tenant isolation or as an RLS authorization boundary.

Repositories for this transaction must use the UnitOfWork's Session. Creating an independent Engine connection inside the same request bypasses its tenant context and is prohibited by the architecture contract.

## 4. PostgreSQL integration tests

File: tests/integration/test_identity_sqlalchemy_uow_postgres.py

Ten integration cases cover:
1. Active selected Membership validation and proving that Session queries and the UoW Connection use the same PostgreSQL backend.
2. PLATFORM, ORGANIZATION and BRANCH scope mapping.
3. Invalid selected-Membership mismatch, inactive Membership and zero context-version rejection before GUC writes.
4. No context replacement within a transaction.
5. Transaction commit clears context on the physical connection returned to the pool.
6. Exception rollback clears context on the physical connection returned to the pool.
7. Explicit rollback closes the transaction.
8. Concurrent UoWs on a two-connection pool keep different User/Organization/Branch context.
9. Reusing a pooled backend for a new UoW begins with clean context.
10. A zero context version is rejected before any PostgreSQL GUC is written.

All tests use a direct non-privileged hudoorak_app LOGIN and only SELECT / transaction-local set_config calls. No tables, rows, grants, policies or migrations are changed.

## 5. What is not implemented

- Session persistence or atomic context-version compare-and-set.
- Trusted membership bootstrap/resolution from persistent records.
- Authorization permission/grant lookup.
- FastAPI dependencies/middleware/routes that construct the subject.
- Repository implementations for the identity module.
- RLS or grants.

The next application-integration gate must add a trusted Membership resolver and prove that it resolves current session state and active Membership within the protected operation before repositories run.

## 6. Verification status

CI and local Windows verification are pending at initial implementation. Do not close HUD-BE-04.39 until both have passed. The low-level mechanics suite from HUD-BE-04.38 remains independently verified.


## 7. CI verification evidence

Latest implementation branch head `ae744b93285a7c8d645fc31db36c766b1ee1a8f2` passed Tenant Context PostgreSQL Mechanics workflow run #20 on PostgreSQL 18.7 with a direct non-privileged `hudoorak_app` LOGIN.

All workflow steps passed:
- Python compilation for identity adapter and tests;
- 50 identity foundation and architecture tests;
- 8 tenant-context contract-catalog integrity tests;
- 6 PostgreSQL transaction-context mechanics tests;
- 9 SQLAlchemy Identity UnitOfWork PostgreSQL integration tests.

The nine UnitOfWork tests passed without skips or failures. They exercised selected-Membership revalidation, same backend connection for Session and context binding, explicit scope mapping, immutable one-time binding, commit/rollback cleanup on pooled connection reuse, explicit rollback, and concurrent tenant contexts.

This is CI verification only. The project owner's local Windows run against `hudoorak_migration_test` remains required before this increment can be closed.


## 8. Final PR verification

Tenant Context PostgreSQL Mechanics pull-request run #22 passed on PostgreSQL 18.7. It passed compilation, 50 identity foundation and architecture tests, 8 catalog integrity tests, 6 low-level context tests, and all 9 SQLAlchemy UnitOfWork integration tests. Identity Contract and Foundation push run #84 passed after scoping its discovery to tests/identity. An earlier run #83 had failed because broad unit discovery imported the PostgreSQL integration module without SQLAlchemy installed; the test-selection pattern was corrected and run #84 passed. Local Windows verification of this new adapter suite remains pending.


Final documentation-inclusive verification on branch head 5e931d503f48c96e0b3994f93d42ef9bd46db959 also passed: Tenant Context PostgreSQL Mechanics push run #24 completed successfully with 50 identity/architecture tests, 8 catalog tests, 6 context mechanics tests and 9 UnitOfWork integration tests; Identity Contract and Foundation push run #85 completed successfully. The matching PR workflow run #22 had already passed on the same implementation before this documentation-only commit.
