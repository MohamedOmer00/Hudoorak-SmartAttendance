from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, select, update as sql_update, text as sql_text
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import SessionLocal
from backend.models.academic import (
    AcademicCalendarLock, AcademicGroup, AcademicStage, AcademicTerm, AcademicYear, Department, Faculty,
    Specialization, StudentTermEnrollment, StudentEnrollmentStatusEvent, StudyLevel,
)
from backend.models.courses import CourseOffering, LectureSession, StudentCourseEnrollment
from backend.models.branch import Branch
from backend.models.student import Student
from backend.modules.courses.enrollment_sync import record_course_enrollment_event, sync_course_enrollments
from backend.modules.dashboard.academic_calendar import session_fits_term
from backend.modules.attendance.api import AttendanceAdminPrincipal, _require_admin_permission

router = APIRouter(prefix="/api/v1/admin/academic", tags=["Administration - Academic Structure"])
_structure_admin = _require_admin_permission("academic.structure.manage")
_enrollments_admin = _require_admin_permission("academic.enrollments.manage")

RESOURCES = {
    "faculties": Faculty,
    "departments": Department,
    "specializations": Specialization,
    "stages": AcademicStage,
    "years": AcademicYear,
    "terms": AcademicTerm,
    "levels": StudyLevel,
    "groups": AcademicGroup,
}
RESOURCE_FIELDS = {
    "faculties": {"code", "name", "status"},
    "departments": {"faculty_id", "code", "name", "status"},
    "specializations": {"department_id", "code", "name", "status"},
    "stages": {"department_id", "code", "name", "sequence_no", "status"},
    "years": {"code", "name", "starts_on", "ends_on", "status"},
    "terms": {"academic_year_id", "academic_stage_id", "code", "name", "starts_on", "ends_on", "status"},
    "levels": {"specialization_id", "academic_stage_id", "code", "name", "sequence_no", "status"},
    "groups": {"branch_id", "academic_year_id", "specialization_id", "study_level_id", "code", "name", "status"},
}


class AcademicResourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    faculty_id: int | None = None
    department_id: int | None = None
    specialization_id: int | None = None
    branch_id: int | None = None
    academic_year_id: int | None = None
    academic_stage_id: int | None = None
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
        AcademicStage: ("id", "organization_id", "department_id", "code", "name", "sequence_no", "status"),
        AcademicYear: ("id", "organization_id", "code", "name", "starts_on", "ends_on", "status"),
        AcademicTerm: ("id", "organization_id", "academic_year_id", "academic_stage_id", "code", "name", "starts_on", "ends_on", "status"),
        StudyLevel: ("id", "organization_id", "specialization_id", "department_id", "academic_stage_id", "code", "name", "sequence_no", "status"),
        AcademicGroup: ("id", "organization_id", "branch_id", "academic_year_id", "specialization_id", "study_level_id", "academic_stage_id", "code", "name", "status"),
        StudentTermEnrollment: ("id", "organization_id", "branch_id", "student_id", "academic_term_id", "academic_year_id", "academic_stage_id", "academic_group_id", "status"),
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


def _lock_academic_calendar(db, organization_id: int, academic_year_id: int, academic_stage_id: int) -> None:
    """Serialize calendar writes for one stage/year pair for the whole transaction."""
    table = AcademicCalendarLock.__table__
    values = {
        "organization_id": organization_id,
        "academic_year_id": academic_year_id,
        "academic_stage_id": academic_stage_id,
    }
    key = (
        table.c.organization_id == organization_id,
        table.c.academic_year_id == academic_year_id,
        table.c.academic_stage_id == academic_stage_id,
    )
    dialect = db.get_bind().dialect.name
    if dialect == "sqlite":
        stmt = sqlite_insert(table).values(**values).on_conflict_do_nothing(
            index_elements=["organization_id", "academic_year_id", "academic_stage_id"]
        )
    elif dialect == "postgresql":
        stmt = postgresql_insert(table).values(**values).on_conflict_do_nothing(
            index_elements=["organization_id", "academic_year_id", "academic_stage_id"]
        )
    else:
        stmt = None
    if stmt is not None:
        db.execute(stmt)
        # UPDATE obtains a transaction-scoped row lock in PostgreSQL and a write
        # reservation in SQLite before any calendar count/overlap query runs.
        db.execute(sql_update(table).where(*key).values(lock_version=table.c.lock_version + 1))
        return
    row = db.scalar(select(AcademicCalendarLock).where(*key).with_for_update())
    if row is None:
        row = AcademicCalendarLock(**values)
        db.add(row)
        db.flush()
    row.lock_version += 1
    db.flush()


def _lock_academic_year(db, organization_id: int, academic_year_id: int) -> None:
    """Lock the parent year while reading/changing its child term boundaries."""
    dialect = db.get_bind().dialect.name
    if dialect == "sqlite":
        # SQLite has no row-level FOR UPDATE; a no-op update obtains the
        # database write reservation before dependent calendar reads.
        # Execute a raw no-op write: ORM mapper-level onupdate hooks must not
        # alter AcademicYear.updated_at and invalidate a reviewed fingerprint.
        db.execute(
            sql_text(
                "UPDATE academic_years SET starts_on = starts_on "
                "WHERE organization_id = :organization_id AND id = :academic_year_id"
            ),
            {"organization_id": organization_id, "academic_year_id": academic_year_id},
        )
    else:
        db.scalar(select(AcademicYear.id).where(
            AcademicYear.organization_id == organization_id,
            AcademicYear.id == academic_year_id,
        ).with_for_update())


def _validate_resource(db, kind: str, values: dict, actor):
    org = actor.organization_id
    if kind == "departments":
        parent = db.scalar(select(Faculty).where(Faculty.id == values.get("faculty_id"), Faculty.organization_id == org))
        if parent is None: raise HTTPException(422, "الكلية غير موجودة في المؤسسة الحالية.")
    elif kind == "specializations":
        parent = db.scalar(select(Department).where(Department.id == values.get("department_id"), Department.organization_id == org))
        if parent is None: raise HTTPException(422, "القسم غير موجود في المؤسسة الحالية.")
    elif kind == "stages":
        department = db.scalar(select(Department).where(Department.id == values.get("department_id"), Department.organization_id == org))
        if department is None: raise HTTPException(422, "القسم غير موجود في المؤسسة الحالية.")
    elif kind == "terms":
        stage = db.scalar(select(AcademicStage).where(AcademicStage.id == values.get("academic_stage_id"), AcademicStage.organization_id == org, AcademicStage.status == "active"))
        if stage is None: raise HTTPException(422, "المرحلة الدراسية غير موجودة أو غير نشطة.")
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
        if starts_on and ends_on:
            overlap_stmt = select(AcademicTerm.id).where(
                AcademicTerm.organization_id == org,
                AcademicTerm.academic_year_id == year.id,
                AcademicTerm.academic_stage_id == stage.id,
                # Term date ranges are inclusive, so touching one day overlaps.
                AcademicTerm.starts_on <= ends_on,
                AcademicTerm.ends_on >= starts_on,
            )
            if values.get("_id") is not None:
                overlap_stmt = overlap_stmt.where(AcademicTerm.id != values["_id"])
            if db.scalar(overlap_stmt.limit(1)) is not None:
                raise HTTPException(409, "تتداخل تواريخ الفصل مع فصل آخر في المرحلة والسنة نفسيهما.")

        stage_terms_stmt = select(AcademicTerm.id).where(
            AcademicTerm.organization_id == org,
            AcademicTerm.academic_year_id == year.id,
            AcademicTerm.academic_stage_id == stage.id,
        )
        if values.get("_id") is not None:
            stage_terms_stmt = stage_terms_stmt.where(AcademicTerm.id != values["_id"])
        if len(db.scalars(stage_terms_stmt).all()) >= 2:
            raise HTTPException(409, "تسمح الخطة بفصلين دراسيين فقط لكل مرحلة في السنة الأكاديمية.")
    elif kind == "years":
        starts_on = values.get("starts_on")
        ends_on = values.get("ends_on")
        if starts_on is not None and ends_on is not None:
            linked_terms = db.scalars(select(AcademicTerm).where(
                AcademicTerm.organization_id == org,
                AcademicTerm.academic_year_id == values.get("_id", -1),
            )).all()
            if any(term.starts_on < starts_on or term.ends_on > ends_on for term in linked_terms):
                raise HTTPException(409, "لا يمكن تغيير حدود السنة؛ توجد فصول دراسية ستصبح خارج نطاقها.")
    elif kind == "levels":
        parent = db.scalar(select(Specialization).where(Specialization.id == values.get("specialization_id"), Specialization.organization_id == org))
        stage = db.scalar(select(AcademicStage).where(AcademicStage.id == values.get("academic_stage_id"), AcademicStage.organization_id == org, AcademicStage.status == "active"))
        if parent is None: raise HTTPException(422, "التخصص غير موجود في المؤسسة الحالية.")
        if stage is None: raise HTTPException(422, "المرحلة الدراسية غير موجودة أو غير نشطة.")
        if parent.department_id != stage.department_id: raise HTTPException(422, "يجب أن تنتمي المرحلة والتخصص إلى القسم نفسه.")
        values["department_id"] = parent.department_id
    elif kind == "groups":
        _active_branch(db, actor)
        branch_id = values.get("branch_id", actor.branch_id)
        if branch_id != actor.branch_id: raise HTTPException(403, "لا يمكن إنشاء مجموعة خارج الفرع النشط.")
        year = db.scalar(select(AcademicYear).where(AcademicYear.id == values.get("academic_year_id"), AcademicYear.organization_id == org))
        spec = db.scalar(select(Specialization).where(Specialization.id == values.get("specialization_id"), Specialization.organization_id == org))
        level = db.scalar(select(StudyLevel).where(StudyLevel.id == values.get("study_level_id"), StudyLevel.organization_id == org, StudyLevel.specialization_id == values.get("specialization_id")))
        if year is None or spec is None or level is None: raise HTTPException(422, "السنة أو التخصص أو المستوى غير متوافق مع المؤسسة الحالية.")
        if year.status == "frozen": raise HTTPException(409, "لا يمكن تعديل مجموعات سنة أكاديمية مجمدة.")
        if level.academic_stage_id is None:
            raise HTTPException(422, "لا يمكن إنشاء مجموعة قبل ربط المستوى بمرحلة دراسية معتمدة.")
        values["academic_stage_id"] = level.academic_stage_id
        values["branch_id"] = branch_id
    for date_key in ("starts_on", "ends_on"):
        if date_key in values and values[date_key] is not None and isinstance(values[date_key], str):
            values[date_key] = date.fromisoformat(values[date_key])
    if kind in ("years", "terms") and values.get("starts_on") and values.get("ends_on") and values["ends_on"] <= values["starts_on"]:
        raise HTTPException(422, "تاريخ النهاية يجب أن يكون بعد تاريخ البداية.")
    if kind == "terms" and values.get("_id") is not None:
        term_sessions = db.scalars(select(LectureSession).where(
            LectureSession.organization_id == org,
            LectureSession.academic_term_id == values["_id"],
            LectureSession.status.in_({"scheduled", "completed"}),
        )).all()
        if any(
            not session_fits_term(session.starts_at, session.ends_at, values["starts_on"], values["ends_on"])
            for session in term_sessions
        ):
            raise HTTPException(409, "لا يمكن تعديل حدود الفصل؛ توجد محاضرات ستقع خارج نطاقه الزمني.")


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
        "specializations": {"department_id", "code", "name"}, "stages": {"department_id", "code", "name", "sequence_no"},
        "years": {"code", "name", "starts_on", "ends_on"},
        "terms": {"academic_year_id", "academic_stage_id", "code", "name", "starts_on", "ends_on"},
        "levels": {"specialization_id", "academic_stage_id", "code", "name", "sequence_no"},
        "groups": {"academic_year_id", "specialization_id", "study_level_id", "code", "name"},
    }[kind]
    if not required.issubset(values): raise HTTPException(422, {"missing_fields": sorted(required - set(values))})
    status = values.get("status", "planned" if kind in ("years", "terms") else "active")
    allowed_status = {
        "faculties": {"active", "inactive"}, "departments": {"active", "inactive"},
        "specializations": {"active", "inactive"}, "stages": {"active", "inactive"}, "years": {"planned", "active", "frozen", "completed"},
        "terms": {"planned", "active", "frozen", "completed"}, "levels": {"active", "inactive"},
        "groups": {"active", "inactive", "archived"},
    }[kind]
    if status not in allowed_status: raise HTTPException(422, "حالة المورد غير صالحة.")
    values["status"] = status
    try:
        with SessionLocal.begin() as db:
            if kind == "terms":
                _lock_academic_year(db, actor.organization_id, values["academic_year_id"])
                _lock_academic_calendar(
                    db, actor.organization_id, values["academic_year_id"], values["academic_stage_id"]
                )
            _validate_resource(db, kind, values, actor)
            row = model(organization_id=actor.organization_id, **values)
            db.add(row); db.flush()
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
            "specializations": {"active", "inactive"}, "stages": {"active", "inactive"}, "years": {"planned", "active", "frozen", "completed"},
            "terms": {"planned", "active", "frozen", "completed"}, "levels": {"active", "inactive"},
            "groups": {"active", "inactive", "archived"},
        }[kind]
        if values["status"] not in allowed: raise HTTPException(422, "حالة المورد غير صالحة.")
    try:
        with SessionLocal.begin() as db:
            row = db.scalar(select(model).where(model.id == resource_id, model.organization_id == actor.organization_id))
            if row is None or (model is AcademicGroup and row.branch_id != actor.branch_id):
                raise HTTPException(404, "المورد غير موجود في النطاق الحالي.")
            if kind in {"terms", "years"}:
                year_ids = {row.id} if kind == "years" else {
                    row.academic_year_id,
                    values.get("academic_year_id", row.academic_year_id),
                }
                for year_id in sorted(year_ids):
                    _lock_academic_year(db, actor.organization_id, year_id)
            if kind == "terms":
                new_year_id = values.get("academic_year_id", row.academic_year_id)
                new_stage_id = values.get("academic_stage_id", row.academic_stage_id)
                pairs = {
                    (row.academic_year_id, row.academic_stage_id),
                    (new_year_id, new_stage_id),
                }
                for year_id, stage_id in sorted(
                    pair for pair in pairs if pair[0] is not None and pair[1] is not None
                ):
                    _lock_academic_calendar(db, actor.organization_id, year_id, stage_id)
            if kind == "years":
                stage_ids = db.scalars(select(AcademicTerm.academic_stage_id).where(
                    AcademicTerm.organization_id == actor.organization_id,
                    AcademicTerm.academic_year_id == row.id,
                    AcademicTerm.academic_stage_id.is_not(None),
                ).distinct()).all()
                for stage_id in sorted(stage_ids):
                    _lock_academic_calendar(db, actor.organization_id, row.id, stage_id)
            if kind == "terms" and row.status == "frozen":
                raise HTTPException(409, "الفصل الدراسي مجمد؛ لا يمكن تعديل بياناته أو حالته.")
            if kind == "years" and row.status == "frozen":
                raise HTTPException(409, "السنة الأكاديمية مجمدة؛ لا يمكن تعديل بياناتها أو حالتها.")
            if kind in ("years", "terms", "groups"):
                year_id = row.id if kind == "years" else row.academic_year_id
                year = db.scalar(select(AcademicYear).where(AcademicYear.id == year_id, AcademicYear.organization_id == actor.organization_id))
                if year and year.status == "frozen":
                    raise HTTPException(409, "السنة الأكاديمية مجمدة؛ التعديلات غير مسموحة.")
            if kind == "stages" and "department_id" in values and values["department_id"] != row.department_id:
                linked_levels = db.scalar(select(StudyLevel.id).where(StudyLevel.organization_id == actor.organization_id, StudyLevel.academic_stage_id == row.id).limit(1))
                linked_terms = db.scalar(select(AcademicTerm.id).where(AcademicTerm.organization_id == actor.organization_id, AcademicTerm.academic_stage_id == row.id).limit(1))
                if linked_levels is not None or linked_terms is not None:
                    raise HTTPException(409, "لا يمكن نقل مرحلة مرتبطة بمستويات أو فصول تاريخية إلى قسم آخر.")
            if kind == "terms" and "academic_stage_id" in values and values["academic_stage_id"] != row.academic_stage_id:
                linked = any((
                    db.scalar(select(StudentTermEnrollment.id).where(StudentTermEnrollment.organization_id == actor.organization_id, StudentTermEnrollment.academic_term_id == row.id).limit(1)),
                    db.scalar(select(CourseOffering.id).where(CourseOffering.organization_id == actor.organization_id, CourseOffering.academic_term_id == row.id).limit(1)),
                    db.scalar(select(LectureSession.id).where(LectureSession.organization_id == actor.organization_id, LectureSession.academic_term_id == row.id).limit(1)),
                ))
                if linked:
                    raise HTTPException(409, "لا يمكن تغيير مرحلة فصل مرتبط بتسجيلات أو عروض مقررات أو محاضرات تاريخية.")
            if kind == "levels" and "academic_stage_id" in values and values["academic_stage_id"] != row.academic_stage_id:
                linked_group = db.scalar(select(AcademicGroup.id).where(AcademicGroup.organization_id == actor.organization_id, AcademicGroup.study_level_id == row.id).limit(1))
                if linked_group is not None:
                    raise HTTPException(409, "لا يمكن تغيير مرحلة مستوى مرتبط بمجموعات أكاديمية قائمة.")
            merged = {**{k: getattr(row, k) for k in RESOURCE_FIELDS[kind] if hasattr(row, k)}, **values, "_id": row.id}
            _validate_resource(db, kind, merged, actor)
            for key, value in values.items(): setattr(row, key, value)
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
            level = db.scalar(select(StudyLevel).where(StudyLevel.id == group.study_level_id, StudyLevel.organization_id == actor.organization_id, StudyLevel.specialization_id == group.specialization_id))
            if group.academic_year_id != term.academic_year_id:
                raise HTTPException(422, "المجموعة والفصل لا يتبعان السنة الأكاديمية نفسها.")
            if level is None or level.academic_stage_id is None or term.academic_stage_id is None or level.academic_stage_id != term.academic_stage_id or group.academic_stage_id != term.academic_stage_id:
                raise HTTPException(422, "المجموعة والفصل لا ينتميان إلى المرحلة الدراسية نفسها.")
            if group.status != "active" or student.status != "active":
                raise HTTPException(409, "لا يمكن تسجيل طالب أو مجموعة غير نشطة.")
            row = StudentTermEnrollment(
                organization_id=actor.organization_id, branch_id=actor.branch_id,
                student_id=student.id, academic_term_id=term.id,
                academic_year_id=term.academic_year_id, academic_stage_id=term.academic_stage_id,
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
            if row.status != "enrolled":
                raise HTTPException(409, "لا يمكن تغيير المجموعة إلا لتسجيل نشط.")
            term = db.scalar(select(AcademicTerm).where(AcademicTerm.id == row.academic_term_id, AcademicTerm.organization_id == actor.organization_id))
            year = db.scalar(select(AcademicYear).where(AcademicYear.id == term.academic_year_id, AcademicYear.organization_id == actor.organization_id)) if term else None
            target = db.scalar(select(AcademicGroup).where(AcademicGroup.id == payload.academic_group_id, AcademicGroup.organization_id == actor.organization_id, AcademicGroup.branch_id == actor.branch_id))
            if term is None or year is None or year.status == "frozen" or term.status == "frozen":
                raise HTTPException(409, "السنة أو الفصل مجمد ولا يسمح بتغيير المجموعة.")
            if target is None or target.status != "active" or target.academic_year_id != term.academic_year_id:
                raise HTTPException(422, "المجموعة الجديدة غير نشطة أو لا تتبع سنة الفصل.")
            old_group = db.scalar(select(AcademicGroup).where(AcademicGroup.id == row.academic_group_id, AcademicGroup.organization_id == actor.organization_id, AcademicGroup.branch_id == actor.branch_id))
            if old_group is None or target.specialization_id != old_group.specialization_id:
                raise HTTPException(422, "تغيير المجموعة لا يغيّر تخصص الطالب؛ تغيير التخصص يتطلب إجراءً أكاديميًا مستقلًا.")
            if target.academic_stage_id is None or target.academic_stage_id != row.academic_stage_id or term.academic_stage_id != row.academic_stage_id:
                raise HTTPException(422, "لا يمكن نقل التسجيل إلى مجموعة من مرحلة دراسية مختلفة.")
            if target.id == row.academic_group_id:
                raise HTTPException(409, "الطالب مسجل بالفعل في هذه المجموعة.")
            old_status, old_group_id = row.status, row.academic_group_id
            for course_enrollment in db.scalars(select(StudentCourseEnrollment).where(
                StudentCourseEnrollment.organization_id == actor.organization_id,
                StudentCourseEnrollment.branch_id == actor.branch_id,
                StudentCourseEnrollment.student_term_enrollment_id == row.id,
                StudentCourseEnrollment.academic_group_id == old_group_id,
                StudentCourseEnrollment.status == "enrolled",
            )).all():
                course_enrollment.status = "withdrawn"
                course_enrollment.withdrawal_reason = "group_transfer"
                record_course_enrollment_event(
                    db,
                    course_enrollment,
                    action="withdrawn_for_group_transfer",
                    from_status="enrolled",
                    to_status="withdrawn",
                    reason=payload.reason.strip(),
                    actor_id=str(actor.user_id),
                )
            row.academic_group_id = target.id
            sync_course_enrollments(db, row, actor_id=str(actor.user_id))
            _record_enrollment_event(db, row, "transfer", old_status, old_group_id, payload.reason, actor)
            db.flush()
            return {"item": _data(row), "message": "تم تغيير المجموعة بقرار صريح مع حفظ المجموعة السابقة في سجل التاريخ."}
    except IntegrityError as exc:
        raise HTTPException(409, "يوجد تعارض يمنع تغيير المجموعة.") from exc
    except SQLAlchemyError as exc:
        logging.getLogger(__name__).exception("Academic enrollment transfer failed")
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
