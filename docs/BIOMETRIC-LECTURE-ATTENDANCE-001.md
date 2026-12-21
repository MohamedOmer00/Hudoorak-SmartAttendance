# HUD-BIO-ATT-001 — Biometric Lecture Attendance Contract

**Status:** Implementation foundation / automatic recording disabled  
**Module:** `backend/modules/biometric_attendance`  
**API prefix:** `/api/v1/biometric/lecture-attendance`

## Purpose

Provide one orchestration contract for camera capture, presentation-attack detection (PAD), face matching, academic eligibility, current biometric consent, and idempotent lecture attendance.

This module does not treat face similarity or a raw PAD score as authorization. Automatic attendance remains disabled unless every required provider reports both `ready=true` and `calibrated=true`.

## Required processing order

1. Authenticate and authorize the camera device for the institution, branch, room and lecture session.
2. Capture a fresh, ordered multi-frame batch from the approved camera. The batch is held in memory only.
3. Run PAD on the same capture batch. Only a calibrated `live` decision may continue. `spoof`, `inconclusive`, unavailable, uncalibrated or stale results stop the attempt.
4. Load only students eligible for this actual `LectureSession`: active student, active `StudentTermEnrollment`, active `StudentCourseEnrollment`, group consistency, and a `CourseOffering` linked through `LectureSessionOffering`.
5. For every candidate template, require an active `FaceEmbedding` linked to the latest consent record for purpose `face_recognition`; that latest record must be `granted` and explicitly student-confirmed. A later withdrawal or expiry therefore invalidates the old template.
6. Match against the eligible candidate set only. An unmatched or ambiguous result is rejected.
7. Re-read consent and academic eligibility immediately before writing.
8. Write one `LectureAttendance` row with source `face`. The unique key on organization, branch, actual lecture session and student term enrollment remains the final duplicate barrier.

## Provider contracts

- `FrameSource`: reports readiness and returns at least three ordered, recent frames for the requested approved device and lecture session. Its implementation must authenticate the device and verify that the device is approved for the room/session. Raw frames must not be saved by this module.
- `PresentationAttackDetector`: reports provider/model version, readiness and calibration; evaluates the complete frame batch and returns `live`, `spoof`, `inconclusive` or `unavailable`. A non-calibrated result can never authorize matching or attendance.
- `FaceMatcher`: reports provider/model version, readiness and calibration; matches only against the supplied eligible templates and returns exactly one candidate or an unmatched/ambiguous result.
- `BiometricLectureAttendanceService`: coordinates the pipeline and records attendance within the caller's database transaction.

## Existing PAD model assessment

The repository contains a MiniFASNetV2 scoring implementation. It currently labels its output `scored_not_calibrated` and explicitly does not make a calibrated accept/reject decision. The camera stream can show the score for diagnostics, but that output is not an authorization decision and is not connected as a calibrated PAD provider.

The current camera service publishes an annotated display JPEG. This is not accepted as a recognition input. The future frame source must provide the corresponding raw frame sequence, bound to one camera/device and session, so PAD and recognition evaluate the same capture.

## Consent and academic eligibility

- Consent purpose is `face_recognition`.
- Only the latest consent record for the student and purpose is considered.
- It must have `action=granted` and `student_confirmed=true`.
- The active face template must reference that exact consent record.
- The student must be active and have active term and course enrollments for at least one offering linked to the actual lecture session.
- A shared lecture remains one `LectureSession`; a student gets one attendance record for that actual session, regardless of how many linked offerings make the student eligible.

## Attendance policy

- `present`: at or before 30 minutes after lecture start; exactly minute 30 is present.
- `late`: after the 30-minute grace point and not later than lecture end.
- No automatic absence is created by this module.
- A pre-existing attendance row or database uniqueness conflict prevents a second row.

## API contract

### GET `/api/v1/biometric/lecture-attendance/status`

Requires an authenticated administrator with `attendance.devices.manage`. Returns sanitized camera/PAD/readiness information and explicitly indicates whether the pipeline is enabled. It does not return frames, embeddings, raw detector errors or credentials.

### POST `/api/v1/biometric/lecture-attendance/attempt`

Requires an authenticated administrator with `attendance.devices.manage`. Accepts `lecture_session_id` and `device_id`. It returns a structured outcome only when a complete service has been injected into the application. At the current implementation state it fails closed with HTTP 503 and writes no attendance.

The current endpoint is an administrative integration seam, not a public device-capture endpoint. The final FrameSource must authenticate a device credential independently and enforce device-to-room/session approval before capture. This increment adds a database migration for biometric provenance on successful attendance rows; the face-template ID is a non-vector identifier snapshot and intentionally has no foreign key, because consent withdrawal hard-deletes the actual template while the attendance audit record remains.

## Current blockers before enabling automatic writes

1. Calibrate and independently evaluate PAD against print and replay presentation attacks under the actual camera/lighting conditions; define false-accept/false-reject criteria and approved operating thresholds.
2. Implement and authenticate a raw, multi-frame capture source tied to an approved lecture camera, room, branch and session.
3. Implement a database-backed face matcher using only the consented eligible templates; evaluate its threshold and ambiguity margin for the intended population and environment.
4. Inject the approved providers into application startup and perform controlled end-to-end validation.
5. Approve the biometric policy, retention/deletion behavior, operational fallback and incident review process.\n6. Add a controlled attempt-audit policy for rejected attempts without retaining images, embeddings or unnecessary biometric information.

## Explicit non-goals in this increment

- No attendance is written from the current MiniFASNetV2 raw score.
- No use of `students_embeddings.pkl` or the old single-person recognizer.
- No recording from the gate camera's annotated display stream.
- No automatic absence creation.
- No face images or raw frame batches are stored.
- No migration is required; the existing `LectureAttendance` uniqueness constraint is reused.
