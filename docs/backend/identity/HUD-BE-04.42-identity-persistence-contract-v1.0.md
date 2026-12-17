# HUD-BE-04.42 — Identity Persistence Contract v1.0

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 — Identity persistence |
| Version | 1.0 |
| Status | ACCEPTED DESIGN CONTRACT — CLARIFIED BY HUD-BE-04.45 ADR-001 |
| Accepted on | 2026-12-17 |
| Target branch | feature/hudoorak-identity-migration-candidate (isolated review only) |
| Supersedes | The uncommitted Identity Persistence Contract v1.0 review draft |
| Related decision | HUD-BE-04.41 — Global User and Multiple Memberships |
| Database target | PostgreSQL for production-grade identity constraints |
| Implementation boundary | This document defines the contract only; implementation is tracked in HUD-BE-04.43–04.45. No persistent migration, runtime grants, RLS, or authentication-route activation is authorized. |

## 1. Purpose and authority

Clarification: ADR `HUD-BE-04.45-ADR-001` resolves the assurance-context field and nullable `last_seen_at` alignment described below. See that ADR for the reason, invariants, and verification evidence.


This contract consolidates the accepted identity-domain and persistence-design decisions for the global User, Membership, Session, and Contact records. It is the design reference for subsequent ORM and migration work.

It does not itself create database objects or authorize implementation. Existing Organization and Branch identifiers remain INTEGER. Student and Employee remain separate domain records and are not converted into User records by this contract.

The accepted design must preserve the request-context boundary described in HUD-BE-04.39 and HUD-BE-04.40: authenticate a server-side session, reload the selected membership for that authenticated user, construct one authorization subject, and bind it to the same active Unit of Work used by the protected operation.

## 2. Accepted decisions

1. One person has one global Hudoorak User account. A User may have multiple independent Memberships.
2. The primary keys of `users`, `identity_sessions`, and `memberships` are UUID. Organization and Branch keep their existing INTEGER keys.
3. Composite foreign keys enforce Session-to-own-Membership and Membership-to-Branch-within-the-same-Organization relationships.
4. A User may have either one Organization-scoped Membership or one or more Branch-scoped Memberships within a given Organization; these scope modes must not coexist.
5. PostgreSQL Exclusion Constraint is the selected database enforcement approach for non-overlapping Membership scopes. Partial unique indexes alone are insufficient.
6. `active` and `suspended` Memberships occupy their scope. `ended` Memberships do not occupy a scope, but their history is retained.
7. A Session is independent per device, can select its own Membership context, and does not confer permissions by itself.
8. Session secrets are high-entropy random values of at least 256 bits. Only a SHA-256 digest is stored. The raw secret is never persisted or logged.
9. Sessions support concurrent devices, listing, individual revocation, global revocation, idle timeout, absolute timeout, and security-triggered rotation. Numeric timeout values remain policy configuration, not schema constants.
10. Web sessions use HTTPS and Secure, HttpOnly, SameSite cookies with CSRF protection. Native mobile clients use platform secure storage.
11. A User may have email, phone, or both. At least one verified contact is required before account activation; a pending account may exist before verification.
12. Email and phone are normalized before comparison. Only verified, currently held contacts are globally unique. Pending duplicate contact attempts may coexist until verification is atomically claimed.
13. User, Student, and Employee remain separate records. Their institutional identity links require a separate contract.
14. Membership does not itself grant permissions. RBAC and permission assignment remain separate.
15. Ending or suspending a Membership must not delete the User, Student, Employee, attendance history, or audit history.

## 3. Identifier and database conventions

- Use PostgreSQL native `uuid` for the three identity primary keys.
- UUID generation strategy/version and whether generation occurs in the application or database must be standardized in the implementation ADR before migration.
- Use `timestamptz` for persisted instants and UTC-aware application handling.
- Use explicit named constraints and indexes.
- Use restrictive foreign-key deletion behavior for identity ownership and institutional references unless a separately reviewed retention rule requires otherwise.
- Do not infer that the live database schema exactly matches current SQLAlchemy models. Reconcile the complete Alembic chain and actual target schema before migration.

## 4. Proposed logical schema

The following is the approved logical contract. SQL types and constraints are normative where specified; implementation details such as ORM naming and migration sequencing remain subject to the implementation gate.

### 4.1 `users`

| Column | Type | Null | Default / rule |
|---|---|---:|---|
| `id` | UUID | No | Primary key |
| `status` | VARCHAR(20) | No | `pending`; allowed: pending, active, suspended, closed |
| `password_hash` | TEXT | Yes | Password verifier only; never plaintext |
| `created_at` | TIMESTAMPTZ | No | Database current timestamp |
| `updated_at` | TIMESTAMPTZ | No | Updated on every accepted change |
| `activated_at` | TIMESTAMPTZ | Yes | Set when activation requirements are met |
| `closed_at` | TIMESTAMPTZ | Yes | Set when account is closed |

Constraints and rules:

- `id` is the UUID primary key.
- `status` has a named CHECK constraint for the accepted values.
- A User may be created in `pending` state without a verified contact.
- Transition to `active` requires at least one verified, non-retired contact. Enforce this in a transactionally safe application/domain service because a normal row CHECK cannot inspect another table.
- A suspended or closed User cannot authenticate. Closing a User revokes all active Sessions.
- Do not cascade-delete Membership, Contact, Student, Employee, attendance, or audit history when closing a User.
- Password algorithm, password policy, MFA, and passwordless authentication remain governed by the authentication design, not this persistence contract.

### 4.2 `memberships`

| Column | Type | Null | Default / rule |
|---|---|---:|---|
| `id` | UUID | No | Primary key |
| `user_id` | UUID | No | FK to users |
| `organization_id` | INTEGER | No | FK to organizations |
| `branch_id` | INTEGER | Yes | NULL means Organization-scoped |
| `status` | VARCHAR(20) | No | `active`; allowed: active, suspended, ended |
| `created_at` | TIMESTAMPTZ | No | Database current timestamp |
| `updated_at` | TIMESTAMPTZ | No | Updated on accepted change |
| `started_at` | TIMESTAMPTZ | No | Defaults to database current timestamp |
| `ended_at` | TIMESTAMPTZ | Yes | Required when status is ended |
| `suspended_at` | TIMESTAMPTZ | Yes | Lifecycle audit timestamp |
| `ended_reason` | VARCHAR(500) | Yes | Optional reason |

Required constraints:

- Primary key: `id`.
- Foreign key: `user_id REFERENCES users(id) ON DELETE RESTRICT`.
- Foreign key: `organization_id REFERENCES organizations(id) ON DELETE RESTRICT`.
- Composite foreign key: `(organization_id, branch_id) REFERENCES branches(organization_id, id) ON DELETE RESTRICT`. The separate Organization FK remains required because a NULL branch makes the composite FK non-checking under the chosen default MATCH SIMPLE semantics.
- Unique key `(user_id, id)` to serve as the referenced key for the Session composite FK. Although `id` is already unique, PostgreSQL requires a matching unique key for the composite reference.
- CHECK for the accepted status vocabulary and lifecycle timestamp consistency. The exact transition rules must also be enforced by the domain service.
- No direct FK from Membership to Student or Employee.

#### Membership scope non-overlap

For each `(user_id, organization_id)`, active scope ranges must not overlap:

- Organization-scoped Membership (`branch_id IS NULL`) represents the unbounded branch range.
- Branch-scoped Membership for branch N represents `[N, N+1)`.
- The database constraint applies to rows whose status is `active` or `suspended`.
- Rows with status `ended` are excluded from the scope constraint and retained as history.

Selected PostgreSQL mechanism: a GiST Exclusion Constraint combining equality on `user_id` and `organization_id` with overlap (`&&`) on a derived `int8range` of `branch_id`. The unbounded range for NULL represents Organization-wide scope; each non-NULL branch maps to a one-unit range.

Implementation prerequisites:

- Confirm the `btree_gist` extension is available and can be installed/managed by the migration role.
- The implementation must use a deterministic expression equivalent to `int8range(branch_id::bigint, branch_id::bigint + 1, '[)')`.
- Verify that the chosen expression yields an unbounded range for NULL and non-overlapping ranges for distinct branch IDs.
- Test concurrent inserts/updates, scope changes, status changes, reactivation of ended rows, and transaction rollback against PostgreSQL.
- If the deployment environment cannot support the extension/constraint, stop and submit a revised database-enforcement ADR; do not silently fall back to application-only checks or partial indexes.

Partial unique indexes may still be added for query performance or narrowly defined duplicate prevention, but they are not the enforcement mechanism for cross-mode scope overlap.

#### Membership lifecycle

- `active`: eligible for selection, subject to current User and Organization/Branch eligibility.
- `suspended`: occupies its scope and cannot be selected for an authorized request.
- `ended`: does not occupy scope; history remains.
- Reactivating a suspended or ended Membership requires current eligibility checks and must pass the database exclusion constraint.
- Ending one Membership does not affect other Memberships or the global User.

### 4.3 `identity_sessions`

| Column | Type | Null | Default / rule |
|---|---|---:|---|
| `id` | UUID | No | Primary key |
| `user_id` | UUID | No | FK to users |
| `credential_hash` | BYTEA | No | SHA-256 digest of the random session secret |
| `active_membership_id` | UUID | Yes | Session-selected Membership |
| `context_version` | BIGINT | No | Starts at 1; positive |
| `status` | VARCHAR(20) | No | `active`; allowed: active, revoked |
| `created_at` | TIMESTAMPTZ | No | Creation instant |
| `last_seen_at` | TIMESTAMPTZ | Yes | Last accepted activity |
| `expires_at` | TIMESTAMPTZ | No | Absolute expiry instant |
| `revoked_at` | TIMESTAMPTZ | Yes | Revocation instant |
| `device_summary` | VARCHAR(255) | Yes | Informational, untrusted metadata |
| `rotated_at` | TIMESTAMPTZ | Yes | Last credential rotation instant |

Required constraints:

- Primary key: `id`.
- FK `user_id REFERENCES users(id) ON DELETE RESTRICT`.
- Unique `credential_hash`.
- Composite FK `(user_id, active_membership_id) REFERENCES memberships(user_id, id) ON DELETE RESTRICT`. With default MATCH SIMPLE behavior, a NULL `active_membership_id` is allowed.
- CHECK `context_version >= 1`.
- CHECK `expires_at > created_at`.
- Revoked state and `revoked_at` must be consistent.
- A Session can select only a Membership belonging to its own User. The application must additionally reject suspended/ended Memberships and revalidate current Organization/Branch eligibility on every protected request.
- Session expiry is derived from absolute expiry and the configured idle-timeout policy. Do not require a persisted `expired` state; revoked is an explicit state, while expiration is time-derived.
- The raw session secret must never be stored, returned in logs, or included in audit payloads. Store only its digest.
- SHA-256 is acceptable here because the input is a cryptographically random, high-entropy secret; this is not a password-hashing use case.
- Revocation and rotation must be atomic. Rotation invalidates the old credential so it cannot be replayed.
- Listing active sessions, revoking one session, and revoking all sessions for a User are required operations.
- User closure and security events revoke affected sessions.
- Multiple concurrent sessions are allowed. Membership selection is per Session and does not automatically propagate to other Sessions.
- Increment `context_version` when the selected membership context changes; stale context versions must be rejected.

#### Session transport and client storage

- Browser: HTTPS only in production; cookies must be Secure, HttpOnly, and SameSite-configured. State-changing cookie-authenticated requests require CSRF protection and appropriate origin validation.
- Native mobile: use operating-system secure storage; do not store session secrets in ordinary preferences or logs.
- The server-side Session record is the authority for validity and revocation. Do not rely on a long-lived stateless JWT that remains usable after server-side revocation.
- Idle timeout and absolute timeout durations are configuration policy and must be set before production launch. This contract intentionally does not invent numeric durations.
- Device summaries are informational only and must not be used as an authentication factor.

### 4.4 `user_contacts`

A separate Contact table is selected so a User can have multiple email addresses and phone numbers, maintain a primary contact per channel, and retain historical contact records without overwriting the User row.

| Column | Type | Null | Default / rule |
|---|---|---:|---|
| `id` | UUID | No | Primary key |
| `user_id` | UUID | No | FK to users |
| `channel` | VARCHAR(10) | No | `email` or `phone` |
| `value_raw` | VARCHAR(320) | No | User-provided display/input value |
| `value_normalized` | VARCHAR(320) | No | Canonical comparison/delivery value |
| `verified_at` | TIMESTAMPTZ | Yes | Ownership verification instant |
| `is_primary` | BOOLEAN | No | Defaults false |
| `created_at` | TIMESTAMPTZ | No | Creation instant |
| `updated_at` | TIMESTAMPTZ | No | Last accepted change |
| `retired_at` | TIMESTAMPTZ | Yes | Release/retirement instant |

Required constraints and indexes:

- Primary key: `id`.
- FK `user_id REFERENCES users(id) ON DELETE RESTRICT`.
- CHECK `channel IN ('email', 'phone')`.
- A verified, non-retired normalized contact can belong to at most one User globally. Enforce with separate partial unique indexes for email and phone, each restricted to its channel where `verified_at IS NOT NULL AND retired_at IS NULL`.
- Pending/unverified duplicate attempts may coexist. Verification must atomically claim the normalized value; if another User already holds it, verification fails without merging accounts.
- At most one primary, verified, non-retired contact per User and channel. Enforce with a partial unique index on `(user_id, channel)` for primary, verified, non-retired rows.
- Add a non-unique lookup index on `(user_id, channel)` for contact management and a suitable index for verification/claim workflows.
- Do not add unconditional UNIQUE constraints to raw email or phone values.
- Retired contacts remain historical records and are excluded from current ownership uniqueness. Reclaiming a retired value must follow an explicit recovery/reassignment policy and audit trail.

#### Email normalization

- Trim surrounding whitespace.
- Normalize the domain using IDNA to its canonical ASCII representation and lowercase it.
- Apply the accepted Hudoorak case-insensitive comparison policy to the full address by storing a lowercase canonical comparison value.
- Do not apply provider-specific transformations such as removing dots or plus-tags.
- Validate syntax and deliverability separately; normalization alone does not prove ownership.
- Preserve the entered/display value separately from the canonical value.

#### Phone normalization

- Normalize to E.164 using a maintained, reputable phone-number library.
- Require an explicit country/region context when the user input does not include an international calling code. Do not guess the user's country.
- Store the canonical E.164 value in `value_normalized`.
- A syntactically valid number is not proof of control; verification is still required.

#### Verification and account activation

- Email ownership is verified using a time-limited link or code.
- Phone ownership is verified using a time-limited OTP.
- Verification challenges must be short-lived, rate-limited, attempt-limited, and protected against replay. Store a verifier/hash rather than the raw secret challenge value.
- A separate verification-challenge persistence design may be added during authentication implementation; challenge records are not silently folded into this Contact table.
- Contact verification and assignment of the verified ownership claim must occur in one transaction.
- Account activation requires at least one verified, non-retired contact. Because this condition spans tables, enforce it in a transactionally safe domain/application service, not a normal row CHECK.
- Changing a contact must verify the new value before retiring or replacing the old verified contact.
- A User must not remove or retire their last verified contact while remaining active. The service must atomically require another verified contact or transition the account to an allowed non-active state.
- Recovery may use verified email or phone. Name, student number, and fuzzy similarity alone are insufficient proof of account ownership.

## 5. Relationships

```text
users
  |--< memberships >-- organizations (INTEGER)
  |         |
  |         +-------- branches (INTEGER, optional, same Organization)
  |
  |--< identity_sessions
  |         |
  |         +-- selected Membership (same user, composite FK)
  |
  |--< user_contacts
  |
  +---- separate identity links (future contract) ---- students
  +---- separate identity links (future contract) ---- employees
```

- User-to-Membership: one-to-many.
- User-to-Session: one-to-many.
- User-to-Contact: one-to-many.
- Organization-to-Membership: one-to-many.
- Branch-to-Membership: one-to-many, optional scope.
- Session-to-selected-Membership: optional reference constrained to the same User.
- No direct User replacement of Student or Employee.
- No permission inheritance or union is implied by these relationships.

## 6. Index inventory

The following is the minimum logical index inventory. Avoid duplicate indexes where a primary key or unique constraint already provides the required access path.

| Table | Index / constraint | Purpose |
|---|---|---|
| users | PK `(id)` | User lookup |
| memberships | UNIQUE `(user_id, id)` | Composite Session FK target |
| memberships | INDEX `(user_id, status)` | List User memberships |
| memberships | INDEX `(organization_id, branch_id, status)` | Organization/branch membership queries |
| memberships | GiST Exclusion Constraint on user, organization, scope range for active/suspended | Prevent overlapping scopes |
| identity_sessions | UNIQUE `(credential_hash)` | Credential lookup and uniqueness |
| identity_sessions | INDEX `(user_id, status, expires_at)` | Session listing/revocation |
| user_contacts | Partial UNIQUE normalized email for verified, non-retired email | Global verified-email ownership |
| user_contacts | Partial UNIQUE normalized phone for verified, non-retired phone | Global verified-phone ownership |
| user_contacts | Partial UNIQUE `(user_id, channel)` for primary, verified, non-retired contact | One primary per channel |
| user_contacts | INDEX `(user_id, channel)` | Contact management |

An additional `(user_id, active_membership_id)` Session index is not mandated at v1.0; add it only if measured query plans or FK-maintenance needs justify it.

## 7. Existing-schema compatibility and migration gates

The current branch models show:

- `organizations.id` is INTEGER.
- `branches.id` is INTEGER and the current Branch model declares UNIQUE `(organization_id, id)`, which is the target key required by the Membership composite FK.
- `students.id` is INTEGER; Student remains separate.
- The current Student model has separate Organization and Branch foreign keys; those do not by themselves guarantee that a Student's Branch belongs to the same Organization.

Important reconciliation items before any migration:

1. The inspected initial Organization/Branch/Student migration did not show every composite unique constraint present in the current ORM models. Inspect the complete Alembic revision chain and the actual target database schema before relying on `uq_branches_org_id_id`.
2. The current Student Branch FK does not enforce same-Organization ownership. This is a separate existing-data integrity issue; do not silently change Student as part of the identity migration. Track and design it independently.
3. Check all existing constraint names and actual deployed definitions before creating new constraints.
4. Verify PostgreSQL version, `btree_gist` availability, migration-role privileges, and backup/rollback approach.
5. Do not modify SQLite development behavior or claim equivalent enforcement there. PostgreSQL is the authoritative target for these advanced constraints.
6. Do not migrate, backfill, or merge any existing Student/Employee identities until the separate identity-link contract is approved.

## 8. Security, audit, and retention requirements

- Never log raw session secrets, OTP values, verification tokens, password material, or full sensitive contact values.
- Audit contact verification, contact replacement/retirement, session creation/rotation/revocation, membership suspension/ending/reactivation, and account state transitions.
- Audit records must avoid storing reusable credentials or unnecessary contact data.
- Preserve historical Membership and Contact records according to the approved retention policy.
- Restrict direct database writes to approved application/migration roles; this contract does not grant privileges or enable RLS.
- The application must revalidate User, Session, Membership, Organization, and Branch state for every protected request as appropriate to the operation. A stored selected Membership ID is a reference, not proof of authorization.

## 9. Deferred decisions and implementation inputs

The following are not blockers to this logical contract, but must be specified before the corresponding implementation is released:

- UUID generation version and generation authority.
- Exact session idle and absolute timeout durations, refresh/rotation schedule, and device-session limits.
- Session credential extraction details per web and mobile client, CSRF token mechanics, origin policy, and mobile secure-storage integration.
- Password hashing parameters, MFA methods, account recovery escalation, and abuse-detection thresholds.
- Email delivery provider and phone OTP delivery provider; no paid provider is assumed by this contract.
- Verification challenge table schema, challenge expiry values, resend limits, and lockout policy.
- Contact release/reassignment grace policy and whether a retired address/number can ever be reclaimed by another User.
- Full StudentIdentityLink and EmployeeIdentityLink cardinality, uniqueness, and lifecycle.
- RBAC role/permission schema and assignment authority.
- Production deployment procedure for `btree_gist` and Exclusion Constraint support.

## 10. Acceptance criteria for implementation readiness

Implementation may be proposed only after the following checks are completed and reviewed:

1. The full Alembic history and actual PostgreSQL schema are reconciled with current Organization and Branch models.
2. The target Branch composite unique key is confirmed in the real schema or a separately reviewed prerequisite migration is prepared.
3. PostgreSQL integration tests prove the Membership scope constraint for general-vs-branch, branch-vs-branch, different users, different organizations, ended history, reactivation, and concurrent transactions.
4. PostgreSQL integration tests prove both composite foreign keys, including rejection of a Session referencing another User's Membership and rejection of a Membership referencing a Branch from another Organization.
5. Contact tests prove pending duplicates can coexist, only one User can claim a verified normalized contact, primary-contact uniqueness, safe replacement, and the verified-contact activation rule under concurrency.
6. Session tests prove digest-only storage, expiry, rotation replay rejection, individual/global revocation, per-session Membership selection, and stale context-version rejection.
7. No test depends solely on fake adapters for claims about persistent database enforcement.
8. ORM metadata, migration SQL, downgrade/rollback plan, and security review are inspected before execution.

## 11. Explicit non-goals

This contract does not:

- create or modify SQLAlchemy models;
- create or run Alembic migrations;
- alter existing Organization, Branch, Student, Employee, attendance, or audit tables;
- create verification challenge tables;
- define or implement Student/Employee identity links;
- define RBAC tables, permissions, grants, or RLS policies;
- change database roles or privileges;
- activate the identity runtime or protected API routes;
- merge branches or change the current Git branch.

## 12. Final status

**HUD-BE-04.42 v1.0 is accepted as the identity persistence design contract.**

The contract is the reference for implementation planning. Database and application implementation remain gated by the reconciliation and test criteria in Sections 7 and 10. No ORM or migration has been created or executed as part of this document acceptance.
