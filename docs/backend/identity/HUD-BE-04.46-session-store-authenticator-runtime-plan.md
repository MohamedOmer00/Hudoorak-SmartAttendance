# HUD-BE-04.46 — Session Store, Authenticator and FastAPI Request Adapter

| Field | Value |
|---|---|
| Status | CLOSED — ADAPTERS AND REQUEST COMPOSITION VERIFIED ON DISPOSABLE CI |
| Branch | feature/hudoorak-session-runtime-adapters |
| Date | 2026-12-17 |
| Database changes | Disposable PostgreSQL CI only; no persistent changes authorized |

## 1. Objective

Build persistence-backed SessionStore and SessionAuthenticator adapters over the HUD-BE-04.45 repositories, then compose them with the existing FastAPI request-context dependency. Both adapters must use the same active IdentityPersistenceUnitOfWorkPort supplied by the request. They must not create Sessions, open independent Engine connections, commit, or roll back independently.

This stage does not implement password verification, MFA, login endpoints, a browser cookie extractor, or production activation.

## 2. Implemented behavior

### Session issuance

SqlAlchemySessionStore.create requires an explicit timezone-aware expires_at supplied by the calling use case. It generates a random 256-bit opaque secret, derives its SHA-256 digest, persists only the digest, and returns an IssuedSession object containing the one-time secret and a separate SessionDescriptor. The secret is excluded from repr output and is not stored in the database.

### Session authentication

SqlAlchemySessionAuthenticator hashes the presented SessionCredential and looks up the server-side Session by digest. It rejects missing, revoked, expired Sessions and inactive Users. When a Membership is selected, it reloads that exact User-owned Membership and checks its current Organization/Branch eligibility in the same UnitOfWork. Invalid credential or Membership state produces no SessionDescriptor. Persistence failures are mapped to a generic DependencyUnavailable error.

The authenticator does not update last_seen_at. Qualifying user activity, idle-timeout rules and background polling treatment remain open under AUTH-OPEN-01.

### Session Store operations

Owner-scoped operations cover get_current, compare-and-set Membership context changes, listing safe active Session metadata, individual revocation and revoking all Sessions except an explicitly trusted current Session. Repository operations remain inside the caller-owned UnitOfWork.

### Membership and FastAPI composition

SqlAlchemyMembershipContext implements MembershipContextPort using the same UnitOfWork's MembershipRepository. It reloads Organization/Branch state, returns exact scope and does not infer RBAC permissions from Membership. SqlAlchemyIdentityRequestPortsFactory creates both request adapters from the same active UnitOfWork. The API composition helper creates IdentityRequestRuntime only when the caller provides a credential extractor.

## 3. Security gates intentionally unchanged

- AUTH-OPEN-01: exact idle/absolute timeout, renewal, rotation and revocation propagation remain open. expires_at is explicit; no proposal-only duration is assumed.
- AUTH-OPEN-02/03: MFA assurance vocabulary, factors, enrollment, recovery and step-up remain open.
- AUTH-OPEN-05: numeric rate limits and lockout policy remain open.
- AUTH-OPEN-06: production Argon2id settings and host benchmark remain open.
- AUTH-OPEN-12: RBAC catalogue, grants, delegation and protected-route authorization remain open.
- AUTH-OPEN-14: cookie name/flags, CSRF, Origin, proxy trust and browser credential extraction remain open. No production extractor or cookie transport is included.
- AUTH-OPEN-16: password-change and recovery session effects remain open.
- Tenant Isolation: RLS, trusted context provenance and shared-credential threat remain independent and open.

Context selection uses CAS but does not rotate the credential automatically while the rotation policy remains open. An inactive selected Membership is rejected on each authentication request; permanent revocation on Membership suspension/ending remains governed by the open session policy. Gate Attendance remains fail-closed.

## 4. Verification

The new integration suite must run only on disposable PostgreSQL using the dedicated hudoorak_identity_repo_test login and the disposable admin fixture connection. It verifies digest-only storage, authentication/expiry/revocation, Membership revalidation, exact-scope semantics, CAS, owner-scoped inventory/revocation, same-UnitOfWork request composition, and binding of the trusted User + Session + one Membership subject.

Passing these tests proves adapter mechanics only. It does not prove production cookie/CSRF handling, real password/MFA authentication, RBAC, RLS or full Tenant Isolation.

## 5. Final verification and closure

The implementation and fake contracts were updated together. The FastAPI request-context suite now covers two distinct paths:

- Selected-Membership path: authenticates the Session, revalidates the exact Membership, builds an AuthorizationSubject and binds the tenant context to the same request UnitOfWork.
- Self-scoped User + Session path: allows authenticated operations such as the user's own Session inventory before a Membership has been selected. It deliberately does not bind tenant GUCs and must not be used for institution/branch resource queries.

### CI evidence on the final implementation commit

Final implementation commit: `f1e03eaec48690dcd293f68dcef8f253e9eacb9c`

- Backend Attendance Tests — run **#194**, workflow ID `50113570814`: **success**.
  - Offline migration SQL rendered (328 lines); no schema migration was applied to a persistent database.
  - PostgreSQL 18.7 migration upgrade, Alembic metadata check, empty-only downgrade, extension-retention verification and re-upgrade succeeded on disposable CI.
  - Full suite: **209 tests**, `OK (skipped=6, expected failures=4)`.
  - All five new Session runtime PostgreSQL integration tests passed: digest-only storage, authentication, Membership revalidation, CAS and owner-scoped Session inventory/revocation.
  - Existing known four Tenant Isolation expected failures remain open.
- Identity Contract and Foundation Tests — run **#242**, workflow ID `50113570902`: **success**.
  - **88 tests**, `OK (skipped=7)`; contract invariants, identity compilation, foundation tests and OpenAPI validation passed.
- Identity Request Context API Tests — run **#37**, workflow ID `50113570800`: **success**.
  - **16 API tests** passed, including the three new self-scoped request tests and existing selected-Membership / fail-closed request-context tests.

The backend run still reports a non-failing psycopg `ResourceWarning` that a connection object was deleted while open. It was already present in the previous persistence workflow; this stage did not trace its source. Track it as a connection-lifecycle cleanup item. It is not represented as solved by the passing tests.

### Final security boundary

HUD-BE-04.46 closes the persistence-backed SessionStore/SessionAuthenticator adapters and their FastAPI request composition seams. It does **not** activate the production identity runtime or establish a login flow.

Still intentionally not implemented/approved:

- no production cookie or header extractor; the runtime composition helper requires an explicitly supplied extractor;
- no login/password verification or MFA challenge route;
- no idle timeout, absolute timeout profile, renewal interval or automatic credential rotation policy; `expires_at` is supplied explicitly by the caller and activity does not update `last_seen_at`;
- no approved cookie, CSRF, Origin or reverse-proxy trust configuration;
- no RBAC permission assignment/authorization integration;
- no trusted tenant-context provenance, RLS hardening or full Tenant Isolation;
- no persistent DB migration, application-role grant, role modification, or production deployment.

The four existing Tenant Isolation expected failures remain open. The six skipped tests in Backend Attendance and seven skipped tests in the separate Identity Contract workflow remain explicitly skipped; they are not claimed as passing tests. New Session runtime PostgreSQL tests were executed successfully in the Backend Attendance disposable database.

**Final stage status: HUD-BE-04.46 CLOSED — SessionStore, SessionAuthenticator, MembershipContext adapter and FastAPI request composition implemented and verified on disposable CI.**

**Final code commit:** `f1e03eaec48690dcd293f68dcef8f253e9eacb9c`
**Closure documentation commit:** recorded separately after this file update.
**Branch:** `feature/hudoorak-session-runtime-adapters`
**Persistent database changes:** none.
**Production authentication activation:** none.
