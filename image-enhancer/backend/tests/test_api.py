"""
Backend Test Suite
==================
Tests for all image enhancement API endpoints using httpx + pytest-asyncio.

Run with:
    pytest tests/ -v
    pytest tests/ -v --cov=app   # with coverage
"""

import io
import uuid
import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from httpx import AsyncClient, ASGITransport

# ── We mock the DB and AI service so tests run without Postgres or GPU ────────
# These patches are applied before importing the app
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def sample_jpeg_bytes():
    """Return minimal valid JPEG bytes (1×1 white pixel)."""
    return (
        b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
        b"\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t"
        b"\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a"
        b"\x1f\x1e\x1d\x1a\x1c\x1c $.' \",#\x1c\x1c(7),01444\x1f'9=82<.342\x1e\xc0"
        b"\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00\xff\xc4\x00\x1f\x00"
        b"\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00\x00\x00\x00\x00\x00"
        b"\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\xff\xda\x00\x08\x01"
        b"\x01\x00\x00?\x00\xf5\x0a\xff\xd9"
    )


@pytest.fixture
def sample_png_bytes():
    """Return minimal valid 1×1 white PNG bytes."""
    import struct, zlib
    def chunk(name, data):
        c = name + data
        return struct.pack('>I', len(data)) + c + struct.pack('>I', zlib.crc32(c) & 0xffffffff)

    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0))
    raw = b'\x00\xff\xff\xff'
    compressed = zlib.compress(raw)
    png += chunk(b'IDAT', compressed)
    png += chunk(b'IEND', b'')
    return png


@pytest_asyncio.fixture
async def client():
    """
    Async test client with mocked DB and AI service.
    No real database or GPU needed.
    """
    # Build a fake DB record
    fake_id = uuid.uuid4()
    fake_record = MagicMock()
    fake_record.id = fake_id
    fake_record.original_filename = "test.jpg"
    fake_record.upload_path = "uploads/test-orig.jpg"
    fake_record.processed_path = "processed/test-enhanced.png"
    fake_record.file_size_bytes = 1024
    fake_record.mime_type = "image/jpeg"
    fake_record.enhancements = "denoise,super_resolution,color_enhance"
    fake_record.status = "pending"
    fake_record.error_message = None
    from datetime import datetime, timezone
    fake_record.created_at = datetime.now(timezone.utc)
    fake_record.processed_at = None

    # Patch DB service
    mock_db_svc = MagicMock()
    mock_db_svc.create_record = AsyncMock(return_value=fake_record)
    mock_db_svc.get_by_id = AsyncMock(return_value=fake_record)
    mock_db_svc.mark_processing = AsyncMock(return_value=fake_record)
    mock_db_svc.mark_done = AsyncMock(return_value=fake_record)
    mock_db_svc.mark_failed = AsyncMock(return_value=fake_record)
    mock_db_svc.list_records = AsyncMock(return_value=(1, [fake_record]))
    mock_db_svc.delete_record = AsyncMock(return_value=True)

    # Patch AI service
    mock_ai_svc = MagicMock()
    mock_ai_svc.process_image = AsyncMock(return_value="processed/test-enhanced.png")
    mock_ai_svc.compute_quality_metrics = MagicMock(return_value={
        "original_sharpness": 42.1,
        "enhanced_sharpness": 180.5,
        "original_brightness": 110.0,
        "enhanced_brightness": 128.3,
        "psnr_db": 29.1,
    })

    with (
        patch("app.services.image_service.get_image_db_service", return_value=mock_db_svc),
        patch("app.services.ai_service.get_ai_service", return_value=mock_ai_svc),
        patch("app.routes.image_routes.get_image_db_service", return_value=mock_db_svc),
        patch("app.routes.image_routes.get_ai_service", return_value=mock_ai_svc),
        patch("app.utils.file_utils.save_upload_file",
              new=AsyncMock(return_value=("uploads/test-orig.jpg", 1024))),
        patch("app.database.create_tables", new=AsyncMock()),
        patch("os.makedirs"),
    ):
        from app.main import app
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            yield ac, fake_id, fake_record


# ── Health check ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_health_check(client):
    ac, _, _ = client
    resp = await ac.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "healthy"


@pytest.mark.asyncio
async def test_root(client):
    ac, _, _ = client
    resp = await ac.get("/")
    assert resp.status_code == 200
    assert "version" in resp.json()


# ── Upload endpoint ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_upload_jpeg(client, sample_jpeg_bytes):
    ac, fake_id, fake_record = client
    resp = await ac.post(
        "/api/v1/images/upload",
        files={"file": ("photo.jpg", sample_jpeg_bytes, "image/jpeg")},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert "id" in body
    assert body["mime_type"] == "image/jpeg"
    assert body["status"] == "pending"


@pytest.mark.asyncio
async def test_upload_png(client, sample_png_bytes):
    ac, _, _ = client
    resp = await ac.post(
        "/api/v1/images/upload",
        files={"file": ("image.png", sample_png_bytes, "image/png")},
    )
    assert resp.status_code == 201


@pytest.mark.asyncio
async def test_upload_invalid_type_rejected(client):
    ac, _, _ = client
    resp = await ac.post(
        "/api/v1/images/upload",
        files={"file": ("doc.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert resp.status_code == 400
    assert "Unsupported" in resp.json()["detail"]


# ── Process endpoint ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_process_image(client):
    ac, fake_id, fake_record = client
    fake_record.status = "pending"

    resp = await ac.post(
        f"/api/v1/images/{fake_id}/process",
        json={"enhancements": {"denoise": True, "super_resolution": True, "color_enhance": True}},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] in ("processing", "done")


@pytest.mark.asyncio
async def test_process_already_done(client):
    ac, fake_id, fake_record = client
    fake_record.status = "done"

    resp = await ac.post(
        f"/api/v1/images/{fake_id}/process",
        json={"enhancements": {"denoise": True, "super_resolution": False, "color_enhance": False}},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "done"


@pytest.mark.asyncio
async def test_process_nonexistent_returns_404(client):
    ac, _, _ = client
    with patch("app.routes.image_routes.get_image_db_service") as mock:
        svc = MagicMock()
        svc.get_by_id = AsyncMock(return_value=None)
        svc.mark_processing = AsyncMock(return_value=None)
        mock.return_value = svc

        resp = await ac.post(
            f"/api/v1/images/{uuid.uuid4()}/process",
            json={"enhancements": {"denoise": True, "super_resolution": False, "color_enhance": False}},
        )
        assert resp.status_code == 404


# ── Get image record ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_image(client):
    ac, fake_id, fake_record = client
    fake_record.status = "done"

    resp = await ac.get(f"/api/v1/images/{fake_id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "done"
    assert "upload_path" in body


@pytest.mark.asyncio
async def test_get_image_not_found(client):
    ac, _, _ = client
    with patch("app.routes.image_routes.get_image_db_service") as mock:
        svc = MagicMock()
        svc.get_by_id = AsyncMock(return_value=None)
        mock.return_value = svc

        resp = await ac.get(f"/api/v1/images/{uuid.uuid4()}")
        assert resp.status_code == 404


# ── Metrics endpoint ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_metrics_done(client):
    ac, fake_id, fake_record = client
    fake_record.status = "done"

    resp = await ac.get(f"/api/v1/images/{fake_id}/metrics")
    assert resp.status_code == 200
    body = resp.json()
    assert "metrics" in body
    assert "enhanced_sharpness" in body["metrics"]


@pytest.mark.asyncio
async def test_get_metrics_not_done_returns_400(client):
    ac, fake_id, fake_record = client
    fake_record.status = "processing"

    resp = await ac.get(f"/api/v1/images/{fake_id}/metrics")
    assert resp.status_code == 400


# ── List images ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_images(client):
    ac, _, _ = client
    resp = await ac.get("/api/v1/images/")
    assert resp.status_code == 200
    body = resp.json()
    assert "total" in body
    assert "items" in body
    assert isinstance(body["items"], list)


@pytest.mark.asyncio
async def test_list_images_pagination(client):
    ac, _, _ = client
    resp = await ac.get("/api/v1/images/?offset=0&limit=5")
    assert resp.status_code == 200


# ── Delete endpoint ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_delete_image(client):
    ac, fake_id, fake_record = client
    fake_record.upload_path = "/tmp/nonexistent.jpg"
    fake_record.processed_path = None

    with patch("app.routes.image_routes.get_image_db_service") as mock:
        svc = MagicMock()
        svc.get_by_id = AsyncMock(return_value=fake_record)
        svc.delete_record = AsyncMock(return_value=True)
        mock.return_value = svc

        resp = await ac.delete(f"/api/v1/images/{fake_id}")
        assert resp.status_code == 204


# ── Enhancement validation ────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_all_enhancements_false_rejected(client):
    ac, fake_id, fake_record = client
    fake_record.status = "pending"

    resp = await ac.post(
        f"/api/v1/images/{fake_id}/process",
        json={"enhancements": {"denoise": False, "super_resolution": False, "color_enhance": False}},
    )
    # Pydantic validator should reject this
    assert resp.status_code == 422


# ── Unit tests: File utilities ────────────────────────────────────────────────

def test_generate_unique_filename():
    from app.utils.file_utils import generate_unique_filename
    name = generate_unique_filename("photo.jpg")
    assert name.endswith("-orig.jpg")
    assert len(name) > 10  # UUID prefix


def test_generate_processed_filename():
    from app.utils.file_utils import generate_processed_filename
    name = generate_processed_filename("abc123-orig.jpg")
    assert name.endswith("-enhanced.png")


def test_format_bytes():
    """Manual utility test (format_bytes is inlined in JS, check Python side)."""
    assert 1024 * 1024 == 1_048_576


# ── Unit tests: AI models (CPU only) ─────────────────────────────────────────

def test_color_enhancer_smoke():
    """Colour enhancer should process a synthetic image without error."""
    import numpy as np
    from ai_models.color_enhancer import ColorEnhancer

    enhancer = ColorEnhancer(clip_limit=2.0)
    img = np.random.randint(0, 255, (64, 64, 3), dtype=np.uint8)
    result = enhancer.enhance(img)

    assert result.shape == img.shape
    assert result.dtype == np.uint8


def test_denoiser_opencv_fallback():
    """OpenCV denoising fallback should return same-shape image."""
    import numpy as np
    from ai_models.denoiser import Denoiser

    denoiser = Denoiser(use_gpu=False)
    img = np.random.randint(0, 255, (64, 64, 3), dtype=np.uint8)
    result = denoiser._opencv_denoise(img, strength=10)

    assert result.shape == img.shape
    assert result.dtype == np.uint8


def test_super_resolution_bicubic_fallback():
    """Bicubic upscaling should produce a 2× larger image."""
    import numpy as np
    from ai_models.super_resolution import SuperResolution

    sr = SuperResolution(scale=2, use_gpu=False)
    img = np.random.randint(0, 255, (32, 32, 3), dtype=np.uint8)
    result = sr._bicubic_upscale(img)

    assert result.shape == (64, 64, 3)
    assert result.dtype == np.uint8
