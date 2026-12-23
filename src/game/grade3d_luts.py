"""Procedural 16x16x16 3D color-grading LUT presets for PostPipeline (Phase 5).

Each preset returns a cached ``(16, 16, 16, 3)`` uint8 array indexed by ``[b, g, r]``
so ``PostPipeline._lut3d_tex`` uploads it directly as a ``256x16`` RGB strip texture
for real cross-channel split-tone noir grading.
"""
from __future__ import annotations

import numpy as np

_CACHE: dict[str, np.ndarray] = {}


def _base_cube() -> np.ndarray:
    g = np.linspace(0.0, 1.0, 16, dtype=np.float32)
    # shape (16, 16, 16, 3) indexed [b, g, r] -> (r, g, b)
    bb, gg, rr = np.meshgrid(g, g, g, indexing="ij")
    return np.stack((rr, gg, bb), axis=-1)


def _build_split_tone(
    shadow_tint: tuple[float, float, float],
    mid_tint: tuple[float, float, float],
    high_tint: tuple[float, float, float],
    contrast: float = 1.04,
    sat: float = 1.04,
) -> np.ndarray:
    c = _base_cube()
    luma = c[..., 0] * 0.2126 + c[..., 1] * 0.7152 + c[..., 2] * 0.0722
    # Gentle saturation adjustment
    c = luma[..., None] + (c - luma[..., None]) * sat
    # Gentle S-curve around 0.48
    c = 0.48 + (c - 0.48) * contrast
    sh = (1.0 - luma) ** 2
    mid = 4.0 * luma * (1.0 - luma)
    hi = luma ** 2
    c[..., 0] += sh * shadow_tint[0] + mid * mid_tint[0] + hi * high_tint[0]
    c[..., 1] += sh * shadow_tint[1] + mid * mid_tint[1] + hi * high_tint[1]
    c[..., 2] += sh * shadow_tint[2] + mid * mid_tint[2] + hi * high_tint[2]
    return np.clip(np.round(c * 255.0), 0.0, 255.0).astype(np.uint8)


_PRESETS = {
    # Cold steel shadows + warm sodium amber highlights (M6 winter, M8 ridge/flight)
    "winter_noir": ((-0.014, 0.002, 0.022), (-0.002, 0.000, 0.004), (0.024, 0.008, -0.020), 1.05, 1.05),
    # Deep indigo night + warm tungsten/fire highlights (M7 farm raid, M8 mansion)
    "moon_estate": ((-0.012, -0.002, 0.020), (0.004, 0.002, -0.004), (0.026, 0.010, -0.022), 1.05, 1.06),
    # Dusty amber dawn + cool slate shadows (M8 revenge chase / dusk)
    "amber_dawn":  ((-0.010, -0.004, 0.016), (0.012, 0.004, -0.008), (0.030, 0.012, -0.026), 1.04, 1.06),
    # Crisp tactical slate for MP arenas (high silhouette clarity, subtle warm muzzle/lamp pop)
    "mp_tactical": ((-0.008, 0.002, 0.012), (0.000, 0.002, 0.000), (0.016, 0.006, -0.012), 1.04, 1.04),
}


def preset(name: str) -> np.ndarray | None:
    """Return a cached (16, 16, 16, 3) uint8 3D LUT by preset name, or None."""
    hit = _CACHE.get(name)
    if hit is not None:
        return hit
    spec = _PRESETS.get(name)
    if spec is None:
        return None
    lut = _build_split_tone(*spec)
    _CACHE[name] = lut
    return lut
