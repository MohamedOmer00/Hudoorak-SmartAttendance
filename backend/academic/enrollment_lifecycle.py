"""Pure domain logic for student academic-year freeze and resumption.

No database, FastAPI, or ORM dependency is used here. The application layer
must authenticate the student, load the authoritative current enrollment
contexts, validate tenant scope, and persist the returned immutable values
atomically with audit events.

A freeze is a whole-academic-year gate. It does not rewrite or delete
StudentTermEnrollment, attendance, or grade records. Resumption restores the
same captured course/group context; missing context is surfaced explicitly
rather than silently reassigning the student.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Iterable


class FreezeStatus(StrEnum):
    FROZEN = "frozen"
    RESUMED = "resumed"
    RESOLUTION_REQUIRED = "resolution_required"


class LifecycleEventType(StrEnum):
    YEAR_FROZEN = "year_frozen"
    YEAR_RESUMPTION_REQUESTED = "year_resumption_requested"
    YEAR_RESUMED = "year_resumed"
    RESUMPTION_BLOCKED = "resumption_blocked"


@dataclass(frozen=True, slots=True)
class EnrollmentContext:
    """The effective pre-freeze academic context for one term enrollment."""

    enrollment_id: str
    student_id: str
    academic_year_id: str
    term_id: str
    group_id: str
    course_offering_ids: frozenset[str]


@dataclass(frozen=True, slots=True)
class AcademicYearFreeze:
    """Append-preserving freeze aggregate and its pre-freeze context snapshot."""

    freeze_id: str
    student_id: str
    academic_year_id: str
    submitted_at: datetime
    status: FreezeStatus
    prior_contexts: tuple[EnrollmentContext, ...]
    resumed_at: datetime | None = None
    resolution_reason: str | None = None


@dataclass(frozen=True, slots=True)
class LifecycleEvent:
    """Immutable audit intent emitted by a domain transition."""

    event_type: LifecycleEventType
    freeze_id: str
    student_id: str
    academic_year_id: str
    occurred_at: datetime
    details: str | None = None


def _require_aware(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must include an explicit timezone")


def freeze_academic_year(
    *,
    freeze_id: str,
    student_id: str,
    academic_year_id: str,
    submitted_at: datetime,
    current_contexts: Iterable[EnrollmentContext],
    existing_freezes: Iterable[AcademicYearFreeze] = (),
) -> tuple[AcademicYearFreeze, LifecycleEvent]:
    """Freeze all effective term/course/group contexts for one academic year.

    The caller supplies the authoritative effective contexts for this student
    and year. A duplicate currently-active freeze is rejected. The returned
    aggregate captures the exact context to be restored on resumption.
    """
    _require_aware(submitted_at, "submitted_at")
    if not freeze_id or not student_id or not academic_year_id:
        raise ValueError("freeze_id, student_id, and academic_year_id are required")

    for freeze in existing_freezes:
        if (
            freeze.student_id == student_id
            and freeze.academic_year_id == academic_year_id
            and freeze.status in (FreezeStatus.FROZEN, FreezeStatus.RESOLUTION_REQUIRED)
        ):
            raise ValueError("an active academic-year freeze already exists")

    contexts = tuple(
        context for context in current_contexts
        if context.student_id == student_id
        and context.academic_year_id == academic_year_id
    )
    if not contexts:
        raise ValueError("no effective enrollment context exists for this academic year")

    enrollment_ids = [context.enrollment_id for context in contexts]
    if len(enrollment_ids) != len(set(enrollment_ids)):
        raise ValueError("duplicate enrollment context supplied")

    freeze = AcademicYearFreeze(
        freeze_id=freeze_id,
        student_id=student_id,
        academic_year_id=academic_year_id,
        submitted_at=submitted_at,
        status=FreezeStatus.FROZEN,
        prior_contexts=contexts,
    )
    event = LifecycleEvent(
        event_type=LifecycleEventType.YEAR_FROZEN,
        freeze_id=freeze_id,
        student_id=student_id,
        academic_year_id=academic_year_id,
        occurred_at=submitted_at,
        details="Whole academic year frozen; prior enrollment context preserved.",
    )
    return freeze, event


def resume_academic_year(
    freeze: AcademicYearFreeze,
    *,
    submitted_at: datetime,
    available_group_ids: frozenset[str],
    available_course_offering_ids: frozenset[str],
) -> tuple[AcademicYearFreeze, tuple[LifecycleEvent, ...]]:
    """Resume immediately if the exact pre-freeze context remains available.

    If any prior group or course offering is unavailable, no reassignment is
    performed. The freeze enters RESOLUTION_REQUIRED and emits an audit event
    for explicit academic resolution.
    """
    _require_aware(submitted_at, "submitted_at")
    if freeze.status != FreezeStatus.FROZEN:
        raise ValueError("only a currently frozen academic year can be resumed")

    requested = LifecycleEvent(
        event_type=LifecycleEventType.YEAR_RESUMPTION_REQUESTED,
        freeze_id=freeze.freeze_id,
        student_id=freeze.student_id,
        academic_year_id=freeze.academic_year_id,
        occurred_at=submitted_at,
    )

    missing_groups = {
        context.group_id for context in freeze.prior_contexts
        if context.group_id not in available_group_ids
    }
    missing_offerings = {
        offering_id
        for context in freeze.prior_contexts
        for offering_id in context.course_offering_ids
        if offering_id not in available_course_offering_ids
    }

    if missing_groups or missing_offerings:
        details = (
            "Prior academic context unavailable; no automatic reassignment. "
            f"Missing groups: {sorted(missing_groups)}; "
            f"missing course offerings: {sorted(missing_offerings)}."
        )
        blocked = AcademicYearFreeze(
            freeze_id=freeze.freeze_id,
            student_id=freeze.student_id,
            academic_year_id=freeze.academic_year_id,
            submitted_at=freeze.submitted_at,
            status=FreezeStatus.RESOLUTION_REQUIRED,
            prior_contexts=freeze.prior_contexts,
            resumed_at=None,
            resolution_reason=details,
        )
        event = LifecycleEvent(
            event_type=LifecycleEventType.RESUMPTION_BLOCKED,
            freeze_id=freeze.freeze_id,
            student_id=freeze.student_id,
            academic_year_id=freeze.academic_year_id,
            occurred_at=submitted_at,
            details=details,
        )
        return blocked, (requested, event)

    resumed = AcademicYearFreeze(
        freeze_id=freeze.freeze_id,
        student_id=freeze.student_id,
        academic_year_id=freeze.academic_year_id,
        submitted_at=freeze.submitted_at,
        status=FreezeStatus.RESUMED,
        prior_contexts=freeze.prior_contexts,
        resumed_at=submitted_at,
    )
    event = LifecycleEvent(
        event_type=LifecycleEventType.YEAR_RESUMED,
        freeze_id=freeze.freeze_id,
        student_id=freeze.student_id,
        academic_year_id=freeze.academic_year_id,
        occurred_at=submitted_at,
        details="Resumed with the exact pre-freeze course and group context.",
    )
    return resumed, (requested, event)


def is_attendance_allowed(
    *,
    student_id: str,
    academic_year_id: str,
    freezes: Iterable[AcademicYearFreeze],
) -> bool:
    """Return False while a matching year freeze is active or unresolved."""
    return not any(
        freeze.student_id == student_id
        and freeze.academic_year_id == academic_year_id
        and freeze.status in (FreezeStatus.FROZEN, FreezeStatus.RESOLUTION_REQUIRED)
        for freeze in freezes
    )
