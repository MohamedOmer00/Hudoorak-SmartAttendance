from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import SessionLocal
from backend.models.academic import (
    AcademicCalendarLock,
    AcademicGroup,
    AcademicHistoricalMappingBatch,
    AcademicHistoricalMappingEvent,
    AcademicStage,
    AcademicTerm,
    AcademicYear,
    Department,
    Specialization,
    StudentTermEnrollment,
    StudyLevel,
)
from backend.models.courses import (
    Course,
    CourseOffering,
    CourseOfferingGroup,
    StudentCourseEnrollment,
)
from backend.modules.attendance.api import AttendanceAdminPrincipal, _require_admin_permission
from backend.modules.dashboard.academic_admin_api import (
    _active_branch,
    _lock_academic_calendar,
    _lock_academic_year,
)

router = APIRouter(
    prefix="/api/v1/admin/academic/historical-mappings",
    tags=["Administration - Historical Academic Mapping"],
)

_structure_admin = _require_admin_permission("academic.structure.manage")


def _mapping_admin(
    actor: AttendanceAdminPrincipal = Depends(_structure_admin),
) -> AttendanceAdminPrincipal:
    # Mapping writes across enrolments and course history require both grants.
    if "academic.enrollments.manage" not in actor.permissions:
        raise HTTPException(
            status_code=403,
            detail="يتطلب ربط البيانات التاريخية صلاحية الهيكل الأكاديمي والتسجيلات معًا.",
        )
    return actor


class HistoricalLevelMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")
    study_level_id: int = Field(gt=0)
    department_id: int = Field(gt=0)
    academic_stage_id: int = Field(gt=0)


class HistoricalTermMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")
    academic_term_id: int = Field(gt=0)
    academic_stage_id: int = Field(gt=0)


class HistoricalMappingPreviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=8, max_length=500)
    levels: list[HistoricalLevelMapping] = Field(default_factory=list, max_length=5000)
    terms: list[HistoricalTermMapping] = Field(default_factory=list, max_length=5000)

    @model_validator(mode="after")
    def unique_source_ids(self):
        level_ids = [item.study_level_id for item in self.levels]
        term_ids = [item.academic_term_id for item in self.terms]
        if len(level_ids) != len(set(level_ids)):
            raise ValueError("لا يجوز تكرار رقم المستوى في طلب الربط.")
        if len(term_ids) != len(set(term_ids)):
            raise ValueError("لا يجوز تكرار رقم الفصل الدراسي في طلب الربط.")
        return self


class HistoricalMappingApplyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _json_value(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _json_dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=_json_value)


def _row_guard(row: Any) -> dict[str, Any]:
    return {
        column.name: _json_value(getattr(row, column.name))
        for column in row.__table__.columns
    }


def _current_scope_fields(row: Any, names: tuple[str, ...]) -> dict[str, Any]:
    return {name: _json_value(getattr(row, name)) for name in names}


def _build_mapping_plan(
    db,
    *,
    organization_id: int,
    branch_id: int,
    payload: HistoricalMappingPreviewInput,
) -> dict[str, Any]:
    """Build a deterministic, read-only map and detect every broken dependency."""
    blockers: list[dict[str, Any]] = []
    updates: list[dict[str, Any]] = []
    context_guards: dict[str, dict[str, Any]] = {}

    def block(table: str, row_id: int | None, code: str, message: str) -> None:
        blockers.append({
            "table": table,
            "id": row_id,
            "code": code,
            "message": message,
        })

    def add_update(table: str, row: Any, changes: dict[str, Any], scope_fields: tuple[str, ...]) -> None:
        before = _current_scope_fields(row, scope_fields)
        after = {key: _json_value(value) for key, value in changes.items()}
        updates.append({
            "table": table,
            "id": row.id,
            "row": row,
            "guard": _row_guard(row),
            "before": before,
            "after": after,
            "changes": changes,
        })

    level_choices = {item.study_level_id: item for item in payload.levels}
    term_choices = {item.academic_term_id: item for item in payload.terms}

    # All legacy source levels and terms must be explicitly accounted for.
    legacy_level_rows = db.scalars(select(StudyLevel).where(
        StudyLevel.organization_id == organization_id,
        StudyLevel.academic_stage_id.is_(None),
    ).order_by(StudyLevel.id)).all()
    legacy_term_rows = db.scalars(select(AcademicTerm).where(
        AcademicTerm.organization_id == organization_id,
        AcademicTerm.academic_stage_id.is_(None),
    ).order_by(AcademicTerm.id)).all()

    legacy_level_ids = {row.id for row in legacy_level_rows}
    legacy_term_ids = {row.id for row in legacy_term_rows}

    for missing_id in sorted(legacy_level_ids - set(level_choices)):
        block("study_levels", missing_id, "level_mapping_missing", "لم يُحدد المستوى التاريخي ضمن اختيارات المرحلة.")
    for extra_id in sorted(set(level_choices) - legacy_level_ids):
        block("study_levels", extra_id, "level_not_legacy", "المستوى غير موجود أو سبق ربطه بمرحلة.")
    for missing_id in sorted(legacy_term_ids - set(term_choices)):
        block("academic_terms", missing_id, "term_mapping_missing", "لم يُحدد الفصل التاريخي ضمن اختيارات المرحلة.")
    for extra_id in sorted(set(term_choices) - legacy_term_ids):
        block("academic_terms", extra_id, "term_not_legacy", "الفصل غير موجود أو سبق ربطه بمرحلة.")

    # Existing mapped rows form the trusted parent context for this batch.
    effective_levels: dict[int, dict[str, Any]] = {}
    for row in db.scalars(select(StudyLevel).where(
        StudyLevel.organization_id == organization_id,
        StudyLevel.academic_stage_id.is_not(None),
    )).all():
        effective_levels[row.id] = {
            "specialization_id": row.specialization_id,
            "department_id": row.department_id,
            "academic_stage_id": row.academic_stage_id,
        }

    mapped_pairs: set[tuple[int, int]] = set()
    for row in legacy_level_rows:
        choice = level_choices.get(row.id)
        if choice is None:
            continue
        specialization = db.scalar(select(Specialization).where(
            Specialization.id == row.specialization_id,
            Specialization.organization_id == organization_id,
        ))
        stage = db.scalar(select(AcademicStage).where(
            AcademicStage.id == choice.academic_stage_id,
            AcademicStage.organization_id == organization_id,
        ))
        if specialization is None:
            block("study_levels", row.id, "specialization_missing", "التخصص المرتبط بالمستوى غير موجود في المؤسسة.")
            continue
        if specialization.department_id != choice.department_id:
            block("study_levels", row.id, "department_mismatch", "القسم المحدد لا يطابق القسم المالك للتخصص.")
            continue
        if stage is None:
            block("study_levels", row.id, "stage_missing", "المرحلة المحددة غير موجودة في المؤسسة.")
            continue
        if stage.department_id != choice.department_id:
            block("study_levels", row.id, "stage_department_mismatch", "المرحلة لا تتبع القسم المحدد.")
            continue
        pair = (row.specialization_id, stage.id)
        if pair in mapped_pairs:
            block("study_levels", row.id, "duplicate_stage_level", "يوجد مستوى آخر في دفعة الربط نفسها للتخصص والمرحلة.")
            continue
        mapped_pairs.add(pair)
        duplicate = db.scalar(select(StudyLevel.id).where(
            StudyLevel.organization_id == organization_id,
            StudyLevel.specialization_id == row.specialization_id,
            StudyLevel.academic_stage_id == stage.id,
            StudyLevel.id != row.id,
        ).limit(1))
        if duplicate is not None:
            block("study_levels", row.id, "stage_level_exists", "يوجد مستوى مرتبط بالفعل بالتخصص والمرحلة المحددين.")
            continue
        effective_levels[row.id] = {
            "specialization_id": row.specialization_id,
            "department_id": choice.department_id,
            "academic_stage_id": stage.id,
        }
        add_update(
            "study_levels", row,
            {"department_id": choice.department_id, "academic_stage_id": stage.id},
            ("department_id", "academic_stage_id"),
        )

    # Explicit term mappings must meet date, code, overlap and two-term rules.
    effective_terms: dict[int, dict[str, Any]] = {}
    existing_mapped_terms = db.scalars(select(AcademicTerm).where(
        AcademicTerm.organization_id == organization_id,
        AcademicTerm.academic_stage_id.is_not(None),
    )).all()
    for row in existing_mapped_terms:
        effective_terms[row.id] = {
            "academic_year_id": row.academic_year_id,
            "academic_stage_id": row.academic_stage_id,
            "starts_on": row.starts_on,
            "ends_on": row.ends_on,
            "code": row.code,
        }

    planned_terms_by_pair: dict[tuple[int, int], list[tuple[AcademicTerm, AcademicStage]]] = {}
    for row in legacy_term_rows:
        choice = term_choices.get(row.id)
        if choice is None:
            continue
        stage = db.scalar(select(AcademicStage).where(
            AcademicStage.id == choice.academic_stage_id,
            AcademicStage.organization_id == organization_id,
        ))
        year = db.scalar(select(AcademicYear).where(
            AcademicYear.id == row.academic_year_id,
            AcademicYear.organization_id == organization_id,
        ))
        if stage is None:
            block("academic_terms", row.id, "stage_missing", "المرحلة المحددة للفصل غير موجودة في المؤسسة.")
            continue
        if year is None:
            block("academic_terms", row.id, "year_missing", "السنة الأكاديمية المرتبطة بالفصل غير موجودة.")
            continue
        if row.starts_on < year.starts_on or row.ends_on > year.ends_on:
            block("academic_terms", row.id, "term_outside_year", "تواريخ الفصل لا تقع بالكامل داخل حدود السنة الأكاديمية.")
            continue
        pair = (year.id, stage.id)
        planned_terms_by_pair.setdefault(pair, []).append((row, stage))
        effective_terms[row.id] = {
            "academic_year_id": year.id,
            "academic_stage_id": stage.id,
            "starts_on": row.starts_on,
            "ends_on": row.ends_on,
            "code": row.code,
        }
        add_update("academic_terms", row, {"academic_stage_id": stage.id}, ("academic_stage_id",))

    for pair, proposed in planned_terms_by_pair.items():
        year_id, stage_id = pair
        already = [
            row for row in existing_mapped_terms
            if row.academic_year_id == year_id and row.academic_stage_id == stage_id
        ]
        combined = [
            (row.starts_on, row.ends_on, row.id, row.code)
            for row in already
        ] + [
            (row.starts_on, row.ends_on, row.id, row.code)
            for row, _ in proposed
        ]
        if len(combined) > 2:
            for row, _ in proposed:
                block("academic_terms", row.id, "term_limit_exceeded", "تتجاوز هذه المرحلة حد فصلين في السنة الأكاديمية.")
        for idx, left in enumerate(combined):
            for right in combined[idx + 1:]:
                if left[3] == right[3]:
                    for row, _ in proposed:
                        if row.id in {left[2], right[2]}:
                            block("academic_terms", row.id, "duplicate_term_code", "رمز الفصل مستخدم بالفعل في المرحلة والسنة المحددتين.")
                if left[0] <= right[1] and left[1] >= right[0]:
                    for row, _ in proposed:
                        if row.id in {left[2], right[2]}:
                            block("academic_terms", row.id, "term_overlap", "يتداخل الفصل مع فصل آخر في المرحلة والسنة نفسيهما.")

    # A legacy group's stage is derived only from its already-validated level.
    effective_groups: dict[int, dict[str, Any]] = {}
    all_groups = db.scalars(select(AcademicGroup).where(
        AcademicGroup.organization_id == organization_id,
        AcademicGroup.branch_id == branch_id,
    )).all()
    for row in all_groups:
        if row.academic_stage_id is not None:
            effective_groups[row.id] = {
                "academic_year_id": row.academic_year_id,
                "academic_stage_id": row.academic_stage_id,
                "specialization_id": row.specialization_id,
                "study_level_id": row.study_level_id,
            }
            continue
        level_scope = effective_levels.get(row.study_level_id)
        specialization = db.scalar(select(Specialization).where(
            Specialization.id == row.specialization_id,
            Specialization.organization_id == organization_id,
        ))
        if level_scope is None:
            block("academic_groups", row.id, "group_level_unmapped", "لا يمكن تحديد مرحلة المجموعة قبل ربط مستواها صراحةً.")
            continue
        if level_scope["specialization_id"] != row.specialization_id:
            block("academic_groups", row.id, "group_specialization_mismatch", "تخصص المجموعة لا يطابق تخصص المستوى المرتبط بها.")
            continue
        stage = db.scalar(select(AcademicStage).where(
            AcademicStage.id == level_scope["academic_stage_id"],
            AcademicStage.organization_id == organization_id,
        ))
        if specialization is None or stage is None or specialization.department_id != stage.department_id:
            block("academic_groups", row.id, "group_department_mismatch", "قسم تخصص المجموعة لا يطابق قسم مرحلتها.")
            continue
        effective_groups[row.id] = {
            "academic_year_id": row.academic_year_id,
            "academic_stage_id": stage.id,
            "specialization_id": row.specialization_id,
            "study_level_id": row.study_level_id,
        }
        add_update("academic_groups", row, {"academic_stage_id": stage.id}, ("academic_stage_id",))

    # Student-term enrolments inherit scope only when both parent records agree.
    effective_enrollments: dict[int, dict[str, Any]] = {}
    legacy_enrollments = db.scalars(select(StudentTermEnrollment).where(
        StudentTermEnrollment.organization_id == organization_id,
        StudentTermEnrollment.branch_id == branch_id,
        StudentTermEnrollment.academic_year_id.is_(None),
        StudentTermEnrollment.academic_stage_id.is_(None),
    )).all()
    for row in legacy_enrollments:
        term_scope = effective_terms.get(row.academic_term_id)
        group_scope = effective_groups.get(row.academic_group_id)
        if term_scope is None or group_scope is None:
            block("student_term_enrollments", row.id, "enrollment_parent_unmapped", "الفصل أو المجموعة المرتبطان بالتسجيل لم يُربطا بمرحلة بعد.")
            continue
        if (
            term_scope["academic_year_id"] != group_scope["academic_year_id"]
            or term_scope["academic_stage_id"] != group_scope["academic_stage_id"]
            or term_scope["academic_year_id"] is None
            or term_scope["academic_stage_id"] is None
        ):
            block("student_term_enrollments", row.id, "enrollment_scope_mismatch", "السنة أو المرحلة في الفصل لا تطابق المجموعة.")
            continue
        effective_enrollments[row.id] = {
            "academic_year_id": term_scope["academic_year_id"],
            "academic_stage_id": term_scope["academic_stage_id"],
            "academic_term_id": row.academic_term_id,
            "academic_group_id": row.academic_group_id,
        }
        add_update(
            "student_term_enrollments", row,
            {
                "academic_year_id": term_scope["academic_year_id"],
                "academic_stage_id": term_scope["academic_stage_id"],
            },
            ("academic_year_id", "academic_stage_id"),
        )

    for row in db.scalars(select(StudentTermEnrollment).where(
        StudentTermEnrollment.organization_id == organization_id,
        StudentTermEnrollment.branch_id == branch_id,
        StudentTermEnrollment.academic_year_id.is_not(None),
        StudentTermEnrollment.academic_stage_id.is_not(None),
    )).all():
        effective_enrollments[row.id] = {
            "academic_year_id": row.academic_year_id,
            "academic_stage_id": row.academic_stage_id,
            "academic_term_id": row.academic_term_id,
            "academic_group_id": row.academic_group_id,
        }

    # Course offerings inherit from their term and level, with department checks.
    effective_offerings: dict[int, dict[str, Any]] = {}
    legacy_offerings = db.scalars(select(CourseOffering).where(
        CourseOffering.organization_id == organization_id,
        CourseOffering.branch_id == branch_id,
        CourseOffering.academic_year_id.is_(None),
        CourseOffering.academic_stage_id.is_(None),
    )).all()
    for row in legacy_offerings:
        term_scope = effective_terms.get(row.academic_term_id)
        level_scope = effective_levels.get(row.study_level_id)
        specialization = db.scalar(select(Specialization).where(
            Specialization.id == row.specialization_id,
            Specialization.organization_id == organization_id,
        ))
        course = db.scalar(select(Course).where(
            Course.id == row.course_id,
            Course.organization_id == organization_id,
        ))
        if term_scope is None or level_scope is None:
            block("course_offerings", row.id, "offering_parent_unmapped", "الفصل أو المستوى المرتبط بالطرح لم يُربط بمرحلة بعد.")
            continue
        if (
            level_scope["specialization_id"] != row.specialization_id
            or level_scope["academic_stage_id"] != term_scope["academic_stage_id"]
            or term_scope["academic_year_id"] is None
        ):
            block("course_offerings", row.id, "offering_stage_mismatch", "المستوى والتخصص والفصل لا يتطابقون في المرحلة والسنة.")
            continue
        if specialization is None or course is None or specialization.department_id != course.department_id:
            block("course_offerings", row.id, "offering_department_mismatch", "قسم المقرر لا يطابق قسم التخصص.")
            continue
        effective_offerings[row.id] = {
            "academic_term_id": row.academic_term_id,
            "academic_year_id": term_scope["academic_year_id"],
            "academic_stage_id": term_scope["academic_stage_id"],
            "specialization_id": row.specialization_id,
            "study_level_id": row.study_level_id,
        }
        add_update(
            "course_offerings", row,
            {
                "academic_year_id": term_scope["academic_year_id"],
                "academic_stage_id": term_scope["academic_stage_id"],
            },
            ("academic_year_id", "academic_stage_id"),
        )

    for row in db.scalars(select(CourseOffering).where(
        CourseOffering.organization_id == organization_id,
        CourseOffering.branch_id == branch_id,
        CourseOffering.academic_year_id.is_not(None),
        CourseOffering.academic_stage_id.is_not(None),
    )).all():
        effective_offerings[row.id] = {
            "academic_term_id": row.academic_term_id,
            "academic_year_id": row.academic_year_id,
            "academic_stage_id": row.academic_stage_id,
            "specialization_id": row.specialization_id,
            "study_level_id": row.study_level_id,
        }

    # Existing offering/group links are populated from two verified parents.
    effective_offering_groups: dict[tuple[int, int, int], dict[str, Any]] = {}
    legacy_links = db.scalars(select(CourseOfferingGroup).where(
        CourseOfferingGroup.organization_id == organization_id,
        CourseOfferingGroup.branch_id == branch_id,
        CourseOfferingGroup.academic_year_id.is_(None),
        CourseOfferingGroup.academic_stage_id.is_(None),
    )).all()
    for row in legacy_links:
        offering_scope = effective_offerings.get(row.course_offering_id)
        group_scope = effective_groups.get(row.academic_group_id)
        if offering_scope is None or group_scope is None:
            block("course_offering_groups", row.id, "offering_group_parent_unmapped", "الطرح أو المجموعة المرتبطان لا يملكان نطاقًا أكاديميًا محددًا.")
            continue
        if (
            offering_scope["academic_term_id"] != row.academic_term_id
            or group_scope["academic_year_id"] != offering_scope["academic_year_id"]
            or group_scope["academic_stage_id"] != offering_scope["academic_stage_id"]
            or group_scope["specialization_id"] != offering_scope["specialization_id"]
            or group_scope["study_level_id"] != offering_scope["study_level_id"]
        ):
            block("course_offering_groups", row.id, "offering_group_scope_mismatch", "نطاق الطرح والمجموعة والفصل غير متطابق.")
            continue
        scope = {
            "academic_term_id": row.academic_term_id,
            "course_offering_id": row.course_offering_id,
            "academic_group_id": row.academic_group_id,
            "academic_year_id": offering_scope["academic_year_id"],
            "academic_stage_id": offering_scope["academic_stage_id"],
        }
        effective_offering_groups[(row.course_offering_id, row.academic_group_id, row.academic_term_id)] = scope
        add_update(
            "course_offering_groups", row,
            {
                "academic_year_id": offering_scope["academic_year_id"],
                "academic_stage_id": offering_scope["academic_stage_id"],
            },
            ("academic_year_id", "academic_stage_id"),
        )

    for row in db.scalars(select(CourseOfferingGroup).where(
        CourseOfferingGroup.organization_id == organization_id,
        CourseOfferingGroup.branch_id == branch_id,
        CourseOfferingGroup.academic_year_id.is_not(None),
        CourseOfferingGroup.academic_stage_id.is_not(None),
    )).all():
        effective_offering_groups[(row.course_offering_id, row.academic_group_id, row.academic_term_id)] = {
            "academic_term_id": row.academic_term_id,
            "course_offering_id": row.course_offering_id,
            "academic_group_id": row.academic_group_id,
            "academic_year_id": row.academic_year_id,
            "academic_stage_id": row.academic_stage_id,
        }

    # Student/course links inherit scope only if the enrolment and eligible
    # offering/group relation both resolve to the same stage and year.
    legacy_course_enrollments = db.scalars(select(StudentCourseEnrollment).where(
        StudentCourseEnrollment.organization_id == organization_id,
        StudentCourseEnrollment.branch_id == branch_id,
        StudentCourseEnrollment.academic_year_id.is_(None),
        StudentCourseEnrollment.academic_stage_id.is_(None),
    )).all()
    for row in legacy_course_enrollments:
        enrollment_scope = effective_enrollments.get(row.student_term_enrollment_id)
        link_scope = effective_offering_groups.get((
            row.course_offering_id, row.academic_group_id, row.academic_term_id
        ))
        if enrollment_scope is None or link_scope is None:
            block("student_course_enrollments", row.id, "student_course_parent_unmapped", "تسجيل الطالب أو رابط أهلية المقرر غير محدد المرحلة.")
            continue
        if (
            enrollment_scope["academic_term_id"] != row.academic_term_id
            or enrollment_scope["academic_group_id"] != row.academic_group_id
            or link_scope["academic_year_id"] != enrollment_scope["academic_year_id"]
            or link_scope["academic_stage_id"] != enrollment_scope["academic_stage_id"]
        ):
            block("student_course_enrollments", row.id, "student_course_scope_mismatch", "نطاق تسجيل الطالب ورابط المقرر غير متطابق.")
            continue
        add_update(
            "student_course_enrollments", row,
            {
                "academic_year_id": enrollment_scope["academic_year_id"],
                "academic_stage_id": enrollment_scope["academic_stage_id"],
            },
            ("academic_year_id", "academic_stage_id"),
        )

    updates.sort(key=lambda item: (item["table"], item["id"]))
    blockers.sort(key=lambda item: (item["table"], item["id"] or 0, item["code"]))
    counts: dict[str, int] = {}
    for item in updates:
        counts[item["table"]] = counts.get(item["table"], 0) + 1

    # Include all source and parent rows that informed this preview. A
    # parent edit after review must invalidate the snapshot even when the
    # resulting relationships would still pass validation.
    tenant_context = (
        ("departments", Department, Department.organization_id == organization_id),
        ("specializations", Specialization, Specialization.organization_id == organization_id),
        ("academic_stages", AcademicStage, AcademicStage.organization_id == organization_id),
        ("academic_years", AcademicYear, AcademicYear.organization_id == organization_id),
        ("study_levels", StudyLevel, StudyLevel.organization_id == organization_id),
        ("academic_terms", AcademicTerm, AcademicTerm.organization_id == organization_id),
        ("courses", Course, Course.organization_id == organization_id),
    )
    branch_context = (
        ("academic_groups", AcademicGroup, (AcademicGroup.organization_id == organization_id) & (AcademicGroup.branch_id == branch_id)),
        ("student_term_enrollments", StudentTermEnrollment, (StudentTermEnrollment.organization_id == organization_id) & (StudentTermEnrollment.branch_id == branch_id)),
        ("course_offerings", CourseOffering, (CourseOffering.organization_id == organization_id) & (CourseOffering.branch_id == branch_id)),
        ("course_offering_groups", CourseOfferingGroup, (CourseOfferingGroup.organization_id == organization_id) & (CourseOfferingGroup.branch_id == branch_id)),
        ("student_course_enrollments", StudentCourseEnrollment, (StudentCourseEnrollment.organization_id == organization_id) & (StudentCourseEnrollment.branch_id == branch_id)),
    )
    for table_name, model, predicate in tenant_context + branch_context:
        for context_row in db.scalars(select(model).where(predicate)).all():
            context_guards[f"{table_name}:{context_row.id}"] = _row_guard(context_row)

    fingerprint_data = {
        "organization_id": organization_id,
        "branch_id": branch_id,
        "request": payload.model_dump(mode="json"),
        "context": context_guards,
        "updates": [
            {
                "table": item["table"],
                "id": item["id"],
                "guard": item["guard"],
                "after": item["after"],
            }
            for item in updates
        ],
        "blockers": blockers,
    }
    fingerprint = hashlib.sha256(_json_dump(fingerprint_data).encode("utf-8")).hexdigest()
    return {
        "updates": updates,
        "blockers": blockers,
        "counts": counts,
        "fingerprint": fingerprint,
        "mapped_rows": len(updates),
        "request": payload.model_dump(mode="json"),
    }


def _batch_payload(batch: AcademicHistoricalMappingBatch) -> dict[str, Any]:
    preview = json.loads(batch.preview_payload)
    return {
        "id": batch.id,
        "organization_id": batch.organization_id,
        "branch_id": batch.branch_id,
        "status": batch.status,
        "reason": batch.reason,
        "created_by": batch.created_by,
        "reviewed_by": batch.reviewed_by,
        "created_at": _json_value(batch.created_at),
        "reviewed_at": _json_value(batch.reviewed_at),
        "applied_at": _json_value(batch.applied_at),
        "fingerprint": batch.fingerprint,
        "mapping": json.loads(batch.mapping_payload),
        "mapped_rows": batch.mapped_rows,
        "counts": preview.get("counts", {}),
        "blocker_count": preview.get("blocker_count", 0),
        "blockers": preview.get("blockers", []),
    }


@router.get("/unmapped")
def list_unmapped_historical_records(
    actor: AttendanceAdminPrincipal = Depends(_mapping_admin),
):
    with SessionLocal() as db:
        _active_branch(db, actor)
        levels = db.scalars(select(StudyLevel).where(
            StudyLevel.organization_id == actor.organization_id,
            StudyLevel.academic_stage_id.is_(None),
        ).order_by(StudyLevel.id)).all()
        terms = db.scalars(select(AcademicTerm).where(
            AcademicTerm.organization_id == actor.organization_id,
            AcademicTerm.academic_stage_id.is_(None),
        ).order_by(AcademicTerm.id)).all()
        groups = db.scalars(select(AcademicGroup).where(
            AcademicGroup.organization_id == actor.organization_id,
            AcademicGroup.branch_id == actor.branch_id,
            AcademicGroup.academic_stage_id.is_(None),
        )).all()
        enrolments = db.scalars(select(StudentTermEnrollment).where(
            StudentTermEnrollment.organization_id == actor.organization_id,
            StudentTermEnrollment.branch_id == actor.branch_id,
            StudentTermEnrollment.academic_year_id.is_(None),
            StudentTermEnrollment.academic_stage_id.is_(None),
        )).all()
        offerings = db.scalars(select(CourseOffering).where(
            CourseOffering.organization_id == actor.organization_id,
            CourseOffering.branch_id == actor.branch_id,
            CourseOffering.academic_year_id.is_(None),
            CourseOffering.academic_stage_id.is_(None),
        )).all()
        links = db.scalars(select(CourseOfferingGroup).where(
            CourseOfferingGroup.organization_id == actor.organization_id,
            CourseOfferingGroup.branch_id == actor.branch_id,
            CourseOfferingGroup.academic_year_id.is_(None),
            CourseOfferingGroup.academic_stage_id.is_(None),
        )).all()
        student_courses = db.scalars(select(StudentCourseEnrollment).where(
            StudentCourseEnrollment.organization_id == actor.organization_id,
            StudentCourseEnrollment.branch_id == actor.branch_id,
            StudentCourseEnrollment.academic_year_id.is_(None),
            StudentCourseEnrollment.academic_stage_id.is_(None),
        )).all()

        return {
            "organization_id": actor.organization_id,
            "branch_id": actor.branch_id,
            "levels": [{
                "study_level_id": row.id,
                "specialization_id": row.specialization_id,
                "code": row.code,
                "name": row.name,
                "sequence_no": row.sequence_no,
                "department_id": db.scalar(select(Specialization.department_id).where(
                    Specialization.id == row.specialization_id,
                    Specialization.organization_id == actor.organization_id,
                )),
            } for row in levels],
            "terms": [{
                "academic_term_id": row.id,
                "academic_year_id": row.academic_year_id,
                "code": row.code,
                "name": row.name,
                "starts_on": row.starts_on.isoformat(),
                "ends_on": row.ends_on.isoformat(),
            } for row in terms],
            "branch_unmapped_counts": {
                "academic_groups": len(groups),
                "student_term_enrollments": len(enrolments),
                "course_offerings": len(offerings),
                "course_offering_groups": len(links),
                "student_course_enrollments": len(student_courses),
            },
            "stages": [{
                "id": row.id,
                "department_id": row.department_id,
                "code": row.code,
                "name": row.name,
                "status": row.status,
            } for row in db.scalars(select(AcademicStage).where(
                AcademicStage.organization_id == actor.organization_id,
            ).order_by(AcademicStage.department_id, AcademicStage.sequence_no)).all()],
        }


@router.post("/preview", status_code=201)
def preview_historical_mapping(
    payload: HistoricalMappingPreviewInput,
    actor: AttendanceAdminPrincipal = Depends(_mapping_admin),
):
    try:
        with SessionLocal.begin() as db:
            _active_branch(db, actor)
            plan = _build_mapping_plan(
                db,
                organization_id=actor.organization_id,
                branch_id=actor.branch_id,
                payload=payload,
            )
            preview = {
                "counts": plan["counts"],
                "blocker_count": len(plan["blockers"]),
                "blockers": plan["blockers"][:300],
            }
            batch = AcademicHistoricalMappingBatch(
                organization_id=actor.organization_id,
                branch_id=actor.branch_id,
                created_by=str(actor.user_id),
                status="ready" if not plan["blockers"] else "blocked",
                reason=payload.reason.strip(),
                mapping_payload=_json_dump(plan["request"]),
                preview_payload=_json_dump(preview),
                fingerprint=plan["fingerprint"],
                mapped_rows=plan["mapped_rows"],
            )
            db.add(batch)
            db.flush()
            return _batch_payload(batch)
    except IntegrityError as exc:
        raise HTTPException(409, "تعارض أثناء تسجيل معاينة الربط التاريخي.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر إنشاء معاينة الربط التاريخي.") from exc


@router.get("/{batch_id}")
def get_historical_mapping_batch(
    batch_id: int,
    actor: AttendanceAdminPrincipal = Depends(_mapping_admin),
):
    with SessionLocal() as db:
        batch = db.scalar(select(AcademicHistoricalMappingBatch).where(
            AcademicHistoricalMappingBatch.id == batch_id,
            AcademicHistoricalMappingBatch.organization_id == actor.organization_id,
            AcademicHistoricalMappingBatch.branch_id == actor.branch_id,
        ))
        if batch is None:
            raise HTTPException(404, "دفعة الربط التاريخي غير موجودة في النطاق الحالي.")
        return _batch_payload(batch)


@router.get("/{batch_id}/events")
def list_historical_mapping_events(
    batch_id: int,
    actor: AttendanceAdminPrincipal = Depends(_mapping_admin),
):
    with SessionLocal() as db:
        batch = db.scalar(select(AcademicHistoricalMappingBatch.id).where(
            AcademicHistoricalMappingBatch.id == batch_id,
            AcademicHistoricalMappingBatch.organization_id == actor.organization_id,
            AcademicHistoricalMappingBatch.branch_id == actor.branch_id,
        ))
        if batch is None:
            raise HTTPException(404, "دفعة الربط التاريخي غير موجودة في النطاق الحالي.")
        rows = db.scalars(select(AcademicHistoricalMappingEvent).where(
            AcademicHistoricalMappingEvent.batch_id == batch_id,
            AcademicHistoricalMappingEvent.organization_id == actor.organization_id,
            AcademicHistoricalMappingEvent.branch_id == actor.branch_id,
        ).order_by(AcademicHistoricalMappingEvent.id)).all()
        return {"items": [{
            "id": row.id,
            "source_table": row.source_table,
            "source_id": row.source_id,
            "before": json.loads(row.before_values),
            "after": json.loads(row.after_values),
            "created_by": row.created_by,
            "occurred_at": _json_value(row.occurred_at),
        } for row in rows]}


@router.post("/{batch_id}/apply")
def apply_historical_mapping(
    batch_id: int,
    payload: HistoricalMappingApplyInput,
    actor: AttendanceAdminPrincipal = Depends(_mapping_admin),
):
    del payload
    try:
        with SessionLocal.begin() as db:
            batch = db.scalar(select(AcademicHistoricalMappingBatch).where(
                AcademicHistoricalMappingBatch.id == batch_id,
                AcademicHistoricalMappingBatch.organization_id == actor.organization_id,
                AcademicHistoricalMappingBatch.branch_id == actor.branch_id,
            ))
            if batch is None:
                raise HTTPException(404, "دفعة الربط التاريخي غير موجودة في النطاق الحالي.")
            if batch.status != "ready":
                raise HTTPException(409, "لا يمكن تطبيق دفعة محجوبة أو مطبقة أو قديمة.")
            if str(actor.user_id) == batch.created_by:
                raise HTTPException(
                    status_code=409,
                    detail="يجب أن يراجع مسؤول ثانٍ المعاينة ويطبقها؛ لا يسمح لمن أنشأها بالتطبيق.",
                )

            request_data = json.loads(batch.mapping_payload)
            mapping_payload = HistoricalMappingPreviewInput.model_validate(request_data)

            # Acquire locks before re-reading the previewed rows. The data is
            # revalidated inside this same transaction, not trusted from preview.
            lock_pairs: set[tuple[int, int]] = set()
            for item in mapping_payload.terms:
                term = db.scalar(select(AcademicTerm).where(
                    AcademicTerm.id == item.academic_term_id,
                    AcademicTerm.organization_id == actor.organization_id,
                ))
                if term is not None:
                    lock_pairs.add((term.academic_year_id, item.academic_stage_id))
            for year_id, stage_id in sorted(lock_pairs):
                _lock_academic_year(db, actor.organization_id, year_id)
                _lock_academic_calendar(db, actor.organization_id, year_id, stage_id)
            lock_queries = (
                select(Department).where(Department.organization_id == actor.organization_id),
                select(Specialization).where(Specialization.organization_id == actor.organization_id),
                select(AcademicStage).where(AcademicStage.organization_id == actor.organization_id),
                select(AcademicYear).where(AcademicYear.organization_id == actor.organization_id),
                select(StudyLevel).where(StudyLevel.organization_id == actor.organization_id),
                select(AcademicTerm).where(AcademicTerm.organization_id == actor.organization_id),
                select(Course).where(Course.organization_id == actor.organization_id),
                select(AcademicGroup).where(
                    AcademicGroup.organization_id == actor.organization_id,
                    AcademicGroup.branch_id == actor.branch_id,
                ),
                select(StudentTermEnrollment).where(
                    StudentTermEnrollment.organization_id == actor.organization_id,
                    StudentTermEnrollment.branch_id == actor.branch_id,
                ),
                select(CourseOffering).where(
                    CourseOffering.organization_id == actor.organization_id,
                    CourseOffering.branch_id == actor.branch_id,
                ),
                select(CourseOfferingGroup).where(
                    CourseOfferingGroup.organization_id == actor.organization_id,
                    CourseOfferingGroup.branch_id == actor.branch_id,
                ),
                select(StudentCourseEnrollment).where(
                    StudentCourseEnrollment.organization_id == actor.organization_id,
                    StudentCourseEnrollment.branch_id == actor.branch_id,
                ),
            )
            for lock_query in lock_queries:
                db.scalars(lock_query.with_for_update()).all()

            plan = _build_mapping_plan(
                db,
                organization_id=actor.organization_id,
                branch_id=actor.branch_id,
                payload=mapping_payload,
            )
            if plan["blockers"] or plan["fingerprint"] != batch.fingerprint:
                batch.status = "stale"
                batch.preview_payload = _json_dump({
                    "counts": plan["counts"],
                    "blocker_count": len(plan["blockers"]),
                    "blockers": plan["blockers"][:300],
                    "stale": True,
                })
                db.flush()
                return {
                    "id": batch.id,
                    "status": batch.status,
                    "message": "تغيرت البيانات بعد المعاينة أو ظهرت تعارضات؛ لم يتم تعديل أي سجل. أنشئ معاينة جديدة.",
                    "blocker_count": len(plan["blockers"]),
                    "blockers": plan["blockers"][:300],
                }

            now = datetime.now(timezone.utc)
            table_order = (
                "study_levels",
                "academic_terms",
                "academic_groups",
                "student_term_enrollments",
                "course_offerings",
                "course_offering_groups",
                "student_course_enrollments",
            )
            for source_table in table_order:
                for item in (entry for entry in plan["updates"] if entry["table"] == source_table):
                    row = item["row"]
                    for key, value in item["changes"].items():
                        setattr(row, key, value)
                    db.add(AcademicHistoricalMappingEvent(
                        organization_id=actor.organization_id,
                        branch_id=actor.branch_id,
                        batch_id=batch.id,
                        source_table=item["table"],
                        source_id=item["id"],
                        before_values=_json_dump(item["before"]),
                        after_values=_json_dump(item["after"]),
                        created_by=str(actor.user_id),
                        occurred_at=now,
                    ))
                # Force parent scope changes to be persisted before children
                # reference them through the composite foreign-key constraints.
                db.flush()
            batch.status = "applied"
            batch.reviewed_by = str(actor.user_id)
            batch.reviewed_at = now
            batch.applied_at = now
            batch.mapped_rows = len(plan["updates"])
            db.flush()
            return {
                "id": batch.id,
                "status": batch.status,
                "created_by": batch.created_by,
                "reviewed_by": batch.reviewed_by,
                "mapped_rows": batch.mapped_rows,
                "counts": plan["counts"],
                "message": "تم تطبيق الربط التاريخي بعد مراجعة مستقلة، مع حفظ سجل تدقيق لكل صف ودون إنشاء سجلات أكاديمية جديدة.",
            }
    except IntegrityError as exc:
        raise HTTPException(409, "فشل تطبيق الربط بسبب تعارض سلامة بيانات؛ تم التراجع عن الدفعة كاملة.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "تعذر تطبيق دفعة الربط التاريخي؛ تم التراجع عن المعاملة.") from exc
