# HUD-BIO-ATT-001 — Biometric Lecture Attendance Contract

**Status:** Implementation foundation / automatic recording disabled  
**Module:** `backend/modules/biometric_attendance`  
**API prefix:** `/api/v1/biometric/lecture-attendance`  
**Migration:** `20261221_hud03e_biometric_attendance`

## Purpose

Provide one orchestration contract for camera capture, presentation-attack detection (PAD), face matching, academic eligibility, current biometric consent, and idempotent lecture attendance.

Face similarity and raw PAD scores are not authorization. Automatic attendance remains disabled unless every provider reports both `ready=true` and `calibrated=true`.

## Required processing order

1. Resolve the lecture and its organization, branch and room. Authenticate the camera device for that exact scope.
2. Issue a fresh per-attempt challenge nonce. Capture at least three ordered, recent raw frames. The server-side frame source must attest the device, institution, branch, room, session and nonce. Frames remain in memory only.
3. Run PAD on the same frame batch. Only a calibrated `live` decision may continue. `spoof`, `inconclusive`, unavailable, uncalibrated or stale results stop the attempt.
4. Load only students eligible for this actual `LectureSession`: active student, active `StudentTermEnrollment`, active `StudentCourseEnrollment`, consistent academic group, and an active `CourseOffering` linked through `LectureSessionOffering`.
5. For each candidate, require an active `FaceEmbedding` linked to the latest consent record for purpose `face_recognition`; that latest record must be `granted` and explicitly student-confirmed. A later withdrawal or expiry invalidates the old template.
6. Match against the eligible candidate set only. An unmatched or ambiguous result is rejected.
7. Re-read consent and academic eligibility immediately before writing.
8. Write one `LectureAttendance` row with source `face`. The unique key on organization, branch, actual lecture session and student term enrollment remains the final duplicate barrier.

## Provider contracts

- `FrameSource`: reports readiness and returns at least three ordered, recent raw frames for the requested approved device and lecture session. It receives a server-generated challenge nonce and must authenticate the device, bind the capture response to that nonce, and attest organization, branch, room and session scope. It must reject unauthorized device/location/session combinations.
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

## Attendance and provenance

- `present`: at or before 30 minutes after lecture start; exactly minute 30 is present.
- `late`: after the 30-minute grace point and not later than lecture end.
- No automatic absence is created by this module.
- A pre-existing attendance row or database uniqueness conflict prevents a second row.
- A successful biometric attendance row stores the consent record ID, face-template ID snapshot, capture device, PAD decision/provider/model, recognition provider/model and similarity score.
- The face-template ID is only a numeric provenance snapshot, not the face vector. It intentionally has no foreign key because consent withdrawal hard-deletes the actual embedding while attendance history remains.
- Neither face images nor embeddings nor raw frame batches are stored by this attendance module.

## API contract

### GET `/api/v1/biometric/lecture-attendance/status`

Requires an authenticated administrator with `attendance.devices.manage`. Returns sanitized camera/PAD/provider readiness and explicitly indicates whether the pipeline is enabled. It does not return frames, embeddings, raw detector errors or credentials.

### POST `/api/v1/biometric/lecture-attendance/attempt`

Requires an authenticated administrator with `attendance.devices.manage`. Accepts `lecture_session_id` and `device_id`. It returns a structured outcome only when a complete service has been injected into the application. At the current implementation state it fails closed with HTTP 503 and writes no attendance.

This is an administrative integration seam, not the final public device-capture endpoint. A production camera route must authenticate its device credential independently and enforce device-to-room/session approval before capture.

## Database change

Migration `20261221_hud03e_biometric_attendance` adds nullable biometric provenance columns to `lecture_attendance` and a restrictive FK to the retained consent audit record. Existing manual/device attendance rows remain valid because the new fields are nullable. The migration must be applied only to the designated local development database when the branch is pulled.

## Current blockers before enabling automatic writes

1. Calibrate and independently evaluate PAD against print and replay presentation attacks under actual camera/lighting conditions; define approved false-accept/false-reject criteria and operating thresholds.
2. Implement and authenticate a raw, multi-frame capture source tied to an approved lecture camera, room, branch and session, with nonce and device authorization.
3. Implement a database-backed face matcher using only consented eligible templates; evaluate its threshold and ambiguity margin for the intended population and environment.
4. Inject approved providers into application startup and perform controlled end-to-end validation.
5. Approve the biometric policy, retention/deletion behavior, operational fallback and incident review process.
6. Define a controlled audit policy for rejected attempts without retaining images, embeddings or unnecessary biometric information.

## Explicit non-goals in this increment

- No attendance is written from the current MiniFASNetV2 raw score.
- No use of `students_embeddings.pkl` or the old single-person recognizer.
- No recording from the gate camera's annotated display stream.
- No automatic absence creation.
- No image, frame batch or face vector persistence.


## Runtime bootstrap update — fail-closed orchestration

The application now constructs `BiometricLectureAttendanceService` at startup
using the approved raw-frame source plus explicit `not-configured` PAD and
face-matcher adapters. This makes the orchestration contract loadable and its
readiness visible without treating the diagnostic MiniFASNetV2 score or legacy
recognizer as an authorization provider.

The placeholder adapters always report `ready=false` and
`calibrated=false`; PAD assessment returns `unavailable`, and face matching
returns `unavailable`. Therefore `automatic_attendance_enabled` remains
false and the attendance attempt endpoint continues to fail closed with HTTP
503. This is a wiring/bootstrap correction, not activation of biometric
recognition or attendance. The next separate task is starting and validating
the approved local room-camera capture source.
