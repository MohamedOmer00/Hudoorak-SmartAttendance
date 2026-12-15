# HUD-BE-04.37 — Test-only Tenant Context Contracts and Fakes

| Field | Value |
|---|---|
| Version | 0.1 |
| Date | 2026-12-15 |
| Status | IMPLEMENTED IN DOMAIN CONTRACTS AND TEST FAKES; NO PRODUCTION ADAPTER |
| Parent design | HUD-BE-04.34 v0.2 |
| Security review | HUD-BE-04.35 |
| Test catalog | HUD-BE-04.36 |
| Scope | Authorization subject, exact scope, session context CAS, explicit scope kind, UnitOfWork tenant binding |

## 1. Objective and boundary

This change closes the first five contract/fake gaps identified by HUD-BE-04.35. It changes framework-free identity value objects and Protocol signatures, plus deterministic test fakes and unit tests. It does not add a real authentication provider, authorization engine, session persistence adapter, database transaction adapter, API route, ORM model, migration, SQL grant, RLS policy or tenant GUC implementation.

The test fakes are not security controls. Their purpose is to make the required behavior explicit and falsifiable before production adapters are written.

## 2. Membership-bound authorization subject

`AuthorizationSubject` contains exactly:
- authenticated `UserPrincipal`;
- current `SessionPrincipal`;
- one `ActiveMembershipContext`.

Construction rejects a User/Session/Membership owner mismatch and a non-active Membership. `AuthorizationPort.require` and `can_delegate` now accept this subject rather than a bare UserPrincipal. The deterministic FakeAuthorization stores permission and scope grants by Membership ID, never User ID, and requires the selected Membership scope to exactly equal the requested resource scope.

This prevents the test fake from combining grants from another Membership owned by the same User. Role labels remain descriptive and are not consulted as permission grants.

## 3. Exact resource scope

`ScopeKind` explicitly distinguishes PLATFORM, ORGANIZATION and BRANCH. `ResourceScope` validates the shape:
- PLATFORM: no Organization or Branch identifier; must be explicitly constructed with `ResourceScope.platform()`;
- ORGANIZATION: Organization identifier required; Branch forbidden;
- BRANCH: both Organization and Branch identifiers required.

Legacy `ResourceScope(organization_id, branch_id)` construction remains accepted for existing test fixtures and assigns a deterministic kind from the supplied non-null identifiers. An empty scope is not silently interpreted as PLATFORM.

`FakeMembershipContext.assert_scope` now requires exact scope equality. A Branch Membership no longer passes a generic Organization-level target check, and an Organization Membership does not implicitly cover a Branch.

## 4. Session Membership context compare-and-set

`SessionDescriptor.context_version` is a non-negative monotonic version, initially zero. `SessionStorePort.compare_and_set_membership_context` accepts the authenticated User ID, Session ID, target Membership ID (or null to clear), and expected version.

The fake:
- hides Sessions not owned by the supplied User;
- rejects inactive Sessions;
- returns Conflict on stale version;
- updates the selected Membership and increments the version exactly once;
- leaves the prior state unchanged on a stale or foreign-owner attempt.

This method is a session-store contract only. The application use case must resolve and validate Membership ownership, active state and scope before calling it; no API route or production session store is implemented.

## 5. UnitOfWork tenant binding contract

`UnitOfWorkPort.bind_tenant_context(subject)` defines the future seam for binding one validated Membership context to the active transaction. The fake rejects binding before entering the UnitOfWork, rejects a second/replacement context, and clears its test context on exit.

This does not prove PostgreSQL same-connection behavior, transaction-local GUC behavior, pool reset, rollback isolation, nested transaction safety or concurrent tenant isolation. Those remain PostgreSQL integration tests under TCTX-028..036 and TCTX-044, and must use a direct `hudoorak_app` LOGIN.

## 6. Unit test coverage added

The identity foundation tests now cover:
- User/Session/Membership owner consistency;
- grants keyed to the selected Membership;
- no permission union across two Memberships of one User;
- exact Branch scope and denial of implicit parent Organization access;
- Organization scope does not implicitly grant Branch access;
- explicit PLATFORM scope shape;
- stale Session context version conflict and owner scoping;
- one immutable tenant context per UnitOfWork and cleanup on exit.

CI also runs the existing identity architecture boundary check, OpenAPI contract validation, OpenAPI 3.1 validation, identity foundation tests and HUD-BE-04.36 catalog validator.

## 7. Explicit limitations and next gate

The following are not closed:
- production SessionStore adapter and actual atomic database CAS;
- validating a selected Membership before updating Session state in an application use case;
- approved permission catalogue, role/grant mapping, delegation authority and revocation semantics;
- real transaction-local PostgreSQL context on the exact repository connection;
- pool reuse, commit/rollback, nested transaction and concurrency tests;
- protection against arbitrary SQL under a shared app credential;
- API schema/IF/REQ mapping and CSRF/idempotency details.

No PostgreSQL, API or runtime authorization change is authorized by this document. RG-04 and RG-07 remain BLOCKED.



### 2.1 Session-selected Membership binding

A final consistency pass tightened `SessionPrincipal` to carry the server-resolved `active_membership_id` and `context_version`. `AuthorizationSubject` now rejects a Membership that is not exactly the Membership selected by that Session, in addition to checking User ownership and active status. This prevents a caller from assembling a valid User + Session + different Membership tuple in the contract layer. Two additional tests cover selected-membership mismatch and negative context versions.


## 8. Final branch-head CI evidence

The latest implementation commit `84267bf88dbfc6b8e459add5edcc9982328517cf` passed both push workflow run #73 and pull-request workflow run #74:
- OpenAPI identity invariants: 34 unique operations and 22 logical interface identifiers passed;
- OpenAPI 3.1 validation passed;
- identity architecture compilation/boundary checks passed;
- 49 identity foundation tests passed;
- 8 HUD-BE-04.36 catalog-integrity tests passed.

The catalog validator checks specification structure only. The 44 TCTX functional cases remain unexecuted against production adapters or PostgreSQL.