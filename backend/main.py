from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse

from backend.database import engine, SessionLocal
from backend.modules.gate_camera import router as gate_camera_router
from backend.modules.gate_camera_service import GateCameraService
from backend.modules.local_admin import router as local_admin_router
from backend.modules.face_enrollment import router as face_enrollment_router
from backend.modules.attendance.api import (
    admin_router as attendance_admin_router,
    router as gate_attendance_router,
)
from backend.modules.accounts.api.auth_api import router as auth_router
from backend.modules.accounts.api.bootstrap_api import router as identity_bootstrap_router
from backend.modules.authorization.api.role_assignment_api import router as role_assignment_router
from backend.modules.dashboard.api import router as dashboard_router
from backend.modules.dashboard.identity_admin_api import router as identity_admin_router
from backend.modules.dashboard.identity_provisioning_api import router as identity_provisioning_router
from backend.modules.dashboard.role_admin_api import router as role_admin_router
from backend.modules.dashboard.student_admin_api import router as student_admin_router
from backend.modules.dashboard.academic_admin_api import router as academic_admin_router
from backend.modules.dashboard.course_admin_api import router as course_admin_router
from backend.modules.dashboard.schedule_admin_api import router as schedule_admin_router
from backend.modules.dashboard.attendance_corrections_api import router as attendance_corrections_router
from backend.modules.portals.student_api import router as student_portal_router
from backend.modules.portals.faculty_api import router as faculty_portal_router
from backend.modules.biometric_attendance.api import router as biometric_lecture_attendance_router
from backend.modules.biometric_attendance.frame_source import SqlAlchemyOpenCVRawFrameSource
from backend.modules.biometric_attendance.application import BiometricLectureAttendanceService
from backend.modules.biometric_attendance.unavailable_providers import (
    UnavailableFaceMatcher,
    UnavailablePresentationAttackDetector,
)

from backend.modules.attendance.attendance_auth import (
    resolve_attendance_admin_principal,
)


MAX_IMAGE_SIZE = 5 * 1024 * 1024

ALLOWED_IMAGE_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp"
}


def check_database_connection() -> bool:
    """
    Tests the actual database connection.
    Returns True if the database responds successfully.
    """

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return True

    except Exception:
        return False


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.recognizer = None
    app.state.gate_camera = GateCameraService(camera_index=0)
    app.state.biometric_frame_source = SqlAlchemyOpenCVRawFrameSource(
        app.state.gate_camera,
        SessionLocal,
    )
    # Load the orchestration contract with explicitly unavailable providers.
    # This exposes honest readiness while failing closed: no PAD or matcher
    # decision can authorize identity or attendance until approved adapters exist.
    app.state.biometric_lecture_attendance = BiometricLectureAttendanceService(
        frame_source=app.state.biometric_frame_source,
        pad_provider=UnavailablePresentationAttackDetector(),
        face_matcher=UnavailableFaceMatcher(),
    )

    try:
        try:
            # Keep face recognition optional for portal/admin availability.
            # A missing inference dependency or model must not prevent the API
            # from starting in a degraded, fail-closed state.
            from backend.recognition import FaceRecognizer

            print("Starting Hudoorak AI engine...", flush=True)
            app.state.recognizer = FaceRecognizer()
            print("Hudoorak AI engine is ready.", flush=True)

        except Exception:
            app.state.recognizer = None
            import traceback
            print(
                "WARNING: AI engine unavailable. "
                "Administrative services will continue.",
                flush=True
            )
            traceback.print_exc()

        yield

    finally:
        app.state.gate_camera.stop()
        app.state.recognizer = None
        print("Hudoorak AI engine stopped.", flush=True)


app = FastAPI(
    title="Hudoorak API",
    description="Smart Attendance Management System",
    version="0.4.0",
    lifespan=lifespan
)

# The resolver creates and closes a short-lived database session per request.
app.state.attendance_admin_authorizer = resolve_attendance_admin_principal

app.include_router(auth_router)
app.include_router(identity_bootstrap_router)
app.include_router(gate_attendance_router)
app.include_router(gate_camera_router)
app.include_router(attendance_admin_router)
app.include_router(role_assignment_router)
app.include_router(dashboard_router)
app.include_router(identity_admin_router)
app.include_router(identity_provisioning_router)
app.include_router(role_admin_router)
app.include_router(student_admin_router)
app.include_router(academic_admin_router)
app.include_router(course_admin_router)
app.include_router(schedule_admin_router)
app.include_router(attendance_corrections_router)
app.include_router(student_portal_router)
app.include_router(faculty_portal_router)
app.include_router(biometric_lecture_attendance_router)
app.include_router(local_admin_router)
app.include_router(face_enrollment_router)

PROJECT_FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
GATE_UI = PROJECT_FRONTEND / "gate"
IDENTITY_UI = PROJECT_FRONTEND / "identity"
LOCAL_ADMIN_UI = PROJECT_FRONTEND / "local_admin"
IDENTITY_ADMIN_UI = PROJECT_FRONTEND / "identity_admin"
STUDENT_ADMIN_UI = PROJECT_FRONTEND / "student_admin"
ACADEMIC_ADMIN_UI = PROJECT_FRONTEND / "academic_admin"
COURSES_ADMIN_UI = PROJECT_FRONTEND / "courses_admin"
SCHEDULE_ADMIN_UI = PROJECT_FRONTEND / "schedule_admin"
ATTENDANCE_CORRECTIONS_UI = PROJECT_FRONTEND / "attendance_corrections"
STUDENT_PORTAL_UI = PROJECT_FRONTEND / "student_portal"
FACULTY_PORTAL_UI = PROJECT_FRONTEND / "faculty_portal"

app.mount("/gate", StaticFiles(directory=GATE_UI, html=True), name="gate-camera-ui")
app.mount("/identity", StaticFiles(directory=IDENTITY_UI, html=True), name="identity-ui")
app.mount("/app", StaticFiles(directory=LOCAL_ADMIN_UI, html=True), name="local-admin-ui")
app.mount("/admin/users", StaticFiles(directory=IDENTITY_ADMIN_UI, html=True), name="identity-admin-ui")
app.mount("/admin/students", StaticFiles(directory=STUDENT_ADMIN_UI, html=True), name="student-admin-ui")
app.mount("/admin/academic", StaticFiles(directory=ACADEMIC_ADMIN_UI, html=True), name="academic-admin-ui")
app.mount("/admin/courses", StaticFiles(directory=COURSES_ADMIN_UI, html=True), name="courses-admin-ui")
app.mount("/admin/schedule", StaticFiles(directory=SCHEDULE_ADMIN_UI, html=True), name="schedule-admin-ui")
app.mount("/admin/attendance-corrections", StaticFiles(directory=ATTENDANCE_CORRECTIONS_UI, html=True), name="attendance-corrections-ui")
app.mount("/student", StaticFiles(directory=STUDENT_PORTAL_UI, html=True), name="student-portal-ui")
app.mount("/faculty", StaticFiles(directory=FACULTY_PORTAL_UI, html=True), name="faculty-portal-ui")


@app.get("/")
async def home():
    return RedirectResponse(url="/identity/", status_code=307)


@app.get("/api/health")
async def health(request: Request):

    recognizer = getattr(
        request.app.state,
        "recognizer",
        None
    )

    database_connected = await run_in_threadpool(
        check_database_connection
    )

    ai_status = (
        "ready" if recognizer is not None
        else "not_ready"
    )

    database_status = (
        "connected" if database_connected
        else "disconnected"
    )

    service_status = (
        "ok"
        if recognizer is not None and database_connected
        else "degraded"
    )

    return {
        "status": service_status,
        "service": "Hudoorak API",
        "version": "0.4.0",
        "ai_engine": ai_status,
        "database": database_status
    }


@app.post("/api/recognize")
async def recognize(
    request: Request,
    image: UploadFile = File(...)
):

    recognizer = getattr(
        request.app.state,
        "recognizer",
        None
    )

    if recognizer is None:
        raise HTTPException(
            status_code=503,
            detail="Face recognition engine is unavailable"
        )

    content_type = (image.content_type or "").lower()

    if content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=415,
            detail="Only JPEG, PNG and WebP images are accepted"
        )

    try:
        image_bytes = await image.read(MAX_IMAGE_SIZE + 1)
    finally:
        await image.close()

    if not image_bytes:
        raise HTTPException(
            status_code=400,
            detail="Uploaded image is empty"
        )

    if len(image_bytes) > MAX_IMAGE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Image exceeds the 5 MB limit"
        )

    try:
        result = await run_in_threadpool(
            recognizer.recognize_image,
            image_bytes
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error

    return result
