import cv2
import os
import pickle
import numpy as np
from insightface.app import FaceAnalysis

# تشغيل InsightFace
app = FaceAnalysis(name="buffalo_l")
app.prepare(ctx_id=-1, det_size=(640, 640))

# معلومات الطالب
student_name = "Mohamed_Omer"
dataset_dir = os.path.join("dataset", student_name)

embeddings = []

# قراءة الصور واحدة واحدة
for filename in sorted(os.listdir(dataset_dir)):

    if not filename.lower().endswith((".jpg", ".jpeg", ".png")):
        continue

    image_path = os.path.join(dataset_dir, filename)

    image = cv2.imread(image_path)

    if image is None:
        print(f"ERROR: Could not read {filename}")
        continue

    # اكتشاف الوجه
    faces = app.get(image)

    if len(faces) == 0:
        print(f"WARNING: No face found in {filename}")
        continue

    if len(faces) > 1:
        print(f"WARNING: More than one face found in {filename}")
        continue

    # أخذ Embedding
    embedding = faces[0].embedding

    embeddings.append(embedding)

    print(f"Processed: {filename}")
    print(f"Embedding shape: {embedding.shape}")


# التأكد من وجود Embeddings
if len(embeddings) == 0:
    print("ERROR: No embeddings were created.")
    exit()

# حساب متوسط الـ Embeddings
mean_embedding = np.mean(embeddings, axis=0)

# حفظ بيانات الطالب
student_data = {
    "name": student_name,
    "embedding": mean_embedding,
    "samples": len(embeddings)
}

with open("students_embeddings.pkl", "wb") as file:
    pickle.dump(student_data, file)

print()
print("================================")
print("Embeddings created successfully!")
print("Student:", student_name)
print("Images processed:", len(embeddings))
print("Embedding shape:", mean_embedding.shape)
print("Embedding type:", mean_embedding.dtype)
print("================================")