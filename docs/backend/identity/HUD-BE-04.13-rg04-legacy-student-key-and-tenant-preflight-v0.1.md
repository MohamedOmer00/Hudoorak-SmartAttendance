# HUD-BE-04.13 — RG-04 Legacy Student Key and Tenant Preflight

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 |
| Version | 0.1 |
| Status | READ-ONLY PREFLIGHT PLAN AND SCRIPT ADDED — NOT EXECUTED |
| Branch | `feature/hudoorak-identity-domain-model-proposal` |
| Related physical design | HUD-BE-04.10 |
| Existing schema dependency | Gate Attendance PostgreSQL branch |
| Database safety | Disposable PostgreSQL for rehearsal; never local SQLite or live institutional data |

## 1. Purpose

The identity physical design proposes a composite foreign key from `identity.student_identity_links(organization_id, student_id)` to the existing `students(organization_id, id)` pair.

The existing Student table has:
- `id INTEGER PRIMARY KEY`;
- `organization_id INTEGER NOT NULL`;
- `branch_id INTEGER NULL`;
- a direct FK from `branch_id` to `branches.id`;
- a unique constraint on `(organization_id, branch_id, id)`;
- no current identity User link.

A composite FK to `(organization_id, id)` requires an explicit unique candidate key on exactly those columns. This proposal adds no change to the existing Student values or primary keys.

A separate integrity issue exists: the current direct `branch_id → branches.id` FK proves that the Branch exists, but by itself does not prove that the Branch belongs to the same Organization as the Student. The existing schema does not authorize an automatic repair of mismatched rows.

## 2. What is and is not being validated

| Condition | Interpretation | Proposed action |
|---|---|---|
| `branch_id IS NULL` | Allowed by the current Student schema; student is not branch-assigned | Report only. Do not auto-assign a branch. It does not prevent an institution-scoped StudentIdentityLink |
| `branch_id` references a Branch whose `organization_id` differs | Cross-organization data inconsistency | Block any migration that adds/enforces the relevant composite branch-scope FK until institution data owner approves correction |
| `branch_id` does not resolve to a Branch | Existing FK/data integrity issue; may indicate unvalidated/imported data | Block and investigate; no row deletion or silent NULL update |
| `organization_id` does not resolve to Organization | Existing tenant integrity issue | Block |
| Duplicate `(organization_id, id)` | Should be impossible because `id` is already a global primary key, but verify before adding the composite candidate key | Block if observed; investigate corruption |
| Duplicate `(organization_id, student_code)` | Existing unique constraint should prevent it | Verify; do not rename student codes automatically |
| Student has no branch | Does not mean Student is not in the institution | Preserve as-is; Gate Attendance branch operations remain unavailable for an unassigned branch |

Do not confuse the Student identity-link FK with the optional branch relationship. StudentIdentityLink needs to prove that the Student belongs to an Organization; it does not need to force every Student to have a Branch.

## 3. Read-only PostgreSQL preflight queries

Run these queries only against a disposable PostgreSQL database restored from an authorized, anonymized/synthetic fixture or a controlled snapshot after explicit data-access approval. Start a fresh database session and issue the following read-only transaction guard before any query. Do not connect them to the local SQLite prototype.

```sql
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SHOW transaction_read_only;
```

Expected: `on`. Stop if the result is not `on`. Run all preflight SELECTs in this same transaction so the evidence is collected from one consistent snapshot. Finish with `ROLLBACK;` (no writes are expected in this transaction).

### 3.1 Database and migration identity

```sql
SELECT current_database() AS database_name,
       current_user AS database_role,
       current_setting('server_version') AS postgres_version;

SELECT version_num
FROM alembic_version;
```

Expected: the database is the intended disposable PostgreSQL environment, not SQLite and not a live institutional database. The migration revision is recorded alongside the results; do not assume it.

### 3.2 Student/Organization ownership

```sql
SELECT COUNT(*) AS students_without_organization
FROM public.students s
LEFT JOIN public.organizations o ON o.id = s.organization_id
WHERE o.id IS NULL;
```

Expected: zero. A non-zero result blocks the identity FK design and requires a separately approved data-correction plan.

### 3.3 Student branch assignment distribution

```sql
SELECT
    COUNT(*) AS total_students,
    COUNT(*) FILTER (WHERE branch_id IS NULL) AS unassigned_branch_students,
    COUNT(*) FILTER (WHERE branch_id IS NOT NULL) AS branch_assigned_students
FROM public.students;
```

Expected: report only. There is no requirement that unassigned_branch_students equal zero. Do not infer a student's Branch from attendance history or user-submitted data.

### 3.4 Student/Branch cross-organization mismatch

```sql
SELECT
    s.id AS student_id,
    s.organization_id AS student_organization_id,
    s.branch_id,
    b.organization_id AS branch_organization_id
FROM public.students s
JOIN public.branches b ON b.id = s.branch_id
WHERE s.organization_id <> b.organization_id
ORDER BY s.organization_id, s.id;
```

Expected: zero rows. Any result blocks a stricter Student→Branch composite constraint and any operation that assumes the Student/Branch pair is tenant-consistent.

### 3.5 Student branch references that do not resolve

```sql
SELECT
    s.id AS student_id,
    s.organization_id,
    s.branch_id
FROM public.students s
LEFT JOIN public.branches b ON b.id = s.branch_id
WHERE s.branch_id IS NOT NULL
  AND b.id IS NULL
ORDER BY s.organization_id, s.id;
```

Expected: zero rows. Although the current FK should enforce this, the check provides explicit evidence and detects unvalidated/legacy anomalies.

### 3.6 Candidate-key preflight

```sql
SELECT organization_id, id, COUNT(*) AS row_count
FROM public.students
GROUP BY organization_id, id
HAVING COUNT(*) > 1;
```

Expected: zero rows. Since `students.id` is already a primary key, duplicates should be impossible unless the inspected schema/data differs from the reviewed branch.

### 3.7 Existing student-code uniqueness check

```sql
SELECT organization_id, student_code, COUNT(*) AS row_count
FROM public.students
WHERE student_code IS NOT NULL
GROUP BY organization_id, student_code
HAVING COUNT(*) > 1;
```

Expected: zero rows. NULL student_code values are excluded because PostgreSQL UNIQUE constraints normally allow multiple NULL values unless NULLS NOT DISTINCT is explicitly configured. No student_code repair or account merge may be performed automatically.

### 3.8 Existing constraint inventory

```sql
SELECT
    conname,
    contype,
    convalidated,
    pg_get_constraintdef(oid) AS definition
FROM pg_constraint
WHERE conrelid = 'public.students'::regclass
ORDER BY contype, conname;
```

Expected: output proves the exact constraint names and validation state on the tested database. Do not use the branch document as a substitute for the target database's actual catalog.

### 3.9 Existing index inventory

```sql
SELECT
    indexname,
    indexdef
FROM pg_indexes
WHERE schemaname = 'public'
  AND tablename = 'students'
ORDER BY indexname;
```

Expected: record whether any equivalent `(organization_id, id)` unique index already exists. Do not create a duplicate index unnecessarily.

## 4. Candidate additive key

After the read-only preflight passes and the database catalog confirms the candidate key is absent, the physical design may add:

```sql
ALTER TABLE public.students
ADD CONSTRAINT uq_students_org_id
UNIQUE (organization_id, id);
```

This candidate key:
- does not change `students.id`;
- does not change `organization_id` or `branch_id` values;
- does not assign branches;
- does not create a User or StudentIdentityLink;
- supports a future composite FK from the identity-owned association.

It remains a migration proposal until RG-04 and the physical ERD are approved. The exact locking/online index strategy must be selected for the actual pilot database size and maintenance window; do not assume that adding the constraint is operationally free.

## 5. Proposed StudentIdentityLink reference

Only after acceptance, the identity table may use:

```sql
FOREIGN KEY (organization_id, student_id)
REFERENCES public.students (organization_id, id)
ON DELETE RESTRICT
```

The link itself stores:
- `organization_id INTEGER NOT NULL`;
- `student_id INTEGER NOT NULL`;
- `user_id UUID NOT NULL`.

This makes the Student link tenant-consistent. It does not require `branch_id` to be non-null and does not modify existing Gate Attendance rules.

If a future requirement also demands strict tenant consistency between Student and Branch, that requires a separate migration and explicit treatment of the current `ON DELETE SET NULL` branch behavior. Do not silently replace it with RESTRICT or null the Student organization.

## 6. Data-correction policy for mismatch results

If the cross-organization mismatch query returns rows:

1. Stop the migration plan; do not add a constraint that would fail partway through.
2. Preserve the query output as a protected, access-controlled data-quality report; do not include full names or contact data unless strictly necessary.
3. Have the institution's registrar/data owner confirm the authoritative Organization and Branch for each affected Student.
4. Record a reviewed correction plan and before/after counts.
5. Apply corrections only in a separate approved data migration with backup, rollback/forward-recovery plan, audit evidence and synthetic test coverage.
6. Re-run every preflight query and compare counts before allowing the identity-link migration.

Engineering must not guess from student_code, display name, attendance history or current user context.

## 7. Acceptance evidence and test obligations

| Evidence / test | Required result |
|---|---|
| Database identity / Alembic revision | Captured for the exact disposable PG database |
| Missing Organization rows | Zero |
| Student/Branch organization mismatch | Zero, or separately corrected and re-verified |
| Dangling Branch references | Zero |
| Duplicate `(organization_id, id)` | Zero |
| Duplicate `(organization_id, student_code)` | Zero |
| NULL branch distribution | Reported; no automatic repair |
| Candidate-key catalog inspection | Exact constraint/index inventory recorded |
| Additive-key migration | Passes on disposable PostgreSQL 18.x |
| Cross-tenant StudentIdentityLink test | DB rejects Student link with wrong Organization |
| NULL-branch StudentIdentityLink test | Institution-scoped link may be valid if other identity and admission rules pass |
| Upgrade/downgrade behavior | No legacy PK rewrite or data loss; rollback policy reviewed |

No query in this document has been run. No live or local database has been accessed by this task.

## 8. Gate and traceability impact

This preflight supports:
- AUTH-OPEN-13 legacy compatibility and physical key design;
- AUTH-OPEN-10 student/admission identity-link safety;
- ERD-C02 and ERD-T08/T18/T20 in HUD-BE-04.10;
- Gate Attendance tenant-integrity constraints already present on its feature branch.

It does not authorize student linking, admission imports, User account creation, a Student ORM change, or any migration. Existing SQLite remains untouched.

**RG-04 remains BLOCKED — the preflight plan is ready, but target-database evidence has not been collected and institutional decisions remain open.**

## 9. Review conclusion

**READ-ONLY LEGACY STUDENT PREFLIGHT PLAN COMPLETE — NOT EXECUTED.**

This document gives the exact SQL and decision rules needed to collect evidence safely before any additive Student candidate key or identity-link FK is considered. No database operation has been performed.


## 10. Read-only execution precision correction — 2026-12-14

The preflight query set now:
- starts with an explicit PostgreSQL `REPEATABLE READ READ ONLY` transaction guard and requires `transaction_read_only = on`;
- uses explicit `public` schema qualification for the legacy Organization/Branch/Student tables and catalog inspection;
- ends with `ROLLBACK` because no writes are expected.

This avoids dependence on a customized `search_path` and makes the read-only execution boundary explicit. The queries remain unexecuted and must only be run against the authorized disposable PostgreSQL target.


## 11. Executable read-only preflight script added — 2026-12-14

Added:

- `scripts/preflight/rg04_student_tenant_integrity_preflight.sql`

The script implements the read-only checks in this document and adds explicit fail-fast guards:
- requires PostgreSQL 18.x;
- starts a REPEATABLE READ READ ONLY transaction;
- verifies transaction_read_only is on;
- enables psql stop-on-error behavior;
- uses public-qualified legacy tables and catalog queries;
- ends with ROLLBACK and performs no data correction or DDL.

Run it only against an authorized disposable PostgreSQL 18.x database restored from synthetic or anonymized data, using psql:

```powershell
psql -X -v ON_ERROR_STOP=1 -d "REPLACE_WITH_DISPOSABLE_DB" -f "scripts/preflight/rg04_student_tenant_integrity_preflight.sql"
```

Replace the placeholder only with the approved disposable database connection target. Do not place passwords in the command line or commit connection secrets. This script has **not** been executed; the preflight evidence, schema review and all follow-up database tests remain outstanding. It must never be run against the local SQLite prototype or a live institutional database.
