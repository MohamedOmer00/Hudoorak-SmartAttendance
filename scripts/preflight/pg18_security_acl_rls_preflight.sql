-- Hudoorak PostgreSQL 18: database privilege/RLS inventory
-- READ ONLY. Run only against an authorized disposable PostgreSQL 18.x
-- environment or a separately approved read-only audit connection.
-- Do not run against a live institutional database without written approval.
--
-- From repository root:
-- psql -X -v ON_ERROR_STOP=1 -d "REPLACE_WITH_DISPOSABLE_DB" -f "scripts/preflight/pg18_security_acl_rls_preflight.sql"
--
-- The script performs catalog SELECTs only, does not create roles or grants,
-- and ends with ROLLBACK. Catalog visibility depends on the audit login's
-- privileges; missing visibility must be recorded, not worked around by
-- granting SUPERUSER or BYPASSRLS to the application.

\set ON_ERROR_STOP on
\echo 'Hudoorak PostgreSQL 18 privilege and RLS inventory starting'

BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;

DO $pg18_guard$
DECLARE
    v_major_version integer;
BEGIN
    IF current_setting('transaction_read_only') <> 'on' THEN
        RAISE EXCEPTION
            'Security preflight stopped: transaction_read_only is not on';
    END IF;

    v_major_version := current_setting('server_version_num')::integer / 10000;
    IF v_major_version <> 18 THEN
        RAISE EXCEPTION
            'Security preflight requires PostgreSQL 18.x; detected major version %',
            v_major_version;
    END IF;
END
$pg18_guard$;

SHOW transaction_read_only;

SELECT
    current_database() AS database_name,
    current_user AS audit_database_role,
    current_setting('server_version') AS postgres_version,
    current_setting('transaction_isolation') AS transaction_isolation,
    current_setting('transaction_read_only') AS transaction_read_only;

-- 1. Database owner and database-level ACL.
SELECT
    datname,
    pg_get_userbyid(datdba) AS database_owner,
    datacl
FROM pg_database
WHERE datname = current_database();

-- 2. Role attributes relevant to privilege escalation and RLS bypass.
SELECT
    rolname,
    rolsuper,
    rolinherit,
    rolcreaterole,
    rolcreatedb,
    rolcanlogin,
    rolreplication,
    rolbypassrls,
    rolconnlimit,
    rolvaliduntil
FROM pg_roles
ORDER BY rolname;

-- 3. Role membership, including PostgreSQL 16+ SET/INHERIT membership flags.
SELECT
    member_role.rolname AS member_role,
    granted_role.rolname AS granted_role,
    membership.admin_option,
    membership.inherit_option,
    membership.set_option
FROM pg_auth_members AS membership
JOIN pg_roles AS member_role
    ON member_role.oid = membership.member
JOIN pg_roles AS granted_role
    ON granted_role.oid = membership.roleid
ORDER BY member_role.rolname, granted_role.rolname;

-- 4. Application and extension schema ownership / raw ACLs.
-- Raw ACL arrays expose PUBLIC grants as entries beginning with '='.
SELECT
    namespace.nspname AS schema_name,
    pg_get_userbyid(namespace.nspowner) AS schema_owner,
    namespace.nspacl AS schema_acl
FROM pg_namespace AS namespace
WHERE namespace.nspname <> 'information_schema'
  AND namespace.nspname NOT LIKE 'pg_%'
ORDER BY namespace.nspname;

-- 5. Existing object owners, ACLs and RLS flags in relevant schemas.
SELECT
    namespace.nspname AS schema_name,
    relation.relname AS object_name,
    relation.relkind AS object_kind,
    pg_get_userbyid(relation.relowner) AS object_owner,
    relation.relrowsecurity AS rls_enabled,
    relation.relforcerowsecurity AS rls_forced,
    relation.relacl AS object_acl
FROM pg_class AS relation
JOIN pg_namespace AS namespace
    ON namespace.oid = relation.relnamespace
WHERE namespace.nspname IN ('public', 'identity', 'audit', 'security', 'auth')
  AND relation.relkind IN ('r', 'p', 'v', 'm', 'f', 'S')
ORDER BY namespace.nspname, relation.relkind, relation.relname;

-- 6. Current RLS policies and their expressions.
SELECT
    schemaname,
    tablename,
    policyname,
    permissive,
    roles,
    cmd,
    qual,
    with_check
FROM pg_policies
WHERE schemaname IN ('public', 'identity', 'audit', 'security', 'auth')
ORDER BY schemaname, tablename, policyname;

-- 7. Default privileges for future objects.
SELECT
    default_acl.defaclrole::regrole AS object_creator_role,
    namespace.nspname AS schema_name,
    default_acl.defaclobjtype AS object_type,
    default_acl.defaclacl AS default_acl
FROM pg_default_acl AS default_acl
LEFT JOIN pg_namespace AS namespace
    ON namespace.oid = default_acl.defaclnamespace
ORDER BY default_acl.defaclrole, namespace.nspname, default_acl.defaclobjtype;

-- 8. SECURITY DEFINER functions and their configured settings/ACLs.
-- Function bodies are intentionally not printed to avoid exposing literals.
SELECT
    namespace.nspname AS schema_name,
    procedure.proname AS function_name,
    pg_get_userbyid(procedure.proowner) AS function_owner,
    procedure.proconfig AS function_settings,
    procedure.proacl AS function_acl
FROM pg_proc AS procedure
JOIN pg_namespace AS namespace
    ON namespace.oid = procedure.pronamespace
WHERE procedure.prosecdef
  AND namespace.nspname IN ('public', 'identity', 'audit', 'security', 'auth')
ORDER BY namespace.nspname, procedure.proname;

-- 9. Role/database-specific search_path settings.
SELECT
    COALESCE(role.rolname, '(all roles)') AS role_name,
    COALESCE(database.datname, '(all databases)') AS database_name,
    setting.setconfig
FROM pg_db_role_setting AS setting
LEFT JOIN pg_roles AS role
    ON role.oid = setting.setrole
LEFT JOIN pg_database AS database
    ON database.oid = setting.setdatabase
WHERE EXISTS (
    SELECT 1
    FROM unnest(setting.setconfig) AS cfg(config_item)
    WHERE cfg.config_item LIKE 'search_path=%'
)
ORDER BY role_name, database_name;

-- 10. Effective schema ACL entries, including explicit PUBLIC grants.
-- PUBLIC is represented by grantee OID 0; it is not a login role.
SELECT
    namespace.nspname AS schema_name,
    CASE
        WHEN acl_entry.grantee = 0 THEN 'PUBLIC'
        ELSE pg_get_userbyid(acl_entry.grantee)
    END AS grantee_name,
    acl_entry.privilege_type,
    acl_entry.is_grantable,
    has_schema_privilege(current_user, namespace.oid, 'USAGE') AS audit_login_has_usage,
    has_schema_privilege(current_user, namespace.oid, 'CREATE') AS audit_login_has_create
FROM pg_namespace AS namespace
CROSS JOIN LATERAL aclexplode(
    COALESCE(namespace.nspacl, acldefault('n', namespace.nspowner))
) AS acl_entry
WHERE namespace.nspname IN ('public', 'identity', 'audit', 'security', 'auth')
ORDER BY namespace.nspname, grantee_name, acl_entry.privilege_type;

-- Read-only inventory ends here.
ROLLBACK;

\echo 'Hudoorak PostgreSQL security inventory completed; transaction rolled back'
