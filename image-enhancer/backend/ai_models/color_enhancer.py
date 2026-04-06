"""
Color Enhancement Module
========================
Applies a multi-stage color correction pipeline:

  1. White balance correction   — Grayworld assumption
  2. CLAHE                      — Contrast Limited Adaptive Histogram Equalization
                                  (applied per-channel in LAB colour space)
  3. Saturation boost           — Gentle HSV saturation increase
  4. Gamma correction           — Auto-computed adaptive gamma

All operations are OpenCV-based (no GPU required), making this module
fast and dependency-light.
"""

import logging
import numpy as np
import cv2

logger = logging.getLogger(__name__)


class ColorEnhancer:
    """
    Multi-stage colour enhancement pipeline.
    """

    def __init__(self, clip_limit: float = 2.0, tile_grid_size: tuple = (8, 8)):
        """
        Parameters
        ----------
        clip_limit     : float  CLAHE clip limit (1–4 typical; higher = more contrast)
        tile_grid_size : tuple  CLAHE tile grid size
        """
        self.clip_limit = clip_limit
        self.tile_grid_size = tile_grid_size

    def enhance(self, image_bgr: np.ndarray) -> np.ndarray:
        """
        Full colour enhancement pipeline.

        Parameters
        ----------
        image_bgr : np.ndarray  shape (H, W, 3) dtype uint8 BGR

        Returns
        -------
        np.ndarray  colour-enhanced BGR uint8 image
        """
        result = image_bgr.copy()
        result = self._white_balance(result)
        result = self._clahe_lab(result)
        result = self._boost_saturation(result, factor=1.15)
        result = self._adaptive_gamma(result)
        logger.debug("Applied full colour enhancement pipeline")
        return result

    # ── Pipeline stages ───────────────────────────────────────────────────────

    def _white_balance(self, image_bgr: np.ndarray) -> np.ndarray:
        """
        Grayworld white balance: scale each channel so its mean equals
        the overall mean luminance.  Corrects colour casts quickly.
        """
        result = image_bgr.astype(np.float32)
        # Per-channel mean
        b_mean, g_mean, r_mean = (
            np.mean(result[:, :, 0]),
            np.mean(result[:, :, 1]),
            np.mean(result[:, :, 2]),
        )
        gray_mean = (b_mean + g_mean + r_mean) / 3.0
        if gray_mean == 0:
            return image_bgr

        result[:, :, 0] = np.clip(result[:, :, 0] * (gray_mean / b_mean), 0, 255)
        result[:, :, 1] = np.clip(result[:, :, 1] * (gray_mean / g_mean), 0, 255)
        result[:, :, 2] = np.clip(result[:, :, 2] * (gray_mean / r_mean), 0, 255)
        logger.debug("Applied grayworld white balance")
        return result.astype(np.uint8)

    def _clahe_lab(self, image_bgr: np.ndarray) -> np.ndarray:
        """
        Apply CLAHE in LAB colour space.
        Working in LAB means we only enhance lightness (L channel) —
        avoiding the colour distortions that occur when CLAHE is applied
        directly to BGR channels.
        """
        lab = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2LAB)
        l_ch, a_ch, b_ch = cv2.split(lab)

        clahe = cv2.createCLAHE(
            clipLimit=self.clip_limit,
            tileGridSize=self.tile_grid_size,
        )
        l_ch = clahe.apply(l_ch)
        lab_enhanced = cv2.merge([l_ch, a_ch, b_ch])
        result = cv2.cvtColor(lab_enhanced, cv2.COLOR_LAB2BGR)
        logger.debug(f"Applied CLAHE (clip={self.clip_limit}, grid={self.tile_grid_size})")
        return result

    def _boost_saturation(self, image_bgr: np.ndarray, factor: float = 1.2) -> np.ndarray:
        """
        Gently increase colour saturation in HSV space.
        factor=1.0 → no change; factor=1.2 → 20% boost (subtle & natural-looking)
        """
        hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
        hsv[:, :, 1] = np.clip(hsv[:, :, 1] * factor, 0, 255)
        result = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
        logger.debug(f"Saturation boosted by ×{factor}")
        return result

    def _adaptive_gamma(self, image_bgr: np.ndarray) -> np.ndarray:
        """
        Auto-gamma correction: compute gamma from image mean brightness.
        Dark images get gamma < 1 (brightened); bright images get gamma > 1 (slight darkening).
        Formula: γ = log(128/mean) / log(1)  (simplified look-up table approach)
        """
        gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
        mean_brightness = np.mean(gray)
        if mean_brightness == 0:
            return image_bgr

        # Target mid-point brightness: 128
        gamma = np.log(128.0 / mean_brightness + 1e-6) / np.log(2)
        # Clamp gamma to a safe range to prevent over-correction
        gamma = float(np.clip(gamma, 0.6, 1.8))

        # Build LUT (look-up table) for fast pixel-wise gamma correction
        lut = np.array(
            [np.clip(((i / 255.0) ** gamma) * 255, 0, 255) for i in range(256)],
            dtype=np.uint8,
        )
        result = cv2.LUT(image_bgr, lut)
        logger.debug(f"Applied adaptive gamma correction γ={gamma:.3f}")
        return result
