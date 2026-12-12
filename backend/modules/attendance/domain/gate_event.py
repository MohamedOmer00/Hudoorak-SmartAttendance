"""Framework-independent gate event domain types."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class GateEventType(str, Enum):
    ENTRY = "ENTRY"
    EXIT = "EXIT"


class GateState(str, Enum):
    OUTSIDE = "OUTSIDE"
    INSIDE = "INSIDE"


@dataclass(frozen=True, slots=True)
class GateEvent:
    event_id: str
    payload_digest: str
    student_id: str
    event_type: GateEventType
    organization_id: str
    branch_id: str
    device_id: str
    attendance_point_id: str
    device_sequence: int
    occurred_at: datetime
    received_at: datetime


@dataclass(frozen=True, slots=True)
class GateEventResult:
    event_id: str
    student_id: str
    event_type: GateEventType
    accepted: bool = True
    replayed: bool = False


@dataclass(frozen=True, slots=True)
class IdempotencyRecord:
    payload_digest: str
    result: GateEventResult
