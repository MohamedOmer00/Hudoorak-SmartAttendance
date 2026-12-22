import queue
import threading
import time
from datetime import datetime, timezone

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
            "spoof_class_0": 0,
            "spoof_class_2": 0,
            "scored": 0,
            "failed": 0,
        }
        self._latest_liveness_results = []
        self._latest_face_boxes = []
        self._started_at = None
        self._raw_capture_waiter = None
        self._raw_capture_sequence = 0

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
                "spoof_class_0": 0,
                "spoof_class_2": 0,
                "scored": 0,
                "failed": 0,
            }
            self._latest_liveness_results = []
            self._latest_face_boxes = []
            self._started_at = time.time()
            self._raw_capture_waiter = None
            self._raw_capture_sequence = 0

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

    def capture_raw_frames(self, *, count: int = 5, timeout: float = 5.0):
        """Capture fresh raw frames into a bounded, request-scoped memory queue.

        The caller owns the returned arrays and must zero them after use. No raw
        frame is retained as a long-lived camera-service attribute.
        """
        if count < 3 or count > 10:
            raise ValueError("Raw capture count must be between 3 and 10.")
        if timeout <= 0 or timeout > 15:
            raise ValueError("Raw capture timeout must be between 0 and 15 seconds.")

        waiter = queue.Queue(maxsize=count)
        with self._lock:
            thread = self._thread
            if (
                thread is None
                or not thread.is_alive()
                or self._status != "running"
            ):
                raise RuntimeError("Camera must be running before raw capture.")
            if self._raw_capture_waiter is not None:
                raise RuntimeError("Another raw camera capture is already in progress.")
            self._raw_capture_waiter = waiter

        frames = []
        deadline = time.monotonic() + timeout
        try:
            for _ in range(count):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Timed out while capturing fresh raw frames.")
                frames.append(waiter.get(timeout=remaining))
            return tuple(frames)
        except queue.Empty as exc:
            for _, _, image in frames:
                if hasattr(image, "fill"):
                    image.fill(0)
            raise TimeoutError("Timed out while capturing fresh raw frames.") from exc
        except Exception:
            for _, _, image in frames:
                if hasattr(image, "fill"):
                    image.fill(0)
            raise
        finally:
            with self._lock:
                if self._raw_capture_waiter is waiter:
                    self._raw_capture_waiter = None
            # Clear any frame queued in the small race between the last get()
            # and deregistering the waiter.
            while True:
                try:
                    _, _, image = waiter.get_nowait()
                except queue.Empty:
                    break
                if hasattr(image, "fill"):
                    image.fill(0)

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
                    if predicted in (
                        "live",
                        "spoof_class_0",
                        "spoof_class_2",
                    ):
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

                # Feed raw pixels only to an active, bounded capture request.
                # The annotated display frame below is a separate copy.
                with self._lock:
                    waiter = self._raw_capture_waiter
                    self._raw_capture_sequence += 1
                    raw_sequence = self._raw_capture_sequence
                    if waiter is not None:
                        frame_copy = raw_frame.copy()
                        try:
                            waiter.put_nowait((
                                raw_sequence,
                                datetime.now(timezone.utc),
                                frame_copy,
                            ))
                        except queue.Full:
                            if hasattr(frame_copy, "fill"):
                                frame_copy.fill(0)

                # Keep raw_frame untouched for both YuNet and PAD.
                face_count = self._detect_faces(raw_frame)
                with self._lock:
                    boxes = list(self._latest_face_boxes)

                liveness_results = self._score_faces(raw_frame, boxes)

                # All annotations happen on this separate display copy.
                display_frame = raw_frame.copy()
                self._draw_results(display_frame, boxes, liveness_results)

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
                    if hasattr(raw_frame, "fill"):
                        raw_frame.fill(0)
                    continue

                jpeg = buffer.tobytes()
                # The preview and encoded JPEG use the separate display copy.
                # Clear the original capture buffer once detection/PAD processing
                # and preview encoding are complete.
                if hasattr(raw_frame, "fill"):
                    raw_frame.fill(0)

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
