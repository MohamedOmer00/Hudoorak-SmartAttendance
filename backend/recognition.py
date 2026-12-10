
from pathlib import Path
import pickle

import cv2
import numpy as np
from insightface.app import FaceAnalysis


# =========================================
# 1. إعدادات محرك التعرف
# =========================================

MODEL_NAME = "buffalo_l"

# عتبة تجريبية، وليست قيمة أمنية معتمدة
THRESHOLD = 0.40

PROJECT_ROOT = Path(__file__).resolve().parents[1]

EMBEDDINGS_FILE = PROJECT_ROOT / "students_embeddings.pkl"


# =========================================
# 2. محرك التعرف على الوجه
# =========================================

class FaceRecognizer:

    def __init__(self):

        print("Loading student embeddings...")

        if not EMBEDDINGS_FILE.exists():
            raise FileNotFoundError(
                f"Embeddings file not found: {EMBEDDINGS_FILE}"
            )

        with open(EMBEDDINGS_FILE, "rb") as file:
            student_data = pickle.load(file)

        if not isinstance(student_data, dict):
            raise ValueError("Invalid student data format")

        if "name" not in student_data or "embedding" not in student_data:
            raise ValueError("Student name or embedding is missing")

        self.student_name = student_data["name"]

        embedding = np.asarray(
            student_data["embedding"],
            dtype=np.float32
        )

        if embedding.shape != (512,):
            raise ValueError(
                f"Invalid embedding shape: {embedding.shape}"
            )

        norm = np.linalg.norm(embedding)

        if not np.isfinite(norm) or norm == 0:
            raise ValueError("Invalid student embedding")

        self.reference_embedding = embedding / norm

        print("Student embeddings loaded.")

        # تحميل نموذج InsightFace
        print("Loading buffalo_l model...")

        self.app = FaceAnalysis(name=MODEL_NAME)

        self.app.prepare(
            ctx_id=-1,
            det_size=(640, 640)
        )

        print("Face recognition engine ready.")

    # =====================================
    # 3. فحص حالة المحرك
    # =====================================

    def health(self):

        return {
            "engine": "InsightFace",
            "model": MODEL_NAME,
            "loaded": True,
            "registered_records": 1
        }

    # =====================================
    # 4. استقبال الصورة والتعرف عليها
    # =====================================

    def recognize_image(self, image_bytes):

        if not image_bytes:
            raise ValueError("Image is empty")

        image_array = np.frombuffer(
            image_bytes,
            dtype=np.uint8
        )

        image = cv2.imdecode(
            image_array,
            cv2.IMREAD_COLOR
        )

        if image is None:
            return {
                "status": "invalid_image",
                "message": "Could not read image"
            }

        # اكتشاف الوجوه
        faces = self.app.get(image)

        if len(faces) == 0:
            return {
                "status": "no_face",
                "message": "No face detected"
            }

        if len(faces) > 1:
            return {
                "status": "multiple_faces",
                "message": "Only one face is allowed"
            }

        # استخراج بصمة الوجه
        current_embedding = np.asarray(
            faces[0].embedding,
            dtype=np.float32
        )

        norm = np.linalg.norm(current_embedding)

        if not np.isfinite(norm) or norm == 0:
            return {
                "status": "invalid_embedding",
                "message": "Invalid face embedding"
            }

        current_embedding = current_embedding / norm

        # مقارنة الوجه المسجل بالوجه الحالي
        similarity = float(
            np.dot(
                self.reference_embedding,
                current_embedding
            )
        )

        matched = similarity >= THRESHOLD

        return {
            "status": "matched" if matched else "not_matched",
            "student_name": self.student_name if matched else None,
            "similarity": round(similarity, 4),
            "threshold": THRESHOLD
        }
