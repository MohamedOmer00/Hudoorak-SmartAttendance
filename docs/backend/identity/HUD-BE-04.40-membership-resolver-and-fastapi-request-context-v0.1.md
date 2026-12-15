# HUD-BE-04.40 — Membership Resolver and FastAPI Request Context Boundary

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 / RG-07 |
| Version | 0.1 |
| Status | APPLICATION/API ORCHESTRATION IMPLEMENTED; PERSISTENT ADAPTERS AND RUNTIME ACTIVATION BLOCKED |
| Branch | feature/hudoorak-membership-resolver-fastapi-boundary |
| Parent | PR #13 — SQLAlchemy identity UnitOfWork |
| Scope | Trusted HTTP credential boundary, Session authentication port, Membership revalidation orchestration, FastAPI dependencies, same-UoW transaction binding |
| Exclusions | No session/Membership ORM, database migration, cookie policy, live identity route, RBAC activation, RLS or PostgreSQL grant change |

## 1. Outcome

This increment implements the application/API orchestration needed to derive an AuthorizationSubject from a configured HTTP session credential and exactly one selected Membership, then bind that subject through the real SQLAlchemy UnitOfWork dependency.

It does **not** implement a persistent Session or Membership adapter. That distinction is material: the current repository has legacy Organization, Branch and Student models, but no identity-owned User, Session or Membership ORM models/tables. The existing backend/database.py exposes the attendance database engine and generic SessionLocal; it is not an approved identity persistence schema.

Therefore, the new FastAPI dependency is intentionally **not mounted on the live Hudoorak application** and no existing route is changed. The runtime must be explicitly composed with approved adapters before a protected router can use it. Missing runtime fails closed with HTTP 503.

## 2. Implemented components

### 2.1 Secret-safe HTTP credential value

Added SessionCredential to the identity domain value objects. Its value is excluded from dataclass representation and it rejects empty or whitespace-padded values. Callers must not log, stringify, serialize or include this secret in audit metadata.

The concrete HTTP channel (cookie/header name, flags, same-origin topology and CSRF behavior) remains deliberately injected. The API layer does not silently select a bearer token or cookie policy.

### 2.2 Session authenticator port

Added SessionAuthenticatorPort.authenticate(credential).

A future production adapter must:
- verify the supplied opaque credential against a server-side verifier/digest;
- reject expired, revoked, inactive or otherwise ineligible sessions;
- confirm the global User remains eligible;
- load the latest server-side selected Membership reference and current context_version;
- return a fresh SessionDescriptor, or None;
- never construct User, Session or Membership identity from client-supplied claims.

The existing in-memory Session fake structurally implements this port for tests only. It does not hash credentials and is not a production authenticator.

### 2.3 Membership resolution

Added a framework-free application service at backend/modules/identity/application/request_context.py.

It uses the validated server-side Session descriptor to select the lookup keys, then calls MembershipContextPort.resolve_active(user_id, membership_id). The returned Membership must match both the authenticated User and the Session-selected Membership; the domain AuthorizationSubject invariant enforces this binding and requires the state active.

The port contract now explicitly requires a production adapter to reload authoritative persistence state, enforce ownership and lifecycle, verify Organization usability, and prove that a Branch belongs to the same Organization. It must return only the single selected Membership, never a union.

### 2.4 FastAPI dependencies and transaction order

Added backend/modules/identity/api/dependencies.py with two dependencies:

- get_identity_unit_of_work: extracts the configured HTTP credential, opens a UnitOfWork, constructs Session and Membership adapters from that active UnitOfWork, authenticates and reloads Membership state, builds the immutable subject, binds it to the UnitOfWork, then yields the UnitOfWork.
- get_authorization_subject: exposes only the subject already bound to the active UnitOfWork.

This order is intentional. Session and Membership bootstrap reads must use the same UnitOfWork Session/Connection that receives tenant context. The ports factory contract forbids opening independent Engine connections. If authentication or Membership resolution fails, the error is raised inside the UnitOfWork context so the transaction rolls back.

The dependency maps expected failures to non-enumerating HTTP responses:
- missing/invalid/revoked session: 401;
- no selected or inactive/invalid Membership: 403;
- missing/foreign Membership: 404;
- context conflict: 409;
- missing/unavailable runtime/provider: 503.

No client-supplied user_id, membership_id, organization_id, branch_id or context_version header is consulted.

## 3. API tests

Added tests/api/test_identity_request_context.py using a test-only FastAPI application and deterministic fakes. The test-only X-Test-Session reader is not a production credential scheme.

The cases verify:
1. missing HTTP credential is rejected before opening a UnitOfWork;
2. invalid/revoked session is rejected;
3. authenticated Session without selected Membership is denied;
4. foreign Membership lookup is scoped to the authenticated User;
5. a faulty adapter returning another User's Membership is rejected;
6. suspended Membership is denied;
7. client-supplied identity/tenant/context-version headers are ignored;
8. current context_version comes from the authoritative Session descriptor;
9. Session and Membership adapters are constructed inside the active request UnitOfWork;
10. failed Session/Membership resolution exits the UnitOfWork, triggering rollback;
11. resolved subject is bound to the same request UnitOfWork;
12. absent runtime fails closed with 503.

These are API-boundary orchestration tests using fakes. They are **not** proof of a persistent Session store, database-backed Membership query or real credential verification.

## 4. Critical blockers before runtime activation

The following are not safe to invent from the existing attendance schema:

1. **Identity persistence model:** no canonical User, Session or Membership SQLAlchemy models/tables currently exist. Do not map a resolver to guessed columns or create additive tables until the identity data model, identifiers, lifecycle, uniqueness and migration plan are accepted.
2. **Session credential policy:** AUTH-OPEN-01 and AUTH-OPEN-14 remain open. Cookie name/attributes, CSRF/origin/proxy trust, token rotation, digest storage, timeout and revocation semantics must be approved before implementing an HTTP credential extractor or persistent authenticator.
3. **Membership lifecycle and authorization:** AUTH-OPEN-12 remains open. The resolver may establish identity and scope, but it must not treat Membership or role labels as permissions. No effective RBAC grant or protected administrative route is activated.
4. **Identifiers:** AUTH-OPEN-13 and legacy key mapping must govern conversion between identity-owned opaque IDs and the existing integer Organization/Branch IDs.
5. **Persistent transaction adapters:** Session authenticator and Membership resolver implementations must use the same active SQLAlchemy UnitOfWork Session; no independent Engine connection is permitted. The identity-bootstrap read must be designed for the pre-tenant-binding phase before any future RLS policy is introduced.

The proposed identity/tenant design HUD-BE-04.34 remains a reviewed proposal, not approval for runtime or DDL. AUTH-OPEN decisions remain open. The current API module has no production composition root configured and is not mounted on backend/main.py.

## 5. Security boundaries preserved

- One request resolves exactly one Session-selected Membership.
- Membership ownership is tied to the authenticated Session User.
- User/Membership/scope values supplied in arbitrary request headers are ignored.
- The context version comes from the freshly authenticated server-side Session descriptor, not the browser.
- Membership and Session resolution occur inside the UnitOfWork transaction that will receive tenant context.
- A failed resolver path rolls back the UnitOfWork.
- No RLS, GRANT/REVOKE, DB role, ORM table, migration, production endpoint or live route is added.
- PostgreSQL custom GUC values remain caller-settable by the shared application DB credential; this work does not change or overstate that threat boundary.


## 7. CI verification on PR head

Verified against branch head `452e8e14da88f0c812cb80624a4b281fb6e0a406`:

| Workflow | Run | Result | Evidence |
|---|---:|---|---|
| Identity Contract and Foundation Tests | PR run #93 | PASS | 52 tests; compile and contract checks passed |
| Identity Request Context API Tests | PR run #8 | PASS | 52 identity tests, 13 FastAPI request-context tests, 8 catalog tests |
| Tenant Context PostgreSQL Mechanics | PR run #35 | PASS | 52 identity tests, 8 catalog tests, 6 PostgreSQL context mechanics tests, 9 SQLAlchemy UnitOfWork tests |

All three pull-request workflows completed successfully on the same head SHA. The FastAPI tests use deterministic fakes; PostgreSQL tests exercise only the pre-existing UnitOfWork/context mechanics and do not provide a real persistent Session or Membership resolver.

## 8. Gate assessment

| Capability | This increment |
|---|---|
| HTTP credential extraction seam | Implemented; concrete channel intentionally unselected |
| Server-side Session authentication contract | Implemented; persistent adapter absent |
| Membership ownership/state resolver orchestration | Implemented; DB adapter absent |
| Context Version propagation | Implemented from authoritative Session descriptor |
| Same-UoW resolution and context binding order | Implemented as FastAPI dependency contract; verified with test fakes |
| FastAPI 401/403/404/409/503 boundary | Implemented and test-covered |
| Real PostgreSQL Session/Membership lookup | BLOCKED — no approved identity schema/adapters |
| Production runtime wiring / protected routes | BLOCKED — session/security/API contracts remain open |
| RLS / GRANT changes | Out of scope |

**Conclusion:** the application/API boundary is ready for persistent-adapter design, but Membership Resolver & FastAPI Integration is not complete end-to-end. The next implementation must begin with the approved User/Session/Membership persistence contract and security policy, then add real SQLAlchemy adapters and PostgreSQL API integration tests. Do not enable routes or mark RG-04/RG-07 complete from these fake-backed API tests.
