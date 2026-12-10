import cv2
from insightface.app import FaceAnalysis

# تشغيل InsightFace على المعالج CPU
app = FaceAnalysis(name="buffalo_l")
app.prepare(ctx_id=-1, det_size=(640, 640))

# فتح كاميرا اللابتوب
cap = cv2.VideoCapture(0)

while True:
    ret, frame = cap.read()

    if not ret:
        print("Failed to read frame")
        break

    # اكتشاف الوجوه
    faces = app.get(frame)

    # رسم مربع حول كل وجه
    for face in faces:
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
            "Face Detected",
            (x1, y1 - 10),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 0),
            2
        )

    cv2.imshow("Face Detection Test", frame)

    # اضغط Q للخروج
    if cv2.waitKey(1) & 0xFF == ord("q"):
        break
#

cap.release()
cv2.destroyAllWindows()

print("Face detection test finished!")