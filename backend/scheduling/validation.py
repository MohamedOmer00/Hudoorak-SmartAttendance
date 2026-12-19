"""Pure domain validation for Hudoorak timetable occurrences.

This module deliberately has no database or web-framework dependency. Callers
must load active, same-organization scheduled occurrences and pass the trusted
room/enrollment facts resolved by the application service.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum
from typing import Iterable


class ViolationCode(StrEnum):
    INVALID_INTERVAL = "invalid_interval"
    NAIVE_DATETIME = "naive_datetime"
    ROOM_BRANCH_MISMATCH = "room_branch_mismatch"
    ROOM_UNAVAILABLE = "room_unavailable"
    INVALID_ROOM_CAPACITY = "invalid_room_capacity"
    MISSING_DOCTOR = "missing_doctor"
    MISSING_ROOM = "missing_room"
    MISSING_GROUP = "missing_group"
    ROOM_CAPACITY_EXCEEDED = "room_capacity_exceeded"
    DOCTOR_OVERLAP = "doctor_overlap"
    ROOM_OVERLAP = "room_overlap"
    GROUP_OVERLAP = "group_overlap"
    STUDENT_OVERLAP = "student_overlap"


@dataclass(frozen=True, slots=True)
class ScheduledOccurrence:
    """Trusted scheduling facts for one actual or proposed occurrence.

    IDs must already be resolved and authorized by the application layer.
    expected_student_ids must be deduplicated by stable student identity.
    room_status accepts active, inactive or maintenance.
    """
    occurrence_id: str
    organization_id: str
    branch_id: str
    doctor_id: str
    room_id: str
    room_branch_id: str
    room_status: str
    room_capacity: int
    group_ids: frozenset[str]
    expected_student_ids: frozenset[str]
    starts_at: datetime
    ends_at: datetime


@dataclass(frozen=True, slots=True)
class ScheduleViolation:
    code: ViolationCode
    message: str
    conflicting_occurrence_id: str | None = None


def _is_aware(value: datetime) -> bool:
    return value.tzinfo is not None and value.utcoffset() is not None


def _overlaps(left: ScheduledOccurrence, right: ScheduledOccurrence) -> bool:
    """Use half-open intervals: exact adjacency is allowed."""
    left_start = left.starts_at.astimezone(timezone.utc)
    left_end = left.ends_at.astimezone(timezone.utc)
    right_start = right.starts_at.astimezone(timezone.utc)
    right_end = right.ends_at.astimezone(timezone.utc)
    return left_start < right_end and right_start < left_end


def validate_occurrence(
    candidate: ScheduledOccurrence,
    existing: Iterable[ScheduledOccurrence],
) -> tuple[ScheduleViolation, ...]:
    """Return every hard-blocking violation for a proposed occurrence.

    existing must contain only active, non-cancelled occurrences in the same
    organization. The function never offers an override mechanism.
    """
    violations: list[ScheduleViolation] = []

    if not _is_aware(candidate.starts_at) or not _is_aware(candidate.ends_at):
        violations.append(ScheduleViolation(
            ViolationCode.NAIVE_DATETIME,
            "Both occurrence timestamps must include an explicit timezone.",
        ))
        return tuple(violations)

    if candidate.starts_at.astimezone(timezone.utc) >= candidate.ends_at.astimezone(timezone.utc):
        violations.append(ScheduleViolation(
            ViolationCode.INVALID_INTERVAL,
            "Occurrence start must be earlier than occurrence end.",
        ))
        return tuple(violations)

    if candidate.room_branch_id != candidate.branch_id:
        violations.append(ScheduleViolation(
            ViolationCode.ROOM_BRANCH_MISMATCH,
            "The selected room does not belong to the schedule branch.",
        ))

    if candidate.room_status != "active":
        violations.append(ScheduleViolation(
            ViolationCode.ROOM_UNAVAILABLE,
            "The selected room is not active and available for scheduling.",
        ))

    if (
        isinstance(candidate.room_capacity, bool)
        or not isinstance(candidate.room_capacity, int)
        or candidate.room_capacity <= 0
    ):
        violations.append(ScheduleViolation(
            ViolationCode.INVALID_ROOM_CAPACITY,
            "Room capacity must be a positive integer.",
        ))
    elif len(candidate.expected_student_ids) > candidate.room_capacity:
        violations.append(ScheduleViolation(
            ViolationCode.ROOM_CAPACITY_EXCEEDED,
            "Expected unique student count exceeds the approved room capacity.",
        ))

    if not candidate.doctor_id:
        violations.append(ScheduleViolation(
            ViolationCode.MISSING_DOCTOR,
            "A responsible doctor must be assigned to the occurrence.",
        ))
    if not candidate.room_id:
        violations.append(ScheduleViolation(
            ViolationCode.MISSING_ROOM,
            "A room must be assigned to the occurrence.",
        ))
    if not candidate.group_ids:
        violations.append(ScheduleViolation(
            ViolationCode.MISSING_GROUP,
            "At least one eligible student group must be assigned.",
        ))

    for other in existing:
        if other.organization_id != candidate.organization_id:
            continue
        if other.occurrence_id == candidate.occurrence_id:
            continue
        if not _is_aware(other.starts_at) or not _is_aware(other.ends_at):
            continue
        if other.starts_at.astimezone(timezone.utc) >= other.ends_at.astimezone(timezone.utc):
            continue
        if not _overlaps(candidate, other):
            continue

        conflict_id = other.occurrence_id
        if candidate.doctor_id and candidate.doctor_id == other.doctor_id:
            violations.append(ScheduleViolation(
                ViolationCode.DOCTOR_OVERLAP,
                "The responsible doctor is assigned to another overlapping occurrence.",
                conflict_id,
            ))
        if candidate.room_id and candidate.room_id == other.room_id:
            violations.append(ScheduleViolation(
                ViolationCode.ROOM_OVERLAP,
                "The room is reserved by another overlapping occurrence.",
                conflict_id,
            ))
        if candidate.group_ids.intersection(other.group_ids):
            violations.append(ScheduleViolation(
                ViolationCode.GROUP_OVERLAP,
                "A student group is assigned to another overlapping occurrence.",
                conflict_id,
            ))
        if candidate.expected_student_ids.intersection(other.expected_student_ids):
            violations.append(ScheduleViolation(
                ViolationCode.STUDENT_OVERLAP,
                "A student is assigned to another overlapping occurrence.",
                conflict_id,
            ))

    return tuple(violations)
