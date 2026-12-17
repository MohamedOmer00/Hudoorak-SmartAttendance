# HUD-BE-04.44 — Identity Alembic Migration Design & Review

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 — Identity persistence |
| Status | HUD-BE-04.44 CLOSED — CANDIDATE AND DISPOSABLE CI VERIFIED — MERGE/DEPLOYMENT NOT AUTHORIZED |
| Accepted logical contract | HUD-BE-04.42 v1.0 |
| ORM foundation | HUD-BE-04.43 |
| Candidate branch | feature/hudoorak-identity-migration-candidate |
| Base branch | feature/hudoorak-membership-resolver-fastapi-boundary |
| Candidate revision | 20261217_idn01 |
| Parent revision | 20261214_perm01 |
| Database target | PostgreSQL (CI currently uses PostgreSQL 18.7) |
| Database mutation | Disposable PostgreSQL 18.7 CI only; no persistent database changed |

## 1. Purpose and boundary

This document designs the one Alembic revision that will introduce the four accepted identity tables. It reviews DDL order, generated SQL shape, extension prerequisites, verification, and rollback.

The design has been converted into a candidate Alembic revision and rendered SQL. The candidate is exercised only by the repository's disposable PostgreSQL 18.7 CI service; no developer, staging, or production database has been targeted. No persistent database privileges or data have been changed. The candidate remains on a separate review branch and must not be merged or applied to a persistent database until the SQL, tests, and rollback behavior are approved.

The design implements the ORM already registered by HUD-BE-04.43 and preserves HUD-BE-04.42. It does not activate identity API routes or grant application access to these tables.

## 2. Alembic chain and candidate boundary

The base branch `feature/hudoorak-membership-resolver-fastapi-boundary` retains the existing chain through `20261214_perm01`:

```text
195917a1974c
  -> e24deb8c7079
  -> 20261211_gate01
  -> 20261212_dev01
  -> 20261212_man01
  -> 20261212_cor01
  -> 20261212_ret01
  -> 20261214_scope01
  -> 20261214_perm01   [base-branch head]
```

The isolated review branch `feature/hudoorak-identity-migration-candidate` adds the completed candidate revision:

```text
20261214_perm01
  -> 20261217_idn01   [candidate branch head; CI-verified]
```

The existing `20261211_gate01` migration provides `uq_branches_org_id_id` on `branches(organization_id, id)`, the referenced candidate key required by the Membership composite Branch foreign key. The candidate performs a fail-closed check for this exact prerequisite; it does not silently create a replacement key.

The candidate branch is deliberately separate from the base branch. Its successful disposable-CI execution is evidence for the migration design, not a merge or persistent-environment authorization.

## 3. Candidate revision metadata and execution policy

Candidate file:

`migrations/versions/20261217_add_global_identity_tables.py`

Implemented identifiers:

```python
revision = "20261217_idn01"
down_revision = "20261214_perm01"
```

The candidate is PostgreSQL-only. Its `upgrade()` checks the active dialect before issuing DDL and fails clearly on SQLite. The local SQLite prototype remains at its existing supported revision and is not advanced through PostgreSQL-only migrations.

The revision is one atomic unit because the tables and their foreign keys depend on one another. The implemented order is:

1. Validate PostgreSQL, parent revision, existing objects, Branch candidate key, extension availability, and migration-role capability.
2. Ensure `btree_gist` is installed in `public`.
3. Create `users`.
4. Create `memberships`, including foreign keys, checks, unique key, and GiST Exclusion Constraint.
5. Create `identity_sessions`, after the Membership composite FK target exists.
6. Create `user_contacts`.
7. Create ordinary and partial indexes.
8. Verify expected tables, constraints, indexes, and extension catalog state before the revision completes.

No table contains a foreign key back to a later-created identity table, so this order avoids deferred circular table creation.

The migration candidate, SQL render, PostgreSQL behavior tests, and downgrade/re-upgrade checks are complete on the isolated review branch. The branch remains unmerged.

## 4. btree_gist prerequisite

### Decision

Install `btree_gist` inside this PostgreSQL migration, before creating `memberships`, using:

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public;
```

The migration environment in `migrations/env.py` runs PostgreSQL DDL after `SET LOCAL ROLE hudoorak_owner`. The existing design expects `hudoorak_migrator` to connect and assume the dedicated owner role for the migration transaction. PostgreSQL 18 classifies `btree_gist` as a trusted extension; a non-superuser with `CREATE` privilege on the current database can install it. The effective role must therefore have that database privilege. The migration must test this capability and stop with a clear error if it is absent; it must not grant itself privileges or ask for a superuser password.

The prior migration-test baseline reported that `btree_gist` server files were available (version 1.8) but the extension was not installed in that database. This is a database-local extension registration, not a server-wide installation. The migration must still inspect the actual target database at execution time.

### Required preflight

Before issuing the extension command, the revision should verify:

- `pg_available_extensions` contains `btree_gist`; otherwise the PostgreSQL server installation is missing the extension files and the migration must stop.
- The effective migration role has `CREATE` privilege on the current database.
- If `btree_gist` is already installed, its extension schema is `public`. If installed in a different schema, stop and require an explicit DBA decision; do not silently relocate a shared extension.
- `public` is both the current creation schema (`current_schema() = 'public'`) and visible in `current_schemas(true)`, so unqualified ORM tables and default GiST operator-class resolution target the intended schema.
- After installation or detection, `pg_extension` confirms the extension exists in the expected schema.

Do not pin or automatically upgrade an extension version in this revision. Use the server's available default version and record the installed version in verification output.

### Ownership and downgrade

If this revision installs the trusted extension, the effective migration role becomes its extension owner under PostgreSQL's extension ownership rules. The downgrade must not drop `btree_gist`: it may have existed before this revision or be used by another database object. Leaving this small prerequisite installed is safer than an unsafe ownership guess.

## 5. Membership Exclusion Constraint review

The ORM definition expresses:

```sql
EXCLUDE USING gist (
    user_id WITH =,
    organization_id WITH =,
    int8range(branch_id::bigint, branch_id::bigint + 1, '[)') WITH &&
)
WHERE (status IN ('active', 'suspended'))
```

The revision must create this as a table constraint on `memberships`. It must not create a second, separately named GiST index for the same purpose: PostgreSQL creates the backing GiST index for an Exclusion Constraint.

The expression implements the approved scope semantics:

- `branch_id IS NULL` gives an unbounded int8 range, representing Organization-wide scope.
- Branch N maps to `[N, N+1)`.
- Adjacent branch ranges do not overlap.
- The unbounded Organization range overlaps every branch range in the same User/Organization pair.
- `active` and `suspended` rows participate; `ended` rows are retained but excluded.

The `bigint` cast prevents the `branch_id + 1` boundary calculation from overflowing the INTEGER range. Equality on UUID and INTEGER uses the GiST operator classes supplied by `btree_gist`; overlap uses the PostgreSQL range operator `&&`.

The model uses `.ddl_if(dialect="postgresql")` to omit this PostgreSQL-only constraint from SQLite DDL. This is correct for the existing test split, but SQLite results must never be presented as proof of this guarantee.

## 6. Proposed SQL shape

The following SQL was first specified from the registered ORM metadata and then rendered from the candidate revision by Alembic in CI. Full-history `alembic upgrade head --sql` was attempted but the earlier `20261214_perm01` revision performs live role queries through `op.get_bind().execute(...).scalar_one_or_none()`, which is not supported by Alembic's offline MockConnection. The workflow therefore rendered the candidate range with `alembic upgrade 20261214_perm01:head --sql`. That output contains the exact candidate DDL, not a hand-written approximation. The generated artifact is retained by the CI run and was downloaded for review.

### 6.1 Users

```sql
CREATE TABLE users (
    id UUID NOT NULL,
    status VARCHAR(20) DEFAULT 'pending' NOT NULL,
    password_hash TEXT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    activated_at TIMESTAMP WITH TIME ZONE NULL,
    closed_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    CONSTRAINT ck_users_status
        CHECK (status IN ('pending', 'active', 'suspended', 'closed')),
    CONSTRAINT ck_users_active_requires_activation
        CHECK (status != 'active' OR activated_at IS NOT NULL),
    CONSTRAINT ck_users_closed_timestamp
        CHECK (
            (status = 'closed' AND closed_at IS NOT NULL)
            OR (status != 'closed' AND closed_at IS NULL)
        )
);
```

UUIDv4 is generated by the application through the SQLAlchemy `default=uuid4`; the database column intentionally has no UUID server default. Direct SQL writers must supply an ID.

### 6.2 Memberships

```sql
CREATE TABLE memberships (
    id UUID NOT NULL,
    user_id UUID NOT NULL,
    organization_id INTEGER NOT NULL,
    branch_id INTEGER NULL,
    status VARCHAR(20) DEFAULT 'active' NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    started_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    ended_at TIMESTAMP WITH TIME ZONE NULL,
    suspended_at TIMESTAMP WITH TIME ZONE NULL,
    ended_reason VARCHAR(500) NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_memberships_user_id_id UNIQUE (user_id, id),
    CONSTRAINT fk_memberships_user
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT,
    CONSTRAINT fk_memberships_organization
        FOREIGN KEY (organization_id) REFERENCES organizations(id) ON DELETE RESTRICT,
    CONSTRAINT fk_memberships_branch_same_organization
        FOREIGN KEY (organization_id, branch_id)
        REFERENCES branches(organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT ck_memberships_status
        CHECK (status IN ('active', 'suspended', 'ended')),
    CONSTRAINT ck_memberships_ended_timestamp
        CHECK (
            (status = 'ended' AND ended_at IS NOT NULL)
            OR (status != 'ended' AND ended_at IS NULL)
        ),
    CONSTRAINT ck_memberships_suspended_timestamp
        CHECK (
            (status = 'suspended' AND suspended_at IS NOT NULL)
            OR (status != 'suspended' AND suspended_at IS NULL)
        ),
    CONSTRAINT excl_memberships_user_org_scope
        EXCLUDE USING gist (
            user_id WITH =,
            organization_id WITH =,
            int8range(branch_id::bigint, branch_id::bigint + 1, '[)') WITH &&
        )
        WHERE (status IN ('active', 'suspended'))
);
```

The single-column Organization FK remains necessary because the composite Branch FK uses default MATCH SIMPLE semantics and is not checked when `branch_id` is NULL.

The unique `(user_id, id)` key is intentionally retained even though `id` alone is a primary key: it is the exact referenced key for the Session composite FK.

### 6.3 Identity sessions

```sql
CREATE TABLE identity_sessions (
    id UUID NOT NULL,
    user_id UUID NOT NULL,
    credential_hash BYTEA NOT NULL,
    active_membership_id UUID NULL,
    context_version BIGINT DEFAULT 1 NOT NULL,
    status VARCHAR(20) DEFAULT 'active' NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    last_seen_at TIMESTAMP WITH TIME ZONE NULL,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    revoked_at TIMESTAMP WITH TIME ZONE NULL,
    device_summary VARCHAR(255) NULL,
    rotated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    CONSTRAINT fk_identity_sessions_user
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT,
    CONSTRAINT fk_identity_sessions_selected_membership_same_user
        FOREIGN KEY (user_id, active_membership_id)
        REFERENCES memberships(user_id, id) ON DELETE RESTRICT,
    CONSTRAINT uq_identity_sessions_credential_hash UNIQUE (credential_hash),
    CONSTRAINT ck_identity_sessions_context_version_positive
        CHECK (context_version >= 1),
    CONSTRAINT ck_identity_sessions_credential_hash_sha256_length
        CHECK (length(credential_hash) = 32),
    CONSTRAINT ck_identity_sessions_expiry_after_creation
        CHECK (expires_at > created_at),
    CONSTRAINT ck_identity_sessions_revocation_state
        CHECK (
            (status = 'active' AND revoked_at IS NULL)
            OR (status = 'revoked' AND revoked_at IS NOT NULL)
        ),
    CONSTRAINT ck_identity_sessions_status
        CHECK (status IN ('active', 'revoked'))
);
```

The nullable `active_membership_id` is intentional. With default MATCH SIMPLE behavior, a NULL selected Membership bypasses the composite FK while the separate User FK still proves session ownership. When populated, the composite FK proves that the selected Membership belongs to the same User.

SHA-256 digest storage is BYTEA; the length check enforces 32 bytes. The raw session secret is never a column.

### 6.4 User contacts

```sql
CREATE TABLE user_contacts (
    id UUID NOT NULL,
    user_id UUID NOT NULL,
    channel VARCHAR(10) NOT NULL,
    value_raw VARCHAR(320) NOT NULL,
    value_normalized VARCHAR(320) NOT NULL,
    verified_at TIMESTAMP WITH TIME ZONE NULL,
    is_primary BOOLEAN DEFAULT false NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    retired_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    CONSTRAINT fk_user_contacts_user
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT,
    CONSTRAINT ck_user_contacts_channel
        CHECK (channel IN ('email', 'phone')),
    CONSTRAINT ck_user_contacts_primary_must_be_verified_current
        CHECK (
            is_primary = false
            OR (verified_at IS NOT NULL AND retired_at IS NULL)
        )
);
```

Then create these indexes, after the table exists:

```sql
CREATE UNIQUE INDEX uq_user_contacts_verified_email
    ON user_contacts(value_normalized)
    WHERE channel = 'email'
      AND verified_at IS NOT NULL
      AND retired_at IS NULL;

CREATE UNIQUE INDEX uq_user_contacts_verified_phone
    ON user_contacts(value_normalized)
    WHERE channel = 'phone'
      AND verified_at IS NOT NULL
      AND retired_at IS NULL;

CREATE UNIQUE INDEX uq_user_contacts_primary_per_channel
    ON user_contacts(user_id, channel)
    WHERE is_primary = true
      AND verified_at IS NOT NULL
      AND retired_at IS NULL;

CREATE INDEX ix_user_contacts_user_channel
    ON user_contacts(user_id, channel);
```

### 6.5 Non-unique query indexes

Create after the corresponding tables:

```sql
CREATE INDEX ix_memberships_user_status
    ON memberships(user_id, status);

CREATE INDEX ix_memberships_org_branch_status
    ON memberships(organization_id, branch_id, status);

CREATE INDEX ix_identity_sessions_user_status_expiry
    ON identity_sessions(user_id, status, expires_at);
```

No extra `(user_id, active_membership_id)` Session index is included at this stage. It was not mandated by the accepted contract and should be added only if query plans or FK-maintenance measurements justify it.

## 7. Constraint and relationship verification

The migration review and subsequent PostgreSQL tests must verify:

| Area | Required proof |
|---|---|
| Existing Branch target key | `uq_branches_org_id_id` exists on `branches(organization_id, id)` |
| Membership → User | Invalid User reference is rejected |
| Membership → Organization | Invalid Organization reference is rejected |
| Membership → Branch | Cross-Organization Branch reference is rejected |
| Session → User | Invalid User reference is rejected |
| Session → selected Membership | A Session cannot select another User's Membership |
| Membership Exclusion | Same-user/same-organization overlapping scopes are rejected |
| Contact claim | Only one User can hold a verified, non-retired normalized value per channel |
| Primary contact | Only one verified, current primary exists per User/channel |
| Session credential | Digest is exactly 32 bytes |
| Session context | Zero or negative context_version is rejected |
| Session timestamps | expires_at must be after created_at; revocation fields must agree with status |

### Required GiST behavioral matrix

Run against PostgreSQL, not SQLite:

1. Same User + same Organization + same Branch + active/suspended: reject overlap.
2. Same User + same Organization + Organization-wide + any Branch scope: reject overlap in either insertion order.
3. Same User + same Organization + two different Branch scopes: allow.
4. Different Users in the same Organization/Branch: allow.
5. Same User in different Organizations: allow.
6. Ended scope plus new overlapping active scope: allow.
7. Suspended scope still blocks an overlapping active scope.
8. Reactivating an ended Membership whose scope has been claimed: reject.
9. Concurrent overlapping inserts in independent transactions: at most one transaction may commit.
10. Rollback after a failed or successful test insert leaves no fixture rows.

The concurrent test must use separate PostgreSQL connections and assert the exclusion violation (SQLSTATE 23P01) for the losing transaction. Sequential SQLite tests cannot substitute for this test.

## 8. Migration preflight and verification implementation

Before `upgrade()` creates any table, it must fail closed when:

- the connection is not PostgreSQL;
- the current Alembic revision is not the expected parent;
- any of the four identity tables already exists (do not adopt a partial or pre-created schema);
- `uq_branches_org_id_id` is absent or differs from the expected target columns;
- `btree_gist` is unavailable on the server;
- the effective owner role lacks database CREATE privilege when the extension needs installation;
- the installed extension is found in an unexpected schema;
- the expected extension operator classes cannot support the UUID and integer equality elements in the exclusion constraint.

After DDL, verify through PostgreSQL catalogs:

- all four tables exist in `public`;
- all named CHECK and FOREIGN KEY constraints exist;
- `excl_memberships_user_org_scope` exists as `pg_constraint.contype = 'x'`;
- its backing GiST index exists;
- all partial and ordinary indexes have their intended columns and predicates;
- `btree_gist` exists in `public`;
- `alembic_version` advances to `20261217_idn01`.

Do not rely on `alembic check` alone to prove the extension or Exclusion Constraint. Those require explicit catalog assertions and behavioral PostgreSQL tests. `alembic check` remains useful for supported ORM/table/index drift after all four tables have been migrated.

## 9. Privilege, RLS, and runtime boundary

This identity-table migration must not:

- grant SELECT/INSERT/UPDATE/DELETE on the new tables to `hudoorak_app`;
- grant schema usage or database privileges;
- modify roles or membership grants;
- enable or alter RLS;
- create security-definer functions;
- mount persistent identity adapters in FastAPI;
- activate protected routes.

The existing migration environment's owner-role execution is used for DDL only. A separate least-privilege review must define which identity operations each runtime role can perform, and how User/Session/Membership scope is protected. Until then, the new tables remain inaccessible to the runtime role according to existing grants.

## 10. Rollback plan

### Upgrade failure

The revision runs inside Alembic's PostgreSQL transaction. PostgreSQL table, constraint, index, and extension DDL should roll back with the failed transaction. The migration must not commit internally or perform out-of-transaction side effects.

### Downgrade before data is accepted

The downgrade order is the reverse dependency order:

1. Drop User Contact indexes, then `user_contacts`.
2. Drop the Session query index, then `identity_sessions`.
3. Drop Membership query indexes, then `memberships` (which removes its FK, checks, unique key, Exclusion Constraint, and backing GiST index).
4. Drop `users`.

The downgrade should first check that all four identity tables are empty. If any identity row exists, stop rather than silently destroy account, contact, membership, or session data. A controlled export/restore or a forward-fix migration is then required.

### Extension handling

Never drop `btree_gist` in this downgrade. It could predate this revision or be referenced by other objects. The rollback removes only the four identity tables and their dependent indexes/constraints.

### Operational safeguards

Before applying the migration to any persistent environment:

- take and verify a PostgreSQL backup or snapshot;
- record the current Alembic revision and extension catalog state;
- test upgrade, behavioral tests, empty-schema downgrade, and re-upgrade on a disposable clone;
- ensure only one migration runner is active;
- keep runtime identity routes disabled until data permissions and persistent adapters are separately reviewed.

Once real identity data has been accepted, restore/forward-fix is the default recovery path; destructive downgrade is not.

## 11. Known limitations and implementation gates

1. **Cross-table activation invariant:** the requirement that an active User has at least one verified, non-retired Contact cannot be enforced with a normal row CHECK. It remains a transactionally safe application-service invariant.
2. **Contact normalization:** database indexes enforce uniqueness of `value_normalized`, not correctness of normalization. Email IDNA/case policy and E.164 phone normalization remain service responsibilities.
3. **Timestamp mixin:** `TimestampMixin.updated_at` uses SQLAlchemy `onupdate=func.now()`, with a server default for inserts. It is not a database trigger. Direct SQL updates that bypass ORM-generated UPDATE values will not automatically refresh `updated_at`. Identity write paths must remain inside the approved SQLAlchemy persistence boundary unless a separately reviewed trigger design is adopted.
4. **SQLite:** it can test the portable UUID/FK/CHECK/partial-index behavior, but does not enforce the Membership GiST Exclusion Constraint.
5. **Extension owner:** production must confirm the effective migration owner has the required CREATE privilege on the target database. Do not assume the disposable CI role setup automatically describes production.
6. **Authorization:** Membership persistence does not implement RBAC, permission grants, full tenant isolation, or trusted provenance for arbitrary custom PostgreSQL GUC values.
7. **No runtime activation:** these tables alone do not provide persistent authentication or an authorization boundary.

## 12. Completion and approval boundary

### HUD-BE-04.44 completion checklist

- [x] One revision after `20261214_perm01`.
- [x] PostgreSQL-only migration with fail-closed preflight.
- [x] Install/detect `btree_gist` in `public` under the effective migration-owner role.
- [x] Create all four identity tables in dependency order.
- [x] Membership GiST Exclusion Constraint matches the approved scope semantics.
- [x] Contact and query indexes are present.
- [x] No grants, RLS policies, role changes, or FastAPI runtime activation are included.
- [x] Downgrade is empty-only and retains `btree_gist`.
- [x] PostgreSQL 18.7 catalog, foreign-key, overlap, concurrency, downgrade, and re-upgrade tests pass.
- [x] ORM timestamp limitation and cross-table application invariants are documented.

### Verified CI evidence

- Backend Attendance Tests: run **#179**, workflow run ID `50098527549`, commit `e98fcee2b711f1975961b7414671bfb8d9e9563c` — **success**.
- Identity Contract and Foundation Tests: run **#227**, workflow run ID `50098527398`, same commit — **success**.
- Test discovery: **178 tests**, result `OK (skipped=16, expected failures=4)`.
- The concurrency test `test_concurrent_overlapping_membership_inserts_allow_at_most_one_commit` ran and passed. It uses independent PostgreSQL connections, observes the second insert waiting on a lock, commits the first transaction, and confirms SQLSTATE `23P01` for the conflicting transaction.
- The workflow successfully rendered the offline candidate SQL, uploaded its artifact, upgraded the disposable PostgreSQL 18.7 database, ran `alembic check`, downgraded to `20261214_perm01`, verified all four identity tables were removed while `btree_gist` remained in `public`, then re-upgraded to head and passed `alembic check` again.
- Latest SQL artifact: `hudoorak-identity-migration-sql`, artifact ID `17136928794`, from workflow run #179.

The four expected test failures are the already-documented Tenant Isolation gaps, not failures in the identity migration candidate. They remain open and must not be reclassified as passed.

### Approval boundary that remains

HUD-BE-04.44 is closed as a design, implementation, and disposable-CI verification stage. The candidate is ready for a separate review/merge decision. This closure does **not** authorize:

- merging the candidate branch into `feature/hudoorak-membership-resolver-fastapi-boundary`;
- applying the migration to `hudoorak_dev`, staging, or production;
- granting runtime access to the identity tables;
- enabling persistent authentication routes or claiming full tenant isolation.

Those actions require their own explicit approval and security gates.

**Final stage status: CLOSED — candidate verified in disposable PostgreSQL CI; isolated branch retained; no persistent database modified.**

## 13. References

- PostgreSQL 18 — btree_gist, supported types, trusted extension status: https://www.postgresql.org/docs/18/btree-gist.html
- PostgreSQL 18 — CREATE EXTENSION behavior, schema selection, and trusted-extension privileges: https://www.postgresql.org/docs/18/sql-createextension.html
- SQLAlchemy 2.0 — PostgreSQL ExcludeConstraint: https://docs.sqlalchemy.org/en/20/dialects/postgresql.html
- SQLAlchemy 2.0 — conditional DDL for constraints/indexes: https://docs.sqlalchemy.org/en/20/core/constraints.html


## 14. Candidate implementation and generated SQL review

This section records the implemented artifact and final verification evidence for the stage closed on 17 December 2026.

### Candidate revision

- File: `migrations/versions/20261217_add_global_identity_tables.py`
- Revision: `20261217_idn01`
- Parent: `20261214_perm01`
- Candidate branch: `feature/hudoorak-identity-migration-candidate`
- Base branch: `feature/hudoorak-membership-resolver-fastapi-boundary`
- Revision creation commit: `cfd9a6e14eb034912b02a73808304f0ac435bdba`
- DO block terminator correction: `7dbf3182d091f2877407a6838748ea261929cdb2`

### Offline render result

The exact full-history command `alembic upgrade head --sql` was attempted first. It stops in the pre-existing `20261214_perm01` migration because that revision queries PostgreSQL roles through `op.get_bind().execute(...).scalar_one_or_none()`; an offline Alembic MockConnection cannot return a live query result. The CI render step records this limitation and successfully falls back to the candidate-only range:

```powershell
alembic upgrade 20261214_perm01:head --sql
```

This produces the actual DDL for the new revision with its required parent boundary; it is not hand-written SQL.

Latest generated artifact:
- Workflow: Backend Attendance Tests, run #179
- Artifact name: `hudoorak-identity-migration-sql`
- Artifact ID: `17136928794`
- GitHub artifact-package digest: `sha256:8c1242558d6df9d34092ee9367c66cf2c40a3111e55a4bc362bf9d8373352e08`
- The previously downloaded raw SQL from run #175 was 325 lines with SHA-256 `1a5aa1f00c11fbb2fcf800049ff47de08966bf7ac14096428fbd478508f8f3d6`. The migration revision itself was unchanged after that render; run #179 re-rendered and re-uploaded the candidate SQL.

### Rendered SQL review findings

The generated output confirms the intended order:

1. Transaction begins.
2. Fail-closed preflight verifies parent revision, Organization/Branch prerequisites, absence of pre-existing identity tables, Branch composite candidate key, active/visible schema, effective role privileges, and extension availability.
3. `btree_gist` is installed/detected in `public`; GiST default operator classes for UUID and INTEGER are verified.
4. `users` is created.
5. `memberships` is created with Organization and composite Branch FKs, `(user_id, id)` unique key, lifecycle checks, and the GiST Exclusion Constraint.
6. Membership query indexes are created.
7. `identity_sessions` is created with the same-User selected-Membership composite FK, SHA-256 digest length check, positive context version, and lifecycle checks.
8. Session query index is created.
9. `user_contacts` and three partial unique indexes plus the lookup index are created.
10. Catalog verification checks the four tables, named constraints, Exclusion Constraint backing GiST index, and expected regular/partial indexes.
11. Alembic version advances to `20261217_idn01`; transaction commits.

No identity-table grants, RLS policies, role changes, or FastAPI runtime activation are emitted.

### Disposable PostgreSQL verification

The first run exposed a stale test-harness assertion that pinned the old Alembic head `20261214_perm01`. That expected revision was updated to `20261217_idn01` in commit `2ed92adb934e6b3c1c06d395f14bb0a90237c74e`.

Subsequent checks:
- Run #171: successful full existing test discovery after updating the pinned Alembic head.
- Run #174: successful candidate SQL render, PostgreSQL 18.7 upgrade, `alembic check`, and PostgreSQL identity behavior test suite.
- Run #175: successful candidate SQL render, PostgreSQL 18.7 upgrade, `alembic check`, full test discovery, empty-only downgrade, verification that the four tables were removed while `btree_gist` remained in `public`, re-upgrade to head, and final `alembic check`.
- Run #179: final Backend Attendance workflow success after the independent-connection concurrency test was added; 178 tests ran, with 16 skipped and four known Tenant Isolation expected failures. The offline SQL artifact was regenerated and uploaded in this run. The downgrade, extension-retention check, re-upgrade, and final `alembic check` all passed.

The new PostgreSQL behavior suite is `tests/identity/test_identity_migration_postgres.py`. It currently verifies:
- duplicate branch-scope and Organization-wide overlap rejection (`23P01`);
- non-overlapping branch scopes, different Users, and different Organizations are allowed;
- ended scopes release overlap while suspended scopes continue to block it;
- cross-Organization Branch references and cross-User selected Membership references are rejected;
- invalid digest length and non-positive context version are rejected;
- verified-contact uniqueness and pending duplicate behavior;
- uniqueness of a verified, current primary contact per User/channel;
- concurrent overlapping Membership inserts using independent PostgreSQL transactions, including the expected `23P01` failure for the losing transaction.

Commit `27ad12276600209da665cbbff5fc3a86e4032322` added the PostgreSQL behavior tests. Commit `f11b9430455c739ec13913bf7658a5cbc614030a` added the disposable downgrade/re-upgrade verification step. Commit `831c844eef131db2e09790cad9cf1d7a9e7adf00` added primary-contact uniqueness coverage. Commit `5cbebbc721ad5b80126d24f686c497e24ba81291` added the concurrency test, and `e98fcee2b711f1975961b7414671bfb8d9e9563c` corrected its transaction cleanup. Backend run #179 confirmed the complete test set passes.

### Remaining gates

- Review and explicitly approve the isolated candidate before merge.
- Separately approve and plan any migration against a persistent database.
- Complete the independent authorization and Tenant Isolation workstream before enabling identity runtime access.

No unresolved migration-design or disposable-CI test gate remains for HUD-BE-04.44.

The candidate remains on its own review branch. Disposable CI success is not authorization to apply it to `hudoorak_dev`, staging, or production. Tenant isolation remains a separate unfinished security workstream.


## 15. Stage closure and next workstream

**Closure record — 17 December 2026**

HUD-BE-04.44 is complete. The migration and test code passed CI on `feature/hudoorak-identity-migration-candidate` at `e98fcee2b711f1975961b7414671bfb8d9e9563c`. The closure documentation was then committed in `f32fe3ffa861cc515413aba4a5457c658d50b7d6` and `b7eee50e5579927e4043d1db1c35fcb8b5e01070`. Backend run #179 and Identity Contract run #227 both passed. The PostgreSQL concurrency race test passed, and the disposable-database downgrade/re-upgrade cycle passed.

The CI suite reports four expected Tenant Isolation failures and sixteen skips. This stage has not resolved tenant isolation; the existing status remains `PASSED WITH 4 EXPECTED SECURITY GAPS`.

**Next workstream: HUD-BE-04.45 — Identity persistence repositories and transaction boundary.**

Opening plan: `docs/backend/identity/HUD-BE-04.45-identity-persistence-repositories-plan.md`. The next workstream is open at its design gate; repository implementation has not yet started.

Scope for the next workstream:
1. Define repository interfaces and SQLAlchemy implementations for User, Membership, IdentitySession, and UserContact.
2. Define the application-service transaction boundary, uniqueness-conflict mapping, and safe session lookup/rotation/revocation semantics.
3. Add repository contract tests against disposable PostgreSQL and verify all writes remain behind the approved Unit of Work.
4. Keep API authentication routes, runtime grants, and deployment activation disabled until migration merge/application and independent authorization/tenant-isolation gates are approved.

The next workstream may be developed against the candidate branch and disposable CI only. It must not merge this migration or mutate a persistent database as an implicit consequence of starting HUD-BE-04.45.


## 16. Post-closure candidate amendment — 17 December 2026

After HUD-BE-04.44 closed, HUD-BE-04.45 ADR-001 resolved the existing domain contract's per-Session assurance_context field. Because revision `20261217_idn01` had not been merged or applied to any persistent developer/staging/production database, the isolated review-branch candidate was amended in place before merge:

- Added `identity_sessions.assurance_context VARCHAR(64) NOT NULL`.
- Added named constraint `ck_identity_sessions_assurance_context_nonempty`, rejecting whitespace-only labels.
- Added the same field/constraint to the ORM metadata.
- Added PostgreSQL migration tests for NOT NULL and non-whitespace assurance.
- Kept `last_seen_at` nullable; only the domain type was aligned to `datetime | None`.

The earlier HUD-BE-04.44 run #179 verified the pre-amendment candidate only. The amended DDL was verified on candidate-head Backend Attendance run #189 (commit `18ae7393c5fa56059e9d6776794742827b517371`), then re-verified on the final HUD-BE-04.45 candidate run #191 (commit `732b6a111a0dcb6564e0a7ab85297de0482dfdd5`). Run #191 passed offline SQL rendering, PostgreSQL 18.7 upgrade, ORM drift check, 200 tests, empty-only downgrade, extension retention, re-upgrade, and final `alembic check`.

No persistent database was changed by this amendment. If the candidate is ever applied to a persistent environment, migration immutability rules apply: an already-applied revision must not be edited; any later schema change requires a new forward revision.


The later HUD-BE-04.45 follow-up adds repository-level lifecycle and concurrency behavior only; it does not alter the amended migration DDL. The follow-up CI run is tracked in the HUD-BE-04.45 plan.
