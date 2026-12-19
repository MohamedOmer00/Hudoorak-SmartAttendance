"""Academic domain rules for Hudoorak.

This package contains framework- and database-independent academic rules.
"""
from .enrollment_lifecycle import (
    AcademicYearFreeze,
    EnrollmentContext,
    FreezeStatus,
    LifecycleEvent,
    LifecycleEventType,
    resume_academic_year,
    freeze_academic_year,
    is_attendance_allowed,
)

__all__ = [
    "AcademicYearFreeze",
    "EnrollmentContext",
    "FreezeStatus",
    "LifecycleEvent",
    "LifecycleEventType",
    "freeze_academic_year",
    "resume_academic_year",
    "is_attendance_allowed",
]
