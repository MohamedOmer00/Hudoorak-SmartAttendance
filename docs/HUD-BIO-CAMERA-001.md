# HUD-BIO-CAMERA-001 — Room Camera Capture

Status: implementation on the development branch; local runtime verification is pending.

## Scope

This increment adds a local OpenCV raw-frame capture source for lecture-room cameras. It reuses the existing single-owner `GateCameraService` camera worker, rather than opening the same webcam a second time. A camera device is separately registered and bound to exactly one institution, branch, room, and local camera index.

The existing gate `AttendanceDevice` model is not reused: it represents gate/attendance-point devices and has entry/exit semantics. Classroom capture devices use `BiometricCaptureDevice`.

## Capture flow

1. An administrator with `attendance.devices.manage` provisions a camera device for an active room. The API issues a high-entropy bearer credential and returns it once. Only its SHA-256 digest is stored.
2. The local gate camera is started on the Hudoorak host. The initial adapter supports the camera index configured by `GateCameraService` (currently index 0).
3. The camera agent calls `POST /api/v1/biometric/lecture-attendance/capture-probe` using `Authorization: Bearer ...`, `X-Device-ID`, and a lecture-session ID.
4. The server validates the credential, device status/expiry, organization/branch scope, active room, scheduled lecture, and exact room binding.
5. The server creates a fresh request nonce and asks the existing camera worker for five new raw frames. The worker copies frames only into a bounded in-memory queue while that one capture request is active.
6. The endpoint checks frame ordering and timestamps, returns metadata only, and zeroes the frame arrays in a `finally` block.

No raw frame bytes, JPEG, video, or face crops are returned to the caller or persisted by this capture path. Attendance is never recorded by `capture-probe`.

## API

### Provision a camera device

`POST /api/v1/biometric/lecture-attendance/camera-devices`

Requires an authenticated administrator with `attendance.devices.manage`.

Example request:

```json
{
  "room_id": 12,
  "camera_index": 0,
  "expires_at": "2027-01-01T12:00:00Z"
}
```

The response includes `device_id`, `token`, and `credential_version`. Store the token in a secret manager or protected environment variable; do not commit it, paste it into issues, or place it in logs. The cleartext token cannot be recovered from the database.

The local adapter currently requires `camera_index` to equal the camera index configured in this Hudoorak instance. A partial unique index prevents one active local camera index from being assigned to multiple rooms.

### Capture probe

`POST /api/v1/biometric/lecture-attendance/capture-probe`

Headers:

- `Authorization: Bearer <one-time-issued-device-token>`
- `X-Device-ID: <device-id>`

Body:

```json
{
  "lecture_session_id": 34
}
```

The response reports the capture count, frame sequence range, timestamps, room/session scope, and a hash-derived challenge correlation value. It never includes an image.

### Revoke

`POST /api/v1/biometric/lecture-attendance/camera-devices/{device_id}:revoke`

Requires the same administrator permission. Revocation is immediate for subsequent capture attempts. To replace a credential, revoke the device and provision a new one.

## Memory and replay notes

The camera worker has no persistent raw-frame ring buffer. It only copies frames when a capture request has installed a bounded queue. Queue size is limited to the requested count, capture is serialized, and abandoned/extra frames are zeroed as best effort. The returned batch is also zeroed after the endpoint or biometric pipeline finishes using it.

The server nonce is a request-correlation value for this local adapter. It is not hardware attestation and, by itself, does not prove that a person is physically present. Fresh local capture timestamps and monotonically increasing frame sequence numbers help reject stale/replayed buffers; calibrated PAD must still detect printed-photo, screen-replay, and other presentation attacks before any identity decision can authorize attendance.

Python/OpenCV memory zeroing is best effort; it cannot guarantee erasure of every internal library or operating-system copy. The implementation does not intentionally write raw frames to disk or database.

## Not enabled by this increment

- No calibrated PAD accept/reject provider.
- No calibrated lecture face matcher.
- No automatic lecture attendance.
- No remote RTSP/IP camera adapter or hardware attestation.
- No camera/device enrollment UI; provisioning is currently API-based.
- No image retention or forensic image storage.

`app.state.biometric_lecture_attendance` remains `None`. The existing manual lecture attendance workflow is unchanged. A successful database migration or capture probe is not evidence that face recognition or automatic attendance is operational.
