from __future__ import annotations

from backend.modules.biometric_attendance.application import BiometricLectureAttendanceService
from backend.modules.biometric_attendance.contracts import ProviderReadiness
from backend.modules.biometric_attendance.unavailable_providers import (
    UnavailableFaceMatcher,
    UnavailablePresentationAttackDetector,
)


class ReadyFrameSource:
    def readiness(self):
        return ProviderReadiness(
            provider="test-frame-source",
            model_version=None,
            ready=True,
            calibrated=False,
        )


def test_unavailable_providers_are_never_authorization_ready():
    pad = UnavailablePresentationAttackDetector()
    matcher = UnavailableFaceMatcher()

    assert pad.readiness().ready is False
    assert pad.readiness().calibrated is False
    assert matcher.readiness().ready is False
    assert matcher.readiness().calibrated is False


def test_orchestration_contract_loads_but_automatic_attendance_stays_disabled():
    service = BiometricLectureAttendanceService(
        frame_source=ReadyFrameSource(),
        pad_provider=UnavailablePresentationAttackDetector(),
        face_matcher=UnavailableFaceMatcher(),
    )

    readiness = service.readiness()

    assert readiness["automatic_attendance_enabled"] is False
    assert readiness["frame_source"]["ready"] is True
    assert readiness["pad"]["ready"] is False
    assert readiness["pad"]["calibrated"] is False
    assert readiness["face_recognition"]["ready"] is False
    assert readiness["face_recognition"]["calibrated"] is False
