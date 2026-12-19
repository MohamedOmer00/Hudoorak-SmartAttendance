"""PostgreSQL 18 conformance tests for the proposed RoleAssignment model.

All application assertions use a direct hudoorak_app LOGIN. A separate admin
connection creates/drops a disposable identity + tenant + security_trial schema.
RoleAssignment foreign keys target identity.users and identity.memberships.
This remains a PostgreSQL conformance prototype, not production DDL or grants.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time
import unittest
import psycopg
import uuid
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
from threading import Barrier, Event

from sqlalchemy import create_engine, text
from unittest.mock import patch
from sqlalchemy.orm import sessionmaker
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool
from sqlalchemy.exc import DBAPIError, IntegrityError
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.modules.identity.api.session_runtime import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    router as identity_session_router,
)
from backend.modules.identity.api.platform_lifecycle import router as identity_platform_lifecycle_router

from backend.modules.identity.domain.errors import DependencyUnavailable
from backend.modules.identity.domain.value_objects import SessionCredential
from backend.modules.identity.infrastructure.postgres_bootstrap import SqlAlchemyPostgresIdentityBootstrap
from backend.modules.identity.infrastructure.capability_uow import (
    SqlAlchemyCapabilityUnitOfWorkFactory,
)
from backend.modules.identity.infrastructure.argon2_password_hasher import (
    Argon2idPasswordHasher,
    Argon2idPasswordHasherConfig,
)
from backend.modules.identity.infrastructure.postgres_login import SqlAlchemyPostgresLoginStore


ADMIN_URL = os.getenv("HUDOORAK_UNIFIED_TEST_ADMIN_DATABASE_URL")
APP_URL = os.getenv("HUDOORAK_UNIFIED_TEST_APP_DATABASE_URL")
POOLER_URL = os.getenv("HUDOORAK_UNIFIED_TEST_POOLER_APP_DATABASE_URL")
RESTORE_ADMIN_URL = os.getenv("HUDOORAK_UNIFIED_TEST_RESTORE_ADMIN_DATABASE_URL")
RESTORE_APP_URL = os.getenv("HUDOORAK_UNIFIED_TEST_RESTORE_APP_DATABASE_URL")
APP_PASSWORD = os.getenv("HUDOORAK_UNIFIED_TEST_APP_PASSWORD")
SOURCE_PG_CONTAINER = os.getenv("HUDOORAK_SOURCE_PG_CONTAINER")
RESTORE_PG_CONTAINER = os.getenv("HUDOORAK_RESTORE_PG_CONTAINER")
ALLOWED_HOSTS = {"localhost", "127.0.0.1", "::1"}
ALLOWED_DATABASES = {
    "hudoorak_unified_authz_test",
    "hudoorak_unified_restore_test",
}
EXPECTED_APP_LOGIN = "hudoorak_app"

FIXTURE_SQL = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "unified_identity_bootstrap_rbac_postgres.sql"
)

ROLE = {
    "institution_admin": "30000000-0000-0000-0000-000000000001",
    "branch_admin": "30000000-0000-0000-0000-000000000002",
    "doctor": "30000000-0000-0000-0000-000000000003",
    "supervisor": "30000000-0000-0000-0000-000000000004",
    "student": "30000000-0000-0000-0000-000000000005",
}
POLICY_VERSION = "40000000-0000-0000-0000-000000000001"
PERMISSION = {
    "profile": "PROFILE-READ",
    "doctor": "DOCTOR-LECTURE-READ",
    "supervisor": "SUPERVISOR-GATE-READ",
    "device": "BRANCH-DEVICE-MANAGE",
    "student": "STUDENT-ATTENDANCE-READ",
    "points": "BRANCH-ATTENDANCE-POINT-MANAGE",
    "gate_correct": "BRANCH-GATE-CORRECT",
    "gate_manual": "BRANCH-GATE-MANUAL",
    "retention": "BRANCH-RETENTION-HOLD-MANAGE",
    "users": "ORG-IDENTITY-USER-MANAGE",
    "credentials": "ORG-IDENTITY-CREDENTIAL-RESET",
    "organizations": "ORG-TENANT-ORGANIZATION-MANAGE",
    "branches": "ORG-TENANT-BRANCH-MANAGE",
    "platform_users": "PLATFORM-USER-MANAGE",
    "platform_credentials": "PLATFORM-CREDENTIAL-RESET",
    "platform_organizations": "PLATFORM-ORGANIZATION-MANAGE",
    "platform_branches": "PLATFORM-BRANCH-MANAGE",
    "platform_memberships": "PLATFORM-MEMBERSHIP-MANAGE",
    "memberships": "BRANCH-IDENTITY-MEMBERSHIP-MANAGE",
}
SEED_USERS = {
    "target_a": "10000000-0000-0000-0000-000000000001",
    "target_b": "10000000-0000-0000-0000-000000000002",
    "target_c": "10000000-0000-0000-0000-000000000003",
    "target_d": "10000000-0000-0000-0000-000000000004",
    "target_e": "10000000-0000-0000-0000-000000000005",
    "grantor": "10000000-0000-0000-0000-000000000011",
    "approver": "10000000-0000-0000-0000-000000000012",
    "operations": "10000000-0000-0000-0000-000000000013",
    "security": "10000000-0000-0000-0000-000000000014",
    "second_grantor": "10000000-0000-0000-0000-000000000015",
    "second_approver": "10000000-0000-0000-0000-000000000016",
}
COMBINATION = {
    "doctor_single": "50000000-0000-0000-0000-000000000001",
    "supervisor_single": "50000000-0000-0000-0000-000000000002",
    "branch_admin_single": "50000000-0000-0000-0000-000000000003",
    "institution_admin_single": "50000000-0000-0000-0000-000000000004",
    "student_branch_single": "50000000-0000-0000-0000-000000000005",
    "student_org_single": "50000000-0000-0000-0000-000000000006",
    "doctor_supervisor_pair": "50000000-0000-0000-0000-000000000007",
    "branch_admin_supervisor_bad": "50000000-0000-0000-0000-000000000008",
}


def new_id() -> str:
    return str(uuid.uuid4())


def _check_url(url_text: str, expected_user: str) -> None:
    url = make_url(url_text)
    if url.get_backend_name() != "postgresql":
        raise RuntimeError("Unified identity/bootstrap/RBAC tests require PostgreSQL.")
    if url.host not in ALLOWED_HOSTS:
        raise RuntimeError("Refusing a non-local PostgreSQL host.")
    if url.database not in ALLOWED_DATABASES:
        raise RuntimeError("Refusing a database outside the unified disposable allowlist.")
    if url.username != expected_user:
        raise RuntimeError(f"Expected direct PostgreSQL LOGIN as {expected_user}.")


class PostgreSQLRoleAssignmentPersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not ADMIN_URL or not APP_URL:
            raise unittest.SkipTest("Requires disposable PostgreSQL admin and direct hudoorak_app URLs.")
        _check_url(ADMIN_URL, "postgres")
        _check_url(APP_URL, EXPECTED_APP_LOGIN)

        if not FIXTURE_SQL.is_file():
            raise RuntimeError(f"RBAC PostgreSQL fixture SQL is missing: {FIXTURE_SQL}")

        cls.admin_engine = create_engine(ADMIN_URL, pool_pre_ping=True)
        cls.app_engine = create_engine(
            APP_URL,
            pool_pre_ping=True,
            pool_size=4,
            max_overflow=0,
            connect_args={"connect_timeout": 5},
        )
        cls.restore_admin_engine = None
        cls.restore_app_engine = None
        if RESTORE_ADMIN_URL and RESTORE_APP_URL:
            _check_url(RESTORE_ADMIN_URL, "postgres")
            _check_url(RESTORE_APP_URL, EXPECTED_APP_LOGIN)
            if make_url(RESTORE_ADMIN_URL).port != 5433 or make_url(RESTORE_APP_URL).port != 5433:
                raise RuntimeError("The disposable restore-cluster URLs must use loopback port 5433.")
            cls.restore_admin_engine = create_engine(RESTORE_ADMIN_URL, pool_pre_ping=True)
            cls.restore_app_engine = create_engine(
                RESTORE_APP_URL,
                pool_pre_ping=True,
                pool_size=2,
                max_overflow=0,
                connect_args={"connect_timeout": 5},
            )

        cls.pooler_engine = None
        if POOLER_URL:
            _check_url(POOLER_URL, EXPECTED_APP_LOGIN)
            if make_url(POOLER_URL).port != 6432:
                raise RuntimeError("The disposable PgBouncer URL must use loopback port 6432.")
            cls.pooler_engine = create_engine(
                POOLER_URL,
                pool_pre_ping=True,
                pool_size=2,
                max_overflow=0,
                connect_args={"connect_timeout": 5, "prepare_threshold": None},
            )

        ddl = FIXTURE_SQL.read_text(encoding="utf-8")
        with cls.admin_engine.begin() as connection:
            connection.exec_driver_sql("DROP SCHEMA IF EXISTS app_data CASCADE")
            connection.exec_driver_sql("DROP SCHEMA IF EXISTS private_auth CASCADE")
            connection.exec_driver_sql("DROP SCHEMA IF EXISTS security_trial CASCADE")
            connection.exec_driver_sql("DROP SCHEMA IF EXISTS private_identity CASCADE")
            connection.exec_driver_sql("DROP SCHEMA IF EXISTS identity CASCADE")
            connection.exec_driver_sql("DROP SCHEMA IF EXISTS tenant CASCADE")

        # Execute the full script as a single simple-query batch. It contains
        # PL/pgSQL dollar-quoted function bodies and must not be split on
        # semicolons inside those bodies. No SQL parameters are interpolated.
        raw_admin_url = ADMIN_URL.replace("postgresql+psycopg://", "postgresql://", 1)
        with psycopg.connect(raw_admin_url) as admin_connection:
            with admin_connection.cursor() as cursor:
                cursor.execute(ddl)

        cls._seed_catalogue_and_policy()
        cls._seed_unified_bootstrap_rows()
        cls._assert_direct_application_login()

    @classmethod
    def tearDownClass(cls) -> None:
        if hasattr(cls, "admin_engine"):
            if getattr(cls, "pooler_engine", None) is not None:
                cls.pooler_engine.dispose()
            if getattr(cls, "restore_app_engine", None) is not None:
                cls.restore_app_engine.dispose()
            if getattr(cls, "restore_admin_engine", None) is not None:
                cls.restore_admin_engine.dispose()
            cls.app_engine.dispose()
            with cls.admin_engine.begin() as connection:
                connection.exec_driver_sql("DROP SCHEMA IF EXISTS app_data CASCADE")
                connection.exec_driver_sql("DROP SCHEMA IF EXISTS private_auth CASCADE")
                connection.exec_driver_sql("DROP SCHEMA IF EXISTS security_trial CASCADE")
                connection.exec_driver_sql("DROP SCHEMA IF EXISTS private_identity CASCADE")
                connection.exec_driver_sql("DROP SCHEMA IF EXISTS identity CASCADE")
                connection.exec_driver_sql("DROP SCHEMA IF EXISTS tenant CASCADE")
                remaining = connection.execute(
                    text(
                        "SELECT count(*) FROM pg_namespace "
                        "WHERE nspname IN ('app_data','private_auth','security_trial','private_identity','identity','tenant')"
                    )
                ).scalar_one()
                if remaining:
                    raise AssertionError("The disposable identity/RBAC schemas were not removed.")
            cls.admin_engine.dispose()

    @classmethod
    def _seed_catalogue_and_policy(cls) -> None:
        with cls.admin_engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO tenant.organizations (organization_id,status) "
                    "VALUES (1001,'active'),(1002,'active')"
                )
            )
            for user_id in SEED_USERS.values():
                connection.execute(
                    text(
                        "INSERT INTO identity.users(user_id,account_state) "
                        "VALUES (:user_id,'active')"
                    ),
                    {"user_id": user_id},
                )

            permissions = [
                (PERMISSION["profile"], "profile.read_self", "user_profile", "read", "SELF"),
                (PERMISSION["doctor"], "doctor.assigned_lectures.read", "lecture", "read", "ASSIGNED_RESOURCE"),
                (PERMISSION["supervisor"], "gate.events.read.branch", "gate_events", "read", "BRANCH"),
                (PERMISSION["device"], "attendance.devices.manage", "attendance_device", "manage", "BRANCH"),
                (PERMISSION["student"], "student.attendance.read_self", "student_attendance", "read", "SELF"),
                (PERMISSION["points"], "attendance.points.manage", "attendance_point", "manage", "BRANCH"),
                (PERMISSION["gate_correct"], "attendance.gate.correct", "gate_state", "correct", "BRANCH"),
                (PERMISSION["gate_manual"], "attendance.gate.manual", "gate_event", "manual", "BRANCH"),
                (PERMISSION["retention"], "retention.holds.manage", "retention_hold", "manage", "BRANCH"),
                (PERMISSION["users"], "identity.users.manage", "identity_user", "manage", "ORGANIZATION"),
                (PERMISSION["credentials"], "identity.credentials.reset", "identity_credential", "reset", "ORGANIZATION"),
                (PERMISSION["organizations"], "tenant.organizations.manage", "organization", "manage", "ORGANIZATION"),
                (PERMISSION["branches"], "tenant.branches.manage", "branch", "manage", "ORGANIZATION"),
                (PERMISSION["memberships"], "identity.memberships.manage", "membership", "manage", "BRANCH"),
                (PERMISSION["platform_users"], "platform.users.manage", "identity_user", "manage", "PLATFORM"),
                (PERMISSION["platform_credentials"], "platform.credentials.reset", "identity_credential", "reset", "PLATFORM"),
                (PERMISSION["platform_organizations"], "platform.organizations.manage", "organization", "manage", "PLATFORM"),
                (PERMISSION["platform_branches"], "platform.branches.manage", "branch", "manage", "PLATFORM"),
                (PERMISSION["platform_memberships"], "platform.memberships.manage", "membership", "manage", "PLATFORM"),
            ]
            for item in permissions:
                connection.execute(
                    text(
                        """
                        INSERT INTO security_trial.permissions
                            (permission_id,permission_key,resource_key,action_key,scope_kind,permission_state)
                        VALUES (:id,:key,:resource,:action,:scope,'draft')
                        """
                    ),
                    {
                        "id": item[0],
                        "key": item[1],
                        "resource": item[2],
                        "action": item[3],
                        "scope": item[4],
                    },
                )

            role_names = [
                (ROLE["institution_admin"], "ROLE-INSTITUTION-ADMIN", "Institution Administrator"),
                (ROLE["branch_admin"], "ROLE-BRANCH-ADMIN", "Branch Administrator"),
                (ROLE["doctor"], "ROLE-DOCTOR", "Doctor"),
                (ROLE["supervisor"], "ROLE-SUPERVISOR", "Supervisor"),
                (ROLE["student"], "ROLE-STUDENT", "Student"),
            ]
            for role_id, role_key, label in role_names:
                connection.execute(
                    text(
                        """
                        INSERT INTO security_trial.role_templates
                            (role_template_id,role_key,template_version,display_name,template_state)
                        VALUES (:id,:key,1,:label,'draft')
                        """
                    ),
                    {"id": role_id, "key": role_key, "label": label},
                )

            compatibility = [
                (ROLE["institution_admin"], "organization"),
                (ROLE["branch_admin"], "branch"),
                (ROLE["doctor"], "branch"),
                (ROLE["supervisor"], "branch"),
                (ROLE["student"], "organization"),
                (ROLE["student"], "branch"),
            ]
            for role_id, scope in compatibility:
                connection.execute(
                    text(
                        """
                        INSERT INTO security_trial.role_template_scope_compatibility
                            (role_template_id,scope_type)
                        VALUES (:role_id,:scope)
                        """
                    ),
                    {"role_id": role_id, "scope": scope},
                )

            role_permissions = [
                (ROLE["institution_admin"], PERMISSION["profile"]),
                (ROLE["branch_admin"], PERMISSION["profile"]),
                (ROLE["branch_admin"], PERMISSION["device"]),
                (ROLE["branch_admin"], PERMISSION["points"]),
                (ROLE["branch_admin"], PERMISSION["gate_correct"]),
                (ROLE["branch_admin"], PERMISSION["gate_manual"]),
                (ROLE["branch_admin"], PERMISSION["retention"]),
                (ROLE["institution_admin"], PERMISSION["users"]),
                (ROLE["institution_admin"], PERMISSION["credentials"]),
                (ROLE["institution_admin"], PERMISSION["organizations"]),
                (ROLE["institution_admin"], PERMISSION["branches"]),
                (ROLE["doctor"], PERMISSION["profile"]),
                (ROLE["doctor"], PERMISSION["doctor"]),
                (ROLE["supervisor"], PERMISSION["profile"]),
                (ROLE["supervisor"], PERMISSION["supervisor"]),
                (ROLE["student"], PERMISSION["profile"]),
                (ROLE["student"], PERMISSION["student"]),
            ]
            for role_id, permission_id in role_permissions:
                connection.execute(
                    text(
                        """
                        INSERT INTO security_trial.role_template_permissions
                            (role_template_id,permission_id)
                        VALUES (:role_id,:permission_id)
                        """
                    ),
                    {"role_id": role_id, "permission_id": permission_id},
                )

            connection.execute(
                text(
                    """
                    UPDATE security_trial.permissions
                    SET permission_state='published',published_at=CURRENT_TIMESTAMP
                    """
                )
            )
            connection.execute(
                text(
                    """
                    UPDATE security_trial.role_templates
                    SET template_state='published',published_at=CURRENT_TIMESTAMP
                    """
                )
            )

            connection.execute(
                text(
                    """
                    INSERT INTO security_trial.role_policy_versions
                        (policy_version_id,version_number,policy_state,created_by_user_id,change_reference)
                    VALUES (:id,1,'draft',:actor,'CI synthetic policy fixture only')
                    """
                ),
                {"id": POLICY_VERSION, "actor": SEED_USERS["grantor"]},
            )

            combination_members = {
                "doctor_single": [ROLE["doctor"]],
                "supervisor_single": [ROLE["supervisor"]],
                "branch_admin_single": [ROLE["branch_admin"]],
                "institution_admin_single": [ROLE["institution_admin"]],
                "student_branch_single": [ROLE["student"]],
                "student_org_single": [ROLE["student"]],
                "doctor_supervisor_pair": [ROLE["doctor"], ROLE["supervisor"]],
                "branch_admin_supervisor_bad": [ROLE["branch_admin"], ROLE["supervisor"]],
            }
            combination_scope = {
                "doctor_single": "branch",
                "supervisor_single": "branch",
                "branch_admin_single": "branch",
                "institution_admin_single": "organization",
                "student_branch_single": "branch",
                "student_org_single": "organization",
                "doctor_supervisor_pair": "branch",
                "branch_admin_supervisor_bad": "branch",
            }
            for key, combination_id in COMBINATION.items():
                connection.execute(
                    text(
                        """
                        INSERT INTO security_trial.role_combinations
                            (combination_id,policy_version_id,combination_key,scope_type,combination_state)
                        VALUES (:id,:policy,:key,:scope,'draft')
                        """
                    ),
                    {
                        "id": combination_id,
                        "policy": POLICY_VERSION,
                        "key": key,
                        "scope": combination_scope[key],
                    },
                )
                for role_id in combination_members[key]:
                    connection.execute(
                        text(
                            """
                            INSERT INTO security_trial.role_combination_members
                                (combination_id,role_template_id)
                            VALUES (:combination_id,:role_id)
                            """
                        ),
                        {"combination_id": combination_id, "role_id": role_id},
                    )

            # The bad Branch Administrator + Supervisor entry is deliberately
            # published in the disposable fixture to prove hard incompatibility
            # rules override even a mistakenly published allow-list row.
            for key, combination_id in COMBINATION.items():
                connection.execute(
                    text(
                        """
                        INSERT INTO security_trial.role_combination_approvals
                            (combination_id,organization_id,approval_domain,decision,
                             approved_by_user_id,approved_at,reason_code,review_reference)
                        VALUES (:cid,:org,'institution_operations','approved',:ops,
                                CURRENT_TIMESTAMP,'TEST_FIXTURE','synthetic-ci')
                        """
                    ),
                    {
                        "cid": combination_id,
                        "org": 1001,
                        "ops": SEED_USERS["operations"],
                    },
                )
                connection.execute(
                    text(
                        """
                        INSERT INTO security_trial.role_combination_approvals
                            (combination_id,organization_id,approval_domain,decision,
                             approved_by_user_id,approved_at,reason_code,review_reference)
                        VALUES (:cid,:org,'security','approved',:sec,
                                CURRENT_TIMESTAMP,'TEST_FIXTURE','synthetic-ci')
                        """
                    ),
                    {
                        "cid": combination_id,
                        "org": 1001,
                        "sec": SEED_USERS["security"],
                    },
                )

            # Organization 1002 has the single-role baselines but not the
            # Doctor + Supervisor combination approval.
            for key in ("doctor_single", "supervisor_single", "branch_admin_single"):
                combination_id = COMBINATION[key]
                connection.execute(
                    text(
                        """
                        INSERT INTO security_trial.role_combination_approvals
                            (combination_id,organization_id,approval_domain,decision,
                             approved_by_user_id,approved_at,reason_code,review_reference)
                        VALUES (:cid,1002,'institution_operations','approved',:ops,
                                CURRENT_TIMESTAMP,'TEST_FIXTURE','synthetic-ci')
                        """
                    ),
                    {"cid": combination_id, "ops": SEED_USERS["operations"]},
                )
                connection.execute(
                    text(
                        """
                        INSERT INTO security_trial.role_combination_approvals
                            (combination_id,organization_id,approval_domain,decision,
                             approved_by_user_id,approved_at,reason_code,review_reference)
                        VALUES (:cid,1002,'security','approved',:sec,
                                CURRENT_TIMESTAMP,'TEST_FIXTURE','synthetic-ci')
                        """
                    ),
                    {"cid": combination_id, "sec": SEED_USERS["security"]},
                )

            for combination_id in COMBINATION.values():
                connection.execute(
                    text(
                        """
                        UPDATE security_trial.role_combinations
                        SET combination_state='published',published_at=CURRENT_TIMESTAMP
                        WHERE combination_id=:id
                        """
                    ),
                    {"id": combination_id},
                )

            connection.execute(
                text(
                    """
                    INSERT INTO security_trial.role_incompatibilities
                        (policy_version_id,role_template_a_id,role_template_b_id,reason_code)
                    VALUES
                        (:policy,:branch_admin,:supervisor,'BRANCH_ADMIN_SUPERVISOR_SOD'),
                        (:policy,:branch_admin,:student,'STUDENT_STAFF_SAME_MEMBERSHIP'),
                        (:policy,:doctor,:student,'STUDENT_DOCTOR_CONFLICT'),
                        (:policy,:supervisor,:student,'STUDENT_SUPERVISOR_CONFLICT'),
                        (:policy,:institution_admin,:branch_admin,'MEMBERSHIP_SCOPE_MISMATCH')
                    """
                ),
                {
                    "policy": POLICY_VERSION,
                    "branch_admin": ROLE["branch_admin"],
                    "supervisor": ROLE["supervisor"],
                    "student": ROLE["student"],
                    "doctor": ROLE["doctor"],
                    "institution_admin": ROLE["institution_admin"],
                },
            )

            connection.execute(
                text(
                    """
                    UPDATE security_trial.role_policy_versions
                    SET policy_state='published',published_by_user_id=:publisher
                    WHERE policy_version_id=:policy
                    """
                ),
                {
                    "publisher": SEED_USERS["security"],
                    "policy": POLICY_VERSION,
                },
            )

    @classmethod
    def _assert_direct_application_login(cls) -> None:
        with cls.app_engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT current_user,current_database(),
                           r.rolsuper,r.rolcreatedb,r.rolcreaterole,
                           r.rolreplication,r.rolbypassrls,
                           has_schema_privilege(current_user,'security_trial','USAGE') AS schema_usage,
                           has_schema_privilege(current_user,'security_trial','CREATE') AS schema_create
                    FROM pg_roles r
                    WHERE r.rolname=current_user
                    """
                )
            ).mappings().one()
            if row["current_user"] != EXPECTED_APP_LOGIN:
                raise AssertionError("The app assertion did not use a direct hudoorak_app LOGIN.")
            if row["current_database"] not in ALLOWED_DATABASES:
                raise AssertionError("Unexpected test database.")
            elevated = (
                row["rolsuper"],row["rolcreatedb"],row["rolcreaterole"],
                row["rolreplication"],row["rolbypassrls"]
            )
            if any(elevated):
                raise AssertionError("hudoorak_app must be non-privileged.")
            if not row["schema_usage"] or row["schema_create"]:
                raise AssertionError("Prototype app privileges must be USAGE without schema CREATE.")
            connection.rollback()

    def setUp(self) -> None:
        self.user_id = new_id()
        self.membership_id = new_id()
        # Legacy persistence cases share the seeded disposable Branch context.
        # Separate adversarial tests prove cross-Branch isolation.
        self.branch_id = 880001
        self.actor_id = SEED_USERS["grantor"]
        self.extra_membership_ids = []
        with self.admin_engine.begin() as connection:
            connection.execute(
                text("INSERT INTO identity.users(user_id,account_state) VALUES (:u,'active')"),
                {"u": self.user_id},
            )
            connection.execute(
                text(
                    """
                    INSERT INTO identity.memberships
                        (membership_id,user_id,organization_id,branch_id,
                         scope_type,membership_state)
                    VALUES (:m,:u,1001,:b,'branch','active')
                    """
                ),
                {"m": self.membership_id, "u": self.user_id, "b": self.branch_id},
            )

    def tearDown(self) -> None:
        # The prototype event journal is deliberately append-only. Per-test
        # rows are isolated by fresh User/Membership UUIDs and are removed when
        # the disposable schema is dropped in tearDownClass.
        return None

    def _prelock_membership_platform(self, connection) -> None:
        connection.execute(text("SELECT pg_advisory_xact_lock(20261215, 77001)"))
        self._bootstrap(connection, bytes.fromhex("d4" * 32))

    def _prelock_membership(self, connection, user_id: str, membership_id: str) -> None:
        # All RoleAssignment persistence must execute under a real Bootstrap
        # context. This helper deliberately never fabricates a tenant GUC.
        current_context = connection.execute(
            text("SELECT NULLIF(current_setting('app.request_context_id', true), '')")
        ).scalar_one()
        if not current_context:
            connection.execute(text("SELECT pg_advisory_xact_lock(20261215, 77001)"))
            self._bootstrap(connection, bytes.fromhex("a1" * 32))
        connection.execute(
            text(
                "SELECT pg_catalog.pg_advisory_xact_lock("
                "pg_catalog.hashtextextended("
                "'hudoorak:identity:user:' || CAST(:u AS TEXT), 20261215))"
            ),
            {"u": user_id},
        )
        connection.execute(
            text(
                "SELECT pg_catalog.pg_advisory_xact_lock("
                "pg_catalog.hashtextextended("
                "'hudoorak:identity:membership:' || CAST(:m AS TEXT), 20261215))"
            ),
            {"m": membership_id},
        )


    def _request_and_activate(
        self,
        connection,
        role_template_id: str,
        *,
        approved_by: str = SEED_USERS["approver"],
        requested_by: str = SEED_USERS["grantor"],
    ) -> str:
        assignment_id = new_id()
        self._prelock_membership(connection,self.user_id,self.membership_id)
        connection.execute(
            text(
                """
                INSERT INTO security_trial.role_assignments
                    (assignment_id,user_id,membership_id,role_template_id,policy_version_id,
                     assignment_state,requested_by_user_id,last_changed_by_user_id,
                     reason_code,request_correlation_id)
                VALUES (:a,:u,:m,:role,:policy,'pending',:requester,:actor,
                        'TEST_APPOINTMENT',:correlation)
                """
            ),
            {
                "a":assignment_id,"u":self.user_id,"m":self.membership_id,
                "role":role_template_id,"policy":POLICY_VERSION,
                "requester":requested_by,"actor":requested_by,
                "correlation":new_id(),
            },
        )
        connection.execute(
            text(
                """
                UPDATE security_trial.role_assignments
                SET assignment_state='active',
                    approved_by_user_id=:approver,
                    last_changed_by_user_id=:actor,
                    reason_code='TEST_APPROVED'
                WHERE assignment_id=:a
                """
            ),
            {"approver":approved_by,"actor":approved_by,"a":assignment_id},
        )
        return assignment_id

    def _add_second_membership(self, user_id: str) -> str:
        membership_id = new_id()
        branch_id = 880001
        with self.admin_engine.begin() as connection:
            connection.execute(
                text(
                    """
                    INSERT INTO identity.memberships
                        (membership_id,user_id,organization_id,branch_id,
                         scope_type,membership_state)
                    VALUES (:m,:u,1001,:b,'branch','active')
                    """
                ),
                {"m":membership_id,"u":user_id,"b":branch_id},
            )
        self.extra_membership_ids = getattr(self,"extra_membership_ids",[]) + [membership_id]
        return membership_id

    def test_all_application_assertions_are_direct_hudoorak_app_login(self) -> None:
        with self.app_engine.connect() as connection:
            self.assertEqual(connection.execute(text("SELECT current_user")).scalar_one(),EXPECTED_APP_LOGIN)
            self.assertEqual(connection.execute(text("SELECT current_database()")).scalar_one(),"hudoorak_unified_authz_test")
            connection.rollback()

    def test_one_approved_role_assignment_activates(self) -> None:
        with self.app_engine.begin() as connection:
            assignment_id=self._request_and_activate(connection,ROLE["doctor"])
        with self.app_engine.connect() as connection:
            self._bootstrap(connection, bytes.fromhex("a1" * 32))
            row=connection.execute(
                text("SELECT assignment_state FROM security_trial.role_assignments WHERE assignment_id=:a"),
                {"a":assignment_id},
            ).scalar_one()
            self.assertEqual(row,"active")
            connection.rollback()

    def test_exact_doctor_supervisor_combination_activates_only_for_approved_organization(self) -> None:
        with self.app_engine.begin() as connection:
            doctor_id=self._request_and_activate(connection,ROLE["doctor"])
            supervisor_id=self._request_and_activate(connection,ROLE["supervisor"])
        with self.app_engine.connect() as connection:
            self._bootstrap(connection, bytes.fromhex("a1" * 32))
            rows=connection.execute(
                text(
                    """
                    SELECT assignment_state,count(*) OVER()
                    FROM security_trial.role_assignments
                    WHERE membership_id=:m
                    ORDER BY assignment_id
                    """
                ),
                {"m":self.membership_id},
            ).all()
            self.assertEqual(len(rows),2)
            self.assertTrue(all(row[0]=="active" for row in rows))
            self.assertEqual({doctor_id,supervisor_id},{str(r[0]) for r in connection.execute(
                text("SELECT assignment_id FROM security_trial.role_assignments WHERE membership_id=:m"),
                {"m":self.membership_id},
            ).all()})
            connection.rollback()

    def test_combination_without_organization_approval_is_denied(self) -> None:
        # Membership scope and institutional owner are immutable. Create a
        # separate relationship in Organization 1002, where the pair is not
        # approved, rather than mutating the original Organization 1001 row.
        alternative_branch_id = uuid.uuid4().int % 10000000 + 20000000
        alternative_membership_id = new_id()
        with self.admin_engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO tenant.branches (id,organization_id,status) "
                    "VALUES (:b,1002,'active')"
                ),
                {"b": alternative_branch_id},
            )
            connection.execute(
                text(
                    """
                    INSERT INTO identity.memberships
                        (membership_id,user_id,organization_id,branch_id,scope_type,membership_state)
                    VALUES (:m,:u,1002,:branch_id,'branch','active')
                    """
                ),
                {
                    "m": alternative_membership_id,
                    "u": self.user_id,
                    "branch_id": alternative_branch_id,
                },
            )
        self.membership_id = alternative_membership_id
        self.branch_id = alternative_branch_id
        # Organization 1002 is outside the selected trusted Branch (1001/880001).
        # RLS must reject the first row before business-level combination checks.
        with self.assertRaises(DBAPIError):
            with self.app_engine.begin() as connection:
                self._request_and_activate(connection,ROLE["doctor"])

    def test_unlisted_branch_admin_doctor_set_is_denied(self) -> None:
        with self.app_engine.begin() as connection:
            self._request_and_activate(connection,ROLE["branch_admin"])
        with self.assertRaises(IntegrityError):
            with self.app_engine.begin() as connection:
                self._request_and_activate(connection,ROLE["doctor"])

    def test_hard_incompatibility_overrides_accidentally_published_combination(self) -> None:
        with self.app_engine.begin() as connection:
            self._request_and_activate(connection,ROLE["branch_admin"])
        with self.assertRaises(IntegrityError):
            with self.app_engine.begin() as connection:
                self._request_and_activate(connection,ROLE["supervisor"])

    def test_third_current_assignment_is_rejected(self) -> None:
        with self.app_engine.begin() as connection:
            self._request_and_activate(connection,ROLE["doctor"])
            self._request_and_activate(connection,ROLE["supervisor"])
        with self.assertRaises(IntegrityError):
            with self.app_engine.begin() as connection:
                self._prelock_membership(connection,self.user_id,self.membership_id)
                connection.execute(
                    text(
                        """
                        INSERT INTO security_trial.role_assignments
                            (assignment_id,user_id,membership_id,role_template_id,policy_version_id,
                             assignment_state,requested_by_user_id,last_changed_by_user_id,
                             reason_code,request_correlation_id)
                        VALUES (:a,:u,:m,:role,:policy,'pending',:actor,:actor,'THIRD_ROLE',:correlation)
                        """
                    ),
                    {
                        "a":new_id(),"u":self.user_id,"m":self.membership_id,
                        "role":ROLE["branch_admin"],"policy":POLICY_VERSION,
                        "actor":SEED_USERS["grantor"],"correlation":new_id(),
                    },
                )

    def test_duplicate_current_assignment_for_same_role_is_rejected(self) -> None:
        with self.app_engine.begin() as connection:
            self._request_and_activate(connection,ROLE["doctor"])
        with self.assertRaises(IntegrityError):
            with self.app_engine.begin() as connection:
                self._prelock_membership(connection,self.user_id,self.membership_id)
                connection.execute(
                    text(
                        """
                        INSERT INTO security_trial.role_assignments
                            (assignment_id,user_id,membership_id,role_template_id,policy_version_id,
                             assignment_state,requested_by_user_id,last_changed_by_user_id,
                             reason_code,request_correlation_id)
                        VALUES (:a,:u,:m,:role,:policy,'pending',:actor,:actor,'DUPLICATE',:correlation)
                        """
                    ),
                    {
                        "a":new_id(),"u":self.user_id,"m":self.membership_id,
                        "role":ROLE["doctor"],"policy":POLICY_VERSION,
                        "actor":SEED_USERS["grantor"],"correlation":new_id(),
                    },
                )

    def test_composite_user_membership_fk_rejects_foreign_membership(self) -> None:
        with self.admin_engine.begin() as connection:
            other_user=new_id()
            connection.execute(
                text("INSERT INTO identity.users(user_id,account_state) VALUES (:u,'active')"),
                {"u":other_user},
            )
        with self.assertRaises(IntegrityError):
            with self.app_engine.begin() as connection:
                self._prelock_membership(connection,self.user_id,self.membership_id)
                connection.execute(
                    text(
                        """
                        INSERT INTO security_trial.role_assignments
                            (assignment_id,user_id,membership_id,role_template_id,policy_version_id,
                             assignment_state,requested_by_user_id,last_changed_by_user_id,
                             reason_code,request_correlation_id)
                        VALUES (:a,:foreign_user,:m,:role,:policy,'pending',:actor,:actor,'FOREIGN',:correlation)
                        """
                    ),
                    {
                        "a":new_id(),"foreign_user":other_user,"m":self.membership_id,
                        "role":ROLE["doctor"],"policy":POLICY_VERSION,
                        "actor":SEED_USERS["grantor"],"correlation":new_id(),
                    },
                )
        with self.admin_engine.begin() as connection:
            connection.execute(text("DELETE FROM identity.users WHERE user_id=:u"),{"u":other_user})

    def test_role_template_membership_scope_compatibility_is_enforced(self) -> None:
        membership_id=new_id()
        with self.admin_engine.begin() as connection:
            connection.execute(
                text(
                    """
                    INSERT INTO identity.memberships
                        (membership_id,user_id,organization_id,branch_id,
                         scope_type,membership_state)
                    VALUES (:m,:u,1001,NULL,'organization','active')
                    """
                ),
                {"m":membership_id,"u":self.user_id},
            )
        self.extra_membership_ids=getattr(self,"extra_membership_ids",[])+[membership_id]
        with self.assertRaises(IntegrityError):
            with self.app_engine.begin() as connection:
                self._prelock_membership(connection,self.user_id,membership_id)
                connection.execute(
                    text(
                        """
                        INSERT INTO security_trial.role_assignments
                            (assignment_id,user_id,membership_id,role_template_id,policy_version_id,
                             assignment_state,requested_by_user_id,last_changed_by_user_id,
                             reason_code,request_correlation_id)
                        VALUES (:a,:u,:m,:role,:policy,'pending',:actor,:actor,'SCOPE',:correlation)
                        """
                    ),
                    {
                        "a":new_id(),"u":self.user_id,"m":membership_id,
                        "role":ROLE["doctor"],"policy":POLICY_VERSION,
                        "actor":SEED_USERS["grantor"],"correlation":new_id(),
                    },
                )

    def test_multi_role_assignment_requires_distinct_non_target_approvers(self) -> None:
        with self.assertRaises(IntegrityError):
            with self.app_engine.begin() as connection:
                self._request_and_activate(
                    connection,ROLE["doctor"],
                    approved_by=SEED_USERS["grantor"],
                    requested_by=SEED_USERS["grantor"],
                )

    def test_role_assignment_state_machine_and_terminal_state(self) -> None:
        assignment_id=new_id()
        with self.app_engine.begin() as connection:
            self._prelock_membership(connection,self.user_id,self.membership_id)
            connection.execute(
                text(
                    """
                    INSERT INTO security_trial.role_assignments
                        (assignment_id,user_id,membership_id,role_template_id,policy_version_id,
                         assignment_state,requested_by_user_id,last_changed_by_user_id,
                         reason_code,request_correlation_id)
                    VALUES (:a,:u,:m,:role,:policy,'pending',:actor,:actor,'REQUESTED',:correlation)
                    """
                ),
                {
                    "a":assignment_id,"u":self.user_id,"m":self.membership_id,
                    "role":ROLE["doctor"],"policy":POLICY_VERSION,
                    "actor":SEED_USERS["grantor"],"correlation":new_id(),
                },
            )
            connection.execute(
                text(
                    """
                    UPDATE security_trial.role_assignments
                    SET assignment_state='active',approved_by_user_id=:approver,
                        last_changed_by_user_id=:approver,reason_code='APPROVED'
                    WHERE assignment_id=:a
                    """
                ),
                {"a":assignment_id,"approver":SEED_USERS["approver"]},
            )
            connection.execute(
                text(
                    """
                    UPDATE security_trial.role_assignments
                    SET assignment_state='suspended',
                        last_changed_by_user_id=:actor,reason_code='SUSPENDED'
                    WHERE assignment_id=:a
                    """
                ),
                {"a":assignment_id,"actor":SEED_USERS["grantor"]},
            )
        with self.app_engine.begin() as connection:
            self._prelock_membership(connection,self.user_id,self.membership_id)
            connection.execute(
                text(
                    """
                    UPDATE security_trial.role_assignments
                    SET assignment_state='active',approved_by_user_id=:approver,
                        last_changed_by_user_id=:approver,reason_code='FRESH_REAPPROVAL'
                    WHERE assignment_id=:a
                    """
                ),
                {"a":assignment_id,"approver":SEED_USERS["approver"]},
            )
            connection.execute(
                text(
                    """
                    UPDATE security_trial.role_assignments
                    SET assignment_state='revoked',
                        last_changed_by_user_id=:actor,reason_code='REVOKED'
                    WHERE assignment_id=:a
                    """
                ),
                {"a":assignment_id,"actor":SEED_USERS["grantor"]},
            )
        with self.assertRaises(IntegrityError):
            with self.app_engine.begin() as connection:
                self._prelock_membership(connection,self.user_id,self.membership_id)
                connection.execute(
                    text(
                        """
                        UPDATE security_trial.role_assignments
                        SET assignment_state='active',
                            last_changed_by_user_id=:actor,reason_code='INVALID_REVIVAL'
                        WHERE assignment_id=:a
                        """
                    ),
                    {"a":assignment_id,"actor":SEED_USERS["grantor"]},
                )

    def test_membership_suspension_suspends_assignments_and_reactivation_does_not_revive(self) -> None:
        with self.app_engine.begin() as connection:
            self._request_and_activate(connection,ROLE["doctor"])
        with self.app_engine.begin() as connection:
            self._prelock_membership_platform(connection)
            connection.execute(
                text(
                    """
                    SELECT identity.transition_membership_state(
                        :m, 'suspended', 'MEMBERSHIP_SUSPENDED'
                    )
                    """
                ),
                {"m":self.membership_id},
            )
        # Suspended target Memberships are intentionally invisible to the app
        # under the tenant RLS policy; inspect lifecycle side effects as test admin.
        with self.admin_engine.connect() as connection:
            state=connection.execute(
                text("SELECT assignment_state FROM security_trial.role_assignments WHERE membership_id=:m"),
                {"m":self.membership_id},
            ).scalar_one()
            self.assertEqual(state,"suspended")
            connection.rollback()
        with self.app_engine.begin() as connection:
            self._prelock_membership_platform(connection)
            connection.execute(
                text(
                    """
                    SELECT identity.transition_membership_state(
                        :m, 'active', 'MEMBERSHIP_REACTIVATED'
                    )
                    """
                ),
                {"m":self.membership_id},
            )
        with self.app_engine.connect() as connection:
            self._bootstrap(connection, bytes.fromhex("a1" * 32))
            state=connection.execute(
                text("SELECT assignment_state FROM security_trial.role_assignments WHERE membership_id=:m"),
                {"m":self.membership_id},
            ).scalar_one()
            self.assertEqual(state,"suspended")
            connection.rollback()

    def test_membership_ending_revokes_pending_active_and_suspended_assignments(self) -> None:
        pending_id=new_id()
        with self.app_engine.begin() as connection:
            self._request_and_activate(connection,ROLE["doctor"])
            self._prelock_membership(connection,self.user_id,self.membership_id)
            connection.execute(
                text(
                    """
                    INSERT INTO security_trial.role_assignments
                        (assignment_id,user_id,membership_id,role_template_id,policy_version_id,
                         assignment_state,requested_by_user_id,last_changed_by_user_id,
                         reason_code,request_correlation_id)
                    VALUES (:a,:u,:m,:role,:policy,'pending',:actor,:actor,'PENDING',:correlation)
                    """
                ),
                {
                    "a":pending_id,"u":self.user_id,"m":self.membership_id,
                    "role":ROLE["supervisor"],"policy":POLICY_VERSION,
                    "actor":SEED_USERS["grantor"],"correlation":new_id(),
                },
            )
        with self.app_engine.begin() as connection:
            self._prelock_membership_platform(connection)
            connection.execute(
                text(
                    """
                    SELECT identity.transition_membership_state(
                        :m, 'ended', 'MEMBERSHIP_ENDED'
                    )
                    """
                ),
                {"m":self.membership_id},
            )
        # Ended target Memberships are intentionally invisible to the app;
        # verify the terminal RoleAssignment updates through the isolated test admin.
        with self.admin_engine.connect() as connection:
            states=connection.execute(
                text(
                    "SELECT assignment_state FROM security_trial.role_assignments WHERE membership_id=:m"
                ),
                {"m":self.membership_id},
            ).scalars().all()
            self.assertEqual(states.count("revoked"),2)
            connection.rollback()

    def test_assignment_event_failure_rolls_back_state_change(self) -> None:
        with self.app_engine.begin() as connection:
            assignment_id=self._request_and_activate(connection,ROLE["doctor"])
        with self.assertRaises(DBAPIError):
            with self.app_engine.begin() as connection:
                self._prelock_membership(connection,self.user_id,self.membership_id)
                connection.execute(text("SELECT set_config('security_trial.fail_assignment_event','on',true)"))
                connection.execute(
                    text(
                        """
                        UPDATE security_trial.role_assignments
                        SET assignment_state='suspended',
                            last_changed_by_user_id=:actor,reason_code='FAIL_AUDIT'
                        WHERE assignment_id=:a
                        """
                    ),
                    {"actor":SEED_USERS["grantor"],"a":assignment_id},
                )
        with self.app_engine.connect() as connection:
            self._bootstrap(connection, bytes.fromhex("a1" * 32))
            state=connection.execute(
                text("SELECT assignment_state FROM security_trial.role_assignments WHERE assignment_id=:a"),
                {"a":assignment_id},
            ).scalar_one()
            self.assertEqual(state,"active")
            connection.rollback()

    def test_role_assignment_event_journal_preserves_state_provenance(self) -> None:
        with self.app_engine.begin() as connection:
            assignment_id=self._request_and_activate(connection,ROLE["doctor"])
        # Lifecycle journal is intentionally not readable by the app login;
        # inspect the committed append-only record through the isolated admin verifier.
        with self.admin_engine.connect() as connection:
            events=connection.execute(
                text(
                    """
                    SELECT from_state,to_state,actor_user_id,reason_code
                    FROM security_trial.role_assignment_events
                    WHERE assignment_id=:a ORDER BY event_seq
                    """
                ),
                {"a":assignment_id},
            ).all()
            self.assertEqual([row[1] for row in events],["pending","active"])
            self.assertEqual(str(events[-1][2]),SEED_USERS["approver"])
            self.assertEqual(events[-1][3],"TEST_APPROVED")
            connection.rollback()

    def test_union_and_provenance_are_limited_to_one_selected_membership(self) -> None:
        with self.app_engine.begin() as connection:
            doctor_id=self._request_and_activate(connection,ROLE["doctor"])
            supervisor_id=self._request_and_activate(connection,ROLE["supervisor"])
        second_membership=self._add_second_membership(self.user_id)
        with self.app_engine.begin() as connection:
            self._prelock_membership(connection,self.user_id,second_membership)
            other_assignment=new_id()
            connection.execute(
                text(
                    """
                    INSERT INTO security_trial.role_assignments
                        (assignment_id,user_id,membership_id,role_template_id,policy_version_id,
                         assignment_state,requested_by_user_id,last_changed_by_user_id,
                         reason_code,request_correlation_id)
                    VALUES (:a,:u,:m,:role,:policy,'pending',:actor,:actor,'OTHER_MEMBERSHIP',:correlation)
                    """
                ),
                {
                    "a":other_assignment,"u":self.user_id,"m":second_membership,
                    "role":ROLE["supervisor"],"policy":POLICY_VERSION,
                    "actor":SEED_USERS["grantor"],"correlation":new_id(),
                },
            )
            connection.execute(
                text(
                    """
                    UPDATE security_trial.role_assignments
                    SET assignment_state='active',approved_by_user_id=:approver,
                        last_changed_by_user_id=:approver,reason_code='APPROVED'
                    WHERE assignment_id=:a
                    """
                ),
                {"approver":SEED_USERS["approver"],"a":other_assignment},
            )
        with self.app_engine.connect() as connection:
            self._bootstrap(connection, bytes.fromhex("a1" * 32))
            first=connection.execute(
                text(
                    """
                    SELECT p.permission_key,count(DISTINCT ra.assignment_id) AS source_count
                    FROM security_trial.role_assignments ra
                    JOIN security_trial.role_template_permissions rp USING (role_template_id)
                    JOIN security_trial.permissions p USING (permission_id)
                    WHERE ra.membership_id=:m AND ra.assignment_state='active'
                      AND p.permission_state='published'
                    GROUP BY p.permission_key
                    """
                ),
                {"m":self.membership_id},
            ).all()
            first_map={row[0]:row[1] for row in first}
            self.assertEqual(first_map["profile.read_self"],2)
            self.assertIn("doctor.assigned_lectures.read",first_map)
            self.assertIn("gate.events.read.branch",first_map)
            self.assertEqual({doctor_id,supervisor_id},{
                str(row[0]) for row in connection.execute(
                    text("SELECT assignment_id FROM security_trial.role_assignments WHERE membership_id=:m"),
                    {"m":self.membership_id},
                ).all()
            })
            second=connection.execute(
                text(
                    """
                    SELECT p.permission_key
                    FROM security_trial.role_assignments ra
                    JOIN security_trial.role_template_permissions rp USING (role_template_id)
                    JOIN security_trial.permissions p USING (permission_id)
                    WHERE ra.membership_id=:m AND ra.assignment_state='active'
                    """
                ),
                {"m":second_membership},
            ).scalars().all()
            self.assertEqual(set(second),{"profile.read_self","gate.events.read.branch"})
            self.assertEqual(
                set(first_map),
                {"profile.read_self","doctor.assigned_lectures.read","gate.events.read.branch"},
            )
            connection.rollback()

    def test_published_role_template_and_policy_are_immutable(self) -> None:
        with self.assertRaises(DBAPIError):
            with self.app_engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        UPDATE security_trial.role_templates
                        SET display_name='Changed'
                        WHERE role_template_id=:r
                        """
                    ),
                    {"r":ROLE["doctor"]},
                )
        with self.assertRaises(DBAPIError):
            with self.app_engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        UPDATE security_trial.role_policy_versions
                        SET version_number=2
                        WHERE policy_version_id=:p
                        """
                    ),
                    {"p":POLICY_VERSION},
                )
        with self.assertRaises(DBAPIError):
            with self.admin_engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        UPDATE security_trial.permissions
                        SET permission_key='tampered.permission.key'
                        WHERE permission_id=:permission
                        """
                    ),
                    {"permission":PERMISSION["doctor"]},
                )
        with self.assertRaises(DBAPIError):
            with self.admin_engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        DELETE FROM security_trial.role_template_permissions
                        WHERE role_template_id=:role AND permission_id=:permission
                        """
                    ),
                    {"role":ROLE["doctor"],"permission":PERMISSION["doctor"]},
                )

    def test_direct_app_cannot_publish_a_draft_combination_or_edit_policy(self) -> None:
        with self.assertRaises(DBAPIError):
            with self.app_engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        INSERT INTO security_trial.role_combinations
                            (combination_id,policy_version_id,combination_key,
                             scope_type,combination_state)
                        VALUES (:id,:p,'APP_CREATED','branch','draft')
                        """
                    ),
                    {"id":new_id(),"p":POLICY_VERSION},
                )

    def test_direct_app_cannot_create_objects_in_prototype_schema(self) -> None:
        with self.assertRaises(DBAPIError):
            with self.app_engine.begin() as connection:
                connection.exec_driver_sql(
                    "CREATE TABLE security_trial.app_created_table (id INTEGER PRIMARY KEY)"
                )

    def test_published_combination_members_and_approvals_are_immutable(self) -> None:
        with self.assertRaises(DBAPIError):
            with self.admin_engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        UPDATE security_trial.role_combination_members
                        SET role_template_id=:replacement
                        WHERE combination_id=:combination
                          AND role_template_id=:current
                        """
                    ),
                    {
                        "replacement": ROLE["supervisor"],
                        "combination": COMBINATION["doctor_single"],
                        "current": ROLE["doctor"],
                    },
                )

        with self.assertRaises(DBAPIError):
            with self.admin_engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        UPDATE security_trial.role_combination_approvals
                        SET reason_code='ALTERED_AFTER_PUBLICATION'
                        WHERE combination_id=:combination
                          AND organization_id=1001
                          AND approval_domain='security'
                        """
                    ),
                    {"combination": COMBINATION["doctor_single"]},
                )

    def test_policy_version_cannot_publish_without_a_published_combination(self) -> None:
        draft_policy_id = new_id()
        with self.assertRaises(IntegrityError):
            with self.admin_engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        INSERT INTO security_trial.role_policy_versions
                            (policy_version_id,version_number,policy_state,
                             created_by_user_id,change_reference)
                        VALUES (:policy,2,'draft',:actor,'CI empty-policy publication guard')
                        """
                    ),
                    {"policy": draft_policy_id, "actor": SEED_USERS["grantor"]},
                )
                connection.execute(
                    text(
                        """
                        UPDATE security_trial.role_policy_versions
                        SET policy_state='published',published_by_user_id=:publisher
                        WHERE policy_version_id=:policy
                        """
                    ),
                    {"policy": draft_policy_id, "publisher": SEED_USERS["security"]},
                )

    def test_role_assignment_event_journal_rejects_update_and_delete(self) -> None:
        with self.app_engine.begin() as connection:
            assignment_id = self._request_and_activate(connection, ROLE["doctor"])

        with self.admin_engine.connect() as connection:
            event_id = connection.execute(
                text(
                    """
                    SELECT event_id
                    FROM security_trial.role_assignment_events
                    WHERE assignment_id=:assignment
                    ORDER BY event_seq
                    LIMIT 1
                    """
                ),
                {"assignment": assignment_id},
            ).scalar_one()
            connection.rollback()

        with self.assertRaises(DBAPIError):
            with self.admin_engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        UPDATE security_trial.role_assignment_events
                        SET reason_code='TAMPERED'
                        WHERE event_id=:event
                        """
                    ),
                    {"event": event_id},
                )

        with self.assertRaises(DBAPIError):
            with self.admin_engine.begin() as connection:
                connection.execute(
                    text(
                        "DELETE FROM security_trial.role_assignment_events WHERE event_id=:event"
                    ),
                    {"event": event_id},
                )

    def test_expired_role_assignment_is_terminal(self) -> None:
        assignment_id = new_id()
        with self.app_engine.begin() as connection:
            self._prelock_membership(connection, self.user_id, self.membership_id)
            connection.execute(
                text(
                    """
                    INSERT INTO security_trial.role_assignments
                        (assignment_id,user_id,membership_id,role_template_id,policy_version_id,
                         assignment_state,requested_by_user_id,last_changed_by_user_id,
                         reason_code,request_correlation_id)
                    VALUES (:a,:u,:m,:role,:policy,'pending',:actor,:actor,'REQUESTED',:correlation)
                    """
                ),
                {
                    "a": assignment_id, "u": self.user_id, "m": self.membership_id,
                    "role": ROLE["doctor"], "policy": POLICY_VERSION,
                    "actor": SEED_USERS["grantor"], "correlation": new_id(),
                },
            )
            connection.execute(
                text(
                    """
                    UPDATE security_trial.role_assignments
                    SET assignment_state='expired',
                        last_changed_by_user_id=:actor,reason_code='EXPIRED'
                    WHERE assignment_id=:a
                    """
                ),
                {"a": assignment_id, "actor": SEED_USERS["grantor"]},
            )

        with self.assertRaises(IntegrityError):
            with self.app_engine.begin() as connection:
                self._prelock_membership(connection,self.user_id,self.membership_id)
                connection.execute(
                    text(
                        """
                        UPDATE security_trial.role_assignments
                        SET assignment_state='active',
                            approved_by_user_id=:approver,
                            last_changed_by_user_id=:approver,
                            reason_code='INVALID_EXPIRED_REVIVAL'
                        WHERE assignment_id=:a
                        """
                    ),
                    {"a": assignment_id, "approver": SEED_USERS["approver"]},
                )

    def test_concurrent_unapproved_role_additions_cannot_commit_an_unapproved_pair(self) -> None:
        barrier=Barrier(2)

        def add_role(role_template_id: str):
            try:
                with self.app_engine.begin() as connection:
                    barrier.wait(timeout=10)
                    self._request_and_activate(connection,role_template_id)
                return "committed"
            except DBAPIError:
                return "denied"

        with ThreadPoolExecutor(max_workers=2) as executor:
            first=executor.submit(add_role,ROLE["doctor"])
            second=executor.submit(add_role,ROLE["branch_admin"])
            outcomes=[first.result(timeout=30),second.result(timeout=30)]

        self.assertCountEqual(outcomes,["committed","denied"])
        with self.app_engine.connect() as connection:
            self._bootstrap(connection, bytes.fromhex("a1" * 32))
            active=connection.execute(
                text(
                    """
                    SELECT role_template_id
                    FROM security_trial.role_assignments
                    WHERE membership_id=:m AND assignment_state='active'
                    """
                ),
                {"m":self.membership_id},
            ).scalars().all()
            self.assertEqual(len(active),1)
            self.assertIn(str(active[0]),[ROLE["doctor"],ROLE["branch_admin"]])
            connection.rollback()



    def test_role_assignment_fks_point_to_canonical_identity_schema_not_shadow_tables(self) -> None:
        with self.admin_engine.connect() as connection:
            parent_tables = connection.execute(
                text(
                    """
                    SELECT to_regclass('identity.users') IS NOT NULL,
                           to_regclass('identity.memberships') IS NOT NULL,
                           to_regclass('security_trial.users') IS NOT NULL,
                           to_regclass('security_trial.memberships') IS NOT NULL
                    """
                )
            ).one()
            self.assertEqual(tuple(parent_tables), (True, True, False, False))

            references = connection.execute(
                text(
                    """
                    SELECT DISTINCT confrelid::regclass::text
                    FROM pg_constraint
                    WHERE conrelid = 'security_trial.role_assignments'::regclass
                      AND contype = 'f'
                    """
                )
            ).scalars().all()
            self.assertIn("identity.users", references)
            self.assertIn("identity.memberships", references)

    def test_direct_application_login_cannot_read_canonical_identity_tables(self) -> None:
        for statement in (
            "SELECT * FROM identity.users",
            "SELECT * FROM identity.memberships",
            "SELECT * FROM identity.sessions",
        ):
            with self.subTest(statement=statement):
                with self.app_engine.connect() as connection:
                    with self.assertRaises(DBAPIError):
                        connection.execute(text(statement))
                    connection.rollback()

    def test_direct_application_login_cannot_mutate_identity_ownership_or_user_state(self) -> None:
        attempts = (
            (
                "UPDATE identity.users SET account_state='disabled' WHERE user_id=:id",
                {"id": self.user_id},
            ),
            (
                "UPDATE identity.memberships SET user_id=:other WHERE membership_id=:id",
                {"other": new_id(), "id": self.membership_id},
            ),
            (
                "UPDATE identity.memberships SET scope_type='organization', branch_id=NULL "
                "WHERE membership_id=:id",
                {"id": self.membership_id},
            ),
        )
        for statement, params in attempts:
            with self.subTest(statement=statement):
                with self.app_engine.connect() as connection:
                    with self.assertRaises(DBAPIError):
                        connection.execute(text(statement), params)
                    connection.rollback()

    def test_suspended_and_disabled_users_fail_closed(self) -> None:
        user_id = "60000000-0000-0000-0000-000000000001"
        for account_state in ("suspended", "disabled"):
            with self.admin_engine.begin() as admin:
                admin.execute(
                    text(
                        """
                        UPDATE identity.users
                        SET account_state=:state,
                            suspended_at=CASE WHEN :state='suspended' THEN clock_timestamp() ELSE NULL END,
                            disabled_at=CASE WHEN :state='disabled' THEN clock_timestamp() ELSE NULL END
                        WHERE user_id=:user_id
                        """
                    ),
                    {"state": account_state, "user_id": user_id},
                )
            try:
                with self.app_engine.begin() as app:
                    self.assertEqual(self._bootstrap(app, bytes.fromhex("a1" * 32)), [])
                    self.assertEqual(self._visible_attendance(app), [])
            finally:
                with self.admin_engine.begin() as admin:
                    admin.execute(
                        text(
                            """
                            UPDATE identity.users
                            SET account_state='active', suspended_at=NULL, disabled_at=NULL
                            WHERE user_id=:user_id
                            """
                        ),
                        {"user_id": user_id},
                    )

    def test_membership_transition_command_is_the_only_application_state_change_path(self) -> None:
        with self.app_engine.begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(20261215, 77001)"))
            self._bootstrap(connection, bytes.fromhex("d4" * 32))
            connection.execute(
                text(
                    """
                    SELECT identity.transition_membership_state(
                        :membership_id, 'suspended', 'INTEGRATION_TEST'
                    )
                    """
                ),
                {"membership_id": self.membership_id},
            )

        with self.app_engine.connect() as connection:
            privileges = connection.execute(
                text(
                    "SELECT has_table_privilege(current_user,'identity.memberships','SELECT'), "
                    "has_function_privilege(current_user, "
                    "'identity.transition_membership_state(uuid,text,text)','EXECUTE')"
                )
            ).one()
            self.assertEqual(tuple(privileges), (False, True))
            connection.rollback()

    def test_session_composite_fk_and_context_shape_share_canonical_membership(self) -> None:
        other_user = new_id()
        with self.admin_engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO identity.users (user_id,account_state) "
                    "VALUES (:user_id,'active')"
                ),
                {"user_id": other_user},
            )
            connection.execute(
                text(
                    """
                    INSERT INTO identity.sessions
                        (session_id,user_id,session_secret_digest,csrf_token_digest,
                         credential_version,selected_context_kind,selected_membership_id,
                         context_version,session_policy_version,idle_expires_at,absolute_expires_at)
                    VALUES
                        (:session_id,:user_id,:digest,:csrf,1,'tenant_membership',:membership,
                         3,'TEST_POLICY',CURRENT_TIMESTAMP + INTERVAL '1 hour',
                         CURRENT_TIMESTAMP + INTERVAL '8 hours')
                    """
                ),
                {
                    "session_id": new_id(),
                    "user_id": self.user_id,
                    "digest": bytes.fromhex("81" * 32),
                    "csrf": bytes.fromhex("82" * 32),
                    "membership": self.membership_id,
                },
            )

        with self.assertRaises(IntegrityError):
            with self.admin_engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        INSERT INTO identity.sessions
                            (session_id,user_id,session_secret_digest,csrf_token_digest,
                             credential_version,selected_context_kind,selected_membership_id,
                             session_policy_version,idle_expires_at,absolute_expires_at)
                        VALUES
                            (:session_id,:user_id,:digest,:csrf,1,'tenant_membership',:membership,
                             'TEST_POLICY',CURRENT_TIMESTAMP + INTERVAL '1 hour',
                             CURRENT_TIMESTAMP + INTERVAL '8 hours')
                        """
                    ),
                    {
                        "session_id": new_id(),
                        "user_id": other_user,
                        "digest": bytes.fromhex("83" * 32),
                        "csrf": bytes.fromhex("84" * 32),
                        "membership": self.membership_id,
                    },
                )

        with self.assertRaises(IntegrityError):
            with self.admin_engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        INSERT INTO identity.sessions
                            (session_id,user_id,session_secret_digest,csrf_token_digest,
                             credential_version,selected_context_kind,selected_membership_id,
                             session_policy_version,idle_expires_at,absolute_expires_at)
                        VALUES
                            (:session_id,:user_id,:digest,:csrf,1,'none',:membership,
                             'TEST_POLICY',CURRENT_TIMESTAMP + INTERVAL '1 hour',
                             CURRENT_TIMESTAMP + INTERVAL '8 hours')
                        """
                    ),
                    {
                        "session_id": new_id(),
                        "user_id": self.user_id,
                        "digest": bytes.fromhex("85" * 32),
                        "csrf": bytes.fromhex("86" * 32),
                        "membership": self.membership_id,
                    },
                )

    def test_function_owner_is_nonlogin_and_definer_entrypoints_are_hardened(self) -> None:
        with self.admin_engine.connect() as connection:
            owner = connection.execute(
                text(
                    """
                    SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole,
                           rolreplication, rolbypassrls
                    FROM pg_roles WHERE rolname='hudoorak_security_fn_owner'
                    """
                )
            ).one()
            self.assertEqual(tuple(owner), (False, False, False, False, False, False))

            functions = connection.execute(
                text(
                    """
                    SELECT p.proname, p.prosecdef, pg_get_userbyid(p.proowner), p.proconfig
                    FROM pg_proc p
                    JOIN pg_namespace n ON n.oid=p.pronamespace
                    WHERE (n.nspname,p.proname) IN (
                        ('security_trial','lock_and_guard_role_assignment'),
                        ('security_trial','record_role_assignment_event'),
                        ('security_trial','assert_exact_active_role_set'),
                        ('security_trial','deferred_role_set_check'),
                        ('identity','transition_membership_state')
                    )
                    """
                )
            ).all()
            self.assertEqual(len(functions), 5)
            for name, is_definer, function_owner, config in functions:
                self.assertTrue(is_definer, name)
                self.assertEqual(function_owner, "hudoorak_security_fn_owner", name)
                self.assertIn("search_path=pg_catalog, pg_temp", config, name)
            connection.rollback()

    def test_application_cannot_set_role_to_identity_function_owner(self) -> None:
        with self.app_engine.connect() as connection:
            with self.assertRaises(DBAPIError):
                connection.execute(text("SET ROLE hudoorak_security_fn_owner"))
            connection.rollback()


    def test_membership_transition_writes_protected_append_only_lifecycle_event(self) -> None:
        with self.app_engine.begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(20261215, 77001)"))
            self._bootstrap(connection, bytes.fromhex("d4" * 32))
            connection.execute(
                text(
                    """
                    SELECT identity.transition_membership_state(
                        :membership_id, 'suspended', 'JOURNAL_TEST'
                    )
                    """
                ),
                {"membership_id": self.membership_id},
            )

        with self.admin_engine.connect() as connection:
            event = connection.execute(
                text(
                    """
                    SELECT membership_id, user_id, from_state, to_state,
                           actor_user_id, reason_code
                    FROM private_identity.membership_lifecycle_events
                    WHERE membership_id=:membership_id
                    ORDER BY event_seq DESC LIMIT 1
                    """
                ),
                {"membership_id": self.membership_id},
            ).one()
            self.assertEqual(str(event[0]), self.membership_id)
            self.assertEqual(str(event[1]), self.user_id)
            self.assertEqual(event[2:4], ("active", "suspended"))
            # This test bootstraps the seeded account-only platform session.
            # Its verified owner, not the target Membership owner or any caller-
            # supplied actor ID, is the audit actor.
            self.assertEqual(
                str(event[4]), "60000000-0000-0000-0000-000000000001"
            )
            self.assertEqual(event[5], "JOURNAL_TEST")

            with self.assertRaises(DBAPIError):
                connection.execute(
                    text(
                        """
                        UPDATE private_identity.membership_lifecycle_events
                        SET reason_code='TAMPERED'
                        WHERE membership_id=:membership_id
                        """
                    ),
                    {"membership_id": self.membership_id},
                )
            connection.rollback()

        with self.app_engine.connect() as connection:
            with self.assertRaises(DBAPIError):
                connection.execute(
                    text("SELECT * FROM private_identity.membership_lifecycle_events")
                )
            connection.rollback()



    def test_membership_relationship_identity_is_immutable_even_for_privileged_sql(self) -> None:
        candidate_user = new_id()
        alternative_branch = uuid.uuid4().int % 10000000 + 50000000
        with self.admin_engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO identity.users(user_id,account_state) "
                    "VALUES (:user_id,'active')"
                ),
                {"user_id": candidate_user},
            )
            connection.execute(
                text(
                    "INSERT INTO tenant.branches (id,organization_id,status) "
                    "VALUES (:branch_id,1002,'active')"
                ),
                {"branch_id": alternative_branch},
            )

        attempts = (
            (
                "UPDATE identity.memberships SET membership_id=:new_id WHERE membership_id=:id",
                {"new_id": new_id(), "id": self.membership_id},
            ),
            (
                "UPDATE identity.memberships SET user_id=:new_user WHERE membership_id=:id",
                {"new_user": candidate_user, "id": self.membership_id},
            ),
            (
                "UPDATE identity.memberships SET organization_id=1002, branch_id=:branch_id "
                "WHERE membership_id=:id",
                {"branch_id": alternative_branch, "id": self.membership_id},
            ),
            (
                "UPDATE identity.memberships SET scope_type='organization', branch_id=NULL "
                "WHERE membership_id=:id",
                {"id": self.membership_id},
            ),
            (
                "UPDATE identity.memberships SET branch_id=:branch_id WHERE membership_id=:id",
                {"branch_id": alternative_branch, "id": self.membership_id},
            ),
        )
        for statement, params in attempts:
            with self.subTest(statement=statement):
                with self.assertRaises(DBAPIError):
                    with self.admin_engine.begin() as connection:
                        connection.execute(text(statement), params)

    def test_none_and_platform_session_shapes_are_valid_only_with_null_membership(self) -> None:
        sessions = (
            ("none", bytes.fromhex("91" * 32), bytes.fromhex("92" * 32)),
            ("platform", bytes.fromhex("93" * 32), bytes.fromhex("94" * 32)),
        )
        with self.admin_engine.begin() as connection:
            for context_kind, secret_digest, csrf_digest in sessions:
                connection.execute(
                    text(
                        """
                        INSERT INTO identity.sessions
                            (session_id,user_id,session_secret_digest,csrf_token_digest,
                             credential_version,selected_context_kind,selected_membership_id,
                             context_version,session_policy_version,idle_expires_at,absolute_expires_at)
                        VALUES
                            (:session_id,:user_id,:secret_digest,:csrf_digest,1,:context_kind,NULL,
                             0,'TEST_POLICY',CURRENT_TIMESTAMP + INTERVAL '1 hour',
                             CURRENT_TIMESTAMP + INTERVAL '8 hours')
                        """
                    ),
                    {
                        "session_id": new_id(),
                        "user_id": self.user_id,
                        "secret_digest": secret_digest,
                        "csrf_digest": csrf_digest,
                        "context_kind": context_kind,
                    },
                )

            stored = connection.execute(
                text(
                    """
                    SELECT selected_context_kind, selected_membership_id
                    FROM identity.sessions
                    WHERE session_secret_digest IN (:none_digest, :platform_digest)
                    ORDER BY selected_context_kind
                    """
                ),
                {
                    "none_digest": sessions[0][1],
                    "platform_digest": sessions[1][1],
                },
            ).all()
            self.assertEqual(
                [(row[0], row[1]) for row in stored],
                [("none", None), ("platform", None)],
            )


    @classmethod
    def _seed_unified_bootstrap_rows(cls) -> None:
        with cls.admin_engine.begin() as connection:
            connection.execute(text("INSERT INTO tenant.branches(id,organization_id,status) VALUES (880001,1001,'active'),(880002,1001,'active'),(880003,1002,'active')"))
            connection.execute(
                text("INSERT INTO identity.users(user_id,account_state,credential_version) VALUES (:u,'active',1)"),
                {"u": "60000000-0000-0000-0000-000000000001"},
            )
            connection.execute(text("""
                INSERT INTO identity.memberships
                    (membership_id,user_id,organization_id,scope_type,branch_id,membership_state)
                VALUES
                    ('60000000-0000-0000-0000-000000000101','60000000-0000-0000-0000-000000000001',1001,'branch',880001,'active'),
                    ('60000000-0000-0000-0000-000000000102','60000000-0000-0000-0000-000000000001',1001,'branch',880002,'active'),
                    ('60000000-0000-0000-0000-000000000103','60000000-0000-0000-0000-000000000001',1001,'organization',NULL,'active')
            """))
            connection.execute(text("""
                INSERT INTO identity.sessions
                    (session_id,user_id,session_secret_digest,csrf_token_digest,credential_version,
                     selected_context_kind,selected_membership_id,context_version,session_policy_version,
                     idle_expires_at,absolute_expires_at,secret_version)
                VALUES
                    ('60000000-0000-0000-0000-000000000201','60000000-0000-0000-0000-000000000001',
                     decode(repeat('a1',32),'hex'),decode(repeat('c1',32),'hex'),1,
                     'tenant_membership','60000000-0000-0000-0000-000000000101',1,'ci-policy-v1',
                     clock_timestamp()+interval '1 hour',clock_timestamp()+interval '8 hours',1),
                    ('60000000-0000-0000-0000-000000000202','60000000-0000-0000-0000-000000000001',
                     decode(repeat('b2',32),'hex'),decode(repeat('c2',32),'hex'),1,
                     'tenant_membership','60000000-0000-0000-0000-000000000102',2,'ci-policy-v1',
                     clock_timestamp()+interval '1 hour',clock_timestamp()+interval '8 hours',1),
                    ('60000000-0000-0000-0000-000000000203','60000000-0000-0000-0000-000000000001',
                     decode(repeat('c3',32),'hex'),decode(repeat('c3',32),'hex'),1,
                     'tenant_membership','60000000-0000-0000-0000-000000000103',3,'ci-policy-v1',
                     clock_timestamp()+interval '1 hour',clock_timestamp()+interval '8 hours',1),
                    ('60000000-0000-0000-0000-000000000204','60000000-0000-0000-0000-000000000001',
                     decode(repeat('d4',32),'hex'),decode(repeat('d4',32),'hex'),1,
                     'none',NULL,4,'ci-policy-v1',
                     clock_timestamp()+interval '1 hour',clock_timestamp()+interval '8 hours',1)
            """))
            connection.execute(text("""
                INSERT INTO app_data.attendance_records(organization_id,branch_id,event_label)
                VALUES (1001,880001,'unified-branch-one'),(1001,880002,'unified-branch-two'),(1002,880003,'unified-other-organization')
            """))
            connection.execute(
                text(
                    """
                    INSERT INTO security_trial.platform_admin_grants
                        (user_id,permission_key,grant_state,granted_by_user_id,reason_code)
                    VALUES
                        (:user,:users,'active',:grantor,'CI_PLATFORM_ADMIN'),
                        (:user,:credentials,'active',:grantor,'CI_PLATFORM_ADMIN'),
                        (:user,:organizations,'active',:grantor,'CI_PLATFORM_ADMIN'),
                        (:user,:branches,'active',:grantor,'CI_PLATFORM_ADMIN'),
                        (:user,:memberships,'active',:grantor,'CI_PLATFORM_ADMIN')
                    """
                ),
                {
                    "user": "60000000-0000-0000-0000-000000000001",
                    "grantor": SEED_USERS["security"],
                    "users": "platform.users.manage",
                    "credentials": "platform.credentials.reset",
                    "organizations": "platform.organizations.manage",
                    "branches": "platform.branches.manage",
                    "memberships": "platform.memberships.manage",
                },
            )


    def _bootstrap(self, connection, digest: bytes):
        return connection.execute(
            text("SELECT * FROM identity.resolve_session_bootstrap(:digest)"),
            {"digest": digest},
        ).mappings().all()

    def _visible_attendance(self, connection):
        return connection.execute(
            text("SELECT event_label FROM app_data.attendance_records ORDER BY event_label")
        ).scalars().all()


    def _run_context_cleanup(self, batch_size: int = 10) -> int:
        # The executor is NOLOGIN; SET LOCAL ROLE is used only from the
        # disposable CI administrator connection to exercise its EXECUTE grant.
        with self.admin_engine.begin() as connection:
            connection.execute(text("SET LOCAL ROLE hudoorak_context_cleanup_executor"))
            return connection.execute(
                text("SELECT private_auth.cleanup_expired_request_contexts(:batch_size)"),
                {"batch_size": batch_size},
            ).scalar_one()

    def _create_committed_capability(self) -> str:
        with self.app_engine.begin() as connection:
            self.assertEqual(len(self._bootstrap(connection, bytes.fromhex("a1" * 32))), 1)
            return connection.execute(
                text("SELECT current_setting('app.request_context_id', true)")
            ).scalar_one()

    def _age_capability_for_cleanup_test(self, token: str) -> None:
        with self.admin_engine.begin() as connection:
            updated = connection.execute(
                text(
                    "UPDATE private_auth.request_contexts "
                    "SET issued_at=pg_catalog.clock_timestamp()-INTERVAL '48 hours' "
                    "WHERE capability_id::text=:token"
                ),
                {"token": token},
            )
            self.assertEqual(updated.rowcount, 1)

    def _count_capability(self, token: str) -> int:
        with self.admin_engine.connect() as connection:
            count = connection.execute(
                text(
                    "SELECT count(*) FROM private_auth.request_contexts "
                    "WHERE capability_id::text=:token"
                ),
                {"token": token},
            ).scalar_one()
            connection.rollback()
            return count


    def _seed_cleanup_scheduler_backlog(
        self, eligible_rows: int, recent_rows: int = 5
    ) -> tuple[int, list[str]]:
        if eligible_rows < 8:
            raise ValueError("The benchmark dataset must include at least eight real Bootstrap rows.")

        # These real Bootstrap requests model application issuance while the
        # cleanup scheduler is paused. Bulk synthetic rows scale the backlog
        # without turning thousands of benchmark rows into thousands of sessions.
        issued_tokens = [self._create_committed_capability() for _ in range(8)]
        seed_token = issued_tokens[0]

        with self.admin_engine.begin() as connection:
            seed = connection.execute(
                text("""
                    SELECT deployment_generation, session_id, user_id,
                           membership_id, scope_type, organization_id, branch_id
                    FROM private_auth.request_contexts
                    WHERE capability_id::text=:token
                """),
                {"token": seed_token},
            ).one()

            connection.execute(
                text("""
                    UPDATE private_auth.request_contexts
                       SET issued_at=pg_catalog.clock_timestamp()-INTERVAL '48 hours'
                     WHERE capability_id::text=ANY(CAST(:tokens AS text[]))
                """),
                {"tokens": issued_tokens},
            )

            synthetic_eligible = eligible_rows - len(issued_tokens)
            if synthetic_eligible:
                connection.execute(
                    text("""
                        INSERT INTO private_auth.request_contexts (
                            capability_id, backend_pid, transaction_id,
                            deployment_generation, context_kind, session_id, user_id,
                            membership_id, scope_type, organization_id,
                            branch_id, issued_at
                        )
                        SELECT
                            pg_catalog.gen_random_uuid(),
                            650000000 + generated.row_number::integer,
                            (6500000000000000000::numeric
                                + generated.row_number)::text::xid8,
                            :generation, 'tenant_membership', :session_id, :user_id,
                            :membership_id, :scope_type, :organization_id,
                            :branch_id,
                            pg_catalog.clock_timestamp()-INTERVAL '48 hours'
                        FROM pg_catalog.generate_series(1, :row_count)
                             AS generated(row_number)
                    """),
                    {
                        "generation": seed[0],
                        "session_id": seed[1],
                        "user_id": seed[2],
                        "membership_id": seed[3],
                        "scope_type": seed[4],
                        "organization_id": seed[5],
                        "branch_id": seed[6],
                        "row_count": synthetic_eligible,
                    },
                )

            recent_tokens = connection.execute(
                text("""
                    INSERT INTO private_auth.request_contexts (
                        capability_id, backend_pid, transaction_id,
                        deployment_generation, context_kind, session_id, user_id,
                        membership_id, scope_type, organization_id,
                        branch_id, issued_at
                    )
                    SELECT
                        pg_catalog.gen_random_uuid(),
                        660000000 + generated.row_number::integer,
                        (6600000000000000000::numeric
                            + generated.row_number)::text::xid8,
                        :generation, 'tenant_membership', :session_id, :user_id,
                        :membership_id, :scope_type, :organization_id,
                        :branch_id, pg_catalog.clock_timestamp()
                    FROM pg_catalog.generate_series(1, :recent_count)
                         AS generated(row_number)
                    RETURNING capability_id::text
                """),
                {
                    "generation": seed[0],
                    "session_id": seed[1],
                    "user_id": seed[2],
                    "membership_id": seed[3],
                    "scope_type": seed[4],
                    "organization_id": seed[5],
                    "branch_id": seed[6],
                    "recent_count": recent_rows,
                },
            ).scalars().all()

        return eligible_rows, recent_tokens


    def _physical_container_exec(
        self,
        *args: str,
        password: str | None = "postgres",
        timeout: int = 60,
        check: bool = True,
        input_text: str | None = None,
    ):
        if not SOURCE_PG_CONTAINER:
            self.fail("The disposable source PostgreSQL container is not configured.")
        command = ["docker", "exec"]
        # docker exec drops stdin unless -i is specified. File-writing
        # operations in the physical PITR fixture must explicitly keep it open.
        if input_text is not None:
            command.append("-i")
        command.extend(["--user", "postgres"])
        if password is not None:
            command.extend(["--env", f"PGPASSWORD={password}"])
        command.extend([SOURCE_PG_CONTAINER, *args])
        try:
            result = subprocess.run(
                command,
                input=input_text,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            self.fail(f"Docker PostgreSQL command timed out: {args!r}; {exc}")
        if check and result.returncode != 0:
            self.fail(
                f"Docker PostgreSQL command failed ({result.returncode}): {args!r}\n"
                f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
            )
        return result

    def _physical_write_file(self, path: str, content: str, append: bool = False) -> None:
        operator = ">>" if append else ">"
        self._physical_container_exec(
            "sh", "-c", f"cat {operator} {path}", input_text=content
        )

    def _physical_psql(self, port: int, sql: str, login: str = "postgres") -> str:
        password = "postgres" if login == "postgres" else APP_PASSWORD
        result = self._physical_container_exec(
            "psql",
            "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1",
            "-h", "127.0.0.1", "-p", str(port),
            "-U", login, "-d", "hudoorak_unified_authz_test",
            "-c", sql,
            password=password,
            timeout=90,
        )
        return result.stdout.strip()

    def _physical_start_cluster(self, data_dir: str, port: int, log_file: str) -> None:
        result = self._physical_container_exec(
            "pg_ctl", "-D", data_dir, "-l", log_file,
            "-o", f"-p {port} -h 127.0.0.1 -k /tmp",
            "-w", "-t", "60", "start",
            timeout=90,
            check=False,
        )
        if result.returncode != 0:
            log_tail = self._physical_container_exec(
                "tail", "-n", "120", log_file,
                check=False,
                timeout=10,
            )
            self.fail(
                f"PostgreSQL clone failed to start on port {port}.\n"
                f"pg_ctl stdout:\n{result.stdout}\n"
                f"pg_ctl stderr:\n{result.stderr}\n"
                f"server log tail:\n{log_tail.stdout}\n{log_tail.stderr}"
            )

    def _physical_stop_cluster(self, data_dir: str) -> None:
        self._physical_container_exec(
            "pg_ctl", "-D", data_dir, "-m", "immediate",
            "-w", "-t", "30", "stop",
            check=False,
            timeout=45,
        )

    def _wait_for_archived_wal(
        self, archive_dir: str, wal_name: str, port: int
    ) -> None:
        wal_path = f"{archive_dir}/{wal_name}"
        for _ in range(120):
            result = self._physical_container_exec(
                "test", "-s", wal_path, check=False, timeout=10
            )
            if result.returncode == 0:
                return
            time.sleep(0.25)

        archive_listing = self._physical_container_exec(
            "ls", "-lah", archive_dir, check=False, timeout=10
        )
        archiver_state = self._physical_psql(
            port,
            """
            SELECT concat_ws(
                '|',
                archived_count::text,
                coalesce(last_archived_wal,''),
                coalesce(last_archived_time::text,''),
                failed_count::text,
                coalesce(last_failed_wal,''),
                coalesce(last_failed_time::text,'')
            )
            FROM pg_catalog.pg_stat_archiver
            """,
        )
        archive_command = self._physical_psql(port, "SHOW archive_command")
        self.fail(
            f"WAL segment {wal_name} was not archived to {archive_dir}. "
            f"pg_stat_archiver={archiver_state!r}; "
            f"archive_command={archive_command!r}; "
            f"archive directory:\n{archive_listing.stdout}\n{archive_listing.stderr}"
        )

    def _physical_rotate_generation_and_prove_denial(
        self, port: int, old_token: str, new_generation: str
    ) -> None:
        token_id = str(uuid.UUID(old_token))
        generation_id = str(uuid.UUID(new_generation))
        sql = f"""
            BEGIN;
            UPDATE private_auth.request_contexts
               SET backend_pid=pg_catalog.pg_backend_pid(),
                   transaction_id=pg_catalog.pg_current_xact_id()
             WHERE capability_id='{token_id}'::uuid;
            SELECT 'aligned_rows=' || count(*)::text
              FROM private_auth.request_contexts
             WHERE capability_id='{token_id}'::uuid;

            SET SESSION AUTHORIZATION hudoorak_app;
            SELECT pg_catalog.set_config(
                'app.request_context_id','{token_id}',true
            ) IS NOT NULL;
            SELECT 'before_context=' || count(*)::text
              FROM private_auth.current_request_context();
            SELECT 'before_attendance=' || count(*)::text
              FROM app_data.attendance_records;

            RESET SESSION AUTHORIZATION;
            SET LOCAL ROLE hudoorak_restore_operator;
            UPDATE private_auth.deployment_gate
               SET generation_id='{generation_id}'::uuid,
                   admission_state='active',
                   changed_at=pg_catalog.clock_timestamp()
             WHERE singleton IS TRUE;
            RESET ROLE;

            SET SESSION AUTHORIZATION hudoorak_app;
            SELECT 'after_context=' || count(*)::text
              FROM private_auth.current_request_context();
            SELECT 'after_attendance=' || count(*)::text
              FROM app_data.attendance_records;

            RESET SESSION AUTHORIZATION;
            SET LOCAL ROLE hudoorak_restore_operator;
            DELETE FROM private_auth.request_contexts;
            RESET ROLE;
            COMMIT;
        """
        output = self._physical_psql(port, sql)
        lines = {line.strip() for line in output.splitlines() if line.strip()}
        expected = {
            "aligned_rows=1",
            "before_context=1",
            "before_attendance=1",
            "after_context=0",
            "after_attendance=0",
        }
        self.assertTrue(
            expected.issubset(lines),
            msg=(
                f"Generation fence proof did not produce expected fail-closed results "
                f"on port {port}. Expected {sorted(expected)}, got {sorted(lines)}. "
                f"Full output: {output}"
            ),
        )

        remaining = self._physical_psql(
            port,
            f"SELECT count(*) FROM private_auth.request_contexts "
            f"WHERE capability_id='{token_id}'::uuid",
        )
        self.assertEqual(remaining, "0", "Restore admission must invalidate the copied Capability.")

        active_generation = self._physical_psql(
            port,
            "SELECT generation_id::text FROM private_auth.deployment_gate "
            "WHERE singleton IS TRUE AND admission_state='active'",
        )
        self.assertEqual(active_generation, generation_id)

    def _physical_bootstrap_as_application(
        self, port: int, expected_generation: str
    ) -> None:
        output = self._physical_psql(
            port,
            """
            BEGIN;
            SELECT 'bootstrap_rows=' || count(*)::text
              FROM identity.resolve_session_bootstrap(
                  pg_catalog.decode(pg_catalog.repeat('a1',32),'hex')
              );
            SELECT 'attendance_rows=' || count(*)::text
              FROM app_data.attendance_records;
            SELECT 'fresh_token=' ||
                   pg_catalog.current_setting('app.request_context_id',true);
            COMMIT;
            """,
            login="hudoorak_app",
        )
        lines = [line.strip() for line in output.splitlines() if line.strip()]
        self.assertIn("bootstrap_rows=1", lines, msg=f"Fresh Bootstrap failed on port {port}: {output}")
        self.assertIn("attendance_rows=1", lines, msg=f"Branch-scoped attendance check failed: {output}")
        fresh_token = next(
            (line.split("=", 1)[1] for line in lines if line.startswith("fresh_token=")),
            None,
        )
        self.assertTrue(fresh_token, f"Fresh Bootstrap did not set a new Capability: {output}")
        stored_generation = self._physical_psql(
            port,
            "SELECT deployment_generation::text "
            "FROM private_auth.request_contexts "
            f"WHERE capability_id::text='{fresh_token}'",
        )
        self.assertEqual(stored_generation, str(uuid.UUID(expected_generation)))

    def test_unified_parent_tables_exist_exactly_once_and_use_canonical_columns(self) -> None:
        with psycopg.connect(ADMIN_URL.replace("postgresql+psycopg://", "postgresql://", 1)) as admin:
            rows = admin.execute("""
                SELECT n.nspname,c.relname,count(*)
                FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE c.relkind='r' AND (n.nspname,c.relname) IN (
                    ('tenant','organizations'),('tenant','branches'),
                    ('identity','users'),('identity','memberships'),('identity','sessions')
                )
                GROUP BY n.nspname,c.relname ORDER BY n.nspname,c.relname
            """).fetchall()
            self.assertEqual(len(rows),5)
            self.assertTrue(all(row[2] == 1 for row in rows))
            columns = {row[0] for row in admin.execute("""
                SELECT column_name FROM information_schema.columns
                WHERE table_schema='identity' AND table_name='memberships'
            """).fetchall()}
            self.assertIn("scope_type",columns)
            self.assertNotIn("scope_kind",columns)
            session_columns = {row[0] for row in admin.execute("""
                SELECT column_name FROM information_schema.columns
                WHERE table_schema='identity' AND table_name='sessions'
            """).fetchall()}
            self.assertIn("revoked_at",session_columns)
            self.assertIn("revocation_reason",session_columns)
            self.assertNotIn("session_state",session_columns)

    def test_roleassignment_rls_fails_closed_without_trusted_context(self) -> None:
        with self.app_engine.connect() as connection:
            visible = connection.execute(
                text("SELECT count(*) FROM security_trial.role_assignments WHERE membership_id=:m"),
                {"m": self.membership_id},
            ).scalar_one()
            self.assertEqual(visible, 0)
            connection.rollback()

        with self.assertRaises(DBAPIError):
            with self.app_engine.begin() as connection:
                connection.execute(text("""
                    INSERT INTO security_trial.role_assignments
                        (assignment_id,user_id,membership_id,role_template_id,policy_version_id,
                         assignment_state,requested_by_user_id,last_changed_by_user_id,
                         reason_code,request_correlation_id)
                    VALUES (:a,:u,:m,:role,:policy,'pending',:actor,:actor,
                            'NO_TRUSTED_CONTEXT',:correlation)
                """), {
                    "a": new_id(), "u": self.user_id, "m": self.membership_id,
                    "role": ROLE["doctor"], "policy": POLICY_VERSION,
                    "actor": SEED_USERS["grantor"], "correlation": new_id(),
                })

    def test_roleassignment_rls_denies_cross_branch_target_membership(self) -> None:
        foreign_membership = new_id()
        foreign_branch = uuid.uuid4().int % 10000000 + 90000000
        with self.admin_engine.begin() as connection:
            connection.execute(text("""
                INSERT INTO tenant.branches (id,organization_id,status)
                VALUES (:branch,1001,'active')
            """), {"branch": foreign_branch})
            connection.execute(text("""
                INSERT INTO identity.memberships
                    (membership_id,user_id,organization_id,branch_id,scope_type,membership_state)
                VALUES (:membership,:user_id,1001,:branch,'branch','active')
            """), {
                "membership": foreign_membership,
                "user_id": self.user_id,
                "branch": foreign_branch,
            })
        self.extra_membership_ids.append(foreign_membership)

        with self.app_engine.begin() as connection:
            self.assertEqual(len(self._bootstrap(connection, bytes.fromhex("a1" * 32))), 1)
            visible = connection.execute(text("""
                SELECT count(*) FROM security_trial.role_assignments
                WHERE membership_id=:membership
            """), {"membership": foreign_membership}).scalar_one()
            self.assertEqual(visible, 0)

        with self.assertRaises(DBAPIError):
            with self.app_engine.begin() as connection:
                self._bootstrap(connection, bytes.fromhex("a1" * 32))
                connection.execute(text("""
                    INSERT INTO security_trial.role_assignments
                        (assignment_id,user_id,membership_id,role_template_id,policy_version_id,
                         assignment_state,requested_by_user_id,last_changed_by_user_id,
                         reason_code,request_correlation_id)
                    VALUES (:a,:u,:m,:role,:policy,'pending',:actor,:actor,
                            'CROSS_BRANCH_DENIED',:correlation)
                """), {
                    "a": new_id(), "u": self.user_id, "m": foreign_membership,
                    "role": ROLE["doctor"], "policy": POLICY_VERSION,
                    "actor": SEED_USERS["grantor"], "correlation": new_id(),
                })

    def test_bootstrap_then_rls_read_then_roleassignment_write_in_one_transaction(self) -> None:
        assignment_id = None
        with self.app_engine.begin() as connection:
            resolved = self._bootstrap(connection, bytes.fromhex("a1"*32))
            self.assertEqual(len(resolved),1)
            self.assertEqual(str(resolved[0]["resolved_membership_id"]),"60000000-0000-0000-0000-000000000101")
            self.assertEqual(self._visible_attendance(connection),["unified-branch-one"])

            assignment_id = new_id()
            connection.execute(text("""
                INSERT INTO security_trial.role_assignments
                    (assignment_id,user_id,membership_id,role_template_id,policy_version_id,
                     assignment_state,requested_by_user_id,approved_by_user_id,last_changed_by_user_id,
                     reason_code,request_correlation_id)
                VALUES
                    (:assignment,'60000000-0000-0000-0000-000000000001',
                     '60000000-0000-0000-0000-000000000101',:role,:policy,
                     'pending',:actor,NULL,:actor,'UNIFIED_BOOTSTRAP_RBAC_TEST',:correlation)
            """),{
                "assignment":assignment_id,"role":ROLE["doctor"],"policy":POLICY_VERSION,
                "actor":SEED_USERS["grantor"],"correlation":new_id()
            })
            self.assertIsNotNone(assignment_id)

        # The app role cannot read the protected audit journal; verify the
        # trigger-generated event after commit through the isolated admin role.
        with self.admin_engine.connect() as verifier:
            count = verifier.execute(
                text("SELECT count(*) FROM security_trial.role_assignment_events WHERE assignment_id=:id"),
                {"id": assignment_id},
            ).scalar_one()
            self.assertEqual(count, 1)
            verifier.rollback()

    def test_forged_gucs_without_private_capability_return_no_rows(self) -> None:
        with self.app_engine.begin() as connection:
            connection.execute(text("SELECT set_config('app.request_context_id','not-a-real-capability',true)"))
            connection.execute(text("SELECT set_config('app.organization_id','1001',true)"))
            connection.execute(text("SELECT set_config('app.branch_id','880002',true)"))
            self.assertEqual(self._visible_attendance(connection),[])

    def test_capability_replay_after_commit_fails_in_new_transaction(self) -> None:
        with self.app_engine.begin() as connection:
            self._bootstrap(connection,bytes.fromhex("a1"*32))
            token=connection.execute(text("SELECT current_setting('app.request_context_id',true)")).scalar_one()
            self.assertTrue(token)
        with self.app_engine.begin() as connection:
            connection.execute(text("SELECT set_config('app.request_context_id',:token,true)"),{"token":token})
            self.assertEqual(self._visible_attendance(connection),[])

    def test_second_membership_cannot_replace_first_context_in_same_transaction(self) -> None:
        with self.app_engine.connect() as connection:
            transaction=connection.begin()
            self._bootstrap(connection,bytes.fromhex("a1"*32))
            with self.assertRaises(DBAPIError):
                self._bootstrap(connection,bytes.fromhex("b2"*32))
            transaction.rollback()

    def test_secret_rotation_invalidates_old_digest_and_accepts_only_new_digest(self) -> None:
        old=bytes.fromhex("a1"*32)
        new=bytes.fromhex("d4"*32)
        with self.admin_engine.begin() as connection:
            connection.execute(text("""
                UPDATE identity.sessions
                SET session_secret_digest=:new_digest,secret_version=secret_version+1,
                    last_secret_rotated_at=clock_timestamp()
                WHERE session_id='60000000-0000-0000-0000-000000000201'
            """),{"new_digest":new})
        try:
            with self.app_engine.begin() as connection:
                self.assertEqual(self._bootstrap(connection,old),[])
            with self.app_engine.begin() as connection:
                self.assertEqual(len(self._bootstrap(connection,new)),1)
        finally:
            with self.admin_engine.begin() as connection:
                connection.execute(text("""
                    UPDATE identity.sessions
                    SET session_secret_digest=:old_digest,secret_version=1
                    WHERE session_id='60000000-0000-0000-0000-000000000201'
                """),{"old_digest":old})

    def test_revocation_pair_is_enforced_and_revoked_session_fails_closed(self) -> None:
        with self.admin_engine.connect() as connection:
            transaction = connection.begin()
            try:
                with self.assertRaises(IntegrityError):
                    connection.execute(text("""
                        UPDATE identity.sessions SET revoked_at=clock_timestamp()
                        WHERE session_id='60000000-0000-0000-0000-000000000201'
                    """))
            finally:
                transaction.rollback()
        with self.admin_engine.begin() as connection:
            connection.execute(text("""
                UPDATE identity.sessions
                SET revoked_at=clock_timestamp(),revocation_reason='CI_REVOKED'
                WHERE session_id='60000000-0000-0000-0000-000000000201'
            """))
        try:
            with self.app_engine.begin() as connection:
                self.assertEqual(self._bootstrap(connection,bytes.fromhex("a1"*32)),[])
                self.assertEqual(self._visible_attendance(connection),[])
        finally:
            with self.admin_engine.begin() as connection:
                connection.execute(text("""
                    UPDATE identity.sessions SET revoked_at=NULL,revocation_reason=NULL
                    WHERE session_id='60000000-0000-0000-0000-000000000201'
                """))

    def test_user_membership_and_session_locks_are_held_until_request_commit(self) -> None:
        with self.app_engine.connect() as connection:
            transaction=connection.begin()
            self.assertEqual(len(self._bootstrap(connection,bytes.fromhex("a1"*32))),1)
            lock_keys=(
                "hudoorak:identity:user:60000000-0000-0000-0000-000000000001",
                "hudoorak:identity:membership:60000000-0000-0000-0000-000000000101",
                "hudoorak:identity:session:60000000-0000-0000-0000-000000000201",
            )
            for lock_key in lock_keys:
                with psycopg.connect(ADMIN_URL.replace("postgresql+psycopg://","postgresql://",1)) as admin:
                    available=admin.execute(
                        "SELECT pg_try_advisory_xact_lock(pg_catalog.hashtextextended(%s,%s))",
                        (lock_key,20261215)
                    ).fetchone()[0]
                    admin.rollback()
                self.assertFalse(available, f"Bootstrap did not retain expected lock: {lock_key}")
            transaction.rollback()

    def test_membership_suspension_invalidates_future_bootstrap(self) -> None:
        raw_secret = f"ptb23-membership-future-{uuid.uuid4().hex}"
        raw_digest = hashlib.sha256(raw_secret.encode("utf-8")).digest()
        session_id = new_id()
        with self.admin_engine.begin() as admin:
            admin.execute(
                text(
                    """
                    INSERT INTO identity.sessions
                        (session_id,user_id,session_secret_digest,csrf_token_digest,
                         credential_version,selected_context_kind,selected_membership_id,
                         context_version,session_policy_version,idle_expires_at,
                         absolute_expires_at,secret_version)
                    VALUES
                        (:session_id,:user_id,:digest,:csrf,1,
                         'tenant_membership',:membership_id,2,'ptb23-membership-future',
                         clock_timestamp()+interval '1 hour',
                         clock_timestamp()+interval '8 hours',1)
                    """
                ),
                {
                    "session_id": session_id,
                    "user_id": self.user_id,
                    "digest": raw_digest,
                    "csrf": b"m" * 32,
                    "membership_id": self.membership_id,
                },
            )
        if self.pooler_engine is None:
            self.skipTest("Requires the isolated PgBouncer transaction-pooling endpoint.")

        platform_secret = f"membership-lifecycle-cookie-{uuid.uuid4().hex}"
        platform_csrf = f"membership-lifecycle-csrf-{uuid.uuid4().hex}"
        self._set_platform_test_cookie(
            "60000000-0000-0000-0000-000000000204",
            platform_secret,
            platform_csrf,
        )
        app, _ = self._platform_lifecycle_test_app()

        try:
            # First prove that the target user's own session can resolve its
            # active Membership. The state change below must then invalidate it.
            with self.app_engine.begin() as connection:
                self.assertEqual(len(self._bootstrap(connection, raw_digest)), 1)

            # Membership suspension is a PTB-23 command. Exercise it through the
            # trusted account-only platform capability, permission resolver,
            # CSRF check and the same request-scoped UoW used by the live API.
            with TestClient(app, base_url="https://testserver") as client:
                suspended = client.post(
                    f"/api/identity/platform/memberships/{self.membership_id}/state",
                    json={
                        "new_state": "suspended",
                        "reason_code": "CI_MEMBERSHIP_SUSPEND",
                    },
                    cookies={SESSION_COOKIE_NAME: platform_secret},
                    headers={"X-CSRF-Token": platform_csrf},
                )
                self.assertEqual(suspended.status_code, 200, suspended.text)

            with self.app_engine.begin() as connection:
                self.assertEqual(self._bootstrap(connection, raw_digest), [])
                self.assertEqual(self._visible_attendance(connection), [])
        finally:
            with self.admin_engine.begin() as admin:
                # Restore the seeded platform Session credentials: later tests
                # deliberately use its original d4 digest as a fixed fixture.
                admin.execute(
                    text(
                        """
                        UPDATE identity.sessions
                           SET session_secret_digest=:digest, csrf_token_digest=:csrf
                         WHERE session_id=:id
                        """
                    ),
                    {
                        "digest": bytes.fromhex("d4" * 32),
                        "csrf": bytes.fromhex("d4" * 32),
                        "id": "60000000-0000-0000-0000-000000000204",
                    },
                )
                # Restore only the disposable target row for test isolation.
                # The append-only lifecycle event is intentionally retained.
                admin.execute(
                    text(
                        "UPDATE identity.memberships "
                        "SET membership_state='active',ended_at=NULL "
                        "WHERE membership_id=:id"
                    ),
                    {"id": self.membership_id},
                )
                admin.execute(
                    text("DELETE FROM private_auth.request_contexts WHERE session_id=:id"),
                    {"id": session_id},
                )
                admin.execute(
                    text("DELETE FROM identity.sessions WHERE session_id=:id"),
                    {"id": session_id},
                )

    def test_inactive_and_suspended_organization_and_branch_fail_closed(self) -> None:
        cases = (
            ("organization", "inactive"),
            ("organization", "suspended"),
            ("branch", "inactive"),
            ("branch", "suspended"),
        )
        for parent_kind, status in cases:
            with self.subTest(parent_kind=parent_kind, status=status):
                with self.admin_engine.begin() as admin:
                    if parent_kind == "organization":
                        admin.execute(
                            text("UPDATE tenant.organizations SET status=:status WHERE organization_id=1001"),
                            {"status": status},
                        )
                    else:
                        admin.execute(
                            text(
                                "UPDATE tenant.branches SET status=:status "
                                "WHERE organization_id=1001 AND id=880001"
                            ),
                            {"status": status},
                        )
                try:
                    with self.app_engine.begin() as app:
                        self.assertEqual(self._bootstrap(app, bytes.fromhex("a1" * 32)), [])
                        self.assertEqual(self._visible_attendance(app), [])
                finally:
                    with self.admin_engine.begin() as admin:
                        if parent_kind == "organization":
                            admin.execute(
                                text("UPDATE tenant.organizations SET status='active' WHERE organization_id=1001")
                            )
                        else:
                            admin.execute(
                                text(
                                    "UPDATE tenant.branches SET status='active' "
                                    "WHERE organization_id=1001 AND id=880001"
                                )
                            )

    def test_membership_suspension_waits_for_inflight_bootstrap_transaction(self) -> None:
        raw_digest = hashlib.sha256(f"ptb23-{uuid.uuid4().hex}".encode("utf-8")).digest()
        session_id = str(uuid.uuid4())
        platform_actor_digest = bytes.fromhex("d4" * 32)
        started = Event()
        worker_engine = create_engine(
            APP_URL,
            poolclass=NullPool,
            connect_args={
                "connect_timeout": 5,
                "application_name": "hudoorak-ptb23-suspension-worker",
            },
            hide_parameters=True,
        )

        with self.admin_engine.begin() as admin:
            admin.execute(
                text(
                    """
                    INSERT INTO identity.sessions
                        (session_id,user_id,session_secret_digest,csrf_token_digest,
                         credential_version,selected_context_kind,selected_membership_id,
                         context_version,session_policy_version,idle_expires_at,
                         absolute_expires_at,secret_version)
                    VALUES
                        (:session_id,:user_id,:digest,:csrf,1,
                         'tenant_membership',:membership_id,2,'ptb23-concurrency-ci',
                         clock_timestamp()+interval '1 hour',
                         clock_timestamp()+interval '8 hours',1)
                    """
                ),
                {
                    "session_id": session_id,
                    "user_id": self.user_id,
                    "digest": raw_digest,
                    "csrf": b"r" * 32,
                    "membership_id": self.membership_id,
                },
            )

        def suspend_membership() -> None:
            started.set()
            with worker_engine.begin() as worker:
                worker.execute(text("SELECT pg_advisory_xact_lock(20261215, 77001)"))
                worker.execute(
                    text(
                        """
                        SELECT identity.resolve_session_bootstrap(:session_digest)
                        """
                    ),
                    {"session_digest": platform_actor_digest},
                )
                worker.execute(
                    text(
                        """
                        SELECT identity.transition_membership_state(
                            :membership_id,'suspended','PTB23_CONCURRENT_SUSPENSION'
                        )
                        """
                    ),
                    {"membership_id": self.membership_id},
                )

        executor = ThreadPoolExecutor(max_workers=1)
        future = None
        try:
            with self.app_engine.connect() as request:
                request_tx = request.begin()
                try:
                    self.assertEqual(len(self._bootstrap(request, raw_digest)), 1)
                    future = executor.submit(suspend_membership)
                    self.assertTrue(started.wait(timeout=5))

                    # Observe the actual app worker blocked on the advisory lock
                    # retained by the in-flight Bootstrap transaction.
                    deadline = time.monotonic() + 5
                    waiting_on_advisory_lock = False
                    while time.monotonic() < deadline:
                        with self.admin_engine.connect() as admin:
                            waiting_on_advisory_lock = admin.execute(
                                text(
                                    """
                                    SELECT EXISTS (
                                        SELECT 1
                                        FROM pg_catalog.pg_stat_activity
                                        WHERE application_name='hudoorak-ptb23-suspension-worker'
                                          AND usename='hudoorak_app'
                                          AND state='active'
                                          AND wait_event_type='Lock'
                                          AND wait_event='advisory'
                                          AND query ILIKE '%pg_advisory_xact_lock%'
                                    )
                                    """
                                )
                            ).scalar_one()
                        if waiting_on_advisory_lock:
                            break
                        time.sleep(0.05)

                    self.assertTrue(
                        waiting_on_advisory_lock,
                        "Membership suspension did not wait on the in-flight Bootstrap lock.",
                    )
                    request_tx.commit()
                except BaseException:
                    if request_tx.is_active:
                        request_tx.rollback()
                    raise

            future.result(timeout=5)
            with self.app_engine.begin() as later_request:
                self.assertEqual(self._bootstrap(later_request, raw_digest), [])
                self.assertEqual(self._visible_attendance(later_request), [])
        finally:
            if future is not None and not future.done():
                try:
                    future.result(timeout=10)
                except BaseException:
                    # Preserve the original test failure; cleanup below still runs.
                    pass
            executor.shutdown(wait=True)
            worker_engine.dispose()

            with self.admin_engine.connect() as admin:
                current_state = admin.execute(
                    text("SELECT membership_state FROM identity.memberships WHERE membership_id=:id"),
                    {"id": self.membership_id},
                ).scalar_one()
                admin.rollback()
            if current_state == "suspended":
                with self.app_engine.begin() as app:
                    app.execute(text("SELECT pg_advisory_xact_lock(20261215, 77001)"))
                    app.execute(
                        text(
                            """
                            SELECT identity.resolve_session_bootstrap(:session_digest)
                            """
                        ),
                        {"session_digest": platform_actor_digest},
                    )
                    app.execute(
                        text(
                            """
                            SELECT identity.transition_membership_state(
                                :membership_id,'active','PTB23_TEST_CLEANUP'
                            )
                            """
                        ),
                        {"membership_id": self.membership_id},
                    )
            with self.admin_engine.begin() as admin:
                admin.execute(
                    text("DELETE FROM private_auth.request_contexts WHERE session_id=:session_id"),
                    {"session_id": session_id},
                )
                admin.execute(
                    text("DELETE FROM identity.sessions WHERE session_id=:session_id"),
                    {"session_id": session_id},
                )


    def _assert_session_mutation_serializes_waiting_bootstrap(self, mutation: str) -> None:
        raw_secret = f"ptb23-{mutation}-{uuid.uuid4().hex}"
        raw_digest = hashlib.sha256(raw_secret.encode("utf-8")).digest()
        csrf_digest = hashlib.sha256(f"csrf-{raw_secret}".encode("utf-8")).digest()
        new_digest = hashlib.sha256(f"rotated-{raw_secret}".encode("utf-8")).digest()
        new_csrf_digest = hashlib.sha256(f"rotated-csrf-{raw_secret}".encode("utf-8")).digest()
        session_id = str(uuid.uuid4())
        actor_id = SEED_USERS["grantor"]
        worker_ready = Event()
        waiter_started = Event()
        release_worker = Event()
        worker_engine = create_engine(
            APP_URL,
            poolclass=NullPool,
            connect_args={"connect_timeout": 5, "application_name": f"hudoorak-ptb23-{mutation}-worker"},
            hide_parameters=True,
        )
        waiter_engine = create_engine(
            APP_URL,
            poolclass=NullPool,
            connect_args={"connect_timeout": 5, "application_name": f"hudoorak-ptb23-{mutation}-waiter"},
            hide_parameters=True,
        )
        with self.admin_engine.begin() as admin:
            admin.execute(
                text(
                    """
                    INSERT INTO identity.sessions
                        (session_id,user_id,session_secret_digest,csrf_token_digest,
                         credential_version,selected_context_kind,selected_membership_id,
                         context_version,session_policy_version,idle_expires_at,
                         absolute_expires_at,secret_version)
                    VALUES
                        (:session_id,:user_id,:digest,:csrf,1,
                         'tenant_membership',:membership_id,2,'ptb23-session-race',
                         clock_timestamp()+interval '1 hour',
                         clock_timestamp()+interval '8 hours',1)
                    """
                ),
                {
                    "session_id": session_id,
                    "user_id": self.user_id,
                    "digest": raw_digest,
                    "csrf": csrf_digest,
                    "membership_id": self.membership_id,
                },
            )

        def mutate_session() -> None:
            with worker_engine.begin() as worker:
                self.assertEqual(len(self._bootstrap(worker, raw_digest)), 1)
                worker_ready.set()
                if not release_worker.wait(timeout=10):
                    raise AssertionError("The waiting Bootstrap was not observed.")
                if mutation == "revoke":
                    result = worker.execute(
                        text(
                            """
                            SELECT * FROM identity.revoke_current_session(
                                :digest,:csrf,'PTB23_CONCURRENT_REVOKE'
                            )
                            """
                        ),
                        {"digest": raw_digest, "csrf": csrf_digest},
                    ).mappings().one_or_none()
                    self.assertIsNotNone(result)
                else:
                    result = worker.execute(
                        text(
                            """
                            SELECT * FROM identity.rotate_current_session_secret(
                                :digest,:csrf,:new_digest,:new_csrf
                            )
                            """
                        ),
                        {
                            "digest": raw_digest,
                            "csrf": csrf_digest,
                            "new_digest": new_digest,
                            "new_csrf": new_csrf_digest,
                        },
                    ).mappings().one_or_none()
                    self.assertIsNotNone(result)

        def waiting_bootstrap():
            waiter_started.set()
            with waiter_engine.begin() as waiter:
                return self._bootstrap(waiter, raw_digest)

        executor = ThreadPoolExecutor(max_workers=2)
        mutation_future = None
        waiter_future = None
        try:
            mutation_future = executor.submit(mutate_session)
            self.assertTrue(worker_ready.wait(timeout=5))
            waiter_future = executor.submit(waiting_bootstrap)
            self.assertTrue(waiter_started.wait(timeout=5))

            deadline = time.monotonic() + 5
            observed_wait = False
            while time.monotonic() < deadline:
                with self.admin_engine.connect() as admin:
                    observed_wait = admin.execute(
                        text(
                            """
                            SELECT EXISTS (
                                SELECT 1 FROM pg_catalog.pg_stat_activity
                                WHERE application_name=:application_name
                                  AND usename='hudoorak_app'
                                  AND state='active'
                                  AND wait_event_type='Lock'
                                  AND wait_event='advisory'
                                  AND query ILIKE '%resolve_session_bootstrap%'
                            )
                            """
                        ),
                        {"application_name": f"hudoorak-ptb23-{mutation}-waiter"},
                    ).scalar_one()
                if observed_wait:
                    break
                time.sleep(0.05)

            self.assertTrue(observed_wait, f"Bootstrap waiter did not block behind {mutation}.")
            release_worker.set()
            mutation_future.result(timeout=10)
            self.assertEqual(waiter_future.result(timeout=10), [])

            with self.admin_engine.connect() as admin:
                row = admin.execute(
                    text("SELECT session_secret_digest, revoked_at FROM identity.sessions WHERE session_id=:id"),
                    {"id": session_id},
                ).one()
                admin.rollback()
            if mutation == "revoke":
                self.assertIsNotNone(row.revoked_at)
                self.assertEqual(row.session_secret_digest, raw_digest)
            else:
                self.assertIsNone(row.revoked_at)
                self.assertEqual(row.session_secret_digest, new_digest)
                with self.app_engine.begin() as later:
                    self.assertEqual(len(self._bootstrap(later, new_digest)), 1)
        finally:
            release_worker.set()
            for future in (mutation_future, waiter_future):
                if future is not None and not future.done():
                    try:
                        future.result(timeout=10)
                    except BaseException:
                        pass
            executor.shutdown(wait=True)
            worker_engine.dispose()
            waiter_engine.dispose()
            with self.admin_engine.begin() as admin:
                admin.execute(
                    text("DELETE FROM private_auth.request_contexts WHERE session_id=:id"),
                    {"id": session_id},
                )
                admin.execute(
                    text("DELETE FROM identity.sessions WHERE session_id=:id"),
                    {"id": session_id},
                )

    def test_session_revocation_waits_for_and_invalidates_waiting_bootstrap(self) -> None:
        self._assert_session_mutation_serializes_waiting_bootstrap("revoke")

    def test_session_rotation_waits_for_and_invalidates_old_digest_bootstrap(self) -> None:
        self._assert_session_mutation_serializes_waiting_bootstrap("rotate")

    def test_application_cannot_read_identity_or_insert_private_capability(self) -> None:
        with self.app_engine.connect() as connection:
            with self.assertRaises(DBAPIError):
                connection.execute(text("SELECT * FROM identity.users LIMIT 1"))
            connection.rollback()
        with self.app_engine.connect() as connection:
            with self.assertRaises(DBAPIError):
                connection.execute(text("""
                    INSERT INTO private_auth.request_contexts
                        (capability_id,backend_pid,transaction_id,session_id,user_id,membership_id,
                         scope_type,organization_id,branch_id)
                    VALUES (gen_random_uuid(),pg_backend_pid(),pg_current_xact_id(),
                        '60000000-0000-0000-0000-000000000201',
                        '60000000-0000-0000-0000-000000000001',
                        '60000000-0000-0000-0000-000000000101','branch',1001,880001)
                """))
            connection.rollback()

        with self.app_engine.connect() as connection:
            protected = connection.execute(
                text(
                    """
                    SELECT
                        has_table_privilege(current_user,'identity.user_credentials','SELECT'),
                        has_table_privilege(current_user,'identity.user_login_identifiers','SELECT'),
                        has_table_privilege(current_user,'identity.login_attempt_throttles','SELECT'),
                        has_table_privilege(current_user,'security_trial.platform_admin_grants','SELECT'),
                        has_table_privilege(current_user,'private_identity.account_lifecycle_events','SELECT'),
                        has_table_privilege(current_user,'private_identity.membership_lifecycle_events','SELECT')
                    """
                )
            ).one()
            self.assertEqual(tuple(protected), (False, False, False, False, False, False))
            connection.rollback()

    def test_rls_is_enabled_and_forced_on_all_identity_and_attendance_sources(self) -> None:
        with psycopg.connect(ADMIN_URL.replace("postgresql+psycopg://","postgresql://",1)) as admin:
            rows=admin.execute("""
                SELECT n.nspname,c.relname,c.relrowsecurity,c.relforcerowsecurity
                FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE (n.nspname,c.relname) IN (
                    ('identity','users'),('identity','memberships'),('identity','sessions'),
                    ('tenant','organizations'),('tenant','branches'),
                    ('private_auth','request_contexts'),('app_data','attendance_records'),
                    ('security_trial','role_assignments')
                )
            """).fetchall()
            self.assertEqual(len(rows),8)
            self.assertTrue(all(row[2] and row[3] for row in rows))


    def test_savepoint_rollback_removes_capability_and_restores_transaction_local_guc(self) -> None:
        with self.app_engine.connect() as connection:
            transaction=connection.begin()
            savepoint=connection.begin_nested()
            self.assertEqual(len(self._bootstrap(connection,bytes.fromhex("a1"*32))),1)
            token=connection.execute(text("SELECT current_setting('app.request_context_id',true)")).scalar_one()
            self.assertTrue(token)
            savepoint.rollback()
            self.assertEqual(self._visible_attendance(connection),[])
            current=connection.execute(text("SELECT NULLIF(current_setting('app.request_context_id',true),'')")).scalar_one()
            self.assertIsNone(current)
            transaction.rollback()

    def test_transaction_rollback_and_cross_backend_capability_replay_are_denied(self) -> None:
        with self.app_engine.connect() as first:
            transaction=first.begin()
            self._bootstrap(first,bytes.fromhex("a1"*32))
            token=first.execute(text("SELECT current_setting('app.request_context_id',true)")).scalar_one()
            first_pid=first.execute(text("SELECT pg_backend_pid()")).scalar_one()
            transaction.rollback()
            with self.app_engine.connect() as second:
                with second.begin():
                    second_pid=second.execute(text("SELECT pg_backend_pid()")).scalar_one()
                    self.assertNotEqual(first_pid,second_pid)
                    second.execute(text("SELECT set_config('app.request_context_id',:token,true)"),{"token":token})
                    self.assertEqual(self._visible_attendance(second),[])

    def test_sqlalchemy_single_connection_pool_reuse_rejects_stale_committed_context(self) -> None:
        pooled_engine = create_engine(
            APP_URL,
            pool_pre_ping=True,
            pool_size=1,
            max_overflow=0,
            pool_reset_on_return="rollback",
            connect_args={"connect_timeout": 5},
        )
        token = None
        backend_pid = None
        first_xid = None
        try:
            with pooled_engine.connect() as first:
                with first.begin():
                    backend_pid = first.execute(text("SELECT pg_backend_pid()")).scalar_one()
                    self.assertEqual(len(self._bootstrap(first, bytes.fromhex("a1" * 32))), 1)
                    token = first.execute(
                        text("SELECT current_setting('app.request_context_id', true)")
                    ).scalar_one()
                    first_xid = first.execute(text("SELECT pg_current_xact_id()::text")).scalar_one()
                    self.assertEqual(self._visible_attendance(first), ["unified-branch-one"])

            # Simulate a client that accidentally makes the capability GUC
            # session-scoped. pool_reset_on_return=rollback does not undo a
            # committed SET-like value; the next checkout gets the same backend.
            with pooled_engine.connect() as setter:
                with setter.begin():
                    self.assertEqual(
                        setter.execute(text("SELECT pg_backend_pid()")).scalar_one(),
                        backend_pid,
                    )
                    setter.execute(
                        text("SELECT set_config('app.request_context_id', :token, false)"),
                        {"token": token},
                    )

            with pooled_engine.connect() as reused:
                with reused.begin():
                    self.assertEqual(
                        reused.execute(text("SELECT pg_backend_pid()")).scalar_one(),
                        backend_pid,
                    )
                    self.assertEqual(
                        reused.execute(
                            text("SELECT current_setting('app.request_context_id', true)")
                        ).scalar_one(),
                        token,
                    )
                    new_xid = reused.execute(
                        text("SELECT pg_current_xact_id()::text")
                    ).scalar_one()
                    self.assertNotEqual(first_xid, new_xid)
                    self.assertEqual(self._visible_attendance(reused), [])
                    self.assertEqual(
                        reused.execute(
                            text("SELECT count(*) FROM security_trial.role_assignments")
                        ).scalar_one(),
                        0,
                    )
                    reused.execute(
                        text("SELECT set_config('app.request_context_id', '', false)")
                    )

            with pooled_engine.connect() as fresh:
                with fresh.begin():
                    self.assertEqual(
                        fresh.execute(
                            text("SELECT NULLIF(current_setting('app.request_context_id', true), '')")
                        ).scalar_one(),
                        None,
                    )
                    self.assertEqual(len(self._bootstrap(fresh, bytes.fromhex("a1" * 32))), 1)
                    fresh_token = fresh.execute(
                        text("SELECT current_setting('app.request_context_id', true)")
                    ).scalar_one()
                    self.assertNotEqual(token, fresh_token)
                    self.assertEqual(self._visible_attendance(fresh), ["unified-branch-one"])
        finally:
            pooled_engine.dispose()

    def test_sqlalchemy_single_connection_pool_rollback_discards_uncommitted_capability(self) -> None:
        pooled_engine = create_engine(
            APP_URL,
            pool_pre_ping=True,
            pool_size=1,
            max_overflow=0,
            pool_reset_on_return="rollback",
            connect_args={"connect_timeout": 5},
        )
        token = None
        backend_pid = None
        try:
            with pooled_engine.connect() as first:
                transaction = first.begin()
                backend_pid = first.execute(text("SELECT pg_backend_pid()")).scalar_one()
                self.assertEqual(len(self._bootstrap(first, bytes.fromhex("a1" * 32))), 1)
                token = first.execute(
                    text("SELECT current_setting('app.request_context_id', true)")
                ).scalar_one()
                transaction.rollback()

            with pooled_engine.connect() as reused:
                with reused.begin():
                    self.assertEqual(
                        reused.execute(text("SELECT pg_backend_pid()")).scalar_one(),
                        backend_pid,
                    )
                    self.assertIsNone(
                        reused.execute(
                            text("SELECT NULLIF(current_setting('app.request_context_id', true), '')")
                        ).scalar_one()
                    )
                    reused.execute(
                        text("SELECT set_config('app.request_context_id', :token, true)"),
                        {"token": token},
                    )
                    reused.execute(text("SELECT pg_current_xact_id()"))
                    self.assertEqual(self._visible_attendance(reused), [])

            with self.admin_engine.begin() as admin:
                persisted = admin.execute(
                    text(
                        "SELECT count(*) FROM private_auth.request_contexts "
                        "WHERE capability_id::text=:capability"
                    ),
                    {"capability": token},
                ).scalar_one()
                self.assertEqual(persisted, 0)

            with pooled_engine.connect() as fresh:
                with fresh.begin():
                    self.assertEqual(len(self._bootstrap(fresh, bytes.fromhex("a1" * 32))), 1)
                    self.assertEqual(self._visible_attendance(fresh), ["unified-branch-one"])
        finally:
            pooled_engine.dispose()

    def test_pgbouncer_transaction_pooling_reuses_backend_without_reusing_request_context(self) -> None:
        if self.pooler_engine is None:
            self.skipTest("Requires the isolated PgBouncer transaction-pooling endpoint.")
        token_a = None
        backend_pid = None
        try:
            # Two distinct client sockets remain open. PgBouncer is configured
            # with one server connection in transaction mode, forcing the
            # PostgreSQL backend to be handed from client A to client B.
            with self.pooler_engine.connect() as client_a, self.pooler_engine.connect() as client_b:
                with client_a.begin():
                    self.assertEqual(
                        client_a.execute(text("SELECT session_user")).scalar_one(),
                        EXPECTED_APP_LOGIN,
                    )
                    backend_pid = client_a.execute(
                        text("SELECT pg_backend_pid()")
                    ).scalar_one()
                    xid_a = client_a.execute(
                        text("SELECT pg_current_xact_id()::text")
                    ).scalar_one()
                    self.assertEqual(len(self._bootstrap(client_a, bytes.fromhex("a1" * 32))), 1)
                    token_a = client_a.execute(
                        text("SELECT current_setting('app.request_context_id', true)")
                    ).scalar_one()
                    self.assertEqual(self._visible_attendance(client_a), ["unified-branch-one"])

                # Leave a deliberately session-scoped stale value on the
                # pooled PostgreSQL backend. PgBouncer transaction mode does
                # not run session reset queries between transactions.
                with client_a.begin():
                    self.assertEqual(
                        client_a.execute(text("SELECT pg_backend_pid()")).scalar_one(),
                        backend_pid,
                    )
                    client_a.execute(
                        text("SELECT set_config('app.request_context_id', :token, false)"),
                        {"token": token_a},
                    )

                with client_b.begin():
                    self.assertEqual(
                        client_b.execute(text("SELECT pg_backend_pid()")).scalar_one(),
                        backend_pid,
                    )
                    self.assertEqual(
                        client_b.execute(
                            text("SELECT current_setting('app.request_context_id', true)")
                        ).scalar_one(),
                        token_a,
                    )
                    xid_b = client_b.execute(
                        text("SELECT pg_current_xact_id()::text")
                    ).scalar_one()
                    self.assertNotEqual(xid_a, xid_b)
                    self.assertEqual(self._visible_attendance(client_b), [])

                    self.assertEqual(
                        len(self._bootstrap(client_b, bytes.fromhex("b2" * 32))),
                        1,
                    )
                    token_b = client_b.execute(
                        text("SELECT current_setting('app.request_context_id', true)")
                    ).scalar_one()
                    self.assertNotEqual(token_a, token_b)
                    self.assertEqual(
                        self._visible_attendance(client_b),
                        ["unified-branch-two"],
                    )
        finally:
            # Clear the deliberately persisted custom GUC for any later test
            # using the same disposable PgBouncer server pool.
            with self.pooler_engine.connect() as cleanup:
                with cleanup.begin():
                    cleanup.execute(
                        text("SELECT set_config('app.request_context_id', '', false)")
                    )

    def test_sqlalchemy_capability_uow_through_pgbouncer_transaction_pooler(self) -> None:
        if self.pooler_engine is None:
            self.skipTest("Requires the isolated PgBouncer transaction-pooling endpoint.")

        raw_secret = f"hudoorak-pgbouncer-uow-{uuid.uuid4().hex}"
        digest = hashlib.sha256(raw_secret.encode("utf-8")).digest()
        session_id = str(uuid.uuid4())
        user_id = "60000000-0000-0000-0000-000000000001"
        membership_id = "60000000-0000-0000-0000-000000000101"

        with self.admin_engine.begin() as admin:
            admin.execute(
                text(
                    """
                    INSERT INTO identity.sessions
                        (session_id,user_id,session_secret_digest,csrf_token_digest,
                         credential_version,selected_context_kind,selected_membership_id,
                         context_version,session_policy_version,idle_expires_at,
                         absolute_expires_at,secret_version)
                    VALUES
                        (:session_id,:user_id,:digest,:csrf_digest,1,
                         'tenant_membership',:membership_id,9,'rem001-pgbouncer-ci',
                         clock_timestamp()+interval '1 hour',
                         clock_timestamp()+interval '8 hours',1)
                    """
                ),
                {
                    "session_id": session_id,
                    "user_id": user_id,
                    "digest": digest,
                    "csrf_digest": b"p" * 32,
                    "membership_id": membership_id,
                },
            )

        pooler_engine = create_engine(
            POOLER_URL,
            pool_pre_ping=True,
            pool_size=1,
            max_overflow=0,
            connect_args={"connect_timeout": 5, "prepare_threshold": None},
            hide_parameters=True,
        )
        factory = sessionmaker(
            bind=pooler_engine,
            autoflush=False,
            expire_on_commit=False,
        )
        uow_factory = SqlAlchemyCapabilityUnitOfWorkFactory(factory)
        backend_pid = None
        try:
            with uow_factory() as uow:
                context = uow.bootstrap(SessionCredential(raw_secret))
                self.assertEqual(str(context.session_id), session_id)
                self.assertEqual(uow.connection.execute(text("SELECT session_user")).scalar_one(), EXPECTED_APP_LOGIN)
                self.assertIs(uow.session.connection(), uow.connection)
                backend_pid = uow.connection.execute(text("SELECT pg_backend_pid()")).scalar_one()
                backend_xid = uow.connection.execute(text("SELECT pg_current_xact_id()::text")).scalar_one()
                self.assertEqual(
                    uow.session.execute(
                        text("SELECT event_label FROM app_data.attendance_records ORDER BY event_label")
                    ).scalars().all(),
                    ["unified-branch-one"],
                )
                self.assertEqual(
                    uow.connection.execute(text("SELECT pg_backend_pid()")).scalar_one(),
                    backend_pid,
                )
                self.assertEqual(
                    uow.connection.execute(text("SELECT pg_current_xact_id()::text")).scalar_one(),
                    backend_xid,
                )

            # PgBouncer may hand the client a backend for a later transaction,
            # but the previous transaction's capability must never authorize it.
            with pooler_engine.connect() as connection:
                with connection.begin():
                    self.assertEqual(
                        connection.execute(
                            text("SELECT event_label FROM app_data.attendance_records ORDER BY event_label")
                        ).scalars().all(),
                        [],
                    )
                    current_context = connection.execute(
                        text("SELECT NULLIF(current_setting('app.request_context_id', true), '')")
                    ).scalar_one()
                    self.assertIsNone(current_context)
        finally:
            pooler_engine.dispose()
            with self.admin_engine.begin() as admin:
                admin.execute(
                    text("DELETE FROM private_auth.request_contexts WHERE session_id=:session_id"),
                    {"session_id": session_id},
                )
                admin.execute(
                    text("DELETE FROM identity.sessions WHERE session_id=:session_id"),
                    {"session_id": session_id},
                )

    def test_user_credential_version_change_invalidates_existing_session(self) -> None:
        with self.admin_engine.begin() as connection:
            connection.execute(text("""
                UPDATE identity.users SET credential_version=credential_version+1
                WHERE user_id='60000000-0000-0000-0000-000000000001'
            """))
        try:
            with self.app_engine.begin() as connection:
                self.assertEqual(self._bootstrap(connection,bytes.fromhex("a1"*32)),[])
                self.assertEqual(self._visible_attendance(connection),[])
        finally:
            with self.admin_engine.begin() as connection:
                connection.execute(text("""
                    UPDATE identity.users SET credential_version=1
                    WHERE user_id='60000000-0000-0000-0000-000000000001'
                """))

    def test_bootstrap_security_definer_owner_search_path_and_execute_grants(self) -> None:
        with psycopg.connect(ADMIN_URL.replace("postgresql+psycopg://","postgresql://",1)) as admin:
            row=admin.execute("""
                SELECT p.prosecdef,pg_get_userbyid(p.proowner),p.proconfig,
                       has_function_privilege('hudoorak_app','identity.resolve_session_bootstrap(bytea)','EXECUTE'),
                       EXISTS (
                           SELECT 1 FROM aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a
                           WHERE a.grantee=0 AND a.privilege_type='EXECUTE'
                       )
                FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
                WHERE n.nspname='identity' AND p.proname='resolve_session_bootstrap'
            """).fetchone()
            self.assertIsNotNone(row)
            self.assertTrue(row[0])
            self.assertEqual(row[1],"hudoorak_bootstrap_fn_owner")
            self.assertIn("search_path=pg_catalog, pg_temp",row[2])
            self.assertTrue(row[3])
            self.assertFalse(row[4])
            role=admin.execute("""
                SELECT rolcanlogin,rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls
                FROM pg_roles WHERE rolname='hudoorak_bootstrap_fn_owner'
            """).fetchone()
            self.assertEqual(tuple(role),(False,False,False,False,False,False))

            rls_helper=admin.execute("""
                SELECT p.prosecdef,pg_get_userbyid(p.proowner),p.proconfig,
                       has_function_privilege(
                           'hudoorak_app',
                           'private_auth.role_assignment_target_in_current_branch(uuid,uuid)',
                           'EXECUTE'
                       ),
                       EXISTS (
                           SELECT 1 FROM aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a
                           WHERE a.grantee=0 AND a.privilege_type='EXECUTE'
                       )
                FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
                WHERE n.nspname='private_auth'
                  AND p.proname='role_assignment_target_in_current_branch'
            """).fetchone()
            self.assertIsNotNone(rls_helper)
            self.assertTrue(rls_helper[0])
            self.assertEqual(rls_helper[1],"hudoorak_context_fn_owner")
            self.assertIn("search_path=pg_catalog, pg_temp",rls_helper[2])
            self.assertTrue(rls_helper[3])
            self.assertFalse(rls_helper[4])
            context_role=admin.execute("""
                SELECT rolcanlogin,rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls
                FROM pg_roles WHERE rolname='hudoorak_context_fn_owner'
            """).fetchone()
            self.assertEqual(tuple(context_role),(False,False,False,False,False,False))

    def test_public_has_no_execute_on_any_security_definer_identity_or_rbac_function(self) -> None:
        with self.admin_engine.connect() as admin:
            public_executable = admin.execute(
                text(
                    """
                    SELECT n.nspname, p.proname, pg_catalog.pg_get_function_identity_arguments(p.oid)
                    FROM pg_catalog.pg_proc AS p
                    JOIN pg_catalog.pg_namespace AS n ON n.oid=p.pronamespace
                    WHERE n.nspname IN ('identity','private_auth','private_identity','security_trial')
                      AND p.prosecdef
                      AND EXISTS (
                          SELECT 1
                          FROM pg_catalog.aclexplode(
                              COALESCE(p.proacl, pg_catalog.acldefault('f', p.proowner))
                          ) AS acl
                          WHERE acl.grantee=0 AND acl.privilege_type='EXECUTE'
                      )
                    ORDER BY n.nspname, p.proname
                    """
                )
            ).all()
            self.assertEqual(public_executable, [])

            restricted_role_execute = admin.execute(
                text(
                    """
                    SELECT r.rolname, n.nspname, p.proname
                    FROM pg_catalog.pg_roles AS r
                    CROSS JOIN pg_catalog.pg_proc AS p
                    JOIN pg_catalog.pg_namespace AS n ON n.oid=p.pronamespace
                    WHERE r.rolname IN ('hudoorak_worker','hudoorak_readonly')
                      AND n.nspname IN ('identity','private_auth','private_identity','security_trial')
                      AND p.prosecdef
                      AND pg_catalog.has_function_privilege(r.rolname,p.oid,'EXECUTE')
                    ORDER BY r.rolname,n.nspname,p.proname
                    """
                )
            ).all()
            self.assertEqual(restricted_role_execute, [])

            cleanup_executor_rights = admin.execute(
                text(
                    """
                    SELECT
                        pg_catalog.has_function_privilege(
                            'hudoorak_context_cleanup_executor',
                            'private_auth.cleanup_expired_request_contexts(integer)',
                            'EXECUTE'
                        ),
                        pg_catalog.has_function_privilege(
                            'hudoorak_context_cleanup_executor',
                            'private_auth.current_request_context()',
                            'EXECUTE'
                        ),
                        pg_catalog.has_function_privilege(
                            'hudoorak_context_cleanup_executor',
                            'identity.resolve_session_bootstrap(bytea)',
                            'EXECUTE'
                        )
                    """
                )
            ).one()
            self.assertEqual(tuple(cleanup_executor_rights), (True, False, False))

    def test_second_active_membership_resolves_only_its_own_branch(self) -> None:
        with self.app_engine.begin() as connection:
            self.assertEqual(len(self._bootstrap(connection,bytes.fromhex("b2"*32))),1)
            self.assertEqual(self._visible_attendance(connection),["unified-branch-two"])

    def test_roleassignment_insert_and_event_are_rolled_back_with_request_transaction(self) -> None:
        assignment_id=new_id()
        with self.app_engine.connect() as connection:
            transaction=connection.begin()
            self.assertEqual(len(self._bootstrap(connection,bytes.fromhex("a1"*32))),1)
            connection.execute(text("""
                INSERT INTO security_trial.role_assignments
                    (assignment_id,user_id,membership_id,role_template_id,policy_version_id,
                     assignment_state,requested_by_user_id,last_changed_by_user_id,
                     reason_code,request_correlation_id)
                VALUES (:assignment,'60000000-0000-0000-0000-000000000001',
                    '60000000-0000-0000-0000-000000000101',:role,:policy,
                    'pending',:actor,:actor,'ROLLBACK_ATOMICITY',:correlation)
            """),{
                "assignment":assignment_id,"role":ROLE["supervisor"],"policy":POLICY_VERSION,
                "actor":SEED_USERS["grantor"],"correlation":new_id()
            })
            transaction.rollback()
        with self.admin_engine.begin() as connection:
            assignment_count=connection.execute(
                text("SELECT count(*) FROM security_trial.role_assignments WHERE assignment_id=:id"),
                {"id":assignment_id}
            ).scalar_one()
            event_count=connection.execute(
                text("SELECT count(*) FROM security_trial.role_assignment_events WHERE assignment_id=:id"),
                {"id":assignment_id}
            ).scalar_one()
            self.assertEqual(assignment_count,0)
            self.assertEqual(event_count,0)



    def test_session_revocation_serializes_after_inflight_bootstrap(self) -> None:
        with self.app_engine.connect() as request_connection:
            request_tx=request_connection.begin()
            self.assertEqual(len(self._bootstrap(request_connection,bytes.fromhex("a1"*32))),1)
            with psycopg.connect(ADMIN_URL.replace("postgresql+psycopg://","postgresql://",1)) as admin:
                lock_available=admin.execute(
                    "SELECT pg_try_advisory_xact_lock(pg_catalog.hashtextextended(%s,%s))",
                    ("hudoorak:identity:session:60000000-0000-0000-0000-000000000201",20261215)
                ).fetchone()[0]
                admin.rollback()
            self.assertFalse(lock_available,"Session revocation must serialize behind the in-flight request.")
            request_tx.rollback()

        with self.admin_engine.begin() as connection:
            for lock_key in (
                "hudoorak:identity:user:60000000-0000-0000-0000-000000000001",
                "hudoorak:identity:membership:60000000-0000-0000-0000-000000000101",
                "hudoorak:identity:session:60000000-0000-0000-0000-000000000201",
            ):
                connection.execute(
                    text("SELECT pg_advisory_xact_lock(hashtextextended(:key,20261215))"),
                    {"key":lock_key}
                )
            connection.execute(text("""
                UPDATE identity.sessions
                SET revoked_at=clock_timestamp(),revocation_reason='CI_CONCURRENT_REVOCATION'
                WHERE session_id='60000000-0000-0000-0000-000000000201'
            """))
        try:
            with self.app_engine.begin() as connection:
                self.assertEqual(self._bootstrap(connection,bytes.fromhex("a1"*32)),[])
                self.assertEqual(self._visible_attendance(connection),[])
        finally:
            with self.admin_engine.begin() as connection:
                connection.execute(text("""
                    UPDATE identity.sessions SET revoked_at=NULL,revocation_reason=NULL
                    WHERE session_id='60000000-0000-0000-0000-000000000201'
                """))


    def test_physical_disconnect_and_reconnect_rejects_previous_capability(self) -> None:
        # NullPool guarantees that close() closes the physical PostgreSQL socket.
        transient_engine = create_engine(
            APP_URL,
            poolclass=NullPool,
            connect_args={"connect_timeout": 5},
        )
        token = None
        old_backend_pid = None
        old_xid = None
        try:
            with transient_engine.connect() as first:
                with first.begin():
                    old_backend_pid = first.execute(
                        text("SELECT pg_backend_pid()")
                    ).scalar_one()
                    self.assertEqual(
                        len(self._bootstrap(first, bytes.fromhex("a1" * 32))),
                        1,
                    )
                    token = first.execute(
                        text("SELECT current_setting('app.request_context_id', true)")
                    ).scalar_one()
                    old_xid = first.execute(
                        text("SELECT pg_current_xact_id()::text")
                    ).scalar_one()

            # The physical client socket has now been closed by NullPool.
            with self.admin_engine.begin() as admin:
                still_connected = admin.execute(
                    text(
                        "SELECT count(*) FROM pg_stat_activity "
                        "WHERE pid=:pid AND usename=:username "
                        "AND datname=current_database()"
                    ),
                    {"pid": old_backend_pid, "username": EXPECTED_APP_LOGIN},
                ).scalar_one()
                self.assertEqual(still_connected, 0)

            with transient_engine.connect() as second:
                with second.begin():
                    new_backend_pid = second.execute(
                        text("SELECT pg_backend_pid()")
                    ).scalar_one()
                    new_xid = second.execute(
                        text("SELECT pg_current_xact_id()::text")
                    ).scalar_one()
                    self.assertNotEqual(old_xid, new_xid)

                    # PID reuse is left to the operating system. Whether the
                    # number matches or differs, a previous capability must fail.
                    second.execute(
                        text("SELECT set_config('app.request_context_id', :token, true)"),
                        {"token": token},
                    )
                    self.assertEqual(self._visible_attendance(second), [])
                    self.assertEqual(
                        second.execute(
                            text("SELECT count(*) FROM security_trial.role_assignments")
                        ).scalar_one(),
                        0,
                    )
        finally:
            transient_engine.dispose()

    def test_synthetic_backend_pid_collision_with_different_xid_is_denied(self) -> None:
        # This is an explicit adversarial collision test, not a claim that the
        # operating system recycled a real PostgreSQL PID during the test.
        token = None
        original_backend_pid = None
        original_xid = None
        with self.app_engine.begin() as first:
            self.assertEqual(
                len(self._bootstrap(first, bytes.fromhex("a1" * 32))),
                1,
            )
            token = first.execute(
                text("SELECT current_setting('app.request_context_id', true)")
            ).scalar_one()
            original_backend_pid = first.execute(
                text("SELECT pg_backend_pid()")
            ).scalar_one()
            original_xid = first.execute(
                text("SELECT pg_current_xact_id()::text")
            ).scalar_one()

        transient_engine = create_engine(
            APP_URL,
            poolclass=NullPool,
            connect_args={"connect_timeout": 5},
        )
        try:
            with transient_engine.connect() as fresh:
                with fresh.begin():
                    new_backend_pid = fresh.execute(
                        text("SELECT pg_backend_pid()")
                    ).scalar_one()
                    new_xid = fresh.execute(
                        text("SELECT pg_current_xact_id()::text")
                    ).scalar_one()
                    self.assertNotEqual(original_xid, new_xid)

                    with self.admin_engine.begin() as admin:
                        updated = admin.execute(
                            text(
                                "UPDATE private_auth.request_contexts "
                                "SET backend_pid=:pid WHERE capability_id::text=:token"
                            ),
                            {"pid": new_backend_pid, "token": token},
                        )
                        self.assertEqual(updated.rowcount, 1)

                    fresh.execute(
                        text("SELECT set_config('app.request_context_id', :token, true)"),
                        {"token": token},
                    )
                    self.assertEqual(self._visible_attendance(fresh), [])
                    self.assertEqual(
                        fresh.execute(
                            text("SELECT count(*) FROM security_trial.role_assignments")
                        ).scalar_one(),
                        0,
                    )
        finally:
            # Restore the fixture row so this adversarial mutation cannot
            # contaminate later tests in the same PostgreSQL fixture.
            with self.admin_engine.begin() as admin:
                admin.execute(
                    text(
                        "UPDATE private_auth.request_contexts "
                        "SET backend_pid=:pid WHERE capability_id::text=:token"
                    ),
                    {"pid": original_backend_pid, "token": token},
                )
            transient_engine.dispose()

    def test_unassigned_xid_cannot_authorize_even_with_matching_backend_pid(self) -> None:
        # A read-only transaction can have a backend PID but no assigned XID.
        # Rebind only the disposable fixture row's PID to this backend, leaving
        # its original XID intact, then prove the IF_ASSIGNED guard fails closed.
        token = None
        original_backend_pid = None
        with self.app_engine.begin() as first:
            self.assertEqual(
                len(self._bootstrap(first, bytes.fromhex("a1" * 32))),
                1,
            )
            token = first.execute(
                text("SELECT current_setting('app.request_context_id', true)")
            ).scalar_one()
            original_backend_pid = first.execute(
                text("SELECT pg_backend_pid()")
            ).scalar_one()

        transient_engine = create_engine(
            APP_URL,
            poolclass=NullPool,
            connect_args={"connect_timeout": 5},
        )
        try:
            with transient_engine.connect() as fresh:
                with fresh.begin():
                    new_backend_pid = fresh.execute(
                        text("SELECT pg_backend_pid()")
                    ).scalar_one()
                    before = fresh.execute(
                        text("SELECT pg_current_xact_id_if_assigned()::text")
                    ).scalar_one()
                    self.assertIsNone(before)

                    with self.admin_engine.begin() as admin:
                        updated = admin.execute(
                            text(
                                "UPDATE private_auth.request_contexts "
                                "SET backend_pid=:pid WHERE capability_id::text=:token"
                            ),
                            {"pid": new_backend_pid, "token": token},
                        )
                        self.assertEqual(updated.rowcount, 1)

                    fresh.execute(
                        text("SELECT set_config('app.request_context_id', :token, true)"),
                        {"token": token},
                    )
                    self.assertEqual(self._visible_attendance(fresh), [])
                    after = fresh.execute(
                        text("SELECT pg_current_xact_id_if_assigned()::text")
                    ).scalar_one()
                    self.assertIsNone(after)
        finally:
            with self.admin_engine.begin() as admin:
                admin.execute(
                    text(
                        "UPDATE private_auth.request_contexts "
                        "SET backend_pid=:pid WHERE capability_id::text=:token"
                    ),
                    {"pid": original_backend_pid, "token": token},
                )
            transient_engine.dispose()

    def test_xid8_type_and_values_across_32_bit_xid_boundary(self) -> None:
        with self.app_engine.connect() as connection:
            with connection.begin():
                initial = connection.execute(
                    text(
                        "SELECT pg_typeof(pg_current_xact_id_if_assigned())::text, "
                        "pg_current_xact_id_if_assigned()::text"
                    )
                ).one()
                self.assertEqual(initial[0], "xid8")
                self.assertIsNone(initial[1])

                ordered, lower, upper = connection.execute(
                    text(
                        "SELECT '4294967295'::xid8 < '4294967296'::xid8, "
                        "'4294967295'::xid8::text, '4294967296'::xid8::text"
                    )
                ).one()
                self.assertTrue(ordered)
                self.assertEqual(lower, "4294967295")
                self.assertEqual(upper, "4294967296")

                # Constant-only comparisons and IF_ASSIGNED do not allocate XID.
                self.assertIsNone(
                    connection.execute(
                        text("SELECT pg_current_xact_id_if_assigned()")
                    ).scalar_one()
                )

                assigned = connection.execute(
                    text("SELECT pg_current_xact_id()::text")
                ).scalar_one()
                still_assigned = connection.execute(
                    text("SELECT pg_current_xact_id_if_assigned()::text")
                ).scalar_one()
                self.assertEqual(still_assigned, assigned)

    def test_xid8_function_returns_top_level_xid_inside_savepoint(self) -> None:
        with self.app_engine.connect() as connection:
            with connection.begin():
                top_level_xid = connection.execute(
                    text("SELECT pg_current_xact_id()::text")
                ).scalar_one()
                with connection.begin_nested():
                    savepoint_xid = connection.execute(
                        text("SELECT pg_current_xact_id()::text")
                    ).scalar_one()
                    self.assertEqual(savepoint_xid, top_level_xid)


    def test_cleanup_does_not_delete_uncommitted_inflight_capability(self) -> None:
        request = self.app_engine.connect()
        transaction = request.begin()
        token = None
        try:
            self.assertEqual(len(self._bootstrap(request, bytes.fromhex("a1" * 32))), 1)
            token = request.execute(
                text("SELECT current_setting('app.request_context_id', true)")
            ).scalar_one()
            self.assertEqual(self._visible_attendance(request), ["unified-branch-one"])

            # A different transaction cannot see the uncommitted context row.
            self.assertEqual(self._count_capability(token), 0)
            self.assertEqual(self._run_context_cleanup(), 0)

            # Cleanup has not disrupted the in-flight request's own RLS context.
            self.assertEqual(self._visible_attendance(request), ["unified-branch-one"])
            transaction.commit()
            self.assertEqual(self._count_capability(token), 1)
        finally:
            if transaction.is_active:
                transaction.rollback()
            request.close()

    def test_cleanup_deletes_old_committed_capability_and_replay_is_denied(self) -> None:
        token = self._create_committed_capability()
        self._age_capability_for_cleanup_test(token)
        self.assertEqual(self._count_capability(token), 1)

        self.assertEqual(self._run_context_cleanup(), 1)
        self.assertEqual(self._count_capability(token), 0)

        # Replay the deleted opaque token in a new transaction. The GUC alone
        # cannot restore access after its private capability row is removed.
        with self.app_engine.begin() as connection:
            connection.execute(
                text("SELECT pg_catalog.set_config('app.request_context_id', :token, true)"),
                {"token": token},
            )
            self.assertEqual(self._visible_attendance(connection), [])
            self.assertEqual(
                connection.execute(
                    text("SELECT count(*) FROM security_trial.role_assignments")
                ).scalar_one(),
                0,
            )

    def test_cleanup_retains_recent_rows_and_enforces_hard_batch_limit(self) -> None:
        tokens = [self._create_committed_capability() for _ in range(12)]
        old_tokens = tokens[:11]
        recent_token = tokens[11]
        for token in old_tokens:
            self._age_capability_for_cleanup_test(token)

        self.assertEqual(self._run_context_cleanup(batch_size=3), 3)
        self.assertEqual(sum(self._count_capability(token) for token in old_tokens), 8)
        self.assertEqual(self._count_capability(recent_token), 1)

        self.assertEqual(self._run_context_cleanup(), 8)
        self.assertEqual(sum(self._count_capability(token) for token in old_tokens), 0)
        self.assertEqual(self._count_capability(recent_token), 1)

        with self.assertRaises(DBAPIError):
            self._run_context_cleanup(batch_size=11)

    def test_cleanup_scheduler_outage_backlog_recovers_at_three_scales(self) -> None:
        # A 48-hour outage is represented by deterministic issued_at values;
        # the test does not sleep for 48 hours and does not run a real scheduler.
        # During the pause, eight real app Bootstrap requests are issued per
        # dataset and the rest of the backlog is bulk-generated test data.
        dataset_sizes = (100, 1000, 3000)
        batch_sizes = (5, 10)
        recent_rows = 5
        outage_hours_simulated = 48
        benchmark_results = []

        for dataset_size in dataset_sizes:
            for batch_size in batch_sizes:
                with self.admin_engine.begin() as admin:
                    # Isolate each measurement from capabilities left by other tests.
                    admin.execute(text("DELETE FROM private_auth.request_contexts"))

                eligible_rows, recent_tokens = self._seed_cleanup_scheduler_backlog(
                    dataset_size, recent_rows=recent_rows
                )
                self.assertEqual(len(recent_tokens), recent_rows)

                with self.admin_engine.connect() as admin:
                    initial_counts = admin.execute(
                        text("""
                            SELECT
                                count(*) FILTER (
                                    WHERE issued_at < pg_catalog.clock_timestamp()-INTERVAL '24 hours'
                                ),
                                count(*) FILTER (
                                    WHERE issued_at >= pg_catalog.clock_timestamp()-INTERVAL '24 hours'
                                )
                            FROM private_auth.request_contexts
                        """)
                    ).one()
                    admin.rollback()
                self.assertEqual(
                    initial_counts,
                    (eligible_rows, recent_rows),
                    "The simulated outage must accumulate the expected eligible backlog and preserve recent rows.",
                )

                # Keep a real Bootstrap transaction open while the resumed
                # cleaner runs. Its Capability is uncommitted and must remain
                # invisible to the cleaner, while the in-flight request retains
                # its selected-Branch access.
                request = self.app_engine.connect()
                request_transaction = request.begin()
                inflight_token = None
                batch_latencies_ms: list[float] = []
                deleted_total = 0
                try:
                    self.assertEqual(
                        len(self._bootstrap(request, bytes.fromhex("a1" * 32))), 1
                    )
                    inflight_token = request.execute(
                        text("SELECT current_setting('app.request_context_id', true)")
                    ).scalar_one()
                    self.assertEqual(self._count_capability(inflight_token), 0)
                    self.assertEqual(
                        self._visible_attendance(request), ["unified-branch-one"]
                    )
                    with self.admin_engine.connect() as admin:
                        wal_start_lsn = admin.execute(
                            text("SELECT pg_catalog.pg_current_wal_insert_lsn()::text")
                        ).scalar_one()
                        admin.rollback()

                    drain_started_at = time.perf_counter()
                    remaining = eligible_rows
                    while remaining > 0:
                        batch_started = time.perf_counter()
                        deleted = self._run_context_cleanup(batch_size=batch_size)
                        batch_elapsed_ms = (time.perf_counter() - batch_started) * 1000
                        batch_latencies_ms.append(batch_elapsed_ms)
                        self.assertGreater(
                            deleted, 0,
                            "The resumed cleaner must make progress while an in-flight Bootstrap remains open.",
                        )
                        self.assertLessEqual(
                            deleted, batch_size,
                            "A cleanup transaction must never exceed its hard batch ceiling.",
                        )
                        deleted_total += deleted
                        remaining -= deleted

                    with self.admin_engine.connect() as admin:
                        wal_bytes = admin.execute(
                            text("""
                                SELECT pg_catalog.pg_wal_lsn_diff(
                                    pg_catalog.pg_current_wal_insert_lsn(),
                                    CAST(:start_lsn AS pg_lsn)
                                )::bigint
                            """),
                            {"start_lsn": wal_start_lsn},
                        ).scalar_one()
                        admin.rollback()

                    self.assertGreaterEqual(
                        wal_bytes, 0,
                        "WAL distance must be a non-negative measurement for the cleanup interval.",
                    )
                    self.assertEqual(deleted_total, eligible_rows)
                    self.assertEqual(
                        self._count_capability(inflight_token), 0,
                        "The cleaner must not see an uncommitted in-flight Capability.",
                    )
                    self.assertEqual(
                        self._visible_attendance(request), ["unified-branch-one"]
                    )
                    request_transaction.commit()
                finally:
                    if request_transaction.is_active:
                        request_transaction.rollback()
                    request.close()

                total_drain_seconds = time.perf_counter() - drain_started_at
                self.assertEqual(self._count_capability(inflight_token), 1)

                with self.admin_engine.connect() as admin:
                    final_counts = admin.execute(
                        text("""
                            SELECT
                                count(*) FILTER (
                                    WHERE issued_at < pg_catalog.clock_timestamp()-INTERVAL '24 hours'
                                ),
                                count(*) FILTER (
                                    WHERE issued_at >= pg_catalog.clock_timestamp()-INTERVAL '24 hours'
                                )
                            FROM private_auth.request_contexts
                        """)
                    ).one()
                    admin.rollback()

                self.assertEqual(
                    final_counts,
                    (0, recent_rows + 1),
                    "Backlog recovery must remove every eligible row and retain all recent rows plus the committed in-flight request.",
                )

                ordered_latencies = sorted(batch_latencies_ms)
                p50_ms = ordered_latencies[len(ordered_latencies) // 2]
                p95_index = max(
                    0, (95 * len(ordered_latencies) + 99) // 100 - 1
                )
                p95_ms = ordered_latencies[p95_index]
                benchmark_results.append({
                    "simulated_scheduler_outage_hours": outage_hours_simulated,
                    "dataset_rows": dataset_size,
                    "batch_size": batch_size,
                    "batches": len(batch_latencies_ms),
                    "rows_deleted": deleted_total,
                    "drain_seconds": round(total_drain_seconds, 4),
                    "rows_per_second": round(
                        deleted_total / max(total_drain_seconds, 0.000001), 2
                    ),
                    "wal_bytes": int(wal_bytes),
                    "batch_p50_ms": round(p50_ms, 3),
                    "batch_p95_ms": round(p95_ms, 3),
                    "batch_max_ms": round(max(batch_latencies_ms), 3),
                    "recent_rows_retained": final_counts[1],
                    "inflight_capability_retained": self._count_capability(inflight_token) == 1,
                })

                with self.admin_engine.begin() as admin:
                    admin.execute(text("DELETE FROM private_auth.request_contexts"))

        print(
            "HUDOORAK_CLEANUP_OUTAGE_BENCHMARK="
            + json.dumps(benchmark_results, sort_keys=True),
            flush=True,
        )
        self.assertEqual(
            len(benchmark_results), 6,
            "All three backlog sizes must be measured with both candidate batch sizes.",
        )

    def test_cleanup_transaction_rollback_restores_deleted_capability(self) -> None:
        token = self._create_committed_capability()
        self._age_capability_for_cleanup_test(token)

        connection = self.admin_engine.connect()
        transaction = connection.begin()
        try:
            connection.execute(text("SET LOCAL ROLE hudoorak_context_cleanup_executor"))
            deleted = connection.execute(
                text("SELECT private_auth.cleanup_expired_request_contexts(10)")
            ).scalar_one()
            self.assertEqual(deleted, 1)
            # The executor role intentionally has no direct table SELECT.
            # Reset to the disposable administrator before inspecting the row.
            connection.execute(text("RESET ROLE"))
            self.assertEqual(
                connection.execute(
                    text(
                        "SELECT count(*) FROM private_auth.request_contexts "
                        "WHERE capability_id::text=:token"
                    ),
                    {"token": token},
                ).scalar_one(),
                0,
            )
            transaction.rollback()
        finally:
            if transaction.is_active:
                transaction.rollback()
            connection.close()

        self.assertEqual(self._count_capability(token), 1)

    def test_cleanup_function_and_table_remain_unavailable_to_application_login(self) -> None:
        with self.admin_engine.connect() as admin:
            privileges = admin.execute(
                text(
                    """
                    SELECT
                        has_function_privilege(
                            'hudoorak_app',
                            'private_auth.cleanup_expired_request_contexts(integer)',
                            'EXECUTE'
                        ),
                        has_table_privilege('hudoorak_app','private_auth.request_contexts','SELECT'),
                        has_table_privilege('hudoorak_app','private_auth.request_contexts','DELETE'),
                        has_table_privilege(
                            'hudoorak_context_cleanup_fn_owner',
                            'private_auth.request_contexts',
                            'UPDATE'
                        ),
                        r.rolcanlogin, r.rolsuper, r.rolbypassrls,
                        pg_catalog.pg_has_role(
                            'hudoorak_app','hudoorak_context_cleanup_executor','MEMBER'
                        )
                    FROM pg_catalog.pg_roles AS r
                    WHERE r.rolname='hudoorak_context_cleanup_fn_owner'
                    """
                )
            ).one()
            self.assertEqual(privileges[:4], (False, False, False, False))
            self.assertEqual(privileges[4:], (False, False, False, False))
            admin.rollback()

        with self.app_engine.connect() as app:
            self.assertEqual(app.execute(text("SELECT current_user")).scalar_one(), EXPECTED_APP_LOGIN)
            with self.assertRaises(DBAPIError):
                app.execute(
                    text("SELECT private_auth.cleanup_expired_request_contexts(1)")
                )
            app.rollback()





    @unittest.skipUnless(
        RESTORE_ADMIN_URL and RESTORE_APP_URL and SOURCE_PG_CONTAINER and RESTORE_PG_CONTAINER,
        "Requires two isolated PostgreSQL 18 clusters and Docker exec access.",
    )
    def test_logical_restore_copies_old_capability_but_generation_fence_denies_replay(self) -> None:
        # Create a committed source Capability and record its complete source
        # binding before taking the logical archive.
        old_token = self._create_committed_capability()
        with self.admin_engine.connect() as source:
            source_row = source.execute(
                text(
                    """
                    SELECT backend_pid, transaction_id::text, deployment_generation::text
                    FROM private_auth.request_contexts
                    WHERE capability_id::text=:token
                    """
                ),
                {"token": old_token},
            ).one()
            source_system_id = source.execute(
                text("SELECT system_identifier::text FROM pg_catalog.pg_control_system()")
            ).scalar_one()
            source.rollback()

        source_pid, source_xid, old_generation = source_row

        # Use the PostgreSQL 18 tools inside the source and destination service
        # containers. pg_dump excludes ONLY the deployment-gate row data:
        # the request_contexts row is deliberately carried into the new cluster,
        # but the independently issued admission generation is not copied.
        dump = subprocess.run(
            [
                "docker", "exec", SOURCE_PG_CONTAINER,
                "pg_dump", "-U", "postgres",
                "-d", "hudoorak_unified_authz_test",
                "-Fc",
                "--exclude-table-data=private_auth.deployment_gate",
            ],
            capture_output=True,
            check=False,
        )
        self.assertEqual(
            dump.returncode, 0,
            msg=f"pg_dump failed: {dump.stderr.decode(errors='replace')}",
        )
        self.assertGreater(len(dump.stdout), 0, "The logical archive must not be empty.")

        restore = subprocess.run(
            [
                "docker", "exec", "-i", RESTORE_PG_CONTAINER,
                "pg_restore", "-U", "postgres",
                "-d", "hudoorak_unified_restore_test",
                "--clean", "--if-exists", "--exit-on-error",
            ],
            input=dump.stdout,
            capture_output=True,
            check=False,
        )
        self.assertEqual(
            restore.returncode, 0,
            msg=f"pg_restore failed: {restore.stderr.decode(errors='replace')}",
        )

        with self.restore_admin_engine.connect() as target:
            target_system_id = target.execute(
                text("SELECT system_identifier::text FROM pg_catalog.pg_control_system()")
            ).scalar_one()
            copied = target.execute(
                text(
                    """
                    SELECT backend_pid, transaction_id::text, deployment_generation::text
                    FROM private_auth.request_contexts
                    WHERE capability_id::text=:token
                    """
                ),
                {"token": old_token},
            ).one()
            self.assertEqual(copied[0], source_pid, "Logical restore must preserve the stored source backend PID value.")
            self.assertEqual(copied[1], source_xid, "Logical restore must preserve the stored XID8 data.")
            self.assertEqual(copied[2], old_generation, "The old Capability generation is ordinary table data.")
            self.assertNotEqual(
                source_system_id, target_system_id,
                "The logical restore target must be a separately initialized PostgreSQL cluster.",
            )
            gate_rows = target.execute(
                text("SELECT count(*) FROM private_auth.deployment_gate")
            ).scalar_one()
            self.assertEqual(gate_rows, 0, "The logical restore must not copy the deployment admission row.")
            target.rollback()

        # Clear unrelated source-test Capabilities in the target, leaving the
        # one old row whose PID/XID will be adversarially aligned below.
        with self.restore_admin_engine.begin() as target:
            target.execute(
                text(
                    "DELETE FROM private_auth.request_contexts "
                    "WHERE capability_id::text <> :token"
                ),
                {"token": old_token},
            )

        # Create a deterministic cross-installation PID + XID8 equality.
        # This is an explicit synthetic PID/XID8 collision model, not a claim
        # that an OS PID or PostgreSQL transaction allocator naturally collided.
        with self.restore_app_engine.connect() as app:
            with app.begin():
                target_pid, target_xid = app.execute(
                    text("SELECT pg_catalog.pg_backend_pid(), pg_catalog.pg_current_xact_id()::text")
                ).one()
                app.execute(
                    text("SELECT pg_catalog.set_config('app.request_context_id', :token, true)"),
                    {"token": old_token},
                )
                self.assertEqual(self._bootstrap(app, bytes.fromhex("a1" * 32)), [])
                self.assertEqual(self._visible_attendance(app), [])

                with self.restore_admin_engine.begin() as target_admin:
                    target_admin.execute(
                        text(
                            """
                            UPDATE private_auth.request_contexts
                               SET backend_pid=:pid, transaction_id=CAST(:xid AS xid8)
                             WHERE capability_id::text=:token
                            """
                        ),
                        {"pid": target_pid, "xid": target_xid, "token": old_token},
                    )

                # Show that the legacy three-field predicate would match exactly.
                with self.restore_admin_engine.connect() as target_admin:
                    matches = target_admin.execute(
                        text(
                            """
                            SELECT count(*)
                            FROM private_auth.request_contexts
                            WHERE capability_id::text=:token
                              AND backend_pid=:pid
                              AND transaction_id=CAST(:xid AS xid8)
                            """
                        ),
                        {"token": old_token, "pid": target_pid, "xid": target_xid},
                    ).scalar_one()
                    self.assertEqual(matches, 1, "Synthetic PID/XID8 collision must match the old binding.")
                    target_admin.rollback()

                self.assertEqual(
                    app.execute(text("SELECT count(*) FROM private_auth.current_request_context()")).scalar_one(),
                    0,
                    "A missing deployment gate must deny a replay even when PID and XID8 match.",
                )
                self.assertEqual(self._visible_attendance(app), [])

        # Failed admission attempt: rotate the gate and delete old rows, then
        # roll back. The target must remain gate-less and retain the old row,
        # so the next app request is still denied.
        failed_generation = str(uuid.uuid4())
        failed = self.restore_admin_engine.connect()
        failed_tx = failed.begin()
        try:
            failed.execute(text("SET LOCAL ROLE hudoorak_restore_operator"))
            failed.execute(
                text(
                    """
                    INSERT INTO private_auth.deployment_gate(singleton,generation_id,admission_state)
                    VALUES (TRUE,:generation,'active')
                    ON CONFLICT (singleton) DO UPDATE
                    SET generation_id=EXCLUDED.generation_id,
                        admission_state='active',
                        changed_at=pg_catalog.clock_timestamp()
                    """
                ),
                {"generation": failed_generation},
            )
            failed.execute(text("DELETE FROM private_auth.request_contexts"))
            failed_tx.rollback()
        finally:
            if failed_tx.is_active:
                failed_tx.rollback()
            failed.close()

        with self.restore_admin_engine.connect() as target:
            self.assertEqual(
                target.execute(text("SELECT count(*) FROM private_auth.deployment_gate")).scalar_one(),
                0,
                "A rolled-back restore preflight must not publish admission.",
            )
            self.assertEqual(
                target.execute(
                    text("SELECT count(*) FROM private_auth.request_contexts WHERE capability_id::text=:token"),
                    {"token": old_token},
                ).scalar_one(),
                1,
                "A rolled-back invalidation must leave copied evidence intact for retry.",
            )
            target.rollback()

        # Publish a fresh generation without deleting the old row first. This
        # separately proves that generation mismatch alone rejects a perfectly
        # matched legacy PID/XID8 tuple.
        new_generation = str(uuid.uuid4())
        with self.restore_admin_engine.begin() as target:
            target.execute(text("SET LOCAL ROLE hudoorak_restore_operator"))
            target.execute(
                text(
                    """
                    INSERT INTO private_auth.deployment_gate(singleton,generation_id,admission_state)
                    VALUES (TRUE,:generation,'active')
                    ON CONFLICT (singleton) DO UPDATE
                    SET generation_id=EXCLUDED.generation_id,
                        admission_state='active',
                        changed_at=pg_catalog.clock_timestamp()
                    """
                ),
                {"generation": new_generation},
            )

        with self.restore_app_engine.connect() as app:
            with app.begin():
                target_pid, target_xid = app.execute(
                    text("SELECT pg_catalog.pg_backend_pid(), pg_catalog.pg_current_xact_id()::text")
                ).one()
                app.execute(
                    text("SELECT pg_catalog.set_config('app.request_context_id', :token, true)"),
                    {"token": old_token},
                )
                # Re-align the copied tuple a second time in this still-open
                # transaction, so the generation-mismatch assertion is tested
                # with the exact same PID and XID8, not only a stale prior tuple.
                with self.restore_admin_engine.begin() as target_admin:
                    target_admin.execute(
                        text(
                            """
                            UPDATE private_auth.request_contexts
                               SET backend_pid=:pid, transaction_id=CAST(:xid AS xid8)
                             WHERE capability_id::text=:token
                            """
                        ),
                        {"pid": target_pid, "xid": target_xid, "token": old_token},
                    )
                with self.restore_admin_engine.connect() as target_admin:
                    matches = target_admin.execute(
                        text(
                            """
                            SELECT count(*)
                            FROM private_auth.request_contexts
                            WHERE capability_id::text=:token
                              AND backend_pid=:pid
                              AND transaction_id=CAST(:xid AS xid8)
                            """
                        ),
                        {"token": old_token, "pid": target_pid, "xid": target_xid},
                    ).scalar_one()
                    self.assertEqual(matches, 1)
                    target_admin.rollback()

                self.assertEqual(
                    app.execute(text("SELECT count(*) FROM private_auth.current_request_context()")).scalar_one(),
                    0,
                    "Generation mismatch must reject the copied Capability despite an exact legacy PID/XID8 match.",
                )
                self.assertEqual(self._visible_attendance(app), [])

        # Remove all transferred request capabilities under the dedicated
        # NOLOGIN restore operator. Only now does a fresh app bootstrap succeed.
        with self.restore_admin_engine.begin() as target:
            target.execute(text("SET LOCAL ROLE hudoorak_restore_operator"))
            target.execute(text("DELETE FROM private_auth.request_contexts"))

        with self.restore_admin_engine.connect() as target:
            self.assertEqual(
                target.execute(text("SELECT count(*) FROM private_auth.request_contexts")).scalar_one(),
                0,
            )
            active_generation = target.execute(
                text(
                    "SELECT generation_id::text FROM private_auth.deployment_gate "
                    "WHERE singleton IS TRUE AND admission_state='active'"
                )
            ).scalar_one()
            self.assertEqual(active_generation, new_generation)
            privileges = target.execute(
                text(
                    """
                    SELECT
                        has_table_privilege('hudoorak_app','private_auth.deployment_gate','SELECT'),
                        has_table_privilege('hudoorak_app','private_auth.deployment_gate','INSERT'),
                        has_table_privilege('hudoorak_app','private_auth.deployment_gate','UPDATE'),
                        pg_catalog.pg_has_role('hudoorak_app','hudoorak_restore_operator','MEMBER'),
                        r.rolcanlogin,
                        r.rolsuper,
                        r.rolbypassrls
                    FROM pg_catalog.pg_roles AS r
                    WHERE r.rolname='hudoorak_restore_operator'
                    """
                )
            ).one()
            self.assertEqual(tuple(privileges), (False, False, False, False, False, False, False))
            self.assertFalse(
                target.execute(
                    text("SELECT has_table_privilege('hudoorak_restore_operator','private_auth.request_contexts','UPDATE')")
                ).scalar_one()
            )
            target.rollback()

        with self.restore_app_engine.begin() as app:
            self.assertEqual(
                len(self._bootstrap(app, bytes.fromhex("a1" * 32))),
                1,
                "A new Bootstrap should succeed only after restore admission is established.",
            )
            fresh_token = app.execute(
                text("SELECT current_setting('app.request_context_id', true)")
            ).scalar_one()
            self.assertEqual(self._visible_attendance(app), ["unified-branch-one"])

        # Inspect the private row only as the disposable cluster administrator;
        # do not grant the application direct access just to support this assertion.
        with self.restore_admin_engine.connect() as target:
            fresh_generation = target.execute(
                text(
                    """
                    SELECT deployment_generation::text
                    FROM private_auth.request_contexts
                    WHERE capability_id::text=:token
                    """
                ),
                {"token": fresh_token},
            ).scalar_one()
            self.assertEqual(fresh_generation, new_generation)
            target.rollback()


    @unittest.skipUnless(
        SOURCE_PG_CONTAINER and APP_PASSWORD,
        "Requires Docker access to the disposable PostgreSQL source cluster and app CI password.",
    )
    def test_physical_basebackup_pitr_and_sibling_clones_get_distinct_generations(self) -> None:
        # The old Capability and the active deployment gate are deliberately
        # captured together in one physical base backup. Two sibling clusters
        # are copied from that exact directory, then receive external,
        # per-clone generation values before application Bootstrap is admitted.
        old_token = self._create_committed_capability()
        with self.admin_engine.connect() as source:
            source_row = source.execute(
                text("""
                    SELECT backend_pid, transaction_id::text,
                           deployment_generation::text
                    FROM private_auth.request_contexts
                    WHERE capability_id::text=:token
                """),
                {"token": old_token},
            ).one()
            source_system_id = source.execute(
                text("SELECT system_identifier::text FROM pg_catalog.pg_control_system()")
            ).scalar_one()
            source.rollback()

        old_generation = source_row[2]
        token_id = str(uuid.UUID(old_token))
        root = f"/tmp/hudoorak-physical-proof-{uuid.uuid4().hex}"
        base_dir = f"{root}/shared_base"
        clone_a = f"{root}/clone_a"
        clone_b = f"{root}/clone_b"
        archive_dir = f"{root}/wal_archive"
        pitr_base = f"{root}/pitr_base"
        pitr_restore = f"{root}/pitr_restore"
        archive_log = f"{root}/clone_a.log"
        clone_b_log = f"{root}/clone_b.log"
        pitr_log = f"{root}/pitr_restore.log"
        port_a, port_b, port_pitr = 5541, 5542, 5543
        started = []

        try:
            self._physical_container_exec("mkdir", "-m", "700", root)
            self._physical_container_exec(
                "pg_basebackup",
                "-h", "127.0.0.1", "-p", "5432", "-U", "postgres",
                "-D", base_dir, "-F", "p", "-X", "stream", "-P",
                timeout=180,
            )

            # Copy once, then clone that exact physical snapshot twice. The
            # control-file hashes are compared before either postmaster starts.
            base_control_sha = self._physical_container_exec(
                "sha256sum", f"{base_dir}/global/pg_control"
            ).stdout.split()[0]
            for clone_dir in (clone_a, clone_b):
                self._physical_container_exec("cp", "-a", base_dir, clone_dir)
                clone_control_sha = self._physical_container_exec(
                    "sha256sum", f"{clone_dir}/global/pg_control"
                ).stdout.split()[0]
                self.assertEqual(clone_control_sha, base_control_sha)

            self._physical_container_exec("mkdir", "-m", "700", archive_dir)
            self._physical_start_cluster(clone_a, port_a, archive_log)
            started.append(clone_a)
            self._physical_start_cluster(clone_b, port_b, clone_b_log)
            started.append(clone_b)

            # Apply archive settings through ALTER SYSTEM on the running clone,
            # then restart it. This avoids relying on inherited auto.conf
            # ordering from the source cluster's physical backup.
            archive_command = (
                f"test ! -f {archive_dir}/%f && cp %p {archive_dir}/%f"
            )
            self._physical_psql(port_a, "ALTER SYSTEM SET archive_mode = 'on'")
            quoted_archive_command = archive_command.replace("'", "''")
            self._physical_psql(
                port_a,
                "ALTER SYSTEM SET archive_command = '"
                + quoted_archive_command
                + "'",
            )
            self._physical_psql(port_a, "ALTER SYSTEM SET archive_timeout = '1s'")
            self._physical_stop_cluster(clone_a)
            started.remove(clone_a)
            self._physical_start_cluster(clone_a, port_a, archive_log)
            started.append(clone_a)

            system_a = self._physical_psql(
                port_a,
                "SELECT system_identifier::text FROM pg_catalog.pg_control_system()",
            )
            system_b = self._physical_psql(
                port_b,
                "SELECT system_identifier::text FROM pg_catalog.pg_control_system()",
            )
            self.assertEqual(system_a, source_system_id)
            self.assertEqual(system_b, source_system_id)
            self.assertEqual(system_a, system_b)

            for port in (port_a, port_b):
                copied = self._physical_psql(
                    port,
                    "SELECT deployment_generation::text "
                    "FROM private_auth.request_contexts "
                    f"WHERE capability_id='{token_id}'::uuid",
                )
                self.assertEqual(copied, old_generation)
                gate = self._physical_psql(
                    port,
                    "SELECT generation_id::text FROM private_auth.deployment_gate "
                    "WHERE singleton IS TRUE AND admission_state='active'",
                )
                self.assertEqual(gate, old_generation)

            # PITR uses an actual base backup and an archived WAL sequence
            # generated by clone A. The recovery target is the LSN immediately
            # after the committed 'keep' marker and before 'discard'.
            archive_mode = self._physical_psql(port_a, "SHOW archive_mode")
            self.assertEqual(archive_mode, "on")
            self._physical_psql(
                port_a,
                """
                CREATE TABLE public.hudoorak_pitr_markers (
                    marker TEXT PRIMARY KEY
                );
                INSERT INTO public.hudoorak_pitr_markers(marker) VALUES ('base');
                """,
            )
            self._physical_container_exec(
                "pg_basebackup",
                "-h", "127.0.0.1", "-p", str(port_a), "-U", "postgres",
                "-D", pitr_base, "-F", "p", "-X", "stream", "-P",
                timeout=180,
            )

            self._physical_psql(
                port_a,
                "BEGIN; INSERT INTO public.hudoorak_pitr_markers VALUES ('keep'); COMMIT;",
            )
            keep_lsn = self._physical_psql(
                port_a, "SELECT pg_catalog.pg_current_wal_insert_lsn()::text"
            )
            keep_switch_lsn = self._physical_psql(
                port_a, "SELECT pg_catalog.pg_switch_wal()::text"
            )
            keep_segment = self._physical_psql(
                port_a,
                f"SELECT pg_catalog.pg_walfile_name('{keep_switch_lsn}'::pg_lsn - 1)",
            )
            self._wait_for_archived_wal(archive_dir, keep_segment, port_a)

            self._physical_psql(
                port_a,
                "BEGIN; INSERT INTO public.hudoorak_pitr_markers VALUES ('discard'); COMMIT;",
            )
            discard_lsn = self._physical_psql(
                port_a, "SELECT pg_catalog.pg_current_wal_insert_lsn()::text"
            )
            self.assertLess(
                int(keep_lsn.split("/")[0], 16) * (1 << 32) + int(keep_lsn.split("/")[1], 16),
                int(discard_lsn.split("/")[0], 16) * (1 << 32) + int(discard_lsn.split("/")[1], 16),
            )
            discard_switch_lsn = self._physical_psql(
                port_a, "SELECT pg_catalog.pg_switch_wal()::text"
            )
            discard_segment = self._physical_psql(
                port_a,
                f"SELECT pg_catalog.pg_walfile_name('{discard_switch_lsn}'::pg_lsn - 1)",
            )
            self._wait_for_archived_wal(archive_dir, discard_segment, port_a)

            self._physical_container_exec("cp", "-a", pitr_base, pitr_restore)
            recovery_config = (
                f"\nrestore_command = 'cp {archive_dir}/%f \"%p\"'\n"
                f"recovery_target_lsn = '{keep_lsn}'\n"
                "recovery_target_inclusive = 'on'\n"
                "recovery_target_action = 'promote'\n"
                "recovery_target_timeline = 'current'\n"
            )
            # PostgreSQL always reads postgresql.auto.conf after its main
            # configuration file. Keep the restore command in the restored
            # data directory so a relocated config_file cannot hide it.
            self._physical_write_file(
                f"{pitr_restore}/postgresql.auto.conf", recovery_config, append=True
            )
            auto_conf = self._physical_container_exec(
                "cat", f"{pitr_restore}/postgresql.auto.conf"
            ).stdout
            self.assertIn("restore_command", auto_conf)
            self.assertIn(archive_dir, auto_conf)
            configured_restore_command = self._physical_container_exec(
                "postgres", "-D", pitr_restore, "-C", "restore_command"
            ).stdout.strip()
            configured_target_lsn = self._physical_container_exec(
                "postgres", "-D", pitr_restore, "-C", "recovery_target_lsn"
            ).stdout.strip()
            self.assertIn(archive_dir, configured_restore_command)
            self.assertEqual(configured_target_lsn, keep_lsn)
            self._physical_container_exec("touch", f"{pitr_restore}/recovery.signal")
            self._physical_container_exec(
                "rm", "-f",
                f"{pitr_restore}/postmaster.pid",
                f"{pitr_restore}/postmaster.opts",
            )
            self._physical_start_cluster(pitr_restore, port_pitr, pitr_log)
            started.append(pitr_restore)

            for _ in range(80):
                in_recovery = self._physical_psql(
                    port_pitr, "SELECT pg_catalog.pg_is_in_recovery()"
                )
                if in_recovery == "f":
                    break
                time.sleep(0.25)
            self.assertEqual(
                in_recovery, "f",
                "PITR must reach the requested recovery target and promote before assertions.",
            )
            recovered_markers = self._physical_psql(
                port_pitr,
                "SELECT pg_catalog.string_agg(marker,',' ORDER BY marker) "
                "FROM public.hudoorak_pitr_markers",
            )
            self.assertEqual(
                recovered_markers, "base,keep",
                "PITR must include the transaction before the target and exclude the later transaction.",
            )
            restored_system_id = self._physical_psql(
                port_pitr,
                "SELECT system_identifier::text FROM pg_catalog.pg_control_system()",
            )
            self.assertEqual(restored_system_id, source_system_id)
            restored_old_generation = self._physical_psql(
                port_pitr,
                "SELECT generation_id::text FROM private_auth.deployment_gate "
                "WHERE singleton IS TRUE AND admission_state='active'",
            )
            self.assertEqual(restored_old_generation, old_generation)
            restored_capability_count = self._physical_psql(
                port_pitr,
                f"SELECT count(*) FROM private_auth.request_contexts "
                f"WHERE capability_id='{token_id}'::uuid",
            )
            self.assertEqual(restored_capability_count, "1")

            # Each physical sibling and the PITR-recovered cluster receives a
            # separately generated value that is not part of the copied backup.
            generation_a = str(uuid.uuid4())
            generation_b = str(uuid.uuid4())
            generation_pitr = str(uuid.uuid4())
            self.assertEqual(
                len({generation_a, generation_b, generation_pitr}), 3
            )
            self._physical_rotate_generation_and_prove_denial(
                port_a, old_token, generation_a
            )
            self._physical_rotate_generation_and_prove_denial(
                port_b, old_token, generation_b
            )
            self._physical_rotate_generation_and_prove_denial(
                port_pitr, old_token, generation_pitr
            )

            self._physical_bootstrap_as_application(port_a, generation_a)
            self._physical_bootstrap_as_application(port_b, generation_b)
            self._physical_bootstrap_as_application(port_pitr, generation_pitr)

            # Prove the three resulting clusters have the same physical lineage
            # but independent active deployment generations.
            active_generations = [
                self._physical_psql(
                    port,
                    "SELECT generation_id::text FROM private_auth.deployment_gate "
                    "WHERE singleton IS TRUE AND admission_state='active'",
                )
                for port in (port_a, port_b, port_pitr)
            ]
            self.assertEqual(
                set(active_generations),
                {generation_a, generation_b, generation_pitr},
            )
            self.assertEqual(
                [self._physical_psql(
                    port,
                    "SELECT system_identifier::text FROM pg_catalog.pg_control_system()",
                ) for port in (port_a, port_b, port_pitr)],
                [source_system_id, source_system_id, source_system_id],
            )
        finally:
            for data_dir in (pitr_restore, clone_b, clone_a):
                self._physical_stop_cluster(data_dir)
            self._physical_container_exec(
                "rm", "-rf", root, check=False, timeout=60
            )


    def test_sqlalchemy_capability_uow_sha256_same_connection_rls_and_pool_reuse(self) -> None:
        raw_secret = f"hud-rem001-{uuid.uuid4().hex}"
        digest = hashlib.sha256(raw_secret.encode("utf-8")).digest()
        session_id = str(uuid.uuid4())
        user_id = "60000000-0000-0000-0000-000000000001"
        membership_id = "60000000-0000-0000-0000-000000000101"

        with self.admin_engine.begin() as connection:
            connection.execute(
                text(
                    """
                    INSERT INTO identity.sessions
                        (session_id,user_id,session_secret_digest,csrf_token_digest,
                         credential_version,selected_context_kind,selected_membership_id,
                         context_version,session_policy_version,idle_expires_at,
                         absolute_expires_at,secret_version)
                    VALUES
                        (:session_id,:user_id,:digest,:csrf_digest,1,
                         'tenant_membership',:membership_id,7,'rem001-ci-policy-v1',
                         clock_timestamp()+interval '1 hour',
                         clock_timestamp()+interval '8 hours',1)
                    """
                ),
                {
                    "session_id": session_id,
                    "user_id": user_id,
                    "digest": digest,
                    "csrf_digest": b"z" * 32,
                    "membership_id": membership_id,
                },
            )

        isolated_app_engine = create_engine(
            APP_URL,
            pool_pre_ping=True,
            pool_size=1,
            max_overflow=0,
            connect_args={"connect_timeout": 5},
            echo=True,
            hide_parameters=True,
        )
        factory = sessionmaker(
            bind=isolated_app_engine,
            autoflush=False,
            expire_on_commit=False,
        )
        uow_factory = SqlAlchemyCapabilityUnitOfWorkFactory(factory)
        backend_pid = None
        try:
            # Force a real PostgreSQL error inside the Bootstrap adapter. The
            # adapter must expose only a generic dependency failure, while
            # SQLAlchemy's engine log must hide the bound BYTEA digest.
            failed_bootstrap = SqlAlchemyPostgresIdentityBootstrap()
            failed_factory = SqlAlchemyCapabilityUnitOfWorkFactory(
                factory, bootstrap_adapter=failed_bootstrap
            )
            with patch.object(
                SqlAlchemyPostgresIdentityBootstrap,
                "_BOOTSTRAP_SQL",
                text("SELECT CAST(:session_secret_digest AS integer)"),
            ):
                with self.assertLogs("sqlalchemy.engine.Engine", level="INFO") as failed_logs:
                    with self.assertRaises(DependencyUnavailable) as failed_error:
                        with failed_factory() as failed_uow:
                            failed_uow.bootstrap(SessionCredential(raw_secret))
            self.assertEqual(
                str(failed_error.exception),
                "Identity persistence is temporarily unavailable.",
            )
            self.assertNotIn(raw_secret, str(failed_error.exception))
            self.assertNotIn(digest.hex(), str(failed_error.exception))
            failed_log_text = "\\n".join(failed_logs.output)
            self.assertNotIn(raw_secret, failed_log_text)
            self.assertNotIn(digest.hex(), failed_log_text)
            with self.assertLogs("sqlalchemy.engine.Engine", level="INFO") as bootstrap_logs:
                with uow_factory() as uow:
                    context = uow.bootstrap(SessionCredential(raw_secret))
                    self.assertEqual(str(context.session_id), session_id)
                    self.assertEqual(str(context.user_id), user_id)
                    self.assertEqual(str(context.membership_id), membership_id)
                    self.assertEqual(context.scope_type, "branch")
                    self.assertEqual(context.organization_id, 1001)
                    self.assertEqual(context.branch_id, 880001)
                    self.assertEqual(context.context_version, 7)

                    # Bootstrap, capability verification and protected repository reads
                    # must share the same SQLAlchemy Session and physical Connection.
                    self.assertIs(uow.session.connection(), uow.connection)
                    backend_pid = uow.connection.execute(
                        text("SELECT pg_backend_pid()")
                    ).scalar_one()

                    # Caller-controlled legacy identity GUCs are deliberately forged.
                    # They must not alter the DB-issued capability or widen RLS access.
                    uow.session.execute(
                        text(
                            """
                            SELECT
                                set_config('app.user_id', 'forged-user', true),
                                set_config('app.membership_id', 'forged-membership', true),
                                set_config('app.organization_id', '1001', true),
                                set_config('app.branch_id', '880002', true)
                            """
                        )
                    )
                    visible = uow.session.execute(
                        text(
                            "SELECT event_label FROM app_data.attendance_records "
                            "ORDER BY event_label"
                        )
                    ).scalars().all()
                    self.assertEqual(visible, ["unified-branch-one"])

            bootstrap_log_text = "\n".join(bootstrap_logs.output)
            self.assertNotIn(raw_secret, bootstrap_log_text)
            self.assertNotIn(digest.hex(), bootstrap_log_text)
            self.assertNotIn(repr(digest), bootstrap_log_text)

            # SQLAlchemy StatementError text and engine logs must also redact BYTEA.
            with isolated_app_engine.connect() as connection:
                with self.assertLogs("sqlalchemy.engine.Engine", level="INFO") as error_logs:
                    with self.assertRaises(DBAPIError) as database_error:
                        connection.execute(
                            text("SELECT CAST(:session_secret_digest AS integer)"),
                            {"session_secret_digest": digest},
                        )
                self.assertNotIn(digest.hex(), str(database_error.exception))
                self.assertNotIn(repr(digest), str(database_error.exception))
                self.assertNotIn(raw_secret, str(database_error.exception))
                error_log_text = "\n".join(error_logs.output)
                self.assertNotIn(digest.hex(), error_log_text)
                self.assertNotIn(repr(digest), error_log_text)
                connection.rollback()

            # The same pooled backend is reused, but transaction-local capability
            # state must be gone after commit; the next transaction sees no rows.
            with isolated_app_engine.connect() as connection:
                self.assertEqual(
                    connection.execute(text("SELECT pg_backend_pid()")).scalar_one(),
                    backend_pid,
                )
                visible_after_commit = connection.execute(
                    text(
                        "SELECT event_label FROM app_data.attendance_records "
                        "ORDER BY event_label"
                    )
                ).scalars().all()
                self.assertEqual(visible_after_commit, [])
                connection.rollback()
        finally:
            isolated_app_engine.dispose()
            with self.admin_engine.begin() as connection:
                connection.execute(
                    text("DELETE FROM private_auth.request_contexts WHERE session_id=:session_id"),
                    {"session_id": session_id},
                )
                connection.execute(
                    text("DELETE FROM identity.sessions WHERE session_id=:session_id"),
                    {"session_id": session_id},
                )




    def test_organization_scope_bootstrap_and_rls_cover_all_branches_in_organization(self) -> None:
        with self.app_engine.begin() as app:
            rows = self._bootstrap(app, bytes.fromhex("c3" * 32))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["resolved_context_kind"], "tenant_membership")
            self.assertEqual(rows[0]["resolved_scope_type"], "organization")
            self.assertIsNone(rows[0]["resolved_branch_id"])
            self.assertEqual(
                self._visible_attendance(app),
                ["unified-branch-one", "unified-branch-two"],
            )
            trusted = app.execute(
                text("SELECT context_kind, scope_type FROM private_auth.current_request_context()")
            ).one()
            self.assertEqual(trusted, ("tenant_membership", "organization"))

        # The same Organization-scoped Membership must not see another Organization.
        with self.admin_engine.begin() as admin:
            admin.execute(
                text("UPDATE tenant.organizations SET status='active' WHERE organization_id=1002")
            )
        with self.app_engine.begin() as app:
            self.assertEqual(self._bootstrap(app, bytes.fromhex("c3" * 32))[0]["resolved_scope_type"], "organization")
            self.assertEqual(self._visible_attendance(app), ["unified-branch-one", "unified-branch-two"])

    def test_account_only_none_context_cannot_authorize_tenant_rows(self) -> None:
        with self.app_engine.begin() as app:
            rows = self._bootstrap(app, bytes.fromhex("d4" * 32))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["resolved_context_kind"], "account_only")
            self.assertIsNone(rows[0]["resolved_membership_id"])
            self.assertIsNone(rows[0]["resolved_organization_id"])
            self.assertIsNone(rows[0]["resolved_branch_id"])
            self.assertEqual(self._visible_attendance(app), [])
            account = app.execute(
                text("SELECT user_id, session_id FROM private_auth.current_account_context()")
            ).one()
            self.assertEqual(str(account.user_id), "60000000-0000-0000-0000-000000000001")
            self.assertEqual(str(account.session_id), "60000000-0000-0000-0000-000000000204")


    def test_account_only_endpoint_is_self_owned_and_rejects_tenant_context(self) -> None:
        if self.pooler_engine is None:
            self.skipTest("Requires the isolated PgBouncer transaction-pooling endpoint.")

        account_secret = "ptb11-account-only-cookie"
        account_digest = hashlib.sha256(account_secret.encode("utf-8")).digest()
        branch_secret = "ptb11-tenant-cookie"
        branch_digest = hashlib.sha256(branch_secret.encode("utf-8")).digest()
        with self.admin_engine.begin() as admin:
            admin.execute(
                text("UPDATE identity.sessions SET session_secret_digest=:digest WHERE session_id=:id"),
                {"digest": account_digest, "id": "60000000-0000-0000-0000-000000000204"},
            )
            admin.execute(
                text("UPDATE identity.sessions SET session_secret_digest=:digest WHERE session_id=:id"),
                {"digest": branch_digest, "id": "60000000-0000-0000-0000-000000000201"},
            )

        factory = SqlAlchemyCapabilityUnitOfWorkFactory(
            sessionmaker(bind=self.pooler_engine, autoflush=False, expire_on_commit=False)
        )
        app = FastAPI()
        app.state.identity_uow_factory = factory
        app.include_router(identity_session_router)

        try:
            with TestClient(app) as client:
                own = client.get(
                    "/api/identity/session/account-context",
                    cookies={SESSION_COOKIE_NAME: account_secret},
                )
                self.assertEqual(own.status_code, 200, own.text)
                self.assertEqual(own.json()["user_id"], "60000000-0000-0000-0000-000000000001")
                self.assertEqual(own.json()["session_id"], "60000000-0000-0000-0000-000000000204")

                tenant = client.get(
                    "/api/identity/session/account-context",
                    cookies={SESSION_COOKIE_NAME: branch_secret},
                )
                self.assertEqual(tenant.status_code, 403)
        finally:
            with self.admin_engine.begin() as admin:
                admin.execute(
                    text("UPDATE identity.sessions SET session_secret_digest=decode(repeat('d4',32),'hex') WHERE session_id=:id"),
                    {"id": "60000000-0000-0000-0000-000000000204"},
                )
                admin.execute(
                    text("UPDATE identity.sessions SET session_secret_digest=decode(repeat('a1',32),'hex') WHERE session_id=:id"),
                    {"id": "60000000-0000-0000-0000-000000000201"},
                )


    def test_verified_password_login_issues_account_only_session_through_pgbouncer(self) -> None:
        if self.pooler_engine is None:
            self.skipTest("Requires the isolated PgBouncer transaction-pooling endpoint.")

        login_user_id = new_id()
        identifier = f"{uuid.uuid4().hex}@login.example.org"
        password = "Synthetic integration password — preserve exact whitespace "
        hasher = Argon2idPasswordHasher(
            Argon2idPasswordHasherConfig(
                memory_cost_kib=19_456,
                time_cost=2,
                parallelism=1,
                salt_len=16,
                hash_len=32,
                max_verify_memory_cost_kib=65_536,
                max_verify_time_cost=2,
                max_verify_parallelism=1,
                max_verify_salt_len=64,
                max_verify_hash_len=64,
                max_encoded_hash_length=512,
                max_concurrent_operations=1,
                concurrent_memory_budget_kib=65_536,
                capacity_wait_seconds=3.0,
                profile_id="ci-argon2id-login",
                config_version=1,
            )
        )
        password_hash = hasher.hash(password)
        with self.admin_engine.begin() as admin:
            admin.execute(
                text("INSERT INTO identity.users(user_id,account_state) VALUES (:u,'active')"),
                {"u": login_user_id},
            )
            admin.execute(
                text(
                    """
                    INSERT INTO identity.user_login_identifiers
                        (identifier_id,user_id,identifier_type,identifier_normalized,verified_at)
                    VALUES (:id,:u,'email',:identifier,clock_timestamp())
                    """
                ),
                {"id": new_id(), "u": login_user_id, "identifier": identifier},
            )
            admin.execute(
                text(
                    """
                    INSERT INTO identity.user_credentials
                        (user_id,password_hash,credential_version)
                    VALUES (:u,:password_hash,1)
                    """
                ),
                {"u": login_user_id, "password_hash": password_hash.value},
            )

        pooler_sessions = sessionmaker(
            bind=self.pooler_engine,
            autoflush=False,
            expire_on_commit=False,
        )
        app = FastAPI()
        app.state.identity_uow_factory = SqlAlchemyCapabilityUnitOfWorkFactory(pooler_sessions)
        app.state.identity_login_session_factory = pooler_sessions
        app.state.identity_login_store = SqlAlchemyPostgresLoginStore(
            pooler_sessions,
            session_policy_version="ci-session-policy-v1",
            idle_seconds=1800,
            absolute_seconds=28800,
        )
        app.state.identity_password_hasher = hasher
        app.include_router(identity_session_router)

        issued_session_id = None
        try:
            with TestClient(app, base_url="https://testserver") as client:
                rejected = client.post(
                    "/api/identity/session/login",
                    json={"identifier": identifier, "password": "incorrect password"},
                )
                self.assertEqual(rejected.status_code, 401, rejected.text)
                identifier_digest = hashlib.sha256(identifier.encode("utf-8")).digest()
                with self.admin_engine.connect() as admin:
                    attempts = admin.execute(
                        text(
                            "SELECT attempt_count FROM identity.login_attempt_throttles "
                            "WHERE identifier_digest=:digest"
                        ),
                        {"digest": identifier_digest},
                    ).scalar_one()
                    self.assertEqual(attempts, 1)
                    admin.rollback()
                with self.admin_engine.connect() as admin:
                    self.assertEqual(
                        admin.execute(
                            text("SELECT count(*) FROM identity.sessions WHERE user_id=:u"),
                            {"u": login_user_id},
                        ).scalar_one(),
                        0,
                    )
                    admin.rollback()

                login = client.post(
                    "/api/identity/session/login",
                    json={"identifier": identifier.upper(), "password": password},
                )
                self.assertEqual(login.status_code, 200, login.text)
                self.assertTrue(login.json()["authenticated"])
                issued_session_id = login.json()["session_id"]
                with self.admin_engine.connect() as admin:
                    self.assertEqual(
                        admin.execute(
                            text(
                                "SELECT count(*) FROM identity.login_attempt_throttles "
                                "WHERE identifier_digest=:digest"
                            ),
                            {"digest": identifier_digest},
                        ).scalar_one(),
                        0,
                    )
                    admin.rollback()
                raw_secret = client.cookies.get(SESSION_COOKIE_NAME)
                csrf_token = client.cookies.get(CSRF_COOKIE_NAME)
                self.assertTrue(raw_secret)
                self.assertTrue(csrf_token)

                with self.admin_engine.connect() as admin:
                    stored_digest = admin.execute(
                        text("SELECT session_secret_digest FROM identity.sessions WHERE session_id=:id"),
                        {"id": issued_session_id},
                    ).scalar_one()
                    self.assertEqual(
                        stored_digest,
                        hashlib.sha256(raw_secret.encode("utf-8")).digest(),
                    )
                    self.assertNotEqual(stored_digest, raw_secret.encode("utf-8"))
                    admin.rollback()

                context = client.get("/api/identity/session/context")
                self.assertEqual(context.status_code, 200, context.text)
                self.assertEqual(context.json()["context_kind"], "account_only")
                self.assertEqual(context.json()["user_id"], login_user_id)
                self.assertIsNone(context.json()["membership_id"])

                logout = client.post(
                    "/api/identity/session/revoke",
                    headers={"X-CSRF-Token": csrf_token},
                )
                self.assertEqual(logout.status_code, 200, logout.text)
                stale = client.get("/api/identity/session/context")
                self.assertEqual(stale.status_code, 401, stale.text)
        finally:
            with self.admin_engine.begin() as admin:
                if issued_session_id:
                    admin.execute(
                        text("DELETE FROM private_auth.request_contexts WHERE session_id=:id"),
                        {"id": issued_session_id},
                    )
                    admin.execute(
                        text("DELETE FROM identity.session_audit_events WHERE session_id=:id"),
                        {"id": issued_session_id},
                    )
                    admin.execute(
                        text("DELETE FROM identity.sessions WHERE session_id=:id"),
                        {"id": issued_session_id},
                    )
                admin.execute(
                    text("DELETE FROM identity.user_login_identifiers WHERE identifier_normalized=:identifier"),
                    {"identifier": identifier},
                )
                admin.execute(
                    text("DELETE FROM identity.user_credentials WHERE user_id=:u"),
                    {"u": login_user_id},
                )
                admin.execute(
                    text("DELETE FROM identity.users WHERE user_id=:u"),
                    {"u": login_user_id},
                )


    def test_attendance_admin_authorization_uses_capability_and_published_role_permissions(self) -> None:
        if self.pooler_engine is None:
            self.skipTest("Requires the isolated PgBouncer transaction-pooling endpoint.")

        raw_secret = f"ptb20-admin-cookie-{uuid.uuid4().hex}"
        csrf = f"ptb20-admin-csrf-{uuid.uuid4().hex}"
        digest = hashlib.sha256(raw_secret.encode("utf-8")).digest()
        csrf_digest = hashlib.sha256(csrf.encode("utf-8")).digest()
        session_id = new_id()

        with self.admin_engine.begin() as admin:
            admin.execute(
                text(
                    """
                    INSERT INTO identity.sessions
                        (session_id,user_id,session_secret_digest,csrf_token_digest,
                         credential_version,selected_context_kind,selected_membership_id,
                         context_version,session_policy_version,idle_expires_at,
                         absolute_expires_at,secret_version)
                    VALUES
                        (:session_id,:user_id,:digest,:csrf,1,
                         'tenant_membership',:membership_id,1,'ptb20-admin-test',
                         clock_timestamp()+interval '1 hour',
                         clock_timestamp()+interval '8 hours',1)
                    """
                ),
                {
                    "session_id": session_id,
                    "user_id": self.user_id,
                    "digest": digest,
                    "csrf": csrf_digest,
                    "membership_id": self.membership_id,
                },
            )

        factory = SqlAlchemyCapabilityUnitOfWorkFactory(
            sessionmaker(bind=self.pooler_engine, autoflush=False, expire_on_commit=False)
        )
        app = FastAPI()
        app.state.identity_uow_factory = factory
        from backend.modules.attendance.api import (
            AttendanceAdminPrincipal,
            admin_router as attendance_admin_router,
            _require_admin_permission,
        )
        app.include_router(identity_session_router)
        app.include_router(attendance_admin_router)

        from fastapi import Depends

        @app.get("/test/attendance-admin")
        def read_admin_principal(
            actor: AttendanceAdminPrincipal = Depends(
                _require_admin_permission("attendance.devices.manage")
            ),
        ):
            return {
                "user_id": actor.user_id,
                "organization_id": actor.organization_id,
                "branch_id": actor.branch_id,
                "has_device_permission": "attendance.devices.manage" in actor.permissions,
            }

        try:
            with TestClient(app, base_url="https://testserver") as client:
                denied = client.get(
                    "/test/attendance-admin",
                    cookies={SESSION_COOKIE_NAME: raw_secret},
                )
                self.assertEqual(denied.status_code, 403, denied.text)

                with self.app_engine.begin() as connection:
                    self._request_and_activate(connection, ROLE["branch_admin"])

                allowed = client.get(
                    "/test/attendance-admin",
                    cookies={SESSION_COOKIE_NAME: raw_secret},
                )
                self.assertEqual(allowed.status_code, 200, allowed.text)
                self.assertEqual(allowed.json()["user_id"], self.user_id)
                self.assertEqual(allowed.json()["organization_id"], 1001)
                self.assertEqual(allowed.json()["branch_id"], self.branch_id)
                self.assertTrue(allowed.json()["has_device_permission"])

                captured = {}
                def fake_create_point(session, **kwargs):
                    proof = session.execute(
                        text(
                            """
                            SELECT pg_catalog.pg_backend_pid() AS current_pid,
                                   pg_catalog.pg_current_xact_id()::TEXT AS current_xid,
                                   NULLIF(
                                       pg_catalog.current_setting('app.request_context_id', true),
                                       ''
                                   ) AS capability_id,
                                   trusted.context_kind,
                                   trusted.user_id,
                                   trusted.session_id,
                                   trusted.organization_id,
                                   trusted.branch_id
                              FROM private_auth.current_request_context() AS trusted
                            """
                        )
                    ).one()
                    # current_request_context() returns a row only after the
                    # database has verified that the capability's saved backend
                    # PID and transaction ID match this exact live transaction.
                    captured["same_transaction"] = (
                        proof.capability_id is not None
                        and proof.context_kind == "tenant_membership"
                        and str(proof.user_id) == self.user_id
                        and str(proof.session_id) == session_id
                        and proof.organization_id == 1001
                        and proof.branch_id == self.branch_id
                        and proof.current_pid > 0
                        and bool(proof.current_xid)
                    )
                    captured["session_active"] = session.in_transaction()
                    captured["kwargs"] = kwargs
                    return SimpleNamespace(
                        attendance_point_id="ptb20-same-uow-point",
                        code=kwargs["code"],
                        name=kwargs["name"],
                        status="active",
                    )

                with patch(
                    "backend.modules.attendance.api.create_attendance_point",
                    side_effect=fake_create_point,
                ) as create_point:
                    actual_route = client.post(
                        "/api/v1/admin/attendance/points",
                        json={"code": "CI-POINT-01", "name": "Capability UoW Point"},
                        cookies={SESSION_COOKIE_NAME: raw_secret},
                        headers={"X-CSRF-Token": csrf},
                    )
                self.assertEqual(actual_route.status_code, 200, actual_route.text)
                self.assertEqual(actual_route.json()["attendance_point_id"], "ptb20-same-uow-point")
                create_point.assert_called_once()
                self.assertTrue(captured["same_transaction"])
                self.assertTrue(captured["session_active"])
                self.assertEqual(captured["kwargs"]["organization_id"], 1001)
                self.assertEqual(captured["kwargs"]["branch_id"], self.branch_id)

                account_only = client.get(
                    "/test/attendance-admin",
                    cookies={SESSION_COOKIE_NAME: "account-only-must-not-authorize"},
                )
                self.assertEqual(account_only.status_code, 401)
        finally:
            with self.admin_engine.begin() as admin:
                admin.execute(
                    text("DELETE FROM private_auth.request_contexts WHERE session_id=:id"),
                    {"id": session_id},
                )
                admin.execute(
                    text("DELETE FROM identity.sessions WHERE session_id=:id"),
                    {"id": session_id},
                )


    def _ci_password_hasher(self):
        return Argon2idPasswordHasher(
            Argon2idPasswordHasherConfig(
                memory_cost_kib=19_456,
                time_cost=2,
                parallelism=1,
                salt_len=16,
                hash_len=32,
                max_verify_memory_cost_kib=65_536,
                max_verify_time_cost=2,
                max_verify_parallelism=1,
                max_verify_salt_len=64,
                max_verify_hash_len=64,
                max_encoded_hash_length=512,
                max_concurrent_operations=1,
                concurrent_memory_budget_kib=65_536,
                capacity_wait_seconds=3.0,
                profile_id="ci-argon2id-platform-lifecycle",
                config_version=1,
            )
        )

    def _platform_lifecycle_test_app(self, hasher=None):
        pooler_sessions = sessionmaker(
            bind=self.pooler_engine,
            autoflush=False,
            expire_on_commit=False,
        )
        app = FastAPI()
        app.state.identity_uow_factory = SqlAlchemyCapabilityUnitOfWorkFactory(pooler_sessions)
        app.state.identity_login_session_factory = pooler_sessions
        app.state.identity_password_hasher = hasher or self._ci_password_hasher()
        app.include_router(identity_session_router)
        app.include_router(identity_platform_lifecycle_router)
        return app, pooler_sessions

    def _set_platform_test_cookie(self, session_id: str, raw_secret: str, csrf_token: str) -> None:
        with self.admin_engine.begin() as admin:
            admin.execute(
                text(
                    """
                    UPDATE identity.sessions
                       SET session_secret_digest=:digest, csrf_token_digest=:csrf
                     WHERE session_id=:session_id
                    """
                ),
                {
                    "digest": hashlib.sha256(raw_secret.encode("utf-8")).digest(),
                    "csrf": hashlib.sha256(csrf_token.encode("utf-8")).digest(),
                    "session_id": session_id,
                },
            )

    def test_platform_user_suspension_password_reset_and_verified_relogin(self) -> None:
        if self.pooler_engine is None:
            self.skipTest("Requires the isolated PgBouncer transaction-pooling endpoint.")

        hasher = self._ci_password_hasher()
        user_id = new_id()
        login_identifier = f"{uuid.uuid4().hex}@platform.example.org"
        old_password = "Initial password for platform lifecycle"
        new_password = "Replacement password after verified reset"
        session_id = new_id()
        target_secret = f"target-user-session-{uuid.uuid4().hex}"
        target_csrf = f"target-user-csrf-{uuid.uuid4().hex}"
        platform_secret = f"platform-admin-cookie-{uuid.uuid4().hex}"
        platform_csrf = f"platform-admin-csrf-{uuid.uuid4().hex}"

        with self.admin_engine.begin() as admin:
            admin.execute(
                text("INSERT INTO identity.users(user_id,account_state) VALUES (:u,'active')"),
                {"u": user_id},
            )
            admin.execute(
                text(
                    """
                    INSERT INTO identity.user_login_identifiers
                        (identifier_id,user_id,identifier_type,identifier_normalized,verified_at)
                    VALUES (:id,:u,'email',:identifier,clock_timestamp())
                    """
                ),
                {"id": new_id(), "u": user_id, "identifier": login_identifier},
            )
            admin.execute(
                text(
                    """
                    INSERT INTO identity.user_credentials(user_id,password_hash,credential_version)
                    VALUES (:u,:password_hash,1)
                    """
                ),
                {"u": user_id, "password_hash": hasher.hash(old_password).value},
            )
            admin.execute(
                text(
                    """
                    INSERT INTO identity.sessions
                        (session_id,user_id,session_secret_digest,csrf_token_digest,
                         credential_version,selected_context_kind,selected_membership_id,
                         context_version,session_policy_version,issued_at,last_activity_at,
                         idle_expires_at,absolute_expires_at,last_reauthenticated_at,
                         last_secret_rotated_at,secret_version)
                    VALUES
                        (:session_id,:u,:digest,:csrf,1,'none',NULL,0,'ptb23-user-state',
                         clock_timestamp(),clock_timestamp(),
                         clock_timestamp()+interval '1 hour',
                         clock_timestamp()+interval '8 hours',
                         clock_timestamp(),clock_timestamp(),1)
                    """
                ),
                {
                    "session_id": session_id,
                    "u": user_id,
                    "digest": hashlib.sha256(target_secret.encode("utf-8")).digest(),
                    "csrf": hashlib.sha256(target_csrf.encode("utf-8")).digest(),
                },
            )

        self._set_platform_test_cookie(
            "60000000-0000-0000-0000-000000000204",
            platform_secret,
            platform_csrf,
        )
        app, pooler_sessions = self._platform_lifecycle_test_app(hasher)
        store = SqlAlchemyPostgresLoginStore(
            pooler_sessions,
            session_policy_version="ci-session-policy-platform-reset",
        )
        app.state.identity_login_store = store

        try:
            with TestClient(app, base_url="https://testserver") as client:
                headers = {"X-CSRF-Token": platform_csrf}
                non_platform = client.post(
                    f"/api/identity/platform/users/{user_id}/state",
                    json={"new_state": "suspended", "reason": "Must not self-grant platform authority"},
                    cookies={SESSION_COOKIE_NAME: target_secret},
                    headers={"X-CSRF-Token": target_csrf},
                )
                self.assertEqual(non_platform.status_code, 403, non_platform.text)

                suspended = client.post(
                    f"/api/identity/platform/users/{user_id}/state",
                    json={"new_state": "suspended", "reason": "PTB23 integration suspension"},
                    cookies={SESSION_COOKIE_NAME: platform_secret},
                    headers=headers,
                )
                self.assertEqual(suspended.status_code, 200, suspended.text)
                self.assertEqual(suspended.json()["new_state"], "suspended")
                self.assertEqual(suspended.json()["credential_version"], 2)

                with self.admin_engine.connect() as admin:
                    state, version, revoked_at = admin.execute(
                        text(
                            """
                            SELECT u.account_state,u.credential_version,s.revoked_at
                            FROM identity.users u
                            JOIN identity.sessions s ON s.user_id=u.user_id
                            WHERE u.user_id=:u AND s.session_id=:session_id
                            """
                        ),
                        {"u": user_id, "session_id": session_id},
                    ).one()
                    self.assertEqual((state, version), ("suspended", 2))
                    self.assertIsNotNone(revoked_at)
                    admin.rollback()

                reset = client.post(
                    f"/api/identity/platform/users/{user_id}/password:reset",
                    json={"new_password": new_password, "reason": "PTB21 verified password reset"},
                    cookies={SESSION_COOKIE_NAME: platform_secret},
                    headers=headers,
                )
                self.assertEqual(reset.status_code, 200, reset.text)
                self.assertEqual(reset.json()["credential_version"], 3)

                reactivated = client.post(
                    f"/api/identity/platform/users/{user_id}/state",
                    json={"new_state": "active", "reason": "PTB23 reactivation after reset"},
                    cookies={SESSION_COOKIE_NAME: platform_secret},
                    headers=headers,
                )
                self.assertEqual(reactivated.status_code, 200, reactivated.text)
                self.assertEqual(reactivated.json()["credential_version"], 4)

                login = client.post(
                    "/api/identity/session/login",
                    json={"identifier": login_identifier, "password": new_password},
                )
                self.assertEqual(login.status_code, 200, login.text)
                self.assertTrue(login.json()["authenticated"])
                self.assertNotEqual(login.json()["session_id"], session_id)
                with self.admin_engine.connect() as admin:
                    audit_count = admin.execute(
                        text(
                            """
                            SELECT count(*) FROM private_identity.account_lifecycle_events
                            WHERE target_type='USER' AND target_id=:target
                            """
                        ),
                        {"target": user_id},
                    ).scalar_one()
                    self.assertEqual(audit_count, 3)
                    admin.rollback()
        finally:
            with self.admin_engine.begin() as admin:
                admin.execute(
                    text("DELETE FROM private_auth.request_contexts WHERE session_id=:id"),
                    {"id": session_id},
                )
                admin.execute(
                    text("DELETE FROM identity.session_audit_events WHERE user_id=:u"),
                    {"u": user_id},
                )
                admin.execute(text("DELETE FROM identity.sessions WHERE user_id=:u"), {"u": user_id})
                admin.execute(
                    text("DELETE FROM identity.user_login_identifiers WHERE user_id=:u"),
                    {"u": user_id},
                )
                admin.execute(text("DELETE FROM identity.user_credentials WHERE user_id=:u"), {"u": user_id})
                admin.execute(text("DELETE FROM identity.users WHERE user_id=:u"), {"u": user_id})

    def test_platform_organization_branch_and_membership_transitions_fail_closed_and_audit(self) -> None:
        if self.pooler_engine is None:
            self.skipTest("Requires the isolated PgBouncer transaction-pooling endpoint.")

        user_id = new_id()
        membership_id = new_id()
        session_id = new_id()
        raw_secret = f"scoped-target-session-{uuid.uuid4().hex}"
        csrf = f"scoped-target-csrf-{uuid.uuid4().hex}"
        platform_secret = f"platform-scope-cookie-{uuid.uuid4().hex}"
        platform_csrf = f"platform-scope-csrf-{uuid.uuid4().hex}"
        digest = hashlib.sha256(raw_secret.encode("utf-8")).digest()

        with self.admin_engine.begin() as admin:
            admin.execute(
                text("INSERT INTO identity.users(user_id,account_state) VALUES (:u,'active')"),
                {"u": user_id},
            )
            admin.execute(
                text(
                    """
                    INSERT INTO identity.memberships
                        (membership_id,user_id,organization_id,scope_type,branch_id,membership_state)
                    VALUES (:m,:u,1001,'branch',880001,'active')
                    """
                ),
                {"m": membership_id, "u": user_id},
            )
            admin.execute(
                text(
                    """
                    INSERT INTO identity.sessions
                        (session_id,user_id,session_secret_digest,csrf_token_digest,
                         credential_version,selected_context_kind,selected_membership_id,
                         context_version,session_policy_version,issued_at,last_activity_at,
                         idle_expires_at,absolute_expires_at,last_reauthenticated_at,
                         last_secret_rotated_at,secret_version)
                    VALUES
                        (:session_id,:u,:digest,:csrf,1,'tenant_membership',:m,1,
                         'ptb23-org-branch-membership',clock_timestamp(),clock_timestamp(),
                         clock_timestamp()+interval '1 hour',clock_timestamp()+interval '8 hours',
                         clock_timestamp(),clock_timestamp(),1)
                    """
                ),
                {
                    "session_id": session_id,
                    "u": user_id,
                    "digest": digest,
                    "csrf": hashlib.sha256(csrf.encode("utf-8")).digest(),
                    "m": membership_id,
                },
            )

        self._set_platform_test_cookie(
            "60000000-0000-0000-0000-000000000204",
            platform_secret,
            platform_csrf,
        )
        app, _ = self._platform_lifecycle_test_app()
        try:
            with TestClient(app, base_url="https://testserver") as client:
                headers = {"X-CSRF-Token": platform_csrf}
                org_off = client.post(
                    "/api/identity/platform/organizations/1001/state",
                    json={"new_status": "suspended", "reason": "PTB23 organization suspension"},
                    cookies={SESSION_COOKIE_NAME: platform_secret},
                    headers=headers,
                )
                self.assertEqual(org_off.status_code, 200, org_off.text)
                with self.app_engine.begin() as connection:
                    self.assertEqual(self._bootstrap(connection, digest), [])

                org_on = client.post(
                    "/api/identity/platform/organizations/1001/state",
                    json={"new_status": "active", "reason": "PTB23 organization reactivation"},
                    cookies={SESSION_COOKIE_NAME: platform_secret},
                    headers=headers,
                )
                self.assertEqual(org_on.status_code, 200, org_on.text)
                with self.app_engine.begin() as connection:
                    self.assertEqual(len(self._bootstrap(connection, digest)), 1)

                branch_off = client.post(
                    "/api/identity/platform/organizations/1001/branches/880001/state",
                    json={"new_status": "suspended", "reason": "PTB23 branch suspension"},
                    cookies={SESSION_COOKIE_NAME: platform_secret},
                    headers=headers,
                )
                self.assertEqual(branch_off.status_code, 200, branch_off.text)
                with self.app_engine.begin() as connection:
                    self.assertEqual(self._bootstrap(connection, digest), [])

                branch_on = client.post(
                    "/api/identity/platform/organizations/1001/branches/880001/state",
                    json={"new_status": "active", "reason": "PTB23 branch reactivation"},
                    cookies={SESSION_COOKIE_NAME: platform_secret},
                    headers=headers,
                )
                self.assertEqual(branch_on.status_code, 200, branch_on.text)
                with self.app_engine.begin() as connection:
                    self.assertEqual(len(self._bootstrap(connection, digest)), 1)

                membership_off = client.post(
                    f"/api/identity/platform/memberships/{membership_id}/state",
                    json={"new_state": "suspended", "reason_code": "PTB23_MEMBERSHIP_SUSPENDED"},
                    cookies={SESSION_COOKIE_NAME: platform_secret},
                    headers=headers,
                )
                self.assertEqual(membership_off.status_code, 200, membership_off.text)
                with self.app_engine.begin() as connection:
                    self.assertEqual(self._bootstrap(connection, digest), [])

                membership_on = client.post(
                    f"/api/identity/platform/memberships/{membership_id}/state",
                    json={"new_state": "active", "reason_code": "PTB23_MEMBERSHIP_RESTORED"},
                    cookies={SESSION_COOKIE_NAME: platform_secret},
                    headers=headers,
                )
                self.assertEqual(membership_on.status_code, 200, membership_on.text)
                with self.app_engine.begin() as connection:
                    self.assertEqual(len(self._bootstrap(connection, digest)), 1)

                with self.admin_engine.connect() as admin:
                    account_events = admin.execute(
                        text(
                            """
                            SELECT count(*) FROM private_identity.account_lifecycle_events
                            WHERE (target_type='ORGANIZATION' AND target_id='1001')
                               OR (target_type='BRANCH' AND target_id='880001')
                            """
                        )
                    ).scalar_one()
                    membership_events = admin.execute(
                        text(
                            """
                            SELECT count(*) FROM private_identity.membership_lifecycle_events
                            WHERE membership_id=:m
                            """
                        ),
                        {"m": membership_id},
                    ).scalar_one()
                    self.assertEqual(account_events, 4)
                    self.assertEqual(membership_events, 2)
                    admin.rollback()
        finally:
            with self.admin_engine.begin() as admin:
                admin.execute(
                    text("DELETE FROM private_auth.request_contexts WHERE session_id=:id"),
                    {"id": session_id},
                )
                admin.execute(text("DELETE FROM identity.sessions WHERE session_id=:id"), {"id": session_id})
                # Membership lifecycle events are append-only and FK-protect
                # their parent records. Keep this random test User/Membership;
                # the disposable schemas are dropped after the suite completes.


    def test_user_organization_and_branch_lifecycle_gate_waits_for_inflight_bootstrap(self) -> None:
        if self.pooler_engine is None:
            self.skipTest("Requires the isolated PgBouncer transaction-pooling endpoint.")

        platform_secret = f"platform-race-cookie-{uuid.uuid4().hex}"
        platform_csrf = f"platform-race-csrf-{uuid.uuid4().hex}"
        self._set_platform_test_cookie(
            "60000000-0000-0000-0000-000000000204",
            platform_secret,
            platform_csrf,
        )

        cases = [
            {
                "kind": "user",
                "organization_id": None,
                "branch_id": None,
                "path": None,
                "payload": {"new_state": "suspended", "reason": "PTB23 concurrent user suspension"},
            },
            {
                "kind": "organization",
                "organization_id": 1002,
                "branch_id": 880003,
                "path": "/api/identity/platform/organizations/1002/state",
                "payload": {"new_status": "suspended", "reason": "PTB23 concurrent organization suspension"},
            },
            {
                "kind": "branch",
                "organization_id": 1001,
                "branch_id": 880001,
                "path": "/api/identity/platform/organizations/1001/branches/880001/state",
                "payload": {"new_status": "suspended", "reason": "PTB23 concurrent branch suspension"},
            },
        ]

        worker_engine = create_engine(
            self.pooler_engine.url,
            poolclass=NullPool,
            connect_args={
                "connect_timeout": 5,
                "application_name": "hudoorak-ptb23-global-lifecycle-worker",
            },
            hide_parameters=True,
        )
        worker_sessions = sessionmaker(
            bind=worker_engine, autoflush=False, expire_on_commit=False
        )
        app = FastAPI()
        app.state.identity_uow_factory = SqlAlchemyCapabilityUnitOfWorkFactory(worker_sessions)
        app.include_router(identity_platform_lifecycle_router)

        created = []
        executor = ThreadPoolExecutor(max_workers=1)
        try:
            for case in cases:
                user_id = new_id()
                session_id = new_id()
                raw_secret = f"ptb23-{case['kind']}-target-{uuid.uuid4().hex}"
                raw_digest = hashlib.sha256(raw_secret.encode("utf-8")).digest()
                membership_id = new_id() if case["organization_id"] is not None else None

                with self.admin_engine.begin() as admin:
                    admin.execute(
                        text("INSERT INTO identity.users(user_id,account_state) VALUES (:u,'active')"),
                        {"u": user_id},
                    )
                    if membership_id is not None:
                        admin.execute(
                            text(
                                """
                                INSERT INTO identity.memberships
                                    (membership_id,user_id,organization_id,scope_type,branch_id,membership_state)
                                VALUES (:m,:u,:org,'branch',:branch,'active')
                                """
                            ),
                            {
                                "m": membership_id,
                                "u": user_id,
                                "org": case["organization_id"],
                                "branch": case["branch_id"],
                            },
                        )
                    admin.execute(
                        text(
                            """
                            INSERT INTO identity.sessions
                                (session_id,user_id,session_secret_digest,csrf_token_digest,
                                 credential_version,selected_context_kind,selected_membership_id,
                                 context_version,session_policy_version,issued_at,last_activity_at,
                                 idle_expires_at,absolute_expires_at,last_reauthenticated_at,
                                 last_secret_rotated_at,secret_version)
                            VALUES
                                (:session_id,:u,:digest,:csrf,1,:context_kind,:membership_id,
                                 1,'ptb23-global-lock-race',clock_timestamp(),clock_timestamp(),
                                 clock_timestamp()+interval '1 hour',clock_timestamp()+interval '8 hours',
                                 clock_timestamp(),clock_timestamp(),1)
                            """
                        ),
                        {
                            "session_id": session_id,
                            "u": user_id,
                            "digest": raw_digest,
                            "csrf": b"r" * 32,
                            "context_kind": "tenant_membership" if membership_id else "none",
                            "membership_id": membership_id,
                        },
                    )
                created.append((user_id, membership_id, session_id))

                path = case["path"] or f"/api/identity/platform/users/{user_id}/state"
                with self.app_engine.connect() as inflight:
                    transaction = inflight.begin()
                    self.assertEqual(len(self._bootstrap(inflight, raw_digest)), 1)

                    def send_lifecycle_request():
                        with TestClient(app, base_url="https://testserver") as client:
                            return client.post(
                                path,
                                json=case["payload"],
                                cookies={SESSION_COOKIE_NAME: platform_secret},
                                headers={"X-CSRF-Token": platform_csrf},
                            )

                    future = executor.submit(send_lifecycle_request)
                    deadline = time.monotonic() + 10
                    observed_wait = False
                    while time.monotonic() < deadline:
                        with self.admin_engine.connect() as admin:
                            observed_wait = admin.execute(
                                text(
                                    """
                                    SELECT EXISTS (
                                        SELECT 1 FROM pg_catalog.pg_stat_activity
                                        WHERE application_name='hudoorak-ptb23-global-lifecycle-worker'
                                          AND usename='hudoorak_app'
                                          AND state='active'
                                          AND wait_event_type='Lock'
                                          AND wait_event='advisory'
                                          AND query ILIKE '%pg_advisory_xact_lock%'
                                    )
                                    """
                                )
                            ).scalar_one()
                            admin.rollback()
                        if observed_wait:
                            break
                        time.sleep(0.05)

                    self.assertTrue(
                        observed_wait,
                        f"{case['kind']} lifecycle command did not wait for the in-flight Bootstrap.",
                    )
                    transaction.commit()
                    response = future.result(timeout=20)
                    self.assertEqual(response.status_code, 200, response.text)

                with self.app_engine.begin() as later:
                    self.assertEqual(
                        self._bootstrap(later, raw_digest),
                        [],
                        f"{case['kind']} transition did not invalidate the waiting capability.",
                    )

                if case["kind"] == "organization":
                    with self.admin_engine.begin() as admin:
                        admin.execute(
                            text("UPDATE tenant.organizations SET status='active' WHERE organization_id=1002")
                        )
                elif case["kind"] == "branch":
                    with self.admin_engine.begin() as admin:
                        admin.execute(
                            text("UPDATE tenant.branches SET status='active' WHERE organization_id=1001 AND id=880001")
                        )
        finally:
            executor.shutdown(wait=True)
            worker_engine.dispose()
            with self.admin_engine.begin() as admin:
                for user_id, membership_id, session_id in created:
                    admin.execute(
                        text("DELETE FROM private_auth.request_contexts WHERE session_id=:id"),
                        {"id": session_id},
                    )
                    admin.execute(text("DELETE FROM identity.sessions WHERE session_id=:id"), {"id": session_id})
                    if membership_id:
                        admin.execute(
                            text("DELETE FROM identity.memberships WHERE membership_id=:id"),
                            {"id": membership_id},
                        )
                    admin.execute(text("DELETE FROM identity.users WHERE user_id=:id"), {"id": user_id})

    def test_real_fastapi_request_path_uses_pg_bouncer_capability_uow(self) -> None:
        if self.pooler_engine is None:
            self.skipTest("Requires the disposable PgBouncer transaction-pooling endpoint.")

        raw_secret = "ptb20-fastapi-organization-cookie"
        csrf_token = "ptb20-csrf-proof"
        digest = hashlib.sha256(raw_secret.encode("utf-8")).digest()
        csrf_digest = hashlib.sha256(csrf_token.encode("utf-8")).digest()
        with self.admin_engine.begin() as admin:
            admin.execute(
                text("UPDATE identity.sessions SET session_secret_digest=:digest, csrf_token_digest=:csrf WHERE session_id=:id"),
                {"digest": digest, "csrf": csrf_digest, "id": "60000000-0000-0000-0000-000000000203"},
            )

        factory = SqlAlchemyCapabilityUnitOfWorkFactory(
            sessionmaker(
                bind=self.pooler_engine,
                autoflush=False,
                expire_on_commit=False,
            )
        )
        app = FastAPI()
        app.state.identity_uow_factory = factory
        app.include_router(identity_session_router)

        with TestClient(app) as client:
            response = client.get(
                "/api/identity/session/context",
                cookies={SESSION_COOKIE_NAME: raw_secret},
            )
            self.assertEqual(response.status_code, 200, response.text)
            payload = response.json()
            self.assertEqual(payload["context_kind"], "tenant_membership")
            self.assertEqual(payload["scope_type"], "organization")
            self.assertEqual(payload["organization_id"], 1001)
            self.assertIsNone(payload["branch_id"])
            self.assertEqual(payload["membership_id"], "60000000-0000-0000-0000-000000000103")

            rotation = client.post(
                "/api/identity/session/rotate",
                cookies={SESSION_COOKIE_NAME: raw_secret},
                headers={"X-CSRF-Token": csrf_token},
            )
            self.assertEqual(rotation.status_code, 200, rotation.text)
            self.assertEqual(rotation.json()["secret_version"], 2)
            new_secret = rotation.cookies.get(SESSION_COOKIE_NAME)
            new_csrf = rotation.cookies.get(CSRF_COOKIE_NAME)
            self.assertTrue(new_secret)
            self.assertTrue(new_csrf)

            refreshed = client.get(
                "/api/identity/session/context",
                cookies={SESSION_COOKIE_NAME: new_secret},
            )
            self.assertEqual(refreshed.status_code, 200, refreshed.text)
            stale = client.get(
                "/api/identity/session/context",
                cookies={SESSION_COOKIE_NAME: raw_secret},
            )
            self.assertEqual(stale.status_code, 401)

            logout = client.post(
                "/api/identity/session/revoke",
                cookies={SESSION_COOKIE_NAME: new_secret},
                headers={"X-CSRF-Token": new_csrf},
            )
            self.assertEqual(logout.status_code, 200, logout.text)
            after_logout = client.get(
                "/api/identity/session/context",
                cookies={SESSION_COOKIE_NAME: new_secret},
            )
            self.assertEqual(after_logout.status_code, 401)

if __name__ == "__main__":
    unittest.main()
