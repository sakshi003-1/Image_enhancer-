"""
AI Processing Service
======================
Orchestrates the full image enhancement pipeline:
  upload path → denoise → super-resolution → colour enhance → save output

This is the layer between FastAPI routes and the raw AI model classes.
"""

import logging
import os
from datetime import datetime, timezone

import cv2
import numpy as np

from app.config import settings
from app.utils.file_utils import generate_processed_filename
from ai_models import get_denoiser, get_super_resolution, get_color_enhancer

logger = logging.getLogger(__name__)


class AIProcessingService:
    """
    Stateless service for running enhancement pipelines on images.
    """

    async def process_image(
        self,
        upload_path: str,
        apply_denoise: bool = True,
        apply_sr: bool = True,
        apply_color: bool = True,
    ) -> str:
        """
        Load image → apply selected enhancements → save to processed dir.

        Parameters
        ----------
        upload_path    : str   path to the original uploaded image
        apply_denoise  : bool  run noise reduction
        apply_sr       : bool  run super-resolution upscaling
        apply_color    : bool  run colour enhancement

        Returns
        -------
        str   path to the saved processed image

        Raises
        ------
        ValueError  if the image can't be loaded
        RuntimeError if any processing step fails
        """
        # ── 1. Load ───────────────────────────────────────────────────────────
        logger.info(f"Loading image: {upload_path}")
        image = cv2.imread(upload_path)
        if image is None:
            raise ValueError(f"Could not read image from path: {upload_path}")

        original_shape = image.shape
        logger.info(f"Image loaded: {original_shape[1]}×{original_shape[0]} px")

        # ── 2. Denoise ────────────────────────────────────────────────────────
        if apply_denoise:
            logger.info("Applying denoising…")
            denoiser = get_denoiser()
            image = denoiser.denoise(image, strength=settings.DENOISE_STRENGTH)
            logger.info("Denoising complete")

        # ── 3. Super-Resolution ───────────────────────────────────────────────
        if apply_sr:
            logger.info(f"Applying {settings.SR_SCALE}× super-resolution…")
            sr = get_super_resolution()
            image = sr.upscale(image)
            logger.info(f"Super-resolution complete → {image.shape[1]}×{image.shape[0]} px")

        # ── 4. Colour Enhancement ─────────────────────────────────────────────
        if apply_color:
            logger.info("Applying colour enhancement…")
            enhancer = get_color_enhancer()
            image = enhancer.enhance(image)
            logger.info("Colour enhancement complete")

        # ── 5. Save processed image ───────────────────────────────────────────
        upload_basename = os.path.basename(upload_path)
        processed_filename = generate_processed_filename(upload_basename)
        processed_path = os.path.join(settings.PROCESSED_DIR, processed_filename)

        # Save as PNG to preserve quality (lossless)
        success = cv2.imwrite(processed_path, image)
        if not success:
            raise RuntimeError(f"Failed to save processed image to {processed_path}")

        logger.info(f"Processed image saved: {processed_path}")
        return processed_path

    def compute_quality_metrics(
        self, original_path: str, processed_path: str
    ) -> dict:
        """
        Compute simple quality metrics for the before/after comparison.
        Returns a dict with PSNR and sharpness estimates.
        """
        orig = cv2.imread(original_path)
        proc = cv2.imread(processed_path)

        metrics = {}

        if orig is None or proc is None:
            return metrics

        # ── Sharpness (Laplacian variance — higher = sharper) ─────────────────
        def laplacian_sharpness(img):
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            return float(cv2.Laplacian(gray, cv2.CV_64F).var())

        metrics["original_sharpness"] = round(laplacian_sharpness(orig), 2)
        metrics["enhanced_sharpness"] = round(laplacian_sharpness(proc), 2)

        # ── Mean brightness ───────────────────────────────────────────────────
        metrics["original_brightness"] = round(float(np.mean(cv2.cvtColor(orig, cv2.COLOR_BGR2GRAY))), 2)
        metrics["enhanced_brightness"] = round(float(np.mean(cv2.cvtColor(proc, cv2.COLOR_BGR2GRAY))), 2)

        # ── PSNR (only meaningful at same resolution) ─────────────────────────
        if orig.shape == proc.shape:
            mse = float(np.mean((orig.astype(np.float32) - proc.astype(np.float32)) ** 2))
            if mse > 0:
                metrics["psnr_db"] = round(20 * np.log10(255.0 / np.sqrt(mse)), 2)
            else:
                metrics["psnr_db"] = None

        return metrics


# ── Singleton ──────────────────────────────────────────────────────────────────
_ai_service: AIProcessingService | None = None


def get_ai_service() -> AIProcessingService:
    global _ai_service
    if _ai_service is None:
        _ai_service = AIProcessingService()
    return _ai_service
