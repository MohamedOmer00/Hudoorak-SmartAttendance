# HUD-REM-001 — Implementation Readiness Review

**Status:** BLOCKED — schema and runtime contracts are not yet compatible  
**Review branch:** `feature/hudoorak-capability-runtime-rem001`  
**Review baseline:** `d9e784e0fe095948129fb9f8ae2c9227b2d78f36`  
**Scope:** Read-only inspection of the existing runtime-adapter branch and the Bootstrap proof carried by this branch. This document does not authorize production migrations, production grants/RLS changes, deployment, or merge to `main`.

## Executive finding

Do not connect the current SQLAlchemy Session runtime directly to the PostgreSQL Bootstrap fixture. They describe different physical schemas and different session lifecycles. A direct integration would either query tables that do not exist in the target schema or authenticate against a different session store from the one used by session issuance.

The SHA-256 digest algorithm is compatible at the byte-format level (32-byte digest), but the current session writer and the Bootstrap function do not read/write the same table and column.

## Evidence

### 1. Bootstrap fixture schema

The disposable proof fixture `tests/fixtures/unified_identity_bootstrap_rbac_postgres.sql` creates:

| Object | Fixture definition |
|---|---|
| User | `identity.users(user_id UUID, account_state, credential_version, ...)` |
| Membership | `identity.memberships(membership_id UUID, user_id, organization_id, scope_type, branch_id, membership_state, ...)` |
| Session | `identity.sessions(session_id UUID, user_id, session_secret_digest BYTEA, csrf_token_digest, credential_version, selected_context_kind, selected_membership_id, context_version, idle_expires_at, absolute_expires_at, revoked_at, ...)` |
| Organization | `tenant.organizations(organization_id, status)` |
| Branch | `tenant.branches(id, organization_id, status)` |

The Bootstrap function `identity.resolve_session_bootstrap(p_session_secret_digest BYTEA)` reads this schema and expects a 32-byte digest. It creates a private request capability bound to backend PID, transaction ID, and deployment generation. The fixture's current Membership context is branch-only.

### 2. Existing SQLAlchemy runtime schema (on `feature/hudoorak-session-runtime-adapters`)

The runtime-adapter branch contains `backend/modules/identity/infrastructure/sqlalchemy_models.py` and migration `migrations/versions/20261217_add_global_identity_tables.py`. They define a different schema:

| Object | SQLAlchemy/Alembic definition |
|---|---|
| User | `public.users(id UUID, status, password_hash, activated_at, closed_at, ...)` |
| Membership | `public.memberships(id UUID, user_id, organization_id, branch_id, status, started_at, ended_at, suspended_at, ...)` |
| Session | `public.identity_sessions(id UUID, user_id, credential_hash BYTEA, assurance_context, active_membership_id, context_version, status, created_at, expires_at, revoked_at, ...)` |
| Organization | Existing `public.organizations(id, ...)` |
| Branch | Existing `public.branches(id, organization_id, ...)` |

This is not a naming-only difference:
- `identity.sessions` is not `public.identity_sessions`.
- `session_secret_digest` is not `credential_hash`.
- The fixture uses `selected_context_kind`, `selected_membership_id`, idle/absolute expiry and credential version; the runtime model has a different set of fields and lifecycle rules.
- Fixture User state uses `account_state`; the ORM model uses `status`.
- Fixture Membership uses `membership_state` and explicit `scope_type`; the ORM model infers organization vs branch from nullable `branch_id`.
- Fixture Organization/Branch are in `tenant`; the ORM uses existing `public` tables.

Therefore, a successful SHA-256 digest comparison alone does not establish session-store compatibility.

### 3. Session issuance and digest

The runtime adapter's `issue_session_credential()` generates a high-entropy opaque credential and stores only `SHA-256(credential UTF-8 bytes)` as a 32-byte digest in `public.identity_sessions.credential_hash`.

The Bootstrap function accepts a 32-byte `BYTEA` digest. Its digest length is compatible with the runtime adapter, but no shared persistence path exists yet. Do not point Bootstrap at the current writer until both use the same authoritative session record and lifecycle fields.

### 4. Runtime composition is absent on the integration branch

The review branch is based on the Bootstrap proof commit. It does not currently contain the runtime adapter's `sqlalchemy_models.py`, `sqlalchemy_session_adapters.py`, `sqlalchemy_uow.py`, `api/runtime.py`, or the related Alembic identity migration. The separate runtime-adapter branch has these files, but its history is highly divergent; do not merge that branch wholesale.

On this review branch, `backend/main.py` constructs the FastAPI app and includes attendance routers, but does not construct or attach `app.state.identity_request_runtime`. The existing identity dependency expects that runtime object and returns 503 when it is absent.

### 5. Existing tests do not close this gap

The runtime-adapter branch has PostgreSQL tests for the public ORM schema and its session writer. The Bootstrap branch has separate disposable-fixture tests. Neither set proves that the actual FastAPI dependency, session issuer, Bootstrap function, capability context, and protected repository all use one authoritative schema and one SQLAlchemy Session/Connection/transaction.

The current API dependency tests use test/fake adapters. They do not prove the end-to-end PostgreSQL capability path.

### 6. Dependency version is not pinned

The API workflow installs `fastapi>=0.115,<1` and `SQLAlchemy>=2.0,<3`. No root `pyproject.toml` or root `requirements.txt` was found on the inspected runtime branch. This does not pin an exact FastAPI version or document the intended yield-dependency cleanup scope. Before relying on generator dependency lifecycle for transaction ownership, select and lock a tested FastAPI version and add an explicit lifecycle test.

## Required decisions before implementation

1. **Choose one authoritative identity persistence contract.** Either:
   - revise the disposable Bootstrap proof so its tables/columns map exactly to the already reviewed public SQLAlchemy/Alembic identity schema, or
   - introduce a separately reviewed production identity schema and matching ORM/repository/session-issuance adapters for the `identity.*` and `tenant.*` objects.

   Do not maintain two independent session stores and assume matching IDs/digests make them equivalent.

2. **Define the session lifecycle contract.** Map credential digest, credential version, selected context kind, selected Membership, context version, idle/absolute expiry, revocation, and secret rotation. The selected contract must be enforced by both issuance and Bootstrap.

3. **Define a single SQLAlchemy UnitOfWork boundary.** Bootstrap, capability-bound protected queries, and application authorization must use the same Session, Connection, and transaction. The only allowed custom GUC for the capability proof is the opaque `app.request_context_id` locator; user/membership/organization/branch GUC values must not be treated as authority.

4. **Define the runtime composition root.** Wire a real credential extractor, session digest adapter, Bootstrap port, UoW factory and request dependency into FastAPI. Keep protected repositories on the exact UoW Session.

5. **Keep branch-only behavior explicit.** The current fixture is branch-only. Organization scope is not implemented by this proof and remains REM-003; do not silently claim it is supported.

6. **Keep production schema and privileges gated.** No production migration, GRANT, RLS policy rollout, database role change, or production connection is part of this readiness pass.

## Implementation gate

Implementation may resume after the schema decision is recorded and a test-only schema contract is agreed. The next safe coding unit is a disposable-PostgreSQL contract test that proves the session issuer and Bootstrap read the same persisted session row and that the returned capability is usable only on the same transaction/connection. Only after that passes should FastAPI composition and protected repository integration be added.

## Current result

- No application code changed in this pass.
- No Alembic migration or production DDL created or executed.
- No GRANT, RLS, role, or database configuration changed.
- No PR opened and no branch merged.
- Security Gate remains **OPEN**.
