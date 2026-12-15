# HUD-SEC-03 — RoleAssignment and Exact Role-Combination Persistence Design

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Version | 0.2 |
| Status | POSTGRESQL 18.7 CONFORMANCE PROTOTYPE PASSED — NOT APPROVED FOR PRODUCTION DDL / ORM |
| Date | 2026-12-15 |
| Parent Gate | HUD-BE-04.47 — Gate B final engineering review |
| Related policy | HUD-SEC-02 v0.3; owner-approved multi-role Membership model |
| Target database | PostgreSQL 18.x |
| Prototype | Separate disposable schema; direct hudoorak_app login for every app assertion; GitHub Actions run 49573428577 passed |
| Explicit exclusions | No production identity schema, ORM, Alembic migration, real DB grants/RLS, SECURITY DEFINER, API binding or effective permission activation |

## 1. Purpose and decision

This design translates the accepted multi-role decision into normalized, versioned storage. It does not store a comma-separated role list or permission array on Membership.

The model consists of:
1. Immutable permission definitions and immutable versioned RoleTemplates.
2. Versioned role-composition policy.
3. Exact RoleCombination headers and normalized members.
4. Organization-specific Institution Operations and Security approval evidence.
5. Independent RoleAssignment rows with lifecycle and provenance.
6. Membership-first locking and deferred exact-set validation.
7. Assignment transition evidence.

Effective permissions are the union of active RoleAssignments on the one server-selected Membership, only after the full active role set exactly matches a published/approved RoleCombination for that Membership scope and Organization. Every permission still requires its own resource relationship, scope predicate and hard-deny checks.

The real approved role-combination allowlist remains empty. CI fixtures are synthetic and never imported into any live institution database.

## 2. Entity model

| Table | Responsibility |
|---|---|
| security.permissions | Immutable permission key/resource/action/scope metadata and lifecycle |
| security.role_templates | Immutable role family/version and compatible Membership scope |
| security.role_template_scope_compatibility | Allowed Membership scopes for each RoleTemplate version |
| security.role_template_permissions | Normalized RoleTemplate-to-permission mapping |
| security.role_policy_versions | Versioned policy publication boundary |
| security.role_combinations | One exact set of RoleTemplate versions for one scope and policy version |
| security.role_combination_members | Exact member roles of the combination |
| security.role_combination_approvals | Organization-specific Institution Operations and Security approval |
| security.role_assignments | One independent role grant to one User/Membership |
| security.role_assignment_events | Append-only assignment transition evidence with deterministic event_seq ordering in the prototype; not a substitute for AUD-ERD-01 |

Production FKs must reference canonical identity.users and identity.memberships. The PostgreSQL test uses synthetic parent tables with the same User/Membership composite key shape.

## 3. Permission and RoleTemplate registry

### 3.1 Permissions

Proposed fields:
- permission_id: immutable stable identifier, still needs AUTH-OPEN-12 approval.
- permission_key: unique machine key.
- resource_key, action_key and scope_kind.
- data_sensitivity, requires_step_up and delegable (false throughout the current pilot).
- catalogue_state: draft, published or retired.
- created_at, published_at and retired_at.

HUD-PERM-001..085 remain proposed identifiers, not production IDs. Published permission definitions are immutable; corrections require a new approved version/identifier.

### 3.2 RoleTemplates

Proposed fields:
- role_template_id UUID PK.
- role_key such as ROLE-DOCTOR.
- template_version integer > 0.
- template_state: draft, published or retired.
- display_name_ar and display_name_en.
- timestamps.
- normalized role_template_scope_compatibility rows: organization and/or branch.

Compatibility:
- Institution Administrator: Organization Membership only.
- Branch Administrator, Doctor and Supervisor: Branch Membership only.
- Student: Organization or Branch only when the verified Student identity link matches that exact institution/branch.
- Platform Administrator: separate principal; never a tenant RoleTemplate.

Membership compatibility is distinct from permission resource scope. A Doctor permission may be ASSIGNED_RESOURCE, but this never widens the Membership scope.

## 4. Versioned exact combination model

### 4.1 Policy version

role_policy_versions stores:
- policy_version_id UUID PK;
- monotonically increasing version_number;
- policy_state: draft, published, retired;
- created/published timestamps and actors;
- change and review references.

Published versions and their combinations/members are immutable. A policy correction creates a new version; assignments are not silently reinterpreted.

### 4.2 Exact combination

role_combinations stores:
- combination_id UUID PK;
- policy_version_id;
- combination_key;
- membership_scope_type: organization or branch;
- combination_state: draft, published or retired;
- timestamps.

role_combination_members stores one row per exact RoleTemplate version. Its primary key is (combination_id, role_template_id).

The complete member set is exact. No pairwise, subset or transitive inference exists. The pilot cap is two current/nonterminal assignments per Membership; a third is rejected.

### 4.3 Organization and Security approvals

role_combination_approvals stores:
- combination_id and organization_id;
- approval_domain: institution_operations or security;
- decision: approved or rejected;
- approved_by_user_id and approved_at;
- reason_code and non-secret review reference.

The two approval domains must be approved by distinct users. The application must independently prove that each approver has the real authority. A stored approver ID is evidence, not authorization.

A multi-role assignment requires two additional distinct authorized Institution Administrators for the target assignment. The initiator and approver cannot be the target or each other. This is separate from the Operations/Security policy approvals.

### 4.4 Pilot compatibility register

| Exact role set | Pilot disposition | Required control |
|---|---|---|
| Each single role | Baseline candidate; not production-published by this design | Published template, permission and exact single-role combination |
| Doctor + Supervisor | Candidate only; not approved | Exact Branch; Operations and Security approval; two-person assignment approval; self-verification/self-review denied |
| Branch Administrator + Supervisor | Prohibited | Separation-of-duties conflict |
| Branch Administrator + Doctor | Deferred / denied in pilot | Independent schedule/lecture controls are not designed |
| Student + staff/admin | Prohibited on the same Membership | Distinct eligibility/conflict-of-interest controls |
| Institution Administrator + Branch Administrator | Prohibited on the same Membership | Different Membership scope types |
| Platform + any tenant role | Prohibited | Separate principal and resolver |
| Any unlisted set or any set of three roles | Deny | Exact published set required |

The real approved combination list is empty. Doctor + Supervisor is not operational.

## 5. RoleAssignment model

One row is one independently attributable assignment:

| Column | Proposed rule |
|---|---|
| assignment_id | UUIDv4 PK |
| user_id, membership_id | FK; composite pair proves Membership belongs to the User |
| role_template_id | FK to immutable RoleTemplate version |
| policy_version_id | FK to policy version used for evaluation |
| assignment_state | pending, active, suspended, revoked, expired |
| requested_by_user_id | FK; cannot be the target |
| approved_by_user_id | Nullable for a pending request; for multi-role activation must be distinct and not target |
| reason_code | Required for assignment and lifecycle changes |
| source_reference | Optional non-secret appointment/admission/ticket reference |
| requested_at, first_activated_at, suspended_at, revoked_at, expired_at | Server timestamps with state/timestamp CHECK |
| last_changed_by_user_id | Actor for latest transition |
| request_correlation_id | Non-secret correlation |

Required indexes and constraints:
- Composite FK (user_id,membership_id) to identity.memberships(user_id,membership_id), ON DELETE RESTRICT.
- RoleTemplate and policy-version FKs, ON DELETE RESTRICT.
- Partial unique index on (membership_id, role_template_id) where state is pending, active or suspended.
- Indexes on (user_id,membership_id,assignment_state), (membership_id,assignment_state), and (role_template_id,assignment_state).
- Requester cannot equal target.
- Approver cannot equal target or requester.
- At most two nonterminal/current assignments (pending/active/suspended) per Membership in the proposed pilot. This is deliberately stricter than counting only active rows and prevents pending/suspended assignments accumulating beyond the composition limit.

### 5.1 Assignment lifecycle

| Current state | Allowed next states | Terminal? |
|---|---|---:|
| pending | active, revoked, expired | No |
| active | suspended, revoked, expired | No |
| suspended | active after fresh approval/revalidation, revoked, expired | No |
| revoked | none; later grant requires new Assignment ID | Yes |
| expired | none; later grant requires new Assignment ID | Yes |

An assignment contributes only when active, its User/Membership is eligible, the template/permissions/policy are published, its scope is compatible, the complete active set is approved, and every permission's own predicates pass.

Membership suspension suspends active assignments. Membership ending terminally revokes pending/active/suspended assignments. Membership reactivation does not revive old assignments automatically.

## 6. Cross-row enforcement

A simple CHECK constraint cannot count other RoleAssignment rows or compare the complete active role set. The PostgreSQL prototype therefore separates row-local and cross-row controls.

### 6.1 Immediate row-local guards

- FKs, CHECKs and partial unique indexes enforce local identity, lifecycle and duplicate invariants.
- A BEFORE-row trigger locks/revalidates the exact Membership and checks template-scope compatibility and the two-current-assignment cap.
- The application command must acquire the canonical lock order first: User → Membership → RoleAssignments sorted by ID. The trigger is a backstop, not a substitute for the service lock protocol.

### 6.2 Deferred exact-set guard

A DEFERRABLE INITIALLY DEFERRED AFTER ROW constraint trigger validates the final transaction state:
1. Find all active assignments for each affected Membership.
2. If there are none, no role permission is effective.
3. Reject more than two.
4. Require all active assignments to use one published policy version.
5. Compare the complete active RoleTemplate ID set with one published RoleCombination using exact set equality: same count, no missing member and no extra member.
6. Require combination scope to match the Membership scope.
7. Require approved Institution Operations and Security approval rows for the Membership's Organization, by distinct users.
8. For a two-role set, require two distinct assignment-level Institution Administrator approvals, neither the target.
9. Deny if any role/template/permission/policy is draft, suspended, retired, missing or inconsistent.

The trigger is a database invariant, not proof that the actors were authorized. The application AuthorizationPort still evaluates the grantor/approver's real Membership, permissions and separation-of-duties constraints.

### 6.3 Role removal and overlapping permissions

When one assignment is revoked, the resulting active set is checked at commit. If the remaining active role set is an approved single role or exact combination, it remains effective. A permission unique to the revoked assignment disappears. An overlapping permission remains only if another active assignment independently supplies it. Every allow result retains contributing Assignment IDs and template/policy versions.

No stale cached allow may survive a committed revocation. No permission crosses Memberships.

### 6.4 Concurrency

The service locks User → Membership → current RoleAssignments in stable order, then validates the complete set and writes audit atomically. Concurrent additions serialize on the Membership row; the deferred trigger rejects an unapproved final set.

## 7. Membership lifecycle propagation

In one transaction:
- active → suspended: active RoleAssignments become suspended.
- active → ended: pending/active/suspended RoleAssignments become revoked.
- suspended → active: old assignments stay suspended.
- a replacement after ended uses a new Membership ID and new RoleAssignments.

The prototype has a parent-Membership transition trigger to prove atomic propagation. Production must integrate with the approved identity service and full User → Membership → Session → RoleAssignment lock order.

## 8. Audit and event history

role_assignment_events is an append-only domain-history aid for the prototype: assignment ID, old/new state, actor, reason and timestamp.

It is not a replacement for the shared audit.audit_events ledger. Production must write the scoped audit record in the same transaction once AUD-ERD-01/02 and read/write boundaries are approved. Audit failure must roll back the RoleAssignment change. Never store passwords, Session secrets/digests, CSRF, MFA, phone/email or biometric payload in assignment audit metadata.

## 9. PostgreSQL conformance evidence

The suite uses PostgreSQL 18.7 in a disposable CI database named `hudoorak_rbac_test`, under the isolated `rbac_trial` schema. Synthetic users and memberships mirror the accepted composite key shape; this is not an identity-module integration test.

### 9.1 Successful CI execution — 2026-12-15

GitHub Actions workflow **RBAC RoleAssignment PostgreSQL Conformance** passed:

- Workflow run: `49573428577`.
- Job: `152644907591` — `rbac-role-assignment-postgres`.
- Static contract/fixture checks: **12 passed**.
- PostgreSQL integration tests: **25 passed**.
- Total: **37 passing checks/tests**.
- All **32** RBAC-PG-001..RBAC-PG-032 Given/When/Then contracts are recorded as executed successfully in the disposable prototype suite.

The PostgreSQL suite verified direct `current_user = 'hudoorak_app'`, restricted role attributes, no schema CREATE, exact Membership ownership/scope, one- and two-role approved synthetic sets, missing approval and incompatible-set denial, max-two and duplicate guards, lifecycle transitions/cascades, append-only event history, rollback on event-write failure, source attribution, no cross-Membership permission union, policy immutability and concurrent conflicting additions.

The successful test run does not certify the production identity tables, actual SQLAlchemy identity adapters, production AuthorizationPort, RLS/tenant isolation, or the pre-tenant bootstrap function. Expected PostgreSQL ERROR log entries from negative tests are deliberate assertions; the unittest suite completed with `OK` and zero failures/errors.

### 9.2 Direct-login boundary and test-only lock column

- Schema creation, seeding and schema teardown use the separate CI admin connection.
- All application assertions use a real direct `hudoorak_app` login and verify `current_user`; no `SET ROLE` is used.
- The app role is NOSUPERUSER, NOCREATEDB, NOCREATEROLE, NOREPLICATION and NOBYPASSRLS, with `rbac_trial` USAGE but no CREATE.
- The synthetic `rbac_trial.users` parent table includes a test-only `lock_version` column. The app role receives `UPDATE(lock_version)` only, allowing the PostgreSQL `SELECT ... FOR UPDATE` lock protocol without UPDATE privilege on `user_id` or `account_state`. This is a conformance-fixture technique, **not an approved production GRANT or a decision to add this column to `identity.users`**; production lock strategy and privilege boundaries remain under Security/Database review.
- The event journal uses an identity-backed `event_seq` for deterministic append-only ordering. It is an isolated prototype journal, not the shared audit ledger.
- The CI workflow drops the entire `rbac_trial` schema after the test suite and verifies it is absent.

No production database, `hudoorak_dev`, or `hudoorak_migration_test` is touched.

Every application-path assertion must use direct current_user = hudoorak_app. Schema/fixture creation and cleanup use a separate admin connection. The app login must have no superuser/createdb/createrole/replication/BYPASSRLS attributes. No SET ROLE is accepted. Test-local privileges are isolated to the prototype schema and are not production GRANT recommendations.

Required cases include:
- direct app login and role attributes;
- composite User/Membership FK and foreign-owner rejection;
- duplicate assignment prevention;
- membership-scope compatibility;
- denial of unpublished/unapproved combinations;
- synthetic exact-set positive pair;
- denial of unlisted sets, incompatible pairs and a third assignment;
- distinct policy-domain approvers and distinct assignment approvers;
- state transitions and terminal states;
- Membership suspension/ending propagation and no reactivation revival;
- source attribution and overlapping permission union inside one Membership;
- no cross-Membership permission union;
- concurrent assignment writes;
- transition-event/audit-failure rollback;
- published policy/template immutability.

Synthetic Doctor + Supervisor data in a CI test is not an approved production combination.

## 10. Production blockers

This design does not close:
- Gate B physical User/Contact/Membership/Session DDL approval.
- AUTH-OPEN-06 credential storage.
- AUTH-OPEN-07/15 contact ownership/canonicalization/privacy.
- AUTH-OPEN-01/14 session, cookie, CSRF, MFA and revocation policy.
- Pre-tenant bootstrap security approval and PTB tests.
- AUD-ERD-01/02 security/audit/legal/privacy approvals.
- AUTH-OPEN-12 canonical permission IDs, Platform model and API bindings.
- GB-11 shared-GUC/tenant-RLS threat.
- Institutional approval of exact role combinations; approved_sets remains empty.

The prototype therefore does not create production ORM models or Alembic revisions and does not enable a permission. After Gate B closes, the production schema must be generated against the approved real identity/audit objects and the PostgreSQL integration suite rerun against them.

## 11. References

1. HUD-BE-04.41 through 04.47.
2. HUD-SEC-02 v0.3.
3. HUD-DB-02 — PostgreSQL roles, RLS and runtime boundaries.
4. PostgreSQL 18 CREATE TRIGGER: https://www.postgresql.org/docs/18/sql-createtrigger.html
5. PostgreSQL 18 CREATE FUNCTION: https://www.postgresql.org/docs/18/sql-createfunction.html
6. PostgreSQL 18 Partial Indexes: https://www.postgresql.org/docs/18/indexes-partial.html


## 12. Prototype outcome and production boundary

The PostgreSQL prototype is **passed as an isolated storage conformance experiment**. It does not approve production schema design or authorize ORM/Alembic work. The synthetic exact Doctor+Supervisor combination used in CI is only test data; the real project's `approved_sets` remains empty.

Remaining before production implementation:
- approve the physical User/Contact/Membership/Session schema and bootstrap strategy;
- resolve credentials, contacts, session assurance, audit/legal/privacy and shared-GUC/RLS blockers;
- approve canonical RBAC IDs and exact role combinations by Institution Operations and Security;
- bind API operations to canonical permission IDs and test actual AuthorizationPort;
- integrate RoleAssignment FKs with the real identity schema and rerun migrations/integration tests under direct app login.

The current design retains the required User → Membership → RoleAssignments lock order. The CI-only `lock_version` permission is not a production privilege recommendation.
