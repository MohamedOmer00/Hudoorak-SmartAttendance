# HUD-BE-04 — Identity Implementation Readiness and Remediation Gate

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | Identity, Account, Membership and Authorization |
| Version | 0.1 |
| Status | ACCEPTED — READINESS AND REMEDIATION BASELINE |
| Branch | feature/hudoorak-identity-readiness-gate |
| Baselines | HUD-SRS-001 v1.0; HUD-BE-03.1..03.5; ADR-HUD-002-001..003; HUD-03.6, HUD-03.16, HUD-03.17, HUD-03.18 |
| Related implementation | Gate Attendance PR #1; Identity specification PR #2 |
| Scope | Readiness control, remediation sequencing and implementation entry/exit gates; not identity production implementation |

## 1. Purpose and governing decision

HUD-BE-03.1 through HUD-BE-03.5 are accepted as the identity design/specification baseline. This document establishes the controlled transition from accepted design to implementation.

The readiness gate is **component-scoped**, not a blanket rule that all sixteen AUTH-OPEN decisions must close before any engineering work can begin. Work that cannot activate a real security-sensitive behavior may proceed under the isolated test-first boundary. A real adapter, persistent identity behavior, protected route, real personal-data path or pilot capability may proceed only after its own prerequisites have been approved, implemented and verified.

This document does not:
- close or decide any AUTH-OPEN security decision;
- approve the missing student-review screen or membership-removal workflow;
- authorize production identity routes, database schema/migrations, credentials, sessions, MFA/OTP providers or effective RBAC grants;
- enable Gate Attendance administrative endpoints;
- merge PR #1 or PR #2, deploy software, or point a migration at the existing SQLite prototype.

**Mandatory principle:** an unresolved decision blocks only the affected component until its defined gate, but no component may bypass a prerequisite by substituting a fake, client-supplied identity/scope, placeholder configuration, or undocumented default.

## 2. Accepted baseline and repository facts

The following are the verified starting facts for this readiness branch:

| Area | Verified state | Readiness consequence |
|---|---|---|
| Product requirements | HUD-SRS-001 v1.0 accepted; canonical HUD-FR identifiers remain frozen | Do not renumber or silently remove requirements |
| Identity traceability | 21 logical actions in HUD-BE-03.1 | Use existing REQ/IF identifiers; membership removal remains a separate proposal |
| OpenAPI | 34 HTTP operations in OpenAPI 3.1 YAML | Contract baseline exists; it is not a runtime API |
| Acceptance criteria | Given/When/Then criteria cover the 21 logical actions | Criteria are specified; identity tests have not been executed |
| Service boundaries | Stage 4 documents 13 ports and fake-adapter constraints | Ports/fakes may be built only in the isolated tests-first boundary |
| Security register | 16 AUTH-OPEN decisions remain OPEN | Resolve each before the affected real adapter or feature gate |
| UI | HUD-03.6, HUD-03.16, HUD-03.17 and HUD-03.18 are referenced | REQ-009 reviewer UI and membership-removal workflow are still gaps |
| Backend code | Repository tree has no `backend/modules/identity/` package, identity routers, identity ORM models or identity migrations | No production identity runtime has been implemented |
| Existing Gate Attendance | Its implementation is in PR #1 branch; protected admin routes depend on `app.state.attendance_admin_authorizer` and fail closed when missing | Keep them fail closed until approved identity/RBAC integration |
| Database | SQLite is prototype/local only; approved pilot target is PostgreSQL 18.x | No identity migration or production persistence against SQLite |
| Workflow | Existing CI validates the OpenAPI file; this branch adds strict project-specific contract checks and broadens branch/path triggers | Await CI evidence on the current commit before calling the strict check green |
| Test evidence | No identity runtime contract/unit/integration/security/UI tests have been executed | Do not report identity runtime tests as passed |

### PR and branch chain

- PR #1 — Gate Attendance implementation: open, Draft, base `main`, not merged.
- PR #2 — Identity design/specification: open, Draft, base `feature/hudoorak-gate-attendance-core`, not merged.
- This readiness branch is based on the accepted identity specification branch and is intended to become a child PR to that branch.
- Neither PR state is changed by this readiness document. The existing local SQLite prototype remains untouched.

### Documentation consistency remediation

The Stage 1–3 specification files originally retained stale “PROPOSED / REVIEW REQUIRED” status text after their acceptance. This branch records their accepted status and updates their closing sections so the repository agrees with the review history:
- HUD-BE-03.1 — accepted traceability baseline.
- HUD-BE-03.2 — accepted OpenAPI contract baseline; CI validation is separately evidenced.
- HUD-BE-03.3 — accepted acceptance/test specification; no identity runtime test is claimed executed.
- HUD-BE-03.4 — accepted design baseline only.
- HUD-BE-03.5 — accepted deferred decision register; all 16 security decisions remain open.

## 3. Current readiness verdict

**Overall verdict: RG-00 and RG-01 PASS; RG-02 implementation verification PASS and awaiting owner acceptance. NOT READY for real identity implementation, persistence, real-data access or pilot activation.**

| Gate | Scope | Current result | Reason |
|---|---|---|---|
| RG-00 | Requirements and design baseline | PASS | All five HUD-BE-03 stages accepted |
| RG-01 | Contract integrity and CI coverage | PASS | Strict duplicate-key/project-specific checker and OpenAPI 3.1 validation both passed in GitHub Actions; the tested workflow/script/contract were unchanged by the later documentation-only commit |
| RG-02 | Isolated domain/port/fake test scaffolding | PASS — ACCEPTED AND CLOSED | 13 ports, test-only fakes, architecture boundary checks and 38 unit tests; push and PR CI succeeded; no runtime wiring |
| RG-03 | Screen/workflow completeness | PARTIAL — PROPOSED DESIGN ADDED; OPEN API/LIFECYCLE GAPS | Figma proposes the student reviewer screen and membership lifecycle dialog; queue/detail read contract is missing; membership lifecycle and IF-MEM-002 remain unapproved |
| RG-04 | Identity domain and persistence design | BLOCKED — OWNER-ACCEPTED AUDIT DESIGN; SECURITY / LEGAL / INSTITUTIONAL AND POSTGRESQL EVIDENCE OPEN | HUD-BE-04.8..04.18 contain the logical model, physical ERD, audit/hold, source, import-history, Membership and Employee proposals; owner acceptance for AUD-ERD-01 Option A and the AUD-ERD-02 scope-aware hold direction is recorded, while AUTH-OPEN-07/10/11/12/13, AUTH-OPEN-01/14/16, Security/Audit and Legal/Privacy approvals, and PostgreSQL preflight/test evidence remain outstanding |
| RG-05 | Real authentication/session adapters | BLOCKED BY COMPONENT | AUTH-OPEN-01, 02, 03, 05, 06, 14 and 16 apply to their affected paths |
| RG-06 | Contact, registration and invitation adapters | BLOCKED BY COMPONENT | AUTH-OPEN-04, 05, 07, 08, 09, 10 and 15 apply to their affected paths |
| RG-07 | Effective authorization/RBAC and Gate Attendance admin integration | BLOCKED | AUTH-OPEN-12 is unresolved; role-permission matrix remains Draft/non-operational |
| RG-08 | Real data, pilot and production | BLOCKED | Applicable identity decisions plus wider privacy, operational, deployment and recovery controls are not closed |

## 4. What engineering may proceed now

After the owner accepts HUD-BE-04 and RG-01 is green, the following limited work may proceed:

1. **Contract quality checks:** strict YAML duplicate-key detection; OpenAPI 3.1 validation; operationId uniqueness; interface/requirement annotations; required CSRF/idempotency declaration checks; exact expected contract inventory checks.
2. **Pure domain vocabulary:** immutable value objects, typed domain/application errors and explicit state enums derived only from already-approved requirements. No cryptographic/session/provider behavior.
3. **Port protocols:** Python Protocol/ABC definitions matching HUD-BE-03.4, without live infrastructure adapters.
4. **Test-only fakes:** deterministic fakes under `tests/support/fakes` (or explicitly non-production test packages); they must be injected explicitly by tests and must never be registered as application fallbacks.
5. **Tests:** unit tests for approved invariants, port contracts and fake behavior; contract tests against the accepted YAML.
6. **Documentation:** decision records, ADRs, ERD proposals and screen/workflow updates on feature branches.

### Not allowed in this readiness window

- No identity router inclusion in `backend/main.py`.
- No production password hashing/session middleware, MFA/OTP, invitation token, contact provider or rate-limiter adapter.
- No effective role grants, role-to-permission mapping, or authorization fallback.
- No identity/User/Membership/Employee ORM model or Alembic migration until RG-04 is approved.
- No use of fakes in any running/deployed environment.
- No real student/staff personal data, production secrets, real contact channels or biometric records in tests.
- No enabling Gate Attendance admin routes or injecting a permissive authorizer.
- No merge/deploy based solely on contract or unit-test success.

## 5. Remediation backlog and execution order

### R-00 — Align accepted design records with actual review status

| Field | Value |
|---|---|
| Priority | P0 — bookkeeping/control integrity |
| Status | COMPLETED in this branch |
| Work | Update HUD-BE-03.1, .2 and .3 from stale proposed status to accepted status; record remaining gaps and distinguish contract validation from runtime tests |
| Acceptance evidence | Updated document status and close-out sections on this branch |
| Gate | Required before implementation planning is considered reliable |

### R-01 — Make OpenAPI contract CI a reliable gate

| Field | Value |
|---|---|
| Priority | P0 — contract safety |
| Status | IMPLEMENTED AND VERIFIED |
| Work | Added `.github/scripts/validate_identity_openapi_contract.py`; added duplicate YAML key rejection, OpenAPI 3.1 validation, unique operationId check, expected 34-operation baseline, required interface and requirement annotations, idempotency/CSRF reference checks, and explicit protection of the unapproved IF-MEM-002 proposal |
| Workflow repair | Trigger validation for identity feature branches and for checker-script changes on both push and pull_request events |
| Acceptance evidence | Both steps passed in GitHub Actions run #16 on commit `10e89f2cfcb7774ce298fa4c63ab354aac6663bb`: https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/48952831267. The later HEAD change `961c93d` added only this readiness document; validator, workflow and OpenAPI YAML were unchanged |
| Restriction | Any intentional contract operation/interface-count change must be reviewed and the expected baseline updated in the same reviewed change |

### R-02 — Close the student-registration reviewer-screen gap

| Field | Value |
|---|---|
| Priority | P1 — student onboarding completeness |
| Status | PROPOSED SCREEN ADDED; API/ROLE GAPS OPEN |
| Related | REQ-009; IF-IDENTITY-003; AUTH-OPEN-09; AC-009-A..D; operation `decideStudentRegistration`; queue/detail read interface not yet defined |
| Work | Add a dedicated reviewer screen or formally map the decision to an existing approved institutional workspace. Must cover queue, detail, approve, reject with reason, duplicate/ambiguous identity, empty/loading/error/denied states, audit context and Arabic RTL/English LTR. |
| Dependencies | Existing Figma screen library and approved review-authority boundary; authorization remains fail closed until approved |
| Acceptance evidence | Figma frame and workflow reviewed; screen-to-action-to-interface traceability updated; UI acceptance and accessibility tests defined |
| Gate | G0 screen/API design closure before claiming complete student-review coverage; G3 before real student activation through self-registration |
| No invention | Do not silently add a reviewer role or grant permission based on a screen label |

### R-03 — Design the membership-removal lifecycle and interface

| Field | Value |
|---|---|
| Priority | P1 — membership lifecycle and access revocation |
| Status | PROPOSED LIFECYCLE SCREEN ADDED; LIFECYCLE/INTERFACE GAPS OPEN |
| Related | HUD-FR-LIFE-002; REQ-021; current IF-MEM-001 is read/list only; proposal IF-MEM-002-PROPOSAL |
| Work | Decide who may remove a membership; whether the operation is deactivate/suspend/remove; effective time; reason and audit; impact on active sessions and currently selected membership; historical attendance/academic record preservation; reactivation; branch transfer; notification; repeated request behavior. Design the mutation endpoint and UI only after lifecycle decision. |
| Safe invariant | Removing a Membership must never delete the global User or erase independently governed Student/Employee and historical records. All protected requests must revalidate membership state. |
| Acceptance evidence | Approved lifecycle/state diagram, approved screen action, new interface mapping without renumbering existing IF IDs, OpenAPI operation and Given/When/Then criteria |
| Gate | G0 before adding the mutation interface; G1 before implementing membership mutation; G2 before applying to real memberships |
| No invention | No implicit soft-delete status, session-revocation rule or historical-data policy is selected here |

### R-04 — Resolve identity data semantics before ERD/schema

| Field | Value |
|---|---|
| Priority | P0 — persistence foundation |
| Status | BLOCKED — OWNER ACCEPTED AUDIT DESIGN DIRECTIONS; INSTITUTION / SECURITY / LEGAL / DATA-PREFLIGHT GAPS OPEN |
| Related decisions | AUTH-OPEN-07, AUTH-OPEN-10, AUTH-OPEN-11, AUTH-OPEN-12, AUTH-OPEN-13, AUTH-OPEN-01/14/16 as applicable; AUD-ERD-01/02 |
| Work | Finish contact release/recovery and collision policy; obtain institution-owned admission source/status/ownership and Employee lifecycle decisions; finalize Membership overlap/authorization dependencies; complete Security/Audit review of the owner-accepted single-ledger audit scope; complete Legal/Privacy/Security approval of the owner-accepted global legal-hold direction; complete legacy Student preflight and public-reference compatibility. Bounded contact, UUID and audit design-direction decisions are owner-accepted. |
| Design output | HUD-BE-04.10 physical PostgreSQL ERD; HUD-BE-04.11/04.12 audit and legal-hold scope; HUD-BE-04.13 Student preflight; HUD-BE-04.14/04.15 admissions source and row-history; HUD-BE-04.16 Membership scope; HUD-BE-04.17 Employee boundary; HUD-BE-04.18 consistency review |
| Acceptance evidence | Remaining institution/security/legal decisions; approved physical ERD; Security/Audit sign-off for AUD-ERD-01 and Legal/Privacy/Security sign-off for AUD-ERD-02; read-only legacy Student preflight on disposable PostgreSQL; ERD-T01..T21, AUD-T01..T18, HOLD-T01..T18, IMP-T01..T13, MEM-SCOPE-01..15 and EMP-T01..T15 executed; reviewed migration/backfill plan |
| Gate | No identity ORM models or Alembic migration before these decisions and ERD are approved |
| Constraint | Existing SQLite prototype keys are not re-keyed or migrated by this work item |

### R-05 — Resolve authentication, password and browser-session policy

| Field | Value |
|---|---|
| Priority | P0 — real authentication security |
| Status | BLOCKED BY DECISIONS; SESSION LIFETIME/REVOCATION PROPOSAL PREPARED |
| Related decisions | AUTH-OPEN-01, AUTH-OPEN-02, AUTH-OPEN-03, AUTH-OPEN-05, AUTH-OPEN-06, AUTH-OPEN-14, AUTH-OPEN-16 |
| Work | Decide session expiry/renewal/revocation propagation; preserve MFA mandatory minimum and finalize factors/recovery; define abuse thresholds and lockout recovery; benchmark Argon2id against approved pilot host before selecting parameters; finalize cookie/CSRF/origin/proxy trust; determine password-change/recovery effects on sessions |
| Acceptance evidence | Security decision records; architecture/host benchmark evidence; threat review; contract and security tests for the affected paths |
| Gate | Each real password/session/MFA/browser adapter is blocked until its own relevant decisions are approved; no blanket approval for unrelated paths |

### R-06 — Resolve contact verification and invitation policy

| Field | Value |
|---|---|
| Priority | P1 — onboarding and account recovery |
| Status | BLOCKED BY DECISIONS |
| Related decisions | AUTH-OPEN-04, AUTH-OPEN-05, AUTH-OPEN-07, AUTH-OPEN-08, AUTH-OPEN-15 |
| Work | Select phone/email provider and fallback; challenge purpose, expiry, retry/resend and anti-enumeration behavior; invitation expiry/resend/revoke policy; linking ownership proof; old/new contact notification and failure handling |
| Acceptance evidence | Provider/data-processing review, challenge lifecycle and state diagrams, synthetic provider-failure/replay/abuse tests |
| Gate | No real provider credentials, channel delivery or real onboarding until the affected decisions are approved |

### R-07 — Approve authorization policy and connect Gate Attendance safely

| Field | Value |
|---|---|
| Priority | P0 — privilege boundary |
| Status | BLOCKED |
| Related decisions | AUTH-OPEN-12 plus applicable AUTH-OPEN-01, 02, 03, 13 and 14 |
| Work | Approve permission catalogue, role mappings, platform/institution/branch boundaries, deny semantics, combined roles, delegation ceiling/expiry, sensitive-operation step-up and trusted server-side identity context |
| Acceptance evidence | Versioned permission catalogue; approved role matrix; AuthorizationPort contract tests; cross-tenant and privilege-escalation tests; authorizer integration tests |
| Gate | Before any effective role grant, identity protected API or Gate Attendance admin endpoint is enabled |
| Hard rule | Gate Attendance's `app.state.attendance_admin_authorizer` remains absent/unconfigured or deny-all. No client actor ID, tenant ID or permission list may substitute for trusted server-side identity. |

### R-08 — Real-data, pilot and production security operations

| Field | Value |
|---|---|
| Priority | P0 — operational safety |
| Status | OPEN in wider security/operations workstream |
| Related | HUD-BE-01 deferred register; runtime ADR; privacy, retention, audit and recovery requirements |
| Work | Before real data: TLS, encryption at rest and backups, key management, least privilege, approved data retention/legal-hold process, incident response, monitoring, backup/restore evidence and data-protection review. Before pilot: verify RPO ≤15 minutes, RTO ≤4 hours and quarterly restore exercise plan against actual infrastructure. |
| Acceptance evidence | Security configuration review, restore exercise record, incident runbook, access review and pilot acceptance record |
| Gate | G2 real-data, G3 pilot, G4 production as applicable |
| Constraint | This identity readiness document does not mark any of those controls complete |

## 6. Dependency map — decision to component gate

| Component / action | Decisions that must be approved before its real implementation or enablement |
|---|---|
| User/Membership/Student/Employee persistence and unique indexes | AUTH-OPEN-07, 10, 11, 13; approved ERD and audit/tenant transaction design |
| Password hash creation/verification | AUTH-OPEN-05, 06; approved password policy is already minimum 12 characters + compromised/common-password screening + Argon2id |
| Session create/read/revoke and membership context | AUTH-OPEN-01, 02, 03, 14; AUTH-OPEN-16 for password-change/recovery consequences |
| MFA enrollment/challenge/recovery | AUTH-OPEN-02, 03, 05; AUTH-OPEN-01/14 for the session/browser boundary |
| Phone/email verification and account recovery channel | AUTH-OPEN-04, 05, 07, 15 |
| Preloaded admission claim and student self-registration | AUTH-OPEN-04, 07, 09, 10, 15; reviewer UI closed before actual review workflow |
| Staff invitations and acceptance | AUTH-OPEN-02, 04, 05, 07, 08, 11, 12, 14 |
| Membership removal | R-03 lifecycle/interface decision plus AUTH-OPEN-01, 12, 13, 14 as applicable |
| Role assignment, delegation and protected admin APIs | AUTH-OPEN-01, 02, 03, 12, 13, 14, 16 as applicable |
| Gate Attendance admin integration | Approved AuthorizationPort/RBAC; trusted identity and membership context; relevant session/MFA/browser controls; cross-module authorization tests |
| Real-data or pilot activation | All applicable component gates plus R-08 operational/privacy controls |

A decision only blocks the component paths shown above unless the security review identifies a wider dependency. Record any scope expansion explicitly.

## 7. Test-first execution sequence after RG-01

Once the strict contract workflow passes on the current commit and HUD-BE-04 is accepted:

1. Create identity test package skeleton without importing it from the runtime application.
2. Add immutable domain value objects and typed errors for already-approved concepts; unit tests first.
3. Add port Protocols/ABCs matching HUD-BE-03.4; contract tests verify method signatures and fail-closed outcomes.
4. Add explicit deterministic fakes under test support only; test owner, tenant, replay, expiry, unavailable policy, audit failure and state outcomes.
5. Add contract tests for every one of the 34 OpenAPI operations and shared schemas.
6. Review each use case separately. A use case with unresolved semantics remains specified/tested at the boundary only; do not add a hidden default.
7. Only after the associated AUTH-OPEN decisions and persistence design are approved, implement its real application service/adapter/route.
8. Add disposable PostgreSQL integration tests before any identity migration can be considered.
9. Run security, UI/accessibility and cross-module tests against the exact PR commit before changing the gate state.

Each numbered step has a separate evidence record. Green unit tests do not automatically pass later persistence, security, UI, real-data or pilot gates.

## 8. Gate transition criteria

| Gate | Entry evidence | Exit evidence | Current state |
|---|---|---|---|
| RG-00 Accepted design | Accepted SRS, ADRs and five HUD-BE-03 documents | Review status and canonical IDs reconciled | PASS |
| RG-01 Contract CI | Accepted OpenAPI YAML and versioned checker | Strict checker and OpenAPI 3.1 validator passed in run #16; subsequent commit was documentation-only | PASS |
| RG-02 Safe test scaffolding | RG-01 pass; HUD-BE-04 accepted | Domain/ports/fakes remain isolated; 38 tests green; no runtime imports or production adapters; see HUD-BE-04.2 | PASS — ACCEPTED AND CLOSED |
| RG-03 UI and workflow completeness | Accepted screen designs + queue-read contract + approved membership lifecycle/interface | Reviewer screen and membership dialog are proposed; queue read/detail API and membership lifecycle remain unresolved | PARTIAL — NOT PASSED |
| RG-04 Identity data/persistence design | AUTH-OPEN-07/10/11/12/13; AUTH-OPEN-01/14/16 as applicable; AUD-ERD-01/02; legacy Student preflight | Logical and physical design package cross-reviewed; institution/security/legal decisions, target PostgreSQL preflight, physical-design acceptance and executed PostgreSQL test evidence remain outstanding | BLOCKED — not approved for ORM/DDL/migrations |
| RG-05 Component-specific real adapters | Relevant AUTH-OPEN decisions approved | Implementation review, security tests and failure behavior pass | BLOCKED |
| RG-06 Authorization/Gate Attendance integration | Approved RBAC and trusted identity/membership context | Fail-closed, tenant-isolation and privilege-escalation tests pass | BLOCKED |
| RG-07 Real-data/pilot | RG-03..06 as applicable + operational/privacy gates | Formal pilot readiness and restore/security evidence | BLOCKED |

A gate may be passed independently for a limited capability, but no downstream capability may inherit readiness from an unrelated gate.

## 9. Change control, evidence and reminders

- Canonical `HUD-FR-*` requirements and existing REQ/IF identifiers remain stable.
- `IF-MEM-002-PROPOSAL` remains a proposal and must not be silently promoted to an approved interface.
- All 16 AUTH-OPEN items remain open until separately decided and verified; do not mark them complete by updating this gate.
- Re-check the HUD-BE-01 deferral/reminder register and the accepted HUD-BE-03.5 trigger table at every phase and release gate. The approved 73 crosswalk deferrals remain deferred with their reminder triggers; they are not discarded.
- Every change to an OpenAPI operation, permission boundary, identity domain field or lifecycle rule must update traceability, acceptance criteria, security links and tests together.
- Every PR must state exact changed files, tests actually run, unresolved gates, and whether the local SQLite DB was touched (it must remain untouched for this workstream).
- No branch/PR is merged or deployed without a separate review and explicit merge/release authorization.

## 10. Review decision

**ACCEPTED — READINESS AND REMEDIATION BASELINE.**

The project owner accepted:
1. the component-scoped gate model;
2. the remediation order R-00 through R-08;
3. the limited safe-work boundary in Section 4;
4. the prohibition on real adapters/schema/route activation until the relevant decision and evidence gates pass.

Acceptance does not resolve any AUTH-OPEN decision, approve the two missing UI/workflow items, authorize identity production implementation, merge any PR, or enable Gate Attendance administration.

## 11. Current hand-off

- RG-01 passed: strict contract checker and OpenAPI 3.1 validator succeeded.
- RG-02 implementation verification passed: GitHub Actions run #48969990299 executed the contract checks, OpenAPI 3.1 validator, compile step and 38 identity unit/architecture tests successfully.
- RG-02 is submitted for separate owner acceptance in HUD-BE-04.2. The exact implementation and test inventory is recorded in `HUD-BE-04.2-isolated-identity-test-scaffolding-v0.1.md`.

The next engineering gate is RG-03: resolve the missing REQ-009 student-registration reviewer screen and the membership-removal lifecycle/interface/workflow. This work belongs in the approved Figma design inventory and traceability. Do not start RG-04 identity persistence or real identity adapters until their component-specific security and data-design gates pass.

## 12. RG-02 local verification and RG-03 proposal update — 2026-12-12

### RG-02 local verification

The project owner executed the following checks locally on branch `feature/hudoorak-identity-test-scaffolding` at the previously reviewed head `0f46e7f`:

| Check | Local result |
|---|---|
| `compileall -q backend/modules/identity tests/identity` | PASS |
| `unittest discover -s tests -p "test_identity_*.py" -t . -v` | PASS — 38/38 tests |
| Project-specific identity OpenAPI checker | PASS — 34 unique operations and 22 logical interface identifiers; requirement, idempotency and CSRF declarations checked |
| Independent OpenAPI 3.1 validator | PASS — contract file reported OK |
| Git working tree | CLEAN; local branch tracked the corresponding origin branch |

The OpenAPI validator dependencies were installed in a temporary validation virtual environment under the user's TEMP directory, not in the Hudoorak project virtual environment. The local verification did not change tracked project files, the SQLite database, migrations or production configuration.

**Interpretation:** RG-02 is locally verified and remains ACCEPTED AND CLOSED for isolated domain/port/fake test scaffolding. These results do not test real identity routes, authentication, authorization, persistence, PostgreSQL integration, UI, accessibility or production security behavior.

### RG-03 proposal update

The RG-03 branch now includes a separate non-operative proposal document:
`docs/backend/identity/HUD-BE-04.3-rg03-reviewer-read-contract-and-membership-lifecycle-proposals-v0.1.md`.

It documents candidate reviewer queue/detail read operations, the missing admission-record-resolution contract, security-decision links and membership lifecycle options. The accepted OpenAPI document remains unchanged; candidate routes, operation names and logical identifiers remain unapproved. AUTH-OPEN-09, AUTH-OPEN-10 and AUTH-OPEN-12 remain open, and RG-03 remains PARTIAL.

### RG-03 owner decision — configurable dual admission sources (2026-12-12)

The project owner approved a configurable dual-source strategy for institutional admission data: authorized CSV/XLSX file import and integration with an existing academic/admissions system. Either source may be enabled independently, or both may operate concurrently. Authorized institutional administrators must be able to maintain source activation, scope, versioned field mappings, supported synchronization/import settings and explicit source precedence without an application-code change.

This resolves the product-direction question of whether the pilot is limited to one admission-source type. It does **not** close AUTH-OPEN-10. The academic-system vendor/protocol, per-field source authority, eligible admission statuses, stable cross-source identifiers, conflict-resolution authority and freshness/retention thresholds remain open. No direct database integration, automatic identity merge, Student-record reassignment or membership activation from import is approved.

A candidate source-management/settings screen now exists in Figma at node `86:1882`. Owner review, English LTR review and action-to-interface-to-requirement-to-security-to-test traceability remain RG-03 work. The detailed invariants and proposal-local SRC-01..SRC-08 test obligations are recorded in HUD-BE-04.3 and HUD-03-23. No implementation, accepted API change, permission grant, schema or migration is authorized by this decision alone.

RG-03 remains PARTIAL. The source-strategy decision is accepted, while the underlying admission eligibility and identity-resolution policy remains gated.


## 13. RG-03 first-task evidence — reviewer screen action traceability (2026-12-14)

**Status: COMPLETED AS DESIGN TRACEABILITY; RG-03 REMAINS PARTIAL.**

Added `docs/backend/identity/HUD-BE-04.4-rg03-student-review-screen-action-traceability-v0.1.md`. It maps the reviewer screen actions to canonical requirements, the existing `decideStudentRegistration` / `IF-IDENTITY-003` decision contract, security dependencies AUTH-OPEN-09/10/12, and proposal-local UI-RVW-01..09 test obligations.

The mapping confirms that queue/search/filter/pagination and request-detail reads still have no approved OpenAPI operation. The existing approve/reject operation retains `x-authz: TBD` and `x-required-permission: TBD`; it is not authorized for live use. Admission-record resolution remains gated by AUTH-OPEN-10.

No production API, route, permission, code, schema, migration, or database was changed. UI-RVW tests were documented, not executed. The next RG-03 task is to design and review the missing queue/detail read contract without assigning canonical identifiers or permissions until approved.


## 14. RG-03 task 2 — reviewer authority proposal — 2026-12-14

Added `docs/backend/identity/HUD-BE-04.5-rg03-student-registration-reviewer-authority-proposal-v0.1.md` on the RG-03 feature branch.

The proposal recommends explicit institution-scoped reviewer capability, server-derived scope, registrar/admissions nomination, two-person approval for privilege assignment, conflict/self-review prohibition, narrowly limited review actions, escalation for unresolved admission records, and auditable deny-by-default enforcement.

This does not close AUTH-OPEN-09 or AUTH-OPEN-12 and does not resolve AUTH-OPEN-10. No permission key, role mapping, effective grant, reviewer assignment, route, runtime authorization, schema or migration was created. Queue/detail read contracts remain missing. The proposal's AUTH-RVW tests are specified only, not executed. RG-03 remains PARTIAL and no real reviewer workflow may be enabled.

## 15. RG-03 task 3 — student registration read API contract proposal — 2026-12-14

Added `docs/backend/identity/HUD-BE-04.6-rg03-student-registration-read-api-contract-proposal-v0.1.md`.

The proposal defines the queue-list GET on the existing `/student-registration-requests` collection and the request-detail GET route, with search, stable cursor pagination, field-level response minimization, masked contact values, server-derived institution scope, read/decision capability separation, non-enumerating 404 behavior, private/no-store cache controls, access audit metadata and proposal-local tests.

No accepted OpenAPI operation or canonical IF ID/permission key was added. The accepted contract remains 34 operations / 22 logical interfaces and existing CI inventory is unchanged. AUTH-OPEN-09 and AUTH-OPEN-12 continue to block live reviewer access; AUTH-OPEN-10 continues to block student-record resolution and approval. The Figma status and academic filters need alignment to the pending-only queue. No runtime code, schema, migration, database, React UI or test was changed/executed. Task 3 is complete as a proposal only; RG-03 remains PARTIAL.

## 16. RG-03 task 4 — reviewer screen contract alignment — 2026-12-14

**Updated owner-acceptance status — 2026-12-14:** The owner explicitly reviewed and accepted both desktop Arabic RTL proposal frames: Student Registration Review (`82:1803`, 1440×960) and Membership Lifecycle (`82:2006`, 1440×960). This closes the owner visual-approval item for those two desktop frames only. It does not approve reviewer authority, RBAC, admission-record resolution, membership mutation semantics, supporting read APIs or runtime actions. The assistant did not independently inspect a post-edit screenshot in this conversation because Figma MCP access was quota-blocked.

The reviewer Figma frame `82:1803` was structurally aligned with the pending-only read API proposal. The status and department/program filter inputs were removed; institution scope and pending-only state are shown as non-interactive context. Historical KPI counts were replaced by static context cards, queue rows no longer expose department/program, detail no longer displays the submitted student/admission reference or program, and decision controls are visually disabled while AUTH-OPEN gates remain open.

The full review record is `docs/backend/identity/HUD-BE-04.7-rg03-reviewer-screen-contract-alignment-review-v0.1.md`. Structural read-back confirmed 1440×960 frame dimensions, 107 descendants, removal of old filter instances, presence of context badges, and dimmed action controls.

**RG-03 task 4 remains PARTIAL, not closed:** owner acceptance is recorded for the two desktop Arabic RTL designs, but the selected detail reference still requires correction to match the first queue row; the context-card layer names need cleanup; badge clipping needs visual review; English LTR and 390×844 / 834×1194 responsive variants remain unverified. No frontend/API/accessibility tests have run. No accepted OpenAPI, runtime route, DB schema, migration, local SQLite or production authorization behavior was changed.


## 17. RG-04 task 1 — identity domain and data model proposal — 2026-12-14

Added `docs/backend/identity/HUD-BE-04.8-rg04-identity-domain-and-data-model-proposal-v0.1.md` on child branch `feature/hudoorak-identity-domain-model-proposal`.

The proposal:
- separates global User, UserContact, institutional Membership, existing academic Student, Employee, StudentIdentityLink and source-system admission records;
- records the verified legacy Organization/Branch/Student integer-key constraints and explicitly prohibits prototype re-keying;
- recommends E.164 phone canonicalization, verified-contact global uniqueness and an explicit email normalization policy;
- proposes a minimal institution-scoped Employee record without inventing HR attributes or an HR integration;
- recommends UUIDv4 for new identity-owned identifiers while preserving existing INTEGER Organization/Branch/Student primary keys;
- formalizes source-scoped admission record keys, per-field source precedence, eligibility allowlists, ownership proof and quarantine of ambiguous collisions.

**This is design progress only.** AUTH-OPEN-07, AUTH-OPEN-10, AUTH-OPEN-11 and AUTH-OPEN-13 remain OPEN pending owner/institution approval. RG-04 remains BLOCKED. No physical ERD, OpenAPI change, ORM model, migration, route, permission, real-data import or runtime code was added. No tests were executed because this change contains no executable code. The existing SQLite prototype and database were not accessed or changed.

Next required evidence:
1. Owner review of the recommended contact and identifier policies.
2. Institution registrar/HR decisions listed in HUD-BE-04.8 for admission eligibility/authority and Employee lifecycle/ownership.
3. A physical PostgreSQL ERD, composite tenant-FK/unique-index catalogue, audit transaction boundary and legacy migration/backfill plan after those decisions are accepted.


## 18. RG-04 task 1 engineering review — 2026-12-14

Added `docs/backend/identity/HUD-BE-04.9-rg04-domain-model-proposal-engineering-review-v0.1.md` on the PR #6 head.

The review cross-checked the logical model proposal against the inherited Gate Attendance Student and Branch SQLAlchemy models and identified seven items requiring correction or explicit decision:
- verified-contact uniqueness must remain reserved to one User regardless of User account state until the contact is securely retired;
- Employee suspension/ending must not coexist with effective staff authorization; the institution/security owner must approve the Membership/session revocation or authorization-prerequisite policy;
- email case handling must be adopted as an explicit Hudoorak login/uniqueness product rule;
- one-Student-per-User-per-institution cardinality needs registrar confirmation;
- overlapping organization-wide and branch Membership semantics need explicit uniqueness/authorization rules;
- UUIDv4 should map to native PostgreSQL UUID storage for new identity-owned tables, with legacy integer keys preserved;
- RoleAssignment remains contextual only while AUTH-OPEN-12 is open and must not be implemented under RG-04.

The review recommends an owner/institution decision baseline and defines the contents of a later physical PostgreSQL ERD/constraint package. It does not silently resolve any decision. AUTH-OPEN-07, AUTH-OPEN-10, AUTH-OPEN-11 and AUTH-OPEN-13 remain OPEN; RG-04 remains BLOCKED. RG-03 remains PARTIAL independently.

No OpenAPI, canonical REQ/IF IDs, permissions, runtime code, ORM models, migrations, database or Figma artifact were changed. This was a documentation-only engineering review; no executable tests were run or claimed.


## 19. RG-04 proposal wording correction — 2026-12-14

Following finding F-01 in HUD-BE-04.9, the recommendation in HUD-BE-04.8 was clarified: a verified, non-retired canonical phone/email remains reserved to one global User regardless of whether that User account is active, suspended or disabled. Account status alone must not release a contact claim. The wording correction removes the internal “active Users” versus “verified, non-retired contacts” ambiguity.

This is a correction to the proposal text only. The owner must still approve the contact-ownership and release policy; AUTH-OPEN-07 remains OPEN. No unique index, database change, account behavior or test was implemented.


## 20. RG-04 owner decisions and physical PostgreSQL model draft — 2026-12-14

The owner directed work to proceed after the three engineering recommendations were presented. This is recorded as acceptance of the following bounded design decisions:

- AUTH-OPEN-07 sub-decisions: E.164 phone normalization with explicit region selection for national-format entry; case-insensitive Hudoorak email login/uniqueness; preserve display values and do not collapse provider aliases; verified non-retired contacts remain globally reserved to one User regardless of User account state.
- AUTH-OPEN-13 sub-decision: UUIDv4/native PostgreSQL UUID for new identity-owned keys; preserve existing Organization, Branch and Student INTEGER primary keys; no re-keying of existing prototype/Gate Attendance data.

Updated the canonical deferred decision register and proposal/review records to reflect these accepted sub-decisions. AUTH-OPEN-07 remains OPEN for proof/release/recovery, collision/history cleanup and provider/transaction controls. AUTH-OPEN-13 remains OPEN for legacy public-reference mapping and API compatibility. No AUTH-OPEN item is marked RESOLVED.

Added:
- `HUD-BE-04.10-rg04-postgresql-physical-erd-and-constraint-proposal-v0.1.md` — candidate identity schema tables, native UUIDs, legacy INTEGER references, composite tenant FKs, partial unique indexes, migration sequence and ERD-T01..T21 test obligations.
- The design review identifies `AUD-ERD-01`: current shared `audit.audit_events` requires non-null organization_id and cannot represent global User/contact events before institutional membership. No sentinel Organization may be invented; audit scope design must be approved.
- The physical model keeps Membership overlap, Employee termination/access behavior, student link cardinality, admission eligibility/source authority and legacy public references conditional or open.

**Gate remains RG-04 BLOCKED.** The physical ERD is a draft proposal, not approved DDL. No ORM model, Alembic migration, API, permission, data import, database access or runtime implementation was performed. Figma remains deferred separately under RG-03.


## 21. RG-04 table/action/interface/test traceability — 2026-12-14

HUD-BE-04.10 now includes a table-to-screen-to-interface-to-test matrix for User, UserContact, Membership, Employee, StudentIdentityLink, admission-source records, shared audit and legacy Organization/Branch/Student references.

The matrix explicitly preserves these gaps:
- Admission source configuration has an owner-approved dual-source product direction, but no accepted OpenAPI operations or canonical IF IDs.
- Membership removal remains `IF-MEM-002-PROPOSAL`; no lifecycle mutation is authorized.
- Student reviewer screens are proposals; reviewer authority, admission matching and read interfaces remain gated.
- Platform/global identity audit scope remains unresolved as AUD-ERD-01.

Every physical table group is now linked to its current workflow/screen boundary, existing requirement/interface identifiers where known, and required executed test families. Proposal-local ERD/SRC test IDs are not treated as canonical acceptance criteria and have not been executed.

No runtime code, OpenAPI, models, migrations, database or UI was changed. RG-04 remains BLOCKED.


## 22. RG-04 global audit scope and atomicity proposal — 2026-12-14

Added `HUD-BE-04.11-rg04-global-audit-scope-and-atomicity-proposal-v0.1.md` after inspecting the existing Gate Attendance audit model, writers, migration, test cases and branch-scoped RetentionHold implementation.

Engineering recommendation: retain one authoritative `audit.audit_events` table in the same PostgreSQL database and transaction as business state, adding explicit `scope_type` values PLATFORM / ORGANIZATION / BRANCH and permitting nullable organization_id only for valid PLATFORM rows. A CHECK constraint must enforce the exact field/scope combination. Existing attendance writers remain Organization/Branch scoped; global User/contact events use PLATFORM scope; no sentinel Organization is permitted.

The proposal includes the three options considered, backward-compatible migration sequence, actor attribution, read isolation requirements, current writer impact map, AUD-T01..T18 obligations and screen/interface/test traceability. It also identifies AUD-ERD-02: the existing RetentionHold model/API requires branch scope and cannot hold global or organization-level audit events; a separate scope-aware legal-hold design and authority are required.

This is a recommendation, not an accepted schema or migration. AUD-ERD-01 remains pending Security/Audit and owner acceptance; AUD-ERD-02 remains OPEN. AUTH-OPEN-12 blocks platform audit read authorization. RG-04 remains BLOCKED. No code, ORM, DDL, migration, API, permission, database, local SQLite or Figma artifact was changed. No tests were executed for this documentation-only task.


## 23. RG-04 global legal-hold design proposal — 2026-12-14

Added `HUD-BE-04.12-rg04-global-audit-retention-and-legal-hold-proposal-v0.1.md` after inspecting the current RetentionHold ORM model, PostgreSQL migration, application service and API.

The current implementation is strictly branch-scoped: organization_id and branch_id are both required; target lookup filters on both; active-hold uniqueness is branch-scoped; and the API requires a trusted branch-scoped AttendanceAdminPrincipal.

The proposal recommends a scope-aware hold model aligned with the proposed audit scope vocabulary (PLATFORM / ORGANIZATION / BRANCH), with separate partial unique indexes per scope, exact target-scope matching, and same-transaction hold + audit writes. It keeps the existing branch-only operations unchanged and requires new platform/organization legal-hold authority, canonical interfaces and Platform Admin workflows before such actions can exist.

The project owner later accepted the scope-aware design direction (see Section 53), but AUD-ERD-02 remains OPEN pending legal/privacy/security authority approval of permitted categories, retention duration and interface policy. No hold schema, route, permission, UI or runtime behavior changed.

## 24. RG-04 legacy Student integrity preflight plan — 2026-12-14

Added `HUD-BE-04.13-rg04-legacy-student-key-and-tenant-preflight-v0.1.md`.

It provides read-only PostgreSQL queries to inspect:
- Student/Organization ownership;
- NULL branch distribution without auto-assignment;
- cross-Organization Student/Branch mismatches;
- dangling Branch references;
- candidate-key and student-code uniqueness;
- the actual database constraint/index catalog.

The plan distinguishes the identity-link FK `(organization_id, student_id) → students(organization_id, id)` from the optional legacy Student Branch relationship. It proposes only an additive candidate key after preflight and forbids automatic correction of branch mismatches.

The queries were not run; no local SQLite or live database was accessed. A target PostgreSQL preflight result remains a required future evidence item before any Student identity-link migration.

RG-04 remains BLOCKED. No executable code, DDL or migration was created.


## 25. RG-04 official OIU admissions-source discovery — 2026-12-14

Added `HUD-BE-04.14-rg04-oiu-admissions-source-discovery-note-v0.1.md` based on public official OIU pages.

Public source discovery confirms that OIU currently exposes distinct public entry points for:
- the Student Services Portal (`portal.oiu.edu.sd`);
- the Academic Admission and Registration System (`reg.oiuictc.com`);
- Student Registration Data Completion (`student.oiuictc.com`);
- Student Number Lookup (`stdnumber.oiu.edu.sd`);
- the university website, which lists the Faculty of Human Development and links these student systems.

The Academic Admission and Registration page identifies itself as OIU's academic admissions/registration system. The Student Services Portal public login asks for a university number and a national number, with a displayed fallback value for incomplete student details. These are public-form observations only; they do not authorize Hudoorak to collect national identifiers, use the lookup form as identity proof, scrape portals, or reuse human credentials.

An older official OIU digital-transformation announcement names a software vendor for a first-phase project that included academic registration/results/certificates and HR. It does not prove the current system's vendor or live support responsibility; no vendor integration is assumed.

Engineering recommendation remains: use a documented, institution-authorized API if OIU ICTC confirms one; otherwise use an authorized institutional CSV/XLSX export. Do not scrape/browser-automate public portals or connect directly to an academic database without a separate written authorization and security review.

AUTH-OPEN-10 remains OPEN/CRITICAL. The current source owner, supported API/export, field authority, external record key, eligible statuses, ownership evidence and conflict authority require formal confirmation from OIU ICTC and Admissions/Registrar. No records, credentials or endpoint data were accessed. RG-04 remains BLOCKED.


## 26. RG-04 admission import versioning and row-level evidence review — 2026-12-14

Added `HUD-BE-04.15-rg04-admission-import-versioning-and-row-audit-review-v0.1.md` after reviewing the AdmissionSource, AdmissionSourceConfig, AdmissionImportBatch and AdmissionSourceRecord proposal.

The review found that batch aggregate counts and a latest-current source-record projection are not sufficient to reconstruct why each source row was accepted, rejected, quarantined or marked unchanged, or which mapping/status-rule version was applied.

Recommended an append-only `identity.admission_import_record_results` table that records:
- Organization/source/batch and exact source-config version;
- an opaque row reference within the batch;
- processing outcome and eligibility result;
- source version and digest of explicitly approved normalized fields;
- safe error code and observation timestamps;
- optional link to the stable AdmissionSourceRecord when its key is valid.

The physical proposal HUD-BE-04.10 now includes the candidate row-history table, its composite FK/unique constraints and import invariants. No raw row, arbitrary JSON payload, national identifier, raw contact or portal credential is proposed for storage.

IMP-T01..IMP-T13 are proposal-local test obligations only. AUTH-OPEN-10 remains OPEN/CRITICAL because the actual field allowlist, source authority, eligibility statuses, source version semantics and ownership proof require registrar/ICTC decisions. No import API, canonical IF/AC ID, importer, table, ORM, migration or real data access was implemented.


## 27. RG-04 Membership scope/uniqueness review — 2026-12-14

Added `HUD-BE-04.16-rg04-membership-scope-and-uniqueness-proposal-v0.1.md` after reviewing the accepted identity OpenAPI membership operations and the MembershipSummary/MembershipDetail response shapes.

The engineering recommendation:
- keep Organization-scoped and Branch-scoped Memberships as distinct current contexts;
- permit coexistence only under explicit institutional policy;
- allow multiple branch memberships for one User/Organization only where authorized;
- enforce one current Organization Membership per User/Organization and one current Branch Membership per User/Organization/Branch through candidate partial unique indexes using `ended_at IS NULL`;
- a suspended-but-not-ended Membership remains current and reserves its unique scope;
- every protected request uses exactly one selected, server-revalidated Membership context; permissions are never implicitly unioned across unselected Memberships;
- Membership existence and UI role labels do not themselves grant permissions.

HUD-BE-04.10 now includes these candidate indexes and links the scope proposal. Scope coexistence, multiple-branch policy, state lifecycle and effective role/permission mapping remain subject to institution/product/security acceptance. AUTH-OPEN-12 remains OPEN; no RBAC permission or mutation interface is authorized.

No OpenAPI operation, canonical IF ID, ORM, migration, route or database was changed. The 15 MEM-SCOPE test obligations are proposals and have not been executed. RG-04 remains BLOCKED.


## 28. RG-04 Employee pilot boundary and lifecycle proposal — 2026-12-14

Added `HUD-BE-04.17-rg04-employee-pilot-boundary-and-lifecycle-proposal-v0.1.md`.

The recommendation follows the already accepted staff invitation-only direction and keeps external HR integration out of the first pilot. The Employee entity remains separate from global User and Membership, contains only minimum institution-scoped attributes, and does not receive a role or permission merely by existing.

The document maps the existing `createStaffInvitation` / `acceptStaffInvitation` contract and HUD-03.6/HUD-03.17 screens. It proposes creating/linking Employee only after verified invitation acceptance and server-side institution/scope validation. It also defines the mandatory invariant that SUSPENDED/ENDED employees cannot retain effective staff authorization, while leaving the actual Membership/session revocation strategy for AUTH-OPEN-01/11/12/14/16 approval.

Employee lifecycle, authority, employee-reference need, rehire/multiple appointment semantics and termination/revocation behavior remain institution/security decisions. EMP-T01..T15 are design test obligations only. No API, HR adapter, role grant, ORM model, migration or database was changed. AUTH-OPEN-11 remains OPEN and RG-04 remains BLOCKED.


## 29. RG-04 final design consistency review — 2026-12-14

Added `HUD-BE-04.18-rg04-final-design-consistency-review-v0.1.md`.

The review cross-checked the design package from HUD-BE-04.8 through HUD-BE-04.17 and corrected/confirmed:
- owner-approved bounded contact/UUID decisions remain consistent across the proposal and canonical deferred-decision register;
- legacy Organization/Branch/Student primary keys are INTEGER and unchanged;
- the physical ERD includes the admission row-result table and its Mermaid batch/config/record relationships;
- row-result composite FKs are backed by candidate source/config/batch keys;
- Membership scope literals and candidate uniqueness rules match HUD-BE-04.16;
- Employee remains separate from User/Membership and staff onboarding remains invitation-only;
- audit PLATFORM/ORGANIZATION/BRANCH scope and scope-aware holds remain proposals, not accepted schema;
- the public OIU admissions discovery is not treated as permission to scrape or integrate with a portal;
- every table/action group maps to existing screens/requirements/interfaces/tests where those are accepted; missing APIs/IF IDs and unapproved permissions remain explicit.

The proposed test obligation inventory currently totals 100 proposal-local cases:
- ERD-T01..T21: 21;
- AUD-T01..T18: 18;
- HOLD-T01..T18: 18;
- IMP-T01..T13: 13;
- MEM-SCOPE-01..15: 15;
- EMP-T01..EMP-T15: 15.

None of these 100 proposal-local cases has been executed. They do not replace canonical AC requirements or the existing RG-02 38-test evidence.

**Final verdict: RG-04 BLOCKED — NOT PASSED.** Remaining blockers include institution/registrar/ICTC facts for AUTH-OPEN-10/11; unresolved security/RBAC/session decisions; AUD-ERD-01/02 acceptance; legacy Student preflight evidence; formal physical ERD acceptance; and disposable PostgreSQL integration/constraint/concurrency/atomicity tests.

No production code, OpenAPI, ORM, migration, permission, database, Figma or local SQLite file was changed. This is a documentation-only consistency review.


## 30. R-05 / AUTH-OPEN-01 session lifetime and revocation proposal — 2026-12-14

Added `HUD-BE-04.19-auth-open-01-session-lifetime-and-revocation-proposal-v0.1.md`.

The proposal recommends opaque server-side revocable sessions, both idle and absolute server-enforced expiry, session-secret rotation after authentication/MFA and privilege/context changes, server-side invalidation, revalidation of the single selected Membership context, and fail-closed behavior when revocation/authorization state is unavailable.

Candidate pilot starting values are:
- Student/general self-service: 30-minute idle, 12-hour absolute.
- Staff/doctor/supervisor/management: 15-minute idle, 8-hour absolute.
- Sensitive actions: fresh step-up authentication, with five minutes as a candidate freshness window pending Security Owner approval.

The proposal recommends revoking all other sessions after authenticated password change, all sessions after password recovery, and all relevant sessions after User disablement, Membership ending/suspension or MFA compromise. Cookie/CSRF/origin settings remain separately governed by AUTH-OPEN-14; MFA factors and recovery remain AUTH-OPEN-03. No NIST AAL is assigned by this proposal.

The document is informed by OWASP Session Management guidance and NIST SP 800-63B-4 (July 2025), but the final Hudoorak timeout values, assurance level, session policy and security exceptions still require owner/security review. SES-T01..SES-T22 are proposed test obligations, not executed.

No session table, adapter, middleware, cookie, API route, permission or runtime behavior was implemented. AUTH-OPEN-01 remains OPEN and R-05 remains BLOCKED.


## 31. R-05 / AUTH-OPEN-14 cookie, CSRF, origin and proxy proposal — 2026-12-14

Added `HUD-BE-04.20-auth-open-14-cookie-csrf-origin-and-proxy-trust-proposal-v0.1.md`.

The recommendation follows the approved single responsive React application and the deployment architecture that places Nginx at the HTTPS edge:
- serve the React application and FastAPI `/api/v1` through one public origin for the pilot;
- use a host-only `__Host-` session cookie candidate with Secure, HttpOnly, Path=/ and SameSite=Lax, subject to exact deployment acceptance;
- use a server-generated, session-bound synchronizer CSRF token in the `X-CSRF-Token` header for cookie-authenticated state-changing requests;
- verify exact Origin/Referer values, reject null/untrusted origins, keep GET/HEAD/OPTIONS side-effect-free, and avoid wildcard credentialed CORS;
- trust forwarded headers only from the configured Nginx proxy; block direct public ingress to FastAPI;
- keep login-CSRF protection and the CSRF token bootstrap/rotation response as explicit contract details requiring review.

The design recommendation is informed by current OWASP CSRF/session/TLS Cheat Sheets. No new endpoint, cookie, middleware, CORS rule or proxy configuration was implemented. WEBSEC-T01..T20 are proposal-local tests, not executed. AUTH-OPEN-14 remains OPEN pending Security and Deployment approval.


## 32. R-05 / AUTH-OPEN-16 password change and recovery session effects — 2026-12-14

Added `HUD-BE-04.21-auth-open-16-password-change-and-recovery-session-effects-proposal-v0.1.md`.

The recommendation distinguishes authenticated password change from public account recovery:
- authenticated password change: revoke all other sessions, rotate the current session and CSRF token, and commit the credential version/session/audit state atomically;
- password recovery: revoke all sessions, consume the recovery proof, update credential version, and require a fresh sign-in rather than preserving the recovery browser's session;
- administrator/support cannot view or choose a User's password;
- MFA factor lifecycle remains AUTH-OPEN-03; throttling remains AUTH-OPEN-05; Argon2id cost remains AUTH-OPEN-06; cookie/CSRF remains AUTH-OPEN-14.

The proposal links existing `changeMyPassword`, `requestPasswordRecovery`, `completePasswordRecovery` and session operations. PWD-T01..PWD-T20 are design obligations only, not executed. AUTH-OPEN-16 remains OPEN pending security/owner approval and implementation evidence.


## 33. R-05 / AUTH-OPEN-03 MFA factors, enrollment and recovery proposal — 2026-12-14

Added `HUD-BE-04.22-auth-open-03-mfa-factors-enrollment-and-recovery-proposal-v0.1.md`.

The recommendation is:
- WebAuthn/passkey as the preferred manager and high-risk-operation factor;
- TOTP as a controlled alternative for supported pilot users, with replay protection, purpose binding and server-side throttling;
- email/phone verification codes are not counted as MFA;
- SMS/voice is not the default manager MFA factor because of SIM-swap/telecom risks;
- recovery codes are high-entropy and single-use; factor replacement/removal requires reauthentication or supervised recovery with approved authority and audit;
- attendance face-recognition templates are not reused as an MFA authenticator.

The proposal also identifies a password-policy alignment issue: the accepted Hudoorak minimum is 12 characters, while NIST SP 800-63B-4 distinguishes 15 characters for single-factor passwords and a lower bound for passwords used only as part of MFA. The project must not silently alter its accepted SRS or claim NIST assurance without choosing its target and reconciling the password policy.

MFA-T01..MFA-T22 are proposed test obligations only. AUTH-OPEN-03 remains OPEN; AUTH-OPEN-02 scope exceptions, AUTH-OPEN-05 rate limits, AUTH-OPEN-12 authorization and the factor-reset authority remain gated. No MFA runtime, factor table, API, permission or secret store was implemented.


## 34. R-05 / AUTH-OPEN-05 rate limits, lockout and abuse policy proposal — 2026-12-14

Added `HUD-BE-04.23-auth-open-05-rate-limits-lockout-and-abuse-policy-proposal-v0.1.md`.

The proposal recommends:
- independent account-identity and trusted-source buckets for sign-in, not a single IP+username pair bucket;
- purpose-specific limits for MFA, recovery, contact verification, registration and invitations;
- token-bucket/sliding-window controls with shared state across application processes;
- progressive cooldowns and temporary throttling without permanent account lockout from remote failed attempts alone;
- generic 429/error behavior that does not reveal account existence or which bucket fired;
- keyed pseudonymous account/contact bucket identifiers instead of raw PII;
- proxy-derived client IP only from the trusted Nginx chain;
- conditional CAPTCHA as accessible defense-in-depth, never a replacement for MFA;
- fail-closed RateLimitPolicyPort behavior for authentication/security-sensitive operations.

No numeric thresholds are set because OIU campus/NAT conditions, legitimate peak traffic, provider capacities, operations response and pilot concurrency are not measured yet. RATE-T01..RATE-T20 are proposal-local obligations, not executed. AUTH-OPEN-05 remains OPEN. No adapter, counter store, middleware or route was implemented.


## 35. R-05 / AUTH-OPEN-06 Argon2id parameter and benchmark proposal — 2026-12-14

Added `HUD-BE-04.24-auth-open-06-argon2id-parameters-and-benchmark-proposal-v0.1.md`.

The proposal keeps the accepted Argon2id algorithm and defines a benchmark plan for the actual Al-Arda pilot host. It uses the current OWASP 19 MiB / 2 passes / 1 lane profile as the candidate starting point, also measuring a higher-memory profile if the host budget permits. It requires p50/p95/p99 measurements under expected concurrency, container/cgroup memory accounting, bounded concurrent hash operations and AUTH-OPEN-05 throttling before expensive verification.

The document explicitly rejects selecting production parameters from the user's development laptop; the actual pilot host must be benchmarked. It also flags a password-length alignment issue: the accepted SRS minimum is 12 characters, while NIST SP 800-63B-4 distinguishes the minimum for single-factor passwords from passwords used only as part of MFA. The accepted SRS is not silently changed and no NIST AAL conformance is claimed.

ARGON-T01..ARGON-T18 are proposed test/benchmark obligations only. AUTH-OPEN-06 remains OPEN until the actual pilot host and concurrency profile are available and the Security/Operations owners approve the parameters. No password adapter, stored hash, credential model, dependency or runtime configuration was changed.


## 36. R-06 / AUTH-OPEN-04 contact verification provider and challenge proposal — 2026-12-14

Added `HUD-BE-04.25-auth-open-04-contact-verification-provider-and-challenge-proposal-v0.1.md`.

The proposal preserves the accepted contact policy: students require verified phone and may omit email; staff/admin users require verified phone and email; verified contacts alone may be used for sign-in/recovery; contact equality does not prove admission-record ownership.

It recommends a provider-neutral ContactVerificationPort; challenge binding to exact purpose/User/Contact; one-time cryptographically generated codes; keyed verifiers rather than raw code or plain hash storage; resend invalidation; anti-enumeration responses; rate limits under AUTH-OPEN-05; and transactional outbox delivery so provider calls do not hold database transactions open. An 8-digit code and 10-minute TTL are candidate product defaults only; attempts/resend/cooldown are left to approved security policy.

No SMS/email vendor or OIU gateway is selected. Provider capability, Sudan reachability, deliverability, cost, privacy terms, service level and fallback require Product/ICTC/Security/Legal confirmation. CONTACT-T01..T24 are proposal-local test obligations only. AUTH-OPEN-04 remains OPEN; no provider integration, credentials, challenge table, adapter or route was implemented.


## 37. R-06 / AUTH-OPEN-08 staff invitation lifecycle proposal — 2026-12-14

Added `HUD-BE-04.26-auth-open-08-staff-invitation-lifecycle-proposal-v0.1.md`.

The recommendation is:
- invitations are recipient-bound, one-time, high-entropy and expiring; only a verifier is stored;
- existing User invitations bind to immutable User identity; new User invitations bind to the intended canonical contact and require that same contact to be verified;
- resend rotates the token and invalidates the prior version; provider retries for one issuance do not create a second token;
- cancellation revokes immediately; expiry, revoked, superseded or accepted invitations cannot be reused;
- inviter authority and scope are revalidated at creation, resend and acceptance;
- requested role is not an effective permission; RBAC remains governed by AUTH-OPEN-12;
- acceptance creates Employee/Membership only after staff contact verification, identity proof, current authority and atomic audit checks;
- provider delivery uses the approved outbox and never logs the invitation secret.

A 7-calendar-day expiry is proposed as a candidate pilot default, not approved. Numeric resend/cooldown values remain AUTH-OPEN-05. The current OpenAPI contract may need reviewed extensions if resend/cancellation are not represented; no new operationId or IF ID is invented here.

INV-T01..INV-T20 are proposal-local tests only. AUTH-OPEN-08 remains OPEN; no token service, provider, Employee activation, route, permission or schema was implemented.


## 38. R-07 / AUTH-OPEN-12 RBAC, role assignment and delegation proposal — 2026-12-14

Added `HUD-BE-04.27-auth-open-12-rbac-permission-role-assignment-and-delegation-proposal-v0.1.md` after inspecting the accepted IF-RBAC-001..004 traceability, OpenAPI request/response contracts, Stage 3 acceptance criteria and the accepted AuthorizationPort boundary.

The recommendation is Membership-bound RBAC with server-evaluated resource/relationship scope checks:
- every protected request uses one selected, server-revalidated Membership context;
- no permission union occurs across unselected memberships;
- role templates are versioned policy bundles; Draft/retired templates and matrix placeholders grant no access;
- role assignment scope cannot exceed target Membership scope or requester's assignment/grant ceiling;
- until privilege classification and approval policy are formally accepted, role-assignment requests remain PENDING and have no effective authorization effect;
- privileged grants require independent approval; no self-approval or platform privilege through an institution/branch context;
- delegations are bounded to an explicitly delegable permission subset, grantor scope and expiry; no onward delegation is recommended for the first pilot;
- permission evaluation, resource filtering, audit and failure behavior remain server-side and fail closed.

The proposal intentionally creates no canonical permission key, final role-to-permission mapping, grant, permission union rule, new OpenAPI operation or effective support/emergency privilege. Existing IF-RBAC-001..004 and REQ-022..025 remain unchanged; x-authz and x-required-permission TBD fields remain unresolved.

RBAC-T01..RBAC-T34 are proposal-local test obligations, not canonical AC IDs and not executed. The canonical deferred decision register links this proposal but keeps AUTH-OPEN-12 OPEN/CRITICAL. Protected Gate Attendance administration remains fail-closed. No model, migration, API, runtime authorizer or role assignment was implemented.


## 39. R-06 / AUTH-OPEN-15 account linking and contact-change proposal — 2026-12-14

Added `HUD-BE-04.28-auth-open-15-account-linking-and-contact-change-notification-proposal-v0.1.md`.

The proposal separates verified contact-channel ownership from academic identity proof. For contact changes it recommends authenticated reauthentication/step-up, pending new contacts, retaining the prior verified contact until completion, global uniqueness enforcement, prior/new channel notifications, safe delivery-failure handling and atomic state/audit writes. A contact collision never transfers ownership or merges Users.

For preloaded Student linking, the exact authoritative source record and institution-approved eligibility/ownership proof remain mandatory under AUTH-OPEN-10; student number or contact control alone is insufficient. Existing User linking requires proof of the already authenticated account and new contact ownership. No automatic duplicate User merge is authorized.

LINK-T01..LINK-T22 are proposal-local test obligations only. AUTH-OPEN-15 remains OPEN pending Product/Security/Registrar decisions. No account-linking service, contact mutation, notification provider, permission, API route or runtime implementation was created.


## 40. R-06 / AUTH-OPEN-07 contact release, collision and recovery proposal — 2026-12-14

Added `HUD-BE-04.29-auth-open-07-contact-release-collision-and-recovery-proposal-v0.1.md`.

The proposal preserves the owner-approved global verified-contact uniqueness rule and defines a safe lifecycle for contact claims. A verified, non-retired contact remains reserved regardless of User account state or Membership/Employee termination. It can be released only through an authenticated owner-driven replacement, a supervised recovery/correction process, or a separately approved retention/deletion policy.

The recommendation prohibits:
- release based on inactivity, suspension, disablement or delivery failure;
- contact transfer because a new claimant can currently receive a code on a recycled phone number;
- contact transfer/merge based on name, student number or fuzzy similarity;
- support staff editing a contact owner without the approved evidence and audit workflow.

A new contact must be verified before the old one is retired. Collision responses remain generic and non-enumerating; database uniqueness is the concurrency authority. Historical duplicate cleanup and recycled-number retention/tombstone policy require security/privacy/product decisions.

CONTACT-REL-T01..T18 are proposal-local tests, not executed. AUTH-OPEN-07 remains OPEN for recovery/release policy, historical collision cleanup and retention. No release adapter, data cleanup, migration, permission or runtime behavior was implemented.

## 41. R-06 / AUTH-OPEN-15 account-linking proposal cross-reference — 2026-12-14

The AUTH-OPEN-15 proposal HUD-BE-04.28 is cross-referenced with HUD-BE-04.29. The two documents now separate:
- routine signed-in contact replacement;
- recovery when the old channel is inaccessible;
- a verified-contact collision or recycled-number case;
- exact Student admission-record ownership proof under AUTH-OPEN-10;
- exceptional supervised data correction.

A verified channel proves control of that contact only; it does not prove academic-record ownership or allow automatic User merge. AUTH-OPEN-15 remains OPEN pending Product/Security/Registrar decisions. No API, permission, service or data change was made.


## 42. R-04 / AUTH-OPEN-13 legacy public-reference compatibility proposal — 2026-12-14

Added `HUD-BE-04.30-auth-open-13-legacy-public-reference-mapping-proposal-v0.1.md`.

The proposal recommends separate additive UUIDv4 public_reference columns on existing Organization, Branch and Student records, preserving all existing INTEGER primary keys, foreign keys, attendance/audit records and current Gate Attendance API reference format. Existing rows receive a stable null-only backfill; identity APIs expose canonical UUID strings only after OpenAPI compatibility review. No permissive parser that silently accepts either UUID or decimal legacy IDs is proposed.

HUD-BE-04.10 now cross-links the proposal. AUTH-OPEN-13 remains OPEN pending backend/database approval of the public-reference column strategy, exact API exposure list, and additive migration/compatibility plan. IDREF-T01..IDREF-T18 are design obligations only and have not been executed. No models, DDL, migration, API, or legacy ID values were changed.


## 43. R-05 / AUTH-OPEN-02 MFA enforcement scope and sensitive-operation catalogue — 2026-12-14

Added `HUD-BE-04.31-auth-open-02-mfa-enforcement-scope-and-sensitive-operation-catalogue-proposal-v0.1.md`.

The recommendation is to enforce MFA from effective privilege and operation risk rather than display role labels:
- platform and institution managers with effective management privileges require MFA at session establishment;
- branch management accounts require MFA when their approved permission set is classified as privileged;
- ordinary doctor/lecturer and student labels do not automatically grant or trigger a role-derived permission;
- sensitive actions receive operation-bound fresh step-up, including role assignment/delegation, student review, contact/factor changes, session revocation, privileged exports, security settings and Gate Attendance administration;
- candidate step-up freshness is five minutes, subject to Security Owner acceptance;
- privileged assignment remains pending until MFA enrollment prerequisites pass; no password-only temporary administrator mode or permanent bypass.

The catalogue is explicitly a proposal, not a list of effective permission keys. MFA-SCOPE-T01..T18 are test obligations only. AUTH-OPEN-02 remains OPEN for additional account categories, exact sensitive-operation catalogue, exceptions, enrollment deadline and step-up assurance. No middleware, permission flag, factor, route or runtime behavior was implemented.


## 44. R-07 Gate Attendance trusted Identity/Authorization integration proposal — 2026-12-14

Added `HUD-BE-04.32-rg07-gate-attendance-identity-authorizer-integration-proposal-v0.1.md` after inspecting the existing Gate Attendance API, AttendanceAdminPrincipal, AuthorizationPort and transaction/audit adapters.

Verified existing behavior:
- AttendanceAdminPrincipal contains server-resolved User, Organization INTEGER, Branch INTEGER and permission set.
- Every admin dependency resolves app.state.attendance_admin_authorizer; missing resolver returns 503, invalid/missing identity returns 401, missing exact permission or incomplete scope is denied.
- Existing route permissions are attendance.points.manage, attendance.devices.manage, attendance.gate.manual, attendance.gate.correct and retention.holds.manage.
- Device APIs use DeviceAuthenticatorPort/DevicePrincipal and remain a separate machine identity boundary.

The recommendation is a narrow server-side adapter: resolve authenticated User + one current Membership context, map public references to trusted legacy INTEGER keys, evaluate the exact route permission through the approved AuthorizationPort and only then construct the existing AttendanceAdminPrincipal. No client-supplied actor/scope/permissions, implicit branch inheritance, permission union or fake authorizer is allowed. Existing branch-only routes remain branch-scoped; Organization-level administrators do not automatically access every branch.

The proposal identifies the dependencies on AUTH-OPEN-01/02/03/12/14/16 and defines GATE-AUTH-T01..T21. These are test obligations only, not executed. Protected Gate Attendance admin routes remain fail-closed. No runtime adapter, permission, route, ORM or database wiring was changed.


## 45. AUTH-OPEN full decision coverage and closure matrix — 2026-12-14

Added `HUD-BE-04.33-auth-open-decision-coverage-and-closure-matrix-v0.1.md`.

The matrix provides a single index for AUTH-OPEN-01..16, linking each deferred decision to its latest design proposal, existing REQ/IF/operation/screen boundary, accountable authority, remaining evidence and affected implementation gate. It explicitly distinguishes bounded owner-approved sub-decisions from full decision closure.

It also consolidates AUD-ERD-01/02, the unexecuted Student PostgreSQL preflight, OIU source evidence, actual pilot-host Argon2 benchmark, Gate Attendance authorizer integration, and the separately deferred RG-03 Figma verification.

The current proposal-local test inventory totals 397 cases across physical ERD, audit/hold, import, Membership/Employee, session, browser/CSRF, password, MFA, rate limiting, Argon2, contact, invitation, RBAC, account linking, contact release, MFA scope, Gate Attendance authorization and legacy reference mapping. **All 397 are specified design obligations only; none is claimed executed.** They are not canonical AC IDs and do not replace the SRS test baseline or RG-02 38-test result.

The matrix confirms that all 16 AUTH-OPEN decisions remain OPEN in whole or in part. RG-04/RG-05/RG-06 are not passed. No additional authority, permission, API, model, migration, provider or runtime behavior was approved by creating the matrix.


## 46. Canonical security decision register cross-reference completed — 2026-12-14

Updated HUD-BE-03.5 Section 3.17 with a proposal/evidence cross-reference for all AUTH-OPEN-01..16. Each decision now points to its current supporting proposal(s) and the authority/evidence still required before the decision can close.

The cross-reference preserves the controlling statuses:
- all 16 AUTH-OPEN decisions remain OPEN in whole or in part;
- only bounded sub-decisions under AUTH-OPEN-07 and AUTH-OPEN-13 have owner approval;
- no proposal-local test is treated as executed evidence;
- no provider, canonical permission key, role mapping, NIST AAL, numeric rate limit, retention duration or institution-specific admission/employment rule is inferred.

This closes a documentation traceability gap between the deferred security register and the HUD-BE-04 proposal package. It does not close any security decision or implementation gate.


## 47. Extended final consistency review for AUTH-OPEN proposals — 2026-12-14

Updated HUD-BE-04.10 Section 19 to cross-link later security/integration proposals with the physical data model, and added an addendum to HUD-BE-04.18 documenting the subsequent AUTH-OPEN-01..16 proposal package.

The consistency pass confirms that:
- session/cookie/password/MFA/rate-limit/password-hash/contact/invitation designs do not silently add credential, session, factor, challenge or invitation tables to the RG-04 ERD;
- RBAC and delegation tables remain excluded while AUTH-OPEN-12 is open;
- Student/User linking still requires exact institutional admission ownership proof;
- contact release/collision remains separate from ordinary profile editing;
- legacy UUID public-reference mapping is additive and preserves INTEGER primary keys and Gate Attendance contract compatibility;
- the Gate Attendance admin adapter reuses the existing fail-closed AttendanceAdminPrincipal boundary; machine/device authentication remains separate;
- new security-sensitive user actions are cross-linked to their existing REQ/IF/screen surfaces; missing operations or permissions are explicitly identified rather than invented.

The original 100 RG-04 physical/audit/import/Membership/Employee proposal tests plus 297 later R-05/R-06/R-07 proposal tests produce **397 total proposal-local obligations**. None has been executed. The existing RG-02 38-test result is separate scaffolding evidence.

No AUTH-OPEN decision was closed by this review. RG-04/RG-05/RG-06 remain blocked until the named security/institution/legal/deployment authorities and PostgreSQL test/preflight evidence are available. No code, schema, migration, API or runtime behavior was changed.


## 48. AUD-ERD-01 migration compatibility correction — 2026-12-14

The audit-scope proposal HUD-BE-04.11 was corrected after identifying that a temporary `ORGANIZATION` default would conflict with legacy Gate Attendance inserts that include `branch_id`. The proposed migration now uses a nullable expansion, existing-row backfill, a temporary BEFORE INSERT trigger that derives only legacy ORGANIZATION/BRANCH scope, explicit PLATFORM scope for global writes, and trigger removal after all application writers are updated.

The AUD-T06/AUD-T07 compatibility assertions were updated. This is documentation-only; no migration, ORM, database or executable test was changed/run. AUD-ERD-01 remains pending owner/security/audit approval and RG-04 remains BLOCKED.


## 49. RG-04 audit migration and institutional discovery refinements — 2026-12-14

Follow-up review corrected the AUD-ERD-01 audit expansion plan: the prior temporary ORGANIZATION default could conflict with Branch-scoped legacy Gate Attendance audit inserts. HUD-BE-04.11 now specifies a nullable expand, existing-row backfill, temporary trigger that derives only legacy ORGANIZATION/BRANCH scope, explicit PLATFORM scope for global writes, and removal after writer rollout. AUD-T06/T07 were updated.

HUD-BE-04.12 now explicitly removes its temporary BRANCH default after the branch writer is updated to set BRANCH explicitly; HOLD-T15 covers both compatibility stages. Existing branch-only legal-hold APIs remain unchanged and no platform/organization API or permission is authorized.

HUD-BE-04.13 now requires an explicit PostgreSQL REPEATABLE READ READ ONLY transaction and fully qualifies the public schema. Its preflight remains unexecuted. HUD-BE-04.14 records a current official OIU service-directory check, but OIU ICTC/Registrar have not confirmed the authoritative pilot admission source or a supported API/export.

No executable tests were run; no Student preflight, live-data access, SQLAlchemy model, migration, route, OpenAPI change, permission or runtime behavior was performed. RG-04 remains BLOCKED.


## 50. Proposal-local test inventory scope clarification — 2026-12-14

The 397 test obligations enumerated in HUD-BE-04.33 are the explicitly tabulated RG-04 physical/audit/import/Membership/Employee and later R-05/R-06/R-07 proposal-local families only. This is not the project-wide test total. Separate RG-03 proposal-local families (including SRC-01..SRC-08 and UI-RVW-01..UI-RVW-09) and the canonical HUD-SRS-001 test suite remain additional obligations outside that count.

All 397 listed obligations remain unexecuted. The separate RG-02 38-test pass does not execute them.


## 51. AUD-ERD-02 physical index / record-scope correction — 2026-12-14

HUD-BE-04.12 now explicitly replaces the existing `uq_retention_holds_one_active_target` partial unique index with three scope-specific indexes: create/validate all replacements first, then drop the legacy index in the same migration transaction. ORM metadata must declare the replacement indexes to avoid schema drift.

A database CHECK candidate now limits PLATFORM and ORGANIZATION holds to `AUDIT_EVENT` targets; HOLD-T02/HOLD-T03 assert the rule. Branch-scoped attendance holds and their existing APIs are unchanged. No implementation or tests were executed; AUD-ERD-02 remains open.


## 52. Updated OIU admission-source discovery — 2026-12-14

HUD-BE-04.14 was updated after comparing the current official OIU homepage with the public ICTC service directory and an alternate indexed registration-completion host. The current public directory describes 20 services across student-facing, academic, administrative/financial and graduate categories. The university separately links academic admission/registration, student registration-data completion, results, student-number lookup and student services.

The indexed `ereg.oiu.edu.sd` registration-completion host could not be independently opened during the read-only check. It may be an alias, replacement or separate entry point for the `student.oiuictc.com` service; its relationship is unverified. Do not hard-code cohort-specific student-number prefixes or select a canonical endpoint based on login screens. OIU ICTC/Registrar must confirm the authoritative source, current host, eligible registration status, stable source key and authorized API/export.

AUTH-OPEN-10 remains OPEN/CRITICAL. No authenticated portal, student data, credential, API or database was accessed.


## 53. Project-owner acceptance of audit design directions — 2026-12-14

The project owner accepted:
- **AUD-ERD-01 Option A:** one shared audit ledger with explicit PLATFORM / ORGANIZATION / BRANCH scope and same-transaction business/audit writes.
- **AUD-ERD-02:** a scope-aware legal-hold model aligned with that ledger, including the three replacement partial unique indexes, trusted target-scope derivation and the AUDIT_EVENT-only restriction for non-branch holds.

This is a bounded owner sign-off, not a substitute for Security/Audit or Legal/Privacy approval. The existing branch-only legal-hold API remains branch-only. No new audit-read operation, IF/REQ identifier, permission, Platform Admin workflow, retention duration or purge authority is approved by this record.

**Implementation gate remains closed:** HUD-BE-04.10 physical ERD review, Security/Audit and Legal/Privacy/Security decisions, disposable PostgreSQL 18 preflight, migration review and the specified database test families must be completed before ORM/DDL changes are treated as approved or enabled. The 397 RG-04/R-05/R-06/R-07 proposal-local test obligations remain specified / not executed. No code, database, migration, local SQLite or runtime change is claimed.


## 54. RG-04 read-only PostgreSQL preflight script prepared — 2026-12-14

Added `scripts/preflight/rg04_student_tenant_integrity_preflight.sql` and linked it from HUD-BE-04.13. It is a fail-fast, SELECT-only PostgreSQL 18.x script that enforces REPEATABLE READ READ ONLY, verifies transaction_read_only=on, records the Alembic revision and Student/Organization/Branch integrity, inventories constraints/indexes, and rolls back.

The script is **prepared but not executed**. It requires an authorized disposable PostgreSQL 18.x database with synthetic/anonymized data. It must not run against SQLite or live institutional data. No schema, data, ORM or migration change was made. RG-04 remains BLOCKED until the preflight is run safely, the physical ERD and remaining authority decisions are approved, and the required database tests pass.


## 55. PostgreSQL 18 input and identity data contract prepared — 2026-12-14

Added `docs/database/HUD-DB-01-postgresql-18-input-data-contract-v0.1.md`.

The contract maps inbound identity and institution data to PostgreSQL storage without changing the accepted legacy key types:
- global User and new identity-owned identifiers use UUIDv4/native UUID;
- Organization, Branch and Student preserve their existing INTEGER primary keys;
- phone input normalizes to E.164, with explicit region selection for national-format entry and preserved display value;
- email uses the owner-approved case-insensitive Hudoorak policy without provider alias collapsing;
- timestamps are TIMESTAMPTZ;
- admission data is source/version scoped and ambiguous/UNKNOWN eligibility never creates a Student link or account;
- tenant relations require composite FKs and server-resolved references.

The document is a data contract, not an approved DDL or import authorization. AUTH-OPEN-07/10/11/13 and the PostgreSQL data preflight remain open.

## 56. PostgreSQL 18 database privilege and RLS design prepared — 2026-12-14

Added `docs/database/HUD-DB-02-postgresql-18-roles-rls-and-runtime-boundaries-v0.1.md`.

It separates:
1. database object privileges (GRANT/REVOKE);
2. Row-Level Security (RLS) for row boundaries;
3. Hudoorak application RBAC/resource authorization.

The proposal defines separate owner, migrator, runtime, application-login, worker and optional read-only role groups; requires a non-owner NOBYPASSRLS application login; prohibits schema CREATE and broad grants to FastAPI; specifies transaction-local server-established tenant context; and documents the limitation that caller-settable custom GUCs alone do not defend against arbitrary SQL under a compromised shared database credential.

Added `scripts/preflight/pg18_security_acl_rls_preflight.sql`, a read-only PostgreSQL 18.x inventory of database/role attributes, memberships, schema/table ACLs, owners, RLS flags/policies, default privileges, SECURITY DEFINER function settings and search_path overrides. It performs catalog SELECTs only and rolls back. It has **not** been executed.

## 57. Permission catalogue and role mapping draft prepared — 2026-12-14

Added `docs/security/HUD-SEC-01-rbac-permission-catalogue-and-role-mapping-draft-v0.1.md`.

The draft establishes the permission dimensions and a reviewable role-family matrix for Platform Administrator, Institution Manager, Branch Supervisor, Doctor and Student. It records the five existing Gate Attendance route permission literals without falsely elevating them to an approved global registry, then inventories the remaining permission domains across student onboarding, membership, scheduling, attendance, reports, devices, audit and platform operations.

It also defines the candidate security schema entities (permission definitions, versioned role templates, template permissions, Membership-bound assignments, approvals and bounded delegations). Platform assignments remain separate from institution Memberships. No canonical permission catalogue, role-to-permission grant, RLS policy or runtime authorizer is activated. AUTH-OPEN-12 remains OPEN until Security, Product and institution authorities approve the exact catalogue and assignment governance.

**Current boundary:** input mapping, PostgreSQL role/RLS architecture, permission taxonomy and two read-only preflight scripts are prepared in documentation/scripts. Neither script was executed because no authorized disposable PostgreSQL 18 target was supplied or available. No PostgreSQL server role, schema, table, policy, migration or effective permission was created or changed. The 397 proposal-local test obligations remain specified / not executed; RG-04 through RG-08 remain gated by their existing dependencies.


## 58. PostgreSQL 18 privilege and RLS inventory script prepared — 2026-12-14

Added `scripts/preflight/pg18_security_acl_rls_preflight.sql` and cross-linked it from HUD-DB-02.

The script is read-only and inventories existing database/role attributes, role memberships, database/schema/table ACLs and ownership, RLS enabled/forced flags and policies, default privileges, SECURITY DEFINER function configuration/ACLs, and role/database search_path settings. It requires PostgreSQL 18.x, checks REPEATABLE READ READ ONLY / transaction_read_only=on, performs catalog SELECTs, and rolls back.

The script was source-reviewed and corrected to inspect PUBLIC grants through ACL grantee OID 0 rather than treating PUBLIC as a LOGIN role. It has **not** been executed; no local psql/PostgreSQL client is available in the assistant execution environment. This does not establish whether psql exists on the user's Windows device. The target must be an approved disposable PostgreSQL 18.x database or a separately authorized read-only audit target. No role, grant, RLS policy, schema, data or migration was changed.


## 59. Test-data de-identification controls added — 2026-12-14

HUD-DB-01 Section 11 now defines how to prepare synthetic or properly de-identified PostgreSQL fixtures before permission testing. Synthetic fixtures are preferred. Any institution-authorized snapshot must be staged and assessed for direct identifiers, quasi-identifiers and linkage risk; relational references must be rewritten consistently; real contact destinations, national IDs, raw free text and biometric material must not enter ordinary development/CI fixtures; contact verification and notification adapters must be mocked.

No real data was supplied, exported, masked, de-identified or changed. The de-identification section is a safety procedure, not evidence that any dataset has been anonymized. It follows NIST SP 800-188's emphasis on risk assessment, synthetic data and privacy/utility validation.


## 60. Subsequent PostgreSQL 18 verification evidence — 2026-12-14

This addendum supersedes earlier statements in Sections 57–58 that no disposable PostgreSQL 18 target had been supplied or was available. The project owner subsequently installed PostgreSQL 18.7 on the Windows development device and provisioned a disposable `hudoorak_migration_test` database plus the scoped test roles used by PR #7. The separate `hudoorak_dev` database remains unmigrated and was not used for these checks.

Verified evidence now available:

1. **PR #7 CI migration and integration run:** Backend Attendance Tests run #125 completed successfully on commit `ef64488a63015d20892bd6670f8b746ba59ea70a`. Its workflow provisioned restricted PostgreSQL migration roles, applied the complete branch migration chain using the restricted migrator, compared SQLAlchemy metadata with the migrated PostgreSQL schema, and ran the unit/PostgreSQL integration suite. The job log reports 95 tests passed.
2. **Local runtime privilege tests:** the project owner ran all five tests in `tests/test_runtime_database_privileges_postgres.py` against the disposable test database; 5/5 passed.
3. **Local read-only privilege/RLS inspection:** the owner inspected RLS enabled flags, policy definitions, schema privileges, table privileges and column-level grants in a READ ONLY transaction against `hudoorak_migration_test`; the transaction ended with ROLLBACK. The observed grants and BRANCH-only policies matched the intended PR #7 boundary.
4. **Migration round-trip evidence:** the owner successfully downgraded and upgraded the scope-aware audit/retention migration on `hudoorak_migration_test` and ran `alembic check` with no new upgrade operations detected at that tested revision. The later runtime-role privilege migration is additionally covered by PR #7 CI run #125; do not infer a separate local downgrade/upgrade test for that later revision unless it is run explicitly.
5. **Environment cleanup:** the local test database URL and password environment variables were removed after the tests.

Important limits:

- The two prepared SQL scripts, `scripts/preflight/rg04_student_tenant_integrity_preflight.sql` and `scripts/preflight/pg18_security_acl_rls_preflight.sql`, have not yet been executed as complete scripts. The manual privilege/RLS inspection is not a substitute for either full script.
- The Student/Branch legacy integrity inventory remains outstanding.
- PR #7 is still Draft, open and unmerged. Its RLS policy restricts application access to BRANCH-scope audit/hold rows but does not yet enforce per-organization/per-branch tenant context across the application.
- No migration was run against `hudoorak_dev`; no production or institutional personal data was used.
- This evidence improves the audit/retention implementation sub-gate only. It does not close RG-04, approve the physical identity ERD, or close AUTH-OPEN decisions.

The RG-04 gate therefore remains **BLOCKED**, but its PostgreSQL evidence status is no longer “no disposable target available”: the PR #7 database-role/migration/integration checks have passed, while the dedicated Student and security catalog preflight scripts remain to be executed.


## 61. Preflight script source review — 2026-12-14

Both prepared PostgreSQL preflight scripts were reviewed directly from the current RG-04 proposal branch:

- `scripts/preflight/rg04_student_tenant_integrity_preflight.sql` (`72ccb3c0b2e9651548f6d06378ff20537da46d52`)
- `scripts/preflight/pg18_security_acl_rls_preflight.sql` (`ad8ebb12e75a8200a177a23355d29612a5883512`)

Source-review findings:

1. Both scripts set `ON_ERROR_STOP`, begin a REPEATABLE READ READ ONLY transaction, assert `transaction_read_only = on`, require PostgreSQL major version 18, identify the current database/login, and finish with ROLLBACK.
2. The Student preflight contains only SELECT/catalog inventory statements after the safety guard. It reports missing Organization references, branch assignment distribution, Student/Branch cross-organization mismatches, dangling Branch references, candidate duplicate keys/codes, existing constraints and indexes.
3. The security preflight contains only catalog reads after the safety guard. It inventories database ownership/ACL, role attributes, role memberships, schema/object ownership and ACLs, RLS flags/policies, default privileges, SECURITY DEFINER function settings/ACLs, role/database search_path and effective schema ACL entries including PUBLIC.
4. Neither script creates roles, grants privileges, changes schema/data, applies migrations or accesses biometric payloads.
5. The Student preflight assumes the expected public-schema objects (`alembic_version`, `students`, `organizations`, `branches`) exist. A missing expected object stops execution because ON_ERROR_STOP is enabled; that failure must be recorded rather than worked around by changing the script against a live database.
6. The security inventory's completeness is limited by the executing login's catalog visibility. Incomplete visibility must be reported; do not grant SUPERUSER/BYPASSRLS to make the script appear complete.

**Source review result: PASS for read-only structure and PostgreSQL 18 guards. Execution status: NOT RUN.** A source review does not prove the SQL executes successfully against the current database. The owner must run each script against the authorized disposable `hudoorak_migration_test` database and preserve its complete output. The production-like `hudoorak_dev` database and any live institutional database remain out of scope.

## 62. Executed PostgreSQL 18 preflight evidence and tenant-isolation review — 2026-12-15

This addendum supersedes the earlier “NOT RUN” execution statements in Sections 60–61 for the two named preflight scripts. The project owner executed both complete scripts against the disposable hudoorak_migration_test database on PostgreSQL 18.7. The separate hudoorak_dev database was not used.

### 62.1 Student / Organization / Branch integrity preflight

Script: scripts/preflight/rg04_student_tenant_integrity_preflight.sql

- Execution completed with psql exit code **0**.
- The script reported PostgreSQL 18.7, REPEATABLE READ isolation and transaction_read_only = on, then finished with ROLLBACK.
- The inspected database contains **zero Student rows**. Accordingly, the reported zero counts for students without an Organization, unassigned/branch-assigned Students, invalid Student/Branch Organization relationships, invalid/null candidate keys and duplicate candidate keys/codes are structurally useful but **vacuous for row-level data validation**.
- The catalog output showed the inspected Student constraints as validated, including the Student primary/unique constraints, Organization and Branch foreign keys, and Student status check. This confirms catalog presence/validation flags at that revision; it does not prove behavior against representative rows or every intended cross-tenant relationship.
- No student data was inserted, updated, deleted or exported.

**Result:** PASS for complete read-only script execution and schema/constraint inventory; NOT PROVEN for real-row integrity because the table is empty.

### 62.2 PostgreSQL security / ACL / RLS preflight

Script: scripts/preflight/pg18_security_acl_rls_preflight.sql

- Execution completed with psql exit code **0** in a REPEATABLE READ READ ONLY transaction; the script ended with ROLLBACK.
- The audit ran as PostgreSQL login postgres. Its audit_login_has_usage and audit_login_has_create columns therefore describe the privileged audit login, **not** hudoorak_app. In particular, audit_login_has_create = true must not be interpreted as application schema CREATE.
- Direct ACL output showed hudoorak_app had USAGE but no CREATE on the inspected public and audit schemas. PUBLIC had USAGE, not CREATE, on public.
- hudoorak_app, hudoorak_worker, hudoorak_migrator, hudoorak_owner, hudoorak_runtime and hudoorak_readonly were not SUPERUSER, CREATEDB, CREATEROLE, REPLICATION or BYPASSRLS. The postgres audit login is the expected privileged administrative account and must never be used by the application.
- Memberships matched the intended split: app/worker inherit the NOLOGIN runtime group; migrator can SET ROLE to owner without inheriting owner rights automatically.
- The inventory found **two RLS policies only**: audit.audit_events and public.retention_holds, both for hudoorak_app, with USING and WITH CHECK limited to scope_type = 'BRANCH'. RLS was enabled but not forced on these tables. The application role is not their owner and has no BYPASSRLS, so the app is subject to those policies; trusted owner/migration roles remain privileged.
- This BRANCH-only predicate excludes PLATFORM/ORGANIZATION rows for the app role. It does **not** filter a Branch row by the authenticated Organization, selected Branch, User or Membership. It is not organization/branch tenant isolation.
- The catalog showed no default-privilege rows, no SECURITY DEFINER functions and no role/database-specific search_path overrides at the inspected revision.
- The wider application data surface still includes tenant-bearing tables with application SELECT grants but without corresponding tenant RLS policies in this inventory. Their effective isolation is therefore not established by this database audit.

**Result:** PASS for read-only security catalog inventory and script execution. No database privileges, roles, policies, schema, tables or data were changed.

### 62.3 Correct interpretation and remaining tenant-isolation gate

The preflight results do not justify changing grants or policies now. The next engineering task is to design and test a server-established tenant context and table-by-table policy matrix before proposing any database change.

The current evidence establishes:
1. the application login is a restricted non-owner, non-BYPASSRLS role;
2. the application has no schema CREATE privilege in the inspected schemas;
3. the scoped audit/retention policies prevent the application role from writing/reading non-BRANCH scope rows under the tested boundary;
4. there is not yet evidence that Organization A cannot read or write Organization B, or that Branch A cannot read or write a sibling Branch.

The follow-up review in HUD-BE-04.18 Section 17 proposes the missing tenant-isolation test obligations. Those tests are proposals only; no TISO identifier is passed or credited. The Student preflight must be repeated with approved synthetic fixtures before claiming row-level integrity. The complete tenant-context/RLS suite must run as hudoorak_app, not as postgres or a table owner.

**No database permissions, RLS policies, migrations, runtime code or production data were changed. RG-04 remains BLOCKED — NOT PASSED.**


## 63. Synthetic tenant-isolation PostgreSQL probes — 2026-12-15

A separate Draft child PR #9 was created on top of PR #7: `feature/hudoorak-tenant-isolation-probes`. It adds an executable PostgreSQL probe suite and a dedicated test design note:

- `tests/test_tenant_isolation_postgres.py`
- `docs/security/HUD-DB-TISO-001-synthetic-tenant-isolation-probes-v0.1.md`

The test creates synthetic fixtures only: two Organizations, two Branches per Organization, one Student per Branch, and one branch-scoped audit event plus retention hold per Branch. Setup/cleanup use a disposable administrative connection; all visibility assertions use a direct `hudoorak_app` LOGIN connection, not `SET ROLE`. The suite restricts itself to local allowlisted test databases and requires Alembic head `20261214_perm01`.

Backend Attendance Tests push run #129 and pull-request run #130 completed successfully on code head `6e9d1203105dd80f198772035cc7065204594de5`: 102 tests, with 4 explicitly expected failures. The passing baseline confirms that the real app login can read all marked fixture rows without tenant context: 2 Organizations, 4 Branches, 4 Students, 4 audit events and 4 holds. The expected failures show that no-context default deny, Organization isolation, Branch/audit/hold isolation and Student/Branch same-Organization integrity are not yet satisfied.

This is diagnostic evidence of the current gap, not an isolation pass. The subsequent documentation-only PR #9 head is `07b2a1fe78baf1d6ea13f4cdeec0e94de427fa8d`; no runtime behavior changed. The user's local PostgreSQL database has not yet been run through this new suite.

No PostgreSQL grant, role, RLS policy, ORM model, migration, API or runtime behavior was changed. PR #9 remains Draft/open/unmerged and is based on PR #7. **RG-04 remains BLOCKED — NOT PASSED.**


## 64. Local execution of synthetic tenant-isolation probes — 2026-12-15

The user ran `tests/test_tenant_isolation_postgres.py` locally on PostgreSQL 18.7, database `hudoorak_migration_test`, with a direct `hudoorak_app` login and a separate administrative connection.

Observed output: 7 tests ran in 0.553 seconds; result `OK (expected failures=4)`; process exit code 0. The passing checks were the exposure baseline, actual non-privileged app login identity, and synthetic topology. The four expected failures remain no-context default deny, Organization boundary, Branch/audit/hold boundary, and Student/Branch same-Organization integrity.

This reproduces the CI diagnosis locally. Exit code 0 means the known gaps were correctly reported as expected failures; it does not mean tenant isolation passed. The user's `hudoorak_dev` database was not targeted. No local role, password, GRANT, REVOKE, RLS policy or migration was changed. The three test connection/allowlist environment variables were removed by the PowerShell `finally` block.

The test output did not independently report fixture deletion row counts; teardown is registered to run before disposing the administrative engine, but cleanup count is not separately evidenced. RG-04 remains BLOCKED.



## 65. Tenant Context and Membership Authorization design proposal

A new proposal, `HUD-BE-04.34-tenant-context-and-membership-authorization-design-v0.1.md`, defines the server-derived request context, one-selected-Membership rule, Membership revalidation, scope containment, independent permission evaluation, transaction-local PostgreSQL context, pool-safety requirements, RLS policy design contract and TCTX test obligations.

The proposal preserves existing constraints:
- one authenticated User and one selected, revalidated Membership per protected request;
- no implicit permission union across Memberships;
- Branch Membership is limited to its exact Branch;
- Organization Membership does not silently expand to all Branches;
- tenant/resource scope comes from persisted relationships, not browser claims;
- no production identity route, ORM, migration, GRANT or RLS change is authorized.

The design explicitly documents that custom PostgreSQL GUC values are not cryptographic credentials. GUC + RLS can defend against missing application filters, but not arbitrary SQL execution under a shared application credential. Security must approve the database threat boundary or require a stronger isolation mechanism.

This is an engineering proposal only. AUTH-OPEN-01/12/14/16, Membership lifecycle/overlap decisions, per-table access matrix and Security approval remain open. PR #9 local and CI probes continue to show four expected failures. **RG-04 and RG-07 remain BLOCKED.**



## 66. Tenant Context security review and executable test contracts — 2026-12-15

HUD-BE-04.35 reviewed the HUD-BE-04.34 design against the actual identity ports/fakes, OpenAPI membership selector, Membership design and Gate Attendance authorizer proposal. The review found ten findings:
- Critical: AuthorizationPort/FakeAuthorization are keyed by User and do not bind the selected Membership; the current FakeMembershipContext can allow a Branch Membership through a generic Organization-level target assertion.
- High: no SessionStorePort operation/version for atomic Membership selection; no narrow pre-tenant bootstrap read path; first-draft transaction order had a TOCTOU window; ResourceScope lacks explicit Platform kind; no transaction-context/UnitOfWork port contract; shared credential/custom GUC threat limitation requires Security acceptance.
- Medium/High: session-wide context changes across tabs need context-version/compare-and-set semantics.

HUD-BE-04.34 was updated to v0.2 with the review amendments. HUD-BE-04.36 defines 44 machine-readable Given/When/Then engineering test contracts. `tests/test_tenant_context_contract_catalog.py` validates the catalog structure and coverage; it does not execute production authorization or database isolation.

The required future sequence is: approve/close the interface contracts, run reference-model tests, implement one application use case, then API integration, and only later transaction/pool/RLS PostgreSQL tests. No production identity adapter, API schema, ORM, migration, GRANT/REVOKE, RLS policy or local database change was made.

RG-04 and RG-07 remain BLOCKED. PR #9's four expected failures remain open.



## 67. Test-only Tenant Context Contracts & Fakes — 2026-12-15

Implemented the first five HUD-BE-04.35 remediation items in framework-free identity contracts and deterministic test fakes:
1. AuthorizationPort now accepts AuthorizationSubject containing the authenticated User, current Session and exactly one active Membership. FakeAuthorization grants are keyed by Membership ID, preventing permission union across a User's other Memberships.
2. FakeMembershipContext.assert_scope requires exact scope equality; Branch-to-Organization and Organization-to-Branch implicit expansion are denied.
3. SessionDescriptor now has a non-negative context_version. SessionStorePort exposes compare_and_set_membership_context; the fake enforces owner scope, active Session, stale-version Conflict and exactly one version increment.
4. ScopeKind distinguishes PLATFORM, ORGANIZATION and BRANCH. ResourceScope validates identifier shape; PLATFORM must be explicit and cannot carry tenant IDs.
5. UnitOfWorkPort exposes bind_tenant_context(AuthorizationSubject). The fake requires an active UoW, prevents replacement/widening, and clears its context at exit.

Added HUD-BE-04.37. This is a contract/fake layer only: no runtime adapter, API route/schema, ORM, migration, SQL, GRANT, RLS or local database change. PostgreSQL same-connection semantics and connection-pool safety remain unproven.

The initial implementation commit exposed three legacy test calls still passing UserPrincipal to FakeAuthorization; these failed in CI and were replaced with Membership-bound test subjects. The subsequent workflow on the updated code passed; latest branch-head verification is tracked in PR #11. RG-04/RG-07 remain BLOCKED.



### HUD-BE-04.37 consistency refinement

The authorization subject is additionally bound to the Session's selected Membership ID and context version through `SessionPrincipal`. Construction fails if the subject's Membership differs from the Membership recorded on that Session. This closes the contract-level gap where a caller could otherwise pair an owned but unselected Membership with a valid Session. The latest CI run for this refinement is pending; earlier code-only commit 475c51bf7fdc31efb5ba26c9a1421af20d3c50e4 passed both push and PR workflows (47 identity foundation tests were reached only after the documentation-only head; see current PR checks for final latest-head evidence).
