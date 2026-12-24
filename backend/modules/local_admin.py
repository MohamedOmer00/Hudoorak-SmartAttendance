from __future__ import annotations

import os
import secrets
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models import Branch, Organization, Student, GateAttendanceEvent, GateAttendanceState
from backend.modules.attendance.application.gate_state_correction import (
    CorrectGateStateCommand,
    correct_gate_state,
)
from backend.modules.attendance.application.manual_gate_attendance import (
    ManualGateEventCommand,
    record_manual_gate_event,
)
from backend.modules.attendance.domain.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from backend.modules.attendance.domain.gate_event import GateEventType

router = APIRouter(prefix="/api/local-admin", tags=["Local administration"])
KHARTOUM_TZ = timezone(timedelta(hours=2), name="Africa/Khartoum")
_basic = HTTPBasic(auto_error=False)


class OrganizationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")


class BranchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")


class StudentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: int = Field(gt=0)
    branch_id: int | None = Field(default=None, gt=0)
    student_code: str = Field(min_length=1, max_length=64)
    full_name: str = Field(min_length=2, max_length=200)


class LocalManualGateEventInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: int = Field(gt=0)
    branch_id: int = Field(gt=0)
    manual_event_id: str = Field(min_length=1, max_length=64)
    student_id: str = Field(min_length=1, max_length=64)
    event_type: Literal["ENTRY", "EXIT"]
    verification_method: Literal["UNIVERSITY_CARD", "STUDENT_NUMBER"]
    reason: str = Field(min_length=1, max_length=500)
    verified_student_number: str | None = Field(default=None, max_length=64)


class LocalGateStateCorrectionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: int = Field(gt=0)
    branch_id: int = Field(gt=0)
    correction_id: str = Field(min_length=1, max_length=64)
    student_id: str = Field(min_length=1, max_length=64)
    corrected_state: Literal["INSIDE", "OUTSIDE"]
    reason: str = Field(min_length=1, max_length=500)


def require_local_admin(
    request: Request,
    credentials: HTTPBasicCredentials | None = Depends(_basic),
) -> str:
    # This first-run administrator is intentionally local-only. It is not a
    # substitute for the full User/Membership identity system.
    if request.client is None or request.client.host not in {"127.0.0.1", "::1", "localhost", "testclient"}:
        raise HTTPException(status_code=403, detail="Local administration is available only from this computer.")
    expected_user = os.getenv("HUDOORAK_LOCAL_ADMIN_USERNAME", "")
    expected_password = os.getenv("HUDOORAK_LOCAL_ADMIN_PASSWORD", "")
    if not expected_user or not expected_password:
        raise HTTPException(status_code=503, detail="Set HUDOORAK_LOCAL_ADMIN_USERNAME and HUDOORAK_LOCAL_ADMIN_PASSWORD before starting Hudoorak.")
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in is required.",
            headers={"WWW-Authenticate": "Basic"},
        )
    user_ok = secrets.compare_digest(credentials.username, expected_user)
    password_ok = secrets.compare_digest(credentials.password, expected_password)
    if not (user_ok and password_ok):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password.",
            headers={"WWW-Authenticate": "Basic"},
        )
    return expected_user


def _session():
    with SessionLocal() as db:
        yield db


@router.get("/session")
def local_admin_session(username: str = Depends(require_local_admin)):
    return {"authenticated": True, "username": username, "mode": "local-development"}


@router.get("/summary")
def dashboard_summary(
    _: str = Depends(require_local_admin),
    db: Session = Depends(_session),
):
    return {
        "organizations": db.scalar(select(func.count()).select_from(Organization)) or 0,
        "branches": db.scalar(select(func.count()).select_from(Branch)) or 0,
        "students": db.scalar(select(func.count()).select_from(Student)) or 0,
        "active_students": db.scalar(
            select(func.count()).select_from(Student).where(Student.status == "active")
        ) or 0,
    }


@router.get("/organizations")
def list_organizations(
    _: str = Depends(require_local_admin),
    db: Session = Depends(_session),
):
    rows = db.scalars(select(Organization).order_by(Organization.name)).all()
    return [{"id": row.id, "name": row.name, "code": row.code, "status": row.status} for row in rows]


@router.post("/organizations", status_code=201)
def create_organization(
    payload: OrganizationInput,
    _: str = Depends(require_local_admin),
    db: Session = Depends(_session),
):
    row = Organization(name=payload.name.strip(), code=payload.code.strip(), status="active")
    db.add(row)
    try:
        db.commit()
        db.refresh(row)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Organization code already exists.") from exc
    return {"id": row.id, "name": row.name, "code": row.code, "status": row.status}


@router.get("/branches")
def list_branches(
    organization_id: int = Query(gt=0),
    _: str = Depends(require_local_admin),
    db: Session = Depends(_session),
):
    rows = db.scalars(
        select(Branch).where(Branch.organization_id == organization_id).order_by(Branch.name)
    ).all()
    return [{"id": row.id, "organization_id": row.organization_id, "name": row.name, "code": row.code, "status": row.status} for row in rows]


@router.post("/branches", status_code=201)
def create_branch(
    payload: BranchInput,
    _: str = Depends(require_local_admin),
    db: Session = Depends(_session),
):
    organization = db.get(Organization, payload.organization_id)
    if organization is None:
        raise HTTPException(status_code=404, detail="Organization not found.")
    row = Branch(
        organization_id=organization.id,
        name=payload.name.strip(),
        code=payload.code.strip(),
        status="active",
    )
    db.add(row)
    try:
        db.commit()
        db.refresh(row)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Branch code already exists in this organization.") from exc
    return {"id": row.id, "organization_id": row.organization_id, "name": row.name, "code": row.code, "status": row.status}


@router.get("/students")
def list_students(
    organization_id: int = Query(gt=0),
    branch_id: int | None = Query(default=None, gt=0),
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=100, ge=1, le=200),
    _: str = Depends(require_local_admin),
    db: Session = Depends(_session),
):
    stmt = select(Student).where(Student.organization_id == organization_id)
    if branch_id is not None:
        stmt = stmt.where(Student.branch_id == branch_id)
    if q:
        needle = f"%{q.strip()}%"
        stmt = stmt.where((Student.full_name.ilike(needle)) | (Student.student_code.ilike(needle)))
    rows = db.scalars(stmt.order_by(Student.full_name).limit(limit)).all()
    return [
        {"id": row.id, "organization_id": row.organization_id, "branch_id": row.branch_id,
         "student_code": row.student_code, "full_name": row.full_name, "status": row.status}
        for row in rows
    ]


@router.post("/students", status_code=201)
def create_student(
    payload: StudentInput,
    _: str = Depends(require_local_admin),
    db: Session = Depends(_session),
):
    organization = db.get(Organization, payload.organization_id)
    if organization is None:
        raise HTTPException(status_code=404, detail="Organization not found.")
    if payload.branch_id is not None:
        branch = db.get(Branch, payload.branch_id)
        if branch is None or branch.organization_id != organization.id:
            raise HTTPException(status_code=422, detail="The selected branch does not belong to this organization.")
    row = Student(
        organization_id=organization.id,
        branch_id=payload.branch_id,
        student_code=payload.student_code.strip(),
        full_name=payload.full_name.strip(),
        status="active",
    )
    db.add(row)
    try:
        db.commit()
        db.refresh(row)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Student number already exists in this organization.") from exc
    return {"id": row.id, "organization_id": row.organization_id, "branch_id": row.branch_id,
            "student_code": row.student_code, "full_name": row.full_name, "status": row.status}


@router.patch("/students/{student_id}/status")
def change_student_status(
    student_id: int,
    new_status: Literal["active", "inactive", "graduated", "suspended"],
    _: str = Depends(require_local_admin),
    db: Session = Depends(_session),
):
    row = db.get(Student, student_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    row.status = new_status
    db.commit()
    db.refresh(row)
    return {"id": row.id, "status": row.status}



@router.post("/attendance/gate-events:manual")
def local_manual_gate_event(
    payload: LocalManualGateEventInput,
    username: str = Depends(require_local_admin),
):
    """Record a staff-verified gate event through the loopback-only bootstrap admin."""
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
            SessionLocal,
            command=command,
            actor_id=f"local-admin:{username}",
            actor_type="LOCAL_ADMIN",
            organization_id=payload.organization_id,
            branch_id=payload.branch_id,
        )
        return {
            "manual_event_id": result.manual_event_id,
            "student_id": result.student_id,
            "event_type": result.event_type.value,
            "occurred_at": result.occurred_at,
            "replayed": result.replayed,
        }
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
            detail="Local attendance storage is temporarily unavailable.",
        ) from exc


@router.post("/attendance/gate-state:correct")
def local_correct_gate_state(
    payload: LocalGateStateCorrectionInput,
    username: str = Depends(require_local_admin),
):
    """Correct a gate-state projection through the loopback-only bootstrap admin."""
    command = CorrectGateStateCommand(
        correction_id=payload.correction_id,
        student_id=payload.student_id,
        corrected_state=payload.corrected_state,
        reason=payload.reason,
    )
    try:
        result = correct_gate_state(
            SessionLocal,
            command=command,
            actor_id=f"local-admin:{username}",
            actor_type="LOCAL_ADMIN",
            organization_id=payload.organization_id,
            branch_id=payload.branch_id,
        )
        return {
            "correction_id": result.correction_id,
            "student_id": result.student_id,
            "previous_state": result.previous_state.value,
            "corrected_state": result.corrected_state.value,
            "created_at": result.created_at,
            "replayed": result.replayed,
        }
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
            detail="Local attendance storage is temporarily unavailable.",
        ) from exc


@router.get("/attendance/daily")
def list_daily_attendance(
    day: date | None = Query(default=None),
    organization_id: int | None = Query(default=None, gt=0),
    branch_id: int | None = Query(default=None, gt=0),
    _: str = Depends(require_local_admin),
    db: Session = Depends(_session),
):
    """Return gate movements for one Khartoum-local calendar day."""
    local_tz = KHARTOUM_TZ
    selected_day = day or datetime.now(local_tz).date()
    start_local = datetime.combine(selected_day, time.min, tzinfo=local_tz)
    end_local = datetime.combine(selected_day, time.max, tzinfo=local_tz)
    # SQLite stores DateTime(timezone=True) as UTC-naive values in this prototype.
    start_utc = start_local.astimezone(timezone.utc).replace(tzinfo=None)
    end_utc = end_local.astimezone(timezone.utc).replace(tzinfo=None)

    stmt = (
        select(GateAttendanceEvent, Student)
        .join(
            Student,
            and_(
                Student.id == GateAttendanceEvent.student_id,
                Student.organization_id == GateAttendanceEvent.organization_id,
                Student.branch_id == GateAttendanceEvent.branch_id,
            ),
        )
        .where(
            GateAttendanceEvent.occurred_at >= start_utc,
            GateAttendanceEvent.occurred_at <= end_utc,
        )
        .order_by(GateAttendanceEvent.occurred_at.desc())
    )
    if organization_id is not None:
        stmt = stmt.where(GateAttendanceEvent.organization_id == organization_id)
    if branch_id is not None:
        stmt = stmt.where(GateAttendanceEvent.branch_id == branch_id)

    rows = db.execute(stmt).all()
    return {
        "day": selected_day.isoformat(),
        "timezone": "Africa/Khartoum",
        "count": len(rows),
        "events": [
            {
                "event_id": event.event_id,
                "student_id": event.student_id,
                "student_code": student.student_code,
                "student_name": student.full_name,
                "organization_id": event.organization_id,
                "branch_id": event.branch_id,
                "event_type": event.event_type,
                "occurred_at": (
                    event.occurred_at.replace(tzinfo=timezone.utc)
                    if event.occurred_at.tzinfo is None
                    else event.occurred_at
                ).astimezone(local_tz).isoformat(),
                "device_id": event.device_id,
                "attendance_point_id": event.attendance_point_id,
            }
            for event, student in rows
        ],
    }


@router.get("/attendance/states")
def list_gate_states(
    organization_id: int = Query(gt=0),
    branch_id: int = Query(gt=0),
    _: str = Depends(require_local_admin),
    db: Session = Depends(_session),
):
    """Return the current inside/outside projection for active students in a branch."""
    rows = db.execute(
        select(Student, GateAttendanceState)
        .outerjoin(
            GateAttendanceState,
            and_(
                GateAttendanceState.student_id == Student.id,
                GateAttendanceState.organization_id == Student.organization_id,
                GateAttendanceState.branch_id == Student.branch_id,
            ),
        )
        .where(
            Student.organization_id == organization_id,
            Student.branch_id == branch_id,
            Student.status == "active",
        )
        .order_by(Student.full_name)
    ).all()

    return [
        {
            "student_id": student.id,
            "student_code": student.student_code,
            "student_name": student.full_name,
            "state": state.state if state is not None else "OUTSIDE",
            "last_event_at": (
                (
                    state.last_event_at.replace(tzinfo=timezone.utc)
                    if state.last_event_at.tzinfo is None
                    else state.last_event_at
                ).astimezone(KHARTOUM_TZ).isoformat()
                if state and state.last_event_at else None
            ),
            "last_event_id": state.last_event_id if state else None,
        }
        for student, state in rows
    ]
