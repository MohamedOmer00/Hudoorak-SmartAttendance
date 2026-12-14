# HUD-BE-04.12 — RG-04 Global Audit Retention and Legal-Hold Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 |
| Version | 0.1 |
| Status | OWNER-ACCEPTED DESIGN DIRECTION — LEGAL / PRIVACY / SECURITY APPROVAL STILL REQUIRED |
| Branch | `feature/hudoorak-identity-domain-model-proposal` |
| Related design | HUD-BE-04.11 — AUD-ERD-01 |
| Open decision | AUD-ERD-02 — platform/global audit retention and legal-hold scope |

## 1. Existing behavior verified

The inherited Gate Attendance feature branch defines `retention_holds` as a branch-scoped legal-hold table:

- `organization_id INTEGER NOT NULL`;
- `branch_id INTEGER NOT NULL`;
- composite FK to `branches(organization_id, id)`;
- record types limited to gate events, manual gate events, gate corrections and audit events;
- one active hold per `(organization_id, branch_id, record_type, record_id)`;
- the application service verifies the target record using both organization_id and branch_id;
- the existing API requires a trusted branch-scoped administrator principal;
- placing/releasing a hold and writing its audit event occur in one PostgreSQL transaction.

This is correct for current branch-scoped attendance evidence. It cannot represent:
- organization-wide audit events whose branch_id is NULL;
- PLATFORM audit events whose organization_id and branch_id are both NULL.

The current retention-hold API must remain branch-scoped. It must not be weakened to accept client-supplied null organization/branch identifiers.

## 2. Recommended data-model direction

Following the project owner's 2026-12-14 acceptance of AUD-ERD-01 Option A, the project owner also accepts this scope-aware legal-hold design direction, subject to legal/privacy/security review. Evolve the hold model to use the same explicit PLATFORM / ORGANIZATION / BRANCH scope vocabulary only after those authorities approve the permitted authority and policy boundaries.

Candidate columns:
- `scope_type VARCHAR(16) NOT NULL`;
- `organization_id INTEGER NULL`;
- `branch_id INTEGER NULL`;
- existing `record_type`, `record_id`, `reason`, actor and lifecycle timestamps.

Candidate CHECK:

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

Retain:
- FK `organization_id → organizations.id`, nullable only for PLATFORM;
- composite FK `(organization_id, branch_id) → branches(organization_id, id)`;
- CHECK for reason length;
- CHECK requiring release actor, timestamp and reason to be either all NULL or all present;
- restrictive deletion behavior.

A hold's scope must match the protected audit event's actual scope. The service must load the target by `audit_event_id`, verify its stored scope and then create a hold with exactly that scope. It must not accept caller-supplied scope as proof.

## 3. Active-hold uniqueness

The current single unique index includes nullable columns. Under the new three-scope model, use separate partial unique indexes to avoid relying on NULL-distinctness semantics:

| Scope | Candidate unique partial index |
|---|---|
| PLATFORM | `UNIQUE(record_type, record_id) WHERE scope_type='PLATFORM' AND released_at IS NULL` |
| ORGANIZATION | `UNIQUE(organization_id, record_type, record_id) WHERE scope_type='ORGANIZATION' AND released_at IS NULL` |
| BRANCH | `UNIQUE(organization_id, branch_id, record_type, record_id) WHERE scope_type='BRANCH' AND released_at IS NULL` |

These enforce at most one active hold for a target within its exact scope while preserving past released holds.

The existing index `uq_retention_holds_one_active_target` must not be left in place as a redundant fourth index. In the migration, create and validate the three replacement scope-specific unique indexes first, then drop the existing index in the same reviewed migration transaction. The ORM metadata must also remove the old single index and declare the three partial indexes; otherwise Alembic metadata checks will report drift.

Add a database CHECK constraint `scope_type = 'BRANCH' OR record_type = 'AUDIT_EVENT'`. The current supported non-branch target is audit evidence only. Existing attendance gate events, manual events and corrections remain BRANCH-scoped. The service must still load the audit target and verify exact stored scope in the same transaction; the CHECK only prevents invalid record-type/scope combinations.

The target record identifier is not a secret. It must still be validated against the target model and its real scope in the same transaction, and the target row should be protected from a time-of-check/time-of-use race where relevant.

## 4. Scope and authority rules

### PLATFORM

- Only a trusted platform-level legal/privacy authority may place or release a PLATFORM hold.
- The acting principal must be resolved server-side; no request-body actor ID or scope field is trusted.
- The hold and a `PLATFORM` AuditEvent recording its placement/release commit atomically.
- An institution administrator cannot discover, place, release or enumerate PLATFORM holds.

### ORGANIZATION

- An institution-level hold requires an institution-scoped authority approved for legal/privacy retention.
- The action is constrained to one server-derived Organization; branch_id remains NULL.
- Branch-only Gate Attendance administrators do not implicitly gain organization-level hold authority.

### BRANCH

- Preserve the current branch-scoped workflow and permission boundary.
- Existing Gate Attendance requests continue to derive Organization and Branch from the trusted AttendanceAdminPrincipal.
- The client cannot broaden scope by submitting another branch identifier.

No platform or organization-level permission key, role, route or IF identifier is defined by this proposal. AUTH-OPEN-12 and formal legal/privacy authority are prerequisites.

## 5. Record types and scope matching

For this work item, the supported hold target remains `AUDIT_EVENT` for the new global/organization audit use case. Existing branch hold targets remain:
- `GATE_EVENT`;
- `GATE_MANUAL_EVENT`;
- `GATE_CORRECTION`;
- `AUDIT_EVENT`.

The target-scope validation rule is authoritative:
- PLATFORM hold → target AuditEvent must have PLATFORM scope and null tenant identifiers;
- ORGANIZATION hold → target must have ORGANIZATION scope and matching organization_id;
- BRANCH hold → target must have BRANCH scope and matching organization_id + branch_id.

Do not permit a branch-scoped hold to cover an entire Organization or a PLATFORM event. Do not create wildcard holds through this record-level API.

Other identity data categories (User, UserContact, Employee, StudentIdentityLink, admission data) are not silently added as hold record types here. Their retention/erasure/legal-hold requirements require a separate data-category schedule and lawful basis review.

## 6. API and user-interface boundary

The existing operations remain unchanged:
- `POST /api/v1/admin/attendance/retention-holds`;
- `POST /api/v1/admin/attendance/retention-holds/{hold_id}:release`.

They remain branch-only, protected by the existing fail-closed `attendance_admin_authorizer`, and bound to the currently resolved trusted branch context.

A separate platform-level operation would require:
1. an approved platform legal/privacy role and least-privilege permission;
2. new canonical REQ/IF identifiers and OpenAPI contract;
3. explicit platform audit/hold UI in the Platform Admin workspace;
4. positive, negative, scope-isolation, review and accessibility tests;
5. a non-enumerating error behavior for unknown/out-of-scope targets.

No route, permission, canonical identifier or new screen is created by this proposal. The Platform Admin workspace does not automatically imply legal-hold authority.

## 7. Transaction behavior

Place:
1. resolve authenticated actor and exact authorized scope server-side;
2. begin one PostgreSQL transaction;
3. load/lock the target audit row and verify its stored scope;
4. insert the hold, allowing partial unique indexes to serialize duplicate active attempts;
5. insert the matching audit event using the same scope and transaction;
6. flush and commit; on audit failure, roll back both hold and audit.

Release:
1. resolve actor and scope server-side;
2. load the hold by hold ID and exact scope with `FOR UPDATE`;
3. require a non-empty release reason and ensure the hold is active;
4. update release actor/time/reason;
5. append the matching audit event in the same transaction;
6. commit both or roll back both.

A repeated placement for the same active target returns a conflict. A repeated release returns a conflict. A hold is never silently moved from one scope to another.

## 8. Retention and deletion rules

- Automatic purge remains disabled until retention periods and deletion/legal-hold rules are formally approved.
- A hold prevents the approved purge operation from deleting the target while the hold is active.
- Releasing a hold does not itself delete the target; it merely removes that hold restriction.
- Backup expiry and off-site replicas must honor the approved retention/legal-hold policy; the exact operational implementation remains outside this schema proposal.
- Platform audit rows must not be deleted or moved to an Organization during a rollback.
- A hold on an audit row must not be recursively created on the hold's own audit event by this record-level API.

## 9. Migration outline (proposal only)

If approved, add an additive PostgreSQL migration using an expand/compatibility/contract sequence:

1. Add `scope_type` to `retention_holds` with a temporary `BRANCH` default. This default is compatible with the current branch-only model/API, whose writes require both Organization and Branch identifiers.
2. Backfill all existing rows to BRANCH; validate every existing row has non-null organization_id and branch_id and that the composite Branch FK is valid.
3. Add/validate the three-scope CHECK plus `CHECK(scope_type='BRANCH' OR record_type='AUDIT_EVENT')`.
4. Create and validate three new scope-specific partial unique indexes. Only after all three are valid, drop the existing `uq_retention_holds_one_active_target` index in the same migration transaction; this avoids both a uniqueness gap and an unnecessary redundant index.
5. Drop NOT NULL from organization_id and branch_id only after data validation and after the scope CHECK is active. The current branch API still supplies both identifiers and must continue to do so.
6. Update the existing branch hold writer and ORM metadata to set `scope_type='BRANCH'` explicitly and declare the three new partial indexes. Once all current application instances are updated, remove the temporary BRANCH default so future writers must declare their scope.
7. Add the platform/organization hold service only after authority, canonical contract, UI and AUTH-OPEN-12 permissions have been approved. Those new writers must set PLATFORM or ORGANIZATION explicitly and derive scope server-side from the trusted principal.
8. Add test fixtures for all three scopes in disposable PostgreSQL, including old-writer compatibility during the default period, exact record-type/scope matching, replacement-index uniqueness and explicit-scope enforcement after default removal.
9. Make downgrade refuse when PLATFORM or ORGANIZATION holds exist; do not erase or remap legal-hold evidence.

No migration is authorized by this document. Do not run this work against SQLite or a live institution database.

## 10. Required tests

| Test ID | Expected invariant |
|---|---|
| HOLD-T01 | Existing branch holds backfill as BRANCH with all original values preserved |
| HOLD-T02 | PLATFORM hold requires null organization_id and branch_id and is limited to AUDIT_EVENT targets |
| HOLD-T03 | ORGANIZATION hold requires organization_id, null branch_id and an AUDIT_EVENT target |
| HOLD-T04 | BRANCH hold requires a valid Organization/Branch composite reference |
| HOLD-T05 | Each scope-specific index permits only one active hold per target |
| HOLD-T06 | A branch authority cannot place an ORGANIZATION or PLATFORM hold |
| HOLD-T07 | An institution authority cannot place a PLATFORM hold |
| HOLD-T08 | PLATFORM hold is rejected for an ORGANIZATION or BRANCH audit event |
| HOLD-T09 | ORGANIZATION hold is rejected for a PLATFORM or another Organization's event |
| HOLD-T10 | BRANCH hold is rejected for an ORGANIZATION/PLATFORM or another Branch's event |
| HOLD-T11 | Hold creation and its audit event commit atomically |
| HOLD-T12 | Audit insertion failure rolls back hold creation/release |
| HOLD-T13 | Release requires exact scope, active hold, actor and reason |
| HOLD-T14 | Repeated active placement/release returns conflict without duplicate audit writes |
| HOLD-T15 | Legacy branch-hold writers remain compatible during the temporary BRANCH default; after rollout, the branch API explicitly supplies BRANCH and fails closed without the trusted authorizer |
| HOLD-T16 | Unknown/out-of-scope hold IDs are non-enumerating |
| HOLD-T17 | No automatic purge occurs without an approved retention policy |
| HOLD-T18 | Downgrade refuses to discard non-branch holds |

These tests are specifications, not executed results.

## 11. Traceability and gate impact

| Action | Existing/new screen | Requirement/interface | Authority / gate | Evidence |
|---|---|---|---|---|
| Place/release branch hold | Existing Attendance Admin branch workflow | Existing Gate Attendance contract and audit requirements | Current explicit `retention.holds.manage` permission; trusted branch scope | Existing PostgreSQL tests + HOLD-T01, T04, T11..T15 |
| Place/release organization hold | Not approved as a screen action | Canonical REQ/IF not assigned | Institution legal/privacy authority + AUTH-OPEN-12 | New contract/UI/accessibility tests required |
| Place/release platform hold | Platform Admin workspace only after approval | Canonical REQ/IF not assigned | Platform legal/privacy authority + AUTH-OPEN-12 | New contract/UI/accessibility tests required |
| Automatic deletion/purge | System process only after retention design | Existing retention requirements; no implementation operation inferred | Legal/privacy approval and operational controls | HOLD-T17 plus restore/backup/hold tests |

AUD-ERD-02 remains OPEN until the legal/privacy authority approves platform/institution responsibilities, permitted record categories, retention schedule, purge behavior and hold-placement/release authority.

## 12. Review conclusion

**RECOMMEND A SCOPE-AWARE RETENTION-HOLD MODEL ALIGNED WITH THE SHARED AUDIT LEDGER.**

This permits global audit evidence to receive the same controlled hold protection without misusing institution scope. It does not grant platform authority or expand existing APIs. The project owner accepts the engineering direction only; AUD-ERD-02 remains blocked pending legal/privacy/security approval of authority, retention and purge policy. RG-04 remains BLOCKED.


## 13. Physical-index and non-branch target correction — 2026-12-14

A final comparison against the actual inherited RetentionHold ORM model/migration found two physical details that must be explicit before implementation:

1. The existing partial unique index `uq_retention_holds_one_active_target` must be replaced, not retained alongside three new scope-specific indexes. The migration now creates/validates the three replacements and drops the legacy index only after they are valid, in the same transaction. ORM metadata must remove the old index and declare the new three, otherwise metadata drift remains.
2. Non-branch holds in this proposal are only for `AUDIT_EVENT` targets. Added candidate database CHECK `scope_type='BRANCH' OR record_type='AUDIT_EVENT'`; HOLD-T02 and HOLD-T03 now assert this restriction for PLATFORM and ORGANIZATION scope.

This is a design correction only. No model, migration, database, permission or executable test was changed. The existing branch-only APIs remain branch-only; AUD-ERD-02 remains OPEN for legal/privacy/security authority approval of hold powers and policy. The project owner has accepted the design direction only; no platform or organization operator receives a new hold permission.


## 14. Project-owner design acceptance — 2026-12-14

The project owner accepts the **scope-aware legal-hold design direction** aligned with the accepted shared audit-ledger direction:

- model hold scope explicitly as PLATFORM, ORGANIZATION or BRANCH;
- require the service to load the target audit event and derive its actual scope from trusted persisted data;
- retain three separate partial unique indexes for active holds, replacing the legacy index only after all replacements are created and validated;
- restrict non-branch holds to AUDIT_EVENT targets; existing attendance hold types and current APIs remain BRANCH-only;
- keep hold placement/release and the corresponding audit write in one PostgreSQL transaction.

This is not legal, privacy or security approval. It does not set retention durations, authorize automatic purge, establish who may place/release a platform or organization hold, approve new UI/API/permission keys, or enable global holds. Those matters remain blocked pending the responsible authorities' written decisions. The existing branch-only hold API and permissions must not be widened by this acceptance. HOLD-T01..T18 remain specified but unexecuted.
