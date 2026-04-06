# ⬡ PixelForge — AI-Powered Image Enhancement Web App

> **Transform any photo with a full AI pipeline:** noise reduction · super-resolution · colour correction.
> Built with FastAPI, PyTorch, OpenCV, PostgreSQL, and vanilla JavaScript.

---

## 📋 Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Folder Structure](#folder-structure)
3. [Tech Stack](#tech-stack)
4. [Database Schema](#database-schema)
5. [API Reference](#api-reference)
6. [Quick Start (Local)](#quick-start-local)
7. [Docker Setup](#docker-setup)
8. [AI Pipeline Explained](#ai-pipeline-explained)
9. [Environment Variables](#environment-variables)
10. [Extending the Project](#extending-the-project)

---

## Architecture Overview

```
Browser  ──►  Nginx (port 80)
                │
                ├── / ──────────────► Static Frontend (HTML/CSS/JS)
                │
                └── /api/v1/* ──────► FastAPI Backend (port 8000)
                                            │
                                            ├── PostgreSQL (port 5432)
                                            │     └── image_records table
                                            │
                                            ├── uploads/   (original images)
                                            ├── processed/ (enhanced images)
                                            │
                                            └── AI Pipeline
                                                  ├── DnCNN  Denoiser
                                                  ├── ESRGAN Super-Resolution
                                                  └── CLAHE  Colour Enhancer
```

**Request flow for image enhancement:**

```
1. POST /api/v1/images/upload      ← multipart upload, stored to disk + DB record created
2. POST /api/v1/images/{id}/process ← background task kicked off, status → "processing"
3. GET  /api/v1/images/{id}         ← poll (every 1.5s) until status = "done"
4. GET  /api/v1/images/{id}/metrics ← fetch quality comparison numbers
5. GET  /processed/<filename>       ← download the enhanced image
```

---

## Folder Structure

```
image-enhancer/
│
├── backend/
│   ├── app/
│   │   ├── main.py              ← FastAPI app, lifespan, CORS, mounts
│   │   ├── config.py            ← Pydantic Settings (reads .env)
│   │   ├── database.py          ← Async SQLAlchemy engine + session factory
│   │   │
│   │   ├── models/
│   │   │   ├── image.py         ← ImageRecord ORM model
│   │   │   └── schemas.py       ← Pydantic request/response schemas
│   │   │
│   │   ├── routes/
│   │   │   └── image_routes.py  ← All REST endpoints
│   │   │
│   │   ├── services/
│   │   │   ├── ai_service.py    ← Orchestrates the AI pipeline
│   │   │   └── image_service.py ← Database CRUD operations
│   │   │
│   │   └── utils/
│   │       └── file_utils.py    ← File validation, path helpers
│   │
│   ├── ai_models/
│   │   ├── __init__.py          ← Singleton instances of each model
│   │   ├── denoiser.py          ← DnCNN + OpenCV NLM fallback
│   │   ├── super_resolution.py  ← ESRGAN-Lite + bicubic fallback
│   │   └── color_enhancer.py    ← White balance + CLAHE + gamma
│   │
│   ├── alembic/                 ← Database migrations
│   │   ├── env.py
│   │   └── versions/
│   │       └── 0001_initial.py
│   │
│   ├── uploads/                 ← Original images (auto-created)
│   ├── processed/               ← Enhanced images (auto-created)
│   ├── requirements.txt
│   ├── alembic.ini
│   ├── Dockerfile
│   └── .env.example
│
├── frontend/
│   ├── index.html               ← Single-page app shell
│   ├── css/
│   │   └── style.css            ← Dark industrial design system
│   └── js/
│       ├── api.js               ← REST client (upload, process, poll)
│       ├── comparison.js        ← Before/after slider (mouse + touch + keyboard)
│       └── app.js               ← Main controller (orchestrates everything)
│
├── nginx/
│   └── nginx.conf               ← Static serving + API reverse proxy
│
├── docker-compose.yml           ← Orchestrates db + backend + frontend
└── README.md
```

---

## Tech Stack

| Layer         | Technology                        | Purpose                              |
|---------------|-----------------------------------|--------------------------------------|
| Backend       | **FastAPI 0.111**                 | Async REST API with auto-generated docs |
| Runtime       | **Uvicorn**                       | ASGI server                          |
| AI            | **PyTorch 2.3**                   | Neural networks (ESRGAN, DnCNN)      |
| Image Proc    | **OpenCV 4.9** + **Pillow**       | Preprocessing, CLAHE, NLM denoising  |
| Database      | **PostgreSQL 16** + asyncpg       | Persistent image records             |
| ORM           | **SQLAlchemy 2.0** (async)        | Database models + queries            |
| Migrations    | **Alembic**                       | Schema versioning                    |
| Config        | **Pydantic Settings**             | Type-safe env vars                   |
| Frontend      | **Vanilla HTML/CSS/JS**           | Zero-dependency, fast-loading UI     |
| Reverse Proxy | **Nginx 1.25**                    | Static files + API proxy             |
| Containers    | **Docker Compose**                | One-command stack startup            |

---

## Database Schema

```sql
CREATE TABLE image_records (
    id                UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    original_filename VARCHAR(255) NOT NULL,
    upload_path       VARCHAR(512) NOT NULL,
    processed_path    VARCHAR(512),           -- NULL until processing is done
    file_size_bytes   INTEGER      NOT NULL,
    mime_type         VARCHAR(50)  NOT NULL,
    enhancements      VARCHAR(200),           -- CSV: "denoise,super_resolution,color_enhance"
    status            VARCHAR(20)  NOT NULL DEFAULT 'pending',
                                              -- pending | processing | done | failed
    error_message     TEXT,                   -- populated on failure
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    processed_at      TIMESTAMPTZ             -- populated on success
);
CREATE INDEX ON image_records (id);
CREATE INDEX ON image_records (status);
CREATE INDEX ON image_records (created_at DESC);
```

---

## API Reference

### `POST /api/v1/images/upload`
Upload an image for enhancement.

**Request:** `multipart/form-data`
- `file` — image file (JPG, PNG, WebP; max 10 MB)

**Response 201:**
```json
{
  "id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "original_filename": "photo.jpg",
  "file_size_bytes": 2048000,
  "mime_type": "image/jpeg",
  "upload_path": "uploads/abc123-orig.jpg",
  "status": "pending",
  "created_at": "2025-01-15T12:00:00Z"
}
```

---

### `POST /api/v1/images/{id}/process`
Trigger the AI enhancement pipeline.

**Request body:**
```json
{
  "enhancements": {
    "denoise": true,
    "super_resolution": true,
    "color_enhance": true
  }
}
```

**Response 200:**
```json
{
  "id": "3fa85f64-...",
  "status": "processing",
  "message": "Enhancement pipeline started. Poll GET /images/{id} for status."
}
```

---

### `GET /api/v1/images/{id}`
Poll this endpoint to check enhancement status.

**Response 200:**
```json
{
  "id": "3fa85f64-...",
  "status": "done",
  "upload_path": "uploads/abc123-orig.jpg",
  "processed_path": "processed/abc123-enhanced.png",
  "enhancements": "denoise,super_resolution,color_enhance",
  "created_at": "2025-01-15T12:00:00Z",
  "processed_at": "2025-01-15T12:00:08Z"
}
```

---

### `GET /api/v1/images/{id}/metrics`
Quality comparison metrics (after processing is done).

**Response 200:**
```json
{
  "image_id": "3fa85f64-...",
  "metrics": {
    "original_sharpness": 42.3,
    "enhanced_sharpness": 187.6,
    "original_brightness": 112.4,
    "enhanced_brightness": 128.1,
    "psnr_db": 28.4
  }
}
```

---

### `GET /api/v1/images/`
List all records. Query params: `offset`, `limit` (max 100).

### `DELETE /api/v1/images/{id}`
Delete record + files from disk. Returns 204.

**Interactive API docs:** http://localhost:8000/docs (Swagger UI)

---

## Quick Start (Local)

### Prerequisites
- Python 3.11+
- PostgreSQL 14+
- Node.js (optional — only needed if you want a dev server for the frontend)

### 1. Clone the repo

```bash
git clone <repo-url>
cd image-enhancer
```

### 2. Set up the database

```bash
# Create the database
psql -U postgres -c "CREATE DATABASE image_enhancer;"
```

### 3. Configure the backend

```bash
cd backend

# Copy example env and edit it
cp .env.example .env
# Edit DATABASE_URL, SECRET_KEY, etc.
nano .env
```

### 4. Install Python dependencies

```bash
# Create a virtual environment (recommended)
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# Install all packages
pip install -r requirements.txt
```

> **GPU support (optional):** If you have an NVIDIA GPU with CUDA 12.1, replace the torch lines in requirements.txt with the GPU versions before installing.

### 5. Run database migrations

```bash
# From backend/ directory
alembic upgrade head
```

### 6. Start the backend

```bash
# From backend/ directory (with venv active)
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

You should see:
```
✅ Database tables created
✅ Upload/processed directories ready
INFO:     Uvicorn running on http://0.0.0.0:8000
```

### 7. Open the frontend

Option A — Open directly in browser:
```bash
open frontend/index.html
# or: double-click the file in Finder/Explorer
```

Option B — Serve with Python's built-in server:
```bash
cd frontend
python -m http.server 5500
# Visit: http://localhost:5500
```

Option C — VS Code Live Server extension (auto-reloads on file save).

### 8. Test the API manually

```bash
# Upload an image
curl -X POST http://localhost:8000/api/v1/images/upload \
     -F "file=@/path/to/your/photo.jpg"

# Start processing (replace UUID with one from upload response)
curl -X POST http://localhost:8000/api/v1/images/YOUR-UUID-HERE/process \
     -H "Content-Type: application/json" \
     -d '{"enhancements":{"denoise":true,"super_resolution":true,"color_enhance":true}}'

# Poll status
curl http://localhost:8000/api/v1/images/YOUR-UUID-HERE

# Get metrics (once status = done)
curl http://localhost:8000/api/v1/images/YOUR-UUID-HERE/metrics
```

---

## Docker Setup

The fastest way to run the complete stack.

### 1. Create a `.env` file in the project root

```bash
cp backend/.env.example .env
# Edit SECRET_KEY and other values
```

### 2. Build and start all services

```bash
docker compose up --build
```

This starts:
- **PostgreSQL** on port 5432
- **FastAPI backend** on port 8000
- **Nginx + frontend** on port 80

### 3. Visit the app

- **Web UI:** http://localhost
- **API docs:** http://localhost:8000/docs
- **Direct API:** http://localhost:8000/api/v1/

### Useful Docker commands

```bash
# Run in background
docker compose up -d

# View logs
docker compose logs -f backend

# Stop everything
docker compose down

# Stop and remove database volume (clean slate)
docker compose down -v

# Rebuild after code changes
docker compose up --build backend
```

---

## AI Pipeline Explained

### 1. Noise Reduction (`ai_models/denoiser.py`)

**Primary:** DnCNN-inspired residual network
- Architecture: Conv→ReLU + 6× Conv→BN→ReLU blocks + Conv
- Residual learning: `output = input - predicted_noise`
- Learns to estimate and subtract noise

**Fallback:** OpenCV `fastNlMeansDenoisingColored`
- Non-local means: averages similar patches across the image
- Fast, no GPU required, effective on JPEG and sensor noise

---

### 2. Super-Resolution (`ai_models/super_resolution.py`)

**Primary:** ESRGAN-Lite (Residual-in-Residual Dense Blocks)
- RRDB architecture: 3 dense blocks per RRDB, 6 RRDBs total
- Upsampling: Nearest-neighbour + conv (avoids checkerboard artefacts)
- To use pretrained weights: download [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN/releases) and set path in `.env`

**Fallback:** Bicubic interpolation + unsharp masking
- `cv2.resize(interpolation=INTER_CUBIC)` → `addWeighted` sharpening
- Produces clean, sharp results even without a GPU

---

### 3. Colour Enhancement (`ai_models/color_enhancer.py`)

Four-stage pipeline (pure OpenCV, no GPU):

1. **Grayworld white balance** — corrects colour casts by normalising per-channel means
2. **CLAHE** — Contrast Limited Adaptive Histogram Equalization in LAB space (L channel only, preserves hue)
3. **Saturation boost** — gentle 15% saturation increase in HSV space
4. **Adaptive gamma** — auto-computed from mean brightness, corrects under/over-exposed images

---

### Using Pretrained ESRGAN Weights (recommended for production)

```bash
# Download Real-ESRGAN 4× model
wget https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth \
     -P backend/ai_models/weights/

# Set in .env:
SR_SCALE=4
# SR_MODEL_PATH will need adding to config.py — see comments in super_resolution.py
```

---

## Environment Variables

| Variable              | Default                                     | Description                                  |
|-----------------------|---------------------------------------------|----------------------------------------------|
| `DATABASE_URL`        | `postgresql+asyncpg://postgres:...`         | Async PostgreSQL connection string            |
| `SECRET_KEY`          | `change-me-...`                             | JWT signing key — change in production!      |
| `DEBUG`               | `false`                                     | Enables SQL logging and hot-reload           |
| `UPLOAD_DIR`          | `uploads`                                   | Directory for original images                |
| `PROCESSED_DIR`       | `processed`                                 | Directory for enhanced images                |
| `MAX_FILE_SIZE_MB`    | `10`                                        | Maximum upload size                          |
| `SR_SCALE`            | `2`                                         | Super-resolution scale factor (2 or 4)       |
| `DENOISE_STRENGTH`    | `10`                                        | NLM denoising strength (5=light, 20=heavy)   |
| `CLAHE_CLIP_LIMIT`    | `2.0`                                       | CLAHE clip limit (1–4)                       |
| `USE_GPU`             | `true`                                      | Use CUDA if available                        |
| `ALLOWED_ORIGINS`     | `["*"]`                                     | CORS allowed origins (JSON array string)     |

---

## Extending the Project

### Add a new AI enhancement

1. Create `backend/ai_models/my_enhancement.py` with a class following the same pattern
2. Register a singleton in `backend/ai_models/__init__.py`
3. Add a boolean field in `app/models/schemas.py` → `EnhancementOptions`
4. Call your model in `app/services/ai_service.py` → `process_image()`
5. Add a new checkbox in `frontend/index.html`

### Add user authentication

The JWT infrastructure is already installed (`python-jose`, `passlib`). Add:
1. A `users` table (email + hashed_password)
2. `POST /auth/register` and `POST /auth/token` endpoints
3. `Depends(get_current_user)` on protected routes
4. Login form in the frontend

### Add async background queue (Celery/Redis)

For production scale, replace `BackgroundTasks` with Celery:
```bash
pip install celery redis
```
Replace `_run_processing` with a Celery task — no other code changes needed.

---

## License

MIT — free to use, modify, and distribute.
