# ─────────────────────────────────────────────────────────────────────────────
# PixelForge Makefile — developer convenience commands
# Usage: make <target>
# ─────────────────────────────────────────────────────────────────────────────

.PHONY: help setup dev docker test migrate clean lint

# Default target: show help
help:
	@echo ""
	@echo "  ⬡  PixelForge — AI Image Enhancer"
	@echo ""
	@echo "  make setup     Install Python dependencies + create .env"
	@echo "  make dev       Start the backend in hot-reload mode"
	@echo "  make frontend  Serve the frontend on port 5500"
	@echo "  make docker    Build and start the full Docker stack"
	@echo "  make test      Run the test suite"
	@echo "  make migrate   Run Alembic migrations"
	@echo "  make lint      Run flake8 + black check"
	@echo "  make clean     Remove __pycache__, .pyc, uploads, processed"
	@echo ""

# ── Setup ─────────────────────────────────────────────────────────────────────
setup:
	@echo "→ Creating virtual environment…"
	cd backend && python -m venv .venv
	@echo "→ Installing dependencies…"
	cd backend && .venv/bin/pip install -r requirements.txt
	@echo "→ Installing dev dependencies…"
	cd backend && .venv/bin/pip install pytest pytest-asyncio pytest-cov httpx flake8 black
	@if [ ! -f backend/.env ]; then \
		cp backend/.env.example backend/.env; \
		echo "→ Created backend/.env — edit it before running"; \
	fi
	@echo "✅ Setup complete!"

# ── Development servers ───────────────────────────────────────────────────────
dev:
	@echo "→ Starting FastAPI backend (hot-reload)…"
	cd backend && .venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

frontend:
	@echo "→ Serving frontend on http://localhost:5500"
	cd frontend && python -m http.server 5500

# ── Docker ────────────────────────────────────────────────────────────────────
docker:
	@echo "→ Building and starting Docker stack…"
	docker compose up --build

docker-down:
	docker compose down

docker-clean:
	docker compose down -v

# ── Database migrations ───────────────────────────────────────────────────────
migrate:
	@echo "→ Running Alembic migrations…"
	cd backend && .venv/bin/alembic upgrade head

migrate-new:
	@read -p "Migration name: " name; \
	cd backend && .venv/bin/alembic revision --autogenerate -m "$$name"

migrate-down:
	cd backend && .venv/bin/alembic downgrade -1

# ── Tests ─────────────────────────────────────────────────────────────────────
test:
	@echo "→ Running test suite…"
	cd backend && .venv/bin/pytest tests/ -v

test-cov:
	@echo "→ Running tests with coverage…"
	cd backend && .venv/bin/pytest tests/ -v --cov=app --cov-report=term-missing

# ── Code quality ──────────────────────────────────────────────────────────────
lint:
	@echo "→ Running flake8…"
	cd backend && .venv/bin/flake8 app/ ai_models/ --max-line-length=100 --ignore=E501,W503
	@echo "→ Checking black formatting…"
	cd backend && .venv/bin/black app/ ai_models/ --check --diff

format:
	cd backend && .venv/bin/black app/ ai_models/

# ── Cleanup ───────────────────────────────────────────────────────────────────
clean:
	@echo "→ Cleaning…"
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
	find . -name ".coverage" -delete 2>/dev/null || true
	rm -rf backend/htmlcov backend/.pytest_cache
	@echo "✅ Clean!"

clean-images:
	@echo "⚠  Removing all uploaded and processed images…"
	@read -p "Are you sure? (y/N): " confirm; \
	[ "$$confirm" = "y" ] && rm -rf backend/uploads/* backend/processed/* || echo "Cancelled"
