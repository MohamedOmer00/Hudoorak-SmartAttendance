# HUD-BE-04.11 — RG-04 Global Audit Scope and Atomicity Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 |
| Version | 0.1 |
| Status | ENGINEERING RECOMMENDATION — SECURITY / OWNER ACCEPTANCE REQUIRED |
| Branch | `feature/hudoorak-identity-domain-model-proposal` |
| Related physical model | HUD-BE-04.10 |
| Decision | AUD-ERD-01 — platform/global identity audit scope |
| Related controls | AUTH-OPEN-12, AUTH-OPEN-14; retention/legal-hold policy |

## 1. Problem statement

The existing PostgreSQL `audit.audit_events` table is the shared audit ledger used by Gate Attendance. Its current shape requires:

- `organization_id INTEGER NOT NULL`, referencing `organizations.id`;
- `branch_id INTEGER NULL`, with a composite FK to `branches(organization_id, id)`;
- actor/action/target identifiers and JSONB allow-listed metadata;
- `occurred_at` and `recorded_at` timestamps.

That shape correctly represents organization-wide and branch-scoped attendance events. It cannot represent a global User event that occurs before the User has joined any Organization. Assigning an arbitrary Organization, using a sentinel tenant, or trusting a client-supplied tenant ID would falsify the audit scope and weaken tenant isolation.

The gate attendance writers currently create Organization/Branch-scoped audit rows. The identity workstream needs a platform-scoped event for global account lifecycle actions such as initial User creation or global contact ownership changes.

## 2. Options considered

| Option | Description | Advantages | Risks / cost | Assessment |
|---|---|---|---|---|
| A — One shared audit ledger with explicit scope | Add `scope_type` and allow nullable Organization/Branch only for PLATFORM scope; keep existing attendance and identity writes in `audit.audit_events` | One authoritative ledger; same PostgreSQL transaction for business + audit; one event format and monitoring path; no separate audit database | Alters a shared table/model and requires disciplined query authorization, migration and legal-hold extension | **RECOMMENDED** |
| B — Separate platform audit table in the same PostgreSQL database | Keep current `audit.audit_events` unchanged; add `audit.platform_audit_events` for global actions | Avoids changing existing tenant audit constraints; preserves current attendance writers | Splits audit queries, retention, legal hold, export, monitoring and incident response across two ledgers; cross-ledger consistency and one common API become more complex | Viable fallback only if compatibility review rejects A |
| C — Separate audit database or asynchronous-only audit sink | Write business state and an outbox, then send audit events to another database/service | Physical isolation and independent scaling | A separate database cannot join the business transaction; an asynchronous delivery delay/failure means the audit ledger is not committed atomically with the business change. It changes the accepted atomic-audit invariant | **Not recommended for the pilot** |

### 2.1 Recommended decision

Use Option A: a single authoritative `audit.audit_events` ledger with an explicit scope discriminator. Keep the audit table in the same PostgreSQL database and transaction as the identity/attendance state being changed. A protected off-site replica may be maintained as a separate resilience control, but it is not the synchronous source of truth.

This is an engineering recommendation. It does not become an approved schema or migration until the security/audit owner and project owner accept it.

## 3. Proposed row-scope model

Add:

- `scope_type VARCHAR(16) NOT NULL`;
- allowed values: `PLATFORM`, `ORGANIZATION`, `BRANCH`;
- make `organization_id` nullable;
- retain `branch_id` nullable;
- retain the existing Organization FK and composite Branch FK.

Required CHECK constraint:

```sql
CHECK (
    (scope_type = 'PLATFORM'
        AND organization_id IS NULL
        AND branch_id IS NULL)
 OR (scope_type = 'ORGANIZATION'
        AND organization_id IS NOT NULL
        AND branch_id IS NULL)
 OR (scope_type = 'BRANCH'
        AND organization_id IS NOT NULL
        AND branch_id IS NOT NULL)
)
```

Interpretation:

| Scope | organization_id | branch_id | Example |
|---|---:|---:|---|
| PLATFORM | NULL | NULL | Global User created before any institutional membership |
| ORGANIZATION | Required | NULL | Institution-wide setting or institution-level identity action |
| BRANCH | Required | Required | Gate event, branch device action, branch-scoped staff action |

The database FKs continue enforcing valid Organization and Branch relationships. The scope CHECK prevents a row from claiming a platform scope while carrying a fabricated tenant or branch.

Existing rows are backfilled without changing event meaning:
- existing row with non-null branch_id → `BRANCH`;
- existing row with null branch_id and non-null organization_id → `ORGANIZATION`.

No existing audit row is deleted, rewritten in content, reassigned to another tenant, or assigned a sentinel Organization.

## 4. Transaction and actor attribution rules

### 4.1 Atomic write invariant

For a global identity operation, the transaction must contain:
1. the User/contact/business-state change;
2. the corresponding audit row with `scope_type='PLATFORM'`, `organization_id=NULL`, and `branch_id=NULL`;
3. any required transactional outbox record.

The transaction commits all required state and audit writes together. If the audit insert fails, the User/contact state change rolls back. External email/SMS delivery is not part of the database transaction; use an outbox after the challenge/provider policy is approved. Do not report delivery merely because the outbox row committed.

For institution- or branch-scoped operations, derive the scope from trusted server-side Membership/device context and use the corresponding Organization/Branch scope. Never use a browser-supplied organization_id or branch_id as audit authority.

### 4.2 Actor attribution

- Authenticated human actor: use the authenticated server-side User reference and approved principal type.
- Device actor: use the server-authenticated device identity, not a request-body actor field.
- System/provider actor: use an allow-listed system/source identity.
- Public registration before authentication: record the event as an unauthenticated/public initiation with a server-generated correlation reference; do not falsely label the requester as an authenticated User.
- `actor_id` and `target_id` are identifiers, not credentials. They must not contain passwords, phone/email verification codes, session cookies, invitation tokens, face data, or secrets.

The actor-type vocabulary and whether additional columns are required to distinguish the initiator from the target subject must be frozen in the audit contract before implementation. Do not create a misleading `USER` actor for an unauthenticated registration attempt.

### 4.3 Data minimization

For contact events, store only the minimum event facts, for example contact_id, channel, state transition, and a non-secret correlation reference. Do not store the raw phone number, raw email address, verification code, full provider response, or recovery proof in audit metadata. Any hashed contact fingerprint requires separate privacy/security approval because it may remain linkable personal data.

## 5. Read and query authorization boundary

A nullable organization_id does not by itself secure the ledger. The application and database access policy must enforce:

1. Institution audit queries are always scoped by the Organization derived from trusted server identity and Membership context.
2. Branch-limited readers are further constrained to the approved branch scope.
3. Institution readers cannot query `scope_type='PLATFORM'` rows.
4. Platform audit access requires an explicit platform-level permission and trusted platform principal. An institution role or a client-supplied scope value never grants it.
5. Cross-organization queries require a separately approved platform capability and audit the audit-read itself where required.
6. Missing identity, Membership, tenant context, authorization policy or database scope context fails closed.
7. Query endpoints must not expose raw event metadata by default; return a reviewed projection with secrets and personal data minimized.

No audit-read HTTP operation, IF identifier or permission key is created by this proposal. AUTH-OPEN-12 and the audit API traceability work remain prerequisites. The current Gate Attendance retention-hold API remains branch-scoped and must not be repurposed as a platform audit API.

## 6. Existing writer compatibility and affected implementation surface

The reviewed Gate Attendance feature branch writes organization/branch-scoped audit rows from these locations:

| Existing writer | Current behavior | Proposed mapping |
|---|---|---|
| `SqlAlchemyAuditWriter.append` in `backend/modules/attendance/infrastructure/sqlalchemy_uow.py` | Writes gate event audit with organization + branch | Explicit `BRANCH` scope |
| `backend/modules/attendance/application/manual_gate_attendance.py` | Writes staff-verified manual event audit | Explicit `BRANCH` scope |
| `backend/modules/attendance/application/gate_state_correction.py` | Writes append-only correction audit | Explicit `BRANCH` scope |
| `backend/modules/attendance/application/device_provisioning.py` | Writes device/point lifecycle audit | Explicit `BRANCH` scope |
| `backend/modules/attendance/application/retention_holds.py` | Writes hold/release audit for scoped records | Explicit `BRANCH` scope under current API contract |
| Future identity User creation/contact ownership | Not implemented | `PLATFORM` scope when no institution context exists |
| Future Membership/Employee/admission actions | Not implemented | `ORGANIZATION` or `BRANCH` according to approved action/resource scope |

The current shared model is `backend/models/audit_event.py`; the table is created in `migrations/versions/20261211_add_gate_attendance_and_audit.py`. These are reviewed source facts, not files changed by this proposal.

### 6.1 Backward-compatible migration concept

If Option A is approved, the additive migration should:

1. Add `scope_type` with a temporary server default of `ORGANIZATION` so existing writers that omit the new field continue to create correctly scoped organization rows during a controlled rollout.
2. Backfill existing rows to `BRANCH` when branch_id is non-null, otherwise `ORGANIZATION`.
3. Validate the backfill and row counts before changing nullability.
4. Drop NOT NULL from `organization_id`.
5. Add the scope CHECK constraint.
6. Add a platform-scope time index, for example `(scope_type, recorded_at)`, and retain the existing tenant scope indexes.
7. Update the SQLAlchemy model and all writers to set `scope_type` explicitly.
8. Remove the transitional database default only after all application versions set scope explicitly.
9. Add disposable PostgreSQL migration, upgrade, compatibility and authorization tests.

The migration must be additive. It must not rewrite the existing Gate Attendance table's primary key, actor/target identifiers, event payload, or current Organization/Branch/Student keys.

Downgrade must fail safely if any `PLATFORM` audit rows exist; it must not delete or silently reassign them to an Organization. A forward-fix strategy is safer than lossy rollback.

## 7. Retention and legal-hold consequence

The existing `retention_holds` model and API require both `organization_id` and `branch_id`, and the current hold service finds target records by both values. It can hold branch-scoped audit events, but it cannot represent a global platform audit event.

This creates a separate open item:

**AUD-ERD-02 — global/platform audit retention and legal-hold scope.**

Recommended follow-up design:
- extend the hold scope vocabulary to `PLATFORM`, `ORGANIZATION`, `BRANCH` with the same nullable-scope CHECK semantics; or provide an explicitly reviewed platform-hold table that still shares the same PostgreSQL transaction and retention controls;
- ensure one active hold per target within its true scope;
- make global hold creation/release platform-authorized and independently audited;
- define retention categories and lawful retention duration before any automated purge;
- do not expose a platform hold operation through the current institution branch-only API.

No platform legal-hold interface or permission is defined here. The existing rule that automatic retention deletion remains disabled continues to apply. AUD-ERD-02 must be resolved before any global audit retention/purge or legal-hold capability is enabled.

## 8. Candidate indexes and constraints

| ID | Candidate object | Purpose |
|---|---|---|
| AUD-C01 | CHECK for PLATFORM/ORGANIZATION/BRANCH scope and matching nullable IDs | Prevent false/malformed scope |
| AUD-C02 | Existing FK `organization_id → organizations.id`, nullable | Validate tenant when present |
| AUD-C03 | Existing composite FK `(organization_id, branch_id) → branches(organization_id, id)` | Validate branch belongs to the same Organization |
| AUD-I01 | Existing `(organization_id, branch_id, recorded_at)` index | Tenant/branch audit timelines |
| AUD-I02 | New `(scope_type, recorded_at)` index | Platform timeline without tenant scope |
| AUD-I03 | Existing `(action, recorded_at)` index | Action-based operational investigations |
| AUD-I04 | Existing `(target_type, target_id)` index | Target history lookup |

Do not create indexes that include raw phone/email values or secret-bearing metadata. Further indexes require query plans and expected pilot volume.

## 9. Required test catalogue

These are proposed obligations only; none is claimed executed.

| Test ID | Required assertion |
|---|---|
| AUD-T01 | Existing rows backfill as ORGANIZATION or BRANCH according to branch_id, with counts preserved |
| AUD-T02 | PLATFORM row is accepted only when organization_id and branch_id are both NULL |
| AUD-T03 | ORGANIZATION row requires organization_id and forbids branch_id |
| AUD-T04 | BRANCH row requires organization_id and branch_id and both FKs resolve to the same Organization |
| AUD-T05 | Cross-organization Branch reference is rejected by the composite FK |
| AUD-T06 | Existing Gate Attendance writers remain compatible during the temporary ORGANIZATION default period |
| AUD-T07 | After default removal, every writer supplies explicit scope_type |
| AUD-T08 | Global User create plus PLATFORM audit insert commit atomically |
| AUD-T09 | Audit insert failure rolls back User/contact state change |
| AUD-T10 | Institution audit reader cannot read PLATFORM or another Organization's rows |
| AUD-T11 | Branch-limited audit reader cannot read other branches or organization-only rows outside approved policy |
| AUD-T12 | Platform audit reader requires explicit platform authority; missing/Draft policy denies |
| AUD-T13 | No client actor_id, organization_id or branch_id can select/forge the audit principal or scope |
| AUD-T14 | Audit metadata rejects/redacts raw contacts, verification codes, session/invitation secrets and biometric data |
| AUD-T15 | A PLATFORM event cannot be assigned an institution legal hold through the current branch-only retention API |
| AUD-T16 | AUD-ERD-02 global hold extension, when approved, enforces one active hold per platform target and audits place/release |
| AUD-T17 | Migration downgrade refuses to proceed while PLATFORM rows exist; no audit rows are discarded |
| AUD-T18 | Existing audit event IDs and tenant/branch history remain unchanged |

All database tests must run against a disposable PostgreSQL 18.x database. They must not use or mutate the local SQLite prototype or a live institutional database.

## 10. Traceability

| Audit behavior | Current/required interface boundary | Security decision / requirements | Screen/system surface | Tests |
|---|---|---|---|---|
| Write attendance audit event | Existing attendance application service + AuditWriterPort; no new HTTP interface | HUD-FR-AUD-002; Gate Attendance contract | Gate event, manual gate, correction, device admin flows | Existing Gate Attendance atomic audit tests; AUD-T04..T09, T18 |
| Write global User/contact audit event | Future identity application service + AuditWriterPort; no accepted new API operation is introduced | REQ-001, REQ-006..013, HUD-FR-AUD-002; AUTH-OPEN-07 and session/identity gates | HUD-03.6 onboarding/verification; HUD-03.16 profile/security | AUD-T02, T08, T09, T13, T14 |
| Read platform audit timeline | Not defined; canonical IF and permission must be approved before implementation | AUTH-OPEN-12; privacy and audit-access policy | Platform Admin workspace only after approval | AUD-T10, T12 |
| Read institution/branch audit timeline | No new operation defined here; reuse only an explicitly accepted audit interface if it exists after contract inspection | Trusted Membership/branch scope; AUTH-OPEN-12 | Institution Admin/Supervisor audit surfaces if present in accepted inventory | AUD-T10, T11 |
| Place/release global legal hold | Not defined; AUD-ERD-02 and platform authority required | Retention/legal-hold policy; AUTH-OPEN-12 | Platform Admin controlled workflow, not current branch-only gate API | AUD-T15, T16 |

No canonical IF ID, API route, permission key or new requirement ID is invented by this document.

## 11. Decision and implementation gates

| Item | Recommendation | Approval required | Status |
|---|---|---|---|
| AUD-ERD-01 shared ledger scope | One `audit.audit_events` ledger with scope_type and nullable organization_id governed by CHECK | Project owner + security/audit owner + backend/database architect | RECOMMENDED; not yet accepted |
| Atomicity | Same PostgreSQL database transaction for business state and authoritative audit row | Backend/database architect + security/audit owner | Aligns with existing Gate Attendance invariant; test required for identity writes |
| Platform read access | Explicit platform-only authority; tenant readers cannot query PLATFORM rows | Security owner / AUTH-OPEN-12 | OPEN |
| AUD-ERD-02 global legal hold | Scope-aware hold model or equivalent reviewed platform hold structure | Legal/privacy owner + security/audit owner + product owner | OPEN |
| Retention period/purge | No automatic purge until category-specific policy is approved | Legal/privacy owner | OPEN |

### RG-04 impact

The recommended single-ledger approach removes the conceptual need for a separate global audit store, but physical audit design is not final until AUD-ERD-01 is accepted and AUD-ERD-02/retention behavior is designed. AUTH-OPEN-12 also blocks platform audit read authorization.

**RG-04 remains BLOCKED — NOT PASSED.** This document is a design proposal only.

## 12. Verification record

- Inspected the current AuditEvent ORM model and base PostgreSQL migration on the inherited Gate Attendance feature branch.
- Inspected all current attendance audit writer surfaces: gate-event unit-of-work adapter, manual attendance, state correction, device provisioning and retention-hold service.
- Inspected RetentionHold's existing branch-scoped model and legal-hold service/query behavior.
- Inspected CI test coverage for audit atomicity, tenant-scoped attendance audit, manual/correction audit, and branch-scoped hold/release behavior.
- Documentation design review only. No executable tests were run for this proposal.
- No SQLAlchemy model, migration, database, existing audit row, local SQLite file, OpenAPI contract or Figma frame was changed.

## 13. Review conclusion

**RECOMMEND OPTION A — ONE SHARED AUDIT LEDGER WITH EXPLICIT SCOPE. ACCEPTANCE AND FOLLOW-UP LEGAL-HOLD DESIGN REQUIRED.**

This recommendation preserves atomicity and a single audit history while making global account events representable without false tenant scope. It does not authorize the migration or any new audit API. AUD-ERD-01 remains awaiting acceptance; AUD-ERD-02 remains open; RG-04 remains blocked.
