print("ATTENDANCE PROGRAM STARTED")
import cv2
import pickle
import sqlite3
import numpy as np
from datetime import datetime
from insightface.app import FaceAnalysis


# =========================
# إعدادات النظام
# =========================

MODEL_NAME = "buffalo_l"
EMBEDDINGS_FILE = "students_embeddings.pkl"

THRESHOLD = 0.40
TOTAL_FRAMES = 10
REQUIRED_MATCHES = 7


# =========================
# قاعدة البيانات
# =========================

conn = sqlite3.connect("attendance.db")
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS attendance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_name TEXT NOT NULL,
    attendance_date TEXT NOT NULL,
    attendance_time TEXT NOT NULL,
    UNIQUE(student_name, attendance_date)
)
""")

conn.commit()


# =========================
# تحميل الطلاب
# =========================

with open(EMBEDDINGS_FILE, "rb") as f:
    students = pickle.load(f)

print("Students loaded:")

for name, embedding in students.items():
    print(f"- {name} | Embedding shape: {np.array(embedding).shape}")


# =========================
# تشغيل InsightFace
# =========================

app = FaceAnalysis(name=MODEL_NAME)

app.prepare(
    ctx_id=-1,
    det_size=(640, 640)
)

print("\nInsightFace ready.")


# =========================
# فتح الكاميرا
# =========================

camera = cv2.VideoCapture(0)

if not camera.isOpened():
    print("ERROR: Camera could not be opened.")
    conn.close()
    exit()

print("Camera opened.")
print("Look at the camera...\n")


# =========================
# التحقق متعدد الإطارات
# =========================

match_count = 0
frame_count = 0

confirmed_student = None

while frame_count < TOTAL_FRAMES:

    ret, frame = camera.read()

    if not ret:
        print("ERROR: Failed to read camera frame.")
        break

    faces = app.get(frame)

    best_name = None
    best_similarity = -1.0

    # البحث عن أفضل وجه في الإطار
    for face in faces:

        embedding = face.embedding.astype(np.float32)

        # Normalize
        embedding = embedding / np.linalg.norm(embedding)

        # مقارنة مع جميع الطلاب
        for student_name, student_embedding in students.items():

            student_embedding = np.array(
                student_embedding,
                dtype=np.float32
            )

            student_embedding = (
                student_embedding /
                np.linalg.norm(student_embedding)
            )

            similarity = float(
                np.dot(embedding, student_embedding)
            )

            if similarity > best_similarity:
                best_similarity = similarity
                best_name = student_name

    frame_count += 1

    # هل الإطار Match؟
    if best_similarity >= THRESHOLD:

        match_count += 1

        print(
            f"Frame {frame_count}/{TOTAL_FRAMES} | "
            f"MATCH | {best_name} | "
            f"Similarity: {best_similarity:.3f}"
        )

    else:

        print(
            f"Frame {frame_count}/{TOTAL_FRAMES} | "
            f"NO MATCH | "
            f"Similarity: {best_similarity:.3f}"
        )


    # عرض الكاميرا
    cv2.putText(
        frame,
        f"Frame: {frame_count}/{TOTAL_FRAMES}",
        (20, 40),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (0, 255, 0),
        2
    )

    cv2.putText(
        frame,
        f"Matches: {match_count}/{TOTAL_FRAMES}",
        (20, 75),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (0, 255, 0),
        2
    )

    cv2.imshow("Smart Attendance", frame)

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break


# =========================
# النتيجة
# =========================

camera.release()
cv2.destroyAllWindows()


print("\n================================")

if match_count >= REQUIRED_MATCHES and best_name is not None:

    confirmed_student = best_name

    print("IDENTITY CONFIRMED")
    print(f"Student: {confirmed_student}")
    print(f"Matches: {match_count}/{TOTAL_FRAMES}")

    # =========================
    # تسجيل الحضور
    # =========================

    now = datetime.now()

    attendance_date = now.strftime("%Y-%m-%d")
    attendance_time = now.strftime("%H:%M:%S")

    cursor.execute("""
    INSERT OR IGNORE INTO attendance
    (
        student_name,
        attendance_date,
        attendance_time
    )
    VALUES (?, ?, ?)
    """, (
        confirmed_student,
        attendance_date,
        attendance_time
    ))

    conn.commit()

    if cursor.rowcount == 1:

        print("ATTENDANCE RECORDED")
        print(f"Date: {attendance_date}")
        print(f"Time: {attendance_time}")

    else:

        print("ATTENDANCE ALREADY RECORDED TODAY")

else:

    print("IDENTITY NOT CONFIRMED")
    print(f"Matches: {match_count}/{TOTAL_FRAMES}")


print("================================")


# =========================
# إغلاق قاعدة البيانات
# =========================

conn.close()