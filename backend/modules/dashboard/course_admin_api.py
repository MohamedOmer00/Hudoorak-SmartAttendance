from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import SessionLocal
from backend.models.academic import AcademicGroup, AcademicTerm, AcademicYear, Department, Specialization, StudentTermEnrollment, StudyLevel
from backend.models.branch import Branch
from backend.models.courses import Course, CourseOffering, CourseOfferingGroup, LectureSession, LectureSessionOffering, StudentCourseEnrollment
from backend.models.employee import Employee
from backend.models.room import Room
from backend.modules.attendance.api import AttendanceAdminPrincipal, _require_admin_permission
from backend.modules.courses.enrollment_sync import sync_course_enrollments
from backend.modules.dashboard.academic_calendar import session_fits_term

router = APIRouter(prefix="/api/v1/admin/courses", tags=["Administration - Courses and Offerings"])
_course_admin = _require_admin_permission("academic.courses.manage")
_schedule_admin = _require_admin_permission("academic.schedule.manage")


class CourseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    department_id: int
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    status: str = "active"


class CourseUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str | None = Field(default=None, min_length=1, max_length=50)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    status: str | None = None


class OfferingCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    course_id: int
    academic_term_id: int
    specialization_id: int
    study_level_id: int
    status: str = "planned"


class OfferingGroupInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    academic_group_id: int


class LectureSessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    academic_term_id: int
    title: str = Field(min_length=1, max_length=200)
    starts_at: datetime
    ends_at: datetime
    instructor_employee_id: int
    room_id: int

    @model_validator(mode="after")
    def validate_times(self):
        for value, label in ((self.starts_at, "البداية"), (self.ends_at, "النهاية")):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(f"يجب إرسال وقت {label} مع المنطقة الزمنية.")
        if self.ends_at <= self.starts_at:
            raise ValueError("وقت نهاية المحاضرة يجب أن يكون بعد وقت بدايتها.")
        return self


class SessionOfferingInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    course_offering_id: int


def _active_branch(db, actor: AttendanceAdminPrincipal) -> Branch:
    branch = db.scalar(select(Branch).where(
        Branch.id == actor.branch_id,
        Branch.organization_id == actor.organization_id,
        Branch.status == "active",
    ))
    if branch is None:
        raise HTTPException(403, "الفرع الحالي غير نشط أو خارج نطاق المؤسسة.")
    return branch


def _course_item(row: Course) -> dict:
    return {"id": row.id, "organization_id": row.organization_id, "department_id": row.department_id,
            "code": row.code, "name": row.name, "description": row.description, "status": row.status}


def _offering_item(db, row: CourseOffering) -> dict:
    course = db.scalar(select(Course).where(Course.id == row.course_id, Course.organization_id == row.organization_id))
    return {
        "id": row.id, "organization_id": row.organization_id, "branch_id": row.branch_id,
        "academic_term_id": row.academic_term_id, "academic_year_id": row.academic_year_id,
        "academic_stage_id": row.academic_stage_id, "course_id": row.course_id,
        "course_code": course.code if course else None, "course_name": course.name if course else None,
        "specialization_id": row.specialization_id, "study_level_id": row.study_level_id, "status": row.status,
    }


def _offering_in_scope(db, offering_id: int, actor: AttendanceAdminPrincipal) -> CourseOffering:
    row = db.scalar(select(CourseOffering).where(
        CourseOffering.id == offering_id, CourseOffering.organization_id == actor.organization_id,
        CourseOffering.branch_id == actor.branch_id,
    ))
    if row is None:
        raise HTTPException(404, "طرح المقرر غير موجود في المؤسسة والفرع الحاليين.")
    return row


@router.get("/catalog")
def list_courses(q: str | None = None, department_id: int | None = None, actor: AttendanceAdminPrincipal = Depends(_course_admin)):
    with SessionLocal() as db:
        stmt = select(Course).where(Course.organization_id == actor.organization_id)
        if department_id is not None:
            stmt = stmt.where(Course.department_id == department_id)
        if q:
            needle = f"%{q.strip()}%"
            stmt = stmt.where(Course.name.ilike(needle) | Course.code.ilike(needle))
        return {"items": [_course_item(row) for row in db.scalars(stmt.order_by(Course.code, Course.id)).all()]}


@router.post("/catalog", status_code=201)
def create_course(payload: CourseCreate, actor: AttendanceAdminPrincipal = Depends(_course_admin)):
    if payload.status not in {"active", "inactive", "archived"}:
        raise HTTPException(422, "حالة المقرر غير صالحة.")
    try:
        with SessionLocal.begin() as db:
            department = db.scalar(select(Department).where(
                Department.id == payload.department_id, Department.organization_id == actor.organization_id,
                Department.status == "active",
            ))
            if department is None:
                raise HTTPException(422, "القسم غير موجود أو غير نشط في المؤسسة الحالية.")
            row = Course(
                organization_id=actor.organization_id, department_id=department.id,
                code=payload.code.strip(), name=payload.name.strip(),
                description=payload.description.strip() if payload.description else None, status=payload.status,
            )
            db.add(row); db.flush()
            return _course_item(row)
    except IntegrityError as exc:
        raise HTTPException(409, "رمز المقرر مستخدم مسبقًا داخل المؤسسة.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر حفظ المقرر الدراسي.") from exc


@router.patch("/catalog/{course_id}")
def update_course(course_id: int, payload: CourseUpdate, actor: AttendanceAdminPrincipal = Depends(_course_admin)):
    values = payload.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(422, "لم يتم إرسال حقول لتحديث المقرر.")
    if "status" in values and values["status"] not in {"active", "inactive", "archived"}:
        raise HTTPException(422, "حالة المقرر غير صالحة.")
    try:
        with SessionLocal.begin() as db:
            row = db.scalar(select(Course).where(Course.id == course_id, Course.organization_id == actor.organization_id))
            if row is None:
                raise HTTPException(404, "المقرر غير موجود في المؤسسة الحالية.")
            for key, value in values.items():
                setattr(row, key, value.strip() if isinstance(value, str) else value)
            db.flush()
            return _course_item(row)
    except IntegrityError as exc:
        raise HTTPException(409, "رمز المقرر يتعارض مع مقرر آخر.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر تحديث المقرر الدراسي.") from exc


@router.get("/offerings")
def list_offerings(term_id: int | None = None, specialization_id: int | None = None, actor: AttendanceAdminPrincipal = Depends(_course_admin)):
    with SessionLocal() as db:
        stmt = select(CourseOffering).where(
            CourseOffering.organization_id == actor.organization_id, CourseOffering.branch_id == actor.branch_id,
        )
        if term_id is not None:
            stmt = stmt.where(CourseOffering.academic_term_id == term_id)
        if specialization_id is not None:
            stmt = stmt.where(CourseOffering.specialization_id == specialization_id)
        rows = db.scalars(stmt.order_by(CourseOffering.academic_term_id, CourseOffering.id)).all()
        return {"items": [_offering_item(db, row) for row in rows]}


@router.post("/offerings", status_code=201)
def create_offering(payload: OfferingCreate, actor: AttendanceAdminPrincipal = Depends(_course_admin)):
    if payload.status not in {"planned", "active"}:
        raise HTTPException(422, "يبدأ طرح المقرر بحالة planned أو active.")
    try:
        with SessionLocal.begin() as db:
            _active_branch(db, actor)
            course = db.scalar(select(Course).where(
                Course.id == payload.course_id, Course.organization_id == actor.organization_id, Course.status == "active",
            ))
            term = db.scalar(select(AcademicTerm).where(
                AcademicTerm.id == payload.academic_term_id, AcademicTerm.organization_id == actor.organization_id,
            ))
            specialization = db.scalar(select(Specialization).where(
                Specialization.id == payload.specialization_id, Specialization.organization_id == actor.organization_id,
                Specialization.status == "active",
            ))
            level = db.scalar(select(StudyLevel).where(
                StudyLevel.id == payload.study_level_id, StudyLevel.organization_id == actor.organization_id,
                StudyLevel.specialization_id == payload.specialization_id, StudyLevel.status == "active",
            ))
            if course is None:
                raise HTTPException(422, "المقرر غير موجود أو غير نشط.")
            if term is None or term.status not in {"planned", "active"}:
                raise HTTPException(422, "الفصل الدراسي غير موجود أو غير متاح.")
            if specialization is None or level is None:
                raise HTTPException(422, "التخصص أو المستوى غير موجود أو غير نشط.")
            if term.academic_stage_id is None or level.academic_stage_id is None or level.academic_stage_id != term.academic_stage_id:
                raise HTTPException(422, "طرح المقرر يتطلب مستوى وفصلًا مرتبطين بالمرحلة الدراسية نفسها.")
            if course.department_id != specialization.department_id:
                raise HTTPException(422, "القسم الأكاديمي للمقرر لا يتبع القسم الذي ينتمي إليه التخصص.")
            year = db.scalar(select(AcademicYear).where(
                AcademicYear.id == term.academic_year_id, AcademicYear.organization_id == actor.organization_id,
            ))
            if year is None or year.status not in {"planned", "active"}:
                raise HTTPException(409, "السنة الأكاديمية مجمدة أو غير متاحة لطرح المقررات.")
            row = CourseOffering(
                organization_id=actor.organization_id, branch_id=actor.branch_id,
                academic_term_id=term.id, academic_year_id=term.academic_year_id,
                academic_stage_id=term.academic_stage_id, course_id=course.id,
                specialization_id=specialization.id, study_level_id=level.id, status=payload.status,
            )
            db.add(row); db.flush()
            return _offering_item(db, row)
    except IntegrityError as exc:
        raise HTTPException(409, "يوجد طرح سابق للمقرر في التخصص والمستوى والفصل والفرع نفسيهما.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر إنشاء طرح المقرر.") from exc


@router.patch("/offerings/{offering_id}/status")
def update_offering_status(offering_id: int, status: str, actor: AttendanceAdminPrincipal = Depends(_course_admin)):
    if status not in {"planned", "active", "closed", "cancelled"}:
        raise HTTPException(422, "حالة طرح المقرر غير صالحة.")
    try:
        with SessionLocal.begin() as db:
            row = _offering_in_scope(db, offering_id, actor)
            if row.status in {"closed", "cancelled"} and status != row.status:
                raise HTTPException(409, "لا يمكن إعادة فتح طرح مغلق أو ملغى من خلال هذا المسار.")
            row.status = status; db.flush()
            return _offering_item(db, row)
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر تحديث حالة طرح المقرر.") from exc


@router.get("/offerings/{offering_id}/groups")
def list_offering_groups(offering_id: int, actor: AttendanceAdminPrincipal = Depends(_course_admin)):
    with SessionLocal() as db:
        offering = _offering_in_scope(db, offering_id, actor)
        links = db.scalars(select(CourseOfferingGroup).where(
            CourseOfferingGroup.organization_id == actor.organization_id,
            CourseOfferingGroup.branch_id == actor.branch_id,
            CourseOfferingGroup.course_offering_id == offering.id,
        )).all()
        return {"items": [{"academic_group_id": x.academic_group_id, "academic_term_id": x.academic_term_id, "academic_year_id": x.academic_year_id, "academic_stage_id": x.academic_stage_id} for x in links]}


@router.post("/offerings/{offering_id}/groups", status_code=201)
def attach_group_to_offering(offering_id: int, payload: OfferingGroupInput, actor: AttendanceAdminPrincipal = Depends(_course_admin)):
    try:
        with SessionLocal.begin() as db:
            offering = _offering_in_scope(db, offering_id, actor)
            if offering.status not in {"planned", "active"}:
                raise HTTPException(409, "لا يمكن ربط مجموعة بطرح مقرر مغلق أو ملغى.")
            term = db.scalar(select(AcademicTerm).where(
                AcademicTerm.id == offering.academic_term_id, AcademicTerm.organization_id == actor.organization_id,
            ))
            group = db.scalar(select(AcademicGroup).where(
                AcademicGroup.id == payload.academic_group_id, AcademicGroup.organization_id == actor.organization_id,
                AcademicGroup.branch_id == actor.branch_id,
            ))
            if term is None or group is None:
                raise HTTPException(404, "الفصل أو المجموعة غير موجودين في النطاق الحالي.")
            year = db.scalar(select(AcademicYear).where(
                AcademicYear.id == term.academic_year_id, AcademicYear.organization_id == actor.organization_id,
            ))
            if term.status not in {"planned", "active"} or year is None or year.status not in {"planned", "active"}:
                raise HTTPException(409, "الفصل أو السنة الأكاديمية مجمدان أو غير متاحين.")
            if group.status != "active":
                raise HTTPException(409, "المجموعة الأكاديمية غير نشطة.")
            if offering.academic_year_id is None or offering.academic_stage_id is None:
                raise HTTPException(409, "لا يمكن ربط مجموعة بطرح مقرر تاريخي غير محدد السنة والمرحلة؛ يجب إكمال الربط التاريخي الصريح أولاً.")
            if offering.academic_year_id != term.academic_year_id or offering.academic_stage_id != term.academic_stage_id:
                raise HTTPException(422, "نطاق السنة والمرحلة في طرح المقرر لا يطابق الفصل الدراسي.")
            if group.academic_year_id != term.academic_year_id:
                raise HTTPException(422, "المجموعة وطرح المقرر لا يتبعان السنة الأكاديمية نفسها.")
            if term.academic_stage_id is None or group.academic_stage_id is None or group.academic_stage_id != term.academic_stage_id:
                raise HTTPException(422, "المجموعة وطرح المقرر لا يتبعان المرحلة الدراسية نفسها.")
            if group.specialization_id != offering.specialization_id or group.study_level_id != offering.study_level_id:
                raise HTTPException(422, "المجموعة لا تتبع التخصص والمستوى المحددين في طرح المقرر.")
            db.add(CourseOfferingGroup(
                organization_id=actor.organization_id, branch_id=actor.branch_id,
                academic_term_id=offering.academic_term_id, academic_year_id=term.academic_year_id,
                academic_stage_id=term.academic_stage_id, course_offering_id=offering.id,
                academic_group_id=group.id,
            ))
            db.flush()
            enrollments = db.scalars(select(StudentTermEnrollment).where(
                StudentTermEnrollment.organization_id == actor.organization_id,
                StudentTermEnrollment.branch_id == actor.branch_id,
                StudentTermEnrollment.academic_term_id == offering.academic_term_id,
                StudentTermEnrollment.academic_group_id == group.id,
                StudentTermEnrollment.status == "enrolled",
            )).all()
            created = sum(sync_course_enrollments(db, enrollment) for enrollment in enrollments)
            return {
                "course_offering_id": offering.id, "academic_group_id": group.id,
                "student_course_enrollments_synchronized": created,
                "message": "تم ربط المجموعة ومزامنة تسجيلات الطلاب الفعالة مع المقرر.",
            }
    except IntegrityError as exc:
        raise HTTPException(409, "المجموعة مرتبطة بهذا الطرح مسبقًا.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر ربط المجموعة بطرح المقرر.") from exc


@router.get("/student-enrollments")
def list_student_course_enrollments(term_id: int | None = None, offering_id: int | None = None, actor: AttendanceAdminPrincipal = Depends(_course_admin)):
    with SessionLocal() as db:
        stmt = select(StudentCourseEnrollment, CourseOffering, Course).join(
            CourseOffering,
            (CourseOffering.id == StudentCourseEnrollment.course_offering_id)
            & (CourseOffering.organization_id == StudentCourseEnrollment.organization_id)
            & (CourseOffering.branch_id == StudentCourseEnrollment.branch_id),
        ).join(
            Course,
            (Course.id == CourseOffering.course_id) & (Course.organization_id == CourseOffering.organization_id),
        ).where(
            StudentCourseEnrollment.organization_id == actor.organization_id,
            StudentCourseEnrollment.branch_id == actor.branch_id,
        )
        if term_id is not None:
            stmt = stmt.where(StudentCourseEnrollment.academic_term_id == term_id)
        if offering_id is not None:
            stmt = stmt.where(StudentCourseEnrollment.course_offering_id == offering_id)
        rows = db.execute(stmt.order_by(StudentCourseEnrollment.id.desc()).limit(1000)).all()
        return {"items": [
            {
                "id": enrollment.id, "student_term_enrollment_id": enrollment.student_term_enrollment_id,
                "course_offering_id": offering.id, "course_id": course.id, "course_code": course.code,
                "course_name": course.name, "academic_term_id": enrollment.academic_term_id,
                "academic_year_id": enrollment.academic_year_id, "academic_stage_id": enrollment.academic_stage_id,
                "academic_group_id": enrollment.academic_group_id, "status": enrollment.status,
            }
            for enrollment, offering, course in rows
        ]}


@router.get("/sessions")
def list_lecture_sessions(actor: AttendanceAdminPrincipal = Depends(_schedule_admin)):
    with SessionLocal() as db:
        sessions = db.scalars(select(LectureSession).where(
            LectureSession.organization_id == actor.organization_id, LectureSession.branch_id == actor.branch_id,
        ).order_by(LectureSession.starts_at.desc()).limit(500)).all()
        items = []
        for session in sessions:
            offering_ids = db.scalars(select(LectureSessionOffering.course_offering_id).where(
                LectureSessionOffering.organization_id == actor.organization_id,
                LectureSessionOffering.branch_id == actor.branch_id,
                LectureSessionOffering.lecture_session_id == session.id,
            )).all()
            instructor = db.scalar(select(Employee).where(Employee.id == session.instructor_employee_id, Employee.organization_id == actor.organization_id, Employee.branch_id == actor.branch_id)) if session.instructor_employee_id else None
            room = db.scalar(select(Room).where(Room.id == session.room_id, Room.organization_id == actor.organization_id, Room.branch_id == actor.branch_id)) if session.room_id else None
            items.append({
                "id": session.id, "academic_term_id": session.academic_term_id,
                "title": session.title, "starts_at": session.starts_at.isoformat(),
                "ends_at": session.ends_at.isoformat(), "status": session.status,
                "instructor_employee_id": session.instructor_employee_id,
                "instructor_name": instructor.full_name if instructor else None,
                "room_id": session.room_id, "room_name": room.name if room else None,
                "course_offering_ids": offering_ids,
            })
        return {"items": items}


@router.post("/sessions", status_code=201)
def create_lecture_session(payload: LectureSessionCreate, actor: AttendanceAdminPrincipal = Depends(_schedule_admin)):
    try:
        with SessionLocal.begin() as db:
            _active_branch(db, actor)
            term = db.scalar(select(AcademicTerm).where(
                AcademicTerm.id == payload.academic_term_id, AcademicTerm.organization_id == actor.organization_id,
                AcademicTerm.status.in_({"planned", "active"}),
            ))
            if term is None:
                raise HTTPException(422, "الفصل الدراسي غير موجود أو مجمد أو مكتمل.")
            year = db.scalar(select(AcademicYear).where(
                AcademicYear.id == term.academic_year_id, AcademicYear.organization_id == actor.organization_id,
            ))
            if year is None or year.status not in {"planned", "active"}:
                raise HTTPException(409, "السنة الأكاديمية غير متاحة لإنشاء محاضرة.")
            instructor = db.scalar(select(Employee).where(
                Employee.id == payload.instructor_employee_id, Employee.organization_id == actor.organization_id,
                Employee.branch_id == actor.branch_id, Employee.status == "active",
            ))
            room = db.scalar(select(Room).where(
                Room.id == payload.room_id, Room.organization_id == actor.organization_id,
                Room.branch_id == actor.branch_id, Room.status == "active",
            ))
            if instructor is None:
                raise HTTPException(422, "الدكتور المسؤول غير موجود أو غير نشط في الفرع الحالي.")
            if room is None:
                raise HTTPException(422, "القاعة غير موجودة أو غير نشطة في الفرع الحالي.")
            if not session_fits_term(payload.starts_at, payload.ends_at, term.starts_on, term.ends_on):
                raise HTTPException(
                    422,
                    "يجب أن تقع المحاضرة بالكامل داخل الفصل. تاريخا الفصل شاملان، ويُسمح بالانتهاء حتى منتصف الليل التالي لليوم الأخير بتوقيت Africa/Khartoum.",
                )
            starts_at = payload.starts_at.astimezone(timezone.utc)
            ends_at = payload.ends_at.astimezone(timezone.utc)
            conflict = db.scalar(select(LectureSession.id).where(
                LectureSession.organization_id == actor.organization_id,
                LectureSession.branch_id == actor.branch_id,
                LectureSession.status == "scheduled",
                LectureSession.starts_at < ends_at,
                LectureSession.ends_at > starts_at,
                or_(LectureSession.instructor_employee_id == instructor.id, LectureSession.room_id == room.id),
            ).limit(1))
            if conflict is not None:
                raise HTTPException(409, "تعارض في الجدول: الدكتور أو القاعة مرتبطان بمحاضرة أخرى في الوقت نفسه.")
            row = LectureSession(
                organization_id=actor.organization_id, branch_id=actor.branch_id,
                academic_term_id=term.id, title=payload.title.strip(),
                starts_at=starts_at, ends_at=ends_at, status="scheduled",
                instructor_employee_id=instructor.id, room_id=room.id,
            )
            db.add(row); db.flush()
            return {
                "id": row.id, "academic_term_id": row.academic_term_id, "title": row.title,
                "starts_at": row.starts_at.isoformat(), "ends_at": row.ends_at.isoformat(),
                "status": row.status, "instructor_employee_id": instructor.id,
                "instructor_name": instructor.full_name, "room_id": room.id, "room_name": room.name,
                "course_offering_ids": [],
            }
    except IntegrityError as exc:
        raise HTTPException(409, "تعارض في بيانات جلسة المحاضرة.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر إنشاء جلسة المحاضرة.") from exc


@router.post("/sessions/{session_id}/offerings", status_code=201)
def attach_offering_to_session(session_id: int, payload: SessionOfferingInput, actor: AttendanceAdminPrincipal = Depends(_schedule_admin)):
    try:
        with SessionLocal.begin() as db:
            session = db.scalar(select(LectureSession).where(
                LectureSession.id == session_id, LectureSession.organization_id == actor.organization_id,
                LectureSession.branch_id == actor.branch_id,
            ))
            if session is None:
                raise HTTPException(404, "جلسة المحاضرة غير موجودة في الفرع الحالي.")
            if session.status != "scheduled":
                raise HTTPException(409, "لا يمكن تغيير المقررات المرتبطة بمحاضرة غير مجدولة.")
            offering = _offering_in_scope(db, payload.course_offering_id, actor)
            if offering.academic_year_id is None or offering.academic_stage_id is None:
                raise HTTPException(409, "لا يمكن ربط جلسة بطرح مقرر تاريخي غير محدد السنة والمرحلة؛ يجب إكمال الربط التاريخي الصريح أولاً.")
            term = db.scalar(select(AcademicTerm).where(
                AcademicTerm.id == session.academic_term_id,
                AcademicTerm.organization_id == actor.organization_id,
            ))
            if term is None or term.academic_stage_id is None:
                raise HTTPException(409, "جلسة المحاضرة مرتبطة بفصل تاريخي غير محدد المرحلة.")
            if offering.academic_term_id != session.academic_term_id:
                raise HTTPException(422, "يجب أن تكون جلسة المحاضرة وطرح المقرر في الفصل الدراسي نفسه.")
            if offering.academic_year_id != term.academic_year_id or offering.academic_stage_id != term.academic_stage_id:
                raise HTTPException(422, "السنة والمرحلة في طرح المقرر لا تتطابقان مع فصل جلسة المحاضرة.")
            if offering.status not in {"planned", "active"}:
                raise HTTPException(409, "طرح المقرر مغلق أو ملغى.")
            db.add(LectureSessionOffering(
                organization_id=actor.organization_id, branch_id=actor.branch_id,
                academic_term_id=session.academic_term_id, lecture_session_id=session.id,
                course_offering_id=offering.id,
            ))
            db.flush()
            return {
                "lecture_session_id": session.id, "course_offering_id": offering.id,
                "message": "تم ربط الطرح بالجلسة الفعلية نفسها. لا تنشأ جلسة أو واقعة حضور إضافية.",
            }
    except IntegrityError as exc:
        raise HTTPException(409, "طرح المقرر مرتبط بجلسة المحاضرة مسبقًا.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر ربط طرح المقرر بجلسة المحاضرة.") from exc
