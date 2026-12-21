from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Protocol, Sequence


PADDecision = Literal["live", "spoof", "inconclusive", "unavailable"]
MatchDecision = Literal["matched", "unmatched", "ambiguous", "unavailable"]


@dataclass(frozen=True, slots=True)
class ProviderReadiness:
    """A provider may be loaded without being approved for authorization."""

    provider: str
    model_version: str | None
    ready: bool
    calibrated: bool
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class CapturedFrame:
    """One raw frame held in memory only; it must never be persisted by this unit."""

    sequence: int
    captured_at: datetime
    image: Any


@dataclass(frozen=True, slots=True)
class CapturedFrameBatch:
    device_id: str
    organization_id: int
    branch_id: int
    room_id: int
    lecture_session_id: int
    challenge_nonce: str
    device_authorized: bool
    frames: tuple[CapturedFrame, ...]

    def wipe(self) -> None:
        """Best-effort zeroing of all mutable raw frame arrays held by this batch."""
        for frame in self.frames:
            image = frame.image
            if hasattr(image, "fill"):
                image.fill(0)
            elif isinstance(image, bytearray):
                image[:] = b"\\x00" * len(image)


@dataclass(frozen=True, slots=True)
class EligibleFaceTemplate:
    """A face template already filtered by course eligibility and current consent."""

    student_id: int
    student_term_enrollment_id: int
    face_embedding_id: int
    consent_id: int
    model_name: str
    model_version: str
    embedding_data: bytes
    embedding_dimension: int
    embedding_dtype: str


@dataclass(frozen=True, slots=True)
class PADAssessment:
    decision: PADDecision
    confidence: float | None
    calibrated: bool
    provider: str
    model_version: str | None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class FaceMatch:
    decision: MatchDecision
    face_embedding_id: int | None = None
    similarity: float | None = None
    provider: str | None = None
    model_version: str | None = None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class BiometricAttendanceCommand:
    organization_id: int
    branch_id: int
    lecture_session_id: int
    device_id: str
    device_proof: bytes | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class BiometricAttendanceResult:
    outcome: Literal["recorded"]
    attendance_id: int
    lecture_session_id: int
    student_term_enrollment_id: int
    attendance_status: Literal["present", "late"]
    recorded_at: datetime
    face_embedding_id: int
    consent_id: int
    pad_provider: str
    pad_model_version: str
    recognition_provider: str
    recognition_model_version: str


class FrameSource(Protocol):
    def readiness(self) -> ProviderReadiness: ...

    def capture_batch(
        self,
        *,
        device_id: str,
        organization_id: int,
        branch_id: int,
        room_id: int,
        lecture_session_id: int,
        challenge_nonce: str,
        device_proof: bytes | None = None,
    ) -> CapturedFrameBatch: ...


class PresentationAttackDetector(Protocol):
    def readiness(self) -> ProviderReadiness: ...

    def assess(self, batch: CapturedFrameBatch) -> PADAssessment: ...


class FaceMatcher(Protocol):
    def readiness(self) -> ProviderReadiness: ...

    def identify(
        self,
        batch: CapturedFrameBatch,
        candidates: Sequence[EligibleFaceTemplate],
    ) -> FaceMatch: ...
