# HUD-BE-04.34 — Tenant Context and Membership Authorization Design

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 / RG-07 |
| Version | 0.2 |
| Status | REVIEWED DESIGN PROPOSAL WITH REQUIRED INTERFACE AMENDMENTS — NOT APPROVED FOR RUNTIME OR DDL |
| Branch | `feature/hudoorak-tenant-context-contract` |
| Related baselines | HUD-SRS-001 v1.0; HUD-BE-03.1..03.5; HUD-BE-04.8, .10, .16, .18, .32, .33; HUD-DB-TISO-001; HUD-ADR-UI-001 |
| Scope | Trusted request context, Membership selection/revalidation, authorization boundary, transaction propagation, RLS integration contract and test obligations |
| Explicit exclusions | No production code, ORM, migration, GRANT/REVOKE, RLS policy, API contract amendment, session policy approval or pilot activation |

## 1. Executive decision proposal

Hudoorak shall treat tenant context as a **server-derived authorization result**, not as a client-selected tenant identifier.

For every protected human request, the backend must:
1. authenticate the global User and current Session;
2. load the one explicitly selected Membership reference from trusted session state;
3. re-read and validate that Membership against the authenticated User and current database state;
4. derive exactly one Organization scope and, when applicable, exactly one Branch scope from the persisted Membership;
5. resolve the target resource's actual Organization/Branch from trusted persistence;
6. evaluate the exact permission for the operation and resource scope;
7. establish transaction-local database context for the same transaction that performs the protected query or mutation;
8. re-check revocation-sensitive state before committing high-impact writes.

A User may have multiple Memberships, but a protected request uses **one selected Membership context only**. No permission or scope is unioned from unselected Memberships. A Branch Membership cannot act on a sibling Branch. An Organization Membership does not automatically grant access to every Branch. Membership existence or a role label is not a permission.

**No browser-supplied `user_id`, `membership_id`, `organization_id`, `branch_id`, role, permission list or scope claim is authoritative.** A client may submit an opaque Membership reference only to request a context switch; the server must prove that it belongs to the authenticated User and remains valid.

This is a proposed contract. It does not close AUTH-OPEN-01/12/14/16, approve the Membership lifecycle or authorize database policy changes. RG-04 remains BLOCKED.

## 2. Security objectives and threat boundary

### 2.1 Required properties

- **Authentication binding:** the context's User is the User authenticated by the current server-validated Session.
- **Membership binding:** the selected Membership belongs to that User, is current, is in an allowed state, and has a valid Organization/Branch relationship.
- **Single-context rule:** one request has one Membership context; no implicit union across memberships.
- **Scope containment:** a request cannot operate outside the selected Membership's permitted scope.
- **Resource-derived scope:** resource scope is loaded from the database, not trusted from request JSON, query strings, headers or frontend state.
- **Permission separation:** scope answers “where”; permission answers “what”. Both must allow the action.
- **Fail closed:** missing, stale, malformed, inconsistent or revoked context denies protected access.
- **Transaction binding:** tenant context is set and consumed inside the same database transaction; no connection-level tenant state may survive transaction completion.
- **Auditability:** context switches and privileged authorization outcomes are auditable without logging credentials, session secrets, biometric material or unnecessary personal data.

### 2.2 Threats this design is intended to resist

- A student or staff member edits browser requests to substitute another Organization, Branch, User or Membership.
- A route forgets an application-level tenant filter.
- A stale browser tab submits a previously selected Membership.
- A connection pool reuses a connection after a different tenant's request.
- A Membership is suspended/ended or a grant is revoked while a session remains open.
- A resource identifier from another tenant is guessed or replayed.
- An application developer accidentally uses an unscoped repository method.

### 2.3 Explicit limit: shared database credential compromise

PostgreSQL custom settings such as `app.organization_id` and `app.branch_id` are not cryptographic credentials. A database role that can execute arbitrary SQL can generally set custom GUC values itself. Therefore, transaction-local GUC + RLS can protect against missing filters and ordinary application mistakes, but **must not be represented as a complete defense against arbitrary SQL execution or compromise of the shared `hudoorak_app` credential**.

The current PR #7 policy `scope_type = 'BRANCH'` is even narrower: it distinguishes broad audit/hold scopes but does not filter by Organization or Branch. PR #9 demonstrated broad fixture visibility under the direct app login.

Before production, Security must explicitly accept the database threat model. If protection against a compromised shared application credential is required, a stronger isolation boundary is needed (for example, tenant-specific database principals/credentials mediated by a trusted broker, separate databases, or another independently authenticated database context mechanism). Do not claim ordinary GUC-based RLS solves that threat.

## 3. Canonical context model

### 3.1 Context object

The application-layer immutable request context should contain only server-derived values:

| Field | Meaning | Source |
|---|---|---|
| `request_id` | Correlation identifier | Server middleware |
| `user_id` | Global authenticated User | Validated Session principal |
| `session_id` | Current Session reference | Validated Session |
| `membership_id` | Exactly one selected Membership | Trusted session state, then reloaded |
| `organization_id` | Legacy Organization INTEGER key | Persisted Membership |
| `scope_type` | `ORGANIZATION` or `BRANCH` | Persisted Membership |
| `branch_id` | Legacy Branch INTEGER key or null | Persisted Membership |
| `membership_version` | Version/revision for revocation checks | Persisted Membership, if adopted |
| `authorization_policy_version` | Effective policy version | Authorization provider, if adopted |
| `assurance_context` | Authentication assurance metadata | Validated Session; not a role |
| `resolved_at` | Server resolution time | Backend clock |

The context is immutable for the lifetime of a request. A new selected Membership requires a separate context-selection operation and a newly resolved context. Never mutate the current request context midway through a handler.

IDs in this design preserve the existing data types: Organization and Branch identifiers are INTEGER; new identity-owned Membership/User IDs are proposed UUIDs. Public opaque references and legacy-key mapping remain subject to AUTH-OPEN-13. Do not cast or reinterpret IDs based on client input.

### 3.2 Context states

| State | Meaning | Protected request |
|---|---|---|
| UNAUTHENTICATED | No valid User/Session | 401 |
| AUTHENTICATED_NO_MEMBERSHIP | Valid User/Session, no selected Membership | Deny tenant-protected routes; allow only explicitly public/global self-service operations |
| RESOLVING | Server is reloading Membership and scope | No protected operation may run yet |
| ACTIVE_ORGANIZATION | Valid selected Organization Membership | Only approved Organization-scope resources/actions |
| ACTIVE_BRANCH | Valid selected Branch Membership | Only that exact Branch and permitted Organization-level metadata required by the operation |
| INVALID_OR_REVOKED | Membership/session invalid, ended, suspended where disallowed, mismatched or stale | Fail closed; require re-authentication or context reselection as policy specifies |
| PLATFORM_CONTEXT | Separate platform principal and explicit platform authorization | Only separately approved platform operations; never inferred from Organization Membership |

A platform administrator must not be silently represented as an Organization Membership. Platform operations require a separate platform-scoped principal/authorization path.

## 4. Membership selection and revalidation

### 4.1 Selection is a request, not a grant

The client may request a context switch by submitting one opaque `membership_id` to a future approved selection operation. It must not submit the Organization/Branch as the authority for the selection.

The server must:
1. obtain `user_id` from the validated Session, never from the request body;
2. load Membership by `membership_id`;
3. require exact `membership.user_id == session.user_id`;
4. require Membership not ended and in the institution-approved usable state;
5. validate `scope_type` and `branch_id` shape;
6. validate Organization existence/current state;
7. for Branch scope, validate Branch belongs to that same Organization using the persisted relationship/composite key;
8. evaluate whether the User may select this Membership under the approved lifecycle and security policy;
9. persist the selected Membership reference in the approved server-side session model, or return an approved short-lived context token only if its revocation semantics are defined;
10. audit the selection without logging secrets.

A client cannot select another user's Membership, create a Membership by selecting an ID, or change scope by editing local storage.

### 4.2 Revalidate on every protected request

At the start of each protected request, reload or strongly validate:
- Session active/revoked state and its User binding;
- selected Membership ownership, lifecycle and scope;
- Organization active state;
- Branch existence and Organization relationship for Branch scope;
- current authorization grants/policy relevant to the exact operation.

Do not trust a Membership object serialized in a browser cookie, local storage, JWT claim or process-local cache as the sole source of current authorization.

The initial implementation should use database revalidation on every protected request. Caching is deferred until AUTH-OPEN-01/14/16 defines maximum staleness, invalidation and revocation guarantees. Any later cache must be versioned, bounded and tested; a stale cache must never preserve a revoked high-impact grant beyond the approved limit.

### 4.3 Membership status and lifecycle

The current design proposal does not finalize institution-specific lifecycle names or transitions. Safe interim rule:
- ended Membership is never selectable;
- suspended Membership is denied for protected operations unless an explicitly approved read-only exception exists;
- suspended-but-not-ended Membership continues to occupy its current-scope uniqueness slot, consistent with HUD-BE-04.16;
- branch transfer is not an in-place scope widening; it requires an approved lifecycle action and a distinct new scope relationship;
- no Membership transition deletes the global User, Employee, Student or historical attendance/audit records.

Do not implement Membership ending/removal until the institution approves lifecycle authority, transition rules, audit and session effects. `IF-MEM-002-PROPOSAL` remains unapproved.

## 5. Scope and permission evaluation

### 5.1 Scope containment matrix

| Selected context | Target resource | Default result |
|---|---|---|
| Branch A1 | Branch A1 resource | Continue to permission check |
| Branch A1 | Sibling Branch A2 | Deny |
| Branch A1 | Any Branch in Organization B | Deny |
| Branch A1 | Organization A metadata | Allow only if the exact operation explicitly permits parent-Organization reads; never imply write/admin authority |
| Organization A | Organization A resource | Continue to permission check |
| Organization A | Branch A1 resource | Deny by default; allow only through a separately approved explicit branch-selection/delegation contract |
| Organization A | Organization B resource | Deny |
| Any Organization/Branch Membership | Platform resource | Deny |
| Platform principal | Organization/Branch data | Deny by default; explicit platform permission and data-minimization approval required |

For current Gate Attendance administrative routes, the resource requires a complete Organization + exact Branch scope. A Branch Membership for that exact Branch may satisfy the scope check. An Organization Membership must not automatically widen to all branches; any explicit branch-context selection policy must be designed and approved separately, as stated in HUD-BE-04.32.

### 5.2 Permission is independent of scope

Authorization is evaluated as:

`ALLOW = valid_session AND valid_selected_membership AND scope_contains_resource AND permission_allows_action AND policy_preconditions`

All terms must be true. A scope match does not create a permission. A permission name in the frontend, role label, hidden menu item or client-supplied permission list is never proof.

The existing `AuthorizationPort.require(principal, permission_key, scope)` shape is insufficient for this rule because `principal` is currently only a `UserPrincipal`, and the current test fake stores permissions by User ID. Before an authorization adapter is built, the port contract must become Membership-bound (for example, an authorization subject carrying the authenticated User, current Session and exactly one revalidated Membership). It must evaluate:
- authenticated User and current Session;
- the one selected Membership ID (not all Memberships for that User);
- grants/roles explicitly bound to that Membership;
- exact resource scope and operation;
- current policy/lifecycle version.

The adapter must not recover grants by querying all of a User's Memberships and unioning their permissions. The contract change is a prerequisite, not an implementation in this proposal.

AUTH-OPEN-12 remains open. Until the permission catalogue, role mapping, assignment authority, scope overlap, delegation and revocation rules are approved, no effective RBAC grant or protected administrative route may be activated.

### 5.3 Resource scope resolution

For reads by resource ID:
1. query by opaque/public reference under the current context where feasible;
2. load the resource's persisted Organization/Branch keys;
3. compare them with the selected context;
4. apply permission check;
5. return a non-enumerating 404/403 response according to the endpoint's approved disclosure contract.

For writes:
- ignore or reject client-supplied actor and tenant authority fields;
- derive tenant keys from the selected Membership and persisted parent records;
- never trust a submitted `organization_id` or `branch_id` as proof of access;
- enforce composite FK/unique constraints in PostgreSQL as integrity controls;
- check the resource and authorization again inside the transaction for high-impact changes.

## 6. FastAPI request and transaction lifecycle

The proposed lifecycle is:

```text
HTTP request
  |
  v
Authenticate the Session credential (invalid/revoked -> 401)
  |
  v
Begin the protected-operation UnitOfWork / database transaction
  |
  v
Restricted identity-bootstrap read:
revalidate Session + selected Membership ownership/state/scope
(no tenant data query; no arbitrary Membership enumeration)
  |  missing / wrong owner / suspended / ended / malformed -> fail closed
  v
Build immutable Membership-bound RequestAuthorizationContext
  |
  v
Set transaction-local user/session/membership/tenant context
on this exact transaction connection
  |
  v
Resolve target resource + current grants/policy inside the transaction
  |
  v
Authorize exact permission against this exact Membership and scope
  |  denied -> rollback; 403 or non-enumerating 404
  v
Lock/recheck revocation-sensitive Membership/grant/resource versions
  |
  v
Execute scoped repository operation
  |
  +--> append required audit in the same transaction
  |
  v
Commit / rollback
  |
  v
Transaction ends; local context disappears before pool return
  |
  v
Return response (no success before commit)
```

The precise ordering of resource loading and transaction start must be chosen per operation. A protected mutation must not authorize one resource state and then mutate a different state after a race. For high-impact writes, resource load, permission/version recheck, business mutation and required audit append must share one transaction or use an explicitly reviewed concurrency strategy.

### 6.1 Transaction-local database context

Candidate PostgreSQL context variables:
- `app.user_id`
- `app.membership_id`
- `app.organization_id`
- `app.scope_type`
- `app.branch_id`
- optionally `app.request_id` for correlation only

Only values already derived and validated by the server may be set. Use transaction-local semantics equivalent to `set_config(name, value, true)`; never set tenant context at connection/session scope. Do not interpolate values into SQL strings; use bound parameters.

The transaction wrapper must:
- begin the transaction before setting context;
- set all required values on the exact connection/session used by repositories;
- reject missing required values;
- keep all tenant-protected operations on that same transaction/connection;
- commit or roll back before returning the connection to the pool;
- never allow background tasks to inherit a request context implicitly;
- ensure a worker establishes its own separately authenticated system/device context.

RLS must deny protected rows when context is absent or malformed. The application must still apply explicit tenant predicates; RLS is defense in depth, not a replacement for scoped repositories and authorization.

### 6.2 Connection-pool safety

Required invariants:
- no session-level `SET app.*` values;
- no transaction context reused after commit/rollback;
- context is reset automatically by transaction end and verified by a follow-up no-context query in tests;
- a failed request cannot leak context to the next borrower;
- nested transactions/savepoints cannot widen or replace the outer tenant context;
- transaction wrappers cannot be bypassed by tenant-protected repositories;
- background jobs and device APIs do not reuse a human Membership context.

The initial design should prohibit tenant-protected repository access outside an explicit tenant transaction. Add a static/architecture check where feasible.

## 7. RLS policy design contract — not SQL approval

The final policy set must be table-family-specific. One broad policy must not be copied to all tables.

| Table family | Required scope dimensions | Minimum policy behavior |
|---|---|---|
| Organization-owned rows | organization_id | Match validated Organization context; no context = no rows |
| Branch-owned rows | organization_id + branch_id | Match Organization and exact Branch context; Organization context alone does not expose all Branch rows by default |
| Audit events | scope_type + organization_id + branch_id | Enforce the exact PLATFORM/ORGANIZATION/BRANCH scope matrix; BRANCH policy must match both tenant and Branch |
| Retention holds | scope_type + organization_id + branch_id + target rules | Enforce the same scope containment plus approved target/authority rules |
| Global User/contact rows | no tenant key | Do not expose through ordinary tenant RLS; separate self-service predicates/identity service and platform controls |
| Biometric consent/embeddings | Organization/User link + strict biometric purpose | Excluded from generic tenant policy until biometric-specific authorization and consent gates pass |
| Device-originated events | device credential + registered device scope | Separate device principal; never infer a human Membership |

RLS policies must cover the required SELECT/INSERT/UPDATE/DELETE semantics explicitly. UPDATE needs both USING and WITH CHECK. No DELETE grant is implied. Table owner, migrator and superuser bypass behavior must be considered; production application role must not own protected tables and must not have BYPASSRLS. Evaluate FORCE ROW LEVEL SECURITY where appropriate, without assuming it protects superusers.

Before policy SQL is proposed, approve:
1. canonical context contract and threat model;
2. trusted Membership/permission resolver;
3. exact per-table access matrix;
4. write-path and audit atomicity;
5. runtime role and migration role separation;
6. pool/reset and concurrency tests;
7. compromise boundary for shared DB credentials.

## 8. API and UI implications

This document does not add canonical API operations. HUD-BE-04.16 contains a proposal for `listMyMemberships` and `selectMyMembershipContext`; these remain proposals until the identity API owner/security review approves exact paths, schemas, CSRF/idempotency and canonical IF/REQ mapping.

Expected UI behavior when the contracts are approved:
- show only Membership choices belonging to the authenticated User;
- show institution/branch names and scope labels, not raw authority claims;
- require an explicit switch when changing context;
- after a successful switch, reload all scope-dependent data and invalidate client caches;
- never treat hidden navigation as authorization;
- handle no Membership, suspended/ended Membership, revoked session, forbidden resource, stale context and switch conflict states;
- do not optimistically show a context switch as successful before server confirmation.

The responsive role-workspace ADR remains controlling: one web application, role/permission-aware workspaces, phone/tablet/desktop; frontend is never a database client.

## 9. Required tests before any RLS/grant change

The current PR #9 diagnostic tests cover only a first baseline subset. The following test families are required. These are proposed engineering test IDs, not canonical SRS AC or IF IDs.

| ID | Test obligation | Expected result |
|---|---|---|
| TCTX-01 | No valid Session | 401; no tenant query |
| TCTX-02 | Membership belongs to another User | Deny; no context established |
| TCTX-03 | Missing selected Membership | Tenant-protected route denied |
| TCTX-04 | Suspended/ended Membership | Deny under approved lifecycle policy |
| TCTX-05 | Organization Membership with null branch | Organization scope only |
| TCTX-06 | Branch Membership with branch from another Organization | Reject before context establishment |
| TCTX-07 | Branch A1 accesses sibling A2 | Deny |
| TCTX-08 | Organization A accesses Organization B | Deny |
| TCTX-09 | Organization Membership attempts branch operation | Deny unless separately approved explicit branch-context contract |
| TCTX-10 | Permissions from unselected Membership | Not unioned |
| TCTX-11 | Role label without grant | Deny |
| TCTX-12 | Client forges user/org/branch/permission fields | Ignored/rejected; server context unchanged |
| TCTX-13 | Guessed foreign resource ID | Non-enumerating denial |
| TCTX-14 | Membership revoked between request start and sensitive commit | Commit denied/rolled back under approved consistency policy |
| TCTX-15 | Tenant A transaction followed by Tenant B on pooled connection | No A context leakage |
| TCTX-16 | Rollback/exception followed by no-context query | No context leakage |
| TCTX-17 | Nested transaction/savepoint attempts to widen context | Denied |
| TCTX-18 | Background worker receives no human context implicitly | Denied unless worker-specific principal is valid |
| TCTX-19 | Direct `hudoorak_app` login with no GUC | No protected tenant rows |
| TCTX-20 | Direct app login sets arbitrary custom GUC | Document and verify threat boundary; must not be misreported as cryptographic trust |
| TCTX-21 | SELECT/INSERT/UPDATE/DELETE per table family | Exact approved matrix; all other operations denied |
| TCTX-22 | Audit append failure during business mutation | Both roll back where atomicity is required |
| TCTX-23 | Cross-tenant composite FK insert | PostgreSQL rejects |
| TCTX-24 | Platform context attempts tenant data access | Deny absent explicit platform permission |
| TCTX-25 | Branch Membership attempts Organization-wide admin operation | Deny unless explicit operation contract allows it |

### Required execution identities

- Unit tests: deterministic fake Membership/Authorization providers only; never count as database isolation evidence.
- Integration tests: direct `hudoorak_app` LOGIN, not `SET ROLE` from postgres.
- Fixture administration: separate admin connection used only for synthetic setup/cleanup.
- Tests must include at least two Organizations and multiple Branches per Organization.
- Test database must be disposable, local/CI-only, allowlisted, and pinned to the exact migration head.
- Tests must include both expected-deny and expected-allow paths; an all-deny implementation is not acceptable.

## 10. Implementation sequence and gates

| Step | Deliverable | Gate |
|---|---|---|
| TC-01 | Approve Membership lifecycle and overlap semantics with institution/product owner | Blocks final Membership constraints |
| TC-02 | Resolve AUTH-OPEN-01/14/16: Session binding, selected Membership persistence, revocation and CSRF/cookie rules | Blocks real session context |
| TC-03 | Resolve AUTH-OPEN-12: permission catalogue, grant/role mapping, delegation and scope model | Blocks effective authorization |
| TC-04 | Approve context object, request lifecycle, resource-scope rules and threat model | Blocks runtime resolver |
| TC-05 | Define DB transaction wrapper and pool-safety tests | Blocks transaction-local context |
| TC-06 | Complete identity physical ERD, composite keys, Membership lifecycle and PostgreSQL preflight | Blocks ORM/migrations |
| TC-07 | Implement real MembershipContextProvider and AuthorizationProvider behind approved ports | Component-scoped RG gate |
| TC-08 | Integrate protected Gate Attendance routes while preserving fail-closed behavior | RG-07 |
| TC-09 | Implement per-table RLS/grants only after table matrix and direct-app tests are approved | RG-04/RG-07 |
| TC-10 | Run complete TCTX + TISO suite, migration round-trip, concurrency, pool reuse and rollback tests | Required before review/merge |
| TC-11 | Security, institutional and privacy review; approve pilot threat boundary | Required before pilot activation |

No step authorizes a later step automatically. In particular, passing application-level Membership tests does not authorize an RLS migration.

## 11. Decisions still open

| Decision | Owner | Effect |
|---|---|---|
| Organization + Branch Membership coexistence and multiple-branch membership in pilot | Product owner + institution | Final Membership constraints |
| Membership lifecycle vocabulary, suspension, ending, transfer and reactivation | Institution + product owner | Membership resolver and lifecycle mutation |
| Session binding, selected Membership persistence, stale-access guarantee and revocation | Security; AUTH-OPEN-01/14/16 | Real request context |
| Permission catalogue, role mapping, assignment, scope overlap and delegation | Security + product owner; AUTH-OPEN-12 | Effective AuthorizationPort |
| Organization Membership explicit branch selection behavior | Product owner + institution + Security | Branch administration scope |
| Database threat model for arbitrary SQL/shared credential compromise | Security + infrastructure owner | Whether GUC+RLS is sufficient or stronger DB isolation is required |
| Per-table read/write matrix and audit/hold scope | Security/Audit + Legal/Privacy where relevant | Final RLS/GRANT proposal |
| Legacy opaque reference mapping | API owner; AUTH-OPEN-13 | Public API compatibility |

These are genuine owner/security/institution decisions; engineering must not invent their answers.

## 12. Current conclusion

**Tenant Context and Membership Authorization design proposal prepared; not approved for runtime implementation.** The central rule is one authenticated User + one revalidated selected Membership + one server-derived scope + one exact permission decision per protected request. The same trusted context is propagated transaction-locally to PostgreSQL, with no pooled-connection leakage and no reliance on browser-supplied tenant claims.

The current app's RLS policies do not yet provide this behavior. The PR #9 probes correctly demonstrate that gap. Do not change RLS, GRANTs, ORM, migrations, identity APIs or protected route activation based solely on this proposal.

**RG-04 remains BLOCKED. RG-07 remains BLOCKED.**


## 13. Required amendments from the security/engineering review

The following are normative design clarifications and must be reflected in the future implementation contract:

1. **Membership-bound authorization subject.** The current `AuthorizationPort.require(UserPrincipal, permission_key, ResourceScope)` does not identify the selected Membership. The future port must carry the exact Membership ID/context. The existing `FakeAuthorization` is keyed by User ID and therefore cannot prove the no-union rule. Do not implement an adapter against the current signature and claim Membership-specific authorization.
2. **Exact scope by default.** The existing `FakeMembershipContext.assert_scope` compares the Branch only when the requested resource has a non-null Branch. Consequently, a Branch Membership can pass a generic scope assertion for an Organization-level resource (`resource_scope.branch_id is None`). The default comparison must be exact. Parent Organization metadata reads, if approved, need a separate explicit read-only relation/policy; they must not be a side effect of a null Branch ID.
3. **Typed scope kind.** `ResourceScope(organization_id, branch_id=None)` cannot represent PLATFORM scope and overloads a null Branch to represent Organization scope. The future contract must use an explicit scope discriminator or separate Organization/Branch/Platform scope types. PLATFORM must never be represented by fabricated/null Organization IDs.
4. **Session context mutation contract.** `SessionStorePort` can create a session with an optional Membership context and read/revoke it, but has no operation to atomically select/update the active Membership. The OpenAPI `PUT /me/membership-context` operation therefore lacks a corresponding accepted port method. Add a reviewed compare-and-set/update contract with a session context version before implementation.
5. **Context bootstrap access.** Membership is resolved before tenant GUC is established. The design must specify a narrow bootstrap read path that can validate the authenticated User's own Session and selected Membership without granting broad Membership or tenant-table enumeration. This bootstrap path must be separately tested and reviewed; it cannot depend on an already established tenant context.
6. **Transaction ordering / TOCTOU.** Membership, current grants and resource scope must be revalidated within the same UnitOfWork that performs the protected read/write. For mutations, authorization must not be completed outside the transaction and then trusted after a race. External MFA/provider work happens before the short transaction; after it completes, Session/Membership/grants are revalidated within the transaction. The approved concurrency strategy must ensure revocation and protected writes have a defined serialization/ordering outcome.
7. **Session-wide context switching.** If active Membership is stored on the server-side Session, another tab sharing that Session may change it. The API needs a monotonic context version or equivalent compare-and-set semantics so stale tabs/requests detect context changes (409 or a documented safe retry), rather than silently acting under an unexpected context. Whether context is session-wide or per-client-tab remains a product/security decision.
8. **Database threat boundary.** Transaction-local GUCs remain defense in depth against application query omissions, not a defense against arbitrary SQL under the shared `hudoorak_app` credential. Security must explicitly accept this residual risk or select stronger isolation before representing RLS as a boundary against application compromise.

These clarifications supersede any conflicting generic flow above. No runtime code, API schema, ORM, migration, role, GRANT or RLS policy is changed by this addendum.


## 14. Test-only contract/fake implementation alignment

The first five remediation items from the security review have been reflected in the framework-free domain contracts and test fakes. See HUD-BE-04.37 for exact behavior and limitations.

Normative interface updates:
- `AuthorizationPort.require` and `can_delegate` receive `AuthorizationSubject` (User + Session + one active selected Membership).
- Permission and scope fake grants are keyed by Membership ID, not User ID.
- Scope comparison is exact by default.
- `ScopeKind` distinguishes PLATFORM, ORGANIZATION and BRANCH; PLATFORM is explicit and carries no tenant identifiers.
- `SessionDescriptor.context_version` and `SessionStorePort.compare_and_set_membership_context` define stale-tab/session context conflict behavior.
- `UnitOfWorkPort.bind_tenant_context` defines a single immutable tenant context binding per active transaction.

These are interface and test-fake changes only. No production provider, application use case, HTTP route, persistence implementation or PostgreSQL context propagation exists yet. The 44 TCTX functional contracts remain specified and are not thereby marked executed. No integration or RLS gate is closed.
