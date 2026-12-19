# HUD-BE-04.50 — Pre-tenant Bootstrap PTB-01..24 Evidence and Gap Disposition

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / Gate B |
| Version | 0.1 |
| Date | 2026-12-19 |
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

The unified trusted-context / RLS / RoleAssignment prototype is covered by **77 PostgreSQL direct-login integration tests and 11 static catalogue checks** in the latest GitHub Actions run **50458243640**, job **155692002113**, commit `fefda3c43e60f7ec2bb857e5ec1a2f565ea993b8`, against PostgreSQL 18.7 and PgBouncer 1.26.1. The application assertions use a direct `hudoorak_app` LOGIN; they do not use `SET ROLE`. The latest suites completed successfully (88/88 total).

The SQLAlchemy capability adapter was exercised against the disposable PostgreSQL fixture in run **50456836340** and again in the latest run. It binds the SHA-256 digest as BYTEA, uses the same pinned Session/Connection/transaction, verifies the database-issued capability, rejects forged legacy GUCs, and proves SQLAlchemy engine logs and StatementError text hide the digest. The adapter maps database failures to a generic dependency error. The separate ORM/adapter workflow run **50456750436** also passed 5 ORM tests and 11 adapter/UnitOfWork unit tests. Session issuance and FastAPI runtime composition remain unintegrated.

The expanded unified suite now also proves: suspended and disabled User states fail closed (PTB-06); inactive and suspended Organization and Branch states fail closed (PTB-10); no PUBLIC/worker/readonly role can execute protected SECURITY DEFINER functions and the cleanup executor is narrowly scoped (PTB-17); the SQLAlchemy UnitOfWork works through PgBouncer transaction pooling with stable backend PID/XID and no context reuse (PTB-20); and a real two-connection Membership suspension waits on the in-flight Bootstrap advisory lock, then blocks subsequent Bootstrap (PTB-23). PTB-08's composite Session/User/Membership foreign key and resolver join also reject cross-User Membership binding.

PTB-24 was implemented as a fault-injection test in PR **#37** and passed in PostgreSQL 18.7 CI run **50456462442**: after the function is created, ownership changed, PUBLIC privileges revoked and the intended application grant applied, an injected invalid-role grant aborts the transaction; the test verifies the function no longer exists. A positive control then verifies the successful install's owner and ACL. This is synthetic transactional DDL/ACL evidence, not production-installer approval.

Across the 24 PTB requirements, the current disposition is:
- 19 PASS_SYNTHETIC;
- 5 PARTIAL_SYNTHETIC;
- 0 OPEN requirement rows; Gate B remains OPEN because five requirements retain partial-evidence gaps and production integration/operational decisions remain outstanding.

The exact case-by-case map, method names, CI evidence and remaining gaps are in the machine-readable file.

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

PR #27 supersedes the earlier split fixtures with one disposable PostgreSQL 18.7 integration fixture for canonical Organization, Branch, User, Membership and Session rows. It adds FORCE RLS to `security_trial.role_assignments`, binds the policy helper to the protected transaction/backend Capability, and tests no-context denial plus cross-Branch target Membership denial. This is meaningful synthetic tenant-visibility evidence; it remains a prototype and does not enable effective business permissions or prove the production application adapter.

The shared User/Membership/Session/RoleAssignment race model is still incomplete. The unified fixture now covers Session revocation serialization, Membership suspension and multiple related lifecycle races, but the full mutation matrix across context switching, credential reset, User suspension and Organization/Branch status transitions is not yet proven through production application services.

## 5. Required work before Gate B closure

The next closure work is not ORM or Alembic. It is:
1. Add the outstanding PTB tests: disabled User, suspended Organization/Branch, valid account-only NONE operation, Organization-scope policy, explicit PUBLIC ACL inspection, and the SQLAlchemy BYTEA/logging adapter (PTB-21). PTB-24 synthetic rollback now passes; production installer parity remains a deployment gate.
2. Add transaction rollback and second-backend capability-replay tests, then connect the same-transaction contract to the real application UnitOfWork when that adapter is ready.
3. Complete concurrency tests for context selection, Session revocation/rotation, credential reset, User/Membership state changes and consistent lock order.
4. Define stale capability cleanup, retention, metrics and prepared-transaction restrictions.
5. Obtain Security/Database approvals for the protected capability table, function owners, exact column privileges, RLS helper, deployment topology and residual threat boundary.
6. Only after these conditions pass and are approved, freeze the physical Identity schema and authorize ORM/Alembic.

**Conclusion:** the bootstrap/GUC engineering candidate has meaningful synthetic PostgreSQL evidence, and RoleAssignment now references the canonical proposed Identity tables in its own disposable proof. But PTB-01..24 are not all closed, the real application adapter does not exist, and formal Gate B remains OPEN / BLOCKED. No RBAC permission or production schema change is authorized.
