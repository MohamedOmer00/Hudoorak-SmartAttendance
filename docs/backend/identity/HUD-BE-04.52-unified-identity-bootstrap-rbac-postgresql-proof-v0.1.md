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

- `private_auth.request_contexts`, with a unique backend PID + top-level transaction ID binding;
- `identity.resolve_session_bootstrap(bytea)`, a fixed-purpose SECURITY DEFINER resolver restricted to the direct `hudoorak_app` login;
- `private_auth.current_request_context()`, which treats the request GUC only as an opaque capability identifier and verifies backend + transaction binding;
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
- RoleAssignment policy-helper SECURITY DEFINER owner, fixed search_path, exact app EXECUTE grant and PUBLIC EXECUTE revocation.

**Verified CI evidence:** GitHub Actions PR run `49627311482`, job `152838553208`, on commit `406ae68fd8f12f9fc1cfdd586c10ca65a306d362` completed successfully against PostgreSQL 18.7. The static catalogue suite passed **5/5** and the direct `hudoorak_app` PostgreSQL integration suite passed **55/55**; total **60/60**, with **zero skipped** and **zero failed** tests. The logs verify the RoleAssignment table has both RLS enabled and FORCE RLS, the policy helper has the expected SECURITY DEFINER owner and fixed search_path, PUBLIC EXECUTE is revoked, and the direct app login has only the intended helper EXECUTE grant. The two adversarial RoleAssignment RLS tests passed. Workflow cleanup completed. This confirms the disposable RLS proof only; it does not close Gate B or authorize production changes.

## 6. CI and safety boundary

The dedicated workflow provisions PostgreSQL 18.7, a disposable database, a direct non-privileged `hudoorak_app` LOGIN and separate NOLOGIN owner roles. The integration suite refuses non-local hosts, unexpected database names and any app login other than `hudoorak_app`.

The workflow is allowed to create/drop only its disposable test schemas. It must never connect to the local development database or production.

## 7. Known proof limitations / next adversarial closure

A passing first run is necessary but not sufficient for Gate B. Review and extend coverage for:

- connection pool and proxy backend reuse / transaction-pooling behavior;
- rollback and savepoint capability invalidation;
- backend PID reuse and XID wraparound assumptions;
- cleanup/retention for expired capability rows;
- branch-scope is the only tenant context implemented by this prototype; organization-scope target Memberships are denied under the branch-only bootstrap contract and require a separate explicit design/proof before use;
- secret rotation and Session revocation races against in-flight protected work (the disposable test now verifies the shared Session lock and post-revocation denial; production command integration remains open);
- User suspension and credential-version reset races across every application state-changing path;
- savepoint rollback, whole-transaction rollback and cross-backend capability replay;
- bootstrap SECURITY DEFINER owner, hardened search_path, PUBLIC EXECUTE revocation and direct-app EXECUTE grant checks;
- atomic rollback of the RoleAssignment row and its event when the request transaction is rolled back;
- full common lock ordering across every state-changing service path;
- SECURITY DEFINER ownership, search_path, PUBLIC revokes, exact EXECUTE grants and all RLS policies;
- the application RLS helper enforces tenant isolation only; application-level permission checks, approved role combinations and actor authority remain separate and are not enabled by this policy;
- the test-only `hudoorak_security_fn_owner` lifecycle policy is deliberately broad for its fixed-purpose SECURITY DEFINER routines and must be narrowed and re-reviewed before any production adaptation.

Do not claim these items closed unless specific adversarial PostgreSQL tests and logs prove them.

## 8. Production implementation remains blocked

No production ORM, Alembic, DDL, grants, RLS, SECURITY DEFINER functions, API authorization wiring, runtime service changes, or effective RBAC permissions are authorized by this prototype. Gate B remains OPEN until the integrated adversarial proof is complete and the required Security, Database, Institution Operations, Legal, Privacy and Audit approvals are recorded.

**Disposition:** run the unified disposable CI proof, inspect all logs and failures, then repair the prototype until every required test passes. Do not merge this child PR independently of PR #26 and its parent chain.
