"""
AI-Powered Image Enhancement Web App
Main FastAPI application entry point
"""

import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import create_tables
from app.routes.image_routes import router as image_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifecycle events."""
    # Startup: create DB tables and ensure upload directories exist
    await create_tables()
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    os.makedirs(settings.PROCESSED_DIR, exist_ok=True)
    print("✅ Database tables created")
    print("✅ Upload/processed directories ready")
    yield
    # Shutdown: clean up resources if needed
    print("👋 Shutting down AI Image Enhancer API")


app = FastAPI(
    title="AI Image Enhancer API",
    description="REST API for AI-powered image enhancement (denoising, super-resolution, color correction)",
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS Middleware ──────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Static file serving for uploads / processed images ───────────────────────
app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")
app.mount("/processed", StaticFiles(directory=settings.PROCESSED_DIR), name="processed")

# ── API Routes ────────────────────────────────────────────────────────────────
app.include_router(image_router, prefix="/api/v1", tags=["Images"])


@app.get("/", tags=["Health"])
async def root():
    return {"message": "AI Image Enhancer API is running 🚀", "version": "1.0.0"}


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "healthy"}
