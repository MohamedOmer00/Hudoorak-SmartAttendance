# HUD-BE-03.4 — Service Ports, Fake Adapters and Tests-First Design

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-03 — Identity and Membership Foundation |
| Stage | 4 of 5 |
| Version | 0.1 |
| Status | ACCEPTED — DESIGN BASELINE ONLY |
| Branch | feature/hudoorak-identity-foundation-spec |
| Baselines | HUD-SRS-001 v1.0; HUD-BE-03.1; HUD-BE-03.2; HUD-BE-03.3 |

## 1. Purpose and implementation boundary

Define Python/FastAPI-oriented service boundaries, ports, deterministic fake adapters, package skeleton and a tests-first sequence for the identity and membership foundation.

This document authorizes **design of test scaffolding only**. It does not authorize production identity behavior, live credential/session handling, real OTP/MFA delivery, authorization grants, membership-removal workflow, database schema/migrations, or deployment. Any executable fakes/skeletons must remain under tests/support or an explicitly non-production package and must not be wired into the running FastAPI application.

No unresolved security policy is replaced by a convenient default. Mandatory but unconfigured policy ports fail closed. Existing Gate Attendance authorization remains independent; this design does not wire the identity module into Gate Attendance.

## 2. Architectural placement

Target logical package layout (proposed; reconcile with actual repository layout before creating files):

```text
backend/
  modules/
    identity/
      domain/
        entities.py
        value_objects.py
        errors.py
        policies.py
      application/
        commands.py
        queries.py
        services/
          authenticate.py
          verify_challenge.py
          recover_account.py
          register_student.py
          review_registration.py
          invitations.py
          profile.py
          sessions.py
          memberships.py
          roles.py
          delegation.py
      ports/
        identity_context.py
        membership_context.py
        authorization.py
        password_hasher.py
        contact_verification.py
        mfa.py
        session_store.py
        invitation_tokens.py
        registration_review.py
        audit_writer.py
        rate_limit.py
        unit_of_work.py
      api/
        dependencies.py
        schemas.py
        errors.py
        routes/
      infrastructure/
        # Real adapters are intentionally absent in this stage.
      tests/
        unit/
        contract/
        integration/
        security/
        support/
          fakes/
          builders.py
          clocks.py
```

The package layout is a target proposal, not a claim that these files currently exist. The modular-monolith boundary remains: FastAPI routes call application services; application services depend on ports; infrastructure adapters implement ports. Domain code must not import FastAPI, SQLAlchemy, provider SDKs, or environment-specific configuration.

## 3. Core application contracts

### 3.1 Result and error model

Application services return typed outcomes or raise typed application errors mapped at the API boundary. Do not leak provider exceptions or persistence internals.

Proposed error categories:
- `Unauthenticated`
- `Forbidden`
- `NotFoundOrOutOfScope` (avoid resource enumeration)
- `ValidationFailed`
- `Conflict`
- `ChallengeInvalid`
- `ChallengeExpired`
- `PolicyUnavailable`
- `DependencyUnavailable`
- `RateLimited`

Error codes must map to the shared Stage 2 ErrorEnvelope. HTTP status mapping is contract-owned; this stage does not create alternative response formats.

### 3.2 IdentityContextPort

Responsibility: retrieve authenticated principal from trusted server-side request/session context.

Proposed interface:
- `current_user() -> UserPrincipal`
- `current_session() -> SessionPrincipal`

Invariants:
- Never accept a user ID from request body as identity authority.
- Missing/invalid context returns unauthenticated.
- Principal contains stable internal identifiers and assurance metadata, not raw credentials or session secrets.

### 3.3 MembershipContextPort

Responsibility: resolve and revalidate membership context and scope.

Proposed interface:
- `list_for_user(user_id) -> Sequence[MembershipSummary]`
- `resolve_active(user_id, membership_id) -> ActiveMembershipContext`
- `assert_scope(context, resource_scope) -> None`

Invariants:
- User ownership, active status, organization and branch scope are checked server-side.
- Context is revalidated for each protected request; no trust in stale client scope.
- Cross-tenant references do not disclose whether the resource exists.

### 3.4 AuthorizationPort

Responsibility: evaluate a permission against trusted principal, membership and resource scope.

Proposed interface:
- `require(principal, permission_key, scope) -> AuthorizationDecision`
- `can_delegate(grantor, permission_set, scope) -> AuthorizationDecision`

Fail-closed rules:
- Unknown permission key => deny.
- Permission catalogue/mapping Draft => deny effective grant.
- Missing provider or policy => PolicyUnavailable/deny, never allow.
- Platform role does not automatically grant access to institution-sensitive records.
- Role display labels are not permission grants.

### 3.5 PasswordHasherPort

Responsibility: hash and verify passwords through an approved implementation.

Proposed interface:
- `hash(plain_password) -> PasswordHash`
- `verify(plain_password, password_hash) -> bool`
- `needs_rehash(password_hash) -> bool`

Constraints:
- Algorithm baseline is Argon2id; concrete cost parameters remain open pending pilot-host benchmark.
- Never log or serialize plaintext passwords or hashes.
- Reject weak/common/known-compromised passwords through a separate policy/check dependency before hashing.
- No silent truncation.
- Fake adapter uses deterministic test-only markers and must never be usable in production configuration.

### 3.6 ContactVerificationPort

Responsibility: issue and verify purpose-bound email/phone challenges.

Proposed interface:
- `issue(user_id, channel, purpose) -> ChallengeReference`
- `verify(challenge_reference, proof, user_id, channel, purpose) -> VerificationOutcome`

Constraints:
- OTP provider, lifetime, resend and retry limits remain open.
- Challenge is bound to user, channel and purpose; one-time consumption is required.
- Public initiation response must preserve anti-enumeration behavior.
- Fake adapter records issued challenge metadata in memory and exposes proof only to tests through a test fixture, never through application responses or logs.

### 3.7 MfaVerifierPort

Responsibility: verify a purpose-bound MFA challenge and consume it once.

Proposed interface:
- `begin(user_id, purpose, assurance_context) -> MfaChallenge`
- `verify(challenge_id, proof, user_id, purpose) -> MfaOutcome`

Constraints:
- MFA required baseline for managers and sensitive operations remains.
- Exact factors, extra user categories, recovery methods, challenge expiry and attempt thresholds remain open.
- Fake adapter may provide deterministic success/failure cases but must not emulate a real factor or imply production assurance.

### 3.8 SessionStorePort

Responsibility: create, retrieve, list and revoke server-side sessions.

Proposed interface:
- `create(user_id, assurance, membership_context?) -> SessionDescriptor`
- `get_current(session_reference) -> SessionDescriptor | None`
- `list_active(user_id) -> Sequence[SessionSummary]`
- `revoke(user_id, session_id) -> RevocationOutcome`
- `revoke_all(user_id, except_session_id?) -> RevocationOutcome`

Constraints:
- Session TTL, idle/absolute timeout, rotation, cookie attributes, CSRF mechanics, revocation propagation and password-change consequences remain unresolved.
- Do not choose Redis/database/cache strategy in this stage.
- Fake adapter supports deterministic clock, ownership, revoked state and replay tests; never issues real cookies or bearer tokens.

### 3.9 InvitationTokenPort

Responsibility: create, validate, consume, revoke and rotate invitation references.

Proposed interface:
- `issue(invitation_context) -> InvitationReference`
- `validate(reference, invitee_binding) -> InvitationValidation`
- `consume(reference, user_id) -> ConsumeOutcome`
- `revoke(invitation_id, actor) -> None`

Constraints:
- Invitation expiry/resend/cancel policy remains open.
- Single-use semantics and invitee ownership binding are required.
- Raw invitation secret is returned only at the intended issuance boundary and is never persisted/logged in plaintext.
- Fake adapter supports expired, revoked, consumed and mismatched-owner scenarios using a deterministic clock.

### 3.10 RegistrationReviewPort

Responsibility: manage pending student registration decisions.

Proposed interface:
- `submit(request) -> RegistrationRequest`
- `get_pending(request_id, scope) -> RegistrationRequest`
- `decide(request_id, reviewer, decision, reason) -> RegistrationDecision`

Constraints:
- Reviewer authority and student-record ownership are validated by application policy and MembershipContextPort/AuthorizationPort.
- Decision and resulting membership/audit must be atomic through UnitOfWork.
- REQ-009 reviewer UI remains a design gap; API/service test coverage does not close UI acceptance.
- No membership is activated before approval.

### 3.11 AuditWriterPort

Responsibility: append safe audit evidence within the same transaction as sensitive state changes.

Proposed interface:
- `append(event: AuditEvent) -> None`

Constraints:
- No passwords, hashes, OTPs, MFA proofs/secrets, recovery codes, invitation secrets, session cookies, CSRF tokens, face images or embeddings.
- Audit persistence and immutability implementation is not selected here.
- Audit failure must roll back the associated sensitive state change where atomicity is required.
- Failed/denied attempt taxonomy and retention remain policy-controlled.

### 3.12 RateLimitPolicyPort

Responsibility: enforce configured anti-abuse policy for authentication, recovery and challenge flows.

Proposed interface:
- `check(subject, operation, context) -> RateLimitDecision`
- `record_failure(subject, operation, context) -> None`

Constraints:
- Numeric thresholds, lockout windows and alert policy remain open.
- Missing required policy/provider fails closed.
- Fakes can simulate allow, deny, throttled and unavailable outcomes; they do not set production thresholds.

### 3.13 UnitOfWorkPort

Responsibility: provide transaction boundary for atomic business state and audit operations.

Proposed interface:
- `__enter__() -> UnitOfWork`
- `commit() -> None`
- `rollback() -> None`
- `__exit__(...) -> None`

Repositories are exposed only to the application service that needs them. The production SQLAlchemy/PostgreSQL adapter is out of scope until schema and security prerequisites are approved.

## 4. Fake adapter catalogue

| Fake | Required deterministic capabilities | Must not do |
|---|---|---|
| FakeIdentityContext | authenticated, unauthenticated, wrong-user contexts | trust request-supplied identity |
| FakeMembershipContext | active/inactive, multi-membership, foreign tenant, stale context | auto-activate membership |
| FakeAuthorization | allow/deny/unknown/unconfigured, grantor ceiling | convert Draft matrix into grants |
| FakePasswordHasher | verify match/mismatch, needs_rehash marker | be registered in production |
| FakeContactVerification | issue, valid/invalid, wrong purpose, replay, expiry | send real SMS/email |
| FakeMfaVerifier | required/not-required, success/failure, replay | claim real MFA assurance |
| FakeSessionStore | create/list/revoke, owner checks, deterministic expiry | emit real cookies/tokens |
| FakeInvitationTokens | valid/expired/revoked/consumed/mismatched | expose secrets outside test fixture |
| FakeRegistrationReview | pending/approved/rejected, duplicate decision | bypass reviewer authorization |
| FakeAuditWriter | capture safe events, inject failure | accept forbidden secret fields |
| FakeRateLimitPolicy | allow/deny/unavailable deterministic outcomes | invent production thresholds |
| FakeUnitOfWork | commit/rollback and atomic fake state | claim PostgreSQL concurrency fidelity |

Every fake must be explicitly injected by tests. No automatic fallback from a missing production adapter to a fake is permitted.

## 5. Dependency wiring and FastAPI boundary

- FastAPI dependencies obtain trusted identity/session context and inject application services.
- Routes validate request/response schemas and translate typed application errors into the Stage 2 ErrorEnvelope.
- Routes do not contain business rules, direct repository logic, password hashing, OTP generation, role decisions or tenant filtering.
- A production app startup must fail or expose the documented unavailable state if mandatory adapters are absent; it must never silently use test fakes.
- The identity router is not included in `backend/main.py` as part of this design stage.
- Existing Gate Attendance routes and authorizer remain unchanged.

## 6. Tests-first implementation sequence (future execution plan)

Implementation is gated and must proceed in this order after Stage 4 approval and required security decisions:

1. **Contract freeze:** parse OpenAPI 3.1 with duplicate-key detection; validate operation IDs, references, schemas, error envelopes, auth/CSRF/idempotency declarations and pagination.
2. **Domain types:** add immutable value objects, typed errors and state transition rules only; unit tests first.
3. **Port protocols:** define Protocol/ABC contracts and tests that verify required methods and fail-closed behavior.
4. **Fake adapters:** build deterministic in-memory fakes and test fixtures; test replay, expiry, ownership, cross-tenant, unavailable dependencies and audit failure.
5. **Application services:** implement one use case at a time against ports; run unit tests before adding API routes.
6. **API skeleton:** add routes and dependency wiring only after matching service tests and OpenAPI contract tests pass.
7. **Persistence design gate:** separately approve identity schema, uniqueness, foreign keys, transaction boundaries and migrations before any SQLAlchemy/PostgreSQL adapter.
8. **Security implementation gate:** approve affected AUTH-OPEN decisions before real password/session/MFA/contact-verification/authorization adapters are implemented.
9. **Integration and abuse tests:** disposable PostgreSQL, concurrent state transitions, session revocation propagation, tenant isolation and secret redaction.
10. **Pilot readiness gate:** UI gaps, operational controls, security review and restore/incident requirements must be resolved before production enablement.

Each step requires green tests and a documented review before the next step. No stage may claim tests passed unless a CI/local run actually executed them against the corresponding commit.

## 7. Mapping to Stage 3 acceptance criteria

- REQ-001..006: IdentityContext, PasswordHasher, ContactVerification, MfaVerifier, SessionStore, RateLimit and UnitOfWork ports.
- REQ-007..009: MembershipContext, RegistrationReview, Authorization, AuditWriter and UnitOfWork ports.
- REQ-010..011: InvitationToken, ContactVerification, MembershipContext, Authorization, AuditWriter and UnitOfWork ports.
- REQ-012..013: IdentityContext, MembershipContext, ContactVerification and AuditWriter ports.
- REQ-014..016: IdentityContext, SessionStore, MfaVerifier, PasswordHasher, AuditWriter and RateLimit ports.
- REQ-021: MembershipContext and Authorization ports for read/list only; membership removal remains out of scope until designed.
- REQ-022..025: Authorization, MembershipContext, AuditWriter and UnitOfWork ports; all effective grants fail closed while RBAC remains Draft.

## 8. Deferred decisions and gates

| Decision family | Port boundary preserved | Gate before real adapter |
|---|---|---|
| AUTH-OPEN-01 session TTL/renewal/revocation | SessionStorePort | approve lifecycle and propagation semantics |
| AUTH-OPEN-02..03 MFA scope/factors/recovery | MfaVerifierPort | approve factor, recovery and assurance policy |
| AUTH-OPEN-04 OTP provider/lifetime/retry | ContactVerificationPort | approve provider and challenge policy |
| AUTH-OPEN-05 rate limits/lockout/alerts | RateLimitPolicyPort | approve thresholds and abuse response |
| AUTH-OPEN-06 Argon2id parameters | PasswordHasherPort | benchmark pilot host and approve parameters |
| AUTH-OPEN-07 contact normalization/uniqueness | ContactVerificationPort + domain value objects | approve canonicalization and collision handling |
| AUTH-OPEN-08 invitation expiry/resend/cancel | InvitationTokenPort | approve invitation lifecycle |
| AUTH-OPEN-09 reviewer UI | RegistrationReviewPort + UI | approve dedicated screen or mapped workspace |
| AUTH-OPEN-10 admission collision rules | MembershipContextPort + RegistrationReviewPort | approve exception/reconciliation process |
| AUTH-OPEN-11 employee domain record | domain/application boundary | define staff record model and ownership |
| AUTH-OPEN-12 RBAC semantics | AuthorizationPort | approve permission catalogue, role mapping, deny and delegation |
| AUTH-OPEN-13 identifier strategy | domain value objects | approve IDs and external exposure rules |
| AUTH-OPEN-14 cookie/CSRF/origin/proxy trust | API dependencies + SessionStorePort | approve browser security deployment policy |
| AUTH-OPEN-15 account linking/contact-change notification | ContactVerificationPort + application service | approve linking and notification rules |
| AUTH-OPEN-16 password-change session effects | SessionStorePort | approve revocation/retention behavior |

Additional open gaps:
- Membership removal while retaining global User: no mutation port/use case is authorized until lifecycle and interface are designed.
- No real email/SMS/MFA/session provider is selected.
- No database schema or migration is authorized by this stage.

## 9. Stage 4 exit checklist

- [x] Port responsibilities and proposed method contracts documented.
- [x] Fail-closed behavior documented for mandatory unconfigured policies.
- [x] Fake adapter behavior and safety boundaries documented.
- [x] Target package skeleton documented and explicitly marked proposed.
- [x] Tests-first sequence mapped to all 21 logical actions.
- [x] Deferred security decisions linked to affected ports and implementation gates.
- [x] Reviewer-screen and membership-removal gaps retained.
- [x] No production code, identity router, schema or migration created.
- [x] User review and acceptance recorded in project conversation and PR #2.
- [x] Stage 5 deferred security decision integration prepared; production identity behavior remains blocked until affected security decisions are resolved.

## 10. Review decision

**ACCEPTED — DESIGN BASELINE ONLY.**

The project owner accepted the port boundaries, fake-adapter constraints, package layout and tests-first implementation sequence. This acceptance closes the Stage 4 design artifact only; it does not authorize production identity implementation, identity router wiring, real adapters, or database schema/migrations.
