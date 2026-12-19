# ADR-HUD-REM-001 — Canonical Identity Persistence Contract

- **Status:** Accepted
- **Date:** 2026-12-18
- **Decision owner:** Product owner / project lead
- **Implementation branch:** `feature/hudoorak-capability-runtime-rem001`
- **Scope:** REM-001 identity runtime integration only

## Decision

The PostgreSQL schema used by the unified Bootstrap proof is the canonical identity persistence contract for the REM-001 runtime integration:

- Global identity tables live in schema `identity`.
- Institution and branch ownership/status tables used by identity bootstrap live in schema `tenant`.
- Session credential verification uses `identity.sessions.session_secret_digest` (32-byte SHA-256 verifier as currently proven by the session adapter contract).
- Membership scope is explicit through `scope_type` and nullable `branch_id`.
- Bootstrap is the sole authority for resolving the authenticated session and selected tenant context and for issuing a private request capability.

This decision supersedes the earlier public-schema runtime adapter layout for the REM-001 integration branch. It does not authorize copying that branch wholesale.

## Canonical objects

| Object | Canonical table | Key fields |
|---|---|---|
| User | `identity.users` | `user_id`, `account_state`, `credential_version` |
| Membership | `identity.memberships` | `membership_id`, `user_id`, `organization_id`, `scope_type`, `branch_id`, `membership_state` |
| Session | `identity.sessions` | `session_id`, `user_id`, `session_secret_digest`, `credential_version`, `selected_context_kind`, `selected_membership_id`, `context_version`, idle/absolute expiry, revocation |
| Organization | `tenant.organizations` | `organization_id`, `status` |
| Branch | `tenant.branches` | `id`, `organization_id`, `status` |

## Runtime invariants

1. The raw session secret is never persisted or logged. Only the verifier digest is stored.
2. The digest adapter must match the session issuance/storage algorithm exactly; digest length alone is not proof of compatibility.
3. FastAPI must not accept User, Membership, Organization, or Branch identity as trusted client claims.
4. The request Bootstrap function validates the session, account, membership, tenant status, Deployment Gate and generation, then issues a private capability.
5. Bootstrap and every protected query run on the same SQLAlchemy Session, physical Connection and transaction.
6. `app.request_context_id` is only an opaque locator to a database-issued capability. Other custom GUC values are not authentication or authorization evidence.
7. Application authorization remains separate from Membership resolution and PostgreSQL RLS.
8. Current fixture behavior is branch-only. Organization-scope support remains REM-003; this ADR does not claim it is implemented.
9. The fixture is a test proof, not a production migration. No production DDL, GRANT, RLS rollout, role changes, or deployment is authorized by this decision.

## Superseded runtime layout

The prior runtime adapter branch stored identity objects in `public.users`, `public.memberships`, and `public.identity_sessions`, with a `credential_hash` field and a different session lifecycle. That layout is not the REM-001 canonical contract. Its business logic may be selectively adapted, but its ORM schema and persistence adapters must not be used unchanged.

Existing `public.organizations` and `public.branches` remain part of the attendance prototype. Their production data migration or synchronization into the canonical `tenant` schema is outside this REM-001 implementation and requires a separately reviewed migration/data-governance plan.

## Consequences

- ORM mappings and test-only repositories must match the exact `identity.*` and `tenant.*` fixture tables.
- Session issuance and Bootstrap must share the same authoritative `identity.sessions` row and lifecycle.
- The current branch-only Bootstrap fixture can be used for REM-001 branch-scope tests only.
- Production readiness remains blocked until schema migrations, privilege boundaries, lifecycle concurrency, recovery generation, and independent security review are approved.
