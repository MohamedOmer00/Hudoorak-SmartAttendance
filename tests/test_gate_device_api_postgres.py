"""PostgreSQL integration tests for device credentials, gate API and offline sync."""
from __future__ import annotations

import hashlib
import os
import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import sessionmaker

from backend.models import (
    AttendanceDevice, AttendancePoint, Branch, GateAttendanceCorrection,
    GateAttendanceManualEvent, Organization, RetentionHold, Student,
)
from backend.models.audit_event import AuditEvent
from backend.models.gate_attendance import GateAttendanceEvent, GateAttendanceState
from backend.modules.attendance.api import (
    AttendanceAdminPrincipal,
    admin_router,
    get_gate_event_service,
    router,
)
from backend.modules.attendance.application.device_provisioning import (
    DeviceProvisioningError,
    create_attendance_point,
    issue_device_credential,
    revoke_device,
    rotate_device_credential,
)
from backend.modules.attendance.application.fakes import (
    FakeAttendanceDatabase, FakeDeviceAuthenticator,
)
from backend.modules.attendance.application.ports import DevicePrincipal
from backend.modules.attendance.application.record_gate_event import (
    RecordGateEventService,
)
from backend.modules.attendance.domain.errors import DeviceAuthenticationError
from backend.modules.attendance.domain.gate_event import GateEventType
from backend.modules.attendance.infrastructure.device_authentication import (
    SqlAlchemyDeviceAuthenticator,
)
from backend.modules.attendance.infrastructure.sqlalchemy_uow import (
    SqlAlchemyGateAttendanceUnitOfWorkFactory,
)


DATABASE_URL = os.getenv("HUDOORAK_TEST_DATABASE_URL")


@unittest.skipUnless(DATABASE_URL, "requires disposable PostgreSQL test database")
class GateDeviceAndApiPostgreSQLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_engine(
            DATABASE_URL, pool_pre_ping=True, pool_size=8, max_overflow=2
        )
        cls.SessionFactory = sessionmaker(
            bind=cls.engine, autoflush=False, expire_on_commit=False
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.engine.dispose()

    def setUp(self) -> None:
        self.suffix = uuid4().hex[:10]
        with self.SessionFactory.begin() as session:
            organization = Organization(
                name=f"Device Test Org {self.suffix}",
                code=f"DO-{self.suffix}",
                status="active",
            )
            session.add(organization)
            session.flush()
            branch = Branch(
                organization_id=organization.id,
                name=f"Device Test Branch {self.suffix}",
                code=f"DB-{self.suffix}",
                status="active",
            )
            session.add(branch)
            session.flush()
            student = Student(
                organization_id=organization.id,
                branch_id=branch.id,
                student_code=f"DS-{self.suffix}",
                full_name="Gate API Test Student",
                status="active",
            )
            session.add(student)
            session.flush()
            self.organization_id = organization.id
            self.branch_id = branch.id
            self.student_id = student.id

            point = create_attendance_point(
                session,
                organization_id=self.organization_id,
                branch_id=self.branch_id,
                code=f"MAIN-{self.suffix}",
                name="Main Gate",
                actor_id="integration-admin",
            )
            self.attendance_point_id = point.attendance_point_id
            issued = issue_device_credential(
                session,
                organization_id=self.organization_id,
                branch_id=self.branch_id,
                attendance_point_id=self.attendance_point_id,
                actor_id="integration-admin",
                expires_at=datetime.now(timezone.utc) + timedelta(days=30),
            )
            self.device_id = issued.device_id
            self.device_token = issued.token

        self.authenticator = SqlAlchemyDeviceAuthenticator(self.SessionFactory)
        fake_db = FakeAttendanceDatabase()
        fake_db.add_device(
            DevicePrincipal(
                device_id=self.device_id,
                organization_id=str(self.organization_id),
                branch_id=str(self.branch_id),
                attendance_point_id=self.attendance_point_id,
                allowed_event_types=frozenset(
                    {GateEventType.ENTRY, GateEventType.EXIT}
                ),
            ),
            proof="unused-test-fake",
        )
        self.service = RecordGateEventService(
            self.authenticator,
            SqlAlchemyGateAttendanceUnitOfWorkFactory(self.SessionFactory),
            _FixedClock(datetime.now(timezone.utc)),
        )
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.include_router(admin_router)
        self.app.dependency_overrides[get_gate_event_service] = lambda: self.service
        # Admin routes require explicit organization/branch context headers.
        # Keep these defaults on the integration client so tests exercise the
        # authorization resolver instead of failing early with FastAPI 422.
        self.client = TestClient(
            self.app,
            headers={
                "X-Organization-ID": str(self.organization_id),
                "X-Branch-ID": str(self.branch_id),
            },
        )

    def tearDown(self) -> None:
        with self.engine.begin() as connection:
            connection.execute(
                delete(AuditEvent).where(
                    AuditEvent.organization_id == self.organization_id
                )
            )
            connection.execute(
                delete(AttendanceDevice).where(
                    AttendanceDevice.organization_id == self.organization_id
                )
            )
            connection.execute(
                delete(AttendancePoint).where(
                    AttendancePoint.organization_id == self.organization_id
                )
            )
            connection.execute(
                delete(RetentionHold).where(
                    RetentionHold.organization_id == self.organization_id
                )
            )
            connection.execute(
                delete(GateAttendanceCorrection).where(
                    GateAttendanceCorrection.organization_id == self.organization_id
                )
            )
            connection.execute(
                delete(GateAttendanceManualEvent).where(
                    GateAttendanceManualEvent.organization_id == self.organization_id
                )
            )
            connection.execute(
                delete(GateAttendanceState).where(
                    GateAttendanceState.organization_id == self.organization_id
                )
            )
            connection.execute(
                delete(GateAttendanceEvent).where(
                    GateAttendanceEvent.organization_id == self.organization_id
                )
            )
            connection.execute(delete(Student).where(Student.id == self.student_id))
            # Clean up every branch created for this test institution, including
            # the extra branch used by the cross-branch provisioning rejection test.
            connection.execute(
                delete(Branch).where(Branch.organization_id == self.organization_id)
            )
            connection.execute(
                delete(Organization).where(Organization.id == self.organization_id)
            )

    def auth_headers(self, token: str | None = None, device_id: str | None = None):
        return {
            "X-Device-ID": device_id or self.device_id,
            "Authorization": f"Bearer {token or self.device_token}",
        }

    def payload(self, *, event_id: str | None = None, event_type: str = "ENTRY", sequence: int = 1):
        return {
            "event_id": event_id or str(uuid4()),
            "student_id": str(self.student_id),
            "event_type": event_type,
            "device_sequence": sequence,
            "occurred_at": datetime.now(timezone.utc).isoformat(),
        }

    def test_token_is_not_stored_and_database_authentication_returns_approved_scope(self):
        with self.SessionFactory() as session:
            row = session.get(AttendanceDevice, self.device_id)
            self.assertNotEqual(row.credential_digest, self.device_token)
            self.assertEqual(
                row.credential_digest,
                hashlib.sha256(self.device_token.encode("ascii")).hexdigest(),
            )

        principal = self.authenticator.authenticate(
            _auth_request(self.device_id, self.device_token)
        )
        self.assertEqual(principal.organization_id, str(self.organization_id))
        self.assertEqual(principal.branch_id, str(self.branch_id))
        self.assertEqual(principal.attendance_point_id, self.attendance_point_id)
        self.assertEqual(
            principal.allowed_event_types,
            frozenset({GateEventType.ENTRY, GateEventType.EXIT}),
        )

    def test_invalid_device_token_is_rejected(self):
        with self.assertRaises(DeviceAuthenticationError):
            self.authenticator.authenticate(
                _auth_request(self.device_id, "hud_dev_invalid-token")
            )

    def test_rotation_invalidates_old_token_and_accepts_new_token(self):
        with self.SessionFactory.begin() as session:
            rotated = rotate_device_credential(
                session,
                device_id=self.device_id,
                organization_id=self.organization_id,
                branch_id=self.branch_id,
                actor_id="integration-admin",
                expires_at=datetime.now(timezone.utc) + timedelta(days=30),
            )

        with self.assertRaises(DeviceAuthenticationError):
            self.authenticator.authenticate(
                _auth_request(self.device_id, self.device_token)
            )
        principal = self.authenticator.authenticate(
            _auth_request(self.device_id, rotated.token)
        )
        self.assertEqual(principal.device_id, self.device_id)
        self.assertEqual(rotated.credential_version, 2)

    def test_revocation_immediately_disables_device(self):
        with self.SessionFactory.begin() as session:
            revoke_device(
                session,
                device_id=self.device_id,
                organization_id=self.organization_id,
                branch_id=self.branch_id,
                actor_id="integration-admin",
            )
        with self.assertRaises(DeviceAuthenticationError):
            self.authenticator.authenticate(
                _auth_request(self.device_id, self.device_token)
            )

    def test_device_cannot_be_provisioned_against_another_branch_point(self):
        with self.SessionFactory.begin() as session:
            other_branch = Branch(
                organization_id=self.organization_id,
                name=f"Other Branch {self.suffix}",
                code=f"OB-{self.suffix}",
                status="active",
            )
            session.add(other_branch)
            session.flush()
            with self.assertRaises(DeviceProvisioningError):
                issue_device_credential(
                    session,
                    organization_id=self.organization_id,
                    branch_id=other_branch.id,
                    attendance_point_id=self.attendance_point_id,
                    actor_id="integration-admin",
                    expires_at=datetime.now(timezone.utc) + timedelta(days=30),
                )

    def test_single_gate_event_api_requires_registered_device_and_replays_safely(self):
        body = self.payload()
        headers = self.auth_headers()
        first = self.client.post("/api/v1/attendance/gate-events", json=body, headers=headers)
        second = self.client.post("/api/v1/attendance/gate-events", json=body, headers=headers)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(second.status_code, 200, second.text)
        self.assertFalse(first.json()["replayed"])
        self.assertTrue(second.json()["replayed"])

    def test_single_gate_event_api_rejects_missing_or_invalid_credentials(self):
        body = self.payload()
        missing = self.client.post("/api/v1/attendance/gate-events", json=body)
        invalid = self.client.post(
            "/api/v1/attendance/gate-events",
            json=body,
            headers=self.auth_headers("not-a-real-token"),
        )
        self.assertEqual(missing.status_code, 401)
        self.assertEqual(invalid.status_code, 401)

    def test_offline_sync_processes_events_and_retries_as_replays(self):
        entry_id, exit_id = str(uuid4()), str(uuid4())
        occurred = datetime.now(timezone.utc).isoformat()
        events = [
            {
                "event_id": entry_id, "student_id": str(self.student_id),
                "event_type": "ENTRY", "device_sequence": 41, "occurred_at": occurred,
            },
            {
                "event_id": exit_id, "student_id": str(self.student_id),
                "event_type": "EXIT", "device_sequence": 42, "occurred_at": occurred,
            },
        ]
        first = self.client.post(
            "/api/v1/attendance/gate-events:sync",
            json={"events": events},
            headers=self.auth_headers(),
        )
        retry = self.client.post(
            "/api/v1/attendance/gate-events:sync",
            json={"events": events},
            headers=self.auth_headers(),
        )
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual((first.json()["accepted"], first.json()["rejected"]), (2, 0))
        self.assertEqual((retry.json()["replayed"], retry.json()["rejected"]), (2, 0))

    def test_offline_sync_reports_partial_conflict_without_reverting_successful_items(self):
        now = datetime.now(timezone.utc).isoformat()
        events = [
            {
                "event_id": str(uuid4()), "student_id": str(self.student_id),
                "event_type": "ENTRY", "device_sequence": 51, "occurred_at": now,
            },
            {
                "event_id": str(uuid4()), "student_id": str(self.student_id),
                "event_type": "ENTRY", "device_sequence": 52, "occurred_at": now,
            },
        ]
        response = self.client.post(
            "/api/v1/attendance/gate-events:sync",
            json={"events": events},
            headers=self.auth_headers(),
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["accepted"], 1)
        self.assertEqual(response.json()["rejected"], 1)
        self.assertEqual(response.json()["items"][1]["http_status"], 409)

    def test_device_administration_routes_fail_closed_without_identity_provider(self):
        response = self.client.post(
            "/api/v1/admin/attendance/points",
            json={"code": "UNAUTHORIZED", "name": "Must not be created"},
        )
        self.assertEqual(response.status_code, 503)

    def test_admin_api_creates_point_issues_rotates_and_revokes_device(self):
        self.app.state.attendance_admin_authorizer = lambda request: AttendanceAdminPrincipal(
            user_id="integration-admin",
            organization_id=self.organization_id,
            branch_id=self.branch_id,
            permissions=frozenset({
                "attendance.points.manage",
                "attendance.devices.manage",
            }),
        )
        point_response = self.client.post(
            "/api/v1/admin/attendance/points",
            json={"code": f"API-{self.suffix}", "name": "API Side Gate"},
        )
        self.assertEqual(point_response.status_code, 200, point_response.text)
        point_id = point_response.json()["attendance_point_id"]

        issue_response = self.client.post(
            "/api/v1/admin/attendance/devices",
            json={
                "attendance_point_id": point_id,
                "allows_entry": True,
                "allows_exit": False,
                "expires_at": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat(),
            },
        )
        self.assertEqual(issue_response.status_code, 200, issue_response.text)
        issued = issue_response.json()
        self.assertTrue(issued["token"].startswith("hud_dev_"))
        principal = self.authenticator.authenticate(
            _auth_request(issued["device_id"], issued["token"])
        )
        self.assertEqual(principal.allowed_event_types, frozenset({GateEventType.ENTRY}))

        rotated_response = self.client.post(
            f"/api/v1/admin/attendance/devices/{issued['device_id']}:rotate",
            json={
                "expires_at": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
            },
        )
        self.assertEqual(rotated_response.status_code, 200, rotated_response.text)
        rotated = rotated_response.json()
        with self.assertRaises(DeviceAuthenticationError):
            self.authenticator.authenticate(_auth_request(issued["device_id"], issued["token"]))
        self.authenticator.authenticate(_auth_request(issued["device_id"], rotated["token"]))

        revoked_response = self.client.post(
            f"/api/v1/admin/attendance/devices/{issued['device_id']}:revoke"
        )
        self.assertEqual(revoked_response.status_code, 200, revoked_response.text)
        with self.assertRaises(DeviceAuthenticationError):
            self.authenticator.authenticate(_auth_request(issued["device_id"], rotated["token"]))

    def test_manual_gate_route_records_verified_staff_event_and_replays(self):
        self.app.state.attendance_admin_authorizer = lambda request: AttendanceAdminPrincipal(
            user_id="manual-supervisor-01",
            organization_id=self.organization_id,
            branch_id=self.branch_id,
            permissions=frozenset({"attendance.gate.manual"}),
        )
        event_id = str(uuid4())
        body = {
            "manual_event_id": event_id,
            "student_id": str(self.student_id),
            "event_type": "ENTRY",
            "verification_method": "UNIVERSITY_CARD",
            "reason": "Face verification unavailable; student card matched.",
        }
        first = self.client.post(
            "/api/v1/admin/attendance/gate-events:manual",
            json=body,
        )
        replay = self.client.post(
            "/api/v1/admin/attendance/gate-events:manual",
            json=body,
        )
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertFalse(first.json()["replayed"])
        self.assertTrue(replay.json()["replayed"])
        with self.SessionFactory() as session:
            rows = session.scalars(
                select(GateAttendanceManualEvent).where(
                    GateAttendanceManualEvent.organization_id == self.organization_id
                )
            ).all()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0].actor_id, "manual-supervisor-01")
            self.assertEqual(rows[0].verification_method, "UNIVERSITY_CARD")
            self.assertEqual(rows[0].reason, body["reason"])

    def test_manual_gate_route_requires_reason_and_scoped_student(self):
        self.app.state.attendance_admin_authorizer = lambda request: AttendanceAdminPrincipal(
            user_id="manual-supervisor-01",
            organization_id=self.organization_id,
            branch_id=self.branch_id,
            permissions=frozenset({"attendance.gate.manual"}),
        )
        missing_reason = self.client.post(
            "/api/v1/admin/attendance/gate-events:manual",
            json={
                "manual_event_id": str(uuid4()),
                "student_id": str(self.student_id),
                "event_type": "ENTRY",
                "verification_method": "STUDENT_NUMBER",
            },
        )
        unknown_student = self.client.post(
            "/api/v1/admin/attendance/gate-events:manual",
            json={
                "manual_event_id": str(uuid4()),
                "student_id": "99999999",
                "event_type": "ENTRY",
                "verification_method": "STUDENT_NUMBER",
                "verified_student_number": f"DS-{self.suffix}",
                "reason": "Student number verified against active roster.",
            },
        )
        self.assertEqual(missing_reason.status_code, 422)
        self.assertEqual(unknown_student.status_code, 404)

    def test_manual_student_number_verification_matches_student_code(self):
        self.app.state.attendance_admin_authorizer = lambda request: AttendanceAdminPrincipal(
            user_id="manual-supervisor-01",
            organization_id=self.organization_id,
            branch_id=self.branch_id,
            permissions=frozenset({"attendance.gate.manual"}),
        )
        missing_number = self.client.post(
            "/api/v1/admin/attendance/gate-events:manual",
            json={
                "manual_event_id": str(uuid4()),
                "student_id": str(self.student_id),
                "event_type": "ENTRY",
                "verification_method": "STUDENT_NUMBER",
                "reason": "Student number must be supplied and matched.",
            },
        )
        mismatched_number = self.client.post(
            "/api/v1/admin/attendance/gate-events:manual",
            json={
                "manual_event_id": str(uuid4()),
                "student_id": str(self.student_id),
                "event_type": "ENTRY",
                "verification_method": "STUDENT_NUMBER",
                "verified_student_number": "WRONG-STUDENT-CODE",
                "reason": "Student number supplied does not belong to this record.",
            },
        )
        valid_number = self.client.post(
            "/api/v1/admin/attendance/gate-events:manual",
            json={
                "manual_event_id": str(uuid4()),
                "student_id": str(self.student_id),
                "event_type": "ENTRY",
                "verification_method": "STUDENT_NUMBER",
                "verified_student_number": f"DS-{self.suffix}",
                "reason": "Student number matched the institutional student record.",
            },
        )
        self.assertEqual(missing_number.status_code, 422)
        self.assertEqual(mismatched_number.status_code, 404)
        self.assertEqual(valid_number.status_code, 200, valid_number.text)

    def test_manual_gate_route_checks_state_and_audits_both_directions(self):
        self.app.state.attendance_admin_authorizer = lambda request: AttendanceAdminPrincipal(
            user_id="manual-supervisor-01",
            organization_id=self.organization_id,
            branch_id=self.branch_id,
            permissions=frozenset({"attendance.gate.manual"}),
        )
        now = str(uuid4())
        entry = self.client.post(
            "/api/v1/admin/attendance/gate-events:manual",
            json={
                "manual_event_id": now,
                "student_id": str(self.student_id),
                "event_type": "ENTRY",
                "verification_method": "STUDENT_NUMBER",
                "verified_student_number": f"DS-{self.suffix}",
                "reason": "Student number matched the official student register.",
            },
        )
        duplicate_entry = self.client.post(
            "/api/v1/admin/attendance/gate-events:manual",
            json={
                "manual_event_id": str(uuid4()),
                "student_id": str(self.student_id),
                "event_type": "ENTRY",
                "verification_method": "STUDENT_NUMBER",
                "verified_student_number": f"DS-{self.suffix}",
                "reason": "Second entry should not be accepted.",
            },
        )
        exit_event = self.client.post(
            "/api/v1/admin/attendance/gate-events:manual",
            json={
                "manual_event_id": str(uuid4()),
                "student_id": str(self.student_id),
                "event_type": "EXIT",
                "verification_method": "UNIVERSITY_CARD",
                "reason": "Student card rechecked at the exit point.",
            },
        )
        self.assertEqual(entry.status_code, 200, entry.text)
        self.assertEqual(duplicate_entry.status_code, 409)
        self.assertEqual(exit_event.status_code, 200, exit_event.text)
        with self.SessionFactory() as session:
            state = session.get(
                GateAttendanceState,
                (self.organization_id, self.branch_id, self.student_id),
            )
            count = len(session.scalars(
                select(GateAttendanceManualEvent).where(
                    GateAttendanceManualEvent.organization_id == self.organization_id
                )
            ).all())
            audit_count = len(session.scalars(
                select(AuditEvent).where(
                    AuditEvent.organization_id == self.organization_id,
                    AuditEvent.action == "attendance.gate_event.manual_recorded",
                )
            ).all())
            self.assertEqual(state.state, "OUTSIDE")
            self.assertIsNone(state.last_event_id)
            self.assertEqual(count, 2)
            self.assertEqual(audit_count, 2)

    def test_gate_state_correction_is_append_only_audited_and_idempotent(self):
        self.app.state.attendance_admin_authorizer = lambda request: AttendanceAdminPrincipal(
            user_id="attendance-corrector",
            organization_id=self.organization_id,
            branch_id=self.branch_id,
            permissions=frozenset({
                "attendance.gate.manual",
                "attendance.gate.correct",
            }),
        )
        manual = self.client.post(
            "/api/v1/admin/attendance/gate-events:manual",
            json={
                "manual_event_id": str(uuid4()),
                "student_id": str(self.student_id),
                "event_type": "ENTRY",
                "verification_method": "UNIVERSITY_CARD",
                "reason": "Student card matched; recording manual gate entry.",
            },
        )
        self.assertEqual(manual.status_code, 200, manual.text)

        correction = {
            "correction_id": str(uuid4()),
            "student_id": str(self.student_id),
            "corrected_state": "OUTSIDE",
            "reason": "Supervisor confirmed the entry was recorded in error.",
        }
        first = self.client.post(
            "/api/v1/admin/attendance/gate-state:correct",
            json=correction,
        )
        replay = self.client.post(
            "/api/v1/admin/attendance/gate-state:correct",
            json=correction,
        )
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertEqual(first.json()["previous_state"], "INSIDE")
        self.assertEqual(first.json()["corrected_state"], "OUTSIDE")
        self.assertTrue(replay.json()["replayed"])

        with self.SessionFactory() as session:
            state = session.get(
                GateAttendanceState,
                (self.organization_id, self.branch_id, self.student_id),
            )
            rows = session.scalars(
                select(GateAttendanceCorrection).where(
                    GateAttendanceCorrection.organization_id == self.organization_id
                )
            ).all()
            self.assertEqual(state.state, "OUTSIDE")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0].actor_id, "attendance-corrector")

    def test_gate_state_correction_requires_permission_and_reason(self):
        no_permission_actor = AttendanceAdminPrincipal(
            user_id="limited-staff",
            organization_id=self.organization_id,
            branch_id=self.branch_id,
            permissions=frozenset(),
        )
        self.app.state.attendance_admin_authorizer = lambda request: no_permission_actor
        denied = self.client.post(
            "/api/v1/admin/attendance/gate-state:correct",
            json={
                "correction_id": str(uuid4()),
                "student_id": str(self.student_id),
                "corrected_state": "INSIDE",
                "reason": "Authorized correction required.",
            },
        )
        self.assertEqual(denied.status_code, 403)

        self.app.state.attendance_admin_authorizer = lambda request: AttendanceAdminPrincipal(
            user_id="attendance-corrector",
            organization_id=self.organization_id,
            branch_id=self.branch_id,
            permissions=frozenset({"attendance.gate.correct"}),
        )
        missing_reason = self.client.post(
            "/api/v1/admin/attendance/gate-state:correct",
            json={
                "correction_id": str(uuid4()),
                "student_id": str(self.student_id),
                "corrected_state": "INSIDE",
                "reason": "",
            },
        )
        self.assertEqual(missing_reason.status_code, 422)

    def test_retention_hold_can_be_placed_and_released_with_audit(self):
        event = self.client.post(
            "/api/v1/attendance/gate-events",
            json=self.payload(),
            headers=self.auth_headers(),
        )
        self.assertEqual(event.status_code, 200, event.text)
        event_id = event.json()["event_id"]

        self.app.state.attendance_admin_authorizer = lambda request: AttendanceAdminPrincipal(
            user_id="privacy-officer",
            organization_id=self.organization_id,
            branch_id=self.branch_id,
            permissions=frozenset({"retention.holds.manage"}),
        )
        placed = self.client.post(
            "/api/v1/admin/attendance/retention-holds",
            json={
                "record_type": "GATE_EVENT",
                "record_id": event_id,
                "reason": "Preserve this record for an active institutional review.",
            },
        )
        self.assertEqual(placed.status_code, 200, placed.text)
        hold_id = placed.json()["hold_id"]
        duplicate = self.client.post(
            "/api/v1/admin/attendance/retention-holds",
            json={
                "record_type": "GATE_EVENT",
                "record_id": event_id,
                "reason": "Duplicate hold should be rejected.",
            },
        )
        self.assertEqual(duplicate.status_code, 409)

        released = self.client.post(
            f"/api/v1/admin/attendance/retention-holds/{hold_id}:release",
            json={"reason": "Institutional review is closed; hold may be released."},
        )
        self.assertEqual(released.status_code, 200, released.text)
        self.assertIsNotNone(released.json()["released_at"])
        with self.SessionFactory() as session:
            hold = session.get(RetentionHold, hold_id)
            self.assertIsNotNone(hold.released_at)
            actions = session.scalars(
                select(AuditEvent.action).where(
                    AuditEvent.organization_id == self.organization_id,
                    AuditEvent.action.in_([
                        "retention.legal_hold.placed",
                        "retention.legal_hold.released",
                    ]),
                )
            ).all()
            self.assertEqual(len(actions), 2)

    def test_retention_hold_is_scoped_and_requires_explicit_permission(self):
        self.app.state.attendance_admin_authorizer = lambda request: AttendanceAdminPrincipal(
            user_id="limited-admin",
            organization_id=self.organization_id,
            branch_id=self.branch_id,
            permissions=frozenset(),
        )
        denied = self.client.post(
            "/api/v1/admin/attendance/retention-holds",
            json={
                "record_type": "GATE_EVENT",
                "record_id": str(uuid4()),
                "reason": "A legal retention reason.",
            },
        )
        self.assertEqual(denied.status_code, 403)

    def test_admin_api_enforces_explicit_permission(self):
        self.app.state.attendance_admin_authorizer = lambda request: AttendanceAdminPrincipal(
            user_id="limited-admin",
            organization_id=self.organization_id,
            branch_id=self.branch_id,
            permissions=frozenset(),
        )
        response = self.client.post(
            "/api/v1/admin/attendance/points",
            json={"code": "DENIED", "name": "Permission denied"},
        )
        self.assertEqual(response.status_code, 403)

    def test_openapi_31_lists_device_gate_manual_correction_and_hold_routes(self):
        schema = self.app.openapi()
        self.assertTrue(schema["openapi"].startswith("3.1"))
        expected = {
            "/api/v1/attendance/gate-events",
            "/api/v1/attendance/gate-events:sync",
            "/api/v1/admin/attendance/points",
            "/api/v1/admin/attendance/devices",
            "/api/v1/admin/attendance/devices/{device_id}:rotate",
            "/api/v1/admin/attendance/devices/{device_id}:revoke",
            "/api/v1/admin/attendance/gate-events:manual",
            "/api/v1/admin/attendance/gate-state:correct",
            "/api/v1/admin/attendance/retention-holds",
            "/api/v1/admin/attendance/retention-holds/{hold_id}:release",
        }
        self.assertTrue(expected.issubset(set(schema["paths"])))
        manual_operation = schema["paths"]["/api/v1/admin/attendance/gate-events:manual"]["post"]
        self.assertEqual(
            manual_operation["x-authz"],
            "attendance.gate.manual; staff identity and institution/branch scope from trusted auth context",
        )

    def test_batch_limit_is_enforced(self):
        events = [self.payload(sequence=i + 1) for i in range(101)]
        response = self.client.post(
            "/api/v1/attendance/gate-events:sync",
            json={"events": events},
            headers=self.auth_headers(),
        )
        self.assertEqual(response.status_code, 422)


class _FixedClock:
    def __init__(self, value: datetime) -> None:
        self.value = value

    def now(self) -> datetime:
        return self.value


def _auth_request(device_id: str, token: str):
    from backend.modules.attendance.application.ports import DeviceAuthenticationRequest
    return DeviceAuthenticationRequest(device_id=device_id, proof=token.encode("ascii"))


if __name__ == "__main__":
    unittest.main()
