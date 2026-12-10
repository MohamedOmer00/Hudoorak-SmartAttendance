import cv2
import pickle
import numpy as np
from insightface.app import FaceAnalysis

# إعدادات الاختبار
FILE = "students_embeddings.pkl"
THRESHOLD = 0.40
TOTAL_FRAMES = 10
REQUIRED_MATCHES = 7

print("===== 1. LOADING STUDENT DATA =====")

with open(FILE, "rb") as f:
    data = pickle.load(f)

student_name = data["name"]
reference = np.asarray(data["embedding"], dtype=np.float32)

if reference.shape != (512,):
    raise ValueError(f"Invalid embedding shape: {reference.shape}")

norm = np.linalg.norm(reference)

if not np.isfinite(norm) or norm == 0:
    raise ValueError("Invalid reference embedding")

reference = reference / norm

print("Student:", student_name)
print("Embedding shape:", reference.shape)
print("Student data loaded successfully.")

# تحميل نموذج التعرف
print("\n===== 2. LOADING INSIGHTFACE =====")

app = FaceAnalysis(name="buffalo_l")
app.prepare(ctx_id=-1, det_size=(640, 640))

print("InsightFace ready.")

# تشغيل الكاميرا
print("\n===== 3. STARTING CAMERA =====")

camera = cv2.VideoCapture(0)

if not camera.isOpened():
    raise RuntimeError("Could not open camera")

matches = 0
frames = 0
interrupted = False

print("Look at the camera.")
print("Press Q to stop.")

try:
    while frames < TOTAL_FRAMES:

        ret, frame = camera.read()

        if not ret:
            print("Failed to read camera frame.")
            break

        faces = app.get(frame)

        frames += 1
        best_similarity = -1.0

        for face in faces:

            current = np.asarray(
                face.embedding,
                dtype=np.float32
            )

            current_norm = np.linalg.norm(current)

            if not np.isfinite(current_norm) or current_norm == 0:
                continue

            current = current / current_norm

            similarity = float(np.dot(reference, current))

            best_similarity = max(
                best_similarity,
                similarity
            )

            x1, y1, x2, y2 = map(int, face.bbox)

            cv2.rectangle(
                frame,
                (x1, y1),
                (x2, y2),
                (0, 255, 0),
                2
            )

            cv2.putText(
                frame,
                f"Similarity: {similarity:.3f}",
                (x1, max(25, y1 - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2
            )

        if best_similarity >= THRESHOLD:
            matches += 1
            result = "MATCH"
        else:
            result = "NO MATCH"

        print(
            f"Frame {frames}/{TOTAL_FRAMES} | "
            f"{result} | "
            f"Similarity: {best_similarity:.3f} | "
            f"Matches: {matches}"
        )

        cv2.putText(
            frame,
            f"Frames: {frames}/{TOTAL_FRAMES}",
            (20, 35),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 0),
            2
        )

        cv2.imshow("Hudoorak - Identity Test", frame)

        if cv2.waitKey(250) & 0xFF == ord("q"):
            interrupted = True
            break

finally:
    camera.release()
    cv2.destroyAllWindows()

print("\n===== 4. FINAL RESULTS =====")

if not interrupted and frames == TOTAL_FRAMES:

    if matches >= REQUIRED_MATCHES:
        print("IDENTITY MATCH")
        print("Student:", student_name)
        print(f"Matches: {matches}/{TOTAL_FRAMES}")
    else:
        print("IDENTITY NOT CONFIRMED")
        print(f"Matches: {matches}/{TOTAL_FRAMES}")

else:
    print("Test stopped before completion.")
    print(f"Frames completed: {frames}/{TOTAL_FRAMES}")

print("\nIdentity test finished.")
