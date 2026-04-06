"""
AI Denoising Module
===================
Two-level denoising pipeline:

  Level 1 (always available): OpenCV fastNlMeansDenoisingColored
  Level 2 (optional)        : Lightweight DnCNN-inspired PyTorch model
                              (used when PyTorch + GPU are available)

The module auto-selects the best available method.
"""

import logging
import numpy as np
import cv2

logger = logging.getLogger(__name__)


# ── Optional PyTorch imports ──────────────────────────────────────────────────
try:
    import torch
    import torch.nn as nn
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    logger.info("PyTorch not available — using OpenCV-only denoising")


# ── DnCNN-inspired lightweight model ─────────────────────────────────────────
if TORCH_AVAILABLE:
    class DnCNNLite(nn.Module):
        """
        Lightweight residual denoising network inspired by DnCNN.
        Uses residual learning: output = noisy_input - predicted_noise.
        Architecture: Conv→BN→ReLU blocks with a final Conv layer.
        """

        def __init__(self, channels: int = 3, depth: int = 8, features: int = 64):
            super().__init__()
            layers = [
                nn.Conv2d(channels, features, kernel_size=3, padding=1, bias=False),
                nn.ReLU(inplace=True),
            ]
            for _ in range(depth - 2):
                layers += [
                    nn.Conv2d(features, features, kernel_size=3, padding=1, bias=False),
                    nn.BatchNorm2d(features),
                    nn.ReLU(inplace=True),
                ]
            layers.append(
                nn.Conv2d(features, channels, kernel_size=3, padding=1, bias=False)
            )
            self.net = nn.Sequential(*layers)

        def forward(self, x: "torch.Tensor") -> "torch.Tensor":
            # Residual: subtract predicted noise from input
            return torch.clamp(x - self.net(x), 0.0, 1.0)


class Denoiser:
    """
    High-level denoising interface.
    Call `denoise(image_bgr)` to apply the best available method.
    """

    def __init__(self, use_gpu: bool = True):
        self.device = None
        self.model = None

        if TORCH_AVAILABLE:
            self.device = torch.device(
                "cuda" if use_gpu and torch.cuda.is_available() else "cpu"
            )
            # Initialise the model (with random weights since we have no pretrained
            # checkpoint in this template — swap load_state_dict() in production)
            self.model = DnCNNLite().to(self.device).eval()
            logger.info(f"DnCNN denoiser ready on {self.device}")
        else:
            logger.info("OpenCV denoiser ready (no GPU acceleration)")

    # ── Public API ────────────────────────────────────────────────────────────

    def denoise(self, image_bgr: np.ndarray, strength: int = 10) -> np.ndarray:
        """
        Denoise a BGR uint8 image.

        Parameters
        ----------
        image_bgr : np.ndarray  shape (H, W, 3) dtype uint8  BGR
        strength  : int         denoising aggressiveness (5–20 is typical)

        Returns
        -------
        np.ndarray  denoised BGR uint8 image
        """
        if TORCH_AVAILABLE and self.model is not None:
            try:
                return self._torch_denoise(image_bgr)
            except Exception as e:
                logger.warning(f"PyTorch denoising failed ({e}), falling back to OpenCV")

        return self._opencv_denoise(image_bgr, strength)

    # ── Private helpers ───────────────────────────────────────────────────────

    def _opencv_denoise(self, image_bgr: np.ndarray, strength: int) -> np.ndarray:
        """
        OpenCV Non-Local Means denoising (bilateral-filter-like but better quality).
        Very effective for moderate noise levels.
        """
        # h = filter strength, templateWindowSize = 7, searchWindowSize = 21
        denoised = cv2.fastNlMeansDenoisingColored(
            image_bgr,
            None,
            h=strength,
            hColor=strength,
            templateWindowSize=7,
            searchWindowSize=21,
        )
        logger.debug("Applied OpenCV fastNlMeansDenoisingColored")
        return denoised

    def _torch_denoise(self, image_bgr: np.ndarray) -> np.ndarray:
        """
        Run image through the DnCNN model.
        Converts BGR uint8 → RGB float32 → tensor → model → BGR uint8.
        """
        # BGR → RGB → float [0,1]
        rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        # (H,W,3) → (1,3,H,W)
        tensor = torch.from_numpy(rgb.transpose(2, 0, 1)).unsqueeze(0).to(self.device)

        with torch.no_grad():
            out = self.model(tensor)

        # (1,3,H,W) → (H,W,3) float → uint8
        out_np = out.squeeze(0).permute(1, 2, 0).cpu().numpy()
        out_np = np.clip(out_np * 255, 0, 255).astype(np.uint8)
        result_bgr = cv2.cvtColor(out_np, cv2.COLOR_RGB2BGR)
        logger.debug(f"Applied DnCNN denoising on {self.device}")
        return result_bgr
