"""
Pydantic v2 schemas for request validation and API response serialization.
Keeps FastAPI route code thin and self-documenting.
"""

import uuid
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, validator


# ── Enhancement options ───────────────────────────────────────────────────────

class EnhancementOptions(BaseModel):
    """
    Which AI enhancements to apply.
    At least one must be True.
    """
    denoise: bool = Field(True, description="Apply AI noise reduction")
    super_resolution: bool = Field(True, description="Upscale image resolution (2×)")
    color_enhance: bool = Field(True, description="Apply color correction and CLAHE")

    @validator("color_enhance", always=True)
    def at_least_one_enhancement(cls, v, values):
        if not any([values.get("denoise"), values.get("super_resolution"), v]):
            raise ValueError("At least one enhancement must be selected")
        return v


# ── Upload response ───────────────────────────────────────────────────────────

class UploadResponse(BaseModel):
    """Returned immediately after a successful image upload."""
    id: uuid.UUID
    original_filename: str
    file_size_bytes: int
    mime_type: str
    upload_path: str
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


# ── Process request / response ────────────────────────────────────────────────

class ProcessRequest(BaseModel):
    """Body for the /process/{id} endpoint."""
    enhancements: EnhancementOptions = Field(
        default_factory=EnhancementOptions,
        description="Which enhancements to apply",
    )


class ProcessResponse(BaseModel):
    """Returned after submitting a processing job."""
    id: uuid.UUID
    status: str
    message: str

    class Config:
        from_attributes = True


# ── Image record (full detail) ────────────────────────────────────────────────

class ImageRecordOut(BaseModel):
    """Full representation of an image record — used for GET /images/{id}."""
    id: uuid.UUID
    original_filename: str
    upload_path: str
    processed_path: Optional[str]
    file_size_bytes: int
    mime_type: str
    enhancements: Optional[str]
    status: str
    error_message: Optional[str]
    created_at: datetime
    processed_at: Optional[datetime]

    class Config:
        from_attributes = True


# ── List response ─────────────────────────────────────────────────────────────

class ImageListResponse(BaseModel):
    total: int
    items: List[ImageRecordOut]
