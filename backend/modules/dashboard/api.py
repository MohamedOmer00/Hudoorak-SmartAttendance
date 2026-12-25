from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from inspect import isawaitable

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select

from backend.database import SessionLocal
from backend.models.attendance_device import AttendanceDevice
from backend.models.attendance_point import AttendancePoint
from backend.models.branch import Branch
from backend.models.gate_attendance import GateAttendanceEvent, GateAttendanceState
from backend.models.organization import Organization
from backend.models.student import Student
from backend.modules.attendance.api import AttendanceAdminPrincipal


router = APIRouter(
    prefix="/api/v1/admin/dashboard",
    tags=["Administration - Dashboard"],
)

# Reuse the existing bootstrap permissions; no new permission or migration.
DASHBOARD_PERMISSIONS = frozenset({
    "attendance.points.manage",
    "attendance.devices.manage",
    "retention.holds.manage",
    "attendance.gate.correct",
    "attendance.gate.manual",
    "roles.assign",
    "identity.users.manage",
    "identity.memberships.manage",
    "academic.structure.manage",
    "academic.students.manage",
    "academic.enrollments.manage",
    "academic.courses.manage",
    "academic.schedule.manage",
    "academic.lecture_attendance.manual",
})
KHARTOUM_TZ = timezone(timedelta(hours=2), name="Africa/Khartoum")


async def _dashboard_principal(request: Request) -> AttendanceAdminPrincipal:
    resolver = getattr(request.app.state, "attendance_admin_authorizer", None)
    if resolver is None:
        raise HTTPException(
            status_code=503,
            detail="Administrative identity and authorization are not configured.",
        )

    principal = resolver(request)
    if isawaitable(principal):
        principal = await principal

    if not isinstance(principal, AttendanceAdminPrincipal):
        raise HTTPException(status_code=401, detail="Administrative authentication is required.")

    if not principal.permissions.intersection(DASHBOARD_PERMISSIONS):
        raise HTTPException(
            status_code=403,
            detail="This account has no permission to open the administration dashboard.",
        )

    return principal


def _require_permission(principal: AttendanceAdminPrincipal, permission: str) -> None:
    if permission not in principal.permissions:
        raise HTTPException(
            status_code=403,
            detail=f"The {permission} permission is required.",
        )


@router.get("/summary")
def dashboard_summary(
    principal: AttendanceAdminPrincipal = Depends(_dashboard_principal),
):
    local_now = datetime.now(KHARTOUM_TZ)
    start_utc = datetime.combine(
        local_now.date(), time.min, tzinfo=KHARTOUM_TZ
    ).astimezone(timezone.utc).replace(tzinfo=None)
    end_utc = datetime.combine(
        local_now.date() + timedelta(days=1), time.min, tzinfo=KHARTOUM_TZ
    ).astimezone(timezone.utc).replace(tzinfo=None)

    with SessionLocal() as db:
        organization = db.get(Organization, principal.organization_id)
        branch = db.get(Branch, principal.branch_id)
        if organization is None or branch is None:
            raise HTTPException(status_code=403, detail="The active organization context is unavailable.")

        def count(statement) -> int:
            return int(db.scalar(statement) or 0)

        metrics = {}

        if "academic.students.manage" in principal.permissions:
            metrics["students"] = count(
                select(func.count()).select_from(Student).where(
                    Student.organization_id == principal.organization_id,
                    Student.branch_id == principal.branch_id,
                )
            )
            metrics["active_students"] = count(
                select(func.count()).select_from(Student).where(
                    Student.organization_id == principal.organization_id,
                    Student.branch_id == principal.branch_id,
                    Student.status == "active",
                )
            )

        if "attendance.points.manage" in principal.permissions:
            metrics["attendance_points"] = count(
                select(func.count()).select_from(AttendancePoint).where(
                    AttendancePoint.organization_id == principal.organization_id,
                    AttendancePoint.branch_id == principal.branch_id,
                )
            )

        if "attendance.devices.manage" in principal.permissions:
            metrics["active_devices"] = count(
                select(func.count()).select_from(AttendanceDevice).where(
                    AttendanceDevice.organization_id == principal.organization_id,
                    AttendanceDevice.branch_id == principal.branch_id,
                    AttendanceDevice.status == "active",
                )
            )

        if principal.permissions.intersection({
            "attendance.gate.correct",
            "attendance.gate.manual",
        }):
            metrics["inside_now"] = count(
                select(func.count()).select_from(GateAttendanceState).where(
                    GateAttendanceState.organization_id == principal.organization_id,
                    GateAttendanceState.branch_id == principal.branch_id,
                    GateAttendanceState.state == "INSIDE",
                )
            )
            metrics["today_entries"] = count(
                select(func.count()).select_from(GateAttendanceEvent).where(
                    GateAttendanceEvent.organization_id == principal.organization_id,
                    GateAttendanceEvent.branch_id == principal.branch_id,
                    GateAttendanceEvent.event_type == "ENTRY",
                    GateAttendanceEvent.occurred_at >= start_utc,
                    GateAttendanceEvent.occurred_at < end_utc,
                )
            )
            metrics["today_exits"] = count(
                select(func.count()).select_from(GateAttendanceEvent).where(
                    GateAttendanceEvent.organization_id == principal.organization_id,
                    GateAttendanceEvent.branch_id == principal.branch_id,
                    GateAttendanceEvent.event_type == "EXIT",
                    GateAttendanceEvent.occurred_at >= start_utc,
                    GateAttendanceEvent.occurred_at < end_utc,
                )
            )

        return {
            "organization": {"id": organization.id, "name": organization.name, "code": organization.code},
            "branch": {"id": branch.id, "name": branch.name, "code": branch.code},
            "date": local_now.date().isoformat(),
            "timezone": "Africa/Khartoum",
            "metrics": metrics,
            "permissions": sorted(principal.permissions),
        }


@router.get("/points")
def list_dashboard_points(
    principal: AttendanceAdminPrincipal = Depends(_dashboard_principal),
):
    _require_permission(principal, "attendance.points.manage")
    with SessionLocal() as db:
        rows = db.scalars(
            select(AttendancePoint)
            .where(
                AttendancePoint.organization_id == principal.organization_id,
                AttendancePoint.branch_id == principal.branch_id,
            )
            .order_by(AttendancePoint.code)
        ).all()
        return [
            {"attendance_point_id": row.attendance_point_id, "code": row.code,
             "name": row.name, "status": row.status}
            for row in rows
        ]


@router.get("/devices")
def list_dashboard_devices(
    principal: AttendanceAdminPrincipal = Depends(_dashboard_principal),
):
    _require_permission(principal, "attendance.devices.manage")
    with SessionLocal() as db:
        rows = db.scalars(
            select(AttendanceDevice)
            .where(
                AttendanceDevice.organization_id == principal.organization_id,
                AttendanceDevice.branch_id == principal.branch_id,
            )
            .order_by(AttendanceDevice.created_at.desc())
        ).all()
        return [
            {
                "device_id": row.device_id,
                "attendance_point_id": row.attendance_point_id,
                "status": row.status,
                "allows_entry": row.allows_entry,
                "allows_exit": row.allows_exit,
                "credential_version": row.credential_version,
                "expires_at": row.expires_at.isoformat() if row.expires_at else None,
            }
            for row in rows
        ]
