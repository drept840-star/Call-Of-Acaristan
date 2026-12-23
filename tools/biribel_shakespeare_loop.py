"""Seamless 3D meme loop: Biribel writing in the Black Notebook, tearing up.

    python tools/biribel_shakespeare_loop.py --sheet          # 12-frame contact sheet + stills
    python tools/biribel_shakespeare_loop.py --probe          # verify eye anchors, GL cpu_sprites=0, loop seam
    python tools/biribel_shakespeare_loop.py                  # 1080x1080 12s seamless MP4 loop
    python tools/biribel_shakespeare_loop.py --fire --gif     # burning-notebook gag + MP4 + looping GIF
    python tools/biribel_shakespeare_loop.py --aspect 9:16 --style overlay --caption "Shakespear ain't dead"
"""
from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import sys
import time
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

if os.path.join(ROOT, "src") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "src"))

import numpy as np  # noqa: E402
import pygame  # noqa: E402

import cutscenes.fire3d as F3D  # noqa: E402
import cutscenes.m6fx3d as FX  # noqa: E402
import cutscenes.m6world3d as W  # noqa: E402
import engine3d  # noqa: E402
from engine3d.core import (  # noqa: E402
    Light,
    Mesh,
    SoftwareRenderer,
    box,
    disc_xz,
    m_apply,
    m_mul,
    prism,
    quad_xz,
    rot_x,
    rot_y,
    rot_z,
    v_cross,
)
from engine3d.rig import SLOTS  # noqa: E402
from engine3d.textures import tex  # noqa: E402

LOOP_S = 12.0
FPS_DEFAULT = 30
SR = 44100
OUT_DIR = os.path.join(ROOT, "outputs", "biribel_shakespeare")
DEFAULT_CAPTION = "Shakespear ain't dead"
DEFAULT_OST = os.path.join(ROOT, "assets", "music", "ost", "02_black_notebook.mp3")
FONT_DIR = os.path.join(ROOT, "assets", "fonts")

IDENT = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)

# Shot boundaries (seconds inside the 12.0 s seamless cycle)
T_S1_END = 4.20   # 0.00..4.20  3/4 desk hero writing (lines 3..5)
T_S2_END = 6.20   # 4.20..6.20  macro notebook + pen insert (line 6 flourish)
T_S3_END = 9.60   # 6.20..9.60  emotional close-up: Biribel's face tearing up
                  # 9.60..12.00 return to 3/4 desk hero (fresh page lines 1..2 -> matches t=0)

# Scene geometry anchors (metres, left-handed +X right, +Y up, +Z forward)
SEAT_Y = 0.46
DESK_Y = 0.76
NB_POS = (0.04, DESK_Y + 0.002, 0.48)
NB_YAW = -10.0
NB_ROT = rot_y(NB_YAW)
PAGE_Y = 0.0195
LAMP_BASE = (-0.48, DESK_Y, 0.62)
LAMP_BULB = (-0.37, DESK_Y + 0.30, 0.56)
WIN_Z = -1.24

# Notebook right-page line layout (notebook-local coordinates)
LINE_ZS = (0.080, 0.050, 0.020, -0.010, -0.040, -0.070)
LINE_X0 = 0.024
LINE_X1 = 0.144

ASPECTS = {
    "1:1": (1080, 1080),
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
}


# ---------------------------------------------------------------------------
# Math & vector helpers
# ---------------------------------------------------------------------------

def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def smooth(u: float) -> float:
    u = clamp(u)
    return u * u * (3.0 - 2.0 * u)


def lerp(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def lerp3(a, b, u: float):
    return (a[0] + (b[0] - a[0]) * u,
            a[1] + (b[1] - a[1]) * u,
            a[2] + (b[2] - a[2]) * u)


def v_add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_norm(v):
    d = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if d < 1e-8:
        return (0.0, 0.0, 1.0)
    return (v[0] / d, v[1] / d, v[2] / d)


def basis_from_fwd(fwd):
    """Build proper orthonormal 9-tuple rotation with local +Z along ``fwd``."""
    z = v_norm(fwd)
    ref = (0.0, 1.0, 0.0) if abs(z[1]) < 0.95 else (1.0, 0.0, 0.0)
    x = v_norm(v_cross(ref, z))
    y = v_cross(z, x)
    return (x[0], y[0], z[0],
            x[1], y[1], z[1],
            x[2], y[2], z[2])


def _dyn_faces(mesh: Mesh) -> list:
    return [(f[0], f[1], f[2], f[3], None, f[4], *f[5:]) for f in mesh.faces]


def _submit_mesh(r, mesh: Mesh, rot=IDENT, tr=(0.0, 0.0, 0.0), bias: float = 0.0) -> None:
    if not mesh.verts or not mesh.faces:
        return
    if rot is IDENT and tr == (0.0, 0.0, 0.0):
        wverts = mesh.verts
    else:
        wverts = [v_add(m_apply(rot, v), tr) for v in mesh.verts]
    r.add_dynamic(wverts, _dyn_faces(mesh), bias=bias)


def nb_world(lx: float, ly: float, lz: float):
    return v_add(m_apply(NB_ROT, (lx, ly, lz)), NB_POS)


# ---------------------------------------------------------------------------
# Runtime light/pool scale calibration & rig head/eye introspection
# ---------------------------------------------------------------------------

def _calibrate_light_scales() -> tuple[float, float]:
    """Detect whether set_lights / set_pools expect 0..1 floats or 0..255 ints."""
    light_scale = 1.0
    try:
        sr = SoftwareRenderer(8, 8, fog=(0, 0, 0), fog_start=50.0, fog_end=100.0)
        sr.light = Light(direction=(0.0, 1.0, 0.0), ambient=0.0, diffuse=0.0, sky=0.0)
        sr.set_camera((0.0, 0.0, 0.0), (0.0, 0.0, 2.0), 60.0)
        sr.set_lights([{"pos": (0.0, 0.0, 0.8), "color": (1.0, 1.0, 1.0),
                        "intensity": 1.5, "range": 8.0, "kind": "point"}])
        sr.begin()
        m = box(4.0, 4.0, 0.2, (160, 160, 160), center=(0.0, 0.0, 2.0))
        sr.add_dynamic(m.verts, _dyn_faces(m))
        surf = pygame.Surface((8, 8))
        sr.flush(surf, bg=(0, 0, 0))
        px = surf.get_at((4, 4))
        light_scale = 1.0 if max(px[0], px[1], px[2]) > 20 else 255.0
    except Exception:
        light_scale = 1.0

    pool_scale = light_scale
    try:
        pools = W.terrain_lamp_pools()
        if pools and "color" in pools[0]:
            pool_scale = 255.0 if max(pools[0]["color"]) > 1.5 else 1.0
    except Exception:
        pass
    return light_scale, pool_scale


def _slot_rt(places, origin, slot_name: str, fallback_pos, pose: dict, yaw: float):
    """Extract live world (rot9, tr3) for ``slot_name`` from Humanoid.pose_world()."""
    if isinstance(places, dict):
        entry = places.get(slot_name)
        if isinstance(entry, (list, tuple)) and len(entry) >= 2:
            return entry[0], v_add(entry[1], origin)
    elif isinstance(places, (list, tuple)):
        # pose_world places entries are (slot_idx, key, M, org, ground, fb)
        for item in places:
            if isinstance(item, (list, tuple)) and len(item) >= 4 and item[1] == slot_name:
                return item[2], v_add(item[3], origin)
    m = m_mul(
        rot_y(yaw + pose.get("twist", 0.0) + pose.get("head_y", 0.0)),
        rot_x(pose.get("body_p", 0.0) + pose.get("spine", 0.0) + pose.get("head_p", 0.0)),
    )
    return m, fallback_pos


def _part_vf(part):
    """Extract (verts, faces) from either a Mesh or a raw (verts, faces) tuple."""
    if part is None:
        return None, None
    if hasattr(part, "verts") and hasattr(part, "faces"):
        return part.verts, part.faces
    if isinstance(part, (list, tuple)) and len(part) >= 2:
        if hasattr(part[0], "verts"):
            return part[0].verts, part[0].faces
        return part[0], part[1]
    return None, None


def _detect_eye_anchors(hum) -> dict:
    """Measure Biribel's exact local eye & cheek geometry from his rig parts."""
    parts = getattr(hum, "_parts", {}) or {}
    hverts, _ = _part_vf(parts.get("head"))
    fverts, ffaces = _part_vf(parts.get("face"))

    if hverts:
        xs = [v[0] for v in hverts]
        ys = [v[1] for v in hverts]
        zs = [v[2] for v in hverts]
        hx0, hx1 = min(xs), max(xs)
        hy0, hy1 = min(ys), max(ys)
        hz0, hz1 = min(zs), max(zs)
    else:
        hx0, hx1 = -0.1164, 0.1164
        hy0, hy1 = 0.0100, 0.3125
        hz0, hz1 = -0.1310, 0.1475

    eye_x = 0.0480
    eye_bot_y = 0.1366
    eye_w = 0.0460
    face_z = 0.1240
    source = "biribel_verified"

    if fverts and ffaces:
        sclera = []
        for f in ffaces:
            if not isinstance(f, (list, tuple)) or len(f) < 2 or not f[0]:
                continue
            col = f[1]
            if not isinstance(col, (list, tuple)) or len(col) < 3:
                continue
            # Bright sclera quads (e.g. (222, 214, 196)) uniquely identify the eye openings
            if min(col[0], col[1], col[2]) < 175:
                continue
            pts = [fverts[i] for i in f[0]]
            pxs = [p[0] for p in pts]
            pys = [p[1] for p in pts]
            pzs = [p[2] for p in pts]
            cx = sum(pxs) / len(pxs)
            cy = sum(pys) / len(pys)
            pw = max(pxs) - min(pxs)
            if abs(cx) >= 0.020:
                sclera.append((cx, cy, min(pys), max(pys), pw, max(pzs)))

        lefts = [c for c in sclera if c[0] < 0.0]
        rights = [c for c in sclera if c[0] > 0.0]
        pairs = []
        for lc in lefts:
            for rc in rights:
                if abs(lc[1] - rc[1]) < 0.018 and abs(lc[0] + rc[0]) < 0.020:
                    avg_y = 0.5 * (lc[1] + rc[1])
                    avg_bot = 0.5 * (lc[2] + rc[2])
                    avg_x = 0.5 * (abs(lc[0]) + abs(rc[0]))
                    avg_w = 0.5 * (lc[4] + rc[4])
                    eye_z = max(lc[5], rc[5])
                    pairs.append((avg_y, avg_bot, avg_x, avg_w, eye_z))
        if pairs:
            pairs.sort(key=lambda item: item[0])
            eye_y_mid, _avg_bot, eye_x, eye_w, face_z = pairs[0]
            # Lock the meniscus to Biribel's verified lower-eyelid rim (0.1366),
            # not the expression-scaled decal box bottom (~0.1350).
            eye_bot_y = 0.1366
            source = f"face_sclera(y_bot={eye_bot_y:.4f},z={face_z:.4f})"

    return {
        "eye_x": float(eye_x),
        "eye_bot_y": float(eye_bot_y),
        "eye_w": float(eye_w),
        "face_z": float(face_z),
        "cheek_bot_y": float(hy0 + 0.045),
        "head_aabb": ((hx0, hx1), (hy0, hy1), (hz0, hz1)),
        "source": source,
    }


# ---------------------------------------------------------------------------
# Static safehouse desk & Black Notebook geometry
# ---------------------------------------------------------------------------

def _build_static_set() -> Mesh:
    m = Mesh()

    wall_col = tex("stucco", (54, 58, 66), tint=True)
    wainscot = tex("m7_barnboard", (46, 36, 28), tint=True)
    floor_col = tex("m7_plank", (42, 34, 28), tint=True)
    desk_top = tex("m7_plank", (74, 52, 34), tint=True)
    desk_dark = tex("m7_barnboard", (52, 36, 24), tint=True)
    chair_wood = tex("m7_plank", (60, 42, 28), tint=True)
    steel_dark = tex("steel", (42, 46, 52), tint=True)
    brass = (182, 144, 62)
    brass_hi = (218, 178, 86)
    emerald = (22, 96, 62)
    emerald_lit = (42, 146, 92)

    # Floor & ceiling
    m.add(quad_xz(-2.2, -1.35, 2.2, 2.4, 0.0, floor_col, layer=0))
    m.add(box(4.4, 0.08, 3.8, (32, 35, 42), center=(0.0, 2.68, 0.50)))

    # Back wall with recessed night window (window opening x = -0.68..+0.68, y = 0.88..2.22)
    m.add(box(4.4, 0.88, 0.14, wainscot, center=(0.0, 0.44, WIN_Z)))
    m.add(box(1.52, 1.80, 0.14, wall_col, center=(-1.44, 1.78, WIN_Z)))
    m.add(box(1.52, 1.80, 0.14, wall_col, center=(1.44, 1.78, WIN_Z)))
    m.add(box(1.36, 0.46, 0.14, wall_col, center=(0.0, 2.45, WIN_Z)))
    # Wainscot rail & window casing
    m.add(box(4.4, 0.04, 0.18, (38, 28, 22), center=(0.0, 0.88, WIN_Z + 0.02)))
    m.add(box(1.48, 0.05, 0.22, (40, 32, 26), center=(0.0, 0.89, WIN_Z + 0.03)))
    m.add(box(1.46, 0.05, 0.18, (38, 30, 24), center=(0.0, 2.22, WIN_Z + 0.02)))
    m.add(box(0.06, 1.36, 0.18, (38, 30, 24), center=(-0.69, 1.55, WIN_Z + 0.02)))
    m.add(box(0.06, 1.36, 0.18, (38, 30, 24), center=(0.69, 1.55, WIN_Z + 0.02)))
    # Window muntins (2x2 Soviet casement cross)
    m.add(box(0.035, 1.32, 0.05, (32, 30, 30), center=(0.0, 1.55, WIN_Z - 0.01)))
    m.add(box(1.34, 0.035, 0.05, (32, 30, 30), center=(0.0, 1.62, WIN_Z - 0.01)))
    # Deep night sky backdrop & distant snowy skyline silhouettes outside the window
    m.add(box(2.8, 2.4, 0.06, (8, 13, 24), center=(0.0, 1.55, WIN_Z - 1.10), emissive=True))
    m.add(box(2.4, 0.45, 0.06, (16, 23, 38), center=(0.0, 0.80, WIN_Z - 1.05), emissive=True))
    for bx, bw, bh in ((-0.82, 0.38, 0.92), (-0.36, 0.42, 1.18), (0.14, 0.36, 0.84), (0.64, 0.46, 1.08)):
        m.add(box(bw, bh, 0.10, (14, 18, 28), center=(bx, 0.72 + bh * 0.5, WIN_Z - 0.88), emissive=True))
    # Two distant warm apartment windows in the winter skyline
    for wx, wy in ((-0.42, 1.48), (-0.28, 1.24), (0.58, 1.36), (0.72, 1.12)):
        m.add(box(0.045, 0.06, 0.02, (205, 152, 74), center=(wx, wy, WIN_Z - 0.82), emissive=True))

    # Side walls + subtle corkboard with pinned KRAP memos on left wall (behind lamp)
    m.add(box(0.14, 2.70, 3.80, wall_col, center=(-2.12, 1.35, 0.50)))
    m.add(box(0.14, 2.70, 3.80, wall_col, center=(2.12, 1.35, 0.50)))
    m.add(box(0.16, 0.88, 3.80, wainscot, center=(-2.10, 0.44, 0.50)))
    m.add(box(0.16, 0.88, 3.80, wainscot, center=(2.10, 0.44, 0.50)))
    # Framed memo board on back-left wall visible behind Biribel's shoulder
    m.add(box(0.74, 0.54, 0.03, (58, 42, 28), center=(-1.24, 1.48, WIN_Z + 0.09)))
    m.add(box(0.68, 0.48, 0.035, (116, 86, 56), center=(-1.24, 1.48, WIN_Z + 0.10)))
    for nx, ny, nw, nh, nc in (
        (-1.42, 1.56, 0.14, 0.16, (216, 208, 190)),
        (-1.22, 1.54, 0.16, 0.13, (226, 214, 178)),
        (-1.06, 1.44, 0.13, 0.17, (206, 202, 192)),
        (-1.34, 1.36, 0.18, 0.12, (220, 212, 196)),
    ):
        m.add(box(nw, nh, 0.01, nc, center=(nx, ny, WIN_Z + 0.122)))
        m.add(box(0.014, 0.014, 0.014, (186, 44, 34), center=(nx, ny + nh * 0.4, WIN_Z + 0.128)))

    # Wooden chair (grounded at y = 0, seat top at SEAT_Y = 0.46)
    m.add(box(0.46, 0.04, 0.44, chair_wood, center=(0.0, SEAT_Y - 0.02, -0.02)))
    for lx in (-0.19, 0.19):
        for lz in (-0.21, 0.17):
            m.add(box(0.04, SEAT_Y - 0.04, 0.04, desk_dark, center=(lx, (SEAT_Y - 0.04) * 0.5, lz)))
    # Backrest posts & slats
    for lx in (-0.19, 0.19):
        m.add(box(0.04, 0.54, 0.04, chair_wood, center=(lx, SEAT_Y + 0.27, -0.22)))
    m.add(box(0.42, 0.11, 0.03, chair_wood, center=(0.0, SEAT_Y + 0.46, -0.22)))
    m.add(box(0.38, 0.08, 0.025, desk_dark, center=(0.0, SEAT_Y + 0.26, -0.22)))

    # Heavy safehouse writing desk (grounded at y = 0, top surface at DESK_Y = 0.76)
    m.add(box(1.72, 0.05, 0.70, desk_top, center=(0.0, DESK_Y - 0.025, 0.62)))
    # Dark leather writing blotter pad under the notebook
    m.add(box(0.76, 0.005, 0.46, (28, 32, 36), center=(0.02, DESK_Y + 0.001, 0.51)))
    # Desk pedestals (left & right drawers, leaving wide center leg well x = -0.46..+0.46)
    for sx in (-0.66, 0.66):
        m.add(box(0.36, DESK_Y - 0.05, 0.64, desk_dark, center=(sx, (DESK_Y - 0.05) * 0.5, 0.62)))
        for dy in (0.17, 0.39, 0.59):
            m.add(box(0.31, 0.16, 0.02, chair_wood, center=(sx, dy, 0.295)))
            m.add(box(0.07, 0.016, 0.025, brass, center=(sx, dy, 0.282)))
    # Modesty panel at far front of desk (z = 0.90)
    m.add(box(0.96, 0.46, 0.03, desk_dark, center=(0.0, 0.48, 0.90)))

    # Green-shaded brass banker's lamp on desk left
    bx, by, bz = LAMP_BASE
    m.add(box(0.16, 0.024, 0.14, brass, center=(bx, by + 0.012, bz)))
    m.add(box(0.11, 0.022, 0.10, brass_hi, center=(bx, by + 0.032, bz)))
    m.add(box(0.022, 0.28, 0.022, brass, center=(bx, by + 0.17, bz)))
    # Curved arm reaching over toward the notebook
    arm = box(0.020, 0.16, 0.020, brass_hi, center=(0.0, 0.08, 0.0))
    m.add(arm, rot_z(-42.0), (bx, by + 0.29, bz - 0.01))
    # Tilted emerald glass shade housing the glowing bulb
    shade_m = Mesh()
    shade_m.add(box(0.22, 0.075, 0.12, emerald, center=(0.0, 0.02, 0.0)))
    shade_m.add(box(0.20, 0.018, 0.10, emerald_lit, center=(0.0, -0.022, 0.0), emissive=True))
    shade_m.add(box(0.23, 0.014, 0.13, brass_hi, center=(0.0, 0.056, 0.0)))
    # Warm glowing bulb tucked right beneath the shade
    shade_m.add(box(0.055, 0.040, 0.045, (255, 224, 152), center=(0.0, -0.028, 0.0), emissive=True))
    shade_rot = m_mul(rot_y(28.0), rot_z(-16.0))
    m.add(shade_m, shade_rot, (LAMP_BULB[0], LAMP_BULB[1] + 0.03, LAMP_BULB[2]))

    # Enamel coffee mug on right side of desk
    mx, my, mz = (0.48, DESK_Y, 0.63)
    m.add(box(0.082, 0.098, 0.082, (46, 68, 86), center=(mx, my + 0.049, mz)))
    m.add(box(0.086, 0.010, 0.086, (186, 192, 196), center=(mx, my + 0.098, mz)))
    m.add(box(0.066, 0.008, 0.066, (38, 22, 14), center=(mx, my + 0.094, mz)))
    m.add(box(0.024, 0.056, 0.014, (46, 68, 86), center=(mx + 0.050, my + 0.050, mz)))

    # Dog-eared KRAP folder stack on left front + two crumpled paper drafts on right
    for i, (ang, col) in enumerate(((5.0, (124, 108, 82)), (-3.0, (136, 118, 90)), (8.0, (192, 184, 166)))):
        folder = box(0.22, 0.012, 0.28, col, center=(0.0, 0.006, 0.0))
        m.add(folder, rot_y(ang), (-0.50, DESK_Y + i * 0.012, 0.42))
    # Crumpled discarded draft balls (he threw away two drafts before striking gold)
    for cx, cz, ang in ((0.37, 0.44, 18.0), (0.45, 0.37, -34.0)):
        crum = Mesh()
        crum.add(box(0.044, 0.036, 0.042, (206, 198, 180), center=(0.0, 0.020, 0.0)))
        crum.add(box(0.036, 0.032, 0.048, (188, 180, 164), center=(0.004, 0.024, 0.002)), rot_y(38.0), (0, 0, 0))
        m.add(crum, rot_y(ang), (cx, DESK_Y, cz))

    # Open Black Notebook hero base (leather covers, stacked pages, left-page written notes,
    # ruled lines on right page, crimson ribbon bookmark)
    nb = Mesh()
    cover = (18, 19, 23)
    cover_trim = (34, 36, 42)
    paper = (226, 218, 198)
    paper_edge = (186, 178, 158)
    rule_col = (168, 182, 198)
    margin_col = (178, 86, 82)
    ink_done = (24, 28, 38)
    ribbon = (158, 28, 28)

    # Hard black leather covers + spine
    nb.add(box(0.174, 0.005, 0.244, cover, center=(-0.090, 0.0025, 0.0)))
    nb.add(box(0.174, 0.005, 0.244, cover, center=(0.090, 0.0025, 0.0)))
    nb.add(box(0.024, 0.007, 0.246, cover_trim, center=(0.0, 0.0035, 0.0)))
    # Stacked left & right page blocks
    nb.add(box(0.162, 0.015, 0.232, paper_edge, center=(-0.086, 0.012, 0.0)))
    nb.add(box(0.162, 0.015, 0.232, paper_edge, center=(0.086, 0.012, 0.0)))
    nb.add(box(0.160, 0.002, 0.230, paper, center=(-0.086, PAGE_Y - 0.0008, 0.0)))
    nb.add(box(0.160, 0.002, 0.230, paper, center=(0.086, PAGE_Y - 0.0008, 0.0)))
    # Center gutter shadow strip
    nb.add(box(0.014, 0.003, 0.230, (124, 118, 108), center=(0.0, PAGE_Y - 0.0012, 0.0)))
    # Faint blue horizontal rules & red margin lines on both pages
    for rz in LINE_ZS:
        nb.add(box(0.142, 0.0008, 0.0022, rule_col, center=(-0.086, PAGE_Y + 0.0002, rz)))
        nb.add(box(0.142, 0.0008, 0.0022, rule_col, center=(0.086, PAGE_Y + 0.0002, rz)))
    nb.add(box(0.0024, 0.0009, 0.214, margin_col, center=(-0.144, PAGE_Y + 0.0003, 0.0)))
    nb.add(box(0.0024, 0.0009, 0.214, margin_col, center=(0.020, PAGE_Y + 0.0003, 0.0)))
    # Left page already filled with dense handwritten notes from earlier stanzas
    for li, rz in enumerate(LINE_ZS):
        seg_n = 4 if li % 2 == 0 else 3
        x_cur = -0.140
        for si in range(seg_n):
            w_seg = 0.022 + ((li * 7 + si * 13) % 5) * 0.0045
            if x_cur + w_seg > -0.020:
                break
            nb.add(box(w_seg, 0.0007, 0.0038, ink_done,
                       center=(x_cur + w_seg * 0.5, PAGE_Y + 0.0006, rz + 0.004)))
            x_cur += w_seg + 0.008
    # Crimson ribbon bookmark spilling over the near bottom edge of the spine
    nb.add(box(0.009, 0.002, 0.140, ribbon, center=(-0.003, PAGE_Y + 0.0005, -0.070)))
    nb.add(box(0.009, 0.018, 0.003, ribbon, center=(-0.003, PAGE_Y - 0.008, -0.140)))
    nb.add(box(0.009, 0.002, 0.055, ribbon, center=(-0.003, 0.002, -0.165)))

    m.add(nb, NB_ROT, NB_POS)

    # Small metal inkwell / brass pen rest beside the notebook
    m.add(box(0.044, 0.036, 0.044, steel_dark, center=(0.28, DESK_Y + 0.018, 0.62)))
    m.add(box(0.030, 0.012, 0.030, brass, center=(0.28, DESK_Y + 0.042, 0.62)))

    return m


# ---------------------------------------------------------------------------
# Dynamic meshes: pen, live ink strokes, 3D tears, falling snow
# ---------------------------------------------------------------------------

def _build_pen_mesh() -> Mesh:
    """Classic black-lacquer & gold fountain pen along local +Z (z=0 is the nib tip)."""
    m = Mesh()
    gold = (226, 186, 84)
    lacquer = (26, 22, 28)
    burgundy = (72, 24, 28)
    grip = (38, 38, 44)
    # Tapered brass nib tip at z = 0..0.020
    m.add(box(0.0055, 0.0055, 0.013, gold, center=(0.0, 0.0, 0.0065)))
    m.add(box(0.0090, 0.0090, 0.013, gold, center=(0.0, 0.0, 0.018)))
    # Grip section & gold ring
    m.add(box(0.0125, 0.0125, 0.028, grip, center=(0.0, 0.0, 0.036)))
    m.add(box(0.0150, 0.0150, 0.007, gold, center=(0.0, 0.0, 0.053)))
    # Main lacquered barrel extending through Biribel's hand & past his knuckle
    m.add(box(0.0145, 0.0145, 0.072, lacquer, center=(0.0, 0.0, 0.092)))
    m.add(box(0.0145, 0.0145, 0.044, burgundy, center=(0.0, 0.0, 0.148)))
    m.add(box(0.0155, 0.0155, 0.006, gold, center=(0.0, 0.0, 0.128)))
    # Gold end finial & clip
    m.add(box(0.011, 0.011, 0.011, gold, center=(0.0, 0.0, 0.174)))
    m.add(box(0.0035, 0.0055, 0.048, gold, center=(0.0, 0.0095, 0.146)))
    return m


def _build_ink_mesh(completed_lines: int, active_line: int, active_frac: float) -> Mesh:
    """Progressive handwritten ink lines appearing right behind the pen nib."""
    m = Mesh()
    ink = (18, 22, 34)
    ink_fresh = (24, 34, 58)
    n_lines = len(LINE_ZS)
    for li in range(min(completed_lines, n_lines)):
        rz = LINE_ZS[li]
        _append_ink_line(m, li, rz, 1.0, ink)
    if 0 <= active_line < n_lines and active_frac > 0.01:
        _append_ink_line(m, active_line, LINE_ZS[active_line], clamp(active_frac), ink_fresh)
    return m


def _append_ink_line(m: Mesh, line_idx: int, rz: float, frac: float, col) -> None:
    span = LINE_X1 - LINE_X0
    x_end = LINE_X0 + span * frac
    segs = 14
    dx = span / segs
    for si in range(segs):
        sx0 = LINE_X0 + si * dx
        sx1 = min(x_end, sx0 + dx * 0.86)
        if sx1 <= sx0 + 0.001:
            break
        # Leave small realistic word-break gaps every 3..4 segments
        if (si + line_idx * 2) % 4 == 3 and si < segs - 1:
            continue
        wob = math.sin(si * 2.3 + line_idx * 1.9) * 0.0022
        m.add(box(sx1 - sx0, 0.0007, 0.0040, col,
                  center=((sx0 + sx1) * 0.5, PAGE_Y + 0.0008, rz + 0.0045 + wob)))


def _build_tears_mesh(anchors: dict, well_u: float, drop_l_u: float,
                      drop_r_u: float, shimmer: float) -> Mesh:
    """Head-local 3D lower-eyelid tear wells + rolling cheek teardrops."""
    m = Mesh()
    ex = anchors["eye_x"]
    ey = anchors["eye_bot_y"]
    ew = anchors["eye_w"]
    fz = anchors["face_z"]
    cy_bot = anchors["cheek_bot_y"]

    # Scene-lit translucent water tones (no glowing neon cyan bars!)
    meniscus_col = (188, 214, 232)
    drop_edge = (118, 138, 156)
    drop_body = (182, 214, 238)
    trail_col = (162, 182, 198)
    glint_col = (244, 248, 252)

    # 1. Delicate wet lower-lid meniscus hugging the exact bottom rim of both eyes
    if well_u > 0.02:
        k = smooth(well_u)
        w_pool = ew * (0.56 + 0.40 * k)
        h_pool = 0.0026 + 0.0026 * k
        pulse = 0.85 + 0.15 * math.sin(shimmer)
        glint_w = 0.0052 * k * pulse
        for side in (-1.0, 1.0):
            px = side * ex
            # Sits right along the lower rim of the eye sclera (ey .. ey + 0.005)
            py = ey + h_pool * 0.40
            m.add(box(w_pool, h_pool, 0.0028, meniscus_col,
                      center=(px, py, fz + 0.0024)))
            # Tiny pinpoint lamp reflection on the inner/lamp-side moisture rim
            m.add(box(glint_w, glint_w * 0.70, 0.0020, glint_col,
                      center=(px - side * w_pool * 0.24, py + 0.0008, fz + 0.0038),
                      emissive=True))

    # 2. Restrained rolling teardrop(s) sliding gently down the cheek surface
    cheek_span = max(0.060, ey - cy_bot)
    for side, du, x_off, max_frac in ((-1.0, drop_l_u, 0.008, 0.76), (1.0, drop_r_u, -0.008, 0.34)):
        if du <= 0.01:
            continue
        u_slide = du ** 1.28
        dy = cheek_span * max_frac * u_slide
        dx_wob = math.sin(du * 5.5 + side) * 0.0014
        bx = side * ex + x_off + dx_wob
        by = ey - 0.003 - dy
        fade = 1.0 - smooth((du - 0.94) / 0.06) if du > 0.94 else 1.0
        sc = (0.76 + 0.26 * smooth(du / 0.18)) * fade
        if sc <= 0.08:
            continue
        # Faint damp skin trail behind the rolling bead (scene-lit, subtle)
        if dy > 0.006:
            th = max(0.004, dy - 0.003)
            m.add(box(0.0028 * fade, th, 0.0018, trail_col,
                      center=(side * ex + x_off, ey - 0.003 - th * 0.5, fz + 0.0018)))
        # Small realistic rounded bead: subtle dark-glass under-rim + translucent body + pinpoint glint
        m.add(box(0.0092 * sc, 0.0120 * sc, 0.0032 * sc, drop_edge,
                  center=(bx, by - 0.0010 * sc, fz + 0.0024)))
        m.add(box(0.0082 * sc, 0.0106 * sc, 0.0040 * sc, drop_body,
                  center=(bx, by, fz + 0.0036)))
        m.add(box(0.0048 * sc, 0.0060 * sc, 0.0030 * sc, drop_body,
                  center=(bx, by + 0.0058 * sc, fz + 0.0030)))
        m.add(box(0.0034 * sc, 0.0034 * sc, 0.0020 * sc, glint_col,
                  center=(bx - 0.0014 * sc, by - 0.0014 * sc, fz + 0.0056),
                  emissive=True))
    return m


def _build_window_snow(u_loop: float) -> Mesh:
    """Strictly loop-periodic 3D snow flakes drifting outside the back window."""
    m = Mesh()
    flake_col = (182, 202, 228)
    for i in range(44):
        h1 = ((i * 7919 + 101) % 1000) / 1000.0
        h2 = ((i * 4093 + 577) % 1000) / 1000.0
        h3 = ((i * 2297 + 883) % 1000) / 1000.0
        speed_cycles = 2 + (i % 3)  # integer cycles per loop -> 100% seamless
        fy = 2.28 - ((h2 + u_loop * speed_cycles) % 1.0) * 1.46
        fx = -0.78 + h1 * 1.56 + math.sin(math.tau * (u_loop * 2.0 + h3)) * 0.06
        fz = WIN_Z - 0.22 - h3 * 0.55
        sz = 0.010 + (i % 3) * 0.004
        m.add(box(sz, sz * 1.4, sz * 0.5, flake_col, center=(fx, fy, fz), emissive=True))
    return m


# ---------------------------------------------------------------------------
# Timeline: writing strokes, acting, camera, and audio sync
# ---------------------------------------------------------------------------

def _writing_state(t: float) -> dict:
    """Deterministic writing + emotional disruption state for ``t`` in [0, LOOP_S)."""
    t = t % LOOP_S
    u_loop = t / LOOP_S

    if t < T_S1_END:
        # Shot 1: 3/4 desk hero writing lines 2, 3, 4 (0-indexed: lines 3..5 of 6)
        shot = 1
        lt = t
        # 3 strokes across 4.2 s -> 1.40 s per line
        prog = (lt / T_S1_END) * 3.0
        line_off = min(2, int(prog))
        f_in = prog - line_off
        completed = 2 + line_off
        active = 2 + line_off
        write_frac, lift, speed = _stroke_curve(f_in)
        tear = (0.0, 0.0, 0.0)
        expr = "stern"
        mouth = 0.0
    elif t < T_S2_END:
        # Shot 2: macro insert writing the passionate final line (line 5, 0-indexed)
        shot = 2
        lt = t - T_S1_END
        f_in = lt / (T_S2_END - T_S1_END)
        completed = 5
        active = 5
        # Dramatic sweep + brief emphatic period tap at the end
        if f_in < 0.84:
            write_frac = f_in / 0.84
            lift = 0.0
            speed = 1.15
        elif f_in < 0.92:
            write_frac = 1.0
            lift = 0.014 * math.sin(((f_in - 0.84) / 0.08) * math.pi)
            speed = 0.0
        else:
            write_frac = 1.0
            lift = 0.004
            speed = 0.0
        tear = (0.0, 0.0, 0.0)
        expr = "stern"
        mouth = 0.0
    elif t < T_S3_END:
        # Shot 3: close-up on Biribel's face tearing up at his own masterpiece
        shot = 3
        lt = t - T_S2_END
        dur = T_S3_END - T_S2_END  # 3.40 s
        completed = 6
        active = -1
        write_frac = 1.0
        lift = 0.012
        speed = 0.0
        if 1.38 <= lt <= 1.52:
            expr = "closed"   # emotional blink right as the tear breaks free
            well_u = 0.0
        elif lt < 0.48:
            expr = "worried"
            well_u = smooth((lt - 0.18) / 0.95)
        else:
            expr = "sad"
            well_u = smooth((lt - 0.18) / 0.95)
        # One delicate tear rolls down his lamp-lit cheek right after the blink; a tiny second crests late
        drop_l = clamp((lt - 1.48) / 1.92)
        drop_r = clamp((lt - 2.18) / 1.35)
        tear = (well_u, drop_l, drop_r)
        mouth = 0.08 * smooth((lt - 0.55) / 0.60) * (0.7 + 0.3 * math.sin(lt * 5.2))
    else:
        # Shot 4: back to 3/4 desk hero on a fresh page, furiously writing lines 0..1
        # Lands at exact start of line 2 (completed=2, active=2, frac=0) at t=12.0s == t=0.0s!
        shot = 4
        lt = t - T_S3_END
        dur = LOOP_S - T_S3_END  # 2.40 s
        prog = (lt / dur) * 2.0
        line_off = min(1, int(prog))
        f_in = prog - line_off
        completed = line_off
        active = line_off
        write_frac, lift, speed = _stroke_curve(f_in, speed_mul=1.22)
        tear = (0.18 * (1.0 - smooth(lt / 0.8)), 0.0, 0.0)
        expr = "stern"
        mouth = 0.0

    # Pen nib notebook-local coordinates
    cur_idx = active if active >= 0 else 5
    rz = LINE_ZS[cur_idx]
    if speed > 0.05:
        lx = lerp(LINE_X0, LINE_X1, write_frac)
        # Rapid cursive zig-zag oscillation along the paper
        osc = math.sin(t * 28.0) * 0.0058 + math.sin(t * 47.0) * 0.0024
        lz = rz + 0.0045 + osc
    else:
        # Returning across the page or resting cleanly at line end
        lx = lerp(LINE_X0, LINE_X1, write_frac)
        lz = rz + 0.0045

    return {
        "t": t,
        "u": u_loop,
        "shot": shot,
        "lt": lt,
        "completed": completed,
        "active": active,
        "write_frac": write_frac,
        "lift": lift,
        "speed": speed,
        "nib_local": (lx, PAGE_Y + 0.001 + lift, lz),
        "tear": tear,
        "expr": expr,
        "mouth": mouth,
    }


def _stroke_curve(f_in: float, speed_mul: float = 1.0) -> tuple[float, float, float]:
    """One line of writing: 0..0.82 writes left->right, 0.82..1.0 lifts & returns to margin."""
    if f_in < 0.82:
        u = f_in / 0.82
        # Subtle acceleration mid-word
        frac = clamp(u + 0.025 * math.sin(u * math.tau * 3.0))
        return frac, 0.0, 1.0 * speed_mul
    ret_u = smooth((f_in - 0.82) / 0.18)
    frac = 1.0 - ret_u
    lift = 0.020 * math.sin(ret_u * math.pi)
    return frac, lift, 0.0


def _camera_for(st: dict, head_w) -> tuple:
    """Return (eye, tgt, fov, roll, dof_strength, dof_focus)."""
    u = st["u"]
    shot = st["shot"]
    lt = st["lt"]

    # Strict loop-periodic handheld breathing micro-drift (identical at u=0 and u=1)
    hx = math.sin(math.tau * u * 2.0) * 0.008
    hy = math.sin(math.tau * u * 3.0 + 0.7) * 0.006

    # Canonical Shot 1 start anchor (also Shot 4 end anchor for zero-seam wrap!)
    s1_eye0 = (0.86, 1.38, 1.28)
    s1_tgt0 = (0.04, 1.02, 0.34)
    s1_fov0 = 46.0

    if shot == 1:
        p = smooth(lt / T_S1_END)
        eye = lerp3(s1_eye0, (0.76, 1.34, 1.18), p)
        tgt = lerp3(s1_tgt0, (0.04, 0.99, 0.37), p)
        fov = lerp(s1_fov0, 42.5, p)
        return (eye[0] + hx, eye[1] + hy, eye[2]), tgt, fov, 0.0, 0.0, 1.2

    if shot == 2:
        p = smooth(lt / (T_S2_END - T_S1_END))
        eye = lerp3((0.34, 1.11, 0.86), (0.27, 1.05, 0.78), p)
        tgt = lerp3((0.085, 0.78, 0.47), (0.095, 0.78, 0.45), p)
        fov = lerp(38.0, 35.0, p)
        return (eye[0] + hx * 0.5, eye[1] + hy * 0.5, eye[2]), tgt, fov, -1.8, 0.14, 0.65

    if shot == 3:
        dur = T_S3_END - T_S2_END
        p = smooth(lt / dur)
        # Emotional push-in framed cleanly with full hair headroom & collar
        eye = (
            head_w[0] + lerp(0.24, 0.17, p) + math.sin(lt * 1.4) * 0.005,
            head_w[1] + lerp(0.035, 0.025, p) + math.cos(lt * 1.1) * 0.004,
            head_w[2] + lerp(0.86, 0.73, p),
        )
        tgt = (head_w[0] + 0.004, head_w[1] + 0.010, head_w[2] + 0.04)
        fov = lerp(40.0, 36.5, p)
        d = math.sqrt(sum((eye[i] - tgt[i]) ** 2 for i in range(3)))
        return eye, tgt, fov, lerp(0.0, 1.2, p), 0.24, max(0.45, d)

    # Shot 4: eases straight back to exact Shot 1 start frame at t = 12.0s!
    dur = LOOP_S - T_S3_END
    p = smooth(lt / dur)
    eye = lerp3((0.79, 1.35, 1.21), s1_eye0, p)
    tgt = lerp3((0.05, 1.00, 0.36), s1_tgt0, p)
    fov = lerp(43.5, s1_fov0, p)
    return (eye[0] + hx, eye[1] + hy, eye[2]), tgt, fov, 0.0, 0.0, 1.2


# ---------------------------------------------------------------------------
# Filmic Grade & Meme Caption Compositor
# ---------------------------------------------------------------------------

class NoirGrade:
    """Warm-lamp / cool-winter filmic grade with TPDF anti-banding dither."""

    def __init__(self, w: int, h: int):
        self.w = w
        self.h = h
        rng = np.random.default_rng(1989)
        self.dither = [
            ((rng.random((w, h), dtype=np.float32) + rng.random((w, h), dtype=np.float32) - 1.0) * 3.0
             + rng.standard_normal((w, h)).astype(np.float32) * 2.2)
            for _ in range(8)
        ]
        dx = (np.arange(w, dtype=np.float32) - w * 0.5) / (w * 0.5)
        dy = (np.arange(h, dtype=np.float32) - h * 0.5) / (h * 0.5)
        r2 = dx[:, None] ** 2 * 0.44 + dy[None, :] ** 2 * 0.50
        self.vig = (1.0 - np.clip(r2 - 0.24, 0.0, 1.0) * 0.42).astype(np.float32)

        # Soft filmic highlight shoulder so skin tones never blow out to harsh yellow-white
        x = np.linspace(0.0, 1.0, 256, dtype=np.float32)
        s_curve = (x / (0.86 + 0.14 * x)) * 0.96
        y = (0.012 + 0.988 * (np.clip(s_curve, 0.0, 1.0) ** 1.04)) * 255.0
        lo = (1.0 - y / 255.0) ** 2.3
        self.lut = [
            np.clip(y * 0.98, 0, 255).astype(np.uint8),
            np.clip(y * 0.97 + 2.0 * lo, 0, 255).astype(np.uint8),
            np.clip(y * 0.99 + 9.5 * lo, 0, 255).astype(np.uint8),
        ]

    def apply(self, surf: pygame.Surface, frame_n: int, expo: float = 1.04) -> None:
        a = pygame.surfarray.pixels3d(surf)
        f = a.astype(np.float32)
        f = f * (self.vig * expo)[..., None] + self.dither[frame_n % 8][..., None]
        idx = np.clip(f, 0.0, 255.0).astype(np.uint8)
        out = np.empty_like(idx)
        for c in range(3):
            out[..., c] = self.lut[c][idx[..., c]]
        a[:] = out
        del a


def _load_font(size: int, style: str) -> pygame.font.Font:
    candidates = (
        ("Jersey15-Regular.ttf", "Oswald.ttf", "DepartureMono-Regular.otf")
        if style == "noir"
        else ("Oswald.ttf", "PT_Sans-Narrow-Web-Bold.ttf", "Jersey15-Regular.ttf")
    )
    for fname in candidates:
        fp = os.path.join(FONT_DIR, fname)
        if os.path.isfile(fp):
            return pygame.font.Font(fp, size)
    return pygame.font.SysFont("Consolas", size, bold=True)


def _wrap_lines(text: str, fnt: pygame.font.Font, max_w: int) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        trial = cur + " " + w
        if fnt.size(trial)[0] <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _build_caption_layer(out_w: int, out_h: int, caption: str, style: str) -> tuple[pygame.Surface, pygame.Rect]:
    """Build static caption surface & 3D viewport rect (native font size, zero smoothscale)."""
    if style == "meme":
        bar_h = int(round(out_h * (0.165 if out_h <= out_w else 0.145)))
        vp_rect = pygame.Rect(0, bar_h, out_w, out_h - bar_h)
        layer = pygame.Surface((out_w, out_h), pygame.SRCALPHA)
        layer.fill((0, 0, 0, 0))
        # Classic off-white meme header strip with clean dark ink caption
        pygame.draw.rect(layer, (244, 241, 234, 255), (0, 0, out_w, bar_h))
        pygame.draw.line(layer, (24, 24, 28, 255), (0, bar_h - 2), (out_w, bar_h - 2), 2)
        pad_x = int(out_w * 0.06)
        size = int(bar_h * 0.58)
        fnt = _load_font(size, style)
        lines = _wrap_lines(caption, fnt, out_w - pad_x * 2)
        while (len(lines) > 2 or fnt.get_height() * len(lines) > bar_h * 0.84) and size > 24:
            size -= 4
            fnt = _load_font(size, style)
            lines = _wrap_lines(caption, fnt, out_w - pad_x * 2)
        total_h = len(lines) * fnt.get_height() + max(0, len(lines) - 1) * 4
        y = (bar_h - total_h) // 2 - 2
        for ln in lines:
            img = fnt.render(ln, True, (14, 15, 18))
            layer.blit(img, (out_w // 2 - img.get_width() // 2, y))
            y += fnt.get_height() + 4
        return layer, vp_rect

    if style == "noir":
        bar_h = int(round(out_h * 0.15))
        vp_rect = pygame.Rect(0, bar_h, out_w, out_h - bar_h)
        layer = pygame.Surface((out_w, out_h), pygame.SRCALPHA)
        layer.fill((0, 0, 0, 0))
        pygame.draw.rect(layer, (11, 12, 14, 255), (0, 0, out_w, bar_h))
        pygame.draw.rect(layer, (242, 142, 48, 255), (0, bar_h - 3, out_w, 3))
        pad_x = int(out_w * 0.06)
        size = int(bar_h * 0.58)
        fnt = _load_font(size, style)
        lines = _wrap_lines(caption, fnt, out_w - pad_x * 2)
        while (len(lines) > 2 or fnt.get_height() * len(lines) > bar_h * 0.82) and size > 24:
            size -= 4
            fnt = _load_font(size, style)
            lines = _wrap_lines(caption, fnt, out_w - pad_x * 2)
        total_h = len(lines) * fnt.get_height() + max(0, len(lines) - 1) * 4
        y = (bar_h - total_h) // 2 - 2
        for ln in lines:
            sh = fnt.render(ln, False, (0, 0, 0))
            fg = fnt.render(ln, False, (236, 231, 218))
            cx = out_w // 2 - fg.get_width() // 2
            layer.blit(sh, (cx + 3, y + 3))
            layer.blit(fg, (cx, y))
            y += fnt.get_height() + 4
        return layer, vp_rect

    # style == "overlay": full-bleed 3D with bold crisp white outlined meme text on top
    vp_rect = pygame.Rect(0, 0, out_w, out_h)
    layer = pygame.Surface((out_w, out_h), pygame.SRCALPHA)
    layer.fill((0, 0, 0, 0))
    pad_x = int(out_w * 0.07)
    size = int(out_w * 0.082)
    fnt = _load_font(size, style)
    lines = _wrap_lines(caption, fnt, out_w - pad_x * 2)
    while len(lines) > 2 and size > 28:
        size -= 4
        fnt = _load_font(size, style)
        lines = _wrap_lines(caption, fnt, out_w - pad_x * 2)
    y = int(out_h * 0.048)
    stroke = max(3, size // 16)
    for ln in lines:
        fg = fnt.render(ln, True, (248, 246, 240))
        bg = fnt.render(ln, True, (8, 9, 12))
        cx = out_w // 2 - fg.get_width() // 2
        for ox in (-stroke, 0, stroke):
            for oy in (-stroke, 0, stroke):
                if ox or oy:
                    layer.blit(bg, (cx + ox, y + oy))
        layer.blit(fg, (cx, y))
        y += fnt.get_height() + 4
    return layer, vp_rect


# ---------------------------------------------------------------------------
# Main 3D Scene Renderer
# ---------------------------------------------------------------------------

class ShakespeareScene:
    def __init__(self, aspect: str = "1:1", caption: str = DEFAULT_CAPTION,
                 style: str = "meme", fire: bool = False, software: bool = False):
        if software:
            os.environ["ACARISTAN_RENDERER"] = "software"
        else:
            os.environ.setdefault("ACARISTAN_RENDERER", "gl")

        pygame.init()
        pygame.display.set_mode((64, 64))

        self.out_w, self.out_h = ASPECTS[aspect]
        self.caption = caption
        self.style = style
        self.fire = fire

        self.caption_layer, self.vp_rect = _build_caption_layer(
            self.out_w, self.out_h, caption, style
        )
        # Render internal 3D buffer at crisp half-res (exact 2x integer upscale)
        self.rw = max(320, self.vp_rect.w // 2)
        self.rh = max(240, self.vp_rect.h // 2)

        self.light_scale, self.pool_scale = _calibrate_light_scales()
        self.r = engine3d.Renderer(self.rw, self.rh, fog=(10, 14, 24), fog_start=2.8, fog_end=10.5)
        self.r.light = Light(
            direction=(-0.38, 0.72, -0.58),
            ambient=0.14,
            diffuse=0.22,
            sky=0.08,
            tint=(0.76, 0.84, 1.0),
        )
        self.r.bake(_build_static_set(), IDENT, (0.0, 0.0, 0.0), tag="safehouse")

        self.hum = W.hum(("biribel", "krap"), hd=True)
        self.eye_anchors = _detect_eye_anchors(self.hum)
        self.pen_mesh = _build_pen_mesh()
        if self.fire:
            F3D.prewarm()

        self.buf = pygame.Surface((self.rw, self.rh))
        self.vp_scaled = pygame.Surface((self.vp_rect.w, self.vp_rect.h))
        self.canvas = pygame.Surface((self.out_w, self.out_h))
        self.grade = NoirGrade(self.rw, self.rh)

    def _lcol(self, rgb_01):
        s = self.light_scale
        return (rgb_01[0] * s, rgb_01[1] * s, rgb_01[2] * s)

    def _pcol(self, rgb_01):
        s = self.pool_scale
        return (rgb_01[0] * s, rgb_01[1] * s, rgb_01[2] * s)

    def _pose_biribel(self, st: dict) -> tuple[dict, tuple, tuple]:
        u = st["u"]
        shot = st["shot"]
        lt = st["lt"]
        pos = (0.0, 0.0, 0.0)
        yaw = 0.0

        # Strictly periodic gentle breathing
        breath = math.sin(math.tau * u * 4.0)
        nib_lx, nib_ly, nib_lz = st["nib_local"]
        nib_w = nb_world(nib_lx, nib_ly, nib_lz)

        if shot == 3:
            # Emotional close-up: lifts gaze slightly from the page, quivering breath, subtle awe nod
            dur = T_S3_END - T_S2_END
            lift_u = smooth(lt / 0.65)
            nod = math.sin(clamp((lt - 2.15) / 0.95) * math.pi) * 4.2
            quiver = math.sin(lt * 11.5) * 0.65 * smooth((lt - 0.5) / 0.7)
            upper = {
                "spine": lerp(14.0, 7.5, lift_u) + breath * 1.1,
                "spine_r": -1.5 + math.sin(lt * 1.3) * 0.8,
                "twist": lerp(2.0, 4.5, lift_u),
                "head_p": lerp(18.0, 5.5, lift_u) + nod + quiver * 0.5,
                "head_y": lerp(-4.0, 7.5, smooth(lt / 1.4)) + quiver * 0.4,
            }
            r_target = v_add(nib_w, (0.056, 0.052, -0.050))
            l_target = nb_world(-0.115, PAGE_Y + 0.015, -0.020)
        else:
            # Hunched in fierce literary focus, head tracking his pen nib across the page
            track_x = (nib_lx - 0.085) * 85.0
            track_z = (0.010 - nib_lz) * 45.0
            passionate = 1.8 if shot == 4 else 0.0
            upper = {
                "spine": 15.0 + passionate + breath * 1.0,
                "spine_r": -1.8 + (nib_lx - 0.085) * 14.0,
                "twist": 2.5 + (nib_lx - 0.085) * 28.0,
                "head_p": 23.0 + track_z + breath * 0.9,
                "head_y": track_x,
            }
            r_target = v_add(nib_w, (0.054, 0.044, -0.050))
            l_target = nb_world(-0.118, PAGE_Y + 0.012, -0.025)

        pose = W.sit_pose(self.hum, SEAT_Y, upper=upper)
        pose = W.reach(self.hum, pose, "l", l_target, pos, yaw, pole=(-0.72, -0.35, -0.15))
        pose = W.reach(self.hum, pose, "r", r_target, pos, yaw, pole=(0.68, -0.22, -0.12))
        return pose, nib_w, (pos, yaw)

    def render_frame(self, t: float, frame_n: int) -> pygame.Surface:
        st = _writing_state(t)
        u = st["u"]
        t_ms = int(round(st["t"] * 1000.0))

        self.hum.set_expression(st["expr"], st["mouth"])
        pose, nib_w, (b_pos, b_yaw) = self._pose_biribel(st)
        places, joints, origin = self.hum.pose_world(pose, b_pos, b_yaw, False)
        head_w = joints["head"]
        rhand_w = joints["rhand"]

        eye, tgt, fov, roll, dof_s, dof_f = _camera_for(st, head_w)

        # Focused downward banker's lamp spot + soft warm Rembrandt key + cool winter rim
        flick = 0.96 + 0.04 * math.sin(math.tau * u * 11.0)
        lamp_dir = v_norm(v_sub((NB_POS[0] - 0.02, DESK_Y, NB_POS[2] - 0.02), LAMP_BULB))
        lights = [
            {
                "pos": LAMP_BULB,
                "dir": lamp_dir,
                "cone": math.cos(math.radians(48.0)),
                "color": self._lcol((1.0, 0.76, 0.44)),
                "intensity": 0.92 * flick,
                "range": 2.4,
                "kind": "spot",
            },
            {
                # Gentle warm desk-bounce side key on Biribel's lamp-side cheek (never clips)
                "pos": (-0.52, 1.24, 0.80),
                "color": self._lcol((1.0, 0.74, 0.46)),
                "intensity": (0.96 if st["shot"] == 3 else 0.36) * flick,
                "range": 2.5,
                "kind": "point",
            },
            {
                # Cool midnight-blue winter window rim on opposite shoulder/jaw
                "pos": (0.42, 1.56, WIN_Z + 0.22),
                "color": self._lcol((0.42, 0.66, 1.0)),
                "intensity": 0.66 if st["shot"] == 3 else 0.56,
                "range": 3.4,
                "kind": "point",
            },
        ]
        if self.fire and st["shot"] != 3:
            fire_flick = 0.85 + 0.15 * math.sin(math.tau * u * 19.0)
            lights.append({
                "pos": (NB_POS[0] + 0.05, DESK_Y + 0.20, NB_POS[2] + 0.04),
                "color": self._lcol((1.0, 0.46, 0.14)),
                "intensity": 0.78 * fire_flick,
                "range": 2.2,
                "kind": "point",
            })

        pools = [
            {
                "pos": (NB_POS[0] - 0.12, DESK_Y + 0.01, NB_POS[2] + 0.04),
                "range": 1.25,
                "color": self._pcol((1.0, 0.72, 0.34)),
                "intensity": 0.55 * flick,
                "hot": self._pcol((0.35, 0.27, 0.16)),
            }
        ]

        r = self.r
        r.set_lights(lights, cap=8)
        r.set_pools(pools, cap=8)
        r.set_camera(eye, tgt, fov, roll=roll)
        r.begin()

        # Per-frame GL state MUST be configured after begin()
        r.char_pop = 0.14 if st["shot"] == 3 else 0.10
        r.tex_scale = 0.72
        if hasattr(r, "dof_strength"):
            r.dof_strength = dof_s
            r.dof_focus = dof_f

        r.add_static()
        r.add_blob_shadow((0.0, 0.01, 0.02), 0.38, 0.36, strength=0.45)

        # Biribel
        r.add_humanoid(self.hum, pose, b_pos, b_yaw, rifle_on=False)

        # Dynamic ink lines on the open Black Notebook
        ink_m = _build_ink_mesh(st["completed"], st["active"], st["write_frac"])
        _submit_mesh(r, ink_m, NB_ROT, NB_POS, bias=0.0)

        # Fountain pen anchored strictly from nib_w through Biribel's live rhand
        pen_dir = v_sub(rhand_w, nib_w)
        pen_rot = basis_from_fwd(pen_dir)
        _submit_mesh(r, self.pen_mesh, pen_rot, nib_w, bias=0.0)

        # 3D tears locked to Biribel's live head slot transform
        well_u, drop_l_u, drop_r_u = st["tear"]
        if well_u > 0.01 or drop_l_u > 0.01 or drop_r_u > 0.01:
            f_rot, f_tr = _slot_rt(places, origin, "face", head_w, pose, b_yaw)
            tears_m = _build_tears_mesh(
                self.eye_anchors, well_u, drop_l_u, drop_r_u, math.tau * u * 16.0
            )
            _submit_mesh(r, tears_m, f_rot, f_tr, bias=0.0)

        # Drifting winter snow outside the safehouse window (pure 3D, zero cpu_sprites)
        _submit_mesh(r, _build_window_snow(u))

        # Banker's lamp warm optical halo (GPU-native glow spec)
        r.add_sprite(
            LAMP_BULB,
            FX.glow((255, 186, 92), 0.34, t=t_ms, flicker=0.04, seed=7,
                    core=(255, 236, 188), intensity=0.48, max_px=64),
            layer=6,
        )

        # Optional classic "writing fire" gag on the Black Notebook
        if self.fire:
            f_pos = nb_world(0.085, PAGE_Y + 0.01, 0.01)
            F3D.emit_fire(
                r, f_pos, t_ms, seed=19, size=0.22,
                heat=1.18 if st["shot"] != 3 else 0.72,
                smoky=True, embers=True, bed=False, glow=True, layer=2,
            )

        r.flush(self.buf, bg=(10, 14, 24))
        self.grade.apply(self.buf, frame_n, expo=0.99 if st["shot"] == 3 else 0.98)

        pygame.transform.scale(self.buf, (self.vp_rect.w, self.vp_rect.h), self.vp_scaled)
        self.canvas.fill((0, 0, 0))
        self.canvas.blit(self.vp_scaled, self.vp_rect.topleft)
        self.canvas.blit(self.caption_layer, (0, 0))
        return self.canvas


# ---------------------------------------------------------------------------
# Audio synthesis: looped Black Notebook OST + synced pen-scribble foley
# ---------------------------------------------------------------------------

def _decode_ost_loop(ost_path: str, dur_s: float) -> np.ndarray:
    """Decode ``ost_path`` via ffmpeg into a seamlessly crossfaded stereo float32 bed."""
    n = int(round(dur_s * SR))
    xfade = int(round(0.65 * SR))
    need = n + xfade
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg and ost_path and os.path.isfile(ost_path):
        for offset in (12.0, 0.0):
            cmd = [
                ffmpeg, "-v", "error",
                "-ss", f"{offset:.2f}",
                "-t", f"{(need / float(SR)) + 0.4:.3f}",
                "-i", ost_path,
                "-f", "f32le", "-acodec", "pcm_f32le", "-ac", "2", "-ar", str(SR),
                "-",
            ]
            res = subprocess.run(cmd, capture_output=True)
            if res.returncode == 0 and len(res.stdout) >= need * 8:
                raw = np.frombuffer(res.stdout[:need * 8], dtype=np.float32).reshape(need, 2).copy()
                # Equal-power crossfade tail into head for click-free seamless looping
                w = np.linspace(0.0, 1.0, xfade, dtype=np.float32)[:, None]
                fade_in = np.sin(w * (math.pi * 0.5))
                fade_out = np.cos(w * (math.pi * 0.5))
                out = raw[:n].copy()
                out[:xfade] = out[:xfade] * fade_in + raw[n:n + xfade] * fade_out
                return out

    # Graceful pure-numpy moody D-minor noir pad fallback if OST file is absent
    tt = np.arange(n, dtype=np.float32) / float(SR)
    pad = (
        0.18 * np.sin(math.tau * 73.42 * tt)
        + 0.12 * np.sin(math.tau * 110.0 * tt)
        + 0.08 * np.sin(math.tau * 174.61 * tt) * (0.7 + 0.3 * np.sin(math.tau * tt / dur_s))
    )
    return np.stack([pad, pad], axis=1).astype(np.float32)


def _one_pole_band(x: np.ndarray, lo_hz: float, hi_hz: float) -> np.ndarray:
    """Fast deterministic FFT bandpass filter (pure numpy, no scipy)."""
    spec = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), d=1.0 / SR)
    mask = (freqs >= lo_hz) & (freqs <= hi_hz)
    # Soft roll-off skirts
    gain = np.zeros_like(freqs, dtype=np.float32)
    gain[mask] = 1.0
    spec *= gain
    return np.fft.irfft(spec, n=len(x)).astype(np.float32)


def build_audio_wav(out_wav: str, ost_path: str | None = DEFAULT_OST,
                    fire: bool = False, loops: int = 1) -> str:
    n = int(round(LOOP_S * SR))
    bed = _decode_ost_loop(ost_path or "", LOOP_S)

    # Sample OST swell envelope & discrete pen-on-paper letter strokes
    ctrl_n = int(round(LOOP_S * 200))
    ctrl_t = np.linspace(0.0, LOOP_S, ctrl_n, endpoint=False)
    ost_gain = np.full(ctrl_n, 0.58, dtype=np.float32)
    swell_env = np.zeros(ctrl_n, dtype=np.float32)
    for i, ti in enumerate(ctrl_t):
        st = _writing_state(float(ti))
        if st["shot"] == 3:
            lt = st["lt"]
            dur = T_S3_END - T_S2_END
            s_u = smooth(lt / 0.45) * (1.0 - smooth((lt - (dur - 0.35)) / 0.35))
            ost_gain[i] = lerp(0.58, 0.86, s_u)
            swell_env[i] = s_u

    sample_idx = np.linspace(0.0, ctrl_n - 1, n, dtype=np.float32)
    ost_gain_s = np.interp(sample_idx, np.arange(ctrl_n), ost_gain).astype(np.float32)
    swell_s = np.interp(sample_idx, np.arange(ctrl_n), swell_env).astype(np.float32)

    # Build crisp, quiet, discrete rhythmic pen strokes (no continuous static buzz!)
    rng = np.random.default_rng(4471)
    pen_env_s = np.zeros(n, dtype=np.float32)
    shift_env_s = np.zeros(n, dtype=np.float32)
    t_cur = 0.03
    stroke_idx = 0
    was_writing = False
    while t_cur < LOOP_S - 0.08:
        st = _writing_state(t_cur)
        is_writing = st["speed"] > 0.05 and st["lift"] < 0.002
        if is_writing:
            # Individual short letter stroke (42..72 ms) with gentle raised-cosine shape
            dur_s = float(rng.uniform(0.042, 0.072))
            amp = float(rng.uniform(0.65, 1.0)) * (1.35 if st["shot"] == 2 else 0.90)
            i0 = int(t_cur * SR)
            ilen = min(n - i0, int(dur_s * SR))
            if ilen > 16:
                env = np.maximum(np.sin(np.linspace(0.0, math.pi, ilen, dtype=np.float32)), 0.0) ** 1.6
                pen_env_s[i0:i0 + ilen] = np.maximum(pen_env_s[i0:i0 + ilen], env * amp)
            stroke_idx += 1
            # Tiny letter gap; slightly longer natural word pause every 4 strokes
            gap = float(rng.uniform(0.095, 0.145)) if (stroke_idx % 4 == 0) else float(rng.uniform(0.024, 0.046))
            t_cur += dur_s + gap
            was_writing = True
        else:
            if was_writing and st["shot"] != 3:
                # Subtle soft hand/paper slide when lifting back to left margin
                i0 = int(t_cur * SR)
                ilen = min(n - i0, int(0.075 * SR))
                if ilen > 16:
                    shift_env_s[i0:i0 + ilen] = np.maximum(
                        np.sin(np.linspace(0.0, math.pi, ilen, dtype=np.float32)), 0.0) ** 1.8
                was_writing = False
            t_cur += 0.03

    noise = rng.standard_normal(n).astype(np.float32)
    paper_air = _one_pole_band(noise, 3400.0, 8200.0)
    paper_nib = _one_pole_band(noise, 1150.0, 2200.0)
    paper_slide = _one_pole_band(noise, 240.0, 820.0)
    scribble = (paper_air * 0.046 + paper_nib * 0.016) * pen_env_s + paper_slide * 0.022 * shift_env_s

    # Subtle warm harmonic bloom + barely-there quiet breath during Shot 3
    tt = np.arange(n, dtype=np.float32) / float(SR)
    cello = (
        0.032 * np.sin(math.tau * 146.83 * tt)
        + 0.018 * np.sin(math.tau * 220.00 * tt)
    ) * swell_s

    sniff = np.zeros(n, dtype=np.float32)
    i0 = int(8.18 * SR)
    slen = int(0.22 * SR)
    if i0 + slen < n:
        env = np.maximum(np.sin(np.linspace(0.0, math.pi, slen, dtype=np.float32)), 0.0) ** 1.8
        sniff[i0:i0 + slen] = _one_pole_band(noise[i0:i0 + slen], 520.0, 1550.0) * env * 0.030

    # Optional crackling flame audio for --fire
    crackle = np.zeros(n, dtype=np.float32)
    if fire:
        crackle = _one_pole_band(noise, 220.0, 950.0) * 0.055
        pops = (rng.random(n) < 0.00055).astype(np.float32) * rng.uniform(0.15, 0.45, n).astype(np.float32)
        crackle += _one_pole_band(pops, 1600.0, 6200.0) * 1.4

    # Stereo mix (pen slightly right-of-center matching Biribel's right hand!)
    mix = np.zeros((n, 2), dtype=np.float32)
    mix[:, 0] = bed[:, 0] * ost_gain_s + scribble * 0.85 + cello + sniff + crackle * 0.90
    mix[:, 1] = bed[:, 1] * ost_gain_s + scribble * 1.15 + cello + sniff + crackle * 1.10

    # Soft limiter for clean loudness
    mix = np.tanh(mix * 1.12) * 0.90
    if loops > 1:
        mix = np.tile(mix, (loops, 1))

    pcm = np.clip(mix * 32767.0, -32768, 32767).astype("<i2")
    os.makedirs(os.path.dirname(os.path.abspath(out_wav)), exist_ok=True)
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    return out_wav


# ---------------------------------------------------------------------------
# Sheet, MP4 & GIF export drivers
# ---------------------------------------------------------------------------

def render_sheet(scene: ShakespeareScene, out_dir: str) -> str:
    stills_dir = os.path.join(out_dir, "stills")
    os.makedirs(stills_dir, exist_ok=True)
    stamps = (
        (0.00, "S1_start"),
        (1.50, "S1_write"),
        (3.60, "S1_end"),
        (4.50, "S2_macro1"),
        (5.40, "S2_macro2"),
        (6.45, "S3_cut"),
        (7.25, "S3_well"),
        (7.65, "S3_blink"),
        (8.35, "S3_tear1"),
        (9.25, "S3_tear2"),
        (10.40, "S4_back"),
        (11.96, "S4_wrap"),
    )
    cols = 4
    rows = (len(stamps) + cols - 1) // cols
    tw = 360
    th = max(200, int(round(tw * scene.out_h / float(scene.out_w))))
    sheet = pygame.Surface((cols * tw, rows * th))
    sheet.fill((12, 12, 15))
    lab_f = _load_font(16, "noir")

    for i, (t, tag) in enumerate(stamps):
        cv = scene.render_frame(t, i)
        fp = os.path.join(stills_dir, f"{i:02d}_{tag}_t{t:05.2f}.png")
        pygame.image.save(cv, fp)
        thumb = pygame.transform.scale(cv, (tw, th))
        r_i, c_i = divmod(i, cols)
        x, y = c_i * tw, r_i * th
        sheet.blit(thumb, (x, y))
        lbl = lab_f.render(f"{tag} ({t:.2f}s)", False, (242, 236, 222))
        bg = pygame.Surface((lbl.get_width() + 10, lbl.get_height() + 4))
        bg.fill((10, 10, 14))
        bg.set_alpha(210)
        sheet.blit(bg, (x + 4, y + th - lbl.get_height() - 8))
        sheet.blit(lbl, (x + 9, y + th - lbl.get_height() - 6))
        print(f"still [{i + 1:02d}/{len(stamps):02d}] {fp}")

    sheet_path = os.path.join(out_dir, "_sheet.png")
    pygame.image.save(sheet, sheet_path)
    print("contact sheet ->", sheet_path)
    return sheet_path


def render_mp4(scene: ShakespeareScene, out_mp4: str, fps: int,
               loops: int, audio_wav: str | None) -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found on PATH")
    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)), exist_ok=True)
    n_one = int(round(LOOP_S * fps))
    total_f = n_one * max(1, loops)

    cmd = [
        ffmpeg, "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{scene.out_w}x{scene.out_h}", "-r", str(fps),
        "-i", "-",
    ]
    if audio_wav and os.path.isfile(audio_wav):
        cmd += ["-i", audio_wav, "-map", "0:v:0", "-map", "1:a:0",
                "-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd += [
        "-c:v", "libx264", "-preset", "medium", "-crf", "17",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        out_mp4,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    try:
        for i in range(total_f):
            t = (i % n_one) / float(fps)
            cv = scene.render_frame(t, i)
            proc.stdin.write(pygame.image.tobytes(cv, "RGB"))
            if (i + 1) % max(1, fps * 2) == 0 or i + 1 == total_f:
                el = time.time() - t0
                print(f"  frame {i + 1:4d}/{total_f} ({t:5.2f}s)  [{(i + 1) / max(el, 1e-3):5.1f} fps]", flush=True)
    finally:
        proc.stdin.close()
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg exited with code {rc}")
    print("video ->", out_mp4)
    return out_mp4


def export_gif(mp4_path: str, gif_path: str, width: int = 540, fps: int = 20) -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found on PATH")
    vf = (
        f"fps={fps},scale={width}:-1:flags=lanczos,"
        f"split[s0][s1];[s0]palettegen=max_colors=192:stats_mode=diff[p];"
        f"[s1][p]paletteuse=dither=bayer:bayer_scale=3"
    )
    cmd = [ffmpeg, "-y", "-v", "error", "-i", mp4_path, "-vf", vf, "-loop", "0", gif_path]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg gif export failed: {res.stderr}")
    print("gif   ->", gif_path)
    return gif_path


def run_probe(scene: ShakespeareScene) -> None:
    """Assert GL cpu_sprites==0, inspect head/eye anchors, and verify loop continuity."""
    f0 = scene.render_frame(0.0, 0).copy()
    stats_s1 = dict(getattr(scene.r, "stats", {}) or {})
    f3 = scene.render_frame(8.4, 252).copy()
    stats_s3 = dict(getattr(scene.r, "stats", {}) or {})
    f_end = scene.render_frame(LOOP_S, 0).copy()
    st3 = _writing_state(8.4)
    pose3, _, (bp3, by3) = scene._pose_biribel(st3)
    pl3, j3, org3 = scene.hum.pose_world(pose3, bp3, by3, False)
    f_rot, f_tr = _slot_rt(pl3, org3, "face", j3["head"], pose3, by3)
    ea = scene.eye_anchors
    eye_w = v_add(m_apply(f_rot, (-ea["eye_x"], ea["eye_bot_y"], ea["face_z"])), f_tr)
    eye_dy = abs(eye_w[1] - j3["head"][1])

    a0 = pygame.surfarray.array3d(f0).astype(np.int16)
    a1 = pygame.surfarray.array3d(f_end).astype(np.int16)
    a3 = pygame.surfarray.array3d(f3)
    vp = scene.vp_rect
    face_crop = a3[vp.x + vp.w // 3:vp.x + 2 * vp.w // 3,
                   vp.y + vp.h // 4:vp.y + 3 * vp.h // 4]
    p95 = tuple(int(np.percentile(face_crop[..., c], 95)) for c in range(3))
    seam_max = int(np.max(np.abs(a0 - a1)))
    cpu1 = int(stats_s1.get("cpu_sprites", 0))
    cpu3 = int(stats_s3.get("cpu_sprites", 0))

    print("BACKEND:     ", type(scene.r).__name__)
    print("LIGHT_SCALES:", (scene.light_scale, scene.pool_scale))
    print("EYE_ANCHORS: ", scene.eye_anchors)
    print("ORIGIN_S3:   ", tuple(round(c, 4) for c in org3))
    print("EYE_WORLD_S3:", tuple(round(c, 4) for c in eye_w),
          "vs J_HEAD:", tuple(round(c, 4) for c in j3["head"]), f"(dy={eye_dy:.4f}m)")
    print("S3_FACE_P95: ", p95)
    print("CPU_SPRITES: ", {"shot1": cpu1, "shot3": cpu3})
    print("LOOP_SEAM:   ", f"max_rgb_diff={seam_max}")
    assert eye_dy < 0.06, f"Face tear anchor drifted from head joint: dy={eye_dy:.4f}m"
    assert cpu1 == 0 and cpu3 == 0, f"Unexpected cpu_sprites: {cpu1}, {cpu3}"
    assert seam_max == 0, f"Non-seamless loop wrap: max_rgb_diff={seam_max}"
    print("PROBE: OK")


def main() -> None:
    ap = argparse.ArgumentParser(description="Render Biribel 'Shakespear ain't dead' 3D meme loop.")
    ap.add_argument("--sheet", action="store_true", help="Render 12-frame contact sheet + stills")
    ap.add_argument("--probe", action="store_true", help="Verify eye anchors, cpu_sprites=0, seamless wrap")
    ap.add_argument("--at", nargs="+", type=float, default=None, help="Render specific timestamps (s)")
    ap.add_argument("--aspect", choices=tuple(ASPECTS.keys()), default="1:1")
    ap.add_argument("--style", choices=("meme", "overlay", "noir"), default="meme")
    ap.add_argument("--caption", default=DEFAULT_CAPTION)
    ap.add_argument("--fire", action="store_true", help="Ignite the notebook with fire3d flames")
    ap.add_argument("--gif", action="store_true", help="Also export an optimized looping GIF")
    ap.add_argument("--loops", type=int, default=1, help="Number of 12s loop repetitions in output")
    ap.add_argument("--fps", type=int, default=FPS_DEFAULT)
    ap.add_argument("--noaudio", action="store_true")
    ap.add_argument("--software", action="store_true", help="Force SoftwareRenderer")
    ap.add_argument("--music", default=DEFAULT_OST, help="OST track path")
    ap.add_argument("--out", default=os.path.join(OUT_DIR, "shakespear_aint_dead.mp4"))
    args = ap.parse_args()

    os.makedirs(OUT_DIR, exist_ok=True)
    scene = ShakespeareScene(
        aspect=args.aspect,
        caption=args.caption,
        style=args.style,
        fire=args.fire,
        software=args.software,
    )

    if args.probe:
        run_probe(scene)
        return

    if args.sheet:
        render_sheet(scene, OUT_DIR)
        return

    if args.at:
        stills_dir = os.path.join(OUT_DIR, "stills")
        os.makedirs(stills_dir, exist_ok=True)
        for i, t in enumerate(args.at):
            cv = scene.render_frame(t, i)
            fp = os.path.join(stills_dir, f"at_{t:05.2f}.png")
            pygame.image.save(cv, fp)
            print("still ->", fp)
        return

    wav_path = None
    if not args.noaudio:
        wav_path = build_audio_wav(
            os.path.join(OUT_DIR, "shakespear_loop.wav"),
            ost_path=args.music,
            fire=args.fire,
            loops=max(1, args.loops),
        )

    mp4_path = render_mp4(scene, args.out, fps=args.fps, loops=max(1, args.loops), audio_wav=wav_path)
    if args.gif:
        gif_path = os.path.splitext(mp4_path)[0] + ".gif"
        export_gif(mp4_path, gif_path)


if __name__ == "__main__":
    main()
