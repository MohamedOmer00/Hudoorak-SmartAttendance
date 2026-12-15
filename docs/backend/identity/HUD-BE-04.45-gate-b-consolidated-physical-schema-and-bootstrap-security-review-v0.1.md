# HUD-BE-04.45 — Gate B Consolidated Physical Schema and Bootstrap Security Review

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 / Identity Persistence |
| Version | 0.4 |
| Status | CONSOLIDATED ENGINEERING REVIEW; GATE B REMAINS OPEN |
| Reviewed artifacts | HUD-BE-04.41 through 04.46; HUD-SEC-02 v0.3; tenant-context contracts and PostgreSQL mechanics |
| Target database | PostgreSQL 18.x |
| Scope | Identity physical schema readiness, pre-tenant bootstrap boundary, Membership lifecycle integration, dependencies and test gates |
| Explicit exclusions | No ORM, Alembic, SQL function, DDL, database, role, GRANT/REVOKE, RLS, API route, production credential, or runtime change |

## 1. Executive decision

Gate B is **not ready to close**. The design has progressed materially, and the Membership cardinality and four-state lifecycle semantics are now defined as the pilot logical baseline. However, several security and physical-schema dependencies remain unapproved or unproven.

The current design direction is retained:

- Global User is independent of Organization, Branch, Student, Employee and Membership.
- One Session selects at most one tenant Membership; authorization may union permissions from multiple RoleAssignments only when all are attached to that selected Membership and the complete role set exactly matches an approved versioned combination allowlist; grants are never unioned across Memberships.
- Organization and Branch scopes are exact and non-hierarchical.
- Organization/Branch coexistence and multiple Branch Memberships are accepted for the pilot.
- Membership states are `pending`, `active`, `suspended`, `ended`; only active may authorize, while pending/active/suspended reserve the current scope slot and ended is terminal.
- A narrow fixed-purpose pre-tenant bootstrap function is the preferred design candidate, not an implemented or approved database object.

The review does **not** authorize persistence implementation. Gate B requires closure of the blockers in Section 8 and executable PostgreSQL evidence before ORM/Alembic work.

## 2. Review inputs and evidence boundary

Reviewed:
1. HUD-BE-04.41 — User / Session / Membership persistence and session policy design.
2. HUD-BE-04.42 — Physical User / Session / Membership schema review.
3. HUD-BE-04.43 — Pre-tenant bootstrap security design.
4. HUD-BE-04.44 v0.2 — Membership scope, lifecycle and uniqueness decisions.
5. HUD-BE-04.46 v0.2 — Membership lifecycle authority matrix and pilot policy.
6. HUD-SEC-02 v0.3 — 85-candidate permission catalogue, five role templates, bounded multi-role composition model (maximum two roles per Membership), RoleAssignment lifecycle and 92 RBAC test contracts (draft, non-operational).
7. Existing tenant-context contracts, SQLAlchemy UnitOfWork tests, and PostgreSQL transaction-local context mechanics.
8. Existing Organization/Branch model and migration relationship evidence recorded in HUD-BE-04.42.

Evidence limits:
- The design documents and test contracts were inspected; no new local test suite was run for this review.
- Existing PostgreSQL context mechanics tests do not test the proposed bootstrap function, its owner role, its column privileges, or its RLS interaction.
- No live database, role, grant, policy, schema or data was queried or changed as part of this review.
- No security approval is inferred from a design recommendation or passing mechanics test.

## 3. Membership schema — updated disposition

The decisions recorded in HUD-BE-04.44 v0.2 resolve the previous PSR-02 design ambiguity.

### 3.1 Canonical Membership contract

- `scope_type`: lower-case `organization` or `branch`.
- `membership_state`: lower-case `pending`, `active`, `suspended`, `ended`.
- Organization scope requires `branch_id IS NULL`.
- Branch scope requires `branch_id IS NOT NULL` and composite reference to `branches(organization_id,id)`.
- Platform is not a Membership scope.
- Membership User, Organization, scope type and Branch identity are immutable after creation.
- Only `active` can authorize, and then only when the Session selected that exact Membership, the requested resource scope matches exactly, and a separate permission is present.

### 3.2 Current-row and uniqueness semantics

A Membership is current iff `ended_at IS NULL`.

| State | Current | May authorize | Reserves unique scope |
|---|---:|---:|---:|
| pending | Yes | No | Yes |
| active | Yes | Yes, subject to authorization | Yes |
| suspended | Yes | No | Yes |
| ended | No | No | No |

The selected logical uniqueness design is:
- unique current Organization Membership on `(user_id, organization_id)` where scope is `organization` and `ended_at IS NULL`;
- unique current Branch Membership on `(user_id, organization_id, branch_id)` where scope is `branch` and `ended_at IS NULL`.

This permits Organization/Branch coexistence and memberships in multiple Branches while preventing duplicates at the same scope.

### 3.3 State transitions

Allowed:
- pending → active
- pending → ended
- active → suspended
- active → ended
- suspended → active
- suspended → ended

All other transitions are rejected. ENDED is terminal. Rejoining creates a new Membership ID. Reactivation never revives revoked Sessions.

Suspension and ending must:
1. serialize against context selection and other Membership changes;
2. prevent new protected actions immediately after commit;
3. revoke every Session bound to the Membership;
4. write mandatory audit evidence;
5. commit state, revocations and audit atomically.

If audit persistence fails, the state transition rolls back. Exact institutional actors and permission assignments for these transitions remain an authority-matrix blocker; descriptive role names are not authorization.

### 3.4 Physical schema status

The above is a logical design contract, not DDL approval. Before migration:
- finalize named CHECK constraints and timestamp/state consistency;
- finalize Membership versioning/compare-and-set fields and concurrency rules;
- finalize audit event/history representation and required reason fields;
- verify exact index names, FK actions, supporting indexes and query plans;
- test all uniqueness races and lifecycle transitions on PostgreSQL 18 using direct `hudoorak_app` LOGIN for application-path assertions.

## 4. User, contact and Session schema review

The physical table direction remains reasonable but incomplete for production authentication.

### 4.1 User

Retain a global User record, with no Organization/Branch ownership columns and no role-as-identity shortcut. Finalize:
- canonical account-state vocabulary and transition rules;
- positive credential-version invariant;
- timestamp/state consistency;
- User suspension/disable behavior and atomic Session invalidation;
- immutable identity key and RESTRICT deletion semantics.

### 4.2 User contacts

Retain a separate contact relation with:
- canonical channel values `phone` and `email`;
- explicit verification state and verified timestamp consistency;
- a primary contact only when verified and not retired;
- verified, non-retired uniqueness for canonical contact ownership;
- User-leading index for contact listing/FK operations;
- proof, collision, recovery, release and privacy lifecycle.

The global uniqueness and contact canonicalization policy remain AUTH-OPEN-07. Do not assume case-insensitive database collation is a complete email normalization policy, and do not merge provider-specific aliases without explicit product rules.

### 4.3 Credentials are a separate missing dependency

AUTH-OPEN-06 remains open. The four-table User/Contact/Membership/Session proposal is not a complete sign-in persistence model because password verifier storage, Argon2id parameters, rehash, recovery proofs and credential access are intentionally outside it.

Do not add credential fields opportunistically to `identity.users`. A separately reviewed credential-storage contract is required before production authentication persistence.

### 4.4 Session

Preserve:
- opaque random session secret; store verifier/digest only;
- User ownership;
- composite ownership FK proving selected Membership belongs to the same User;
- context kind shape checks for NONE / TENANT_MEMBERSHIP / PLATFORM;
- context version and credential version checks;
- idle and absolute expiry checks;
- server-side revocation and rotation;
- no client-supplied User, Membership, Organization, Branch or context version accepted as authority.

Still open: final session timeout policy, cookie attributes, CSRF bootstrap, Origin/proxy trust, MFA/step-up policy and lost-cookie/cross-tab behavior. These are not physical-column details alone and require Security/Product approval.

## 5. Pre-tenant bootstrap security review

### 5.1 Threat and design candidate

The application must resolve a Session and its owning User before it can establish trusted tenant context. A tenant GUC cannot be used to authorize the lookup that is needed to derive that GUC. Existing PostgreSQL mechanics tests also demonstrated that the shared application login can set arbitrary custom GUC values; therefore caller-set GUC values are not identity proof.

HUD-BE-04.43 recommends one fixed-purpose function:

`identity.resolve_session_bootstrap(p_session_secret_digest BYTEA)`

as the only pre-tenant identity lookup entry point. The candidate design uses:
- dedicated NOLOGIN function-owner role;
- no membership/SET ROLE path from app/worker/readonly;
- function owner is not table owner, SUPERUSER or BYPASSRLS;
- narrowly scoped column SELECT privileges only;
- SECURITY DEFINER with fixed safe search_path and schema-qualified objects;
- no dynamic SQL;
- minimum allow-listed result;
- app EXECUTE on the exact function only;
- PUBLIC EXECUTE revoked in the same transaction as function creation and narrow grant;
- no direct app SELECT on User, Session or Membership bootstrap data.

This remains a **candidate design**, not a security-approved implementation.

### 5.2 Additional conditions required before approval

The security review and eventual implementation must prove all of the following:

1. The input is exactly the expected digest length and format; NULL and malformed inputs fail closed.
2. The function uses a bound parameter and constant query shape; no caller-controlled SQL, relation, column, sort, filter or dynamic SQL.
3. The output contains only fields needed for the next authentication/context-validation step. It must not expose contact values, password verifiers, recovery data, unrelated Memberships or broad identity profiles.
4. The result is constrained to one Session and its own selected Membership; Session-to-Membership ownership is checked by User ID, not by Membership ID alone.
5. No row, revoked row, expired row, malformed state or ownership mismatch returns an indistinguishable non-enumerating authentication failure at the API boundary.
6. The function owner cannot write identity rows, alter tables, assume privileged roles or execute arbitrary application SQL.
7. The function owner is not granted to app/worker/readonly/PUBLIC and has no login credential.
8. The function definition fixes a safe search_path, schema-qualifies every relation and built-in security-sensitive call, places `pg_temp` last if included, and cannot be shadowed by temporary/untrusted objects.
9. PUBLIC EXECUTE is revoked and app EXECUTE granted atomically with function creation. Catalog-level privilege inspection verifies the final state.
10. If RLS applies to the identity tables, the owner’s narrowly role-targeted SELECT policy is explicitly reviewed. Do not silently disable RLS or give the function owner BYPASSRLS/table ownership to make the function work.
11. The function executes inside the same UnitOfWork/transaction as trusted subject construction and subsequent tenant context binding. No second credential, connection or transaction is introduced.
12. Rate limiting, error mapping and audit of security-relevant failures are handled without logging raw secrets or digest values.

A fixed-purpose function narrows the pre-tenant read surface; it does not protect against a compromised FastAPI process that is authorized to invoke it, and it does not solve arbitrary GUC forgery for later business-table access.

### 5.3 Required bootstrap test suite

PTB-01..PTB-24 in HUD-BE-04.43 remain required. In particular, tests must use a direct `hudoorak_app` LOGIN for app assertions and a separate admin connection only for disposable fixture provisioning/cleanup.

Minimum proof:
- app can execute the exact function;
- app cannot directly SELECT protected identity/bootstrap tables or columns;
- app cannot execute any other function or assume the function-owner role;
- PUBLIC, worker and readonly cannot execute it;
- owner role attributes, memberships and grants are least privilege;
- function metadata proves SECURITY DEFINER, exact owner, fixed search_path, no dynamic SQL and expected definition;
- caller temporary objects cannot shadow referenced objects;
- malformed, missing, revoked, expired, foreign-owned and wrong-context credentials fail closed;
- output is limited and does not leak contact or credential material;
- creation/revoke/grant atomicity is proven;
- all behavior works in the same transaction/UoW.

The existing six PostgreSQL context-mechanics tests and nine SQLAlchemy UoW tests do not satisfy these bootstrap tests.

## 6. Transaction, lock and audit consistency

The physical contract must use one consistent lock order for concurrent identity mutations. The current review direction is:

**User → Membership → Session (stable Session ID order)**

This is a proposed global ordering where those row classes are involved, not permission to lock rows out of order elsewhere.

Required behaviors:
- context selection locks/revalidates Session and Membership, compares expected context version and increments exactly once;
- Membership suspension/ending locks Membership then all bound Sessions in stable order, revokes them and writes audit in the same transaction;
- User credential change/suspension locks User before Sessions and atomically updates credential version/revocation;
- all authorization-relevant state is re-read after locks are acquired;
- stale compare-and-set fails deterministically; no stale Session can survive suspension/ending;
- audit failure rolls back the protected security-state mutation.

The global audit model is a hard dependency. Global User/session actions may occur without a tenant Membership. Do not fabricate an Organization or sentinel tenant. AUD-ERD-01/02 owner decisions do not replace Security/Audit and Legal/Privacy review of platform-scope event reads, retention and access.

## 7. Legacy database and migration compatibility

The identity migration must:
- depend on the existing migration that creates `uq_branches_org_id_id`;
- preserve legacy Organization/Branch INTEGER key types;
- use new identity UUID keys without changing legacy primary keys;
- reference Branch through the existing composite key, not add a duplicate;
- use RESTRICT/no cascade for identity history;
- include explicit upgrade and downgrade tests on a disposable PostgreSQL 18 database;
- prove Alembic metadata parity after model introduction;
- avoid changing `hudoorak_dev` or existing project databases during design review.

Do not implement until the physical constraints and all prerequisite decisions are frozen.

## 8. Gate B blocker register

| ID | Blocker | Required closure evidence | Current disposition |
|---|---|---|---|
| GB-01 | Physical User/Contact/Membership/Session schema is not fully canonical | One final column/type/constraint/index contract; no conflicting older proposal remains current | OPEN |
| GB-02 | Membership authority matrix | Technical actor/scope allocation, self-action prohibition, separation of duties, reasons and audit rules | ENGINEERING BASELINE DEFINED in HUD-BE-04.46; formal institutional authority confirmation OPEN |
| GB-03 | Global audit physical/read boundary | Security/Audit and Legal/Privacy approval for PLATFORM/ORGANIZATION/BRANCH reads, writes, retention and atomicity | OPEN |
| GB-04 | Pre-tenant bootstrap security approval | Security + Database review of SECURITY DEFINER threat model and least-privilege role/function contract | OPEN |
| GB-05 | Credential persistence AUTH-OPEN-06 | Approved credential relation, Argon2id parameters, rehash/recovery and privilege model | OPEN |
| GB-06 | Contact ownership AUTH-OPEN-07 | Approved canonicalization, verification, collision, recovery/release and privacy rules | OPEN |
| GB-07 | Session security AUTH-OPEN-01/14 | Approved idle/absolute/renewal, cookie, CSRF, Origin and proxy trust policy | OPEN |
| GB-08 | Platform boundary AUTH-OPEN-12 | Separate Platform principal/grant model; tenant resolver rejects Platform | OPEN; fail closed |
| GB-09 | Canonical lock ordering and concurrency | PostgreSQL tests for context-switch/suspension, credential-reset/authentication, revocation/rotation races | DESIGN CANDIDATE; TESTS NOT RUN |
| GB-10 | Bootstrap and schema PostgreSQL proof | PTB-01..24 plus schema/constraint/lifecycle test suite under direct hudoorak_app LOGIN | NOT STARTED |
| GB-11 | Existing application role/GUC threat | Later DB privilege/RLS review proves business-table tenant isolation cannot be widened by caller-set GUC | OPEN; explicitly not solved by bootstrap function |
| GB-12 | Canonical RBAC permission catalogue and five-role mapping (AUTH-OPEN-12) | Product/Institution/Security approval of stable permission keys, exact role boundaries, API bindings, assignment governance, Platform boundary, audit and MFA rules; then executable AuthorizationPort/API tests | HUD-SEC-02 v0.3 ENGINEERING BASELINE COMPLETED; FORMAL APPROVAL AND IMPLEMENTATION OPEN |
| GB-13 | Multi-role Membership composition and RoleAssignment lifecycle | Approve the exact versioned role-set allowlist, maximum-two pilot cap, Membership scope compatibility, hard incompatibilities, two-person assignment approval, pending/active/suspended/revoked/expired state machine, Membership suspension/end cascade, provenance, revocation and concurrency rules; then validate using direct `hudoorak_app` PostgreSQL tests | OWNER DECISION ACCEPTED: MULTIPLE ROLES PER MEMBERSHIP; ENGINEERING RULES SPECIFIED IN HUD-SEC-02 v0.3; specific combinations not yet institution/security-approved; approved allowlist currently empty |

## 9. Required test matrix before Gate B closure

The implementation/test plan must include, at minimum:

- all Membership shape, ownership, state/timestamp and Session composite-FK constraints;
- valid and invalid Session context shapes;
- unique Organization and Branch Membership insertion races;
- pending/suspended uniqueness reservation and ended-row replacement;
- every allowed and forbidden Membership transition;
- Membership suspension/ending with atomic Session revocation and audit;
- reactivation with no revival of old Sessions;
- audit write failure rollback;
- Session owner mismatch and cross-tenant lookup non-disclosure;
- contact uniqueness/verification concurrency;
- User credential-version invalidation;
- Session expiry, rotation, CSRF and stale context version;
- lock-order and concurrency races;
- PTB-01..24 direct-login bootstrap tests;
- direct app role cannot bypass bootstrap function and cannot read protected identity tables directly;
- no GUC-based identity trust;
- RBAC-C001..C060 policy/API/PostgreSQL, exact-set combination, two-person approval, provenance and concurrency test contracts;
- direct hudoorak_app LOGIN checks for role-assignment read/write boundaries and denial of unapproved role combinations;
- migration upgrade/downgrade and Alembic metadata parity;
- no accidental change to existing attendance/gate behavior.

Test fixture setup/cleanup may use a separate admin connection only against an explicitly allow-listed disposable local/CI test database. Every application-path assertion must connect directly as `hudoorak_app`, not use `SET ROLE` from an admin connection.

## 10. Gate B decision

| Area | Result |
|---|---|
| Logical User/Session/Membership boundary | CLOSED |
| Membership coexistence and multi-branch cardinality | ACCEPTED pilot baseline |
| Four-state Membership lifecycle semantics | ACCEPTED pilot logical baseline |
| Membership lifecycle authority allocation | ENGINEERING BASELINE DEFINED in HUD-BE-04.46; actual office-holder appointment and institutional delegation confirmation OPEN |
| Permission catalogue and role mapping | HUD-SEC-02 v0.3 completed as draft engineering baseline; AUTH-OPEN-12 / GB-12 formal approval OPEN |
| Multiple roles per Membership | OWNER DECISION ACCEPTED; exact-set allowlist design specified; no exact role combination approved or operational yet; GB-13 OPEN |
| First-pass physical schema review | COMPLETED; amendments required |
| Pre-tenant bootstrap candidate | SELECTED FOR SECURITY REVIEW; not approved/implemented |
| Final physical schema approval | OPEN |
| Security/Audit/Legal authority approvals | OPEN |
| Credential/contact/session policy dependencies | OPEN |
| ORM / Alembic | NOT AUTHORIZED |
| PostgreSQL identity/bootstrap integration tests | NOT STARTED |
| Database permission/RLS review | LATER GATE; NOT STARTED |

**Conclusion:** Gate B remains open. Membership lifecycle authority is now defined as a conservative engineering baseline in HUD-BE-04.46; the institution must still confirm the actual office-holders, admissions authority and branch delegation before enabling grants. The remaining legitimate work is to obtain the outstanding security/legal decisions and convert the reviewed physical contract into an approved schema specification. Only then may ORM/Alembic be prepared. PostgreSQL integration tests must follow implementation and use direct `hudoorak_app` LOGIN. Database privilege/RLS changes remain a later, separately reviewed gate.

## 11. Explicit non-actions

This review does not:
- create or execute SQL/SECURITY DEFINER functions;
- change roles, passwords, grants, ownership, RLS or database configuration;
- alter any database, schema, table, row or migration;
- add SQLAlchemy models, repositories or API routes;
- activate cookie, CSRF, session or credential policies;
- activate Platform grants, Membership administration permission grants or IF-MEM-002;
- merge any pull request.



## 12. RBAC permission catalogue review update

HUD-SEC-02 v0.3 supplies 85 draft permission candidates, five institutional role templates, separate Platform principal mapping, explicit deny-by-default/scope semantics, and a bounded multi-role model supporting at most two active RoleAssignments on one Membership only when the exact resultant set is approved. It defines the RoleAssignment state machine, Membership suspension/ending propagation, permission-source provenance, Membership-row-lock concurrency contract, hard incompatibilities, one Doctor+Supervisor candidate combination and 92 Given/When/Then test contracts. The approved combination list remains empty; no multi-role set is operational.

This is a design completion only. AUTH-OPEN-12 / GB-12 and GB-13 remain open until Product, Institution Operations and Security formally approve canonical permission identifiers, specific multi-role combinations and role assignment governance. No `x-authz`/`x-required-permission` values were changed; no permission grants, role tables, ORM, migrations, SQL functions, grants or RLS policies were added. All 92 RBAC contracts remain specified/not executed.


## 13. Owner decision: multiple roles per one Membership — 2026-12-15

The Project Owner accepted the multi-role model. HUD-SEC-02 v0.3 now constrains that decision as follows:

- Up to **two active RoleAssignments** may exist on one Membership during the pilot.
- A multi-role set must exactly match an immutable combination entry approved by Institution Operations and Security. Pairwise or transitive inference is prohibited.
- The first proposed combination is Doctor + Supervisor in one exact Branch Membership. It remains `PROPOSED_NOT_APPROVED`; `approved_sets` is empty.
- Branch Administrator + Supervisor is prohibited for separation of duties. Branch Administrator + Doctor is deferred pending independent schedule/lecture conflict controls. Student+staff roles are prohibited on the same Membership during the pilot. Institution Administrator and Branch Administrator cannot share the same Membership because their Membership scopes differ. Platform remains a separate principal.
- Effective permissions are unioned only from the active assignments on the one selected Membership. Each permission still enforces its own scope, relationship predicate and hard-deny rules. Permission decisions preserve assignment provenance.
- RoleAssignments have explicit `pending`, `active`, `suspended`, `revoked`, `expired` states. Membership suspension suspends assignments; Membership ending terminally revokes them; Membership reactivation does not revive them.
- Concurrent assignment changes must lock the Membership first, then assignment rows in stable order, validate the exact resultant set, and commit the assignment plus audit atomically.

The design supports the accepted model but does not activate a role combination. GB-13 remains OPEN for institutional/security approval and PostgreSQL proof using direct `hudoorak_app` login.
