# HUD-BE-04.35 — Tenant Context Security and Engineering Review

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 / RG-07 |
| Version | 0.1 |
| Status | REVIEW COMPLETE — DESIGN CONDITIONALLY ACCEPTABLE; INTERFACE GAPS OPEN |
| Branch | `feature/hudoorak-tenant-context-contract-review` |
| Reviewed artifact | HUD-BE-04.34 Tenant Context and Membership Authorization Design |
| Related evidence | PR #7 audit/hold RLS baseline; PR #9 synthetic tenant probes; RG-02 ports/fakes; HUD-BE-04.16, .32 and .33 |
| Scope | Security and architecture review, interface consistency and test readiness |
| Explicit exclusion | No production adapter, API change, ORM, migration, GRANT/REVOKE, RLS policy or local database modification |

## 1. Review verdict

The core direction in HUD-BE-04.34 is sound and consistent with the approved Modular Monolith and frontend/backend boundary:

- one authenticated global User;
- one selected, server-revalidated Membership per protected request;
- tenant scope derived from persisted server-side relationships;
- scope and permission evaluated independently;
- no implicit permission union across unselected Memberships;
- human, platform and device identities kept distinct;
- transaction-bound context and pool-leakage tests required;
- application predicates retained alongside future RLS.

However, the first draft was **not implementation-ready**. Source inspection found interface gaps and one concrete weakness in the current test fake. These must be resolved before a real authorization adapter or tenant RLS migration is proposed.

**Disposition:** retain the high-level design, incorporate the amendments in Section 4, and treat the machine-readable test catalog in HUD-BE-04.36 as the acceptance contract. This review does not close AUTH-OPEN decisions. RG-04 and RG-07 remain BLOCKED.

## 2. Source artifacts inspected

The review checked the current identity-domain branch inherited by PR #10, including:

- `backend/modules/identity/domain/value_objects.py`
- `backend/modules/identity/ports/contracts.py`
- `tests/identity/support/fakes.py`
- `tests/identity/test_identity_foundation.py`
- `docs/backend/identity/hudoorak-identity-v1.openapi.yaml`
- HUD-BE-04.16 Membership scope/uniqueness proposal
- HUD-BE-04.32 Gate Attendance identity-authorizer integration proposal
- HUD-ADR-UI-001 and ADR-HUD-002-002
- HUD-DB-TISO-001 and the local/CI PR #9 probe evidence

The branch contains domain value objects, Protocol interfaces and deterministic test fakes; it does not contain a production identity runtime or identity persistence adapter. The Figma design artifacts are not runtime authority.

## 3. Review findings

### F-CTX-01 — AuthorizationPort is not bound to the selected Membership
**Severity: CRITICAL — interface blocker**

Current signature:
`AuthorizationPort.require(principal: UserPrincipal, permission_key: str, scope: ResourceScope)`.

The signature receives a User principal but not the selected Membership. The current `FakeAuthorization` also indexes grants and scopes by User ID. It therefore cannot prove the required invariant that two Memberships belonging to one User have separate permission sets and that only the selected Membership contributes authority.

**Required correction:** introduce a Membership-bound authorization subject/contract containing the authenticated User, current Session and exactly one revalidated Membership. Grant lookup must be keyed by Membership (or an equivalent immutable Membership-bound authority reference), not merely User ID. No implementation may silently union grants across Memberships.

### F-CTX-02 — Branch Membership can pass the fake's parent-Organization scope assertion
**Severity: CRITICAL — test-reference-model blocker**

Current `FakeMembershipContext.assert_scope` first compares Organization IDs and compares Branch IDs only when the target `resource_scope.branch_id` is non-null. A Branch Membership with scope (Organization A, Branch A1) can therefore pass a generic assertion against an Organization-level target (Organization A, branch NULL).

That is broader than the approved default. HUD-BE-04.16 and HUD-BE-04.32 require explicit scope selection and forbid silent Branch-to-Organization widening.

**Required correction:** default scope comparison is exact. A narrowly defined parent-Organization metadata read, if approved, must use a separate explicit read-only relation/policy and a distinct test. It must not be inferred from a null Branch ID.

The independent PR #8 fake-hardening branch is not the base of PR #10; do not assume its fix is present in this branch.

### F-CTX-03 — SessionStorePort cannot update selected Membership atomically
**Severity: HIGH — contract blocker**

Current `SessionStorePort` can create a Session (with an optional membership context), read it, list it, and revoke it. It has no operation to change the active Membership after authentication and no context version. Yet OpenAPI defines `PUT /me/membership-context` (`selectMyMembershipContext`).

**Required correction:** specify a server-side atomic selection operation bound to the current Session, with expected context version/compare-and-set behavior. A stale tab or concurrent switch must not silently change the authority of an in-flight request. Exact session-wide versus per-tab semantics remain a product/security decision.

### F-CTX-04 — Tenant-bootstrap read path is undefined
**Severity: HIGH — persistence/RLS design blocker**

The server must reload the selected Membership before it can establish tenant context. A future RLS policy on Membership rows could prevent that bootstrap lookup, while broad pre-context access would reintroduce cross-tenant enumeration.

**Required correction:** define a narrow bootstrap read contract that verifies the current authenticated User and selected Session, and reads only the selected Membership plus the Organization/Branch integrity needed to validate it. It must not expose other Users' Memberships or tenant tables. Its database role/policy/query path must be independently reviewed and tested.

### F-CTX-05 — First-draft transaction order creates a TOCTOU window
**Severity: HIGH — transaction contract blocker**

The first flow resolved resource scope and evaluated authorization before beginning the database transaction. A Membership, grant or resource relationship could change between the allow decision and the protected write.

**Required correction:** start the protected UnitOfWork before reloading Membership/grants/resource scope. Perform context establishment, resource lookup, authorization and the final revocation/version check within the same transaction boundary that performs the mutation and required audit. External MFA/provider calls must happen outside the short transaction; after such a call, revalidate Session/Membership/grants inside the transaction. Define a concurrency strategy and prove it with race tests.

### F-CTX-06 — ResourceScope does not model PLATFORM explicitly
**Severity: HIGH — type-contract blocker**

Current `ResourceScope` has Organization ID and optional Branch ID. It cannot represent PLATFORM scope, and a null Branch conflates Organization-level scope with an omitted Branch. The design separately requires PLATFORM, ORGANIZATION and BRANCH contexts.

**Required correction:** use an explicit scope-kind discriminator or distinct OrganizationScope, BranchScope and PlatformScope types. Never use a fabricated/sentinel Organization ID to represent platform/global scope. Require explicit handling for parent-resource reads.

### F-CTX-07 — No explicit transaction-context port/UnitOfWork capability
**Severity: HIGH — infrastructure contract blocker**

Current `UnitOfWorkPort` exposes enter/commit/rollback only. It does not specify which connection repositories use, how transaction-local context is applied, or how the application prevents tenant repositories from running outside the scoped transaction.

**Required correction:** specify a transaction-bound context capability (as a narrowly defined port or UnitOfWork contract extension) that sets context through bound parameters on the same connection used by scoped repositories, rejects missing context, and ensures transaction completion before pool return. No session-level tenant state is allowed.

### F-CTX-08 — Session-wide context selection can race across browser tabs
**Severity: MEDIUM/HIGH — behavior decision blocker**

The OpenAPI selector changes active context on a Session. All tabs using the same cookie ordinarily share that Session. A tab can therefore make another tab's previously loaded view stale.

**Required correction:** add context version/generation and compare-and-set semantics, return a conflict for stale selections/requests, and require the frontend to clear scope-bound query caches and reload after a context change. Decide explicitly whether context is session-wide or separately bound to a client/tab.

### F-CTX-09 — Custom PostgreSQL GUC is not a credential
**Severity: HIGH — threat-model acceptance blocker**

A shared `hudoorak_app` database role able to execute arbitrary SQL can set custom GUC values. Transaction-local settings prevent leakage across transactions but do not authenticate the value against a compromised application credential.

**Required correction:** state GUC + RLS as defense in depth against accidental/missing application filters only. Security must accept this residual threat or require an independently authenticated stronger isolation boundary. Include an adversarial demonstration so the limitation is visible and never marked as a passing tenant control.

### F-CTX-10 — API and Gate Attendance contracts need an explicit binding
**Severity: MEDIUM — integration blocker**

OpenAPI's `PUT /me/membership-context` uses `IF-AUTH-003`, CSRF protection and `x-authz: TBD`, but does not declare a context version in request/response. HUD-BE-04.32 correctly requires an exact current Branch for existing administrative Gate Attendance operations; the new context contract must preserve that and must not imply Organization membership expands to all branches.

**Required correction:** keep the current canonical IF/REQ identifiers; define the version/conflict semantics as an approved contract amendment before API implementation. Gate Attendance's existing routes remain fail-closed (503) until the trusted resolver and approved authorizer exist. Device-originated operations remain on their separate DevicePrincipal path.

## 4. Required corrected request lifecycle

The reviewed lifecycle is:

1. Authenticate the Session credential.
2. Begin the protected UnitOfWork/transaction.
3. Use a narrow identity-bootstrap query to revalidate Session and the selected Membership.
4. Construct an immutable request context bound to User + Session + exactly one Membership.
5. Apply transaction-local context on that transaction's connection.
6. Resolve target resource and current permission grants inside the transaction.
7. Authorize the exact operation against the exact Membership and resource scope.
8. Recheck/lock revocation-sensitive state under the approved concurrency strategy.
9. Perform the business operation and required audit write atomically.
10. Commit or roll back; ensure transaction-local settings are gone before pool reuse.

For high-risk operations requiring MFA, perform the external challenge before opening the short transaction, then repeat Session/Membership/grant/resource revalidation inside the transaction. Never hold database locks while waiting for a provider or user interaction.

The updated HUD-BE-04.34 includes these amendments and supersedes the earlier transaction diagram and generic AuthorizationPort wording.

## 5. Architecture consistency result

| Architecture boundary | Result | Notes |
|---|---|---|
| Modular Monolith | PASS | Identity/Membership/Authorization remain logical modules within FastAPI; no microservice required |
| Frontend/backend separation | PASS | React/browser is not authority and never connects to PostgreSQL |
| One responsive product / role workspaces | PASS | Active context is a server-confirmed UI state; hidden routes/menu items do not authorize |
| Existing identity ports | PARTIAL | Membership binding and session context mutation are missing |
| Existing Gate Attendance authorizer boundary | PASS WITH DEPENDENCIES | Preserve branch-required AttendanceAdminPrincipal and fail-closed behavior |
| PostgreSQL transaction/RLS integration | PARTIAL | Context-bootstrap and tenant transaction contracts not yet defined in executable interfaces |
| Device identity | PASS | DevicePrincipal remains separate from human User/Membership context |
| Platform scope | PARTIAL | Must be a separate typed principal/scope; cannot fit existing ResourceScope |
| Security threat model | PARTIAL | Shared credential/GUC limitation is documented but awaits Security acceptance |

No architecture change to microservices, frontend framework, API deployment topology or database topology is needed to address these findings. This is an extension of existing Modular Monolith identity and persistence boundaries.

## 6. Gate mapping

| Gate/decision | Review conclusion |
|---|---|
| RG-02 ports/fakes | Existing baseline remains accepted for its original scope; its membership/authorization ports are insufficient for the new tenant context contract |
| RG-03 UI/API | Context switch exists in OpenAPI as a contract, but version/concurrency and frontend stale-context behavior need amendment |
| RG-04 data/tenant model | BLOCKED pending Membership schema/constraints, bootstrap path, physical design and PostgreSQL tests |
| RG-07 authorization | BLOCKED pending Membership-bound AuthorizationPort, approved permission catalogue and runtime integration |
| AUTH-OPEN-01/14/16 | OPEN: Session binding, cookie/CSRF, context version, revocation consistency |
| AUTH-OPEN-12 | OPEN: permission catalogue, membership-bound grants, roles, delegation and scope |
| AUTH-OPEN-13 | OPEN: opaque/public reference mapping for legacy integer keys |
| AUD-ERD-01/02 | Owner direction accepted; Security/Audit and Legal/Privacy approvals remain separate |
| TISO-T01..T21 | Not closed by the initial PR #9 diagnostics |

## 7. Acceptance criteria for the design phase

Do not call the design phase complete until:

- all F-CTX-01..10 findings have either been corrected or explicitly assigned to an approved unresolved authority decision;
- the API selector is bound to an atomic, versioned server-side Session update;
- authorization is structurally bound to one selected Membership;
- exact-scope semantics and typed Platform scope are unambiguous;
- bootstrap access and transaction-local context propagation have an explicit contract;
- the transaction race and pool-reuse strategy has executable tests;
- the test catalog HUD-BE-04.36 is reviewed and the catalog integrity tests pass;
- no functional test is reported as passing without a real implementation under test.

## 8. Final review decision

**DESIGN DIRECTION ACCEPTABLE WITH REQUIRED AMENDMENTS; NOT IMPLEMENTATION-READY.**

The corrected design and test contract may proceed as documentation and test-scaffolding work. No production identity adapter, Gate Attendance authorizer wiring, RLS/GRANT change, ORM model, migration or pilot activation is authorized.

**RG-04 remains BLOCKED. RG-07 remains BLOCKED.**


## 9. CI verification — 2026-12-15

Identity Contract and Foundation workflow run #42 completed successfully on commit `ba3672cb865cfad54d45cc762fc51645f356600e`. Verified steps:
- project-specific OpenAPI invariant checker: passed (34 unique operations, 22 logical interface identifiers, annotations and CSRF/idempotency checks);
- OpenAPI 3.1 validation: passed;
- identity architecture compilation/boundary check: passed;
- existing identity foundation tests: 38 passed;
- new tenant-context test-catalog validator: 8 passed.

This verifies the review/catalog files and the test-catalog structure. It does **not** execute any of the 44 functional TCTX cases against a production runtime or PostgreSQL tenant policy. A later workflow run #43 was triggered by a workflow branch-filter update on the latest PR head and was still in progress at the time of this record; run #42 is the completed test evidence for the test code.


The latest documentation-inclusive commit `9eb180056bf535284085084157d20e913dd34e39` was also verified by workflow run #46 (push): completed successfully. All nine workflow steps succeeded, including OpenAPI checks, identity compilation, 38 foundation tests and 8 catalog-validator tests. This is the current branch-head CI evidence; functional TCTX execution remains outstanding.
