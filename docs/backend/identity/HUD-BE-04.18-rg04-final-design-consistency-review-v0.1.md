# HUD-BE-04.18 — RG-04 Final Design Consistency Review

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 |
| Version | 0.1 |
| Status | DESIGN CONSISTENCY REVIEW COMPLETE — RG-04 NOT PASSED |
| Branch | `feature/hudoorak-identity-domain-model-proposal` |
| Review date | 2026-12-14 |
| Scope | Documentation and design cross-check only |

## 1. Executive verdict

The current RG-04 design package is internally coherent enough to enter a formal owner/institution/security review. The package now covers the logical identity domain, candidate PostgreSQL table model, tenant constraints, unique indexes, admission import row history, membership scope, employee pilot boundary, global audit scope, legal holds, public source discovery and legacy Student preflight.

**RG-04 remains BLOCKED — NOT PASSED.** Several institution-owned and security-owned facts remain unknown; the physical identity ERD is still a proposal, not approved DDL. The disposable PostgreSQL 18 test database has since been used for the separate PR #7 audit/retention migration and privilege verification, but the legacy Student/Branch integrity preflight remains unexecuted. The project owner accepted the bounded AUD-ERD-01 and AUD-ERD-02 design directions (Section 14); Security/Audit and Legal/Privacy/Security authority approvals remain open. The identity ERD, admission, Membership and Employee-specific test obligations remain outstanding.

No implementation, ORM model, SQL DDL, Alembic migration, OpenAPI change, route, permission, database change or local SQLite access was performed in this review.

## 2. Artifacts included in the reviewed design package

| Artifact | Scope | Current standing |
|---|---|---|
| HUD-BE-04.8 | Logical User/Contact/Membership/Student/Employee/admission domain | Proposal; includes owner-approved bounded contact/UUID decisions |
| HUD-BE-04.9 | Seven engineering findings against the logical model | Engineering review; F-02/F-04/F-05/F-07 and institutional semantics remain open |
| HUD-BE-04.10 | Physical PostgreSQL tables, columns, composite FKs, partial indexes, migration sequence and action/interface/test mapping | Draft physical ERD; not accepted for DDL |
| HUD-BE-04.11 | Global audit scope and transactional atomicity | Project owner accepted Option A; Security/Audit and implementation gates remain open |
| HUD-BE-04.12 | Global/organization/branch legal-hold scope | Project owner accepted scope-aware design direction; legal/privacy/security authority and policy gates remain open |
| HUD-BE-04.13 | Read-only legacy Student and Branch integrity preflight | SQL plan prepared; not executed |
| HUD-BE-04.14 | Public OIU admissions source discovery | Official entry points identified; source authority and integration contract unconfirmed |
| HUD-BE-04.15 | Admission import versioning and row-level outcome history | Recommends append-only AdmissionImportRecordResult table |
| HUD-BE-04.16 | Membership scope coexistence and uniqueness | Candidate partial indexes and one-selected-context rule proposed |
| HUD-BE-04.17 | Employee pilot boundary/lifecycle | Invitation-only, minimal Employee, no HR integration recommended |

All ten supporting artifacts are referenced by the readiness record. The original accepted SRS, canonical REQ/IF identifiers and accepted OpenAPI contract remain unchanged.

## 3. Consistency checks performed

### 3.1 Owner-approved decisions

The proposal and canonical decision register agree on the bounded approvals:
- E.164 phone canonicalization; explicit region for national-format input; preserve display form.
- Case-insensitive Hudoorak email login/uniqueness; do not strip plus-tags, dots or provider aliases.
- Verified, non-retired phone/email ownership is globally unique to one User regardless of account state.
- UUIDv4/native PostgreSQL UUID for new identity-owned IDs; existing Organization, Branch and Student INTEGER keys remain unchanged.

AUTH-OPEN-07 remains OPEN for proof/release/recovery, historical collisions, provider compatibility and transaction controls. AUTH-OPEN-13 remains OPEN for legacy public-reference mapping and final API compatibility.

### 3.2 Existing data model compatibility

The reviewed Organization/Branch/Student models use INTEGER keys. The physical proposal preserves those keys and uses INTEGER tenant references. The Student branch_id remains nullable and is not silently assigned. The identity Student link uses the Organization/Student candidate key separately from the optional legacy Branch relationship.

The earlier BIGINT wording has been corrected in the active RG-04 proposal/readiness path; any remaining explanatory reference says the existing keys are not BIGINT.

### 3.3 Admission source and row history

The physical ERD now distinguishes:
- AdmissionSource and versioned AdmissionSourceConfig;
- AdmissionImportBatch, which records an execution;
- AdmissionSourceRecord, which is the stable current projection;
- AdmissionImportRecordResult, which preserves append-only row-level outcomes under the exact config version used.

The Mermaid relationship diagram was updated to include the batch→row-result, config→row-result and source-record→row-result relationships. The row-result composite FKs have corresponding source/config/batch candidate keys. No raw row, unrestricted source payload, national identifier, raw contact or portal credential is proposed for row-result storage.

AUTH-OPEN-10 remains OPEN/CRITICAL. Source ownership, field allowlist, eligible status codes, source version semantics, ownership evidence and registrar exception authority require institution confirmation.

### 3.4 Membership scope and uniqueness

The ERD and HUD-BE-04.16 now agree on candidate values `organization` and `branch` and the recommended current-row partial indexes:
- one current Organization Membership per User/Organization;
- one current Branch Membership per User/Organization/Branch;
- a suspended-but-not-ended Membership remains current and retains its uniqueness slot.

The proposal permits coexistence of institution and branch contexts only if the institution accepts it. Each protected request must use exactly one selected, server-revalidated Membership context; permissions are not implicitly unioned across other memberships. AUTH-OPEN-12 and membership lifecycle remain open.

### 3.5 Employee boundary

The logical and physical models keep Employee separate from User and Membership. The pilot recommendation remains invite-only staff onboarding and no HR provider integration. A suspended/ended Employee must not retain effective staff authorization, but the institution/security team must choose the enforceable Membership/session revocation strategy. Employee reference, multiple appointments, termination and rehire semantics remain open under AUTH-OPEN-11.

### 3.6 Audit and legal hold

The current Gate Attendance audit model was institution/branch-scoped and could not represent a global User event before an Organization relationship exists. HUD-BE-04.11 recommends a shared audit ledger with explicit PLATFORM/ORGANIZATION/BRANCH scope and scope-field CHECK constraints, preserving business+audit atomicity in the same PostgreSQL transaction. The project owner subsequently accepted Option A, as recorded in Section 14. Security/Audit approval of tenant isolation, authorized reads, metadata minimization and migration safety remains required.

HUD-BE-04.12 identified that the original RetentionHold model/API was branch-only. The project owner subsequently accepted the scope-aware hold design direction, including three scope-specific partial unique indexes and restrictions on non-branch targets. Legal/Privacy/Security approval of authority, allowed target categories, retention and purge behavior remains required.

Separate implementation evidence exists in PR #7 (`feature/hudoorak-audit-hold-scope`, head `ef64488a63015d20892bd6670f8b746ba59ea70a)): it adds scoped audit/hold models, a PostgreSQL migration, branch-scope RLS/privileges for the current app role, and PostgreSQL integration tests. PR #7 remains open and unmerged. Its workflow run #125 completed successfully, running migration-role provisioning, restricted Alembic upgrade, ORM/schema parity checks and the unit/PostgreSQL integration suite (95 tests). This is evidence for the bounded audit/retention implementation only; it does not approve the physical identity ERD, close the external authority reviews, or establish full tenant isolation.

### 3.7 Interface and screen traceability

HUD-BE-04.10 maps each physical data group to screens/workflows, existing canonical REQ/IF identifiers where they exist, and expected test families. The review preserves these boundaries:
- source management UI is a proposal; no accepted source-configuration API or canonical IF IDs exist;
- Student reviewer screens are accepted only at desktop Arabic RTL; authority, read contracts, responsive and accessibility coverage remain incomplete;
- Membership removal remains `IF-MEM-002-PROPOSAL`;
- Employee lifecycle mutation operations do not exist in the accepted OpenAPI;
- role assignments and permission unions remain Draft/non-operational under AUTH-OPEN-12.

No new canonical IF or AC identifier was invented.

## 4. Test obligation inventory

| Test family | Proposed cases | Status |
|---|---:|---|
| Identity physical model / tenant / data constraints | ERD-T01..T21 (21) | Specified, not executed |
| Shared global audit scope and atomicity | AUD-T01..T18 (18) | Specified, not executed |
| Scope-aware legal holds | HOLD-T01..T18 (18) | Specified, not executed |
| Admission row-level import history | IMP-T01..IMP-T13 (13) | Specified, not executed |
| Membership scope and uniqueness | MEM-SCOPE-01..15 (15) | Specified, not executed |
| Employee pilot lifecycle | EMP-T01..EMP-T15 (15) | Specified, not executed |
| **Total proposal-local obligations** | **100** | **No execution evidence claimed** |

These IDs are proposal-local engineering obligations. They do not replace canonical Given/When/Then acceptance criteria. The existing RG-02 38 tests are isolated domain/port/fake scaffolding and do not execute any of these new persistence, audit, import, membership, employee, or institutional policy tests.

## 5. Outstanding blockers before RG-04 can pass

| Blocker | Owner / evidence required |
|---|---|
| AUTH-OPEN-07 remainder | Security/product acceptance of contact ownership proof, release/recovery, historical collision cleanup, provider compatibility and transaction tests |
| AUTH-OPEN-10 | OIU Admissions/Registrar and ICTC confirmation of authoritative source, supported API/export, field allowlist, source key, eligible status mapping, ownership proof, conflict precedence and exception authority |
| AUTH-OPEN-11 | OIU HR/Registrar confirmation of employment authority, employee-reference necessity, status lifecycle, rehire/multiple appointments, retention and termination access effect |
| AUTH-OPEN-12 | Approved permission catalogue, role mapping, scope overlap/combination, delegation rules, grant process and trusted server-side authorizer design |
| AUTH-OPEN-13 remainder | Public opaque-reference mapping and API compatibility plan for legacy Organization/Branch/Student references |
| AUTH-OPEN-01/14/16 | Session context, revocation propagation, cookie/CSRF/origin/proxy and password-change effects |
| AUD-ERD-01 | Owner + security/audit acceptance of global audit scope and same-transaction design |
| AUD-ERD-02 | Legal/privacy/security approval of global hold authority, allowed categories, retention and purge behavior |
| Legacy Student preflight | Read-only result from a disposable PostgreSQL 18.x database, including branch/organization mismatch and constraint catalog |
| Physical ERD acceptance | Formal review of table/column inventory, all candidate keys/FKs/partial indexes, data minimization, audit atomicity, rollback and backfill sequence |
| Verification | Disposable PostgreSQL integration/constraint/concurrency/failure-injection and migration tests against the approved final schema |

No engineering assumption can replace institutional admission eligibility, employment authority, legal basis, or reviewer appointment.

## 6. Formal readiness verdict

**RG-04: BLOCKED — DESIGN PACKAGE PREPARED; NOT READY FOR ORM / DDL / MIGRATIONS.**

The current work has completed the available design and consistency preparation. It cannot be marked “finished” in the sense of a passed engineering gate because required institutional/security decisions, a target PostgreSQL data preflight, physical-design acceptance and executed PostgreSQL tests are still missing.

The only safe next implementation transition is after those blockers are closed: approve the physical ERD, then create SQLAlchemy models and Alembic migrations as small additive steps, with disposable PostgreSQL tests and explicit local application instructions. Existing SQLite must remain untouched.

RG-03 remains PARTIAL independently and will resume Figma responsive/LTR/accessibility completion when tool quota is available.

## 7. Review conclusion

**FINAL DESIGN CONSISTENCY REVIEW COMPLETE — RG-04 REMAINS BLOCKED.**

This document confirms that the proposal package is cross-linked and internally reviewed to the extent possible from the repository and public institutional information. It does not constitute approval of unresolved policies, passing runtime tests, or implementation readiness.


## 8. Subsequent R-05/R-06/R-07 proposal package consistency addendum — 2026-12-14

The original Sections 1–7 reviewed the RG-04 data/audit/admission/Membership/Employee package through HUD-BE-04.17. The following additional security and integration proposals were added afterwards and cross-linked in the canonical decision register and readiness gate:

| Added proposal | Decision / integration coverage | Consistency conclusion |
|---|---|---|
| HUD-BE-04.19 | AUTH-OPEN-01 session lifetime/revocation | Does not authorize session tables or runtime |
| HUD-BE-04.20 | AUTH-OPEN-14 cookie/CSRF/origin/proxy trust | Same-origin + Nginx recommendation; no middleware/config |
| HUD-BE-04.21 | AUTH-OPEN-16 password change/recovery session effects | Preserves distinct authenticated-change vs recovery semantics |
| HUD-BE-04.22 | AUTH-OPEN-03 MFA factors/recovery | WebAuthn/TOTP candidate policy; no factor store |
| HUD-BE-04.23 | AUTH-OPEN-05 abuse/rate limits | No numeric threshold or rate-limit adapter selected |
| HUD-BE-04.24 | AUTH-OPEN-06 Argon2id benchmark | No production cost profile selected; requires actual pilot host |
| HUD-BE-04.25 | AUTH-OPEN-04 contact challenge provider | Provider-neutral, purpose-bound challenge; no provider selected |
| HUD-BE-04.26 | AUTH-OPEN-08 invitation lifecycle | Token rotation/expiry/revocation proposal; no invitation runtime |
| HUD-BE-04.27 | AUTH-OPEN-12 RBAC and delegation | No canonical permission key or effective role map created |
| HUD-BE-04.28 | AUTH-OPEN-15 account linking/contact notifications | No automatic User merge or contact transfer |
| HUD-BE-04.29 | AUTH-OPEN-07 release/collision/recovery | Preserves global contact ownership until safe release |
| HUD-BE-04.30 | AUTH-OPEN-13 legacy public reference mapping | Additive public UUID recommendation; INTEGER keys and old API remain unchanged |
| HUD-BE-04.31 | AUTH-OPEN-02 MFA enforcement scope | Operation-risk catalogue proposal; no permission flags or enforcement code |
| HUD-BE-04.32 | AUTH-OPEN-12 Gate Attendance authorizer integration | Reuses existing fail-closed principal boundary; device identity remains separate |

### 8.1 Updated test obligation inventory

The original RG-04 design package contained 100 proposal-local tests (ERD/AUD/HOLD/IMP/Membership/Employee). The subsequent proposals add 297 proposal-local obligations:

| Test family | Count | Status |
|---|---:|---|
| SES-T01..SES-T22 | 22 | Specified, not executed |
| WEBSEC-T01..T20 | 20 | Specified, not executed |
| PWD-T01..PWD-T20 | 20 | Specified, not executed |
| MFA-T01..MFA-T22 | 22 | Specified, not executed |
| RATE-T01..RATE-T20 | 20 | Specified, not executed |
| ARGON-T01..ARGON-T18 | 18 | Specified; benchmark not run |
| CONTACT-T01..CONTACT-T24 | 24 | Specified, not executed |
| INV-T01..INV-T20 | 20 | Specified, not executed |
| RBAC-T01..RBAC-T34 | 34 | Specified, not executed |
| LINK-T01..LINK-T22 | 22 | Specified, not executed |
| CONTACT-REL-T01..T18 | 18 | Specified, not executed |
| MFA-SCOPE-T01..T18 | 18 | Specified, not executed |
| GATE-AUTH-T01..T21 | 21 | Specified, not executed |
| IDREF-T01..IDREF-T18 | 18 | Specified, not executed |
| **Additional total** | **297** | **Not executed** |

Across the full proposal package the current design-only inventory is **397 proposal-local test obligations**. These do not replace canonical SRS AC/test IDs. The RG-02 38-test pass remains separate and does not execute these proposal cases.

### 8.2 Updated verdict

The additional security proposals improve decision-to-component-to-screen/test traceability but do not remove any institutional, security, legal, deployment or data-preflight blocker.

**RG-04 remains BLOCKED — NOT PASSED.** All AUTH-OPEN-01..16 remain OPEN in whole or part. No runtime behavior, physical schema, ORM model, migration, provider, permission or route is authorized by this addendum.


## 9. Audit migration compatibility correction — 2026-12-14

A final migration-sequence review found that HUD-BE-04.11's initial temporary `ORGANIZATION` default for `scope_type` was incompatible with legacy Gate Attendance writer rows that include a Branch ID. It could create a row that violates the proposed scope CHECK.

HUD-BE-04.11 now specifies an expand/compatibility/contract sequence: nullable scope_type without a default, backfill existing rows, a temporary BEFORE INSERT trigger that derives only legacy ORGANIZATION/BRANCH scope from the row's existing tenant identifiers, explicit PLATFORM scope for global writes, and trigger removal only after all application writers explicitly set scope_type.

AUD-T06/AUD-T07 were updated to reflect the corrected compatibility behavior. The review inventory count is unchanged because the same 18 AUD-T obligations remain, with clarified assertions.

No production code, ORM, migration, database or tests were changed/executed. AUD-ERD-01 remains a recommendation pending project/security/audit-owner acceptance; RG-04 remains BLOCKED.


## 10. Final audit / preflight / OIU source consistency update — 2026-12-14

The supporting design package received three precision updates after the initial consistency review:

1. **AUD-ERD-01:** HUD-BE-04.11's temporary ORGANIZATION default was found incompatible with legacy Branch audit writes. It now uses a nullable column expansion, existing-row backfill, a temporary legacy-scope BEFORE INSERT trigger, explicit PLATFORM for global writes, and trigger removal after all writers explicitly set scope. AUD-T06/T07 were clarified.
2. **AUD-ERD-02:** HUD-BE-04.12 now explicitly removes the temporary BRANCH default only after existing hold writers set scope_type='BRANCH'. HOLD-T15 records old-writer compatibility and post-rollout explicit scope. Current branch hold APIs remain branch-only.
3. **Legacy Student and OIU discovery:** HUD-BE-04.13 now requires a PostgreSQL read-only repeatable-read transaction, checks transaction_read_only=on, and explicitly qualifies the public schema. HUD-BE-04.14 has an updated official-service inventory, including separate student portal, academic registration and registration-completion pages. It still does not establish an authorized API/export or authoritative source.

These are documentation/procedure corrections only. No database preflight was run; no code, model, migration, API, permission or live student data was changed. The proposal-local test count remains 397 specified / 0 executed.


## 11. Proposal-local test inventory scope clarification — 2026-12-14

The reported 397 proposal-local tests are the sum of the families explicitly tabulated in HUD-BE-04.33: RG-04 data/tenant/audit/import/Membership/Employee tests plus the later R-05/R-06/R-07 security proposals. This is not the total number of test obligations across the entire project. Separate RG-03 proposal-local families (including SRC-01..SRC-08 and UI-RVW-01..UI-RVW-09) and the canonical HUD-SRS-001 test suite are not included in the 397 count and remain required at their own gates.

All 397 enumerated obligations remain specified / 0 executed; the RG-02 38-test pass remains separate.


## 12. Legal-hold index and target-scope precision correction — 2026-12-14

A final schema cross-check against the inherited `RetentionHold` model/migration found that the existing `uq_retention_holds_one_active_target` partial unique index must be explicitly replaced. HUD-BE-04.12 now creates and validates the three PLATFORM/ORGANIZATION/BRANCH partial unique indexes before dropping the legacy index in the same migration transaction. ORM metadata must also remove the old index and declare the three replacements.

The non-branch legal-hold proposal now has a database CHECK limiting PLATFORM and ORGANIZATION holds to `AUDIT_EVENT` targets; HOLD-T02/HOLD-T03 were refined. Existing branch targets and branch-only API remain unchanged.

No code, model, migration or executable tests changed. The project owner later accepted the scope-aware design direction (see Section 14); AUD-ERD-02 remains open pending legal/privacy/security authority; RG-04 remains blocked.


## 13. Updated OIU source-system discovery and eligibility boundary — 2026-12-14

HUD-BE-04.14 was extended with a current official OIU homepage/service-directory comparison. The public ICTC directory describes 20 services across student, academic, administrative/financial and graduate domains. The university links separately to student registration-data completion, academic admission/registration, results, university-number lookup and student services.

A second indexed registration-completion host (`ereg.oiu.edu.sd`) was surfaced, but the page could not be independently opened during read-only discovery. It may be an alias, replacement or separate deployment relative to `student.oiuictc.com`; no canonical host is inferred. The actual student eligibility milestone may occur after initial form submission, since the public university site describes further college review and fee steps. Registrar confirmation is mandatory.

AUTH-OPEN-10 remains OPEN/CRITICAL. No authenticated portal, student data, API, database or credential was accessed. The RG-04 design package remains blocked on institutional source/status/ownership evidence.


## 14. Project-owner acceptance reconciliation — 2026-12-14

The project owner has now accepted the two audit design directions:
- **AUD-ERD-01:** Option A, one shared audit ledger with explicit PLATFORM / ORGANIZATION / BRANCH scope and same-database transaction atomicity.
- **AUD-ERD-02:** scope-aware legal-hold data model aligned to the audit scope, three replacement partial unique indexes, trusted target-scope derivation, and non-branch AUDIT_EVENT-only targets.

This removes the project-owner design-choice blocker only. Security/Audit approval for AUD-ERD-01 and Legal/Privacy/Security approval for AUD-ERD-02 are still required. Retention duration, purge policy, hold authority, platform/institution permissions and any new API/UI remain unapproved. The physical identity ERD, disposable PostgreSQL preflight and all relevant executable test families are still outstanding. Therefore **RG-04 remains BLOCKED** and no schema, ORM, migration, route or permission is authorized for runtime use by this owner-acceptance record alone.


## 15. Follow-up PostgreSQL audit/retention verification evidence — 2026-12-14

The separate PR #7 implementation branch provides additional, bounded evidence after the original design-only review:

- GitHub Actions **Backend Attendance Tests**, PR run #125, completed successfully on PR #7 head `ef64488a63015d20892bd6670f8b746ba59ea70a`.
- The workflow successfully provisioned restricted PostgreSQL migration roles, applied migrations using the restricted migrator role, checked ORM metadata against the migrated PostgreSQL schema, and ran the unit/PostgreSQL integration suite; the job log reports **95 tests passed**.
- The PostgreSQL suite includes four scoped audit/retention integration tests and five least-privilege role tests. The project owner also separately ran the five runtime privilege tests locally against the disposable `hudoorak_migration_test` database; all five passed.
- The owner completed read-only inspection of RLS flags, policies, schema privileges and table/column access on the disposable test database. This audit was rolled back and did not change the database.
- PR #7 remains Draft, open and unmerged. No migration was run against `hudoorak_dev`.

This evidence supersedes earlier statements that no audit/retention PostgreSQL verification had been executed. It does **not** mean that every AUD-T/HOLD-T proposal-local obligation has passed: no exact test-ID mapping has yet been approved, and the 397 proposal-local inventory remains conservative until each obligation is individually mapped and credited. The Student/Branch legacy data preflight, identity physical ERD approval, institutional admissions/employment decisions, and Security/Audit plus Legal/Privacy reviews remain outstanding. **RG-04 therefore remains BLOCKED.**


## 16. Identity port and runtime-boundary review — 2026-12-14

A follow-up source review compared the accepted OpenAPI specification, RG-02 domain/port scaffolding, RG-04 scope proposals and the inherited Gate Attendance API.

### 16.1 Platform authorization scope is not yet representable by the current port

`backend/modules/identity/domain/value_objects.py` defines `ResourceScope` with a required `organization_id` and optional `branch_id`. `AuthorizationPort.require(..., scope: ResourceScope)` therefore represents Organization and Branch scopes, but cannot express the PLATFORM scope that the RBAC proposal explicitly identifies.

This is a real design gap for the Platform Admin workspace, not permission to encode platform authority as a dummy Organization. Before RG-07 runtime authorization, the approved scope model must represent PLATFORM / ORGANIZATION / BRANCH explicitly (for example through a typed scope union or equivalent closed model), and tests must prove that Platform scope never implicitly grants institutional attendance access. The exact model must be accepted with AUTH-OPEN-12; no new scope type or permission grant is introduced by this review.

### 16.2 Membership scope matching in the test fake hardened separately

The original `FakeMembershipContext.assert_scope` could allow a Branch Membership to pass a check against an Organization-level resource because it skipped branch comparison when the target branch was null. That was inconsistent with HUD-BE-04.16's rule that a Branch Membership cannot perform Organization-wide administration and that scope must not broaden implicitly.

The follow-up is isolated in Draft PR #8 (`feature/hudoorak-membership-scope-fake-hardening`, head `c779ba2cf271fe31aaaa9484af5c9cc420a76154`). It requires exact selected-membership/resource scope equality in the test fake and adds negative tests in both cross-level directions. Identity Contract and Foundation Tests workflow run #40 completed successfully, including contract invariants, OpenAPI 3.1 validation, compile checks and identity foundation unit tests. No runtime, API, database or permission behavior changed. PR #8 remains Draft and unmerged.

### 16.3 Student reviewer read workflow is still incomplete

The accepted OpenAPI has the decision operation but does not yet define the canonical pending-queue list and request-detail read operations. The current `RegistrationReviewPort.get_pending` is a single-request read and is not a queue-list contract. Reviewer appointment, conflict/self-review controls, interface identifiers and the remaining responsive/LTR/accessibility UI verification remain open under RG-03 / AUTH-OPEN-09. Do not invent IF IDs or enable student self-registration review until the institution accepts those read contracts and reviewer authority.

### 16.4 Gate Attendance administration remains fail-closed

The inherited `backend/main.py` includes the Gate Attendance admin router but does not configure `app.state.attendance_admin_authorizer`. The admin dependency in `backend/modules/attendance/api.py` consequently returns HTTP 503 while no trusted resolver is configured. This is the correct safety boundary today. The five existing route permission literals are not a complete approved permission catalogue, and the device-authentication path remains separate from human administrator identity.

The future adapter must use a server-resolved session, one selected Membership, the approved explicit scope model and the canonical AuthorizationPort/policy. No request-supplied user, organization, branch, role or permission value may construct `AttendanceAdminPrincipal`. AUTH-OPEN-01/02/12/14 and the Gate Attendance integration tests remain prerequisites.

### 16.5 Runtime implementation status

The identity package currently contains framework-free value objects, typed errors and 13 port protocols plus test-only fakes. There is still no production identity ORM, migration, router, password/session/MFA/contact provider adapter, RBAC engine or application wiring. The OpenAPI file remains a draft contract, not a live API. The RG-02 38-test acceptance and later PR #8 test hardening are test-scaffolding evidence only.

**Review conclusion:** the current identity architecture is a sound separation-of-concerns foundation, but Platform scope modeling, reviewer read contracts, approved RBAC and real identity runtime are still open. RG-04 remains BLOCKED; RG-05 through RG-08 remain gated by their component-specific prerequisites.

## 17. Tenant-isolation design review and missing verification obligations — 2026-12-15

### 17.1 Evidence reviewed

The project owner executed both read-only PostgreSQL 18.7 preflight scripts against the disposable hudoorak_migration_test database:

- Student/Organization/Branch integrity preflight: psql exit code 0, READ ONLY / REPEATABLE READ, ROLLBACK. The database had zero Student rows, so its zero mismatch/duplicate counts are vacuous for actual row-level integrity. Constraint catalog entries were reported validated, but representative cross-tenant rows were not tested.
- Security/ACL/RLS inventory: psql exit code 0, READ ONLY / REPEATABLE READ, ROLLBACK. The command used the postgres login. The audit-login effective-privilege columns describe postgres, not the app role; direct ACL entries show hudoorak_app has schema USAGE and no schema CREATE in the inspected schemas.
- Runtime-role privilege tests remain 5/5 passed locally and in the PR #7 test evidence already recorded above.
- No changes were made to PostgreSQL roles, grants, policies, schemas, tables or data; hudoorak_dev was not used.

### 17.2 Actual RLS boundary versus required tenant boundary

The current PR #7 migration creates two policies for hudoorak_app:

| Relation | Current predicate | What it proves | What it does not prove |
|---|---|---|---|
| audit.audit_events | scope_type = 'BRANCH' | App cannot access PLATFORM/ORGANIZATION-scope audit rows through this policy | No Organization, Branch, User or Membership-specific row isolation |
| public.retention_holds | scope_type = 'BRANCH' | App cannot access PLATFORM/ORGANIZATION-scope hold rows through this policy | No tenant-specific hold isolation |

Both tables have RLS enabled and not forced. The app login is not the table owner and is not BYPASSRLS, so it is subject to the policies. Owners and privileged migration paths remain capable of bypassing ordinary RLS protections and must remain out of application request paths.

The broader inventory found only these two RLS-enabled relations. The app has SELECT privileges on tenant-bearing legacy relations including Organizations, Branches and Students, and on Gate Attendance relations; those grants are not themselves tenant filters. The existing design document HUD-DB-02 already proposes transaction-local context, table-family boundaries and default-deny behavior, but this is not implemented as a complete runtime/database policy set.

**Finding:** the current implementation provides least-privilege object grants and a BRANCH-versus-non-BRANCH scope guard for two relations. It does not establish full tenant isolation. Do not describe it as cross-organization or cross-branch RLS.

### 17.3 Tenant context contract to preserve

Before runtime implementation, authorization must follow this order:

1. Authenticate a server-side Session and derive the User; never trust User, Organization, Branch, Role or permission values from request JSON, query strings or headers.
2. Load the exact selected Membership for that User, then revalidate lifecycle state, Organization ownership, scope type and Branch relationship on every protected request.
3. Resolve Organization and, where applicable, Branch from persisted Membership/resource relationships. A client-supplied membership ID is only a selector and is not proof of authority.
4. For organization-wide versus branch-specific work, enforce the approved scope policy. A Branch Membership must not silently broaden to Organization-wide administration, and permission sets from multiple Memberships must never be unioned.
5. Begin a database transaction and establish a transaction-local tenant context only after the preceding server-side checks. Use parameterized context-setting values; COMMIT/ROLLBACK must clear the context before a pooled connection is reused.
6. Apply both application AuthorizationPort checks and reviewed database row policies. RLS is defense-in-depth, not a substitute for business authorization.
7. Keep worker, device, migrator, owner and platform-authorized work on distinct, explicitly reviewed principals and routes.

The existing HUD-DB-02 threat note remains material: ordinary custom PostgreSQL GUCs are caller-settable by SQL executed under the shared database credential. Transaction-local GUC context helps prevent accidental query omissions and pooling leaks; it does not independently defeat arbitrary SQL execution after SQL injection or a compromised backend credential. Parameterized SQL, minimized grants, restricted network access and an explicit compromise threat model remain mandatory.

### 17.4 Supplemental tenant-isolation test plan

The following TISO-T01..TISO-T21 IDs are **supplemental proposal-local test obligations**, not canonical SRS test IDs and not included in the previously reported 397-item inventory. They are not implemented or executed.

| ID | Required negative/positive assertion |
|---|---|
| TISO-T01 | Missing tenant context denies tenant SELECTs and rejects tenant writes (default deny). |
| TISO-T02 | Malformed, incomplete, stale or mutually inconsistent User/Membership/Organization/Branch context fails closed. |
| TISO-T03 | A User/Membership in Organization A cannot read Organization B's Organization, Branch, Student, Employee, Membership or attendance rows. |
| TISO-T04 | Organization A cannot insert a row referencing Organization B or create a child row under B's parent. |
| TISO-T05 | An update cannot move an existing row from Organization A to B; both USING and WITH CHECK boundaries are tested. |
| TISO-T06 | Delete operations, where an approved delete route exists, cannot delete another tenant's rows; unapproved delete operations remain unavailable. |
| TISO-T07 | Branch A cannot read sibling Branch B rows, including attendance, devices, schedules and branch-scoped holds. |
| TISO-T08 | Branch A cannot create, update or correct records in sibling Branch B. |
| TISO-T09 | An Organization-scoped Membership can perform only explicitly approved organization-scope actions and cannot inherit platform authority. |
| TISO-T10 | A Branch-scoped Membership cannot perform organization-wide or sibling-branch administration. |
| TISO-T11 | A Membership belonging to another User, or a suspended/ended Membership, cannot establish a usable request context. |
| TISO-T12 | Tampered client-supplied organization_id/branch_id/role/permissions cannot override values derived from the Session, Membership and persisted resource. |
| TISO-T13 | Direct-object-reference changes (foreign Student/Branch/Attendance IDs) return a non-disclosing denial and reveal no foreign record metadata. |
| TISO-T14 | Composite foreign keys reject cross-Organization Membership, StudentIdentityLink, Employee and admission/source relationships. |
| TISO-T15 | Search, pagination totals, exports, aggregates and report queries do not leak counts or rows from another Organization/Branch. |
| TISO-T16 | Reusing a pooled connection after COMMIT does not retain the previous tenant context. |
| TISO-T17 | Reusing a pooled connection after ROLLBACK, timeout or exception does not retain tenant context. |
| TISO-T18 | Concurrent requests using different tenant contexts cannot observe or overwrite each other's context on pooled connections. |
| TISO-T19 | Audit and legal-hold reads enforce the same trusted Organization/Branch boundary; PLATFORM/ORGANIZATION access is denied to ordinary tenant principals. |
| TISO-T20 | Every approved tenant-bearing table is included in an explicit RLS/authorization inventory, and positive/negative tests run as the actual non-owner hudoorak_app login. |
| TISO-T21 | App, worker, readonly, migrator and owner role boundaries are tested separately; FastAPI never connects as postgres, owner or migrator. |

### 17.5 Required implementation and evidence sequence

1. Create synthetic fixtures for at least two Organizations and two Branches per Organization, with multiple Users and overlapping Organization/Branch Membership types. Do not use live OIU student records.
2. Map every tenant-bearing relation and every API read/write/export to its canonical REQ/IF/permission and selected scope.
3. Finalize explicit scope types including PLATFORM / ORGANIZATION / BRANCH; the existing ResourceScope limitation in Section 16.1 must be resolved through AUTH-OPEN-12.
4. Implement one server-side Membership/context resolver and fail closed for missing, stale, suspended or cross-User context.
5. Design per-table SELECT/INSERT/UPDATE/DELETE policies and exact grants; consider FORCE ROW LEVEL SECURITY and owner/migration workflows table by table. Do not apply broad policies or blanket grants.
6. Execute TISO-T01..TISO-T21 plus composite-FK, concurrency, API IDOR, pagination/export and audit-failure tests as the actual app role. Include pool reuse and rollback cases.
7. Re-run the Student preflight against non-empty synthetic data and deliberately invalid fixture attempts; verify both constraint rejection and unchanged database after rollback.
8. Obtain Security/Audit and Legal/Privacy approvals where applicable, then propose a separate minimal migration PR only after the tests and threat review justify each permission/policy change.

**Review outcome:** tenant isolation is a documented design requirement, not an implemented or proven control across Hudoorak. The 21 supplemental test obligations are specified / 0 executed. No database permissions or policies are changed by this review. **RG-04 remains BLOCKED — NOT PASSED.**


## 18. Executable synthetic tenant-isolation probes — 2026-12-15

PR #9 adds a first executable diagnostic subset for the TISO test family. It seeds two Organizations with two Branches each, one Student per Branch, and branch-scoped audit/retention fixtures. Database reads run as the actual `hudoorak_app` LOGIN after checking its non-superuser/NOBYPASSRLS attributes.

CI runs #129 (push) and #130 (pull request) passed on the test-code commit with 102 tests and 4 expected failures. The baseline probe passed and demonstrated broad app visibility across all fixture rows in the absence of context. The expected failures are explicit open obligations:
- missing-context default deny;
- selected Organization boundary;
- selected Branch boundary across Branches, Students, audit events and retention holds;
- Student Organization/Branch composite consistency.

These are not 4 fully passed TISO tests. They demonstrate that the required assertions still fail under the current schema/policies. The broader TISO-T01..TISO-T21 inventory remains only partially implemented; authenticated Membership provenance, write isolation, pooled-connection lifecycle, forged client scope, SQL-injection threat coverage and full permission mapping remain outstanding.

The PR makes no GRANT, REVOKE, RLS, ORM, migration or runtime change. It is a Draft child of PR #7. RG-04 remains BLOCKED.


## 19. Local tenant probe reproduction — 2026-12-15

The same seven-test tenant probe suite was executed on the user's local PostgreSQL 18.7 `hudoorak_migration_test` database with the real `hudoorak_app` login. It completed in 0.553 seconds with process exit code 0 and four expected failures. The passing baseline confirms cross-tenant fixture visibility without context; the four expected failures continue to identify absent no-context default deny, Organization filtering, Branch/audit/hold filtering and Student/Branch same-Organization enforcement.

This local run corroborates the CI diagnosis but does not pass tenant isolation. No role, grant, RLS policy or migration was changed, and `hudoorak_dev` was not touched. RG-04 remains BLOCKED.
