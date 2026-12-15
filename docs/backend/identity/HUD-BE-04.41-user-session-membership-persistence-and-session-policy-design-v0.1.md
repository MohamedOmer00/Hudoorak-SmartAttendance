# HUD-BE-04.41 — User, Session and Membership Persistence Contract

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 / RG-05 / RG-07 |
| Version | 0.1 |
| Status | LOGICAL IDENTITY BOUNDARY ACCEPTED AS DESIGN BASELINE; PHYSICAL SCHEMA AND SECURITY POLICY REMAIN PROPOSALS; NOT APPROVED FOR DDL OR RUNTIME |
| Parent | PR #14 — Membership Resolver & FastAPI request-context boundary |
| Branch | `feature/hudoorak-user-session-membership-schema-design` |
| Database target | PostgreSQL 18.x pilot |
| Related baselines | HUD-SRS-001 v1.0; HUD-BE-03.1..03.5; HUD-BE-04.8..04.21; HUD-BE-04.30; HUD-BE-04.33; HUD-BE-04.40 |
| Explicit exclusions | No ORM models, Alembic migration, database changes, GRANT/REVOKE, RLS, session middleware, cookie implementation, live route, role grants or production credentials |

## 1. Executive recommendation

**Owner decision (2026-12-15): accept the logical User / Session / Membership boundary and the security invariants below as Hudoorak's design baseline.** This acceptance is deliberately limited to logical responsibilities and trust boundaries. It does not approve physical DDL, SQLAlchemy persistence adapters, runtime activation, cookie/session configuration, platform permissions or unresolved Membership lifecycle rules.

Adopt the following as the logical persistence boundary for the identity foundation:

1. **User is global.** One Hudoorak account exists independently of any institution, Student record, Employee record, or Membership.
2. **Membership is scoped access relationship, not a role.** It belongs to exactly one User and one Organization, and is either Organization-scoped or exactly one Branch-scoped.
3. **Session is server-side and revocable.** The browser presents only a random opaque secret; the database stores only a verifier/digest. A Session is bound to one User and at most one selected tenant Membership at a time.
4. **The selected Membership is authoritative only after server-side revalidation.** No browser-supplied User, Organization, Branch, role, permission or context version is trusted as authority.
5. **Context Version is a monotonic compare-and-set version.** Each successful context change increments it exactly once; stale concurrent requests fail with HTTP 409.
6. **A tenant Membership cannot represent Platform scope.** Platform authorization requires a separate Platform principal/grant resolution path. A null Membership is not proof of Platform authority.
7. **New identity-owned primary keys use native PostgreSQL UUIDv4.** Existing Organization, Branch and Student integer primary keys remain unchanged.
8. **No effective RBAC model is frozen here.** Membership existence alone grants no permissions; AUTH-OPEN-12 remains open.

This is an accepted logical design baseline, not a physical schema or production security-policy approval. The proposed columns, PostgreSQL types, indexes and constraints below remain engineering proposals for Gate B review. No persistence implementation may begin until the required Security, Database and institutional decisions are recorded.

## 2. Existing project decisions preserved

The design preserves decisions already established in HUD-SRS-001 and HUD-BE-04:

- One global User account can have relationships with multiple institutions.
- Student and Employee are separate institution-domain records; neither is a User subtype.
- Student email may be absent. Staff and administrative onboarding requires verified email and phone under the accepted product baseline.
- Staff onboarding remains invitation-only. Student admission claim/self-registration continues through its separately approved process.
- Existing Organization, Branch and Student integer primary keys are not re-keyed.
- UUIDv4 is the approved direction for new identity-owned entity IDs; legacy public-reference mapping remains partly open under AUTH-OPEN-13.
- Membership scope is exactly ORGANIZATION or BRANCH. A Branch Membership cannot widen to Organization scope.
- A User may never combine permissions from multiple Memberships simply because they belong to the same User or Organization.
- Platform scope is explicit and contains no tenant identifiers. It is not represented by an ordinary tenant Membership.
- Role labels are descriptive only until the permission catalogue and role mapping are approved.
- The application remains a Modular Monolith: FastAPI + SQLAlchemy + PostgreSQL, with the identity module separated logically.

The proposal does not reopen or weaken any accepted product requirement.

## 3. Logical relationship model

```mermaid
erDiagram
    USER ||--o{ USER_CONTACT : owns
    USER ||--o{ MEMBERSHIP : has
    USER ||--o{ SESSION : authenticates
    ORGANIZATION ||--o{ MEMBERSHIP : scopes
    BRANCH o|--o{ MEMBERSHIP : optionally_scopes
    MEMBERSHIP o|--o{ SESSION : selected_by
    USER ||--o{ STUDENT_IDENTITY_LINK : linked_through
    STUDENT ||--o{ STUDENT_IDENTITY_LINK : linked_through
    USER ||--o{ EMPLOYEE : represented_by
    ORGANIZATION ||--o{ EMPLOYEE : employs
```

**Relationship rules:**

- User → Membership: one-to-many.
- User → Session: one-to-many; concurrent session limits are still a Security/Product decision.
- User → UserContact: one-to-many; contact normalization and release rules remain AUTH-OPEN-07.
- Membership → Session: zero-to-many because a User may have multiple browser/device sessions, each independently bound to one selected Membership or no tenant context.
- A Session's selected Membership must belong to the same User. This is enforced both in the resolver and by a composite database foreign key.
- A Student academic row is not a login identity. The StudentIdentityLink proposal remains separate and must use approved admission/ownership evidence.
- Employee records are institution-scoped and do not independently grant access.
- No RoleAssignment or PermissionGrant table is made operational by this design.

## 4. Proposed physical model

All new tables below belong in the `identity` schema. The exact schema owner and grants must follow the separately reviewed PostgreSQL security plan. All foreign keys use restrictive delete behavior; identity history must not disappear through cascading deletion.

### 4.1 `identity.users` — global account

| Column | Proposed PostgreSQL type | Rules |
|---|---|---|
| `user_id` | UUID | Primary key; UUIDv4 generated server-side |
| `account_state` | VARCHAR(16) | CHECK: PENDING, ACTIVE, SUSPENDED, DISABLED |
| `credential_version` | BIGINT | NOT NULL, default 1, must be positive |
| `created_at` | TIMESTAMPTZ | NOT NULL, server/database time |
| `updated_at` | TIMESTAMPTZ | NOT NULL, server/database time |
| `suspended_at` | TIMESTAMPTZ NULL | Set only by approved account-state transition |
| `disabled_at` | TIMESTAMPTZ NULL | Set only by approved account-state transition |

**Rules**

- No Organization ID, Branch ID, Student number, Employee number, role or permission is stored on User.
- No raw password, session secret, recovery secret or MFA secret is stored on this table.
- `credential_version` is a security epoch. Password change/recovery or another approved global credential reset increments it atomically. A Session whose snapshot differs is invalid.
- `account_state` is global. SUSPENDED or DISABLED blocks new authentication and invalidates all existing Sessions.
- The final transition matrix, reactivation authority and account-deletion/retention policy still require Product, Security and Privacy review.
- User hard-delete is not an ordinary account lifecycle action; preserve audit and domain history according to the approved retention schedule.

Password credential material belongs in a separate authentication-credential relation when AUTH-OPEN-06 is approved. Argon2id is the accepted algorithm family, but parameter values, benchmark results, rehash policy and storage format are not frozen by this document.

### 4.2 `identity.user_contacts` — sign-in and recovery identifiers

| Column | Proposed PostgreSQL type | Rules |
|---|---|---|
| `contact_id` | UUID | Primary key; UUIDv4 |
| `user_id` | UUID | NOT NULL FK to users |
| `channel` | VARCHAR(8) | PHONE or EMAIL |
| `display_value` | TEXT | User-facing value; sensitive |
| `canonical_value` | TEXT | Canonical lookup value; sensitive |
| `verification_state` | VARCHAR(12) | PENDING, VERIFIED, REJECTED |
| `verified_at` | TIMESTAMPTZ NULL | Set only after successful proof |
| `is_primary` | BOOLEAN | At most one primary verified contact per channel and User |
| `created_at` | TIMESTAMPTZ | NOT NULL |
| `retired_at` | TIMESTAMPTZ NULL | Retired contacts remain historical records |

**Rules**

- Only VERIFIED and non-retired values may be used for sign-in or recovery.
- A canonical verified phone/email must have one global owner. Institution-specific duplicates are not allowed for the same global contact.
- Do not merge Users because contact strings match; only verified ownership plus the approved linking process can establish a relationship.
- Pending values may collide. The verification transaction must claim the canonical value under a database uniqueness constraint so concurrent verifications cannot produce two owners.
- At most one primary verified phone and one primary verified email per User.
- Raw contact values must not appear in audit metadata or operational logs.
- Normalization, case handling, contact release, recycled phone numbers and collision recovery remain AUTH-OPEN-07 and AUTH-OPEN-15. The partial unique indexes below are therefore conditional design intent, not approved DDL.

Conditional indexes for review:

```sql
-- Design sketch only; do not execute.
CREATE UNIQUE INDEX uq_user_contacts_verified_value
ON identity.user_contacts (channel, canonical_value)
WHERE verification_state = 'VERIFIED' AND retired_at IS NULL;

CREATE UNIQUE INDEX uq_user_contacts_primary_channel
ON identity.user_contacts (user_id, channel)
WHERE is_primary = TRUE
  AND verification_state = 'VERIFIED'
  AND retired_at IS NULL;
```

### 4.3 `identity.memberships` — institutional relationship and scope

| Column | Proposed PostgreSQL type | Rules |
|---|---|---|
| `membership_id` | UUID | Primary key; UUIDv4 |
| `user_id` | UUID | NOT NULL FK to users |
| `organization_id` | INTEGER | NOT NULL FK to existing Organization |
| `scope_type` | VARCHAR(16) | ORGANIZATION or BRANCH |
| `branch_id` | INTEGER NULL | NULL only for ORGANIZATION scope |
| `membership_state` | VARCHAR(12) | PENDING, ACTIVE, SUSPENDED, ENDED |
| `created_at` | TIMESTAMPTZ | NOT NULL |
| `updated_at` | TIMESTAMPTZ | NOT NULL |
| `ended_at` | TIMESTAMPTZ NULL | Required only for ENDED state |

**Hard invariants**

1. ORGANIZATION scope requires `branch_id IS NULL`.
2. BRANCH scope requires `branch_id IS NOT NULL`.
3. `(organization_id, branch_id)` must reference the existing Branch composite key `(organization_id, id)`; a Branch from another Organization is impossible.
4. Membership is owned by exactly one User and cannot be transferred by changing `user_id`.
5. ENDED requires `ended_at IS NOT NULL`; non-ended states require `ended_at IS NULL`.
6. PENDING and SUSPENDED memberships do not authorize protected tenant actions.
7. A suspended-but-not-ended relationship remains current for uniqueness purposes.
8. A change from Branch scope to Organization scope is a separate relationship; it is never an in-place scope widening.
9. Membership presence does not grant a permission or create a role.
10. No hard-delete or membership-removal endpoint is authorized here. IF-MEM-002 remains unapproved.

To support the Session composite foreign key, add a candidate uniqueness constraint `UNIQUE (user_id, membership_id)`, even though `membership_id` is independently the primary key.

**Conditional current-row uniqueness**

The previously reviewed HUD-BE-04.16 proposal recommends:
- at most one current Organization Membership per User/Organization;
- at most one current Branch Membership per User/Organization/Branch;
- a User may have multiple Branch memberships and an Organization Membership in the same Organization only if the institution approves coexistence.

Candidate indexes:

```sql
-- Design sketch only; coexistence policy must be approved first.
CREATE UNIQUE INDEX uq_memberships_current_organization
ON identity.memberships (user_id, organization_id)
WHERE scope_type = 'ORGANIZATION' AND ended_at IS NULL;

CREATE UNIQUE INDEX uq_memberships_current_branch
ON identity.memberships (user_id, organization_id, branch_id)
WHERE scope_type = 'BRANCH' AND ended_at IS NULL;
```

Do not freeze or create these indexes until the institution confirms its staff appointment/delegation model and the membership lifecycle semantics.

### 4.4 `identity.sessions` — revocable server-side browser sessions

| Column | Proposed PostgreSQL type | Rules |
|---|---|---|
| `session_id` | UUID | Primary key; internal identifier only, never the cookie secret |
| `user_id` | UUID | NOT NULL FK to users |
| `session_secret_digest` | BYTEA | NOT NULL, unique, exactly 32 bytes for SHA-256 of a 256-bit random secret |
| `csrf_token_digest` | BYTEA | NOT NULL, exactly 32 bytes for the session-bound CSRF token verifier |
| `credential_version` | BIGINT | User credential_version snapshot at issue time |
| `selected_context_kind` | VARCHAR(24) | NONE, TENANT_MEMBERSHIP, PLATFORM |
| `selected_membership_id` | UUID NULL | Set only for TENANT_MEMBERSHIP |
| `context_version` | BIGINT | NOT NULL, default 0, non-negative and monotonic |
| `session_policy_version` | VARCHAR(32) | Identifies the server-side timeout/security policy applied at issue |
| `issued_at` | TIMESTAMPTZ | NOT NULL, server/database time |
| `last_activity_at` | TIMESTAMPTZ | NOT NULL; qualifying activity only |
| `idle_expires_at` | TIMESTAMPTZ | NOT NULL; server enforced |
| `absolute_expires_at` | TIMESTAMPTZ | NOT NULL; server enforced and immutable except successful reauthentication |
| `last_reauthenticated_at` | TIMESTAMPTZ NULL | Set after successful reauthentication |
| `last_secret_rotated_at` | TIMESTAMPTZ | NOT NULL |
| `secret_version` | BIGINT | NOT NULL, default 1, incremented on secret rotation |
| `revoked_at` | TIMESTAMPTZ NULL | NULL means not explicitly revoked |
| `revocation_reason` | VARCHAR(32) NULL | Controlled non-secret reason code |
| `created_at` | TIMESTAMPTZ | NOT NULL |
| `updated_at` | TIMESTAMPTZ | NOT NULL |

**Critical relational constraint**

A Session must not be able to select another User's Membership, even if an application query is accidentally weakened. The design therefore requires:

```sql
-- Design sketch only; requires the referenced unique key on memberships.
FOREIGN KEY (user_id, selected_membership_id)
REFERENCES identity.memberships (user_id, membership_id)
ON DELETE RESTRICT;
```

A CHECK constraint must enforce the context shape:

- NONE → `selected_membership_id IS NULL`;
- TENANT_MEMBERSHIP → `selected_membership_id IS NOT NULL`;
- PLATFORM → `selected_membership_id IS NULL`.

PLATFORM in this field only identifies the requested principal path. It does not establish platform authority. The platform request dependency must resolve a separately approved Platform access grant/principal and construct a Platform subject with no Organization or Branch identifiers. This document does not define Platform grants because AUTH-OPEN-12 remains open. The tenant Membership resolver must reject PLATFORM context rather than interpreting a missing Membership as permission.

Additional checks:

- `context_version >= 0`;
- `secret_version > 0`;
- `credential_version > 0`;
- `issued_at < absolute_expires_at`;
- `idle_expires_at <= absolute_expires_at`;
- a revoked Session has `revoked_at` and an approved reason code;
- a digest is unique and cannot be reused by another Session.

Candidate indexes:

```sql
-- Design sketch only; not approved DDL.
CREATE UNIQUE INDEX uq_sessions_secret_digest
ON identity.sessions (session_secret_digest);

CREATE INDEX ix_sessions_user_issued
ON identity.sessions (user_id, issued_at DESC);

CREATE INDEX ix_sessions_active_membership
ON identity.sessions (selected_membership_id)
WHERE selected_membership_id IS NOT NULL AND revoked_at IS NULL;
```

The active-state predicate used by the authenticator is:

```text
revoked_at IS NULL
AND idle_expires_at > authoritative_now
AND absolute_expires_at > authoritative_now
AND session.credential_version = user.credential_version
AND user.account_state = ACTIVE
```

A Membership-bound request additionally requires:
- `selected_context_kind = TENANT_MEMBERSHIP`;
- the selected Membership belongs to the authenticated User;
- Membership state is ACTIVE and `ended_at IS NULL`;
- Organization is usable;
- Branch belongs to the same Organization and is usable;
- authorization is independently granted for the requested action and resource.

### 4.5 Platform principal boundary

Platform administrators are not represented as an Organization-wide Membership with null tenant IDs. The following boundary is mandatory:

- A Platform subject is a separate principal kind.
- Platform scope has no Organization ID, Branch ID or tenant Membership ID.
- A tenant Membership cannot be promoted to Platform scope.
- A Session with `selected_context_kind = PLATFORM` must pass a separate Platform grant/policy resolver.
- The Platform grant model, permission catalogue, approval path and access audit rules remain AUTH-OPEN-12 design work.
- Until that design is approved, Platform-protected operations remain unavailable/fail closed.

This preserves the explicit ScopeKind distinction already introduced in the test-only domain contracts.

## 5. Session credential and browser policy

### 5.1 Opaque secret and storage

Recommendation:

- Generate a cryptographically random secret with at least 256 bits of entropy using a cryptographically secure random generator.
- The cookie carries the raw secret; the database stores only SHA-256(secret) as a 32-byte digest.
- Do not use Session UUID, User UUID, Membership UUID, student number or any public resource identifier as the secret.
- Never log, serialize, expose through JavaScript, place in a URL or include in audit metadata the raw secret, digest, CSRF token or password.
- The digest is a verifier, not a bearer credential; possession of a database digest must not authenticate a browser request.
- Session verification and expiry are performed server-side on every protected request; process-local authorization caches are not an approved source of truth.

The proposed digest choice assumes a uniformly random 256-bit token. It is not a password hash. If Security chooses a keyed verifier or managed key version instead, that choice must be documented and tested before the physical type is frozen.

### 5.2 Candidate cookie and CSRF policy

For the accepted same-origin React + FastAPI deployment behind Nginx, preserve the recommendation in HUD-BE-04.20:

- candidate cookie name `__Host-hudoorak_session`;
- Secure, HttpOnly, Path=/;
- omit Domain (host-only);
- candidate SameSite=Lax;
- cookie expiry no later than server-side absolute expiry;
- synchronizer CSRF token bound to the server-side Session, carried in `X-CSRF-Token`, returned only through an approved same-origin authenticated response/bootstrap and held by the SPA in memory;
- exact Origin/Referer validation for browser mutations;
- trust forwarded headers only from the approved Nginx proxy; reject direct public access to FastAPI.

These are recommendations, not deployed settings. Cookie name/flags, trusted origins, login-CSRF defense, CSRF bootstrap/rotation response fields, TLS/HSTS and Nginx address ranges remain AUTH-OPEN-14.

No bearer-token or localStorage fallback is permitted as an undocumented substitute.

## 6. Session lifetime, renewal and revocation policy

### 6.1 Proposed pilot starting values

These values are consistent with HUD-BE-04.19 but remain unapproved:

| Server-side session class | Idle timeout | Absolute timeout |
|---|---:|---:|
| Student / general self-service | 30 minutes | 12 hours |
| Doctor / supervisor / other institutional staff | 15 minutes | 8 hours |
| Institution or Platform manager | 15 minutes | 8 hours |

The server chooses the most restrictive applicable class; the browser cannot choose or extend it. The final mapping from User/Membership/role to session class depends on the approved role model. Until then, a privileged role must never receive a weaker session profile by default.

Rules:

- Both timeouts are enforced server-side using one authoritative time source.
- Qualifying authenticated user activity resets idle expiry only; it never extends absolute expiry.
- Health checks, background polling and silent refresh traffic do not count as user activity.
- Successful reauthentication resets both idle and absolute timers, subject to the approved assurance/MFA policy.
- A warning before expiry may improve usability but cannot extend the server-side session.
- No “remember me” extension is enabled for the pilot.
- Proposed secret-renewal interval: 60 minutes; it is not an absolute timeout and must not extend absolute expiry.
- The session policy version is stored so that timeout behavior can be reproduced and reviewed.

NIST SP 800-63B-4 requires periodic reauthentication and server termination at applicable inactivity/overall timeout limits; the recommended limits vary by assurance level and use case. Hudoorak has not been assigned an NIST AAL, so these candidate values do not claim NIST conformance. OWASP likewise requires server-side expiry and recommends both idle and absolute timeout controls. See References.

### 6.2 Rotation

Rotate the session secret after:
- successful primary authentication and required MFA completion;
- successful membership-context selection;
- privilege elevation or step-up where policy requires it;
- authenticated password change;
- another approved reauthentication boundary.

The old digest becomes invalid atomically when the new digest is committed. The CSRF verifier rotates at the same time. Secret rotation must not extend the current absolute expiry except after successful reauthentication.

The 60-minute periodic renewal and the browser acknowledgement/retry behavior need Security and implementation review. If a response containing a new cookie is lost after commit, the old secret is already invalid; the safe recovery is a fresh sign-in rather than a grace window that permits replay. The exact UX and cross-tab handling must be tested before rollout.

### 6.3 Revocation matrix

| Event | Recommended server-side effect |
|---|---|
| User logs out | Revoke current Session and clear browser cookie |
| User revokes one other Session | Revoke only that User-owned Session |
| User revokes other sessions | Revoke all other Sessions; current Session is rotated |
| User account is suspended/disabled | Invalidate all Sessions for the User |
| Membership is suspended or ended | Invalidate Sessions selected to that Membership; recheck Membership state on every tenant request |
| Password change succeeds | Increment User credential_version; revoke all other Sessions; rotate current Session |
| Password recovery succeeds | Increment credential_version; revoke all Sessions; require a fresh sign-in |
| Permission/role is removed or reduced | Re-evaluate authorization from current approved grants; never rely on a stale permission snapshot |
| MFA factor is compromised/reset | Apply the separately approved MFA session invalidation and reauthentication policy |
| Session expiry occurs | Reject the next protected request regardless of cookie/browser state |

Session revocation is a server-side database state change, not merely cookie deletion. Session/Membership revocation writes and mandatory audit records must be transactionally consistent. Global User/session audit events must use the approved platform audit scope; never fabricate an Organization to satisfy an audit schema.

### 6.4 Concurrent sessions and revocation freshness

- No arbitrary maximum number of concurrent sessions is invented here; AUTH-OPEN-01/Product must decide whether to limit them.
- Each device/browser has a separate Session record and secret.
- The authenticator must consult authoritative persistence on every protected request or use a separately approved consistency mechanism with a measured maximum stale window. No process-local cache may silently preserve revoked Sessions.
- Context switches use row locking and compare-and-set on `context_version`.
- A request already in flight when another transaction revokes the Session may have read prior state. Sensitive write operations must re-check the session/subject validity before commit or serialize the relevant rows so revocation cannot be bypassed by a stale transaction.
- No session may be resurrected by a concurrent refresh, rotation, context switch or logout.

The exact service-level stale-access guarantee and maximum permitted in-flight overlap remain Security acceptance criteria under AUTH-OPEN-01.

## 7. Transaction and request-context contracts

All Session, User and Membership reads used to build a protected request subject must run through the same active SQLAlchemy UnitOfWork/Connection that will receive transaction-local tenant context. No resolver may open its own Engine connection.

### 7.0 Pre-tenant identity bootstrap — unresolved security gate

The Session digest lookup and the first User/Membership validation happen **before** a tenant context can safely be bound. Therefore, ordinary tenant RLS predicates that depend on `app.user_id`, `app.organization_id` or `app.branch_id` cannot be assumed available to authenticate the very request that would set them.

Required boundary:

- Bootstrap reads must use the same active UnitOfWork connection, but a distinct, narrowly reviewed pre-tenant access path.
- Do not solve this by granting unrestricted SELECT over all session, user, contact or membership rows to the application role.
- Do not use a client-supplied or caller-settable custom GUC as proof of User or Membership ownership.
- Do not use the database owner, superuser, migrator or table-owner connection for application authentication tests.
- The exact mechanism (for example, a narrowly scoped database function with a dedicated NOLOGIN owner and fixed safe search_path, or another formally reviewed bootstrap privilege boundary) remains undecided. A SECURITY DEFINER function is not approved by this document and must not be added without a separate threat review.
- The chosen mechanism must return only the minimum authoritative fields needed to validate the Session and selected Membership, remain inside the request's UnitOfWork transaction, and be tested using direct `hudoorak_app` LOGIN.
- Once trusted identity and selected tenant context are resolved, the application may bind transaction-local context and proceed to tenant-scoped operations.

This is a material dependency, not a minor implementation detail. Persistent adapters and future RLS policy design remain blocked until Security/Database review approves this pre-tenant bootstrap boundary and proves that it does not create a broad identity-data read path.

### 7.1 Normal protected tenant request

1. Extract the opaque credential from the approved HTTP cookie.
2. Hash/verify it and load the Session from the active UnitOfWork.
3. Load the referenced User from the same transaction.
4. Reject revoked/expired Session, mismatched credential_version or ineligible User.
5. Require `selected_context_kind = TENANT_MEMBERSHIP`.
6. Load the single selected Membership by both `membership_id` and `user_id`; validate ACTIVE state, `ended_at IS NULL`, Organization and exact Branch relationship.
7. Build an immutable AuthorizationSubject from this trusted data.
8. Bind the subject to the same UnitOfWork and establish transaction-local context after the transaction begins.
9. Resolve the operation's permission separately from the selected Membership's approved assignments.
10. Execute business work and required audit writes in that transaction; commit only if every mandatory invariant still holds.

A missing or invalid credential returns 401. An authenticated User with no usable selected Membership receives the contract-appropriate 403/409 response. A foreign Membership is not disclosed and returns the approved non-enumerating error. Missing runtime/provider remains 503 and fail closed.

### 7.2 Membership context selection

The existing operation `selectMyMembershipContext` remains the interface; this design adds no IF ID or operationId.

Proposed transaction:

1. Validate cookie session and CSRF token.
2. Lock the Session row (`SELECT … FOR UPDATE`) within the active UnitOfWork.
3. Compare the caller's expected context version with the persisted `context_version`. The expected value is only an optimistic concurrency precondition, never authorization data.
4. Reload the requested Membership by `membership_id` + authenticated `user_id`; validate state and tenant relationships.
5. Reject if context version is stale; return 409 without changing state.
6. Update `selected_context_kind`, `selected_membership_id`, increment `context_version` exactly once, rotate session-secret digest and CSRF digest, and update rotation timestamps.
7. Write the required audit record and commit atomically.
8. Return the new cookie and CSRF value only after successful commit.

Preferred HTTP concurrency representation is an `If-Match` precondition carrying the last server-issued context version. The existing OpenAPI contract must be inspected and amended if it does not already define this precondition; this proposal does not silently change its schema. The client value is never trusted to identify a User, Membership or tenant.

The exact successful-response/failed-response behavior after cookie rotation, including multiple open tabs, must be covered by browser tests before production activation.

### 7.3 Membership state change

Suspending/ending a Membership must:
- update the Membership state and `ended_at` consistently;
- revoke all Sessions whose selected Membership is that Membership;
- write the corresponding audit event;
- commit all mandatory changes atomically.

Any operation changing Membership scope is a new relationship, not an in-place widening. This design does not create the unapproved membership-removal API.

### 7.4 Password change and recovery

- Authenticated password change: lock the User security row, update the credential verifier under the approved Argon2id policy, increment `credential_version`, revoke all other Sessions, rotate the current Session and its CSRF verifier, write audit, commit atomically.
- Password recovery: consume the one-time recovery proof, update the password verifier, increment `credential_version`, revoke all Sessions and require fresh sign-in; write mandatory audit in the same transaction.
- Notification delivery uses an outbox and occurs after commit. Notification failure does not roll back a successful password reset.
- Exact current-session retention, recovery proof, MFA and notification policy remains AUTH-OPEN-16 / 03 / 04 / 15.

## 8. Audit, privacy, retention and database security

- Session creation, rotation, revocation, membership context selection, Membership state changes and credential-version changes require auditable events under the approved audit policy.
- Audit metadata must exclude raw session secrets, secret digests, CSRF values, passwords, password hashes, recovery proofs and raw contact values.
- Do not invent an Organization scope for global User/session events. AUD-ERD-01 and its Security/Audit review must approve the platform-scope write and read boundary.
- Expired/revoked Session records are not hard-deleted by an ad hoc cleanup job. Their retention period and purge authority must follow the approved legal/retention schedule.
- No RLS policy, role membership, GRANT/REVOKE, SECURITY DEFINER function or database ownership change is included.
- PostgreSQL custom GUC tenant values remain caller-settable by the shared runtime credential unless a separate trusted design proves otherwise. This schema proposal does not claim GUCs are an unforgeable security boundary.
- The `hudoorak_dev` and `hudoorak_migration_test` databases remain untouched by this design increment.

## 9. API, UI and requirement traceability

Existing operations only; no new operation is created:

| Existing operation/action | Data involved | Existing UI surface | Gate |
|---|---|---|---|
| `createAuthenticationSession` | User, contact lookup, new Session, timeout policy | HUD-03.6 sign-in | AUTH-OPEN-01/04/05/06/07/14 |
| `listMySessions` | Sessions owned by authenticated User | HUD-03.16 active sessions | AUTH-OPEN-01 |
| `revokeMySession` | One User-owned Session | HUD-03.16 active sessions | AUTH-OPEN-01 |
| `revokeOtherMySessions` | Other User-owned Sessions | HUD-03.16 active sessions | AUTH-OPEN-01/16 |
| `selectMyMembershipContext` | Session, User-owned Membership, context_version | HUD-03.6 context selection | AUTH-OPEN-01/12/14 |
| Membership administration/read | Membership, Organization, Branch, lifecycle state | HUD-03.17 | AUTH-OPEN-09/12 and institution lifecycle review |
| Platform administration | Separate Platform principal/grant; never tenant Membership | Platform Admin workspace | AUTH-OPEN-12 |

The selected Membership must be visible to the user as the current working context, but its role labels must not be presented as a security guarantee. UI state does not authorize server actions.

For the delivery gate, each UI action continues to require:
- an existing approved operation or an explicit gap record;
- authorization and scope requirements;
- unit/integration/negative tests;
- denied/error/expired/stale-session states;
- Arabic RTL and English LTR behavior;
- mobile/tablet/desktop verification where required.

No Figma file was changed by this document.

## 10. Executable test obligations (not yet implemented)

The following proposal-local acceptance cases are required before persistent adapters can be considered ready:

| Test | Given / When | Expected result |
|---|---|---|
| USM-T01 | Create a User | UUIDv4 ID is generated server-side; no tenant or role fields are embedded in User |
| USM-T02 | User is not ACTIVE | Authentication and protected requests fail closed |
| USM-T03 | Two Users verify the same canonical contact concurrently | Exactly one verified owner is committed |
| USM-T04 | Membership is ORGANIZATION scoped | branch_id is NULL |
| USM-T05 | Membership is BRANCH scoped | branch_id is NOT NULL and composite FK proves same Organization |
| USM-T06 | Membership is ENDED | ended_at is required and history remains preserved |
| USM-T07 | Membership is SUSPENDED | It cannot authorize; it remains current until formally ended |
| USM-T08 | Session selects another User's Membership | Composite FK and resolver reject it |
| USM-T09 | Branch Membership targets Organization-level or sibling Branch resource | Scope widening is denied |
| USM-T10 | User has grants in two Memberships | Authorization uses exactly the selected Membership; no union |
| USM-T11 | Tenant resolver receives PLATFORM context | It rejects; Platform resolver is separate |
| USM-T12 | Session secret is issued | At least 256 random bits; raw secret is not stored or logged |
| USM-T13 | Session table is inspected | Only the 32-byte token digest exists, not the raw secret |
| USM-T14 | Session secret is unknown/revoked | Authentication fails without exposing whether a User exists |
| USM-T15 | Idle timeout has expired | Protected request is rejected server-side |
| USM-T16 | Absolute timeout expires despite activity | Session is rejected |
| USM-T17 | Only health polling/background requests occur | Idle timeout is not extended indefinitely |
| USM-T18 | Qualifying user activity occurs | Idle expiry is extended but never beyond absolute expiry |
| USM-T19 | Successful reauthentication occurs | Both timeout clocks reset under the approved policy |
| USM-T20 | Session rotates | New secret works; old secret and old CSRF value fail |
| USM-T21 | Cookie is absent/incorrectly configured | No authenticated session is established |
| USM-T22 | Cookie-authenticated mutation omits or replays CSRF token | Request is rejected |
| USM-T23 | Browser sends forged identity/tenant headers | Headers are ignored as authority |
| USM-T24 | Membership selection uses current context_version | Version increments once and context is bound in the same transaction |
| USM-T25 | Two tabs send the same expected version concurrently | Exactly one context update succeeds; the other receives 409 |
| USM-T26 | Context-selection transaction rolls back | Prior context/version/digest remain consistent; no half-rotated state |
| USM-T27 | User logs out | Server-side Session is revoked; cookie deletion alone is insufficient |
| USM-T28 | User revokes another User's session | No effect and no session-existence disclosure |
| USM-T29 | User account is suspended | All its Sessions become unusable |
| USM-T30 | Selected Membership is suspended/ended | Every Session bound to it becomes unusable |
| USM-T31 | User credential_version increments | Sessions with older snapshots are rejected |
| USM-T32 | Password change succeeds | Other Sessions are revoked; current Session rotates atomically |
| USM-T33 | Password recovery succeeds | All Sessions are revoked and fresh sign-in is required |
| USM-T34 | Permission assignment changes | Next protected request uses current approved authorization state, not a stale cache |
| USM-T35 | Mandatory audit write fails during security-state mutation | Transaction rolls back the related state change |
| USM-T36 | Database transaction commits/rolls back through a pooled connection | No tenant context leaks to the next request |
| USM-T37 | Revocation races with context selection/rotation | No revoked secret is resurrected and stale compare-and-set fails |
| USM-T38 | Session list is requested | Only Sessions owned by the authenticated User are disclosed |
| USM-T39 | Audit/log metadata is inspected | No password, token, digest, CSRF or raw contact is present |
| USM-T40 | Session record expires | Retention/purge follows an approved schedule; no opportunistic hard-delete |
| USM-T41 | Membership coexistence indexes are applied | They match the explicitly approved Organization/Branch coexistence policy |
| USM-T42 | A User has Student and Employee records in one Organization | Both remain separate domain records linked to the same global User |
| USM-T43 | Platform principal is resolved | It carries no Organization/Branch/Membership identifiers and requires a separate approved grant |
| USM-T44 | API resolver or database adapter is unavailable | Protected operation fails closed; no fake or client-supplied fallback is used |
| USM-T45 | Pre-tenant Session/User/Membership bootstrap runs as direct hudoorak_app LOGIN | The approved narrow access boundary returns only required authoritative fields; no table-owner/superuser path is used |
| USM-T46 | A request attempts to authenticate using a client-set GUC or broad identity-table read | The resolver does not treat the GUC as identity proof; broad identity-data access is denied or separately security-approved |

These 46 cases are design obligations only. They have not been executed and do not replace canonical SRS acceptance IDs or the existing 44 TCTX contracts.

## 11. Decision and approval register

| Item | Current status | Required action before implementation |
|---|---|---|
| Global User separate from Student/Employee/Membership | Accepted product direction | Preserve |
| UUIDv4 for new identity IDs | Previously owner-approved direction | Preserve; public references for legacy rows remain AUTH-OPEN-13 |
| Logical User / Session / Membership responsibilities and relationships | ACCEPTED DESIGN BASELINE by owner on 2026-12-15 | Preserve; do not reinterpret as DDL approval |
| Proposed physical columns, PostgreSQL types, indexes and constraints | Engineering proposal only | Backend/Database review at Gate B |
| Organization/Branch membership coexistence and multiple-branch uniqueness | Open in HUD-BE-04.16 | Institution operations + Product decision |
| Membership state transitions, suspension/ending/reactivation and removal authority | OPEN — explicitly excluded from logical-baseline acceptance | Institution + Product decision; IF-MEM-002 remains unapproved |
| Session idle/absolute profile and 60-minute secret renewal | AUTH-OPEN-01 OPEN — explicitly excluded from logical-baseline acceptance | Security + Product owner acceptance and pilot usability review |
| Immediate revocation and maximum stale-access window | AUTH-OPEN-01 open | Security decision plus concurrency/integration evidence |
| Cookie name, flags, CSRF bootstrap, Origin and proxy trust | AUTH-OPEN-14 OPEN — explicitly excluded from logical-baseline acceptance | Security + Deployment approval |
| Pre-tenant bootstrap access path and least-privilege proof | Newly identified critical blocker | Security + Database review; direct hudoorak_app PostgreSQL tests |
| MFA/session assurance fields and step-up rules | AUTH-OPEN-02/03 open | Security decision; no NIST AAL is claimed |
| Password hash parameters and credential storage | AUTH-OPEN-06 open | Security benchmark on target pilot host |
| Contact normalization and uniqueness | AUTH-OPEN-07 open | Product/Security/Privacy acceptance |
| Role, permission, Platform grant and delegation schema | AUTH-OPEN-12 OPEN — Platform authorization explicitly excluded from logical-baseline acceptance | Security/Product/Institution approval; no effective RBAC |
| Global audit scope/reads and security event retention | AUD-ERD-01 / AUD-ERD-02 review open | Security/Audit and Legal/Privacy approval |
| Legacy Organization/Branch public references | AUTH-OPEN-13 partially open | Preserve integer PKs; approve additive mapping before exposure |
| Browser cross-tab and lost-cookie response behavior during rotation | Open design detail | Browser integration tests and Security review |

## 12. Implementation gates and explicit non-actions

**Gate A — logical baseline:** CLOSED for the User / Session / Membership responsibilities, relationships and security invariants accepted by the owner on 2026-12-15. The physical schema, session lifetime, cookie/CSRF policy, Platform grants and Membership lifecycle decisions remain open and are not covered by this closure.

**Gate B — physical schema and bootstrap security review:** OPEN. Review all keys, constraints, indexes, deletion behavior, legacy integer FKs, pre-tenant bootstrap privilege boundary, migration order and downgrade/forward-recovery approach on a disposable PostgreSQL 18 database. Resolve relevant authority decisions first.

**Gate C — ORM and adapter implementation:** only after Gate A/B and relevant AUTH-OPEN decisions, implement SQLAlchemy models and repositories. Use the same active UnitOfWork for Session authentication, Membership revalidation, subject construction and tenant-context binding.

**Gate D — PostgreSQL/API integration tests:** direct `hudoorak_app` LOGIN for application reads/writes; separate admin connection only for disposable fixture setup/cleanup. Prove ownership, state, composite FKs, CAS, concurrent requests, revocation and API error mapping against PostgreSQL.

**Gate E — runtime security:** only after persistent adapters pass, review cookie/CSRF/proxy policy, role grants, audit permissions and tenant isolation. RLS/GRANT changes remain a later separately authorized task.

This PR increment performs none of Gates B–E. It adds no ORM code, database object, migration, privilege, RLS policy, secret, cookie middleware, API endpoint, OpenAPI operation, UI frame or live-data access. PR #14 remains unmerged; this proposal is a child review artifact only.

## 13. References

1. OWASP, *Session Management Cheat Sheet* — https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html (accessed 2026-12-15). The guidance requires server-side expiration controls and describes idle, absolute and renewal timeouts, plus session identifier renewal.
2. NIST, *SP 800-63B-4, Digital Identity Guidelines: Authentication and Authenticator Management*, July 2025 — https://pages.nist.gov/800-63-4/sp800-63b/session/ (accessed 2026-12-15). Section 5.2 describes overall and inactivity reauthentication timeouts, server termination at expiry, and resetting inactivity/overall timers after activity/reauthentication.
3. HUD-BE-04.8 — Identity Domain and Data Model Proposal.
4. HUD-BE-04.16 — Membership Scope and Uniqueness Proposal.
5. HUD-BE-04.19 — AUTH-OPEN-01 Session Lifetime, Renewal and Revocation Proposal.
6. HUD-BE-04.20 — AUTH-OPEN-14 Cookie, CSRF, Origin and Proxy Trust Proposal.
7. HUD-BE-04.21 — AUTH-OPEN-16 Password Change and Recovery Session Effects Proposal.
8. HUD-BE-04.30 — AUTH-OPEN-13 Legacy Public Reference Mapping Proposal.
9. HUD-BE-04.33 — AUTH-OPEN Decision Coverage and Closure Matrix.
10. HUD-BE-04.40 — Membership Resolver and FastAPI Request Context Boundary.

## 14. Review conclusion

**LOGICAL USER / SESSION / MEMBERSHIP BOUNDARY AND SECURITY INVARIANTS: ACCEPTED AS DESIGN BASELINE BY PROJECT OWNER ON 2026-12-15.**

**PHYSICAL SCHEMA, SESSION POLICY, COOKIE/CSRF POLICY, PLATFORM AUTHORIZATION AND MEMBERSHIP LIFECYCLE: NOT APPROVED; THEIR AUTH-OPEN / INSTITUTIONAL GATES REMAIN OPEN.**

The design is internally consistent with the approved Modular Monolith, the existing test-only domain/port contracts, the SQLAlchemy UnitOfWork boundary and the legacy Organization/Branch/Student schema.

It is not yet a final security policy or executable DDL. AUTH-OPEN-01, AUTH-OPEN-12, AUTH-OPEN-14 and the outstanding Membership lifecycle/scope decisions remain open. Do not implement persistence adapters, activate routes or alter PostgreSQL privileges merely because this proposal is documented.
