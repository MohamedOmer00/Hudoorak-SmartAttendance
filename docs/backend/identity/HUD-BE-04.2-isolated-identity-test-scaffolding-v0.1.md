# HUD-BE-04.2 — Isolated Identity Test Scaffolding

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 implementation readiness |
| Gate | RG-02 — safe test scaffolding |
| Version | 0.1 |
| Status | ACCEPTED — RG-02 CLOSED FOR ISOLATED TEST SCAFFOLDING |
| Branch | feature/hudoorak-identity-test-scaffolding |
| Design authority | Accepted HUD-BE-03.1 through HUD-BE-03.5 and HUD-BE-04 |
| Validation commit | `f44d8b0ea3d3d3f183a4e7b8315ee3734c531faf` |

## 1. Result

RG-02 has been implemented within the limited, isolated boundary approved by HUD-BE-04:

- Pure identity value objects and typed domain/application errors exist under `backend/modules/identity/domain/`.
- Thirteen structural service-port protocols exist under `backend/modules/identity/ports/contracts.py`.
- Deterministic fake adapters exist only under `tests/identity/support/fakes.py`; they are not imported into the runtime package.
- Identity unit and architecture-boundary tests exist under `tests/identity/`.
- CI compiles the identity package/tests and runs the dedicated unit-test discovery command.

**RG-02 result: PASS for isolated test scaffolding.** This is not approval of real identity services, security adapters, persistence, API routes, or data processing.

## 2. Runtime domain foundation

### 2.1 Typed error categories

`backend/modules/identity/domain/errors.py` defines:
- `Unauthenticated`
- `Forbidden`
- `NotFoundOrOutOfScope`
- `ValidationFailed`
- `Conflict`
- `ChallengeInvalid`
- `ChallengeExpired`
- `PolicyUnavailable`
- `DependencyUnavailable`
- `RateLimited`

They are framework-independent. HTTP status mapping remains owned by the accepted OpenAPI/API boundary and is not implemented here.

### 2.2 Value objects

`backend/modules/identity/domain/value_objects.py` contains typed references and small immutable contracts for principals, resource scope, membership context, authorization outcomes, password-hash wrappers, challenges, sessions, invitations, student registration, audit events and rate-limit decisions.

Identifier strategy AUTH-OPEN-13 remains unresolved. `OpaqueReference` therefore retains an opaque string and does not assume UUID, integer, ULID or a database key. It rejects empty/whitespace-only values and surrounding whitespace rather than silently normalizing or truncating them.

No email/phone normalization, MFA factor policy, session lifetime, permission catalogue, Argon2id cost, provider protocol or database mapping is implemented in these value objects.

## 3. Thirteen service ports

The following protocols are defined and exposed for structural test checks:

| Port | Contract boundary | Production adapter |
|---|---|---|
| IdentityContextPort | Trusted current User/session context | Not implemented |
| MembershipContextPort | User-owned memberships and active scope | Not implemented |
| AuthorizationPort | Permission and delegation decision | Not implemented; RBAC remains Draft/fail-closed |
| PasswordHasherPort | Hash/verify/rehash abstraction | Not implemented |
| ContactVerificationPort | Purpose-bound phone/email challenge | Not implemented |
| MfaVerifierPort | MFA challenge and one-time verification | Not implemented |
| SessionStorePort | Server-side session create/read/list/revoke | Not implemented |
| InvitationTokenPort | Invitation issue/validate/consume/revoke | Not implemented |
| RegistrationReviewPort | Student registration pending/review decision boundary | Not implemented |
| AuditWriterPort | Append safe audit evidence | Not implemented |
| RateLimitPolicyPort | Required anti-abuse policy boundary | Not implemented |
| UnitOfWorkPort | Transaction boundary with commit/rollback | Not implemented |
| CsrfPolicyPort | Cookie-authenticated CSRF validation boundary | Not implemented |

The contracts are protocols only. They do not provide HTTP dependencies, SQLAlchemy repositories, cryptography, token issuance, authorization rules, session persistence or provider calls.

## 4. Test-only fake adapters

All fakes are confined to `tests/identity/support/fakes.py` and must be explicitly injected by tests. There is no runtime fallback.

| Fake | Tested boundary |
|---|---|
| FakeIdentityContext | Missing trusted principal fails as unauthenticated |
| FakeMembershipContext | Membership ownership, active status and organization/branch scope |
| FakeAuthorization | Missing policy fails closed; unknown permission, foreign scope and excessive delegation are denied |
| FakePasswordHasher | Test-only marker, matching/mismatching value and unknown-marker behavior |
| FakeContactVerification | User/channel/purpose binding, one-time consume and explicitly forced expiry |
| FakeMfaVerifier | User/purpose binding and one-time consume |
| FakeSessionStore | User-owned session listing, foreign-session denial, revocation and explicit revoke-all exception |
| FakeInvitationTokens | Invitee binding, prior validation, one-time consume, explicit expiry and revocation |
| FakeRegistrationReview | Pending state, scoped retrieval, reasoned rejection and duplicate-decision prevention |
| FakeAuditWriter | Safe audit metadata accepted; sensitive metadata keys rejected; injectable failure |
| FakeRateLimitPolicy | Missing policy fails closed; explicitly configured allow/deny behavior |
| FakeUnitOfWork | Deterministic commit/rollback snapshot behavior |
| FakeCsrfPolicy | Missing configuration fails closed; explicit session/token/origin mismatch is denied |
| FakeClock | Fixed test time utility; no implicit wall-clock use |

**Fake limitations:** these objects test application boundaries and deterministic outcomes only. They do not establish cryptographic assurance, production authorization, distributed consistency, PostgreSQL locking, provider delivery, CSRF security, session revocation propagation, or real-time rate limiting. Fake password markers/proofs/tokens are test fixtures, not credentials.

## 5. Executed tests and CI evidence

GitHub Actions workflow: **Identity Contract and Foundation Tests**

Successful run:
https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/48969990299

Validated head commit:
`f44d8b0ea3d3d3f183a4e7b8315ee3734c531faf`

All workflow steps succeeded:
1. Project-specific OpenAPI invariant checker.
2. OpenAPI 3.1 validator.
3. Python compilation for `backend/modules/identity` and `tests/identity`.
4. Identity unit/architecture test suite.

Test result: **38 tests run, all passed**.

PR validation on the reviewed branch head:
- PR-triggered GitHub Actions run #48970142942 succeeded on `bfbb78395b882aa108b6fac97e99684ad45f4b6e`.
- The same four checks all succeeded: project-specific OpenAPI invariants, OpenAPI 3.1 validation, Python compilation and the 38-test identity suite.
- Run details: https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/48970142942

Test grouping:
- 4 opaque-reference invariant tests.
- 6 identity/membership ownership and scope tests.
- 1 structural conformance test for all thirteen ports.
- 24 security-boundary, fake-adapter and transaction behavior tests.
- 3 architecture-boundary tests.

Architecture tests prove at this tested commit that the runtime identity package:
- does not import FastAPI, SQLAlchemy, Alembic, selected security/provider SDKs or infrastructure libraries;
- does not import the test package/support fakes;
- contains no fake-adapter module.

This CI run does not execute the full attendance PostgreSQL suite and does not claim any identity persistence/integration/security/UI test as passed.

## 6. Files introduced in this gate

### Runtime package (pure types and protocols only)
- `backend/modules/identity/__init__.py`
- `backend/modules/identity/domain/__init__.py`
- `backend/modules/identity/domain/errors.py`
- `backend/modules/identity/domain/value_objects.py`
- `backend/modules/identity/ports/__init__.py`
- `backend/modules/identity/ports/contracts.py`

### Test support
- `tests/__init__.py`
- `tests/identity/__init__.py`
- `tests/identity/support/__init__.py`
- `tests/identity/support/fakes.py`
- `tests/identity/test_identity_foundation.py`
- `tests/identity/test_identity_architecture_boundaries.py`

### CI
- Updated `.github/workflows/identity-openapi-validation.yml` to run compile and the isolated identity test suite on the identity branch chain and relevant file changes.

## 7. Explicit non-deliverables and security gates

This gate does not implement or authorize:
- identity application services or FastAPI identity routes;
- password policy screening, Argon2id implementation or parameters;
- live MFA, OTP, email/SMS, invitation or contact-change providers;
- cookies, real CSRF tokens, session storage or revocation infrastructure;
- effective permission catalogue, role mapping or authorization grants;
- identity/User/Membership/Employee ORM models, ERD or Alembic migrations;
- production audit storage, immutable audit administration or retention automation;
- real student/staff data, production secrets or biometric data;
- Gate Attendance authorization integration or enabling its admin endpoints.

AUTH-OPEN-01..16 remain open under HUD-BE-03.5. The reviewer-screen gap (REQ-009), membership-removal workflow/interface gap (HUD-FR-LIFE-002), Draft RBAC, and separate operational/privacy prerequisites remain unchanged.

## 8. RG-02 exit checklist

- [x] Runtime package contains only pure domain types/errors and port protocols.
- [x] All thirteen port protocols have a corresponding structurally compatible test fake.
- [x] Fakes are stored only under the test tree and explicitly injected.
- [x] Fakes fail closed when mandatory policies are not configured.
- [x] Tests cover ownership, tenant scope, replay/one-time transitions, fail-closed policy, audit redaction and transaction rollback.
- [x] Architecture tests prevent framework/provider/persistence imports and runtime dependence on test fakes.
- [x] CI compiles the package and executes the dedicated suite.
- [x] OpenAPI invariant and OpenAPI 3.1 validation remain green in the same workflow.
- [x] Exact validation evidence is recorded; 38 tests passed.
- [x] No identity production routes, models, migrations or database changes were introduced.
- [x] Project owner accepted RG-02; stage closed for the documented isolated test-scaffolding scope.

## 9. Next gate

RG-02 has been accepted and closed for the documented isolated test-scaffolding scope. The next design work is **RG-03 — screen and workflow completeness**:
1. resolve the missing student-registration reviewer screen or formally approved workspace mapping;
2. define the membership-removal lifecycle and corresponding UI/API workflow without deleting the global User.

These are design gaps and should be handled in the connected Figma design before they are represented as executable API behavior. RG-04 identity ERD/persistence design remains blocked by AUTH-OPEN-07, 10, 11 and 13. No real identity adapter or schema/migration should be started merely because RG-02 passes.
