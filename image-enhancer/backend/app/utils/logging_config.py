"""
Logging configuration for the AI Image Enhancer backend.
Provides structured JSON logging in production and colourised human-readable
output in development (DEBUG=true).

Usage in any module:
    import logging
    logger = logging.getLogger(__name__)
    logger.info("Image processed", extra={"image_id": str(record.id)})
"""

import logging
import logging.config
import json
import sys
from datetime import datetime, timezone
from app.config import settings


class JSONFormatter(logging.Formatter):
    """
    Emit log records as single-line JSON — ideal for log aggregators
    (Datadog, Loki, CloudWatch, etc.).
    """

    def format(self, record: logging.LogRecord) -> str:
        log = {
            "ts":      datetime.now(timezone.utc).isoformat(),
            "level":   record.levelname,
            "logger":  record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            log["exception"] = self.formatException(record.exc_info)
        # Include any `extra` fields passed by the caller
        for key, val in record.__dict__.items():
            if key not in logging.LogRecord.__dict__ and not key.startswith("_"):
                log[key] = val
        return json.dumps(log, default=str)


class ColourFormatter(logging.Formatter):
    """Colourised human-readable formatter for local development."""

    COLOURS = {
        "DEBUG":    "\033[36m",   # cyan
        "INFO":     "\033[32m",   # green
        "WARNING":  "\033[33m",   # yellow
        "ERROR":    "\033[31m",   # red
        "CRITICAL": "\033[35m",   # magenta
    }
    RESET = "\033[0m"

    def format(self, record: logging.LogRecord) -> str:
        colour = self.COLOURS.get(record.levelname, "")
        prefix = f"{colour}{record.levelname:8s}{self.RESET}"
        ts = datetime.now().strftime("%H:%M:%S")
        return f"{ts} {prefix} [{record.name}] {record.getMessage()}"


def setup_logging() -> None:
    """
    Configure logging for the application.
    - DEBUG=true  → colourised output to stdout (development)
    - DEBUG=false → JSON output to stdout (production)
    """
    handler = logging.StreamHandler(sys.stdout)

    if settings.DEBUG:
        handler.setFormatter(ColourFormatter())
        level = logging.DEBUG
    else:
        handler.setFormatter(JSONFormatter())
        level = logging.INFO

    # Root logger
    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()
    root.addHandler(handler)

    # Quiet noisy libraries
    logging.getLogger("sqlalchemy.engine").setLevel(
        logging.DEBUG if settings.DEBUG else logging.WARNING
    )
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    logging.getLogger(__name__).info(
        f"Logging configured — level={'DEBUG' if settings.DEBUG else 'INFO'}, "
        f"format={'colour' if settings.DEBUG else 'JSON'}"
    )
