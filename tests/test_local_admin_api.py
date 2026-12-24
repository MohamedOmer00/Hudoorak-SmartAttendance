from __future__ import annotations

import base64
import os
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import Base
from backend.models import (
    Branch,
    GateAttendanceCorrection,
    GateAttendanceEvent,
    GateAttendanceManualEvent,
    GateAttendanceState,
    Organization,
    Student,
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
        tables = [
            Organization.__table__,
            Branch.__table__,
            Student.__table__,
            GateAttendanceEvent.__table__,
            GateAttendanceState.__table__,
            GateAttendanceManualEvent.__table__,
            GateAttendanceCorrection.__table__,
            LocalGateAuditEvent.__table__,
        ]
        Base.metadata.create_all(self.engine, tables=tables)
        self.factory = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False)
        self.app = FastAPI()
        self.app.include_router(local_admin.router)
        self.client = TestClient(self.app)
        self.auth = "Basic " + base64.b64encode(b"local-admin:test-password").decode("ascii")
        self.env = patch.dict(
            os.environ,
            {
                "HUDOORAK_LOCAL_ADMIN_USERNAME": "local-admin",
                "HUDOORAK_LOCAL_ADMIN_PASSWORD": "test-password",
            },
        )
        self.env.start()
        self.session_factory_patch = patch.object(local_admin, "SessionLocal", self.factory)
        self.session_factory_patch.start()

    def tearDown(self) -> None:
        self.session_factory_patch.stop()
        self.env.stop()
        self.client.close()
        self.engine.dispose()

    def headers(self) -> dict[str, str]:
        return {"Authorization": self.auth}

    def test_local_login_requires_configured_credentials(self) -> None:
        response = self.client.get("/api/local-admin/session", headers=self.headers())
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["authenticated"])

    def test_organization_branch_student_cycle_persists_and_lists(self) -> None:
        organization = self.client.post(
            "/api/local-admin/organizations",
            json={"name": "Hudoorak Test University", "code": "TEST-U"},
            headers=self.headers(),
        )
        self.assertEqual(organization.status_code, 201, organization.text)
        organization_id = organization.json()["id"]

        branch = self.client.post(
            "/api/local-admin/branches",
            json={"organization_id": organization_id, "name": "Main Campus", "code": "MAIN"},
            headers=self.headers(),
        )
        self.assertEqual(branch.status_code, 201, branch.text)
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
        self.assertEqual(student.status_code, 201, student.text)
        self.assertEqual(student.json()["student_code"], "ST-1001")

        listed = self.client.get(
            f"/api/local-admin/students?organization_id={organization_id}",
            headers=self.headers(),
        )
        self.assertEqual(listed.status_code, 200)
        self.assertEqual([row["id"] for row in listed.json()], [student.json()["id"]])

        summary = self.client.get("/api/local-admin/summary", headers=self.headers())
        self.assertEqual(summary.json(), {
            "organizations": 1, "branches": 1, "students": 1, "active_students": 1,
        })

    def test_student_cannot_be_attached_to_another_organizations_branch(self) -> None:
        org_a = self.client.post(
            "/api/local-admin/organizations",
            json={"name": "Organization A", "code": "ORGA"},
            headers=self.headers(),
        ).json()["id"]
        org_b = self.client.post(
            "/api/local-admin/organizations",
            json={"name": "Organization B", "code": "ORGB"},
            headers=self.headers(),
        ).json()["id"]
        branch_b = self.client.post(
            "/api/local-admin/branches",
            json={"organization_id": org_b, "name": "Branch B", "code": "BRB"},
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
            json={"name": "Duplicate Test", "code": "DUP"},
            headers=self.headers(),
        ).json()["id"]
        payload = {
            "organization_id": org,
            "student_code": "ST-DUP",
            "full_name": "First Student",
        }
        first = self.client.post("/api/local-admin/students", json=payload, headers=self.headers())
        second = self.client.post("/api/local-admin/students", json=payload, headers=self.headers())
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 409)

    def test_local_manual_event_and_gate_correction_work_with_local_admin(self) -> None:
        organization = self.client.post(
            "/api/local-admin/organizations",
            json={"name": "Local Gate University", "code": "LOCAL-GATE"},
            headers=self.headers(),
        ).json()
        branch = self.client.post(
            "/api/local-admin/branches",
            json={
                "organization_id": organization["id"],
                "name": "Local Branch",
                "code": "LOCAL-BRANCH",
            },
            headers=self.headers(),
        ).json()
        student = self.client.post(
            "/api/local-admin/students",
            json={
                "organization_id": organization["id"],
                "branch_id": branch["id"],
                "student_code": "LOCAL-ST-01",
                "full_name": "Synthetic Local Student",
            },
            headers=self.headers(),
        ).json()

        manual_payload = {
            "organization_id": organization["id"],
            "branch_id": branch["id"],
            "manual_event_id": "local-manual-event-001",
            "student_id": str(student["id"]),
            "event_type": "ENTRY",
            "verification_method": "STUDENT_NUMBER",
            "verified_student_number": "local-st-01",
            "reason": "Student number checked by the local supervisor.",
        }
        first = self.client.post(
            "/api/local-admin/attendance/gate-events:manual",
            json=manual_payload,
            headers=self.headers(),
        )
        replay = self.client.post(
            "/api/local-admin/attendance/gate-events:manual",
            json=manual_payload,
            headers=self.headers(),
        )
        self.assertEqual(first.status_code, 200, first.text)
        self.assertFalse(first.json()["replayed"])
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertTrue(replay.json()["replayed"])

        correction_payload = {
            "organization_id": organization["id"],
            "branch_id": branch["id"],
            "correction_id": "local-correction-001",
            "student_id": str(student["id"]),
            "corrected_state": "OUTSIDE",
            "reason": "The local supervisor confirmed that the entry was recorded in error.",
        }
        correction = self.client.post(
            "/api/local-admin/attendance/gate-state:correct",
            json=correction_payload,
            headers=self.headers(),
        )
        self.assertEqual(correction.status_code, 200, correction.text)
        self.assertEqual(correction.json()["previous_state"], "INSIDE")
        self.assertEqual(correction.json()["corrected_state"], "OUTSIDE")

        with self.factory() as db:
            state = db.get(
                GateAttendanceState,
                (organization["id"], branch["id"], student["id"]),
            )
            self.assertEqual(state.state, "OUTSIDE")
            audit_rows = db.scalars(select(LocalGateAuditEvent)).all()
            self.assertEqual(len(audit_rows), 2)
            self.assertTrue(all(row.actor_type == "LOCAL_ADMIN" for row in audit_rows))
            self.assertTrue(all(row.actor_id == "local-admin:local-admin" for row in audit_rows))

    def test_admin_api_fails_closed_without_credentials(self) -> None:
        with patch.dict(os.environ, {
            "HUDOORAK_LOCAL_ADMIN_USERNAME": "",
            "HUDOORAK_LOCAL_ADMIN_PASSWORD": "",
        }):
            response = self.client.get("/api/local-admin/summary", headers=self.headers())
        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()
