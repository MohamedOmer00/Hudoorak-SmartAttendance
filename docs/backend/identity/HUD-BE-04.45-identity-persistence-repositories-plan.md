# HUD-BE-04.45 — Identity Persistence Repositories and Transaction Boundary

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 — Identity persistence |
| Status | INTERFACE DESIGN REVIEW COMPLETE — IMPLEMENTATION NOT STARTED |
| Depends on | HUD-BE-04.42 contract v1.0; HUD-BE-04.43 ORM foundation; HUD-BE-04.44 migration candidate |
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

## 4. Design decisions required before implementation

### 4.1 Repository ownership and UoW composition

The current concrete SqlAlchemyIdentityUnitOfWork exposes a session property, while the domain-facing UnitOfWorkPort does not expose repository accessors or a SQLAlchemy Session.

The next design review must choose one explicit boundary. Preferred approach:

- define small repository protocols in the identity ports package;
- expose repository properties through the application-facing UnitOfWork protocol;
- construct SQLAlchemy repository adapters from the one Session owned by SqlAlchemyIdentityUnitOfWork;
- ensure all repositories in the bundle share that exact Session;
- keep the SQLAlchemy Session type out of domain/application contracts.

Do not make application services depend directly on SqlAlchemyIdentityUnitOfWork.session. Any alternative must prove the same-session guarantee and preserve dependency inversion.

### 4.2 Repository surfaces

Avoid a generic CRUD repository. Define purpose-specific methods needed by the accepted use cases.

Initial candidates for review:

| Repository | Initial responsibilities |
|---|---|
| User | Load by ID; load for an approved authentication/activation flow; insert; perform guarded status transitions |
| Membership | List a User's Memberships; load one Membership by both User ID and Membership ID; reload current Organization/Branch eligibility |
| IdentitySession | Insert session digest; resolve by digest; load by session/User pair; compare-and-set selected Membership context/version; list active sessions; revoke one or all sessions |
| UserContact | Insert pending contact; load by User/channel; atomically claim a verified normalized contact; retire or change primary contact under accepted invariants |

The methods and returned domain records must be finalized against the existing application use cases before code is written. Do not add speculative methods merely because a table has a column.

### 4.3 Identity and scope mapping

- Map domain User/Session/Membership references to PostgreSQL UUID values at the infrastructure edge.
- Map Organization/Branch references to their existing INTEGER keys without changing their public domain representation.
- Membership resolution must use both user_id and membership_id; never resolve a Membership by identifier alone for an authenticated request.
- Branch-scoped Membership reads must prove the Branch belongs to the same Organization.
- User status, Membership status, Organization status, Branch status, Session status, expiry, and revocation must be reloaded from persistence; do not trust cached client claims.

### 4.4 Session context and concurrency

- A Session context change uses compare-and-set on the expected context_version.
- A successful change increments context_version exactly once and returns the new descriptor.
- A stale version produces a domain Conflict and must not partially modify the Session.
- Session lookup uses a digest derived from the presented high-entropy credential; only the digest is queried.
- Session revocation and account closure must be transactionally consistent with the accepted session lifecycle contract.
- Concurrent duplicate credential creation, selected-Membership switching, and revocation must have explicit tests.

### 4.5 Contact claims

- Pending duplicate contacts remain possible until verification/claim.
- Verified, current normalized email and phone values are globally unique per channel.
- Primary contact uniqueness is per User and channel.
- The repository must map the named unique-index conflict to a domain Conflict without swallowing unrelated integrity failures.
- The application layer remains responsible for email normalization (including IDNA policy), E.164 phone normalization, verification proof, and the active-User verified-contact invariant.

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

## 6. Test strategy

All PostgreSQL integration tests must use the workflow's explicitly disposable, allow-listed PostgreSQL service. Do not target hudoorak_dev, staging, or production.

Required coverage:

1. Repository adapters share the exact Session enlisted by one Unit of Work.
2. Closing/rolling back the UoW closes the Session and does not leak transaction-local settings to a pooled connection.
3. User and Membership reads enforce the requested ownership pair.
4. Membership resolution reloads current state and rejects suspended/ended Memberships and unusable Organization/Branch parents.
5. Session digest lookup never requires or stores raw credentials.
6. Session context compare-and-set accepts the expected version, increments once, and rejects stale versions without partial writes.
7. Individual and global Session revocation are idempotent and respect the except_session_id rule.
8. Verified-contact claims enforce global uniqueness under concurrent transactions; pending duplicates remain allowed.
9. Primary-contact changes preserve one verified, current primary per User/channel.
10. Constraint failures map to the correct domain Conflict while unrelated integrity failures are not misclassified.
11. Multi-repository use cases commit atomically and roll back every write after an injected failure.
12. Membership scope behavior continues to rely on the PostgreSQL Exclusion Constraint verified in HUD-BE-04.44.

Test execution under a disposable schema owner is for adapter correctness only. It must not be represented as proof that the eventual runtime role has the correct grants or tenant isolation. Runtime privileges require a separate explicit review.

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

HUD-BE-04.45 may close only when:

- repository protocols are narrowly scoped and documented;
- SQLAlchemy adapters implement them without leaking ORM objects;
- the UnitOfWork protocol/composition guarantees one shared Session for all repositories;
- domain-to-database identifier mapping is strict and covered by tests;
- session and contact concurrency semantics are proved against disposable PostgreSQL;
- multi-repository transaction commit/rollback tests pass;
- all new CI checks pass;
- documentation accurately distinguishes adapter correctness from runtime authorization and tenant isolation.

**Current status: plan opened. The first implementation gate is to finalize repository interfaces and UoW composition before writing persistence adapter code.**
