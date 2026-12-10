import cv2
import numpy as np
from insightface.app import FaceAnalysis

# تشغيل InsightFace على CPU
app = FaceAnalysis(name="buffalo_l")
app.prepare(ctx_id=-1, det_size=(640, 640))

# فتح الكاميرا
cap = cv2.VideoCapture(0)

printed = False

while True:
    ret, frame = cap.read()

    if not ret:
        print("Failed to read frame")
        break

    # اكتشاف الوجوه
    faces = app.get(frame)

    for face in faces:

        # إحداثيات مربع الوجه
        x1, y1, x2, y2 = map(int, face.bbox)

        # رسم المربع
        cv2.rectangle(
            frame,
            (x1, y1),
            (x2, y2),
            (0, 255, 0),
            2
        )

        # استخراج الـ Embedding
        embedding = face.embedding

        # طباعة المعلومات مرة واحدة فقط
        if not printed:
            print("Embedding shape:", embedding.shape)
            print("Embedding type:", embedding.dtype)
            print("Embedding norm:", np.linalg.norm(embedding))

            printed = True

        cv2.putText(
            frame,
            "Embedding Ready",
            (x1, y1 - 10),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 0),
            2
        )

    # عرض الكاميرا
    cv2.imshow("Embedding Test", frame)

    # اضغط Q للخروج
    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()

print("Embedding test finished!")