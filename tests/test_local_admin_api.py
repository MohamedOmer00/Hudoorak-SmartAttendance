from __future__ import annotations

import base64
import hashlib
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.models import (
    Branch,
    Organization,
    Student,
    AttendancePoint,
    AttendanceDevice,
)
from backend.models.local_gate_audit_event import LocalGateAuditEvent
from backend.modules import local_admin


class LocalAdminApiTests(unittest.TestCase):

    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        # إنشاء جداول الاختبار بالترتيب الصحيح.
        Organization.__table__.create(self.engine)
        Branch.__table__.create(self.engine)
        Student.__table__.create(self.engine)
        AttendancePoint.__table__.create(self.engine)
        AttendanceDevice.__table__.create(self.engine)
        LocalGateAuditEvent.__table__.create(self.engine)

        self.factory = sessionmaker(
            bind=self.engine,
            autoflush=False,
            expire_on_commit=False,
        )

        self.app = FastAPI()
        self.app.include_router(local_admin.router)

        self.client = TestClient(self.app)

        self.auth = (
            "Basic "
            + base64.b64encode(
                b"local-admin:test-password"
            ).decode("ascii")
        )

        self.env = patch.dict(
            os.environ,
            {
                "HUDOORAK_LOCAL_ADMIN_USERNAME": "local-admin",
                "HUDOORAK_LOCAL_ADMIN_PASSWORD": "test-password",
            },
        )
        self.env.start()

        self.session_factory_patch = patch.object(
            local_admin,
            "SessionLocal",
            self.factory,
        )
        self.session_factory_patch.start()

    def tearDown(self) -> None:
        self.session_factory_patch.stop()
        self.env.stop()
        self.client.close()
        self.engine.dispose()

    def headers(self) -> dict[str, str]:
        return {"Authorization": self.auth}

    def create_organization_and_branch(self):
        organization = self.client.post(
            "/api/local-admin/organizations",
            json={
                "name": "Hudoorak Test University",
                "code": "TEST-U",
            },
            headers=self.headers(),
        )

        self.assertEqual(
            organization.status_code,
            201,
            organization.text,
        )

        organization_id = organization.json()["id"]

        branch = self.client.post(
            "/api/local-admin/branches",
            json={
                "organization_id": organization_id,
                "name": "Main Campus",
                "code": "MAIN",
            },
            headers=self.headers(),
        )

        self.assertEqual(
            branch.status_code,
            201,
            branch.text,
        )

        return organization_id, branch.json()["id"]

    def test_local_login_requires_configured_credentials(self) -> None:
        response = self.client.get(
            "/api/local-admin/session",
            headers=self.headers(),
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["authenticated"])

    def test_organization_branch_student_cycle_persists_and_lists(self) -> None:
        organization = self.client.post(
            "/api/local-admin/organizations",
            json={
                "name": "Hudoorak Test University",
                "code": "TEST-U",
            },
            headers=self.headers(),
        )

        self.assertEqual(organization.status_code, 201)
        organization_id = organization.json()["id"]

        branch = self.client.post(
            "/api/local-admin/branches",
            json={
                "organization_id": organization_id,
                "name": "Main Campus",
                "code": "MAIN",
            },
            headers=self.headers(),
        )

        self.assertEqual(branch.status_code, 201)
        branch_id = branch.json()["id"]

        student = self.client.post(
            "/api/local-admin/students",
            json={
                "organization_id": organization_id,
                "branch_id": branch_id,
                "student_code": "ST-1001",
                "full_name": "Synthetic Student",
            },
            headers=self.headers(),
        )

        self.assertEqual(student.status_code, 201)
        self.assertEqual(
            student.json()["student_code"],
            "ST-1001",
        )

        listed = self.client.get(
            f"/api/local-admin/students?organization_id={organization_id}",
            headers=self.headers(),
        )

        self.assertEqual(listed.status_code, 200)
        self.assertEqual(
            [row["id"] for row in listed.json()],
            [student.json()["id"]],
        )

        summary = self.client.get(
            "/api/local-admin/summary",
            headers=self.headers(),
        )

        self.assertEqual(
            summary.json(),
            {
                "organizations": 1,
                "branches": 1,
                "students": 1,
                "active_students": 1,
            },
        )

    def test_student_cannot_be_attached_to_another_organizations_branch(self) -> None:
        org_a = self.client.post(
            "/api/local-admin/organizations",
            json={
                "name": "Organization A",
                "code": "ORGA",
            },
            headers=self.headers(),
        ).json()["id"]

        org_b = self.client.post(
            "/api/local-admin/organizations",
            json={
                "name": "Organization B",
                "code": "ORGB",
            },
            headers=self.headers(),
        ).json()["id"]

        branch_b = self.client.post(
            "/api/local-admin/branches",
            json={
                "organization_id": org_b,
                "name": "Branch B",
                "code": "BRB",
            },
            headers=self.headers(),
        ).json()["id"]

        response = self.client.post(
            "/api/local-admin/students",
            json={
                "organization_id": org_a,
                "branch_id": branch_b,
                "student_code": "ST-2001",
                "full_name": "Synthetic Student",
            },
            headers=self.headers(),
        )

        self.assertEqual(response.status_code, 422)

    def test_duplicate_student_number_is_conflict(self) -> None:
        org = self.client.post(
            "/api/local-admin/organizations",
            json={
                "name": "Duplicate Test",
                "code": "DUP",
            },
            headers=self.headers(),
        ).json()["id"]

        payload = {
            "organization_id": org,
            "student_code": "ST-DUP",
            "full_name": "First Student",
        }

        first = self.client.post(
            "/api/local-admin/students",
            json=payload,
            headers=self.headers(),
        )

        second = self.client.post(
            "/api/local-admin/students",
            json=payload,
            headers=self.headers(),
        )

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 409)

    def test_admin_api_fails_closed_without_credentials(self) -> None:
        with patch.dict(
            os.environ,
            {
                "HUDOORAK_LOCAL_ADMIN_USERNAME": "",
                "HUDOORAK_LOCAL_ADMIN_PASSWORD": "",
            },
        ):
            response = self.client.get(
                "/api/local-admin/summary",
                headers=self.headers(),
            )

        self.assertEqual(response.status_code, 503)

    def test_attendance_point_creation_and_listing(self) -> None:
        organization_id, branch_id = (
            self.create_organization_and_branch()
        )

        created = self.client.post(
            "/api/local-admin/attendance/points",
            json={
                "organization_id": organization_id,
                "branch_id": branch_id,
                "code": "main-gate",
                "name": "Main Entrance Gate",
            },
            headers=self.headers(),
        )

        self.assertEqual(
            created.status_code,
            201,
            created.text,
        )

        point = created.json()

        self.assertEqual(point["code"], "MAIN-GATE")
        self.assertEqual(point["name"], "Main Entrance Gate")
        self.assertEqual(point["status"], "active")

        listed = self.client.get(
            "/api/local-admin/attendance/points",
            params={
                "organization_id": organization_id,
                "branch_id": branch_id,
            },
            headers=self.headers(),
        )

        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.json()), 1)
        self.assertEqual(
            listed.json()[0]["attendance_point_id"],
            point["attendance_point_id"],
        )

    def test_device_credential_is_hashed_and_not_listed(self) -> None:
        organization_id, branch_id = (
            self.create_organization_and_branch()
        )

        point_response = self.client.post(
            "/api/local-admin/attendance/points",
            json={
                "organization_id": organization_id,
                "branch_id": branch_id,
                "code": "GATE-01",
                "name": "Main Gate",
            },
            headers=self.headers(),
        )

        self.assertEqual(
            point_response.status_code,
            201,
            point_response.text,
        )

        point_id = point_response.json()["attendance_point_id"]

        expires_at = (
            datetime.now(timezone.utc) + timedelta(days=30)
        ).isoformat()

        created = self.client.post(
            "/api/local-admin/attendance/devices",
            json={
                "organization_id": organization_id,
                "branch_id": branch_id,
                "attendance_point_id": point_id,
                "allows_entry": True,
                "allows_exit": True,
                "expires_at": expires_at,
            },
            headers=self.headers(),
        )

        self.assertEqual(
            created.status_code,
            201,
            created.text,
        )

        result = created.json()

        self.assertIn("token", result)
        self.assertTrue(result["token"].startswith("hud_dev_"))
        self.assertEqual(result["credential_version"], 1)

        raw_token = result["token"]
        expected_digest = hashlib.sha256(
            raw_token.encode("ascii")
        ).hexdigest()

        # التحقق من قاعدة البيانات المؤقتة.
        with self.factory() as db:
            device = db.get(
                AttendanceDevice,
                result["device_id"],
            )

            self.assertIsNotNone(device)
            self.assertEqual(
                device.credential_digest,
                expected_digest,
            )
            self.assertNotEqual(
                device.credential_digest,
                raw_token,
            )

            audit_events = db.scalars(
                select(LocalGateAuditEvent)
            ).all()

            self.assertEqual(len(audit_events), 2)

            actions = {
                event.action for event in audit_events
            }

            self.assertIn(
                "attendance.point.created",
                actions,
            )
            self.assertIn(
                "attendance.device.credential_issued",
                actions,
            )

        # التحقق من أن قائمة الأجهزة لا تكشف الرمز السري.
        listed = self.client.get(
            "/api/local-admin/attendance/devices",
            params={
                "organization_id": organization_id,
                "branch_id": branch_id,
            },
            headers=self.headers(),
        )

        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.json()), 1)

        listed_device = listed.json()[0]

        self.assertEqual(
            listed_device["device_id"],
            result["device_id"],
        )

        self.assertNotIn("token", listed_device)
        self.assertNotIn("credential_digest", listed_device)


if __name__ == "__main__":
    unittest.main()