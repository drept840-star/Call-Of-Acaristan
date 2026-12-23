"""itch_page_art_3d.py - Render custom GL 3D Itch.io page background & header banner.

Produces matched "Winter Streetlamp / Sodium Noir" page art using the game's
actual OpenGL 3.3 renderer (`engine3d.gl.GLRenderer`) and `Jersey15-Regular.ttf`:

  - `bg_1920x1080.png`      Full-screen fixed page background framed specifically
                            around Itch.io's centered 960 px content column:
                            sodium streetlamp + warm snow pool in the left wing
                            (0..25%), deep dark #070B16 indigo fog across the
                            center column (25..75%), and distant border
                            checkpoint + boxcars + faint red beacon in the
                            right wing (75..100%).
  - `banner_960x260.png`    Header banner (exact 960 px column width) + 2x HiDPI
  - `banner_1920x520.png`   version with crisp hard-pixel Jersey 15 title.

Usage:
    python tools/itch_page_art_3d.py
"""
from __future__ import annotations

import argparse
import math
import os
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
TOOLS = ROOT / "tools"
for p in (str(SRC), str(TOOLS)):
    if p not in sys.path:
        sys.path.insert(0, p)

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("ACARISTAN_RENDERER", "gl")
os.environ.setdefault("ACA_SHADER_UPGRADE", "1")

import numpy as np
import pygame

from cutscenes import m6fx3d as _fx
from engine3d.core import Light, Mesh, box, prism, quad_xz, rot_y, rot_z, v_norm, v_sub
from engine3d.gl import GLRenderer, gl_info
from engine3d.textures import tex
from itch_cover_3d import (
    BEACON_RED,
    BONE_SUB,
    BONE_WHITE,
    FONT_JERSEY,
    SODIUM_CORE,
    SODIUM_WARM,
    _build_streetlamp,
    _make_cover_lut,
    _render_crisp_tracked,
)

DEFAULT_OUT = ROOT / "outputs" / "itch_io"

# Outer page hex #070B16 -> (7, 11, 22) so the background melts seamlessly
# into Itch.io's BG color on ultrawide monitors and tall scrolls.
OUTER_BG = (7, 11, 22)
FOG_BG = (9, 15, 32)
SKY_TOP_BG = (3, 6, 16)
SKY_BOT_BG = (10, 18, 38)


def _build_wide_border_env(pole_x: float, pole_z: float, cp_x: float = 9.2, cp_z: float = 22.5):
    """Wide panoramic snowy border strip designed specifically for the left and
    right side margins outside Itch.io's centered 960 px column."""
    m = Mesh()

    snow_base = tex("snow", like=(118, 134, 168))
    snow_bank = tex("snow", like=(134, 150, 184))
    road_trod = tex("snow_trod", like=(88, 102, 132))
    conc_post = tex("concrete", like=(54, 62, 78))
    fence_iron = (24, 30, 44)

    # Wide snow plain spanning the full 16:9 frustum
    m.add(quad_xz(-36.0, -8.0, 36.0, 60.0, 0.0, snow_base, seg=28))

    # Left-side snowy road edge curving slightly inward under the streetlamp
    for i in range(18):
        za = -4.0 + i * 2.5
        zb = za + 2.5
        xa = -4.2 + 0.08 * za
        xb = -4.2 + 0.08 * zb
        hw = 2.1
        m.face([(xa - hw, 0.012, za), (xb - hw, 0.012, zb),
                (xb + hw, 0.012, zb), (xa + hw, 0.012, za)], road_trod, 1)

    # Left margin receding border fence posts (in the left wing behind the streetlamp)
    for k in range(1, 9):
        fz = 7.5 + k * 3.4
        fx = -7.0 + 0.06 * fz
        if math.hypot(fx - pole_x, fz - pole_z) < 1.6:
            continue
        m.add(box(0.11, 1.50, 0.11, conc_post, center=(fx, 0.75, fz)))
        m.add(box(0.05, 0.30, 0.05, fence_iron), m=rot_z(24), t=(fx + 0.07, 1.58, fz))

    # Right wing: border checkpoint booth, striped gate posts, dark freight boxcars,
    # and one crisp distant red beacon!
    m.add(box(3.0, 2.45, 2.6, tex("concrete", like=(34, 42, 58)), center=(cp_x, 1.22, cp_z)))
    m.add(box(3.3, 0.18, 2.9, (22, 28, 42), center=(cp_x, 2.50, cp_z)))
    m.add(box(3.2, 0.08, 2.8, snow_bank, center=(cp_x, 2.62, cp_z)))
    # Very faint dim amber booth window
    m.add(box(0.70, 0.30, 0.05, (92, 58, 28), center=(cp_x - 0.35, 1.48, cp_z - 1.32), emissive=True))

    # Striped border gate arm reaching left of the booth
    m.add(box(0.24, 1.25, 0.24, (38, 44, 58), center=(cp_x - 4.4, 0.62, cp_z - 0.6)))
    m.add(box(0.24, 1.20, 0.24, (38, 44, 58), center=(cp_x - 1.7, 0.60, cp_z - 0.6)))
    for s in range(5):
        bx = (cp_x - 4.2) + s * 0.56
        bcol = (116, 30, 30) if s % 2 == 0 else (146, 152, 166)
        m.add(box(0.52, 0.11, 0.08, bcol, center=(bx, 1.00, cp_z - 0.6)))

    # Red checkpoint beacon on top of the right-wing booth
    bcn_x, bcn_y, bcn_z = cp_x - 1.05, 2.92, cp_z - 1.22
    m.add(box(0.07, 0.36, 0.07, fence_iron, center=(bcn_x, bcn_y - 0.18, bcn_z)))
    m.add(box(0.16, 0.18, 0.16, BEACON_RED, center=(bcn_x, bcn_y, bcn_z), emissive=True))
    beacon_pos = (bcn_x, bcn_y, bcn_z)

    # Freight boxcar + industrial concrete tower silhouettes on the far right wing
    m.add(box(3.2, 3.2, 11.0, tex("boxcar", like=(24, 30, 46)), center=(cp_x + 4.4, 1.95, cp_z + 3.2)),
          m=rot_y(-10))
    m.add(box(3.3, 0.10, 11.1, snow_bank, center=(cp_x + 4.4, 3.58, cp_z + 3.2)), m=rot_y(-10))
    # Right-side receding border bollards along the right wing snow
    for k in range(1, 6):
        fz = 8.0 + k * 2.8
        fx = 6.2 + 0.12 * fz
        m.add(box(0.10, 1.35, 0.10, conc_post, center=(fx, 0.68, fz)))

    # Low distant dark valley ridge spanning the horizon
    ridge = prism([(-42.0, 0.0), (-20.0, 2.2), (-4.0, 1.2), (10.0, 2.4),
                   (26.0, 3.0), (46.0, 0.0)], 8.0, (10, 16, 32), z0=38.0)
    m.add(ridge)
    return m, beacon_pos


def _build_wing_snow(bulb_pos, cam_pos, seed: int = 88):
    """Subtle snow streaks concentrated in the left sodium cone and right indigo wing."""
    rng = random.Random(seed)
    segs = []
    bx, by, bz = bulb_pos

    # Left-wing golden streaks inside the streetlamp cone
    for i in range(44):
        frac = rng.uniform(0.06, 0.92)
        y = by - 0.15 - frac * (by - 0.25)
        spread = 0.28 + frac * 1.95
        axis_x = bx + 0.25 * frac
        axis_z = bz - 0.55 * frac
        x = axis_x + rng.uniform(-spread, spread)
        z = axis_z + rng.uniform(-spread * 0.85, spread * 0.85)
        if math.hypot(x - cam_pos[0], z - cam_pos[2]) < 2.2:
            continue
        r_cone = math.hypot(x - axis_x, z - axis_z) / max(0.32, 0.40 + frac * 1.55)
        k = max(0.0, 1.0 - r_cone * 0.85)
        if k < 0.12:
            continue
        ln = rng.uniform(0.07, 0.16)
        p0 = (x, y, z)
        p1 = (x + ln * 1.20, y - ln * 0.50, z - ln * 0.10)
        segs.append((p0, p1, (int(210 + 45 * k), int(152 + 72 * k), int(76 + 68 * k), int(70 + 120 * k)), 1))

    # Right-wing sparse icy blue flakes drifting across the cold checkpoint air
    for _ in range(32):
        x = rng.uniform(3.2, 10.5)
        y = rng.uniform(0.25, 3.2)
        z = rng.uniform(2.0, 16.0)
        ln = rng.uniform(0.07, 0.15)
        p0 = (x, y, z)
        p1 = (x + ln * 1.22, y - ln * 0.48, z - ln * 0.10)
        segs.append((p0, p1, (124, 152, 206, 68), 1))

    return segs


def _fade_edges_to_bg(surf: pygame.Surface, bg_rgb=OUTER_BG):
    """Smoothly fade bottom, top, left, and right outer edges into OUTER_BG
    (#070B16) so 90% zoom, 1440p, or ultrawide monitors never show a seam."""
    w, h = surf.get_size()
    arr = pygame.surfarray.pixels3d(surf).astype(np.float32)  # (W, H, 3)
    bg = np.array(bg_rgb, dtype=np.float32)[None, None, :]

    y = np.linspace(0.0, 1.0, h, dtype=np.float32)
    bot_k = np.clip((y - 0.80) / 0.20, 0.0, 1.0) ** 1.5
    top_k = np.clip((0.10 - y) / 0.10, 0.0, 1.0) ** 1.6 * 0.70

    x = np.linspace(0.0, 1.0, w, dtype=np.float32)
    left_k = np.clip((0.06 - x) / 0.06, 0.0, 1.0) ** 1.5
    right_k = np.clip((x - 0.90) / 0.10, 0.0, 1.0) ** 1.5
    mid_k = np.clip(1.0 - np.abs(x - 0.5) / 0.24, 0.0, 1.0) ** 1.8 * 0.40

    ky = np.maximum(bot_k, top_k)[None, :]
    kx = np.maximum(np.maximum(left_k, right_k), mid_k)[:, None]
    k = 1.0 - (1.0 - kx) * (1.0 - ky)
    out = arr * (1.0 - k[:, :, None]) + bg * k[:, :, None]
    np.clip(np.rint(out), 0, 255, out=out)
    pygame.surfarray.blit_array(surf, out.astype(np.uint8))


def render_page_background(width: int = 1920, height: int = 1080) -> pygame.Surface:
    """Render the 1920x1080 fixed GL 3D Itch.io background."""
    pygame.init()
    r = GLRenderer(width, height, fog=FOG_BG, fog_start=5.5, fog_end=29.0)
    r.hdr = True
    r.light_cap = 16
    r.light_albedo = True
    r.light_gain = 1.95
    r.glitter = 0.95
    r.post_quality_cap = 3
    r.bloom_cap = 3
    r.ssao_taps_cap = 12
    r.vol_cap = 16
    r.aa_cap = 1

    r.light = Light(
        direction=(0.45, 0.72, -0.52),
        ambient=0.13,
        diffuse=0.11,
        sky=0.06,
        tint=(0.40, 0.58, 1.02),
    )

    # Tall streetlamp firmly inside the LEFT wing (screen x ~ 12-16%)
    # and checkpoint + red beacon firmly inside the RIGHT wing (screen x ~ 84-88%)
    # so both sit clearly outside Itch.io's centered 960 px column!
    pole_x, pole_z = -6.05, 5.20
    head_y = 3.85
    arm_dx, arm_dz = 1.05, -0.25

    env_mesh, beacon_pos = _build_wide_border_env(pole_x, pole_z, cp_x=13.2, cp_z=22.5)
    lamp_mesh, bulb_pos = _build_streetlamp(pole_x, pole_z, head_y=head_y,
                                            arm_dx=arm_dx, arm_dz=arm_dz)
    r.bake(env_mesh, tag="bg_env")
    r.bake(lamp_mesh, tag="bg_lamp")

    # Wide atmospheric framing centered on the dark valley between left lamp & right checkpoint
    eye = (0.0, 1.35, -6.4)
    tgt = (0.0, 1.55, 6.0)
    r.set_camera(eye, tgt, fov=60.0, roll=0.0)

    r.begin()
    r.fog_exp = True
    r.macro_weather = 1.0
    r.snow_accum = 0.60
    r.volumetrics = 0.52
    r.height_fog = (0.046, 0.0, 2.0, (9, 17, 38))
    r.fog_scatter = None

    _fx.night_sky(
        r, r.surface, 12000,
        top=SKY_TOP_BG, bot=SKY_BOT_BG,
        stars=20, moon=False, clouds=2,
        sodium=None, mist=(8, 15, 36),
        seed=91, star_cut=0.60, gpu=True,
    )

    spot_target = (pole_x + 1.45, 0.0, pole_z - 0.85)
    spot_dir = v_norm(v_sub(spot_target, bulb_pos))
    r.set_lights([
        {
            "pos": (bulb_pos[0], bulb_pos[1] - 0.05, bulb_pos[2]),
            "color": (255, 152, 40),
            "intensity": 4.6,
            "range": 13.5,
            "kind": "spot",
            "dir": spot_dir,
            "cone": math.cos(math.radians(31.0)),
            "shadow": True,
        },
        {
            "pos": (beacon_pos[0], beacon_pos[1] - 0.1, beacon_pos[2] - 0.3),
            "color": BEACON_RED,
            "intensity": 1.3,
            "range": 5.0,
            "kind": "point",
        },
    ])

    r.set_pools([
        {
            "pos": (bulb_pos[0] + 0.35, bulb_pos[1], bulb_pos[2] - 0.55),
            "range": 6.4,
            "color": (255, 118, 20),
            "hot": (255, 204, 92),
            "intensity": 2.35,
        },
    ])

    r.add_static()

    lamp_halo = _fx.glow(
        SODIUM_WARM, 1.65, t=12000, flicker=0.0, seed=1,
        core=SODIUM_CORE, intensity=0.90, max_px=130,
    )
    lamp_halo.light_soft = True
    r.add_sprite((bulb_pos[0], bulb_pos[1] - 0.05, bulb_pos[2]), lamp_halo, layer=_fx.FX_LAYER)

    shaft = _fx.light_shaft(
        SODIUM_WARM, height_m=3.6, top_m=0.38, bot_m=1.95,
        t=12000, seed=1, intensity=0.14, tilt=0.0,
    )
    shaft.light_soft = True
    r.add_sprite((bulb_pos[0], bulb_pos[1] - 0.08, bulb_pos[2]), shaft, layer=_fx.FX_LAYER)

    bcn_halo = _fx.glow(
        BEACON_RED, 0.72, t=12000, flicker=0.0, seed=7,
        core=(255, 124, 112), intensity=0.78, max_px=34,
    )
    bcn_halo.light_soft = True
    r.add_sprite(beacon_pos, bcn_halo, layer=_fx.FX_LAYER)

    r.add_lines3d(_build_wing_snow(bulb_pos, eye), layer=4, depth_test=True)

    gpu_items, cpu_items = r._sprites.partition(r._items)
    print(f"BG GL queue: gpu_items={len(gpu_items)}, cpu_items={len(cpu_items)}")
    for label, pt in (("Left lamp", bulb_pos), ("Right beacon", beacon_pos)):
        q = r.project(pt)
        if q:
            print(f"  {label:14s}: px=({q[0]:6.1f}, {q[1]:6.1f})  pct=({100*q[0]/width:4.1f}%, {100*q[1]/height:4.1f}%)")

    out = pygame.Surface((width, height))
    r.flush_to(
        out,
        post={
            "bloom": 0.40,
            "bloom_knee": 0.80,
            "lut": _make_cover_lut(),
            "vignette": 0.28,
            "vig_mode": 2,
            "grain": 0.07,
            "grain_seed": 77,
            "dither_step": 0,
        },
    )
    r.release()
    _fade_edges_to_bg(out, OUTER_BG)
    return out


def render_header_banner(width: int = 1920, height: int = 520) -> pygame.Surface:
    """Render a wide GL 3D header banner for Itch.io's 960 px column top with
    crisp Jersey 15 typography and subtle sodium/red horizon anchors."""
    pygame.init()
    pygame.font.init()

    r = GLRenderer(width, height, fog=(10, 18, 40), fog_start=6.0, fog_end=30.0)
    r.hdr = True
    r.light_cap = 16
    r.light_albedo = True
    r.light_gain = 1.95
    r.glitter = 0.85
    r.post_quality_cap = 3
    r.bloom_cap = 3
    r.ssao_taps_cap = 12
    r.vol_cap = 16
    r.aa_cap = 1

    r.light = Light(
        direction=(0.45, 0.72, -0.52),
        ambient=0.13,
        diffuse=0.11,
        sky=0.06,
        tint=(0.40, 0.58, 1.02),
    )

    pole_x, pole_z = -5.4, 5.8
    env_mesh, beacon_pos = _build_wide_border_env(pole_x, pole_z)
    lamp_mesh, bulb_pos = _build_streetlamp(pole_x, pole_z, head_y=3.15, arm_dx=0.95, arm_dz=-0.25)
    r.bake(env_mesh, tag="ban_env")
    r.bake(lamp_mesh, tag="ban_lamp")

    eye = (0.0, 1.50, -5.8)
    tgt = (0.0, 2.05, 6.0)
    r.set_camera(eye, tgt, fov=58.0, roll=0.0)

    r.begin()
    r.fog_exp = True
    r.macro_weather = 1.0
    r.volumetrics = 0.45
    r.height_fog = (0.044, 0.0, 2.2, (10, 18, 40))
    r.fog_scatter = None

    _fx.night_sky(
        r, r.surface, 12000,
        top=(4, 8, 20), bot=(11, 20, 44),
        stars=18, moon=False, clouds=2,
        sodium=None, mist=(9, 16, 38),
        seed=53, star_cut=0.55, gpu=True,
    )

    spot_dir = v_norm(v_sub((pole_x + 1.1, 0.0, pole_z - 0.5), bulb_pos))
    r.set_lights([
        {
            "pos": (bulb_pos[0], bulb_pos[1] - 0.05, bulb_pos[2]),
            "color": (255, 152, 40),
            "intensity": 4.2,
            "range": 12.0,
            "kind": "spot",
            "dir": spot_dir,
            "cone": math.cos(math.radians(30.0)),
            "shadow": True,
        },
    ])
    r.add_static()

    lamp_halo = _fx.glow(
        SODIUM_WARM, 1.5, t=12000, flicker=0.0, seed=1,
        core=SODIUM_CORE, intensity=0.88, max_px=115,
    )
    lamp_halo.light_soft = True
    r.add_sprite((bulb_pos[0], bulb_pos[1] - 0.05, bulb_pos[2]), lamp_halo, layer=_fx.FX_LAYER)

    bcn_halo = _fx.glow(
        BEACON_RED, 0.72, t=12000, flicker=0.0, seed=7,
        core=(255, 124, 112), intensity=0.82, max_px=34,
    )
    bcn_halo.light_soft = True
    r.add_sprite(beacon_pos, bcn_halo, layer=_fx.FX_LAYER)

    out = pygame.Surface((width, height))
    r.flush_to(
        out,
        post={
            "bloom": 0.40,
            "bloom_knee": 0.80,
            "lut": _make_cover_lut(),
            "vignette": 0.36,
            "vig_mode": 2,
            "grain": 0.07,
            "grain_seed": 31,
            "dither_step": 0,
        },
    )
    r.release()

    # Soft bottom fade into the #0D1220 content column so the banner flows right into the page
    arr = pygame.surfarray.pixels3d(out).astype(np.float32)
    y = np.linspace(0.0, 1.0, height, dtype=np.float32)
    bot_k = np.clip((y - 0.76) / 0.24, 0.0, 1.0) ** 1.5
    col_bg = np.array((13, 18, 32), dtype=np.float32)[None, None, :]
    out_arr = arr * (1.0 - bot_k[None, :, None]) + col_bg * bot_k[None, :, None]
    np.clip(np.rint(out_arr), 0, 255, out=out_arr)
    pygame.surfarray.blit_array(out, out_arr.astype(np.uint8))

    return out


def render_transparent_banner(width: int = 960, height: int = 210) -> pygame.Surface:
    """Clean transparent-background Jersey 15 wordmark banner so there is zero
    box seam and zero duplicate streetlamp/beacon against bg_1920x1080.png."""
    pygame.init()
    pygame.font.init()
    surf = pygame.Surface((width, height), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))
    _stamp_banner_title(surf)
    return surf


def _stamp_banner_title(surf: pygame.Surface):
    """Stamp crisp hard-pixel Jersey 15 CALL OF ACARISTAN + subtle amber rule."""
    w, h = surf.get_size()
    k = w / 960.0

    sz_top = max(14, int(round(32 * k)))
    sz_main = max(32, int(round(104 * k)))
    f_top = pygame.font.Font(str(FONT_JERSEY), sz_top)
    f_main = pygame.font.Font(str(FONT_JERSEY), sz_main)

    sh_t = max(1, int(round(2 * k)))
    sh_m = max(2, int(round(4 * k)))
    trk_t = max(2, int(round(7 * k)))
    trk_m = max(1, int(round(3 * k)))

    s_top_sh = _render_crisp_tracked(f_top, "CALL OF", (2, 5, 14), tracking=trk_t)
    s_top = _render_crisp_tracked(f_top, "CALL OF", BONE_SUB, tracking=trk_t)
    s_main_sh = _render_crisp_tracked(f_main, "ACARISTAN", (2, 5, 14), tracking=trk_m)
    s_main = _render_crisp_tracked(f_main, "ACARISTAN", BONE_WHITE, tracking=trk_m)

    y_top = int(round(h * 0.14))
    x_top = (w - s_top.get_width()) // 2
    surf.blit(s_top_sh, (x_top + sh_t, y_top + sh_t))
    surf.blit(s_top, (x_top, y_top))

    y_main = y_top + int(round(sz_top * 0.82))
    x_main = (w - s_main.get_width()) // 2
    surf.blit(s_main_sh, (x_main + sh_m, y_main + sh_m))
    surf.blit(s_main, (x_main, y_main))

    # Crisp 2 px sodium-amber hairline rule beneath the wordmark
    rule_w = int(round(s_main.get_width() * 0.44))
    rule_h = max(1, int(round(2 * k)))
    rule_y = y_main + s_main.get_height() + int(round(8 * k))
    pygame.draw.rect(surf, (232, 142, 42), ((w - rule_w) // 2, rule_y, rule_w, rule_h))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Render GL 3D Itch.io background & banner")
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT))
    args = ap.parse_args(argv)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    info = gl_info()
    if not info.get("available"):
        raise RuntimeError(f"GL 3.3 required: {info}")

    bg = render_page_background(1920, 1080)
    p_bg = out_dir / "bg_1920x1080.png"
    pygame.image.save(bg, str(p_bg))

    # Clean transparent wordmark banners (no duplicate lamp/beacon, zero edge seam!)
    ban_lo = render_transparent_banner(960, 210)
    p_ban_lo = out_dir / "banner_960x260.png"
    pygame.image.save(ban_lo, str(p_ban_lo))

    ban_hi = render_transparent_banner(1920, 420)
    p_ban_hi = out_dir / "banner_1920x520.png"
    pygame.image.save(ban_hi, str(p_ban_hi))

    print("Wrote:")
    for p in (p_bg, p_ban_lo, p_ban_hi):
        print(f"  {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
