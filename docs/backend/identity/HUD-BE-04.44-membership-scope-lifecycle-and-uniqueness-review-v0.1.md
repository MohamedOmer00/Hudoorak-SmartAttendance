# HUD-BE-04.44 — Membership Scope, Lifecycle and Uniqueness Decision Review

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 / Tenant Context |
| Version | 0.1 |
| Status | PROJECT OWNER ACCEPTED FOR PILOT: ORGANIZATION / BRANCH COEXISTENCE AND MULTI-BRANCH MEMBERSHIPS; OTHER LIFECYCLE POLICY DECISIONS OPEN |
| Parent | HUD-BE-04.43 — Pre-tenant Session Bootstrap Security Design |
| Related artifacts | HUD-BE-04.10, HUD-BE-04.16, HUD-BE-04.41, HUD-BE-04.42 |
| Target database | PostgreSQL 18.x |
| Explicit exclusions | No ORM, Alembic migration, DDL, database change, role grant, RLS, API change, or live Membership mutation |

## 1. Executive recommendation

Preserve one selected Membership as the sole tenant authorization context for each protected request. Do not combine permissions from different Memberships. Keep scope matching **exact**, not hierarchical:

- Organization Membership authorizes only an Organization-scoped resource.
- Branch Membership authorizes only a resource in that exact Organization and Branch.
- Branch Membership never reaches the Organization or another Branch.
- Organization Membership does not silently inherit access to Branch-scoped records.
- A user who needs both Organization-level and Branch-level operations must hold separately authorized Memberships and select the appropriate one for each session context.

This exact-scope rule matches the current executable contract in:
- `FakeMembershipContext.assert_scope` in `tests/identity/support/fakes.py`;
- `FakeAuthorization.require` in the same module;
- the positive/negative cases in `tests/identity/test_identity_foundation.py`, including `test_organization_membership_does_not_implicitly_cover_branch`.

It is deliberately conservative. Any future proposal for Organization-to-Branch scope inheritance must be a separate authorization design, not an unnoticed change to the fake or a database FK.

For data modeling, retain the proposed two partial unique indexes, **conditionally** allowing:
- one current Organization Membership per User/Organization;
- one current Branch Membership per User/Organization/Branch;
- coexistence of an Organization Membership and Branch Memberships;
- multiple Branch Memberships for distinct Branches.

The project owner explicitly accepted this coexistence and multi-branch model for the pilot on 2026-12-15. This acceptance settles the product cardinality decision for the pilot baseline; it does not approve the remaining Membership lifecycle transitions, institutional role authority, or database implementation.

## 2. Evidence and consistency findings

### 2.1 Existing accepted boundaries

The current logical baseline and tests establish:

1. One Membership belongs to one User and one Organization.
2. Its tenant scope is exactly Organization or one Branch.
3. Platform is not a Membership.
4. A request uses one Session-selected Membership.
5. Permissions are keyed to the selected Membership; grants from other Memberships are never unioned.
6. Branch Membership cannot widen to Organization or sibling-Branch scope.
7. Organization Membership currently does not implicitly cover Branch-scoped resources.

### 2.2 Cross-document discrepancies

The physical documents currently differ:

| Concern | HUD-BE-04.10 / 04.16 | HUD-BE-04.41 |
|---|---|---|
| Scope values | `organization`, `branch` | `ORGANIZATION`, `BRANCH` |
| State column | `lifecycle_state` in 04.10 | `membership_state` in 04.41 |
| Suggested state names | Lifecycle vocabulary not finalized | PENDING, ACTIVE, SUSPENDED, ENDED |
| Current-row predicate | `ended_at IS NULL` | `ended_at IS NULL` |

The final schema contract should use one canonical representation. This proposal recommends:

- Column name: `membership_state`.
- Persisted scope values: lower-case `organization`, `branch`.
- Persisted states: lower-case `pending`, `active`, `suspended`, `ended`.
- Keep `ended_at` as the lifecycle terminal timestamp.
- Python enum member names may remain uppercase, but the database values should be explicit lower-case strings.

This aligns persisted status values with the existing Organization and Branch models, which use lower-case status strings. HUD-BE-04.10 should be amended/superseded for this Membership column/value vocabulary before DDL is prepared.

## 3. Recommended scope semantics

### 3.1 Organization scope

A Membership with `scope_type = 'organization'` must have `branch_id IS NULL`.

It is usable only for Organization-scoped operations. It does not automatically authorize Branch-scoped resources. An institution-wide administrator who must also perform Branch-scoped operational work should receive a separate Branch Membership for the relevant Branch, or the operation must be explicitly modeled as an Organization-scoped action with a clear organization-level target.

### 3.2 Branch scope

A Membership with `scope_type = 'branch'` must have `branch_id IS NOT NULL`.

The pair `(organization_id, branch_id)` must reference `branches(organization_id, id)`. It grants no scope over:
- the Organization as a whole;
- another Branch in the same Organization;
- another Organization;
- Platform resources.

The Session resolver and AuthorizationPort must compare the exact selected scope against the resource scope. Database referential integrity supplements this check; it does not replace it.

### 3.3 Platform

Platform is not stored as a Membership scope. The Membership table permits only `organization` and `branch`. Platform access uses its own principal/grant resolver, remains blocked by AUTH-OPEN-12, and must fail closed until approved.

## 4. Coexistence and cardinality recommendation

### 4.1 Recommended model

Recommend allowing all of these independently issued relationships:

- one current Organization Membership for a User in an Organization;
- one current Branch Membership for that User in each Branch;
- one Organization Membership to coexist with one or more Branch Memberships.

This supports a person who is separately appointed to institution-wide duties and branch-specific duties, or who works across multiple Branches. It does **not** mean their permissions combine. Each request still selects one Membership, and the scope must match exactly.

### 4.2 Candidate uniqueness indexes

Keep the two candidate indexes from HUD-BE-04.16:

~~~sql
-- Design only; not approved DDL.
CREATE UNIQUE INDEX uq_memberships_current_organization
ON identity.memberships (user_id, organization_id)
WHERE scope_type = 'organization'
  AND ended_at IS NULL;

CREATE UNIQUE INDEX uq_memberships_current_branch
ON identity.memberships (user_id, organization_id, branch_id)
WHERE scope_type = 'branch'
  AND ended_at IS NULL;
~~~

They enforce uniqueness independently at each scope. They intentionally permit Organization/Branch coexistence and multiple Branch Memberships in different Branches.

PostgreSQL partial unique indexes can enforce uniqueness over only rows that satisfy their predicate. Therefore the meaning of `ended_at IS NULL` must be stable and testable; it cannot be an application-only convention. See PostgreSQL 18 partial-index and constraint documentation in the references.

### 4.3 If the institution rejects coexistence

Do not simply keep the two indexes and claim the policy has been enforced. Those two indexes do not prevent Organization/Branch coexistence.

If institution policy prohibits coexistence but permits several Branch memberships, the final schema needs a different database-level invariant—likely a serialized trigger/constraint design with a canonical lock strategy—or a different normalized relationship model. Do not add an application pre-check as the sole protection against concurrent conflicting inserts.

If institution policy permits only one Membership of any scope per User/Organization, a single partial unique index over `(user_id, organization_id)` for all current rows may suffice, but it would also prohibit multiple Branch Memberships. That is a different product model and must be accepted explicitly.

No such alternative is selected by this proposal.

## 5. Recommended definition of “current”

A Membership is current if and only if `ended_at IS NULL`.

Under this rule:
- `pending` is current and reserves its uniqueness slot;
- `active` is current and may authorize subject to exact scope and separate permission;
- `suspended` is current but never authorizes;
- `ended` is not current and has a non-NULL `ended_at`.

Required consistency check after lifecycle approval:

~~~sql
CHECK (
  (membership_state = 'ended' AND ended_at IS NOT NULL)
  OR
  (membership_state <> 'ended' AND ended_at IS NULL)
)
~~~

This predicate avoids duplicate “current” relationships while a Membership is pending or temporarily suspended. A pending invitation/request that is withdrawn or declined must transition to the terminal ended state and retain its audit trail; it must not be deleted to free the unique slot.

## 6. Lifecycle proposal

The following is the recommended lifecycle model, but transition authority belongs to the institution and Product owner.

| From | To | Recommendation | Authorization boundary |
|---|---|---|---|
| PENDING | ACTIVE | Permit | Institution-authorized approver / invitation acceptance workflow |
| PENDING | ENDED | Permit | Authorized cancellation, rejection or withdrawal workflow |
| ACTIVE | SUSPENDED | Permit | Authorized institution administrator; reason and audit required |
| ACTIVE | ENDED | Permit | Authorized institution authority; reason and audit required |
| SUSPENDED | ACTIVE | Permit as reactivation | Explicit authorized review; audit; do not silently restore old Sessions |
| SUSPENDED | ENDED | Permit | Authorized institution authority; reason and audit required |
| ENDED | Any other state | Reject | Terminal history; create a new Membership with a new ID if a new relationship is authorized |

Additional invariants:

- Do not mutate a Membership's User, Organization or Branch scope in place.
- A branch transfer is: end old Branch Membership, then create a new Membership for the destination Branch.
- Promotion from Branch to Organization scope is a new Organization Membership, not a widening of the Branch Membership.
- Rejoining after an ended relationship creates a new Membership row and a new Membership ID.
- Suspending a Membership denies new protected actions and revokes Sessions bound to it; reactivation does not resurrect old revoked Sessions automatically.
- Membership existence is not a role and does not by itself grant permissions.
- Membership changes must write mandatory audit evidence atomically with the state change.

The schema needs an approved lifecycle reason/audit contract before mutation APIs or transition-specific columns are finalized. IF-MEM-002 remains unapproved; this proposal does not authorize a removal endpoint.

## 7. Database constraint and index matrix

| ID | Candidate invariant | Proposed database mechanism | Status |
|---|---|---|---|
| MEM-DB-01 | One Membership belongs to one User | FK `user_id → identity.users(user_id)`, RESTRICT | Required |
| MEM-DB-02 | Organization exists | FK `organization_id → organizations(id)`, RESTRICT | Required |
| MEM-DB-03 | Branch belongs to same Organization | Composite FK `(organization_id, branch_id) → branches(organization_id, id)`, RESTRICT | Required for Branch scope |
| MEM-DB-04 | Exact Organization/Branch shape | CHECK lower-case scope and branch NULL/non-NULL relationship | Required |
| MEM-DB-05 | Session can select only its own Membership | UNIQUE `(user_id, membership_id)` plus composite Session FK | Required |
| MEM-DB-06 | Only the four canonical Membership states persist | CHECK on `membership_state` | After institution approves lifecycle vocabulary |
| MEM-DB-07 | Ended timestamp is consistent with ended state | CHECK shown in Section 5 | After lifecycle approval |
| MEM-DB-08 | At most one current Organization Membership per User/Organization | Partial unique index from Section 4 | Conditional on coexistence/lifecycle approval |
| MEM-DB-09 | At most one current Branch Membership per User/Organization/Branch | Partial unique index from Section 4 | Conditional on coexistence/lifecycle approval |
| MEM-DB-10 | Full Membership history remains addressable by User | Non-partial index `(user_id, created_at DESC)` | Recommended |
| MEM-DB-11 | Institution administrators can list Memberships by Organization/User/state | Non-partial index `(organization_id, user_id, membership_state)` | Validate against query plan |
| MEM-DB-12 | Branch operations can list Memberships by Organization/Branch/state | Non-partial index `(organization_id, branch_id, membership_state)` | Validate against query plan |
| MEM-DB-13 | No destructive deletion of identity history | RESTRICT foreign keys; no cascade delete | Required |
| MEM-DB-14 | Platform cannot be represented as Membership | CHECK scope set limited to organization/branch | Required |

The indexes in MEM-DB-10..12 are candidates pending actual query plan review. Do not mechanically add overlapping indexes if the final query workload or another key already provides the access path.

## 8. Exact scope evaluator contract

The current implementation/test fake uses exact equality:

`selected_membership.scope == requested_resource.scope`

Keep that behavior as the pilot baseline. The required acceptance tests are:

| Test ID | Membership | Requested resource | Expected |
|---|---|---|---|
| MEM-SCOPE-01 | Organization A | Organization A | Allow scope check; permission still required |
| MEM-SCOPE-02 | Organization A | Branch A1 | Deny; no implicit inheritance |
| MEM-SCOPE-03 | Branch A1 | Branch A1 | Allow scope check; permission still required |
| MEM-SCOPE-04 | Branch A1 | Organization A | Deny scope widening |
| MEM-SCOPE-05 | Branch A1 | Branch A2 | Deny sibling-Branch access |
| MEM-SCOPE-06 | Branch A1 | Branch B1 | Deny cross-Organization access |
| MEM-SCOPE-07 | Any tenant Membership | Platform | Deny; use separate Platform resolver |
| MEM-SCOPE-08 | User has Membership A1 and A2 but Session selected A1 | Resource in A2 | Deny; no permission union |
| MEM-SCOPE-09 | Session selects Membership suspended or ended | Any protected tenant resource | Deny before permission grant |
| MEM-SCOPE-10 | Session references another User's Membership | Any protected tenant resource | Deny via resolver and composite FK |

The phrase “Allow scope check” is not authorization by itself. A separate permission must still be granted to the selected Membership for the requested operation.

## 9. Required race and lifecycle tests

These are new Membership-specific test obligations; none were run by this design document.

| Test ID | Scenario | Expected |
|---|---|---|
| MEM-LC-01 | Two concurrent inserts for the same current Organization scope | One commit; the other gets unique violation/conflict |
| MEM-LC-02 | Two concurrent inserts for the same current Branch scope | One commit; the other gets unique violation/conflict |
| MEM-LC-03 | Same User receives Memberships for two different Branches | Both permitted under the recommended model |
| MEM-LC-04 | Same User receives Organization and Branch Memberships in one Organization | Both permitted under the recommended model |
| MEM-LC-05 | Suspended Membership followed by duplicate insert at same scope | Duplicate rejected while suspended row remains current |
| MEM-LC-06 | Pending Membership followed by duplicate insert at same scope | Duplicate rejected while pending row remains current |
| MEM-LC-07 | End old Membership and create replacement in one serialized transaction | New current row allowed; old history preserved |
| MEM-LC-08 | Attempt to reactivate ENDED Membership | Rejected; new row required |
| MEM-LC-09 | Suspend Membership concurrently with Session context selection | No stale Session context survives; agreed lock order enforced |
| MEM-LC-10 | Suspend/End Membership | All Sessions selecting it are revoked atomically with required audit |
| MEM-LC-11 | Reactivate suspended Membership | New context selection required; prior revoked Sessions remain revoked |
| MEM-LC-12 | Change branch_id or scope_type in place | Rejected by application lifecycle policy and audit invariant |
| MEM-LC-13 | Audit write fails during suspension/ending | Entire Membership and Session change rolls back |
| MEM-LC-14 | Membership history query | Returns historical and current rows, including suspended and ended rows, scoped to the owning User |

## 10. Authority decisions and owner acceptance

The project owner accepted these two pilot product rules on 2026-12-15:

1. A User may hold one current Organization Membership and one or more current Branch Memberships in the same Organization at the same time.
2. A User may hold current Memberships in multiple Branches of the same Organization.

These accepted rules mean the two separate partial unique indexes in Section 4 are the correct cardinality model for the pilot. They allow Organization/Branch coexistence and multiple Branch assignments, while preventing duplicates at the exact same scope. They do not combine permissions: every protected request still uses exactly one Session-selected Membership and exact resource-scope matching.

The following decisions remain open and must be resolved before final physical schema approval:

3. Whether `pending` and `suspended` rows are current and uniqueness-reserving until ended.
4. Whether the proposed lifecycle transitions and terminal nature of ENDED are accepted.
5. Which institutional roles may issue, activate, suspend, reactivate or end each Membership scope, and what audit reason is mandatory.

Until those remaining answers are recorded:
- retain the two partial unique indexes as the accepted pilot cardinality design, but do not create them in DDL yet;
- do not implement Membership mutation APIs;
- do not infer access from descriptive role labels;
- keep protected actions fail-closed.

## 11. Gate status and conclusion

| Work item | Status |
|---|---|
| First-pass physical schema review | Completed with amendments in HUD-BE-04.42 |
| Pre-tenant bootstrap recommendation | Documented in HUD-BE-04.43; Security/Database review remains open |
| Membership scope evaluator | Exact-scope behavior preserved from existing test contracts |
| Membership coexistence and multi-branch cardinality | ACCEPTED by project owner for pilot; two separate partial unique indexes selected at design level |
| Final physical schema approval | OPEN |
| SQLAlchemy ORM / Alembic | NOT AUTHORIZED |
| PostgreSQL identity integration tests | NOT STARTED |
| Database privilege/RLS review | Later step; NOT STARTED |

**Conclusion:** retain exact scope equality; accept Organization/Branch coexistence and multiple Branch Memberships as the pilot cardinality model; preserve distinct selected Membership contexts; and use the two separate current-row partial unique indexes in the eventual schema. The owner acceptance does not settle pending/suspended uniqueness semantics, lifecycle transition authority, or permission policy. Those remain open and must be resolved before ORM/Alembic implementation.

No code, database object, migration, role, grant, RLS policy or runtime behavior was changed.

## 12. References

1. PostgreSQL 18, Constraints: https://www.postgresql.org/docs/18/ddl-constraints.html
2. PostgreSQL 18, Partial Indexes: https://www.postgresql.org/docs/18/indexes-partial.html
3. PostgreSQL 18, CREATE INDEX: https://www.postgresql.org/docs/18/sql-createindex.html
4. HUD-BE-04.10 — RG-04 PostgreSQL Physical ERD and Constraint Proposal.
5. HUD-BE-04.16 — RG-04 Membership Scope and Uniqueness Proposal.
6. HUD-BE-04.41 — User, Session and Membership Persistence Contract.
7. HUD-BE-04.42 — Physical User / Session / Membership Schema Review.
8. HUD-BE-04.43 — Pre-tenant Session Bootstrap Security Design.
9. Existing test-only contracts: `tests/identity/support/fakes.py` and `tests/identity/test_identity_foundation.py`.
