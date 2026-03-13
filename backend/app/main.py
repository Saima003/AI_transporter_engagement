from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.db import connect_db
from app.routes.admin import router as admin_router
from app.routes.voice import router as voice_router
from app.routes.whatsapp import router as whatsapp_router
from app.services.retry_scheduler import start_retry_scheduler, stop_retry_scheduler

app = FastAPI(title="RFQ Engagement Agent", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup_event():
    connect_db()
    start_retry_scheduler()


@app.on_event("shutdown")
def shutdown_event():
    stop_retry_scheduler()


@app.get("/")
def root():
    return {"message": "RFQ Engagement Agent Running"}


@app.get("/health")
def health():
    return {"ok": True, "port": settings.port}


app.include_router(admin_router)
app.include_router(voice_router)
app.include_router(whatsapp_router)