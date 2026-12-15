# HUD-BE-04.43 — Pre-tenant Session Bootstrap Security Design

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 / Tenant Context |
| Version | 0.1 |
| Status | RECOMMENDED SECURITY DESIGN; SECURITY / DATABASE REVIEW REQUIRED; NOT IMPLEMENTED |
| Parent review | HUD-BE-04.42 — Physical User / Session / Membership Schema Review |
| Database target | PostgreSQL 18.x |
| Application principal | Direct hudoorak_app LOGIN |
| Explicit exclusions | No SQL function, GRANT/REVOKE, RLS policy, role, ORM, migration, DB change, FastAPI activation or production credential |

## 1. Decision summary

**Recommend one narrow PostgreSQL SECURITY DEFINER read function as the only pre-tenant bootstrap entry point.**

The function accepts only the digest of the browser's opaque Session secret and returns at most one minimal authoritative identity/context record. It does not accept User ID, Membership ID, Organization ID, Branch ID, role, permission, or context version as caller-selected authority.

The function runs under a dedicated NOLOGIN function-owner role that:

- is not a superuser;
- does not have BYPASSRLS;
- does not own the identity or tenant tables;
- is not granted to hudoorak_app or any other login role;
- has only the narrowly required read privileges on allow-listed columns;
- has no INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, schema CREATE, or role-management privileges;
- owns only this one bootstrap function.

The application role receives EXECUTE on this one function only. It receives no direct SELECT privilege on User, Session, Membership or other identity bootstrap tables.

This is a design recommendation for Gate B. It is **not** approval to create the function or change privileges. The exact privilege and RLS DDL belongs to a later authorized database-security change.

## 2. Why a pre-tenant boundary is required

The request must resolve identity before a trusted Organization / Branch context exists:

1. Browser presents the opaque Session secret.
2. FastAPI hashes the secret.
3. The database resolves the digest to a Session.
4. The database joins the Session's User and selected Membership.
5. FastAPI validates the server-resolved state and constructs the AuthorizationSubject.
6. Only then can the UnitOfWork bind the resolved tenant context for the rest of the request.

This order creates a bootstrap problem: a policy that requires tenant context cannot be the only way to read the Session and Membership needed to establish that context.

The existing PostgreSQL mechanics probe also demonstrated that a direct hudoorak_app login can assign arbitrary custom GUC values. Therefore:

- a caller-set app.organization_id or app.branch_id is not identity proof;
- setting tenant GUCs before authenticating the Session is rejected;
- a query that accepts caller-supplied User / Membership / tenant IDs is rejected;
- a broad SELECT grant on identity tables to the application role is rejected;
- owner, superuser, migrator or BYPASSRLS connections for application request resolution are rejected.

## 3. Options considered

| Option | Decision | Reason |
|---|---|---|
| Grant hudoorak_app SELECT on all Users / Sessions / Memberships | REJECT | Creates a broad pre-tenant read path and makes application SQL access the authority boundary |
| Let the client or app set tenant GUCs before Session resolution | REJECT | A custom GUC is caller-settable by the shared app login and is not authentication evidence |
| Use a tenant RLS policy to find the Session that will establish that tenant context | REJECT | Circular dependency: the policy needs the context that the resolver is supposed to establish |
| Connect as table owner, superuser, migrator or a role with BYPASSRLS | REJECT | Bypasses least privilege and does not represent the real application execution path |
| Use a generic SECURITY DEFINER query/view over identity tables | REJECT | A generic read surface recreates broad identity access |
| One fixed-purpose SECURITY DEFINER bootstrap function with a dedicated NOLOGIN owner | RECOMMENDED | Narrow input, fixed query, minimal output and no direct table reads for the app |
| Separate authentication service / second application DB credential | DEFER | Adds deployment and transaction-boundary complexity not justified for the current Modular Monolith; reconsider only if the threat review rejects the function boundary |

## 4. Proposed function contract

Proposed name (not yet a canonical IF/API operation):

~~~text
identity.resolve_session_bootstrap(p_session_secret_digest BYTEA)
~~~

The function is internal database infrastructure. It is not a browser-facing endpoint and must not be published as an OpenAPI operation.

### 4.1 Input restrictions

- Exactly one parameter: BYTEA Session-secret digest.
- Expected length: exactly 32 bytes while SHA-256 remains the approved digest choice.
- No User / Membership / Organization / Branch / role / permission / context identifiers are accepted as parameters.
- No dynamic SQL.
- The digest is passed through a bound parameter, never string-concatenated into SQL.
- Null or wrong-length input returns no row (or a single uniform validation outcome); it must not reveal whether a User or Session exists.

The web application receives the raw random Session secret from the cookie and computes the digest. The database never receives the raw cookie secret.

### 4.2 Server-side lookup

The fixed query performs an exact unique lookup on sessions.session_secret_digest, then joins:

- the Session's User using the persisted user_id;
- the selected Membership using both membership_id and user_id;
- the Organization using the Membership's persisted organization_id;
- the Branch using both organization_id and branch_id.

The query must not look up an arbitrary Membership supplied by the caller. It must not combine multiple Memberships or permissions.

The uniqueness constraint on the Session digest means the function returns at most one Session row.

### 4.3 Required output allow-list

Return only the fields required by the request resolver:

| Group | Minimum output |
|---|---|
| Session identity | session_id, user_id |
| User security state | account_state, current credential_version |
| Session state | Session credential-version snapshot, revoked_at, idle_expires_at, absolute_expires_at |
| Context state | selected_context_kind, selected_membership_id, context_version |
| Membership validation | Membership state, scope type, Organization ID, optional Branch ID |
| Tenant status | Organization status and, for Branch scope, Branch status |

Never return:

- raw Session secret;
- Session-secret digest;
- CSRF token or digest;
- password hash or credential verifier;
- raw phone/email or canonical contact values;
- recovery/MFA material;
- unrelated User profile fields;
- lists of the User's other Memberships;
- role or permission lists from unselected Memberships.

The function must return no row for a missing, revoked, expired, or credential-version-stale Session, or for a globally ineligible User. This produces one generic unauthenticated result. A valid Session whose selected Membership is suspended/ended or whose Organization/Branch is inactive may return the minimum state needed for FastAPI to deny the tenant operation without disclosing unrelated records.

A Session with NONE context may be valid for account-level operations. A Session marked PLATFORM must not be treated as tenant authority; Platform authorization remains a separate, unapproved resolver path.

## 5. Function owner and privilege boundary

### 5.1 Dedicated function owner

Candidate role name: **hudoorak_bootstrap_fn_owner**.

Required attributes:

- NOLOGIN;
- NOSUPERUSER;
- NOCREATEDB;
- NOCREATEROLE;
- NOREPLICATION;
- NOBYPASSRLS;
- not a member of hudoorak_owner, hudoorak_migrator, hudoorak_runtime, or any privileged role;
- not granted to hudoorak_app, hudoorak_worker, hudoorak_readonly, or PUBLIC;
- not the owner of identity.users, identity.user_contacts, identity.memberships, identity.sessions, organizations, or branches;
- no schema CREATE privilege.

The function owner receives only the required column-level SELECT privileges on the relevant tables. It receives no table mutation privileges.

If RLS is enabled on the referenced identity tables, the function owner must have an explicit, role-targeted SELECT policy that permits the fixed bootstrap query. That policy does not make the owner a table owner or RLS bypass role. The function owner is isolated to this one fixed-purpose routine; no general-purpose SQL execution function may use it.

### 5.2 Application role

The direct hudoorak_app login receives:

- schema USAGE required to resolve the function name;
- EXECUTE on this exact function only;
- no direct SELECT on the four identity tables or the tenant status columns used by the function;
- no role membership or SET ROLE path to the function-owner role.

Do not grant the function to hudoorak_worker unless a separately reviewed worker use case requires the same bootstrap contract.

### 5.3 Function hardening

The eventual function DDL must satisfy all of these:

- SECURITY DEFINER, owned by hudoorak_bootstrap_fn_owner;
- fixed safe search path, for example pg_catalog, pg_temp, with every application relation schema-qualified;
- no untrusted schema in the search path;
- no dynamic SQL, caller-supplied identifiers, or polymorphic SQL fragments;
- no writes or side effects;
- explicit STABLE / volatility classification consistent with its implementation;
- explicit row_security = on if a fixed function setting is used;
- explicit application-caller check against the direct database login if deployment remains based on hudoorak_app;
- exact, bounded result shape and at-most-one-row behavior;
- no secret values or digest parameters in function-generated messages.

PostgreSQL grants EXECUTE on newly created functions to PUBLIC by default. Therefore the function must be created, have EXECUTE revoked from PUBLIC, and have the narrow application EXECUTE grant applied in the **same transaction**. The grant must be tested through catalog/privilege inspection, not inferred from successful function execution alone.

The function owner must not be the table owner. PostgreSQL table owners normally bypass RLS unless FORCE ROW LEVEL SECURITY is used, and superusers / BYPASSRLS roles always bypass RLS. Do not use either class as the bootstrap function owner.

## 6. Transaction and FastAPI execution contract

All resolution and tenant work for one request must use the same SQLAlchemy UnitOfWork / PostgreSQL connection:

1. Extract cookie credential using the separately approved HTTP policy.
2. Compute its digest in application memory.
3. Begin the UnitOfWork transaction.
4. Call only identity.resolve_session_bootstrap(:digest) using a bound parameter.
5. If no row is returned, fail closed with the existing unauthenticated contract.
6. Validate the returned User, Session, Membership, Organization and Branch states.
7. Construct the immutable AuthorizationSubject exclusively from returned server-side values.
8. Reject Platform context from the tenant Membership dependency.
9. Bind the resolved subject/context to the active UnitOfWork.
10. Execute the requested operation and mandatory audit writes in that same transaction.
11. Revalidate/serialize security-sensitive transitions under the approved row-lock order before commit.
12. Commit or roll back the entire operation.

No connection switch, second database credential, SET ROLE, or second transaction may occur between the bootstrap lookup and protected tenant work.

**Important limitation:** this function resolves identity for the application. It does not by itself make ordinary custom GUCs unforgeable to arbitrary SQL executed under the shared application credential. The later database-privilege/RLS review must separately prove that tenant business-table access cannot be widened merely by setting app.organization_id or app.branch_id.

## 7. Security properties and residual risks

| Threat | Expected result / boundary |
|---|---|
| Direct hudoorak_app SELECT on Users/Sessions/Memberships | Denied; app has only function EXECUTE |
| Caller supplies a different User or Membership ID | No such function inputs exist |
| Caller forges tenant GUC before authentication | Ignored by the bootstrap resolver |
| Caller tries another User's Membership | Function joins by persisted Session user_id and Membership ID; composite FK independently prevents mismatch |
| Unknown random digest | No row |
| Revoked/expired/stale credential-version Session | No row; generic unauthenticated result |
| Suspended/ended Membership or inactive tenant | Tenant operation denied by state validation |
| Function owner credential used as application login | Impossible by NOLOGIN; verify no role membership/SET ROLE path |
| Function search-path object shadowing | Mitigated by fixed safe search path and schema-qualified relations |
| PUBLIC invocation | Denied by explicit same-transaction revoke |
| Compromised FastAPI process | Not prevented; the process can call the authorized bootstrap function and may have other app privileges |
| SQL injection in application process | Function reduces broad pre-tenant identity reads but does not by itself prevent arbitrary SQL against other tables |
| Forged GUC for tenant business tables | NOT SOLVED by this bootstrap decision; must be solved in the later DB privilege/RLS work |
| Stolen raw browser Session secret | Not solved by the function; depends on TLS, Secure/HttpOnly cookie, CSRF and session revocation policy |
| Superuser/table-owner compromise | Outside the runtime-role boundary; retain operational separation and audit |

The design must not be represented as complete tenant isolation or as a defense against arbitrary SQL execution after application compromise.

## 8. Mandatory PostgreSQL tests

All application-path assertions must connect using **direct hudoorak_app LOGIN**, not an admin connection followed by SET ROLE.

A separate disposable-database admin connection may create fixtures, inspect catalogs and clean up. It must never be used for the application assertions.

Required test set before this design can be marked implemented:

| Test | Assertion |
|---|---|
| PTB-01 | Direct hudoorak_app can execute the single bootstrap function |
| PTB-02 | Direct hudoorak_app cannot SELECT from User, Session, Membership, Organization or Branch tables/columns used by bootstrap |
| PTB-03 | A valid active digest returns exactly one minimal record |
| PTB-04 | Unknown, NULL and wrong-length digests return no record without a data-enumeration response |
| PTB-05 | Revoked, idle-expired, absolute-expired and credential-version-stale sessions return no record |
| PTB-06 | User suspended/disabled state fails closed |
| PTB-07 | Selected Membership is joined by both Membership ID and authenticated User ID |
| PTB-08 | A foreign User's Membership cannot be returned or substituted |
| PTB-09 | Organization Membership and Branch Membership return only their permitted scope shape |
| PTB-10 | Inactive/suspended Organization or Branch cannot pass tenant request validation |
| PTB-11 | NONE context may resolve for account-only operations, but cannot access tenant operations |
| PTB-12 | PLATFORM context never enters tenant Membership authorization and fails closed until Platform policy exists |
| PTB-13 | Function returns no token digest, CSRF material, password verifier, contact data or unrelated profile fields |
| PTB-14 | Function owner is NOLOGIN, non-superuser, NOBYPASSRLS, not table owner, not member of privileged roles, and has no write privileges |
| PTB-15 | Function owner has only allow-listed column SELECT privileges and the reviewed SELECT policy, if RLS applies |
| PTB-16 | hudoorak_app cannot SET ROLE to the function owner |
| PTB-17 | PUBLIC, worker and readonly roles cannot execute the function unless separately approved |
| PTB-18 | Function definition is SECURITY DEFINER, uses the fixed safe search path, contains no dynamic SQL, and is owned by the dedicated role |
| PTB-19 | No caller-created temporary object or untrusted schema object can shadow a relation or function used by the bootstrap routine |
| PTB-20 | The function result and subsequent UoW operations remain on the same physical PostgreSQL connection and transaction |
| PTB-21 | SQLAlchemy binds the digest as BYTEA; SQL logs and exception messages do not disclose it |
| PTB-22 | Function returns at most one row and duplicate digest rows are impossible by the database unique constraint |
| PTB-23 | Concurrent Membership suspension and Session resolution follow the agreed lock order and cannot authorize from stale state |
| PTB-24 | Function creation, PUBLIC revoke and the narrow EXECUTE grant are atomic; a failed installation leaves no public-executable function |

The existing six PostgreSQL context-mechanics tests and nine SQLAlchemy UnitOfWork tests remain useful but do not satisfy these tests. These PTB cases are new test obligations and have not been executed.

## 9. Approval boundaries

The following are recommended by this design but still require explicit review before implementation:

- Security approval of the fixed-purpose SECURITY DEFINER model and its threat boundary.
- Database-owner approval of the dedicated function-owner role and least-privilege column grants.
- Confirmation that the identity table RLS policy, if enabled, can safely admit only the non-login function owner.
- Exact function output columns and state filter.
- Whether session_user = 'hudoorak_app' is an enforced function precondition in the pilot deployment.
- Audit event for function/privilege definition changes and deployment rollback ownership.
- The later tenant business-table context-binding/RLS solution; the function does not solve GUC forgery after bootstrap.

Not approved by this document:

- Any table or function DDL.
- Any GRANT/REVOKE or RLS policy.
- Any SECURITY DEFINER function in a real database.
- Session durations, cookie flags, CSRF policy, proxy trust, MFA or credential storage.
- Platform grants or effective RBAC.
- Membership state transitions or coexistence indexes.

## 10. Gate status and next action

| Work item | Status |
|---|---|
| Step 1 — first-pass physical schema consistency review | COMPLETED WITH AMENDMENTS (HUD-BE-04.42) |
| Step 2 — pre-tenant bootstrap mechanism | RECOMMENDATION SELECTED FOR SECURITY REVIEW: fixed-purpose SECURITY DEFINER function with dedicated NOLOGIN owner |
| Security approval of bootstrap threat model | OPEN |
| Step 3 — Membership coexistence/lifecycle decisions | NOT STARTED |
| Step 4 — final physical schema / ORM / Alembic | BLOCKED |
| Step 5 — PostgreSQL identity integration tests | BLOCKED until implementation |
| Step 6 — database privileges/RLS | NOT STARTED; later stage |

**Conclusion:** reject broad pre-tenant table access and caller-supplied tenant context. Advance the fixed-purpose SECURITY DEFINER bootstrap function as the sole design candidate, subject to Security/Database review and the PTB integration suite. Do not implement it or alter the database yet.

## 11. References

1. PostgreSQL 18, Row Security Policies: https://www.postgresql.org/docs/18/ddl-rowsecurity.html
2. PostgreSQL 18, CREATE FUNCTION — Writing SECURITY DEFINER Functions Safely: https://www.postgresql.org/docs/18/sql-createfunction.html
3. PostgreSQL 18, Privileges — default function EXECUTE privilege: https://www.postgresql.org/docs/18/ddl-priv.html
4. HUD-BE-04.36 — Tenant Context Executable Test Contracts.
5. HUD-BE-04.38 — PostgreSQL Context Mechanics Integration Tests.
6. HUD-BE-04.39 — SQLAlchemy Identity UnitOfWork.
7. HUD-BE-04.40 — Membership Resolver and FastAPI Request Context Boundary.
8. HUD-BE-04.41 — User, Session and Membership Persistence Contract.
9. HUD-BE-04.42 — Physical User / Session / Membership Schema Review.
