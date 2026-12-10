
from fastapi import FastAPI

# إنشاء تطبيق حضورك الذكي
app = FastAPI(
    title="Hudoorak API",
    description="Smart Attendance Management System",
    version="0.1.0"
)


# الصفحة الرئيسية
@app.get("/")
async def home():
    return {
        "project": "Hudoorak",
        "name": "حضورك الذكي",
        "message": "Welcome to Hudoorak API",
        "status": "running"
    }


# فحص حالة الخادم
@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "service": "Hudoorak API",
        "version": "0.1.0",
        "ai_engine": "not_connected_yet",
        "database": "not_connected_yet"
    }
