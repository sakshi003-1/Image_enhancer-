"""
Super-Resolution Module
========================
Upscales images using a residual dense network (RRDB) architecture —
the same backbone used in ESRGAN/Real-ESRGAN.

Two operational modes:
  Mode A (PyTorch available): RRDB network (random weights by default;
          swap in pretrained ESRGAN weights for production quality)
  Mode B (fallback):          High-quality bicubic + unsharp-mask sharpening

To use pretrained ESRGAN weights:
  1. Download: https://github.com/xinntao/Real-ESRGAN/releases
  2. Place model file at: ai_models/weights/RealESRGAN_x4plus.pth
  3. Set SR_MODEL_PATH in .env
"""

import logging
import numpy as np
import cv2

logger = logging.getLogger(__name__)

try:
    import torch
    import torch.nn as nn
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    logger.info("PyTorch not available — using bicubic super-resolution fallback")


# ── RRDB Block (core ESRGAN building block) ───────────────────────────────────
if TORCH_AVAILABLE:
    class DenseBlock(nn.Module):
        """5-layer dense block with residual scaling."""

        def __init__(self, features: int = 64, growth: int = 32):
            super().__init__()
            self.convs = nn.ModuleList([
                nn.Conv2d(features + i * growth, growth, 3, 1, 1)
                for i in range(5)
            ])
            self.lrelu = nn.LeakyReLU(0.2, inplace=True)
            self.scale = 0.2  # residual scaling factor

        def forward(self, x):
            inputs = [x]
            for conv in self.convs:
                out = self.lrelu(conv(torch.cat(inputs, dim=1)))
                inputs.append(out)
            return x + inputs[-1] * self.scale


    class RRDB(nn.Module):
        """Residual in Residual Dense Block — ESRGAN backbone unit."""

        def __init__(self, features: int = 64, growth: int = 32):
            super().__init__()
            self.rdb1 = DenseBlock(features, growth)
            self.rdb2 = DenseBlock(features, growth)
            self.rdb3 = DenseBlock(features, growth)
            self.scale = 0.2

        def forward(self, x):
            out = self.rdb3(self.rdb2(self.rdb1(x)))
            return x + out * self.scale


    class ESRGANLite(nn.Module):
        """
        Lightweight RRDB-based super-resolution network (ESRGAN-Lite).
        Supports 2× and 4× upscaling via pixel-shuffle (sub-pixel convolution).

        For production: load pretrained weights from Real-ESRGAN.
        """

        def __init__(self, scale: int = 2, num_rrdb: int = 6, features: int = 64):
            super().__init__()
            self.scale = scale

            # Feature extraction
            self.head = nn.Conv2d(3, features, 3, 1, 1)

            # RRDB trunk
            trunk = [RRDB(features) for _ in range(num_rrdb)]
            trunk.append(nn.Conv2d(features, features, 3, 1, 1))
            self.trunk = nn.Sequential(*trunk)

            # Upsampling via nearest-neighbour + conv (avoids checkerboard)
            self.upsample = self._build_upsample(features, scale)

            # Output
            self.tail = nn.Sequential(
                nn.Conv2d(features, features, 3, 1, 1),
                nn.LeakyReLU(0.2, inplace=True),
                nn.Conv2d(features, 3, 3, 1, 1),
            )

        @staticmethod
        def _build_upsample(features: int, scale: int) -> nn.Sequential:
            layers = []
            times = 2 if scale == 4 else 1  # 2× applied twice = 4×
            for _ in range(times):
                layers += [
                    nn.Upsample(scale_factor=2, mode="nearest"),
                    nn.Conv2d(features, features, 3, 1, 1),
                    nn.LeakyReLU(0.2, inplace=True),
                ]
            return nn.Sequential(*layers)

        def forward(self, x):
            feat = self.head(x)
            trunk_out = self.trunk(feat)
            feat = feat + trunk_out          # global residual
            feat = self.upsample(feat)
            return torch.clamp(self.tail(feat), 0.0, 1.0)


class SuperResolution:
    """
    High-level super-resolution interface.
    """

    def __init__(self, scale: int = 2, use_gpu: bool = True, model_path: str = None):
        self.scale = scale
        self.device = None
        self.model = None

        if TORCH_AVAILABLE:
            self.device = torch.device(
                "cuda" if use_gpu and torch.cuda.is_available() else "cpu"
            )
            self.model = ESRGANLite(scale=scale).to(self.device).eval()

            # Load pretrained weights if available
            if model_path:
                try:
                    state = torch.load(model_path, map_location=self.device)
                    self.model.load_state_dict(state, strict=False)
                    logger.info(f"Loaded SR weights from {model_path}")
                except Exception as e:
                    logger.warning(f"Could not load SR weights: {e} — using random init")
            else:
                logger.info("No SR weights provided — using untrained model (bicubic quality)")

            logger.info(f"ESRGANLite ({scale}×) ready on {self.device}")
        else:
            logger.info(f"Using bicubic {scale}× super-resolution fallback")

    def upscale(self, image_bgr: np.ndarray) -> np.ndarray:
        """
        Upscale a BGR uint8 image by self.scale.

        Parameters
        ----------
        image_bgr : np.ndarray  shape (H, W, 3) dtype uint8

        Returns
        -------
        np.ndarray  upscaled BGR uint8 image  shape (H*scale, W*scale, 3)
        """
        if TORCH_AVAILABLE and self.model is not None:
            try:
                return self._torch_upscale(image_bgr)
            except Exception as e:
                logger.warning(f"PyTorch SR failed ({e}), falling back to bicubic")

        return self._bicubic_upscale(image_bgr)

    # ── Private helpers ───────────────────────────────────────────────────────

    def _torch_upscale(self, image_bgr: np.ndarray) -> np.ndarray:
        rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        tensor = torch.from_numpy(rgb.transpose(2, 0, 1)).unsqueeze(0).to(self.device)

        with torch.no_grad():
            out = self.model(tensor)

        out_np = out.squeeze(0).permute(1, 2, 0).cpu().numpy()
        out_np = np.clip(out_np * 255, 0, 255).astype(np.uint8)
        result_bgr = cv2.cvtColor(out_np, cv2.COLOR_RGB2BGR)
        logger.debug(f"Applied ESRGAN {self.scale}× upscaling")
        return result_bgr

    def _bicubic_upscale(self, image_bgr: np.ndarray) -> np.ndarray:
        """
        High-quality bicubic upscaling + unsharp masking for perceptual sharpness.
        Good enough for real-world use when no pretrained ESRGAN weights are available.
        """
        h, w = image_bgr.shape[:2]
        upscaled = cv2.resize(
            image_bgr,
            (w * self.scale, h * self.scale),
            interpolation=cv2.INTER_CUBIC,
        )
        # Unsharp mask: sharpen after upscaling
        blurred = cv2.GaussianBlur(upscaled, (0, 0), 3)
        sharpened = cv2.addWeighted(upscaled, 1.5, blurred, -0.5, 0)
        logger.debug(f"Applied bicubic {self.scale}× + unsharp mask")
        return sharpened
