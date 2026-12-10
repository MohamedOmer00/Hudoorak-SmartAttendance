import cv2
import pickle
import numpy as np
from insightface.app import FaceAnalysis


# ==========================================
# 1. إعداد InsightFace
# ==========================================

app = FaceAnalysis(name="buffalo_l")
app.prepare(ctx_id=-1, det_size=(640, 640))


# ==========================================
# 2. تحميل بيانات الطالب
# ==========================================

with open("students_embeddings.pkl", "rb") as file:
    student_data = pickle.load(file)

student_name = student_data["name"]
student_embedding = student_data["embedding"]

# Normalize
student_embedding = student_embedding / np.linalg.norm(
    student_embedding
)

print("Student loaded:", student_name)
print("Embedding shape:", student_embedding.shape)


# ==========================================
# 3. إعداد الكاميرا
# ==========================================

cap = cv2.VideoCapture(0)

if not cap.isOpened():
    print("ERROR: Could not open camera")
    exit()


# ==========================================
# 4. Multi-Frame Verification
# ==========================================

THRESHOLD = 0.40

TOTAL_FRAMES = 10
REQUIRED_MATCHES = 7

match_count = 0
frame_count = 0

identity_confirmed = False


# ==========================================
# 5. تشغيل الكاميرا
# ==========================================

while True:

    ret, frame = cap.read()

    if not ret:
        print("ERROR: Failed to read frame")
        break

    faces = app.get(frame)

    for face in faces:

        # ------------------------------
        # استخراج Embedding
        # ------------------------------

        current_embedding = face.embedding

        current_embedding = current_embedding / np.linalg.norm(
            current_embedding
        )


        # ------------------------------
        # حساب Similarity
        # ------------------------------

        similarity = np.dot(
            student_embedding,
            current_embedding
        )


        # ------------------------------
        # تسجيل نتيجة Frame
        # ------------------------------

        frame_count += 1

        if similarity >= THRESHOLD:
            match_count += 1

        remaining_frames = TOTAL_FRAMES - frame_count


        # ------------------------------
        # عرض المعلومات
        # ------------------------------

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
            (x1, y1 - 35),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 0),
            2
        )

        cv2.putText(
            frame,
            f"Verification: {match_count}/{frame_count}",
            (x1, y1 - 10),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 0),
            2
        )


        # ==========================================
        # 6. الوصول إلى 10 Frames
        # ==========================================

        if frame_count >= TOTAL_FRAMES:

            if match_count >= REQUIRED_MATCHES:

                identity_confirmed = True

                cv2.putText(
                    frame,
                    "IDENTITY CONFIRMED",
                    (x1, y2 + 30),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 255, 0),
                    2
                )

                print()
                print("================================")
                print("IDENTITY CONFIRMED")
                print("Student:", student_name)
                print(
                    f"Matches: {match_count}/{TOTAL_FRAMES}"
                )
                print("================================")


            else:

                cv2.putText(
                    frame,
                    "IDENTITY NOT CONFIRMED",
                    (x1, y2 + 30),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 0, 255),
                    2
                )

                print()
                print("================================")
                print("IDENTITY NOT CONFIRMED")
                print(
                    f"Matches: {match_count}/{TOTAL_FRAMES}"
                )
                print("================================")


            # إعادة الاختبار
            frame_count = 0
            match_count = 0


    # ==========================================
    # عرض الكاميرا
    # ==========================================

    cv2.imshow(
        "Multi-Frame Face Verification",
        frame
    )


    # ==========================================
    # الخروج
    # ==========================================

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break


# ==========================================
# إغلاق الكاميرا
# ==========================================

cap.release()
cv2.destroyAllWindows()

print("Verification test finished!")