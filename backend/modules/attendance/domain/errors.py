"""Domain errors for gate-attendance operations."""


class AttendanceError(Exception):
    """Base class for expected attendance-domain failures."""


class ValidationError(AttendanceError):
    """The event payload is invalid under the accepted domain rules."""


class DeviceAuthenticationError(AttendanceError):
    """The device could not be authenticated or is not approved."""


class ForbiddenError(AttendanceError):
    """The operation or target record is outside the authenticated device scope."""


class NotFoundError(AttendanceError):
    """The requested student record does not exist in the available domain."""


class ConflictError(AttendanceError):
    """The event conflicts with idempotency or the current gate state."""
