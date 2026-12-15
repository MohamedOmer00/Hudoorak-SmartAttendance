# HUD-DB-ROLE-PRIVILEGES-001 — PostgreSQL Runtime Role Baseline

**Status:** Implemented in the PostgreSQL migration chain; requires disposable-database verification before acceptance.  
**Scope:** Current branch-scoped attendance, device provisioning, audit writing, and branch legal-hold operations.

## Role responsibilities

| Role | Intended responsibility | Current relation privileges |
|---|---|---|
| `hudoorak_owner` | Own database objects and perform schema migrations after `SET ROLE` | Owner privileges |
| `hudoorak_migrator` | Login used by Alembic; `NOINHERIT`, then `SET LOCAL ROLE hudoorak_owner` | No direct application-table grants |
| `hudoorak_app` | Current implemented branch-scoped application services | Explicit, limited grants below |
| `hudoorak_runtime` | Shared non-login role for common runtime capabilities | No table grants in this baseline |
| `hudoorak_worker` | Background processing | No table grants until worker contracts and access paths exist |
| `hudoorak_readonly` | Reporting/read-only access | No table grants until scoped reporting views and authorization exist |

## Application read access

`hudoorak_app` may read:

- `public.organizations`, `public.branches`, and `public.students`
- `public.attendance_points` and `public.attendance_devices`
- `public.gate_attendance_events` and `public.gate_attendance_states`
- `public.gate_attendance_manual_events` and `public.gate_attendance_corrections`
- `public.retention_holds`
- `audit.audit_events`

## Application write access

- INSERT: attendance points, attendance devices, gate event ledger, gate state, manual gate events, and gate corrections.
- UPDATE: only the credential/status lifecycle columns on attendance devices; only state-transition columns on gate attendance states; only release columns on retention holds.
- INSERT audit evidence and retention holds through column-level grants. The application cannot supply or update `scope_type`; PostgreSQL defaults it to `BRANCH`.
- RLS policies on `audit.audit_events` and `public.retention_holds` expose only `BRANCH` rows to `hudoorak_app`; PLATFORM and ORGANIZATION rows remain outside the application role's visibility.
- No DELETE or TRUNCATE grants. Audit and attendance event ledgers remain append-only for the application role.

## Explicit exclusions

The application role receives no table privileges on:

- `public.biometric_consents`
- `public.face_embeddings`
- `public.alembic_version`

The worker, runtime, and readonly roles receive no table grants in this baseline. This is intentional: no implemented worker task or authorized, tenant-scoped reporting contract currently justifies broader access.

## Tenant isolation and release boundary

This role matrix limits database capabilities and prevents the application role from creating or reading PLATFORM or ORGANIZATION audit events and legal holds. RLS is enabled only on those two tables, with a `scope_type = 'BRANCH'` policy for `hudoorak_app`.

This is not yet complete tenant isolation: the RLS policy does not bind each request to one organization/branch. Other operational tables still rely on application-layer scope filters. Until an authenticated organization/branch context is wired into every transaction and verified with cross-tenant negative tests, production release is not approved by this document alone.

## Migration and rollback

The migration requires the runtime role set to be provisioned before Alembic runs. Downgrade revokes only the grants added here and removes the two BRANCH defaults; it does not delete application data.

Run upgrade/downgrade tests only against the disposable `hudoorak_migration_test` database. Never point these checks at `hudoorak_dev` or a production database.
