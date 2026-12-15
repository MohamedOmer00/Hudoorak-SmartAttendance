-- Hudoorak RG-04: legacy Student/Tenant integrity preflight
-- SAFETY: run only against an authorized disposable PostgreSQL 18.x database
-- restored from synthetic or anonymized data. Never run against SQLite or
-- a live institutional database.
--
-- Execution from the repository root: psql -X -v ON_ERROR_STOP=1 -d "REPLACE_WITH_DISPOSABLE_DB" -f "scripts/preflight/rg04_student_tenant_integrity_preflight.sql"
-- This script performs SELECTs only and explicitly rolls back its read-only
-- repeatable-read transaction. It does not repair data or apply a migration.

\set ON_ERROR_STOP on
\echo 'Hudoorak RG-04 read-only Student/Tenant preflight starting'

BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;

DO $rg04_guard$
DECLARE
    v_major_version integer;
BEGIN
    IF current_setting('transaction_read_only') <> 'on' THEN
        RAISE EXCEPTION
            'RG-04 preflight stopped: transaction_read_only is not on';
    END IF;

    v_major_version := current_setting('server_version_num')::integer / 10000;
    IF v_major_version <> 18 THEN
        RAISE EXCEPTION
            'RG-04 preflight requires PostgreSQL 18.x; detected major version %',
            v_major_version;
    END IF;
END
$rg04_guard$;

-- 0. Safety and environment identity. Expected transaction_read_only = on.
SHOW transaction_read_only;

SELECT
    current_database() AS database_name,
    current_user AS database_role,
    current_setting('server_version') AS postgres_version,
    current_setting('transaction_isolation') AS transaction_isolation,
    current_setting('transaction_read_only') AS transaction_read_only;

-- 1. Record the exact Alembic revision present on this disposable database.
SELECT version_num
FROM public.alembic_version;

-- 2. Students whose Organization row is missing. Expected: zero.
SELECT COUNT(*) AS students_without_organization
FROM public.students AS s
LEFT JOIN public.organizations AS o
    ON o.id = s.organization_id
WHERE o.id IS NULL;

-- 3. Branch assignment distribution. Report only; NULL branch is allowed.
SELECT
    COUNT(*) AS total_students,
    COUNT(*) FILTER (WHERE branch_id IS NULL) AS unassigned_branch_students,
    COUNT(*) FILTER (WHERE branch_id IS NOT NULL) AS branch_assigned_students
FROM public.students;

-- 4. Student/Branch cross-organization mismatches. Expected: zero rows.
SELECT
    s.id AS student_id,
    s.organization_id AS student_organization_id,
    s.branch_id,
    b.organization_id AS branch_organization_id
FROM public.students AS s
JOIN public.branches AS b
    ON b.id = s.branch_id
WHERE s.organization_id <> b.organization_id
ORDER BY s.organization_id, s.id;

-- 5. Non-NULL branch references that do not resolve. Expected: zero rows.
SELECT
    s.id AS student_id,
    s.organization_id,
    s.branch_id
FROM public.students AS s
LEFT JOIN public.branches AS b
    ON b.id = s.branch_id
WHERE s.branch_id IS NOT NULL
  AND b.id IS NULL
ORDER BY s.organization_id, s.id;

-- 6. Candidate (organization_id, id) key duplicates. Expected: zero rows.
SELECT
    organization_id,
    id,
    COUNT(*) AS row_count
FROM public.students
GROUP BY organization_id, id
HAVING COUNT(*) > 1;

-- 7. Duplicate non-NULL Student codes within an Organization.
-- NULL values are excluded because PostgreSQL UNIQUE constraints normally
-- permit multiple NULLs unless NULLS NOT DISTINCT was explicitly declared.
SELECT
    organization_id,
    student_code,
    COUNT(*) AS row_count
FROM public.students
WHERE student_code IS NOT NULL
GROUP BY organization_id, student_code
HAVING COUNT(*) > 1;

-- 8. Exact existing Student constraint inventory.
SELECT
    conname,
    contype,
    convalidated,
    pg_get_constraintdef(oid) AS definition
FROM pg_constraint
WHERE conrelid = 'public.students'::regclass
ORDER BY contype, conname;

-- 9. Exact existing Student index inventory.
SELECT
    indexname,
    indexdef
FROM pg_indexes
WHERE schemaname = 'public'
  AND tablename = 'students'
ORDER BY indexname;

-- No writes have been performed. End the snapshot without committing.
ROLLBACK;

\echo 'Hudoorak RG-04 read-only preflight completed; transaction rolled back'
