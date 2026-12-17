# HUD-BE-04.43 — SQLAlchemy Identity ORM Foundation

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / Identity persistence |
| Status | ORM FOUNDATION IMPLEMENTED — MIGRATION NOT STARTED |
| Reference contract | HUD-BE-04.42 Identity Persistence Contract v1.0 |
| Target branch | feature/hudoorak-membership-resolver-fastapi-boundary |
| Database mutation | None |

## 1. Scope completed

The four identity persistence models have been implemented and registered on the shared SQLAlchemy `Base.metadata`:

- `users` — `User`
- `memberships` — `Membership`
- `identity_sessions` — `IdentitySession`
- `user_contacts` — `UserContact`

Implementation file:

`backend/modules/identity/infrastructure/sqlalchemy_models.py`

Registration:

`backend/models/__init__.py`

The existing `migrations/env.py` already imports `backend.models` and reads `Base.metadata`; it did not need modification.

## 2. Implemented persistence rules

### Users

- UUID primary key, generated in the application with `uuid4`.
- Status CHECK: pending, active, suspended, closed.
- Optional password verifier field; plaintext passwords are not represented.
- Active accounts require `activated_at`.
- Closed accounts require `closed_at`; non-closed accounts cannot retain `closed_at`.
- User-to-Membership, Session, and Contact ORM relationships.

The verified-contact requirement for activation remains a transactional application-service rule because it spans tables.

### Memberships

- UUID primary key; User UUID and Organization/Branch INTEGER references.
- Separate restrictive User and Organization foreign keys.
- Composite restrictive FK `(organization_id, branch_id) -> branches(organization_id, id)`.
- Unique `(user_id, id)` target key for the Session composite FK.
- Status and lifecycle timestamp CHECK constraints.
- User/status and organization/branch/status query indexes.
- PostgreSQL GiST Exclusion Constraint:
  - equality on `user_id` and `organization_id`;
  - overlap on `int8range(branch_id::bigint, branch_id::bigint + 1, '[)')`;
  - only rows with status active or suspended participate.
- The exclusion constraint is conditional DDL for PostgreSQL only. It is deliberately omitted by SQLite.

The Branch relationship is read-only at ORM level because `organization_id` participates in both the Organization FK and composite Branch FK. Application services set the two identifiers explicitly.

### Identity Sessions

- UUID primary key and restrictive User FK.
- Optional selected Membership enforced by composite FK `(user_id, active_membership_id) -> memberships(user_id, id)`.
- SHA-256 digest stored as binary only, with a database CHECK requiring exactly 32 bytes.
- Positive `context_version`, default 1.
- Expiry and revocation-state CHECK constraints.
- User/status/expiry index.
- Selected Membership relationship is read-only; context changes belong to the session service.

### User Contacts

- UUID primary key and restrictive User FK.
- Email/phone channel CHECK.
- Primary contact must be verified and not retired.
- Partial unique indexes for globally claimed verified email and phone values.
- Partial unique index for one verified, current primary contact per User and channel.
- User/channel lookup index.
- SQLite and PostgreSQL partial-index predicates are both declared.

Normalization, contact verification, atomic claiming, verification challenges, and the active-account contact invariant remain application/service responsibilities; they are not falsely claimed as implemented by these ORM models.

## 3. Metadata and test coverage

Added:

`tests/identity/test_identity_sqlalchemy_models.py`

Coverage includes:

- all four tables registered in shared `Base.metadata`;
- existing Organization and Branch identifiers remain INTEGER;
- ORM mapper configuration and relationship resolution;
- Membership composite Branch FK and Session composite Membership FK;
- PostgreSQL DDL compilation for the GiST Exclusion Constraint;
- confirmation that SQLite DDL omits that PostgreSQL-only constraint;
- positive context version and 32-byte credential digest constraints;
- partial unique contact indexes;
- SQLite persistence checks for cross-organization Branch rejection;
- SQLite rejection of a Session selecting another User's Membership;
- SQLite rejection of invalid digest length;
- pending duplicate contacts allowed;
- verified contact claim and primary-contact uniqueness enforced.

## 4. CI verification

The following GitHub Actions checks completed successfully:

- Identity Contract and Foundation Tests — run `50087813275`.
- Backend Attendance Tests, including full unittest discovery — run `50087813315`.
- Identity Request Context API Tests — run `50087917693`.

The CI workflows were updated to install SQLAlchemy where the identity test suites import the ORM models.

The backend workflow's Alembic metadata drift check is intentionally deferred while all four identity tables are absent from the disposable migrated schema. It will run normally once all four identity tables are introduced by the reviewed migration. A partially present identity schema fails the guard rather than silently skipping the check.

## 5. Explicit non-goals and remaining gates

This work did not:

- create or run an Alembic migration;
- run `Base.metadata.create_all` against a project database;
- create or install `btree_gist`;
- change any local, test, or production database schema;
- change grants, roles, RLS, or tenant-isolation policies;
- implement contact normalization or verification services;
- implement persistent session authentication or activate protected API routes;
- prove PostgreSQL Exclusion Constraint runtime/concurrency behavior.

Before migration design is approved, the next review must inspect generated PostgreSQL DDL and decide the extension installation/deployment boundary. PostgreSQL integration tests must then prove overlap prevention, concurrent writes, reactivation, rollback, and both composite foreign keys. SQLite tests do not prove the GiST guarantee.

## 6. Final status

**ORM models and metadata registration are implemented. Portable relationships and constraints passed CI tests. PostgreSQL-specific exclusion behavior has been verified at DDL-compilation level only. No migration or database mutation has occurred.**

The work is ready for the separate Migration Design and Review phase, not for migration execution.
