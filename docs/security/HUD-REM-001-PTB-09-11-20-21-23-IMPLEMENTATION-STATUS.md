# HUD-REM-001 — PTB-09 / 11 / 20 / 21 / 23 implementation status

**Date:** 2026-12-19  
**Branch:** `feature/hudoorak-ptb09-11-20-21-23-runtime-integration-v2`  
**Draft PR:** #41  
**Disposition:** `IMPLEMENTED_PENDING_CI` for the synthetic implementation slice; Gate B remains OPEN.

This note records code that has been added to the disposable PostgreSQL fixture and FastAPI runtime branch. It does not upgrade any PTB item to `PASS_SYNTHETIC` until the relevant CI workflow completes successfully and the test logs are reviewed.

| PTB | Current disposition | Why it is not closed yet |
|---|---|---|
| PTB-09 | Implemented pending CI | Organization-scope fixture, adapter and RLS tests added; CI not yet observed. |
| PTB-11 | Implemented pending CI | Account-only capability and self-owned endpoint added; CI not yet observed. |
| PTB-20 | Implemented pending CI | Staff Attendance/Admin routes now receive the request CapabilityUow; all staff writes reuse its Session/transaction; device proof verification and gate-event writes share one device UoW Session. A real admin route test asserts the request_context backend PID and transaction ID match the route Session. |
| PTB-21 | Implemented pending CI | Argon2id verified email/E.164 login, database-backed per-identifier throttling, Session issuance, digest-only persistence, rotation, revocation, CSRF and cookie handling are implemented. Password reset re-hashes before acquiring the exclusive lifecycle gate. |
| PTB-23 | Implemented pending CI | User suspension/reactivation, credential reset, Organization/Branch status transitions and Membership lifecycle commands are permission-gated, audited and serialized by an exclusive global lifecycle gate; concurrent Bootstrap wait tests are added for User, Organization and Branch, with Membership race coverage retained. |


## PTB-09 — Organization-scope capability

Implemented in the disposable fixture and adapter:

- `identity.resolve_session_bootstrap` now distinguishes branch and organization Membership scopes.
- Organization scope requires `scope_type='organization'` and `branch_id IS NULL`.
- The private request-context row carries an explicit `context_kind`, Membership, scope, Organization and optional Branch.
- `private_auth.current_request_context()` revalidates the current Session, User, Membership and active Organization/Branch.
- Attendance RLS permits all branches only within the selected Organization; branch-scoped contexts remain limited to their exact branch.
- RoleAssignment target visibility is evaluated against the current trusted scope, not a caller-supplied organization or branch identifier.

Added integration coverage: `test_organization_scope_bootstrap_and_rls_cover_all_branches_in_organization`.

## PTB-11 — Account-only NONE context

Implemented in the disposable fixture and adapter:

- A Session with `selected_context_kind='none'` resolves to `context_kind='account_only'`.
- Account-only capabilities contain no Membership, Organization, Branch or tenant scope values.
- `private_auth.current_account_context()` exposes only the current User and Session from the same transaction-bound capability.
- The FastAPI `GET /api/identity/session/account-context` endpoint requires that account-only context. A tenant Membership capability is denied.
- Attendance and RoleAssignment tenant RLS predicates require `context_kind='tenant_membership'`; account-only context cannot authorize tenant rows.

Added integration coverage: `test_account_only_none_context_cannot_authorize_tenant_rows` and `test_account_only_endpoint_is_self_owned_and_rejects_tenant_context`.

## PTB-20 — FastAPI request path

Added request-scoped composition:

- `backend/main.py` mounts the identity session router and configures the capability UnitOfWork only when the application database URL is PostgreSQL.
- The request dependency reads the opaque credential only from the HttpOnly session cookie; no User, Membership, Organization, Branch or Role IDs are accepted from headers or request bodies.
- Bootstrap and endpoint work share one SQLAlchemy Session, enlisted Connection and PostgreSQL transaction. The UnitOfWork is closed after the request.
- Missing, invalid, ineligible or out-of-scope credentials fail closed; persistence failures map to a generic 503 response.
- SQLite prototype mode does not silently enable the PostgreSQL identity capability API.

Added HTTP contract coverage: `tests/identity/test_fastapi_session_runtime.py`.  
Added end-to-end coverage through PgBouncer: `test_real_fastapi_request_path_uses_pg_bouncer_capability_uow`.

## PTB-21 — Session lifecycle

Implemented subset:

- Existing credential Bootstrap continues to bind only the SHA-256 digest as BYTEA.
- Added current-session rotation and revocation SECURITY DEFINER functions. They can mutate only the Session that established the current capability and require the current CSRF digest.
- Rotation creates new high-entropy opaque credentials in Python, stores only SHA-256 digests, increments `secret_version`, and invalidates the previous secret at commit.
- Rotation and revocation return raw secrets only to the API process; the API sets Secure, SameSite=Strict cookies and keeps the session cookie HttpOnly.
- Session rotation/revocation use the same lock order as Bootstrap: User → Organization → Branch → Membership → Session.
- SQLAlchemy, exception and application error paths do not include raw credentials or digest values in the returned error messages.

Added unit coverage: `SessionRotationAdapterTests`.  
Added end-to-end coverage for rotation, stale-secret rejection and logout revocation in `test_real_fastapi_request_path_uses_pg_bouncer_capability_uow`.

**Still incomplete:** canonical Session issuance after successful credential verification. The repository does not yet contain a complete trusted login/password-verification flow that can authorize creation of a Session for a specific User. No arbitrary-user Session issuance function is exposed as a shortcut. PTB-21 therefore remains PARTIAL until the verified-login port and issuance path are implemented and tested.

## PTB-23 — Lifecycle concurrency

Implemented subset:

- Bootstrap now takes transaction advisory locks in the declared order: User → Organization → Branch → Membership → Session.
- Current-session rotation and revocation acquire the same lock sequence before mutating the Session.
- Existing Membership suspension race test remains in the stacked PTB-23 suite.
- Added true PostgreSQL concurrent-waiter tests for current-session revocation and rotation. Each test observes the second Bootstrap blocked on the advisory lock, commits the lifecycle change, and verifies the waiter cannot reuse the old credential.

Added race coverage: `test_session_revocation_waits_for_and_invalidates_waiting_bootstrap` and `test_session_rotation_waits_for_and_invalidates_old_digest_bootstrap`.

**Still incomplete:** authorized User suspension/credential-reset, Organization state changes, Branch state changes, and their corresponding concurrent-waiter tests. These commands require a verified actor and permission contract. Direct caller-supplied actor IDs without authorization are not an acceptable substitute. PTB-23 remains PARTIAL.

## Validation status

- The workflow installs FastAPI/httpx and the bounded Argon2id dependency, then runs FastAPI login, Argon2id, Attendance session-binding, static catalogue and full PostgreSQL/PgBouncer integration tests.
- The PR branch has accumulated additional commits after the base PTB-23 branch moved; branch comparison/mergeability must be refreshed before any integration.
- CI has run on earlier intermediate heads and exposed a static catalogue assertion mismatch, which was corrected. The current head still requires a fresh completed run and full log review before any PTB row is promoted.
- Do not promote PTB-09, PTB-11, PTB-20, PTB-21 or PTB-23 to PASS based only on source changes.

## Gate B is still OPEN

The following remain outside this synthetic implementation:

1. Production schema/migration and data migration preflight for the new login credential, throttle, platform grant and lifecycle audit structures.
2. Server-side PostgreSQL logging, external APM/tracing and all separately configured Engines redaction proof.
3. Production Argon2 resource profile, distributed edge/IP rate limits and throttle-table cleanup policy.
4. Production schema/data migration plan, preflight audit and approved Alembic migration.
5. Complete RLS coverage on production tables, including legacy attendance/student, audit and retention sources.
6. Operational cleanup TTL, legal holds, batch size, scheduler identity, monitoring, alerts and recovery policy.
7. Security/Database approval and controlled rollout.

No production DDL, grants, roles, RLS policies, `main`, `hudoorak_dev`, or live data were changed.
