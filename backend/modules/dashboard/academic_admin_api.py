from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import SessionLocal
from backend.models.academic import (
    AcademicGroup, AcademicStage, AcademicTerm, AcademicYear, Department, Faculty,
    Specialization, StudentTermEnrollment, StudentEnrollmentStatusEvent, StudyLevel, StudyLevelStage,
)
from backend.models.branch import Branch
from backend.models.courses import CourseOffering, CourseOfferingGroup, StudentCourseEnrollment
from backend.models.student import Student
from backend.modules.courses.enrollment_sync import sync_course_enrollments
from backend.modules.attendance.api import AttendanceAdminPrincipal, _require_admin_permission

router = APIRouter(prefix="/api/v1/admin/academic", tags=["Administration - Academic Structure"])
_structure_admin = _require_admin_permission("academic.structure.manage")
_enrollments_admin = _require_admin_permission("academic.enrollments.manage")

RESOURCES = {
    "faculties": Faculty,
    "departments": Department,
    "specializations": Specialization,
    "years": AcademicYear,
    "stages": AcademicStage,
    "terms": AcademicTerm,
    "levels": StudyLevel,
    "groups": AcademicGroup,
}
RESOURCE_FIELDS = {
    "faculties": {"code", "name", "status"},
    "departments": {"faculty_id", "code", "name", "status"},
    "specializations": {"department_id", "code", "name", "status"},
    "years": {"code", "name", "starts_on", "ends_on", "status"},
    "stages": {"code", "name", "sequence_no", "status"},
    "terms": {"academic_year_id", "academic_stage_id", "code", "name", "starts_on", "ends_on", "status"},
    "levels": {"specialization_id", "academic_stage_id", "code", "name", "status"},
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
    academic_stage_id: int | None = Field(default=None, gt=0)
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


class EnrollmentReasonInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=3, max_length=500)


class EnrollmentTransferInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    academic_group_id: int
    reason: str = Field(min_length=3, max_length=500)


def _data(row: Any) -> dict:
    names = {
        Faculty: ("id", "organization_id", "code", "name", "status"),
        Department: ("id", "organization_id", "faculty_id", "code", "name", "status"),
        Specialization: ("id", "organization_id", "department_id", "code", "name", "status"),
        AcademicYear: ("id", "organization_id", "code", "name", "starts_on", "ends_on", "status"),
        AcademicStage: ("id", "organization_id", "code", "name", "sequence_no", "status"),
        AcademicTerm: ("id", "organization_id", "academic_year_id", "academic_stage_id", "code", "name", "starts_on", "ends_on", "status"),
        StudyLevel: ("id", "organization_id", "specialization_id", "academic_stage_id", "code", "name", "sequence_no", "status"),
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


def _validate_resource(db, kind: str, values: dict, actor, exclude_id: int | None = None):
    org = actor.organization_id
    if kind == "departments":
        parent = db.scalar(select(Faculty).where(Faculty.id == values.get("faculty_id"), Faculty.organization_id == org))
        if parent is None: raise HTTPException(422, "الكلية غير موجودة في المؤسسة الحالية.")
    elif kind == "specializations":
        parent = db.scalar(select(Department).where(Department.id == values.get("department_id"), Department.organization_id == org))
        if parent is None: raise HTTPException(422, "القسم غير موجود في المؤسسة الحالية.")
    elif kind == "stages":
        if values.get("sequence_no", 0) < 1:
            raise HTTPException(422, "ترتيب المستوى المشترك يجب أن يكون رقمًا موجبًا.")
        if values.get("code") is not None and len(values["code"]) > 30:
            raise HTTPException(422, "رمز المستوى المشترك يجب ألا يتجاوز 30 حرفًا.")
        if values.get("name") is not None and len(values["name"]) > 120:
            raise HTTPException(422, "اسم المستوى المشترك يجب ألا يتجاوز 120 حرفًا.")
    elif kind == "terms":
        year = db.scalar(select(AcademicYear).where(AcademicYear.id == values.get("academic_year_id"), AcademicYear.organization_id == org))
        stage = db.scalar(select(AcademicStage).where(
            AcademicStage.id == values.get("academic_stage_id"),
            AcademicStage.organization_id == org,
            AcademicStage.status == "active",
        ))
        if year is None: raise HTTPException(422, "السنة الأكاديمية غير موجودة.")
        if stage is None: raise HTTPException(422, "المستوى المشترك غير موجود أو غير نشط في المؤسسة الحالية.")
        if year.status == "frozen": raise HTTPException(409, "السنة الأكاديمية مجمدة ولا تقبل تعديلات على فصولها.")
        if values.get("code") is not None and len(values["code"]) > 30:
            raise HTTPException(422, "رمز الفصل الدراسي يجب ألا يتجاوز 30 حرفًا.")
        if values.get("name") is not None and len(values["name"]) > 120:
            raise HTTPException(422, "اسم الفصل الدراسي يجب ألا يتجاوز 120 حرفًا.")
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
        stage = db.scalar(select(AcademicStage).where(
            AcademicStage.id == values.get("academic_stage_id"),
            AcademicStage.organization_id == org,
            AcademicStage.status == "active",
        ))
        if parent is None: raise HTTPException(422, "التخصص غير موجود في المؤسسة الحالية.")
        if stage is None: raise HTTPException(422, "المستوى المشترك غير موجود أو غير نشط في المؤسسة الحالية.")
        values["sequence_no"] = stage.sequence_no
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

    if kind == "terms" and values.get("starts_on") and values.get("ends_on"):
        overlap_query = select(AcademicTerm.id).where(
            AcademicTerm.organization_id == org,
            AcademicTerm.academic_year_id == values["academic_year_id"],
            AcademicTerm.academic_stage_id == values["academic_stage_id"],
            AcademicTerm.starts_on <= values["ends_on"],
            AcademicTerm.ends_on >= values["starts_on"],
        )
        if exclude_id is not None:
            overlap_query = overlap_query.where(AcademicTerm.id != exclude_id)
        if db.scalar(overlap_query.limit(1)) is not None:
            raise HTTPException(
                409,
                "تتداخل تواريخ هذا السمستر مع سمستر آخر في السنة والمستوى نفسيهما.",
            )


@router.get("/resources/{kind}")
def list_resources(kind: str, actor: AttendanceAdminPrincipal = Depends(_structure_admin)):
    model = RESOURCES.get(kind)
    if model is None: raise HTTPException(404, "نوع المورد الأكاديمي غير معروف.")
    with SessionLocal() as db:
        stmt = select(model).where(model.organization_id == actor.organization_id)
        if model is AcademicGroup: stmt = stmt.where(model.branch_id == actor.branch_id)
        rows = db.scalars(stmt.order_by(model.id)).all()
        return {"items": [_data(row) for row in rows]}


@router.post("/resources/{kind}", status_code=201)
def create_resource(kind: str, payload: AcademicResourceInput, actor: AttendanceAdminPrincipal = Depends(_structure_admin)):
    model = RESOURCES.get(kind)
    if model is None: raise HTTPException(404, "نوع المورد الأكاديمي غير معروف.")
    values = payload.model_dump(exclude_unset=True)
    if not set(values).issubset(RESOURCE_FIELDS[kind]): raise HTTPException(422, "حقول غير مسموح بها لهذا النوع.")
    required = {
        "faculties": {"code", "name"}, "departments": {"faculty_id", "code", "name"},
        "specializations": {"department_id", "code", "name"}, "years": {"code", "name", "starts_on", "ends_on"},
        "stages": {"code", "name", "sequence_no"},
        "terms": {"academic_year_id", "academic_stage_id", "code", "name", "starts_on", "ends_on"},
        "levels": {"specialization_id", "academic_stage_id", "code", "name"},
        "groups": {"academic_year_id", "specialization_id", "study_level_id", "code", "name"},
    }[kind]
    if not required.issubset(values): raise HTTPException(422, {"missing_fields": sorted(required - set(values))})
    status = values.get("status", "planned" if kind in ("years", "terms") else "active")
    allowed_status = {
        "faculties": {"active", "inactive"}, "departments": {"active", "inactive"},
        "specializations": {"active", "inactive"}, "years": {"planned", "active", "frozen", "completed"},
        "stages": {"active", "inactive"}, "terms": {"planned", "active", "frozen", "completed"},
        "levels": {"active", "inactive"},
        "groups": {"active", "inactive", "archived"},
    }[kind]
    if status not in allowed_status: raise HTTPException(422, "حالة المورد غير صالحة.")
    values["status"] = status
    try:
        with SessionLocal.begin() as db:
            _validate_resource(db, kind, values, actor)
            stage_id = values.get("academic_stage_id") if kind == "levels" else None
            if kind == "levels":
                values.pop("academic_stage_id", None)
            row = model(organization_id=actor.organization_id, **values)
            db.add(row); db.flush()
            if kind == "levels":
                row.stage_assignment = StudyLevelStage(
                    organization_id=actor.organization_id,
                    specialization_id=row.specialization_id,
                    study_level_id=row.id,
                    academic_stage_id=stage_id,
                    sequence_no=row.sequence_no,
                )
                db.flush()
            return _data(row)
    except IntegrityError as exc:
        raise HTTPException(409, "تعارض في رمز المورد أو في العلاقات الأكاديمية المحددة.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر حفظ المورد الأكاديمي.") from exc


@router.patch("/resources/{kind}/{resource_id}")
def update_resource(kind: str, resource_id: int, payload: AcademicResourceInput, actor: AttendanceAdminPrincipal = Depends(_structure_admin)):
    model = RESOURCES.get(kind)
    if model is None: raise HTTPException(404, "نوع المورد الأكاديمي غير معروف.")
    values = payload.model_dump(exclude_unset=True)
    if not values or not set(values).issubset(RESOURCE_FIELDS[kind]): raise HTTPException(422, "لا توجد حقول صالحة للتحديث.")
    if "status" in values:
        allowed = {
            "faculties": {"active", "inactive"}, "departments": {"active", "inactive"},
            "specializations": {"active", "inactive"}, "years": {"planned", "active", "frozen", "completed"},
            "stages": {"active", "inactive"}, "terms": {"planned", "active", "frozen", "completed"},
            "levels": {"active", "inactive"},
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
            if kind == "levels" and "academic_stage_id" in values:
                if values["academic_stage_id"] != row.academic_stage_id:
                    has_groups = db.scalar(select(AcademicGroup.id).where(
                        AcademicGroup.organization_id == actor.organization_id,
                        AcademicGroup.specialization_id == row.specialization_id,
                        AcademicGroup.study_level_id == row.id,
                    ).limit(1))
                    has_offerings = db.scalar(select(CourseOffering.id).where(
                        CourseOffering.organization_id == actor.organization_id,
                        CourseOffering.specialization_id == row.specialization_id,
                        CourseOffering.study_level_id == row.id,
                    ).limit(1))
                    if has_groups is not None or has_offerings is not None:
                        raise HTTPException(409, "لا يمكن تغيير ربط المستوى المشترك بعد استخدام المستوى في مجموعات أو عروض مقررات.")

            if kind == "groups":
                context_fields = {"academic_year_id", "specialization_id", "study_level_id"}
                context_changed = any(
                    key in values and values[key] != getattr(row, key)
                    for key in context_fields
                )
                if context_changed:
                    has_enrollments = db.scalar(select(StudentTermEnrollment.id).where(
                        StudentTermEnrollment.organization_id == actor.organization_id,
                        StudentTermEnrollment.branch_id == actor.branch_id,
                        StudentTermEnrollment.academic_group_id == row.id,
                    ).limit(1))
                    has_offering_links = db.scalar(select(CourseOfferingGroup.id).where(
                        CourseOfferingGroup.organization_id == actor.organization_id,
                        CourseOfferingGroup.branch_id == actor.branch_id,
                        CourseOfferingGroup.academic_group_id == row.id,
                    ).limit(1))
                    if has_enrollments is not None or has_offering_links is not None:
                        raise HTTPException(409, "لا يمكن تغيير السنة أو التخصص أو المستوى لمجموعة مرتبطة بتسجيلات أو عروض مقررات.")

                next_status = values.get("status", row.status)
                if row.status == "active" and next_status in {"inactive", "archived"}:
                    has_active_enrollments = db.scalar(select(StudentTermEnrollment.id).where(
                        StudentTermEnrollment.organization_id == actor.organization_id,
                        StudentTermEnrollment.branch_id == actor.branch_id,
                        StudentTermEnrollment.academic_group_id == row.id,
                        StudentTermEnrollment.status == "enrolled",
                    ).limit(1))
                    if has_active_enrollments is not None:
                        raise HTTPException(409, "لا يمكن تعطيل مجموعة ما زالت تضم تسجيلات طلاب نشطة.")

            merged = {**{k: getattr(row, k) for k in RESOURCE_FIELDS[kind] if hasattr(row, k)}, **values}
            _validate_resource(db, kind, merged, actor, exclude_id=row.id)
            for key, value in values.items():
                if kind == "levels" and key == "academic_stage_id":
                    continue
                setattr(row, key, value)
            if kind == "levels":
                stage = db.scalar(select(AcademicStage).where(
                    AcademicStage.id == merged["academic_stage_id"],
                    AcademicStage.organization_id == actor.organization_id,
                    AcademicStage.status == "active",
                ))
                if stage is None:
                    raise HTTPException(422, "المستوى المشترك غير موجود أو غير نشط في المؤسسة الحالية.")
                row.sequence_no = stage.sequence_no
                if row.stage_assignment is None:
                    row.stage_assignment = StudyLevelStage(
                        organization_id=actor.organization_id,
                        specialization_id=row.specialization_id,
                        academic_stage_id=stage.id,
                        sequence_no=stage.sequence_no,
                    )
                else:
                    row.stage_assignment.academic_stage_id = stage.id
                    row.stage_assignment.sequence_no = stage.sequence_no
            db.flush()
            return _data(row)
    except IntegrityError as exc:
        raise HTTPException(409, "التعديل يتعارض مع قيد أكاديمي قائم.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر تحديث المورد الأكاديمي.") from exc


@router.get("/enrollments")
def list_enrollments(term_id: int | None = None, actor: AttendanceAdminPrincipal = Depends(_enrollments_admin)):
    with SessionLocal() as db:
        stmt = select(StudentTermEnrollment).where(
            StudentTermEnrollment.organization_id == actor.organization_id,
            StudentTermEnrollment.branch_id == actor.branch_id,
        )
        if term_id is not None: stmt = stmt.where(StudentTermEnrollment.academic_term_id == term_id)
        return {"items": [_data(x) for x in db.scalars(stmt.order_by(StudentTermEnrollment.id.desc())).all()]}


@router.post("/enrollments", status_code=201)
def enroll_student(payload: EnrollmentInput, actor: AttendanceAdminPrincipal = Depends(_enrollments_admin)):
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
            group_stage_id = db.scalar(select(StudyLevelStage.academic_stage_id).where(
                StudyLevelStage.organization_id == actor.organization_id,
                StudyLevelStage.specialization_id == group.specialization_id,
                StudyLevelStage.study_level_id == group.study_level_id,
            ))
            if group_stage_id != term.academic_stage_id:
                raise HTTPException(422, "المجموعة لا تتبع المستوى المشترك المحدد للفصل الدراسي.")
            if group.status != "active" or student.status != "active":
                raise HTTPException(409, "لا يمكن تسجيل طالب أو مجموعة غير نشطة.")
            row = StudentTermEnrollment(
                organization_id=actor.organization_id, branch_id=actor.branch_id,
                student_id=student.id, academic_term_id=term.id,
                academic_group_id=group.id, status="enrolled",
            )
            db.add(row); db.flush()
            sync_course_enrollments(db, row)
            db.flush()
            return _data(row)
    except IntegrityError as exc:
        raise HTTPException(409, "يوجد تسجيل سابق لهذا الطالب في الفصل الدراسي المحدد.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر إنشاء التسجيل الأكاديمي.") from exc



def _enrollment_in_scope(db, enrollment_id: int, actor):
    row = db.scalar(select(StudentTermEnrollment).where(
        StudentTermEnrollment.id == enrollment_id,
        StudentTermEnrollment.organization_id == actor.organization_id,
        StudentTermEnrollment.branch_id == actor.branch_id,
    ))
    if row is None:
        raise HTTPException(404, "التسجيل الأكاديمي غير موجود في النطاق الحالي.")
    return row


def _record_enrollment_event(db, row, action: str, old_status: str, old_group_id: int, reason: str, actor):
    event = StudentEnrollmentStatusEvent(
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        enrollment_id=row.id,
        action=action,
        from_status=old_status,
        to_status=row.status,
        from_group_id=old_group_id,
        to_group_id=row.academic_group_id,
        reason=reason.strip(),
        actor_id=str(actor.user_id),
        occurred_at=datetime.now(timezone.utc),
    )
    db.add(event)
    db.flush()
    return event


@router.post("/enrollments/{enrollment_id}:suspend")
def suspend_enrollment(enrollment_id: int, payload: EnrollmentReasonInput, actor: AttendanceAdminPrincipal = Depends(_enrollments_admin)):
    try:
        with SessionLocal.begin() as db:
            row = _enrollment_in_scope(db, enrollment_id, actor)
            if row.status != "enrolled":
                raise HTTPException(409, "لا يمكن إيقاف التسجيل إلا إذا كانت حالته مسجلاً.")
            term = db.scalar(select(AcademicTerm).where(AcademicTerm.id == row.academic_term_id, AcademicTerm.organization_id == actor.organization_id))
            if term is None or term.status == "frozen":
                raise HTTPException(409, "الفصل الدراسي مجمد أو غير متاح لتغيير حالة التسجيل.")
            old_status, old_group_id = row.status, row.academic_group_id
            row.status = "frozen"
            course_rows = db.scalars(select(StudentCourseEnrollment).where(
                StudentCourseEnrollment.organization_id == row.organization_id,
                StudentCourseEnrollment.branch_id == row.branch_id,
                StudentCourseEnrollment.academic_term_id == row.academic_term_id,
                StudentCourseEnrollment.student_term_enrollment_id == row.id,
                StudentCourseEnrollment.status == "enrolled",
            )).all()
            for course_row in course_rows:
                course_row.status = "frozen"
            _record_enrollment_event(db, row, "suspend", old_status, old_group_id, payload.reason, actor)
            db.flush()
            return {"item": _data(row), "message": "تم إيقاف التسجيل مؤقتًا مع الاحتفاظ بالمجموعة والسجل التاريخي."}
    except IntegrityError as exc:
        raise HTTPException(409, "تعذر حفظ سجل إيقاف التسجيل.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر تحديث التسجيل الأكاديمي.") from exc


@router.post("/enrollments/{enrollment_id}:resume")
def resume_enrollment(enrollment_id: int, payload: EnrollmentReasonInput, actor: AttendanceAdminPrincipal = Depends(_enrollments_admin)):
    try:
        with SessionLocal.begin() as db:
            row = _enrollment_in_scope(db, enrollment_id, actor)
            if row.status != "frozen":
                raise HTTPException(409, "لا يمكن استئناف التسجيل إلا إذا كان موقوفًا مؤقتًا.")
            term = db.scalar(select(AcademicTerm).where(AcademicTerm.id == row.academic_term_id, AcademicTerm.organization_id == actor.organization_id))
            year = db.scalar(select(AcademicYear).where(AcademicYear.id == term.academic_year_id, AcademicYear.organization_id == actor.organization_id)) if term else None
            group = db.scalar(select(AcademicGroup).where(AcademicGroup.id == row.academic_group_id, AcademicGroup.organization_id == actor.organization_id, AcademicGroup.branch_id == actor.branch_id))
            if term is None or year is None or term.status not in {"planned", "active"} or year.status not in {"planned", "active"}:
                raise HTTPException(409, "لا يمكن الاستئناف لأن الفصل أو السنة الأكاديمية غير متاحين.")
            if group is None:
                raise HTTPException(409, "المجموعة السابقة غير موجودة؛ يلزم حل أكاديمي يدوي ولا يوجد نقل تلقائي.")
            if group.status != "active":
                raise HTTPException(409, "المجموعة السابقة غير نشطة؛ يلزم قرار أكاديمي يدوي ولا يوجد نقل تلقائي.")
            group_stage_id = db.scalar(select(StudyLevelStage.academic_stage_id).where(
                StudyLevelStage.organization_id == actor.organization_id,
                StudyLevelStage.specialization_id == group.specialization_id,
                StudyLevelStage.study_level_id == group.study_level_id,
            ))
            if group_stage_id != term.academic_stage_id:
                raise HTTPException(409, "المجموعة السابقة لم تعد متوافقة مع المستوى المشترك للفصل؛ يلزم حل أكاديمي يدوي.")
            old_status, old_group_id = row.status, row.academic_group_id
            row.status = "enrolled"
            sync_course_enrollments(db, row)
            _record_enrollment_event(db, row, "resume", old_status, old_group_id, payload.reason, actor)
            db.flush()
            return {"item": _data(row), "message": "استؤنف التسجيل في المجموعة السابقة نفسها دون إنشاء تسجيل جديد."}
    except IntegrityError as exc:
        raise HTTPException(409, "تعذر حفظ سجل استئناف التسجيل.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر تحديث التسجيل الأكاديمي.") from exc


@router.post("/enrollments/{enrollment_id}:transfer")
def transfer_enrollment(enrollment_id: int, payload: EnrollmentTransferInput, actor: AttendanceAdminPrincipal = Depends(_enrollments_admin)):
    try:
        with SessionLocal.begin() as db:
            row = _enrollment_in_scope(db, enrollment_id, actor)
            if row.status not in {"enrolled", "frozen"}:
                raise HTTPException(409, "لا يمكن تغيير المجموعة إلا لتسجيل نشط أو موقوف مؤقتًا.")
            term = db.scalar(select(AcademicTerm).where(AcademicTerm.id == row.academic_term_id, AcademicTerm.organization_id == actor.organization_id))
            year = db.scalar(select(AcademicYear).where(AcademicYear.id == term.academic_year_id, AcademicYear.organization_id == actor.organization_id)) if term else None
            target = db.scalar(select(AcademicGroup).where(AcademicGroup.id == payload.academic_group_id, AcademicGroup.organization_id == actor.organization_id, AcademicGroup.branch_id == actor.branch_id))
            if term is None or year is None or year.status == "frozen" or term.status == "frozen":
                raise HTTPException(409, "السنة أو الفصل مجمد ولا يسمح بتغيير المجموعة.")
            if target is None or target.status != "active" or target.academic_year_id != term.academic_year_id:
                raise HTTPException(422, "المجموعة الجديدة غير نشطة أو لا تتبع سنة الفصل.")
            target_stage_id = db.scalar(select(StudyLevelStage.academic_stage_id).where(
                StudyLevelStage.organization_id == actor.organization_id,
                StudyLevelStage.specialization_id == target.specialization_id,
                StudyLevelStage.study_level_id == target.study_level_id,
            ))
            if target_stage_id != term.academic_stage_id:
                raise HTTPException(422, "المجموعة الجديدة لا تتبع المستوى المشترك المحدد للفصل.")
            if target.id == row.academic_group_id:
                raise HTTPException(409, "الطالب مسجل بالفعل في هذه المجموعة.")
            old_status, old_group_id = row.status, row.academic_group_id
            row.academic_group_id = target.id
            if row.status == "enrolled":
                sync_course_enrollments(db, row)
            _record_enrollment_event(db, row, "transfer", old_status, old_group_id, payload.reason, actor)
            db.flush()
            return {"item": _data(row), "message": "تم تغيير المجموعة بقرار صريح مع حفظ المجموعة السابقة في سجل التاريخ."}
    except IntegrityError as exc:
        raise HTTPException(409, "يوجد تعارض يمنع تغيير المجموعة.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر تغيير المجموعة الأكاديمية.") from exc


@router.get("/enrollments/{enrollment_id}/history")
def enrollment_history(enrollment_id: int, actor: AttendanceAdminPrincipal = Depends(_enrollments_admin)):
    with SessionLocal() as db:
        _enrollment_in_scope(db, enrollment_id, actor)
        events = db.scalars(select(StudentEnrollmentStatusEvent).where(
            StudentEnrollmentStatusEvent.enrollment_id == enrollment_id,
            StudentEnrollmentStatusEvent.organization_id == actor.organization_id,
            StudentEnrollmentStatusEvent.branch_id == actor.branch_id,
        ).order_by(StudentEnrollmentStatusEvent.id)).all()
        return {"items": [{
            "id": e.id, "action": e.action, "from_status": e.from_status,
            "to_status": e.to_status, "from_group_id": e.from_group_id,
            "to_group_id": e.to_group_id, "reason": e.reason,
            "actor_id": e.actor_id,
            "occurred_at": e.occurred_at.isoformat() if e.occurred_at else None,
        } for e in events]}
