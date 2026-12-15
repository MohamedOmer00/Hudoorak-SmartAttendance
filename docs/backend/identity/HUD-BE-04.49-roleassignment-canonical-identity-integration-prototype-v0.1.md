# HUD-BE-04.49 — RoleAssignment Integration Against Canonical Identity Schema

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / HUD-SEC-03 / Gate B |
| Version | 0.1 |
| Date | 2026-12-15 |
| Status | SYNTHETIC POSTGRESQL INTEGRATION PROTOTYPE; IDENTITY PHYSICAL CONTRACT AND SECURITY APPROVAL OPEN |
| Baseline | HUD-BE-04.41, HUD-BE-04.42, HUD-BE-04.48, HUD-SEC-03 v0.2 |
| PostgreSQL target | PostgreSQL 18.x; disposable CI service 18.7 |

## 1. Purpose and boundary

The previous RoleAssignment proof created its own synthetic `users` and `memberships` tables inside the RBAC test schema. That was useful for proving the RoleAssignment rules, but it did not prove that the proposed identity model could be the actual foreign-key parent.

This work replaces those shadow parents with the canonical proposed schema names:

- `identity.users`
- `identity.memberships`
- `identity.sessions`
- `tenant.organizations`
- `tenant.branches`

RoleAssignment tables live in a separate `security_trial` schema and reference those canonical parent tables directly. The fixture’s lower-case scope/state values follow the reviewed recommendation, but the institutional lifecycle vocabulary and coexistence rules are not approved. The fixture contains no `security_trial.users` or `security_trial.memberships` tables.

**Important:** these are disposable PostgreSQL 18.7 tables implementing the reviewed physical-contract subset. They are not production tables and do not imply that HUD-BE-04.42 has received final physical-schema approval. This is the next engineering proof against the identity contract, not production DDL.

## 2. Physical linkage now exercised

### User

`security_trial.role_assignments.user_id`, request/approval actor columns, RoleTemplate publisher fields and audit actor columns reference `identity.users(user_id)`.

The role-assignment record does not own or duplicate a User entity.

### Membership

The canonical Membership table has:
- UUID Membership primary key;
- User foreign key with RESTRICT delete behavior;
- Organization integer foreign key;
- exact `scope_type` and Membership lifecycle state;
- nullable Branch ID constrained by the scope shape;
- composite unique key `(user_id, membership_id)`;
- composite Organization/Branch reference to `tenant.branches(organization_id, id)`.

The RoleAssignment row has a composite foreign key `(user_id, membership_id)` to `identity.memberships(user_id, membership_id)`. This prevents an assignment from naming one User while borrowing another User's Membership.

The test uses the actual Branch parent relation and keeps the existing integer Organization/Branch key shape. Organization-scoped Membership records use a null Branch ID.

### Session

The synthetic canonical Session table has the composite selected-Membership foreign key `(user_id, selected_membership_id)` to the same Membership key. Its check constraint distinguishes:
- `tenant_membership`: Membership required;
- `none` and `platform`: Membership must be null.

The proof asserts that a Session cannot select another User's Membership and cannot combine a NONE context with a Membership ID.

## 3. Authorization and database privilege boundary in this prototype

The app test always connects as a direct `hudoorak_app` LOGIN. It is not granted direct SELECT on User, Membership, Session, Organization or Branch tables. The integration tests explicitly attempt direct reads and identity ownership/scope mutations and require database denial.

RoleAssignment trigger logic that must inspect canonical Membership data runs through dedicated `SECURITY DEFINER` functions owned by `hudoorak_security_fn_owner`:
- the role-assignment integrity guard;
- exact active role-set validator and deferred constraint trigger;
- append-only assignment event writer;
- Membership-to-RoleAssignment lifecycle cascade;
- a narrow synthetic Membership transition command used by the tests.

The function owner is NOLOGIN, has no elevated role attributes, is not a table owner, and is not a member of `hudoorak_app`. The functions set a fixed `search_path = pg_catalog, pg_temp` and use schema-qualified application relations. The app cannot `SET ROLE` to the function owner.

The Membership transition command is test-only. It is not a production authorization endpoint and its actor/reason inputs have not been approved as a complete membership-administration policy. Production must bind the command to the separately approved identity/session authority and shared audit model.

## 4. Locking convention

The integrated fixture uses the same deterministic transaction advisory-lock keys as the bootstrap proof:

1. `User`: `hudoorak:identity:user:<uuid>`
2. `Membership`: `hudoorak:identity:membership:<uuid>`
3. `RoleAssignment`: row locks acquired in stable Assignment ID order.

The RoleAssignment guard rechecks the User and selected Membership after obtaining the User then Membership lock. The Membership transition command takes User, Membership, then RoleAssignment locks before mutating the Membership and running the assignment cascade.

This proves the synthetic RoleAssignment write path and a membership lifecycle cascade against the linked identity tables. It does not close every identity race. Session revocation, context switching, credential reset, global user suspension, and the full User → Membership → Session → RoleAssignment protocol remain separate PTB/security work.

## 5. Test coverage

The adapted suite retains the previous 25 RoleAssignment PostgreSQL cases and adds seven identity-integration cases:
- FK parent tables are canonical `identity.*`, with no shadow RBAC identity tables;
- direct app reads of User, Membership and Session are denied;
- direct app attempts to mutate User state or Membership ownership/scope are denied;
- Membership lifecycle mutation uses the narrow transition command;
- Session composite ownership FK and context shape are enforced;
- SECURITY DEFINER owners, attributes and fixed search paths are checked;
- the app cannot assume the function-owner role.

The suite contains **32 direct-login PostgreSQL integration tests**. A separate static catalogue suite checks that the fixture, contracts and workflow remain aligned. Results are pending until the PostgreSQL 18.7 workflow logs are inspected.

## 6. Explicit non-goals and remaining blockers

This work does not:
- approve the physical User/Contact/Membership/Session schema;
- implement or approve production Alembic migrations, SQLAlchemy ORM, repositories, FastAPI routes or runtime services;
- add production roles, grants, RLS policies, SECURITY DEFINER functions or effective RBAC permissions;
- implement Organization-scope or Platform authorization;
- complete pre-tenant bootstrap PTB-01..24, stale capability cleanup, HTTP cookie/CSRF/MFA, or connection-pool/proxy proofs;
- implement or approve the full identity Membership/Session revocation and context-switch lifecycle;
- obtain Security, Database, Institution Operations, Legal or Privacy approval for role combinations or identity administration;
- activate the Doctor+Supervisor combination or populate production approved role sets.

The integration fixture does not add actor/reason columns to canonical Membership. Its Membership lifecycle command records a synthetic append-only event in a separate protected `private_identity.membership_lifecycle_events` schema and changes RoleAssignment states in the same transaction. That journal is only a test harness for atomicity and attribution; it does not replace or approve the shared production audit ledger.

The synthetic RoleAssignment tests may create rows with `assignment_state='active'` to verify the database state-machine constraints. This has no relationship to a live permission grant: no runtime PermissionResolver, route authorization or production role assignment is activated.

## 7. Current disposition

| Work item | Status |
|---|---|
| Replace synthetic RBAC User/Membership parent tables with canonical identity schema tables | IMPLEMENTED IN DISPOSABLE FIXTURE |
| Bind RoleAssignment User FK to `identity.users` | IMPLEMENTED IN DISPOSABLE FIXTURE |
| Bind RoleAssignment composite User/Membership FK to `identity.memberships` | IMPLEMENTED IN DISPOSABLE FIXTURE |
| Bind Membership Organization/Branch to tenant tables | IMPLEMENTED IN DISPOSABLE FIXTURE |
| Bind Session selected Membership to the same User/Membership key | IMPLEMENTED IN DISPOSABLE FIXTURE |
| App direct identity-table access | DENIED IN TEST ROLE; amended fixture tests passed |
| RoleAssignment conformance tests against linked identity parents | PASSED — run 49593412705/job 152716749571; 35 integration + 11 static checks |
| Formal identity physical-schema approval | OPEN |
| Security/Database approval of function boundary, grants and lock protocol | OPEN |
| Full PTB and identity race matrix | OPEN |
| Production ORM / Alembic | NOT AUTHORIZED |
| Effective RBAC permissions | NOT AUTHORIZED |

**Conclusion:** RoleAssignment persistence now targets the canonical proposed Identity User and Membership parents in the disposable PostgreSQL prototype instead of maintaining a second RBAC-owned identity. The test proof still needs to pass, and the underlying identity/security gates remain open. No production implementation or RBAC activation is authorized by this document.
