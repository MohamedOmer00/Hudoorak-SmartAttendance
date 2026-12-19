# HUD-DB-06 — G2 Physical Design Review Report

**Version:** 0.1  
**Reviewed ref:** `feature/hud-db-g2-physical-erd`  
**Reviewed commit:** `5967765b288d85dbf545d67e81d06399413f840b`  
**Decision:** NOT APPROVED — BLOCKED pending schema reconciliation  
**Scope:** Documentation and source-model review only. No database connection or mutation.

## 1. Executive decision

The proposed physical model is a useful domain-level draft, but it is not yet safe to approve as the implementation baseline. The current source models demonstrate material incompatibilities with the proposal. In particular, existing primary keys are integers, existing table names are plural, the current Organization/Branch/Student models do not yet have the proposed User/Membership/Employee relationships, and biometric tables already exist but are not represented in the table catalogue.

Do not generate Alembic revisions or modify ORM models from HUD-DB-03 v0.1 until the blocking findings below are resolved.

## 2. Verified source evidence

The following files were read from `feature/hud-aca-005-integration-and-enrollment-domain`:

- `backend/database.py`: SQLAlchemy engine defaults to SQLite `attendance.db`; DATABASE_URL can override; one shared declarative Base and SessionLocal.
- `backend/models/organization.py`: table `organizations`, integer primary key, unique code, status; no timezone column in the current model.
- `backend/models/branch.py`: table `branches`, integer primary key, integer organization_id FK, branch code unique per organization.
- `backend/models/student.py`: table `students`, integer primary key, integer organization_id and nullable integer branch_id; branch FK references `branches.id` alone, not a composite organization-aware key; student_code unique per organization.
- `backend/models/biometric_consent.py`: table `biometric_consents`, integer primary key, student FK, purpose/action/policy/source/recorded_at.
- `backend/models/face_embedding.py`: table `face_embeddings`, integer primary key, student and consent FKs, embedding bytes, model metadata, active/normalization flags.
- `migrations/env.py`: Alembic metadata imports `backend.models`; migration script location is `migrations`.

This is source-code evidence, not a live PostgreSQL catalog inventory. No live database was accessed.

## 3. Blocking findings

| ID | Severity | Finding | Required resolution |
|---|---|---|---|
| G2-R01 | BLOCKER | HUD-DB-03 proposes UUID PKs, but current Organization, Branch, Student and biometric models use integer PKs. | Choose a safe additive migration strategy or explicitly retain integer IDs for MVP. No blanket UUID conversion. |
| G2-R02 | BLOCKER | HUD-DB-03 uses singular table names (`organization`, `branch`, `student`) while current models use plural names (`organizations`, `branches`, `students`). | Preserve current table names unless an approved rename migration plan proves necessary. |
| G2-R03 | BLOCKER | Current Student.branch_id references Branch.id without enforcing that Student.organization_id equals Branch.organization_id. The proposal describes composite ownership FKs but does not provide migration sequencing for existing rows. | Add organization-aware unique keys/FKs in an expand-and-validate plan; preflight existing mismatches before constraints. |
| G2-R04 | BLOCKER | Existing biometric consent and face embedding tables are missing from the physical catalogue and traceability matrix. | Add both tables, consent lifecycle, immediate template deletion on withdrawal, retention, access controls, and indexes to the physical model. |
| G2-R05 | BLOCKER | The model does not include the existing attendance table and full institution entry/exit, daily attendance, approved device/camera, and attendance audit lifecycle required by MVP. | Reconcile actual attendance model/migrations and add the complete attendance/device domain to the ERD. |
| G2-R06 | BLOCKER | Proposed User, Employee, Membership, RoleAssignment and IdentitySession are new domains with no current ORM models evidenced here. | Define additive identity migration and explicit mapping/linkage rules; do not silently replace existing Student identities. |
| G2-R07 | BLOCKER | The ERD is not a complete physical specification: some table rows omit FKs, nullability, delete actions, composite keys, and exact uniqueness; some references are described only as service checks. | Produce a complete data dictionary and constraint matrix for every table and relationship before DDL. |
| G2-R08 | BLOCKER | Effective-dated enrollment, membership and room-overlap rules are described but not fully enforceable yet; a partial unique active row does not prevent overlapping historical periods. | Specify PostgreSQL exclusion constraints or transaction-safe locking/trigger approach and tests. |
| G2-R09 | BLOCKER | RLS is described at a high level but the exact table inventory, tenant context mechanism, policies, role grants and bypass behavior are not designed table-by-table. | Provide policy matrix and app-role test plan; production approval remains separate under Gate B. |
| G2-R10 | BLOCKER | Existing Alembic revision graph and current database heads were not fully inspected in this review. | Inventory exact revision files, current head(s), dependencies, and SQLite/PostgreSQL compatibility before migration authoring. |

## 4. Confirmed MVP design choices to retain

- PostgreSQL 18.7 is the target runtime database; SQLite may remain for isolated tests only.
- Keep current `public` schema compatibility; no tenant-schema move.
- Retain existing integer PKs for existing MVP tables unless a compelling, separately approved migration proves otherwise. New-table PK strategy should be consistent with the chosen integration strategy and must not force a destructive rewrite.
- Preserve current table names and add columns/tables in an additive, reversible sequence.
- User account, Student, Employee and Membership remain separate concepts.
- Student and Employee may link to one User; no automatic merge by name or contact similarity.
- Organization is the tenant boundary; Branch is subordinate to Organization.
- Student home branch remains optional.
- AcademicGroup is not owned by AcademicTerm.
- StudentTermEnrollment is the authoritative term/group placement with retained history.
- Shared lecture remains one actual session and one attendance record per student/session.
- Institution entry/exit attendance and lecture attendance are distinct event domains.
- Biometric consent and face embeddings remain separate restricted records; withdrawal removes active templates immediately while retaining minimal consent audit.
- Outbox notification intent is committed with the domain transaction; provider delivery is asynchronous.

## 5. Required G2 correction package

Before approval, update HUD-DB-03/04/05 to include:

1. Existing-to-target table mapping, preserving current physical names and IDs.
2. Full current attendance, institution entry/exit, daily log, approved device/camera, and lecture attendance structures.
3. Biometric consent and face embedding tables with restrictive access and deletion lifecycle.
4. User/Employee/Membership/RoleAssignment/IdentitySession additive introduction and legacy Student linkage.
5. Exact PK/FK, composite tenant FK, UNIQUE, CHECK, partial index, delete/update action and nullability matrix.
6. Explicit PostgreSQL enforcement for non-overlapping effective periods and room/doctor/group schedule conflicts.
7. Table-by-table RLS inventory and policy matrix, including account-only denial and branch-scope semantics.
8. Alembic revision graph and existing data preflight requirements; no revision generation until this review is cleared.
9. Migration sequence: expand, backfill, validate, constrain, switch application reads/writes, and contract only in a separately approved later step.
10. Test matrix covering current data compatibility, cross-organization/branch FK rejection, concurrency, rollback, and SQLite-only test isolation.

## 6. Gate status

| Gate | Status |
|---|---|
| Domain decisions and logical model | BASELINE |
| Physical design completeness | BLOCKED |
| Existing schema compatibility | BLOCKED |
| Attendance/biometric reconciliation | BLOCKED |
| RLS policy design | BLOCKED |
| Alembic graph and migration preflight | BLOCKED |
| Physical DDL authorization | NOT GRANTED |
| Production Gate B | OPEN / BLOCKED |

## 7. Review conclusion

G2 is **not approved** at this revision. The correct next action is to revise the physical design using the verified existing schema as the compatibility baseline, then re-run the design review. This is a design correction, not a request for the project owner to manually perform code or database work.

No Alembic files, ORM models, database objects, records, roles, grants, RLS policies, or `main` branch content were changed during this review.
