# HUD-BE-04.16 — RG-04 Membership Scope and Uniqueness Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04; related AUTH-OPEN-12 and RG-03 membership lifecycle |
| Version | 0.1 |
| Status | ENGINEERING RECOMMENDATION — PRODUCT / INSTITUTION / SECURITY ACCEPTANCE REQUIRED |
| Branch | `feature/hudoorak-identity-domain-model-proposal` |
| Related physical model | HUD-BE-04.10 |
| Contract baseline | HUD-BE-03.2 — 34 operations / 22 logical interfaces |

## 1. Purpose and existing contract shape

The accepted identity OpenAPI baseline defines:
- `listMyMemberships` — returns the authenticated User's own membership choices;
- `selectMyMembershipContext` — accepts one opaque `membership_id` as a context-selection request and requires server-side revalidation;
- `listInstitutionMemberships` and `readInstitutionMembership` — read membership records within the caller's authorized institution/branch scope;
- `proposeMembershipRemoval` — remains `IF-MEM-002-PROPOSAL` / `GAP_PROPOSAL`, not approved or operational.

The `MembershipSummary` response can include an optional `branch_reference`, which is consistent with institution-wide and branch-specific membership scopes. Role labels are display-only and are not authorization grants.

This proposal clarifies scope and uniqueness semantics without modifying the accepted API contract or authorizing role grants.

## 2. Recommended scope semantics

A Membership is a User's separately managed access relationship within one Organization, scoped either to the Organization or to one Branch.

- `scope_type = 'organization'`: `branch_id IS NULL`; this is an institution-wide membership context.
- `scope_type = 'branch'`: `branch_id IS NOT NULL`; this context is restricted to exactly one Branch belonging to the same Organization.
- Membership existence alone grants no permission.
- Roles and permissions remain separate entities and require AUTH-OPEN-12 approval.
- The current selected membership context is a request/session scope selector, not proof of identity or authority.

### 2.1 Coexisting organization and branch memberships

**Recommendation:** Permit a User to hold one current Organization-scoped Membership and one current Membership for each distinct Branch in the same Organization, where institutional policy has explicitly granted those relationships.

This is more flexible than silently forbidding all overlap. It permits a user to hold an institution-wide administrative relationship and a separate branch-specific operational relationship, while preserving explicit scope selection.

The hard security rule is:

**One protected request is authorized from exactly one current Membership context. Permissions are never unioned across other Memberships merely because they belong to the same User or Organization.**

The selected Membership determines the maximum scope available to the request:
- a Branch Membership cannot act outside that Branch;
- an Organization Membership may act at institution scope only for operations whose approved permission explicitly supports that scope;
- a role label, other Membership, or client-supplied branch ID cannot broaden the selected scope;
- all tenant/branch scope is derived and revalidated server-side.

The institution must confirm whether this coexistence model matches its staff appointment and delegation practices before the physical schema is accepted.

## 3. Current-row uniqueness proposal

The meaning of “current” should be independent of whether a Membership is active or suspended. A suspended Membership remains a current relationship until it is formally ended; it should not be duplicated by creating a second row with the same scope.

Recommended candidate partial unique indexes:

```sql
CREATE UNIQUE INDEX uq_memberships_current_organization
ON identity.memberships (user_id, organization_id)
WHERE scope_type = 'organization'
  AND ended_at IS NULL;

CREATE UNIQUE INDEX uq_memberships_current_branch
ON identity.memberships (user_id, organization_id, branch_id)
WHERE scope_type = 'branch'
  AND ended_at IS NULL;
```

These indexes permit:
- one current Organization-scoped Membership per User/Organization;
- one current Branch-scoped Membership per User/Organization/Branch;
- multiple current branch memberships for the same User in one Organization;
- coexistence of one Organization-scoped Membership with specific Branch memberships.

They do not define the lifecycle vocabulary or grant authority. Exact names, predicates and the meaning of `ended_at` must align with the approved membership lifecycle.

Required table constraints remain:
- Organization Membership → branch_id NULL;
- Branch Membership → branch_id NOT NULL;
- `(organization_id, branch_id)` composite FK to `branches(organization_id, id)`;
- no cascade delete of Membership history or global User.

## 4. Context-selection and authorization rules

When the User selects a Membership:
1. the server resolves the authenticated User from the session;
2. the server loads the requested Membership by opaque ID;
3. it verifies that the Membership belongs to that User and remains current;
4. it validates its Organization/Branch scope and lifecycle state;
5. it validates the relevant role/permission policy for the requested operation;
6. it stores or derives the active context only within the approved session model;
7. every protected request revalidates the context according to the session/revocation consistency policy.

A browser-supplied `membership_id`, `organization_id`, `branch_id`, role label or permission list is never authoritative.

Because session expiry/revocation and cookie context remain AUTH-OPEN-01/14/16, this proposal does not define session storage, expiry or cache windows.

## 5. Membership change and history rules

The following are recommended safe data semantics, not an approval of the unapproved membership-removal operation:

- Change of branch is not an in-place tenant-scope mutation. End the previous scoped relationship through an approved lifecycle action and create a new scoped relationship, preserving history.
- Promotion from branch to Organization scope is a separate relationship, not an automatic widening of an existing branch membership.
- Ending or suspending Membership must not delete the global User, Employee, Student or historical attendance/audit data.
- A current suspended Membership remains reserved by the uniqueness rules until formally ended.
- Re-activation, rehire, branch transfer and membership re-creation rules require an institution-approved lifecycle and audit policy.
- No permanent deletion or hard-delete endpoint is authorized.

The existing `IF-MEM-002-PROPOSAL` must not be promoted to an accepted interface from this recommendation.

## 6. Role assignment and delegation boundary

RoleAssignment remains outside the RG-04 physical implementation scope while AUTH-OPEN-12 is open.

When separately approved:
- each role assignment must reference one Membership and have a scope no broader than that Membership;
- a Branch Membership can receive only Branch-level role scope for its own Branch;
- an Organization Membership may receive institution scope only through an explicitly approved role/permission mapping;
- no global User role automatically becomes an institution permission;
- multiple role assignments within the selected Membership may combine only under the approved permission catalogue;
- permissions from different Membership contexts are not implicitly unioned;
- delegation cannot exceed grantor permissions, scope or expiry.

No role catalogue, permission key, role-to-permission mapping or grant is created here.

## 7. Required physical model refinements

The HUD-BE-04.10 `identity.memberships` table already includes `scope_type`, `branch_id` and `ended_at`. This proposal adds the conditional uniqueness direction above and records the no-union context rule.

The following remain conditional:
- whether Organization and Branch memberships may coexist;
- whether a User may have multiple branch memberships in the pilot;
- what institution authority grants or ends each scope;
- membership lifecycle state vocabulary and transitions;
- role assignment cardinality and permission combination;
- session invalidation and maximum stale authorization window.

Do not add these indexes to DDL until the coexistence and lifecycle semantics are accepted. Do not implement an application-only pre-check as a substitute for database uniqueness.

## 8. Traceability and test obligations

| Test ID | Required invariant |
|---|---|
| MEM-SCOPE-01 | Organization Membership has null branch_id |
| MEM-SCOPE-02 | Branch Membership has non-null branch_id belonging to the same Organization |
| MEM-SCOPE-03 | At most one current Organization Membership per User/Organization |
| MEM-SCOPE-04 | At most one current Branch Membership per User/Organization/Branch |
| MEM-SCOPE-05 | A User may hold multiple Branch memberships only if institutional policy permits |
| MEM-SCOPE-06 | Organization + Branch Membership coexistence follows the approved institution policy |
| MEM-SCOPE-07 | Suspended-but-not-ended Membership continues to occupy its current-scope uniqueness slot |
| MEM-SCOPE-08 | Ended Membership history is preserved; a new scope relationship is a distinct record |
| MEM-SCOPE-09 | Selecting another User's Membership is denied |
| MEM-SCOPE-10 | Branch Membership cannot access another Branch in the same Organization |
| MEM-SCOPE-11 | Organization Membership does not bypass permission checks for institution-level operations |
| MEM-SCOPE-12 | Permissions are not unioned from unselected Membership contexts |
| MEM-SCOPE-13 | Membership removal/ending never deletes User, Student, Employee or historical records |
| MEM-SCOPE-14 | Context selection fails closed for suspended/ended/out-of-scope Membership |
| MEM-SCOPE-15 | Session revocation or Membership state change cannot leave stale authorization beyond the approved policy |

These are proposal-local tests, not canonical AC IDs, and have not been executed.

## 9. Open decisions and gate impact

| Item | Required authority | Effect |
|---|---|---|
| Organization/Branch membership coexistence and multiple-branch policy | Product owner + institution operations | Blocks final Membership indexes and context semantics |
| Membership lifecycle/ending/transfer/reactivation | Institution operations + product owner | Blocks IF-MEM-002 and Membership mutation |
| Role assignment/permission union and delegation | Security + product owner; AUTH-OPEN-12 | Blocks effective authorization and protected admin APIs |
| Session context persistence/revalidation/revocation | Security; AUTH-OPEN-01/14/16 | Blocks real session-bound authorization |
| Current Membership status definitions | Institution + product owner | Blocks final lifecycle CHECK constraints |

## 10. Review conclusion

**RECOMMEND EXPLICIT SCOPE-SELECTION AND NO PERMISSION UNION ACROSS MEMBERSHIPS.**

The proposal retains institution-wide and branch-specific membership choices, provides conditional uniqueness indexes, and ensures every protected request is authorized from one selected, server-revalidated Membership context. It does not resolve the institution's overlap policy, lifecycle or RBAC.

AUTH-OPEN-12 remains OPEN. IF-MEM-002 remains a proposal. No OpenAPI, route, permission, ORM model or migration is changed. RG-04 remains BLOCKED.
