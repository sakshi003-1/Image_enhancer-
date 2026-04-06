"""
ORM model for image enhancement records stored in PostgreSQL.
Tracks each uploaded image, its processed output, and metadata.
"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import String, DateTime, Integer, Boolean, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class ImageRecord(Base):
    """
    Represents one image-enhancement job.

    Schema
    ------
    id               : UUID primary key
    original_filename: the user's original file name
    upload_path      : relative path to the uploaded original image
    processed_path   : relative path to the AI-enhanced image (nullable until done)
    file_size_bytes  : size of the uploaded file in bytes
    mime_type        : image/jpeg or image/png
    enhancements     : comma-separated list of applied enhancements (e.g. "denoise,sr,color")
    status           : pending | processing | done | failed
    error_message    : if status=failed, the error detail
    created_at       : UTC timestamp of upload
    processed_at     : UTC timestamp when processing completed
    """

    __tablename__ = "image_records"

    # ── Primary key ───────────────────────────────────────────────────────────
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
    )

    # ── File metadata ─────────────────────────────────────────────────────────
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    upload_path: Mapped[str] = mapped_column(String(512), nullable=False)
    processed_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(50), nullable=False)

    # ── Processing info ───────────────────────────────────────────────────────
    enhancements: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
        comment="CSV list of applied enhancements: denoise, super_resolution, color",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        comment="pending | processing | done | failed",
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Timestamps ────────────────────────────────────────────────────────────
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    def __repr__(self) -> str:
        return f"<ImageRecord id={self.id} status={self.status}>"
