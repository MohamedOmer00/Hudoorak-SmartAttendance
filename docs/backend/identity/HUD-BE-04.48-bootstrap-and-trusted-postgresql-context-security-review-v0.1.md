# HUD-BE-04.48 — Pre-tenant Bootstrap and Trusted PostgreSQL Context Security Review

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 / Gate B |
| Version | 0.1 |
| Date | 2026-12-15 |
| Status | ENGINEERING SECURITY REVIEW + SYNTHETIC POSTGRESQL PROOF; SECURITY / DATABASE APPROVAL REQUIRED |
| Baseline | HUD-BE-04.42, HUD-BE-04.43, HUD-BE-04.47, HUD-BE-04.38 |
| Target | PostgreSQL 18.x; disposable CI service 18.7 |
| Explicit exclusions | No production DDL, ORM, Alembic, role, grant, RLS policy, function, local database, API route, runtime change or RBAC activation |

## 1. Executive disposition

The original identity.resolve_session_bootstrap(p_session_secret_digest BYTEA) proposal is directionally sound for preventing broad pre-tenant table reads, but **a read-only resolver that returns tenant IDs does not solve the shared-login GUC threat**.

A direct hudoorak_app login may assign arbitrary custom settings. PostgreSQL transaction-local GUCs prevent settings from leaking into the next transaction; they do not prove who supplied the value or that the value corresponds to an authenticated Membership.

This review therefore separates two claims:

1. **Bootstrap confidentiality:** the shared application login should not receive direct SELECT on User, Session, Membership, Organization or Branch tables. A narrowly scoped SECURITY DEFINER entry point may return only the minimum Session/User/selected-Membership state.
2. **Tenant-context provenance:** RLS must not treat app.organization_id, app.branch_id or a similar caller-writable GUC as authority. The GUC may carry only an opaque pointer to a protected, transaction-bound database context record.

### Candidate advanced for review

A single fixed-purpose bootstrap function accepts only the Session-secret digest, resolves the selected context from persisted relationships, and **atomically creates a random capability record** in a private schema. It binds that record to:

- the current PostgreSQL backend PID;
- the current top-level transaction ID (xid8);
- one Session, one User and exactly one selected Membership;
- the persisted Organization/Branch scope and context version.

The function places the random capability UUID in a transaction-local custom GUC (app.request_context_id). RLS calls a separate fixed-purpose SECURITY DEFINER reader that accepts no caller-supplied tenant IDs and returns the protected scope only when the UUID, backend PID and current transaction ID all match.

All ordinary tenant GUCs are ignored by the policy. An arbitrary or malformed capability GUC has no matching protected row and therefore yields no tenant rows. A token from a prior transaction cannot be replayed because the transaction ID differs.

**This is a candidate architecture, not an approved production security boundary.** The synthetic PostgreSQL proof must pass, followed by full PTB, real identity-schema integration, race testing, cleanup/performance analysis and Security/Database approval.

## 2. What the repository evidence already proves

The existing mechanics test connects through a direct hudoorak_app LOGIN and confirms that the role can set arbitrary custom GUC values. Its six passing tests cover transaction-local visibility, commit/rollback cleanup, savepoint behavior and pool separation. The arbitrary-GUC test is explicitly a threat demonstration, not a security pass.

The existing SQLAlchemy UnitOfWork tests validate same-connection transaction behavior and domain subject binding, but they bind the supplied subject; they do not authenticate it from a real Session row or protect RLS against a caller forging the GUCs.

The existing HUD-BE-04.43 bootstrap proposal also correctly rejects broad direct identity-table SELECT, caller-supplied tenant IDs, tenant GUCs as pre-authentication evidence, and a table-owner / superuser / BYPASSRLS request connection.

## 3. PostgreSQL behavior relevant to the decision

- PostgreSQL documents SET / set_config as session settings that may be changed by users where the parameter permits it. Custom settings are therefore not cryptographic evidence of the authenticated application user or Membership.
- SECURITY DEFINER runs with the function owner's privileges. PostgreSQL requires careful hardening: a trusted search_path, schema-qualified relations, and revoking the default PUBLIC EXECUTE privilege in the same transaction as function creation and narrow grants.
- RLS is default-deny when enabled with no applicable policy. Superusers and BYPASSRLS roles always bypass it; table owners normally bypass it unless FORCE ROW LEVEL SECURITY is enabled. Function-owner roles must be NOLOGIN, non-owner, NOBYPASSRLS and least-privileged.

The exact PostgreSQL 18 references are listed in Section 11.

## 4. Threat model

| Actor / capability | Expected protection | Residual boundary |
|---|---|---|
| Database credential thief with only hudoorak_app credentials and no Session digest | Cannot directly enumerate identity tables; cannot mint a context without a valid 32-byte Session digest | Can execute explicitly granted application functions and any separately granted business SQL |
| Caller who can execute arbitrary SQL as hudoorak_app and can set arbitrary GUCs | Forged tenant GUCs and random/replayed context IDs do not widen RLS rows | A valid context already issued on that exact backend/transaction remains usable for that one context |
| Compromised FastAPI process handling an authenticated request | No protection claim | Process may observe the user's presented credential digest and can invoke the allowed bootstrap operation |
| Stolen valid browser Session secret | No protection claim from the DB context mechanism alone | Requires approved TLS, cookie, CSRF, session revocation and credential assurance controls |
| Superuser / database-owner compromise | Outside runtime-role boundary | Requires operational separation, privileged audit and infrastructure controls |
| Application bug that omits a tenant predicate | RLS can provide a second, transaction-bound check | Only for tables that actually have reviewed RLS policies and the helper is correctly used |
| SQL injection with access to a valid Session digest in request memory | Not prevented | The mechanism is not a defense against full application-process compromise |

The goal is narrower and defensible: **a stolen shared database password by itself must not allow a caller to invent a tenant identity by writing custom GUC values.**

## 5. Candidate trust chain

1. The browser sends the opaque Session secret through the separately approved HTTP cookie policy.
2. FastAPI hashes it to a 32-byte digest and opens the protected SQLAlchemy UnitOfWork transaction.
3. The direct hudoorak_app login calls only identity.resolve_session_bootstrap(:digest).
4. The function runs under a dedicated NOLOGIN owner. It checks session_user = 'hudoorak_app', validates the digest length, resolves the unique Session, validates User credential state, joins the selected Membership by both Membership ID and User ID, and checks Organization/Branch status.
5. The function issues one random capability UUID and inserts a protected context row with the current pg_backend_pid() and pg_current_xact_id(). The unique (backend_pid, transaction_id) key prevents a second Membership from being bound in the same transaction.
6. The function writes only the opaque capability UUID into transaction-local app.request_context_id and returns a minimal identity/context record.
7. RLS invokes private_auth.current_request_context(). The helper reads the capability row only when the token, backend PID and current transaction ID match.
8. Tenant policies compare the trusted helper's result with the row's persisted Organization/Branch columns. They do not compare against app.organization_id, app.branch_id or app.scope_kind.
9. The same physical backend and transaction carry the bootstrap and every protected query/write. Commit or rollback ends the transaction binding.

The capability is a pointer, not an independently signed tenant claim. Its authority comes from the protected server-side row. Random UUIDv4 generation is used to make guessing another capability impractical; the private table and function grants prevent direct creation or enumeration by the application login.

## 6. Database role and privilege separation

Synthetic proof roles:

| Role | Login | Required rights |
|---|---:|---|
| hudoorak_app | YES | Function EXECUTE, schema USAGE and only explicit business-table privileges; never direct identity/context table reads |
| hudoorak_identity_owner | NO | Owns synthetic User/Session/Membership tables; not used by application |
| hudoorak_tenant_owner | NO | Owns synthetic Organization/Branch tables |
| hudoorak_context_owner | NO | Owns private context table |
| hudoorak_bootstrap_fn_owner | NO | Narrow column SELECT on identity/tenant tables and narrow INSERT on the private context table |
| hudoorak_context_fn_owner | NO | Narrow SELECT on the private context table for the RLS helper |
| hudoorak_data_owner | NO | Owns the synthetic attendance table with RLS forced |

Every function-owner role is NOSUPERUSER, NOCREATEDB, NOCREATEROLE, NOREPLICATION, NOBYPASSRLS and is not a member of hudoorak_app or another privileged role. The app must not be able to SET ROLE to any function/table owner.

No application role receives direct SELECT/INSERT/UPDATE/DELETE on the private context table. The bootstrap function and RLS helper use separate fixed-purpose security-definer roles. No generic SQL execution helper is allowed.

## 7. Required function hardening

identity.resolve_session_bootstrap(BYTEA):

- only one 32-byte digest input; no caller-supplied User, Membership, Organization, Branch, role or permission identifiers;
- exact unique digest lookup;
- a fixed, schema-qualified query and bounded output;
- no dynamic SQL and no raw secret/digest returned;
- SECURITY DEFINER with SET search_path = pg_catalog, pg_temp and all application relations schema-qualified;
- explicit check of session_user = 'hudoorak_app' for the direct-login pilot;
- a minimal server-side state check including Session revocation/expiry, User account/credential version, selected Membership ownership/state, and Organization/Branch status;
- one context binding per backend and top-level transaction;
- same-transaction default PUBLIC revoke and narrow EXECUTE grant.

private_auth.current_request_context():

- no tenant ID or role arguments;
- SECURITY DEFINER, separate NOLOGIN owner with read-only access to the protected context table;
- resolves a capability only for the caller's current backend PID and current transaction ID;
- returns only the scope columns required by RLS;
- arbitrary and malformed GUC values return no row, not a cast error or fallback context.

Neither function is an HTTP/OpenAPI operation.

## 8. Lifecycle, cleanup and transaction requirements

- Context issue and GUC set are one transaction. A rollback removes the inserted context row and rolls back all protected writes.
- The unique backend/transaction key prevents a second context from being bound in one transaction.
- The capability row remains in the private table after commit, but it is unusable in later transactions because the top-level transaction ID no longer matches.
- **Stale-row cleanup is an open production requirement.** The prototype uses a disposable database and does not implement a scheduled janitor. Production design must define bounded cleanup of committed stale capability rows, behavior for long-running/prepared transactions, metrics and retention. Request transactions must not use two-phase commit.
- The same transaction must encompass Session/Membership revalidation, the tenant query/write, and required audit writes. Statement pooling or connection switching between bootstrap and protected work is forbidden. A transaction-pooling proxy is acceptable only if it guarantees the same backend for the entire explicit transaction.
- The positive authorization path currently proves Branch scope. NONE and PLATFORM context forms are explicitly rejected by the tenant resolver. Organization-scope policy, cookie/CSRF, idle/absolute-expiry edge policies beyond the tested examples, full Session lifecycle and proxy topology remain open.
- Concurrency must later prove the agreed User → Membership → Session → RoleAssignment lock order and no stale context after suspension, revocation or context switching. The synthetic prototype does not claim to close that race gate.

## 9. Synthetic PostgreSQL proof

The companion fixture and test suite use only:
- a disposable PostgreSQL 18.7 CI database named hudoorak_trusted_context_test;
- synthetic identity, tenant, private_auth and app_data schemas;
- a separate CI postgres connection for role/schema setup and teardown;
- application assertions through a direct hudoorak_app LOGIN (no SET ROLE);
- non-privileged app and NOLOGIN function-owner roles.

The tests are designed to verify:
- direct app login and role attributes;
- no direct app reads of User/Session/Membership/private-context tables;
- only narrowly granted bootstrap/context helper functions;
- a valid Session digest resolves one selected Branch Membership;
- arbitrary Organization/Branch GUC values cannot widen RLS;
- arbitrary/malformed context capability values fail closed;
- a capability cannot be replayed in a later transaction;
- a transaction cannot switch to a second Membership;
- unknown, malformed, revoked, expired, credential-stale and inactive-state Session paths fail closed;
- another Membership of the same User does not contribute authority;
- temp-object shadowing cannot redirect schema-qualified SECURITY DEFINER queries;
- the application cannot SET ROLE to a function owner or directly insert private context rows.

**Evidence status: PASSED in the disposable CI proof only.** Latest branch-head GitHub Actions run **49586357200**, job **152691299368**, completed successfully on PostgreSQL 18.7. The static contract/fixture suite passed **10/10 checks**, and the direct `hudoorak_app` integration suite passed **23/23 tests** — **33 passing checks/tests total**. The evidence includes direct-table denial; narrowly scoped function EXECUTE and column privileges; NOLOGIN/non-privileged non-owner function roles; fixed `SECURITY DEFINER` ownership and search path; caller-forged ordinary GUC rejection; random/malformed/replayed capability rejection; NONE/PLATFORM rejection from tenant context; exact single-Membership scope; expiry/revocation/credential-version checks; and a concurrent Membership-suspension test proving the synthetic advisory-lock convention serializes with the in-flight bootstrap. The PostgreSQL ERROR log entries are expected negative-test evidence, not test-run failures. Both suites ended with `Ran 10 tests ... OK` and `Ran 23 tests ... OK`.

This passing suite validates only the synthetic PostgreSQL Branch-scope proof and its tested negative cases. It does **not** complete the full PTB-01..24 matrix, bind to the actual approved identity schema, validate production ORM/API adapters, prove all identity races, solve stale capability cleanup, approve the deployment proxy/session topology, or close the shared-GUC security decision. Security/Database approvals and formal Gate B remain open.

## 10. Work disposition

| Work item | Status |
|---|---|
| Re-read HUD-BE-04.43 and existing PostgreSQL GUC mechanics evidence | COMPLETED |
| Identify why the read-only bootstrap proposal does not solve GUC forgery | COMPLETED |
| Advance transaction-bound private capability pointer as candidate | ENGINEERING RECOMMENDATION; SECURITY / DATABASE REVIEW REQUIRED |
| Synthetic PostgreSQL direct-login adversarial proof | PASSED — run 49586357200/job 152691299368; 23 PostgreSQL + 10 static checks on disposable PG 18.7 |
| Formal approval of bootstrap/context functions, their owners, exact grants and RLS helper | OPEN — synthetic candidate proof passed, no production approval |
| Full PTB-01..24 verification | OPEN — current direct-login synthetic proof covers a subset only |
| Production context/RLS design | OPEN |
| Real identity-schema integration and RoleAssignment FK binding | NEXT ENGINEERING WORKSTREAM; no production ORM/Alembic until physical contract and Security/Database gates approve |
| ORM / Alembic | NOT AUTHORIZED |
| Effective RBAC grants | NOT AUTHORIZED |

## 11. PostgreSQL references

1. PostgreSQL 18 — Setting Parameters: https://www.postgresql.org/docs/18/config-setting.html
2. PostgreSQL 18 — CREATE FUNCTION: https://www.postgresql.org/docs/18/sql-createfunction.html
3. PostgreSQL 18 — Row Security Policies: https://www.postgresql.org/docs/18/ddl-rowsecurity.html
4. PostgreSQL 18 — Role Attributes: https://www.postgresql.org/docs/18/role-attributes.html
5. PostgreSQL 18 — System Information Functions: https://www.postgresql.org/docs/18/functions-info.html
6. PostgreSQL 18 — UUID Functions: https://www.postgresql.org/docs/18/functions-uuid.html

## 12. Approval questions reserved for Security / Database owners

The following are not engineering assumptions and must be recorded as explicit approvals before production DDL:

- Is the private transaction-bound capability table acceptable as the trusted RLS context source?
- Are the two narrowly scoped SECURITY DEFINER roles/functions and their exact column privileges acceptable?
- Is the session_user = 'hudoorak_app' constraint appropriate for the pilot deployment and connection proxy topology?
- What bounded janitor/retention mechanism removes committed stale context rows, and how are prepared transactions prohibited/monitored?
- What is the approved lock protocol for Session/User/Membership/Organization/Branch state changes and the bootstrap read?
- Does the Organization-scope and Platform path require different context helpers or a separate resolver?
- Are the residual threats in Section 4 acceptable for the pilot, or must the deployment use per-tenant database roles / a stronger trusted connection broker?

**Conclusion:** ordinary custom GUCs are not trusted claims. The private transaction-bound capability candidate is a concrete way to make the GUC a non-authoritative pointer and to let RLS retrieve context from protected database state. It is advanced for adversarial PostgreSQL proof and Security/Database review only. Formal Gate B remains OPEN/BLOCKED.
