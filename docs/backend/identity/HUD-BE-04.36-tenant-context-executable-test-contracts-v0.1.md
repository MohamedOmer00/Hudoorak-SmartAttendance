# HUD-BE-04.36 — Tenant Context Executable Test Contracts

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 / RG-07 |
| Version | 0.1 |
| Status | TEST CONTRACT BASELINE — FUNCTIONAL TESTS NOT YET EXECUTED |
| Branch | `feature/hudoorak-tenant-context-contract-review` |
| Design source | HUD-BE-04.34 (review amendments) and HUD-BE-04.35 |
| Machine-readable catalog | `tests/contracts/tenant_context_contracts.json` |
| Catalog validator | `tests/test_tenant_context_contract_catalog.py` |
| Explicit exclusions | No production implementation, database migration, GRANT/REVOKE or RLS policy |

## 1. Purpose and test philosophy

This document converts the reviewed Tenant Context and Membership Authorization design into testable, independently identifiable contracts. The machine-readable catalog is the canonical inventory for these engineering tests; it allows later unit, API, PostgreSQL, concurrency, browser and security suites to use the same IDs and expected outcomes.

The catalog validator is itself executable now. It checks the integrity and completeness of the test definitions. **It does not claim that the future functional security behavior has been implemented or tested.** Functional cases remain `SPECIFIED_NOT_EXECUTED` until a corresponding real runtime/adapter is under test.

The original PR #9 tenant probes remain diagnostic evidence: the current `hudoorak_app` can see marked cross-tenant fixtures without context, and four isolation assertions remain expected failures. No result in this catalog changes that status.

## 2. Normative invariants under test

| Contract | Invariant |
|---|---|
| TC-INV-01 | The request principal is derived from a validated server Session; client identity fields are never authority. |
| TC-INV-02 | One protected request is bound to exactly one selected Membership. |
| TC-INV-03 | The Membership belongs to the authenticated User and is revalidated against current persisted state. |
| TC-INV-04 | Scope is derived from persisted Membership/resource relationships and has an explicit scope kind. |
| TC-INV-05 | Branch scope is exact by default; no implicit parent Organization or sibling Branch access. |
| TC-INV-06 | Organization Membership does not implicitly expand to all Branches. |
| TC-INV-07 | Scope and action permission are independent checks. |
| TC-INV-08 | Grants are bound to the selected Membership; unselected Memberships never contribute. |
| TC-INV-09 | Unknown, Draft, unavailable or stale authorization fails closed. |
| TC-INV-10 | Membership/grant/resource revalidation and protected mutation follow one approved transaction/concurrency boundary. |
| TC-INV-11 | Database tenant context is transaction-local and uses the same connection as scoped queries. |
| TC-INV-12 | No tenant context survives commit, rollback, exception, savepoint or connection-pool reuse. |
| TC-INV-13 | Bootstrap membership resolution is narrow and cannot enumerate other users' memberships or tenant data. |
| TC-INV-14 | Audit and business state are atomic where the requirement demands same-transaction audit. |
| TC-INV-15 | Platform and device identities are distinct from human Organization/Branch Membership context. |
| TC-INV-16 | GUC + RLS does not claim resistance to arbitrary SQL executed under a shared application credential. |

## 3. Test layers and execution identities

| Layer | Purpose | Execution identity |
|---|---|---|
| Pure domain/reference-model unit | Scope kind, exact containment, membership-bound decision rules | Deterministic test-only objects; never a production adapter |
| Port/contract | Required methods, selected-Membership binding, fail-closed semantics | Contract test doubles explicitly injected |
| API integration | Session ownership, CSRF, membership selection, conflict and error mapping | Authenticated synthetic sessions through FastAPI |
| PostgreSQL integration | RLS, transaction-local context, constraints and data visibility | Direct `hudoorak_app` LOGIN; no `SET ROLE` impersonation |
| Fixture administration | Create and clean synthetic data | Separate local/CI disposable database administrator connection only |
| Concurrency | Context switch/revocation races, locking/version ordering and pool reuse | Multiple independent app connections plus admin orchestrator |
| Adversarial security | Spoofed claims, arbitrary GUC manipulation, privilege boundaries | Direct `hudoorak_app` login in disposable DB and controlled API attacker requests |
| Frontend E2E | Context switching, stale tabs, cache invalidation and forbidden UI state | Synthetic browser account; backend remains authoritative |
| Architecture/static | Repository calls require tenant transaction; no frontend DB access | Static checks and architecture tests |

Production credentials and real student/staff data are prohibited in all test layers.

## 4. Synthetic fixture topology

The PostgreSQL suite must create a unique run marker and at least:

- Organization A and Organization B.
- Branch A1 and A2 under Organization A.
- Branch B1 and B2 under Organization B.
- User U1 with Memberships MA-ORG, MA-A1 and MA-A2 (where coexistence is enabled for synthetic testing).
- User U2 with a Branch Membership under Organization B.
- User U3 with no Membership.
- User U4 with Membership in Organization A but no grant for the protected test action.
- Separate grant sets attached to each Membership, not merely to User.
- One synthetic target resource per Branch and one Organization-scoped metadata resource per Organization.
- Synthetic audit and retention rows for BRANCH, ORGANIZATION and PLATFORM scopes where those records are included in the approved schema.
- One test-only device principal/credential mapped to one registered Branch.

The fixture setup must validate same-Organization relationships and insert only synthetic rows. Cleanup must delete only rows carrying the unique run marker in dependency-safe order. The user-local `hudoorak_dev` database and all production databases are forbidden targets.

## 5. Executable contract inventory

The complete case list, preconditions, action, expected behavior, execution identity, layer and decision dependencies is maintained in `tests/contracts/tenant_context_contracts.json`.

The cases are grouped as follows:

### 5.1 Authentication and Membership binding
- TCTX-001..010: unauthenticated requests, missing membership, self-membership list, foreign membership selection, valid selection, concurrent/stale selection, ended/suspended Membership, malformed scope and cross-Organization Branch reference.

### 5.2 Scope and authorization
- TCTX-011..022: exact Branch access, sibling/foreign Branch denial, parent Organization metadata exception, Organization Membership restrictions, cross-Organization denial, no permission union, Membership-bound grants, display-only role labels, Draft/unknown permission, client spoofing and non-enumerating resource lookup.

### 5.3 Bootstrap, Session and revocation
- TCTX-023..027: narrow bootstrap access, every-request revalidation, revoked Session, Membership revocation race and permission/grant revocation race.

### 5.4 Transaction, RLS and connection pool
- TCTX-028..036: same-connection transaction context, direct no-context app login, pool reset, rollback reset, savepoint isolation, mandatory scoped UnitOfWork, audit atomicity, cross-tenant FK rejection and shared-credential GUC threat demonstration.

### 5.5 Special principals and user experience
- TCTX-037..044: platform scope separation, device principal separation, Gate Attendance branch authorization, context-version UI cache invalidation, safe context-switch audit, resource-read/write transaction consistency, MFA-before-transaction/revalidation-after-MFA, and parallel cross-tenant pool reuse.

## 6. Pass/fail semantics

- A functional case passes only when the expected behavior is observed from the correct runtime component and execution identity.
- A denial test must also prove **no forbidden side effect**: no business mutation, audit append, outbox event, notification, or tenant data leak as applicable.
- A database isolation test executed as `postgres`, table owner or `SET ROLE hudoorak_app` does not satisfy the direct-app-login requirement.
- A passing baseline exposure probe is evidence of a gap, not a passing security control.
- An expected failure is not a pass. Required isolation cases must reach ordinary PASS before RG-04/RG-07 can close.
- TCTX-036 is a deliberate threat-limit demonstration. If the shared app login can change GUCs and expose rows, that outcome must be recorded as a limitation requiring explicit Security acceptance or a stronger isolation design. It must never be transformed into a misleading “RLS passed” result.
- All PostgreSQL tests must run on the exact migration head in an allowlisted disposable database and include schema/migration parity.
- Cleanup status and fixture row counts must be reported separately; a successful unittest exit code alone is insufficient evidence that setup/cleanup left no marked rows.

## 7. Current execution status

| Artifact / test family | Status |
|---|---|
| PR #9 synthetic tenant diagnostic | Executed locally and in CI; broad visibility reproduced; four expected failures |
| Existing RG-02 identity fake tests | Previously executed for their original scope; they do not prove Membership-bound authorization or PostgreSQL isolation |
| Machine-readable TCTX catalog | Added in this branch |
| Catalog integrity validator | Added in this branch; execution evidence pending CI |
| TCTX functional tests | Specified, not executed |
| FastAPI/session/authorization integration | Not implemented; blocked by AUTH-OPEN-01/12/14/16 |
| Tenant transaction/RLS integration | Not implemented; blocked by reviewed context/bootstrap/DB threat contracts |
| Full TISO suite | Not complete; PR #9 covers only an initial diagnostic subset |

## 8. Exit criteria before production code

Before implementing an identity/tenant adapter:
1. Review and accept F-CTX-01..10 or explicitly assign each remaining point to the owning authority.
2. Approve Membership lifecycle and coexistence rules.
3. Approve Session context persistence, version/CAS and revocation behavior.
4. Approve a Membership-bound AuthorizationPort contract and permission catalogue.
5. Define the bootstrap read path and the transaction-context/UnitOfWork contract.
6. Resolve the shared DB credential/GUC threat boundary.
7. Run the catalog integrity validator in CI.
8. Convert the pure reference-model cases into semantic tests, then implement one application use case at a time.
9. Do not wire production routes or change RLS/GRANT until the required PostgreSQL, concurrency, pool-reuse and direct-app-login cases are implemented and green.

**Current conclusion: test contract baseline prepared; functional tenant isolation remains unproven. RG-04 and RG-07 remain BLOCKED.**


## 9. Catalog validator CI evidence — 2026-12-15

Identity Contract and Foundation workflow run #42 completed successfully on the commit containing the catalog and validator:
- 38 existing identity foundation tests passed;
- all 8 new catalog integrity tests passed;
- OpenAPI project invariant checks and OpenAPI 3.1 validation passed.

Only the catalog definition and its structural integrity were executed. The 44 functional tenant-context contracts remain `SPECIFIED_NOT_EXECUTED`; the PostgreSQL, API, concurrency, GUC-threat and frontend behavior has not been validated by this run.


The current branch head `9eb180056bf535284085084157d20e913dd34e39` passed Identity Contract and Foundation workflow run #46. The workflow executed 38 existing identity foundation tests and all 8 catalog-integrity tests successfully. Functional TCTX-001..044 remain specification-only and were not executed.
