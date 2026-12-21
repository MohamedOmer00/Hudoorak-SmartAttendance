from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import SessionLocal
from backend.models.branch import Branch
from backend.models.student import Student
from backend.modules.attendance.api import AttendanceAdminPrincipal, _require_admin_permission

router = APIRouter(prefix="/api/v1/admin/students", tags=["Administration - Students"])

# Until the dedicated academic permission catalogue is introduced, student
# administration is restricted to the existing delegated administration grant.
_admin = _require_admin_permission("roles.assign")


class StudentCreateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_code: str = Field(min_length=1, max_length=64)
    full_name: str = Field(min_length=2, max_length=200)


class StudentUpdateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_code: str = Field(min_length=1, max_length=64)
    full_name: str = Field(min_length=2, max_length=200)
    status: str = Field(pattern="^(active|inactive|graduated|suspended)$")


def _out(s: Student) -> dict:
    return {
        "id": s.id,
        "organization_id": s.organization_id,
        "branch_id": s.branch_id,
        "student_code": s.student_code,
        "full_name": s.full_name,
        "status": s.status,
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }


def _ensure_branch(db, actor: AttendanceAdminPrincipal) -> None:
    branch = db.scalar(select(Branch).where(
        Branch.id == actor.branch_id,
        Branch.organization_id == actor.organization_id,
        Branch.status == "active",
    ))
    if branch is None:
        raise HTTPException(status_code=403, detail="السياق المؤسسي أو الفرع غير نشط.")


@router.get("")
def list_students(
    search: str | None = Query(default=None, max_length=200),
    status: str | None = Query(default=None, pattern="^(active|inactive|graduated|suspended)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: AttendanceAdminPrincipal = Depends(_admin),
):
    with SessionLocal() as db:
        _ensure_branch(db, actor)
        stmt = select(Student).where(
            Student.organization_id == actor.organization_id,
            Student.branch_id == actor.branch_id,
        )
        if status:
            stmt = stmt.where(Student.status == status)
        if search:
            term = "%" + search.strip() + "%"
            stmt = stmt.where(or_(Student.student_code.ilike(term), Student.full_name.ilike(term)))
        total = db.scalar(select(__import__("sqlalchemy").func.count()).select_from(stmt.subquery())) or 0
        rows = db.scalars(stmt.order_by(Student.id.desc()).limit(limit).offset(offset)).all()
        return {"items": [_out(s) for s in rows], "total": total, "limit": limit, "offset": offset}


@router.post("", status_code=201)
def create_student(
    payload: StudentCreateInput,
    actor: AttendanceAdminPrincipal = Depends(_admin),
):
    try:
        with SessionLocal.begin() as db:
            _ensure_branch(db, actor)
            student = Student(
                organization_id=actor.organization_id,
                branch_id=actor.branch_id,
                student_code=payload.student_code.strip(),
                full_name=payload.full_name.strip(),
                status="active",
            )
            db.add(student)
            db.flush()
            return _out(student)
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="الرقم الطلابي مستخدم مسبقاً داخل المؤسسة.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="تعذر حفظ سجل الطالب.") from exc


@router.patch("/{student_id}")
def update_student(
    student_id: int,
    payload: StudentUpdateInput,
    actor: AttendanceAdminPrincipal = Depends(_admin),
):
    try:
        with SessionLocal.begin() as db:
            student = db.scalar(select(Student).where(
                Student.id == student_id,
                Student.organization_id == actor.organization_id,
                Student.branch_id == actor.branch_id,
            ))
            if student is None:
                raise HTTPException(status_code=404, detail="الطالب غير موجود في الفرع الحالي.")
            student.student_code = payload.student_code.strip()
            student.full_name = payload.full_name.strip()
            student.status = payload.status
            db.flush()
            return _out(student)
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="الرقم الطلابي مستخدم مسبقاً داخل المؤسسة.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="تعذر تحديث سجل الطالب.") from exc


@router.post(":import-csv")
async def import_students_csv(
    file: UploadFile = File(...),
    actor: AttendanceAdminPrincipal = Depends(_admin),
):
    if (file.content_type or "").lower() not in {
        "text/csv", "application/csv", "application/vnd.ms-excel", "text/plain"
    }:
        raise HTTPException(status_code=415, detail="ارفع ملف CSV فقط.")
    raw = await file.read(2 * 1024 * 1024 + 1)
    await file.close()
    if len(raw) > 2 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="حجم ملف CSV يتجاوز 2 ميغابايت.")
    try:
        text = raw.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        required = {"student_code", "full_name"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise HTTPException(status_code=422, detail="يجب أن يحتوي CSV على العمودين student_code و full_name.")
        rows = list(reader)
        if not rows or len(rows) > 1000:
            raise HTTPException(status_code=422, detail="يجب أن يحتوي الملف على 1 إلى 1000 طالب.")
        prepared = []
        seen = set()
        for index, row in enumerate(rows, start=2):
            code = (row.get("student_code") or "").strip()
            name = (row.get("full_name") or "").strip()
            if not code or not name or len(code) > 64 or len(name) > 200:
                raise HTTPException(status_code=422, detail=f"بيانات غير صالحة في الصف {index}.")
            if code in seen:
                raise HTTPException(status_code=422, detail=f"الرقم الطلابي مكرر داخل الملف في الصف {index}.")
            seen.add(code)
            prepared.append((code, name))
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=422, detail="يجب حفظ الملف بترميز UTF-8.") from exc

    try:
        with SessionLocal.begin() as db:
            _ensure_branch(db, actor)
            existing = set(db.scalars(select(Student.student_code).where(
                Student.organization_id == actor.organization_id,
                Student.student_code.in_([code for code, _ in prepared]),
            )).all())
            duplicates = sorted(existing)
            if duplicates:
                raise HTTPException(status_code=409, detail={
                    "message": "توجد أرقام طلابية مسجلة مسبقاً؛ لم يتم استيراد أي صف.",
                    "duplicate_student_codes": duplicates[:50],
                })
            db.add_all([
                Student(
                    organization_id=actor.organization_id,
                    branch_id=actor.branch_id,
                    student_code=code,
                    full_name=name,
                    status="active",
                )
                for code, name in prepared
            ])
            db.flush()
            return {"imported": len(prepared), "branch_id": actor.branch_id}
    except HTTPException:
        raise
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="تعارض في أرقام الطلاب؛ لم يتم استيراد الملف.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="تعذر استيراد سجلات الطلاب.") from exc
