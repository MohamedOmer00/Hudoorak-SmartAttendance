from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import SessionLocal
from backend.models.academic import (
    AcademicGroup, AcademicTerm, AcademicYear, Department, Faculty,
    Specialization, StudentTermEnrollment, StudyLevel,
)
from backend.models.branch import Branch
from backend.models.student import Student
from backend.modules.attendance.api import AttendanceAdminPrincipal, _require_admin_permission

router = APIRouter(prefix="/api/v1/admin/academic", tags=["Administration - Academic Structure"])
_admin = _require_admin_permission("roles.assign")

RESOURCES = {
    "faculties": Faculty,
    "departments": Department,
    "specializations": Specialization,
    "years": AcademicYear,
    "terms": AcademicTerm,
    "levels": StudyLevel,
    "groups": AcademicGroup,
}
RESOURCE_FIELDS = {
    "faculties": {"code", "name", "status"},
    "departments": {"faculty_id", "code", "name", "status"},
    "specializations": {"department_id", "code", "name", "status"},
    "years": {"code", "name", "starts_on", "ends_on", "status"},
    "terms": {"academic_year_id", "code", "name", "starts_on", "ends_on", "status"},
    "levels": {"specialization_id", "code", "name", "sequence_no", "status"},
    "groups": {"branch_id", "academic_year_id", "specialization_id", "study_level_id", "code", "name", "status"},
}


class AcademicResourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    faculty_id: int | None = None
    department_id: int | None = None
    specialization_id: int | None = None
    branch_id: int | None = None
    academic_year_id: int | None = None
    study_level_id: int | None = None
    code: str | None = Field(default=None, min_length=1, max_length=50)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    starts_on: date | None = None
    ends_on: date | None = None
    sequence_no: int | None = Field(default=None, ge=1)
    status: str | None = None


class EnrollmentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_id: int
    academic_term_id: int
    academic_group_id: int


def _data(row: Any) -> dict:
    names = {
        Faculty: ("id", "organization_id", "code", "name", "status"),
        Department: ("id", "organization_id", "faculty_id", "code", "name", "status"),
        Specialization: ("id", "organization_id", "department_id", "code", "name", "status"),
        AcademicYear: ("id", "organization_id", "code", "name", "starts_on", "ends_on", "status"),
        AcademicTerm: ("id", "organization_id", "academic_year_id", "code", "name", "starts_on", "ends_on", "status"),
        StudyLevel: ("id", "organization_id", "specialization_id", "code", "name", "sequence_no", "status"),
        AcademicGroup: ("id", "organization_id", "branch_id", "academic_year_id", "specialization_id", "study_level_id", "code", "name", "status"),
        StudentTermEnrollment: ("id", "organization_id", "branch_id", "student_id", "academic_term_id", "academic_group_id", "status"),
    }[type(row)]
    out = {}
    for key in names:
        value = getattr(row, key)
        out[key] = value.isoformat() if isinstance(value, date) else value
    return out


def _active_branch(db, actor):
    branch = db.scalar(select(Branch).where(
        Branch.id == actor.branch_id,
        Branch.organization_id == actor.organization_id,
        Branch.status == "active",
    ))
    if branch is None:
        raise HTTPException(status_code=403, detail="الفرع الحالي غير نشط أو خارج نطاق المؤسسة.")


def _validate_resource(db, kind: str, values: dict, actor):
    org = actor.organization_id
    if kind == "departments":
        parent = db.scalar(select(Faculty).where(Faculty.id == values.get("faculty_id"), Faculty.organization_id == org))
        if parent is None: raise HTTPException(422, "الكلية غير موجودة في المؤسسة الحالية.")
    elif kind == "specializations":
        parent = db.scalar(select(Department).where(Department.id == values.get("department_id"), Department.organization_id == org))
        if parent is None: raise HTTPException(422, "القسم غير موجود في المؤسسة الحالية.")
    elif kind == "terms":
        year = db.scalar(select(AcademicYear).where(AcademicYear.id == values.get("academic_year_id"), AcademicYear.organization_id == org))
        if year is None: raise HTTPException(422, "السنة الأكاديمية غير موجودة.")
        if year.status == "frozen": raise HTTPException(409, "السنة الأكاديمية مجمدة ولا تقبل تعديلات على فصولها.")
        starts_on = values.get("starts_on")
        ends_on = values.get("ends_on")
        if starts_on and ends_on and (starts_on < year.starts_on or ends_on > year.ends_on):
            raise HTTPException(422, "يجب أن تقع تواريخ الفصل بالكامل داخل حدود السنة الأكاديمية.")
        if starts_on and starts_on < year.starts_on:
            raise HTTPException(422, "بداية الفصل تسبق بداية السنة الأكاديمية.")
        if ends_on and ends_on > year.ends_on:
            raise HTTPException(422, "نهاية الفصل تتجاوز نهاية السنة الأكاديمية.")
    elif kind == "levels":
        parent = db.scalar(select(Specialization).where(Specialization.id == values.get("specialization_id"), Specialization.organization_id == org))
        if parent is None: raise HTTPException(422, "التخصص غير موجود في المؤسسة الحالية.")
    elif kind == "groups":
        _active_branch(db, actor)
        branch_id = values.get("branch_id", actor.branch_id)
        if branch_id != actor.branch_id: raise HTTPException(403, "لا يمكن إنشاء مجموعة خارج الفرع النشط.")
        year = db.scalar(select(AcademicYear).where(AcademicYear.id == values.get("academic_year_id"), AcademicYear.organization_id == org))
        spec = db.scalar(select(Specialization).where(Specialization.id == values.get("specialization_id"), Specialization.organization_id == org))
        level = db.scalar(select(StudyLevel).where(StudyLevel.id == values.get("study_level_id"), StudyLevel.organization_id == org, StudyLevel.specialization_id == values.get("specialization_id")))
        if year is None or spec is None or level is None: raise HTTPException(422, "السنة أو التخصص أو المستوى غير متوافق مع المؤسسة الحالية.")
        if year.status == "frozen": raise HTTPException(409, "لا يمكن تعديل مجموعات سنة أكاديمية مجمدة.")
        values["branch_id"] = branch_id
    for date_key in ("starts_on", "ends_on"):
        if date_key in values and values[date_key] is not None and isinstance(values[date_key], str):
            values[date_key] = date.fromisoformat(values[date_key])
    if kind in ("years", "terms") and values.get("starts_on") and values.get("ends_on") and values["ends_on"] <= values["starts_on"]:
        raise HTTPException(422, "تاريخ النهاية يجب أن يكون بعد تاريخ البداية.")


@router.get("/resources/{kind}")
def list_resources(kind: str, actor: AttendanceAdminPrincipal = Depends(_admin)):
    model = RESOURCES.get(kind)
    if model is None: raise HTTPException(404, "نوع المورد الأكاديمي غير معروف.")
    with SessionLocal() as db:
        stmt = select(model).where(model.organization_id == actor.organization_id)
        if model is AcademicGroup: stmt = stmt.where(model.branch_id == actor.branch_id)
        rows = db.scalars(stmt.order_by(model.id)).all()
        return {"items": [_data(row) for row in rows]}


@router.post("/resources/{kind}", status_code=201)
def create_resource(kind: str, payload: AcademicResourceInput, actor: AttendanceAdminPrincipal = Depends(_admin)):
    model = RESOURCES.get(kind)
    if model is None: raise HTTPException(404, "نوع المورد الأكاديمي غير معروف.")
    values = payload.model_dump(exclude_unset=True)
    if not set(values).issubset(RESOURCE_FIELDS[kind]): raise HTTPException(422, "حقول غير مسموح بها لهذا النوع.")
    required = {
        "faculties": {"code", "name"}, "departments": {"faculty_id", "code", "name"},
        "specializations": {"department_id", "code", "name"}, "years": {"code", "name", "starts_on", "ends_on"},
        "terms": {"academic_year_id", "code", "name", "starts_on", "ends_on"},
        "levels": {"specialization_id", "code", "name", "sequence_no"},
        "groups": {"academic_year_id", "specialization_id", "study_level_id", "code", "name"},
    }[kind]
    if not required.issubset(values): raise HTTPException(422, {"missing_fields": sorted(required - set(values))})
    status = values.get("status", "planned" if kind in ("years", "terms") else "active")
    allowed_status = {
        "faculties": {"active", "inactive"}, "departments": {"active", "inactive"},
        "specializations": {"active", "inactive"}, "years": {"planned", "active", "frozen", "completed"},
        "terms": {"planned", "active", "frozen", "completed"}, "levels": {"active", "inactive"},
        "groups": {"active", "inactive", "archived"},
    }[kind]
    if status not in allowed_status: raise HTTPException(422, "حالة المورد غير صالحة.")
    values["status"] = status
    try:
        with SessionLocal.begin() as db:
            _validate_resource(db, kind, values, actor)
            row = model(organization_id=actor.organization_id, **values)
            db.add(row); db.flush()
            return _data(row)
    except IntegrityError as exc:
        raise HTTPException(409, "تعارض في رمز المورد أو في العلاقات الأكاديمية المحددة.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر حفظ المورد الأكاديمي.") from exc


@router.patch("/resources/{kind}/{resource_id}")
def update_resource(kind: str, resource_id: int, payload: AcademicResourceInput, actor: AttendanceAdminPrincipal = Depends(_admin)):
    model = RESOURCES.get(kind)
    if model is None: raise HTTPException(404, "نوع المورد الأكاديمي غير معروف.")
    values = payload.model_dump(exclude_unset=True)
    if not values or not set(values).issubset(RESOURCE_FIELDS[kind]): raise HTTPException(422, "لا توجد حقول صالحة للتحديث.")
    if "status" in values:
        allowed = {
            "faculties": {"active", "inactive"}, "departments": {"active", "inactive"},
            "specializations": {"active", "inactive"}, "years": {"planned", "active", "frozen", "completed"},
            "terms": {"planned", "active", "frozen", "completed"}, "levels": {"active", "inactive"},
            "groups": {"active", "inactive", "archived"},
        }[kind]
        if values["status"] not in allowed: raise HTTPException(422, "حالة المورد غير صالحة.")
    try:
        with SessionLocal.begin() as db:
            row = db.scalar(select(model).where(model.id == resource_id, model.organization_id == actor.organization_id))
            if row is None or (model is AcademicGroup and row.branch_id != actor.branch_id):
                raise HTTPException(404, "المورد غير موجود في النطاق الحالي.")
            if kind == "terms" and row.status == "frozen":
                raise HTTPException(409, "الفصل الدراسي مجمد؛ لا يمكن تعديل بياناته أو حالته.")
            if kind == "years" and row.status == "frozen":
                raise HTTPException(409, "السنة الأكاديمية مجمدة؛ لا يمكن تعديل بياناتها أو حالتها.")
            if kind in ("years", "terms", "groups"):
                year_id = row.id if kind == "years" else row.academic_year_id
                year = db.scalar(select(AcademicYear).where(AcademicYear.id == year_id, AcademicYear.organization_id == actor.organization_id))
                if year and year.status == "frozen":
                    raise HTTPException(409, "السنة الأكاديمية مجمدة؛ التعديلات غير مسموحة.")
            merged = {**{k: getattr(row, k) for k in RESOURCE_FIELDS[kind] if hasattr(row, k)}, **values}
            _validate_resource(db, kind, merged, actor)
            for key, value in values.items(): setattr(row, key, value)
            db.flush()
            return _data(row)
    except IntegrityError as exc:
        raise HTTPException(409, "التعديل يتعارض مع قيد أكاديمي قائم.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر تحديث المورد الأكاديمي.") from exc


@router.get("/enrollments")
def list_enrollments(term_id: int | None = None, actor: AttendanceAdminPrincipal = Depends(_admin)):
    with SessionLocal() as db:
        stmt = select(StudentTermEnrollment).where(
            StudentTermEnrollment.organization_id == actor.organization_id,
            StudentTermEnrollment.branch_id == actor.branch_id,
        )
        if term_id is not None: stmt = stmt.where(StudentTermEnrollment.academic_term_id == term_id)
        return {"items": [_data(x) for x in db.scalars(stmt.order_by(StudentTermEnrollment.id.desc())).all()]}


@router.post("/enrollments", status_code=201)
def enroll_student(payload: EnrollmentInput, actor: AttendanceAdminPrincipal = Depends(_admin)):
    try:
        with SessionLocal.begin() as db:
            _active_branch(db, actor)
            student = db.scalar(select(Student).where(
                Student.id == payload.student_id,
                Student.organization_id == actor.organization_id,
                Student.branch_id == actor.branch_id,
            ))
            term = db.scalar(select(AcademicTerm).where(
                AcademicTerm.id == payload.academic_term_id,
                AcademicTerm.organization_id == actor.organization_id,
            ))
            group = db.scalar(select(AcademicGroup).where(
                AcademicGroup.id == payload.academic_group_id,
                AcademicGroup.organization_id == actor.organization_id,
                AcademicGroup.branch_id == actor.branch_id,
            ))
            if student is None: raise HTTPException(404, "الطالب غير موجود في الفرع الحالي.")
            if term is None or group is None: raise HTTPException(422, "الفصل أو المجموعة غير موجودة في النطاق الحالي.")
            year = db.scalar(select(AcademicYear).where(
                AcademicYear.id == term.academic_year_id,
                AcademicYear.organization_id == actor.organization_id,
            ))
            if year is None:
                raise HTTPException(422, "السنة الأكاديمية المرتبطة بالفصل غير موجودة.")
            if year.status not in {"planned", "active"} or term.status not in {"planned", "active"}:
                raise HTTPException(409, "التسجيل متاح فقط في سنة وفصل بحالة مخطط أو نشط.")
            if term.starts_on < year.starts_on or term.ends_on > year.ends_on:
                raise HTTPException(409, "تواريخ الفصل الدراسي لا تقع داخل حدود السنة الأكاديمية.")
            if group.academic_year_id != term.academic_year_id:
                raise HTTPException(422, "المجموعة والفصل لا يتبعان السنة الأكاديمية نفسها.")
            if group.status != "active" or student.status != "active":
                raise HTTPException(409, "لا يمكن تسجيل طالب أو مجموعة غير نشطة.")
            row = StudentTermEnrollment(
                organization_id=actor.organization_id, branch_id=actor.branch_id,
                student_id=student.id, academic_term_id=term.id,
                academic_group_id=group.id, status="enrolled",
            )
            db.add(row); db.flush()
            return _data(row)
    except IntegrityError as exc:
        raise HTTPException(409, "يوجد تسجيل سابق لهذا الطالب في الفصل الدراسي المحدد.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر إنشاء التسجيل الأكاديمي.") from exc
