# HUD-REM-001 — PTB-09 / 11 / 20 / 21 / 23 implementation status

**Date:** 2026-12-19  
**Branch:** `feature/hudoorak-ptb09-11-20-21-23-runtime-integration-v2`  
**Draft PR:** #41  
**Disposition:** `IMPLEMENTED_PENDING_CI` for the current synthetic implementation slice. Gate B remains OPEN.

This document distinguishes code present in the branch from evidence accepted by CI and from production readiness. No PTB requirement is promoted to `PASS_SYNTHETIC` until the current branch's complete PostgreSQL/PgBouncer run succeeds and its logs are reviewed.

| PTB | Current disposition | Implementation and remaining proof |
|---|---|---|
| PTB-09 | Implemented pending CI | Explicit Organization-scope capability, Organization-wide branch RLS predicate and integration tests. |
| PTB-11 | Implemented pending CI | Dedicated account-only context and self-owned endpoint; account-only does not imply tenant or platform authority. |
| PTB-20 | Implemented pending CI | Staff Attendance/Admin writes reuse the request CapabilityUow Session and transaction; device authentication and gate-event/audit/idempotency writes share one device UoW Session. Actual admin route and device-session binding tests added. |
| PTB-21 | Implemented pending CI | Argon2id login, canonical email/E.164 lookup, database-backed identifier throttle, verified Session issuance, digest-only persistence, rotation, revocation, CSRF and secure cookies. Password reset re-hashes before acquiring the exclusive lifecycle gate. |
| PTB-23 | Implemented pending CI | User suspension/reactivation, credential reset, Organization/Branch status changes and Membership transitions are authorized and audited. Exclusive global lifecycle gate serializes these commands with Bootstrap; User/Organization/Branch and Membership race tests added. |

## PTB-09 — Organization scope

- Bootstrap distinguishes branch and Organization Membership scopes.
- Organization Membership requires `scope_type='organization'` and `branch_id IS NULL`.
- Capability context carries explicit context kind, scope, Organization and optional Branch.
- Organization-scope RLS is limited to the selected Organization; branch-scope remains limited to its exact Branch.
- RoleAssignment permission evaluation remains distinct from row visibility.

Added PostgreSQL coverage: `test_organization_scope_bootstrap_and_rls_cover_all_branches_in_organization`.

## PTB-11 — account-only NONE context

- A Session with `selected_context_kind='none'` resolves to `account_only`.
- Account-only capability has no Membership, Organization, Branch or tenant scope.
- `private_auth.current_account_context()` exposes only the current User and Session.
- `GET /api/identity/session/account-context` is self-owned; a tenant Membership Session is denied.
- Attendance and RoleAssignment RLS continue to require tenant-membership context.
- Platform authority is separate again: a normal account-only Session has no platform permissions unless an independent active platform grant exists.

Added coverage: account-only RLS denial and the FastAPI account-context endpoint tests.

## PTB-20 — real FastAPI and Attendance request path

- `backend/main.py` mounts Identity session, platform lifecycle and Attendance/Admin routers. The PostgreSQL identity runtime is not silently enabled for SQLite prototype mode.
- Staff Attendance/Admin routes derive the principal from the transaction-bound capability and resolve permissions from published RoleAssignments using `security_trial.current_permission_keys()`.
- All staff-admin writes use the same CapabilityUow Session; legacy service interfaces receive a borrowed Session adapter and cannot commit independently.
- Unsafe cookie-authenticated staff and platform mutations require transaction-bound CSRF verification.
- Device-originated gate events use a separate device-authenticated UoW. Device credential verification, student scope check, event write, audit and idempotency record now share the same SQLAlchemy Session and PostgreSQL transaction.
- The PgBouncer-backed actual admin-route test checks that the request-context backend PID and transaction ID match the Session passed into the business service.

Added coverage:
- `test_real_fastapi_request_path_uses_pg_bouncer_capability_uow`
- `test_attendance_admin_authorization_uses_capability_and_published_role_permissions`
- `test_gate_event_device_auth_and_attendance_write_share_exact_uow_session`

## PTB-21 — verified login and Session lifecycle

- Login accepts canonical lowercase email or international E.164 phone identifiers; local phone formats are not guessed.
- Login identifiers and Argon2id password hashes live in separate function-owner-only tables, not in `identity.users`.
- Argon2id uses an explicit environment-backed resource profile. Missing configuration fails closed; no production cost profile is silently selected.
- Database-backed per-identifier throttling counts attempts in a 15-minute window and blocks after five attempts. Successful Session issuance clears the throttle row in the same transaction.
- The API verifies the password before invoking Session issuance. PostgreSQL rechecks account state and credential version under the User lock before inserting the Session.
- Session and CSRF secrets are high-entropy API-generated values; PostgreSQL stores only SHA-256 digests.
- Session cookies are Secure, SameSite=Strict, and the Session cookie is HttpOnly. Login responses are no-store.
- Current-session rotation and revocation require CSRF proof, mutate only the Session establishing the capability, and invalidate stale secrets.
- Platform password reset hashes before opening the exclusive lifecycle transaction, increments credential version, and revokes existing Sessions.

Added coverage:
- `test_fastapi_login.py`
- `test_argon2id_password_hasher.py`
- `test_verified_password_login_issues_account_only_session_through_pgbouncer`
- `test_real_fastapi_request_path_uses_pg_bouncer_capability_uow`

Production Argon2 costs, PostgreSQL server logging, third-party APM/tracing redaction and distributed edge/IP throttling remain deployment controls, not synthetic CI claims.

## PTB-23 — authorized lifecycle and concurrency

- Ordinary Bootstrap and verified Session issuance take a shared global lifecycle advisory gate.
- User suspension/reactivation, credential reset, Organization state changes, Branch state changes and Membership transitions require the exclusive gate before Bootstrap. The SECURITY DEFINER mutation functions independently verify that the transaction holds the exclusive gate.
- User, Organization and Branch lifecycle operations require separate platform permission keys from a dedicated platform grant. Account-only context alone is insufficient.
- Membership transitions derive the actor from the current trusted Session context. They require either a scoped tenant Membership permission or a platform Membership permission; caller-supplied actor IDs are not trusted.
- User state/credential changes increment credential version and revoke active Sessions.
- Organization/Branch changes are revalidated by the live request-context verifier.
- Lifecycle events are append-only and include actor, target, old/new state and reason.
- The exclusive gate drains in-flight Bootstraps before global lifecycle mutation and blocks new ones until commit.

Added race coverage:
- `test_user_organization_and_branch_lifecycle_gate_waits_for_inflight_bootstrap`
- `test_membership_suspension_waits_for_inflight_bootstrap_transaction`
- `test_session_revocation_waits_for_and_invalidates_waiting_bootstrap`
- `test_session_rotation_waits_for_and_invalidates_old_digest_bootstrap`

## Validation status

- Workflow dependencies now include FastAPI/httpx and the bounded Argon2id package when present.
- The workflow runs FastAPI login, Argon2id, Attendance session-binding, static catalogue and full PostgreSQL/PgBouncer integration checks.
- An earlier intermediate run exposed a stale static assertion for the old “tenant context” wording; the assertion was updated to the current identity-context contract.
- The current head still requires a completed successful run and full log review. Code presence and an in-progress run are not a PASS.
- Do not promote PTB-09, PTB-11, PTB-20, PTB-21 or PTB-23 to `PASS_SYNTHETIC` until the latest full run succeeds.

## Gate B remains OPEN

Remaining closure requirements:

1. Current full PostgreSQL 18.7 / PgBouncer 1.26.1 CI run must pass, including all new login, lifecycle, admin-route and concurrency tests.
2. Production Alembic migration and data preflight for login identifiers, password credentials, throttling, platform grants, lifecycle audit and new capability behavior.
3. Complete RLS and privilege review against the actual production schema, including legacy students/attendance, audit and retention tables.
4. PostgreSQL server-side logging, external APM/tracing and every separately configured Engine must be verified not to expose raw credentials or digests.
5. Production Argon2 resource profile, distributed IP/edge throttling and throttle-row cleanup policy require explicit operational approval.
6. Cleanup TTL, legal holds, batch size, scheduler identity, monitoring, alerting, backup/restore and recovery policies remain to be approved.
7. Security/Database approval and a controlled rollout plan are required before production use.

No production DDL, grants, roles, RLS policies, `main`, `hudoorak_dev`, or live data were changed.
