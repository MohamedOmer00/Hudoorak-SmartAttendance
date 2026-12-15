# HUD-BE-04.8 — RG-04 Identity Domain and Data Model Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 — Identity implementation readiness |
| Stage | RG-04 — Identity domain and persistence design |
| Version | 0.1 |
| Status | PROPOSED — DESIGN REVIEW REQUIRED; NO SCHEMA OR RUNTIME CHANGE |
| Branch | feature/hudoorak-identity-domain-model-proposal |
| Parent | PR #5 — RG-03 proposal branch |
| Baselines | HUD-SRS-001 v1.0; HUD-BE-03.1..03.5; HUD-BE-04; ADR-HUD-002-001..003 |
| Decisions addressed | AUTH-OPEN-07, AUTH-OPEN-10, AUTH-OPEN-11, AUTH-OPEN-13 |
| Database target | PostgreSQL 18.x for pilot; existing SQLite remains prototype/local only |

## 1. Purpose and status

This document advances RG-04 by proposing a coherent identity domain model, canonical contact rules, employee-record boundary, identifier strategy and admission-record reconciliation model.

It is a **proposal**, not an approval record. It does not close any AUTH-OPEN decision, authorize identity ORM models, add an Alembic migration, change the accepted OpenAPI contract, connect an admissions source, grant permissions, or enable real-data processing.

The proposal deliberately separates:
- global account identity;
- institution/branch membership and authorization;
- academic Student records;
- employment Employee records;
- contact-channel ownership;
- source-system admission records and their reconciliation.

No existing account or student record may be merged merely because names, phone strings, email aliases, student numbers or fuzzy similarity appear to match.

## 2. Verified starting facts and constraints

The current Gate Attendance branch contains these existing SQLAlchemy model facts:

| Existing model | Verified shape | Consequence |
|---|---|---|
| Organization | Integer primary key; unique organization code | Preserve existing primary key during this design stage |
| Branch | Integer primary key; organization_id integer FK; unique (organization_id, id) and organization-scoped branch code | Branch ownership must be enforced in tenant-scoped relationships |
| Student | Integer primary key; organization_id integer FK; nullable branch_id; student_code unique within organization; full_name; status constrained to active/inactive/graduated/suspended | Existing Student is an academic-domain record, not a Hudoorak User account |
| Student-to-User link | No user_id or identity-link model is present in the inspected Student model | A linking mechanism must be explicitly designed; do not assume one exists |
| Employee | No Employee ORM model is present in the inspected model package | Employee semantics must be designed before staff persistence |
| User/Membership | No production identity ORM model is authorized by this workstream | Do not implement these entities yet |

The existing Student model's nullable branch_id and direct branch foreign key are not silently repaired by this proposal. A separate data-quality and composite-tenant-FK review is required before migration.

The repository's accepted API design uses opaque string identifiers at the HTTP boundary. Their physical representation has not yet been approved. The existing prototype uses integer primary keys for Organization, Branch and Student; they must not be re-keyed as part of this task.

## 3. Proposed logical domain

### 3.1 User — global account

User represents one person's global Hudoorak account, independent of any one institution, branch, academic record or employment record.

Proposed minimum responsibilities:
- stable immutable User identity;
- account lifecycle and security state;
- authentication credential references, not plaintext credentials;
- relationship to one or more verified or pending contact channels;
- no academic program, student number, employee number, branch role or institution-specific employment attributes.

A User may hold more than one institutional relationship. Platform-level authority remains separate from institutional Membership.

### 3.2 UserContact — verified contact ownership

Represent phone and email as explicit contact records rather than relying on one unqualified string field on User.

Proposed attributes:
- contact_id;
- user_id;
- channel: phone or email;
- display_value;
- canonical_value;
- verification_state and verified_at;
- primary_for_channel;
- created_at and retired_at.

Rules proposed for review:
1. Only a verified, non-retired contact may be used as a sign-in or recovery identifier.
2. A verified canonical phone or email may belong to only one active User globally.
3. Pending/unverified contact values may temporarily collide. The verification transaction must enforce the unique verified claim atomically; only one claimant can win.
4. A failed uniqueness claim must not merge, reassign or disclose the other account. It returns a generic conflict and enters a safe support/review path.
5. To change a contact, verify the new value before promoting it. Keep the old verified contact active until the new one is confirmed, unless the owner explicitly retires it.
6. Each User may have at most one primary verified phone and one primary verified email. Student email may be absent. Staff/administrative onboarding retains the approved requirement for verified phone and email.
7. Never log verification codes, raw tokens or full contact values in audit or operational logs.

### 3.3 Membership — institutional access relationship

Membership represents a User's relationship with an institution or a specific branch. It is not an employment record, student academic record, or permission itself.

Proposed shape:
- membership_id;
- user_id;
- organization_id;
- scope_type: organization or branch;
- branch_id nullable only for organization-wide scope;
- membership lifecycle state;
- created_at, updated_at and ended_at;
- auditable state-change history.

Tenant invariants:
- branch-scoped membership must reference a branch belonging to the same organization;
- organization-wide membership must not carry a branch_id;
- authorization is derived server-side from the authenticated User, current Membership state, scope and separately approved role/permission assignments;
- a browser-supplied membership_id is only a selection request;
- ending or suspending a Membership never deletes the global User, Student or Employee record, and never erases historical attendance or audit evidence.

Membership state names, transitions, effects on sessions, reactivation and removal semantics remain subject to the unresolved membership lifecycle and AUTH-OPEN-12/RBAC decisions. This document does not approve IF-MEM-002.

### 3.4 Student — academic-domain record and identity link

The existing Student table remains an academic-domain record scoped to an Organization. It is not the User account.

Proposed link model: a separate StudentIdentityLink association rather than placing an unreviewed User field directly into the existing Student row.

Proposed association attributes:
- link_id;
- organization_id;
- student_id (legacy Student integer key);
- user_id (new User UUID);
- admission_source_record_id, where the link was established from an approved source record;
- link_state and verification evidence reference;
- linked_at, revoked_at and audit reference.

Proposed cardinality:
- a Student record may have at most one current User link within its institution;
- a User may have one Student identity record per institution, while remaining able to be a student in more than one institution;
- a User may separately be an Employee in the same institution;
- historical link attempts/revocations remain auditable, but only one current active link may exist on each side within the institution.

Any exceptional unlink/reassignment is prohibited by default until an institution-approved authority and two-sided audit procedure exist. It must never be used as an ordinary duplicate-cleanup shortcut.

### 3.5 Employee — institution employment-domain record

Employee is a separate institution-scoped domain record linked to a global User. It is not a User subtype and is not equivalent to Membership.

Recommended pilot minimum:
- employee_id;
- organization_id;
- user_id;
- optional institution-issued employee_reference;
- employment_state;
- created_at, updated_at and ended_at;
- optional source-system reference if an approved HR source is introduced later.

Recommended cardinality: one Employee identity record per User per Organization for the pilot. Branch access and job permissions are represented by Membership scope and separately approved Role assignments, not duplicated into Employee.

Do not add salary, national identifier, home address, date of birth, payroll, disciplinary details or broad HR attributes to the identity foundation unless a separately approved requirement and data-protection review calls for them.

The staff invitation remains the activation workflow. For the pilot, create or link the Employee record only after the invitee's User identity and institution relationship have been validated. A pending invitation is an Invitation record, not an active Employee record.

Candidate employment states (active, suspended, ended) are vocabulary proposals only. Their permitted transitions, authorized HR/registrar roles, rehire behavior and retention policy remain institution-owned decisions. No HR provider or automatic HR synchronization is assumed.

### 3.6 AdmissionSource and AdmissionSourceRecord

The owner has already approved both authorized CSV/XLSX import and integration with an existing academic/admissions system; either may be enabled independently or concurrently.

Proposed separation:
- AdmissionSource: institution-scoped configuration, source type, enabled state, versioned mappings and explicit precedence configuration;
- AdmissionImportBatch: one import/synchronization execution, its source configuration version, timestamps and safe processing result;
- AdmissionSourceRecord: one source-specific record, uniquely keyed by (organization_id, admission_source_id, external_record_key), with source version, source status, provenance and only the minimum required mapped fields;
- StudentIdentityLink: the explicit link from the Hudoorak Student record to the resolved User identity and, where applicable, source record.

The external_record_key is namespaced by its source and institution. It is not interchangeable with student_code or a global person identifier.

## 4. Proposed relationship diagram

The following is a logical relationship view, not a physical ERD or executable schema:

```mermaid
erDiagram
    USER ||--o{ USER_CONTACT : owns
    USER ||--o{ MEMBERSHIP : joins
    ORGANIZATION ||--o{ MEMBERSHIP : scopes
    BRANCH o|--o{ MEMBERSHIP : optionally_scopes
    MEMBERSHIP ||--o{ ROLE_ASSIGNMENT : receives
    ORGANIZATION ||--o{ STUDENT : contains
    BRANCH o|--o{ STUDENT : assigned_to
    USER ||--o{ STUDENT_IDENTITY_LINK : linked_through
    STUDENT ||--o{ STUDENT_IDENTITY_LINK : linked_through
    ORGANIZATION ||--o{ EMPLOYEE : employs
    USER ||--o{ EMPLOYEE : represented_by
    ORGANIZATION ||--o{ ADMISSION_SOURCE : configures
    ADMISSION_SOURCE ||--o{ ADMISSION_SOURCE_RECORD : imports
    ADMISSION_SOURCE_RECORD o|--o{ STUDENT_IDENTITY_LINK : evidence_for
```

The physical model must preserve tenant boundaries with composite keys/foreign keys wherever a child references an organization-owned parent. A UUID identifier alone does not prove tenant ownership.

## 5. AUTH-OPEN-07 — proposed phone/email normalization and uniqueness

### 5.1 Phone

Recommendation:
- normalize to E.164 using a maintained phone-number parsing library;
- require an explicit country/region selection when the user enters a national-format number; never infer country from server location, IP address or device locale;
- reject invalid, impossible or extension-bearing values as account identifiers;
- retain the user's display form separately from the canonical value;
- store canonical digits in a consistent representation and never use formatting differences as separate identities.

A leading '+' international number is the preferred input. E.164 supports a maximum of 15 digits after the international prefix; a valid national number must be interpreted using an explicit region.

### 5.2 Email

Recommendation:
- trim surrounding whitespace;
- normalize Unicode to NFC;
- normalize the domain using IDNA and lowercase its canonical form;
- adopt an explicit Hudoorak account policy for case-insensitive email login/uniqueness, if approved by the owner;
- do not strip plus-tags, remove dots, apply provider-specific aliases or assume Gmail-specific equivalence;
- retain the entered display form separately.

Because email local-part case behavior is not universally identical across providers, the case-insensitive account policy must be recorded as Hudoorak's explicit product rule and verified by the selected email provider. It must not be introduced silently by a database LOWER() index.

### 5.3 Uniqueness and verification

Recommended uniqueness domain: global across all Users, regardless of account state, not per institution, because one global User account is used across memberships. A verified, non-retired contact remains reserved to its owning User until it is explicitly retired through an approved, verified and audited release process; suspending or disabling the User does not release the contact.

- Unique verified canonical phone across active, non-retired phone contacts.
- Unique verified canonical email across active, non-retired email contacts, subject to approval of the case policy above.
- Partial uniqueness applies only to verified, non-retired contacts; pending duplicates do not establish ownership.
- Verification and unique-claim finalization must occur in one database transaction protected by a database unique constraint. A pre-check alone is race-prone.
- Contact equality never establishes account ownership or merges accounts.
- A person who cannot prove access to a conflicting contact must use the approved manual account-recovery/identity-review process; support staff must not simply transfer the contact.

### 5.4 Contact acceptance tests

- National phone input without explicit country selection is rejected.
- Equivalent valid phone representations normalize to the same E.164 value.
- Invalid and extension-bearing account phone values are rejected.
- Email domain case/IDNA normalization is deterministic.
- Plus aliases and dot variations are not collapsed.
- Two pending unverified accounts may hold the same value, but only one can complete verification.
- Concurrent verification attempts for the same canonical contact produce exactly one verified owner.
- A verified contact cannot be claimed by a second User, including across institutions.
- Changing a primary contact preserves the prior value until the replacement is verified.
- No contact collision path merges Users or reveals another account's existence.

## 6. AUTH-OPEN-11 — proposed Employee domain record

Recommended pilot rule:
- Employee is institution-scoped and references one global User.
- Membership continues to control institutional/branch access; Employee does not grant access by itself.
- The pilot keeps only an optional institution-issued employee reference and a minimal employment state; no unsupported HR attributes are introduced.
- Staff invitation and acceptance remain the only approved onboarding direction for staff; a separate HR import is not assumed.
- A User may have Student and Employee records in the same institution.
- One User may have Employee records in different institutions.
- Employee suspension/ending does not automatically delete the User or erase historical actions.
- Membership access revocation and session invalidation must follow their own approved policies; employment state alone must not be treated as a complete authorization check.

Still required from the institution before AUTH-OPEN-11 can be closed:
1. the authoritative institution role that confirms employment identity and changes employment state;
2. whether the pilot needs employee_reference at all, and its uniqueness scope;
3. the approved employment-state transitions, termination/rehire behavior and historical-retention rule;
4. whether HR integration is in scope for the pilot (recommended: no; invitation-only staff onboarding first).

## 7. AUTH-OPEN-13 — proposed identifier strategy

### 7.1 Recommendation

Use UUIDv4 identifiers for new identity-owned entities:
- User;
- UserContact;
- Membership;
- Employee;
- StudentIdentityLink;
- AdmissionSource and AdmissionSourceRecord;
- Invitation and session records;
- identity-owned audit correlation/reference entities where required.

UUIDv4 is preferred over sequential integers because identity/API references should not reveal record counts or be trivially enumerable. It is preferred over time-ordered public IDs for this privacy-sensitive boundary because the public identifier need not reveal creation time.

Identifiers must be generated using a cryptographically secure UUID implementation. API schemas should type these values as strings with UUID format where the resource contract is finalized.

### 7.2 Legacy compatibility

- Do not re-key existing Organization, Branch or Student integer primary keys in this change.
- Keep legacy INTEGER foreign keys inside the persistence adapter for relationships to those existing tables until a separately reviewed migration strategy exists.
- Before exposing an existing Organization, Branch or Student resource through a new identity API, add an opaque UUID public reference and unique constraint through an approved additive migration, or use another approved opaque reference mapping.
- Never expose student_code as a User identifier, and never use it alone as proof of ownership.
- Do not change the existing gate-attendance API's identifier representation without a dedicated compatibility review.
- Map UUID public references to legacy integer keys only in trusted repository/adapters; never accept client-supplied legacy integer IDs as proof of tenant scope.

### 7.3 Identifier invariants

- UUIDs are identifiers, not authorization tokens or secrets.
- Every protected operation still validates authenticated User, Membership state, permission and tenant scope.
- IDs are unique within their resource type and stable for the lifetime of the resource.
- No sequential identity IDs are exposed in new identity endpoints.
- No prototype database primary key is re-keyed by this design proposal.

## 8. AUTH-OPEN-10 — admission eligibility and collision proposal

### 8.1 Decisions already settled

- The pilot may support authorized CSV/XLSX import and an existing academic/admissions-system integration.
- Either source may be enabled alone or concurrently.
- Authorized institution administrators need configurable activation, scope, versioned field mapping, supported synchronization/import settings and explicit source precedence.
- This product direction does not identify the academic-system vendor/protocol or determine which source is authoritative for each field.

### 8.2 Recommended identity and matching rules

1. Every imported record must be tied to one institution, one configured AdmissionSource and one stable external_record_key.
2. The unique source identity is (organization_id, admission_source_id, external_record_key). A student number is a business attribute, not a global source key.
3. Eligibility must use an institution-approved allowlist mapping from each source's status values. Unknown, unmapped or stale statuses are ineligible by default.
4. Source precedence is configured per field, versioned and audited. Conflicting values that cannot be resolved by that configuration are quarantined for institutional review; last-write-wins is prohibited for identity-critical fields.
5. A claim must resolve one exact source record within the authenticated institution. Name similarity, fuzzy matching or student number alone is insufficient.
6. Ownership must be proven through a verified contact channel tied to trusted institutional admission data, or through a supervised identity-check procedure approved by the registrar. A contact supplied only by the claimant is not proof that the claimant owns the source record.
7. If no trusted source contact exists, or multiple source records/Users/Student records conflict, hold the claim for authorized review. Do not create a second User to bypass the collision.
8. A Student record may be linked only once at a time; a User may have one Student identity per institution. Cross-institution matches do not authorize cross-institution linking.
9. Import replay is idempotent by source + external_record_key + source version/batch identity. A changed source key or conflicting ownership is a review case, not an automatic reassignment.
10. Preserve source provenance, mapping version, import batch, observed status, and decision/audit references. Store only minimum necessary data, protect sensitive source fields, and apply the approved retention schedule when it is finalized.

### 8.3 AUTH-OPEN-10 decisions still requiring the institution

| Required owner decision | Why engineering cannot infer it |
|---|---|
| Academic system vendor, API/protocol and permitted access method | The actual institution system and its technical owner are not identified |
| Authoritative source per field when CSV and academic system disagree | The institution must decide which registrar-managed data is authoritative |
| Exact eligible admission/registration statuses and their mapping | Local academic policy determines who is eligible |
| Trusted ownership evidence available in each source (verified phone/email, official reference, supervised check) | Source data quality and institutional identity procedures are unknown |
| Registrar role authorized to resolve ambiguous/colliding claims | This is an institutional authority decision and RBAC is still open |
| Correction, withdrawal, transfer and stale-record handling | These are academic lifecycle policies, not safe engineering defaults |
| Retention period and allowed source-field set | Must align with institutional policy and data-protection review |

Until these are approved and implemented:
- do not import real admission records;
- do not auto-link or activate a Student/Membership;
- do not resolve ambiguous claims automatically;
- keep AUTH-OPEN-10 OPEN and block real admission reconciliation.

## 9. Proposed tenant and integrity constraints

The physical ERD must enforce, not merely document:
- Membership branch belongs to the same Organization as the Membership.
- StudentIdentityLink's student and organization belong together.
- AdmissionSourceRecord belongs to the same Organization as its AdmissionSource.
- StudentIdentityLink evidence cannot reference a source record from another Organization.
- Employee belongs to the Organization in which its User relationship is established.
- User is global; tenant-owned children include organization_id and use composite foreign keys where needed.
- No child-row tenant scope is inferred from a client request.

The exact PostgreSQL DDL, composite unique keys, partial indexes, deletion policies and transaction boundaries require a separate physical ERD review. The existing Student.branch_id nullable/direct-FK arrangement must be inspected against current data before adding any stricter composite constraint.

## 10. Crosswalk to existing requirements, interfaces and tests

| Decision | Canonical requirements / interfaces | Required test families |
|---|---|---|
| AUTH-OPEN-07 | REQ-001, REQ-006..013; IF-AUTH-001, IF-AUTH-006, IF-IDENTITY-001..005, IF-USER-001..002 | Phone/email normalization, verified uniqueness, race conditions, contact change, duplicate collision, non-enumeration |
| AUTH-OPEN-10 | REQ-007..009; IF-IDENTITY-001..003 | Source-scoped record lookup, eligibility allowlist, ownership proof, duplicate/race/cross-tenant denial, quarantine, reviewer authority, import replay |
| AUTH-OPEN-11 | REQ-010..013, REQ-021; IF-IDENTITY-004..005, IF-USER-001..002, IF-MEM-001 | User/Employee/Membership separation, one Employee per User per institution, invitation activation, status separation, history preservation |
| AUTH-OPEN-13 | REQ-001..003, REQ-007..013, REQ-021..025; all 21 accepted logical interfaces | UUID validation/uniqueness, no sequential-ID exposure, public-to-legacy mapping, FK integrity, tenant-bound reference rejection, no prototype re-key |

These are test obligations for the design review. They have not been implemented or executed by this proposal.

## 11. Implementation gate and prohibited work

The following work remains prohibited until the relevant design and decision approvals are recorded:
- identity ORM models and Alembic migrations;
- changes to existing Organization, Branch or Student primary keys;
- user/student automatic linking, account merging or contact reassignment;
- real admission imports or academic-system credentials;
- Employee activation beyond the accepted invite-only direction;
- production contact verification, sign-in or recovery adapters;
- effective role grants or protected identity routes;
- changes to the accepted 34-operation OpenAPI contract.

After owner and institutional decisions are approved, the next technical artifact should be a physical PostgreSQL ERD and constraint matrix. It must include composite tenant FKs, unique/partial indexes, delete/retention behavior, migration/backfill plan, audit atomicity and disposable-PostgreSQL integration tests. ORM/migrations come only after that review.

## 12. Review checklist and open status

| Review item | Proposal status |
|---|---|
| User / Membership / Student / Employee separation | Defined logically; owner review required |
| Contact canonicalization and global verified uniqueness | Recommended; AUTH-OPEN-07 remains OPEN |
| Admission source identity and collision safety | Proposed; AUTH-OPEN-10 remains OPEN pending institutional decisions |
| Employee minimum record and lifecycle boundary | Recommended; AUTH-OPEN-11 remains OPEN pending institution decision |
| UUIDv4 identity identifier direction and legacy compatibility | Recommended; AUTH-OPEN-13 remains OPEN pending owner approval |
| Physical ERD, PostgreSQL DDL, indexes and composite FKs | Not produced; blocked on review |
| ORM models, migrations and runtime adapters | Not implemented or authorized |
| Existing SQLite database and production schema | Untouched by this proposal |

## 13. Review decision

**PROPOSED — NOT YET ACCEPTED.**

This artifact advances RG-04 design work but does not pass RG-04. The owner must review the recommendations in Sections 5–8, and the institution must supply the AUTH-OPEN-10 and AUTH-OPEN-11 policy facts listed above. Any accepted decision must be copied into the canonical security decision register and traceability, with matching OpenAPI, acceptance-criteria, security and test updates where applicable.


## 14. Owner-approved sub-decisions — 2026-12-14

The project owner accepted the following recommendations as bounded design decisions:

### AUTH-OPEN-07 — contact canonicalization and ownership

- Phone numbers use E.164 canonicalization. National-format input must carry an explicitly selected region; the service must not infer the region from IP address, server location or device locale.
- Hudoorak treats email login and uniqueness as case-insensitive. Preserve the entered display form.
- Do not strip plus-tags, remove dots or apply provider-specific alias collapsing.
- A verified, non-retired canonical phone or email is globally reserved to one User regardless of whether that User is active, suspended or disabled. Account state alone does not release the contact.

### AUTH-OPEN-13 — identity identifiers and legacy compatibility

- New identity-owned entities use UUIDv4 identifiers stored as PostgreSQL native UUID values.
- Existing Organization, Branch and Student primary keys remain INTEGER and are not re-keyed.
- Newly approved identity API resources may expose canonical UUID strings. UUIDs do not replace authentication, permission or tenant-scope checks.

These decisions are accepted at the product/design level. AUTH-OPEN-07 remains OPEN for ownership proof, safe release/recovery, historical collision handling, provider compatibility and transaction controls. AUTH-OPEN-13 remains OPEN for public opaque-reference mapping of existing Organization/Branch/Student records and API compatibility details.

## 15. Physical-model preparation boundary

The next artifact is a draft physical PostgreSQL ERD and constraint catalogue. It may specify native UUID columns, legacy INTEGER references, verified-contact partial unique indexes and composite tenant foreign-key candidates. It must leave institution-owned admission eligibility, employee lifecycle, membership overlap, reviewer authority, and global audit-scope decisions explicitly unresolved.

No SQLAlchemy model, DDL, Alembic migration, route, permission or runtime behavior is authorized by this proposal or its owner-approved sub-decisions.
