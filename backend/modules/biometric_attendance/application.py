from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from backend.models.courses import LectureAttendance, LectureSession
from .contracts import (
    BiometricAttendanceCommand,
    BiometricAttendanceResult,
    FaceMatcher,
    FrameSource,
    PresentationAttackDetector,
)
from .eligibility import candidate_is_still_eligible, load_eligible_face_templates


class BiometricAttendanceError(Exception):
    def __init__(self, code: str, message: str, http_status: int = 409):
        super().__init__(message)
        self.code = code
        self.http_status = http_status


class BiometricLectureAttendanceService:
    """Coordinates capture -> PAD -> identity -> eligibility -> idempotent write.

    No provider is trusted merely because it is loaded. Both PAD and face
    recognition must report ready AND calibrated before this service proceeds.
    """

    MIN_FRAMES = 3
    MAX_CAPTURE_AGE = timedelta(seconds=3)
    MAX_CAPTURE_SPAN = timedelta(seconds=8)

    def __init__(
        self,
        *,
        frame_source: FrameSource,
        pad_provider: PresentationAttackDetector,
        face_matcher: FaceMatcher,
        clock=None,
    ):
        self.frame_source = frame_source
        self.pad_provider = pad_provider
        self.face_matcher = face_matcher
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def readiness(self) -> dict:
        frame = self.frame_source.readiness()
        pad = self.pad_provider.readiness()
        matcher = self.face_matcher.readiness()
        enabled = (
            frame.ready
            and pad.ready
            and pad.calibrated
            and matcher.ready
            and matcher.calibrated
        )
        return {
            "automatic_attendance_enabled": enabled,
            "frame_source": {
                "provider": frame.provider,
                "ready": frame.ready,
                "reason": frame.reason,
            },
            "pad": {
                "provider": pad.provider,
                "model_version": pad.model_version,
                "ready": pad.ready,
                "calibrated": pad.calibrated,
                "reason": pad.reason,
            },
            "face_recognition": {
                "provider": matcher.provider,
                "model_version": matcher.model_version,
                "ready": matcher.ready,
                "calibrated": matcher.calibrated,
                "reason": matcher.reason,
            },
        }

    def record(self, db, command: BiometricAttendanceCommand) -> BiometricAttendanceResult:
        readiness = self.readiness()
        if not readiness["automatic_attendance_enabled"]:
            raise BiometricAttendanceError(
                "BIOMETRIC_PIPELINE_NOT_READY",
                "الحضور الآلي معطّل: مصدر الإطارات أو PAD أو التعرف لم يجتز متطلبات الجاهزية والمعايرة.",
                503,
            )

        lecture = db.scalar(
            select(LectureSession).where(
                LectureSession.id == command.lecture_session_id,
                LectureSession.organization_id == command.organization_id,
                LectureSession.branch_id == command.branch_id,
            )
        )
        if lecture is None:
            raise BiometricAttendanceError(
                "LECTURE_SESSION_NOT_FOUND",
                "جلسة المحاضرة غير موجودة في نطاق المؤسسة والفرع.",
                404,
            )
        if (
            lecture.status != "scheduled"
            or lecture.room_id is None
            or lecture.opened_at is None
            or lecture.closed_at is not None
        ):
            raise BiometricAttendanceError(
                "LECTURE_CAMERA_CONTEXT_INVALID",
                "المحاضرة غير مجدولة أو غير مرتبطة بقاعة معتمدة.",
                409,
            )

        challenge_nonce = secrets.token_urlsafe(32)
        batch = self.frame_source.capture_batch(
            device_id=command.device_id,
            organization_id=command.organization_id,
            branch_id=command.branch_id,
            room_id=lecture.room_id,
            lecture_session_id=command.lecture_session_id,
            challenge_nonce=challenge_nonce,
            device_proof=command.device_proof,
        )
        try:
            if (
                batch.device_id != command.device_id
                or batch.organization_id != command.organization_id
                or batch.branch_id != command.branch_id
                or batch.room_id != lecture.room_id
                or batch.lecture_session_id != command.lecture_session_id
                or batch.challenge_nonce != challenge_nonce
                or batch.device_authorized is not True
                or len(batch.frames) < self.MIN_FRAMES
            ):
                raise BiometricAttendanceError(
                    "INVALID_OR_UNAUTHORIZED_CAPTURE_BATCH",
                    "الكاميرا غير معتمدة لهذه القاعة والمحاضرة أو أن مجموعة الإطارات لا تطابق تحدي الالتقاط.",
                    403,
                )

            timestamps = [frame.captured_at for frame in batch.frames]
            if any(value.tzinfo is None or value.utcoffset() is None for value in timestamps):
                raise BiometricAttendanceError(
                    "INVALID_CAPTURE_TIMESTAMP",
                    "يجب أن تحمل جميع إطارات الكاميرا توقيتًا يتضمن المنطقة الزمنية.",
                    422,
                )
            ordered = all(
                batch.frames[index].sequence < batch.frames[index + 1].sequence
                and timestamps[index] < timestamps[index + 1]
                for index in range(len(batch.frames) - 1)
            )
            clock_value = self.clock()
            if clock_value.tzinfo is None or clock_value.utcoffset() is None:
                raise BiometricAttendanceError(
                    "INVALID_SERVER_CLOCK",
                    "ساعة الخادم يجب أن تنتج توقيتًا يتضمن المنطقة الزمنية.",
                    503,
                )
            now = clock_value.astimezone(timezone.utc)
            last_capture = timestamps[-1].astimezone(timezone.utc)
            first_capture = timestamps[0].astimezone(timezone.utc)
            if (
                not ordered
                or now - last_capture > self.MAX_CAPTURE_AGE
                or last_capture > now + timedelta(seconds=1)
                or last_capture - first_capture > self.MAX_CAPTURE_SPAN
            ):
                raise BiometricAttendanceError(
                    "STALE_OR_REPLAYED_CAPTURE",
                    "تسلسل إطارات الكاميرا قديم أو غير مرتب أو خارج نافذة الالتقاط المسموح بها.",
                    422,
                )

            pad = self.pad_provider.assess(batch)
            if not pad.calibrated or pad.decision != "live":
                raise BiometricAttendanceError(
                    "PAD_REJECTED_OR_UNCALIBRATED",
                    "لم يثبت التحقق من الحياة بنتيجة معايرة موثوقة؛ لن يتم التعرف أو تسجيل الحضور.",
                    403,
                )

            context = load_eligible_face_templates(
                db,
                organization_id=command.organization_id,
                branch_id=command.branch_id,
                lecture_session_id=command.lecture_session_id,
                now=now,
            )
            if not context.templates:
                raise BiometricAttendanceError(
                    "NO_ELIGIBLE_CONSENTED_STUDENTS",
                    "لا يوجد طلاب مؤهلون للمحاضرة لديهم موافقة حيوية سارية وقالب وجه نشط.",
                    403,
                )

            match = self.face_matcher.identify(batch, context.templates)
            if match.decision != "matched" or match.face_embedding_id is None:
                raise BiometricAttendanceError(
                    "FACE_MATCH_NOT_CONFIRMED",
                    "لم يتم تأكيد هوية واحدة بصورة موثوقة؛ لم يُسجل الحضور.",
                    403,
                )

            candidate = next(
                (
                    item for item in context.templates
                    if item.face_embedding_id == match.face_embedding_id
                ),
                None,
            )
            if candidate is None:
                raise BiometricAttendanceError(
                    "MATCH_OUTSIDE_ELIGIBLE_SET",
                    "نتيجة التعرف لا تطابق قالبًا ضمن الطلاب المؤهلين لهذه المحاضرة.",
                    403,
                )

            # Re-evaluate latest consent, active template, course enrolment and group
            # immediately before writing; a stale candidate cannot authorize attendance.
            if not candidate_is_still_eligible(
                db,
                organization_id=command.organization_id,
                branch_id=command.branch_id,
                lecture_session_id=command.lecture_session_id,
                face_embedding_id=candidate.face_embedding_id,
                consent_id=candidate.consent_id,
                now=now,
            ):
                raise BiometricAttendanceError(
                    "CONSENT_OR_ELIGIBILITY_CHANGED",
                    "تغيرت الموافقة الحيوية أو أهلية الطالب أثناء محاولة التسجيل.",
                    403,
                )

            duplicate = db.scalar(
                select(LectureAttendance.id).where(
                    LectureAttendance.organization_id == command.organization_id,
                    LectureAttendance.branch_id == command.branch_id,
                    LectureAttendance.lecture_session_id == command.lecture_session_id,
                    LectureAttendance.student_term_enrollment_id == candidate.student_term_enrollment_id,
                )
            )
            if duplicate is not None:
                raise BiometricAttendanceError(
                    "ATTENDANCE_ALREADY_RECORDED",
                    "تم تسجيل حضور الطالب لهذه الجلسة الفعلية مسبقًا.",
                    409,
                )

            lecture = context.lecture_session
            starts_at = lecture.starts_at
            ends_at = lecture.ends_at
            if starts_at.tzinfo is None:
                starts_at = starts_at.replace(tzinfo=timezone.utc)
            if ends_at.tzinfo is None:
                ends_at = ends_at.replace(tzinfo=timezone.utc)
            if now > ends_at:
                raise BiometricAttendanceError(
                    "LECTURE_WINDOW_CLOSED",
                    "انتهت المحاضرة؛ لا يمكن تسجيل حضور جديد.",
                    409,
                )

            attendance_status = (
                "present"
                if now <= starts_at.astimezone(timezone.utc) + timedelta(minutes=30)
                else "late"
            )
            pad_readiness = self.pad_provider.readiness()
            matcher_readiness = self.face_matcher.readiness()
            recognition_provider = match.provider or matcher_readiness.provider
            recognition_model_version = (
                match.model_version or matcher_readiness.model_version or "unknown"
            )
            row = LectureAttendance(
                organization_id=command.organization_id,
                branch_id=command.branch_id,
                academic_term_id=lecture.academic_term_id,
                lecture_session_id=lecture.id,
                student_term_enrollment_id=candidate.student_term_enrollment_id,
                status=attendance_status,
                source="face",
                marked_at=now,
                recorded_by=f"device:{command.device_id}"[:64],
                reason=None,
                biometric_consent_id=candidate.consent_id,
                face_embedding_id=candidate.face_embedding_id,
                capture_device_id=command.device_id,
                pad_decision=pad.decision,
                pad_provider=pad.provider,
                pad_model_version=pad.model_version,
                recognition_provider=recognition_provider,
                recognition_model_version=recognition_model_version,
                face_similarity=match.similarity,
            )
            db.add(row)
            db.flush()
            return BiometricAttendanceResult(
                outcome="recorded",
                attendance_id=row.id,
                lecture_session_id=lecture.id,
                student_term_enrollment_id=candidate.student_term_enrollment_id,
                attendance_status=attendance_status,
                recorded_at=now,
                face_embedding_id=candidate.face_embedding_id,
                consent_id=candidate.consent_id,
                pad_provider=pad.provider,
                pad_model_version=pad.model_version or pad_readiness.model_version or "unknown",
                recognition_provider=recognition_provider,
                recognition_model_version=recognition_model_version,
            )
        finally:
            batch.wipe()
