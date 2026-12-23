"""Generate deterministic 64x64 paired material maps (assets/tex3d/<name>_m.png).

Channels:
  R = Height (0 = recessed mortar/groove, 255 = raised face/crest)
  G = Roughness (0 = mirror smooth, 255 = dead matte)
  B = Cavity AO (0 = occluded crease, 255 = open face)

Albedo PNGs (<name>.png) remain byte-identical; this tool reads each existing
albedo PNG and combines material-specific structural geometry (brick mortar,
ashlar joints, corrugated ribs, plank seams, roof tiles, furrows, rivets)
with de-dithered surface detail so GL micro-normal bump, specular roughness,
and cavity AO react physically instead of treating dark paint stains as dents.

Run:
    python tools/tex3d_materials.py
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
SKIP = {"m6_palette"}


def _box_blur_wrap(a: np.ndarray, r: int = 1) -> np.ndarray:
    """Separable wrapping box blur of radius r (removes 4x4 Bayer dither)."""
    out = a.astype(np.float32)
    for axis in (0, 1):
        acc = np.zeros_like(out)
        for d in range(-r, r + 1):
            acc += np.roll(out, d, axis=axis)
        out = acc / float(2 * r + 1)
    return out


def _norm01(a: np.ndarray) -> np.ndarray:
    lo = float(a.min())
    hi = float(a.max())
    if hi - lo < 1e-6:
        return np.full_like(a, 0.5, dtype=np.float32)
    return ((a - lo) / (hi - lo)).astype(np.float32)


def _load_luma(name: str) -> tuple[np.ndarray, np.ndarray]:
    path = os.path.join(ROOT, name + ".png")
    img = pygame.image.load(path)
    if img.get_bytesize() < 3:
        img = img.convert(24)
    if img.get_size() != (N, N):
        img = pygame.transform.scale(img, (N, N))
    rgb = np.asarray(pygame.surfarray.array3d(img), dtype=np.float32).transpose(1, 0, 2) / 255.0
    luma = rgb[:, :, 0] * 0.299 + rgb[:, :, 1] * 0.587 + rgb[:, :, 2] * 0.114
    return rgb, luma


def _wrap_noise(seed: int, freq: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    lat = rng.random((freq, freq), dtype=np.float32)
    x = np.arange(N, dtype=np.float32) * (freq / float(N))
    y = np.arange(N, dtype=np.float32) * (freq / float(N))
    x0 = np.floor(x).astype(int) % freq
    y0 = np.floor(y).astype(int) % freq
    x1 = (x0 + 1) % freq
    y1 = (y0 + 1) % freq
    fx = x - np.floor(x)
    fy = y - np.floor(y)
    fx = fx * fx * (3.0 - 2.0 * fx)
    fy = fy * fy * (3.0 - 2.0 * fy)
    top = lat[np.ix_(y0, x0)] * (1.0 - fx[None, :]) + lat[np.ix_(y0, x1)] * fx[None, :]
    bot = lat[np.ix_(y1, x0)] * (1.0 - fx[None, :]) + lat[np.ix_(y1, x1)] * fx[None, :]
    return top * (1.0 - fy[:, None]) + bot * fy[:, None]


def build_material(name: str) -> np.ndarray:
    """Return (64, 64, 3) uint8 material map (Height, Roughness, AO)."""
    rgb, luma = _load_luma(name)
    smooth = _norm01(_box_blur_wrap(luma, 1))
    fine = _norm01(luma - _box_blur_wrap(luma, 2) + 0.5)
    yy, xx = np.mgrid[0:N, 0:N]
    seed = sum((i + 1) * ord(ch) for i, ch in enumerate(name)) + 1337
    micro = _wrap_noise(seed, 8) * 0.6 + _wrap_noise(seed + 17, 16) * 0.4

    # Default baseline from de-dithered luminance + micro grain
    h = np.clip(0.55 * smooth + 0.25 * fine + 0.20 * micro, 0.0, 1.0)
    rough = np.full((N, N), 0.78, dtype=np.float32)
    ao = np.clip(0.82 + 0.18 * smooth, 0.55, 1.0)

    if name == "brick":
        # 8-row courses, 16-col staggered headers matching tex3d_draw.brick
        h = 0.72 + 0.18 * micro + 0.10 * smooth
        rough[:] = 0.72 + 0.12 * (1.0 - smooth)
        ao[:] = 0.94 + 0.06 * smooth
        mortar = (yy % 8 == 0)
        for c in range(8):
            off = (c % 2) * 8
            row_m = (yy >= c * 8) & (yy < (c + 1) * 8)
            mortar |= row_m & (((xx - off) % 16) == 0)
        h[mortar] = 0.14
        rough[mortar] = 0.96
        ao[mortar] = 0.58
        h = _box_blur_wrap(h, 1) * 0.35 + h * 0.65

    elif name == "ashlar":
        h = 0.76 + 0.14 * micro + 0.10 * smooth
        rough[:] = 0.64 + 0.14 * (1.0 - smooth)
        ao[:] = 0.95
        joint = (yy % 16 == 0)
        for c in range(4):
            off = (c % 2) * 16
            row_m = (yy >= c * 16) & (yy < (c + 1) * 16)
            joint |= row_m & (((xx - off) % 32) == 0)
        h[joint] = 0.12
        rough[joint] = 0.95
        ao[joint] = 0.54
        h = _box_blur_wrap(h, 1) * 0.3 + h * 0.7

    elif name in ("metal_rib", "m7_tin"):
        period = 8.0 if name == "metal_rib" else 6.4
        wave = 0.5 + 0.5 * np.sin((xx / period) * math.tau)
        rust_mask = np.clip((rgb[:, :, 0] - rgb[:, :, 2]) * 3.5, 0.0, 1.0)
        h = np.clip(0.18 + 0.72 * wave + 0.10 * fine, 0.0, 1.0)
        rough = np.clip(0.30 + 0.16 * (1.0 - wave) + 0.48 * rust_mask, 0.22, 0.94)
        ao = np.clip(0.66 + 0.34 * wave, 0.60, 1.0)

    elif name in ("steel", "vault"):
        h = 0.66 + 0.18 * smooth + 0.16 * micro
        seam = (yy % 32 == 0) | (xx % 32 == 0)
        h[seam] = 0.20
        rust_mask = np.clip((rgb[:, :, 0] - rgb[:, :, 2]) * 3.2, 0.0, 1.0)
        rough = np.clip(0.28 + 0.18 * micro + 0.52 * rust_mask, 0.20, 0.94)
        ao = np.where(seam, 0.58, 0.92 + 0.08 * smooth)

    elif name == "rust":
        h = np.clip(0.30 + 0.45 * smooth + 0.25 * micro, 0.0, 1.0)
        rough = np.clip(0.76 + 0.18 * (1.0 - smooth), 0.68, 0.96)
        ao = np.clip(0.70 + 0.30 * smooth, 0.60, 1.0)

    elif name in ("boxcar", "crate", "m7_barnboard", "m7_plank", "sleeper"):
        if name in ("boxcar", "m7_barnboard"):
            seam = (xx % 8 == 0)
            grain = _wrap_noise(seed + 3, 16) * 0.5 + _wrap_noise(seed + 7, 8) * 0.5
        else:
            seam = (yy % 8 == 0)
            grain = _wrap_noise(seed + 3, 16) * 0.5 + _wrap_noise(seed + 7, 8) * 0.5
        h = np.clip(0.68 + 0.18 * grain + 0.14 * smooth, 0.0, 1.0)
        h[seam] = 0.16
        rough = np.clip(0.68 + 0.20 * (1.0 - smooth), 0.55, 0.94)
        rough[seam] = 0.96
        ao = np.where(seam, 0.55, 0.88 + 0.12 * smooth)

    elif name == "m7_tile":
        row = (yy % 8) / 8.0
        col_w = 0.5 + 0.5 * np.cos(((xx + (yy // 8) * 4) % 8) / 8.0 * math.tau)
        h = np.clip(0.22 + 0.52 * (1.0 - row) + 0.20 * col_w + 0.06 * micro, 0.0, 1.0)
        rough = np.clip(0.48 + 0.20 * (1.0 - smooth), 0.40, 0.86)
        ao = np.clip(0.62 + 0.38 * (1.0 - row * 0.65), 0.55, 1.0)

    elif name in ("concrete", "pavement", "stucco", "m7_plaster"):
        h = np.clip(0.50 + 0.26 * smooth + 0.24 * micro, 0.0, 1.0)
        if name == "pavement":
            joint = (yy % 32 == 0) | (xx % 32 == 0)
            h[joint] = 0.24
            rough = np.clip(0.48 + 0.26 * (1.0 - smooth), 0.38, 0.86)
            ao = np.where(joint, 0.68, 0.88 + 0.12 * smooth)
        elif name == "concrete":
            rough = np.clip(0.62 + 0.22 * (1.0 - smooth), 0.50, 0.90)
            ao = np.clip(0.84 + 0.16 * smooth, 0.72, 1.0)
        else:
            rough = np.clip(0.76 + 0.16 * (1.0 - smooth), 0.66, 0.94)
            ao = np.clip(0.86 + 0.14 * smooth, 0.74, 1.0)

    elif name in ("snow", "snow_trod"):
        drift = _wrap_noise(seed + 5, 4) * 0.65 + _wrap_noise(seed + 9, 8) * 0.35
        h = np.clip(0.45 * drift + 0.40 * smooth + 0.15 * micro, 0.0, 1.0)
        rough = np.clip(0.46 + 0.24 * (1.0 - smooth) if name == "snow" else 0.56 + 0.26 * (1.0 - smooth), 0.38, 0.90)
        ao = np.clip(0.82 + 0.18 * smooth, 0.70, 1.0)

    elif name == "m7_bark":
        fissure = _wrap_noise(seed + 11, 16) * 0.5 + 0.5 * np.sin((xx / 5.0 + micro * 1.4) * math.tau)
        h = np.clip(0.25 + 0.45 * smooth + 0.30 * _norm01(fissure), 0.0, 1.0)
        rough[:] = 0.92
        ao = np.clip(0.58 + 0.42 * h, 0.52, 1.0)

    elif name in ("m7_stone", "ballast", "m7_gravel"):
        h = np.clip(0.20 + 0.58 * smooth + 0.22 * fine, 0.0, 1.0)
        rough = np.clip(0.62 + 0.28 * (1.0 - smooth), 0.52, 0.94)
        ao = np.clip(0.58 + 0.42 * smooth, 0.52, 1.0)

    elif name == "m7_furrow":
        ridge = 0.5 + 0.5 * np.sin((yy / 8.0) * math.tau)
        h = np.clip(0.18 + 0.60 * ridge + 0.22 * smooth, 0.0, 1.0)
        rough = np.clip(0.84 + 0.12 * (1.0 - ridge), 0.76, 0.97)
        ao = np.clip(0.64 + 0.36 * ridge, 0.58, 1.0)

    elif name in ("m7_grass", "m7_stubble", "m7_hay", "m7_dirt", "m7_track", "m7_leaf", "scorch", "bone"):
        h = np.clip(0.32 + 0.44 * smooth + 0.24 * fine, 0.0, 1.0)
        rough[:] = 0.90 if name != "bone" else 0.56
        ao = np.clip(0.72 + 0.28 * smooth, 0.62, 1.0)

    elif name == "char_cloth":
        # Heavy wool/canvas twill: crisp weave relief, dead-matte cloth roughness
        twill = (((xx + yy) % 4) < 2).astype(np.float32)
        h = np.clip(0.46 * smooth + 0.28 * fine + 0.16 * twill + 0.10 * micro, 0.0, 1.0)
        seam = (xx == 0) | (yy == 32)
        h[seam] = 0.14
        rough = np.clip(0.84 + 0.12 * (1.0 - smooth), 0.78, 0.97)
        ao = np.where(seam, 0.54, np.clip(0.76 + 0.24 * smooth, 0.68, 1.0))

    elif name == "char_gear":
        # Tactical webbing / leather boots: pronounced rib height, semi-matte leather sheen
        rib = 0.5 + 0.5 * np.sin((yy / 4.0) * math.tau)
        groove = (yy % 16 == 0)
        h = np.clip(0.34 * rib + 0.44 * smooth + 0.22 * fine, 0.0, 1.0)
        h[groove] = 0.12
        rough = np.clip(0.44 + 0.28 * (1.0 - smooth), 0.36, 0.82)
        rough[groove] = 0.92
        ao = np.where(groove, 0.50, np.clip(0.72 + 0.28 * smooth, 0.64, 1.0))

    elif name == "char_metal":
        # Parkerized steel / helmets: fine brushed height, metallic low roughness
        seam = (yy == 0)
        h = np.clip(0.42 * smooth + 0.36 * fine + 0.22 * micro, 0.0, 1.0)
        h[seam] = 0.18
        rough = np.clip(0.26 + 0.22 * (1.0 - smooth), 0.20, 0.58)
        ao = np.where(seam, 0.56, np.clip(0.84 + 0.16 * smooth, 0.76, 1.0))

    elif name == "char_hair":
        # Directional combed hair strands: satin anisotropic-like sheen
        h = np.clip(0.36 * smooth + 0.44 * fine + 0.20 * micro, 0.0, 1.0)
        rough = np.clip(0.52 + 0.22 * (1.0 - smooth), 0.44, 0.80)
        ao = np.clip(0.66 + 0.34 * smooth, 0.58, 1.0)

    elif name == "char_skin":
        # Soft low-relief skin shading: clean faces without noisy bump
        h = np.clip(0.48 + 0.32 * smooth + 0.20 * micro, 0.0, 1.0)
        rough = np.clip(0.62 + 0.16 * (1.0 - smooth), 0.56, 0.80)
        ao = np.clip(0.90 + 0.10 * smooth, 0.86, 1.0)

    out = np.empty((N, N, 3), dtype=np.uint8)
    out[:, :, 0] = np.clip(np.round(h * 255.0), 0, 255).astype(np.uint8)
    out[:, :, 1] = np.clip(np.round(rough * 255.0), 0, 255).astype(np.uint8)
    out[:, :, 2] = np.clip(np.round(ao * 255.0), 0, 255).astype(np.uint8)
    return out


def main(argv: list[str]) -> None:
    names = argv or sorted(
        os.path.splitext(fn)[0]
        for fn in os.listdir(ROOT)
        if fn.endswith(".png") and not fn.endswith("_m.png") and os.path.splitext(fn)[0] not in SKIP
    )
    for name in names:
        mat = build_material(name)
        surf = pygame.surfarray.make_surface(np.ascontiguousarray(mat.transpose(1, 0, 2)))
        pygame.image.save(surf, os.path.join(ROOT, name + "_m.png"))
    print(f"tex3d_materials: wrote {len(names)} material maps in {ROOT}")


if __name__ == "__main__":
    pygame.init()
    main(sys.argv[1:])
