"""
Image Database Service
=======================
All database operations for ImageRecord objects.
Keeps SQL logic out of the route handlers.
"""

import uuid
import logging
from datetime import datetime, timezone
from typing import Optional, List

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.image import ImageRecord

logger = logging.getLogger(__name__)


class ImageDBService:
    """CRUD service for ImageRecord persistence."""

    async def create_record(
        self,
        session: AsyncSession,
        original_filename: str,
        upload_path: str,
        file_size_bytes: int,
        mime_type: str,
    ) -> ImageRecord:
        """Insert a new image record with status='pending'."""
        record = ImageRecord(
            original_filename=original_filename,
            upload_path=upload_path,
            file_size_bytes=file_size_bytes,
            mime_type=mime_type,
            status="pending",
        )
        session.add(record)
        await session.flush()      # get the generated UUID without full commit
        logger.debug(f"Created ImageRecord {record.id}")
        return record

    async def get_by_id(
        self, session: AsyncSession, record_id: uuid.UUID
    ) -> Optional[ImageRecord]:
        """Fetch a single record by UUID."""
        result = await session.execute(
            select(ImageRecord).where(ImageRecord.id == record_id)
        )
        return result.scalar_one_or_none()

    async def list_records(
        self,
        session: AsyncSession,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[int, List[ImageRecord]]:
        """Return (total_count, records) with pagination."""
        total_result = await session.execute(
            select(func.count()).select_from(ImageRecord)
        )
        total = total_result.scalar_one()

        records_result = await session.execute(
            select(ImageRecord)
            .order_by(ImageRecord.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        records = list(records_result.scalars().all())
        return total, records

    async def mark_processing(
        self, session: AsyncSession, record_id: uuid.UUID
    ) -> Optional[ImageRecord]:
        """Set status to 'processing'."""
        record = await self.get_by_id(session, record_id)
        if record:
            record.status = "processing"
            await session.flush()
        return record

    async def mark_done(
        self,
        session: AsyncSession,
        record_id: uuid.UUID,
        processed_path: str,
        enhancements: str,
    ) -> Optional[ImageRecord]:
        """Update record with processed path, enhancements applied, status='done'."""
        record = await self.get_by_id(session, record_id)
        if record:
            record.processed_path = processed_path
            record.enhancements = enhancements
            record.status = "done"
            record.processed_at = datetime.now(timezone.utc)
            await session.flush()
        return record

    async def mark_failed(
        self,
        session: AsyncSession,
        record_id: uuid.UUID,
        error_message: str,
    ) -> Optional[ImageRecord]:
        """Set status to 'failed' with an error message."""
        record = await self.get_by_id(session, record_id)
        if record:
            record.status = "failed"
            record.error_message = error_message
            await session.flush()
        return record

    async def delete_record(
        self, session: AsyncSession, record_id: uuid.UUID
    ) -> bool:
        """Delete a record. Returns True if deleted, False if not found."""
        record = await self.get_by_id(session, record_id)
        if record:
            await session.delete(record)
            await session.flush()
            return True
        return False


# ── Singleton ──────────────────────────────────────────────────────────────────
_image_db_service: ImageDBService | None = None


def get_image_db_service() -> ImageDBService:
    global _image_db_service
    if _image_db_service is None:
        _image_db_service = ImageDBService()
    return _image_db_service
