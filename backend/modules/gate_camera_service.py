import threading
import time

import cv2

from backend.modules.face_detection import YuNetFaceDetector
from backend.modules.face_liveness import FaceLivenessDetector


class GateCameraService:
    """
    Single-owner gate camera service.

    YuNet detects faces and MiniFASNetV2 scores each detected face.
    The original camera frame is never annotated; overlays are drawn
    only on a separate display copy. This service does not identify
    people, access the database, enroll faces, or record attendance.
    """

    # Last-known boxes are retained briefly for display continuity only.
    # They are never passed to PAD or any attendance decision.
    TRACKING_GRACE_SECONDS = 0.5

    def __init__(
        self,
        camera_index: int = 0,
        face_detector_factory=None,
        face_liveness_factory=None,
    ):
        self.camera_index = camera_index
        self._face_detector_factory = face_detector_factory or YuNetFaceDetector
        self._face_liveness_factory = face_liveness_factory or FaceLivenessDetector
        self._face_detector = None
        self._face_liveness = None

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._thread = None

        self._status = "stopped"
        self._error = None
        self._face_detection_available = False
        self._face_detection_error = None
        self._liveness_status = "not_initialized"
        self._liveness_available = False
        self._liveness_error = None
        self._latest_frame = None
        self._latest_jpeg = None
        self._frame_sequence = 0
        self._face_count = 0
        self._frames_processed = 0
        self._liveness_counts = {
            "live": 0,
            "print_attack": 0,
            "replay_attack": 0,
            "scored": 0,
            "failed": 0,
        }
        self._latest_liveness_results = []
        self._latest_face_boxes = []
        self._last_detected_face_boxes = []
        self._last_detection_monotonic = None
        self._tracked_face_boxes = []
        self._tracked_face_count = 0
        self._started_at = None

    def start(self) -> dict:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return self.get_status()

            self._stop_event = threading.Event()
            self._error = None
            self._face_detector = None
            self._face_liveness = None
            self._face_detection_available = False
            self._face_detection_error = None
            self._liveness_status = "not_initialized"
            self._liveness_available = False
            self._liveness_error = None
            self._latest_frame = None
            self._latest_jpeg = None
            self._frame_sequence = 0
            self._face_count = 0
            self._frames_processed = 0
            self._liveness_counts = {
                "live": 0,
                "print_attack": 0,
                "replay_attack": 0,
                "scored": 0,
                "failed": 0,
            }
            self._latest_liveness_results = []
            self._latest_face_boxes = []
            self._last_detected_face_boxes = []
            self._last_detection_monotonic = None
            self._tracked_face_boxes = []
            self._tracked_face_count = 0
            self._started_at = time.time()

            self._status = "starting"
            self._thread = threading.Thread(
                target=self._camera_worker,
                name="HudoorakGateCamera",
                daemon=True,
            )
            self._thread.start()

        return self.get_status()

    def stop(self) -> dict:
        with self._lock:
            thread = self._thread

            if thread is None or not thread.is_alive():
                self._status = "stopped"
                return self.get_status()

            self._status = "stopping"
            self._stop_event.set()

        if thread is not threading.current_thread():
            thread.join(timeout=5.0)

        with self._lock:
            if thread.is_alive():
                self._status = "stopping"
                self._error = "Camera worker did not stop within 5 seconds."
            else:
                self._thread = None
                self._status = "stopped"

        return self.get_status()

    def get_status(self) -> dict:
        with self._lock:
            running = (
                self._thread is not None
                and self._thread.is_alive()
                and self._status == "running"
            )
            return {
                "status": self._status,
                "camera_index": self.camera_index,
                "running": running,
                "frames_processed": self._frames_processed,
                "faces_detected": self._face_count,
                "faces_tracked": self._tracked_face_count,
                "face_presence_state": (
                    "detected" if self._face_count > 0
                    else "tracked" if self._tracked_face_count > 0
                    else "none"
                ),
                "frame_sequence": self._frame_sequence,
                "face_detection_available": self._face_detection_available,
                "face_detection_error": self._face_detection_error,
                "liveness_status": self._liveness_status,
                "liveness_available": self._liveness_available,
                "liveness_error": self._liveness_error,
                "liveness_counts": dict(self._liveness_counts),
                "latest_liveness_results": [
                    dict(item) for item in self._latest_liveness_results
                ],
                "error": self._error,
            }

    def get_latest_jpeg(self):
        with self._lock:
            return self._latest_jpeg, self._frame_sequence

    def stream_frames(self):
        last_sequence = -1
        while not self._stop_event.is_set():
            with self._lock:
                thread = self._thread
                frame = self._latest_jpeg
                sequence = self._frame_sequence

            if thread is None or not thread.is_alive():
                break

            if frame is not None and sequence != last_sequence:
                last_sequence = sequence
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n"
                    + frame
                    + b"\r\n"
                )
            time.sleep(0.03)

    def _initialize_face_detector(self):
        """Initialize YuNet once; its failure must not stop video streaming."""
        try:
            detector = self._face_detector_factory()
            if detector is None:
                raise RuntimeError("YuNet detector factory returned no detector.")
            with self._lock:
                self._face_detector = detector
                self._face_detection_available = True
                self._face_detection_error = None
        except Exception as error:
            with self._lock:
                self._face_detector = None
                self._face_detection_available = False
                self._face_detection_error = str(error)

    def _initialize_liveness_detector(self):
        """Initialize PAD lazily; PAD failure must not stop camera streaming."""
        if self._face_liveness is not None:
            return self._face_liveness

        with self._lock:
            if self._liveness_status == "unavailable":
                return None
            self._liveness_status = "initializing"

        try:
            detector = self._face_liveness_factory()
            if detector is None:
                raise RuntimeError("Liveness detector factory returned no detector.")
            with self._lock:
                self._face_liveness = detector
                self._liveness_available = True
                self._liveness_status = "ready"
                self._liveness_error = None
            return detector
        except Exception as error:
            with self._lock:
                self._face_liveness = None
                self._liveness_available = False
                self._liveness_status = "unavailable"
                self._liveness_error = str(error)
            return None

    def _detect_faces(self, frame):
        """
        Detect faces and retain their boxes without drawing on the input frame.
        Return an integer to preserve the existing service/test contract.
        """
        detector = self._face_detector
        if detector is None:
            with self._lock:
                self._latest_face_boxes = []
            return 0

        try:
            boxes = detector.detect(frame) or []
            frame_height, frame_width = frame.shape[:2]
            valid_boxes = []

            for box in boxes:
                if len(box) < 4:
                    continue

                x, y, width, height = (
                    float(value) for value in box[:4]
                )
                if width <= 0 or height <= 0:
                    continue

                x1 = max(0, min(int(round(x)), frame_width - 1))
                y1 = max(0, min(int(round(y)), frame_height - 1))
                x2 = max(0, min(int(round(x + width)), frame_width - 1))
                y2 = max(0, min(int(round(y + height)), frame_height - 1))

                if x2 <= x1 or y2 <= y1:
                    continue

                valid_boxes.append((x1, y1, x2 - x1, y2 - y1))

            with self._lock:
                self._latest_face_boxes = valid_boxes
            return len(valid_boxes)

        except Exception as error:
            with self._lock:
                self._face_detector = None
                self._face_detection_available = False
                self._face_detection_error = str(error)
                self._latest_face_boxes = []
            return 0

    def _update_face_tracking(self, detected_boxes, detection_available=True, now=None):
        """
        Retain the last detected boxes briefly for visual continuity.

        This is display-only retention, not a fresh detection. The caller must
        keep detected_boxes separate and must never pass tracked boxes to PAD
        or use them for attendance.
        """
        timestamp = time.monotonic() if now is None else float(now)
        fresh_boxes = list(detected_boxes or [])

        with self._lock:
            if not detection_available:
                self._last_detected_face_boxes = []
                self._last_detection_monotonic = None
                self._tracked_face_boxes = []
            elif fresh_boxes:
                self._last_detected_face_boxes = fresh_boxes
                self._last_detection_monotonic = timestamp
                self._tracked_face_boxes = []
            elif (
                self._last_detection_monotonic is not None
                and 0.0 <= timestamp - self._last_detection_monotonic
                <= self.TRACKING_GRACE_SECONDS
            ):
                self._tracked_face_boxes = list(self._last_detected_face_boxes)
            else:
                self._last_detected_face_boxes = []
                self._last_detection_monotonic = None
                self._tracked_face_boxes = []

            self._tracked_face_count = len(self._tracked_face_boxes)
            return list(self._tracked_face_boxes)

    def _score_faces(self, raw_frame, boxes):
        """Score each face independently; never make an authorization decision."""
        if not boxes:
            with self._lock:
                self._latest_liveness_results = []
            return []

        detector = self._initialize_liveness_detector()
        if detector is None:
            with self._lock:
                self._liveness_counts["failed"] += len(boxes)
            return [
                {
                    "status": "unavailable",
                    "error": self._liveness_error or "Liveness model unavailable",
                }
                for _ in boxes
            ]

        results = []
        for index, box in enumerate(boxes, start=1):
            try:
                result = detector.predict(raw_frame, box)
                result = dict(result)
                result["face_index"] = index
                results.append(result)

                predicted = result.get("predicted_class")
                with self._lock:
                    self._liveness_counts["scored"] += 1
                    if predicted in self._liveness_counts:
                        self._liveness_counts[predicted] += 1
            except Exception as error:
                results.append({
                    "status": "inference_error",
                    "face_index": index,
                    "error": str(error),
                })
                with self._lock:
                    self._liveness_counts["failed"] += 1

        with self._lock:
            self._latest_liveness_results = [dict(item) for item in results]
        return results

    @staticmethod
    def _draw_results(display_frame, boxes, results):
        for index, box in enumerate(boxes):
            x, y, width, height = box
            result = results[index] if index < len(results) else {}
            status = result.get("status", "not_scored")
            predicted = result.get("predicted_class")

            if status == "scored_not_calibrated" and predicted:
                label = f"PAD: {predicted} (not calibrated)"
                # Green is only a visual label for the model's class,
                # not permission to record attendance.
                border = (0, 200, 0) if predicted == "live" else (0, 165, 255)
            elif status == "unavailable":
                label = "PAD: unavailable"
                border = (0, 0, 255)
            else:
                label = f"PAD: {status}"
                border = (0, 165, 255)

            cv2.rectangle(
                display_frame,
                (x, y),
                (x + width, y + height),
                border,
                2,
            )
            cv2.putText(
                display_frame,
                label,
                (x, max(20, y - 8)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                border,
                1,
                cv2.LINE_AA,
            )

    @staticmethod
    def _draw_tracked_faces(display_frame, boxes):
        """Draw retained boxes with an explicit non-detection label."""
        for x, y, width, height in boxes:
            color = (160, 160, 160)
            cv2.rectangle(
                display_frame,
                (x, y),
                (x + width, y + height),
                color,
                1,
            )
            cv2.putText(
                display_frame,
                "TRACKED ONLY - NO CURRENT DETECTION",
                (x, max(20, y - 8)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.4,
                color,
                1,
                cv2.LINE_AA,
            )

    def _camera_worker(self):
        capture = None
        try:
            if self.camera_index < 0:
                raise ValueError("Invalid camera index.")

            self._initialize_face_detector()

            if hasattr(cv2, "CAP_DSHOW"):
                capture = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
            else:
                capture = cv2.VideoCapture(self.camera_index)

            if not capture.isOpened():
                raise RuntimeError(f"Could not open camera {self.camera_index}.")

            capture.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            capture.set(cv2.CAP_PROP_FPS, 20)

            with self._lock:
                self._status = "running"

            while not self._stop_event.is_set():
                success, raw_frame = capture.read()
                if not success or raw_frame is None:
                    with self._lock:
                        self._error = "Failed to read a camera frame."
                    time.sleep(0.1)
                    continue

                # Keep raw_frame untouched for both YuNet and PAD.
                face_count = self._detect_faces(raw_frame)
                with self._lock:
                    detected_boxes = list(self._latest_face_boxes)
                    detection_available = self._face_detection_available

                # PAD receives only YuNet detections from this exact frame.
                liveness_results = self._score_faces(raw_frame, detected_boxes)

                # A short-lived prior box may be drawn, but never scored.
                tracked_boxes = self._update_face_tracking(
                    detected_boxes,
                    detection_available=detection_available,
                )

                # All annotations happen on this separate display copy.
                display_frame = raw_frame.copy()
                self._draw_results(display_frame, detected_boxes, liveness_results)
                self._draw_tracked_faces(display_frame, tracked_boxes)

                cv2.putText(
                    display_frame,
                    "Hudoorak Gate - Camera 0",
                    (12, 28),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    (255, 255, 255),
                    2,
                )

                encoded, buffer = cv2.imencode(
                    ".jpg",
                    display_frame,
                    [cv2.IMWRITE_JPEG_QUALITY, 80],
                )
                if not encoded:
                    continue

                jpeg = buffer.tobytes()
                with self._lock:
                    self._latest_frame = display_frame
                    self._latest_jpeg = jpeg
                    self._face_count = int(face_count)
                    self._frames_processed += 1
                    self._frame_sequence += 1
                    self._error = None

        except Exception as error:
            with self._lock:
                self._error = str(error)
                self._status = "error"
        finally:
            if capture is not None:
                capture.release()
            with self._lock:
                if self._status != "error":
                    self._status = "stopped"
                self._latest_frame = None
                self._latest_jpeg = None
                self._face_count = 0
                self._latest_face_boxes = []
                self._latest_liveness_results = []
                self._last_detected_face_boxes = []
                self._last_detection_monotonic = None
                self._tracked_face_boxes = []
                self._tracked_face_count = 0
