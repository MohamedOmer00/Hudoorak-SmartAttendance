-- Synthetic PostgreSQL 18 proof fixture.
-- Disposable CI database only. Never execute against hudoorak_dev or production.
BEGIN;

CREATE SCHEMA identity AUTHORIZATION hudoorak_identity_owner;
CREATE SCHEMA tenant AUTHORIZATION hudoorak_tenant_owner;
CREATE SCHEMA private_auth AUTHORIZATION hudoorak_context_owner;
CREATE SCHEMA app_data AUTHORIZATION hudoorak_data_owner;

GRANT USAGE ON SCHEMA identity, tenant, private_auth TO hudoorak_bootstrap_fn_owner;
GRANT USAGE ON SCHEMA private_auth TO hudoorak_context_fn_owner;
GRANT USAGE ON SCHEMA identity, private_auth TO hudoorak_app;
GRANT USAGE ON SCHEMA app_data TO hudoorak_app;

CREATE TABLE tenant.organizations (
    organization_id INTEGER PRIMARY KEY,
    status TEXT NOT NULL CHECK (status IN ('active', 'inactive', 'suspended'))
);
ALTER TABLE tenant.organizations OWNER TO hudoorak_tenant_owner;

CREATE TABLE tenant.branches (
    branch_id INTEGER PRIMARY KEY,
    organization_id INTEGER NOT NULL REFERENCES tenant.organizations(organization_id),
    status TEXT NOT NULL CHECK (status IN ('active', 'inactive', 'suspended')),
    UNIQUE (organization_id, branch_id)
);
ALTER TABLE tenant.branches OWNER TO hudoorak_tenant_owner;

CREATE TABLE identity.users (
    user_id UUID PRIMARY KEY,
    account_state TEXT NOT NULL CHECK (account_state IN ('active', 'suspended', 'disabled')),
    credential_version BIGINT NOT NULL CHECK (credential_version > 0)
);
ALTER TABLE identity.users OWNER TO hudoorak_identity_owner;

CREATE TABLE identity.memberships (
    membership_id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    scope_kind TEXT NOT NULL CHECK (scope_kind IN ('organization', 'branch')),
    organization_id INTEGER NOT NULL REFERENCES tenant.organizations(organization_id),
    branch_id INTEGER NULL,
    membership_state TEXT NOT NULL CHECK (membership_state IN ('pending', 'active', 'suspended', 'ended')),
    UNIQUE (user_id, membership_id),
    CHECK (
        (scope_kind = 'organization' AND branch_id IS NULL)
        OR (scope_kind = 'branch' AND branch_id IS NOT NULL)
    ),
    FOREIGN KEY (organization_id, branch_id)
        REFERENCES tenant.branches(organization_id, branch_id)
        ON DELETE RESTRICT
);
ALTER TABLE identity.memberships OWNER TO hudoorak_identity_owner;

CREATE TABLE identity.sessions (
    session_id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    selected_context_kind TEXT NOT NULL
        CHECK (selected_context_kind IN ('none', 'tenant_membership', 'platform')),
    selected_membership_id UUID NULL,
    session_secret_digest BYTEA NOT NULL UNIQUE CHECK (octet_length(session_secret_digest) = 32),
    session_state TEXT NOT NULL CHECK (session_state IN ('active', 'revoked')),
    credential_version BIGINT NOT NULL CHECK (credential_version > 0),
    context_version BIGINT NOT NULL CHECK (context_version >= 0),
    idle_expires_at TIMESTAMPTZ NOT NULL,
    absolute_expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ NULL,
    CHECK (idle_expires_at <= absolute_expires_at),
    CHECK ((session_state = 'active' AND revoked_at IS NULL)
        OR (session_state = 'revoked' AND revoked_at IS NOT NULL)),
    CHECK (
        (selected_context_kind = 'tenant_membership' AND selected_membership_id IS NOT NULL)
        OR (selected_context_kind IN ('none', 'platform') AND selected_membership_id IS NULL)
    ),
    FOREIGN KEY (user_id, selected_membership_id)
        REFERENCES identity.memberships(user_id, membership_id)
        ON DELETE RESTRICT
);
ALTER TABLE identity.sessions OWNER TO hudoorak_identity_owner;

CREATE TABLE private_auth.request_contexts (
    capability_id UUID PRIMARY KEY,
    backend_pid INTEGER NOT NULL,
    transaction_id XID8 NOT NULL,
    session_id UUID NOT NULL REFERENCES identity.sessions(session_id) ON DELETE RESTRICT,
    user_id UUID NOT NULL,
    membership_id UUID NOT NULL,
    scope_kind TEXT NOT NULL CHECK (scope_kind = 'branch'),
    organization_id INTEGER NOT NULL,
    branch_id INTEGER NOT NULL,
    issued_at TIMESTAMPTZ NOT NULL DEFAULT pg_catalog.clock_timestamp(),
    UNIQUE (backend_pid, transaction_id),
    FOREIGN KEY (user_id, membership_id)
        REFERENCES identity.memberships(user_id, membership_id)
        ON DELETE RESTRICT
);
ALTER TABLE private_auth.request_contexts OWNER TO hudoorak_context_owner;

CREATE TABLE app_data.attendance_records (
    attendance_id INTEGER PRIMARY KEY,
    organization_id INTEGER NOT NULL,
    branch_id INTEGER NOT NULL,
    event_label TEXT NOT NULL,
    FOREIGN KEY (organization_id, branch_id)
        REFERENCES tenant.branches(organization_id, branch_id)
);
ALTER TABLE app_data.attendance_records OWNER TO hudoorak_data_owner;

-- All source identity and tenant tables are forced through role-targeted RLS.
ALTER TABLE identity.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE identity.users FORCE ROW LEVEL SECURITY;
CREATE POLICY bootstrap_reads_users ON identity.users
    FOR SELECT TO hudoorak_bootstrap_fn_owner USING (true);

ALTER TABLE identity.memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE identity.memberships FORCE ROW LEVEL SECURITY;
CREATE POLICY bootstrap_reads_memberships ON identity.memberships
    FOR SELECT TO hudoorak_bootstrap_fn_owner USING (true);

ALTER TABLE identity.sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE identity.sessions FORCE ROW LEVEL SECURITY;
CREATE POLICY bootstrap_reads_sessions ON identity.sessions
    FOR SELECT TO hudoorak_bootstrap_fn_owner USING (true);

ALTER TABLE tenant.organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.organizations FORCE ROW LEVEL SECURITY;
CREATE POLICY bootstrap_reads_organizations ON tenant.organizations
    FOR SELECT TO hudoorak_bootstrap_fn_owner USING (true);

ALTER TABLE tenant.branches ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.branches FORCE ROW LEVEL SECURITY;
CREATE POLICY bootstrap_reads_branches ON tenant.branches
    FOR SELECT TO hudoorak_bootstrap_fn_owner USING (true);

ALTER TABLE private_auth.request_contexts ENABLE ROW LEVEL SECURITY;
ALTER TABLE private_auth.request_contexts FORCE ROW LEVEL SECURITY;
CREATE POLICY bootstrap_inserts_request_context ON private_auth.request_contexts
    FOR INSERT TO hudoorak_bootstrap_fn_owner WITH CHECK (true);
CREATE POLICY context_reader_reads_request_context ON private_auth.request_contexts
    FOR SELECT TO hudoorak_context_fn_owner USING (true);

-- Function owners are non-login and are not members of the application role.
GRANT SELECT (user_id, account_state, credential_version)
    ON identity.users TO hudoorak_bootstrap_fn_owner;
GRANT SELECT (membership_id, user_id, scope_kind, organization_id, branch_id, membership_state)
    ON identity.memberships TO hudoorak_bootstrap_fn_owner;
GRANT SELECT (session_id, user_id, selected_context_kind, selected_membership_id,
              session_secret_digest, session_state, credential_version, context_version,
              idle_expires_at, absolute_expires_at, revoked_at)
    ON identity.sessions TO hudoorak_bootstrap_fn_owner;
GRANT SELECT (organization_id, status)
    ON tenant.organizations TO hudoorak_bootstrap_fn_owner;
GRANT SELECT (organization_id, branch_id, status)
    ON tenant.branches TO hudoorak_bootstrap_fn_owner;
GRANT INSERT (capability_id, backend_pid, transaction_id, session_id, user_id,
              membership_id, scope_kind, organization_id, branch_id)
    ON private_auth.request_contexts TO hudoorak_bootstrap_fn_owner;
GRANT SELECT (capability_id, backend_pid, transaction_id, scope_kind,
              organization_id, branch_id)
    ON private_auth.request_contexts TO hudoorak_context_fn_owner;

-- A fixed-purpose resolver. It accepts only the opaque Session-secret digest.
-- It resolves authority from persisted relationships and binds one context per
-- physical backend + top-level transaction. It does not trust tenant GUC values.
CREATE FUNCTION identity.resolve_session_bootstrap(p_session_secret_digest BYTEA)
RETURNS TABLE (
    resolved_session_id UUID,
    resolved_user_id UUID,
    resolved_membership_id UUID,
    resolved_scope_kind TEXT,
    resolved_organization_id INTEGER,
    resolved_branch_id INTEGER,
    resolved_context_version BIGINT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
DECLARE
    v_session_id UUID;
    v_user_id UUID;
    v_membership_id UUID;
    v_scope_kind TEXT;
    v_organization_id INTEGER;
    v_branch_id INTEGER;
    v_context_version BIGINT;
    v_user_credential_version BIGINT;
    v_organization_status TEXT;
    v_branch_status TEXT;
    v_capability_id UUID;
BEGIN
    IF session_user <> 'hudoorak_app'
       OR p_session_secret_digest IS NULL
       OR pg_catalog.octet_length(p_session_secret_digest) <> 32 THEN
        RETURN;
    END IF;

    -- First obtain only the identifiers needed to follow the canonical lock
    -- sequence in the eventual production implementation.
    SELECT s.session_id, s.user_id, s.selected_membership_id
      INTO v_session_id, v_user_id, v_membership_id
      FROM identity.sessions AS s
     WHERE s.session_secret_digest = p_session_secret_digest
       AND s.selected_context_kind = 'tenant_membership'
       AND s.session_state = 'active'
       AND s.revoked_at IS NULL
       AND s.idle_expires_at > pg_catalog.clock_timestamp()
       AND s.absolute_expires_at > pg_catalog.clock_timestamp();

    IF NOT FOUND THEN
        RETURN;
    END IF;

    -- Cooperative transaction locks establish the same User -> Membership -> Session
    -- order required of context-switch, suspension and revocation services. The
    -- final state reads below occur only after these locks have been acquired.
    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended('hudoorak:identity:user:' || v_user_id::TEXT, 20261215)
    );
    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended('hudoorak:identity:membership:' || v_membership_id::TEXT, 20261215)
    );
    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended('hudoorak:identity:session:' || v_session_id::TEXT, 20261215)
    );

    SELECT u.credential_version
      INTO v_user_credential_version
      FROM identity.users AS u
     WHERE u.user_id = v_user_id
       AND u.account_state = 'active';

    IF NOT FOUND THEN
        RETURN;
    END IF;

    SELECT m.scope_kind, m.organization_id, m.branch_id
      INTO v_scope_kind, v_organization_id, v_branch_id
      FROM identity.memberships AS m
     WHERE m.membership_id = v_membership_id
       AND m.user_id = v_user_id
       AND m.membership_state = 'active';

    IF NOT FOUND OR v_scope_kind <> 'branch' OR v_branch_id IS NULL THEN
        RETURN;
    END IF;

    -- Re-read the Session after resolving its persisted User/Membership link.
    SELECT s.context_version
      INTO v_context_version
      FROM identity.sessions AS s
     WHERE s.session_id = v_session_id
       AND s.user_id = v_user_id
       AND s.selected_membership_id = v_membership_id
       AND s.session_secret_digest = p_session_secret_digest
       AND s.selected_context_kind = 'tenant_membership'
       AND s.session_state = 'active'
       AND s.revoked_at IS NULL
       AND s.credential_version = v_user_credential_version
       AND s.idle_expires_at > pg_catalog.clock_timestamp()
       AND s.absolute_expires_at > pg_catalog.clock_timestamp();

    IF NOT FOUND THEN
        RETURN;
    END IF;

    SELECT o.status
      INTO v_organization_status
      FROM tenant.organizations AS o
     WHERE o.organization_id = v_organization_id;

    IF NOT FOUND OR v_organization_status <> 'active' THEN
        RETURN;
    END IF;

    SELECT b.status
      INTO v_branch_status
      FROM tenant.branches AS b
     WHERE b.organization_id = v_organization_id
       AND b.branch_id = v_branch_id;

    IF NOT FOUND OR v_branch_status <> 'active' THEN
        RETURN;
    END IF;

    v_capability_id := pg_catalog.gen_random_uuid();

    BEGIN
        INSERT INTO private_auth.request_contexts (
            capability_id, backend_pid, transaction_id, session_id, user_id,
            membership_id, scope_kind, organization_id, branch_id
        )
        VALUES (
            v_capability_id, pg_catalog.pg_backend_pid(),
            pg_catalog.pg_current_xact_id(), v_session_id, v_user_id,
            v_membership_id, v_scope_kind, v_organization_id, v_branch_id
        );
    EXCEPTION
        WHEN unique_violation THEN
            RAISE EXCEPTION USING
                ERRCODE = '25001',
                MESSAGE = 'one tenant context is already bound to this transaction';
    END;

    PERFORM pg_catalog.set_config(
        'app.request_context_id', v_capability_id::TEXT, true
    );

    RETURN QUERY
    SELECT v_session_id, v_user_id, v_membership_id, v_scope_kind,
           v_organization_id, v_branch_id, v_context_version;
END;
$function$;

ALTER FUNCTION identity.resolve_session_bootstrap(BYTEA)
    OWNER TO hudoorak_bootstrap_fn_owner;
REVOKE ALL ON FUNCTION identity.resolve_session_bootstrap(BYTEA) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION identity.resolve_session_bootstrap(BYTEA) TO hudoorak_app;

-- This helper exposes only the current transaction's verified branch scope.
-- A caller-set GUC is treated as an opaque pointer, not as tenant authority.
CREATE FUNCTION private_auth.current_request_context()
RETURNS TABLE (
    scope_kind TEXT,
    organization_id INTEGER,
    branch_id INTEGER
)
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
    SELECT c.scope_kind, c.organization_id, c.branch_id
      FROM private_auth.request_contexts AS c
     WHERE c.capability_id::TEXT =
               NULLIF(pg_catalog.current_setting('app.request_context_id', true), '')
       AND c.backend_pid = pg_catalog.pg_backend_pid()
       AND c.transaction_id = pg_catalog.pg_current_xact_id_if_assigned()
     LIMIT 1
$function$;

ALTER FUNCTION private_auth.current_request_context()
    OWNER TO hudoorak_context_fn_owner;
REVOKE ALL ON FUNCTION private_auth.current_request_context() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION private_auth.current_request_context() TO hudoorak_app;

-- Branch Attendance is readable only for the one bound Branch Membership.
ALTER TABLE app_data.attendance_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE app_data.attendance_records FORCE ROW LEVEL SECURITY;
CREATE POLICY exact_selected_branch_attendance ON app_data.attendance_records
    FOR SELECT TO hudoorak_app
    USING (
        EXISTS (
            SELECT 1
              FROM private_auth.current_request_context() AS trusted
             WHERE trusted.scope_kind = 'branch'
               AND trusted.organization_id = attendance_records.organization_id
               AND trusted.branch_id = attendance_records.branch_id
        )
    );

GRANT SELECT ON app_data.attendance_records TO hudoorak_app;

-- Seed only synthetic CI identities, sessions, branches and attendance rows.
INSERT INTO tenant.organizations (organization_id, status) VALUES
    (10, 'active'), (20, 'active'), (30, 'inactive');

INSERT INTO tenant.branches (branch_id, organization_id, status) VALUES
    (101, 10, 'active'), (202, 20, 'active'), (303, 30, 'active'),
    (404, 10, 'inactive');

INSERT INTO identity.users (user_id, account_state, credential_version) VALUES
    ('00000000-0000-4000-8000-000000000001', 'active', 1),
    ('00000000-0000-4000-8000-000000000002', 'suspended', 1);

INSERT INTO identity.memberships
    (membership_id, user_id, scope_kind, organization_id, branch_id, membership_state)
VALUES
    ('00000000-0000-4000-8000-000000000101',
     '00000000-0000-4000-8000-000000000001', 'branch', 10, 101, 'active'),
    ('00000000-0000-4000-8000-000000000102',
     '00000000-0000-4000-8000-000000000001', 'branch', 20, 202, 'active'),
    ('00000000-0000-4000-8000-000000000103',
     '00000000-0000-4000-8000-000000000001', 'branch', 30, 303, 'active'),
    ('00000000-0000-4000-8000-000000000104',
     '00000000-0000-4000-8000-000000000001', 'branch', 10, 404, 'active'),
    ('00000000-0000-4000-8000-000000000105',
     '00000000-0000-4000-8000-000000000002', 'branch', 10, 101, 'active');

INSERT INTO identity.sessions
    (session_id, user_id, selected_context_kind, selected_membership_id,
     session_secret_digest, session_state, credential_version, context_version,
     idle_expires_at, absolute_expires_at, revoked_at)
VALUES
    ('00000000-0000-4000-8000-000000000201',
     '00000000-0000-4000-8000-000000000001', 'tenant_membership',
     '00000000-0000-4000-8000-000000000101', pg_catalog.decode(repeat('a1', 32), 'hex'),
     'active', 1, 7, pg_catalog.clock_timestamp() + INTERVAL '1 hour',
     pg_catalog.clock_timestamp() + INTERVAL '8 hours', NULL),
    ('00000000-0000-4000-8000-000000000202',
     '00000000-0000-4000-8000-000000000001', 'tenant_membership',
     '00000000-0000-4000-8000-000000000102', pg_catalog.decode(repeat('b2', 32), 'hex'),
     'active', 1, 8, pg_catalog.clock_timestamp() + INTERVAL '1 hour',
     pg_catalog.clock_timestamp() + INTERVAL '8 hours', NULL),
    ('00000000-0000-4000-8000-000000000203',
     '00000000-0000-4000-8000-000000000001', 'tenant_membership',
     '00000000-0000-4000-8000-000000000101', pg_catalog.decode(repeat('c3', 32), 'hex'),
     'revoked', 1, 9, pg_catalog.clock_timestamp() + INTERVAL '1 hour',
     pg_catalog.clock_timestamp() + INTERVAL '8 hours', pg_catalog.clock_timestamp()),
    ('00000000-0000-4000-8000-000000000204',
     '00000000-0000-4000-8000-000000000001', 'tenant_membership',
     '00000000-0000-4000-8000-000000000101', pg_catalog.decode(repeat('d4', 32), 'hex'),
     'active', 1, 10, pg_catalog.clock_timestamp() - INTERVAL '1 minute',
     pg_catalog.clock_timestamp() + INTERVAL '8 hours', NULL),
    ('00000000-0000-4000-8000-000000000205',
     '00000000-0000-4000-8000-000000000001', 'tenant_membership',
     '00000000-0000-4000-8000-000000000101', pg_catalog.decode(repeat('e5', 32), 'hex'),
     'active', 2, 11, pg_catalog.clock_timestamp() + INTERVAL '1 hour',
     pg_catalog.clock_timestamp() + INTERVAL '8 hours', NULL),
    ('00000000-0000-4000-8000-000000000206',
     '00000000-0000-4000-8000-000000000002', 'tenant_membership',
     '00000000-0000-4000-8000-000000000105', pg_catalog.decode(repeat('f6', 32), 'hex'),
     'active', 1, 12, pg_catalog.clock_timestamp() + INTERVAL '1 hour',
     pg_catalog.clock_timestamp() + INTERVAL '8 hours', NULL),
    ('00000000-0000-4000-8000-000000000207',
     '00000000-0000-4000-8000-000000000001', 'tenant_membership',
     '00000000-0000-4000-8000-000000000103', pg_catalog.decode(repeat('17', 32), 'hex'),
     'active', 1, 13, pg_catalog.clock_timestamp() + INTERVAL '1 hour',
     pg_catalog.clock_timestamp() + INTERVAL '8 hours', NULL),
    ('00000000-0000-4000-8000-000000000208',
     '00000000-0000-4000-8000-000000000001', 'tenant_membership',
     '00000000-0000-4000-8000-000000000104', pg_catalog.decode(repeat('18', 32), 'hex'),
     'active', 1, 14, pg_catalog.clock_timestamp() + INTERVAL '1 hour',
     pg_catalog.clock_timestamp() + INTERVAL '8 hours', NULL),
    ('00000000-0000-4000-8000-000000000209',
     '00000000-0000-4000-8000-000000000001', 'tenant_membership',
     '00000000-0000-4000-8000-000000000101', pg_catalog.decode(repeat('2b', 32), 'hex'),
     'active', 1, 15, pg_catalog.clock_timestamp() - INTERVAL '2 hours',
     pg_catalog.clock_timestamp() - INTERVAL '1 hour', NULL),
    ('00000000-0000-4000-8000-000000000210',
     '00000000-0000-4000-8000-000000000001', 'none',
     NULL, pg_catalog.decode(repeat('2c', 32), 'hex'),
     'active', 1, 16, pg_catalog.clock_timestamp() + INTERVAL '1 hour',
     pg_catalog.clock_timestamp() + INTERVAL '8 hours', NULL),
    ('00000000-0000-4000-8000-000000000211',
     '00000000-0000-4000-8000-000000000001', 'platform',
     NULL, pg_catalog.decode(repeat('2d', 32), 'hex'),
     'active', 1, 17, pg_catalog.clock_timestamp() + INTERVAL '1 hour',
     pg_catalog.clock_timestamp() + INTERVAL '8 hours', NULL);

INSERT INTO app_data.attendance_records
    (attendance_id, organization_id, branch_id, event_label)
VALUES
    (1, 10, 101, 'branch-A-record'),
    (2, 20, 202, 'branch-B-record'),
    (3, 30, 303, 'inactive-organization-record'),
    (4, 10, 404, 'inactive-branch-record');

COMMIT;
