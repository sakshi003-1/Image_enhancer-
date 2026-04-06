"""
Image API Routes
================
Endpoints:
  POST   /api/v1/images/upload          — upload an image
  POST   /api/v1/images/{id}/process    — trigger AI enhancement
  GET    /api/v1/images/{id}            — get image record + status
  GET    /api/v1/images/{id}/metrics    — quality comparison metrics
  GET    /api/v1/images/                — list all records (paginated)
  DELETE /api/v1/images/{id}            — delete a record
"""

import uuid
import os
import logging
from typing import Optional

from fastapi import (
    APIRouter, Depends, HTTPException, UploadFile, File, Query, Request, BackgroundTasks
)
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.schemas import (
    UploadResponse, ProcessRequest, ProcessResponse,
    ImageRecordOut, ImageListResponse,
)
from app.services.image_service import get_image_db_service
from app.services.ai_service import get_ai_service
from app.utils.file_utils import validate_image_file, save_upload_file

logger = logging.getLogger(__name__)
router = APIRouter()


# ── POST /images/upload ───────────────────────────────────────────────────────

@router.post(
    "/images/upload",
    response_model=UploadResponse,
    status_code=201,
    summary="Upload an image for enhancement",
)
async def upload_image(
    file: UploadFile = File(..., description="JPG or PNG image to enhance"),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload a JPG/PNG image.
    - Validates file type and size
    - Saves to disk
    - Creates a database record
    - Returns the record ID for subsequent /process call
    """
    # Validate type
    mime_type = validate_image_file(file)

    # Stream to disk (also validates size)
    upload_path, file_size = await save_upload_file(file)

    # Persist to DB
    db_svc = get_image_db_service()
    record = await db_svc.create_record(
        session=db,
        original_filename=file.filename or "upload",
        upload_path=upload_path,
        file_size_bytes=file_size,
        mime_type=mime_type,
    )

    logger.info(f"Image uploaded: id={record.id} size={file_size}B path={upload_path}")
    return record


# ── POST /images/{id}/process ─────────────────────────────────────────────────

@router.post(
    "/images/{image_id}/process",
    response_model=ProcessResponse,
    summary="Run AI enhancements on an uploaded image",
)
async def process_image(
    image_id: uuid.UUID,
    body: ProcessRequest = None,
    background_tasks: BackgroundTasks = BackgroundTasks(),
    db: AsyncSession = Depends(get_db),
):
    """
    Trigger the AI enhancement pipeline for a previously uploaded image.
    Processing runs as a background task so the endpoint returns immediately.
    Poll GET /images/{id} to check status.
    """
    if body is None:
        body = ProcessRequest()

    db_svc = get_image_db_service()
    record = await db_svc.get_by_id(db, image_id)

    if not record:
        raise HTTPException(status_code=404, detail=f"Image {image_id} not found")

    if record.status == "processing":
        return ProcessResponse(
            id=record.id,
            status="processing",
            message="Already processing — check back shortly",
        )

    if record.status == "done":
        return ProcessResponse(
            id=record.id,
            status="done",
            message="Already processed — use GET /images/{id} to retrieve",
        )

    # Mark as processing immediately
    await db_svc.mark_processing(db, image_id)

    # Schedule actual processing in background
    background_tasks.add_task(
        _run_processing,
        image_id=image_id,
        upload_path=record.upload_path,
        enhancements=body.enhancements,
    )

    return ProcessResponse(
        id=record.id,
        status="processing",
        message="Enhancement pipeline started. Poll GET /images/{id} for status.",
    )


async def _run_processing(image_id: uuid.UUID, upload_path: str, enhancements):
    """
    Background task: runs the AI pipeline and updates the DB record.
    Uses a fresh DB session since background tasks run outside request scope.
    """
    from app.database import AsyncSessionLocal

    async with AsyncSessionLocal() as session:
        db_svc = get_image_db_service()
        ai_svc = get_ai_service()
        try:
            processed_path = await ai_svc.process_image(
                upload_path=upload_path,
                apply_denoise=enhancements.denoise,
                apply_sr=enhancements.super_resolution,
                apply_color=enhancements.color_enhance,
            )
            applied = [
                k for k, v in {
                    "denoise": enhancements.denoise,
                    "super_resolution": enhancements.super_resolution,
                    "color_enhance": enhancements.color_enhance,
                }.items() if v
            ]
            await db_svc.mark_done(
                session=session,
                record_id=image_id,
                processed_path=processed_path,
                enhancements=",".join(applied),
            )
            await session.commit()
            logger.info(f"Processing done for {image_id}")

        except Exception as e:
            logger.exception(f"Processing failed for {image_id}: {e}")
            await db_svc.mark_failed(session, image_id, str(e))
            await session.commit()


# ── GET /images/{id} ──────────────────────────────────────────────────────────

@router.get(
    "/images/{image_id}",
    response_model=ImageRecordOut,
    summary="Get image record and processing status",
)
async def get_image(
    image_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Retrieve the full record for an image, including status and file paths."""
    db_svc = get_image_db_service()
    record = await db_svc.get_by_id(db, image_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"Image {image_id} not found")
    return record


# ── GET /images/{id}/metrics ──────────────────────────────────────────────────

@router.get(
    "/images/{image_id}/metrics",
    summary="Get quality comparison metrics (sharpness, brightness, PSNR)",
)
async def get_metrics(
    image_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Returns before/after quality metrics once processing is complete."""
    db_svc = get_image_db_service()
    record = await db_svc.get_by_id(db, image_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"Image {image_id} not found")
    if record.status != "done":
        raise HTTPException(status_code=400, detail="Image has not been processed yet")

    ai_svc = get_ai_service()
    metrics = ai_svc.compute_quality_metrics(record.upload_path, record.processed_path)
    return {"image_id": str(image_id), "metrics": metrics}


# ── GET /images/ (list) ───────────────────────────────────────────────────────

@router.get(
    "/images/",
    response_model=ImageListResponse,
    summary="List all image records (paginated)",
)
async def list_images(
    offset: int = Query(0, ge=0, description="Pagination offset"),
    limit: int = Query(20, ge=1, le=100, description="Page size"),
    db: AsyncSession = Depends(get_db),
):
    """List all image records ordered by newest first."""
    db_svc = get_image_db_service()
    total, records = await db_svc.list_records(db, offset=offset, limit=limit)
    return ImageListResponse(total=total, items=records)


# ── DELETE /images/{id} ───────────────────────────────────────────────────────

@router.delete(
    "/images/{image_id}",
    status_code=204,
    summary="Delete an image record and its files",
)
async def delete_image(
    image_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Delete the DB record and associated files from disk."""
    db_svc = get_image_db_service()
    record = await db_svc.get_by_id(db, image_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"Image {image_id} not found")

    # Delete files from disk
    for path in [record.upload_path, record.processed_path]:
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except OSError as e:
                logger.warning(f"Could not delete file {path}: {e}")

    await db_svc.delete_record(db, image_id)
    # 204 No Content — return nothing
