# HUD-DB-01 — PostgreSQL 18 Input and Identity Data Contract

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Version | 0.1 |
| Status | ENGINEERING BASELINE PROPOSAL — NOT DDL APPROVAL |
| Target | PostgreSQL 18.x |
| Related | HUD-SRS-001 v1.0; HUD-BE-04.8..04.18; HUD-BE-04.13 |
| Scope | Normalize inbound data and define database compatibility before permissions |

## 1. Purpose and interpretation

This document treats the requested database preparation as **schema and input normalization**, not as permission to anonymize or rewrite real student records. Test data must be synthetic or properly anonymized. No real university data is to be imported into development or test environments without separate authority.

The objective is to make the database accept the approved business inputs consistently, preserve legacy references, prevent invalid tenant relationships, and establish a trustworthy data foundation for authorization.

This is a design and validation baseline. It does not authorize production DDL, ORM changes, migrations, imports, or permission grants.

## 2. Canonical database boundaries

The PostgreSQL database is divided by ownership, not by UI role:

| Schema | Owns | Must not own |
|---|---|---|
| public | Existing Organization, Branch, Student and current legacy records | New identity lifecycle tables |
| identity | Global User, verified contacts, Membership, Employee, Student link and admission-source/import metadata | Password/MFA/session secrets until their own approved physical designs |
| audit | Existing audit ledger and approved append-only audit events | Passwords, tokens, biometric embeddings or raw source rows |
| security | Future permission definitions, role templates, assignments and delegations after AUTH-OPEN-12 approval | UI display labels as authorization truth |
| auth | Future credentials, sessions and challenge records only after AUTH-OPEN-01..06/14/16 approval | Business membership or student ownership |

Do not create the auth or security tables merely because the schemas are listed here. Schema creation itself is a separately reviewed migration action.

## 3. Input-to-storage contract

| Input or source | Normalization before persistence | Stored representation | Required validation |
|---|---|---|---|
| Email address | Apply the approved Hudoorak case-insensitive canonicalization policy using one versioned application function; retain the original entered form | UserContact.display_value + canonical_value | Do not strip plus-tags, dots or provider aliases. Reject blank/invalid canonical values. Unicode/domain edge rules remain part of AUTH-OPEN-07 closure. |
| Phone number | Accept E.164 directly, or require explicit region selection before converting national-format input | UserContact.display_value + canonical_value in E.164 form | Enforce + followed by 2–15 digits, first digit after + non-zero. No country is inferred from user location. |
| User ID | Generate UUIDv4 in the trusted backend | PostgreSQL native UUID | Never accept caller-supplied user_id as the identity of the authenticated actor. |
| Membership ID | Generate UUIDv4 in backend; context selection receives opaque ID only | PostgreSQL native UUID | Load by authenticated owner, verify current state and tenant relationship on each protected request. |
| Organization / Branch IDs | Resolve from authoritative server-side records | Existing INTEGER keys | Never treat request-body IDs as proof of tenant authority. |
| Student ID | Resolve against the existing Student row and institution relationship | Existing INTEGER key plus new identity-owned UUID link | Preserve legacy PK. Add (organization_id, id) candidate key only after approved PostgreSQL preflight and migration review. |
| Employee reference | Accept only when institution confirms its meaning and uniqueness scope | Optional bounded string | Do not infer HR number rules. No HR integration in pilot. |
| Admission row | Validate against institution-approved source, status allowlist and versioned field mapping | Source-scoped record + append-only row outcome | UNKNOWN/ambiguous/stale status cannot create a User, Student link or Membership. No scraping or lookup-site identity proof. |
| Date/time | Parse with explicit offset or an institution-configured timezone; persist absolute instant | TIMESTAMPTZ | Do not store naive timestamps for event instants. Preserve source/local display separately only when needed. |
| Display text | Unicode-normalize for the specific field without altering meaning; validate length and control characters | TEXT/VARCHAR with bounded constraints | Display names are not unique identity keys. Do not merge accounts by similar names. |
| Audit metadata | Construct from an allowlist at the service boundary | JSONB allowlisted facts | Never include raw contact values, passwords, verification codes, session/invitation tokens, face images, embeddings or unfiltered provider errors. |

## 4. Type and key decisions

1. New identity-owned primary keys: UUIDv4 stored as PostgreSQL UUID.
2. Existing Organization, Branch and Student primary keys: preserve INTEGER exactly.
3. Tenant foreign keys: composite references where a child stores both Organization and Branch.
4. Time: TIMESTAMPTZ for event instants, lifecycle changes and audit times.
5. Flexible import mappings: JSONB only for versioned, schema-validated allowlisted configuration; not arbitrary academic records.
6. Sensitive values: do not store plaintext credential material in generic identity tables.
7. Deletion: RESTRICT for identity, membership and audit history; lifecycle is represented as controlled state transitions.

## 5. Required constraints before data is considered authorization-ready

| Data invariant | Database enforcement | Application enforcement |
|---|---|---|
| A verified, non-retired contact belongs to one User globally | Partial unique index over (channel, canonical_value) | Verification, replacement and collision workflow |
| A User has at most one current Membership per exact approved scope | Partial unique indexes after coexistence policy approval | Membership lifecycle and authority checks |
| A Branch belongs to the same Organization as the Membership | Composite FK (organization_id, branch_id) | Derive scope from trusted Membership |
| A linked Student belongs to the stated Organization | Composite FK (organization_id, student_id) to a reviewed candidate key | Registrar-authoritative ownership proof |
| A student source record is eligible | Not a simple database boolean alone | Versioned source rules and reviewer workflow |
| An Employee is active for staff authorization | Referential integrity plus lifecycle state | Authorization checks current Employee state |
| Audit tenant scope is truthful | Scope CHECKs, FKs and explicit PLATFORM scope | Server-derived actor/scope and read-policy enforcement |
| A role assignment cannot exceed Membership scope | Composite scope references/constraints where practical | AuthorizationPort evaluates scope and resource relationships |

Database constraints preserve data integrity; they do not prove that a person is entitled to perform an action.

## 6. Required indexes and query patterns

Keep indexes aligned with actual access paths:

- UserContact: unique current verified contact; current contacts by (user_id, channel).
- Membership: current Memberships by (user_id, organization_id, branch_id, lifecycle_state).
- Student link: one active link per (organization_id, student_id); conditional one active Student per User/Organization only after Registrar confirms cardinality.
- Admission imports: (organization_id, source_id, batch_id), row reference unique per batch, source-record history by source and observed time.
- Audit: scope/time indexes; do not index raw PII or secret-bearing JSON fields.
- Security: lookup indexes by selected Membership and assignment/delegation effective status only after the physical RBAC model is accepted.

Do not add an index merely because a column exists. Verify candidate plans with EXPLAIN (ANALYZE, BUFFERS) against synthetic pilot-scale data before production adoption.

## 7. Data acceptance pipeline

Every inbound record must pass these gates in order:

1. Transport validation — media type, size, encoding, schema and rate limits.
2. Parsing — reject malformed input; do not coerce invalid identifiers silently.
3. Canonicalization — E.164 phone and approved email canonicalization.
4. Referential resolution — resolve Organization, Branch, Student and source IDs from trusted server records.
5. Domain validation — state, eligibility, ownership, date and cross-field invariants.
6. Authorization — verify the actor may create or change the target object in the selected Membership context.
7. Transaction — persist business change, audit event and idempotency outcome atomically where required.
8. Post-commit effects — notifications and other external effects through an outbox; failure must not roll back a committed attendance event.
9. Reconciliation — record safe outcome codes and counts; quarantine ambiguous import rows.

The UI's validation is advisory. The API and database remain authoritative.

## 8. Preflight and migration gate

The read-only PostgreSQL 18 script is:

scripts/preflight/rg04_student_tenant_integrity_preflight.sql

It checks Student/Organization/Branch integrity and catalog state in a REPEATABLE READ READ ONLY transaction, then rolls back. It has not been executed.

Before the additive Student key or any identity migration:
- use an authorized disposable PostgreSQL 18.x database with synthetic/anonymized data;
- capture server version, database identity and Alembic revision;
- review NULL branch distribution and cross-organization mismatch results;
- record exact current constraints and indexes;
- pass the preflight and the candidate-key/link integration tests;
- prepare backup, rollback/forward-recovery and maintenance-window plans.

Never run the preflight or an experimental migration against the local SQLite prototype or a live university database.

## 9. Permission-readiness conclusion

The data model is permission-ready only when:
- the authenticated User can be resolved independently from the selected Membership;
- the selected Membership is revalidated and maps to exactly one Organization/Branch scope;
- resource ownership and cross-tenant relations are enforced;
- Employee/Student lifecycle state is known;
- audit actor and scope can be derived server-side;
- the authorization policy and its revocation consistency are approved.

Membership existence, role labels, valid UUIDs and foreign keys do not grant permissions.

## 10. Outstanding decisions

- AUTH-OPEN-07: complete contact ownership proof, release/recovery and Unicode/domain normalization edge cases.
- AUTH-OPEN-10: OIU Registrar/ICTC authoritative admissions source, eligibility milestone, stable source key and API/export authority.
- AUTH-OPEN-11: Employee authority and lifecycle.
- AUTH-OPEN-12: permission catalogue, role mapping, assignment and delegation governance.
- AUTH-OPEN-13: legacy public-reference exposure and compatibility.
- AUD-ERD-01: Security/Audit review of shared audit scope.
- AUD-ERD-02: Legal/Privacy/Security hold authority, permitted records, retention and purge policy.
- PostgreSQL 18 preflight and proposal-local database test execution.

**Verdict:** input normalization and relational integrity are specified. No runtime schema, roles, RLS policies or effective permissions have been deployed.


## 11. Test-data de-identification and input safety

No real student/staff dataset has been supplied or modified. For database development and permission tests, use synthetic data by default. If an institution-authorized source snapshot is necessary, de-identify it in a controlled staging environment before it reaches developer laptops, GitHub, CI artifacts or shared test databases.

Required process:

1. **Classify fields.** Identify direct identifiers (name, phone, email, student/employee number, national ID, address, face image/embedding) and quasi-identifiers (fine-grained birth/attendance dates, small branch/course cohorts, rare status combinations and free text).
2. **Prefer synthetic rows.** Generate fake Users, contacts, Students, Employees and attendance histories that satisfy the real constraints. Use mocked ContactVerificationPort and notification sinks; never send test messages to real phone/email destinations.
3. **Replace direct identifiers.** Do not merely mask part of a real phone, student number or email. Generate synthetic values. Do not preserve real national IDs, contact values, credentials, face images or embeddings in test fixtures.
4. **Preserve relational shape safely.** If a test needs a source snapshot's relationship graph, generate a new random mapping for surrogate IDs and consistently rewrite every PK/FK reference. Do not expose production identifiers in the development dataset. Keep any temporary mapping outside the dataset under separate access control, then destroy it after validation.
5. **Transform quasi-identifiers.** Coarsen or synthesize granular dates, locations and rare attributes to reduce linkage risk while preserving only the ordering/relationships needed by the test. Free-text comments and audit metadata must be scrubbed or replaced with controlled synthetic text.
6. **Remove biometric material.** Face photographs, embeddings and liveness samples are excluded from ordinary SQL test fixtures. Biometric tests use generated/mock representations in isolated tests, never copied pilot templates.
7. **Validate privacy and utility.** Review whether combinations of remaining attributes can single out a student or staff member. Confirm that the resulting fixture still exercises the intended constraints and permission boundaries.
8. **Control outputs.** Query dumps, logs, exception traces, CSV exports and CI artifacts must follow the same de-identification rules. No re-identification key or mapping file is committed to Git.

Do not call a dataset “anonymous” merely because names were masked. De-identification reduces risk but may not remove re-identification risk; it requires evaluation of direct identifiers, quasi-identifiers and auxiliary information. NIST SP 800-188 recommends choosing a data-sharing model, evaluating re-identification risk, considering synthetic data, and validating both privacy and utility.

Reference: NIST SP 800-188, *De-Identifying Government Datasets: Techniques and Governance* (September 2023): https://csrc.nist.gov/pubs/sp/800/188/final

**Current state:** no real dataset was supplied, imported, transformed or changed. This section defines the safe test-data gate only.
