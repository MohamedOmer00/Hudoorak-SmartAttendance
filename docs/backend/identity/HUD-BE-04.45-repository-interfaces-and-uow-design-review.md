# HUD-BE-04.45.01 — Repository Interfaces and Unit of Work Design Review

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04.45 — Identity Persistence Repositories |
| Status | CLOSED — DESIGN, IMPLEMENTATION, AND FINAL CI VERIFICATION COMPLETE |
| Review date | 2026-12-17 |
| Depends on | HUD-BE-04.42 v1.0; HUD-BE-04.43; HUD-BE-04.44 |
| Branch | feature/hudoorak-identity-migration-candidate |
| Candidate schema head | 20261217_idn01 |
| Database changes | None |

## 1. Review conclusion

The design review is complete and the implementation now follows the approved shape on the isolated candidate branch. Four purpose-specific repository Protocols are composed through an `IdentityPersistenceUnitOfWorkPort`. All SQLAlchemy repository adapters receive the exact one Session owned by `SqlAlchemyIdentityUnitOfWork`; the public Session/Connection accessors have been removed. Repositories return immutable domain records, never ORM entities.

Two contract mismatches identified in the review have been resolved by ADR `HUD-BE-04.45-ADR-001`: assurance_context is persisted per Session as a required bounded server-derived label, and `SessionSummary.last_seen_at` is optional to match the nullable database column.

Implementation code and tests are committed as Git objects to this review branch. Full CI verification of the amended migration and repository implementation is still required before closing HUD-BE-04.45.

## 2. Findings in the existing contracts

### 2.1 UnitOfWorkPort is missing the repository composition surface

Current `UnitOfWorkPort` exposes enter/exit, commit/rollback, `bound_subject`, and tenant-context binding. It does not expose repositories or a flush operation.

The concrete `SqlAlchemyIdentityUnitOfWork` exposes `session` and `connection` properties. This is useful for infrastructure tests, but exposing `session` to application services would leak SQLAlchemy into the application boundary.

**Decision:** preserve the existing generic UnitOfWorkPort and add a narrower `IdentityPersistenceUnitOfWorkPort` that extends it with typed repository properties and `flush()`. Do not add SQLAlchemy Session to any application-facing Protocol.

### 2.2 Existing service ports are not repository contracts

`MembershipContextPort`, `SessionAuthenticatorPort`, and `SessionStorePort` describe application-facing capabilities. They are not safe substitutes for repository interfaces:

- MembershipContextPort resolves an authorized active context and verifies Organization/Branch eligibility. Those are application-level guarantees, not plain CRUD.
- SessionAuthenticatorPort authenticates a raw presented credential. The repository must never receive the raw secret.
- SessionStorePort.create currently omits the credential digest and expiry inputs required by the physical identity_sessions row. It also exposes a use-case-level API, not a persistence contract.

**Decision:** create repository protocols separately from these service ports. Application services compose repository calls and enforce business/security policy. Do not make SQLAlchemy repository classes implement the high-level ports directly unless a separate adapter explicitly composes the policy and persistence operations.

### 2.3 Domain records are not yet sufficient for persistence snapshots

The current domain layer has useful lightweight objects such as `MembershipSummary`, `ActiveMembershipContext`, `SessionDescriptor`, and `SessionSummary`, but they do not represent all persisted state needed by repository operations.

Add small immutable framework-free records in a dedicated domain records module before implementing adapters:

- `UserRecord` and a restricted `UserAuthenticationRecord` for password-verification use only;
- `MembershipRecord` containing the membership lifecycle and explicit scope data;
- `IdentitySessionRecord` containing session state, timestamps, selected Membership, and context version;
- `UserContactRecord` containing channel/value/verification/primary/retirement state.

Repositories return these records or existing domain value objects, never ORM model instances or lazy relationships. Credential/password-bearing records must suppress sensitive values from repr and must not be logged.

### 2.4 Session contract mismatches block the high-level SessionStore adapter

Two concrete mismatches exist:

1. `SessionDescriptor` and `SessionStorePort.create()` carry `assurance_context`, but the accepted HUD-BE-04.42 persistence contract and `identity_sessions` ORM/migration contain no `assurance_context` column. Do not silently discard this value or invent a database mapping. Before implementing SessionStore/SessionAuthenticator adapters, amend the relevant domain/service contract to decide whether assurance context is persisted per Session or is supplied by a separate trusted security context.
2. `SessionSummary.last_seen_at` is non-nullable in the domain type, while `identity_sessions.last_seen_at` is nullable in the accepted schema. Align the domain type to `datetime | None`, or formally make the database field non-null and update the contract/migration before there is persistent data. The recommended low-risk choice is to make the domain field optional because the accepted persistence contract permits NULL.

The repository can still be designed around the actual table fields, but these mismatches must be resolved before high-level session-service adapters are released.

### 2.5 Raw credential boundary

`SessionCredential` represents the raw client secret. The persistence table stores only the 32-byte SHA-256 digest.

**Decision:** add a distinct typed digest value object (for example, `SessionCredentialDigest`) and hash the raw credential in the authentication/session application boundary. Repository lookup accepts only the digest type or its exact bytes value. A repository method must never accept `SessionCredential` or log its value.

### 2.6 Membership role labels are not Membership persistence data

`MembershipSummary` has `role_labels`, but Membership itself does not grant RBAC authority and the current Membership table does not store role labels.

**Decision:** a Membership repository does not query or synthesize RBAC permissions. Its summary may leave `role_labels=()`; an application query/service may enrich the display model through a separate, independently authorized RBAC port.

## 3. Proposed repository ports

Place the interfaces in a dedicated module such as `backend/modules/identity/ports/repositories.py`. Keep the method surface purpose-specific and small; do not introduce a generic CRUD abstraction.

### 3.1 UserRepositoryPort

Initial responsibilities:

- `get_by_id(user_id) -> UserRecord | None`
- `get_for_authentication(user_id) -> UserAuthenticationRecord | None`
- `add(new_user) -> UserRecord`
- `transition_status(user_id, expected_status, new_status, timestamps) -> UserRecord | None`

The authentication-specific result exposes a PasswordHash only to the authentication use case. General profile reads must not return password verifier material.

### 3.2 MembershipRepositoryPort

Initial responsibilities:

- `list_for_user(user_id) -> Sequence[MembershipRecord]`
- `get_for_user(user_id, membership_id) -> MembershipRecord | None`
- `add(new_membership) -> MembershipRecord`
- `transition_status(user_id, membership_id, expected_status, new_status, lifecycle_data) -> MembershipRecord | None`

Every owner-specific read/update filters by both User ID and Membership ID. Never load a Membership by its ID alone and then trust the caller to establish ownership.

The MembershipContext application service uses this repository plus current Organization/Branch eligibility facts to produce the existing `ActiveMembershipContext`. It rejects suspended/ended Memberships and unusable parent records. It does not merge authority from other Memberships.

### 3.3 IdentitySessionRepositoryPort

Initial responsibilities:

- `add(new_session)`
- `get_active_by_digest(digest, now) -> IdentitySessionRecord | None`
- `get_for_user(user_id, session_id) -> IdentitySessionRecord | None`
- `compare_and_set_membership_context(user_id, session_id, expected_version, new_membership_id, now) -> IdentitySessionRecord | None`
- `list_active_for_user(user_id, now) -> Sequence[IdentitySessionRecord]`
- `revoke_for_user(user_id, session_id, revoked_at) -> bool`
- `revoke_all_for_user(user_id, revoked_at, except_session_id=None) -> int`

The context change must be one conditional UPDATE using User ID, Session ID, expected context version, active Session state, and expiry. Increment context_version exactly once. A zero-row result is stale/not-current and maps to a non-disclosing domain outcome.

Credential lookup uses the digest only. Active/expiry checks happen at the database query boundary and are revalidated by the application policy. The selected Membership composite FK remains the final same-User referential guarantee; the repository must additionally query with owner scoping.

### 3.4 UserContactRepositoryPort

Initial responsibilities:

- `add_pending(new_contact) -> UserContactRecord`
- `list_for_user(user_id, channel=None) -> Sequence[UserContactRecord]`
- `claim_verified(user_id, contact_id, normalized_value, verified_at) -> UserContactRecord`
- `set_primary(user_id, channel, contact_id) -> UserContactRecord`
- `retire(user_id, contact_id, retired_at) -> bool`

The application service owns email/IDNA and E.164 normalization, verification proof, and contact-change policy. The repository persists the supplied normalized value and lets the database's named partial unique indexes arbitrate races.

Changing primary contact is one transaction. Lock the parent User row to serialize primary-contact changes for that User, clear the prior primary, then set the target contact as primary after verifying it belongs to that User, is verified, and is not retired. The database CHECK and partial unique index remain authoritative.

## 4. Proposed Unit of Work composition

### 4.1 Application-facing protocol

Keep the broad `UnitOfWorkPort` available for existing use cases. Add:

```python
class IdentityPersistenceUnitOfWorkPort(UnitOfWorkPort, Protocol):
    @property
    def users(self) -> UserRepositoryPort: ...

    @property
    def memberships(self) -> MembershipRepositoryPort: ...

    @property
    def sessions(self) -> IdentitySessionRepositoryPort: ...

    @property
    def contacts(self) -> UserContactRepositoryPort: ...

    def flush(self) -> None: ...
```

The exact import placement must avoid circular imports: repository Protocols can live in `ports/repositories.py`; the composed UoW Protocol can live in a dedicated `ports/unit_of_work.py` or after the repository Protocol declarations. Do not import infrastructure adapters into the ports package.

### 4.2 SQLAlchemy adapter

The concrete SQLAlchemy Unit of Work performs this sequence:

1. Create exactly one SQLAlchemy Session from the injected session factory.
2. Begin exactly one transaction and pin the Connection enlisted by that Session.
3. Construct User, Membership, IdentitySession, and UserContact repository adapters, passing the same Session instance to each.
4. Expose repository properties only while the UoW is active.
5. Implement `flush()` by calling the same Session's flush; it must not commit.
6. Bind tenant context only after the server has authenticated the Session, reloaded the selected Membership, validated the User/Organization/Branch states, and built the trusted AuthorizationSubject.
7. On normal context exit, commit once. On an exception, roll back once. Always close the Session and clear in-memory context references.
8. Once committed, rolled back, or closed, no repository property or flush/commit/bind operation may be used.

The SQLAlchemy Session and Connection remain private implementation details. Repository constructors accept a Session; they do not accept an Engine, sessionmaker, URL, or UoW factory. Repository instances do not create or close Sessions.

### 4.3 Intended application usage

```python
with identity_uow_factory() as uow:
    user = uow.users.get_for_authentication(user_id)
    membership = uow.memberships.get_for_user(user_id, membership_id)
    # Application service validates state and creates AuthorizationSubject.
    uow.bind_tenant_context(subject)
    # Other operations use uow.sessions / uow.contacts through this same UoW.
    uow.flush()  # optional early constraint check; transaction remains open
# One commit occurs on normal exit. Any uncaught exception rolls everything back.
```

No application service uses `uow.session` or opens a second Engine connection.

## 5. Transaction and integrity-error policy

- Repository methods never commit or roll back.
- The application use case owns the complete transaction.
- Use `flush()` to surface database constraints before returning a success result; it is not a commit.
- For expected uniqueness/constraint conflicts that must be translated while preserving the outer transaction, execute the risky statement/flush inside a SQLAlchemy nested transaction (savepoint). Inspect SQLSTATE and the exact named constraint before mapping it to Conflict.
- Do not map all IntegrityError instances to Conflict. Distinguish expected unique conflicts, Exclusion Constraint violations, FK ownership failures, CHECK violations, and unexpected infrastructure errors.
- The repository must return immutable records; do not return ORM entities or lazy-loaded relationships beyond the UoW lifetime.

Known PostgreSQL identifiers that require explicit handling include:
- Membership scope conflict: SQLSTATE 23P01, constraint excl_memberships_user_org_scope.
- Verified email/phone claims: unique constraints/indexes uq_user_contacts_verified_email and uq_user_contacts_verified_phone.
- Primary contact: uq_user_contacts_primary_per_channel.
- Membership and Session ownership violations: the corresponding named composite foreign keys.

A failed repository write must not leave the SQLAlchemy Session in an unusable transaction state if the application intends to translate the error and continue. Use a savepoint for explicitly recoverable conflicts; otherwise allow the error to escape and roll back the whole UoW.

## 6. Strict identifier mapping

Domain-facing references remain opaque strings. Convert them only inside the SQLAlchemy adapters:

- User, Membership, Session, Contact IDs -> PostgreSQL UUID.
- Organization and Branch IDs -> existing INTEGER columns.

The mapping helpers must reject malformed values, booleans, empty strings, whitespace, non-ASCII numeric representations, overflow, and non-positive Organization/Branch IDs. Do not silently convert arbitrary strings or guess which identifier type was intended. Convert database identifiers back to canonical string references.

Add focused tests for canonical valid UUIDs, malformed UUIDs, valid positive base-10 INTEGER references, and invalid values such as `"01"`, `"+1"`, Arabic-Indic digits, negative values, booleans, and out-of-range integers. If the project later chooses a different public identifier encoding, update this mapping boundary explicitly rather than changing database key types implicitly.

## 7. Security and authorization boundaries

- Authentication begins with a raw credential at the application boundary, derives the digest, then queries the repository. No raw credential enters SQLAlchemy models, repository method arguments, logs, or database statements.
- The Session, User, Membership, Organization, and Branch are reloaded from trusted persistence. Client claims do not establish these IDs or statuses.
- Membership reads and state changes use User-owned predicates.
- Membership remains separate from RBAC. The repository must not assign or union roles.
- Tenant-context GUCs are transaction-local transport, not proof of trusted provenance. Existing tenant-isolation gaps remain open. Do not enable runtime access or make security claims based solely on this UoW.
- New repository tests use only an explicitly allow-listed disposable local PostgreSQL database.

The existing UoW PostgreSQL integration tests currently require a direct hudoorak_app login and were skipped in the latest Backend Attendance run because that test credential/URL was not configured. They are not evidence of a completed real-role repository test. The new repository tests must run under a dedicated, minimally privileged CI-only test identity on the disposable service, with no changes to persistent runtime-role grants. This verifies repository/UoW behavior without falsely claiming that production runtime privileges or tenant isolation have been completed.

## 8. Required repository/UoW test matrix

1. All four repositories are constructed once per UoW and share the exact same Session.
2. Each repository uses the Session's enlisted PostgreSQL backend PID; no independent Engine connection is opened.
3. Repositories are inaccessible before enter and after commit/rollback/close.
4. Normal exit commits all repository writes once.
5. An exception in a second repository write rolls back the first repository write.
6. Explicit flush surfaces a named integrity conflict without committing.
7. A recoverable known conflict inside a savepoint leaves the outer transaction usable.
8. User authentication reads expose only the authentication-specific PasswordHash record.
9. Membership owner filters reject cross-User lookups without disclosing existence; Organization/Branch status is reloaded.
10. Session digest lookup, expiry filtering, stale context-version compare-and-set, individual revocation, and global revocation are tested concurrently where applicable.
11. Contact claim races allow only one verified owner; pending duplicates remain allowed.
12. Concurrent primary-contact switches preserve one verified current primary per User/channel.
13. Strict UUID/INTEGER mapping tests pass.
14. Tenant-context settings clear after commit/rollback and never leak when the same physical connection returns to the pool.
15. All tests run only on the disposable, explicitly allow-listed PostgreSQL service.

## 9. Resolved blockers and verification gate

### Resolved design conflicts

- `assurance_context`: resolved by ADR-001, persisted as `VARCHAR(64) NOT NULL` with a non-whitespace check, server-derived only.
- `last_seen_at`: retained nullable in PostgreSQL and changed to `datetime | None` in the SessionSummary/domain record.
- Raw credential: separate `SessionCredentialDigest`; application boundary issues a random 256-bit token and computes SHA-256 before persistence.
- Repository/UoW composition: four repository Protocols plus typed accessors and `flush()` on `IdentityPersistenceUnitOfWorkPort`; raw Session/Connection are private.
- Test-role gap: CI defines a dedicated minimally privileged `hudoorak_identity_repo_test` role and URL on the disposable database.

### Implemented

- Immutable User, Membership, Session, and Contact persistence records/commands.
- Strict UUID/INTEGER mapping helpers.
- Four SQLAlchemy adapters.
- Owner-scoped Membership/Session operations and current-state eligibility checks.
- User/Membership lifecycle transition guards, including same-UoW revocation of active Sessions on User suspension/closure.
- Session credential rotation, expected-digest compare-and-set, replay rejection, and concurrent rotation race tests.
- Contact verification claim, primary selection, retirement, and last-verified-contact protections, with concurrent primary-switch tests.
- Savepoint-based handling for known recoverable integrity conflicts.
- Same-Session/same-backend PostgreSQL tests and multi-repository rollback tests.

### Verification completed

Candidate-head baseline commit `18ae7393c5fa56059e9d6776794742827b517371` passed both required workflows:

- Backend Attendance Tests run **#189** (`50107180921`): success. This includes Alembic offline SQL rendering, restricted-role migration upgrade, ORM metadata drift check, dedicated least-privilege repository test role, complete unit/PostgreSQL integration discovery, and empty-only downgrade/re-upgrade on disposable PostgreSQL.
- Identity Contract and Foundation Tests run **#237** (`50107180806`): success. This includes contract invariants, OpenAPI 3.1 validation, module compilation, identity foundation tests, and tenant-context executable contract checks.

The older HUD-BE-04.44 run #179 is superseded for this amended schema by candidate-head run #189. A follow-up candidate adds same-UoW Session revocation on User suspension/closure and PostgreSQL concurrency tests for primary-contact switching and Session rotation. The final candidate-head CI run remains pending for those follow-up changes. No persistent database, production migration, or runtime grants were changed.

## 10. Final recommendation

Adopt the four purpose-specific repositories composed by one IdentityPersistenceUnitOfWorkPort. Keep the SQLAlchemy Session private to the infrastructure adapter and inject that exact Session into every repository. Preserve the existing UnitOfWorkPort and the current tenant-context binding behavior; extend the interface instead of replacing it.

This is the smallest design that preserves dependency inversion, atomic multi-repository operations, same-connection tenant-context binding, and clear security ownership.

**HUD-BE-04.45 DESIGN REVIEW AND IMPLEMENTATION: CLOSED.** Final candidate commit `732b6a111a0dcb6564e0a7ab85297de0482dfdd5` passed Backend Attendance run #191 and Identity Contract run #239. All four repositories share one UnitOfWork Session and transaction; the approved lifecycle and concurrency behaviors are covered by the passing PostgreSQL tests. This does not implement or activate the high-level SessionStore/SessionAuthenticator request flows, nor does it authorize merging or applying the identity migration to a persistent database.
