"""Create the global identity persistence tables.

Revision ID: 20261217_idn01
Revises: 20261214_perm01
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ExcludeConstraint


revision: str = "20261217_idn01"
down_revision: Union[str, Sequence[str], None] = "20261214_perm01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_IDENTITY_TABLES = ("users", "memberships", "identity_sessions", "user_contacts")


def _require_postgresql() -> None:
    if op.get_context().dialect.name != "postgresql":
        raise RuntimeError(
            "Global identity persistence is PostgreSQL-only. "
            "Do not advance the local SQLite prototype through this revision."
        )


def _preflight() -> None:
    # Use a server-side DO block so the same checks are emitted in Alembic's
    # offline SQL render and executed by a normal online migration.
    op.execute(
        """
        DO $hudoorak_identity_preflight$
        DECLARE
            v_revisions text[];
        BEGIN
            SELECT array_agg(version_num::text ORDER BY version_num::text)
              INTO v_revisions
              FROM public.alembic_version;

            IF v_revisions IS DISTINCT FROM ARRAY['20261214_perm01']::text[] THEN
                RAISE EXCEPTION
                    'Identity migration requires Alembic revision 20261214_perm01; found %',
                    COALESCE(v_revisions::text, '<none>');
            END IF;

            IF to_regclass('public.branches') IS NULL
               OR to_regclass('public.organizations') IS NULL THEN
                RAISE EXCEPTION
                    'Identity migration requires existing public.organizations and public.branches';
            END IF;

            IF to_regclass('public.users') IS NOT NULL
               OR to_regclass('public.memberships') IS NOT NULL
               OR to_regclass('public.identity_sessions') IS NOT NULL
               OR to_regclass('public.user_contacts') IS NOT NULL THEN
                RAISE EXCEPTION
                    'One or more identity tables already exist; refusing to adopt or overwrite a partial schema';
            END IF;

            IF NOT EXISTS (
                SELECT 1
                  FROM pg_constraint AS c
                 WHERE c.conrelid = 'public.branches'::regclass
                   AND c.conname = 'uq_branches_org_id_id'
                   AND c.contype = 'u'
                   AND (
                       SELECT array_agg(a.attname ORDER BY k.ordinality)
                         FROM unnest(c.conkey) WITH ORDINALITY AS k(attnum, ordinality)
                         JOIN pg_attribute AS a
                           ON a.attrelid = c.conrelid
                          AND a.attnum = k.attnum
                   ) = ARRAY['organization_id', 'id']::name[]
            ) THEN
                RAISE EXCEPTION
                    'Required Branch candidate key uq_branches_org_id_id(organization_id, id) is missing or differs';
            END IF;

            IF current_schema() IS DISTINCT FROM 'public'
               OR NOT (current_schemas(true) @> ARRAY['public']::name[]) THEN
                RAISE EXCEPTION
                    'Identity migration requires public to be the active and visible creation schema; current_schema=%',
                    current_schema();
            END IF;

            IF NOT has_schema_privilege(current_user, 'public', 'USAGE')
               OR NOT has_schema_privilege(current_user, 'public', 'CREATE') THEN
                RAISE EXCEPTION
                    'Effective migration role % requires USAGE and CREATE on schema public',
                    current_user;
            END IF;

            IF NOT EXISTS (
                SELECT 1
                  FROM pg_available_extensions
                 WHERE name = 'btree_gist'
            ) THEN
                RAISE EXCEPTION
                    'PostgreSQL server files for trusted extension btree_gist are unavailable';
            END IF;

            IF EXISTS (
                SELECT 1
                  FROM pg_extension AS e
                  JOIN pg_namespace AS n ON n.oid = e.extnamespace
                 WHERE e.extname = 'btree_gist'
                   AND n.nspname <> 'public'
            ) THEN
                RAISE EXCEPTION
                    'btree_gist is already installed outside public; refusing to relocate a shared extension';
            END IF;

            IF NOT EXISTS (
                SELECT 1
                  FROM pg_extension
                 WHERE extname = 'btree_gist'
            ) AND NOT has_database_privilege(
                current_user, current_database(), 'CREATE'
            ) THEN
                RAISE EXCEPTION
                    'Effective migration role % requires CREATE on database % to install trusted extension btree_gist',
                    current_user, current_database();
            END IF;
        END;
        $hudoorak_identity_preflight$
        """
    )


def _ensure_btree_gist() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public")
    op.execute(
        """
        DO $hudoorak_btree_gist_verify$
        DECLARE
            v_supported_types integer;
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                  FROM pg_extension AS e
                  JOIN pg_namespace AS n ON n.oid = e.extnamespace
                 WHERE e.extname = 'btree_gist'
                   AND n.nspname = 'public'
            ) THEN
                RAISE EXCEPTION
                    'btree_gist must be installed in schema public before Membership creation';
            END IF;

            SELECT count(DISTINCT opc.opcintype)
              INTO v_supported_types
              FROM pg_opclass AS opc
              JOIN pg_am AS am ON am.oid = opc.opcmethod
              JOIN pg_depend AS d
                ON d.classid = 'pg_opclass'::regclass
               AND d.objid = opc.oid
               AND d.refclassid = 'pg_extension'::regclass
               AND d.refobjid = (
                   SELECT oid FROM pg_extension WHERE extname = 'btree_gist'
               )
               AND d.deptype = 'e'
             WHERE am.amname = 'gist'
               AND opc.opcdefault
               AND opc.opcintype IN ('uuid'::regtype, 'integer'::regtype);

            IF v_supported_types <> 2 THEN
                RAISE EXCEPTION
                    'btree_gist must provide default GiST operator classes for UUID and INTEGER; found % of 2',
                    v_supported_types;
            END IF;

            RAISE NOTICE 'btree_gist version % is installed in public',
                (SELECT extversion FROM pg_extension WHERE extname = 'btree_gist');
        END;
        $hudoorak_btree_gist_verify$
        """
    )


def _verify_created_schema() -> None:
    op.execute(
        """
        DO $hudoorak_identity_verify$
        DECLARE
            v_expected record;
            v_exclusion_index oid;
        BEGIN
            IF to_regclass('public.users') IS NULL
               OR to_regclass('public.memberships') IS NULL
               OR to_regclass('public.identity_sessions') IS NULL
               OR to_regclass('public.user_contacts') IS NULL THEN
                RAISE EXCEPTION
                    'Identity migration did not create all four expected tables';
            END IF;

            FOR v_expected IN
                SELECT *
                  FROM (VALUES
                    ('users', 'ck_users_status'),
                    ('users', 'ck_users_active_requires_activation'),
                    ('users', 'ck_users_closed_timestamp'),
                    ('memberships', 'fk_memberships_user'),
                    ('memberships', 'fk_memberships_organization'),
                    ('memberships', 'fk_memberships_branch_same_organization'),
                    ('memberships', 'uq_memberships_user_id_id'),
                    ('memberships', 'ck_memberships_status'),
                    ('memberships', 'ck_memberships_ended_timestamp'),
                    ('memberships', 'ck_memberships_suspended_timestamp'),
                    ('identity_sessions', 'fk_identity_sessions_user'),
                    ('identity_sessions', 'fk_identity_sessions_selected_membership_same_user'),
                    ('identity_sessions', 'uq_identity_sessions_credential_hash'),
                    ('identity_sessions', 'ck_identity_sessions_context_version_positive'),
                    ('identity_sessions', 'ck_identity_sessions_assurance_context_nonempty'),
                    ('identity_sessions', 'ck_identity_sessions_credential_hash_sha256_length'),
                    ('identity_sessions', 'ck_identity_sessions_expiry_after_creation'),
                    ('identity_sessions', 'ck_identity_sessions_revocation_state'),
                    ('identity_sessions', 'ck_identity_sessions_status'),
                    ('user_contacts', 'fk_user_contacts_user'),
                    ('user_contacts', 'ck_user_contacts_channel'),
                    ('user_contacts', 'ck_user_contacts_primary_must_be_verified_current')
                  ) AS expected(table_name, constraint_name)
            LOOP
                IF NOT EXISTS (
                    SELECT 1
                      FROM pg_constraint AS c
                      JOIN pg_class AS t ON t.oid = c.conrelid
                      JOIN pg_namespace AS n ON n.oid = t.relnamespace
                     WHERE n.nspname = 'public'
                       AND t.relname = v_expected.table_name
                       AND c.conname = v_expected.constraint_name
                ) THEN
                    RAISE EXCEPTION
                        'Expected identity constraint %.% was not created',
                        v_expected.table_name, v_expected.constraint_name;
                END IF;
            END LOOP;

            SELECT c.conindid
              INTO v_exclusion_index
              FROM pg_constraint AS c
             WHERE c.conrelid = 'public.memberships'::regclass
               AND c.conname = 'excl_memberships_user_org_scope'
               AND c.contype = 'x';

            IF v_exclusion_index IS NULL OR NOT EXISTS (
                SELECT 1
                  FROM pg_index AS i
                  JOIN pg_class AS idx ON idx.oid = i.indexrelid
                  JOIN pg_am AS am ON am.oid = idx.relam
                 WHERE i.indexrelid = v_exclusion_index
                   AND i.indisvalid
                   AND am.amname = 'gist'
            ) THEN
                RAISE EXCEPTION
                    'Membership GiST exclusion constraint or its valid backing index is missing';
            END IF;

            IF to_regclass('public.ix_memberships_user_status') IS NULL
               OR to_regclass('public.ix_memberships_org_branch_status') IS NULL
               OR to_regclass('public.ix_identity_sessions_user_status_expiry') IS NULL
               OR to_regclass('public.uq_user_contacts_verified_email') IS NULL
               OR to_regclass('public.uq_user_contacts_verified_phone') IS NULL
               OR to_regclass('public.uq_user_contacts_primary_per_channel') IS NULL
               OR to_regclass('public.ix_user_contacts_user_channel') IS NULL THEN
                RAISE EXCEPTION
                    'One or more expected identity query or partial unique indexes are missing';
            END IF;
        END;
        $hudoorak_identity_verify$
        """
    )


def upgrade() -> None:
    _require_postgresql()
    _preflight()
    _ensure_btree_gist()

    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column("password_hash", sa.Text(), nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="users_pkey"),
        sa.CheckConstraint(
            "status IN ('pending', 'active', 'suspended', 'closed')",
            name="ck_users_status",
        ),
        sa.CheckConstraint(
            "status != 'active' OR activated_at IS NOT NULL",
            name="ck_users_active_requires_activation",
        ),
        sa.CheckConstraint(
            "(status = 'closed' AND closed_at IS NOT NULL) OR "
            "(status != 'closed' AND closed_at IS NULL)",
            name="ck_users_closed_timestamp",
        ),
    )

    op.create_table(
        "memberships",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("suspended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_reason", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="memberships_pkey"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_memberships_user",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_memberships_organization",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_memberships_branch_same_organization",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("user_id", "id", name="uq_memberships_user_id_id"),
        sa.CheckConstraint(
            "status IN ('active', 'suspended', 'ended')",
            name="ck_memberships_status",
        ),
        sa.CheckConstraint(
            "(status = 'ended' AND ended_at IS NOT NULL) OR "
            "(status != 'ended' AND ended_at IS NULL)",
            name="ck_memberships_ended_timestamp",
        ),
        sa.CheckConstraint(
            "(status = 'suspended' AND suspended_at IS NOT NULL) OR "
            "(status != 'suspended' AND suspended_at IS NULL)",
            name="ck_memberships_suspended_timestamp",
        ),
        ExcludeConstraint(
            ("user_id", "="),
            ("organization_id", "="),
            (
                sa.text(
                    "int8range(branch_id::bigint, branch_id::bigint + 1, '[)')"
                ),
                "&&",
            ),
            name="excl_memberships_user_org_scope",
            using="gist",
            where=sa.text("status IN ('active', 'suspended')"),
        ),
    )

    op.create_index(
        "ix_memberships_user_status",
        "memberships",
        ["user_id", "status"],
    )
    op.create_index(
        "ix_memberships_org_branch_status",
        "memberships",
        ["organization_id", "branch_id", "status"],
    )

    op.create_table(
        "identity_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("credential_hash", sa.LargeBinary(), nullable=False),
        sa.Column("assurance_context", sa.String(length=64), nullable=False),
        sa.Column("active_membership_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column(
            "context_version",
            sa.BigInteger(),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("device_summary", sa.String(length=255), nullable=True),
        sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="identity_sessions_pkey"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_identity_sessions_user",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "active_membership_id"],
            ["memberships.user_id", "memberships.id"],
            name="fk_identity_sessions_selected_membership_same_user",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "credential_hash", name="uq_identity_sessions_credential_hash"
        ),
        sa.CheckConstraint(
            "context_version >= 1",
            name="ck_identity_sessions_context_version_positive",
        ),
        sa.CheckConstraint(
            "assurance_context ~ '[^[:space:]]'",
            name="ck_identity_sessions_assurance_context_nonempty",
        ),
        sa.CheckConstraint(
            "length(credential_hash) = 32",
            name="ck_identity_sessions_credential_hash_sha256_length",
        ),
        sa.CheckConstraint(
            "expires_at > created_at",
            name="ck_identity_sessions_expiry_after_creation",
        ),
        sa.CheckConstraint(
            "(status = 'active' AND revoked_at IS NULL) OR "
            "(status = 'revoked' AND revoked_at IS NOT NULL)",
            name="ck_identity_sessions_revocation_state",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'revoked')",
            name="ck_identity_sessions_status",
        ),
    )
    op.create_index(
        "ix_identity_sessions_user_status_expiry",
        "identity_sessions",
        ["user_id", "status", "expires_at"],
    )

    op.create_table(
        "user_contacts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("channel", sa.String(length=10), nullable=False),
        sa.Column("value_raw", sa.String(length=320), nullable=False),
        sa.Column("value_normalized", sa.String(length=320), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "is_primary",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="user_contacts_pkey"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_user_contacts_user",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "channel IN ('email', 'phone')",
            name="ck_user_contacts_channel",
        ),
        sa.CheckConstraint(
            "is_primary = false OR (verified_at IS NOT NULL AND retired_at IS NULL)",
            name="ck_user_contacts_primary_must_be_verified_current",
        ),
    )

    op.create_index(
        "uq_user_contacts_verified_email",
        "user_contacts",
        ["value_normalized"],
        unique=True,
        postgresql_where=sa.text(
            "channel = 'email' AND verified_at IS NOT NULL AND retired_at IS NULL"
        ),
    )
    op.create_index(
        "uq_user_contacts_verified_phone",
        "user_contacts",
        ["value_normalized"],
        unique=True,
        postgresql_where=sa.text(
            "channel = 'phone' AND verified_at IS NOT NULL AND retired_at IS NULL"
        ),
    )
    op.create_index(
        "uq_user_contacts_primary_per_channel",
        "user_contacts",
        ["user_id", "channel"],
        unique=True,
        postgresql_where=sa.text(
            "is_primary = true AND verified_at IS NOT NULL AND retired_at IS NULL"
        ),
    )
    op.create_index(
        "ix_user_contacts_user_channel",
        "user_contacts",
        ["user_id", "channel"],
    )

    _verify_created_schema()


def downgrade() -> None:
    _require_postgresql()

    # This revision is intentionally reversible only before identity data exists.
    # Do not discard accounts, sessions, memberships, or contact-verification history.
    op.execute(
        """
        DO $hudoorak_identity_downgrade_guard$
        BEGIN
            IF to_regclass('public.users') IS NULL
               OR to_regclass('public.memberships') IS NULL
               OR to_regclass('public.identity_sessions') IS NULL
               OR to_regclass('public.user_contacts') IS NULL THEN
                RAISE EXCEPTION
                    'Refusing identity downgrade because one or more expected tables are missing';
            END IF;

            IF EXISTS (SELECT 1 FROM public.user_contacts LIMIT 1)
               OR EXISTS (SELECT 1 FROM public.identity_sessions LIMIT 1)
               OR EXISTS (SELECT 1 FROM public.memberships LIMIT 1)
               OR EXISTS (SELECT 1 FROM public.users LIMIT 1) THEN
                RAISE EXCEPTION
                    'Refusing destructive identity downgrade: one or more identity tables contain data';
            END IF;
        END;
        $hudoorak_identity_downgrade_guard$
        """
    )

    op.drop_index("ix_user_contacts_user_channel", table_name="user_contacts")
    op.drop_index(
        "uq_user_contacts_primary_per_channel", table_name="user_contacts"
    )
    op.drop_index("uq_user_contacts_verified_phone", table_name="user_contacts")
    op.drop_index("uq_user_contacts_verified_email", table_name="user_contacts")
    op.drop_table("user_contacts")

    op.drop_index(
        "ix_identity_sessions_user_status_expiry",
        table_name="identity_sessions",
    )
    op.drop_table("identity_sessions")

    op.drop_index(
        "ix_memberships_org_branch_status", table_name="memberships"
    )
    op.drop_index("ix_memberships_user_status", table_name="memberships")
    op.drop_table("memberships")

    op.drop_table("users")
