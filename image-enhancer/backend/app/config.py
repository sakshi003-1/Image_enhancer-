"""
Application configuration — reads from environment variables / .env file.
All secrets and environment-specific values live here.
"""

from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    # ── Application ───────────────────────────────────────────────────────────
    APP_NAME: str = "AI Image Enhancer"
    DEBUG: bool = False
    SECRET_KEY: str = "change-me-in-production-use-a-long-random-string"

    # ── Database (PostgreSQL) ─────────────────────────────────────────────────
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/image_enhancer"

    # ── File Storage ──────────────────────────────────────────────────────────
    UPLOAD_DIR: str = "uploads"
    PROCESSED_DIR: str = "processed"
    MAX_FILE_SIZE_MB: int = 10            # max upload size in MB
    ALLOWED_EXTENSIONS: List[str] = ["jpg", "jpeg", "png", "webp"]

    # ── CORS ──────────────────────────────────────────────────────────────────
    ALLOWED_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:8080",
        "http://127.0.0.1:5500",    # VS Code Live Server
        "http://localhost:5500",
        "*",                         # Set to specific domains in production
    ]

    # ── AI Model Config ───────────────────────────────────────────────────────
    # Super-resolution scale factor (2x or 4x)
    SR_SCALE: int = 2
    # Denoising strength (h param for OpenCV fastNlMeans)
    DENOISE_STRENGTH: int = 10
    # CLAHE clip limit for color enhancement
    CLAHE_CLIP_LIMIT: float = 2.0
    # Use GPU for PyTorch if available
    USE_GPU: bool = True

    # ── Auth (Basic JWT) ──────────────────────────────────────────────────────
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
