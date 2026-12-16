# HUD-BE-04.52 — Unified Identity / Bootstrap / RLS / RoleAssignment PostgreSQL Proof

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / Gate B |
| Version | 0.1 |
| Date | 2026-12-15 |
| Status | DISPOSABLE INTEGRATION PROTOTYPE — ROLEASSIGNMENT RLS CI VERIFIED; GATE B OPEN |
| Parent decision | HUD-BE-04.51 |
| Branch | `feature/hudoorak-unified-identity-bootstrap-rbac-postgres` |
| Production status | NOT APPROVED; NO PRODUCTION CHANGE |

## 1. Objective

Replace the two independent schema proofs with one PostgreSQL 18.7 disposable database fixture that contains a single canonical set of Organization, Branch, User, Membership and Session parent tables, then exercises Bootstrap, transaction-bound trusted context, RLS-protected tenant data and RoleAssignment persistence against those same rows.

## 2. Canonical parent contract

The unified fixture reuses the Identity/RoleAssignment parent tables and follows HUD-BE-04.51:

- `tenant.organizations` and `tenant.branches` exist once; Branch primary key is `id`.
- `identity.users`, `identity.memberships`, and `identity.sessions` exist once.
- Membership scope uses `scope_type`; lifecycle uses `membership_state` and `ended_at`.
- Session has no parallel `session_state`; revocation is represented by `revoked_at` and `revocation_reason`, constrained to be both NULL or both populated.
- Session security fields include the secret digest, CSRF digest, credential version, context version, policy version, secret version, rotation timestamp, activity and reauthentication timestamps.
- Bootstrap capability rows reference the canonical Session and Membership rows; RoleAssignment foreign keys target the same canonical User and Membership rows.
- No shadow or duplicate identity/tenant parent tables are created.

## 3. Trusted context and RLS

The disposable fixture adds:

- `private_auth.deployment_gate`, a test-only active deployment generation and admission state that is deliberately absent from the logical restore data archive;
- `private_auth.request_contexts`, with a unique backend PID + top-level transaction ID binding and a Capability `deployment_generation`;
- `identity.resolve_session_bootstrap(bytea)`, a fixed-purpose SECURITY DEFINER resolver restricted to the direct `hudoorak_app` login; it fails closed when the deployment gate is missing/not active and copies the active generation into the new Capability;
- `private_auth.current_request_context()`, which treats the request GUC only as an opaque capability identifier and verifies backend + transaction binding + active deployment-generation equality;
- FORCE RLS on identity/tenant source tables for narrowly named function-owner policies;
- FORCE RLS on `app_data.attendance_records`, allowing only the exact selected active Branch context to read its own rows;
- FORCE RLS on `security_trial.role_assignments` itself;
- `private_auth.role_assignment_target_in_current_branch(user_id, membership_id)`, a fixed-search-path SECURITY DEFINER helper owned by the non-login `hudoorak_context_fn_owner`, which validates the private capability's backend PID and transaction ID, and requires the target Membership to be active and in the exact selected Branch;
- an application policy applying the helper to both `USING` and `WITH CHECK`, plus a separate owner policy for the narrowly scoped Membership lifecycle functions.

With no trusted context, RoleAssignment rows are invisible and inserts fail closed. A valid context cannot read or write assignments for another Branch. The helper is tenant isolation only; it does not itself grant a user the business permission to assign roles.

Ordinary caller-set tenant GUC values do not establish authority. The app login cannot directly read identity rows or insert capability rows.

## 4. Integrated execution path

The primary integration test performs all of the following in one application transaction:

1. Bootstrap the session secret.
2. Resolve one active User + Membership + Session context.
3. Read only attendance rows belonging to that selected Branch through RLS.
4. Insert a pending RoleAssignment for the same canonical User/Membership through the new RoleAssignment RLS boundary.
5. Verify the RoleAssignment event trigger recorded the write.

This is an integration prototype. It does not activate effective permissions or publish an approved role-combination allowlist.

## 5. Adversarial and lifecycle tests

The suite includes the existing RoleAssignment PostgreSQL persistence tests plus focused integrated checks for:

- canonical parent table uniqueness and absence of legacy Membership/Session fields;
- forged GUC values without a database capability;
- replay of a capability after commit in a new transaction;
- inability to bind a second Membership in the same transaction;
- secret rotation invalidating the old digest and accepting only the new digest;
- revoked Session denial and paired revocation metadata constraint;
- User → Membership → Session advisory lock retention until request commit;
- Membership suspension invalidating subsequent Bootstrap;
- direct application denial for identity reads and private capability inserts;
- FORCE RLS catalog state on canonical source tables, tenant data and the RoleAssignment table itself;
- RoleAssignment no-context read/write denial and cross-Branch target Membership denial;
- RoleAssignment policy-helper SECURITY DEFINER owner, fixed search_path, exact app EXECUTE grant and PUBLIC EXECUTE revocation;
- SQLAlchemy pool-size-one reuse after commit, including a deliberately session-scoped stale capability GUC: the same backend PID is reused, the next transaction receives a different XID, and protected Attendance / RoleAssignment rows remain invisible;
- SQLAlchemy pool-size-one reuse after rollback: the uncommitted capability row is absent after rollback, replaying its GUC cannot restore access, and a new Bootstrap succeeds;
- real PgBouncer **1.26.1** in **transaction pooling** mode with `default_pool_size = 1` and two distinct client sockets: the same PostgreSQL backend PID is reassigned between clients, a deliberately preserved session-scoped GUC remains present, but the new XID prevents the former capability from authorizing the second client; a valid second Bootstrap obtains a distinct token and resolves only its own Branch.

**Verified CI evidence:** GitHub Actions PR run `49638917292`, job `152880115396`, on commit `0d93306e6bacf5e0c2bafaa86292badbeb544eea` completed successfully against PostgreSQL 18.7 with the disposable PgBouncer 1.26.1 transaction pooler. The static catalogue suite passed **6/6** and the direct `hudoorak_app` PostgreSQL integration suite passed **58/58**; total **64/64**, with **zero skipped** and **zero failed** tests. The exact logs show all three new SQLAlchemy/PgBouncer pool tests passed. The PgBouncer start and cleanup steps also completed successfully. This proves the tested disposable pool configurations only; it does not close Gate B or authorize production changes.


## 5A. Follow-up backend PID / XID8 lifecycle proof — HUD-BE-04.53

The first PID/XID8 lifecycle follow-up is documented in [HUD-BE-04.53](HUD-BE-04.53-backend-pid-reuse-xid8-lifecycle-analysis-v0.1.md).

GitHub Actions run **49656010300**, job **152941477864**, commit **cb0104efcc390952193c40a33384513d8e556a39**:

- Static catalogue: **7/7 passed**.
- Direct `hudoorak_app` PostgreSQL integration: **63/63 passed**.
- Total: **70/70**, **0 skipped**, **0 failed**.
- PostgreSQL **18.7** and PgBouncer **1.26.1**; lifecycle test cases all passed.

The follow-up covers physical disconnect/reconnect, a deterministic synthetic PID collision with an old XID, an unassigned-XID read, synthetic values across the 32-bit XID boundary, and top-level XID behavior inside a savepoint. It does not claim that an OS-level PID recycle or a real 64-bit XID8 wraparound occurred. Cross-cluster backup/restore and clone invalidation remain unverified.

## 5B. Cross-cluster logical restore extension — HUD-BE-04.55

The cross-cluster extension is documented in [HUD-BE-04.55](HUD-BE-04.55-cross-cluster-capability-invalidation-design-v0.1.md).

Two separately initialized PostgreSQL **18.7** services are now used in CI. The test makes a custom-format logical dump of the source database and restores it into the second database using `pg_restore`. It excludes only the data row for `private_auth.deployment_gate`, while preserving the old Capability row and its stored PID, XID8 and generation.

The verified test proves:
- the source and target `system_identifier` values differ;
- the old Capability data, including its original XID8 and generation, is copied;
- the target gate row is absent, so old-token resolution and Bootstrap fail closed;
- a deterministic synthetic destination PID/XID8 match is constructed and the legacy tuple is shown to match;
- the missing gate still denies protected Attendance;
- a rolled-back preflight leaves the target gate absent and copied Capability intact;
- a fresh generation rejects the old Capability even while its row remains and its PID/XID8 are exactly aligned;
- copied Capability rows can be deleted under the fixture-only NOLOGIN restore operator;
- the direct application login cannot read/update the generation gate or assume the restore operator;
- a new Bootstrap succeeds after admission and sees only its intended Branch.

CI on commit `024bade91c172e9ff4ba05ed0d19521765927d75`:
- Push run **49717409362**, job **153152420460**.
- PR run **49717418668**, job **153152448640**.
- Static catalogue **9/9**; PostgreSQL integration **69/69**; total **78/78**, **0 skipped**, **0 failed**.

The PID/XID8 equality was forced synthetically by updating the copied disposable row to a PID and XID8 obtained from the target app transaction. This is not evidence that the destination naturally allocated the copied source XID8 or that an OS PID was naturally reused. No physical base-backup/PITR restore, physical sibling clone or HA promotion was tested. The fixture gate, generation column and restore-operator role are test-only; no production adaptation is approved.

## 6. CI and safety boundary

The dedicated workflow provisions PostgreSQL 18.7, a disposable database, a direct non-privileged `hudoorak_app` LOGIN and separate NOLOGIN owner roles. The integration suite refuses non-local hosts, unexpected database names and any app login other than `hudoorak_app`.

The workflow is allowed to create/drop only its disposable test schemas. It must never connect to the local development database or production.

## 7. Known proof limitations / next adversarial closure

A passing first run is necessary but not sufficient for Gate B. Review and extend coverage for:

- broader connection pool and proxy compatibility beyond the tested SQLAlchemy pool and PgBouncer 1.26.1 configuration; production pooler version, topology, authentication, server reset settings and deployment parameters remain unverified;
- logical dump/restore into a separately initialized PostgreSQL 18.7 cluster is verified by HUD-BE-04.55; physical base-backup/PITR recovery, physical sibling clone, HA promotion and production ingress orchestration remain unverified; the same-installation physical reconnect, synthetic PID-collision, unassigned-XID, 32-bit boundary and savepoint cases are covered by HUD-BE-04.53; an actual OS PID recycle and a real 64-bit XID8 wraparound are not claimed;
- cleanup/retention for expired capability rows;
- branch-scope is the only tenant context implemented by this prototype; organization-scope target Memberships are denied under the branch-only bootstrap contract and require a separate explicit design/proof before use;
- secret rotation and Session revocation races against in-flight protected work (the disposable test now verifies the shared Session lock and post-revocation denial; production command integration remains open);
- User suspension and credential-version reset races across every application state-changing path;
- savepoint rollback, whole-transaction rollback and cross-backend capability replay (the new pool tests additionally prove SQLAlchemy rollback invalidation and stale GUC denial after both pooled backend reuse and PgBouncer transaction reassignment);
- bootstrap SECURITY DEFINER owner, hardened search_path, PUBLIC EXECUTE revocation and direct-app EXECUTE grant checks;
- atomic rollback of the RoleAssignment row and its event when the request transaction is rolled back;
- full common lock ordering across every state-changing service path;
- SECURITY DEFINER ownership, search_path, PUBLIC revokes, exact EXECUTE grants and all RLS policies;
- the application RLS helper enforces tenant isolation only; application-level permission checks, approved role combinations and actor authority remain separate and are not enabled by this policy;
- the test-only `hudoorak_security_fn_owner` lifecycle policy is deliberately broad for its fixed-purpose SECURITY DEFINER routines and must be narrowed and re-reviewed before any production adaptation.

Do not claim these items closed unless specific adversarial PostgreSQL tests and logs prove them.

## 8. Production implementation remains blocked

No production ORM, Alembic, DDL, grants, RLS, SECURITY DEFINER functions, API authorization wiring, runtime service changes, or effective RBAC permissions are authorized by this prototype. Gate B remains OPEN until the integrated adversarial proof is complete and the required Security, Database, Institution Operations, Legal, Privacy and Audit approvals are recorded.

**Disposition:** the first SQLAlchemy pool-reuse and PgBouncer transaction-pooling adversarial slice is verified in the disposable CI setup. Continue with backend PID reuse / XID wraparound analysis, capability cleanup/retention and broader production-pool configuration review. Keep this child PR Draft and unmerged; do not merge it independently of PR #26 and its parent chain.
