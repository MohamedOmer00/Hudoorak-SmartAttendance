# HUD-BE-04.42 — Physical User / Session / Membership Schema Review

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 |
| Version | 0.1 |
| Status | STRUCTURAL REVIEW COMPLETED WITH REQUIRED AMENDMENTS; NOT PHYSICAL-SCHEMA APPROVAL |
| Reviewed baseline | PR #15 — HUD-BE-04.41, head `0e2b187e191051108d218c61271c10d75fc14b2b` |
| Target database | PostgreSQL 18.x |
| Scope | Physical structure for `identity.users`, `identity.user_contacts`, `identity.memberships`, and `identity.sessions` |
| Explicit exclusions | No ORM, Alembic revision, SQL execution, database change, role grant, RLS, SECURITY DEFINER object, route, cookie policy, or runtime activation |

## 1. Executive decision

The proposed User / Session / Membership physical structure is **viable as a design direction**, and it preserves the accepted logical boundary:

- `User` is global and is not owned by an Organization or Branch.
- `Membership` is one User's explicitly scoped relationship with one Organization, optionally restricted to exactly one Branch.
- `Session` belongs to one User and can select at most one tenant Membership.
- The Session-to-Membership relation must prove that the selected Membership belongs to the same User.
- Platform authority is not inferred from a missing tenant Membership.
- New identity-owned keys use UUIDv4; existing Organization and Branch keys remain INTEGER.

The current proposal is **not ready for physical approval or implementation**. It contains several cross-document naming differences, incomplete database checks, an incomplete supporting-index plan, and unresolved lifecycle/coexistence decisions. Those issues can be corrected in design without changing the accepted logical baseline.

This review closes only the first-pass engineering consistency review. It does not close Gate B, authorize ORM/DDL, or resolve the separate pre-tenant bootstrap security boundary.

## 2. Evidence reviewed

The review compared:

1. `HUD-BE-04.41-user-session-membership-persistence-and-session-policy-design-v0.1.md` (PR #15).
2. `HUD-BE-04.10-rg04-postgresql-physical-erd-and-constraint-proposal-v0.1.md`.
3. `HUD-BE-04.16-rg04-membership-scope-and-uniqueness-proposal-v0.1.md`.
4. Existing SQLAlchemy models:
   - `backend/models/organization.py`
   - `backend/models/branch.py`
   - `backend/models/student.py`
5. Existing migration:
   - `migrations/versions/20261211_add_gate_attendance_and_audit.py`

The review is documentation and source inspection only. No local PostgreSQL database was queried or modified in this review.

## 3. Findings and required amendments

### PSR-01 — Canonical database vocabulary is inconsistent (HIGH)

The three design artifacts do not use one canonical physical vocabulary:

| Concept | HUD-BE-04.10 / 04.16 | HUD-BE-04.41 |
|---|---|---|
| Membership scope values | `organization`, `branch` | `ORGANIZATION`, `BRANCH` |
| Membership state column | `lifecycle_state` | `membership_state` |
| Contact channel values | `phone`, `email` | `PHONE`, `EMAIL` |
| Contact verification representation | `verified_at` only | `verification_state` plus `verified_at` |

PostgreSQL string comparisons are case-sensitive. These are not harmless editorial differences; they affect CHECK constraints, partial-index predicates, SQLAlchemy Enum/string values, data migrations and tests.

**Required amendment:**

- Define one canonical column name for Membership state and use it in every physical-design artifact.
- Use one exact case and one controlled vocabulary for all stored string values.
- Prefer lower-case persisted values for consistency with the existing Organization and Branch status values (`active`, `inactive`, `suspended`) and with HUD-BE-04.10 / 04.16. Python enums may expose upper-case member names while persisting lower-case values.
- Explicitly mark old proposals as superseded where necessary; do not leave two apparently current definitions.

Recommended canonical vocabulary, subject to the lifecycle decision in step 3 of the work order:

- Membership scope: `organization`, `branch`.
- Contact channel: `phone`, `email`.
- Contact verification: `pending`, `verified`, `rejected`.
- Membership lifecycle values must not be frozen until institutional approval.

### PSR-02 — Membership lifecycle and uniqueness are still conditional (BLOCKER TO FINAL INDEX APPROVAL)

HUD-BE-04.16 recommends that a suspended-but-not-ended Membership remains a current relationship and continues to occupy its uniqueness slot. It also recommends that one Organization-scoped Membership may coexist with multiple Branch-scoped Memberships for the same User and Organization.

The candidate partial indexes use `ended_at IS NULL`:

- unique `(user_id, organization_id)` for Organization scope;
- unique `(user_id, organization_id, branch_id)` for Branch scope.

This predicate is coherent **only if** the institution accepts the definition that all non-ended states—including suspended—remain current. It also permits Organization/Branch coexistence and multiple current Branch memberships. Those are institution-owned policy facts, not deductions from the logical model.

**Required amendment:**

- Preserve the two indexes as candidates, not approved DDL.
- Record an explicit decision for Organization/Branch coexistence and multiple Branch memberships.
- Define which lifecycle states count as current, how reactivation works, whether an ended relationship can ever be reopened, and how transfer/rehire is represented.
- Only then freeze the state CHECK and partial-index predicates.
- Do not treat `ended_at` as the entire lifecycle model. The state/timestamp consistency rule must be explicit, for example: ended state requires `ended_at IS NOT NULL`; every non-ended state requires `ended_at IS NULL`, if that is the approved lifecycle.

### PSR-03 — Session ownership composite foreign key is the correct control (PASS WITH REQUIRED DETAIL)

The proposed Session foreign key:

```sql
FOREIGN KEY (user_id, selected_membership_id)
REFERENCES identity.memberships (user_id, membership_id)
ON DELETE RESTRICT
```

is the right database-level defense against a Session selecting another User's Membership. The referenced relation must expose an exact unique key on `(user_id, membership_id)`; the fact that `membership_id` is independently a primary key does not remove the need to define the referenced composite key for this composite FK.

The Session context-shape CHECK must also require:

- `none` → selected Membership is NULL;
- `tenant_membership` → selected Membership is NOT NULL;
- `platform` → selected Membership is NULL.

The allowed context-kind set itself must be checked. A missing Membership must never be interpreted as Platform authority.

**Required amendment:** include the exact named composite unique constraint, the composite FK, the complete context-kind CHECK, and a PostgreSQL test for all three valid shapes plus every invalid combination.

### PSR-04 — Legacy Branch composite key is present in the migration chain (PASS)

The existing source and migration were checked:

- `backend/models/branch.py` declares `UNIQUE (organization_id, id)`.
- `20261211_add_gate_attendance_and_audit.py` adds the named constraint `uq_branches_org_id_id`.
- The same migration adds `uq_students_org_branch_id_id`.

Therefore the proposed Membership composite FK to `branches(organization_id, id)` has an existing referenced candidate key in the Gate Attendance migration chain. Preserve the INTEGER key types. Do not add a duplicate Branch unique constraint in the identity migration.

The identity migration must depend on the migration that establishes these candidate keys. A migration-order check must fail clearly if that prerequisite is absent.

### PSR-05 — Contact verification state and timestamp need a single invariant (HIGH)

HUD-BE-04.10 represents verification using `verified_at`; HUD-BE-04.41 adds `verification_state` with PENDING / VERIFIED / REJECTED. Both can work, but the relationship must be made explicit.

**Required amendment:**

- Keep `verification_state` if REJECTED is a persisted business outcome; otherwise document why it is represented elsewhere.
- Enforce `verification_state = verified` if and only if `verified_at IS NOT NULL`.
- Enforce that `is_primary = TRUE` only when the contact is verified and not retired.
- Keep the verified, non-retired global unique index on `(channel, canonical_value)`; it must not depend on User account state.
- Keep the partial unique index that allows at most one primary verified, non-retired contact per User/channel.
- Add a non-partial User-leading lookup/FK-support index, such as `(user_id, channel, retired_at)`.

Canonicalization remains a service contract, not a side effect of a case-insensitive database collation: phone is E.164 with an explicitly supplied region for national input; email is case-insensitive under the approved Hudoorak canonicalization rules; display values are preserved; provider-specific aliases are not collapsed. Ownership proof, release/recovery, collision handling and privacy controls remain open.

### PSR-06 — Several proposed checks are described but not fully specified (HIGH)

The physical contract should include named and testable CHECK constraints for the following, once the relevant state vocabulary is approved:

**User**
- Positive `credential_version`.
- Allowed `account_state` values only after the account transition vocabulary is approved.
- Consistency of `suspended_at` / `disabled_at` with account state, only after the transition matrix is accepted.

**UserContact**
- Channel is one of the canonical values.
- Verification state / verified timestamp consistency.
- A primary contact must be verified and not retired.
- Digest/proof material is not stored in this table.

**Membership**
- Scope is one of the canonical values.
- Organization scope has NULL Branch; Branch scope has a non-NULL Branch.
- The Branch composite FK proves Organization consistency.
- Lifecycle state / ended timestamp consistency, after institutional approval.

**Session**
- Both token verifiers are exactly 32 bytes if SHA-256 remains the approved verifier.
- `context_version >= 0`; `secret_version > 0`; `credential_version > 0`.
- Allowed context-kind values and context-shape consistency.
- `issued_at < absolute_expires_at`.
- `idle_expires_at <= absolute_expires_at`.
- Revocation timestamp and reason are either both NULL or both present, after the reason vocabulary is approved.
- Secret digest is unique.

Checks cannot enforce cross-row or time-varying facts such as current User credential version, active Organization/Branch status, Membership state, server-authoritative current time, or monotonically increasing context version. Those remain transactional service invariants with integration tests.

### PSR-07 — Supporting indexes do not yet cover all history/FK access paths (MEDIUM)

A partial unique index containing only current Membership rows does not efficiently cover queries that list all historical Memberships or database FK checks for all Membership rows. Similarly, the contact ownership unique index is not a User-leading index.

**Required amendment:**

- Add a non-partial index beginning with `memberships.user_id` for the user's Membership list and FK checks, for example `(user_id, created_at DESC)`.
- Add a non-partial index beginning with `user_contacts.user_id`, such as `(user_id, channel, retired_at)`.
- Retain the Session index beginning with `user_id` for user-owned session listing and FK checks.
- Retain an index beginning with `selected_membership_id` for session revocation by Membership.
- Confirm index column order against actual list/revoke query plans before DDL.
- Avoid adding redundant indexes where a primary/unique index already covers the leading access path.

### PSR-08 — Organization and Branch lifecycle status must be checked by the resolver (HIGH)

Existing Organization and Branch models use `active`, `inactive`, and `suspended`. A Membership row can be ACTIVE while the parent Organization or selected Branch is suspended/inactive.

A Membership-only lookup is therefore insufficient.

**Required amendment:** the trusted resolver must validate, in the same transaction and after locking/revalidation where required:

1. User is eligible and its credential version matches the Session snapshot.
2. Session is active and not expired or revoked.
3. Selected Membership belongs to the User and is in the approved authorizing state.
4. Organization is in an allowed state.
5. For Branch scope, Branch belongs to that Organization and is in an allowed state.
6. The requested resource is within the exact selected scope.
7. Authorization is resolved separately from Membership existence.

The Organization/Branch state-to-access mapping must be explicit and tested; do not assume all non-active states mean the same thing.

### PSR-09 — Cross-row transitions require a canonical lock order (HIGH)

The following transitions race with one another:

- selecting a Membership and rotating the Session credential/context;
- suspending or ending a Membership and revoking every Session selected to it;
- suspending a User or changing credential version and invalidating Sessions.

The document requires atomic updates but does not yet fix one lock order. Different lock orders can create deadlocks or stale-session windows.

**Required amendment before ORM implementation:**

- Define one canonical lock order for shared identity mutations, preferably `User → Membership → Session` where those rows are involved.
- Context selection must lock/re-read the Membership and Session in that order, compare the expected context version, and increment it exactly once.
- Membership suspension/ending must lock the Membership, then its selected Sessions in stable Session-ID order, revoke them and write mandatory audit records in the same transaction.
- Password change/recovery must lock the User before affected Sessions and update credential version / revocations atomically.
- Re-read the relevant state after locks are acquired. Do not authorize from an earlier unlocked read.
- Add concurrent PostgreSQL tests for context-switch versus Membership suspension, User credential reset versus request authentication, and revocation versus secret rotation.

This is a candidate transaction contract, not an instruction to implement it before the pre-tenant and lifecycle decisions are closed.

### PSR-10 — Platform context stays separate from tenant Membership authorization (PASS WITH RESTRICTION)

The logical model correctly states that Platform is not a tenant Membership. The proposed `selected_context_kind = platform` value may identify the intended resolver path, but it cannot grant Platform authority and must never be accepted by the tenant Membership resolver.

Until AUTH-OPEN-12 approves the Platform principal and grant model:

- Platform-protected operations remain unavailable/fail closed.
- The tenant Membership resolver rejects Platform context.
- No null Organization/Branch Membership is created.
- No Platform grant or permission table is introduced by this schema increment.

### PSR-11 — Global identity audit is a physical dependency (BLOCKER TO FINAL SCHEMA APPROVAL)

User creation, sign-in/session changes, contact changes and other global identity actions may occur before a User has an Organization Membership. The current legacy audit schema required an Organization; the owner accepted a scope-aware audit direction, but Security/Audit review remains outstanding.

Before global identity writes are activated, the physical audit contract must support PLATFORM events atomically with the identity transaction and must define who can read those events. Do not fabricate an Organization ID, use a sentinel tenant, or defer mandatory audit writes without an approved outbox/atomicity design.

### PSR-12 — Pre-tenant bootstrap remains deliberately outside this review (BLOCKER TO ORM)

Session digest, User and selected Membership must be resolved before tenant context exists. Tenant GUCs cannot bootstrap their own trust. PR #12 has already demonstrated that a direct `hudoorak_app` login can set arbitrary custom GUC values; therefore an ordinary caller-set tenant GUC is not proof of identity or authorization.

This review records the dependency but does not select a bootstrap mechanism. Step 2 of the work order must make that decision through a dedicated security review. No broad identity-table SELECT grant, owner/superuser/migrator runtime connection, or unreviewed SECURITY DEFINER object is approved here.

### PSR-13 — Credential storage is not part of these four tables (PASS WITH EXPLICIT GAP)

HUD-BE-04.41 intentionally leaves password credential material to the AUTH-OPEN-06 design. The four-table proposal is consequently not a complete sign-in persistence schema. Do not add password fields to `identity.users` merely to make authentication appear complete.

Before authentication persistence can be implemented, AUTH-OPEN-06 must specify the credential relation, Argon2id parameters/storage format, rehash policy, recovery data boundary and access control. It can be designed as a separate gated artifact.

## 4. Candidate relational contract after amendments

This is a review summary, not DDL approval:

| Table | Core constraints | Conditional items |
|---|---|---|
| `identity.users` | UUIDv4 PK; positive credential version; no tenant columns | Account-state values and timestamp/state checks |
| `identity.user_contacts` | UUIDv4 PK; User FK RESTRICT; verified global canonical uniqueness; one primary verified contact per channel/User | Contact release/recovery authority and canonicalization-version strategy |
| `identity.memberships` | UUIDv4 PK; User FK RESTRICT; Organization INTEGER FK; Branch composite FK; exact scope shape; composite UNIQUE(User, Membership) | Lifecycle vocabulary; current-row uniqueness predicates; Organization/Branch coexistence |
| `identity.sessions` | UUIDv4 PK; User FK RESTRICT; unique 32-byte secret digest; composite FK to User-owned Membership; context-shape checks; expiry/positive-version checks | Session policy version registry, timeout values, revocation freshness, cookie/CSRF/proxy policy |

Required relationship constraints:

- Branch Membership: `(organization_id, branch_id) → branches(organization_id, id)`.
- Session ownership: `(user_id, selected_membership_id) → memberships(user_id, membership_id)`.
- The Membership composite referenced key must be explicit and unique.
- Every identity-owned FK uses `ON DELETE RESTRICT`; no cascade may erase identity, Membership or session history.
- The identity schema migration must depend on the existing migration that installs `uq_branches_org_id_id`.

## 5. Gate decision

| Gate | Result |
|---|---|
| Logical User / Session / Membership boundary | CLOSED by owner decision on 2026-12-15 |
| First-pass physical consistency review | COMPLETED; required amendments recorded here |
| Gate B — physical schema approval | OPEN |
| Pre-tenant bootstrap security decision | OPEN; next work item |
| Membership coexistence/lifecycle authority decision | OPEN; third work item |
| ORM / Alembic implementation | NOT AUTHORIZED |
| PostgreSQL identity integration tests | NOT STARTED; must follow implementation and use direct `hudoorak_app` LOGIN |
| Database privilege/RLS review | NOT STARTED; remains after the identity layer passes |

## 6. Required order from this review

1. Carry PSR-01 and PSR-05 through PSR-09 into a single canonical schema contract, preserving conditional items as conditional.
2. Complete the pre-tenant bootstrap threat review and select one narrowly scoped mechanism with direct-app-login tests.
3. Obtain the institution/Product decision for Membership coexistence and lifecycle; then finalize Membership checks and partial unique indexes.
4. Re-review and approve the amended physical schema, audit dependency, migration order and rollback/forward-recovery plan.
5. Only after those gates close, create SQLAlchemy models and Alembic migrations.
6. Execute PostgreSQL integration tests using a direct `hudoorak_app` LOGIN for application-path assertions; use a separate admin connection only for disposable fixture creation/cleanup.
7. Review DB privileges/RLS only after the identity persistence and tenant-context layer passes.

## 7. Explicit non-actions

This review did not:

- alter PR #15 or merge any PR;
- create or modify ORM models;
- create or execute an Alembic migration;
- modify `hudoorak_dev` or `hudoorak_migration_test`;
- change GRANT/REVOKE, RLS, ownership, roles, passwords or database configuration;
- implement a bootstrap function or SECURITY DEFINER routine;
- approve session durations, cookies, CSRF, Platform permissions or Membership lifecycle;
- change OpenAPI, Figma or production runtime behavior.

**Conclusion:** the physical model is a sound starting point but is not yet a safe implementation contract. The required design amendments and the exact blockers are now recorded. Gate B remains open.
