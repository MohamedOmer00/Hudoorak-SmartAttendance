# HUD-BE-04.51 — Canonical Identity Physical Contract Decision

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / Gate B |
| Version | 0.1 |
| Date | 2026-12-15 |
| Status | PROJECT OWNER DECISION FOR THE NEXT DISPOSABLE INTEGRATION PROTOTYPE; FORMAL SECURITY / DATABASE APPROVAL OPEN |
| Parent chain | PR #23 → PR #24 → PR #26 |
| Supersedes for new prototype work | Conflicting field-name and Session-shape assumptions in the separate PR #23 and PR #24 fixtures |
| Explicit exclusions | No production DDL, ORM, Alembic, grants, RLS, SECURITY DEFINER deployment, API/runtime change, or effective RBAC activation |

## 1. Decision

The canonical physical contract for the next combined disposable PostgreSQL fixture is fixed as follows. The fixture must use these choices consistently; do not keep compatibility aliases or duplicate columns for the rejected alternatives.

1. Membership scope column: `scope_type`, persisted values `organization` and `branch`.
2. Membership lifecycle column: `membership_state`, persisted values `pending`, `active`, `suspended`, `ended`.
3. Membership current-row invariant: `ended_at IS NULL` exactly for pending/active/suspended; ended requires a non-NULL `ended_at`. Only active can authorize.
4. Session revocation: `revoked_at` plus `revocation_reason` are the single authoritative revocation representation. Both are NULL for a non-revoked Session; both are non-NULL for a revoked Session. Do not add a parallel `session_state` column.
5. Session security metadata from the Identity/RoleAssignment contract is retained: `csrf_token_digest`, `session_policy_version`, `secret_version`, `last_secret_rotated_at`, `last_activity_at`, and `last_reauthenticated_at`.
6. Session context remains explicit: `context_kind` values `none`, `tenant_membership`, `platform`; selected Membership is present only for `tenant_membership`, and its composite (User, Membership) FK must prove ownership.
7. Tenant Branch primary key is `tenant.branches.id`; Membership uses `branch_id` and a composite FK to `tenant.branches(organization_id, id)`. Preserve existing Organization/Branch integer key compatibility.
8. New identity-owned identifiers remain UUIDv4; existing Organization/Branch integer identifiers are not converted.
9. Bootstrap and RoleAssignment objects must reference the one canonical set of tenant/identity parent tables. No duplicate/shadow User, Membership, Session, Organization or Branch tables are allowed.

## 2. Session invariant and bootstrap interpretation

The Session row is revoked if and only if both `revoked_at` and `revocation_reason` are non-NULL. A CHECK constraint must reject half-populated revocation metadata. Expiry remains independently evaluated from the existing idle and absolute expiry fields; an expired but not explicitly revoked Session is not represented by inventing a second lifecycle state.

Bootstrap must accept only the currently valid Session-secret digest and validate the Session's expiry, revocation metadata, User credential version/state, selected Membership ownership/state, context version, and Organization/Branch state in the same transaction. Secret rotation must make the previous digest unusable. The precise rotation transaction and invalidation behavior must be tested; this decision does not authorize a production credential/session policy or replace AUTH-OPEN-01/14.

The resolver must continue to reject NONE and PLATFORM as tenant contexts. Organization-scope Membership support is not silently added to the current Branch-only trusted-context proof; it requires explicit RLS/policy tests before enablement.

## 3. Concurrency rule

Use the consolidated lock order already recorded in HUD-BE-04.47:

1. Global User.
2. Exact Membership.
3. Relevant Session rows in stable Session ID order.
4. Relevant RoleAssignment rows in stable Assignment ID order.

Every state-changing path that can invalidate a bootstrap or assignment decision must follow the same compatible order, acquire locks, and re-read state after locking: credential reset, User suspension, Membership suspension/reactivation/ending, Session revocation/rotation/context switch, and RoleAssignment mutation. Advisory locks are cooperative; one bypass path means the race proof is incomplete. The combined test suite must exercise these cross-path races.

## 4. Required unified fixture

Create one disposable PostgreSQL 18.x fixture with each canonical parent table exactly once:

- `tenant.organizations`
- `tenant.branches`
- `identity.users`
- `identity.memberships`
- `identity.sessions`

Attach to those exact tables:

- `private_auth.request_contexts` and the trusted-context bootstrap / reader functions;
- one RLS-protected tenant data table;
- RoleTemplate / RoleCombination / approval / RoleAssignment storage and append-only test events.

All application-path tests must connect as direct `hudoorak_app` LOGIN, never via `SET ROLE`. A separate disposable CI administrator connection may provision and clean up fixtures only.

## 5. Mandatory acceptance tests before any production implementation proposal

- One transaction executes Bootstrap → trusted RLS read → RoleAssignment write using one backend and one selected Membership.
- Caller-forged ordinary GUCs cannot widen or change tenant scope.
- Missing, malformed, random, replayed, cross-backend, post-commit, rollback and savepoint-manipulated capability values fail closed.
- Exactly one selected Membership is bound per transaction.
- Session revocation, context switch, secret rotation, credential-version change, User suspension and Membership suspension/ending serialize with protected work under the common lock order.
- Old Session secret digest is rejected after rotation; only the current digest is accepted.
- Session/User/Membership ownership and context-shape composite constraints reject mismatches.
- RoleAssignment writes are checked against the same canonical Membership and selected context.
- Function owner attributes, ownership, search_path, schema privileges, PUBLIC revokes and exact EXECUTE grants are verified from PostgreSQL catalogs.
- Direct application login cannot read protected identity/context tables or mutate identity ownership/scope directly.
- Full rollback atomicity includes state mutation, Session invalidation, RoleAssignment lifecycle effects and audit event writes.
- Test logs are inspected for exact counts and direct-login evidence; static tests alone are insufficient.

## 6. Gate and implementation boundary

This decision resolves the engineering naming/shape dispute for the next disposable prototype. It does **not** close Gate B and does not constitute Security, Database, Institutional Operations, Legal, Privacy or Audit approval.

The following remain blocked until the unified adversarial proof and all relevant approvals are complete:

- production identity DDL, SQLAlchemy ORM and Alembic migrations;
- production roles, grants, SECURITY DEFINER functions, RLS policies and connection/proxy configuration;
- production API authorization and effective RBAC permissions;
- publishing any approved role-combination set (the production allowlist remains empty).

The separate PR #23 Bootstrap and PR #24 Identity/RoleAssignment results remain valid only within their own fixtures. The new combined fixture is the required next proof; no claim of integration may precede its passing logs.

## 7. Rejected alternatives

- `scope_kind`: rejected; retain `scope_type` consistently with the accepted Membership baseline and PR #24 canonical-parent fixture.
- Parallel `session_state`: rejected; it duplicates revocation truth and creates contradictory-state risk.
- Dropping Session CSRF / secret-rotation / policy / activity metadata: rejected; these are part of the reviewed Session security contract.
- Renaming Branch PK to `branch_id`: rejected for this prototype; use existing `tenant.branches.id` with Membership `branch_id`.
- Merging PR #23 / #24 / #26 independently or treating standalone suites as an integrated proof: rejected.

**Final disposition:** proceed to implement the unified disposable PostgreSQL fixture against this exact contract. Keep all production implementation and effective RBAC disabled pending formal gates.
