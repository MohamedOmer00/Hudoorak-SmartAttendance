import cv2
from insightface.app import FaceAnalysis

print("Loading InsightFace...", flush=True)

app = FaceAnalysis(name="buffalo_l")
app.prepare(ctx_id=-1, det_size=(640, 640))

print("Model loaded successfully.", flush=True)

camera = cv2.VideoCapture(0)

if not camera.isOpened():
    print("ERROR: Camera could not be opened.")
    raise SystemExit(1)

print("Camera opened successfully.")
print("Look at the camera. Press Q to exit.")

frame_count = 0
detected_frames = 0

try:
    while frame_count < 600:
        ret, frame = camera.read()

        if not ret:
            print("ERROR: Failed to read camera frame.")
            break

        faces = app.get(frame)
        frame_count += 1

        if len(faces) > 0:
            detected_frames += 1

        for face in faces:
            x1, y1, x2, y2 = map(int, face.bbox)

            cv2.rectangle(
                frame, (x1, y1), (x2, y2),
                (0, 255, 0), 2
            )

        cv2.putText(
            frame,
            f"Faces detected: {len(faces)}",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 0),
            2
        )

        cv2.imshow("Hudoorak - Camera Test", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

finally:
    camera.release()
    cv2.destroyAllWindows()

print("\n========== TEST RESULTS ==========")
print("Frames processed:", frame_count)
print("Frames with detected faces:", detected_frames)
print("Camera test finished.")
