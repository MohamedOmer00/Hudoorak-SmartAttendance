import cv2
import os
import time

# اسم الطالب
student_name = "Mohamed_Omer"

# مكان حفظ الصور
save_dir = os.path.join("dataset", student_name)

# إنشاء المجلد إذا لم يكن موجوداً
os.makedirs(save_dir, exist_ok=True)

# تشغيل الكاميرا
cap = cv2.VideoCapture(0)

if not cap.isOpened():
    print("ERROR: Could not open camera")
    exit()

print("Camera started.")
print("Get ready...")
time.sleep(2)

image_count = 0
max_images = 20

while image_count < max_images:

    ret, frame = cap.read()

    if not ret:
        print("ERROR: Failed to read frame")
        break

    # عرض عدد الصور التي تم حفظها
    cv2.putText(
        frame,
        f"Images: {image_count}/{max_images}",
        (20, 40),
        cv2.FONT_HERSHEY_SIMPLEX,
        1,
        (0, 255, 0),
        2
    )

    cv2.putText(
        frame,
        "Press SPACE to capture | Q to quit",
        (20, 80),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (0, 255, 0),
        2
    )

    cv2.imshow("Enrollment", frame)

    key = cv2.waitKey(1) & 0xFF

    # SPACE = التقاط صورة
    if key == 32:

        image_count += 1

        filename = os.path.join(
            save_dir,
            f"{image_count:02d}.jpg"
        )

        cv2.imwrite(filename, frame)

        print(f"Saved: {filename}")

        # انتظار بسيط قبل الصورة التالية
        time.sleep(0.3)

    # Q = خروج
    elif key == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()

print()
print("Enrollment finished!")
print(f"Total images saved: {image_count}")