"""PostgreSQL 18 conformance tests for the proposed RoleAssignment model.

All application assertions use a direct hudoorak_app LOGIN. A separate admin
connection creates/drops a disposable rbac_trial schema and synthetic parent
User/Membership rows. This is not a production identity integration test.
"""
from __future__ import annotations

import os
import unittest
import psycopg
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError, IntegrityError


ADMIN_URL = os.getenv("HUDOORAK_RBAC_TEST_ADMIN_DATABASE_URL")
APP_URL = os.getenv("HUDOORAK_RBAC_TEST_APP_DATABASE_URL")
ALLOWED_HOSTS = {"localhost", "127.0.0.1", "::1"}
ALLOWED_DATABASES = {"hudoorak_rbac_test"}
EXPECTED_APP_LOGIN = "hudoorak_app"

FIXTURE_SQL = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "rbac_role_assignment_postgres.sql"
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
        raise RuntimeError("RBAC persistence tests require PostgreSQL.")
    if url.host not in ALLOWED_HOSTS:
        raise RuntimeError("Refusing a non-local PostgreSQL host.")
    if url.database not in ALLOWED_DATABASES:
        raise RuntimeError("Refusing a database outside the RBAC disposable allowlist.")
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

        ddl = FIXTURE_SQL.read_text(encoding="utf-8")
        with cls.admin_engine.begin() as connection:
            connection.exec_driver_sql("DROP SCHEMA IF EXISTS rbac_trial CASCADE")

        # Execute the full script as a single simple-query batch. It contains
        # PL/pgSQL dollar-quoted function bodies and must not be split on
        # semicolons inside those bodies. No SQL parameters are interpolated.
        raw_admin_url = ADMIN_URL.replace("postgresql+psycopg://", "postgresql://", 1)
        with psycopg.connect(raw_admin_url) as admin_connection:
            with admin_connection.cursor() as cursor:
                cursor.execute(ddl)

        cls._seed_catalogue_and_policy()
        cls._assert_direct_application_login()

    @classmethod
    def tearDownClass(cls) -> None:
        if hasattr(cls, "admin_engine"):
            with cls.admin_engine.begin() as connection:
                connection.exec_driver_sql("DROP SCHEMA IF EXISTS rbac_trial CASCADE")
                remaining = connection.execute(
                    text(
                        "SELECT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname='rbac_trial')"
                    )
                ).scalar_one()
                if remaining:
                    raise AssertionError("The disposable rbac_trial schema was not removed.")
            cls.app_engine.dispose()
            cls.admin_engine.dispose()

    @classmethod
    def _seed_catalogue_and_policy(cls) -> None:
        with cls.admin_engine.begin() as connection:
            for user_id in SEED_USERS.values():
                connection.execute(
                    text(
                        "INSERT INTO rbac_trial.users(user_id,account_state) "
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
            ]
            for item in permissions:
                connection.execute(
                    text(
                        """
                        INSERT INTO rbac_trial.permissions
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
                        INSERT INTO rbac_trial.role_templates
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
                        INSERT INTO rbac_trial.role_template_scope_compatibility
                            (role_template_id,membership_scope_type)
                        VALUES (:role_id,:scope)
                        """
                    ),
                    {"role_id": role_id, "scope": scope},
                )

            role_permissions = [
                (ROLE["institution_admin"], PERMISSION["profile"]),
                (ROLE["branch_admin"], PERMISSION["profile"]),
                (ROLE["branch_admin"], PERMISSION["device"]),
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
                        INSERT INTO rbac_trial.role_template_permissions
                            (role_template_id,permission_id)
                        VALUES (:role_id,:permission_id)
                        """
                    ),
                    {"role_id": role_id, "permission_id": permission_id},
                )

            connection.execute(
                text(
                    """
                    UPDATE rbac_trial.permissions
                    SET permission_state='published',published_at=CURRENT_TIMESTAMP
                    """
                )
            )
            connection.execute(
                text(
                    """
                    UPDATE rbac_trial.role_templates
                    SET template_state='published',published_at=CURRENT_TIMESTAMP
                    """
                )
            )

            connection.execute(
                text(
                    """
                    INSERT INTO rbac_trial.role_policy_versions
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
                        INSERT INTO rbac_trial.role_combinations
                            (combination_id,policy_version_id,combination_key,membership_scope_type,combination_state)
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
                            INSERT INTO rbac_trial.role_combination_members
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
                        INSERT INTO rbac_trial.role_combination_approvals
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
                        INSERT INTO rbac_trial.role_combination_approvals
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
                        INSERT INTO rbac_trial.role_combination_approvals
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
                        INSERT INTO rbac_trial.role_combination_approvals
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
                        UPDATE rbac_trial.role_combinations
                        SET combination_state='published',published_at=CURRENT_TIMESTAMP
                        WHERE combination_id=:id
                        """
                    ),
                    {"id": combination_id},
                )

            connection.execute(
                text(
                    """
                    INSERT INTO rbac_trial.role_incompatibilities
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
                    UPDATE rbac_trial.role_policy_versions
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
                           has_schema_privilege(current_user,'rbac_trial','USAGE') AS schema_usage,
                           has_schema_privilege(current_user,'rbac_trial','CREATE') AS schema_create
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
        self.branch_id = uuid.uuid4().int % 10000000 + 300000
        self.actor_id = SEED_USERS["grantor"]
        self.extra_membership_ids = []
        with self.admin_engine.begin() as connection:
            connection.execute(
                text("INSERT INTO rbac_trial.users(user_id,account_state) VALUES (:u,'active')"),
                {"u": self.user_id},
            )
            connection.execute(
                text(
                    """
                    INSERT INTO rbac_trial.memberships
                        (membership_id,user_id,organization_id,branch_id,
                         membership_scope_type,membership_state)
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

    def _prelock_membership(self, connection, user_id: str, membership_id: str) -> None:
        connection.execute(
            text("SELECT user_id FROM rbac_trial.users WHERE user_id=:u FOR UPDATE"),
            {"u": user_id},
        ).scalar_one()
        connection.execute(
            text(
                """
                SELECT membership_id FROM rbac_trial.memberships
                WHERE membership_id=:m AND user_id=:u
                FOR UPDATE
                """
            ),
            {"m": membership_id, "u": user_id},
        ).scalar_one()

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
                INSERT INTO rbac_trial.role_assignments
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
                UPDATE rbac_trial.role_assignments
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
        branch_id = uuid.uuid4().int % 10000000 + 400000
        with self.admin_engine.begin() as connection:
            connection.execute(
                text(
                    """
                    INSERT INTO rbac_trial.memberships
                        (membership_id,user_id,organization_id,branch_id,
                         membership_scope_type,membership_state)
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
            self.assertEqual(connection.execute(text("SELECT current_database()")).scalar_one(),"hudoorak_rbac_test")
            connection.rollback()

    def test_one_approved_role_assignment_activates(self) -> None:
        with self.app_engine.begin() as connection:
            assignment_id=self._request_and_activate(connection,ROLE["doctor"])
        with self.app_engine.connect() as connection:
            row=connection.execute(
                text("SELECT assignment_state FROM rbac_trial.role_assignments WHERE assignment_id=:a"),
                {"a":assignment_id},
            ).scalar_one()
            self.assertEqual(row,"active")
            connection.rollback()

    def test_exact_doctor_supervisor_combination_activates_only_for_approved_organization(self) -> None:
        with self.app_engine.begin() as connection:
            doctor_id=self._request_and_activate(connection,ROLE["doctor"])
            supervisor_id=self._request_and_activate(connection,ROLE["supervisor"])
        with self.app_engine.connect() as connection:
            rows=connection.execute(
                text(
                    """
                    SELECT assignment_state,count(*) OVER()
                    FROM rbac_trial.role_assignments
                    WHERE membership_id=:m
                    ORDER BY assignment_id
                    """
                ),
                {"m":self.membership_id},
            ).all()
            self.assertEqual(len(rows),2)
            self.assertTrue(all(row[0]=="active" for row in rows))
            self.assertEqual({doctor_id,supervisor_id},{str(r[0]) for r in connection.execute(
                text("SELECT assignment_id FROM rbac_trial.role_assignments WHERE membership_id=:m"),
                {"m":self.membership_id},
            ).all()})
            connection.rollback()

    def test_combination_without_organization_approval_is_denied(self) -> None:
        with self.admin_engine.begin() as connection:
            connection.execute(
                text(
                    """
                    UPDATE rbac_trial.memberships
                    SET organization_id=1002
                    WHERE membership_id=:m
                    """
                ),
                {"m":self.membership_id},
            )
        with self.app_engine.begin() as connection:
            self._request_and_activate(connection,ROLE["doctor"])
        with self.assertRaises(IntegrityError):
            with self.app_engine.begin() as connection:
                self._request_and_activate(connection,ROLE["supervisor"])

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
                        INSERT INTO rbac_trial.role_assignments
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
                        INSERT INTO rbac_trial.role_assignments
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
                text("INSERT INTO rbac_trial.users(user_id,account_state) VALUES (:u,'active')"),
                {"u":other_user},
            )
        with self.assertRaises(IntegrityError):
            with self.app_engine.begin() as connection:
                self._prelock_membership(connection,self.user_id,self.membership_id)
                connection.execute(
                    text(
                        """
                        INSERT INTO rbac_trial.role_assignments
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
            connection.execute(text("DELETE FROM rbac_trial.users WHERE user_id=:u"),{"u":other_user})

    def test_role_template_membership_scope_compatibility_is_enforced(self) -> None:
        membership_id=new_id()
        with self.admin_engine.begin() as connection:
            connection.execute(
                text(
                    """
                    INSERT INTO rbac_trial.memberships
                        (membership_id,user_id,organization_id,branch_id,
                         membership_scope_type,membership_state)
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
                        INSERT INTO rbac_trial.role_assignments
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
                    INSERT INTO rbac_trial.role_assignments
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
                    UPDATE rbac_trial.role_assignments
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
                    UPDATE rbac_trial.role_assignments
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
                    UPDATE rbac_trial.role_assignments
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
                    UPDATE rbac_trial.role_assignments
                    SET assignment_state='revoked',
                        last_changed_by_user_id=:actor,reason_code='REVOKED'
                    WHERE assignment_id=:a
                    """
                ),
                {"a":assignment_id,"actor":SEED_USERS["grantor"]},
            )
        with self.assertRaises(IntegrityError):
            with self.app_engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        UPDATE rbac_trial.role_assignments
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
            self._prelock_membership(connection,self.user_id,self.membership_id)
            connection.execute(
                text(
                    """
                    UPDATE rbac_trial.memberships
                    SET membership_state='suspended',
                        last_changed_by_user_id=:actor,last_reason_code='MEMBERSHIP_SUSPENDED'
                    WHERE membership_id=:m
                    """
                ),
                {"actor":SEED_USERS["grantor"],"m":self.membership_id},
            )
        with self.app_engine.connect() as connection:
            state=connection.execute(
                text("SELECT assignment_state FROM rbac_trial.role_assignments WHERE membership_id=:m"),
                {"m":self.membership_id},
            ).scalar_one()
            self.assertEqual(state,"suspended")
            connection.rollback()
        with self.app_engine.begin() as connection:
            self._prelock_membership(connection,self.user_id,self.membership_id)
            connection.execute(
                text(
                    """
                    UPDATE rbac_trial.memberships
                    SET membership_state='active',
                        last_changed_by_user_id=:actor,last_reason_code='MEMBERSHIP_REACTIVATED'
                    WHERE membership_id=:m
                    """
                ),
                {"actor":SEED_USERS["grantor"],"m":self.membership_id},
            )
        with self.app_engine.connect() as connection:
            state=connection.execute(
                text("SELECT assignment_state FROM rbac_trial.role_assignments WHERE membership_id=:m"),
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
                    INSERT INTO rbac_trial.role_assignments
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
            self._prelock_membership(connection,self.user_id,self.membership_id)
            connection.execute(
                text(
                    """
                    UPDATE rbac_trial.memberships
                    SET membership_state='ended',
                        last_changed_by_user_id=:actor,last_reason_code='MEMBERSHIP_ENDED'
                    WHERE membership_id=:m
                    """
                ),
                {"actor":SEED_USERS["grantor"],"m":self.membership_id},
            )
        with self.app_engine.connect() as connection:
            states=connection.execute(
                text(
                    "SELECT assignment_state FROM rbac_trial.role_assignments WHERE membership_id=:m"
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
                connection.execute(text("SELECT set_config('rbac_trial.fail_assignment_event','on',true)"))
                connection.execute(
                    text(
                        """
                        UPDATE rbac_trial.role_assignments
                        SET assignment_state='suspended',
                            last_changed_by_user_id=:actor,reason_code='FAIL_AUDIT'
                        WHERE assignment_id=:a
                        """
                    ),
                    {"actor":SEED_USERS["grantor"],"a":assignment_id},
                )
        with self.app_engine.connect() as connection:
            state=connection.execute(
                text("SELECT assignment_state FROM rbac_trial.role_assignments WHERE assignment_id=:a"),
                {"a":assignment_id},
            ).scalar_one()
            self.assertEqual(state,"active")
            connection.rollback()

    def test_role_assignment_event_journal_preserves_state_provenance(self) -> None:
        with self.app_engine.begin() as connection:
            assignment_id=self._request_and_activate(connection,ROLE["doctor"])
        with self.app_engine.connect() as connection:
            events=connection.execute(
                text(
                    """
                    SELECT from_state,to_state,actor_user_id,reason_code
                    FROM rbac_trial.role_assignment_events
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
                    INSERT INTO rbac_trial.role_assignments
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
                    UPDATE rbac_trial.role_assignments
                    SET assignment_state='active',approved_by_user_id=:approver,
                        last_changed_by_user_id=:approver,reason_code='APPROVED'
                    WHERE assignment_id=:a
                    """
                ),
                {"approver":SEED_USERS["approver"],"a":other_assignment},
            )
        with self.app_engine.connect() as connection:
            first=connection.execute(
                text(
                    """
                    SELECT p.permission_key,count(DISTINCT ra.assignment_id) AS source_count
                    FROM rbac_trial.role_assignments ra
                    JOIN rbac_trial.role_template_permissions rp USING (role_template_id)
                    JOIN rbac_trial.permissions p USING (permission_id)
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
                    text("SELECT assignment_id FROM rbac_trial.role_assignments WHERE membership_id=:m"),
                    {"m":self.membership_id},
                ).all()
            })
            second=connection.execute(
                text(
                    """
                    SELECT p.permission_key
                    FROM rbac_trial.role_assignments ra
                    JOIN rbac_trial.role_template_permissions rp USING (role_template_id)
                    JOIN rbac_trial.permissions p USING (permission_id)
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
                        UPDATE rbac_trial.role_templates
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
                        UPDATE rbac_trial.role_policy_versions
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
                        UPDATE rbac_trial.permissions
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
                        DELETE FROM rbac_trial.role_template_permissions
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
                        INSERT INTO rbac_trial.role_combinations
                            (combination_id,policy_version_id,combination_key,
                             membership_scope_type,combination_state)
                        VALUES (:id,:p,'APP_CREATED','branch','draft')
                        """
                    ),
                    {"id":new_id(),"p":POLICY_VERSION},
                )

    def test_direct_app_cannot_create_objects_in_prototype_schema(self) -> None:
        with self.assertRaises(DBAPIError):
            with self.app_engine.begin() as connection:
                connection.exec_driver_sql(
                    "CREATE TABLE rbac_trial.app_created_table (id INTEGER PRIMARY KEY)"
                )

    def test_published_combination_members_and_approvals_are_immutable(self) -> None:
        with self.assertRaises(DBAPIError):
            with self.admin_engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        UPDATE rbac_trial.role_combination_members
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
                        UPDATE rbac_trial.role_combination_approvals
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
                        INSERT INTO rbac_trial.role_policy_versions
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
                        UPDATE rbac_trial.role_policy_versions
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
                    FROM rbac_trial.role_assignment_events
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
                        UPDATE rbac_trial.role_assignment_events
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
                        "DELETE FROM rbac_trial.role_assignment_events WHERE event_id=:event"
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
                    INSERT INTO rbac_trial.role_assignments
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
                    UPDATE rbac_trial.role_assignments
                    SET assignment_state='expired',
                        last_changed_by_user_id=:actor,reason_code='EXPIRED'
                    WHERE assignment_id=:a
                    """
                ),
                {"a": assignment_id, "actor": SEED_USERS["grantor"]},
            )

        with self.assertRaises(IntegrityError):
            with self.app_engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        UPDATE rbac_trial.role_assignments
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
            active=connection.execute(
                text(
                    """
                    SELECT role_template_id
                    FROM rbac_trial.role_assignments
                    WHERE membership_id=:m AND assignment_state='active'
                    """
                ),
                {"m":self.membership_id},
            ).scalars().all()
            self.assertEqual(len(active),1)
            self.assertIn(str(active[0]),[ROLE["doctor"],ROLE["branch_admin"]])
            connection.rollback()


if __name__ == "__main__":
    unittest.main()
