# HUD-BE-04.50 — Bootstrap / Identity Physical Contract Reconciliation

| Field | Value |
|---|---|
| Version | 0.1 |
| Date | 2026-12-15 |
| Status | BLOCKER ANALYSIS — NO SCHEMA OR SECURITY APPROVAL |
| Parent chain | PR #23 → PR #24 → this review branch |
| Scope | Compare the trusted-context Bootstrap fixture with the canonical proposed Identity + RoleAssignment fixture |

## 1. Finding

The passing Bootstrap proof (PR #23) and the passing Identity/RoleAssignment proof (PR #24) are independent synthetic PostgreSQL fixtures. They do not yet constitute one integrated schema proof. A direct comparison found incompatible physical contracts. Therefore, their separate CI successes must not be described as proof that Bootstrap, Session, Membership and RoleAssignment work together against one canonical schema.

## 2. Confirmed contract differences

| Concern | Bootstrap fixture | Identity / RoleAssignment fixture | Required disposition |
|---|---|---|---|
| Membership scope column | `scope_kind` | `scope_type` | Select one canonical name in the approved identity contract; update both tests and all SQL consumers. |
| Session lifecycle | `session_state IN ('active','revoked')` plus `revoked_at` | no `session_state`; revocation represented by `revoked_at` and `revocation_reason` | Define one authoritative revocation invariant. Do not maintain two competing lifecycle representations. |
| Session CSRF verifier | Not present | `csrf_token_digest BYTEA NOT NULL` | Bootstrap may not need to return it, but canonical Session schema must retain it if HTTP security design requires it. |
| Session secret rotation | Not represented | `secret_version`, `last_secret_rotated_at` | Bootstrap must validate the canonical active-secret/version model, not assume a static digest forever. |
| Session policy metadata | Not represented | `session_policy_version`, `last_activity_at`, `last_reauthenticated_at` | Preserve the canonical columns and decide which are part of bootstrap acceptance. |
| Membership/tenant branch FK | Both use integer IDs and composite Organization/Branch relationship | Same logical shape, but Branch PK is `id` rather than `branch_id` | Keep one canonical naming/constraint contract and verify all joins. |
| Request context table | Bootstrap-only `private_auth.request_contexts` | No matching capability table in the Identity/RoleAssignment fixture | Integrate capability persistence without weakening owner, grants, RLS or append-only identity constraints. |
| Bootstrap scope output | `scope_kind` | canonical membership scope is `scope_type` | RLS helper and policy must consume the exact canonical value. |

## 3. Important security consequences

1. A Bootstrap function written against `scope_kind` cannot be installed unchanged against the PR #24 canonical Membership table, which exposes `scope_type`.
2. The Bootstrap fixture requires `session_state`; the PR #24 Session table has no such column. It cannot be treated as the canonical Session lifecycle contract.
3. A test that recreates its own `identity.users`, `identity.memberships` and `identity.sessions` tables can pass while hiding incompatible assumptions in another fixture. This is exactly why the next proof must create the canonical parent schema once and attach both capability and RoleAssignment objects to those same tables.
4. Advisory locks are only a cooperative protocol. Every state-changing path (Session revocation, context switch, credential reset, User suspension, Membership suspension/ending, and RoleAssignment mutation) must use the same ordered lock keys and re-read state after acquiring locks. A path that bypasses the protocol invalidates the race claim.
5. The Bootstrap candidate currently validates a branch Membership only. Organization-scope Membership and Platform context are not to be silently enabled by broadening the helper.

## 4. Canonical integration plan — order is mandatory

### A. Freeze the identity physical contract first

- Reconcile the Session and Membership columns against HUD-BE-04.42 and the latest identity-linked RoleAssignment fixture.
- Adopt one Membership scope column name.
- Adopt one Session revocation representation and exact timestamp/reason consistency constraints.
- Specify session-secret rotation and credential-version semantics.
- Confirm whether selected context changes increment `context_version`, rotate a secret, revoke/reissue a Session, or a combination; do not infer this from the existing tests.
- Keep Organization/Branch and Membership ownership composite keys consistent.

### B. Build one disposable PostgreSQL integration fixture

The fixture must create the canonical `tenant.organizations`, `tenant.branches`, `identity.users`, `identity.memberships`, and `identity.sessions` tables exactly once. Then attach:
- `private_auth.request_contexts` and both trusted-context functions;
- the RLS-protected tenant data table;
- RoleTemplate, RoleCombination, approvals, RoleAssignments and append-only assignment events.

There must be no duplicate or shadow User, Membership, or Session tables.

### C. Re-run cross-domain adversarial tests

At minimum:
- bootstrap → RLS read → RoleAssignment write in one backend and one transaction;
- no capability survives commit, rollback, savepoint misuse, later transaction, or another backend;
- Membership suspension/ending blocks new bootstrap and serializes with in-flight protected work;
- Session revocation and selected-context switch serialize with bootstrap;
- User credential-version increment invalidates stale Sessions and blocks bootstrap;
- Session secret rotation invalidates the old digest and accepts only the new digest;
- RoleAssignment mutation and Membership lifecycle use one User → Membership → Session → RoleAssignment lock order (or an explicitly reviewed compatible order);
- an attacker with direct `hudoorak_app` SQL can forge ordinary GUC values but cannot mint or replay trusted capability;
- all RLS-protected reads/writes fail closed if the context helper returns no row;
- function owner attributes, ownership, schema privileges, PUBLIC revokes and exact EXECUTE grants remain least-privileged.

### D. Production implementation gate

No production ORM, Alembic, identity DDL, function, role, grant, RLS policy, runtime authorization or RBAC activation until:
- one integrated PostgreSQL proof passes;
- the complete PTB-01..24 matrix and identity race matrix pass;
- physical identity schema and Session lifecycle are approved;
- Security and Database approve capability design, lock protocol, owner roles, grants, proxy/connection-pool topology and cleanup;
- Institution Operations/Security approve exact role combinations;
- audit/legal/privacy requirements are approved.

## 5. Current gate disposition

| Gate | Status |
|---|---|
| Bootstrap standalone synthetic proof | PASSED in PR #23 CI only |
| RoleAssignment standalone canonical-parent proof | PASSED in PR #24 CI only |
| Shared physical Identity contract across both fixtures | BLOCKED — confirmed field/lifecycle mismatches |
| Combined Bootstrap + RLS + RoleAssignment PostgreSQL proof | NOT STARTED |
| Session revocation / context-switch / credential-reset race proof | OPEN |
| Stale capability cleanup and connection-pool topology | OPEN |
| Physical identity approval | OPEN |
| Security / Database approval | OPEN |
| ORM / Alembic / production RBAC | NOT AUTHORIZED |

## 6. Decision

Do not merge these proofs as though they already represent one integrated schema. The next engineering change should reconcile the physical Identity contract and create a single disposable PostgreSQL fixture. Until then, the 33 Bootstrap checks and 42 Identity/RoleAssignment checks remain valid only within their separate test boundaries.

**No production database, production privileges, RLS, SECURITY DEFINER object, ORM, Alembic migration, API authorization or effective RBAC permission was changed or activated.**
