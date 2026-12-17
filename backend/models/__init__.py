from .organization import Organization
from .branch import Branch
from .student import Student
from .biometric_consent import BiometricConsent
from .face_embedding import FaceEmbedding
from .gate_attendance import GateAttendanceEvent, GateAttendanceState
from .audit_event import AuditEvent
from .attendance_point import AttendancePoint
from .attendance_device import AttendanceDevice
from .gate_attendance_manual_event import GateAttendanceManualEvent
from .gate_attendance_correction import GateAttendanceCorrection
from .retention_hold import RetentionHold

# Register identity persistence models on the shared Base.metadata before Alembic
# evaluates target_metadata. Importing here does not create or alter database tables.
from backend.modules.identity.infrastructure.sqlalchemy_models import (  # noqa: E402
    IdentitySession,
    Membership,
    User,
    UserContact,
)

__all__ = [
    "Organization",
    "Branch",
    "Student",
    "BiometricConsent",
    "FaceEmbedding",
    "GateAttendanceEvent",
    "GateAttendanceState",
    "AuditEvent",
    "AttendancePoint",
    "AttendanceDevice",
    "GateAttendanceManualEvent",
    "GateAttendanceCorrection",
    "RetentionHold",
    "User",
    "Membership",
    "IdentitySession",
    "UserContact",
]
