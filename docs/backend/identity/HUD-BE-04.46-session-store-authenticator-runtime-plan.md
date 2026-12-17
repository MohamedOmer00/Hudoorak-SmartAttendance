# HUD-BE-04.46 — Session Store, Authenticator and FastAPI Request Adapter

| Field | Value |
|---|---|
| Status | IMPLEMENTATION CANDIDATE — DISPOSABLE-CI VERIFICATION PENDING |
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

## 5. Closure gate

HUD-BE-04.46 may close only after the contracts and test fakes match the new one-time issuance result; PostgreSQL and unit tests pass; Backend Attendance and Identity Contract workflows pass on the exact final commit; and the branch remains isolated with no persistent database or runtime privilege changes.

Current status: implementation candidate created; CI verification pending.