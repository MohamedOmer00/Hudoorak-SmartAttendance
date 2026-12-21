from __future__ import annotations

import os
import secrets
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models import (
    Branch,
    Organization,
    Student,
    GateAttendanceEvent,
    GateAttendanceState,
    AttendancePoint,
    AttendanceDevice,
)

from backend.modules.attendance.application.device_provisioning import (
    DeviceProvisioningError,
    create_attendance_point,
    issue_device_credential,
)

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

class AttendancePointInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_id: int = Field(gt=0)
    branch_id: int = Field(gt=0)
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)


class AttendanceDeviceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_id: int = Field(gt=0)
    branch_id: int = Field(gt=0)
    attendance_point_id: str = Field(min_length=1, max_length=100)

    allows_entry: bool = True
    allows_exit: bool = True

    expires_at: datetime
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
# ============================================================
# Attendance Points
# ============================================================

@router.get("/attendance/points")
def list_attendance_points(
    organization_id: int = Query(gt=0),
    branch_id: int = Query(gt=0),
    _: str = Depends(require_local_admin),
    db: Session = Depends(_session),
):
    rows = db.scalars(
        select(AttendancePoint)
        .where(
            AttendancePoint.organization_id == organization_id,
            AttendancePoint.branch_id == branch_id,
        )
        .order_by(AttendancePoint.code)
    ).all()

    return [
        {
            "attendance_point_id": row.attendance_point_id,
            "organization_id": row.organization_id,
            "branch_id": row.branch_id,
            "code": row.code,
            "name": row.name,
            "status": row.status,
        }
        for row in rows
    ]


@router.post("/attendance/points", status_code=201)
def create_local_attendance_point(
    payload: AttendancePointInput,
    username: str = Depends(require_local_admin),
    db: Session = Depends(_session),
):
    try:
        point = create_attendance_point(
            db,
            organization_id=payload.organization_id,
            branch_id=payload.branch_id,
            code=payload.code,
            name=payload.name,
            actor_id=username,
        )

        db.commit()
        db.refresh(point)

    except DeviceProvisioningError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Attendance point code already exists in this branch.",
        ) from exc

    return {
        "attendance_point_id": point.attendance_point_id,
        "organization_id": point.organization_id,
        "branch_id": point.branch_id,
        "code": point.code,
        "name": point.name,
        "status": point.status,
    }


# ============================================================
# Attendance Devices
# ============================================================

@router.get("/attendance/devices")
def list_attendance_devices(
    organization_id: int = Query(gt=0),
    branch_id: int = Query(gt=0),
    _: str = Depends(require_local_admin),
    db: Session = Depends(_session),
):
    rows = db.scalars(
        select(AttendanceDevice)
        .where(
            AttendanceDevice.organization_id == organization_id,
            AttendanceDevice.branch_id == branch_id,
        )
        .order_by(AttendanceDevice.created_at.desc())
    ).all()

    return [
        {
            "device_id": row.device_id,
            "organization_id": row.organization_id,
            "branch_id": row.branch_id,
            "attendance_point_id": row.attendance_point_id,
            "status": row.status,
            "allows_entry": row.allows_entry,
            "allows_exit": row.allows_exit,
            "credential_version": row.credential_version,
            "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        }
        for row in rows
    ]


@router.post("/attendance/devices", status_code=201)
def create_local_attendance_device(
    payload: AttendanceDeviceInput,
    username: str = Depends(require_local_admin),
    db: Session = Depends(_session),
):
    try:
        credential = issue_device_credential(
            db,
            organization_id=payload.organization_id,
            branch_id=payload.branch_id,
            attendance_point_id=payload.attendance_point_id,
            actor_id=username,
            allows_entry=payload.allows_entry,
            allows_exit=payload.allows_exit,
            expires_at=payload.expires_at,
        )

        db.commit()

    except DeviceProvisioningError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Device could not be registered.",
        ) from exc

    return {
        "device_id": credential.device_id,
        "token": credential.token,
        "credential_version": credential.credential_version,
        "message": (
            "Save this token now. It will not be displayed again."
        ),
    }