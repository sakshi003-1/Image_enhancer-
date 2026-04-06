"""
File utility helpers:
  - Validate upload file type and size
  - Generate unique filenames
  - Build public URLs for stored images
"""

import os
import uuid
import mimetypes
from pathlib import Path
from fastapi import UploadFile, HTTPException

from app.config import settings


# ── Constants ─────────────────────────────────────────────────────────────────
MAX_FILE_SIZE_BYTES = settings.MAX_FILE_SIZE_MB * 1024 * 1024
ALLOWED_MIME_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
}


def validate_image_file(file: UploadFile) -> str:
    """
    Validate that an UploadFile is an allowed image type.
    Returns the MIME type string on success.
    Raises HTTPException 400 on failure.
    """
    # Determine MIME type from the uploaded content-type header or filename
    mime_type = file.content_type or ""
    if not mime_type or mime_type not in ALLOWED_MIME_TYPES:
        # Fall back to guessing from filename
        guessed, _ = mimetypes.guess_type(file.filename or "")
        if guessed and guessed in ALLOWED_MIME_TYPES:
            mime_type = guessed
        else:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type '{mime_type}'. "
                       f"Allowed: {', '.join(ALLOWED_MIME_TYPES)}",
            )
    return mime_type


def check_file_size(size_bytes: int) -> None:
    """Raise HTTPException 413 if the file exceeds the configured maximum."""
    if size_bytes > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File too large: {size_bytes / 1024 / 1024:.1f} MB. "
                   f"Maximum allowed: {settings.MAX_FILE_SIZE_MB} MB",
        )


def generate_unique_filename(original_filename: str) -> str:
    """
    Create a unique filename using a UUID prefix while preserving the extension.
    Example: 'photo.jpg' → 'a3f7c2d1-orig.jpg'
    """
    suffix = Path(original_filename).suffix.lower() or ".jpg"
    return f"{uuid.uuid4()}-orig{suffix}"


def generate_processed_filename(upload_filename: str) -> str:
    """
    Derive the processed output filename from the upload filename.
    Example: 'a3f7c2d1-orig.jpg' → 'a3f7c2d1-enhanced.png'
    Processed images are always saved as PNG to preserve quality.
    """
    stem = Path(upload_filename).stem.replace("-orig", "")
    return f"{stem}-enhanced.png"


def build_image_url(base_request_url: str, relative_path: str) -> str:
    """
    Build a fully-qualified URL for an image stored on disk.
    e.g. relative_path='uploads/abc.jpg' → 'http://localhost:8000/uploads/abc.jpg'
    """
    # Normalise: strip leading slashes/dots
    clean_path = relative_path.lstrip("./")
    return f"{base_request_url.rstrip('/')}/{clean_path}"


async def save_upload_file(file: UploadFile) -> tuple[str, int]:
    """
    Stream an UploadFile to disk and return (relative_path, size_bytes).
    Performs size validation during streaming to avoid loading the whole file
    into memory.
    """
    filename = generate_unique_filename(file.filename or "upload.jpg")
    dest_path = os.path.join(settings.UPLOAD_DIR, filename)

    total_bytes = 0
    chunk_size = 1024 * 64  # 64 KB chunks

    with open(dest_path, "wb") as out_file:
        while True:
            chunk = await file.read(chunk_size)
            if not chunk:
                break
            total_bytes += len(chunk)
            check_file_size(total_bytes)   # validate incrementally
            out_file.write(chunk)

    return dest_path, total_bytes
