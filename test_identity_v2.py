import cv2
import pickle
import numpy as np
from insightface.app import FaceAnalysis

FILE = "students_embeddings.pkl"
THRESHOLD = 0.40
TOTAL_FRAMES = 10
REQUIRED_MATCHES = 7
MAX_ATTEMPTS = 600

print("Loading student data...")

with open(FILE, "rb") as f:
    data = pickle.load(f)

student_name = data["name"]
reference = np.asarray(data["embedding"], dtype=np.float32)

reference_norm = np.linalg.norm(reference)

if reference.shape != (512,) or not np.isfinite(reference_norm) or reference_norm == 0:
    raise ValueError("Invalid student embedding")

reference /= reference_norm

print("Student:", student_name)

print("Loading buffalo_l...")
app = FaceAnalysis(name="buffalo_l")
app.prepare(ctx_id=-1, det_size=(640, 640))

camera = cv2.VideoCapture(0)

if not camera.isOpened():
    raise RuntimeError("Camera could not be opened")

attempts = 0
detected_frames = 0
matches = 0
status = "LOOK AT CAMERA"

print("\nLook directly at the camera.")
print("Keep your face clearly visible.")
print("Press Q to exit.")

try:
    while detected_frames < TOTAL_FRAMES and attempts < MAX_ATTEMPTS:

        ret, frame = camera.read()

        if not ret:
            print("Camera read failed.")
            break

        attempts += 1
        faces = app.get(frame)

        if len(faces) == 0:
            status = "NO FACE - MOVE CLOSER"

            if attempts % 20 == 0:
                print("Still waiting for face detection...")

        elif len(faces) > 1:
            status = "MULTIPLE FACES - ONE PERSON ONLY"

        else:
            face = faces[0]

            current = np.asarray(face.embedding, dtype=np.float32)
            norm = np.linalg.norm(current)

            if not np.isfinite(norm) or norm == 0:
                status = "INVALID EMBEDDING"
            else:
                current /= norm

                similarity = float(np.dot(reference, current))

                detected_frames += 1

                if similarity >= THRESHOLD:
                    matches += 1
                    status = "MATCH"
                else:
                    status = "NO MATCH"

                print(
                    f"Detected frame {detected_frames}/{TOTAL_FRAMES} | "
                    f"{status} | Similarity: {similarity:.3f} | "
                    f"Matches: {matches}"
                )

                x1, y1, x2, y2 = map(int, face.bbox)

                cv2.rectangle(
                    frame, (x1, y1), (x2, y2),
                    (0, 255, 0), 2
                )

                cv2.putText(
                    frame,
                    f"Similarity: {similarity:.3f}",
                    (x1, max(25, y1 - 10)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6, (0, 255, 0), 2
                )

        cv2.putText(
            frame,
            f"Detected: {detected_frames}/{TOTAL_FRAMES}",
            (20, 35),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7, (0, 255, 0), 2
        )

        cv2.putText(
            frame,
            status,
            (20, 75),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6, (0, 255, 255), 2
        )

        cv2.imshow("Hudoorak - Identity Test", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

finally:
    camera.release()
    cv2.destroyAllWindows()

print("\n========== FINAL RESULTS ==========")
print("Attempts:", attempts)
print("Detected frames:", detected_frames)
print("Matches:", matches)

if detected_frames == TOTAL_FRAMES:
    if matches >= REQUIRED_MATCHES:
        print("IDENTITY MATCH")
        print("Student:", student_name)
    else:
        print("IDENTITY NOT CONFIRMED")
else:
    print("TEST INCOMPLETE: Not enough detected face frames.")

print("Test finished.")
