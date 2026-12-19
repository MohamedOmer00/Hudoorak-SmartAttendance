"""Versioned API for device-originated gate attendance and offline sync."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from datetime import datetime, timezone
from inspect import isawaitable
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import text
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.modules.attendance.application.gate_state_correction import (
    CorrectGateStateCommand,
    correct_gate_state,
)
from backend.modules.attendance.application.retention_holds import (
    place_retention_hold,
    release_retention_hold,
)
from backend.modules.attendance.application.manual_gate_attendance import (
    ManualGateEventCommand,
    record_manual_gate_event,
)
from backend.modules.attendance.application.device_provisioning import (
    DeviceProvisioningError,
    create_attendance_point,
    issue_device_credential,
    revoke_device,
    rotate_device_credential,
)

from backend.database import SessionLocal
from backend.modules.identity.api.session_runtime import CapabilityUow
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


@dataclass(frozen=True, slots=True)
class AttendanceAdminPrincipal:
    """Server-resolved administrator scope; never constructed from request fields."""

    user_id: str
    organization_id: int
    branch_id: int
    permissions: frozenset[str]


class AttendancePointCreateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)


class AttendancePointOutput(BaseModel):
    attendance_point_id: str
    code: str
    name: str
    status: str


class AttendanceDeviceIssueInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attendance_point_id: str = Field(min_length=1, max_length=64)
    allows_entry: bool = True
    allows_exit: bool = True
    expires_at: datetime


class AttendanceDeviceRotateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expires_at: datetime


class AttendanceDeviceCredentialOutput(BaseModel):
    device_id: str
    token: str
    credential_version: int
    token_delivery: Literal["one_time"] = "one_time"


class RetentionHoldCreateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    record_type: Literal[
        "GATE_EVENT", "GATE_MANUAL_EVENT", "GATE_CORRECTION", "AUDIT_EVENT"
    ]
    record_id: str = Field(min_length=1, max_length=128)
    reason: str = Field(min_length=1, max_length=500)


class RetentionHoldOutput(BaseModel):
    hold_id: str
    record_type: str
    record_id: str
    reason: str
    placed_at: datetime
    released_at: datetime | None = None


class RetentionHoldReleaseInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=500)


class CorrectGateStateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    correction_id: str = Field(min_length=1, max_length=64)
    student_id: str = Field(min_length=1, max_length=64)
    corrected_state: Literal["INSIDE", "OUTSIDE"]
    reason: str = Field(min_length=1, max_length=500)


class CorrectGateStateOutput(BaseModel):
    correction_id: str
    student_id: str
    previous_state: str
    corrected_state: str
    created_at: datetime
    replayed: bool


class ManualGateEventInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    manual_event_id: str = Field(min_length=1, max_length=64)
    student_id: str = Field(min_length=1, max_length=64)
    event_type: Literal["ENTRY", "EXIT"]
    verification_method: Literal["UNIVERSITY_CARD", "STUDENT_NUMBER"]
    reason: str = Field(min_length=1, max_length=500)
    verified_student_number: str | None = Field(default=None, max_length=64)


class ManualGateEventOutput(BaseModel):
    manual_event_id: str
    student_id: str
    event_type: str
    occurred_at: datetime
    replayed: bool


class AttendanceDeviceRevokeOutput(BaseModel):
    device_id: str
    status: Literal["revoked"] = "revoked"


admin_router = APIRouter(
    prefix="/api/v1/admin/attendance",
    tags=["Attendance - Device Administration"],
)


class _BorrowedSessionFactory:
    """Adapt legacy application services to the identity UoW's already-open Session."""

    def __init__(self, session):
        self._session = session

    def begin(self):
        return self

    def __enter__(self):
        if not self._session.in_transaction():
            raise RuntimeError("A borrowed Session must belong to an active capability transaction.")
        return self._session

    def __exit__(self, exc_type, exc_value, traceback):
        # The request-scoped CapabilityUow alone owns commit/rollback/close.
        return False


def _require_admin_permission(permission: str):
    async def dependency(
        request: Request,
        uow: CapabilityUow,
        csrf_token: str | None = Header(None, alias="X-CSRF-Token"),
    ) -> AttendanceAdminPrincipal:
        if request.method.upper() not in {"GET", "HEAD", "OPTIONS"}:
            if not isinstance(csrf_token, str) or not csrf_token.strip():
                raise HTTPException(status_code=403, detail="A valid CSRF proof is required.")
            try:
                csrf_valid = uow.session.execute(
                    text("SELECT private_auth.verify_current_csrf_digest(:digest)"),
                    {"digest": hashlib.sha256(csrf_token.encode("utf-8")).digest()},
                ).scalar_one()
            except SQLAlchemyError:
                raise HTTPException(
                    status_code=503,
                    detail="Session security verification is temporarily unavailable.",
                ) from None
            if not csrf_valid:
                raise HTTPException(status_code=403, detail="A valid CSRF proof is required.")
        context = uow.context
        if context is None or context.context_kind != "tenant_membership":
            raise HTTPException(status_code=403, detail="A tenant Membership context is required.")
        if (
            context.scope_type != "branch"
            or context.organization_id is None
            or context.branch_id is None
        ):
            raise HTTPException(
                status_code=403,
                detail="This operation requires an explicitly selected Branch context.",
            )
        try:
            permissions = frozenset(
                uow.session.execute(
                    text("SELECT permission_key FROM security_trial.current_permission_keys()")
                ).scalars().all()
            )
        except SQLAlchemyError:
            raise HTTPException(
                status_code=503,
                detail="Authorization data is temporarily unavailable.",
            ) from None
        if permission not in permissions:
            raise HTTPException(status_code=403, detail="This administrative permission is required.")
        return AttendanceAdminPrincipal(
            user_id=str(context.user_id),
            organization_id=context.organization_id,
            branch_id=context.branch_id,
            permissions=permissions,
        )
    return dependency


@admin_router.post(
    "/points",
    response_model=AttendancePointOutput,
    openapi_extra={"x-authz": "attendance.points.manage; institution/branch scope from trusted auth context"},
)
def create_point_api(
    payload: AttendancePointCreateInput,
    uow: CapabilityUow,
    actor: AttendanceAdminPrincipal = Depends(
        _require_admin_permission("attendance.points.manage")
    ),
):
    try:
        with _BorrowedSessionFactory(uow.session).begin() as session:
            point = create_attendance_point(
                session,
                organization_id=actor.organization_id,
                branch_id=actor.branch_id,
                code=payload.code,
                name=payload.name,
                actor_id=actor.user_id,
            )
            result = AttendancePointOutput(
                attendance_point_id=point.attendance_point_id,
                code=point.code,
                name=point.name,
                status=point.status,
            )
        return result
    except DeviceProvisioningError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Attendance point code already exists in this branch.") from exc


@admin_router.post(
    "/devices",
    response_model=AttendanceDeviceCredentialOutput,
    openapi_extra={"x-authz": "attendance.devices.manage; institution/branch scope from trusted auth context"},
)
def issue_device_api(
    payload: AttendanceDeviceIssueInput,
    uow: CapabilityUow,
    actor: AttendanceAdminPrincipal = Depends(
        _require_admin_permission("attendance.devices.manage")
    ),
):
    try:
        with _BorrowedSessionFactory(uow.session).begin() as session:
            issued = issue_device_credential(
                session,
                organization_id=actor.organization_id,
                branch_id=actor.branch_id,
                attendance_point_id=payload.attendance_point_id,
                actor_id=actor.user_id,
                allows_entry=payload.allows_entry,
                allows_exit=payload.allows_exit,
                expires_at=payload.expires_at,
            )
        return AttendanceDeviceCredentialOutput(
            device_id=issued.device_id,
            token=issued.token,
            credential_version=issued.credential_version,
        )
    except DeviceProvisioningError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Device could not be registered.") from exc


@admin_router.post(
    "/devices/{device_id}:rotate",
    response_model=AttendanceDeviceCredentialOutput,
    openapi_extra={"x-authz": "attendance.devices.manage; institution/branch scope from trusted auth context"},
)
def rotate_device_api(
    device_id: str,
    payload: AttendanceDeviceRotateInput,
    uow: CapabilityUow,
    actor: AttendanceAdminPrincipal = Depends(
        _require_admin_permission("attendance.devices.manage")
    ),
):
    try:
        with _BorrowedSessionFactory(uow.session).begin() as session:
            issued = rotate_device_credential(
                session,
                device_id=device_id,
                organization_id=actor.organization_id,
                branch_id=actor.branch_id,
                actor_id=actor.user_id,
                expires_at=payload.expires_at,
            )
        return AttendanceDeviceCredentialOutput(
            device_id=issued.device_id,
            token=issued.token,
            credential_version=issued.credential_version,
        )
    except DeviceProvisioningError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@admin_router.post(
    "/devices/{device_id}:revoke",
    response_model=AttendanceDeviceRevokeOutput,
    openapi_extra={"x-authz": "attendance.devices.manage; institution/branch scope from trusted auth context"},
)
def revoke_device_api(
    device_id: str,
    uow: CapabilityUow,
    actor: AttendanceAdminPrincipal = Depends(
        _require_admin_permission("attendance.devices.manage")
    ),
):
    try:
        with _BorrowedSessionFactory(uow.session).begin() as session:
            revoke_device(
                session,
                device_id=device_id,
                organization_id=actor.organization_id,
                branch_id=actor.branch_id,
                actor_id=actor.user_id,
            )
        return AttendanceDeviceRevokeOutput(device_id=device_id)
    except DeviceProvisioningError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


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


@admin_router.post(
    "/retention-holds",
    response_model=RetentionHoldOutput,
    openapi_extra={"x-authz": "retention.holds.manage; institution/branch scope from trusted auth context"},
)
def place_retention_hold_api(
    payload: RetentionHoldCreateInput,
    uow: CapabilityUow,
    actor: AttendanceAdminPrincipal = Depends(
        _require_admin_permission("retention.holds.manage")
    ),
):
    try:
        hold = place_retention_hold(
            _BorrowedSessionFactory(uow.session),
            record_type=payload.record_type,
            record_id=payload.record_id,
            organization_id=actor.organization_id,
            branch_id=actor.branch_id,
            actor_id=actor.user_id,
            reason=payload.reason,
        )
        return RetentionHoldOutput(
            hold_id=hold.hold_id,
            record_type=hold.record_type,
            record_id=hold.record_id,
            reason=hold.reason,
            placed_at=hold.placed_at,
        )
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Retention service is temporarily unavailable.",
        ) from exc


@admin_router.post(
    "/retention-holds/{hold_id}:release",
    response_model=RetentionHoldOutput,
    openapi_extra={"x-authz": "retention.holds.manage; institution/branch scope from trusted auth context"},
)
def release_retention_hold_api(
    hold_id: str,
    payload: RetentionHoldReleaseInput,
    uow: CapabilityUow,
    actor: AttendanceAdminPrincipal = Depends(
        _require_admin_permission("retention.holds.manage")
    ),
):
    try:
        hold = release_retention_hold(
            _BorrowedSessionFactory(uow.session),
            hold_id=hold_id,
            organization_id=actor.organization_id,
            branch_id=actor.branch_id,
            actor_id=actor.user_id,
            reason=payload.reason,
        )
        return RetentionHoldOutput(
            hold_id=hold.hold_id,
            record_type=hold.record_type,
            record_id=hold.record_id,
            reason=hold.reason,
            placed_at=hold.placed_at,
            released_at=hold.released_at,
        )
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Retention service is temporarily unavailable.",
        ) from exc


@admin_router.post(
    "/gate-state:correct",
    response_model=CorrectGateStateOutput,
    openapi_extra={"x-authz": "attendance.gate.correct; authenticated staff and institution/branch scope from trusted auth context"},
)
def correct_gate_state_api(
    payload: CorrectGateStateInput,
    uow: CapabilityUow,
    actor: AttendanceAdminPrincipal = Depends(
        _require_admin_permission("attendance.gate.correct")
    ),
):
    command = CorrectGateStateCommand(
        correction_id=payload.correction_id,
        student_id=payload.student_id,
        corrected_state=payload.corrected_state,
        reason=payload.reason,
    )
    try:
        result = correct_gate_state(
            _BorrowedSessionFactory(uow.session),
            command=command,
            actor_id=actor.user_id,
            organization_id=actor.organization_id,
            branch_id=actor.branch_id,
        )
        return CorrectGateStateOutput(
            correction_id=result.correction_id,
            student_id=result.student_id,
            previous_state=result.previous_state.value,
            corrected_state=result.corrected_state.value,
            created_at=result.created_at,
            replayed=result.replayed,
        )
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Attendance storage is temporarily unavailable.",
        ) from exc


@admin_router.post(
    "/gate-events:manual",
    response_model=ManualGateEventOutput,
    openapi_extra={"x-authz": "attendance.gate.manual; staff identity and institution/branch scope from trusted auth context"},
)
def record_manual_gate_event_api(
    payload: ManualGateEventInput,
    uow: CapabilityUow,
    actor: AttendanceAdminPrincipal = Depends(
        _require_admin_permission("attendance.gate.manual")
    ),
):
    command = ManualGateEventCommand(
        manual_event_id=payload.manual_event_id,
        student_id=payload.student_id,
        event_type=GateEventType(payload.event_type),
        verification_method=payload.verification_method,
        reason=payload.reason,
        verified_student_number=payload.verified_student_number,
    )
    try:
        result = record_manual_gate_event(
            _BorrowedSessionFactory(uow.session),
            command=command,
            actor_id=actor.user_id,
            organization_id=actor.organization_id,
            branch_id=actor.branch_id,
        )
        return ManualGateEventOutput(
            manual_event_id=result.manual_event_id,
            student_id=result.student_id,
            event_type=result.event_type.value,
            occurred_at=result.occurred_at,
            replayed=result.replayed,
        )
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Attendance storage is temporarily unavailable.",
        ) from exc


class _SystemClock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)
