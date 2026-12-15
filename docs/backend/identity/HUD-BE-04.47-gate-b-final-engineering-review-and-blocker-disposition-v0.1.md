# HUD-BE-04.47 — Gate B Final Engineering Review and Blocker Disposition

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 Identity Persistence and Tenant Authorization |
| Version | 0.2 |
| Status | TECHNICAL REVIEW CONSOLIDATED; FORMAL GATE B REMAINS OPEN / BLOCKED |
| Date | 2026-12-15 |
| Reviewed baseline | HUD-BE-04.41 through 04.46; HUD-SEC-02 v0.3; HUD-DB-02; HUD-BE-04.11 |
| Database target | PostgreSQL 18.x; disposable CI service 18.7 |
| Companion RBAC storage design | HUD-SEC-03 v0.2 |
| Explicit exclusions | No production ORM, Alembic migration, identity DDL, SECURITY DEFINER function, GRANT/REVOKE, RLS, production DB change, API binding, or effective role/permission grant |

## 1. Executive decision

This document completes the engineering consistency review of Gate B inputs and records the exact remaining blockers. It does not close formal Gate B.

The stable technical recommendation is:
- Global User is separate from Student, Employee, Organization, Branch and Membership.
- Membership is exactly Organization-scoped or Branch-scoped. Organization/Branch coexistence and multiple Branch Memberships are accepted owner decisions.
- Membership states are lower-case pending, active, suspended and ended. Only active authorizes; pending/suspended reserve the current scope; ended is terminal.
- Session selects at most one server-resolved tenant Membership. Platform is a separate principal, and the tenant resolver rejects Platform.
- New identity-owned IDs use UUIDv4; existing Organization, Branch and Student integer keys are preserved.
- Session ownership requires the composite User/Membership key and FK.
- A fixed-purpose pre-tenant SECURITY DEFINER lookup remains the candidate; security/database approval and PTB proof are outstanding.
- RBAC is deny-by-default. Multiple RoleAssignments per Membership are accepted by the owner, with a maximum of two current/nonterminal assignments in the proposed pilot storage model. Only an exact active role set published in an approved versioned combination policy can contribute permissions.
- Permission union is only within the single selected Membership. Cross-Membership and Platform/tenant unions are forbidden.
- The approved role-combination allowlist is empty. Doctor + Supervisor is a proposal only, not operational.
- A direct shared hudoorak_app credential can set arbitrary custom GUC values. Bootstrap does not make those values unforgeable.

Decision: proceed with an isolated PostgreSQL conformance prototype for RoleAssignments and exact role combinations. Do not implement or migrate production identity/RBAC tables until formal blockers receive the required approvals.

## 2. Review findings and canonical corrections

### 2.1 Canonical vocabulary

The reviewed source set contains historic vocabulary inconsistencies. Use the following values in future implementation artifacts and mark older proposals as historical:

| Concern | Canonical candidate |
|---|---|
| Membership state column | membership_state |
| Membership scope values | organization, branch |
| Membership lifecycle | pending, active, suspended, ended |
| Contact channel | phone, email |
| Contact verification | pending, verified, rejected |
| Session context kind | none, tenant_membership, platform |
| RoleAssignment state | pending, active, suspended, revoked, expired |
| Role-combination lifecycle | draft, published, retired |

Persist lower-case values. Python enum member names may be uppercase, but persisted values must remain consistent.

### 2.2 User / Contact / Membership / Session

The physical contract must retain the HUD-BE-04.42 amendments:

- Users: UUIDv4 PK, positive credential_version, no tenant columns, no password/session/CSRF/MFA secret.
- User Contacts: verification-state/timestamp consistency; primary requires verified and not retired; verified global canonical uniqueness; User-leading lookup index. Canonicalization, release, collision and privacy remain AUTH-OPEN-07/15.
- Memberships: UUIDv4 PK; User FK RESTRICT; existing Organization/Branch integer FKs; Branch composite FK to branches(organization_id,id); scope-shape CHECK; composite User/Membership unique key; state/ended_at CHECK; partial unique indexes for current Organization and Branch scopes; no cascade delete.
- Sessions: UUIDv4 PK; unique 32-byte digest; User FK; composite User/selected-Membership FK; context-shape CHECK for NONE/TENANT_MEMBERSHIP/PLATFORM; positive versions, expiry checks and revocation reason/timestamp consistency. PLATFORM is not proof of authority.
- User, Session, Membership, Organization and Branch states must be revalidated server-side in one transaction.

The identity physical schema is not implemented as production objects on this review branch. Exact DDL, SQLAlchemy models and Alembic migrations remain blocked by the dependencies below.

### 2.3 Migration compatibility

- Preserve existing Organization, Branch and Student integer keys.
- Reuse the existing uq_branches_org_id_id key; do not add a duplicate.
- Any future identity migration must depend on the migration that creates this key.
- Verify migration head, branch ancestry, upgrade, downgrade and forward-recovery on a clean disposable PostgreSQL database.
- Existing Gate Attendance and Audit behavior must remain unchanged.

### 2.4 Audit dependency

The owner accepted one shared scope-aware audit.audit_events ledger direction (AUD-ERD-01), with PLATFORM / ORGANIZATION / BRANCH scope shape and same-transaction writes. This is a design direction, not Security/Audit or Legal/Privacy approval.

Before identity/RBAC writes are enabled:
- Security/Audit must approve write/read boundaries.
- Legal/Privacy must approve retention and global/platform hold treatment (AUD-ERD-02).
- RoleAssignment and combination changes must write attributable audit evidence in the same transaction as authorization state changes.
- Audit-write failure must roll back the state mutation.
- The prototype assignment-event journal is not a replacement for the shared audit ledger.

## 3. Pre-tenant bootstrap security review

HUD-BE-04.43 recommends a fixed-purpose function named identity.resolve_session_bootstrap(p_session_secret_digest BYTEA).

Required invariants:
- Exactly one 32-byte digest input; no caller-selected User, Membership, Organization, Branch, role, permission or context identifiers.
- Exact unique digest lookup and a minimal allow-listed output.
- Dedicated NOLOGIN owner; not table owner; no SUPERUSER, BYPASSRLS, CREATEROLE, CREATEDB or privileged role membership.
- Column-limited SELECT only; application login receives EXECUTE on this function only, with no direct pre-tenant identity SELECT.
- SECURITY DEFINER, fixed trusted search_path with pg_temp last, schema-qualified relations, no dynamic SQL, no writes, no digest or secret output.
- Revoke PUBLIC EXECUTE and grant the narrow application EXECUTE privilege atomically.
- FastAPI resolution and tenant work remain on the same SQLAlchemy UnitOfWork connection and transaction.
- Platform context is rejected by the tenant Membership resolver.

Disposition: not approved and not implemented. Security/Database owners must review the function owner, exact column grants, RLS interaction, caller check, volatility, audit of privilege changes and PTB-01..24 results before real function DDL.

The function does not solve GUC forgery. A direct shared hudoorak_app login can set arbitrary custom GUC values. No claim of complete tenant isolation may rely on caller-set app.organization_id or app.branch_id.

## 4. Canonical transaction and lock order

Adopt this lock order for future identity and role-assignment mutation services:

1. Global User row.
2. Exact Membership row.
3. Relevant Session rows in stable Session ID order, where selection/revocation is involved.
4. Relevant RoleAssignment rows in stable Assignment ID order.

Re-read lifecycle, policy, assignment and resource state after acquiring locks. Do not authorize from an unlocked snapshot.

For RoleAssignment mutations:
- lock User then exact Membership;
- verify Membership ownership, active state and exact scope;
- lock current RoleAssignment rows in stable ID order;
- calculate the complete resulting active role set;
- validate the maximum-two rule, template scope, immutable policy version, exact published-set match and approval evidence;
- write assignment changes and audit atomically.

Membership suspension suspends active RoleAssignments and revokes selected Sessions atomically. Membership ending terminally revokes pending/active/suspended RoleAssignments and revokes selected Sessions. Membership reactivation does not revive old Sessions or RoleAssignments automatically.

## 5. RBAC storage review direction

HUD-SEC-03 defines normalized storage for permission definitions, immutable RoleTemplate versions, role-to-permission mappings, versioned role-composition policies, exact role-combination headers/members, Organization-specific Operations/Security approvals, independent RoleAssignment rows, lifecycle evidence and deferred exact-set validation.

Enforcement is split:
- CHECK, FK, UNIQUE and partial unique indexes enforce local structure and duplicate prevention.
- Membership-first locking and a deferred exact-set validator enforce the cross-row role-set invariant.
- AuthorizationPort must still prove the grantor/approver authority using the real active Membership and permissions. A stored approver ID is not proof of authority.
- The complete active role set must exactly match a published/approved RoleCombination.
- A pending/suspended/revoked/expired assignment contributes no permission.
- No union crosses Memberships.
- The production approved_sets list remains empty.

The CI prototype uses synthetic combinations only. They are never imported into a live institution database.

## 6. PostgreSQL prototype boundary and evidence rules

The RoleAssignment prototype runs only in a disposable PostgreSQL 18 CI service, under an isolated schema and synthetic parent tables.

- Fixture/schema creation and cleanup use a separate CI admin connection.
- Every application-path assertion uses a direct hudoorak_app LOGIN; no SET ROLE or admin impersonation is accepted.
- The app login must be NOSUPERUSER, NOCREATEDB, NOCREATEROLE, NOREPLICATION and NOBYPASSRLS.
- The app receives test-local schema USAGE and explicit table privileges only for this isolated schema. These are not production GRANT recommendations.
- No real hudoorak_dev or hudoorak_migration_test database is modified.
- The prototype does not test actual identity ORM/FKs, the real bootstrap function, production RLS or the production AuthorizationPort.
- No Alembic migration is applied to an existing application schema.

This proves PostgreSQL 18 can enforce the proposed RoleAssignment storage contract through the non-owner application login, without pretending that the unresolved identity core or database privilege gate has passed.

## 7. Gate B blocker register — final disposition

| ID | Concern | Engineering review disposition | Remaining closure evidence / owner |
|---|---|---|---|
| GB-01 | Physical User/Contact/Membership/Session contract | Review consolidated; final schema not approved | Security/Database approval of canonical columns, constraints, indexes, migration dependency and forward-recovery; AUTH-OPEN-06/07/01/14 |
| GB-02 | Membership authority | Engineering baseline defined | Institution confirms office holders, Student admission authority and Branch delegation |
| GB-03 | Global audit boundary | Owner design direction accepted | Security/Audit approval, Legal/Privacy retention and AUD-ERD-02 |
| GB-04 | Pre-tenant bootstrap | SECURITY DEFINER candidate documented | Security/Database approval and PTB-01..24 direct-login proof |
| GB-05 | Credential persistence | Open | AUTH-OPEN-06 credential relation, Argon2id parameters, rehash/recovery and access control |
| GB-06 | Contact ownership | Open | AUTH-OPEN-07/15 canonicalization, ownership, recycled number, release/collision/privacy |
| GB-07 | Session assurance | Open | AUTH-OPEN-01/14 lifetimes, rotation, cookie, CSRF, Origin, proxy trust, MFA and revocation |
| GB-08 | Platform principal | Fail-closed boundary documented | Separate Platform grant/approval/audit model and Security/Product approval |
| GB-09 | Lock ordering/concurrency | RoleAssignment Membership-first locking and conflicting-role concurrency validated in disposable PostgreSQL prototype | Context selection, credential reset, Membership/Session races and production identity integration remain untested |
| GB-10 | Identity/bootstrap PostgreSQL proof | Not started; separate RoleAssignment storage prototype passed | PTB-01..24 and full identity schema/real identity FKs under direct hudoorak_app |
| GB-11 | Shared runtime GUC forgery | Open; not solved by bootstrap | Separate DB privilege/RLS redesign and adversarial SQL/GUC tests |
| GB-12 | Canonical RBAC policy and API binding | HUD-SEC-02 engineering baseline complete; formal approval open | Canonical permission IDs, approved role mapping, x-authz/API contracts, Platform/MFA/audit approvals and AuthorizationPort tests |
| GB-13 | Multi-role composition / RoleAssignment | Owner decision accepted; HUD-SEC-03 prototype conformance PASSED (25 PostgreSQL + 12 static tests) | Institution Operations + Security must approve exact sets; real identity FK/ORM/API integration and later production privilege review remain open |

### Formal Gate B decision

The engineering consistency review and isolated RBAC storage conformance prototype are complete. PostgreSQL 18.7 CI passed 25 direct-login integration tests plus 12 static catalogue/fixture checks (run 49573428577). Formal Gate B remains OPEN/BLOCKED.

Gate B cannot close while GB-01, GB-03..GB-11 and the institutional/security approval portions of GB-12/GB-13 remain unresolved. The prototype is not authorization to create production identity/RBAC objects, run Alembic on hudoorak_dev, change grants/RLS, bind APIs, or activate permissions.

## 8. Exit criteria before production ORM / Alembic

1. Formal approval of the final User/Contact/Membership/Session physical contract.
2. Approved AUTH-OPEN-06/07/01/14 credential/contact/session policies.
3. Security/Database approval and successful PTB-01..24 for the bootstrap boundary, or an approved alternative.
4. Security/Audit and Legal/Privacy closure of AUD-ERD-01/02 and atomic audit/read controls.
5. Institution confirmation of Membership office-holder/admission authority.
6. Canonical RBAC permission IDs, role templates and API x-authz bindings approved.
7. Specific exact role-combination sets approved by Institution Operations and Security. Until then approved_sets remains empty.
8. PostgreSQL direct-login RoleAssignment conformance plus integration against the actual identity schema.
9. Lock/race tests, upgrade/downgrade and Alembic metadata parity.
10. A separate reviewed DB privilege/RLS gate; no GUC-only trust assumption.

## 9. Explicit non-actions

No production ORM, Alembic migration, identity/RBAC DDL, SECURITY DEFINER function, role, GRANT/REVOKE, RLS policy, OpenAPI authorization binding, live API, Figma visual update, local database or production runtime behavior was changed. No role combination or permission was activated.

## 10. References

1. HUD-BE-04.41 through 04.46.
2. HUD-SEC-02 v0.3.
3. HUD-DB-02 — PostgreSQL roles, RLS and runtime boundaries.
4. HUD-BE-04.11 — Global audit scope and atomicity.
5. PostgreSQL 18 CREATE TRIGGER: https://www.postgresql.org/docs/18/sql-createtrigger.html
6. PostgreSQL 18 CREATE FUNCTION: https://www.postgresql.org/docs/18/sql-createfunction.html
7. PostgreSQL 18 Partial Indexes: https://www.postgresql.org/docs/18/indexes-partial.html

## 11. RoleAssignment PostgreSQL prototype evidence — 2026-12-15

The isolated HUD-SEC-03 prototype passed on GitHub Actions:
- Workflow run `49573428577`, job `152644907591`.
- PostgreSQL 18.7 disposable database `hudoorak_rbac_test`.
- **25** integration tests passed using direct `hudoorak_app` LOGIN for application assertions.
- **12** static contract/fixture checks passed.
- All **32** RBAC-PG-001..032 contracts are recorded as executed successfully.
- CI used a separate admin connection only for creating/seeding/dropping the disposable schema. No `SET ROLE` was used.
- The schema `rbac_trial` was dropped and verified absent after the suite.
- The test-only `users.lock_version` privilege is limited to this conformance fixture and does not establish a production grant design.

This proves only the proposed RoleAssignment storage mechanics on synthetic User/Membership parent tables. It does not prove the real identity schema, production SQLAlchemy adapters, FastAPI AuthorizationPort, RLS tenant isolation, pre-tenant bootstrap or GUC-forgery mitigation. The test's Doctor+Supervisor pair is synthetic; the real `approved_sets` remains empty.

