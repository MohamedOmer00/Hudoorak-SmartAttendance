# HUD-BE-04.50 — Pre-tenant Bootstrap PTB-01..24 Evidence and Gap Disposition

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / Gate B |
| Version | 0.1 |
| Date | 2026-12-15 |
| Status | PARTIAL SYNTHETIC PROOF; GATE B OPEN / BLOCKED |
| Source contract | HUD-BE-04.43 |
| Security refinement | HUD-BE-04.48 |
| Machine-readable matrix | `tests/contracts/pretenant_bootstrap_gate_matrix.json` |

## 1. Purpose

HUD-BE-04.43 defined 24 mandatory pre-tenant bootstrap tests. HUD-BE-04.48 refined the initial read-only resolver proposal to address the shared-login GUC threat using a protected transaction-bound capability record. This document maps the original PTB-01..24 requirements to actual evidence now present in the repository.

The matrix distinguishes:
- **PASS_SYNTHETIC** — the behavior passed in a disposable synthetic PostgreSQL 18.7 test;
- **PARTIAL_SYNTHETIC** — an important slice passed, but part of the stated case or integration layer remains open;
- **OPEN** — no functional evidence yet, or a required implementation/approval is absent.

These statuses never mean production approval. The SQL fixture and test roles are disposable CI objects only.

## 2. Current evidence summary

The trusted-context prototype is covered by **23 PostgreSQL direct-login tests and 10 static checks**. Its latest completed code/test evidence is GitHub Actions run **49586905863**, job **152693252128**, PostgreSQL 18.7. The integration tests used a direct `hudoorak_app` LOGIN; they did not use `SET ROLE`. The 23 integration tests and 10 static checks completed successfully.

Across the 24 PTB requirements, the disposition is:
- 14 PASS_SYNTHETIC;
- 8 PARTIAL_SYNTHETIC;
- 2 OPEN.

The exact case-by-case map, method names and remaining gaps is the machine-readable file in the repository.

## 3. Important interpretation changes

### 3.1 The function owner is no longer wholly read-only

The older HUD-BE-04.43 proposal described a read-only bootstrap function owner. HUD-BE-04.48 adds the transaction-bound capability record: the bootstrap owner must now have a narrowly scoped INSERT privilege on the private context table in addition to allow-listed column SELECT privileges on identity/tenant sources.

It must still have:
- NOLOGIN;
- NOSUPERUSER, NOCREATEDB, NOCREATEROLE, NOREPLICATION, NOBYPASSRLS;
- no membership in application or privileged roles;
- no ownership of source identity/tenant tables;
- no source User/Session/Membership/Organization/Branch mutation privileges;
- no generic SQL execution capability.

PTB-14 is therefore interpreted against the refined model, not as an instruction to prohibit the capability-row INSERT needed by the approved engineering candidate.

### 3.2 GUC is a pointer, not tenant authority

Caller-writable `app.organization_id`, `app.branch_id` and `app.scope_kind` values are ignored by the tested RLS policy. The only GUC used by the candidate is `app.request_context_id`, an opaque pointer to a protected row bound to backend PID and top-level transaction ID. The helper returns scope only for a matching protected capability record.

The tests prove random, malformed and cross-transaction-replayed pointers fail closed in the synthetic fixture. They do not claim protection against a compromised FastAPI process holding a valid Session digest, a stolen valid Session secret, a superuser/database-owner compromise or code able to inspect the capability inside its active transaction.

### 3.3 The positive path remains Branch-only

The prototype tests one positive Branch Membership path. NONE and PLATFORM are rejected by the tenant resolver; the linked identity fixture tests the allowed Session shape with null Membership for those context kinds. Organization-scope tenant authorization remains open and must not be inferred from the Branch test.

## 4. Current implementation boundaries

No production identity DDL, SQLAlchemy ORM, Alembic revision, FastAPI Session adapter, UnitOfWork integration, production role, GRANT/REVOKE, RLS policy or effective RBAC permission has been created.

PR #24 integrates RoleAssignment foreign keys with the canonical proposed Identity table names and tests 35 persistence cases, but the fixture is synthetic. It deliberately does not add RLS to `security_trial.role_assignments`. That workstream proves persistence integrity and FK ownership only; it is **not** proof that RoleAssignment rows are tenant-filtered through the selected trusted Membership.

The shared User/Membership/Session/RoleAssignment race model is also incomplete. One Membership-suspension/bootstrap race is tested, but Session context switching, Session revocation, credential reset, User suspension and Organization/Branch status transitions remain open.

## 5. Required work before Gate B closure

The next closure work is not ORM or Alembic. It is:
1. Add the outstanding PTB tests: disabled User, suspended Organization/Branch, valid account-only NONE operation, Organization-scope policy, explicit PUBLIC ACL inspection, SQLAlchemy BYTEA/logging, and atomic install failure/rollback.
2. Add transaction rollback and second-backend capability-replay tests, then connect the same-transaction contract to the real application UnitOfWork when that adapter is ready.
3. Complete concurrency tests for context selection, Session revocation/rotation, credential reset, User/Membership state changes and consistent lock order.
4. Define stale capability cleanup, retention, metrics and prepared-transaction restrictions.
5. Obtain Security/Database approvals for the protected capability table, function owners, exact column privileges, RLS helper, deployment topology and residual threat boundary.
6. Only after these conditions pass and are approved, freeze the physical Identity schema and authorize ORM/Alembic.

**Conclusion:** the bootstrap/GUC engineering candidate has meaningful synthetic PostgreSQL evidence, and RoleAssignment now references the canonical proposed Identity tables in its own disposable proof. But PTB-01..24 are not all closed, the real application adapter does not exist, and formal Gate B remains OPEN / BLOCKED. No RBAC permission or production schema change is authorized.
