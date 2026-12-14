# HUD-BE-04.9 — RG-04 Domain Model Proposal Engineering Review

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 |
| Version | 0.1 |
| Status | ENGINEERING REVIEW COMPLETE — OWNER / INSTITUTION DECISIONS REQUIRED |
| Parent proposal | HUD-BE-04.8 |
| Review date | 2026-12-14 |
| Branch | `feature/hudoorak-identity-domain-model-proposal` |

## 1. Review purpose and verdict

This review independently checks the logical model and decision proposals in HUD-BE-04.8 against the current Gate Attendance SQLAlchemy model shape, the accepted identity/security boundaries, and the component-scoped readiness rules.

**Verdict: ACCEPT THE DOMAIN SEPARATION DIRECTION FOR FURTHER DESIGN, BUT DO NOT APPROVE THE PHYSICAL MODEL OR CLOSE RG-04.** The separation of global User, UserContact, Membership, Student, Employee, StudentIdentityLink and admission-source records is coherent. The remaining issues below must be resolved before a physical ERD, database constraints or migrations are approved.

This review does not close AUTH-OPEN-07/10/11/13, approve a new API, grant authorization, authorize real-data access, or change runtime behavior.

## 2. Verified legacy model facts

The reviewed source files on the inherited Gate Attendance feature branch confirm:

- `backend/models/student.py`: Student uses an integer primary key; `organization_id` references Organization; `branch_id` is nullable and has a direct FK to Branch; `student_code` is unique within Organization; `status` is constrained to active/inactive/graduated/suspended.
- `backend/models/branch.py`: Branch uses an integer primary key, an Organization FK, organization-scoped code uniqueness, and a candidate key on `(organization_id, id)`.
- The Student model does not contain a User foreign key or an identity-link association.
- The reviewed branch does not contain an Employee ORM model.

The existing Student-to-Branch relationship does not itself enforce that the Branch belongs to the same Organization as the Student. HUD-BE-04.8 correctly flags this as a separate data-integrity review. Do not add a composite constraint until existing records have been inspected and a safe cleanup/backfill plan exists.

## 3. Findings requiring correction or explicit decision

### F-01 — Verified-contact uniqueness must not depend on User being active

**Severity: HIGH — AUTH-OPEN-07 / account recovery and contact ownership.**

The initial HUD-BE-04.8 wording used “active Users” in its uniqueness-domain sentence while the following rule described verified, non-retired contacts. That ambiguity has been corrected in the proposal on 2026-12-14.

**Recommendation:** A verified, non-retired canonical contact is reserved to exactly one User globally, regardless of whether that User is active, suspended, locked, or otherwise unable to sign in. User account state must not silently release contact ownership. Release/reassignment is permitted only through a separate, verified, audited contact-release/recovery process. The unique index should therefore key on contact channel + canonical value for verified, non-retired contacts, without filtering on User account status.

This prevents a disabled account's phone/email from being claimed by another account and then being mistaken for the original identity during recovery. The wording correction removes the internal contradiction but does not approve the ownership-release policy or close AUTH-OPEN-07.

### F-02 — Employee state and Membership authorization need a consistent termination invariant

**Severity: HIGH — AUTH-OPEN-11 / AUTH-OPEN-12 / session and revocation dependencies.**

HUD-BE-04.8 correctly says Membership controls access and Employee is not itself a permission. However, it does not specify what must happen when an Employee becomes suspended or ended while one or more staff Memberships and role assignments remain active.

**Recommendation for the pilot design:** Employee state must not grant access. For staff-scoped capabilities, an Employee record that is suspended or ended must never coexist with effective staff authorization. The institution must choose and approve one enforceable policy:
1. employee-state transition atomically suspends the relevant staff Membership(s) and initiates the approved session-revocation flow; or
2. the trusted AuthorizationPort checks the current Employee state as an explicit prerequisite, with a defined revocation and cache-consistency guarantee.

Do not implement either path until the institution's employment authority and AUTH-OPEN-12 authorization policy are approved. Employee termination must not delete the User or historical records.

### F-03 — UserContact normalization and uniqueness rules need one canonical policy

**Severity: HIGH — AUTH-OPEN-07.**

The proposed E.164 phone direction is suitable, provided national-format input always has an explicit selected region. The server must not infer the country from IP, device locale, or server location. For the Sudan pilot, the UI may preselect Sudan as an editable convenience only if product approval confirms it; the canonicalization service must still receive an explicit region.

For email, record one explicit Hudoorak product rule before creating indexes:
- trim surrounding whitespace;
- normalize Unicode consistently;
- canonicalize the domain using IDNA and lowercase it;
- do not remove plus-tags, dots, or provider-specific aliases;
- choose whether the Hudoorak login identifier treats the entire address as case-insensitive.

**Recommendation:** Treat email account identifiers as case-insensitive for Hudoorak login and uniqueness, while preserving the originally entered display address for delivery and display. This is a Hudoorak identity rule, not a claim that every mail provider treats local parts identically. Confirm that the selected delivery provider accepts the canonical/display behavior before production email integration.

### F-04 — Student/User link cardinality is a policy assumption, not yet a verified institutional fact

**Severity: MEDIUM — AUTH-OPEN-10 / student data ownership.**

HUD-BE-04.8 proposes one current Student link per Student and one Student record per User per Organization. This is a safe duplicate-prevention baseline, but the institution must confirm that the authoritative academic source maintains exactly one canonical Student record per person per institution, including second-degree, re-admission, transfer and program-change cases.

**Recommendation:** Retain the one-current-link-per-Student invariant. Treat one-Student-per-User-per-Organization as the pilot target only after the registrar confirms the canonical student-record model. Multiple applications, admission attempts, or source records must not automatically become multiple Student identities or cause account merging.

### F-05 — Membership scope overlap and uniqueness are not defined

**Severity: MEDIUM — tenant integrity / future AUTH-OPEN-12.**

The logical model allows organization-wide and branch-scoped Memberships but does not define whether the same User may hold both at once, how overlapping roles combine, or how duplicate active Memberships are prevented.

**Recommendation:** Before physical ERD approval, define:
- whether an organization-wide Membership supersedes branch Memberships or may coexist with them;
- whether one User may have multiple branch Memberships in the same Organization;
- the uniqueness rule for current Memberships at each scope;
- whether authorization combines permissions across memberships or requires explicit context selection.

Until then, keep Membership scope semantics at the logical level and do not invent a unique index or permission-union rule.

### F-06 — Make the UUID storage/API boundary explicit in the physical design

**Severity: MEDIUM — AUTH-OPEN-13.**

UUIDv4 is a reasonable recommendation for new identity-owned entities, while preserving existing Organization/Branch/Student integer keys. The later physical design should use PostgreSQL's native UUID type for identity-owned primary keys, not an arbitrary VARCHAR representation, and publish canonical UUID strings through the API where the resource contract permits.

Legacy integer keys remain internal persistence references. Any public opaque reference for existing Organization, Branch or Student resources requires its own additive migration and explicit API compatibility review. UUIDs are not secrets and do not replace authorization or tenant checks.

### F-07 — Keep unresolved authorization entities explicitly out of the approved physical scope

**Severity: MEDIUM — AUTH-OPEN-12.**

The HUD-BE-04.8 Mermaid view includes RoleAssignment even though role/permission mapping remains Draft and non-operational. It may remain as a contextual placeholder only. Do not create its ORM table, permission catalogue, role grants, or authorization semantics under RG-04. Those belong to the separately gated RBAC work.

## 4. Recommended decision baseline for owner review

| Decision | Engineering recommendation | Authority needed | Current state |
|---|---|---|---|
| Phone canonicalization | E.164; explicit selected region for national input; preserve display value | Product/security owner | Proposed |
| Email matching | Case-insensitive Hudoorak login/uniqueness; preserve display value; no provider alias collapsing | Product owner | Proposed |
| Verified contact ownership | Globally unique across all Users while verified and non-retired, independent of User status | Product/security owner | Proposal wording corrected; owner approval pending |
| New identity IDs | UUIDv4/native PostgreSQL UUID; preserve legacy integer PKs | Product/backend/database owner | Proposed |
| Employee minimum | Institution-scoped record; no HR-sensitive attributes; invitation-first for pilot | Product + institution HR/registrar | Proposed |
| Employee termination/access | Ended/suspended Employee cannot retain effective staff authorization | Institution + security/RBAC owner | Open |
| Student link cardinality | One current link per Student; one Student per User per institution only after registrar confirmation | Institution registrar | Open |
| Membership scope overlap | Explicit overlap, uniqueness and permission-combination policy | Product/security/RBAC owner | Open |
| Admission source authority and eligibility | Per-source/per-field policy, eligible-status allowlists, trusted proof and supervised collision review | Institution registrar/data owner | Open |

## 5. Institutional facts that engineering must not invent

The following remain institution-owned and must be supplied before AUTH-OPEN-10 and AUTH-OPEN-11 can close:

### Admission and student identity
1. Academic-system vendor, protocol/API and permitted access method.
2. Authoritative source for each field when CSV/XLSX and the academic system disagree.
3. Exact eligible admission/registration statuses and their mapping.
4. Stable source identity key and trusted ownership evidence available in each source.
5. Registrar role authorized to resolve ambiguous/colliding claims.
6. Correction, withdrawal, transfer, stale-record and re-admission policy.
7. Permitted source-field set and retention period.

### Employee identity
1. Institution authority that confirms an employee's identity and may change employment state.
2. Whether employee_reference is needed; if so, its uniqueness scope and format owner.
3. Employment state transitions, termination, rehire and historical-retention policy.
4. Explicit confirmation that HR integration is outside the pilot (recommended) or the exact approved integration scope.

No admission-system vendor, employee-reference policy, reviewer authority, or registrar/HR permission is inferred from the Figma labels or sample data.

## 6. Required physical ERD package after decisions

Only after the owner and required institution authorities accept the decision baseline should the next artifact be a physical PostgreSQL ERD and constraint catalogue. It must include:

- native UUID primary keys for new identity-owned tables and explicit legacy INTEGER references;
- User and UserContact lifecycle/uniqueness/primary-contact constraints;
- Membership organization/branch composite foreign keys and approved overlap/uniqueness rules;
- Employee-to-User/Organization ownership and approved employment-state/access invariant;
- StudentIdentityLink composite tenant FKs and partial uniqueness for current links;
- AdmissionSource and AdmissionSourceRecord composite tenant FKs, stable source key and configuration-version provenance;
- append-only audit evidence and same-transaction audit atomicity;
- restrictive deletion/retention/hold behavior, including contact retirement and identity-link history;
- nullable legacy branch-data assessment, backfill and rollback plan;
- migration ordering and compatibility with the existing Gate Attendance tables/API;
- disposable PostgreSQL integration tests for FK isolation, unique races, partial-index behavior, transactional audit rollback and migration upgrade/downgrade safety.

**Do not create SQLAlchemy models or Alembic migrations as part of this design-only review.**

## 7. Traceability and gate impact

| Gate / decision | Review impact |
|---|---|
| AUTH-OPEN-07 | Remains OPEN until F-01 and F-03 are accepted and contact ownership/collision tests are linked |
| AUTH-OPEN-10 | Remains OPEN/CRITICAL until registrar facts in Section 5 are approved and reviewer/admission workflow authority is available |
| AUTH-OPEN-11 | Remains OPEN until Employee authority, reference need, lifecycle and termination/access invariant are approved |
| AUTH-OPEN-13 | Remains OPEN until UUID/native type, legacy mapping and public-reference strategy are accepted |
| RG-04 | BLOCKED — logical proposal and engineering review exist; owner/institution decisions and physical ERD are still outstanding |
| RG-03 | Remains PARTIAL independently; this review does not close Figma responsive/LTR/accessibility or reviewer/membership workflow gaps |

No accepted OpenAPI operation, canonical REQ/IF ID, permission key, ORM model, migration, database row or runtime behavior is changed by this review.

## 8. Verification record

- Reviewed the HUD-BE-04.8 proposal on the PR #6 head.
- Cross-checked Student and Branch facts against `backend/models/student.py` and `backend/models/branch.py` on the inherited Gate Attendance feature branch.
- Reviewed the accepted security-decision and readiness boundaries.
- Documentation review only. No executable tests were run or required for this document-only change.
- No local SQLite database, production database, migration or Figma file was accessed or changed.

## 9. Review conclusion

**ENGINEERING REVIEW COMPLETE — OWNER / INSTITUTION DECISIONS REQUIRED.**

HUD-BE-04.8 may remain in PR #6 as a logical model proposal, subject to the findings in F-01 through F-07. RG-04 must remain BLOCKED until the decisions and physical data-integrity design are reviewed. No merge, schema creation, migration, identity runtime implementation or real-data processing is authorized by this review.


## 10. Owner decision and precision corrections — 2026-12-14

The owner accepted the bounded recommendations for AUTH-OPEN-07 and AUTH-OPEN-13:
- E.164 phone canonicalization with explicit region selection for national-format entry;
- case-insensitive Hudoorak email login/uniqueness while preserving display form and not collapsing plus-tags/dots/provider aliases;
- global uniqueness/ownership of verified non-retired contacts independent of User account state;
- UUIDv4/native PostgreSQL UUID for new identity-owned primary keys;
- preservation of existing Organization/Branch/Student INTEGER primary keys.

The acceptance does not close AUTH-OPEN-07 or AUTH-OPEN-13 in full. Contact ownership proof/release and collision recovery remain open; legacy public-reference mapping remains open.

**Precision correction:** the inspected Organization, Branch and Student models/migrations use SQLAlchemy/Persisted PostgreSQL INTEGER primary keys, not BIGINT. Any former “BIGINT” wording in the proposal/review was inaccurate and is corrected to INTEGER. No key conversion is proposed.

F-01 is now reflected in the corrected proposal text; F-03 is accepted as the Hudoorak email policy; F-06 is accepted with native PostgreSQL UUID for new identity-owned keys. F-02, F-04, F-05 and F-07 remain open as recorded.
