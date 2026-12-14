# HUD-BE-04.30 — AUTH-OPEN-13 Legacy Public Reference Mapping Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / R-04 / AUTH-OPEN-13 |
| Version | 0.1 |
| Status | DATABASE / API COMPATIBILITY RECOMMENDATION — FORMAL ACCEPTANCE REQUIRED |
| Branch | feature/hudoorak-identity-domain-model-proposal |
| Related physical model | HUD-BE-04.10 |
| Related verified sources | Existing Organization, Branch and Student SQLAlchemy models |
| Implementation boundary | No column, ORM, migration, OpenAPI or API behavior changed |

## 1. Purpose and accepted identifier direction

The owner approved:
- UUIDv4 for new identity-owned entity identifiers, stored as native PostgreSQL UUID values;
- preservation of existing Organization, Branch and Student INTEGER primary keys;
- canonical UUID strings for newly approved identity API references.

AUTH-OPEN-13 remains open because the exact public-reference mapping for existing legacy records and the API compatibility boundary have not yet been decided.

The current Gate Attendance persistence slice maps positive decimal string references to legacy INTEGER Organization/Branch/Student keys inside trusted repositories. The accepted identity OpenAPI uses string-shaped resource references, but the physical reference strategy is not yet implemented.

This proposal recommends an additive public-reference column on each legacy entity while preserving the existing primary keys.

## 2. Options evaluated

| Option | Description | Advantages | Risks / limitations | Recommendation |
|---|---|---|---|---|
| A — Add a UUID public-reference column to each legacy entity | Add a separate UUID column to organizations, branches and students; preserve INTEGER PK/FKs | Simple lookup; native UUID; no polymorphic mapping table; stable API reference; minimal repository translation | Requires additive schema migration and backfill; all writes must populate UUID reference | **RECOMMENDED** |
| B — Central polymorphic reference-mapping table | Store resource_type + legacy INTEGER ID + UUID reference in one mapping table | Avoids adding columns to legacy tables | A polymorphic reference cannot have an ordinary FK to multiple target tables; requires application-maintained referential integrity; more complex uniqueness and delete semantics | Not recommended for pilot |
| C — Continue exposing decimal string legacy IDs | Keep INTEGER values encoded as strings at HTTP boundary | No migration needed | Easy enumeration; exposes internal key sequencing; not aligned with the accepted new identity UUID reference direction | Not recommended for new identity APIs |

## 3. Recommended additive columns

Candidate field name: public_reference.

| Existing table | Candidate column | PostgreSQL type | Required | Constraints |
|---|---|---|---|---|
| organizations | public_reference | UUID | YES after backfill | Unique, not null |
| branches | public_reference | UUID | YES after backfill | Unique, not null |
| students | public_reference | UUID | YES after backfill | Unique, not null |

Rules:
- public_reference is generated as UUIDv4 using a cryptographically secure implementation.
- Each resource's existing INTEGER primary key remains unchanged.
- Existing INTEGER foreign keys and composite tenant constraints remain unchanged.
- UUID reference values are stable for the lifetime of the resource; they are not regenerated on rename, branch move, status change or User linking.
- UUID is an identifier, not an authorization secret or bearer token.
- A public reference does not replace authenticated User, Membership, permission, organization or branch checks.
- Resource types remain distinct in API routes and schemas; a Branch UUID must not be accepted as a Student UUID merely because both are UUID-formatted values.

### 3.1 New record creation

For newly created Organization, Branch or Student rows:
- the application generates public_reference before insert;
- the value is persisted in the same transaction as the resource;
- a database unique constraint prevents duplicate reference values in the relevant table;
- no client may choose its own public_reference unless a separate trusted import contract explicitly defines server-side assignment.

For migration/backfill:
- generate a UUIDv4 for every existing row whose public_reference is NULL;
- record pre- and post-backfill counts;
- preserve all legacy IDs, student_code values and foreign keys;
- do not derive UUID from name, student_code, organization code, timestamps or other personal/business data;
- repeated execution must leave already assigned UUIDs unchanged.

## 4. API and repository compatibility boundary

### 4.1 New identity APIs

New or formally amended identity resource contracts should represent:
- User ID as UUID string;
- Membership ID as UUID string;
- UserContact ID as UUID string;
- Employee ID as UUID string;
- StudentIdentityLink ID as UUID string;
- Organization/Branch/Student public references as UUID strings when they cross the identity/API boundary.

The API schema should use OpenAPI string with format uuid where the exact resource contract is approved. This proposal does not edit the existing OpenAPI file or operation inventory.

### 4.2 Existing Gate Attendance APIs

Do not silently change existing Gate Attendance operations that currently accept legacy decimal string references and map them to INTEGER keys.

During the compatibility period:
- existing Gate Attendance request/response shapes retain their current documented representation;
- identity APIs use the approved public UUID references;
- repository adapters map public UUID references to the same legacy INTEGER records internally;
- no route accepts either a decimal ID or UUID through a permissive “try both” parser unless a versioned compatibility contract explicitly defines that behavior;
- a future Gate Attendance API migration to UUID references requires its own versioned contract update, client rollout and compatibility tests.

This prevents an accidental API break and avoids ambiguous resource identifiers.

### 4.3 Trusted repository resolution

For a Student identity claim:
1. parse and validate the UUID format;
2. query the Student by public_reference;
3. constrain the query by the server-derived Organization scope;
4. validate Student status and exact source/ownership evidence under AUTH-OPEN-10;
5. if the Student has a Branch, verify branch/organization consistency using the approved physical constraints;
6. return the internal Student INTEGER key only to trusted application/persistence code;
7. never return or accept that INTEGER as proof of student ownership.

For Branch or Organization:
- resolve by public_reference and validate the current caller's trusted scope;
- do not rely on UUID unpredictability for tenant isolation;
- out-of-scope and missing references should use the approved non-enumerating error behavior.

## 5. Tenant and relational integrity

New public references do not replace the existing composite tenant constraints.

Continue using:
- Membership (organization_id, branch_id) → Branch (organization_id, id);
- StudentIdentityLink (organization_id, student_id) → Student (organization_id, id);
- AdmissionSource and import records with organization/source composite keys;
- repository-level resolution of public_reference with server-derived organization scope.

The identity schema still references legacy Organization/Branch/Student INTEGER keys internally. A UUID public reference never becomes a foreign key to a different tenant.

Do not add a public_reference to the Gate Attendance event ledger merely because it is used by a new identity endpoint; the event ledger's existing INTEGER tenant/resource keys remain unchanged unless a separate compatibility migration is approved.

## 6. Migration sequence proposal

Migration must be additive and must not re-key the existing tables.

Recommended sequence:
1. Verify exact target PostgreSQL schema, migration revision and table sizes on a disposable database.
2. Add nullable UUID public_reference columns to organizations, branches and students.
3. Ensure new application writes populate public_reference before any backfill begins, or temporarily use a reviewed database-side UUIDv4 default during the controlled migration window.
4. Backfill NULL values only; do not overwrite any existing non-null reference.
5. Validate no NULL values remain and no duplicate public references exist within each table.
6. Add unique constraints/indexes using a migration strategy appropriate to target table size and lock budget.
7. Set columns NOT NULL.
8. Update SQLAlchemy models and repository adapters on the feature branch.
9. Update the approved identity OpenAPI schemas and traceability in the same contract change; keep the existing 34-operation baseline until the API review authorizes exact changes.
10. Run disposable PostgreSQL upgrade, compatibility, tenant-isolation and rollback/forward-recovery tests.
11. Roll out clients only after the backend supports the new identity reference shape.

Migration safety:
- no changes to organizations.id, branches.id or students.id;
- no rewriting of gate event, state, attendance or audit foreign keys;
- no Student branch auto-assignment;
- no data repair inferred from student_code/name;
- no migration against local SQLite or live institutional database.

## 7. Public reference uniqueness and lifecycle

A per-table unique constraint is sufficient for each resource family because the route/schema identifies the resource type. If a future global cross-resource UUID namespace is required for a generic search endpoint, that endpoint needs a separately designed type discriminator and authorization rule.

Public reference:
- remains immutable;
- is not reused after resource retirement/deletion;
- must not be exposed in logs where it could reveal resource relationships unnecessarily;
- can be recorded in audit as a target reference where the audit metadata policy permits;
- never grants access by possession.

Deletion behavior remains governed by existing restrictive FK, retention, legal-hold and historical-record rules. The public reference is not a deletion command token.

## 8. Legacy data and public-reference preflight

Before production migration, collect read-only evidence on a disposable PostgreSQL database:
- exact counts of Organization, Branch and Student rows;
- existing public_reference column/index inventory if partially deployed in any environment;
- duplicate/null values if any prior test migration exists;
- Student↔Branch organization mismatch and dangling branch checks from HUD-BE-04.13;
- all legacy API references that currently expose or consume decimal strings;
- migration head and compatibility between Gate Attendance and identity branches.

No live student contact or academic data is required for this structural preflight. Any record-level mismatch must be handled through the institution-approved data-quality process, never by guessing.

## 9. Traceability to current interfaces and screens

| Resource/action | Existing interface boundary | Screen/workflow | Security/requirement dependency |
|---|---|---|---|
| Global User / Membership references | Existing authentication, profile and membership APIs already use opaque strings; exact UUID schema update requires contract review | HUD-03.6 / HUD-03.16 / HUD-03.17 | AUTH-OPEN-13; AUTH-OPEN-01/12/14 |
| Organization/Branch references | Existing institution/branch reads and Membership context selection | HUD-03.17 and institution/branch settings | AUTH-OPEN-13; server-derived scope |
| Student reference | claimPreloadedStudentAdmission / IF-IDENTITY-002; Student reviewer workflows | HUD-03.6 / reviewer proposal | AUTH-OPEN-10/13; student ownership proof |
| Gate Attendance legacy Student IDs | Existing Gate Attendance contract/repository boundary | Gate event/manual attendance/device flows | Existing contract remains unchanged during identity rollout |
| Audit target/actor reference | Existing AuditWriterPort/shared audit contract | System audit | AUD-ERD-01; approved audit scope and redaction |

No new operationId, IF ID, route or permission key is created by this proposal.

## 10. Required test obligations

| Test ID | Required invariant |
|---|---|
| IDREF-T01 | New identity-owned User/Membership IDs are valid UUIDv4 values |
| IDREF-T02 | Organization/Branch/Student public_reference is UUID and unique per resource table |
| IDREF-T03 | Backfill assigns a stable UUID to each existing row with NULL public_reference |
| IDREF-T04 | Re-running backfill does not change already assigned references |
| IDREF-T05 | Existing INTEGER primary keys and all legacy FKs remain unchanged |
| IDREF-T06 | New identity API rejects malformed UUID references |
| IDREF-T07 | UUID reference resolution is constrained by server-derived Organization scope |
| IDREF-T08 | Branch public reference cannot be substituted for Student reference |
| IDREF-T09 | A valid UUID from another Organization does not reveal or authorize the resource |
| IDREF-T10 | Student public-reference resolution does not bypass AUTH-OPEN-10 ownership/eligibility checks |
| IDREF-T11 | Legacy Gate Attendance decimal-string reference contract continues to work during compatibility period |
| IDREF-T12 | No ambiguous parser silently accepts either UUID or legacy integer form |
| IDREF-T13 | Migration does not re-key Organization/Branch/Student or alter attendance/audit FKs |
| IDREF-T14 | Unique-index creation fails safely when duplicate public references are present |
| IDREF-T15 | Retired/deleted resource references are not reused |
| IDREF-T16 | Public UUID is not treated as an authorization token |
| IDREF-T17 | Tenant/resource resolution and any dependent audit write are transactionally consistent |
| IDREF-T18 | Backfill and contract rollout are tested on disposable PostgreSQL, not SQLite |

These are proposal-local tests, not canonical AC IDs and not executed.

## 11. Decision and gate impact

| Item | Status / authority |
|---|---|
| UUIDv4/native UUID for new identity-owned keys | Owner-approved bounded decision |
| Preserve existing INTEGER primary keys | Owner-approved bounded decision |
| Add UUID public_reference columns to existing Organization/Branch/Student | Engineering recommendation; backend/database owner acceptance required |
| Per-table unique constraint and API format: string/uuid | Proposed; physical/API contract review required |
| Legacy Gate Attendance compatibility | Must be explicitly preserved in the additive rollout; future change requires versioned API approval |
| AUTH-OPEN-13 | Remains OPEN until public mapping, exact exposure list and migration/API compatibility plan are accepted |
| RG-04 | Remains BLOCKED until physical ERD and all component gates are accepted and verified |

## 12. Review conclusion

**RECOMMEND ADDITIVE UUID PUBLIC-REFERENCE COLUMNS ON LEGACY ORGANIZATION, BRANCH AND STUDENT TABLES, PRESERVING ALL INTEGER PRIMARY KEYS AND EXISTING GATE ATTENDANCE CONTRACTS.**

This is the simplest referentially clear migration path for new identity APIs and avoids a polymorphic mapping table without real database foreign keys. It requires formal backend/database and API compatibility approval before implementation. AUTH-OPEN-13 remains OPEN; no schema, model, migration, API or runtime behavior is changed by this proposal.
