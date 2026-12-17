# HUD-BE-04.45 — Identity Persistence Repositories and Transaction Boundary

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 — Identity persistence |
| Status | CLOSED — IMPLEMENTED AND VERIFIED ON ISOLATED CANDIDATE |
| Depends on | HUD-BE-04.42 v1.0 clarified by ADR-001; HUD-BE-04.43 ORM foundation; HUD-BE-04.44 migration candidate |
| Candidate branch | feature/hudoorak-identity-migration-candidate |
| Alembic candidate | 20261217_idn01 |
| Database mutation | Disposable PostgreSQL CI only; no persistent database changes authorized |

## 1. Objective

Implement the infrastructure persistence boundary for the four global identity records:

- User
- Membership
- IdentitySession
- UserContact

The work must connect the existing domain/application ports to SQLAlchemy 2.x persistence while preserving the approved Unit of Work (UoW), identity ownership rules, selected-Membership context, and transaction semantics.

HUD-BE-04.45 does not activate authentication routes or authorize runtime database access. It is limited to repository contracts, SQLAlchemy adapters, composition, and tests on disposable CI databases.

## 2. Verified starting point

The candidate branch already contains:

- HUD-BE-04.42 accepted identity persistence contract v1.0.
- HUD-BE-04.43 SQLAlchemy models registered in shared Base.metadata.
- HUD-BE-04.44 PostgreSQL migration candidate 20261217_idn01.
- backend/modules/identity/ports/contracts.py, including MembershipContextPort, SessionAuthenticatorPort, SessionStorePort, and UnitOfWorkPort.
- backend/modules/identity/infrastructure/sqlalchemy_uow.py, which pins one SQLAlchemy Session/Connection to one transaction and binds validated tenant context to that exact enlisted Connection.
- Framework-free identity value objects using opaque string references at the domain boundary.

HUD-BE-04.44 was closed after Backend Attendance run #179 and Identity Contract run #227 passed. Its migration candidate remains isolated and is not merged or applied to any persistent database.

## 3. Architecture rules

1. Keep the accepted Modular Monolith architecture: one FastAPI backend with logical identity modules and explicit ports/adapters.
2. SQLAlchemy ORM models remain inside infrastructure; application/domain code must not depend on ORM model classes.
3. A repository must use the exact Session/Connection enlisted by its operation's Unit of Work. It must never call Engine.connect(), create its own Session, commit independently, or open a second transaction.
4. The application use case owns the transaction. Multiple repository writes in one use case must commit or roll back together.
5. Repository methods must not bind, infer, or switch tenant context. The identity request flow first authenticates server-side session state, reloads the exact selected Membership for the authenticated User, constructs the validated AuthorizationSubject, then binds context on the same active Unit of Work.
6. A selected Membership never grants RBAC permissions. Authorization remains a separate port and decision.
7. Domain references remain opaque strings. UUID and INTEGER parsing/serialization happens only in the persistence adapter, with invalid identifiers rejected rather than guessed or silently coerced.
8. Store only the SHA-256 digest of a session secret. The raw credential must never be passed to a repository, stored, or logged.
9. Contact uniqueness is enforced by database indexes; normalization and verification remain explicit service responsibilities. Catch only the intended unique-constraint conflicts and translate them to domain Conflict results.
10. Do not claim full tenant isolation. Existing PostgreSQL tenant-isolation probes still have four documented expected security gaps.

## 3.1 Interface design review completed

The repository and Unit of Work interface review is recorded in:

`docs/backend/identity/HUD-BE-04.45-repository-interfaces-and-uow-design-review.md`

Recommended architecture:
- Four purpose-specific repository Protocols: User, Membership, IdentitySession, UserContact.
- A dedicated `IdentityPersistenceUnitOfWorkPort` extending the existing `UnitOfWorkPort` with typed repository accessors and `flush()`.
- The SQLAlchemy Unit of Work creates all four repository adapters from its one private Session.
- Application services access repositories through the Unit of Work; they never access a public SQLAlchemy Session or open an Engine connection.
- Repositories return immutable framework-free domain records, never ORM objects.
- Repository methods never commit; one application use case owns the transaction.

The review also found two session-contract alignment items to resolve before implementing high-level SessionStore/SessionAuthenticator adapters:
1. `assurance_context` exists in `SessionDescriptor` and `SessionStorePort.create()`, but not in the accepted identity_sessions persistence contract/model.
2. `SessionSummary.last_seen_at` is non-nullable while the accepted database column is nullable. Recommended correction: make the domain field optional.

The raw SessionCredential must be hashed at the application boundary. Repositories accept only a typed 32-byte digest. Existing Membership role labels remain outside Membership persistence and must not be synthesized by repository queries.

The latest Backend Attendance run #179 skipped the existing direct-`hudoorak_app` Unit of Work PostgreSQL integration tests because their direct app-login test URL was not configured. The repository workstream must therefore add a dedicated minimally privileged CI-only test identity and execute the repository/UoW integration tests against the disposable PostgreSQL service. This does not authorize changes to persistent runtime grants.

## 4. Approved and implemented repository contracts

The interface decisions are captured in `HUD-BE-04.45-repository-interfaces-and-uow-design-review.md` and implementation now exists on this isolated branch.

### 4.1 Repository ports

- `UserRepositoryPort`: owner-safe User reads, authentication-only projection, insert, guarded lifecycle transition.
- `MembershipRepositoryPort`: owner-scoped list/read, eligible read that revalidates User/Organization/Branch status, insert, guarded lifecycle transition.
- `IdentitySessionRepositoryPort`: digest-only insert/lookup, owner-scoped read, selected-Membership compare-and-set, active listing, activity touch, credential rotation, individual/global revocation.
- `UserContactRepositoryPort`: pending add, owner-scoped list, atomic verified claim, primary switch, retirement with the active-User last-verified-contact guard.

### 4.2 Domain records and identifier mapping

Added immutable framework-free records and typed commands in `domain/records.py`. Sensitive password verifier and contact values are excluded from repr output. Repositories return these records, not ORM objects.

The infrastructure mapping layer converts canonical UUID references and positive ASCII decimal Organization/Branch references. Malformed UUIDs, uppercase/noncanonical spellings, leading-zero integers, signs, Unicode digits, booleans, non-positive values, and PostgreSQL INTEGER overflow are rejected.

### 4.3 Session assurance decision

ADR `HUD-BE-04.45-ADR-001` resolves the contract mismatch:

- `assurance_context VARCHAR(64) NOT NULL` is persisted on each Session.
- It is a server-derived, non-secret assurance label; it is not client-selected.
- No default silently fabricates assurance. The Session creation command requires a valid typed digest, assurance label, and timezone-aware expiry.
- `SessionSummary.last_seen_at` is now `datetime | None`, matching the existing nullable database field.
- A dedicated `SessionCredentialDigest` value object separates the 32-byte persistence verifier from the raw `SessionCredential`.

The candidate ORM and Alembic revision have been updated together. This candidate remains unmerged and has not been applied to a persistent database.

### 4.4 Unit of Work composition

`IdentityPersistenceUnitOfWorkPort` extends the existing generic `UnitOfWorkPort` with typed `users`, `memberships`, `sessions`, `contacts`, and `flush()`.

`SqlAlchemyIdentityUnitOfWork` creates one Session/transaction and injects that exact Session into all four repository adapters. The public `session` and `connection` accessors were removed. All repository properties are available only inside the active UoW. The UoW alone commits/rolls back and clears its in-memory references on exit.

### 4.5 Concurrency and integrity policy

- Recoverable unique/exclusion violations execute inside savepoints and map only recognized named constraints to domain Conflict/ValidationFailed results.
- Membership lifecycle transitions are guarded by an explicit transition matrix; PostgreSQL remains authoritative for scope overlap.
- User activation is conditional on at least one verified current contact and serialized with contact claim/retirement by locking the User row.
- Session context switching uses expected context_version and refuses same-context no-op changes.
- Session rotation conditionally replaces the expected old digest; replay of the previous digest no longer resolves.
- Contact claim and primary-contact changes serialize per User while global normalized ownership remains guarded by unique partial indexes.

## 5. Transaction and failure semantics

Every repository operation participates in a caller-owned Unit of Work:

    Application use case
      -> Unit of Work begins one SQLAlchemy Session/transaction
          -> Repository A uses that Session
          -> Repository B uses that same Session
          -> validated AuthorizationSubject is bound when available
      -> commit once, or roll back the complete operation
      -> Session closes and transaction-local context is cleared

Rules:

- No repository-level commit(), rollback(), or transaction context.
- No hidden Session creation or separate Engine connection.
- Database integrity errors are translated only when SQLSTATE and/or named constraint identifies a known domain conflict.
- Unexpected database errors propagate as dependency/infrastructure failures and cause rollback.
- Read-only authentication lookups must still use a well-defined Unit of Work lifecycle.
- A repository must not expose lazy ORM relationships after the Unit of Work closes; return immutable domain records/value objects.

## 6. Test strategy and CI evidence required

The implementation adds:
- framework-free unit tests for strict ID mapping, digest type/length, secure credential issuance, assurance-context bounds, nullable last-seen activity, and command validation;
- ORM tests for the assurance column/check and SQLite-compatible metadata;
- migration behavior tests for the required/non-empty assurance field;
- restricted-role PostgreSQL repository tests for same-Session/same-backend composition, ownership, lifecycle guards, Session creation and compare-and-set, digest rotation/replay rejection, contact uniqueness/primary/retirement, recoverable savepoint conflicts, and all-or-nothing multi-repository rollback;
- existing UoW mechanics tests using the restricted identity-test connection and private adapter internals.

The CI workflow creates a fresh random-password `hudoorak_identity_repo_test` login on the disposable PostgreSQL service and grants only schema usage, read access to Organization/Branch, and SELECT/INSERT/UPDATE on the four identity tables. It has no elevated role attributes, no runtime-role membership, and no grants on any persistent database. Fixture cleanup uses the disposable CI admin connection.

Candidate-head commit `18ae7393c5fa56059e9d6776794742827b517371` passed Backend Attendance run #189 and Identity Contract run #237. Run #189 included 197 tests (six skipped and four expected Tenant Isolation failures), PostgreSQL 18.7 migration upgrade, ORM drift check, and empty-only downgrade/re-upgrade. It verified the assurance-column amendment. A follow-up code commit adds atomic User suspension/closure Session revocation and concurrent primary-switch/session-rotation tests; the final candidate-head CI must also pass those additions before closure.

## 7. Explicit non-goals and safety gates

HUD-BE-04.45 must not:

- merge the migration candidate branch;
- run 20261217_idn01 against any persistent database;
- grant hudoorak_app or another runtime role access to the identity tables;
- create or modify roles, grants, RLS policies, security-definer functions, or trusted tenant-context provenance;
- activate login, logout, session, registration, or protected identity routes;
- implement the external email/SMS/MFA provider;
- change password hashing policy or authentication assurance requirements without a separate accepted decision;
- merge Student/Employee records into User;
- claim that full tenant isolation is complete.

The existing four Tenant Isolation expected failures remain open. A successful repository test suite does not close them.

## 8. Acceptance criteria

HUD-BE-04.45 may close only when the current candidate head passes all of the following:

- [x] Four repository Protocols and the composed identity persistence UoW Protocol are defined.
- [x] Immutable persistence records and strict identifier mapping are implemented.
- [x] Session assurance mismatch is resolved by ADR-001 and reflected in ORM/migration/domain records.
- [x] Nullable last_seen_at is reflected in domain and persistence records.
- [x] Four SQLAlchemy repository adapters use the one Session owned by the UoW.
- [x] Application-facing UoW no longer exposes raw Session or Connection properties.
- [x] Session digest lookup, credential rotation/replay rejection, selected-Membership CAS, touch, and revocation methods are present.
- [x] Contact claim, primary selection, retirement, and User activation concurrency invariants are implemented.
- [x] Known integrity failures are mapped by exact constraint identity; unrelated failures are not swallowed.
- [x] CI-only restricted PostgreSQL test identity is configured without persistent runtime grants.
- [x] Candidate baseline commit `18ae7393c5fa56059e9d6776794742827b517371`: Backend Attendance run #189 and Identity Contract run #237 passed.
- [ ] Follow-up candidate commit with User suspension/closure revocation and concurrent primary-switch/session-rotation tests passes Backend Attendance and Identity Contract workflows.
- [x] Final commit, workflow identifiers, SQL artifact digest, and closure status are recorded below.

**HUD-BE-04.45 CLOSED — repository ports, immutable records, SQLAlchemy adapters, one-Session Unit of Work composition, lifecycle invariants, and concurrency tests are implemented and verified on the isolated candidate branch. No persistent database has been changed; runtime authentication remains disabled.**


## 9. Closure record — 17 December 2026

**Final implementation commit:** `732b6a111a0dcb6564e0a7ab85297de0482dfdd5`

**Candidate branch:** `feature/hudoorak-identity-migration-candidate`

### Final CI results on the exact implementation commit

- Backend Attendance Tests — run **#191**, workflow ID `50107807418`: **success**.
  - Python compilation passed.
  - Offline SQL generation passed: 328 lines.
  - Generated SQL SHA-256: `879020129239d7575c7ca874774eadcfa4e306c808bfed6eb89677e70b1854b1`.
  - PostgreSQL 18.7 migration upgrade passed under the restricted migrator.
  - ORM/Alembic drift check passed.
  - Dedicated `hudoorak_identity_repo_test` login and least-privilege test grants were used only on disposable CI PostgreSQL.
  - Full suite: **200 tests**, `OK (skipped=6, expected failures=4)`.
  - New tests passed for atomic User suspension/Session revocation, concurrent contact-primary switching, and concurrent Session credential rotation.
  - Empty-only downgrade, verification that `btree_gist` remains installed, re-upgrade, and final `alembic check` passed.
  - SQL artifact: `hudoorak-identity-migration-sql`, artifact ID `17141138901`, package digest `sha256:d9b68f20c58126153b74d43920d7d80e4c4a2f7ee96d819a5f854dd3d6dc4e7c`.

- Identity Contract and Foundation Tests — run **#239**, workflow ID `50107807593`: **success**.
  - Identity contract invariants passed.
  - OpenAPI 3.1 validation passed.
  - Identity module compilation passed.
  - Identity foundation unit tests passed.
  - Tenant-context executable contract checks passed.

The four Tenant Isolation expected failures remain open and are not counted as successful security coverage. The six skipped tests are pre-existing, explicitly skipped tests outside the repository-specific test set; all new repository and UoW PostgreSQL tests ran successfully.

### Scope and safety boundary

This closure covers repository interfaces/adapters and their shared transaction boundary only. It does not implement the higher-level FastAPI SessionStore/SessionAuthenticator request flow, RBAC authorization, trusted tenant-context provenance, or full Tenant Isolation.

The migration candidate remains on the separate review branch. It has not been merged into the base feature branch or applied to any persistent developer, staging, or production database. No persistent roles, grants, RLS policies, or runtime credentials were changed.

**Final stage status: HUD-BE-04.45 CLOSED — IMPLEMENTATION AND DISPOSABLE-CI VERIFICATION COMPLETE.**
