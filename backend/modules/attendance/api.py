"""Versioned API for device-originated gate attendance and offline sync."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import SQLAlchemyError

from backend.database import SessionLocal
from backend.modules.attendance.application.record_gate_event import (
    RecordGateEventCommand,
    RecordGateEventService,
)
from backend.modules.attendance.domain.errors import (
    ConflictError,
    DeviceAuthenticationError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from backend.modules.attendance.domain.gate_event import GateEventType
from backend.modules.attendance.infrastructure.device_authentication import (
    SqlAlchemyDeviceAuthenticator,
)
from backend.modules.attendance.infrastructure.sqlalchemy_uow import (
    SqlAlchemyGateAttendanceUnitOfWorkFactory,
)


router = APIRouter(prefix="/api/v1/attendance", tags=["Attendance - Gate"])


class GateEventInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(min_length=1, max_length=64)
    student_id: str = Field(min_length=1, max_length=64)
    event_type: Literal["ENTRY", "EXIT"]
    device_sequence: int = Field(gt=0, le=2**63 - 1)
    occurred_at: datetime


class GateEventResultOutput(BaseModel):
    event_id: str
    student_id: str
    event_type: str
    accepted: bool
    replayed: bool


class GateSyncInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    events: list[GateEventInput] = Field(min_length=1, max_length=100)


class GateSyncItemOutput(BaseModel):
    event_id: str
    outcome: Literal["accepted", "replayed", "rejected"]
    http_status: int
    result: GateEventResultOutput | None = None
    error: str | None = None


class GateSyncOutput(BaseModel):
    accepted: int
    replayed: int
    rejected: int
    items: list[GateSyncItemOutput]


def get_gate_event_service() -> RecordGateEventService:
    return RecordGateEventService(
        SqlAlchemyDeviceAuthenticator(SessionLocal),
        SqlAlchemyGateAttendanceUnitOfWorkFactory(SessionLocal),
        _SystemClock(),
    )


def _device_proof(authorization: str | None, device_id: str | None) -> bytes:
    if not device_id or len(device_id) > 64 or not authorization:
        raise HTTPException(status_code=401, detail="Device authentication is required.")
    scheme, separator, token = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not token or token != token.strip():
        raise HTTPException(status_code=401, detail="Device authentication is required.")
    try:
        proof = token.encode("ascii")
    except UnicodeEncodeError as exc:
        raise HTTPException(status_code=401, detail="Device authentication is required.") from exc
    if len(proof) > 256:
        raise HTTPException(status_code=401, detail="Device authentication is required.")
    return proof


def _command(payload: GateEventInput, device_id: str, proof: bytes) -> RecordGateEventCommand:
    return RecordGateEventCommand(
        event_id=payload.event_id,
        student_id=payload.student_id,
        event_type=GateEventType(payload.event_type),
        device_id=device_id,
        device_proof=proof,
        device_sequence=payload.device_sequence,
        occurred_at=payload.occurred_at,
    )


def _execute(service: RecordGateEventService, command: RecordGateEventCommand):
    try:
        return service.execute(command)
    except DeviceAuthenticationError as exc:
        raise HTTPException(status_code=401, detail="Device is not registered or approved.") from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Attendance storage is temporarily unavailable.",
        ) from exc


@router.post("/gate-events", response_model=GateEventResultOutput)
def record_gate_event(
    payload: GateEventInput,
    authorization: str | None = Header(default=None, alias="Authorization"),
    device_id: str | None = Header(default=None, alias="X-Device-ID"),
    service: RecordGateEventService = Depends(get_gate_event_service),
):
    proof = _device_proof(authorization, device_id)
    result = _execute(service, _command(payload, device_id, proof))
    return GateEventResultOutput(
        event_id=result.event_id,
        student_id=result.student_id,
        event_type=result.event_type.value,
        accepted=result.accepted,
        replayed=result.replayed,
    )


@router.post("/gate-events:sync", response_model=GateSyncOutput)
def sync_gate_events(
    payload: GateSyncInput,
    authorization: str | None = Header(default=None, alias="Authorization"),
    device_id: str | None = Header(default=None, alias="X-Device-ID"),
    service: RecordGateEventService = Depends(get_gate_event_service),
):
    """Process at most 100 offline events independently and safely retry by event_id."""
    proof = _device_proof(authorization, device_id)
    items: list[GateSyncItemOutput] = []

    for event in payload.events:
        try:
            result = _execute(service, _command(event, device_id, proof))
            outcome = "replayed" if result.replayed else "accepted"
            items.append(
                GateSyncItemOutput(
                    event_id=result.event_id,
                    outcome=outcome,
                    http_status=200,
                    result=GateEventResultOutput(
                        event_id=result.event_id,
                        student_id=result.student_id,
                        event_type=result.event_type.value,
                        accepted=result.accepted,
                        replayed=result.replayed,
                    ),
                )
            )
        except HTTPException as exc:
            items.append(
                GateSyncItemOutput(
                    event_id=event.event_id,
                    outcome="rejected",
                    http_status=exc.status_code,
                    error=str(exc.detail),
                )
            )

    return GateSyncOutput(
        accepted=sum(item.outcome == "accepted" for item in items),
        replayed=sum(item.outcome == "replayed" for item in items),
        rejected=sum(item.outcome == "rejected" for item in items),
        items=items,
    )


class _SystemClock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)
