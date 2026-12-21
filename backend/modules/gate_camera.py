from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from backend.modules.gate_camera_service import GateCameraService


router = APIRouter(tags=["Gate Camera"])


def get_camera_service(request: Request) -> GateCameraService:
    service = getattr(request.app.state, "gate_camera", None)

    if service is None:
        raise HTTPException(
            status_code=503,
            detail="Gate camera service is not initialized.",
        )

    return service


def require_local_client(request: Request):
    client = request.client

    if client is None or client.host not in {"127.0.0.1", "::1"}:
        raise HTTPException(
            status_code=403,
            detail="Camera access is restricted to this computer.",
        )


@router.get("/api/gate-camera/status")
async def camera_status(request: Request):
    require_local_client(request)
    service = get_camera_service(request)
    return service.get_status()


@router.post("/api/gate-camera/start")
async def start_camera(request: Request):
    require_local_client(request)
    service = get_camera_service(request)

    result = service.start()

    if result["status"] == "error":
        raise HTTPException(
            status_code=503,
            detail=result["error"] or "Camera could not be started.",
        )

    return result


@router.post("/api/gate-camera/stop")
async def stop_camera(request: Request):
    require_local_client(request)
    service = get_camera_service(request)
    return service.stop()


@router.get("/api/gate-camera/stream")
async def camera_stream(request: Request):
    require_local_client(request)
    service = get_camera_service(request)

    status = service.get_status()

    if not status["running"]:
        raise HTTPException(
            status_code=409,
            detail="Camera is not running. Start the camera first.",
        )

    return StreamingResponse(
        service.stream_frames(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )
