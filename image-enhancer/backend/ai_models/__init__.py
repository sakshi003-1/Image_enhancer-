"""
AI Models package — lazy-loaded singleton instances.
Import these throughout the app to avoid reinitialising models on every request.
"""

from ai_models.denoiser import Denoiser
from ai_models.super_resolution import SuperResolution
from ai_models.color_enhancer import ColorEnhancer
from app.config import settings

# ── Singleton model instances (initialised once at module import) ─────────────
_denoiser: Denoiser | None = None
_super_res: SuperResolution | None = None
_color_enhancer: ColorEnhancer | None = None


def get_denoiser() -> Denoiser:
    global _denoiser
    if _denoiser is None:
        _denoiser = Denoiser(use_gpu=settings.USE_GPU)
    return _denoiser


def get_super_resolution() -> SuperResolution:
    global _super_res
    if _super_res is None:
        _super_res = SuperResolution(scale=settings.SR_SCALE, use_gpu=settings.USE_GPU)
    return _super_res


def get_color_enhancer() -> ColorEnhancer:
    global _color_enhancer
    if _color_enhancer is None:
        _color_enhancer = ColorEnhancer(clip_limit=settings.CLAHE_CLIP_LIMIT)
    return _color_enhancer


__all__ = [
    "Denoiser", "SuperResolution", "ColorEnhancer",
    "get_denoiser", "get_super_resolution", "get_color_enhancer",
]
