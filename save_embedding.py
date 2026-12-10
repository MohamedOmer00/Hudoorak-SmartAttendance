import cv2
import numpy as np
import pickle
from insightface.app import FaceAnalysis

# تشغيل InsightFace على CPU
app = FaceAnalysis(name="buffalo_l")
app.prepare(ctx_id=-1, det_size=(640, 640))

# فتح الكاميرا
cap = cv2.VideoCapture(0)

saved = False

while True:
    ret, frame = cap.read()

    if not ret:
        print("Failed to read frame")
        break

    # اكتشاف الوجه
    faces = app.get(frame)

    for face in faces:

        # استخراج Embedding
        embedding = face.embedding

        # حفظ Embedding مرة واحدة
        if not saved:

            student_data = {
                "name": "Mohamed Omer",
                "embedding": embedding
            }

            with open("students.pkl", "wb") as file:
                pickle.dump(student_data, file)

            print("Student embedding saved successfully!")
            print("Name:", student_data["name"])
            print("Embedding shape:", embedding.shape)

            saved = True

        # رسم مربع حول الوجه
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
            "Student Saved",
            (x1, y1 - 10),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 0),
            2
        )

    cv2.imshow("Save Student Embedding", frame)

    # Q للخروج
    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()

print("Process finished!")