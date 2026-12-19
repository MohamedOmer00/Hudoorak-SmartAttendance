# HUD-DB-02 — PostgreSQL 18 Database Roles, RLS and Runtime Boundaries

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Version | 0.1 |
| Status | SECURITY ARCHITECTURE PROPOSAL — NOT EXECUTABLE |
| Target | PostgreSQL 18.x |
| Related | HUD-DB-01; HUD-BE-04.11; HUD-BE-04.27; AUTH-OPEN-01/12/14 |

## 1. Core decision

Separate three authorization layers:

1. **Database privileges (GRANT/REVOKE):** which database operations a service account may issue against a schema/table/function.
2. **Row-Level Security (RLS):** which rows that database role may see or modify under a trusted transaction context.
3. **Application authorization (RBAC + resource relationships):** whether the authenticated User may perform a specific business action on a specific resource.

These layers are complementary. RLS is not a replacement for the AuthorizationPort, and a role label is not a database privilege.

## 2. Proposed PostgreSQL role groups

The names below are proposals, not yet-created cluster roles.

| Role | LOGIN | Intended responsibility | Must not have |
|---|---:|---|---|
| hudoorak_owner | NO | Own schemas, tables, policies and reviewed security functions | Routine application connections |
| hudoorak_migrator | YES, tightly controlled | Apply signed/reviewed Alembic migrations; assume owner role only during deployment | SUPERUSER, CREATEDB, CREATEROLE, REPLICATION, BYPASSRLS for routine access |
| hudoorak_runtime | NO | Group role holding explicit runtime object privileges | CREATE on schemas, ownership, broad grant option |
| hudoorak_app | YES | FastAPI connection identity; member of runtime privilege group | SUPERUSER, CREATEDB, CREATEROLE, REPLICATION, BYPASSRLS, schema CREATE |
| hudoorak_worker | YES, separate secret | Narrow outbox/import/background task operations | Interactive administrator powers or unrestricted table access |
| hudoorak_readonly | NO | Optional reporting privilege group with reviewed views | INSERT, UPDATE, DELETE, TRUNCATE or base-table bypass |

Rules:
- Application users (Student, Doctor, Supervisor, Institution Manager, Platform Admin) are not PostgreSQL LOGIN roles.
- Do not create one PostgreSQL account per web user or per institution for the pilot.
- Runtime role membership must be explicit; grant no privileges through PUBLIC.
- Use separate secrets and connection pools for API, worker, migration and backup services.
- Keep backup credentials under pgBackRest/operations ownership; never reuse the FastAPI database credential.

## 3. Schema ownership and namespace hardening

Proposed object ownership:

- hudoorak_owner owns identity, security and future auth schemas.
- The existing audit schema/table ownership is reviewed before any ownership change; do not transfer inherited Gate Attendance objects automatically.
- public remains the namespace for the existing legacy Organization, Branch and Student objects during compatibility.
- hudoorak_app receives USAGE and explicit object privileges only; it receives no CREATE on public, identity, audit, security or auth.
- New ORM metadata and raw SQL must schema-qualify legacy and new objects.

Review the existing database before revoking PUBLIC CREATE on public. PostgreSQL 15+ changed the fresh-database default, but upgraded databases may retain older grants. Check effective ACLs before making a change.

Keep the runtime search_path minimal and deterministic. Prefer schema-qualified references and an application role search_path containing only trusted schemas (or pg_catalog alone where all application objects are schema-qualified). No schema writable by an untrusted role may appear before trusted objects.

For every SECURITY DEFINER function:
- use a dedicated NOLOGIN owner with only the required object rights;
- set a fixed safe search_path that excludes user-writable schemas and places pg_temp last;
- schema-qualify referenced objects;
- revoke EXECUTE from PUBLIC in the same migration transaction;
- grant EXECUTE only to the specific runtime role;
- test malformed input, tenant crossover and privilege escalation.

Do not introduce SECURITY DEFINER merely to make an RLS policy work. Each such function needs a threat review.

## 4. RLS policy foundation

RLS is mandatory for reviewed tenant-scoped identity, membership, admission and audit relations where direct table access is granted.

For protected tenant tables:
- enable RLS;
- use FORCE ROW LEVEL SECURITY where compatible with migration/operations workflows;
- create separate SELECT and write policies;
- every INSERT/UPDATE policy includes a correct WITH CHECK condition;
- no applicable policy means default deny;
- do not create a broad PUBLIC policy;
- deny access when tenant context is missing, invalid, stale or inconsistent;
- test both positive and negative access as hudoorak_app, not as table owner or superuser.

PostgreSQL table owners normally bypass RLS unless FORCE ROW LEVEL SECURITY is applied. Superusers and roles with BYPASSRLS bypass RLS regardless. Therefore hudoorak_app must never own protected tables and must never have BYPASSRLS/SUPERUSER.

## 5. Request context contract

Candidate transaction-local context:

| Context | Source of truth | Client authority |
|---|---|---|
| app.user_id | Authenticated server-side session | None |
| app.membership_id | Selected Membership loaded and verified against User | Opaque selector only; server revalidates |
| app.organization_id | Membership's persisted Organization FK | None |
| app.branch_id | Membership's persisted Branch FK or an explicitly authorized operation context | None |
| app.policy_version | Approved server-side policy version | None |
| app.request_id | Server-generated request correlation ID | None |

The API must establish context only after session authentication and Membership ownership/state/scope verification. Set it transaction-locally (equivalent to set_config(..., true)) after BEGIN, and clear it automatically with COMMIT/ROLLBACK. Never use session-global SET for pooled connections.

The browser must never supply app.user_id, app.organization_id, app.branch_id, permission lists or role names as authority. A submitted membership_id is only a request to select a context; the server must prove ownership and current status.

**Important threat boundary:** custom PostgreSQL GUC values are not cryptographically protected. A client who can execute arbitrary SQL using the shared runtime database credential may be able to set them. Transaction-local GUC context is therefore defense-in-depth against accidental query omissions and ordinary tenant scoping mistakes; it is not, by itself, a security boundary against SQL injection or a compromised backend credential. Keep database credentials server-side, use parameterized queries, restrict database network access, minimize runtime grants, and review any signed/validated context mechanism before claiming stronger isolation.

## 6. Table-family RLS policy intent

| Data family | Candidate row boundary | Additional rule |
|---|---|---|
| identity.users | Self row for ordinary self-service operations | System onboarding/support paths require separately reviewed service boundary; no global user directory |
| identity.user_contacts | Own contacts only for self-service | Raw contact data is sensitive; verification/recovery paths need narrowly scoped access |
| identity.memberships | The authenticated User's own memberships; institution admin reads only within approved organization scope | Selected context does not let one Membership read another's data |
| identity.employees | Approved organization/branch scope | Suspended/ended employee must not authorize staff requests |
| identity.student_identity_links | Exact organization and authorized Student/User relationship | Do not expose cross-user linking or identity proof details |
| identity.admission_* | Organization/source scoped | Import worker has narrow ingest permissions; normal app role cannot read secrets or raw rows |
| audit.audit_events | Explicit PLATFORM / ORGANIZATION / BRANCH scope | Platform reads are separate from tenant reads; every audit read is itself governed |
| security.* | No general table access for ordinary app routes | Access via narrowly reviewed application services or views after AUTH-OPEN-12 |

RLS does not define which business action is allowed. For example, visibility of a Branch row does not imply permission to correct attendance at that Branch.

## 7. Runtime privilege model

Grant object privileges by allowlist, not by schema-wide ALL PRIVILEGES.

The FastAPI app role should not receive:
- CREATE on any schema;
- ownership of schemas, tables, sequences or functions;
- ALTER/DROP/TRUNCATE/TRIGGER/REFERENCES or MAINTAIN;
- role creation, database creation, replication or admin options;
- direct unrestricted write to append-only audit history;
- direct writes to role/permission catalogue tables;
- direct access to credential/session/MFA secrets unless a separately reviewed adapter needs it.

State-changing workflows should use reviewed application services. If a database function is introduced as a narrow command boundary, give it only the required rights and test its search_path, SQL injection and row-scope behavior.

## 8. RLS context and connection-pool lifecycle

For each request:
1. begin a database transaction;
2. authenticate the session in the application boundary;
3. load and revalidate the selected Membership;
4. set transaction-local context using parameterized values;
5. execute the protected query/command;
6. commit business state, audit and idempotency state atomically where required;
7. dispatch notifications/outbox work only after commit;
8. on any exception, rollback and ensure the connection returns to the pool without tenant state leakage.

Tests must deliberately reuse the same pooled connection across two different tenant contexts and then with no context; the second request must not inherit the first request's scope.

## 9. Separation of human and machine identities

- Human web requests use User + server-side Session + one selected Membership + AuthorizationPort.
- Device requests use DeviceAuthenticatorPort and a device-specific principal.
- Background workers use separate workload credentials and narrow table/function privileges.
- Migration and backup credentials are separate from all runtime identities.
- A device token never creates a human User principal or a role assignment.

## 10. Mandatory PostgreSQL security tests

| Test family | Required evidence |
|---|---|
| Role attributes | App is LOGIN only; NOBYPASSRLS; not owner; no CREATEDB/CREATEROLE/REPLICATION/SUPERUSER |
| Schema ACL | App cannot CREATE in public, identity, audit, security or auth |
| Object grants | Exact allowlist; no unintended table/sequence/function grants through PUBLIC |
| RLS default deny | Missing context returns no tenant rows / rejects writes |
| Cross-tenant SELECT | Organization A cannot read Organization B |
| Cross-tenant INSERT/UPDATE | Row cannot be created/moved into another tenant |
| Branch boundary | Branch A cannot read or write Branch B/sibling Branch |
| Membership selection | Other User's, suspended or ended Membership denied |
| Connection pool | Context never leaks after commit, rollback, timeout or exception |
| Audit scope | Tenant role cannot read PLATFORM events; PLATFORM read requires explicit authority |
| Security definer | Fixed search_path; no PUBLIC EXECUTE; no caller-controlled owner/scope |
| Runtime DB compromise boundary | Documented SQL-injection threat tests; do not claim GUC alone defeats arbitrary SQL |
| Owner/BYPASS controls | Verify privileged roles are separately controlled and never used by FastAPI |

No RLS policy should be marked production-ready until these tests execute against disposable PostgreSQL 18.x under the actual runtime database role.

## 11. Implementation gates

Before creating roles or enabling RLS:
1. verify exact PostgreSQL version and existing database roles/ACLs;
2. verify current ownership of public, audit and legacy objects;
3. run the RG-04 read-only Student/Branch preflight on disposable data;
4. approve the physical ERD and audit/legal-hold model;
5. approve authentication/session context and revocation consistency;
6. define canonical permission catalogue and AUTH-OPEN-12 authority;
7. review every RLS table family and its non-tenant/self-service exception;
8. create an idempotent, reviewed bootstrap/migration with rollback/forward-recovery plan;
9. test with non-owner runtime roles and inspect effective privileges.

## 12. Conclusion

PostgreSQL supplies object privileges and RLS, but business roles such as Student, Doctor, Supervisor, Institution Manager and Platform Admin must be evaluated by the Hudoorak authorization service. Use a non-owner, NOBYPASSRLS application role, explicit grants, transaction-local tenant context and tested RLS as defense-in-depth. Do not create production roles or policies until the database inventory, physical model and authorization contract are approved.


## 13. PostgreSQL 18 primary references

The design follows the PostgreSQL 18 documentation for:
- Row security policies and default-deny behavior: https://www.postgresql.org/docs/18/ddl-rowsecurity.html
- CREATE POLICY USING / WITH CHECK semantics: https://www.postgresql.org/docs/18/sql-createpolicy.html
- Role attributes, including LOGIN, CREATEROLE, CREATEDB and BYPASSRLS: https://www.postgresql.org/docs/18/role-attributes.html
- Schema search_path and namespace trust: https://www.postgresql.org/docs/18/ddl-schemas.html
- Default privileges for future objects: https://www.postgresql.org/docs/18/sql-alterdefaultprivileges.html
- Safe SECURITY DEFINER function design: https://www.postgresql.org/docs/18/sql-createfunction.html

The documentation explicitly states that superusers and BYPASSRLS roles bypass RLS, table owners normally bypass unless FORCE ROW LEVEL SECURITY applies, and writable schemas in search_path create object-shadowing risk. Recheck these references against the exact PostgreSQL major version used for deployment.


## 14. Read-only database privilege inventory script

Added `scripts/preflight/pg18_security_acl_rls_preflight.sql`.

It checks, without changing the database:
- database owner and database ACL;
- LOGIN, SUPERUSER, CREATEDB, CREATEROLE, REPLICATION and BYPASSRLS role attributes;
- role memberships and PostgreSQL 16+ INHERIT/SET/ADMIN membership flags;
- schema and relation owners/ACLs;
- RLS enabled/forced flags and existing policies;
- default privileges for future objects;
- SECURITY DEFINER function settings/ACLs without printing function bodies;
- role/database-specific search_path settings.

It requires PostgreSQL 18.x, runs in REPEATABLE READ READ ONLY, checks transaction_read_only=on and ends with ROLLBACK. It does not create roles, grant/revoke privileges, enable RLS or alter any object. It is **not executed**. Run only against an approved disposable PostgreSQL 18.x database or an explicitly authorized read-only audit target. Missing catalog visibility is an evidence gap; do not grant elevated roles merely to make the report complete.

## 15. Executed PostgreSQL 18 preflight results and isolation evidence gap — 2026-12-15

Both scripts referenced in Sections 14 and HUD-BE-04-13 were executed by the project owner against the disposable hudoorak_migration_test database on PostgreSQL 18.7. Each completed with psql exit code 0, ran in REPEATABLE READ READ ONLY mode, and ended with ROLLBACK. No object, role, grant, policy or data was changed. The separate hudoorak_dev database was not used.

### 15.1 Student/tenant catalog result

The Student/Organization/Branch preflight returned zero invalid or duplicate rows and reported the inspected constraints as validated. However, the database contained zero Student rows. These zero counts therefore do not prove row-level integrity against representative data. Repeat this inventory with approved synthetic fixtures containing at least two Organizations and multiple Branches per Organization; include both valid rows and deliberately rejected cross-tenant relationship attempts in a rolled-back test transaction.

### 15.2 Security/ACL/RLS catalog result

The security inventory was executed as postgres. Its effective privilege diagnostics for current_user describe that privileged audit login rather than hudoorak_app; do not interpret audit_login_has_create = true as app schema CREATE. Direct schema ACL entries showed hudoorak_app had USAGE and no CREATE on public and audit; PUBLIC had USAGE but no CREATE on public.

The application, worker, migrator, owner, runtime and readonly roles had no SUPERUSER, CREATEDB, CREATEROLE, REPLICATION or BYPASSRLS attributes. The postgres login is privileged and must not be used by the application. The app and worker inherit the NOLOGIN runtime group; the migrator is NOINHERIT and may SET ROLE to owner.

Only two RLS policies were present in the inventory: audit.audit_events and public.retention_holds. Both apply to hudoorak_app and filter only scope_type = 'BRANCH' in USING/WITH CHECK. RLS was enabled but not forced. This blocks non-BRANCH scope for the app role but does not filter by tenant Organization, Branch, User or Membership. No default privileges, SECURITY DEFINER functions or role/database-specific search_path settings were found at the inspected revision.

Other tenant-bearing application tables had object grants but no tenant RLS policy in this inventory. Object grants alone do not provide row-level isolation.

### 15.3 Decision and next step

Keep the existing database grants and policies unchanged at this point. The evidence does not yet justify an additional grant, revoke or RLS migration. First define the server-established context and exact policy for every tenant-bearing table, then run the supplemental TISO-T01..TISO-T21 suite proposed in HUD-BE-04.18 Section 17 as the real non-owner application login. The design must also account for the custom-GUC threat boundary already documented in Section 5: transaction-local GUCs are defense-in-depth against accidental query omissions, not proof against arbitrary SQL under a compromised shared credential.

No role, privilege, RLS policy, schema, table, migration or runtime code was changed by this review. This addendum is evidence and design review only; it is not production security approval.


## 16. Synthetic tenant-isolation probe results — 2026-12-15

PR #9 adds `tests/test_tenant_isolation_postgres.py`, which creates synthetic tenant records and reads them through a direct `hudoorak_app` login. It does not impersonate the role with `SET ROLE`, and its target guard only permits local allowlisted disposable databases at Alembic head `20261214_perm01`.

CI push run #129 and pull-request run #130 passed with 102 discovered tests and 4 expected failures. The synthetic fixture contains two Organizations, two Branches per Organization, four Students, four branch audit events and four branch retention holds. The baseline confirms all 18 tenant-owned fixture rows (2 + 4 + 4 + 4 + 4) are visible to `hudoorak_app` without context.

Four expected failures expose unresolved boundaries:
- fail-closed behavior when context is missing;
- Organization context filtering;
- Branch context filtering for Branch, Student, audit and hold rows;
- rejection of a Student whose Organization does not own its selected Branch.

The context probes set candidate transaction-local `app.organization_id` and `app.branch_id` values solely to test the proposed DB-02 predicate contract. This does not prove that FastAPI authenticates a User, validates a Membership, or establishes trusted context. The existing BRANCH-only audit/hold policies still do not select a tenant, and the other tenant tables currently have no corresponding tenant RLS policies.

The evidence does not justify changing GRANTs or RLS yet. First complete the trusted request-context/Membership contract and expand TISO coverage for write operations, connection-pool reuse, forged scope, audit/hold authorization and the SQL-injection threat boundary. PR #9 is Draft, open and unmerged; the user's local Windows database has not yet been run through this suite. RG-04 remains BLOCKED.


## 17. Current identity runtime integration evidence and production boundary — 2026-12-19

The later identity runtime integration branch `feature/hudoorak-ptb09-11-20-21-23-runtime-integration-v2` now has a verified synthetic PostgreSQL 18.7/PgBouncer test slice. The code-evidence revision `03dda104109758fb21cba819500601209470b06b` passed CI run [50482744030](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50482744030), and later documentation/CI-only head `093061b59e6d89270c81ee9381d955cdb315a506` passed [50483263184](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50483263184). The most recent documentation/trigger head `577f4c538f65eacf97757249da66b31126008fcb` also passed [50484257864](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50484257864): 8 FastAPI login/session, 31 Argon2id, 11 Attendance session-binding and 88 PostgreSQL/RLS/PgBouncer tests. The implementation slice includes Organization-scope/account-only context, verified-login session issuance, digest-only persistence, lifecycle authorization and concurrency cases.

This synthetic fixture evidence does not resolve the production inventory findings in Sections 15–16. In particular:

- It does not prove that every existing production tenant-bearing object in `public`, `audit`, `identity`, `tenant`, or any other deployed schema has an approved RLS policy and exact grant boundary.
- It does not prove that legacy Student/Attendance, audit and retention tables are wired to the same authoritative production request context as the new canonical identity fixture.
- It does not authorize modifying the existing BRANCH-only policies or adding grants/RLS policies in any actual database.
- It does not prove complete role grants/effective privileges for production worker, readonly, migrator, owner and runtime principals.
- It does not replace a fresh read-only target inventory, positive/negative tests as the actual production non-owner app login, or formal Security/Database review.

The current production closure artifacts and owners are tracked in [HUD-G1 Gate B Production Evidence Register](../security/HUD-G1-GATE-B-EVIDENCE-REGISTER.md). Until its GB-01..GB-07 acceptance criteria are satisfied, Gate B remains OPEN / BLOCKED. The existing preflight script is a read-only inventory tool only; a successful run is not itself a security pass.

No production schema, role, grant, RLS policy, migration, or data was changed by this addendum.
