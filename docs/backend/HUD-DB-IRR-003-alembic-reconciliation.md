# HUD-DB-IRR-003 — Alembic Reconciliation

**Status:** CLOSED — selective restoration and CI verification passed.  
**Target branch:** `feature/hudoorak-membership-resolver-fastapi-boundary`  
**Source reference:** `feature/hudoorak-tenant-isolation-probes` (files only; no branch merge or cherry-pick).

## Decision

Restore the PostgreSQL scope-aware audit/retention and runtime-privilege migration pair onto the identity request-context work branch, preserving the original Alembic revision identifiers and parent chain. Do not merge the diverged feature branches.

## Canonical revision chain

```text
195917a1974c
 -> e24deb8c7079
 -> 20261211_gate01
 -> 20261212_dev01
 -> 20261212_man01
 -> 20261212_cor01
 -> 20261212_ret01
 -> 20261214_scope01
 -> 20261214_perm01
```

- `20261214_scope01` revises `20261212_ret01`.
- `20261214_perm01` revises `20261214_scope01`.
- The disposable PostgreSQL migration-test database was previously verified at `20261214_perm01`; this reconciliation does not run or stamp migrations against it.

## Restored dependencies

- PostgreSQL-only migration scripts for scope-aware audit/retention and runtime least-privilege grants/RLS.
- ORM models for `audit.audit_events` and `retention_holds` aligned with the migrated scope columns and constraints.
- Branch-scoped retention service filters, keeping organization/platform operations unavailable until their authorization contract exists.
- Alembic PostgreSQL transaction-local `SET LOCAL ROLE hudoorak_owner`, used by the restricted migrator.
- PostgreSQL integration tests for scopes, runtime privileges, and the previously accepted synthetic tenant-isolation probes.
- CI provisioning and execution using a disposable PostgreSQL service and restricted app/migrator logins with per-run generated credentials. The workflow runs on pushes to this target branch.

## Role prerequisite

The local read-only role check confirmed:
- `hudoorak_migrator` is LOGIN, NOINHERIT, non-superuser and has no database/role creation attributes.
- `hudoorak_owner` is NOLOGIN and non-superuser.
- `pg_has_role('hudoorak_migrator', 'hudoorak_owner', 'SET') = true`.
- Membership has `set_option = true`, `inherit_option = false`.

This confirms the intended transaction-local role switch is available. It does not grant new privileges or alter role membership.

## Security boundary

The BRANCH-only RLS policies on audit and retention rows are scope guards, not complete tenant isolation. The accepted tenant probes continue to report four expected security gaps. Do not describe tenant isolation as implemented or production-ready based on these migrations.

## Non-actions

No merge, cherry-pick, force-push, local branch switch, database migration, role/grant change, RLS mutation, password change, ORM identity implementation, or identity persistence migration was performed by this reconciliation commit.


## Final verification evidence

The reconciled branch head `df073bb2f4fed0aa785e8904b77d8b0b5e4f1389` passed the following GitHub Actions checks:

- Backend Attendance Tests push run #139 — passed.
- Backend Attendance Tests pull-request run #140 — passed.
- Tenant Context PostgreSQL Mechanics pull-request run #44 — passed.
- Identity Contract and Foundation Tests pull-request run #198 — passed.
- Identity Request Context API Tests pull-request run #17 — passed.

The Backend Attendance workflow applied the reconciled Alembic chain using the restricted migrator, then passed `alembic check` and its PostgreSQL integration test suite. The role switch to `hudoorak_owner` was exercised by the workflow. No production or local migration-test database was modified by this reconciliation action.

**Closure boundary:** Alembic reconciliation is closed for the reviewed branch and CI configuration. The four accepted tenant-isolation security gaps remain open; these passing workflows do not establish complete tenant isolation.
