

CREATE SCHEMA identity AUTHORIZATION hudoorak_identity_owner;
CREATE SCHEMA tenant AUTHORIZATION hudoorak_tenant_owner;
CREATE SCHEMA security_trial AUTHORIZATION hudoorak_security_owner;
CREATE SCHEMA private_identity AUTHORIZATION hudoorak_security_owner;

CREATE TABLE tenant.organizations (
    organization_id INTEGER PRIMARY KEY,
    status TEXT NOT NULL CHECK (status IN ('active', 'inactive', 'suspended'))
);
ALTER TABLE tenant.organizations OWNER TO hudoorak_tenant_owner;

CREATE TABLE tenant.branches (
    id INTEGER PRIMARY KEY,
    organization_id INTEGER NOT NULL REFERENCES tenant.organizations(organization_id) ON DELETE RESTRICT,
    status TEXT NOT NULL CHECK (status IN ('active', 'inactive', 'suspended')),
    CONSTRAINT uq_identity_trial_branch_org_pair UNIQUE (organization_id, id)
);
ALTER TABLE tenant.branches OWNER TO hudoorak_tenant_owner;

CREATE TABLE identity.users (
    user_id UUID PRIMARY KEY,
    account_state TEXT NOT NULL CHECK (account_state IN ('pending', 'active', 'suspended', 'disabled')),
    credential_version BIGINT NOT NULL DEFAULT 1 CHECK (credential_version > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    suspended_at TIMESTAMPTZ NULL,
    disabled_at TIMESTAMPTZ NULL
);
ALTER TABLE identity.users OWNER TO hudoorak_identity_owner;

CREATE TABLE identity.memberships (
    membership_id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    organization_id INTEGER NOT NULL REFERENCES tenant.organizations(organization_id) ON DELETE RESTRICT,
    scope_type TEXT NOT NULL CHECK (scope_type IN ('organization', 'branch')),
    branch_id INTEGER NULL,
    membership_state TEXT NOT NULL CHECK (membership_state IN ('pending', 'active', 'suspended', 'ended')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ended_at TIMESTAMPTZ NULL,
    CONSTRAINT uq_identity_membership_user_pair UNIQUE (user_id, membership_id),
    CONSTRAINT ck_identity_membership_scope_shape CHECK (
        (scope_type = 'organization' AND branch_id IS NULL)
        OR (scope_type = 'branch' AND branch_id IS NOT NULL)
    ),
    CONSTRAINT fk_identity_membership_branch_org
        FOREIGN KEY (organization_id, branch_id)
        REFERENCES tenant.branches(organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT ck_identity_membership_ended_timestamp CHECK (
        (membership_state = 'ended' AND ended_at IS NOT NULL)
        OR (membership_state <> 'ended' AND ended_at IS NULL)
    )
);
ALTER TABLE identity.memberships OWNER TO hudoorak_identity_owner;

CREATE OR REPLACE FUNCTION identity.reject_membership_identity_change()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $function$
BEGIN
    IF NEW.membership_id IS DISTINCT FROM OLD.membership_id
       OR NEW.user_id IS DISTINCT FROM OLD.user_id
       OR NEW.organization_id IS DISTINCT FROM OLD.organization_id
       OR NEW.scope_type IS DISTINCT FROM OLD.scope_type
       OR NEW.branch_id IS DISTINCT FROM OLD.branch_id THEN
        RAISE EXCEPTION 'Membership ownership and institutional scope are immutable; create a new relationship'
            USING ERRCODE = '55000';
    END IF;
    RETURN NEW;
END;
$function$;
ALTER FUNCTION identity.reject_membership_identity_change()
    OWNER TO hudoorak_identity_owner;
REVOKE ALL ON FUNCTION identity.reject_membership_identity_change() FROM PUBLIC;

CREATE TRIGGER trg_identity_membership_identity_immutable
BEFORE UPDATE OF membership_id, user_id, organization_id, scope_type, branch_id
ON identity.memberships
FOR EACH ROW EXECUTE FUNCTION identity.reject_membership_identity_change();

CREATE TABLE identity.sessions (
    session_id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    session_secret_digest BYTEA NOT NULL UNIQUE
        CHECK (octet_length(session_secret_digest) = 32),
    csrf_token_digest BYTEA NOT NULL CHECK (octet_length(csrf_token_digest) = 32),
    credential_version BIGINT NOT NULL CHECK (credential_version > 0),
    selected_context_kind TEXT NOT NULL
        CHECK (selected_context_kind IN ('none', 'tenant_membership', 'platform')),
    selected_membership_id UUID NULL,
    context_version BIGINT NOT NULL DEFAULT 0 CHECK (context_version >= 0),
    session_policy_version TEXT NOT NULL,
    issued_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_activity_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    idle_expires_at TIMESTAMPTZ NOT NULL,
    absolute_expires_at TIMESTAMPTZ NOT NULL,
    last_reauthenticated_at TIMESTAMPTZ NULL,
    last_secret_rotated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    secret_version BIGINT NOT NULL DEFAULT 1 CHECK (secret_version > 0),
    revoked_at TIMESTAMPTZ NULL,
    revocation_reason TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_identity_session_user_membership
        FOREIGN KEY (user_id, selected_membership_id)
        REFERENCES identity.memberships(user_id, membership_id) ON DELETE RESTRICT,
    CONSTRAINT ck_identity_session_context_shape CHECK (
        (selected_context_kind = 'tenant_membership' AND selected_membership_id IS NOT NULL)
        OR (selected_context_kind IN ('none', 'platform') AND selected_membership_id IS NULL)
    ),
    CONSTRAINT ck_identity_session_revocation_pair CHECK (
        (revoked_at IS NULL AND revocation_reason IS NULL)
        OR (revoked_at IS NOT NULL AND revocation_reason IS NOT NULL)
    ),
    CONSTRAINT ck_identity_session_expiry CHECK (
        issued_at < absolute_expires_at
        AND idle_expires_at <= absolute_expires_at
    )
);
ALTER TABLE identity.sessions OWNER TO hudoorak_identity_owner;

CREATE INDEX ix_identity_memberships_user_created
    ON identity.memberships (user_id, created_at DESC);
CREATE INDEX ix_identity_sessions_user_issued
    ON identity.sessions (user_id, issued_at DESC);
CREATE INDEX ix_identity_sessions_selected_membership
    ON identity.sessions (selected_membership_id);


CREATE TABLE security_trial.permissions (
    permission_id TEXT PRIMARY KEY,
    permission_key TEXT NOT NULL UNIQUE,
    resource_key TEXT NOT NULL,
    action_key TEXT NOT NULL,
    scope_kind TEXT NOT NULL,
    permission_state TEXT NOT NULL CHECK (permission_state IN ('draft','published','retired')),
    delegable BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    published_at TIMESTAMPTZ NULL
);

CREATE TABLE security_trial.role_templates (
    role_template_id UUID PRIMARY KEY,
    role_key TEXT NOT NULL,
    template_version INTEGER NOT NULL CHECK (template_version > 0),
    display_name TEXT NOT NULL,
    template_state TEXT NOT NULL CHECK (template_state IN ('draft','published','retired')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    published_at TIMESTAMPTZ NULL,
    CONSTRAINT uq_trial_role_template_version UNIQUE (role_key,template_version),
    CONSTRAINT ck_trial_template_publication CHECK (
        (template_state = 'draft' AND published_at IS NULL)
        OR (template_state IN ('published','retired') AND published_at IS NOT NULL)
    )
);

CREATE TABLE security_trial.role_template_scope_compatibility (
    role_template_id UUID NOT NULL REFERENCES security_trial.role_templates(role_template_id) ON DELETE RESTRICT,
    scope_type TEXT NOT NULL CHECK (scope_type IN ('organization','branch')),
    PRIMARY KEY (role_template_id,scope_type)
);

CREATE TABLE security_trial.role_template_permissions (
    role_template_id UUID NOT NULL REFERENCES security_trial.role_templates(role_template_id) ON DELETE RESTRICT,
    permission_id TEXT NOT NULL REFERENCES security_trial.permissions(permission_id) ON DELETE RESTRICT,
    PRIMARY KEY (role_template_id,permission_id)
);


CREATE OR REPLACE FUNCTION security_trial.reject_published_role_template_mapping_change()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_role_template_id UUID;
    v_permission_id TEXT;
    v_template_state TEXT;
    v_permission_state TEXT;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_role_template_id := OLD.role_template_id;
        IF TG_TABLE_NAME = 'role_template_permissions' THEN
            v_permission_id := OLD.permission_id;
        END IF;
    ELSE
        v_role_template_id := NEW.role_template_id;
        IF TG_TABLE_NAME = 'role_template_permissions' THEN
            v_permission_id := NEW.permission_id;
        END IF;
    END IF;

    SELECT template_state INTO v_template_state
    FROM security_trial.role_templates
    WHERE role_template_id = v_role_template_id;

    IF v_template_state IN ('published','retired') THEN
        RAISE EXCEPTION 'published RoleTemplate mappings are immutable'
            USING ERRCODE = '55000';
    END IF;

    IF v_permission_id IS NOT NULL THEN
        SELECT permission_state INTO v_permission_state
        FROM security_trial.permissions
        WHERE permission_id = v_permission_id;
        IF v_permission_state IN ('published','retired') THEN
            RAISE EXCEPTION 'published permission mappings are immutable'
                USING ERRCODE = '55000';
        END IF;
    END IF;

    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_trial_role_template_permissions_immutable
BEFORE INSERT OR UPDATE OR DELETE ON security_trial.role_template_permissions
FOR EACH ROW EXECUTE FUNCTION security_trial.reject_published_role_template_mapping_change();

CREATE TRIGGER trg_trial_role_template_scopes_immutable
BEFORE INSERT OR UPDATE OR DELETE ON security_trial.role_template_scope_compatibility
FOR EACH ROW EXECUTE FUNCTION security_trial.reject_published_role_template_mapping_change();

CREATE TABLE security_trial.role_policy_versions (
    policy_version_id UUID PRIMARY KEY,
    version_number INTEGER NOT NULL UNIQUE CHECK (version_number > 0),
    policy_state TEXT NOT NULL CHECK (policy_state IN ('draft','published','retired')),
    created_by_user_id UUID NOT NULL REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    published_by_user_id UUID NULL REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    published_at TIMESTAMPTZ NULL,
    change_reference TEXT NOT NULL,
    CONSTRAINT ck_trial_policy_publication CHECK (
        (policy_state = 'draft' AND published_at IS NULL)
        OR (policy_state IN ('published','retired') AND published_at IS NOT NULL)
    )
);

CREATE TABLE security_trial.role_combinations (
    combination_id UUID PRIMARY KEY,
    policy_version_id UUID NOT NULL REFERENCES security_trial.role_policy_versions(policy_version_id) ON DELETE RESTRICT,
    combination_key TEXT NOT NULL,
    scope_type TEXT NOT NULL CHECK (scope_type IN ('organization','branch')),
    combination_state TEXT NOT NULL CHECK (combination_state IN ('draft','published','retired')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    published_at TIMESTAMPTZ NULL,
    CONSTRAINT uq_trial_combination_key UNIQUE (policy_version_id,combination_key),
    CONSTRAINT ck_trial_combination_publication CHECK (
        (combination_state = 'draft' AND published_at IS NULL)
        OR (combination_state IN ('published','retired') AND published_at IS NOT NULL)
    )
);

CREATE TABLE security_trial.role_combination_members (
    combination_id UUID NOT NULL REFERENCES security_trial.role_combinations(combination_id) ON DELETE RESTRICT,
    role_template_id UUID NOT NULL REFERENCES security_trial.role_templates(role_template_id) ON DELETE RESTRICT,
    PRIMARY KEY (combination_id,role_template_id)
);

CREATE TABLE security_trial.role_combination_approvals (
    combination_id UUID NOT NULL REFERENCES security_trial.role_combinations(combination_id) ON DELETE RESTRICT,
    organization_id INTEGER NOT NULL REFERENCES tenant.organizations(organization_id) ON DELETE RESTRICT,
    approval_domain TEXT NOT NULL CHECK (approval_domain IN ('institution_operations','security')),
    decision TEXT NOT NULL CHECK (decision IN ('approved','rejected')),
    approved_by_user_id UUID NOT NULL REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    approved_at TIMESTAMPTZ NOT NULL,
    reason_code TEXT NOT NULL,
    review_reference TEXT NOT NULL,
    PRIMARY KEY (combination_id,organization_id,approval_domain),
    CONSTRAINT uq_trial_combination_approver UNIQUE (combination_id,organization_id,approved_by_user_id)
);

CREATE TABLE security_trial.role_incompatibilities (
    policy_version_id UUID NOT NULL REFERENCES security_trial.role_policy_versions(policy_version_id) ON DELETE RESTRICT,
    role_template_a_id UUID NOT NULL REFERENCES security_trial.role_templates(role_template_id) ON DELETE RESTRICT,
    role_template_b_id UUID NOT NULL REFERENCES security_trial.role_templates(role_template_id) ON DELETE RESTRICT,
    reason_code TEXT NOT NULL,
    PRIMARY KEY (policy_version_id,role_template_a_id,role_template_b_id),
    CONSTRAINT ck_trial_incompatibility_order CHECK (role_template_a_id < role_template_b_id)
);

CREATE TABLE security_trial.role_assignments (
    assignment_id UUID PRIMARY KEY,
    user_id UUID NOT NULL,
    membership_id UUID NOT NULL,
    role_template_id UUID NOT NULL REFERENCES security_trial.role_templates(role_template_id) ON DELETE RESTRICT,
    policy_version_id UUID NOT NULL REFERENCES security_trial.role_policy_versions(policy_version_id) ON DELETE RESTRICT,
    assignment_state TEXT NOT NULL CHECK (assignment_state IN ('pending','active','suspended','revoked','expired')),
    requested_by_user_id UUID NOT NULL REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    approved_by_user_id UUID NULL REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    last_changed_by_user_id UUID NOT NULL REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    reason_code TEXT NOT NULL,
    source_reference TEXT NULL,
    request_correlation_id UUID NOT NULL,
    requested_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    first_activated_at TIMESTAMPTZ NULL,
    suspended_at TIMESTAMPTZ NULL,
    revoked_at TIMESTAMPTZ NULL,
    expired_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_trial_assignment_user_membership
        FOREIGN KEY (user_id,membership_id)
        REFERENCES identity.memberships(user_id,membership_id)
        ON DELETE RESTRICT,
    CONSTRAINT ck_trial_assignment_actor_not_target CHECK (
        requested_by_user_id <> user_id
        AND last_changed_by_user_id <> user_id
        AND (approved_by_user_id IS NULL OR approved_by_user_id <> user_id)
        AND (approved_by_user_id IS NULL OR approved_by_user_id <> requested_by_user_id)
    ),
    CONSTRAINT ck_trial_assignment_state_timestamps CHECK (
        (assignment_state = 'pending'
            AND first_activated_at IS NULL AND suspended_at IS NULL
            AND revoked_at IS NULL AND expired_at IS NULL)
        OR
        (assignment_state = 'active'
            AND first_activated_at IS NOT NULL AND suspended_at IS NULL
            AND revoked_at IS NULL AND expired_at IS NULL)
        OR
        (assignment_state = 'suspended'
            AND first_activated_at IS NOT NULL AND suspended_at IS NOT NULL
            AND revoked_at IS NULL AND expired_at IS NULL)
        OR
        (assignment_state = 'revoked' AND revoked_at IS NOT NULL AND expired_at IS NULL)
        OR
        (assignment_state = 'expired' AND expired_at IS NOT NULL AND revoked_at IS NULL)
    )
);

CREATE UNIQUE INDEX uq_trial_role_assignment_current_role
ON security_trial.role_assignments (membership_id,role_template_id)
WHERE assignment_state IN ('pending','active','suspended');

CREATE INDEX ix_trial_role_assignment_membership_state
ON security_trial.role_assignments (membership_id,assignment_state);

CREATE INDEX ix_trial_role_assignment_user_membership_state
ON security_trial.role_assignments (user_id,membership_id,assignment_state);

CREATE INDEX ix_trial_role_assignment_template_state
ON security_trial.role_assignments (role_template_id,assignment_state);

CREATE TABLE security_trial.role_assignment_events (
    event_seq BIGINT GENERATED ALWAYS AS IDENTITY UNIQUE,
    event_id UUID PRIMARY KEY,
    assignment_id UUID NOT NULL REFERENCES security_trial.role_assignments(assignment_id) ON DELETE RESTRICT,
    from_state TEXT NULL,
    to_state TEXT NOT NULL,
    actor_user_id UUID NOT NULL REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    reason_code TEXT NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX ix_trial_assignment_events_assignment_time
ON security_trial.role_assignment_events (assignment_id,event_seq);

CREATE OR REPLACE FUNCTION security_trial.reject_published_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_state TEXT;
BEGIN
    v_state := to_jsonb(OLD) ->> TG_ARGV[0];
    IF v_state IN ('published','retired') THEN
        RAISE EXCEPTION 'published or retired policy data is immutable: %.%', TG_TABLE_SCHEMA, TG_TABLE_NAME
            USING ERRCODE = '55000';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_trial_permission_immutable
BEFORE UPDATE OR DELETE ON security_trial.permissions
FOR EACH ROW EXECUTE FUNCTION security_trial.reject_published_mutation('permission_state');

CREATE TRIGGER trg_trial_template_immutable
BEFORE UPDATE OR DELETE ON security_trial.role_templates
FOR EACH ROW EXECUTE FUNCTION security_trial.reject_published_mutation('template_state');

CREATE TRIGGER trg_trial_policy_immutable
BEFORE UPDATE OR DELETE ON security_trial.role_policy_versions
FOR EACH ROW EXECUTE FUNCTION security_trial.reject_published_mutation('policy_state');

CREATE TRIGGER trg_trial_combination_immutable
BEFORE UPDATE OR DELETE ON security_trial.role_combinations
FOR EACH ROW EXECUTE FUNCTION security_trial.reject_published_mutation('combination_state');

CREATE OR REPLACE FUNCTION security_trial.reject_published_combination_member_change()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_combination_id UUID;
    v_state TEXT;
BEGIN
    v_combination_id := CASE WHEN TG_OP = 'DELETE' THEN OLD.combination_id ELSE NEW.combination_id END;
    SELECT combination_state INTO v_state
    FROM security_trial.role_combinations
    WHERE combination_id = v_combination_id;
    IF v_state IN ('published','retired') THEN
        RAISE EXCEPTION 'members of a published/retired combination are immutable'
            USING ERRCODE = '55000';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_trial_combination_members_immutable
BEFORE INSERT OR UPDATE OR DELETE ON security_trial.role_combination_members
FOR EACH ROW EXECUTE FUNCTION security_trial.reject_published_combination_member_change();

CREATE OR REPLACE FUNCTION security_trial.reject_published_approval_change()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_combination_id UUID;
    v_state TEXT;
BEGIN
    v_combination_id := CASE WHEN TG_OP = 'DELETE' THEN OLD.combination_id ELSE NEW.combination_id END;
    SELECT combination_state INTO v_state
    FROM security_trial.role_combinations
    WHERE combination_id = v_combination_id;
    IF v_state IN ('published','retired') THEN
        RAISE EXCEPTION 'approvals for a published/retired combination are immutable'
            USING ERRCODE = '55000';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_trial_combination_approvals_immutable
BEFORE INSERT OR UPDATE OR DELETE ON security_trial.role_combination_approvals
FOR EACH ROW EXECUTE FUNCTION security_trial.reject_published_approval_change();

CREATE OR REPLACE FUNCTION security_trial.validate_combination_publication()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_policy_state TEXT;
    v_member_count INTEGER;
    v_bad_scope_count INTEGER;
BEGIN
    IF NEW.combination_state = 'published' AND OLD.combination_state <> 'published' THEN
        SELECT policy_state INTO v_policy_state
        FROM security_trial.role_policy_versions
        WHERE policy_version_id = NEW.policy_version_id;

        IF v_policy_state <> 'draft' THEN
            RAISE EXCEPTION 'combination must be assembled while policy is draft'
                USING ERRCODE = '23514';
        END IF;

        SELECT count(*) INTO v_member_count
        FROM security_trial.role_combination_members
        WHERE combination_id = NEW.combination_id;

        IF v_member_count < 1 OR v_member_count > 2 THEN
            RAISE EXCEPTION 'combination must contain one or two role templates'
                USING ERRCODE = '23514';
        END IF;

        SELECT count(*) INTO v_bad_scope_count
        FROM security_trial.role_combination_members cm
        WHERE cm.combination_id = NEW.combination_id
          AND NOT EXISTS (
              SELECT 1
              FROM security_trial.role_template_scope_compatibility sc
              WHERE sc.role_template_id = cm.role_template_id
                AND sc.scope_type = NEW.scope_type
          );

        IF v_bad_scope_count > 0 THEN
            RAISE EXCEPTION 'combination contains a role incompatible with its Membership scope'
                USING ERRCODE = '23514';
        END IF;

        IF EXISTS (
            SELECT 1
            FROM security_trial.role_combination_members cm
            JOIN security_trial.role_templates rt USING (role_template_id)
            WHERE cm.combination_id = NEW.combination_id
              AND rt.template_state <> 'published'
        ) THEN
            RAISE EXCEPTION 'all member RoleTemplates must be published'
                USING ERRCODE = '23514';
        END IF;

        NEW.published_at := CURRENT_TIMESTAMP;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_trial_combination_publish_guard
BEFORE UPDATE OF combination_state ON security_trial.role_combinations
FOR EACH ROW EXECUTE FUNCTION security_trial.validate_combination_publication();

CREATE OR REPLACE FUNCTION security_trial.validate_policy_publication()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.policy_state = 'published' AND OLD.policy_state = 'draft' THEN
        IF NOT EXISTS (
            SELECT 1 FROM security_trial.role_combinations
            WHERE policy_version_id = NEW.policy_version_id
              AND combination_state = 'published'
        ) THEN
            RAISE EXCEPTION 'a published policy requires at least one published exact combination'
                USING ERRCODE = '23514';
        END IF;
        NEW.published_at := CURRENT_TIMESTAMP;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_trial_policy_publish_guard
BEFORE UPDATE OF policy_state ON security_trial.role_policy_versions
FOR EACH ROW EXECUTE FUNCTION security_trial.validate_policy_publication();

CREATE OR REPLACE FUNCTION security_trial.lock_and_guard_role_assignment()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_user_id UUID;
    v_membership_id UUID;
    v_membership_state TEXT;
    v_membership_scope TEXT;
    v_template_state TEXT;
    v_current_count INTEGER;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'RoleAssignment rows are not deleted; revoke or expire them'
            USING ERRCODE = '55000';
    END IF;

    IF TG_OP = 'INSERT' THEN
        IF NEW.assignment_state <> 'pending' THEN
            RAISE EXCEPTION 'new RoleAssignments must begin in pending state'
                USING ERRCODE = '23514';
        END IF;
        v_user_id := NEW.user_id;
        v_membership_id := NEW.membership_id;
    ELSE
        IF NEW.assignment_id <> OLD.assignment_id
           OR NEW.user_id <> OLD.user_id
           OR NEW.membership_id <> OLD.membership_id
           OR NEW.role_template_id <> OLD.role_template_id
           OR NEW.policy_version_id <> OLD.policy_version_id
           OR NEW.requested_by_user_id <> OLD.requested_by_user_id
           OR NEW.requested_at <> OLD.requested_at THEN
            RAISE EXCEPTION 'RoleAssignment identity/provenance fields are immutable'
                USING ERRCODE = '55000';
        END IF;

        IF NEW.assignment_state <> OLD.assignment_state AND NOT (
            (OLD.assignment_state = 'pending' AND NEW.assignment_state IN ('active','revoked','expired'))
            OR (OLD.assignment_state = 'active' AND NEW.assignment_state IN ('suspended','revoked','expired'))
            OR (OLD.assignment_state = 'suspended' AND NEW.assignment_state IN ('active','revoked','expired'))
        ) THEN
            RAISE EXCEPTION 'forbidden RoleAssignment state transition: % -> %',
                OLD.assignment_state, NEW.assignment_state
                USING ERRCODE = '23514';
        END IF;

        v_user_id := OLD.user_id;
        v_membership_id := OLD.membership_id;
    END IF;

    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended(
            'hudoorak:identity:user:' || v_user_id::TEXT,
            20261215
        )
    );
    PERFORM 1 FROM identity.users WHERE user_id = v_user_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'RoleAssignment User does not exist'
            USING ERRCODE = '23503';
    END IF;

    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended(
            'hudoorak:identity:membership:' || v_membership_id::TEXT,
            20261215
        )
    );

    SELECT membership_state,scope_type
    INTO v_membership_state,v_membership_scope
    FROM identity.memberships
    WHERE membership_id = v_membership_id AND user_id = v_user_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'RoleAssignment does not reference a Membership owned by the User'
            USING ERRCODE = '23503';
    END IF;

    IF NEW.last_changed_by_user_id IS NULL OR NEW.last_changed_by_user_id = NEW.user_id THEN
        RAISE EXCEPTION 'RoleAssignment change actor is missing or is the target User'
            USING ERRCODE = '23514';
    END IF;

    IF NEW.requested_by_user_id = NEW.user_id
       OR (NEW.approved_by_user_id IS NOT NULL
           AND (NEW.approved_by_user_id = NEW.user_id
                OR NEW.approved_by_user_id = NEW.requested_by_user_id)) THEN
        RAISE EXCEPTION 'self-approval or same requester/approver is forbidden'
            USING ERRCODE = '23514';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM security_trial.role_template_scope_compatibility sc
        WHERE sc.role_template_id = NEW.role_template_id
          AND sc.scope_type = v_membership_scope
    ) THEN
        RAISE EXCEPTION 'RoleTemplate is incompatible with Membership scope'
            USING ERRCODE = '23514';
    END IF;

    IF NEW.assignment_state = 'active' THEN
        IF v_membership_state <> 'active' THEN
            RAISE EXCEPTION 'RoleAssignment cannot be active under a non-active Membership'
                USING ERRCODE = '23514';
        END IF;

        SELECT template_state INTO v_template_state
        FROM security_trial.role_templates
        WHERE role_template_id = NEW.role_template_id;

        IF v_template_state <> 'published' THEN
            RAISE EXCEPTION 'only a published RoleTemplate can be activated'
                USING ERRCODE = '23514';
        END IF;

        IF NOT EXISTS (
            SELECT 1 FROM security_trial.role_policy_versions
            WHERE policy_version_id = NEW.policy_version_id
              AND policy_state = 'published'
        ) THEN
            RAISE EXCEPTION 'only a published role policy version can be used'
                USING ERRCODE = '23514';
        END IF;
        NEW.first_activated_at := COALESCE(NEW.first_activated_at,CURRENT_TIMESTAMP);
        NEW.suspended_at := NULL;
        NEW.revoked_at := NULL;
        NEW.expired_at := NULL;
    ELSIF NEW.assignment_state = 'suspended' THEN
        NEW.suspended_at := CURRENT_TIMESTAMP;
        NEW.revoked_at := NULL;
        NEW.expired_at := NULL;
    ELSIF NEW.assignment_state = 'revoked' THEN
        NEW.revoked_at := CURRENT_TIMESTAMP;
        NEW.expired_at := NULL;
    ELSIF NEW.assignment_state = 'expired' THEN
        NEW.expired_at := CURRENT_TIMESTAMP;
        NEW.revoked_at := NULL;
    ELSIF NEW.assignment_state = 'pending' THEN
        NEW.first_activated_at := NULL;
        NEW.suspended_at := NULL;
        NEW.revoked_at := NULL;
        NEW.expired_at := NULL;
    END IF;

    IF NEW.assignment_state IN ('pending','active','suspended') THEN
        SELECT count(*) INTO v_current_count
        FROM security_trial.role_assignments
        WHERE membership_id = v_membership_id
          AND assignment_state IN ('pending','active','suspended')
          AND assignment_id <> COALESCE(NEW.assignment_id,'00000000-0000-0000-0000-000000000000'::UUID);

        IF v_current_count >= 2 THEN
            RAISE EXCEPTION 'pilot cap is two current RoleAssignments per Membership'
                USING ERRCODE = '23514';
        END IF;
    END IF;

    NEW.updated_at := CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_trial_role_assignment_guard
BEFORE INSERT OR UPDATE OR DELETE ON security_trial.role_assignments
FOR EACH ROW EXECUTE FUNCTION security_trial.lock_and_guard_role_assignment();

CREATE OR REPLACE FUNCTION security_trial.record_role_assignment_event()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_from_state TEXT;
BEGIN
    IF TG_OP = 'INSERT' THEN
        v_from_state := NULL;
    ELSE
        IF NEW.assignment_state = OLD.assignment_state THEN
            RETURN NEW;
        END IF;
        v_from_state := OLD.assignment_state;
    END IF;

    IF current_setting('security_trial.fail_assignment_event',TRUE) = 'on' THEN
        RAISE EXCEPTION 'synthetic assignment event write failure'
            USING ERRCODE = 'XX000';
    END IF;

    INSERT INTO security_trial.role_assignment_events (
        event_id,assignment_id,from_state,to_state,actor_user_id,reason_code
    )
    VALUES (
        gen_random_uuid(),NEW.assignment_id,v_from_state,NEW.assignment_state,
        NEW.last_changed_by_user_id,NEW.reason_code
    );

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_trial_role_assignment_event
AFTER INSERT OR UPDATE ON security_trial.role_assignments
FOR EACH ROW EXECUTE FUNCTION security_trial.record_role_assignment_event();

CREATE OR REPLACE FUNCTION security_trial.reject_assignment_event_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'RoleAssignment events are append-only'
        USING ERRCODE = '55000';
END;
$$;

CREATE TRIGGER trg_trial_assignment_event_immutable
BEFORE UPDATE OR DELETE ON security_trial.role_assignment_events
FOR EACH ROW EXECUTE FUNCTION security_trial.reject_assignment_event_mutation();

CREATE OR REPLACE FUNCTION security_trial.assert_exact_active_role_set(p_membership_id UUID)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_user_id UUID;
    v_org_id INTEGER;
    v_scope TEXT;
    v_membership_state TEXT;
    v_active_count INTEGER;
    v_policy_count INTEGER;
    v_policy_version_id UUID;
    v_combination_id UUID;
    v_approval_domain_count INTEGER;
    v_distinct_approver_count INTEGER;
    v_bad_multi_approval_count INTEGER;
BEGIN
    SELECT user_id,organization_id,scope_type,membership_state
    INTO v_user_id,v_org_id,v_scope,v_membership_state
    FROM identity.memberships
    WHERE membership_id = p_membership_id;

    IF NOT FOUND THEN
        RETURN;
    END IF;

    SELECT count(*),count(DISTINCT policy_version_id)
    INTO v_active_count,v_policy_count
    FROM security_trial.role_assignments
    WHERE membership_id = p_membership_id
      AND assignment_state = 'active';

    -- PostgreSQL has no min(uuid) aggregate. With exactly one distinct policy
    -- version, fetch that UUID directly after counting the distinct versions.
    IF v_policy_count = 1 THEN
        SELECT policy_version_id
        INTO v_policy_version_id
        FROM security_trial.role_assignments
        WHERE membership_id = p_membership_id
          AND assignment_state = 'active'
        LIMIT 1;
    ELSE
        v_policy_version_id := NULL;
    END IF;

    IF v_active_count = 0 THEN
        RETURN;
    END IF;

    IF v_membership_state <> 'active' THEN
        RAISE EXCEPTION 'active RoleAssignments require an active Membership'
            USING ERRCODE = '23514';
    END IF;

    IF v_active_count > 2 THEN
        RAISE EXCEPTION 'more than two active RoleAssignments are forbidden'
            USING ERRCODE = '23514';
    END IF;

    IF v_policy_count <> 1 THEN
        RAISE EXCEPTION 'all active RoleAssignments must use one policy version'
            USING ERRCODE = '23514';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM security_trial.role_policy_versions
        WHERE policy_version_id = v_policy_version_id
          AND policy_state = 'published'
    ) THEN
        RAISE EXCEPTION 'active RoleAssignments require a published policy version'
            USING ERRCODE = '23514';
    END IF;

    SELECT c.combination_id
    INTO v_combination_id
    FROM security_trial.role_combinations c
    WHERE c.policy_version_id = v_policy_version_id
      AND c.scope_type = v_scope
      AND c.combination_state = 'published'
      AND (
          SELECT count(*) FROM security_trial.role_combination_members cm
          WHERE cm.combination_id = c.combination_id
      ) = v_active_count
      AND NOT EXISTS (
          SELECT 1
          FROM security_trial.role_assignments ra
          WHERE ra.membership_id = p_membership_id
            AND ra.assignment_state = 'active'
            AND NOT EXISTS (
                SELECT 1 FROM security_trial.role_combination_members cm
                WHERE cm.combination_id = c.combination_id
                  AND cm.role_template_id = ra.role_template_id
            )
      )
      AND NOT EXISTS (
          SELECT 1
          FROM security_trial.role_combination_members cm
          WHERE cm.combination_id = c.combination_id
            AND NOT EXISTS (
                SELECT 1 FROM security_trial.role_assignments ra
                WHERE ra.membership_id = p_membership_id
                  AND ra.assignment_state = 'active'
                  AND ra.role_template_id = cm.role_template_id
            )
      )
      AND NOT EXISTS (
          SELECT 1
          FROM security_trial.role_incompatibilities ri
          WHERE ri.policy_version_id = v_policy_version_id
          AND EXISTS (
              SELECT 1 FROM security_trial.role_assignments ra
              WHERE ra.membership_id = p_membership_id
                AND ra.assignment_state = 'active'
                AND ra.role_template_id = ri.role_template_a_id
          )
          AND EXISTS (
              SELECT 1 FROM security_trial.role_assignments rb
              WHERE rb.membership_id = p_membership_id
                AND rb.assignment_state = 'active'
                AND rb.role_template_id = ri.role_template_b_id
          )
      )
    LIMIT 1;

    IF v_combination_id IS NULL THEN
        RAISE EXCEPTION 'complete active RoleTemplate set does not match a published exact RoleCombination'
            USING ERRCODE = '23514';
    END IF;

    SELECT count(DISTINCT approval_domain),count(DISTINCT approved_by_user_id)
    INTO v_approval_domain_count,v_distinct_approver_count
    FROM security_trial.role_combination_approvals
    WHERE combination_id = v_combination_id
      AND organization_id = v_org_id
      AND decision = 'approved'
      AND approval_domain IN ('institution_operations','security');

    IF v_approval_domain_count <> 2 OR v_distinct_approver_count <> 2 THEN
        RAISE EXCEPTION 'exact combination lacks distinct Institution Operations and Security approval'
            USING ERRCODE = '23514';
    END IF;

    IF v_active_count > 1 THEN
        SELECT count(*) INTO v_bad_multi_approval_count
        FROM security_trial.role_assignments ra
        WHERE ra.membership_id = p_membership_id
          AND ra.assignment_state = 'active'
          AND (
              ra.approved_by_user_id IS NULL
              OR ra.requested_by_user_id = ra.approved_by_user_id
              OR ra.approved_by_user_id = ra.user_id
              OR ra.requested_by_user_id = ra.user_id
          );

        IF v_bad_multi_approval_count > 0 THEN
            RAISE EXCEPTION 'multi-role assignment requires distinct non-target requester and approver'
                USING ERRCODE = '23514';
        END IF;
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION security_trial.deferred_role_set_check()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_membership_id UUID;
BEGIN
    v_membership_id := CASE WHEN TG_OP = 'DELETE' THEN OLD.membership_id ELSE NEW.membership_id END;
    PERFORM security_trial.assert_exact_active_role_set(v_membership_id);
    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER trg_trial_exact_role_set
AFTER INSERT OR UPDATE OR DELETE ON security_trial.role_assignments
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION security_trial.deferred_role_set_check();

CREATE TABLE private_identity.membership_lifecycle_events (
    event_seq BIGINT GENERATED ALWAYS AS IDENTITY UNIQUE,
    event_id UUID PRIMARY KEY,
    membership_id UUID NOT NULL REFERENCES identity.memberships(membership_id) ON DELETE RESTRICT,
    user_id UUID NOT NULL REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    from_state TEXT NOT NULL,
    to_state TEXT NOT NULL,
    actor_user_id UUID NOT NULL REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    reason_code TEXT NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
ALTER TABLE private_identity.membership_lifecycle_events
    OWNER TO hudoorak_security_owner;

CREATE OR REPLACE FUNCTION private_identity.reject_lifecycle_event_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $function$
BEGIN
    RAISE EXCEPTION 'Membership lifecycle events are append-only'
        USING ERRCODE = '55000';
END;
$function$;
ALTER FUNCTION private_identity.reject_lifecycle_event_mutation()
    OWNER TO hudoorak_security_owner;
REVOKE ALL ON FUNCTION private_identity.reject_lifecycle_event_mutation() FROM PUBLIC;

CREATE TRIGGER trg_trial_membership_lifecycle_event_immutable
BEFORE UPDATE OR DELETE ON private_identity.membership_lifecycle_events
FOR EACH ROW EXECUTE FUNCTION private_identity.reject_lifecycle_event_mutation();

CREATE OR REPLACE FUNCTION identity.transition_membership_state(
    p_membership_id UUID,
    p_new_state TEXT,
    p_reason_code TEXT
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
DECLARE
    v_user_id UUID;
    v_actor_user_id UUID;
    v_context_kind TEXT;
    v_context_organization_id INTEGER;
    v_context_branch_id INTEGER;
    v_context_scope_type TEXT;
    v_target_organization_id INTEGER;
    v_target_branch_id INTEGER;
    v_target_scope_type TEXT;
    v_current_state TEXT;
BEGIN
    IF session_user <> 'hudoorak_app' THEN
        RAISE EXCEPTION 'Membership transition is restricted to the direct application login'
            USING ERRCODE = '42501';
    END IF;

    IF NOT EXISTS (
        SELECT 1
          FROM pg_catalog.pg_locks
         WHERE locktype = 'advisory'
           AND pid = pg_catalog.pg_backend_pid()
           AND classid = 20261215::OID
           AND objid = 77001::OID
           AND objsubid = 2
           AND mode = 'ExclusiveLock'
           AND granted
    ) THEN
        RAISE EXCEPTION 'The exclusive platform lifecycle gate is required'
            USING ERRCODE = '42501';
    END IF;

    SELECT user_id, context_kind, organization_id, branch_id, scope_type
      INTO v_actor_user_id, v_context_kind, v_context_organization_id,
           v_context_branch_id, v_context_scope_type
      FROM private_auth.current_session_identity();
    IF NOT FOUND OR v_actor_user_id IS NULL THEN
        RAISE EXCEPTION 'A trusted Session capability is required'
            USING ERRCODE = '42501';
    END IF;

    SELECT m.user_id, m.organization_id, m.branch_id, m.scope_type, m.membership_state
      INTO v_user_id, v_target_organization_id, v_target_branch_id,
           v_target_scope_type, v_current_state
      FROM identity.memberships AS m
     WHERE m.membership_id = p_membership_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Membership does not exist' USING ERRCODE = '23503';
    END IF;

    IF v_context_kind = 'account_only' THEN
        IF NOT EXISTS (
            SELECT 1
              FROM security_trial.current_platform_permission_keys()
             WHERE permission_key = 'platform.memberships.manage'
        ) THEN
            RAISE EXCEPTION 'Platform Membership lifecycle permission is required'
                USING ERRCODE = '42501';
        END IF;
    ELSIF v_context_kind = 'tenant_membership' THEN
        IF NOT EXISTS (
            SELECT 1
              FROM security_trial.current_permission_keys()
             WHERE permission_key = 'identity.memberships.manage'
        ) THEN
            RAISE EXCEPTION 'Membership lifecycle permission is required'
                USING ERRCODE = '42501';
        END IF;
        IF v_context_organization_id IS DISTINCT FROM v_target_organization_id
           OR NOT (
               (v_context_scope_type = 'organization')
               OR (v_context_scope_type = 'branch'
                   AND v_target_scope_type = 'branch'
                   AND v_context_branch_id = v_target_branch_id)
           ) THEN
            RAISE EXCEPTION 'Membership target is outside the actor capability scope'
                USING ERRCODE = '42501';
        END IF;
    ELSE
        RAISE EXCEPTION 'This Session context cannot manage Memberships'
            USING ERRCODE = '42501';
    END IF;

    IF v_actor_user_id = v_user_id
       OR p_reason_code IS NULL
       OR pg_catalog.length(pg_catalog.btrim(p_reason_code)) NOT BETWEEN 1 AND 128 THEN
        RAISE EXCEPTION 'Membership transition actor and reason are invalid'
            USING ERRCODE = '23514';
    END IF;

    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended('hudoorak:identity:user:' || v_user_id::TEXT, 20261215)
    );
    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended('hudoorak:identity:membership:' || p_membership_id::TEXT, 20261215)
    );

    SELECT m.membership_state INTO v_current_state
      FROM identity.memberships AS m
     WHERE m.membership_id = p_membership_id AND m.user_id = v_user_id
     FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Membership owner changed or Membership disappeared'
            USING ERRCODE = '23503';
    END IF;

    IF p_new_state NOT IN ('active', 'suspended', 'ended') THEN
        RAISE EXCEPTION 'unsupported Membership target state'
            USING ERRCODE = '23514';
    END IF;

    IF NOT (
        (v_current_state = 'active' AND p_new_state IN ('suspended', 'ended'))
        OR (v_current_state = 'suspended' AND p_new_state IN ('active', 'ended'))
        OR (v_current_state = 'pending' AND p_new_state IN ('active', 'suspended', 'ended'))
    ) THEN
        RAISE EXCEPTION 'forbidden Membership transition: % -> %',
            v_current_state, p_new_state
            USING ERRCODE = '23514';
    END IF;

    PERFORM ra.assignment_id
      FROM security_trial.role_assignments AS ra
     WHERE ra.membership_id = p_membership_id
       AND ra.assignment_state IN ('pending', 'active', 'suspended')
     ORDER BY ra.assignment_id
     FOR UPDATE;

    INSERT INTO private_identity.membership_lifecycle_events (
        event_id, membership_id, user_id, from_state, to_state,
        actor_user_id, reason_code
    ) VALUES (
        pg_catalog.gen_random_uuid(), p_membership_id, v_user_id,
        v_current_state, p_new_state, v_actor_user_id, pg_catalog.btrim(p_reason_code)
    );

    UPDATE identity.memberships
       SET membership_state = p_new_state,
           ended_at = CASE
               WHEN p_new_state = 'ended' THEN pg_catalog.clock_timestamp()
               ELSE NULL
           END,
           updated_at = pg_catalog.clock_timestamp()
     WHERE membership_id = p_membership_id;

    IF p_new_state = 'suspended' THEN
        UPDATE security_trial.role_assignments
           SET assignment_state = 'suspended',
               last_changed_by_user_id = v_actor_user_id,
               reason_code = p_reason_code,
               updated_at = pg_catalog.clock_timestamp()
         WHERE membership_id = p_membership_id
           AND assignment_state = 'active';
    ELSIF p_new_state = 'ended' THEN
        UPDATE security_trial.role_assignments
           SET assignment_state = 'revoked',
               last_changed_by_user_id = v_actor_user_id,
               reason_code = p_reason_code,
               revoked_at = pg_catalog.clock_timestamp(),
               updated_at = pg_catalog.clock_timestamp()
         WHERE membership_id = p_membership_id
           AND assignment_state IN ('pending', 'active', 'suspended');
    END IF;
END;
$function$;

ALTER FUNCTION identity.transition_membership_state(UUID, TEXT, TEXT)
    OWNER TO hudoorak_security_fn_owner;
REVOKE ALL ON FUNCTION identity.transition_membership_state(UUID, TEXT, TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION identity.transition_membership_state(UUID, TEXT, TEXT)
    TO hudoorak_app;
REVOKE ALL ON FUNCTION identity.transition_membership_state(UUID, TEXT, TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION identity.transition_membership_state(UUID, TEXT, TEXT)
    TO hudoorak_app;

REVOKE ALL ON FUNCTION security_trial.lock_and_guard_role_assignment() FROM PUBLIC;
REVOKE ALL ON FUNCTION security_trial.record_role_assignment_event() FROM PUBLIC;
REVOKE ALL ON FUNCTION security_trial.assert_exact_active_role_set(UUID) FROM PUBLIC;
REVOKE ALL ON FUNCTION security_trial.deferred_role_set_check() FROM PUBLIC;

REVOKE ALL ON SCHEMA identity, tenant, security_trial FROM PUBLIC;
GRANT USAGE ON SCHEMA identity, security_trial TO hudoorak_app;
GRANT SELECT ON ALL TABLES IN SCHEMA security_trial TO hudoorak_app;
GRANT INSERT, UPDATE ON security_trial.role_assignments TO hudoorak_app;


-- Unified Bootstrap + Identity + RoleAssignment disposable proof layer.
-- This file intentionally reuses the canonical parent tables above; it does
-- not create shadow Users, Memberships, Sessions, Organizations or Branches.
CREATE SCHEMA private_auth AUTHORIZATION hudoorak_context_owner;
CREATE SCHEMA app_data AUTHORIZATION hudoorak_data_owner;

-- A logical restore deliberately excludes this row's data. A missing gate
-- means the destination is not admitted and all capability resolution fails closed.
CREATE TABLE private_auth.deployment_gate (
    singleton BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton IS TRUE),
    generation_id UUID NOT NULL,
    admission_state TEXT NOT NULL CHECK (admission_state IN ('blocked', 'active')),
    changed_at TIMESTAMPTZ NOT NULL DEFAULT pg_catalog.clock_timestamp()
);
ALTER TABLE private_auth.deployment_gate OWNER TO hudoorak_context_owner;
INSERT INTO private_auth.deployment_gate(singleton, generation_id, admission_state)
VALUES (TRUE, '70000000-0000-0000-0000-000000000001', 'active');

GRANT USAGE ON SCHEMA identity, tenant, private_auth TO hudoorak_bootstrap_fn_owner;
GRANT USAGE ON SCHEMA identity, tenant, private_auth TO hudoorak_context_fn_owner;
GRANT USAGE ON SCHEMA private_auth TO hudoorak_context_cleanup_fn_owner;
GRANT CREATE ON SCHEMA private_auth TO hudoorak_context_cleanup_fn_owner;
GRANT USAGE ON SCHEMA private_auth TO hudoorak_context_cleanup_executor;
GRANT USAGE ON SCHEMA private_auth TO hudoorak_restore_operator;
GRANT USAGE ON SCHEMA identity, tenant, private_auth, security_trial TO hudoorak_security_fn_owner;
GRANT USAGE ON SCHEMA identity, tenant, private_auth, app_data, security_trial TO hudoorak_app;
-- Schema visibility permits privilege introspection; private audit tables remain ungranted.
GRANT USAGE ON SCHEMA private_identity TO hudoorak_app;

CREATE TABLE private_auth.request_contexts (
    capability_id UUID PRIMARY KEY,
    backend_pid INTEGER NOT NULL,
    transaction_id XID8 NOT NULL,
    deployment_generation UUID NOT NULL,
    session_id UUID NOT NULL REFERENCES identity.sessions(session_id) ON DELETE RESTRICT,
    user_id UUID NOT NULL,
    context_kind TEXT NOT NULL CHECK (context_kind IN ('tenant_membership', 'account_only')),
    membership_id UUID NULL,
    scope_type TEXT NULL CHECK (scope_type IN ('organization', 'branch')),
    organization_id INTEGER NULL,
    branch_id INTEGER NULL,
    issued_at TIMESTAMPTZ NOT NULL DEFAULT pg_catalog.clock_timestamp(),
    UNIQUE (backend_pid, transaction_id),
    FOREIGN KEY (user_id, membership_id)
        REFERENCES identity.memberships(user_id, membership_id) ON DELETE RESTRICT,
    CONSTRAINT ck_request_context_shape CHECK (
        (context_kind = 'tenant_membership'
         AND membership_id IS NOT NULL
         AND scope_type IS NOT NULL
         AND organization_id IS NOT NULL
         AND ((scope_type = 'branch' AND branch_id IS NOT NULL)
              OR (scope_type = 'organization' AND branch_id IS NULL)))
        OR
        (context_kind = 'account_only'
         AND membership_id IS NULL
         AND scope_type IS NULL
         AND organization_id IS NULL
         AND branch_id IS NULL)
    )
);
ALTER TABLE private_auth.request_contexts OWNER TO hudoorak_context_owner;

CREATE TABLE app_data.attendance_records (
    attendance_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    organization_id INTEGER NOT NULL,
    branch_id INTEGER NOT NULL,
    event_label TEXT NOT NULL,
    FOREIGN KEY (organization_id, branch_id)
        REFERENCES tenant.branches(organization_id, id) ON DELETE RESTRICT
);
ALTER TABLE app_data.attendance_records OWNER TO hudoorak_data_owner;

-- FORCE RLS on canonical identity/tenant parents. Only the dedicated
-- SECURITY DEFINER owners can perform their narrow, fixed-purpose reads.
ALTER TABLE identity.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE identity.users FORCE ROW LEVEL SECURITY;
CREATE POLICY bootstrap_reads_users ON identity.users
    FOR SELECT TO hudoorak_bootstrap_fn_owner USING (true);
CREATE POLICY context_fn_reads_users ON identity.users
    FOR SELECT TO hudoorak_context_fn_owner USING (true);
CREATE POLICY security_fn_reads_users ON identity.users
    FOR SELECT TO hudoorak_security_fn_owner USING (true);

ALTER TABLE identity.memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE identity.memberships FORCE ROW LEVEL SECURITY;
CREATE POLICY bootstrap_reads_memberships ON identity.memberships
    FOR SELECT TO hudoorak_bootstrap_fn_owner USING (true);
CREATE POLICY security_fn_reads_memberships ON identity.memberships
    FOR ALL TO hudoorak_security_fn_owner USING (true) WITH CHECK (true);
CREATE POLICY context_fn_reads_memberships ON identity.memberships
    FOR SELECT TO hudoorak_context_fn_owner USING (true);

ALTER TABLE identity.sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE identity.sessions FORCE ROW LEVEL SECURITY;
CREATE POLICY bootstrap_reads_sessions ON identity.sessions
    FOR SELECT TO hudoorak_bootstrap_fn_owner USING (true);
CREATE POLICY security_fn_manages_sessions ON identity.sessions
    FOR ALL TO hudoorak_security_fn_owner USING (true) WITH CHECK (true);
CREATE POLICY context_fn_reads_sessions ON identity.sessions
    FOR SELECT TO hudoorak_context_fn_owner USING (true);

ALTER TABLE tenant.organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.organizations FORCE ROW LEVEL SECURITY;
CREATE POLICY bootstrap_reads_organizations ON tenant.organizations
    FOR SELECT TO hudoorak_bootstrap_fn_owner USING (true);
CREATE POLICY context_fn_reads_organizations ON tenant.organizations
    FOR SELECT TO hudoorak_context_fn_owner USING (true);

ALTER TABLE tenant.branches ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.branches FORCE ROW LEVEL SECURITY;
CREATE POLICY bootstrap_reads_branches ON tenant.branches
    FOR SELECT TO hudoorak_bootstrap_fn_owner USING (true);
CREATE POLICY context_fn_reads_branches ON tenant.branches
    FOR SELECT TO hudoorak_context_fn_owner USING (true);

ALTER TABLE private_auth.deployment_gate ENABLE ROW LEVEL SECURITY;
ALTER TABLE private_auth.deployment_gate FORCE ROW LEVEL SECURITY;
CREATE POLICY bootstrap_reads_deployment_gate ON private_auth.deployment_gate
    FOR SELECT TO hudoorak_bootstrap_fn_owner USING (true);
CREATE POLICY context_reads_deployment_gate ON private_auth.deployment_gate
    FOR SELECT TO hudoorak_context_fn_owner USING (true);
CREATE POLICY restore_manages_deployment_gate ON private_auth.deployment_gate
    FOR ALL TO hudoorak_restore_operator USING (true) WITH CHECK (true);

ALTER TABLE private_auth.request_contexts ENABLE ROW LEVEL SECURITY;
ALTER TABLE private_auth.request_contexts FORCE ROW LEVEL SECURITY;
CREATE POLICY bootstrap_inserts_request_context ON private_auth.request_contexts
    FOR INSERT TO hudoorak_bootstrap_fn_owner WITH CHECK (true);
CREATE POLICY context_reader_reads_request_context ON private_auth.request_contexts
    FOR SELECT TO hudoorak_context_fn_owner USING (true);
CREATE POLICY cleanup_reads_expired_request_contexts ON private_auth.request_contexts
    FOR SELECT TO hudoorak_context_cleanup_fn_owner
    USING (issued_at < pg_catalog.clock_timestamp() - INTERVAL '24 hours');
CREATE POLICY cleanup_deletes_expired_request_contexts ON private_auth.request_contexts
    FOR DELETE TO hudoorak_context_cleanup_fn_owner
    USING (issued_at < pg_catalog.clock_timestamp() - INTERVAL '24 hours');
CREATE POLICY restore_invalidates_request_contexts ON private_auth.request_contexts
    FOR DELETE TO hudoorak_restore_operator USING (true);

ALTER TABLE app_data.attendance_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE app_data.attendance_records FORCE ROW LEVEL SECURITY;
GRANT SELECT (user_id, account_state, credential_version)
    ON identity.users TO hudoorak_bootstrap_fn_owner;
GRANT SELECT (membership_id, user_id, scope_type, organization_id, branch_id,
              membership_state, ended_at)
    ON identity.memberships TO hudoorak_bootstrap_fn_owner;
GRANT SELECT (membership_id, user_id, scope_type, organization_id, branch_id,
              membership_state, ended_at)
    ON identity.memberships TO hudoorak_context_fn_owner;
GRANT SELECT (session_id, user_id, selected_context_kind, selected_membership_id,
              session_secret_digest, credential_version, context_version,
              idle_expires_at, absolute_expires_at, revoked_at, revocation_reason,
              secret_version, session_policy_version)
    ON identity.sessions TO hudoorak_bootstrap_fn_owner;
GRANT SELECT (organization_id, status) ON tenant.organizations TO hudoorak_bootstrap_fn_owner;
GRANT SELECT (organization_id, id, status) ON tenant.branches TO hudoorak_bootstrap_fn_owner;
GRANT INSERT (capability_id, backend_pid, transaction_id, deployment_generation,
              context_kind, session_id, user_id, membership_id, scope_type,
              organization_id, branch_id)
    ON private_auth.request_contexts TO hudoorak_bootstrap_fn_owner;
GRANT SELECT (singleton, generation_id, admission_state)
    ON private_auth.deployment_gate TO hudoorak_bootstrap_fn_owner, hudoorak_context_fn_owner;
GRANT SELECT, INSERT, UPDATE ON private_auth.deployment_gate TO hudoorak_restore_operator;
GRANT SELECT (capability_id, backend_pid, transaction_id, deployment_generation, context_kind,
              session_id, user_id, membership_id, scope_type, organization_id, branch_id)
    ON private_auth.request_contexts TO hudoorak_context_fn_owner;
GRANT SELECT (session_id, user_id, selected_context_kind, selected_membership_id,
              credential_version, idle_expires_at, absolute_expires_at, revoked_at, revocation_reason)
    ON identity.sessions TO hudoorak_context_fn_owner;
GRANT SELECT (user_id, account_state, credential_version) ON identity.users TO hudoorak_context_fn_owner;
GRANT SELECT (membership_id, user_id, membership_state, ended_at) ON identity.memberships TO hudoorak_context_fn_owner;
GRANT SELECT (organization_id, status) ON tenant.organizations TO hudoorak_context_fn_owner;
GRANT SELECT (organization_id, id, status) ON tenant.branches TO hudoorak_context_fn_owner;
GRANT SELECT (capability_id, issued_at) ON private_auth.request_contexts TO hudoorak_context_cleanup_fn_owner;
GRANT DELETE ON private_auth.request_contexts TO hudoorak_context_cleanup_fn_owner;
GRANT DELETE ON private_auth.request_contexts TO hudoorak_restore_operator;
GRANT SELECT ON app_data.attendance_records TO hudoorak_app;

CREATE FUNCTION identity.resolve_session_bootstrap(p_session_secret_digest BYTEA)
RETURNS TABLE (
    resolved_session_id UUID,
    resolved_user_id UUID,
    resolved_membership_id UUID,
    resolved_scope_type TEXT,
    resolved_organization_id INTEGER,
    resolved_branch_id INTEGER,
    resolved_context_version BIGINT,
    resolved_context_kind TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
DECLARE
    v_session_id UUID;
    v_user_id UUID;
    v_membership_id UUID;
    v_selected_context_kind TEXT;
    v_scope_type TEXT;
    v_organization_id INTEGER;
    v_branch_id INTEGER;
    v_context_version BIGINT;
    v_deployment_generation UUID;
    v_user_credential_version BIGINT;
    v_organization_status TEXT;
    v_branch_status TEXT;
    v_capability_id UUID;
    v_context_kind TEXT;
BEGIN
    IF session_user <> 'hudoorak_app'
       OR p_session_secret_digest IS NULL
       OR pg_catalog.octet_length(p_session_secret_digest) <> 32 THEN
        RETURN;
    END IF;

    SELECT g.generation_id INTO v_deployment_generation
      FROM private_auth.deployment_gate AS g
     WHERE g.singleton IS TRUE AND g.admission_state = 'active';
    IF NOT FOUND THEN RETURN; END IF;

    SELECT s.session_id, s.user_id, s.selected_membership_id, s.selected_context_kind
      INTO v_session_id, v_user_id, v_membership_id, v_selected_context_kind
      FROM identity.sessions AS s
     WHERE s.session_secret_digest = p_session_secret_digest
       AND s.selected_context_kind IN ('none', 'tenant_membership')
       AND s.revoked_at IS NULL AND s.revocation_reason IS NULL
       AND s.idle_expires_at > pg_catalog.clock_timestamp()
       AND s.absolute_expires_at > pg_catalog.clock_timestamp();
    IF NOT FOUND THEN RETURN; END IF;

    -- Shared lifecycle gate: ordinary Bootstrap can proceed concurrently, while
    -- global User/Organization/Branch state transitions take the exclusive gate.
    PERFORM pg_catalog.pg_advisory_xact_lock_shared(20261215, 77001);

    -- Global lock order: User -> Organization -> Branch -> Membership -> Session.
    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended('hudoorak:identity:user:' || v_user_id::TEXT, 20261215)
    );

    IF v_selected_context_kind = 'tenant_membership' THEN
        SELECT m.scope_type, m.organization_id, m.branch_id
          INTO v_scope_type, v_organization_id, v_branch_id
          FROM identity.memberships AS m
         WHERE m.membership_id = v_membership_id AND m.user_id = v_user_id;
        IF NOT FOUND THEN RETURN; END IF;

        PERFORM pg_catalog.pg_advisory_xact_lock(
            pg_catalog.hashtextextended('hudoorak:tenant:organization:' || v_organization_id::TEXT, 20261215)
        );
        IF v_scope_type = 'branch' THEN
            PERFORM pg_catalog.pg_advisory_xact_lock(
                pg_catalog.hashtextextended('hudoorak:tenant:branch:' || v_organization_id::TEXT || ':' || v_branch_id::TEXT, 20261215)
            );
        ELSIF v_scope_type <> 'organization' OR v_branch_id IS NOT NULL THEN
            RETURN;
        END IF;
        PERFORM pg_catalog.pg_advisory_xact_lock(
            pg_catalog.hashtextextended('hudoorak:identity:membership:' || v_membership_id::TEXT, 20261215)
        );
    ELSIF v_membership_id IS NOT NULL THEN
        RETURN;
    END IF;

    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended('hudoorak:identity:session:' || v_session_id::TEXT, 20261215)
    );

    SELECT u.credential_version INTO v_user_credential_version
      FROM identity.users AS u
     WHERE u.user_id = v_user_id AND u.account_state = 'active'
;
    IF NOT FOUND THEN RETURN; END IF;

    SELECT s.context_version INTO v_context_version
      FROM identity.sessions AS s
     WHERE s.session_id = v_session_id AND s.user_id = v_user_id
       AND s.session_secret_digest = p_session_secret_digest
       AND s.selected_context_kind = v_selected_context_kind
       AND s.selected_membership_id IS NOT DISTINCT FROM v_membership_id
       AND s.revoked_at IS NULL AND s.revocation_reason IS NULL
       AND s.credential_version = v_user_credential_version
       AND s.secret_version > 0
       AND s.idle_expires_at > pg_catalog.clock_timestamp()
       AND s.absolute_expires_at > pg_catalog.clock_timestamp()
;
    IF NOT FOUND THEN RETURN; END IF;

    IF v_selected_context_kind = 'tenant_membership' THEN
        SELECT m.scope_type, m.organization_id, m.branch_id
          INTO v_scope_type, v_organization_id, v_branch_id
          FROM identity.memberships AS m
         WHERE m.membership_id = v_membership_id AND m.user_id = v_user_id
           AND m.membership_state = 'active' AND m.ended_at IS NULL
    ;
        IF NOT FOUND THEN RETURN; END IF;

        SELECT o.status INTO v_organization_status
          FROM tenant.organizations AS o
         WHERE o.organization_id = v_organization_id;
        IF NOT FOUND OR v_organization_status <> 'active' THEN RETURN; END IF;

        IF v_scope_type = 'branch' THEN
            SELECT b.status INTO v_branch_status
              FROM tenant.branches AS b
             WHERE b.organization_id = v_organization_id AND b.id = v_branch_id
        ;
            IF NOT FOUND OR v_branch_status <> 'active' THEN RETURN; END IF;
        ELSIF v_scope_type <> 'organization' OR v_branch_id IS NOT NULL THEN
            RETURN;
        END IF;
        v_context_kind := 'tenant_membership';
    ELSE
        v_membership_id := NULL;
        v_scope_type := NULL;
        v_organization_id := NULL;
        v_branch_id := NULL;
        v_context_kind := 'account_only';
    END IF;

    v_capability_id := pg_catalog.gen_random_uuid();
    BEGIN
        INSERT INTO private_auth.request_contexts (
            capability_id, backend_pid, transaction_id, deployment_generation,
            context_kind, session_id, user_id, membership_id, scope_type,
            organization_id, branch_id
        )
        VALUES (
            v_capability_id, pg_catalog.pg_backend_pid(), pg_catalog.pg_current_xact_id(),
            v_deployment_generation, v_context_kind, v_session_id, v_user_id,
            v_membership_id, v_scope_type, v_organization_id, v_branch_id
        );
    EXCEPTION WHEN unique_violation THEN
        RAISE EXCEPTION USING ERRCODE = '25001',
            MESSAGE = 'one identity context is already bound to this transaction';
    END;

    PERFORM pg_catalog.set_config('app.request_context_id', v_capability_id::TEXT, true);
    RETURN QUERY SELECT v_session_id, v_user_id, v_membership_id, v_scope_type,
                        v_organization_id, v_branch_id, v_context_version, v_context_kind;
END;
$function$;

ALTER FUNCTION identity.resolve_session_bootstrap(BYTEA) OWNER TO hudoorak_bootstrap_fn_owner;
REVOKE ALL ON FUNCTION identity.resolve_session_bootstrap(BYTEA) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION identity.resolve_session_bootstrap(BYTEA) TO hudoorak_app;

CREATE FUNCTION private_auth.current_request_context()
RETURNS TABLE (
    context_kind TEXT,
    user_id UUID,
    session_id UUID,
    membership_id UUID,
    scope_type TEXT,
    organization_id INTEGER,
    branch_id INTEGER
)
LANGUAGE SQL
VOLATILE
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
    SELECT c.context_kind, c.user_id, c.session_id, c.membership_id,
           c.scope_type, c.organization_id, c.branch_id
      FROM private_auth.request_contexts AS c
      JOIN private_auth.deployment_gate AS g
        ON g.singleton IS TRUE AND g.admission_state = 'active'
       AND g.generation_id = c.deployment_generation
      JOIN identity.sessions AS s
        ON s.session_id = c.session_id AND s.user_id = c.user_id
       AND s.revoked_at IS NULL AND s.revocation_reason IS NULL
       AND s.idle_expires_at > pg_catalog.clock_timestamp()
       AND s.absolute_expires_at > pg_catalog.clock_timestamp()
      JOIN identity.users AS u
        ON u.user_id = c.user_id AND u.account_state = 'active'
       AND u.credential_version = s.credential_version
      LEFT JOIN identity.memberships AS m
        ON m.user_id = c.user_id AND m.membership_id = c.membership_id
       AND m.membership_state = 'active' AND m.ended_at IS NULL
       AND m.organization_id = c.organization_id
       AND m.scope_type = c.scope_type
       AND m.branch_id IS NOT DISTINCT FROM c.branch_id
      LEFT JOIN tenant.organizations AS o
        ON o.organization_id = c.organization_id AND o.status = 'active'
      LEFT JOIN tenant.branches AS b
        ON b.organization_id = c.organization_id AND b.id = c.branch_id
       AND b.status = 'active'
     WHERE c.capability_id::TEXT =
               NULLIF(pg_catalog.current_setting('app.request_context_id', true), '')
       AND c.backend_pid = pg_catalog.pg_backend_pid()
       AND c.transaction_id = pg_catalog.pg_current_xact_id_if_assigned()
       AND (
           (c.context_kind = 'account_only' AND c.membership_id IS NULL
            AND c.scope_type IS NULL AND c.organization_id IS NULL AND c.branch_id IS NULL)
           OR
           (c.context_kind = 'tenant_membership' AND m.membership_id IS NOT NULL
            AND o.organization_id IS NOT NULL
            AND ((c.scope_type = 'branch' AND b.id IS NOT NULL)
                 OR (c.scope_type = 'organization' AND c.branch_id IS NULL)))
       )
     LIMIT 1
$function$;

ALTER FUNCTION private_auth.current_request_context() OWNER TO hudoorak_context_fn_owner;
REVOKE ALL ON FUNCTION private_auth.current_request_context() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION private_auth.current_request_context() TO hudoorak_app;

CREATE FUNCTION private_auth.current_account_context()
RETURNS TABLE (user_id UUID, session_id UUID)
LANGUAGE SQL
VOLATILE
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
    SELECT c.user_id, c.session_id
      FROM private_auth.request_contexts AS c
      JOIN private_auth.current_request_context() AS trusted
        ON trusted.context_kind = 'account_only'
     WHERE c.context_kind = 'account_only'
       AND c.capability_id::TEXT =
           NULLIF(pg_catalog.current_setting('app.request_context_id', true), '')
       AND c.backend_pid = pg_catalog.pg_backend_pid()
       AND c.transaction_id = pg_catalog.pg_current_xact_id_if_assigned()
     LIMIT 1
$function$;

ALTER FUNCTION private_auth.current_account_context() OWNER TO hudoorak_context_fn_owner;
REVOKE ALL ON FUNCTION private_auth.current_account_context() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION private_auth.current_account_context() TO hudoorak_app;

CREATE FUNCTION private_auth.current_session_identity()
RETURNS TABLE (
    session_id UUID, user_id UUID, context_kind TEXT,
    organization_id INTEGER, branch_id INTEGER, membership_id UUID, scope_type TEXT
)
LANGUAGE SQL
VOLATILE
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
    SELECT c.session_id, c.user_id, c.context_kind,
           c.organization_id, c.branch_id, c.membership_id, c.scope_type
      FROM private_auth.request_contexts AS c
      JOIN private_auth.current_request_context() AS trusted ON true
     WHERE c.capability_id::TEXT =
           NULLIF(pg_catalog.current_setting('app.request_context_id', true), '')
       AND c.backend_pid = pg_catalog.pg_backend_pid()
       AND c.transaction_id = pg_catalog.pg_current_xact_id_if_assigned()
     LIMIT 1
$function$;

ALTER FUNCTION private_auth.current_session_identity() OWNER TO hudoorak_context_fn_owner;
REVOKE ALL ON FUNCTION private_auth.current_session_identity() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION private_auth.current_session_identity()
    TO hudoorak_app, hudoorak_security_fn_owner;


CREATE FUNCTION identity.rotate_current_session_secret(
    p_current_secret_digest BYTEA,
    p_current_csrf_digest BYTEA,
    p_new_secret_digest BYTEA,
    p_new_csrf_digest BYTEA
)
RETURNS TABLE (rotated_session_id UUID, rotated_secret_version BIGINT)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
DECLARE
    v_session_id UUID;
    v_user_id UUID;
    v_context_kind TEXT;
    v_organization_id INTEGER;
    v_branch_id INTEGER;
    v_membership_id UUID;
    v_scope_type TEXT;
    v_updated_version BIGINT;
BEGIN
    IF session_user <> 'hudoorak_app'
       OR p_current_secret_digest IS NULL OR pg_catalog.octet_length(p_current_secret_digest) <> 32
       OR p_current_csrf_digest IS NULL OR pg_catalog.octet_length(p_current_csrf_digest) <> 32
       OR p_new_secret_digest IS NULL OR pg_catalog.octet_length(p_new_secret_digest) <> 32
       OR p_new_csrf_digest IS NULL OR pg_catalog.octet_length(p_new_csrf_digest) <> 32
       OR p_current_secret_digest = p_new_secret_digest THEN
        RETURN;
    END IF;

    SELECT identity.session_id, identity.user_id, identity.context_kind,
           identity.organization_id, identity.branch_id,
           identity.membership_id, identity.scope_type
      INTO v_session_id, v_user_id, v_context_kind,
           v_organization_id, v_branch_id, v_membership_id, v_scope_type
      FROM private_auth.current_session_identity() AS identity;
    IF NOT FOUND THEN RETURN; END IF;

    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended('hudoorak:identity:user:' || v_user_id::TEXT, 20261215)
    );
    IF v_context_kind = 'tenant_membership' THEN
        PERFORM pg_catalog.pg_advisory_xact_lock(
            pg_catalog.hashtextextended(
                'hudoorak:tenant:organization:' || v_organization_id::TEXT,
                20261215
            )
        );
        IF v_scope_type = 'branch' THEN
            PERFORM pg_catalog.pg_advisory_xact_lock(
                pg_catalog.hashtextextended(
                    'hudoorak:tenant:branch:' || v_organization_id::TEXT || ':' || v_branch_id::TEXT,
                    20261215
                )
            );
        END IF;
        PERFORM pg_catalog.pg_advisory_xact_lock(
            pg_catalog.hashtextextended(
                'hudoorak:identity:membership:' || v_membership_id::TEXT,
                20261215
            )
        );
    END IF;
    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended('hudoorak:identity:session:' || v_session_id::TEXT, 20261215)
    );

    UPDATE identity.sessions AS s
       SET session_secret_digest = p_new_secret_digest,
           csrf_token_digest = p_new_csrf_digest,
           secret_version = s.secret_version + 1,
           last_secret_rotated_at = pg_catalog.clock_timestamp(),
           updated_at = pg_catalog.clock_timestamp()
     WHERE s.session_id = v_session_id
       AND s.user_id = v_user_id
       AND s.session_secret_digest = p_current_secret_digest
       AND s.csrf_token_digest = p_current_csrf_digest
       AND s.revoked_at IS NULL
       AND s.revocation_reason IS NULL
       AND s.idle_expires_at > pg_catalog.clock_timestamp()
       AND s.absolute_expires_at > pg_catalog.clock_timestamp()
    RETURNING s.secret_version INTO v_updated_version;

    IF NOT FOUND THEN RETURN; END IF;
    RETURN QUERY SELECT v_session_id, v_updated_version;
END;
$function$;

ALTER FUNCTION identity.rotate_current_session_secret(BYTEA, BYTEA, BYTEA, BYTEA)
    OWNER TO hudoorak_security_fn_owner;

CREATE FUNCTION identity.revoke_current_session(
    p_current_secret_digest BYTEA,
    p_current_csrf_digest BYTEA,
    p_reason_code TEXT
)
RETURNS TABLE (revoked_session_id UUID, revoked_at TIMESTAMPTZ)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
DECLARE
    v_session_id UUID;
    v_user_id UUID;
    v_context_kind TEXT;
    v_organization_id INTEGER;
    v_branch_id INTEGER;
    v_membership_id UUID;
    v_scope_type TEXT;
    v_revoked_at TIMESTAMPTZ;
BEGIN
    IF session_user <> 'hudoorak_app'
       OR p_current_secret_digest IS NULL OR pg_catalog.octet_length(p_current_secret_digest) <> 32
       OR p_current_csrf_digest IS NULL OR pg_catalog.octet_length(p_current_csrf_digest) <> 32
       OR p_reason_code IS NULL OR pg_catalog.length(pg_catalog.btrim(p_reason_code)) = 0
       OR pg_catalog.length(p_reason_code) > 64 THEN
        RETURN;
    END IF;

    SELECT identity.session_id, identity.user_id, identity.context_kind,
           identity.organization_id, identity.branch_id,
           identity.membership_id, identity.scope_type
      INTO v_session_id, v_user_id, v_context_kind,
           v_organization_id, v_branch_id, v_membership_id, v_scope_type
      FROM private_auth.current_session_identity() AS identity;
    IF NOT FOUND THEN RETURN; END IF;

    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended('hudoorak:identity:user:' || v_user_id::TEXT, 20261215)
    );
    IF v_context_kind = 'tenant_membership' THEN
        PERFORM pg_catalog.pg_advisory_xact_lock(
            pg_catalog.hashtextextended('hudoorak:tenant:organization:' || v_organization_id::TEXT, 20261215)
        );
        IF v_scope_type = 'branch' THEN
            PERFORM pg_catalog.pg_advisory_xact_lock(
                pg_catalog.hashtextextended('hudoorak:tenant:branch:' || v_organization_id::TEXT || ':' || v_branch_id::TEXT, 20261215)
            );
        END IF;
        PERFORM pg_catalog.pg_advisory_xact_lock(
            pg_catalog.hashtextextended('hudoorak:identity:membership:' || v_membership_id::TEXT, 20261215)
        );
    END IF;
    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended('hudoorak:identity:session:' || v_session_id::TEXT, 20261215)
    );

    UPDATE identity.sessions AS s
       SET revoked_at = pg_catalog.clock_timestamp(),
           revocation_reason = p_reason_code,
           updated_at = pg_catalog.clock_timestamp()
     WHERE s.session_id = v_session_id
       AND s.user_id = v_user_id
       AND s.session_secret_digest = p_current_secret_digest
       AND s.csrf_token_digest = p_current_csrf_digest
       AND s.revoked_at IS NULL
       AND s.revocation_reason IS NULL
       AND s.idle_expires_at > pg_catalog.clock_timestamp()
       AND s.absolute_expires_at > pg_catalog.clock_timestamp()
    RETURNING s.revoked_at INTO v_revoked_at;

    IF NOT FOUND THEN RETURN; END IF;
    RETURN QUERY SELECT v_session_id, v_revoked_at;
END;
$function$;

ALTER FUNCTION identity.revoke_current_session(BYTEA, BYTEA, TEXT)
    OWNER TO hudoorak_security_fn_owner;
REVOKE ALL ON FUNCTION identity.revoke_current_session(BYTEA, BYTEA, TEXT)
    FROM PUBLIC;
GRANT EXECUTE ON FUNCTION identity.revoke_current_session(BYTEA, BYTEA, TEXT)
    TO hudoorak_app;


REVOKE ALL ON FUNCTION identity.rotate_current_session_secret(BYTEA, BYTEA, BYTEA, BYTEA)
    FROM PUBLIC;
GRANT EXECUTE ON FUNCTION identity.rotate_current_session_secret(BYTEA, BYTEA, BYTEA, BYTEA)
    TO hudoorak_app;



-- Test-only cleanup proof. The 24-hour threshold and 10-row hard ceiling
-- are disposable-fixture constants, not approved production retention values.
CREATE FUNCTION private_auth.cleanup_expired_request_contexts(p_batch_size INTEGER DEFAULT 10)
RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
DECLARE
    v_deleted_count INTEGER;
BEGIN
    IF p_batch_size IS NULL OR p_batch_size < 1 OR p_batch_size > 10 THEN
        RAISE EXCEPTION 'cleanup batch size must be between 1 and 10'
            USING ERRCODE = '22023';
    END IF;

    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended(
            'hudoorak:private_auth:request_contexts:cleanup',
            20261215
        )
    );

    WITH candidates AS (
        SELECT capability_id
        FROM private_auth.request_contexts
        WHERE issued_at < pg_catalog.clock_timestamp() - INTERVAL '24 hours'
        ORDER BY issued_at, capability_id
        LIMIT p_batch_size
    ),
    deleted AS (
        DELETE FROM private_auth.request_contexts AS context
        USING candidates
        WHERE context.capability_id = candidates.capability_id
        RETURNING 1
    )
    SELECT pg_catalog.count(*)::INTEGER
      INTO v_deleted_count
      FROM deleted;

    RETURN v_deleted_count;
END;
$function$;

ALTER FUNCTION private_auth.cleanup_expired_request_contexts(INTEGER)
    OWNER TO hudoorak_context_cleanup_fn_owner;
REVOKE CREATE ON SCHEMA private_auth FROM hudoorak_context_cleanup_fn_owner;
REVOKE ALL ON FUNCTION private_auth.cleanup_expired_request_contexts(INTEGER)
    FROM PUBLIC, hudoorak_app;
GRANT EXECUTE ON FUNCTION private_auth.cleanup_expired_request_contexts(INTEGER)
    TO hudoorak_context_cleanup_executor;

-- Resolve the target Membership through the same transaction/backend-bound
-- capability. A caller-controlled GUC alone can never authorize a row.
CREATE FUNCTION private_auth.role_assignment_target_in_current_branch(
    p_user_id UUID,
    p_membership_id UUID
)
RETURNS BOOLEAN
LANGUAGE SQL
VOLATILE
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
    SELECT EXISTS (
        SELECT 1
          FROM private_auth.request_contexts AS c
          JOIN identity.memberships AS m
            ON m.user_id = p_user_id
           AND m.membership_id = p_membership_id
         WHERE c.capability_id::TEXT =
                   NULLIF(pg_catalog.current_setting('app.request_context_id', true), '')
           AND c.backend_pid = pg_catalog.pg_backend_pid()
           AND c.transaction_id = pg_catalog.pg_current_xact_id_if_assigned()
           AND c.context_kind = 'tenant_membership'
           AND m.organization_id = c.organization_id
           AND m.membership_state = 'active'
           AND m.ended_at IS NULL
           AND (
               (c.scope_type = 'branch' AND m.scope_type = 'branch' AND m.branch_id = c.branch_id)
               OR (c.scope_type = 'organization')
           )
           AND EXISTS (
               SELECT 1 FROM private_auth.current_request_context() AS trusted
               WHERE trusted.context_kind = 'tenant_membership'
                 AND trusted.organization_id = c.organization_id
                 AND (
                     (trusted.scope_type = 'branch' AND trusted.branch_id = c.branch_id)
                     OR trusted.scope_type = 'organization'
                 )
           )
    )
$function$;

ALTER FUNCTION private_auth.role_assignment_target_in_current_branch(UUID, UUID)
    OWNER TO hudoorak_context_fn_owner;
REVOKE ALL ON FUNCTION private_auth.role_assignment_target_in_current_branch(UUID, UUID)
    FROM PUBLIC;
GRANT EXECUTE ON FUNCTION private_auth.role_assignment_target_in_current_branch(UUID, UUID)
    TO hudoorak_app;

-- FORCE RLS at the RoleAssignment table boundary. Application access is
-- tenant-limited to active target Memberships in the selected trusted Branch.
ALTER TABLE security_trial.role_assignments ENABLE ROW LEVEL SECURITY;
ALTER TABLE security_trial.role_assignments FORCE ROW LEVEL SECURITY;
CREATE POLICY role_assignment_selected_branch_boundary
    ON security_trial.role_assignments
    FOR ALL TO hudoorak_app
    USING (private_auth.role_assignment_target_in_current_branch(user_id, membership_id))
    WITH CHECK (private_auth.role_assignment_target_in_current_branch(user_id, membership_id));
-- Narrow SECURITY DEFINER lifecycle functions retain their required internal
-- state transitions; the application login does not inherit this policy.
CREATE POLICY role_assignment_security_lifecycle_functions
    ON security_trial.role_assignments
    FOR ALL TO hudoorak_security_fn_owner
    USING (true)
    WITH CHECK (true);

CREATE POLICY exact_selected_branch_attendance ON app_data.attendance_records
    FOR SELECT TO hudoorak_app
    USING (
        EXISTS (
            SELECT 1 FROM private_auth.current_request_context() AS trusted
            WHERE trusted.context_kind = 'tenant_membership'
              AND trusted.organization_id = attendance_records.organization_id
              AND (
                  (trusted.scope_type = 'branch' AND trusted.branch_id = attendance_records.branch_id)
                  OR trusted.scope_type = 'organization'
              )
        )
    );

REVOKE ALL ON SCHEMA private_auth, app_data FROM PUBLIC;
REVOKE ALL ON TABLE private_auth.request_contexts FROM PUBLIC, hudoorak_app;
REVOKE ALL ON TABLE app_data.attendance_records FROM PUBLIC;
REVOKE ALL ON FUNCTION identity.resolve_session_bootstrap(BYTEA) FROM PUBLIC;
REVOKE ALL ON FUNCTION private_auth.current_request_context() FROM PUBLIC;
REVOKE ALL ON SCHEMA identity, tenant, security_trial FROM PUBLIC;
GRANT USAGE ON SCHEMA identity, tenant, security_trial, private_auth, app_data TO hudoorak_app;
GRANT USAGE ON SCHEMA identity, tenant, private_auth TO hudoorak_bootstrap_fn_owner;
GRANT USAGE ON SCHEMA private_auth TO hudoorak_context_fn_owner;
GRANT USAGE ON SCHEMA identity, tenant, security_trial TO hudoorak_security_fn_owner;
GRANT SELECT ON app_data.attendance_records TO hudoorak_app;


-- Password login and verified Session issuance. This is disposable CI schema only.
-- Raw passwords and raw session/CSRF tokens never enter PostgreSQL.
CREATE TABLE identity.user_login_identifiers (
    identifier_id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    identifier_type TEXT NOT NULL CHECK (identifier_type IN ('email','phone')),
    identifier_normalized TEXT NOT NULL UNIQUE,
    verified_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_identity_login_identifier_canonical CHECK (
        identifier_normalized = pg_catalog.lower(pg_catalog.btrim(identifier_normalized))
        AND pg_catalog.length(identifier_normalized) BETWEEN 3 AND 254
    )
);
ALTER TABLE identity.user_login_identifiers OWNER TO hudoorak_identity_owner;

CREATE TABLE identity.user_credentials (
    user_id UUID PRIMARY KEY REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    password_hash TEXT NOT NULL CHECK (
        pg_catalog.length(password_hash) BETWEEN 64 AND 1024
        AND password_hash LIKE '$argon2id$%'
    ),
    credential_version BIGINT NOT NULL CHECK (credential_version > 0),
    password_changed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
ALTER TABLE identity.user_credentials OWNER TO hudoorak_identity_owner;

CREATE TABLE identity.session_audit_events (
    event_id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    session_id UUID NULL REFERENCES identity.sessions(session_id) ON DELETE RESTRICT,
    event_type TEXT NOT NULL CHECK (
        event_type IN ('login_succeeded','login_failed','session_revoked','session_rotated')
    ),
    identifier_digest BYTEA NULL CHECK (
        identifier_digest IS NULL OR pg_catalog.octet_length(identifier_digest) = 32
    ),
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
ALTER TABLE identity.session_audit_events OWNER TO hudoorak_identity_owner;

CREATE FUNCTION identity.lookup_login_credential(p_identifier TEXT)
RETURNS TABLE (
    resolved_user_id UUID,
    resolved_account_state TEXT,
    resolved_credential_version BIGINT,
    resolved_password_hash TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
BEGIN
    IF session_user <> 'hudoorak_app'
       OR p_identifier IS NULL
       OR pg_catalog.length(p_identifier) NOT BETWEEN 3 AND 254
       OR p_identifier <> pg_catalog.lower(pg_catalog.btrim(p_identifier)) THEN
        RETURN;
    END IF;

    RETURN QUERY
    SELECT u.user_id, u.account_state, u.credential_version, c.password_hash
      FROM identity.user_login_identifiers AS i
      JOIN identity.users AS u ON u.user_id = i.user_id
      JOIN identity.user_credentials AS c ON c.user_id = u.user_id
     WHERE i.identifier_normalized = p_identifier
       AND i.verified_at IS NOT NULL
       AND c.credential_version = u.credential_version;
END;
$function$;
ALTER FUNCTION identity.lookup_login_credential(TEXT)
    OWNER TO hudoorak_security_fn_owner;
REVOKE ALL ON FUNCTION identity.lookup_login_credential(TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION identity.lookup_login_credential(TEXT) TO hudoorak_app;

CREATE FUNCTION identity.issue_verified_session(
    p_user_id UUID,
    p_credential_version BIGINT,
    p_session_id UUID,
    p_session_secret_digest BYTEA,
    p_csrf_token_digest BYTEA,
    p_session_policy_version TEXT,
    p_idle_seconds INTEGER,
    p_absolute_seconds INTEGER,
    p_identifier_digest BYTEA
)
RETURNS TABLE (
    issued_session_id UUID,
    issued_idle_expires_at TIMESTAMPTZ,
    issued_absolute_expires_at TIMESTAMPTZ
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
DECLARE
    v_account_state TEXT;
    v_credential_version BIGINT;
    v_now TIMESTAMPTZ := pg_catalog.clock_timestamp();
BEGIN
    IF session_user <> 'hudoorak_app'
       OR p_user_id IS NULL
       OR p_credential_version IS NULL OR p_credential_version < 1
       OR p_session_id IS NULL
       OR p_session_secret_digest IS NULL OR pg_catalog.octet_length(p_session_secret_digest) <> 32
       OR p_csrf_token_digest IS NULL OR pg_catalog.octet_length(p_csrf_token_digest) <> 32
       OR p_session_policy_version IS NULL
       OR pg_catalog.length(pg_catalog.btrim(p_session_policy_version)) NOT BETWEEN 1 AND 64
       OR p_idle_seconds IS NULL OR p_idle_seconds NOT BETWEEN 60 AND 86400
       OR p_absolute_seconds IS NULL
       OR p_absolute_seconds NOT BETWEEN p_idle_seconds AND 2592000
       OR p_identifier_digest IS NULL OR pg_catalog.octet_length(p_identifier_digest) <> 32 THEN
        RETURN;
    END IF;

    -- Session issuance participates in the shared lifecycle gate so global
    -- state transitions drain both authenticated requests and login commits.
    PERFORM pg_catalog.pg_advisory_xact_lock_shared(20261215, 77001);

    -- Same User lock used by Bootstrap and lifecycle transitions.
    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended('hudoorak:identity:user:' || p_user_id::TEXT, 20261215)
    );

    SELECT u.account_state, u.credential_version
      INTO v_account_state, v_credential_version
      FROM identity.users AS u
     WHERE u.user_id = p_user_id
     FOR UPDATE;
    IF NOT FOUND
       OR v_account_state <> 'active'
       OR v_credential_version <> p_credential_version THEN
        RETURN;
    END IF;

    INSERT INTO identity.sessions (
        session_id, user_id, session_secret_digest, csrf_token_digest,
        credential_version, selected_context_kind, selected_membership_id,
        context_version, session_policy_version, issued_at, last_activity_at,
        idle_expires_at, absolute_expires_at, last_reauthenticated_at,
        last_secret_rotated_at, secret_version
    )
    VALUES (
        p_session_id, p_user_id, p_session_secret_digest, p_csrf_token_digest,
        v_credential_version, 'none', NULL, 0, p_session_policy_version,
        v_now, v_now, v_now + pg_catalog.make_interval(secs => p_idle_seconds),
        v_now + pg_catalog.make_interval(secs => p_absolute_seconds),
        v_now, v_now, 1
    );

    INSERT INTO identity.session_audit_events (
        event_id, user_id, session_id, event_type
    ) VALUES (
        pg_catalog.gen_random_uuid(), p_user_id, p_session_id, 'login_succeeded'
    );

    DELETE FROM identity.login_attempt_throttles
     WHERE identifier_digest = p_identifier_digest;

    RETURN QUERY
    SELECT p_session_id,
           v_now + pg_catalog.make_interval(secs => p_idle_seconds),
           v_now + pg_catalog.make_interval(secs => p_absolute_seconds);
END;
$function$;
ALTER FUNCTION identity.issue_verified_session(UUID, BIGINT, UUID, BYTEA, BYTEA, TEXT, INTEGER, INTEGER, BYTEA)
    OWNER TO hudoorak_security_fn_owner;
REVOKE ALL ON FUNCTION identity.issue_verified_session(UUID, BIGINT, UUID, BYTEA, BYTEA, TEXT, INTEGER, INTEGER, BYTEA)
    FROM PUBLIC;
GRANT EXECUTE ON FUNCTION identity.issue_verified_session(UUID, BIGINT, UUID, BYTEA, BYTEA, TEXT, INTEGER, INTEGER, BYTEA)
    TO hudoorak_app;

GRANT SELECT (user_id, account_state, credential_version)
    ON identity.users TO hudoorak_security_fn_owner;
GRANT SELECT ON identity.user_login_identifiers, identity.user_credentials
    TO hudoorak_security_fn_owner;
GRANT INSERT ON identity.sessions TO hudoorak_security_fn_owner;
GRANT INSERT ON identity.session_audit_events TO hudoorak_security_fn_owner;
GRANT USAGE ON SCHEMA identity TO hudoorak_security_fn_owner;


-- Resolve permissions only from the transaction-bound, database-issued Membership context.
CREATE FUNCTION security_trial.current_permission_keys()
RETURNS TABLE (permission_key TEXT)
LANGUAGE plpgsql
VOLATILE
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
BEGIN
    IF session_user <> 'hudoorak_app' THEN
        RETURN;
    END IF;

    RETURN QUERY
    SELECT DISTINCT p.permission_key
      FROM private_auth.current_request_context() AS ctx
      JOIN identity.memberships AS m
        ON m.membership_id = ctx.membership_id
       AND m.user_id = ctx.user_id
      JOIN security_trial.role_assignments AS ra
        ON ra.membership_id = m.membership_id
       AND ra.user_id = m.user_id
       AND ra.assignment_state = 'active'
      JOIN security_trial.role_templates AS rt
        ON rt.role_template_id = ra.role_template_id
       AND rt.template_state = 'published'
      JOIN security_trial.role_policy_versions AS pv
        ON pv.policy_version_id = ra.policy_version_id
       AND pv.policy_state = 'published'
      JOIN security_trial.role_template_permissions AS rtp
        ON rtp.role_template_id = rt.role_template_id
      JOIN security_trial.permissions AS p
        ON p.permission_id = rtp.permission_id
       AND p.permission_state = 'published'
      JOIN security_trial.role_template_scope_compatibility AS compatibility
        ON compatibility.role_template_id = rt.role_template_id
       AND compatibility.scope_type = m.scope_type
     WHERE ctx.context_kind = 'tenant_membership'
       AND ctx.membership_id IS NOT NULL
       AND ctx.organization_id = m.organization_id
       AND ctx.scope_type = m.scope_type
       AND ctx.branch_id IS NOT DISTINCT FROM m.branch_id
       AND (
           (m.scope_type = 'branch' AND p.scope_kind IN ('BRANCH','SELF','ASSIGNED_RESOURCE'))
           OR
           (m.scope_type = 'organization' AND p.scope_kind IN ('ORGANIZATION','SELF','ASSIGNED_RESOURCE'))
       );
END;
$function$;
ALTER FUNCTION security_trial.current_permission_keys()
    OWNER TO hudoorak_security_fn_owner;
REVOKE ALL ON FUNCTION security_trial.current_permission_keys() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION security_trial.current_permission_keys() TO hudoorak_app;
GRANT EXECUTE ON FUNCTION private_auth.current_request_context()
    TO hudoorak_security_fn_owner;


-- Platform grants are deliberately separate from tenant Membership RoleAssignments.
-- A normal account-only Session has no platform authority unless a grant exists here.
CREATE TABLE security_trial.platform_admin_grants (
    user_id UUID NOT NULL REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    permission_key TEXT NOT NULL REFERENCES security_trial.permissions(permission_key) ON DELETE RESTRICT,
    grant_state TEXT NOT NULL CHECK (grant_state IN ('active','suspended','revoked')),
    granted_by_user_id UUID NOT NULL REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    reason_code TEXT NOT NULL CHECK (pg_catalog.length(pg_catalog.btrim(reason_code)) BETWEEN 1 AND 128),
    granted_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, permission_key)
);
ALTER TABLE security_trial.platform_admin_grants OWNER TO hudoorak_security_owner;

CREATE TABLE private_identity.account_lifecycle_events (
    event_seq BIGINT GENERATED ALWAYS AS IDENTITY UNIQUE,
    event_id UUID PRIMARY KEY,
    actor_user_id UUID NOT NULL REFERENCES identity.users(user_id) ON DELETE RESTRICT,
    target_type TEXT NOT NULL CHECK (target_type IN ('USER','ORGANIZATION','BRANCH')),
    target_id TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('STATE_CHANGED','CREDENTIAL_RESET')),
    previous_state TEXT NULL,
    new_state TEXT NULL,
    reason TEXT NOT NULL CHECK (pg_catalog.length(pg_catalog.btrim(reason)) BETWEEN 1 AND 500),
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
ALTER TABLE private_identity.account_lifecycle_events OWNER TO hudoorak_security_owner;

CREATE TRIGGER trg_trial_account_lifecycle_event_immutable
BEFORE UPDATE OR DELETE ON private_identity.account_lifecycle_events
FOR EACH ROW EXECUTE FUNCTION private_identity.reject_lifecycle_event_mutation();

CREATE FUNCTION security_trial.current_platform_permission_keys()
RETURNS TABLE (permission_key TEXT)
LANGUAGE SQL
VOLATILE
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
    SELECT g.permission_key
      FROM private_auth.current_account_context() AS ctx
      JOIN identity.users AS u
        ON u.user_id = ctx.user_id AND u.account_state = 'active'
      JOIN security_trial.platform_admin_grants AS g
        ON g.user_id = ctx.user_id AND g.grant_state = 'active'
      JOIN security_trial.permissions AS p
        ON p.permission_key = g.permission_key
       AND p.permission_state = 'published'
       AND p.scope_kind = 'PLATFORM'
     WHERE session_user = 'hudoorak_app'
$function$;
ALTER FUNCTION security_trial.current_platform_permission_keys()
    OWNER TO hudoorak_security_fn_owner;
REVOKE ALL ON FUNCTION security_trial.current_platform_permission_keys() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION security_trial.current_platform_permission_keys()
    TO hudoorak_app;
GRANT EXECUTE ON FUNCTION private_auth.current_account_context()
    TO hudoorak_security_fn_owner;
GRANT SELECT ON security_trial.platform_admin_grants
    TO hudoorak_security_fn_owner;

CREATE FUNCTION identity.transition_user_state(
    p_target_user_id UUID,
    p_new_state TEXT,
    p_reason TEXT
)
RETURNS TABLE (
    target_user_id UUID,
    previous_state TEXT,
    new_state TEXT,
    new_credential_version BIGINT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
DECLARE
    v_actor_user_id UUID;
    v_old_state TEXT;
    v_new_version BIGINT;
    v_now TIMESTAMPTZ := pg_catalog.clock_timestamp();
BEGIN
    IF NOT EXISTS (
        SELECT 1
          FROM pg_catalog.pg_locks
         WHERE locktype = 'advisory'
           AND pid = pg_catalog.pg_backend_pid()
           AND classid = 20261215::OID
           AND objid = 77001::OID
           AND objsubid = 2
           AND mode = 'ExclusiveLock'
           AND granted
    ) THEN
        RETURN;
    END IF;

    IF session_user <> 'hudoorak_app'
       OR p_target_user_id IS NULL
       OR p_new_state NOT IN ('active','suspended','disabled')
       OR p_reason IS NULL
       OR pg_catalog.length(pg_catalog.btrim(p_reason)) NOT BETWEEN 1 AND 500 THEN
        RETURN;
    END IF;

    SELECT user_id INTO v_actor_user_id
      FROM private_auth.current_account_context();
    IF NOT FOUND OR v_actor_user_id = p_target_user_id THEN RETURN; END IF;

    IF NOT EXISTS (
        SELECT 1 FROM security_trial.current_platform_permission_keys()
        WHERE permission_key = 'platform.users.manage'
    ) THEN
        RETURN;
    END IF;

    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended('hudoorak:identity:user:' || p_target_user_id::TEXT, 20261215)
    );

    SELECT account_state INTO v_old_state
      FROM identity.users
     WHERE user_id = p_target_user_id
     FOR UPDATE;
    IF NOT FOUND OR v_old_state = p_new_state THEN RETURN; END IF;

    IF v_old_state = 'disabled' AND p_new_state = 'active' THEN
        RETURN;
    END IF;

    UPDATE identity.users
       SET account_state = p_new_state,
           credential_version = credential_version + 1,
           suspended_at = CASE WHEN p_new_state = 'suspended' THEN v_now ELSE NULL END,
           disabled_at = CASE WHEN p_new_state = 'disabled' THEN v_now ELSE NULL END,
           updated_at = v_now
     WHERE user_id = p_target_user_id
     RETURNING credential_version INTO v_new_version;

    UPDATE identity.user_credentials
       SET credential_version = v_new_version,
           updated_at = v_now
     WHERE user_id = p_target_user_id;

    UPDATE identity.sessions
       SET revoked_at = v_now,
           revocation_reason = 'USER_STATE_CHANGED',
           updated_at = v_now
     WHERE user_id = p_target_user_id
       AND revoked_at IS NULL
       AND revocation_reason IS NULL;

    INSERT INTO private_identity.account_lifecycle_events (
        event_id, actor_user_id, target_type, target_id, action,
        previous_state, new_state, reason, occurred_at
    ) VALUES (
        pg_catalog.gen_random_uuid(), v_actor_user_id, 'USER',
        p_target_user_id::TEXT, 'STATE_CHANGED',
        v_old_state, p_new_state, pg_catalog.btrim(p_reason), v_now
    );

    RETURN QUERY SELECT p_target_user_id, v_old_state, p_new_state, v_new_version;
END;
$function$;
ALTER FUNCTION identity.transition_user_state(UUID, TEXT, TEXT)
    OWNER TO hudoorak_security_fn_owner;
REVOKE ALL ON FUNCTION identity.transition_user_state(UUID, TEXT, TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION identity.transition_user_state(UUID, TEXT, TEXT)
    TO hudoorak_app;

CREATE FUNCTION identity.reset_user_password(
    p_target_user_id UUID,
    p_new_password_hash TEXT,
    p_reason TEXT
)
RETURNS TABLE (target_user_id UUID, new_credential_version BIGINT)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
DECLARE
    v_actor_user_id UUID;
    v_old_version BIGINT;
    v_new_version BIGINT;
    v_now TIMESTAMPTZ := pg_catalog.clock_timestamp();
BEGIN
    IF NOT EXISTS (
        SELECT 1
          FROM pg_catalog.pg_locks
         WHERE locktype = 'advisory'
           AND pid = pg_catalog.pg_backend_pid()
           AND classid = 20261215::OID
           AND objid = 77001::OID
           AND objsubid = 2
           AND mode = 'ExclusiveLock'
           AND granted
    ) THEN
        RETURN;
    END IF;

    IF session_user <> 'hudoorak_app'
       OR p_target_user_id IS NULL
       OR p_new_password_hash IS NULL
       OR pg_catalog.length(p_new_password_hash) NOT BETWEEN 64 AND 1024
       OR p_new_password_hash NOT LIKE '$argon2id$%'
       OR p_reason IS NULL
       OR pg_catalog.length(pg_catalog.btrim(p_reason)) NOT BETWEEN 1 AND 500 THEN
        RETURN;
    END IF;

    SELECT user_id INTO v_actor_user_id
      FROM private_auth.current_account_context();
    IF NOT FOUND OR v_actor_user_id = p_target_user_id THEN RETURN; END IF;

    IF NOT EXISTS (
        SELECT 1 FROM security_trial.current_platform_permission_keys()
        WHERE permission_key = 'platform.credentials.reset'
    ) THEN
        RETURN;
    END IF;

    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended('hudoorak:identity:user:' || p_target_user_id::TEXT, 20261215)
    );

    SELECT credential_version INTO v_old_version
      FROM identity.users
     WHERE user_id = p_target_user_id
     FOR UPDATE;
    IF NOT FOUND THEN RETURN; END IF;

    v_new_version := v_old_version + 1;
    UPDATE identity.users
       SET credential_version = v_new_version,
           updated_at = v_now
     WHERE user_id = p_target_user_id;

    UPDATE identity.user_credentials
       SET password_hash = p_new_password_hash,
           credential_version = v_new_version,
           password_changed_at = v_now,
           updated_at = v_now
     WHERE user_id = p_target_user_id;
    IF NOT FOUND THEN RETURN; END IF;

    UPDATE identity.sessions
       SET revoked_at = v_now,
           revocation_reason = 'CREDENTIAL_RESET',
           updated_at = v_now
     WHERE user_id = p_target_user_id
       AND revoked_at IS NULL
       AND revocation_reason IS NULL;

    INSERT INTO private_identity.account_lifecycle_events (
        event_id, actor_user_id, target_type, target_id, action,
        previous_state, new_state, reason, occurred_at
    ) VALUES (
        pg_catalog.gen_random_uuid(), v_actor_user_id, 'USER',
        p_target_user_id::TEXT, 'CREDENTIAL_RESET',
        v_old_version::TEXT, v_new_version::TEXT,
        pg_catalog.btrim(p_reason), v_now
    );

    RETURN QUERY SELECT p_target_user_id, v_new_version;
END;
$function$;
ALTER FUNCTION identity.reset_user_password(UUID, TEXT, TEXT)
    OWNER TO hudoorak_security_fn_owner;
REVOKE ALL ON FUNCTION identity.reset_user_password(UUID, TEXT, TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION identity.reset_user_password(UUID, TEXT, TEXT)
    TO hudoorak_app;

CREATE FUNCTION tenant.transition_organization_state(
    p_organization_id INTEGER,
    p_new_status TEXT,
    p_reason TEXT
)
RETURNS TABLE (organization_id INTEGER, previous_status TEXT, new_status TEXT)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
DECLARE
    v_actor_user_id UUID;
    v_old_status TEXT;
    v_now TIMESTAMPTZ := pg_catalog.clock_timestamp();
BEGIN
    IF NOT EXISTS (
        SELECT 1
          FROM pg_catalog.pg_locks
         WHERE locktype = 'advisory'
           AND pid = pg_catalog.pg_backend_pid()
           AND classid = 20261215::OID
           AND objid = 77001::OID
           AND objsubid = 2
           AND mode = 'ExclusiveLock'
           AND granted
    ) THEN
        RETURN;
    END IF;

    IF session_user <> 'hudoorak_app'
       OR p_organization_id IS NULL
       OR p_new_status NOT IN ('active','inactive','suspended')
       OR p_reason IS NULL
       OR pg_catalog.length(pg_catalog.btrim(p_reason)) NOT BETWEEN 1 AND 500 THEN
        RETURN;
    END IF;
    SELECT user_id INTO v_actor_user_id FROM private_auth.current_account_context();
    IF NOT FOUND THEN RETURN; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM security_trial.current_platform_permission_keys()
        WHERE permission_key = 'platform.organizations.manage'
    ) THEN RETURN; END IF;

    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended('hudoorak:tenant:organization:' || p_organization_id::TEXT, 20261215)
    );
    SELECT o.status INTO v_old_status
      FROM tenant.organizations AS o
     WHERE o.organization_id = p_organization_id
     FOR UPDATE OF o;
    IF NOT FOUND OR v_old_status = p_new_status THEN RETURN; END IF;

    UPDATE tenant.organizations AS o
       SET status = p_new_status
     WHERE o.organization_id = p_organization_id;

    INSERT INTO private_identity.account_lifecycle_events (
        event_id, actor_user_id, target_type, target_id, action,
        previous_state, new_state, reason, occurred_at
    ) VALUES (
        pg_catalog.gen_random_uuid(), v_actor_user_id, 'ORGANIZATION',
        p_organization_id::TEXT, 'STATE_CHANGED',
        v_old_status, p_new_status, pg_catalog.btrim(p_reason), v_now
    );
    RETURN QUERY SELECT p_organization_id, v_old_status, p_new_status;
END;
$function$;
ALTER FUNCTION tenant.transition_organization_state(INTEGER, TEXT, TEXT)
    OWNER TO hudoorak_security_fn_owner;
REVOKE ALL ON FUNCTION tenant.transition_organization_state(INTEGER, TEXT, TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tenant.transition_organization_state(INTEGER, TEXT, TEXT)
    TO hudoorak_app;

CREATE FUNCTION tenant.transition_branch_state(
    p_organization_id INTEGER,
    p_branch_id INTEGER,
    p_new_status TEXT,
    p_reason TEXT
)
RETURNS TABLE (organization_id INTEGER, branch_id INTEGER, previous_status TEXT, new_status TEXT)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
DECLARE
    v_actor_user_id UUID;
    v_old_status TEXT;
    v_now TIMESTAMPTZ := pg_catalog.clock_timestamp();
BEGIN
    IF NOT EXISTS (
        SELECT 1
          FROM pg_catalog.pg_locks
         WHERE locktype = 'advisory'
           AND pid = pg_catalog.pg_backend_pid()
           AND classid = 20261215::OID
           AND objid = 77001::OID
           AND objsubid = 2
           AND mode = 'ExclusiveLock'
           AND granted
    ) THEN
        RETURN;
    END IF;

    IF session_user <> 'hudoorak_app'
       OR p_organization_id IS NULL OR p_branch_id IS NULL
       OR p_new_status NOT IN ('active','inactive','suspended')
       OR p_reason IS NULL
       OR pg_catalog.length(pg_catalog.btrim(p_reason)) NOT BETWEEN 1 AND 500 THEN
        RETURN;
    END IF;
    SELECT user_id INTO v_actor_user_id FROM private_auth.current_account_context();
    IF NOT FOUND THEN RETURN; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM security_trial.current_platform_permission_keys()
        WHERE permission_key = 'platform.branches.manage'
    ) THEN RETURN; END IF;

    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended('hudoorak:tenant:organization:' || p_organization_id::TEXT, 20261215)
    );
    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended('hudoorak:tenant:branch:' || p_organization_id::TEXT || ':' || p_branch_id::TEXT, 20261215)
    );
    SELECT b.status INTO v_old_status
      FROM tenant.branches AS b
     WHERE b.organization_id = p_organization_id AND b.id = p_branch_id
     FOR UPDATE OF b;
    IF NOT FOUND OR v_old_status = p_new_status THEN RETURN; END IF;

    UPDATE tenant.branches AS b
       SET status = p_new_status
     WHERE b.organization_id = p_organization_id AND b.id = p_branch_id;

    INSERT INTO private_identity.account_lifecycle_events (
        event_id, actor_user_id, target_type, target_id, action,
        previous_state, new_state, reason, occurred_at
    ) VALUES (
        pg_catalog.gen_random_uuid(), v_actor_user_id, 'BRANCH',
        p_branch_id::TEXT, 'STATE_CHANGED',
        v_old_status, p_new_status, pg_catalog.btrim(p_reason), v_now
    );
    RETURN QUERY SELECT p_organization_id, p_branch_id, v_old_status, p_new_status;
END;
$function$;
ALTER FUNCTION tenant.transition_branch_state(INTEGER, INTEGER, TEXT, TEXT)
    OWNER TO hudoorak_security_fn_owner;
REVOKE ALL ON FUNCTION tenant.transition_branch_state(INTEGER, INTEGER, TEXT, TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tenant.transition_branch_state(INTEGER, INTEGER, TEXT, TEXT)
    TO hudoorak_app;

-- Exact, least-privilege column grants for the lifecycle SECURITY DEFINER owner.
GRANT SELECT (user_id, account_state, credential_version)
    ON identity.users TO hudoorak_security_fn_owner;
GRANT UPDATE (account_state, credential_version, suspended_at, disabled_at, updated_at)
    ON identity.users TO hudoorak_security_fn_owner;
GRANT UPDATE (password_hash, credential_version, password_changed_at, updated_at)
    ON identity.user_credentials TO hudoorak_security_fn_owner;
GRANT SELECT ON identity.user_credentials TO hudoorak_security_fn_owner;
GRANT UPDATE (revoked_at, revocation_reason, updated_at)
    ON identity.sessions TO hudoorak_security_fn_owner;
GRANT INSERT ON private_identity.account_lifecycle_events
    TO hudoorak_security_fn_owner;
GRANT SELECT (organization_id, status), UPDATE (status)
    ON tenant.organizations TO hudoorak_security_fn_owner;
GRANT SELECT (organization_id, id, status), UPDATE (status)
    ON tenant.branches TO hudoorak_security_fn_owner;
GRANT USAGE ON SCHEMA identity, tenant, private_identity, security_trial, private_auth
    TO hudoorak_security_fn_owner;

GRANT EXECUTE ON FUNCTION security_trial.current_platform_permission_keys()
    TO hudoorak_security_fn_owner;


CREATE FUNCTION private_auth.verify_current_csrf_digest(p_csrf_digest BYTEA)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
DECLARE
    v_session_id UUID;
BEGIN
    IF session_user <> 'hudoorak_app'
       OR p_csrf_digest IS NULL
       OR pg_catalog.octet_length(p_csrf_digest) <> 32 THEN
        RETURN FALSE;
    END IF;

    SELECT session_id INTO v_session_id
      FROM private_auth.current_session_identity();
    IF NOT FOUND THEN RETURN FALSE; END IF;

    RETURN EXISTS (
        SELECT 1
          FROM identity.sessions AS s
         WHERE s.session_id = v_session_id
           AND s.csrf_token_digest = p_csrf_digest
           AND s.revoked_at IS NULL
           AND s.revocation_reason IS NULL
           AND s.idle_expires_at > pg_catalog.clock_timestamp()
           AND s.absolute_expires_at > pg_catalog.clock_timestamp()
    );
END;
$function$;
ALTER FUNCTION private_auth.verify_current_csrf_digest(BYTEA)
    OWNER TO hudoorak_security_fn_owner;
REVOKE ALL ON FUNCTION private_auth.verify_current_csrf_digest(BYTEA) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION private_auth.verify_current_csrf_digest(BYTEA)
    TO hudoorak_app;
GRANT EXECUTE ON FUNCTION private_auth.current_session_identity()
    TO hudoorak_security_fn_owner;


-- Narrow RLS policies for the lifecycle SECURITY DEFINER owner. Grants alone
-- are insufficient because these canonical tables FORCE ROW LEVEL SECURITY.
CREATE POLICY security_fn_manages_users ON identity.users
    FOR UPDATE TO hudoorak_security_fn_owner
    USING (true) WITH CHECK (true);
CREATE POLICY security_fn_manages_organizations ON tenant.organizations
    FOR UPDATE TO hudoorak_security_fn_owner
    USING (true) WITH CHECK (true);
CREATE POLICY security_fn_manages_branches ON tenant.branches
    FOR UPDATE TO hudoorak_security_fn_owner
    USING (true) WITH CHECK (true);

CREATE POLICY security_fn_reads_organizations ON tenant.organizations
    FOR SELECT TO hudoorak_security_fn_owner USING (true);
CREATE POLICY security_fn_reads_branches ON tenant.branches
    FOR SELECT TO hudoorak_security_fn_owner USING (true);


CREATE TABLE identity.login_attempt_throttles (
    identifier_digest BYTEA PRIMARY KEY CHECK (pg_catalog.octet_length(identifier_digest) = 32),
    attempt_count INTEGER NOT NULL CHECK (attempt_count BETWEEN 0 AND 5),
    window_started_at TIMESTAMPTZ NOT NULL,
    blocked_until TIMESTAMPTZ NULL,
    updated_at TIMESTAMPTZ NOT NULL
);
ALTER TABLE identity.login_attempt_throttles OWNER TO hudoorak_identity_owner;

CREATE FUNCTION identity.begin_login_attempt(p_identifier_digest BYTEA)
RETURNS TABLE (is_blocked BOOLEAN, retry_after_seconds INTEGER)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
DECLARE
    v_count INTEGER;
    v_window_started_at TIMESTAMPTZ;
    v_blocked_until TIMESTAMPTZ;
    v_now TIMESTAMPTZ := pg_catalog.clock_timestamp();
BEGIN
    IF session_user <> 'hudoorak_app'
       OR p_identifier_digest IS NULL
       OR pg_catalog.octet_length(p_identifier_digest) <> 32 THEN
        RETURN QUERY SELECT TRUE, 900;
        RETURN;
    END IF;

    INSERT INTO identity.login_attempt_throttles (
        identifier_digest, attempt_count, window_started_at, blocked_until, updated_at
    ) VALUES (p_identifier_digest, 0, v_now, NULL, v_now)
    ON CONFLICT (identifier_digest) DO NOTHING;

    SELECT attempt_count, window_started_at, blocked_until
      INTO v_count, v_window_started_at, v_blocked_until
      FROM identity.login_attempt_throttles
     WHERE identifier_digest = p_identifier_digest
     FOR UPDATE;

    IF v_blocked_until IS NOT NULL AND v_blocked_until > v_now THEN
        RETURN QUERY SELECT TRUE,
            GREATEST(1, CEIL(EXTRACT(EPOCH FROM (v_blocked_until - v_now)))::INTEGER);
        RETURN;
    END IF;

    IF v_window_started_at <= v_now - INTERVAL '15 minutes' THEN
        v_count := 0;
        v_window_started_at := v_now;
    END IF;

    v_count := v_count + 1;
    IF v_count >= 5 THEN
        v_blocked_until := v_now + INTERVAL '15 minutes';
    ELSE
        v_blocked_until := NULL;
    END IF;

    UPDATE identity.login_attempt_throttles
       SET attempt_count = v_count,
           window_started_at = v_window_started_at,
           blocked_until = v_blocked_until,
           updated_at = v_now
     WHERE identifier_digest = p_identifier_digest;

    RETURN QUERY SELECT
        v_blocked_until IS NOT NULL,
        CASE
            WHEN v_blocked_until IS NULL THEN 0
            ELSE GREATEST(1, CEIL(EXTRACT(EPOCH FROM (v_blocked_until - v_now)))::INTEGER)
        END;
END;
$function$;
ALTER FUNCTION identity.begin_login_attempt(BYTEA)
    OWNER TO hudoorak_security_fn_owner;
REVOKE ALL ON FUNCTION identity.begin_login_attempt(BYTEA) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION identity.begin_login_attempt(BYTEA) TO hudoorak_app;

GRANT SELECT, INSERT, UPDATE, DELETE ON identity.login_attempt_throttles
    TO hudoorak_security_fn_owner;
GRANT USAGE ON SCHEMA identity TO hudoorak_security_fn_owner;


-- Credential, identifier, audit and throttle material is function-owner only.
ALTER TABLE identity.user_login_identifiers ENABLE ROW LEVEL SECURITY;
ALTER TABLE identity.user_login_identifiers FORCE ROW LEVEL SECURITY;
CREATE POLICY security_fn_manages_login_identifiers ON identity.user_login_identifiers
    FOR ALL TO hudoorak_security_fn_owner USING (true) WITH CHECK (true);

ALTER TABLE identity.user_credentials ENABLE ROW LEVEL SECURITY;
ALTER TABLE identity.user_credentials FORCE ROW LEVEL SECURITY;
CREATE POLICY security_fn_manages_user_credentials ON identity.user_credentials
    FOR ALL TO hudoorak_security_fn_owner USING (true) WITH CHECK (true);

ALTER TABLE identity.session_audit_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE identity.session_audit_events FORCE ROW LEVEL SECURITY;
CREATE POLICY security_fn_inserts_session_audit ON identity.session_audit_events
    FOR INSERT TO hudoorak_security_fn_owner WITH CHECK (true);

ALTER TABLE identity.login_attempt_throttles ENABLE ROW LEVEL SECURITY;
ALTER TABLE identity.login_attempt_throttles FORCE ROW LEVEL SECURITY;
CREATE POLICY security_fn_manages_login_throttles ON identity.login_attempt_throttles
    FOR ALL TO hudoorak_security_fn_owner USING (true) WITH CHECK (true);

GRANT SELECT (
    session_id, user_id, session_secret_digest, csrf_token_digest,
    credential_version, secret_version, revoked_at, revocation_reason,
    idle_expires_at, absolute_expires_at
) ON identity.sessions TO hudoorak_security_fn_owner;
GRANT UPDATE (
    session_secret_digest, csrf_token_digest, secret_version,
    last_secret_rotated_at, updated_at, revoked_at, revocation_reason
) ON identity.sessions TO hudoorak_security_fn_owner;


-- All security-definer RoleAssignment trigger entrypoints run as the bounded,
-- non-login function owner rather than the fixture superuser.
GRANT CREATE ON SCHEMA security_trial TO hudoorak_security_fn_owner;
ALTER FUNCTION security_trial.lock_and_guard_role_assignment()
    OWNER TO hudoorak_security_fn_owner;
ALTER FUNCTION security_trial.record_role_assignment_event()
    OWNER TO hudoorak_security_fn_owner;
ALTER FUNCTION security_trial.assert_exact_active_role_set(UUID)
    OWNER TO hudoorak_security_fn_owner;
ALTER FUNCTION security_trial.deferred_role_set_check()
    OWNER TO hudoorak_security_fn_owner;
REVOKE CREATE ON SCHEMA security_trial FROM hudoorak_security_fn_owner;
REVOKE ALL ON FUNCTION security_trial.lock_and_guard_role_assignment() FROM PUBLIC;
REVOKE ALL ON FUNCTION security_trial.record_role_assignment_event() FROM PUBLIC;
REVOKE ALL ON FUNCTION security_trial.assert_exact_active_role_set(UUID) FROM PUBLIC;
REVOKE ALL ON FUNCTION security_trial.deferred_role_set_check() FROM PUBLIC;

GRANT SELECT (
    membership_id, user_id, organization_id, branch_id, scope_type, membership_state, ended_at
) ON identity.memberships TO hudoorak_security_fn_owner;
GRANT UPDATE (membership_state, ended_at, updated_at)
    ON identity.memberships TO hudoorak_security_fn_owner;

GRANT USAGE, SELECT ON SEQUENCE
    security_trial.role_assignment_events_event_seq_seq,
    private_identity.membership_lifecycle_events_event_seq_seq,
    private_identity.account_lifecycle_events_event_seq_seq
TO hudoorak_security_fn_owner;

GRANT INSERT ON security_trial.role_assignment_events
    TO hudoorak_security_fn_owner;
ALTER TABLE security_trial.role_assignment_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE security_trial.role_assignment_events FORCE ROW LEVEL SECURITY;
CREATE POLICY security_fn_inserts_role_assignment_events
    ON security_trial.role_assignment_events
    FOR INSERT TO hudoorak_security_fn_owner
    WITH CHECK (true);

GRANT SELECT ON ALL TABLES IN SCHEMA security_trial
    TO hudoorak_security_fn_owner;
GRANT SELECT, INSERT, UPDATE ON security_trial.role_assignments
    TO hudoorak_security_fn_owner;

ALTER TABLE security_trial.platform_admin_grants ENABLE ROW LEVEL SECURITY;
ALTER TABLE security_trial.platform_admin_grants FORCE ROW LEVEL SECURITY;
CREATE POLICY security_fn_reads_platform_grants
    ON security_trial.platform_admin_grants
    FOR SELECT TO hudoorak_security_fn_owner
    USING (true);

ALTER TABLE private_identity.membership_lifecycle_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE private_identity.membership_lifecycle_events FORCE ROW LEVEL SECURITY;
CREATE POLICY security_fn_inserts_membership_lifecycle_events
    ON private_identity.membership_lifecycle_events
    FOR INSERT TO hudoorak_security_fn_owner
    WITH CHECK (true);

ALTER TABLE private_identity.account_lifecycle_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE private_identity.account_lifecycle_events FORCE ROW LEVEL SECURITY;
CREATE POLICY security_fn_inserts_account_lifecycle_events
    ON private_identity.account_lifecycle_events
    FOR INSERT TO hudoorak_security_fn_owner
    WITH CHECK (true);

GRANT INSERT ON private_identity.membership_lifecycle_events
    TO hudoorak_security_fn_owner;
