from contextlib import asynccontextmanager

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

from backend.database import DATABASE_URL, SessionLocal, engine
from backend.recognition import FaceRecognizer
from backend.modules.identity.api.session_runtime import router as identity_session_router
from backend.modules.identity.api.platform_lifecycle import router as identity_platform_lifecycle_router
from backend.modules.identity.infrastructure.capability_uow import (
    SqlAlchemyCapabilityUnitOfWorkFactory,
)
from backend.modules.attendance.api import (
    admin_router as attendance_admin_router,
    router as gate_attendance_router,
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

    try:
        print("Starting Hudoorak AI engine...", flush=True)

        app.state.recognizer = FaceRecognizer()

        print("Hudoorak AI engine is ready.", flush=True)

        yield

    finally:
        app.state.recognizer = None
        print("Hudoorak AI engine stopped.", flush=True)


app = FastAPI(
    title="Hudoorak API",
    description="Smart Attendance Management System",
    version="0.3.0",
    lifespan=lifespan
)

app.state.identity_uow_factory = (
    SqlAlchemyCapabilityUnitOfWorkFactory(SessionLocal)
    if DATABASE_URL.startswith(("postgresql://", "postgresql+psycopg://", "postgresql+psycopg2://"))
    else None
)

# Pre-auth login uses the same PostgreSQL application login, but is deliberately
# unavailable in the SQLite prototype until the canonical Identity schema exists.
app.state.identity_login_session_factory = (
    SessionLocal if app.state.identity_uow_factory is not None else None
)

app.include_router(identity_session_router)
app.include_router(identity_platform_lifecycle_router)
app.include_router(gate_attendance_router)
app.include_router(attendance_admin_router)


@app.get("/")
async def home():
    return {
        "project": "Hudoorak",
        "name": "حضورك الذكي",
        "message": "Welcome to Hudoorak API",
        "status": "running"
    }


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
        "version": "0.3.0",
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