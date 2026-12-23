"""Shorts v3 core — 60 fps 1080x1920 kinetic compositor & BPM-locked studio audio engine.

Built to eliminate recycled templates and muddy mixes:
  - Native 60 fps H.264 + AAC 256k pipeline with safe-zone-aware kinetic typography.
  - Full-bleed diagonal/vertical wipes, CRT shutter tears, camera shake, and a sleek
    rendered smartphone mockup with live animated touch-ripple overlays.
  - Single-spine BPM-locked OST slicing (exact tempos from tools/ost/album.py),
    studio procedural + real game SFX, copper-landline VO EQ, sidechain ducking,
    and clean -1.8 dB true-peak mastering (zero AAC 0.0 dB clipping).
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
import pygame

ROOT = Path(__file__).resolve().parents[2]
FONT_DIR = ROOT / "assets" / "fonts"
OST_DIR = ROOT / "assets" / "music" / "ost"
SFX_DIR = ROOT / "assets" / "sfx"
VOICE_DIR = ROOT / "assets" / "voice"
OUT_DIR = ROOT / "outputs" / "shorts_pack"
RAW_V3 = OUT_DIR / "raw_v3"
AUDIO_V3 = OUT_DIR / "audio_v3"
AUDIT_V3 = OUT_DIR / "audit_v3"

W, H = 1080, 1920
FPS = 60
SR = 44100

# Shipped ZARYA-86 palette + editorial accents
BONE = (242, 237, 226)
WHITE = (255, 255, 255)
AMBER = (246, 150, 50)
GOLD = (252, 210, 114)
CRIMSON = (232, 56, 46)
TEAL = (96, 224, 184)
CYAN = (92, 206, 248)
PHOSPHOR = (104, 242, 134)
ASH = (176, 174, 168)
INK = (7, 9, 13)

_FONT_FILES = {
    "jersey": "Jersey15-Regular.ttf",
    "departure": "DepartureMono-Regular.otf",
    "oswald": "Oswald.ttf",
    "plex": "IBMPlexMono-Bold.ttf",
}
_FONT_CACHE: dict[tuple[str, int], pygame.font.Font] = {}
_TEXT_CACHE: dict[tuple, pygame.Surface] = {}
_AUDIO_CACHE: dict[str, np.ndarray] = {}
_STUDIO_SFX_CACHE: dict[str, np.ndarray] = {}


def ffmpeg_exe() -> str:
    for cand in (os.environ.get("FFMPEG"), shutil.which("ffmpeg")):
        if cand and os.path.exists(cand):
            return cand
    raise RuntimeError("ffmpeg not found on PATH")


def ffprobe_exe() -> str:
    for cand in (os.environ.get("FFPROBE"), shutil.which("ffprobe")):
        if cand and os.path.exists(cand):
            return cand
    raise RuntimeError("ffprobe not found on PATH")


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def lerp(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def smooth(u: float) -> float:
    u = clamp(u)
    return u * u * (3.0 - 2.0 * u)


def smoother(u: float) -> float:
    u = clamp(u)
    return u * u * u * (u * (u * 6.0 - 15.0) + 10.0)


def ease_out(u: float) -> float:
    u = clamp(u)
    return 1.0 - (1.0 - u) ** 3


def ease_out_back(u: float) -> float:
    u = clamp(u)
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((u - 1.0) ** 3) + c1 * ((u - 1.0) ** 2)


def font(family: str, size: int) -> pygame.font.Font:
    key = (family, int(size))
    f = _FONT_CACHE.get(key)
    if f is None:
        if not pygame.font.get_init():
            pygame.font.init()
        path = FONT_DIR / _FONT_FILES.get(family, "Oswald.ttf")
        f = pygame.font.Font(str(path), int(size))
        _FONT_CACHE[key] = f
    return f


def stroke_text(
    text: str,
    family: str = "oswald",
    size: int = 84,
    color: tuple[int, int, int] = BONE,
    stroke: int = 6,
    max_w: int = W - 110,
    shadow_alpha: int = 165,
) -> pygame.Surface:
    key = (text, family, size, color, stroke, max_w, shadow_alpha)
    cached = _TEXT_CACHE.get(key)
    if cached is not None:
        return cached
    aa = family not in ("jersey", "departure")
    f = font(family, size)
    top = f.render(text, aa, color).convert_alpha()
    if top.get_width() > max_w > 40:
        new_sz = max(14, int(size * max_w / float(top.get_width())))
        f = font(family, new_sz)
        top = f.render(text, aa, color).convert_alpha()
    ink = f.render(text, aa, INK).convert_alpha()
    pad = stroke + 6
    out = pygame.Surface((top.get_width() + pad * 2, top.get_height() + pad * 2), pygame.SRCALPHA)
    if shadow_alpha > 0:
        sh = f.render(text, aa, (0, 0, 0)).convert_alpha()
        sh.set_alpha(shadow_alpha)
        out.blit(sh, (pad + stroke // 2 + 3, pad + stroke + 5))
    if stroke > 0:
        step = 30 if stroke >= 4 else 45
        for deg in range(0, 360, step):
            ox = pad + int(round(stroke * math.cos(math.radians(deg))))
            oy = pad + int(round(stroke * math.sin(math.radians(deg))))
            out.blit(ink, (ox, oy))
    out.blit(top, (pad, pad))
    _TEXT_CACHE[key] = out
    return out


def blit_centered(
    dst: pygame.Surface,
    surf: pygame.Surface,
    cy: int,
    *,
    cx: int = W // 2,
    alpha: int = 255,
    scale: float = 1.0,
) -> pygame.Rect:
    img = surf
    if abs(scale - 1.0) > 0.008:
        nw = max(2, int(round(surf.get_width() * scale)))
        nh = max(2, int(round(surf.get_height() * scale)))
        img = pygame.transform.smoothscale(surf, (nw, nh))
    if alpha < 255:
        img = img.copy()
        img.set_alpha(max(0, min(255, int(alpha))))
    r = img.get_rect(center=(int(cx), int(cy)))
    dst.blit(img, r.topleft)
    return r


def slam_text(
    dst: pygame.Surface,
    text: str,
    cy: int,
    lt: float,
    *,
    cx: int = W // 2,
    family: str = "oswald",
    size: int = 92,
    color: tuple[int, int, int] = BONE,
    stroke: int = 6,
    max_w: int = W - 110,
    in_dur: float = 0.16,
    out_start: float | None = None,
    out_dur: float = 0.14,
) -> None:
    if lt < 0.0:
        return
    u = clamp(lt / max(0.01, in_dur))
    k_in = ease_out(u)
    sc = 1.24 - 0.24 * ease_out_back(u)
    alpha = int(255 * clamp(lt / max(0.01, in_dur * 0.55)))
    if out_start is not None and lt > out_start:
        ko = 1.0 - smooth((lt - out_start) / max(0.01, out_dur))
        alpha = int(alpha * ko)
    if alpha <= 2:
        return
    s = stroke_text(text, family, size, color, stroke=stroke, max_w=max_w)
    blit_centered(dst, s, cy, cx=cx, alpha=alpha, scale=sc)


def slide_tag(
    dst: pygame.Surface,
    text: str,
    x: int,
    y: int,
    lt: float,
    *,
    accent: tuple[int, int, int] = AMBER,
    text_col: tuple[int, int, int] = BONE,
    bg_alpha: int = 212,
    size: int = 26,
    family: str = "departure",
    from_left: bool = True,
) -> pygame.Rect:
    """Clean editorial lower-third / channel tag with animated accent bar."""
    u = ease_out(clamp(lt / 0.18))
    lbl = font(family, size).render(text, family not in ("jersey", "departure"), text_col).convert_alpha()
    pw = lbl.get_width() + 44
    ph = lbl.get_height() + 20
    box = pygame.Surface((pw, ph), pygame.SRCALPHA)
    pygame.draw.rect(box, (10, 13, 19, bg_alpha), (0, 0, pw, ph), border_radius=4)
    pygame.draw.rect(box, (*accent, 255), (0, 0, 8, ph), border_radius=2)
    pygame.draw.rect(box, (*accent, 110), (0, 0, pw, ph), width=2, border_radius=4)
    box.blit(lbl, (22, 10))
    dx = int((1.0 - u) * (-90 if from_left else 90))
    box.set_alpha(int(255 * clamp(lt / 0.10)))
    rx = x + dx if from_left else (x - pw + dx)
    dst.blit(box, (rx, y))
    return pygame.Rect(rx, y, pw, ph)


def draw_word_captions(
    dst: pygame.Surface,
    phrases: list[list[tuple[float, float, str]]],
    t: float,
    *,
    cy: int = 1430,
    active_col: tuple[int, int, int] = GOLD,
    base_col: tuple[int, int, int] = BONE,
    size: int = 58,
    family: str = "oswald",
) -> None:
    """High-retention phrase-grouped word-highlighted captions synced to VO timing."""
    active_chunk = None
    for ch in phrases:
        if ch and ch[0][0] - 0.08 <= t <= ch[-1][1] + 0.22:
            active_chunk = ch
            break
    if active_chunk is None:
        return

    f = font(family, size)
    gap = 18
    rendered = []
    tot_w = 0
    max_h = 0
    for t0, t1, word in active_chunk:
        is_on = t0 <= t <= t1 + 0.06
        col = active_col if is_on else base_col
        sc = 1.09 if is_on else 1.0
        s = stroke_text(word, family, size, col, stroke=5, max_w=W - 140)
        if sc > 1.01:
            s = pygame.transform.smoothscale(s, (int(s.get_width() * sc), int(s.get_height() * sc)))
        rendered.append((s, is_on))
        tot_w += s.get_width()
        max_h = max(max_h, s.get_height())
    tot_w += gap * max(0, len(rendered) - 1)

    pad_x, pad_y = 26, 12
    pill = pygame.Surface((tot_w + pad_x * 2, max_h + pad_y * 2), pygame.SRCALPHA)
    pygame.draw.rect(pill, (6, 8, 12, 168), pill.get_rect(), border_radius=12)
    dst.blit(pill, (W // 2 - pill.get_width() // 2, cy - pill.get_height() // 2))

    x = W // 2 - tot_w // 2
    for s, _ in rendered:
        dst.blit(s, (x, cy - s.get_height() // 2))
        x += s.get_width() + gap


def draw_vignette(top_a: int = 160, bot_a: int = 190, top_h: int = 440, bot_h: int = 560) -> pygame.Surface:
    ov = pygame.Surface((W, H), pygame.SRCALPHA)
    for y in range(top_h):
        a = int(top_a * (1.0 - y / float(max(1, top_h))) ** 1.45)
        pygame.draw.line(ov, (5, 7, 11, a), (0, y), (W, y))
    for y in range(H - bot_h, H):
        k = (y - (H - bot_h)) / float(max(1, bot_h))
        a = int(bot_a * (k ** 1.35))
        pygame.draw.line(ov, (5, 7, 11, a), (0, y), (W, y))
    return ov


def draw_thin_progress(dst: pygame.Surface, frac: float, col: tuple[int, int, int] = AMBER, y: int = 8) -> None:
    fw = max(0, int(W * clamp(frac)))
    if fw > 0:
        pygame.draw.rect(dst, col, (0, y, fw, 5))


def fit_cover(
    src: pygame.Surface,
    tw: int,
    th: int,
    *,
    focus_x: float = 0.5,
    focus_y: float = 0.5,
    zoom: float = 1.0,
    nearest: bool = False,
) -> pygame.Surface:
    sw, sh = src.get_size()
    src_ar = sw / float(max(1, sh))
    dst_ar = tw / float(max(1, th))
    if src_ar > dst_ar:
        cw = sh * dst_ar
        ch = float(sh)
    else:
        cw = float(sw)
        ch = sw / dst_ar
    cw = max(8.0, cw / max(0.35, zoom))
    ch = max(8.0, ch / max(0.35, zoom))
    cx = sw * focus_x
    cy = sh * focus_y
    x0 = max(0, min(sw - int(round(cw)), int(round(cx - cw * 0.5))))
    y0 = max(0, min(sh - int(round(ch)), int(round(cy - ch * 0.5))))
    sub = src.subsurface((x0, y0, min(sw - x0, max(1, int(round(cw)))), min(sh - y0, max(1, int(round(ch))))))
    return pygame.transform.scale(sub, (tw, th)) if nearest else pygame.transform.smoothscale(sub, (tw, th))


def bg_blur(src: pygame.Surface, mult: tuple[int, int, int] = (54, 62, 74)) -> pygame.Surface:
    sw, sh = src.get_size()
    small = pygame.transform.smoothscale(src, (40, max(16, int(round(40 * sh / max(1, sw))))))
    tw, th = small.get_size()
    cw = max(8, int(round(th * W / H)))
    if cw <= tw:
        crop = small.subsurface(((tw - cw) // 2, 0, cw, th))
    else:
        ch = max(8, int(round(tw * H / W)))
        crop = small.subsurface((0, (th - ch) // 2, tw, ch))
    bg = pygame.transform.smoothscale(crop, (W, H))
    bg.fill(mult, special_flags=pygame.BLEND_RGB_MULT)
    return bg


def apply_shake(src: pygame.Surface, amp_px: float, seed: int) -> pygame.Surface:
    if amp_px < 0.8:
        return src
    rng = np.random.default_rng(seed)
    dx = int(round(rng.uniform(-amp_px, amp_px)))
    dy = int(round(rng.uniform(-amp_px, amp_px)))
    if dx == 0 and dy == 0:
        return src
    out = pygame.Surface(src.get_size())
    out.blit(src, (dx, dy))
    # Fill tiny edge border with zoomed edge instead of black sliver
    pad = max(abs(dx), abs(dy)) + 2
    sw, sh = src.get_size()
    zoomed = pygame.transform.smoothscale(src, (sw + pad * 2, sh + pad * 2))
    out.blit(zoomed, (-pad + dx, -pad + dy))
    return out


def shutter_flash(dst: pygame.Surface, amount: float, color: tuple[int, int, int] = (255, 246, 224)) -> None:
    if amount <= 0.01:
        return
    v = clamp(amount)
    ov = pygame.Surface((W, H), pygame.SRCALPHA)
    ov.fill((*color, min(255, int(230 * v))))
    dst.blit(ov, (0, 0))


def wipe_vertical(
    dst: pygame.Surface,
    left_img: pygame.Surface,
    right_img: pygame.Surface,
    split_frac: float,
    *,
    line_col: tuple[int, int, int] = GOLD,
    line_w: int = 6,
) -> int:
    sx = max(4, min(W - 4, int(round(W * clamp(split_frac)))))
    dst.blit(right_img, (0, 0))
    dst.blit(left_img.subsurface((0, 0, sx, H)), (0, 0))
    # Subtle glow halo around razor split line
    glow = pygame.Surface((28, H), pygame.SRCALPHA)
    for dx in range(-12, 13):
        a = int(115 * max(0.0, 1.0 - abs(dx) / 13.0) ** 1.6)
        pygame.draw.line(glow, (*line_col, a), (14 + dx, 0), (14 + dx, H))
    dst.blit(glow, (sx - 14, 0))
    pygame.draw.line(dst, line_col, (sx, 0), (sx, H), line_w)
    return sx


def wipe_horizontal(
    dst: pygame.Surface,
    top_img: pygame.Surface,
    bot_img: pygame.Surface,
    split_frac: float,
    *,
    line_col: tuple[int, int, int] = AMBER,
    line_w: int = 6,
) -> int:
    sy = max(4, min(H - 4, int(round(H * clamp(split_frac)))))
    dst.blit(bot_img, (0, 0))
    dst.blit(top_img.subsurface((0, 0, W, sy)), (0, 0))
    glow = pygame.Surface((W, 28), pygame.SRCALPHA)
    for dy in range(-12, 13):
        a = int(115 * max(0.0, 1.0 - abs(dy) / 13.0) ** 1.6)
        pygame.draw.line(glow, (*line_col, a), (0, 14 + dy), (W, 14 + dy))
    dst.blit(glow, (0, sy - 14))
    pygame.draw.line(dst, line_col, (0, sy), (W, sy), line_w)
    return sy


def apply_vhs_tear(surf: pygame.Surface, intensity: float, seed: int) -> pygame.Surface:
    if intensity <= 0.02:
        return surf
    arr = pygame.surfarray.array3d(surf).copy()
    w, h, _ = arr.shape
    shift = max(2, int(22 * intensity))
    arr[shift:, :, 0] = arr[:-shift, :, 0]
    arr[:-shift, :, 2] = arr[shift:, :, 2]
    rng = np.random.default_rng(seed)
    for _ in range(max(3, int(12 * intensity))):
        y0 = int(rng.integers(0, max(1, h - 54)))
        bh = int(rng.integers(8, 52))
        dx = int(rng.integers(-int(64 * intensity), int(64 * intensity) + 1))
        if dx != 0:
            arr[:, y0:y0 + bh, :] = np.roll(arr[:, y0:y0 + bh, :], dx, axis=0)
    arr[:, ::4, :] = (arr[:, ::4, :] * (1.0 - 0.38 * intensity)).astype(np.uint8)
    return pygame.surfarray.make_surface(arr)


def crt_poweroff(dst: pygame.Surface, src: pygame.Surface, k: float) -> None:
    """Classic phosphor CRT vertical collapse -> white hot horizontal line -> dark."""
    dst.fill((5, 7, 10))
    k = clamp(k)
    if k < 0.65:
        u = smooth(k / 0.65)
        nh = max(6, int(round(H * (1.0 - 0.992 * u))))
        nw = W
        sq = pygame.transform.smoothscale(src, (nw, nh))
        dst.blit(sq, (0, H // 2 - nh // 2))
        if u > 0.55:
            shutter_flash(dst, (u - 0.55) * 0.7, (220, 255, 235))
    elif k < 0.92:
        u = (k - 0.65) / 0.27
        lw = max(8, int(round(W * (1.0 - u))))
        pygame.draw.rect(dst, (235, 255, 240), (W // 2 - lw // 2, H // 2 - 4, lw, 8))
    else:
        r = max(2, int(14 * (1.0 - (k - 0.92) / 0.08)))
        pygame.draw.circle(dst, WHITE, (W // 2, H // 2), r)


def draw_phone_mockup(
    dst: pygame.Surface,
    game_surf: pygame.Surface,
    *,
    cx: int = W // 2,
    cy: int = 960,
    phone_w: int = 1020,
    tilt_deg: float = 0.0,
    touches: list[tuple[float, float, float, tuple[int, int, int]]] = (),
) -> pygame.Rect:
    """Render a sleek modern horizontal smartphone bezel displaying ``game_surf``.

    ``touches`` is a list of ``(nx, ny, pulse_01, color)`` normalized inside the
    game canvas (0..1, 0..1) so translucent animated finger-touch ripples align
    directly with the live ``TouchOverlay`` virtual sticks and buttons.
    """
    gw, gh = game_surf.get_size()
    bezel = 20
    scr_w = phone_w - bezel * 2
    scr_h = int(round(scr_w * gh / float(max(1, gw))))
    phone_h = scr_h + bezel * 2
    pad = 44
    canvas = pygame.Surface((phone_w + pad * 2, phone_h + pad * 2), pygame.SRCALPHA)

    # Soft elevated drop shadow
    sh = pygame.Surface((phone_w + 18, phone_h + 18), pygame.SRCALPHA)
    pygame.draw.rect(sh, (0, 0, 0, 145), sh.get_rect(), border_radius=46)
    canvas.blit(sh, (pad - 6, pad + 18))

    # Brushed aluminum outer body
    body_r = pygame.Rect(pad, pad, phone_w, phone_h)
    pygame.draw.rect(canvas, (38, 44, 54, 255), body_r, border_radius=42)
    pygame.draw.rect(canvas, (118, 134, 152, 235), body_r, width=4, border_radius=42)
    inner_r = body_r.inflate(-10, -10)
    pygame.draw.rect(canvas, (10, 12, 16, 255), inner_r, border_radius=36)

    # Side volume/power hardware bumps
    pygame.draw.rect(canvas, (124, 136, 150, 220), (pad + 190, pad - 5, 92, 6), border_radius=3)
    pygame.draw.rect(canvas, (124, 136, 150, 220), (pad + 305, pad - 5, 52, 6), border_radius=3)

    # Crisp scaled mobile game screen clipped to rounded display rect
    scr = pygame.transform.smoothscale(game_surf, (scr_w, scr_h)).convert_alpha()
    # Draw animated finger touch ripples directly on screen coordinates
    for nx, ny, pulse, tcol in touches:
        tx = int(round(nx * scr_w))
        ty = int(round(ny * scr_h))
        r_outer = int(28 + 20 * pulse)
        ov = pygame.Surface((r_outer * 2 + 8, r_outer * 2 + 8), pygame.SRCALPHA)
        oc = r_outer + 4
        pygame.draw.circle(ov, (*tcol, int(92 * (1.0 - 0.55 * pulse))), (oc, oc), r_outer, 4)
        pygame.draw.circle(ov, (*tcol, 145), (oc, oc), 22)
        pygame.draw.circle(ov, (255, 255, 255, 215), (oc, oc), 11)
        scr.blit(ov, (tx - oc, ty - oc))

    # Rounded mask for OLED screen
    mask = pygame.Surface((scr_w, scr_h), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, scr_w, scr_h), border_radius=26)
    scr.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    canvas.blit(scr, (pad + bezel, pad + bezel))

    # Front camera pill cutout on left bezel edge
    pygame.draw.rect(canvas, (8, 10, 14, 255), (pad + bezel + 10, pad + phone_h // 2 - 28, 14, 56), border_radius=7)
    pygame.draw.circle(canvas, (34, 48, 72, 255), (pad + bezel + 17, pad + phone_h // 2 - 12), 4)

    # Subtle diagonal glass sheen
    sheen = pygame.Surface((scr_w, scr_h), pygame.SRCALPHA)
    pts = [(int(scr_w * 0.62), 0), (int(scr_w * 0.84), 0), (int(scr_w * 0.44), scr_h), (int(scr_w * 0.22), scr_h)]
    pygame.draw.polygon(sheen, (255, 255, 255, 16), pts)
    sheen.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    canvas.blit(sheen, (pad + bezel, pad + bezel))

    if abs(tilt_deg) > 0.1:
        canvas = pygame.transform.rotozoom(canvas, tilt_deg, 1.0)
    rect = canvas.get_rect(center=(cx, cy))
    dst.blit(canvas, rect.topleft)
    return rect


def draw_live_end_slam(
    dst: pygame.Surface,
    live_bg: pygame.Surface,
    lt: float,
    *,
    kicker: str,
    tagline: str,
    cta: str = "COMING SOON  ·  FOLLOW FOR UPDATES",
    accent: tuple[int, int, int] = AMBER,
    dim: int = 148,
) -> None:
    """Punchy Short-specific end slam rendered OVER live moving 3D footage (never dead black)."""
    dst.blit(live_bg, (0, 0))
    ov = pygame.Surface((W, H), pygame.SRCALPHA)
    ov.fill((5, 7, 11, dim))
    dst.blit(ov, (0, 0))

    if kicker:
        slam_text(dst, kicker, 645, lt, family="departure", size=34, color=accent, stroke=4, in_dur=0.14)
    slam_text(dst, "CALL OF", 785, lt - 0.04, family="oswald", size=144, color=BONE, stroke=8, in_dur=0.18)
    slam_text(dst, "ACARISTAN", 928, lt - 0.08, family="oswald", size=144, color=accent, stroke=8, in_dur=0.18)

    rw = int(420 * ease_out(clamp((lt - 0.14) / 0.26)))
    if rw > 4:
        pygame.draw.rect(dst, accent, (W // 2 - rw // 2, 1028, rw, 5))

    if lt > 0.16:
        a = int(255 * ease_out((lt - 0.16) / 0.22))
        sub = stroke_text(tagline, "departure", 30, BONE, stroke=4, max_w=W - 110)
        blit_centered(dst, sub, 1094, alpha=a)

    if lt > 0.26:
        a = int(255 * ease_out((lt - 0.26) / 0.24))
        lbl = font("departure", 28).render(cta, False, GOLD).convert_alpha()
        pw, ph = lbl.get_width() + 56, lbl.get_height() + 26
        box = pygame.Surface((pw, ph), pygame.SRCALPHA)
        pygame.draw.rect(box, (10, 14, 20, 224), (0, 0, pw, ph), border_radius=6)
        pygame.draw.rect(box, (*accent, 245), (0, 0, pw, ph), width=3, border_radius=6)
        box.blit(lbl, (28, 13))
        box.set_alpha(a)
        dst.blit(box, (W // 2 - pw // 2, 1190))


# ---------------------------------------------------------------------------
# Video I/O & 12-frame Storyboard Visual Auditor
# ---------------------------------------------------------------------------
def probe_video(path: str | Path) -> tuple[int, int, float, float]:
    out = subprocess.check_output([
        ffprobe_exe(), "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,duration",
        "-of", "csv=p=0:s=,", str(path),
    ], text=True).strip()
    w, h, fps_s, dur = out.split(",")
    num, den = fps_s.split("/") if "/" in fps_s else (fps_s, "1")
    return int(w), int(h), float(num) / max(1.0, float(den)), float(dur)


class ClipReader:
    def __init__(self, path: str | Path, *, fps: int = FPS, max_w: int = 1280, start: float = 0.0, duration: float | None = None):
        self.path = Path(path)
        w, h, _sfps, _sdur = probe_video(self.path)
        if w > max_w:
            th = max(2, int(round(h * max_w / w)) // 2 * 2)
            tw = max_w // 2 * 2
        else:
            tw, th = w // 2 * 2, h // 2 * 2
        self.w, self.h, self.fps = tw, th, fps
        cmd = [ffmpeg_exe(), "-v", "error"]
        if start > 0:
            cmd += ["-ss", f"{start:.3f}"]
        cmd += ["-i", str(self.path)]
        if duration is not None:
            cmd += ["-t", f"{duration:.3f}"]
        cmd += ["-vf", f"fps={fps},scale={tw}:{th}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        raw = subprocess.run(cmd, capture_output=True, check=True).stdout
        fbytes = tw * th * 3
        n = len(raw) // fbytes
        self.frames = [pygame.image.frombuffer(raw[i * fbytes:(i + 1) * fbytes], (tw, th), "RGB").copy() for i in range(n)]
        if not self.frames:
            raise RuntimeError(f"No frames decoded from {self.path}")
        self.duration = len(self.frames) / float(fps)

    def at(self, t: float, *, loop: bool = True) -> pygame.Surface:
        idx = int(round(max(0.0, t) * self.fps))
        idx = idx % len(self.frames) if loop else max(0, min(len(self.frames) - 1, idx))
        return self.frames[idx]


class VideoWriter:
    def __init__(self, out_mp4: str | Path, *, w: int = W, h: int = H, fps: int = FPS, audio_wav: str | Path | None = None, crf: int = 18):
        self.out_mp4 = Path(out_mp4)
        self.out_mp4.parent.mkdir(parents=True, exist_ok=True)
        self.w, self.h, self.fps = w, h, fps
        cmd = [
            ffmpeg_exe(), "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
        ]
        if audio_wav is not None:
            cmd += ["-i", str(audio_wav), "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "256k", "-shortest"]
        cmd += [
            "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(self.out_mp4),
        ]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        self.count = 0

    def write(self, surf: pygame.Surface) -> None:
        assert self.proc.stdin is not None
        if surf.get_size() != (self.w, self.h):
            surf = pygame.transform.smoothscale(surf, (self.w, self.h))
        self.proc.stdin.write(pygame.image.tobytes(surf, "RGB"))
        self.count += 1

    def close(self) -> Path:
        if self.proc.stdin is not None:
            self.proc.stdin.close()
        rc = self.proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg failed ({rc}) for {self.out_mp4}")
        return self.out_mp4


def make_storyboard_strip(mp4_path: Path, out_jpg: Path, stamps: list[float] | None = None) -> Path:
    """Create a crisp 4x3 (12-frame) visual audit sheet across every beat of a Short."""
    from PIL import Image, ImageDraw
    _, _, _, dur = probe_video(mp4_path)
    if stamps is None:
        stamps = [round(dur * (i + 0.5) / 12.0, 2) for i in range(12)]
    tw, th = 270, 480
    cols, rows = 4, 3
    sheet = Image.new("RGB", (tw * cols, th * rows), (10, 12, 16))
    for idx, s in enumerate(stamps[:12]):
        s_cl = max(0.02, min(dur - 0.05, float(s)))
        raw = subprocess.run([
            ffmpeg_exe(), "-v", "error", "-ss", f"{s_cl:.3f}", "-i", str(mp4_path),
            "-frames:v", "1", "-vf", f"scale={tw}:{th}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ], capture_output=True, check=True).stdout
        im = Image.frombytes("RGB", (tw, th), raw) if len(raw) == tw * th * 3 else Image.new("RGB", (tw, th), (24, 12, 12))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, tw, 24), fill=(0, 0, 0))
        d.text((8, 5), f"#{idx + 1:02d}  t={s_cl:5.2f}s / {dur:.2f}s", fill=(252, 206, 98))
        r, c = divmod(idx, cols)
        sheet.paste(im, (c * tw, r * th))
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_jpg, quality=90)
    return out_jpg


# ---------------------------------------------------------------------------
# BPM-Locked Single-Spine Studio Audio Engine
# ---------------------------------------------------------------------------
class BarGrid:
    def __init__(self, bpm: float, beats_per_bar: float = 4.0):
        self.bpm = float(bpm)
        self.beats = float(beats_per_bar)
        self.beat_s = 60.0 / self.bpm
        self.bar_s = self.beat_s * self.beats

    def bar(self, b: float) -> float:
        return float(b) * self.bar_s

    def beat(self, bt: float) -> float:
        return float(bt) * self.beat_s


def new_mix(dur_s: float) -> np.ndarray:
    return np.zeros((2, max(1, int(round(dur_s * SR)))), dtype=np.float64)


def load_audio(path: str | Path) -> np.ndarray:
    key = str(Path(path).resolve())
    arr = _AUDIO_CACHE.get(key)
    if arr is None:
        raw = subprocess.run([
            ffmpeg_exe(), "-v", "error", "-i", key,
            "-ac", "2", "-ar", str(SR), "-f", "f32le", "-",
        ], capture_output=True, check=True).stdout
        arr = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).astype(np.float64).T
        _AUDIO_CACHE[key] = arr
    return arr


def load_norm(path: Path) -> np.ndarray | None:
    if not path.exists():
        return None
    arr = load_audio(path)
    pk = float(np.max(np.abs(arr))) if arr.size else 1.0
    return arr / pk if pk > 1e-6 else arr


def lowpass_hz(sig: np.ndarray, fc_hz: float, order: int = 2) -> np.ndarray:
    n = sig.shape[1]
    if n < 8:
        return sig.copy()
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    h = 1.0 / np.sqrt(1.0 + (freqs / max(40.0, fc_hz)) ** (2 * order))
    out = np.empty_like(sig)
    for c in range(sig.shape[0]):
        out[c] = np.fft.irfft(np.fft.rfft(sig[c]) * h, n=n)
    return out


def highpass_hz(sig: np.ndarray, fc_hz: float, order: int = 2) -> np.ndarray:
    n = sig.shape[1]
    if n < 8:
        return sig.copy()
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    safe = np.maximum(freqs, 1.0)
    h = 1.0 / np.sqrt(1.0 + (max(20.0, fc_hz) / safe) ** (2 * order))
    h[0] = 0.0
    out = np.empty_like(sig)
    for c in range(sig.shape[0]):
        out[c] = np.fft.irfft(np.fft.rfft(sig[c]) * h, n=n)
    return out


def bandpass_hz(sig: np.ndarray, lo: float, hi: float, order: int = 2) -> np.ndarray:
    return lowpass_hz(highpass_hz(sig, lo, order=order), hi, order=order)


def phone_eq(sig: np.ndarray) -> np.ndarray:
    """Authentic Eastern-Bloc copper landline filter (340-3100 Hz + warm saturation + hiss)."""
    y = bandpass_hz(sig, 340.0, 3100.0, order=2)
    pk = max(1e-6, float(np.max(np.abs(y))))
    y = np.tanh((y / pk) * 2.1) / np.tanh(2.1)
    rng = np.random.default_rng(2019)
    hiss = bandpass_hz(rng.standard_normal(y.shape) * 0.016, 650.0, 2600.0, order=1)
    return y * 0.92 + hiss


def add_clip(
    mix: np.ndarray,
    clip: np.ndarray,
    at_s: float,
    *,
    gain: float = 0.75,
    pan: float = 0.0,
    rate: float = 1.0,
    src_start: float = 0.0,
    src_dur: float | None = None,
    fade_in: float = 0.0,
    fade_out: float = 0.02,
) -> None:
    if clip.ndim == 1:
        clip = np.vstack([clip, clip])
    s0 = max(0, int(round(src_start * SR)))
    s1 = clip.shape[1] if src_dur is None else min(clip.shape[1], s0 + int(round(src_dur * SR)))
    seg = clip[:, s0:s1]
    if seg.shape[1] < 8:
        return
    if abs(rate - 1.0) > 1e-3:
        n_new = max(8, int(round(seg.shape[1] / rate)))
        idx = np.linspace(0.0, seg.shape[1] - 1, n_new)
        seg = np.vstack([
            np.interp(idx, np.arange(seg.shape[1]), seg[0]),
            np.interp(idx, np.arange(seg.shape[1]), seg[1]),
        ])
    else:
        seg = seg.copy()
    if fade_in > 0:
        nf = min(seg.shape[1], int(round(fade_in * SR)))
        seg[:, :nf] *= np.linspace(0.0, 1.0, nf)
    if fade_out > 0:
        nf = min(seg.shape[1], int(round(fade_out * SR)))
        seg[:, -nf:] *= np.linspace(1.0, 0.0, nf)
    ang = (clamp(pan, -1.0, 1.0) + 1.0) * math.pi * 0.25
    gl = gain * math.cos(ang) * 1.4142
    gr = gain * math.sin(ang) * 1.4142
    d0 = int(round(at_s * SR))
    if d0 >= mix.shape[1] or d0 + seg.shape[1] <= 0:
        return
    c0 = 0
    if d0 < 0:
        c0 = -d0
        d0 = 0
    k = min(mix.shape[1] - d0, seg.shape[1] - c0)
    if k > 0:
        mix[0, d0:d0 + k] += seg[0, c0:c0 + k] * gl
        mix[1, d0:d0 + k] += seg[1, c0:c0 + k] * gr


def slice_ost_bars(
    ost_name: str,
    grid: BarGrid,
    bar_slices: list[tuple[float, float]],
    *,
    xf_s: float = 0.015,
    fade_in: float = 0.03,
    fade_out: float = 0.9,
) -> np.ndarray:
    """Build one clean, bar-locked musical spine from an OST track (zero beat drift)."""
    src = load_audio(OST_DIR / ost_name)
    tot_bars = sum(b1 - b0 for b0, b1 in bar_slices)
    n_out = max(16, int(round(grid.bar(tot_bars) * SR)))
    out = np.zeros((2, n_out), dtype=np.float64)
    xf = int(round(xf_s * SR))
    cursor = 0
    for idx, (b0, b1) in enumerate(bar_slices):
        s0 = max(0, int(round(grid.bar(b0) * SR)))
        s1 = min(src.shape[1], int(round(grid.bar(b1) * SR)))
        seg_len = max(0, s1 - s0)
        pre = xf if (idx > 0 and s0 >= xf) else 0
        chunk = src[:, s0 - pre:s1].copy()
        if pre > 0 and cursor >= pre and chunk.shape[1] > pre:
            r = np.linspace(0.0, 1.0, pre)
            ov0 = cursor - pre
            ov_n = min(pre, n_out - ov0)
            out[:, ov0:ov0 + ov_n] = (
                out[:, ov0:ov0 + ov_n] * np.cos(r[:ov_n] * math.pi * 0.5)
                + chunk[:, :ov_n] * np.sin(r[:ov_n] * math.pi * 0.5)
            )
            body = chunk[:, pre:]
        else:
            body = chunk
        take = min(body.shape[1], n_out - cursor)
        if take > 0:
            out[:, cursor:cursor + take] = body[:, :take]
        cursor += seg_len
    if fade_in > 0:
        fi = min(n_out, int(round(fade_in * SR)))
        out[:, :fi] *= np.linspace(0.0, 1.0, fi)
    if fade_out > 0:
        fo = min(n_out, int(round(fade_out * SR)))
        out[:, -fo:] *= np.linspace(1.0, 0.0, fo)
    return out


def duck(mix: np.ndarray, t0: float, t1: float, *, depth: float = 0.24, ramp: float = 0.06) -> None:
    n = mix.shape[1]
    a = max(0, int(round((t0 - ramp) * SR)))
    b = max(a, int(round(t0 * SR)))
    c = min(n, max(b, int(round(t1 * SR))))
    d = min(n, c + int(round(ramp * 1.8 * SR)))
    if b > a:
        mix[:, a:b] *= np.linspace(1.0, depth, b - a)
    if c > b:
        mix[:, b:c] *= depth
    if d > c:
        mix[:, c:d] *= np.linspace(depth, 1.0, d - c)


def silence(mix: np.ndarray, t0: float, t1: float, fade: float = 0.025) -> None:
    a0 = max(0, int(round((t0 - fade) * SR)))
    a1 = max(a0, int(round(t0 * SR)))
    b0 = min(mix.shape[1], int(round(t1 * SR)))
    if a1 > a0:
        mix[:, a0:a1] *= np.linspace(1.0, 0.0, a1 - a0)
    if b0 > a1:
        mix[:, a1:b0] = 0.0


def add_sfx(mix: np.ndarray, name: str, at_s: float, *, gain: float = 0.72, pan: float = 0.0, rate: float = 1.0, max_dur: float | None = None, fade_in: float = 0.0, fade_out: float = 0.03) -> None:
    arr = load_norm(SFX_DIR / name)
    if arr is not None:
        add_clip(mix, arr, at_s, gain=gain, pan=pan, rate=rate, src_dur=max_dur, fade_in=fade_in, fade_out=fade_out)


def add_loop(mix: np.ndarray, name: str, t0: float, t1: float, *, gain: float = 0.22, fade: float = 0.2) -> None:
    arr = load_norm(SFX_DIR / name)
    if arr is None or t1 <= t0 + 0.04:
        return
    need = int(round((t1 - t0) * SR))
    tiled = np.tile(arr, (1, (need // max(1, arr.shape[1])) + 2))[:, :need]
    add_clip(mix, tiled, t0, gain=gain, fade_in=fade, fade_out=fade)


def _sfx_mod():
    t3 = str(ROOT / "tools" / "trailer3d")
    if t3 not in sys.path:
        sys.path.insert(0, t3)
    import sfx as X  # type: ignore
    return X


def studio_sfx(kind: str, variant: int = 0) -> np.ndarray:
    """Dry, punchy procedural cinema SFX built on tools/trailer3d/sfx.py."""
    key = f"{kind}_{variant}"
    hit = _STUDIO_SFX_CACHE.get(key)
    if hit is not None:
        return hit
    X = _sfx_mod()
    rng = np.random.default_rng(700 + variant * 59 + sum(ord(c) for c in kind))
    p = float(rng.uniform(0.94, 1.07))
    if kind == "rifle":
        n = int(0.42 * SR)
        th = X.sine(lambda t: 62 * p + 96 * p * np.exp(-t * 30), n) * X.env_exp(n, 0.056, 0.001)
        bk = X.band(rng.standard_normal(n), 140 * p, 2200 * p) * X.env_exp(n, 0.035, 0.0015)
        sn = X.band(rng.standard_normal(n), 1100, 5600) * X.env_exp(n, 0.009, 0.0008) * 0.58
        tl = X.band(rng.standard_normal(n), 120, 1300) * X.env_exp(n, 0.14, 0.012) * 0.34
        sig = X.norm(th * 1.35 + bk * 1.15 + sn + tl)
    elif kind == "shotgun":
        n = int(0.75 * SR)
        bm = X.sine(lambda t: 44 * p + 120 * np.exp(-t * 21), n) * X.env_exp(n, 0.12, 0.002)
        bl = X.band(rng.standard_normal(n), 110, 4400) * X.env_exp(n, 0.068, 0.002)
        sn = X.band(rng.standard_normal(n), 1600, 9200) * X.env_exp(n, 0.015) * 0.85
        tl = X.band(rng.standard_normal(n), 130, 1800) * X.env_exp(n, 0.25, 0.014) * 0.42
        sig = X.norm(bm * 1.4 + bl + sn + tl)
    elif kind == "sniper":
        n = int(1.10 * SR)
        wh = X.band(rng.standard_normal(n), 1600, 10400) * X.env_exp(n, 0.014, 0.001)
        pn = X.sine(lambda t: 50 + 170 * np.exp(-t * 32), n) * X.env_exp(n, 0.11, 0.001)
        ec = X.band(rng.standard_normal(n), 180, 2200) * X.env_exp(n, 0.42, 0.018) * 0.45
        sig = X.norm(wh * 1.15 + pn * 1.35 + ec)
    elif kind == "lmg":
        n = int(0.30 * SR)
        pn = X.sine(lambda t: 56 * p + 106 * p * np.exp(-t * 33), n) * X.env_exp(n, 0.050, 0.001)
        bd = X.band(rng.standard_normal(n), 120 * p, 1900 * p) * X.env_exp(n, 0.030, 0.0015)
        sn = X.band(rng.standard_normal(n), 950, 4800) * X.env_exp(n, 0.008, 0.0008) * 0.54
        sig = X.norm(pn * 1.3 + bd * 1.15 + sn)
    elif kind == "explosion":
        n = int(2.2 * SR)
        sub = X.sine(lambda t: 30 + 76 * np.exp(-t * 7.0), n) * X.env_exp(n, 0.52, 0.003)
        roar = X.band(rng.standard_normal(n), 40, 880) * X.env_exp(n, 0.48, 0.006)
        deb = X.band(rng.standard_normal(n), 950, 5600) * X.env_exp(n, 0.24, 0.012) * 0.55
        crk = X.band(rng.standard_normal(n), 1800, 9400) * X.env_exp(n, 0.016) * 0.85
        sig = X.norm(sub * 1.45 + roar + deb + crk)
    elif kind == "thwack":
        n = int(0.16 * SR)
        td = X.band(rng.standard_normal(n), 180, 1150) * X.env_exp(n, 0.022, 0.001)
        gr = X.band(rng.standard_normal(n), 1300, 3800) * X.env_exp(n, 0.014, 0.001) * 0.65
        sig = X.norm(td * 1.1 + gr)
    else:
        n = int(0.24 * SR)
        sig = X.norm(X.band(rng.standard_normal(n), 300, 3200) * X.env_exp(n, 0.04, 0.002))
    out = np.vstack([sig, sig])
    _STUDIO_SFX_CACHE[key] = out
    return out


def add_whoosh(mix: np.ndarray, at_s: float, *, dur: float = 0.24, gain: float = 0.34, pan: float = 0.0, seed: int = 11) -> None:
    n = max(32, int(round(dur * SR)))
    rng = np.random.default_rng(seed)
    t = np.linspace(0.0, 1.0, n)
    env = np.sin(math.pi * t) ** 1.35
    noise = rng.standard_normal(n)
    sig = bandpass_hz(np.vstack([noise, np.roll(noise, 11)]), 260.0, 3800.0, order=1) * env
    sig /= max(1e-6, float(np.max(np.abs(sig))))
    add_clip(mix, sig, at_s, gain=gain, pan=pan)


def add_riser(mix: np.ndarray, t0: float, dur: float, *, gain: float = 0.72, seed: int = 101) -> None:
    n = max(64, int(round(dur * SR)))
    u = np.linspace(0.0, 1.0, n)
    freq = 95.0 + 1680.0 * (u ** 2.6)
    phase = np.cumsum(2.0 * math.pi * freq / SR)
    tone = (np.sin(phase) * 0.52 + np.sin(phase * 1.5) * 0.24) * (u ** 1.85)
    rng = np.random.default_rng(seed)
    nz = rng.standard_normal(n)
    nz = bandpass_hz(np.vstack([nz, np.roll(nz, 15)]), 380.0, 4800.0, order=1) * (u ** 2.0) * 0.48
    env = np.sin(np.minimum(1.0, u / 0.96) * math.pi * 0.5)
    cut = min(n, int(0.015 * SR))
    env[-cut:] *= np.linspace(1.0, 0.0, cut)
    st = np.vstack([tone * env, tone * env]) * 0.55 + nz * env
    st /= max(1e-6, float(np.max(np.abs(st))))
    add_clip(mix, st, t0, gain=gain)


def add_boom(mix: np.ndarray, at_s: float, *, gain: float = 0.92, f0: float = 122.0, f1: float = 28.0, layer_rig: bool = True) -> None:
    n = int(round(1.05 * SR))
    t = np.arange(n, dtype=np.float64) / SR
    freqs = f0 * ((f1 / f0) ** np.minimum(1.0, t / 0.42))
    phase = 2.0 * math.pi * np.cumsum(freqs) / SR
    sub = np.sin(phase) * np.exp(-t * 3.9)
    rng = np.random.default_rng(77)
    sn = min(n, int(0.05 * SR))
    sub[:sn] += rng.standard_normal(sn) * np.exp(-np.arange(sn) / (0.011 * SR)) * 0.52
    sub /= max(1e-6, float(np.max(np.abs(sub))))
    add_clip(mix, np.vstack([sub, sub]), at_s, gain=gain)
    if layer_rig:
        add_sfx(mix, "rig_low_boom.ogg", at_s, gain=gain * 0.50, max_dur=1.3, fade_out=0.25)


def add_vinyl_stop(mix: np.ndarray, src: np.ndarray, src_start: float, at_s: float, *, dur: float = 0.52, gain: float = 0.85) -> None:
    s0 = max(0, int(round(src_start * SR)))
    n_out = max(16, int(round(dur * SR)))
    rates = np.linspace(1.0, 0.06, n_out) ** 1.38
    idx = np.clip(s0 + np.cumsum(rates), 0, src.shape[1] - 2)
    i0 = idx.astype(np.int64)
    frac = idx - i0
    env = np.linspace(1.0, 0.0, n_out) ** 0.72
    out = np.vstack([
        ((1.0 - frac) * src[0, i0] + frac * src[0, i0 + 1]) * env,
        ((1.0 - frac) * src[1, i0] + frac * src[1, i0 + 1]) * env,
    ])
    add_clip(mix, out, at_s, gain=gain)


def add_rotary_dial(mix: np.ndarray, digits: str, start_s: float, *, gain: float = 0.65) -> float:
    t_cur = start_s
    rng = np.random.default_rng(2019)
    for ch in digits:
        pulses = 10 if ch == "0" else int(ch)
        dur_p = min(0.46, 0.14 + pulses * 0.036)
        n = int(round(dur_p * SR))
        sig = np.zeros(n, dtype=np.float64)
        for p in range(pulses):
            pos = int(round((0.05 + p * (dur_p - 0.08) / max(1, pulses)) * SR))
            k = min(n - pos, int(0.012 * SR))
            if k > 0:
                tt = np.arange(k) / SR
                sig[pos:pos + k] += (np.sin(2.0 * math.pi * 1720 * tt) * 0.45 + rng.standard_normal(k) * 0.55) * np.exp(-tt * 310)
        sig += rng.standard_normal(n) * 0.032
        add_clip(mix, np.vstack([sig, sig]), t_cur, gain=gain)
        t_cur += dur_p + 0.07
    return t_cur


def add_glitch_burst(mix: np.ndarray, at_s: float, *, dur: float = 0.45, gain: float = 0.65, seed: int = 66) -> None:
    n = max(32, int(round(dur * SR)))
    rng = np.random.default_rng(seed)
    t = np.arange(n, dtype=np.float64) / SR
    stut = ((t * 26.0).astype(np.int64) % 2) * 0.72 + 0.28
    tone = np.sin(2.0 * math.pi * (840.0 + 380.0 * np.sign(np.sin(2.0 * math.pi * 17.0 * t))) * t)
    sig = (0.42 * tone + 0.58 * rng.standard_normal(n)) * stut * np.exp(-t * 1.45)
    sig /= max(1e-6, float(np.max(np.abs(sig))))
    add_clip(mix, np.vstack([sig, np.roll(sig, 140)]), at_s, gain=gain)


def add_heartbeat(mix: np.ndarray, t0: float, t1: float, *, bpm: float = 92.0, gain: float = 0.58) -> None:
    cur = t0
    step = 60.0 / bpm
    while cur < t1 - 0.14:
        add_boom(mix, cur, gain=gain, f0=68.0, f1=32.0, layer_rig=False)
        add_boom(mix, cur + 0.17, gain=gain * 0.52, f0=58.0, f1=30.0, layer_rig=False)
        cur += step


def add_foley_json(mix: np.ndarray, foley_path: Path, *, at_s: float, src_start: float = 0.0, src_dur: float = 5.0, weapon: str = "pistol", gain: float = 0.78, seed: int = 42) -> int:
    if not foley_path.exists():
        return 0
    data = json.loads(foley_path.read_text(encoding="utf-8"))
    events = data.get("events", [])
    rng = np.random.default_rng(seed)
    count = 0
    for ev in events:
        t_ev = float(ev["t"])
        if t_ev < src_start or t_ev > src_start + src_dur:
            continue
        dst_t = at_s + (t_ev - src_start)
        kind = ev.get("kind", "")
        pan = float(rng.uniform(-0.22, 0.22))
        rate = float(rng.uniform(0.95, 1.06))
        if kind in ("shot", "player_shot"):
            if weapon == "pistol":
                add_sfx(mix, "m8_pistol_shot.ogg", dst_t, gain=gain, pan=pan, rate=rate, max_dur=0.45)
            elif weapon == "suppressed":
                add_sfx(mix, "gunshot_suppressed.ogg", dst_t, gain=gain, pan=pan, rate=rate, max_dur=0.42)
            else:
                add_clip(mix, studio_sfx("rifle", count), dst_t, gain=gain, pan=pan, rate=rate)
            count += 1
        elif kind == "hit":
            add_clip(mix, studio_sfx("thwack", count), dst_t + 0.015, gain=gain * 0.52, pan=pan)
            count += 1
        elif kind == "kill":
            add_sfx(mix, "m6_headshot.ogg", dst_t, gain=gain * 0.64, max_dur=0.35)
            add_sfx(mix, "m6_body_thud.ogg", dst_t + 0.14, gain=gain * 0.45, pan=pan, max_dur=0.4)
            count += 1
        elif kind == "reload":
            add_sfx(mix, "reload.ogg", dst_t, gain=gain * 0.62, max_dur=1.1)
            count += 1
    return count


def master_wav(mix: np.ndarray, out_wav: Path, *, target_rms_db: float = -14.8, ceiling_db: float = -2.4) -> Path:
    """Clean studio phone-optimized mastering with safe -1.8 dB AAC true-peak headroom."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    y = highpass_hz(mix, 34.0, order=2)
    # Gentle presence shelf at 3.2 kHz for crisp phone-speaker speech & foley cut
    hi = bandpass_hz(y, 2100.0, 6800.0, order=1)
    y = y + hi * 0.22

    rms = float(np.sqrt(np.mean(y ** 2))) + 1e-9
    target_rms = 10.0 ** (target_rms_db / 20.0)
    ceiling = 10.0 ** (ceiling_db / 20.0)
    y = y * (target_rms / rms)

    drive = 1.40
    y = np.tanh(y * drive) / np.tanh(drive)
    pk = float(np.max(np.abs(y))) + 1e-9
    if pk > ceiling:
        y = y * (ceiling / pk)
    else:
        y = y * min(ceiling / pk, 1.25)

    pcm = (np.clip(y.T, -0.999, 0.999) * 32767.0).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    return out_wav
