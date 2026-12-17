# HUD-BE-04.33 — AUTH-OPEN Decision Coverage and Closure Matrix

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 |
| Version | 0.1 |
| Status | DESIGN TRACEABILITY / CLOSURE CONTROL — NOT A SECURITY APPROVAL |
| Branch | feature/hudoorak-identity-domain-model-proposal |
| Review date | 2026-12-14 |
| Baselines | HUD-SRS-001 v1.0; HUD-BE-03.1..03.5; HUD-BE-04 readiness gate |

## 1. Purpose

This matrix consolidates every AUTH-OPEN decision, its latest design proposal, existing operation/interface/screen boundary, accountable authority, remaining evidence and implementation gate. Its purpose is to prevent a proposal from being mistaken for an approved security policy or a passing implementation test.

**Status rule:** all 16 AUTH-OPEN decisions remain OPEN unless their canonical decision record is explicitly updated after approval and the required implementation/test evidence is attached. A recommendation, owner acceptance of a bounded sub-decision, green contract CI, or test-only fake does not close the full decision.

## 2. Consolidated AUTH-OPEN status

| Decision | Design coverage / latest proposal | Existing interface and screen boundary | Remaining authority / evidence | Effect while open |
|---|---|---|---|---|
| AUTH-OPEN-01 Session lifetime, renewal and revocation | HUD-BE-04.19 — opaque server-side sessions, candidate idle/absolute timeouts, rotation, revocation and single Membership context | createAuthenticationSession, listMySessions, revokeMySession, revokeOtherMySessions; HUD-03.6 / HUD-03.16 | Security approval of lifetime, concurrent sessions, stale-access guarantee, cache/revocation propagation and password/Membership effects; actual host/integration tests | Blocks real session store and all session-bound protected identity behavior |
| AUTH-OPEN-02 MFA enforcement scope | HUD-BE-04.31 — manager MFA and candidate sensitive-operation catalogue | verifyMfaChallenge and sensitive identity/RBAC/Gate Attendance actions; HUD-03.6 / HUD-03.16 / HUD-03.17 / HUD-03.18 | Security/Product decision on additional categories, exact sensitive operations, enrollment deadlines, exceptions, step-up assurance and break-glass governance | Blocks privileged sessions and sensitive operations until scope is approved |
| AUTH-OPEN-03 MFA factors and recovery | HUD-BE-04.22 — WebAuthn/passkey preferred; TOTP controlled alternative; single-use recovery codes; supervised lost-factor recovery | verifyMfaChallenge, startMfaEnrollment, verifyMfaEnrollment, removeMyMfaFactor, regenerateMyRecoveryCodes; HUD-03.6 / HUD-03.16 | Factor profile, WebAuthn/RP/origin settings, TOTP parameters, recovery-code format/count, lost-device proof, reset authority and assurance assessment | Blocks real factor enrollment/reset and manager MFA adapter |
| AUTH-OPEN-04 Contact provider and challenge lifecycle | HUD-BE-04.25 — provider-neutral one-time purpose-bound challenge, keyed verifier, outbox, anti-enumeration | startContactVerification, confirmContactVerification, requestPasswordRecovery, completePasswordRecovery, invitation operations; HUD-03.6 / HUD-03.16 / HUD-03.17 | Product/ICTC/Legal/Security choice of SMS/email provider or institution gateway, Sudan coverage, cost, SLA, data processing, fallback and secret management | Blocks real email/SMS delivery and contact-provider adapter |
| AUTH-OPEN-05 Rate limits and abuse | HUD-BE-04.23 — layered account/source/purpose buckets, progressive cooldown, shared state, fail closed | Authentication, MFA, recovery, contact, registration and invitation operations; HUD-03.6 / HUD-03.17 | Numeric limits, lockout/unlock policy, pilot traffic/NAT/provider measurements, state-store availability and incident runbook | Blocks real auth/contact provider paths and abuse-control activation |
| AUTH-OPEN-06 Password hash parameters | HUD-BE-04.24 — Argon2id benchmark plan, bounded concurrency and rehash policy | createAuthenticationSession, changeMyPassword, completePasswordRecovery; HUD-03.6 / HUD-03.16 | Identify actual Al-Arda pilot host; benchmark CPU/RAM/container limits under concurrency; approve costs/rehash strategy; reconcile accepted 12-character SRS policy with chosen assurance model | Blocks real password hash storage and password adapters |
| AUTH-OPEN-07 Contact normalization/uniqueness | Bounded owner-approved rules recorded in canonical register; HUD-BE-04.29 — contact release, collisions, recycled numbers and recovery | start/confirm contact verification, updateMyProfile, preloaded Student claim; HUD-03.6 / HUD-03.16 | Approve proof of release, lost-old-channel recovery, historical collision cleanup, recycled-number retention/tombstone and transactional uniqueness tests | Blocks final contact persistence/unique-index policy and real linking |
| AUTH-OPEN-08 Staff invitation lifecycle | HUD-BE-04.26 — recipient-bound one-time token, candidate 7-day expiry, resend rotation, revocation and inviter revalidation | createStaffInvitation, acceptStaffInvitation; HUD-03.17 / HUD-03.6 | Approve expiry, resend/cooldown counts, cancellation authority, role-request semantics, invitation-delivery provider and acceptance authority | Blocks real invitation-token service and staff activation |
| AUTH-OPEN-09 Student reviewer workflow | HUD-BE-04.4/.5/.6/.7 and HUD-03-23 — action traceability, reviewer authority and GET read-contract proposals; owner accepted desktop RTL designs only | decideStudentRegistration / IF-IDENTITY-003; candidate queue/detail reads; HUD-03.6 and reviewer proposal | Institution appoints reviewer authority; formal reviewer grant governance, self-review/conflict rules; approve read operations/IFs; complete responsive/LTR/accessibility and E2E evidence | Blocks operational self-registration review and student pilot activation |
| AUTH-OPEN-10 Admission eligibility and identity collision | HUD-BE-04.8/.10/.14/.15 — source model, OIU public source discovery, row-history design and conflict quarantine | claimPreloadedStudentAdmission, submitStudentRegistration, decideStudentRegistration; source-management frame proposal | OIU Registrar/Admissions and ICTC confirm authoritative source, API/export, stable external key, eligible statuses, field allowlist, ownership proof, precedence, correction/transfer and exception authority | Blocks real admission imports, identity reconciliation and Student linking |
| AUTH-OPEN-11 Employee domain record | HUD-BE-04.8/.9/.10/.17 — minimal institution-scoped Employee; invitation-only; no HR integration recommended | createStaffInvitation, acceptStaffInvitation, membership reads; HUD-03.17 / HUD-03.6 | Institution HR/Registrar confirms employment authority, employee-reference need, state transitions, rehire/multiple appointments, retention and termination-to-access revocation | Blocks final Employee schema constraints and real staff onboarding |
| AUTH-OPEN-12 RBAC and delegation | HUD-BE-04.16/.27 — Membership-bound RBAC, no permission union, scope/approval ceilings and bounded delegation | IF-RBAC-001..004; list/assign role, delegation list/request/decide/revoke; HUD-03.18 / HUD-03.17 | Security/Product/Institution approve permission catalogue and canonical keys, role mappings, platform/institution/branch boundaries, grant/approval process, delegation list/expiry, revalidation and separation of duties | Blocks all effective grants, protected identity routes and Gate Attendance admin resolver |
| AUTH-OPEN-13 Identifier strategy | Owner-approved UUIDv4/native PostgreSQL UUID for new identity keys; HUD-BE-04.30 — additive legacy public-reference mapping | Identity APIs and legacy Organization/Branch/Student references; HUD-03.6 / HUD-03.16 / HUD-03.17 | Backend/database acceptance of public_reference columns, API UUID exposure inventory, additive backfill and Gate Attendance compatibility tests | Blocks final public API identifier freeze and legacy resource mapping |
| AUTH-OPEN-14 Cookie/CSRF/origin/proxy trust | HUD-BE-04.20 — same-origin React/API through Nginx, host-only secure cookie, synchronizer CSRF, exact origin and proxy trust | Cookie-authenticated mutations; HUD-03.6 / HUD-03.16 | Security/Deployment approves cookie name/flags, CSRF bootstrap/rotation contract detail, trusted hostname/origins, TLS/HSTS, Nginx proxy chain and direct-ingress controls | Blocks browser session and state-changing cookie-authenticated operations |
| AUTH-OPEN-15 Account linking/contact notifications | HUD-BE-04.28 — authenticated contact change, old/new notification, exact Student record proof and no auto-merge | updateMyProfile, contact verification, claimPreloadedStudentAdmission; HUD-03.6 / HUD-03.16 | Product/Security/Registrar approve old-channel notification sequence, lost-channel proof, collision support, contact-change cooldown and notification failure response | Blocks real contact replacement, account linking and supervised collision resolution |
| AUTH-OPEN-16 Password-change session effects | HUD-BE-04.21 — authenticated change revokes other sessions/rotates current; recovery revokes all/fresh sign-in | changeMyPassword, requestPasswordRecovery, completePasswordRecovery and session APIs; HUD-03.6 / HUD-03.16 | Security/Owner accepts current-session retention vs revocation, recovery invalidation, notification and concurrent credential/session transaction tests | Blocks real password-change/recovery session behavior |

## 3. Additional physical and operational blockers

| Blocker | Supporting artifact | Required closure evidence |
|---|---|---|
| AUD-ERD-01 global audit scope | HUD-BE-04.11 | Project-owner acceptance recorded for Option A; Security/Audit review of tenant isolation, authorized reads, metadata minimization and migration safety remains required |
| AUD-ERD-02 global legal hold | HUD-BE-04.12 | Project-owner acceptance recorded for scope-aware design; Legal/Privacy/Security must still approve authority, permitted records, retention schedule and purge behavior |
| Student legacy integrity | HUD-BE-04.13 | Read-only preflight from a disposable PostgreSQL 18 database: Student↔Organization, branch mismatch, dangling branch, NULL branch distribution and constraint inventory |
| Admissions integration | HUD-BE-04.14/.15 | Written OIU ICTC/Registrar source authority and supported API/export plus field/status mapping and import tests |
| Physical ERD | HUD-BE-04.10/.18 | Formal schema/constraint/audit/retention/migration review and PostgreSQL tests |
| Gate Attendance Identity adapter | HUD-BE-04.32 | AUTH-OPEN-12, session/MFA gates and GATE-AUTH-T01..T21 pass before any admin resolver is wired |
| Pilot host Argon2 benchmark | HUD-BE-04.24 | Actual Al-Arda host class and container limits identified; benchmark and capacity evidence |
| Figma RG-03 | HUD-BE-04.7 and HUD-03-23 | Responsive, LTR, content consistency, screenshot and accessibility verification when Figma tooling is available |

## 4. Proposal-local test inventory

The design package specifies the following proposal-local test families:

| Test family | Count | Execution status |
|---|---:|---|
| ERD-T01..T21 | 21 | Specified; not executed |
| AUD-T01..T18 | 18 | Specified; not executed |
| HOLD-T01..T18 | 18 | Specified; not executed |
| IMP-T01..IMP-T13 | 13 | Specified; not executed |
| MEM-SCOPE-01..15 | 15 | Specified; not executed |
| EMP-T01..EMP-T15 | 15 | Specified; not executed |
| SES-T01..SES-T22 | 22 | Specified; not executed |
| WEBSEC-T01..T20 | 20 | Specified; not executed |
| PWD-T01..PWD-T20 | 20 | Specified; not executed |
| MFA-T01..MFA-T22 | 22 | Specified; not executed |
| RATE-T01..RATE-T20 | 20 | Specified; not executed |
| ARGON-T01..ARGON-T18 | 18 | Specified; benchmark not run |
| CONTACT-T01..CONTACT-T24 | 24 | Specified; not executed |
| INV-T01..INV-T20 | 20 | Specified; not executed |
| RBAC-T01..RBAC-T34 | 34 | Specified; not executed |
| LINK-T01..LINK-T22 | 22 | Specified; not executed |
| CONTACT-REL-T01..T18 | 18 | Specified; not executed |
| MFA-SCOPE-T01..T18 | 18 | Specified; not executed |
| GATE-AUTH-T01..T21 | 21 | Specified; not executed |
| IDREF-T01..IDREF-T18 | 18 | Specified; not executed |
| **Total** | **397** | **No proposal-local IDs credited as passed; supplemental PR #7 PostgreSQL evidence is recorded in Section 11** |

These IDs are proposal-local and do not replace canonical SRS acceptance criteria or test-case IDs. The existing RG-02 38-test success is separate isolated scaffolding evidence and does not execute any of the 397 proposal-local cases.

**Inventory scope note:** 397 is the sum of the test families explicitly listed in this matrix (the RG-04 physical/audit/import/Membership/Employee package plus the RG-05/R-06/R-07 security proposals). It is **not** the project-wide total of all specified tests. Separate RG-03 proposal-local families such as SRC-01..SRC-08 and UI-RVW-01..UI-RVW-09, as well as the canonical HUD-SRS-001 acceptance/test suite, are outside this 397 count. All such obligations must still be tracked and executed at their respective gates.


## 5. Mandatory closure rules

A decision can only move from OPEN to RESOLVED after:
1. The accountable authority's decision is recorded in the canonical security register.
2. Affected requirements and existing IF identifiers are updated without renumbering.
3. The screen/action/interface/test/security traceability is updated.
4. The approved API contract is changed only where required and strict CI is green on the exact commit.
5. The real adapter/schema/route is implemented under its component gate.
6. Relevant unit, integration, negative, tenant-isolation, abuse and audit-failure tests pass.
7. The exact PR commit is reviewed and release/merge is separately authorized.

A public source page, Figma visual acceptance, design proposal, test-only fake or documentation commit does not meet this closure threshold.

## 6. Current overall verdict

**AUTH-OPEN DECISION COVERAGE IS DOCUMENTED; ALL 16 SECURITY DECISIONS REMAIN OPEN IN WHOLE OR IN PART. RG-04 / RG-05 / RG-06 ARE NOT PASSED.**

The project now has a proposal or explicit institutional-evidence checklist for each of the 16 deferred decisions, but several decisions cannot be closed by engineering alone. Required external authorities include OIU ICTC, Admissions/Registrar, HR/Registrar, Security, Product, Legal/Privacy and Deployment/Operations.

No canonical security decision is marked RESOLVED by this coverage matrix. No new role, permission, API, model, migration, provider, credential or runtime behavior is authorized.


## 7. Supporting proposal precision updates — 2026-12-14

- AUD-ERD-01 migration compatibility now uses a temporary legacy-scope trigger, not a literal ORGANIZATION default that would conflict with Branch-scoped legacy rows.
- AUD-ERD-02 removes its temporary BRANCH default after the current hold writer explicitly supplies scope; current API remains branch-only.
- Legacy Student preflight now uses a read-only repeatable-read PostgreSQL transaction and explicit public-schema queries. It has not been run.
- OIU public-source discovery has been refreshed, but no machine API, approved export, authoritative record, eligible status mapping or reviewer authority has been confirmed by OIU.

These corrections do not change any AUTH-OPEN state or the 397 proposal-local, unexecuted test obligations.


## 8. Legal-hold physical constraint refinement — 2026-12-14

The scope-aware retention-hold proposal was refined to:
- replace the legacy partial unique index only after the three scope-specific indexes are created and validated;
- align ORM metadata to those three indexes;
- enforce that PLATFORM and ORGANIZATION holds apply only to AUDIT_EVENT targets, while existing attendance target types remain branch-only.

The proposal-local HOLD test count remains 18; HOLD-T02/HOLD-T03 were clarified, not added. No migration or executable test was performed. AUD-ERD-02 remains OPEN.


## 9. OIU admission-source discovery update — 2026-12-14

HUD-BE-04.14 now records the current official OIU homepage's distinct registration-completion, academic admission/registration, results, student-number lookup and student-services links plus the public ICTC directory's 20 services. An alternate indexed registration-completion host `ereg.oiu.edu.sd` was found but could not be independently opened; its relationship with `student.oiuictc.com` is unverified.

This discovery does not establish the authoritative pilot admission source, supported API/export, eligibility milestone/status, source key or legal data-sharing authority. AUTH-OPEN-10 remains OPEN/CRITICAL; no student data or portal credentials were accessed.


## 10. Project-owner acceptance recorded — 2026-12-14

The project owner accepted the recommended design directions for AUD-ERD-01 Option A and the AUD-ERD-02 scope-aware hold model. These approvals resolve the project-owner selection only. They do not close either decision for implementation: Security/Audit review remains required for the shared audit ledger, while Legal/Privacy/Security approval remains required for global/organization legal-hold authority and policy.

No canonical requirement/interface/permission or UI action is added by this approval. No migration or executable test is authorized or claimed. AUD-T01..T18 and HOLD-T01..T18 remain specified / not executed; the overall proposal-local inventory remains 397 specified / 0 executed.


## 11. Follow-up audit/retention implementation evidence — 2026-12-14

The proposal status above is supplemented by the independent implementation work in PR #7 (`feature/hudoorak-audit-hold-scope`, head `ef64488a63015d20892bd6670f8b746ba59ea70a`):

- PR #7 adds scoped AuditEvent and RetentionHold persistence models, a PostgreSQL migration, branch-only application-role RLS/privileges and explicit scope propagation from the existing attendance writers.
- GitHub Actions Backend Attendance Tests run **#125** completed successfully. The job provisioned restricted migration roles, ran Alembic with the restricted migrator, checked SQLAlchemy metadata against the migrated PostgreSQL schema, and completed the unit/PostgreSQL integration suite with **95 tests passed**.
- That suite includes four PostgreSQL scoped audit/retention tests and five PostgreSQL runtime-role privilege tests. The project owner separately ran the five runtime-role privilege tests locally against the disposable `hudoorak_migration_test` database; all five passed.
- The owner also performed a read-only audit of RLS policies and database privileges on that disposable test database; the transaction was rolled back. The `hudoorak_dev` database was not migrated.
- PR #7 remains Draft, open and unmerged. Its current RLS policy limits the application role to BRANCH-scope audit/hold rows; it is explicitly **not full organization/branch tenant isolation**.

These results are supplemental implementation and integration evidence, not blanket closure of the 397 proposal-local obligations. The four scoped audit/retention tests and five role tests have not yet been formally mapped one-to-one to AUD-T/HOLD-T/ERD-T identifiers in this matrix; therefore no proposal-local ID is credited as passed here. Likewise, these tests do not close Security/Audit or Legal/Privacy/Security review, do not execute the legacy Student/Branch preflight, and do not approve the physical identity ERD. **RG-04 and all AUTH-OPEN decisions therefore retain their existing blocked/open status unless separately closed through the formal rules in Section 5.**


## 12. Exact PR #7 test-evidence mapping — 2026-12-14

This section maps the actual test functions in PR #7 to the proposal-local obligations they exercise. **Mapping is not automatic test-ID credit:** an ID is marked PASS only when the executed test proves the complete assertion in the proposal. Partial overlap is recorded as PARTIAL and does not reduce the outstanding test count.

### 12.1 Scoped audit and retention PostgreSQL tests

Source: `tests/test_scoped_audit_retention_postgres.py` on PR #7 head `ef64488a63015d20892bd6670f8b746ba59ea70a`.

| Executed test | Actual assertion | Related proposal IDs | Coverage decision |
|---|---|---|---|
| `test_audit_accepts_platform_organization_and_branch_scopes` | Inserts and reads one PLATFORM, one ORGANIZATION and one BRANCH AuditEvent with the expected null/non-null scope fields | AUD-T02, AUD-T03, AUD-T04 | PARTIAL: positive shape coverage only. Does not prove AUD-T01 backfill/count preservation, AUD-T04 same-Organization FK rejection, or AUD-T18 historical ID preservation. |
| `test_audit_rejects_inconsistent_scope_columns` | Attempts PLATFORM scope with non-null organization_id and expects database IntegrityError | AUD-T02 | PARTIAL: one invalid PLATFORM shape only; does not cover all invalid scope combinations. |
| `test_legal_hold_supports_three_scopes_and_separate_uniqueness` | Inserts all three hold scopes for the same record ID; then rejects duplicate active holds in each scope | HOLD-T02, HOLD-T03, HOLD-T04, HOLD-T05 | PARTIAL: proves allowed scope shapes and per-scope uniqueness. Does not prove trusted target loading/scope matching, actor authority, audit atomicity, release, or migration backfill. |
| `test_non_audit_records_cannot_be_held_above_branch_scope` | Rejects GATE_EVENT at ORGANIZATION scope and GATE_CORRECTION at PLATFORM scope | HOLD-T02, HOLD-T03 | PARTIAL: exercises the non-branch AUDIT_EVENT-only constraint for two invalid examples; does not test every record type or target-scope matching. |

### 12.2 Runtime database privilege PostgreSQL tests

Source: `tests/test_runtime_database_privileges_postgres.py` on PR #7 head `ef64488a63015d20892bd6670f8b746ba59ea70a`.

| Executed test | Actual assertion | Related proposal IDs | Coverage decision |
|---|---|---|---|
| `test_app_has_only_the_implemented_read_and_insert_surface` | Checks app SELECT/INSERT allowlists, no DELETE on the listed surface, and no table access to biometric or Alembic tables | AUD-T14 (indirect protection only) | PARTIAL / supplementary DB privilege evidence. It does not inspect audit metadata payloads or prove redaction. No AUD-T14 credit. |
| `test_column_grants_keep_audit_and_hold_scope_immutable` | Confirms application role cannot insert/update scope_type or change hold tenant columns, while permitted columns remain writable | AUD-T13, HOLD-T06, HOLD-T07 | PARTIAL: prevents selecting scope/tenant columns through the tested SQL grants. Does not prove HTTP request spoofing rejection, trusted principal derivation or actual role-authority checks. No proposal ID credited. |
| `test_rls_is_enabled_for_branch_only_audit_and_holds` | Confirms PostgreSQL RLS is enabled on both tables | AUD-T10, AUD-T11, AUD-T12 | PARTIAL: RLS-enabled flag only; does not prove effective row filtering for institution, branch or platform principals. No proposal ID credited. |
| `test_worker_readonly_runtime_and_migrator_have_no_table_grants` | Confirms no table grants on the protected tables for the listed non-app roles and no audit-schema USAGE for worker/readonly | Supporting least-privilege control | Supplementary evidence; no direct AUD/HOLD proposal ID fully satisfied. |
| `test_app_insert_defaults_scope_and_cannot_choose_platform_scope` | Inserts PLATFORM/ORGANIZATION rows as privileged fixture setup, switches to `hudoorak_app`, verifies those rows are invisible, verifies default BRANCH writes, and rejects explicit PLATFORM inserts | AUD-T10, AUD-T12, AUD-T13, HOLD-T06, HOLD-T07 | PARTIAL: proves the current app-role boundary for PLATFORM/ORGANIZATION visibility and inability to choose PLATFORM through tested column grants/RLS. It does not prove per-Organization/per-Branch isolation, nor actual platform-authorizer behavior. No proposal ID credited. |

### 12.3 CI and owner-run execution evidence

- PR #7 Backend Attendance Tests run #125 completed successfully on the exact PR head. The job performed restricted migration-role provisioning, migration execution, ORM/PostgreSQL metadata parity, and the full unit/PostgreSQL integration suite; the job log reports 95 tests passed.
- The four scoped audit/retention tests and five runtime-role tests above are part of that CI suite.
- The project owner separately ran the five runtime-role tests against `hudoorak_migration_test`; 5/5 passed.
- The owner performed a read-only inspection of RLS policies, schema/table privileges and column grants on that disposable database; the transaction was rolled back.
- The migration downgrade/upgrade round-trip and `alembic check` evidence applies to the tested scope-aware audit/retention revision. Do not infer a local downgrade/upgrade test of the later runtime-privilege revision from that result.

### 12.4 What remains unproven

The following remain unexecuted or unproven and must not be described as passed:

- AUD-T01, AUD-T05..AUD-T09, AUD-T14..AUD-T18 in their full proposal meaning.
- HOLD-T01, HOLD-T06..HOLD-T18 in their full proposal meaning.
- All ERD-T, IMP-T, MEM-SCOPE and EMP-T obligations.
- Effective row-level isolation between two Organizations and between two Branches, including a real server-established tenant context.
- Identity create/contact state and audit atomicity; audit failure rollback for identity operations.
- Actual institution/platform audit-read authorizers and hold placement/release authorities.
- Legal hold target lookup with trusted scope derivation and race protection.
- The full read-only Student/Organization/Branch legacy integrity preflight and full security catalog preflight scripts.

**Updated evidence verdict:** PR #7 provides real schema, migration, least-privilege and bounded RLS integration evidence. It does not pass RG-04, does not close AUD-ERD-01/02 authority reviews, and does not establish full tenant isolation. The 397 proposal-local obligations remain 397 specified; this section maps partial overlaps but credits zero proposal-local IDs as fully passed.

## 13. PostgreSQL preflight execution and supplemental tenant-isolation coverage — 2026-12-15

The project owner executed both PostgreSQL 18.7 preflight scripts against the disposable hudoorak_migration_test database. Both completed with psql exit code 0 in REPEATABLE READ READ ONLY transactions and ended with ROLLBACK. No database object, role, grant, policy or data was changed; hudoorak_dev and live institutional data were not used.

| Preflight | Observed result | Evidence interpretation |
|---|---|---|
| Student/Organization/Branch integrity | Zero invalid/duplicate rows; inspected constraints reported validated; zero Student rows in the database | PASS for script execution and structural catalog inventory only. Row-level integrity is not proven because the data set is empty. |
| Security/ACL/RLS inventory | Role, membership, ACL, RLS, default privilege, SECURITY DEFINER and search_path inventory completed | PASS for read-only inventory execution. It is not an application tenant-isolation test. |

Security inventory interpretation:
- It ran as postgres. The audit_login_has_usage / audit_login_has_create diagnostic columns describe postgres, not hudoorak_app. Direct ACL rows showed hudoorak_app had schema USAGE but no CREATE on public and audit; PUBLIC had USAGE but no CREATE on public.
- The application, worker, migrator, owner, runtime and readonly roles had no SUPERUSER, CREATEDB, CREATEROLE, REPLICATION or BYPASSRLS attributes. The postgres administrative login remains privileged and must not be used by FastAPI.
- Exactly two RLS policies were present for hudoorak_app: audit.audit_events and public.retention_holds. They enforce scope_type = 'BRANCH' only. RLS was enabled but not forced. This prevents non-BRANCH scope access at those two relations; it does not establish per-Organization or per-Branch isolation.
- No default ACL entries, SECURITY DEFINER functions or role/database-specific search_path overrides were found at the inspected revision.
- The runtime-role test suite's local 5/5 pass remains supplementary evidence; it does not prove cross-tenant row filtering.

HUD-BE-04.18 Section 17 now specifies supplemental TISO-T01..TISO-T21 obligations for synthetic multi-tenant fixtures, membership validation, server-derived tenant context, cross-tenant reads/writes, IDOR, composite constraints, pooled-connection reuse, audit boundaries, and distinct database roles. These 21 obligations are **additional to** the original 397-item proposal-local inventory, not replacements or canonical SRS test IDs. All TISO cases are specified / 0 executed; none is credited as passed.

The next required data test must use synthetic data containing at least two Organizations and multiple Branches per Organization. The Student preflight then needs both valid and deliberately invalid cross-tenant relationship cases. The tenant-policy suite must execute as hudoorak_app, not postgres or a table owner.

**Status remains unchanged:** no AUTH-OPEN decision is closed by this evidence; RG-04 remains BLOCKED — NOT PASSED. No privilege or RLS change is justified until the per-table policy and server-context design is approved and the negative tests demonstrate the need.


## 14. TISO executable-probe evidence — 2026-12-15

PR #9 (`feature/hudoorak-tenant-isolation-probes`) adds a first PostgreSQL integration-test subset using a real `hudoorak_app` login and disposable synthetic fixtures: 2 Organizations, 4 Branches, 4 Students, 4 branch audit events and 4 branch retention holds.

CI push run #129 and pull-request run #130 succeeded on code head `6e9d1203105dd80f198772035cc7065204594de5` (102 tests, 4 expected failures). The baseline verified that all marked fixture rows are visible without tenant context. Expected failures record missing default deny, missing Organization/Branch filtering, missing audit/hold tenant filtering and missing Student-to-Branch same-Organization enforcement.

Do not credit any of TISO-T01..TISO-T21 as fully passed from this initial diagnostic subset. A passing baseline exposure test is evidence of a security gap, and expected failures are not passed tests. The suite does not yet prove Membership-authenticated context, write isolation, connection-pool safety or effective per-user authorization. RG-04 remains BLOCKED.


## 15. Local TISO probe execution — 2026-12-15

Local PostgreSQL 18.7 verification on `hudoorak_migration_test` reproduced the CI result: 7 tests, exit code 0, four expected failures. Credit only the diagnostic baseline, direct `hudoorak_app` identity check and fixture topology as executed. Do not credit the four expected-failure assertions as passed controls. No-context, Organization, Branch/audit/hold and Student/Branch same-Organization boundaries remain open. RG-04 remains BLOCKED.



## 16. Tenant Context and Membership Authorization proposal coverage

`HUD-BE-04.34` consolidates the proposed contract for server-derived context and Membership authorization. It maps directly to the outstanding decisions:
- AUTH-OPEN-01/14/16: Session-bound selected Membership, revalidation, revocation and transaction/request lifecycle;
- AUTH-OPEN-12: exact permission evaluation and no implicit role/permission union;
- AUTH-OPEN-13: legacy opaque-reference mapping remains separate;
- institutional Membership overlap/lifecycle decisions: Organization/Branch coexistence, branch transfer and suspension/ending;
- Security/infrastructure: shared DB credential compromise threat model and whether transaction-local GUC + RLS is sufficient.

The proposal adds TCTX-01..TCTX-25 test obligations. These are engineering proposal IDs, not canonical SRS AC/IF IDs. They do not close any AUTH-OPEN decision and do not authorize implementation or policy changes. PR #9's four expected failures remain open. RG-04 and RG-07 remain BLOCKED.



## 17. Tenant Context review findings and TCTX contract catalog

HUD-BE-04.35 identified material gaps to resolve before implementation:
1. Authorization subject must bind one selected Membership; the current User-only port/fake cannot prove no permission union.
2. Scope checks must be exact by default; current Branch-to-Organization metadata assertion is too broad.
3. SessionStorePort needs atomic active-Membership selection with context version/compare-and-set.
4. A narrow authenticated-user Membership bootstrap query must be specified before tenant context is established.
5. Membership, grant, resource scope and protected mutation require a single approved transaction/concurrency boundary.
6. Resource scope requires explicit PLATFORM/ORGANIZATION/BRANCH kind.
7. UnitOfWork requires an explicit same-connection tenant context capability and pool-reset proof.
8. Session-wide context-switch effects across browser tabs need stale-version conflict behavior.
9. GUC + RLS cannot be represented as protection against arbitrary SQL under the shared app credential.
10. OpenAPI membership selector and Gate Attendance branch principal must preserve the revised scope/context version contract.

HUD-BE-04.36 defines TCTX-001..044. The catalog-integrity validator only validates that test definitions are complete and correctly categorized; it is not evidence that the actual functional controls pass. All functional cases remain unexecuted. AUTH-OPEN-01/12/14/16 and institutional Membership lifecycle decisions remain open. RG-04/RG-07 remain BLOCKED.


## 18. HUD-BE-04.47 Authentication Security Policy Resolution — 2026-12-17

HUD-BE-04.47 establishes an engineering resolution baseline for AUTH-OPEN-01..16 on branch `feature/hudoorak-auth-policy-resolution`. It explicitly separates engineering-selected boundaries from approvals that require Security, Product, institution, Legal/Privacy or Deployment authority.

Key engineering boundaries recorded:
- Opaque revocable server-side sessions remain the session model; expiry and renewal values are not guessed.
- MFA is evaluated against effective server-side privilege and operation risk, not UI role labels; attendance biometrics and contact verification are not MFA.
- Contact challenges remain provider-neutral and purpose-bound until a real provider and data-processing authority are approved.
- Abuse controls are layered and shared across instances; numeric thresholds require pilot measurements and Operations approval.
- Argon2id is selected; OWASP's 19 MiB / 2 iterations / 1 lane is a benchmark floor only. Production parameters require benchmarking on the actual pilot host.
- Password policy has an explicit unresolved conflict: accepted SRS minimum 12 versus NIST SP 800-63B-4's 15 for single-factor and 8 when used only as part of MFA. No SRS requirement is silently changed.
- Browser security direction is host-only Secure/HttpOnly/SameSite=Lax cookie, synchronizer CSRF, exact Origin and configured proxy trust; deployment values remain unapproved.
- RBAC remains Membership-bound and deny-by-default; no protected business routes may be activated before RBAC and tenant-isolation gates pass.

**Status:** the work item is an engineering baseline, not formal security or institutional approval. AUTH-OPEN-01..16 remain OPEN or PARTIAL; none is marked RESOLVED by this section. No production route, database, migration, role grant, provider, or runtime behavior is authorized. The full register and release gates are in HUD-BE-04.47.


## 19. Existing password-authentication foundation audit — 2026-12-17

The HUD-BE-04.47 source inventory confirms that the current branch already contains `PasswordHasherPort`, the `PasswordHash` value object, a protected `UserAuthenticationRecord`, `UserRepositoryPort.get_for_authentication`, nullable User password-hash persistence, and SQLAlchemy repository mapping. Therefore the next password-hashing work must implement the infrastructure adapter behind the existing port rather than duplicate the application contract.

The authentication repository lookup is currently by User ID; this does not establish a verified email/phone login-identifier resolver. The root repository also has no `requirements.txt`, `pyproject.toml` or lockfile; CI currently installs selected dependencies directly. The Argon2id library dependency and dependency-management strategy must be addressed explicitly when implementation is authorized.

**Gate:** HUD-BE-04.48 remains NOT STARTED / BLOCKED pending formal resolution of the accepted SRS 12-character password rule versus the NIST SP 800-63B-4 single-factor/MFA minimum distinction, and identification of the actual pilot host/container resource envelope for benchmarking. No production password hasher, login route or authentication activation is claimed.


## 20. HUD-BE-04.47 engineering-baseline closure and CI verification — 2026-12-17

HUD-BE-04.47 is now **CLOSED as an engineering policy-resolution baseline** on branch `feature/hudoorak-auth-policy-resolution`. This closes the bounded documentation, implementation-readiness inventory, authority separation, and CI-verification work item only. It does **not** close any AUTH-OPEN decision.

### 20.1 Verified CI evidence

| Workflow | Run | Exact tested commit | Result |
|---|---:|---|---|
| Identity Contract and Foundation Tests | [50116611455](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50116611455) | `950959156a607ac6299f50d2b7622e4226c6325d` | SUCCESS |
| Backend Attendance Tests | [50116611209](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50116611209) | `950959156a607ac6299f50d2b7622e4226c6325d` | SUCCESS |
| Identity Request Context API Tests | [50116541900](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50116541900) | `0375a73adede15e14bd592e000f60d394ebd979b` | SUCCESS |

The two workflows above tested the exact policy-document head and completed their validation/test jobs successfully. The Request Context API workflow is path-filtered and did not rerun for the final documentation-only commit; its successful evidence is from the preceding implementation commit on this branch. No claim is made that it ran on `9509591`.

### 20.2 Closure boundaries

- HUD-BE-04.47: **CLOSED — engineering baseline only**.
- AUTH-OPEN-01..16: retain their previous OPEN / PARTIAL / EXTERNAL states. No decision is marked RESOLVED by this CI evidence or by the policy document.
- HUD-BE-04.48: **NOT STARTED / BLOCKED** until the accepted SRS password-length conflict is resolved through change control and the pilot host/container resource envelope is identified for Argon2id benchmarking.
- No production login, password, MFA, cookie, provider or protected business route was activated; no persistent database or migration was changed; no role grant was introduced.
- This feature branch remains unmerged. Green CI does not constitute a security certification, institutional approval or production release authorization.


## 21. Project-owner acceptance and formal password-policy review request — 2026-12-17

The Project Owner accepted the engineering recommendation to propose a **uniform 15 Unicode-code-point minimum** for all password-enabled accounts and authorized formal SRS/Product and Security review.

The controlled change request is `HUD-BE-04.47-CR-01`. Review is being tracked in [GitHub Issue #33](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/issues/33).

**This is not formal SRS or Security approval.** The accepted SRS remains unchanged until the accountable SRS/Product owner records a decision and issues the controlled revision/requirement-ID update. Security review and any institution-specific approval remain pending.

| Item | Current status |
|---|---|
| Project Owner acceptance of the recommendation | RECORDED |
| SRS/Product approval to replace 12 with 15 | PENDING — Issue #33 |
| Security approval of proposed password requirements | PENDING — Issue #33 |
| Updated approved SRS revision and requirement IDs | NOT ISSUED |
| AUTH-OPEN-06 | PARTIAL — SRS conflict remains open |
| HUD-BE-04.48 Argon2id implementation | BLOCKED — policy approval and pilot host/container resource envelope required |

No login route, password runtime, MFA flow or production authentication activation is authorized by this acceptance or issue. No production database, migration or role configuration was changed.


## 22. HUD-BE-04.48 technical preparation started — 2026-12-17

The Project Owner asked engineering to begin the next step. Engineering started the non-runtime preparation and recorded it in [HUD-BE-04.48 Argon2id Adapter Readiness and Benchmark Plan](HUD-BE-04.48-argon2id-adapter-readiness-and-benchmark-plan-v0.1.md).

The preparation verifies the existing `PasswordHasherPort`, `PasswordHash`, authentication-only User projection and repository lookup boundary; specifies an immutable configuration and bounded concurrency design; identifies the missing root runtime dependency manifest/lockfile; and defines the pilot-host benchmark and automated test plan.

**This is preparation only.** It does not mean the password-policy change is formally approved, the pilot host is known, or the Argon2id adapter has been implemented. AUTH-OPEN-06 remains PARTIAL; HUD-BE-04.48 runtime implementation remains BLOCKED until:
1. Product/SRS and Security approve the password policy and record the controlled SRS update (Issue #33);
2. the actual pilot host/container CPU, memory, worker and AI co-location profile is documented; and
3. the runtime dependency-management approach is settled.

No runtime dependency, login route, database migration, persistent data or production security setting has been changed.


## 23. HUD-BE-04.48 executable benchmark harness preparation — 2026-12-17

The non-runtime benchmark preparation has advanced from design-only documentation to an executable, isolated tool:
- `tools/argon2id_benchmark.py` uses synthetic random secrets only and reports hash/verify p50/p95/p99, throughput, host/container observations and resolved package versions.
- It requires explicit cost parameters, concurrency, memory budget and operator acknowledgement. It refuses candidates below the two documented OWASP minimum benchmark options (19 MiB/2 passes or 46 MiB/1 pass).
- Six helper tests and one local functional smoke test passed in a non-pilot engineering container. The smoke test is not pilot performance evidence.
- `requirements-argon2-benchmark.txt` pins `argon2-cffi==25.1.0` for this standalone tool only. No FastAPI runtime dependency, Docker production image or password adapter dependency was added.
- Dedicated workflow `argon2id-benchmark-harness.yml` runs the tool tests in CI.

The accepted runtime ADR already defines the pilot target: Al-Arda on-premises, Ubuntu Server 26.04.1 LTS amd64, Docker Compose v2, one FastAPI process and one separate private AI-inference process on the same host, CPU-first. Exact physical CPU/RAM and container resource allocations remain deferred and are required before any representative pilot benchmark.

**Status:** AUTH-OPEN-06 remains PARTIAL; Issue #33 is open with no Product/SRS or Security approval recorded. HUD-BE-04.48 runtime Argon2id adapter remains NOT STARTED / BLOCKED. The benchmark tool is an engineering utility only, not a password adapter or production setting.


## 24. HUD-BE-04.48 benchmark harness CI verification — 2026-12-17

The benchmark tooling commit `e90e6675e1ae7f1c68ce2134fb1d62bcfb36beba` passed:
- Argon2id Benchmark Harness Tests run [#50120721482](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50120721482) — SUCCESS; six harness tests executed.
- Identity Contract and Foundation Tests run [#50120721229](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50120721229) — SUCCESS.
- Backend Attendance Tests run [#50120721325](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50120721325) — SUCCESS, including the existing disposable PostgreSQL migration and integration suite.

The benchmark harness is therefore CI-verified as a developer/operations tool. No benchmark was run on the Al-Arda host; CI timings are not pilot performance evidence. The runtime Argon2id adapter remains NOT STARTED / BLOCKED.


## 25. HUD-BE-04.48 Argon2id infrastructure adapter implementation — 2026-12-17

The preparation-only state recorded in Section 22 is superseded by this implementation update.

A first infrastructure adapter has been implemented on branch `feature/hudoorak-argon2id-password-hasher`:
- `backend/modules/identity/infrastructure/argon2_password_hasher.py` implements the existing `PasswordHasherPort`; no duplicate port was introduced.
- `Argon2idPasswordHasherConfig` is immutable and requires explicit cost values, verification ceilings, salt/hash sizes, concurrency, aggregate memory budget and bounded capacity wait. It has no environment defaults or production fallback.
- Hashing uses Argon2id and the standard PHC encoding. Verification bounds the encoded hash and its algorithm/version/memory/time/parallelism/length parameters before calling the library.
- Verification resource accounting uses the highest accepted encoded-hash memory cost multiplied by maximum per-process concurrency, not merely the cost of newly created hashes.
- A bounded per-instance semaphore limits expensive hash and verify calls. Runtime wiring must construct one shared adapter instance per worker process.
- No password normalization, trimming or truncation is performed inside the hasher; validation/NFC/blocklist policy stays at the application boundary.
- `requirements-identity-hasher.txt` pins `argon2-cffi==25.1.0` for component CI. It is not a complete application requirements manifest or evidence that the production image is packaged.
- 23 focused tests cover configuration, profile/version traceability, exact-input behavior, random salts, malformed/oversized hash rejection, non-Argon2id rejection, legacy lower-cost rehash, repr secrecy, bounded concurrency, permit release after exceptions and safe exception handling.

### 25.1 CI evidence on implementation head

Adapter source/tests on commit `1212e7ebacfd1b9a0126265af3a89fb0c8b4fb4f` and the final benchmark-tool changes on `d3eb91f06d9348a963eb692418540ec9a43380ef` passed:

| Workflow | Run | Result |
|---|---:|---|
| Identity Contract and Foundation Tests | [50123945763](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50123945763) | SUCCESS — 111 tests, 7 skipped, including all 23 Argon2id adapter tests |
| Identity Request Context API Tests | [50123945818](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50123945818) | SUCCESS |
| Backend Attendance Tests | [50124048678](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50124048678) | SUCCESS |

### 25.2 Current authority and activation boundary

| Item | Status |
|---|---|
| Argon2id infrastructure adapter | IMPLEMENTED / CI VERIFIED |
| Component dependency for CI | PINNED |
| Adapter instantiated by FastAPI runtime | NOT IMPLEMENTED |
| Production cost/concurrency config | NOT SELECTED |
| Product/SRS approval for uniform 15-character policy | PENDING — Issue #33 remains open |
| Security approval for password policy | PENDING — Issue #33 remains open |
| Al-Arda physical CPU/RAM/container resource envelope | PENDING |
| Pilot-host benchmark | NOT RUN |
| Application-level dependency packaging strategy | OPEN |
| Password login, enrollment, change or recovery routes | NOT IMPLEMENTED |

This implementation does not close AUTH-OPEN-06 and does not approve production activation. The previous statement that HUD-BE-04.48 had no adapter implementation is now historical; the correct state is **adapter implemented, application runtime wiring and production profile still blocked**. No persistent database, migration, user credential, role grant, production secret or production image was changed.


## 26. Benchmark harness hardening and final CI results — 2026-12-17

The standalone benchmark harness now rejects parallelism above 16, memory cost above 1 GiB per operation, and memory cost below 8 KiB per lane. It also compares the estimated Argon2 working set with a detected cgroup-v2 memory limit before starting the benchmark. The harness still requires an explicit operator memory budget and resource-use acknowledgement.

Final related verification:
- Argon2id Benchmark Harness Tests [#50124048604](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50124048604) — SUCCESS, 8 tests.
- Backend Attendance Tests [#50124048678](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50124048678) — SUCCESS.
- Identity Contract and Foundation Tests [#50123945763](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50123945763) — SUCCESS, 111 tests / 7 skipped; all 23 new adapter tests passed.
- Identity Request Context API Tests [#50123945818](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50123945818) — SUCCESS.

No pilot-host benchmark was executed. AUTH-OPEN-06 remains PARTIAL; formal SRS/Product and Security approval and physical campus host resource evidence remain pending. The Argon2id adapter remains implemented but not wired into FastAPI runtime.


## 27. Argon2id adapter review corrections and final CI verification — 2026-12-17

A focused configuration review of Draft PR #34 identified and fixed two edge cases:
- The configuration now calculates the minimum PHC encoded string length required by its active Argon2id profile, salt and output lengths, and rejects a configured encoded-hash ceiling too small to accept hashes it creates.
- New-hash configuration now accepts either documented OWASP minimum benchmark candidate (19 MiB / 2 passes / 1 lane, or 46 MiB / 1 pass / 1 lane), while rejecting profiles below both candidates.

Two regression tests were added. The dedicated adapter suite now contains **25 tests**.

Final CI on PR head `347ae3a6598b87c5789115bd44d1db886972ac81`:
- Identity Contract and Foundation run [#50125621726](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50125621726) — SUCCESS; 113 tests, 7 skipped, including all 25 adapter tests.
- Identity Request Context API run [#50125621719](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50125621719) — SUCCESS.
- Backend Attendance run [#50125621735](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50125621735) — SUCCESS, including disposable PostgreSQL migrations and regression tests.
- Benchmark Harness run [#50124048604](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50124048604) — SUCCESS; 8 tests on the unchanged benchmark-tool code.

**Current status:** Argon2id infrastructure adapter implemented / CI verified in Draft PR #34; AUTH-OPEN-06 remains PARTIAL; Issue #33 remains OPEN without Product/SRS or Security approval; actual Al-Arda hardware resource envelope and pilot benchmark remain pending. Runtime wiring, production parameters and password login remain disabled.
