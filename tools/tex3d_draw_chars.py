"""Deterministic 64x64 pixel-art character material textures (assets/tex3d/char_*.png).

    python tools/tex3d_draw_chars.py

Each tile wraps cleanly on both axes, uses neutral mean-128 luminance so
``engine3d.textures.tex(name, like=col, tint=True)`` preserves every character's
exact outfit, camo, skin, hair, and gear colors while bringing characters into
the same crisp 64x64 pixel-art material language as the world walls and props.

Companion ``char_*_m.png`` (Height, Roughness, Cavity AO) maps are built by
``tools/tex3d_materials.py``.
"""
from __future__ import annotations

import math
import os
import sys

import numpy as np

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

N = 64
ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "tex3d")

_BAYER = (np.array([
    [0, 8, 2, 10],
    [12, 4, 14, 6],
    [3, 11, 1, 9],
    [15, 7, 13, 5],
], dtype=np.float32) / 16.0) - (15.0 / 32.0)
BAYER = np.tile(_BAYER, (N // 4, N // 4))


def _noise(rng: np.random.Generator, cx: int, cy: int | None = None) -> np.ndarray:
    cy = cx if cy is None else cy
    gx, gy = N // cx, N // cy
    lat = rng.random((gy, gx), dtype=np.float32)
    x = np.arange(N, dtype=np.float32) / float(cx)
    y = np.arange(N, dtype=np.float32) / float(cy)
    x0 = np.floor(x).astype(int) % gx
    y0 = np.floor(y).astype(int) % gy
    x1 = (x0 + 1) % gx
    y1 = (y0 + 1) % gy
    fx = x - np.floor(x)
    fy = y - np.floor(y)
    fx = fx * fx * (3.0 - 2.0 * fx)
    fy = fy * fy * (3.0 - 2.0 * fy)
    top = lat[np.ix_(y0, x0)] * (1.0 - fx[None, :]) + lat[np.ix_(y0, x1)] * fx[None, :]
    bot = lat[np.ix_(y1, x0)] * (1.0 - fx[None, :]) + lat[np.ix_(y1, x1)] * fx[None, :]
    return top * (1.0 - fy[:, None]) + bot * fy[:, None]


def _quantize_grey(v: np.ndarray, levels: int = 9, lo: float = 82.0, hi: float = 174.0) -> np.ndarray:
    """Dithered pixel-art quantization matching tex3d_draw's crisp stepped look."""
    u = np.clip(v, 0.0, 1.0)
    step = 1.0 / float(max(2, levels - 1))
    q = np.floor(np.clip(u + BAYER * step * 0.72, 0.0, 0.9999) * (levels - 1) + 0.5) / float(levels - 1)
    val = lo + q * (hi - lo)
    # Normalize mean right around 128 so tint multiplication stays exposure-neutral.
    val = np.clip(val * (128.0 / max(1.0, float(val.mean()))), 24.0, 236.0)
    g = np.round(val).astype(np.uint8)
    return np.repeat(g[:, :, None], 3, axis=2)


def draw_char_cloth() -> np.ndarray:
    """Heavy Eastern-European wool/canvas twill weave + tailored seams & soft drape folds."""
    rng = np.random.default_rng(7011)
    yy, xx = np.mgrid[0:N, 0:N]
    # Diagonal 2x2 twill weave (crisp at pixel level)
    twill = (((xx + yy) % 4) < 2).astype(np.float32) * 0.65 + (((xx - yy) % 4) == 0).astype(np.float32) * 0.35
    # Warp/weft thread variation + cloth slub + gentle garment folds
    warp = _noise(rng, 2, 16)
    weft = _noise(rng, 16, 2)
    fold = _noise(rng, 16, 16) * 0.6 + _noise(rng, 8, 8) * 0.4
    slub = _noise(rng, 4, 4)

    v = 0.24 * twill + 0.16 * warp + 0.14 * weft + 0.30 * fold + 0.16 * slub
    # Subtle vertical tailored panel seam at x == 0 (top-left lit edge, dark groove)
    seam_dark = (xx == 0) | (yy == 32)
    seam_hi = (xx == 1) | (yy == 33)
    stitch = ((xx == 2) & ((yy % 4) < 2)) | ((yy == 34) & ((xx % 4) < 2))
    v = np.where(seam_dark, v * 0.58, v)
    v = np.where(seam_hi, np.minimum(1.0, v + 0.18), v)
    v = np.where(stitch, v * 0.80, v)
    return _quantize_grey(v, levels=9, lo=68.0, hi=188.0)


def draw_char_gear() -> np.ndarray:
    """Tactical nylon webbing, scuffed leather boots, pouches & stitch rows."""
    rng = np.random.default_rng(7023)
    yy, xx = np.mgrid[0:N, 0:N]
    # Ribbed horizontal webbing bands + pebbled leather grain
    rib = 0.5 + 0.5 * np.sin((yy / 4.0) * math.tau)
    weave = (((xx % 2) ^ (yy % 2)) == 0).astype(np.float32)
    pebble = _noise(rng, 4, 4) * 0.55 + _noise(rng, 2, 2) * 0.45
    scuff = _noise(rng, 16, 8) * 0.65 + _noise(rng, 8, 16) * 0.35

    v = 0.26 * rib + 0.12 * weave + 0.30 * pebble + 0.32 * scuff
    # Strap edges & stitch rows every 16 texels (gives vests/boots crisp detail)
    groove = (yy % 16 == 0)
    lip = (yy % 16 == 1)
    stitch = ((yy % 16 == 3) | (yy % 16 == 13)) & ((xx % 4) < 2)
    v = np.where(groove, v * 0.48, v)
    v = np.where(lip, np.minimum(1.0, v + 0.22), v)
    v = np.where(stitch, np.minimum(1.0, v + 0.18), v)
    return _quantize_grey(v, levels=9, lo=62.0, hi=194.0)


def draw_char_metal() -> np.ndarray:
    """Brushed parkerized steel / helmet paint flecks & worn edges."""
    rng = np.random.default_rng(7039)
    yy, xx = np.mgrid[0:N, 0:N]
    brush = _noise(rng, 16, 2) * 0.55 + _noise(rng, 8, 1) * 0.45
    mottle = _noise(rng, 8, 8) * 0.6 + _noise(rng, 4, 4) * 0.4
    wear = np.clip((_noise(rng, 16, 16) - 0.68) * 2.5, 0.0, 1.0)
    v = 0.46 * brush + 0.38 * mottle + 0.16 * wear
    # Subtle riveted/seamed edge panel line
    seam = (yy == 0)
    hi = (yy == 1)
    v = np.where(seam, v * 0.64, v)
    v = np.where(hi, np.minimum(1.0, v + 0.16), v)
    return _quantize_grey(v, levels=9, lo=84.0, hi=178.0)


def draw_char_hair() -> np.ndarray:
    """Directional combed pixel-art hair/fur strands."""
    rng = np.random.default_rng(7057)
    yy, xx = np.mgrid[0:N, 0:N]
    # Vertical strands with gentle wave modulation
    wave = np.sin((yy / 16.0) * math.tau + _noise(rng, 8, 8) * 2.4) * 1.4
    sx = (xx.astype(np.float32) + wave) % float(N)
    strand = 0.5 + 0.5 * np.sin((sx / 3.2) * math.tau)
    fine_strand = _noise(rng, 2, 16) * 0.65 + _noise(rng, 1, 8) * 0.35
    clump = _noise(rng, 8, 16)
    v = 0.36 * strand + 0.38 * fine_strand + 0.26 * clump
    return _quantize_grey(v, levels=8, lo=78.0, hi=178.0)


def draw_char_skin() -> np.ndarray:
    """Subtle low-contrast painterly pixel grain for clean, non-plastic skin."""
    rng = np.random.default_rng(7079)
    soft = _noise(rng, 16, 16) * 0.55 + _noise(rng, 8, 8) * 0.30 + _noise(rng, 4, 4) * 0.15
    return _quantize_grey(soft, levels=7, lo=112.0, hi=144.0)


BUILDERS = {
    "char_cloth": draw_char_cloth,
    "char_gear": draw_char_gear,
    "char_metal": draw_char_metal,
    "char_hair": draw_char_hair,
    "char_skin": draw_char_skin,
}


def main(argv: list[str]) -> None:
    os.makedirs(ROOT, exist_ok=True)
    names = argv or sorted(BUILDERS)
    for name in names:
        fn = BUILDERS[name]
        arr = fn()
        surf = pygame.surfarray.make_surface(np.ascontiguousarray(arr.transpose(1, 0, 2)))
        pygame.image.save(surf, os.path.join(ROOT, name + ".png"))
    print(f"tex3d_draw_chars: wrote {len(names)} character textures in {ROOT}")


if __name__ == "__main__":
    pygame.init()
    main(sys.argv[1:])
