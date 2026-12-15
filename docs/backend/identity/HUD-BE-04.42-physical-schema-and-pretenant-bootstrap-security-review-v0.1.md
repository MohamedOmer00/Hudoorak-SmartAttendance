# HUD-BE-04.42 — Physical Identity Schema and Pre-Tenant Bootstrap Security Review

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 / RG-05 / RG-07 |
| Version | 0.1 |
| Status | ENGINEERING REVIEW COMPLETE; SECURITY / DATABASE / INSTITUTIONAL SIGN-OFF REQUIRED; NOT APPROVED FOR DDL |
| Parent | PR #15 — User, Session & Membership persistence/security design |
| Branch | `feature/hudoorak-physical-schema-pretenant-review` |
| Reviewed artifacts | HUD-BE-04.10, .16, .19, .20, .21, .33, .40, .41; HUD-DB-02; PR #14 API dependency code; identity OpenAPI 3.1 |
| Explicit exclusions | No ORM, Alembic, SQL execution, database/schema/index/constraint change, GRANT/REVOKE, RLS, SECURITY DEFINER function, live route or Figma change |

## 1. Review verdict

The logical User / Session / Membership boundary accepted by the project owner is internally viable. The proposed physical design is suitable to proceed to a formal schema/security decision review, but **it is not ready for ORM or Alembic implementation yet**.

This review resolves engineering ambiguities that can be resolved without institutional or security authority, identifies defects in the current proposed flow, and records the narrowest recommended pre-tenant bootstrap boundary. It does not pretend that a technical recommendation is a Security approval.

| Work item | Engineering result | Formal state |
|---|---|---|
| 1. Review physical tables and constraints | Completed; corrections recorded in Sections 3–5 | Review complete; Gate B remains open |
| 2. Define pre-tenant bootstrap security design | Narrow SECURITY DEFINER function boundary selected as the recommended architecture | Requires Security/Database acceptance and threat review |
| 3. Resolve membership rules affecting uniqueness/indexes | Engineering default selected: Organization + Branch coexistence, one current row per exact scope, ended_at defines currentness | Institution validation still required before DDL |
| 4. ORM / Alembic design | Not started | Blocked on Gate B |
| 5. PostgreSQL integration tests as hudoorak_app | Not started for real identity tables | Blocked on approved DDL/adapters |
| 6. Runtime database privilege review | Not started for identity tables | Later gate; no privilege changes in this PR |

## 2. Inputs verified from the repository

The review examined the proposed schema and the current legacy models/contract.

Verified legacy facts:

- `organizations.id` is INTEGER; Organization has `status` constrained to `active`, `inactive`, or `suspended`.
- `branches.id` and `branches.organization_id` are INTEGER; Branch has candidate key `(organization_id, id)`; Branch status is `active`, `inactive`, or `suspended`.
- Existing Student uses INTEGER primary key and Organization ID; `branch_id` is nullable. Student currently has a direct Branch FK and no composite Organization/Branch FK. Do not repair or re-key Student in this identity increment.
- The identity domain `ScopeKind` currently uses uppercase values `PLATFORM`, `ORGANIZATION`, and `BRANCH`.
- The domain AuthorizationSubject requires an active Membership and one selected Membership ID.
- The current OpenAPI operation `selectMyMembershipContext` (IF-AUTH-003) accepts `membership_id` only and returns `active_membership` only. It does not carry a Context Version precondition or return a Context Version/ETag.
- The current PR #14 request-context dependency is designed to reject a Session without a selected Membership. It does not yet provide a distinct authenticated-session-only dependency for `listMyMemberships` and initial context selection.

These facts are the basis for the findings below; no new Organization/Branch status vocabulary is invented.

## 3. Physical schema review and accepted engineering corrections

### 3.1 Global User — `identity.users`

Recommended minimum physical contract:

| Column | Proposed type | Review result |
|---|---|---|
| `user_id` | UUID | UUIDv4 PK; preserve global identity |
| `account_state` | VARCHAR(24) | Required, but final states/transitions and CHECK list remain open |
| `credential_version` | BIGINT | Required, NOT NULL, default 1, CHECK > 0 |
| `created_at`, `updated_at` | TIMESTAMPTZ | Required server timestamps |

The global User must contain no Organization, Branch, Student, Employee, role or permission authority. Keep Student and Employee as separate institution-domain records.

The proposed `suspended_at` / `disabled_at` columns in HUD-BE-04.41 are not required for the first physical version: the canonical account state and audit history are sufficient unless a separately approved reporting/retention requirement demonstrates a need for those timestamps. Do not make a state transition matrix or account-deletion policy up by schema convention.

`credential_version` is a monotonic security epoch. Session authentication rejects a Session whose stored version differs from the current User version. Password-change/recovery flows may increment it only under their approved transaction policy. It is not a substitute for Session revocation records.

**Blocker:** no password credential table is defined here. Password hash parameters/storage remain AUTH-OPEN-06; the User table must never contain a plaintext password or reusable recovery proof.

### 3.2 UserContact — `identity.user_contacts`

The earlier ERD already records the owner-approved sub-decisions: phone E.164 canonicalization; explicit region for national input; case-insensitive Hudoorak email uniqueness; global uniqueness for verified non-retired contacts; and no provider-specific plus/dot alias collapsing.

Engineering correction:

- Use `verified_at` and `retired_at` as the two persisted state indicators.
- Do **not** also store `verification_state` in this table. A separate value can contradict timestamps. Challenge attempt/rejection state belongs to a separately designed challenge/verification subsystem.
- A contact is sign-in/recovery eligible only when `verified_at IS NOT NULL AND retired_at IS NULL`.
- Keep the global partial unique index on `(channel, canonical_value)` with that predicate. It must not depend on User account state.
- Keep the partial unique primary-contact index on `(user_id, channel)` for verified, non-retired contacts.
- Keep `is_primary = TRUE` constrained to verified and non-retired contacts.

AUTH-OPEN-07 remains open for proof of ownership, safe release/transfer, recycled phone numbers, historical collision cleanup and support recovery. The normalization rules already selected by the owner must not be reopened accidentally.

### 3.3 Membership — `identity.memberships`

Canonical storage vocabulary:

- `scope_type`: uppercase `ORGANIZATION` or `BRANCH`, matching the existing domain `ScopeKind`.
- `membership_state`: candidate lowercase `pending`, `active`, `suspended`, `ended`. Do not freeze a final CHECK list until institution/Product approves the lifecycle vocabulary.
- Use `ended_at IS NULL` as the physical predicate for a current relationship. It does not depend on whether a current relationship is pending, active or suspended.

Hard constraints:

1. `ORGANIZATION` scope requires `branch_id IS NULL`.
2. `BRANCH` scope requires `branch_id IS NOT NULL`.
3. Composite FK `(organization_id, branch_id) -> branches(organization_id, id)` is mandatory for Branch scope.
4. `organization_id` separately references the legacy Organization primary key.
5. `UNIQUE(user_id, membership_id)` is required as the referenced key for the Session composite FK `(user_id, selected_membership_id)`.
6. All FKs use RESTRICT; do not cascade-delete identity or membership history.
7. A Branch-to-Organization change is a new relationship; never update an existing Branch Membership in place to widen its scope.

**Engineering default selected for the indexes:** permit one current Organization Membership and multiple current Branch Memberships for the same User/Organization. This supports a person with an institution-level relationship and distinct branch appointments. It does not create permission union: each request selects exactly one Membership, and that one Membership determines the maximum request scope.

Candidate partial unique indexes:

```sql
-- Design sketch only; not approved DDL.
CREATE UNIQUE INDEX uq_memberships_current_organization
ON identity.memberships (user_id, organization_id)
WHERE scope_type = 'ORGANIZATION' AND ended_at IS NULL;

CREATE UNIQUE INDEX uq_memberships_current_branch
ON identity.memberships (user_id, organization_id, branch_id)
WHERE scope_type = 'BRANCH' AND ended_at IS NULL;
```

Consequences:

- At most one current Organization Membership per User/Organization.
- At most one current Branch Membership per User/Organization/Branch.
- Multiple current Branch Memberships may coexist for different Branches.
- One Organization Membership may coexist with those Branch Memberships.
- A suspended-but-not-ended Membership still occupies its uniqueness slot.
- Ending the relationship sets `ended_at`; a later appointment is a new Membership ID, not a rewrite of the old history.

This is the selected engineering model, not proof that the institution has confirmed those appointments. Institution operations must validate the coexistence rule before the indexes are approved for DDL. The lifecycle authority, suspension/reactivation rules, termination and IF-MEM-002 remain open.

### 3.4 Session — `identity.sessions`

Retain the proposed server-side Session design, with these corrections:

- Store only a 32-byte verifier of a cryptographically random 256-bit session secret. The proposed SHA-256 digest is appropriate only because the secret has high entropy; it is not a password hash. If a keyed verifier is later selected, its key-version/rotation design must be added.
- Store only a 32-byte verifier for the high-entropy CSRF token.
- Add database checks for `octet_length(session_secret_digest) = 32`, `octet_length(csrf_token_digest) = 32`, positive `credential_version` / `secret_version`, non-negative `context_version`, expiry ordering and the paired `revoked_at` / `revocation_reason` nullability.
- Add `assurance_context VARCHAR(64)` because the current SessionDescriptor/SessionAuthenticatorPort contract includes an assurance context. It is an opaque server-issued policy context, not a NIST AAL. Its vocabulary and step-up behavior remain AUTH-OPEN-02/03.
- Keep the composite FK `(user_id, selected_membership_id) -> memberships(user_id, membership_id)`, with a CHECK that selected tenant context has a Membership ID and no-context state has none.
- First-release persisted `selected_context_kind` is limited to `NONE` and `TENANT_MEMBERSHIP`. Do not add `PLATFORM` to the database constraint until the separate Platform grant/principal design is approved. Null Membership never implies Platform.
- Keep `credential_version` snapshot and compare it with the current User value on every protected request.
- Keep server-enforced idle/absolute expiry. No timeout values are approved by this review.

The Session table must not embed a role or permission snapshot as an authority source.

### 3.5 Audit and retention coupling

Global User/session security events require a platform/global audit scope. AUD-ERD-01 has owner direction but still requires Security/Audit approval. Therefore global identity creation, contact changes, credential changes and session lifecycle writes cannot be activated until the audit write scope and same-transaction atomicity contract are accepted.

Do not fabricate an Organization ID to fit the legacy branch-scoped audit model. AUD-ERD-02 legal-hold authority and retention remain separately gated.

## 4. Pre-tenant bootstrap — recommended security architecture

### 4.1 The bootstrap problem

A tenant RLS policy that requires a trusted Organization/Branch GUC cannot authenticate the request that must establish that GUC. The sequence must be:

1. Begin the request UnitOfWork transaction.
2. Validate the opaque Session credential using a narrowly bounded pre-tenant mechanism.
3. Load the authoritative User and optional selected Membership from server-side storage.
4. Verify account/session expiry, revocation, credential version, Membership ownership/state and Organization/Branch state.
5. Construct the trusted Session-only or tenant subject.
6. Only then bind transaction-local tenant context and run tenant-protected queries.

Do not grant `hudoorak_app` unrestricted SELECT over Sessions, Users, Contacts or all Memberships to solve this bootstrap problem. Do not use caller-settable custom GUCs as proof of identity or membership ownership.

### 4.2 Selected design direction: private SECURITY DEFINER function boundary

The recommended design is a small, private, schema-qualified function interface, for example in `auth_private`:

| Function responsibility | Input | Minimum output |
|---|---|---|
| Resolve authenticated Session | Raw 32-byte Session secret | Function computes `pg_catalog.sha256(p_session_secret)` internally; returns Session/User IDs, account/session state, credential version, context kind/version, optional selected Membership reference and assurance context |
| List own Memberships | Raw 32-byte Session secret | Function computes the digest internally and returns only Membership rows owned by that Session's authenticated User |
| Validate Session CSRF | Raw 32-byte Session secret + raw CSRF token | Compute both verifiers internally, validate the active Session and token, return only a boolean/typed outcome |
| Select Membership context | Raw 32-byte Session secret, raw CSRF token, requested Membership ID, expected context version | Function computes verifiers internally, validates session/CSRF, and returns the new selected Membership reference and incremented context version or a precondition/denial outcome |

The Membership ID is an opaque selection request, never proof of access. The function must hash the raw Session secret internally with PostgreSQL 18's built-in `pg_catalog.sha256(bytea)`, resolve the User from that lookup, then query the Membership by both `membership_id` and authenticated `user_id`. It must verify:

- Membership is currently selectable under the approved lifecycle (ACTIVE only for protected tenant use);
- Organization status is exactly `active`;
- Branch status is exactly `active` for Branch scope;
- Branch belongs to the same Organization through the composite key;
- Session and User are not revoked, expired, suspended or disabled;
- Session credential version matches the current User credential version.

These Organization/Branch states match the existing legacy SQLAlchemy models. Do not treat `inactive` or `suspended` Organization/Branch records as usable scope.

### 4.3 Function-owner and privilege constraints

The proposed private function owner must be:

- A dedicated `NOLOGIN` role.
- Not a table owner and not a superuser.
- `NOBYPASSRLS`, `NOCREATEDB`, `NOCREATEROLE`, `NOREPLICATION`.
- Not a member of any role that the application can `SET ROLE` to.
- Granted only the exact column-level read rights required by these functions and only the narrow Session-field update rights required for context selection.
- Owner of only the private function objects/schema needed for this boundary; it must not own identity business tables.

If RLS is enabled on the identity tables, the function owner needs a deliberately reviewed policy path. A role-specific bootstrap policy is a privileged path because it permits the function owner to see the rows needed for Session-secret verification. The security boundary then depends on the owner being NOLOGIN/unavailable to the app and on the function code being fixed, narrow, schema-qualified and audited. This is not equivalent to giving the app base-table SELECT.

The application role must receive:
- USAGE on the private function schema only as required;
- EXECUTE on the exact approved functions;
- no direct SELECT on bootstrap Session/credential/Membership columns unless a separate policy explicitly authorizes that access.

Revoke default PUBLIC EXECUTE on each function and grant only to `hudoorak_app` in the same migration transaction. Do not grant role membership or SET ROLE access to the function owner.

### 4.4 Required SECURITY DEFINER implementation safeguards

Any implementation must have all of the following:

- `SECURITY DEFINER` with a dedicated least-privilege NOLOGIN owner.
- Fixed `search_path` that excludes untrusted/writable schemas; recommended form is `pg_catalog, pg_temp`, with every application object schema-qualified.
- No dynamic SQL, no caller-controlled table/schema names, no `EXECUTE` built from request input.
- Strict input validation: exactly 32-byte raw Session secret and CSRF token, non-null valid IDs and non-negative Context Version. The function computes stored SHA-256 verifiers internally; it must not accept a stored digest as a substitute for the raw secret.
- Use PostgreSQL 18 built-in `pg_catalog.sha256(bytea)` to derive the Session and CSRF verifiers inside the private function; no `pgcrypto` extension is needed solely for this lookup.
- Raw Session/CSRF secrets must be passed only as parameterized bind values and redacted from SQLAlchemy echo/loggers, OpenTelemetry/APM, error reporting, PostgreSQL statement/error logs and audit metadata; test that parameter values are not emitted.
- For TCP connections, require app-to-PostgreSQL TLS with certificate/hostname validation; a same-host Unix socket is acceptable only with restrictive socket/filesystem permissions.
- PostgreSQL parameter logs must not emit raw bind values; set and test `log_parameter_max_length = 0` and `log_parameter_max_length_on_error = 0`. Application/trace redaction remains independently required.
- Only typed, minimal return columns; never return the presented Session secret, stored Session/CSRF digest, CSRF token, password hash, contact value, MFA secret or unneeded profile fields.
- Generic invalid-session handling for unknown/expired/revoked sessions; no cross-User or cross-Membership existence disclosure.
- Explicit transaction control remains with the application UnitOfWork; the function must not commit or open another connection.
- No function owner table ownership or BYPASSRLS. Verify effective privileges and function owner on PostgreSQL itself.
- Function EXECUTE is not granted to PUBLIC; app receives only the named function privileges.
- Raw Session/CSRF secrets must be passed only as parameterized bind values and redacted from SQLAlchemy echo/loggers, OpenTelemetry/APM, error reporting, PostgreSQL statement/error logs and audit metadata; test that parameter values are not emitted.
- Function code, RLS path, owner attributes, schema ACL and actual app behavior are threat-reviewed before use.

**Important limitation:** this narrow function boundary reduces the need for broad identity-table grants; it does not make a compromised shared `hudoorak_app` credential harmless, and it does not make custom GUCs cryptographically trustworthy. Parameterized SQL and application security remain mandatory. RLS/GUC remains defense-in-depth for ordinary tenant scoping mistakes, not proof against arbitrary SQL execution as the shared app credential.

### 4.5 Same-UnitOfWork requirement

Every function call must execute on the same SQLAlchemy connection/transaction as the request UnitOfWork that will later receive transaction-local tenant context. Do not authenticate using one Engine connection and then open another connection for business queries. The PostgreSQL integration test must compare `pg_backend_pid()` for bootstrap resolution, context binding and the protected operation within one UnitOfWork.

## 5. Critical API dependency gap found in PR #14

The current API dependency resolves a complete AuthorizationSubject containing an active Membership. It correctly rejects a Session without a selected Membership for tenant-protected operations. However, the accepted contract includes:

- `listMyMemberships` — the authenticated User must be able to list their own Memberships before choosing a context.
- `selectMyMembershipContext` — the User must be able to select the first Membership before any tenant context exists.
- Session inventory/revocation and appropriate self-service operations that do not require an institutional Membership.

If these operations use the current Membership-required dependency, the first-time context-selection journey is impossible: no selected Membership causes 403, so the User cannot reach the operation that creates the selection.

Required dependency split before runtime wiring:

1. `get_authenticated_session_context`: validates User + Session only, no Membership required; self-scope only.
2. `get_tenant_authorization_subject`: requires exactly one active selected Membership, builds AuthorizationSubject and binds the tenant context.
3. A future Platform dependency: separate and unavailable until AUTH-OPEN-12 is approved.

This must be implemented and tested before database-backed resolver activation. The session-only dependency is not an authorization bypass; it cannot access tenant business resources.

## 6. Context Version, CAS and Session rotation conflict

A concrete conflict exists between the earlier session proposal and the required concurrency contract:

- A context switch is supposed to compare-and-set `context_version` and return the HTTP precondition failure to stale competing tabs.
- The prior draft also rotated the Session secret and CSRF digest during every successful context switch.
- If the first tab commits a new digest, a second tab carrying the old cookie may fail Session lookup with 401 before the Context Version comparison can return 412. Depending on race timing, one stale request may therefore be treated as invalid authentication rather than a failed precondition.

**Correction selected in this engineering review:** an ordinary Membership context switch does not rotate the Session secret or CSRF token. It atomically changes the selected Membership and increments `context_version` only. The same authenticated Session secret remains valid, allowing a second request to reach the compare-and-set check and receive 412 Precondition Failed. Privilege elevation/step-up is a separate reauthentication event and may rotate the Session under the approved MFA policy.

Context version rules:

- New Session context version starts at 0.
- A real change to a different selected Membership increments it exactly once.
- Selecting the already-selected Membership with the current version is an idempotent no-op; no increment.
- A stale strong `If-Match` ETag returns 412 Precondition Failed and makes no change. A missing required `If-Match` returns 428 Precondition Required. Reserve 409 Conflict for separate domain conflicts.
- The client-supplied version is a concurrency precondition only; it never identifies User, Membership or tenant scope.

### 6.1 Existing OpenAPI contract must be amended

The present `selectMyMembershipContext` operation (IF-AUTH-003) does not carry an expected context version and does not return the new version. Before implementation, amend that same operation—do not add an interface or operation ID—to:

- return a strong `ETag` for the selected-context representation, incorporating the current Context Version;
- require `If-Match` with that strong ETag for a context change;
- return the new context version in the body and `ETag`;
- return 412 Precondition Failed when `If-Match` does not match; retain 409 only for separate domain conflicts;
- define a response for missing precondition (recommended 428);
- return the current selected Membership/version through the authenticated-session bootstrap/list journey.

The change must pass the strict existing OpenAPI validator with the canonical operation inventory unchanged at 34.

## 7. Membership rules affecting indexes — engineering decision register

| Rule | Engineering decision | Why | Remaining authority |
|---|---|---|---|
| Organization + Branch Membership coexistence | Permit | Supports institution-wide plus branch appointments; no scope/permission union because one Membership is selected per request | Institution ops/Product validate practice before DDL |
| Multiple Branch Memberships in one Organization | Permit, one per exact Branch | A User may have separate branch appointments | Institution ops validate |
| Current Organization Membership uniqueness | One per User/Organization where `ended_at IS NULL` | Prevents duplicate current institution relationships | Included in proposed DDL after Gate B |
| Current Branch Membership uniqueness | One per User/Organization/Branch where `ended_at IS NULL` | Prevents duplicate current branch relationship | Included in proposed DDL after Gate B |
| Suspended-but-not-ended row | Still current; continues to occupy uniqueness slot | Suspension must not permit duplicate appointment rows | Lifecycle/authority still open |
| Ended row | `ended_at` non-null; not current | Preserves history and permits a later distinct row | End/rehire authority open |
| Branch transfer | End old relationship and create a new Membership | Never mutate an existing scope from Branch to Organization/another Branch | IF-MEM-002 remains unapproved |
| Membership existence | Grants no permission | Permission model is separate | AUTH-OPEN-12 |
| Branch -> Organization widening | Deny | Exact-scope invariant | Accepted logical security baseline |
| Multiple Membership permission union | Deny | One request uses exactly one selected Membership | Accepted logical security baseline |

The state-transition catalogue, suspension reinstatement, ended-row reactivation, removal authority, invitation lifecycle and institutional approver remain open. This review resolves only the engineering index/currentness direction.

## 8. Proposed executable security tests (not implemented)

These are additional review obligations; no test is claimed as executed.

| Test ID | Required invariant |
|---|---|
| BOOT-T01 | Direct `hudoorak_app` LOGIN can execute only the explicitly granted bootstrap functions |
| BOOT-T02 | Direct `hudoorak_app` LOGIN cannot SELECT session secret digests or protected User/Membership rows directly |
| BOOT-T03 | `hudoorak_app` cannot SET ROLE to the bootstrap owner |
| BOOT-T04 | Bootstrap owner is NOLOGIN, not table owner, NOBYPASSRLS, NOCREATEDB, NOCREATEROLE and NOREPLICATION |
| BOOT-T05 | PUBLIC has no EXECUTE on any bootstrap function |
| BOOT-T06 | Function search_path is fixed and excludes public/untrusted schemas; pg_temp is last |
| BOOT-T07 | Function has no dynamic SQL or caller-controlled object names |
| BOOT-T08 | Invalid raw secret length, unknown secret, revoked Session and expired Session fail closed |
| BOOT-T09 | Session User is ACTIVE and credential_version matches the current User |
| BOOT-T10 | Selected Membership must belong to the authenticated User |
| BOOT-T11 | Organization must be `active`; Branch must be `active` for Branch scope |
| BOOT-T12 | Branch composite FK prevents cross-Organization Membership |
| BOOT-T13 | Function output excludes raw Session secret, Session digest, CSRF value/digest, password, contact and MFA secrets |
| BOOT-T14 | Session-only context can list only that User's own Memberships before a tenant context is selected |
| BOOT-T15 | Session-only context cannot read tenant attendance/business data |
| BOOT-T16 | Tenant dependency rejects missing, suspended, ended or mismatched Membership |
| BOOT-T17 | Two requests with the same expected Context Version: exactly one update succeeds; the other returns 412 Precondition Failed |
| BOOT-T18 | Ordinary context switch does not rotate Session secret or CSRF token; a stale tab reaches the version check |
| BOOT-T19 | Context switch to the already-selected Membership with current version is an idempotent no-op |
| BOOT-T20 | Membership suspension/ending serializes with context selection and invalidates bound Sessions per the approved guarantee |
| BOOT-T21 | Bootstrap call, context binding and protected query use the same PostgreSQL backend PID/UnitOfWork |
| BOOT-T22 | Transaction rollback returns no selected-context or session-state partial update |
| BOOT-T23 | Forged request headers and arbitrary custom GUC values cannot determine the User/Membership returned by bootstrap |
| BOOT-T24 | No tenant context or identity state leaks when a pooled connection is reused |
| BOOT-T25 | Bootstrap and Membership functions return non-enumerating outcomes for foreign/missing identifiers |
| BOOT-T26 | Audit failure rolls back Session/Membership security-state changes that require atomic audit evidence |

| BOOT-T27 | A stored Session digest copied from a database snapshot is rejected as a function input; only the raw 32-byte secret is accepted and hashed inside the private function |
| BOOT-T28 | Session/CSRF raw bind parameters are absent from SQLAlchemy, APM, PostgreSQL and audit logs |
| BOOT-T29 | Private bootstrap TCP connection uses PostgreSQL TLS with certificate validation, or a properly restricted same-host Unix socket |
| BOOT-T30 | PostgreSQL `log_parameter_max_length` and `log_parameter_max_length_on_error` are zero; bind secrets are not emitted on statement/error logs |

The original USM-T01..T46 remain design obligations. BOOT-T01..T30 are supplemental and not yet run.

## 9. Decision dependencies still open

| Decision | Status | Effect |
|---|---|---|
| Logical User/Session/Membership responsibilities and core security invariants | Owner accepted 2026-12-15 | Gate A closed |
| Physical column types/indexes/FKs and migration order | Engineering reviewed; not accepted for DDL | Gate B open |
| Pre-tenant SECURITY DEFINER bootstrap path | Recommended architecture; Security/Database approval required | Blocks persistent resolver |
| Bootstrap function owner and exact policy/grants | Not approved or created | Blocks migration and app integration |
| Organization/Branch Membership coexistence | Engineering default selected; institutional validation required | Blocks final Membership index acceptance |
| Membership lifecycle states/transitions/removal authority | Open | Blocks final CHECK and mutation behavior |
| Session idle/absolute timeout and renewal interval | AUTH-OPEN-01 open | Blocks session runtime policy |
| Cookie/CSRF/Origin/proxy trust | AUTH-OPEN-14 open | Blocks browser session activation |
| MFA/assurance context | AUTH-OPEN-02/03 open | Blocks assurance/step-up behavior |
| RBAC and Platform grants | AUTH-OPEN-12 open | Blocks effective permissions and Platform workspace |
| Password credential storage parameters | AUTH-OPEN-06 open | Blocks real password credential adapter |
| Contact release/collision recovery | AUTH-OPEN-07/15 open | Blocks contact retirement and recovery implementation |
| Global audit scope and legal hold | AUD-ERD-01/02 security/legal review open | Blocks global security-event writes and retention/purge |
| Context Version OpenAPI amendment | Required; not yet made | Blocks safe context-selection runtime |
| Local/CI dependency and API tests | PR #14 only; not persistence evidence | No claim of real identity database behavior |

## 10. Gate assessment and next execution order

1. **Physical design review:** completed as an engineering review. The design artifacts were reconciled; no DDL approval is claimed.
2. **Pre-tenant bootstrap design:** recommended as a private SECURITY DEFINER function boundary; now requires Security/Database threat review, exact role/column/RLS policy design, and acceptance of the session-only dependency split.
3. **Membership index rules:** engineering default selected and documented; institution validates coexistence and lifecycle before final DDL.
4. **ORM/Alembic:** not started. Start only after the physical schema and bootstrap review are approved and the required Membership decisions are recorded.
5. **PostgreSQL integration:** after ORM/migration, use a direct `hudoorak_app` LOGIN. Admin connections may provision/clean disposable fixtures only; application assertions must never use `SET ROLE` or a table owner.
6. **Runtime DB privilege review:** only after the previous tests pass; separately review exact schema/object/function grants, RLS policies, and custom-GUC threat boundary. No privilege change is part of this PR.

### Explicit non-actions

This PR has not:
- added a SQLAlchemy model or Alembic revision;
- executed SQL or changed `hudoorak_dev` / `hudoorak_migration_test`;
- created a schema, table, function, role, index, FK, CHECK constraint or policy;
- changed GRANT/REVOKE, role membership, ownership or RLS;
- enabled a FastAPI production route or changed the live application composition;
- added or renumbered a canonical IF/REQ/AC ID;
- changed Figma or read real student/staff data.

**RG-04 / Gate B remains BLOCKED.** The review closes engineering ambiguity, not the outstanding institutional/security approvals.

## 11. References

1. PostgreSQL 18, `CREATE FUNCTION`: SECURITY DEFINER executes with the function owner's privileges; secure functions must exclude untrusted schemas from `search_path`, put `pg_temp` last, and revoke default PUBLIC EXECUTE before selectively granting access: https://www.postgresql.org/docs/18/sql-createfunction.html
2. PostgreSQL 18, Row Security Policies: default-deny when RLS is enabled without an applicable policy; superusers and BYPASSRLS roles bypass RLS; table owners normally bypass unless FORCE ROW LEVEL SECURITY applies; security-definer functions can access data unavailable to callers: https://www.postgresql.org/docs/18/ddl-rowsecurity.html
3. PostgreSQL 18, CREATE POLICY: USING / WITH CHECK semantics and policy scope: https://www.postgresql.org/docs/18/sql-createpolicy.html
4. PostgreSQL 18, Binary String Functions: built-in `sha256(bytea)` returns a binary SHA-256 digest, so no `pgcrypto` extension is required solely for this Session-secret lookup: https://www.postgresql.org/docs/18/functions-binarystring.html
5. PostgreSQL 18, Error Reporting and Logging: `log_parameter_max_length = 0` disables bind parameter values in statement logs and `log_parameter_max_length_on_error = 0` disables them in error messages: https://www.postgresql.org/docs/18/runtime-config-logging.html
6. IETF RFC 9110, HTTP Semantics, Sections 13.1.1 and 13.2.1: failed `If-Match` preconditions use 412 Precondition Failed: https://www.rfc-editor.org/rfc/rfc9110.html
7. IETF RFC 6585, Section 3: 428 Precondition Required indicates that the origin server requires a conditional request: https://www.rfc-editor.org/rfc/rfc6585.html
8. HUD-BE-04.10 — PostgreSQL Physical ERD and Constraint Proposal.
9. HUD-BE-04.16 — Membership Scope and Uniqueness Proposal.
10. HUD-BE-04.19 — Session Lifetime, Renewal and Revocation Proposal.
11. HUD-BE-04.20 — Cookie, CSRF, Origin and Proxy Trust Proposal.
12. HUD-BE-04.41 — User, Session and Membership Persistence Contract.
13. HUD-BE-04.40 — Membership Resolver and FastAPI Request Context Boundary.
14. HUD-DB-02 — PostgreSQL Roles, RLS and Runtime Boundaries.

## 12. Review conclusion

**ENGINEERING FINDINGS RESOLVED / RECOMMENDATIONS RECORDED. PHYSICAL DDL, BOOTSTRAP FUNCTION, SESSION POLICY, MEMBERSHIP LIFECYCLE AND DATABASE PRIVILEGES ARE NOT APPROVED.**

The engineering recommendation is to proceed with the narrow private-function bootstrap design and the stated Membership uniqueness model after Security/Database and institutional validation. Do not implement ORM, Alembic or PostgreSQL privilege changes until the Gate B approvals and evidence are recorded.


## 13. Repository contract CI evidence — 2026-12-15

GitHub Actions Identity Contract and Foundation Tests push run **#101** completed successfully on review branch head `c28776d3d6817aac90dde93bd72cb41cf95d1bde`.

Verified successful workflow steps:
- strict Hudoorak identity contract invariants;
- OpenAPI 3.1 validation;
- identity module and test compile;
- Identity Foundation and Architecture unit tests: **52 passed**;
- Tenant Context executable test catalog: **8 passed**.

This is regression evidence for the unchanged OpenAPI/domain-contract/test catalog on the review branch. It does not execute the proposed USM-T01..T46 or BOOT-T01..T28 cases, does not prove a database-backed Session/Membership adapter, and does not approve schema, Security Definer functions, roles, RLS or grants.

The workflow was explicitly extended to trigger on this review branch and on PRs targeting its parent design branch. The PR remains Draft and unmerged.
