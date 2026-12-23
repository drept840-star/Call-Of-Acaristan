"""Standalone interactive 3D studio viewer for a custom photo-inspired character.

Built purely on ``engine3d`` (``Humanoid``, ``Renderer``, GPU skinning, poses,
expressions, and character materials) as an isolated sandbox tool — NOT wired
into ``figure_kit.SPECS`` or anywhere in the game.

Includes BOTH styles (toggle live with ``V`` or ``--style blocky|sculpted``):
  - ``blocky``   : authentic Call of Acaristan blocky ``engine3d.rig.Humanoid``
                   (matches ``andrei_m`` / ``biribel`` / ``maru`` box rigs)
  - ``sculpted`` : smooth low-poly sculpted bust/head variant

Usage:
    python tools/view_guy3d.py                    # interactive viewer (blocky)
    python tools/view_guy3d.py --style sculpted   # interactive viewer (sculpted)
    python tools/view_guy3d.py --shots            # render showcase PNGs to outputs/guy3d/
    python tools/view_guy3d.py --shots --software

Controls (interactive):
    Drag LMB / A,D / Arrows : orbit camera (yaw / pitch)
    Scroll / Up,Down        : zoom
    W / S                   : camera height
    1 / 2 / 3               : presets (Photo Portrait / 3/4 Bust / Full Body)
    V                       : toggle BLOCKY (house style) vs SCULPTED
    P / E                   : cycle pose / expression
    B                       : cycle backdrop (Crimson Studio / Dark Slate / Noir)
    L                       : toggle subtle breathing life animation
    Space                   : toggle turntable auto-spin
    F12                     : save screenshot to outputs/guy3d/
    R / Esc                 : reset / quit
"""
import argparse
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

import pygame  # noqa: E402
import engine3d  # noqa: E402
from engine3d import EXPRESSIONS, Humanoid, Light, Mesh, POSES, box, quad_xz  # noqa: E402
from engine3d.core import (  # noqa: E402
    _orient_outward, m_mul, rot_x, rot_y, rot_z,
    v_add, v_cross, v_len, v_norm, v_sub,
)
from engine3d.rig import cbox, mix  # noqa: E402
from engine3d.textures import tex as _tex  # noqa: E402


# ── Palette calibrated to the reference portrait under studio lighting ──
SKIN = (188, 142, 114)
SKIN_SHAD = (160, 116, 90)
SKIN_DEEP = (126, 88, 68)
SKIN_WARM = (196, 150, 122)
EAR_INNER = (138, 92, 74)

HAIR = (34, 24, 18)
HAIR_DARK = (21, 15, 11)
HAIR_WARM = (48, 35, 25)
HAIR_HI = (60, 44, 32)
FADE_LOW = (146, 110, 88)
FADE_MID = (98, 72, 54)
FADE_TOP = (58, 42, 31)

BROW_COL = (24, 17, 13)
BEARD_COL = (30, 21, 16)
BEARD_SOFT = (96, 70, 52)
STACHE_COL = (40, 28, 21)
STACHE_SOFT = (118, 88, 68)

SCLERA = (206, 196, 186)
IRIS = (24, 15, 11)
PUPIL = (9, 6, 6)
GLINT = (246, 242, 236)
LASH = (18, 12, 10)
EYE_SHAD = (132, 92, 74)
UNDER_EYE = (148, 106, 86)

LIP_UP = (110, 66, 56)
LIP_LINE = (40, 18, 16)
LIP_LOW = (152, 102, 86)
LIP_HI = (170, 120, 102)

TATTOO_INK = (34, 34, 38)
SEPTUM_DARK = (16, 16, 19)
SEPTUM_BEAD = (12, 12, 15)
STUD_METAL = (192, 196, 204)
STUD_GEM = (246, 248, 255)

TEE_COL = (20, 21, 22)
TEE_COLLAR = (15, 16, 17)
TEE_FOLD = (26, 27, 29)
GOLD_MAIN = (220, 178, 84)
GOLD_HI = (250, 218, 132)

PANTS_COL = (28, 29, 34)
SHOE_COL = (20, 21, 25)
SOLE_COL = (214, 212, 206)


# ── Custom expressions & poses ──────────────────────────────────────────
EXTRA_EXPRESSIONS = {
    "brood": dict(
        brow_y=-0.0065, brow_tilt=9.5, eye_h=0.80,
        mouth_w=0.92, mouth_curve=-0.0020, mouth_open=0.0,
    ),
}

EXTRA_POSES = {
    "portrait": dict(
        spine=2, head_p=6, head_y=0,
        lsh_p=4, lsh_r=6, lel=14, rsh_p=4, rsh_r=6, rel=14,
        lhip_p=1, rhip_p=-1, lkn=3, rkn=3,
    ),
    "relaxed": dict(
        spine=2, twist=-5, head_p=4, head_y=5,
        lsh_p=6, lsh_r=7, lel=18, rsh_p=10, rsh_r=9, rel=24,
        lhip_p=4, rhip_p=-3, lhip_r=3, rhip_r=3, lkn=6, rkn=4,
    ),
}

BACKDROPS = (
    ("Crimson Studio", (54, 10, 16), (120, 16, 25), (38, 10, 14),
     dict(direction=(-0.50, 0.54, -0.68), ambient=0.38, diffuse=0.62, sky=0.08,
          tint=(1.03, 0.96, 0.92))),
    ("Dark Slate", (22, 25, 32), (44, 49, 60), (26, 29, 36),
     dict(direction=(-0.38, 0.68, -0.62), ambient=0.44, diffuse=0.62, sky=0.10,
          tint=(1.00, 0.98, 0.96))),
    ("Noir Rim", (18, 10, 14), (62, 16, 24), (20, 14, 18),
     dict(direction=(-0.66, 0.44, -0.60), ambient=0.32, diffuse=0.72, sky=0.06,
          tint=(1.05, 0.94, 0.88))),
)

PRESETS = {
    "portrait": dict(yaw=180.0, pitch=2.0, dist=1.22, target_y=1.70, fov=28.0, pose="portrait"),
    "bust":     dict(yaw=212.0, pitch=4.0, dist=1.42, target_y=1.63, fov=30.0, pose="relaxed"),
    "full":     dict(yaw=196.0, pitch=9.0, dist=3.15, target_y=0.96, fov=36.0, pose="relaxed"),
}


# ── Low-poly sculpting helpers ──────────────────────────────────────────
def _mat_col(tex_name, rgb):
    """Wrap an RGB tuple with a tinted engine3d character material texture."""
    return _tex(tex_name, like=rgb, tint=True)


def _loft_rings(rings, col_fn=None, cap_bottom=True, cap_top=True, layer=2):
    """Loft a sequence of equal-length 3D point rings into an outward Mesh."""
    m = Mesh()
    n = len(rings[0])
    for r_idx in range(len(rings) - 1):
        r0, r1 = rings[r_idx], rings[r_idx + 1]
        for i in range(n):
            j = (i + 1) % n
            pts = [r0[i], r0[j], r1[j], r1[i]]
            c = col_fn(r_idx, i, pts) if col_fn else SKIN
            m.face(pts, c, layer, False, False)
    if cap_bottom:
        c0 = col_fn(-1, 0, rings[0]) if col_fn else SKIN
        m.face(list(reversed(rings[0])), c0, layer, False, False)
    if cap_top:
        ct = col_fn(len(rings) - 1, 0, rings[-1]) if col_fn else SKIN
        m.face(list(rings[-1]), ct, layer, False, False)
    return _orient_outward(m)


def _tube_seg(p0, p1, r, col, sides=6, layer=2):
    """Build a short closed polygonal tube segment from p0 to p1."""
    d = v_sub(p1, p0)
    ln = v_len(d)
    if ln < 1e-6:
        return Mesh()
    axis = (d[0] / ln, d[1] / ln, d[2] / ln)
    ref = (0.0, 1.0, 0.0) if abs(axis[1]) < 0.85 else (1.0, 0.0, 0.0)
    u = v_norm(v_cross(ref, axis))
    v = v_norm(v_cross(axis, u))
    ring0, ring1 = [], []
    for k in range(sides):
        ang = 2.0 * math.pi * k / sides
        ca, sa = math.cos(ang) * r, math.sin(ang) * r
        off = (u[0] * ca + v[0] * sa, u[1] * ca + v[1] * sa, u[2] * ca + v[2] * sa)
        ring0.append(v_add(p0, off))
        ring1.append(v_add(p1, off))
    m = Mesh()
    for k in range(sides):
        kn = (k + 1) % sides
        m.face([ring0[k], ring0[kn], ring1[kn], ring1[k]], col, layer, False, False)
    m.face(list(reversed(ring0)), col, layer, False, False)
    m.face(list(ring1), col, layer, False, False)
    return _orient_outward(m)


def _octa_bead(center, r, col, layer=2):
    """Small faceted octahedral bead (septum balls, earring gem)."""
    cx, cy, cz = center
    top = (cx, cy + r, cz)
    bot = (cx, cy - r, cz)
    ring = [(cx + r, cy, cz), (cx, cy, cz + r), (cx - r, cy, cz), (cx, cy, cz - r)]
    m = Mesh()
    for i in range(4):
        j = (i + 1) % 4
        m.face([ring[i], ring[j], top], col, layer, False, False)
        m.face([ring[j], ring[i], bot], col, layer, False, False)
    return _orient_outward(m)


def _tapered_clump(w0, d0, w1, d1, h, col, top_col=None, layer=2):
    """Vertical tapered 4-sided lock/tuft centred at origin along Y (-h/2..+h/2)."""
    y0, y1 = -h * 0.5, h * 0.5
    b = [(-w0 * 0.5, y0, -d0 * 0.5), (w0 * 0.5, y0, -d0 * 0.5),
         (w0 * 0.5, y0, d0 * 0.5), (-w0 * 0.5, y0, d0 * 0.5)]
    t = [(-w1 * 0.5, y1, -d1 * 0.5), (w1 * 0.5, y1, -d1 * 0.5),
         (w1 * 0.5, y1, d1 * 0.5), (-w1 * 0.5, y1, d1 * 0.5)]
    m = Mesh()
    for i in range(4):
        j = (i + 1) % 4
        m.face([b[i], b[j], t[j], t[i]], col, layer, False, False)
    m.face(list(reversed(b)), col, layer, False, False)
    m.face(list(t), top_col or col, layer, False, False)
    return _orient_outward(m)


# ── Head ring profile & surface query ───────────────────────────────────
_HEAD_BANDS = (
    # (y,     fx,     fz,     ox,     oz,     sx,     sz,     bx,    bz1,    rx,    bz2)
    (0.008, 0.022, 0.068, 0.044, 0.056, 0.056, 0.024, 0.050, 0.046, 0.028, 0.062),  # 0 under-chin
    (0.022, 0.028, 0.111, 0.054, 0.095, 0.068, 0.048, 0.064, 0.054, 0.036, 0.074),  # 1 chin tip
    (0.052, 0.046, 0.118, 0.072, 0.104, 0.082, 0.056, 0.076, 0.068, 0.044, 0.088),  # 2 lower jaw
    (0.092, 0.058, 0.119, 0.084, 0.106, 0.091, 0.060, 0.086, 0.078, 0.052, 0.098),  # 3 cheek/mouth
    (0.136, 0.064, 0.119, 0.088, 0.107, 0.094, 0.062, 0.090, 0.084, 0.056, 0.105),  # 4 cheekbones
    (0.178, 0.065, 0.120, 0.089, 0.107, 0.095, 0.062, 0.092, 0.086, 0.058, 0.108),  # 5 brow/temple
    (0.214, 0.061, 0.115, 0.086, 0.102, 0.095, 0.058, 0.091, 0.084, 0.057, 0.104),  # 6 upper forehead
    (0.242, 0.050, 0.098, 0.074, 0.085, 0.084, 0.046, 0.080, 0.072, 0.050, 0.090),  # 7 crown
    (0.256, 0.032, 0.068, 0.050, 0.058, 0.058, 0.028, 0.054, 0.048, 0.034, 0.062),  # 8 dome top
)


def _ring_points(row):
    y, fx, fz, ox, oz, sx, sz, bx, bz1, rx, bz2 = row
    return [
        (+fx, y, +fz),
        (+ox, y, +oz),
        (+sx, y, +sz),
        (+sx, y, -0.012),
        (+bx, y, -bz1),
        (+rx, y, -bz2),
        (-rx, y, -bz2),
        (-bx, y, -bz1),
        (-sx, y, -0.012),
        (-sx, y, +sz),
        (-ox, y, +oz),
        (-fx, y, +fz),
    ]


def _head_front_z(x, y):
    """Exact front surface Z of the sculpted head at local (x, y)."""
    ax = abs(x)
    bands = _HEAD_BANDS
    if y <= bands[0][0]:
        row = bands[0]
    elif y >= bands[-1][0]:
        row = bands[-1]
    else:
        row = bands[3]
        for k in range(len(bands) - 1):
            y0, y1 = bands[k][0], bands[k + 1][0]
            if y0 <= y <= y1:
                t = (y - y0) / max(1e-6, y1 - y0)
                row = tuple(bands[k][i] + (bands[k + 1][i] - bands[k][i]) * t
                            for i in range(len(bands[0])))
                break
    _y, fx, fz, ox, oz, sx, sz = row[:7]
    if ax <= fx:
        return fz
    if ax <= ox:
        t = (ax - fx) / max(1e-6, ox - fx)
        return fz + (oz - fz) * t
    t = min(1.0, (ax - ox) / max(1e-6, sx - ox))
    return oz + (sz - oz) * t


def _ensure_front_winding(pts):
    """Guarantee a decal polygon winds with outward +Z normal in engine3d."""
    area2 = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i][0], pts[i][1]
        x1, y1 = pts[(i + 1) % n][0], pts[(i + 1) % n][1]
        area2 += x0 * y1 - x1 * y0
    if area2 < 0.0:
        pts = list(reversed(pts))
    return pts


def _decal_quad(x0, y0, x1, y1, col, dz=0.0018, layer=2):
    """Single front-facing decal quad conformed onto the sculpted face surface."""
    xa, xb = (x0, x1) if x0 <= x1 else (x1, x0)
    ya, yb = (y0, y1) if y0 <= y1 else (y1, y0)
    pts = [
        (xa, ya, _head_front_z(xa, ya) + dz),
        (xb, ya, _head_front_z(xb, ya) + dz),
        (xb, yb, _head_front_z(xb, yb) + dz),
        (xa, yb, _head_front_z(xa, yb) + dz),
    ]
    m = Mesh()
    m.face(_ensure_front_winding(pts), col, layer, False, False)
    return m


def _decal_rect_rot(cx, cy, w, h, rot_deg, col, dz=0.0018, layer=2):
    """Rotated 2D decal rectangle projected cleanly onto the face surface."""
    rad = math.radians(rot_deg)
    c, s = math.cos(rad), math.sin(rad)
    hw, hh = w * 0.5, h * 0.5
    corners = [(-hw, -hh), (+hw, -hh), (+hw, +hh), (-hw, +hh)]
    pts = []
    for lx, ly in corners:
        x = cx + lx * c - ly * s
        y = cy + lx * s + ly * c
        pts.append((x, y, _head_front_z(x, y) + dz))
    m = Mesh()
    m.face(_ensure_front_winding(pts), col, layer, False, False)
    return m


def _decal_poly(pts_2d, col, dz=0.0018, layer=2):
    """Convex 2D polygon [(x, y), ...] conformed onto the face surface."""
    pts = [(x, y, _head_front_z(x, y) + dz) for x, y in pts_2d]
    m = Mesh()
    m.face(_ensure_front_winding(pts), col, layer, False, False)
    return m


def _decal_ribbon(outer_pts, inner_pts, col, dz=0.0018, layer=2):
    """Strip of quads connecting two equal-length 2D contour curves on the face."""
    m = Mesh()
    for i in range(len(outer_pts) - 1):
        quad = [outer_pts[i], outer_pts[i + 1], inner_pts[i + 1], inner_pts[i]]
        pts = [(x, y, _head_front_z(x, y) + dz) for x, y in quad]
        m.face(_ensure_front_winding(pts), col, layer, False, False)
    return m


# ── Custom sculpted Humanoid subclass ───────────────────────────────────
def default_spec():
    return dict(
        skin=SKIN,
        hair=HAIR,
        jacket=TEE_COL,
        vest=None,
        pants=PANTS_COL,
        boots=SHOE_COL,
        sole=SOLE_COL,
        glove=None,
        accent=None,
        iris=IRIS,
        ears=True,
        brow_t=4,
        head_w=0.98,
        scale=1.0,
        bulk=0.96,
        detail="hd",
        belt=None,
        sleeves="short",
        crew=True,
        expression="brood",
    )


class PhotoGuyHumanoid(Humanoid):
    """Custom sculpted engine3d.Humanoid built to match the reference portrait.

    Uses the standard 21-slot Humanoid skeleton, GPU skinning, poses, and
    expressions while upgrading the head, hair fade/fringe, nose + septum,
    ears + stud earring, cheekbone gothic-M tattoo, double-slit eyebrow,
    chinstrap beard, crew-neck collar, and 3D gold chain necklace.
    """

    def __init__(self, spec=None):
        s = default_spec()
        if spec:
            s.update(spec)
        super().__init__(s)
        self._gl_spec_key = "photo_guy_3d_custom_v4"

    def _expr_params(self):
        if self._expression in EXTRA_EXPRESSIONS:
            return EXTRA_EXPRESSIONS[self._expression]
        return EXPRESSIONS.get(self._expression, EXPRESSIONS["neutral"])

    # ── Face decals (face = base layer, face2 = crisp top details) ──────
    def _face_parts(self):
        exp = self._expr_params()
        open_h = max(0.0, min(1.0, exp["mouth_open"] + self._mouth_open))
        eh = exp["eye_h"]
        brow_y = 0.1635 + exp["brow_y"]
        brow_tilt = exp["brow_tilt"]

        face = []
        face2 = []

        # 1. Moody orbital shadows & under-eye hollows (brooding gaze)
        for sx in (-1.0, 1.0):
            ex = sx * 0.042
            face.append(_decal_poly([
                (ex - 0.022, 0.137), (ex + 0.022, 0.137),
                (ex + 0.017, 0.128), (ex - 0.017, 0.128),
            ], UNDER_EYE, dz=0.0010))
            face.append(_decal_poly([
                (ex - 0.026, 0.148), (ex + 0.026, 0.148),
                (ex + 0.023, 0.158), (ex - 0.023, 0.158),
            ], EYE_SHAD, dz=0.0010))

        # 2. Intense hooded dark eyes (almond sclera + dark espresso iris + catchlight)
        eye_cy = 0.1425
        eye_hh = 0.0092 * eh
        for sx in (-1.0, 1.0):
            ex = sx * 0.042
            pts_eye = [
                (ex - 0.021, eye_cy - 0.0008),
                (ex - 0.010, eye_cy - eye_hh * 0.85),
                (ex + 0.010, eye_cy - eye_hh * 0.85),
                (ex + 0.021, eye_cy - 0.0010),
                (ex + 0.010, eye_cy + eye_hh * 0.90),
                (ex - 0.010, eye_cy + eye_hh * 0.90),
            ]
            face.append(_decal_poly(pts_eye, SCLERA, dz=0.0016))
            # Large dark espresso iris tucked under heavy hooded upper lid
            ih = min(eye_hh * 1.00, 0.0092)
            iw = 0.0112
            face2.append(_decal_quad(ex - iw, eye_cy - ih * 0.80,
                                     ex + iw, eye_cy + ih * 0.88, IRIS, dz=0.0022))
            pw, ph = 0.0058, ih * 0.56
            face2.append(_decal_quad(ex - pw, eye_cy - ph * 0.65,
                                     ex + pw, eye_cy + ph * 0.88, PUPIL, dz=0.0028))
            if eh > 0.35:
                gx = ex + 0.0036
                gy = eye_cy + ih * 0.24
                face2.append(_decal_quad(gx - 0.0020, gy - 0.0018,
                                         gx + 0.0020, gy + 0.0018, GLINT, dz=0.0034))
            # Heavy hooded upper eyelid / lash crease
            lid_y = eye_cy + eye_hh * 0.82
            face2.append(_decal_rect_rot(ex, lid_y + 0.0016, 0.044, 0.0050,
                                         sx * -4.0, LASH, dz=0.0031))
            face2.append(_decal_quad(ex - 0.016, eye_cy - eye_hh * 0.96 - 0.0018,
                                     ex + 0.016, eye_cy - eye_hh * 0.80,
                                     mix(SKIN, LASH, 0.40), dz=0.0021))

        # 3. Sleek dark eyebrows — DOUBLE SLITS on his LEFT brow (-X = photo right!)
        rt = brow_tilt
        face2.append(_decal_rect_rot(+0.036, brow_y - 0.0005, 0.044, 0.0094,
                                     rt + 2.0, BROW_COL, dz=0.0028))
        face2.append(_decal_rect_rot(+0.063, brow_y + 0.0010, 0.020, 0.0076,
                                     rt - 14.0, BROW_COL, dz=0.0028))

        # Left brow (-X, photo right): continuous inner brow + two crisp razor slits!
        lt = -brow_tilt
        face2.append(_decal_rect_rot(-0.034, brow_y - 0.0005, 0.042, 0.0094,
                                     lt - 2.0, BROW_COL, dz=0.0028))
        # Subtle narrow razor gap 1 (~x=-0.056), middle sliver, gap 2 (~x=-0.066), outer tail
        face2.append(_decal_rect_rot(-0.0615, brow_y + 0.0014, 0.0054, 0.0086,
                                     lt + 8.0, BROW_COL, dz=0.0028))
        face2.append(_decal_rect_rot(-0.0725, brow_y + 0.0006, 0.0095, 0.0070,
                                     lt + 15.0, BROW_COL, dz=0.0028))

        # 4. Gothic Old-English "M" under-eye tattoo on RIGHT cheek (+X = photo left!)
        tx, ty = 0.060, 0.116
        dz_tat = 0.0026
        for dx_p, ph_p in ((-0.0044, 0.0102), (0.0, 0.0098), (0.0044, 0.0102)):
            face2.append(_decal_quad(tx + dx_p - 0.0010, ty - ph_p * 0.5,
                                     tx + dx_p + 0.0010, ty + ph_p * 0.5,
                                     TATTOO_INK, dz=dz_tat))
        face2.append(_decal_quad(tx - 0.0056, ty + 0.0034, tx + 0.0052, ty + 0.0052,
                                 TATTOO_INK, dz=dz_tat))
        for dx_p in (-0.0044, 0.0, 0.0044):
            face2.append(_decal_quad(tx + dx_p - 0.0015, ty - 0.0054,
                                     tx + dx_p + 0.0015, ty - 0.0039,
                                     TATTOO_INK, dz=dz_tat))
        face2.append(_decal_quad(tx + 0.0040, ty + 0.0010, tx + 0.0064, ty + 0.0026,
                                 TATTOO_INK, dz=dz_tat))

        # 5. Sculpted lips & mouth (y ≈ 0.062)
        mc_y = 0.062
        curve = exp["mouth_curve"]
        mw = 0.052 * exp["mouth_w"]
        face.append(_decal_poly([
            (-mw * 0.45, mc_y + 0.0005), (+mw * 0.45, mc_y + 0.0005),
            (+mw * 0.22, mc_y + 0.0066), (0.0, mc_y + 0.0050),
            (-mw * 0.22, mc_y + 0.0066),
        ], LIP_UP, dz=0.0018))
        face.append(_decal_poly([
            (-mw * 0.40, mc_y - 0.0005), (-mw * 0.22, mc_y - 0.0078),
            (+mw * 0.22, mc_y - 0.0078), (+mw * 0.40, mc_y - 0.0005),
        ], LIP_LOW, dz=0.0018))
        face.append(_decal_quad(-mw * 0.20, mc_y - 0.0056, mw * 0.20, mc_y - 0.0024,
                                LIP_HI, dz=0.0021))
        face2.append(_decal_quad(-mw * 0.40, mc_y - 0.0013, mw * 0.40, mc_y + 0.0013,
                                 LIP_LINE, dz=0.0026))
        for sx in (-1.0, 1.0):
            face2.append(_decal_rect_rot(sx * mw * 0.44, mc_y + curve * 0.8 - 0.0008,
                                         0.010, 0.0026, sx * (14.0 if curve <= 0 else -16.0),
                                         LIP_LINE, dz=0.0026))
        if open_h > 0.01:
            face2.append(_decal_quad(-mw * 0.32, mc_y - 0.002 - 0.015 * open_h,
                                     mw * 0.32, mc_y + 0.0015, (42, 16, 16), dz=0.0028))

        # 6. Light wispy mustache (tapered, narrow philtrum gap right below septum)
        for sx in (-1.0, 1.0):
            face.append(_decal_rect_rot(sx * 0.019, 0.0745, 0.030, 0.0082,
                                        sx * -13.0, STACHE_SOFT, dz=0.0014))
            face2.append(_decal_rect_rot(sx * 0.018, 0.0745, 0.023, 0.0050,
                                         sx * -13.0, STACHE_COL, dz=0.0022))
            face2.append(_decal_rect_rot(sx * 0.032, 0.0680, 0.012, 0.0038,
                                         sx * -34.0, STACHE_SOFT, dz=0.0021))

        # 7. Subtle soul patch + continuous tapered jawline chinstrap beard
        face.append(_decal_quad(-0.007, 0.045, 0.007, 0.052, STACHE_SOFT, dz=0.0014))
        face2.append(_decal_quad(-0.0045, 0.046, 0.0045, 0.0505, BEARD_COL, dz=0.0020))

        # Continuous smooth jaw-contour beard ribbon hugging the very outer jawline!
        outer_jaw = [
            (-0.088, 0.106), (-0.084, 0.082), (-0.076, 0.056),
            (-0.058, 0.034), (-0.032, 0.022), (0.000, 0.020),
            (+0.032, 0.022), (+0.058, 0.034), (+0.076, 0.056),
            (+0.084, 0.082), (+0.088, 0.106),
        ]
        soft_inner = [
            (-0.083, 0.106), (-0.077, 0.082), (-0.068, 0.058),
            (-0.051, 0.040), (-0.028, 0.033), (0.000, 0.032),
            (+0.028, 0.033), (+0.051, 0.040), (+0.068, 0.058),
            (+0.077, 0.082), (+0.083, 0.106),
        ]
        dark_inner = [
            (-0.0855, 0.104), (-0.0805, 0.082), (-0.0725, 0.056),
            (-0.0545, 0.037), (-0.0295, 0.028), (0.000, 0.027),
            (+0.0295, 0.028), (+0.0545, 0.037), (+0.0725, 0.056),
            (+0.0805, 0.082), (+0.0855, 0.104),
        ]
        face.append(_decal_ribbon(outer_jaw, soft_inner, BEARD_SOFT, dz=0.0014))
        face2.append(_decal_ribbon(outer_jaw, dark_inner, BEARD_COL, dz=0.0020))

        return face, face2, False

    # ── Sculpted Head, Nose, Septum, Ears, Stud Earring, Messy Hair ─────
    def _build_head(self):
        head = []

        # 1. Sculpted 9-ring low-poly head loft with jaw chinstrap & side-fade shading
        rings = [_ring_points(row) for row in _HEAD_BANDS]

        def head_col(band_idx, seg_idx, _pts):
            if band_idx == -1:
                return BEARD_COL
            if band_idx >= len(rings) - 2:
                return HAIR_DARK
            is_front_center = (seg_idx == 11)
            is_front_outer = seg_idx in (0, 10)
            is_side_front = seg_idx in (1, 9)
            is_side_back = seg_idx in (2, 3, 7, 8)
            is_back = seg_idx in (4, 5, 6)

            if band_idx == 0:
                if is_front_center or is_front_outer or is_side_front:
                    return BEARD_COL
                return SKIN_DEEP
            if band_idx == 1:
                if is_front_center:
                    return mix(SKIN, BEARD_COL, 0.25)
                if is_front_outer:
                    return mix(SKIN, BEARD_COL, 0.35)
                if is_side_front:
                    return BEARD_SOFT
                return SKIN_SHAD
            if band_idx == 2:
                if is_side_front:
                    return mix(SKIN, BEARD_SOFT, 0.22)
                if is_back:
                    return FADE_LOW
                return SKIN
            if band_idx == 3:
                if is_side_back:
                    return FADE_LOW
                if is_back:
                    return FADE_MID
                return SKIN
            if band_idx == 4:
                if is_side_back:
                    return FADE_MID
                if is_back:
                    return FADE_TOP
                return SKIN
            if band_idx == 5:
                if is_front_center or is_front_outer:
                    return SKIN
                if is_side_front:
                    return FADE_MID
                return HAIR
            if band_idx >= 6:
                return HAIR
            return SKIN

        head.append(_loft_rings(rings, col_fn=head_col, cap_bottom=True, cap_top=True))

        # 2. Natural sculpted nose (rounded tip, subtle nostril wings)
        nose_rings = [
            (0.156, 0.0088, 0.114, 0.126),
            (0.130, 0.0110, 0.114, 0.136),
            (0.107, 0.0142, 0.114, 0.143),
            (0.097, 0.0115, 0.114, 0.133),
        ]
        n_rings_3d = []
        for y, hw_n, zb, zf in nose_rings:
            n_rings_3d.append([
                (+hw_n, y, zb),
                (+hw_n * 0.72, y, zf),
                (-hw_n * 0.72, y, zf),
                (-hw_n, y, zb),
            ])
        head.append(_loft_rings(
            n_rings_3d,
            col_fn=lambda b, s, _p: SKIN_SHAD if b == 2 else (SKIN if s == 1 else mix(SKIN, SKIN_SHAD, 0.45)),
            cap_bottom=True, cap_top=True,
        ))
        for sx in (-1.0, 1.0):
            head.append(cbox(0.011, 0.011, 0.014, mix(SKIN, SKIN_SHAD, 0.5),
                             center=(sx * 0.0128, 0.1035, 0.127), bevel=0.004))
            head.append(box(0.0052, 0.0034, 0.006, (56, 34, 28),
                            center=(sx * 0.0076, 0.0970, 0.130)))

        # 3. Black horseshoe septum ring (metallic arc + two tiny matte black beads)
        sep_col = _mat_col("char_metal", SEPTUM_DARK)
        bead_col = _mat_col("char_metal", SEPTUM_BEAD)
        for sx in (-1.0, 1.0):
            pts = [
                (sx * 0.0050, 0.0970, 0.1325),
                (sx * 0.0068, 0.0920, 0.1348),
                (sx * 0.0050, 0.0882, 0.1356),
            ]
            for k in range(len(pts) - 1):
                head.append(_tube_seg(pts[k], pts[k + 1], 0.0013, sep_col, sides=5))
            head.append(_octa_bead((sx * 0.0044, 0.0876, 0.1360), 0.0022, bead_col))

        # 4. Rounded sculpted ears + LEFT ear diamond/silver stud (-X = photo right!)
        for sx in (-1.0, 1.0):
            ear_rings = [
                (-0.028, 0.000, sx * 0.013, -0.006, +0.008),
                (-0.018, 0.000, sx * 0.019, -0.012, +0.012),
                (+0.004, 0.000, sx * 0.023, -0.016, +0.014),
                (+0.022, 0.000, sx * 0.022, -0.015, +0.012),
                (+0.030, 0.000, sx * 0.013, -0.008, +0.006),
            ]
            er3 = []
            for ey, xi, xo, zb, zf in ear_rings:
                er3.append([
                    (xi, ey, zb), (xo, ey, zb * 0.7),
                    (xo, ey, zf * 0.75), (xi, ey, zf),
                ])
            ear = _loft_rings(
                er3,
                col_fn=lambda b, s, _p: EAR_INNER if s == 2 else (SKIN_SHAD if b == 0 else SKIN),
                cap_bottom=True, cap_top=True,
            )
            em = Mesh()
            em.add(ear, m=m_mul(rot_y(sx * -22.0), rot_z(sx * -6.0)),
                   t=(sx * 0.092, 0.134, -0.006))
            head.append(em)

        head.append(_octa_bead((-0.103, 0.109, 0.006), 0.0044, _mat_col("char_metal", STUD_METAL)))
        head.append(_octa_bead((-0.1055, 0.109, 0.0088), 0.0036, _mat_col("char_metal", STUD_GEM)))

        # 5. Rounded fluffy wavy dark-brown crown + asymmetric tousled fringe over fade
        # Proportionate rounded dome (matching the exact photo hair-to-face ratio!)
        hair_dome_bands = [
            # (y,     rx,    zf,     zb)
            (0.205, 0.114, 0.112, 0.116),
            (0.236, 0.124, 0.126, 0.128),
            (0.266, 0.114, 0.118, 0.120),
            (0.288, 0.088, 0.094, 0.096),
            (0.300, 0.050, 0.056, 0.056),
        ]
        dome_rings = []
        for hy, hrx, hzf, hzb in hair_dome_bands:
            pts = []
            for k in range(12):
                ang = 2.0 * math.pi * k / 12.0
                sx_a, cz_a = math.sin(ang), math.cos(ang)
                pts.append((sx_a * hrx, hy, cz_a * (hzf if cz_a >= 0 else hzb)))
            dome_rings.append(pts)
        head.append(_loft_rings(
            dome_rings,
            col_fn=lambda b, s, _p: (
                HAIR_HI if b >= 3 else (HAIR_WARM if (b + s) % 3 == 0 else (HAIR_DARK if (b + s) % 3 == 2 else HAIR))
            ),
            cap_bottom=True, cap_top=True,
        ))

        # Back hair bulk tapering down cleanly into the back fade
        head.append(cbox(0.206, 0.086, 0.072, HAIR, center=(0.0, 0.194, -0.086), bevel=0.028))
        head.append(cbox(0.190, 0.058, 0.044, HAIR_DARK, center=(0.0, 0.144, -0.093), bevel=0.022))

        # Fluffy lateral temple puffs overhanging the faded sides (smooth rounded dome!)
        side_puffs = [
            (+0.098, 0.228, +0.026, 0.046, 0.052, 0.084,  4,  -8,  -6, HAIR),
            (+0.100, 0.240, -0.020, 0.046, 0.050, 0.090,  2,   4,  -4, HAIR_WARM),
            (+0.092, 0.214, +0.064, 0.042, 0.044, 0.058,  8, -12, -10, HAIR_DARK),
            (-0.098, 0.228, +0.024, 0.046, 0.052, 0.084,  4,   8,   6, HAIR),
            (-0.100, 0.240, -0.022, 0.046, 0.050, 0.090,  2,  -4,   4, HAIR_WARM),
            (-0.092, 0.216, +0.062, 0.042, 0.044, 0.056,  8,  12,  10, HAIR_DARK),
        ]
        for x, y, z, w, h, d, rx, ry, rz, col in side_puffs:
            cm = Mesh()
            cm.add(cbox(w, h, d, col, bevel=0.018),
                   m=m_mul(rot_y(ry), m_mul(rot_x(rx), rot_z(rz))), t=(x, y, z))
            head.append(cm)

        # Low soft tousled crown waves (adds texture without sharp corner spikes)
        top_tufts = [
            (-0.062, 0.276, +0.036, 0.056, 0.054, 0.038, 0.038, 0.028, 12,  10,  10, HAIR_WARM),
            (-0.022, 0.290, +0.044, 0.064, 0.060, 0.042, 0.042, 0.028, 12,   4,   6, HAIR),
            (+0.026, 0.292, +0.030, 0.066, 0.062, 0.042, 0.042, 0.030, 10,  -6,  -6, HAIR_HI),
            (+0.064, 0.275, +0.022, 0.056, 0.054, 0.038, 0.038, 0.028, 10, -10, -10, HAIR_WARM),
            (-0.048, 0.282, -0.028, 0.060, 0.060, 0.042, 0.042, 0.026, -10,  6,   8, HAIR),
            (+0.008, 0.292, -0.034, 0.068, 0.064, 0.046, 0.046, 0.028, -10, -4,  -4, HAIR_DARK),
            (+0.054, 0.278, -0.040, 0.058, 0.058, 0.040, 0.040, 0.026, -10, -8,  -8, HAIR),
        ]
        for x, y, z, w0, d0, w1, d1, h, rx, ry, rz, col in top_tufts:
            tm = Mesh()
            tm.add(_tapered_clump(w0, d0, w1, d1, h, col, top_col=HAIR_HI),
                   m=m_mul(rot_y(ry), m_mul(rot_x(rx), rot_z(rz))), t=(x, y, z))
            head.append(tm)

        # Asymmetric messy wavy fringe over the forehead (heavier on his right/+X, lighter over left/-X slits!)
        head.append(cbox(0.194, 0.038, 0.046, HAIR_DARK, center=(0.006, 0.224, 0.106), bevel=0.015))
        fringe_locks = [
            (+0.084, 0.226, 0.105, 0.042, 0.016, 0.054, 0.028,  9, -14, HAIR_DARK),
            (+0.060, 0.230, 0.118, 0.044, 0.015, 0.066, 0.028,  6, -10, HAIR),
            (+0.032, 0.234, 0.123, 0.042, 0.013, 0.068, 0.028,  5, -16, HAIR_WARM),
            (+0.006, 0.232, 0.124, 0.036, 0.012, 0.056, 0.024,  6, -20, HAIR),
            (-0.018, 0.230, 0.123, 0.036, 0.013, 0.042, 0.022,  7, -10, HAIR_DARK),
            (-0.044, 0.228, 0.120, 0.038, 0.014, 0.036, 0.022,  8,  +6, HAIR_WARM),
            (-0.068, 0.226, 0.114, 0.038, 0.014, 0.036, 0.022, 10, +12, HAIR),
            (-0.088, 0.222, 0.102, 0.034, 0.014, 0.040, 0.022, 12, +16, HAIR_DARK),
            # Front wispy tendrils drooping toward right brow (+X)
            (+0.050, 0.218, 0.127, 0.020, 0.006, 0.050, 0.014,  4, -18, HAIR_HI),
            (+0.020, 0.220, 0.129, 0.018, 0.006, 0.046, 0.014,  4, -24, HAIR_DARK),
            (-0.004, 0.220, 0.128, 0.016, 0.005, 0.036, 0.012,  5, -12, HAIR_HI),
        ]
        for x, y_top, z, wt, wb, ln, dp, rx, rz, col in fringe_locks:
            fm = Mesh()
            fm.add(_tapered_clump(wb, dp * 0.55, wt, dp, ln, col),
                   m=m_mul(rot_x(rx), rot_z(rz)),
                   t=(x, y_top - ln * 0.46, z))
            head.append(fm)

        return head

    # ── Black Crew-Neck Streetwear T-Shirt + Smooth Neck + 3D Gold Chain ─
    def _build_parts(self):
        super()._build_parts()
        nw = float(self.spec.get("bulk", 0.96))

        self._parts["head"] = self._flatten(self._build_head())

        # Smooth tapered 10-sided neck + subtle trapezius slope (cleanly inside collar!)
        neck_spec = [
            # (y,     rx,     zb,     zf)
            (0.515, 0.082, -0.064, +0.095),
            (0.556, 0.068, -0.060, +0.072),
            (0.592, 0.057, -0.055, +0.060),
            (0.654, 0.055, -0.054, +0.057),
        ]
        neck_rings = []
        for y, rx, zb, zf in neck_spec:
            pts = []
            for k in range(10):
                ang = 2.0 * math.pi * k / 10.0
                cx = math.sin(ang) * rx
                cz = math.cos(ang) * (zf if math.cos(ang) >= 0 else -zb)
                pts.append((cx, y, cz))
            neck_rings.append(pts)
        neck_mesh = _loft_rings(
            neck_rings,
            col_fn=lambda b, _s, _p: SKIN_SHAD if b == 0 else SKIN,
            cap_bottom=True, cap_top=True,
        )

        # Torso: matte-black crew-neck t-shirt with gently sloped streetwear shoulders
        sh_top = {"top": TEE_FOLD}
        torso = [
            cbox(0.40 * nw, 0.49, 0.236, TEE_COL, center=(0.0, 0.285, 0.0), bevel=0.042, cols=sh_top),
            cbox(0.42 * nw, 0.34, 0.256, TEE_COL, center=(0.0, 0.350, 0.0), bevel=0.046, cols=sh_top),
            cbox(0.41 * nw, 0.032, 0.246, TEE_COLLAR, center=(0.0, 0.052, 0.0), bevel=0.036),
            neck_mesh,
        ]
        # Sloped black t-shirt trapezius ramps + upper-back yoke sealing the back collar
        for sx in (-1.0, 1.0):
            trap = Mesh()
            trap.add(cbox(0.145 * nw, 0.054, 0.214, TEE_COL, bevel=0.022, cols=sh_top),
                     m=rot_z(sx * -13.0), t=(sx * 0.132 * nw, 0.525, 0.0))
            torso.append(trap)
        torso.append(cbox(0.175, 0.050, 0.088, TEE_COL, center=(0.0, 0.534, -0.042), bevel=0.024, cols=sh_top))

        # Clean flush front skin U-scoop inside the crew-neck opening (kept in torso
        # at z=0.1302 so the 3D gold chain at z=0.135..0.141 always drapes cleanly OVER it!)
        skin_mat = _mat_col("char_skin", SKIN)
        skin_sh_mat = _mat_col("char_skin", SKIN_SHAD)
        scoop_poly = Mesh()
        scoop_pts_2d = [
            (-0.072, 0.530), (-0.052, 0.504), (-0.026, 0.495),
            (0.000,  0.492), (+0.026, 0.495), (+0.052, 0.504), (+0.072, 0.530),
        ]
        scoop_pts = [(x, y, 0.1302) for x, y in scoop_pts_2d]
        scoop_poly.face(_ensure_front_winding(scoop_pts), skin_mat, 2, False, False)
        bridge_pts = [
            (-0.072, 0.530, 0.1302), (+0.072, 0.530, 0.1302),
            (+0.068, 0.548, 0.0780), (-0.068, 0.548, 0.0780),
        ]
        scoop_poly.face(_ensure_front_winding(bridge_pts), skin_mat, 2, False, False)
        torso.append(scoop_poly)
        notch = Mesh()
        notch.add(box(0.026, 0.010, 0.002, skin_sh_mat,
                      skip=("front", "left", "right", "top", "bottom")),
                  t=(0.0, 0.514, 0.1312))
        torso.append(notch)

        # Snug ribbed black crew-neck collar band hugging the U-scoop cleanly
        collar_pts = [
            (-0.080, 0.552, +0.012),
            (-0.082, 0.546, +0.084),
            (-0.074, 0.524, +0.128),
            (-0.052, 0.502, +0.132),
            (-0.026, 0.493, +0.133),
            (0.000,  0.490, +0.133),
            (+0.026, 0.493, +0.133),
            (+0.052, 0.502, +0.132),
            (+0.074, 0.524, +0.128),
            (+0.082, 0.546, +0.084),
            (+0.080, 0.552, +0.012),
            (+0.068, 0.558, -0.054),
            (0.000,  0.562, -0.068),
            (-0.068, 0.558, -0.054),
        ]
        n_col = len(collar_pts)
        for i in range(n_col):
            p0, p1 = collar_pts[i], collar_pts[(i + 1) % n_col]
            torso.append(_tube_seg(p0, p1, 0.0068, TEE_COLLAR, sides=6))

        # Thin delicate 3D Gold Chain Necklace draping cleanly over collarbone & black tee collar!
        gold_a = _mat_col("char_metal", GOLD_MAIN)
        gold_b = _mat_col("char_metal", GOLD_HI)
        chain_pts = [
            (0.000,  0.574, -0.064),
            (-0.050, 0.570, -0.048),
            (-0.066, 0.560, +0.008),
            (-0.060, 0.546, +0.086),
            (-0.051, 0.526, +0.135),
            (-0.039, 0.495, +0.142),
            (-0.025, 0.464, +0.141),
            (-0.012, 0.440, +0.140),
            (0.000,  0.432, +0.140),
            (+0.012, 0.440, +0.140),
            (+0.025, 0.464, +0.141),
            (+0.039, 0.495, +0.142),
            (+0.051, 0.526, +0.135),
            (+0.060, 0.546, +0.086),
            (+0.066, 0.560, +0.008),
            (+0.050, 0.570, -0.048),
        ]
        n_ch = len(chain_pts)
        for i in range(n_ch):
            p0, p1 = chain_pts[i], chain_pts[(i + 1) % n_ch]
            torso.append(_tube_seg(p0, p1, 0.0021, gold_a if i % 2 == 0 else gold_b, sides=5))

        self._parts["torso"] = self._flatten(torso)
        self._parts["chest"] = ([], [])
        self._parts["chest2"] = ([], [])
        self._parts["chest3"] = ([], [])

        # Relaxed streetwear short sleeves + bare forearms
        self._parts["uarm"] = self._flatten([
            cbox(0.138, 0.175, 0.144, TEE_COL, center=(0.0, -0.078, 0.0), bevel=0.032),
            cbox(0.142, 0.018, 0.148, TEE_COLLAR, center=(0.0, -0.160, 0.0), bevel=0.032),
            cbox(0.088, 0.165, 0.092, SKIN, center=(0.0, -0.228, 0.0), bevel=0.024),
        ])
        self._parts["uarm_acc"] = ([], [])
        self._uniq = None


def blocky_spec():
    """Standard house-style blocky engine3d.Humanoid spec (matches andrei_m/maru)."""
    return dict(
        skin=SKIN,
        hair=HAIR,
        jacket=TEE_COL,
        vest=None,
        pants=PANTS_COL,
        boots=SHOE_COL,
        sole=SOLE_COL,
        glove=None,
        accent=None,
        iris=IRIS,
        sclera=SCLERA,
        ears=True,
        brow_t=3,
        head_w=0.96,
        scale=1.0,
        bulk=0.96,
        belt=None,
        sleeves="short",
        crew=True,
        hair_style="mop",
        expression="brood",
    )


class BlockyGuyHumanoid(Humanoid):
    """Authentic Call of Acaristan blocky engine3d.Humanoid matching cast rigs.

    Keeps the exact classic box skull, box nose, box ears, and blocky body of
    ``andrei_m`` / ``biribel`` / ``maru`` while adding the portrait's signature
    details: dark messy mop + faded sides, brooding eyes, double eyebrow slits
    on his left brow, gothic "M" cheekbone tattoo on his right cheek, black
    horseshoe septum piercing, left ear diamond stud, wispy mustache, clean
    chinstrap beard, black crew-neck tee, and thin gold chain necklace.
    """

    def __init__(self, spec=None):
        s = blocky_spec()
        if spec:
            s.update(spec)
        super().__init__(s)
        self._gl_spec_key = "photo_guy_3d_blocky_v2"

    def _expr_params(self):
        if self._expression in EXTRA_EXPRESSIONS:
            return EXTRA_EXPRESSIONS[self._expression]
        return EXPRESSIONS.get(self._expression, EXPRESSIONS["neutral"])

    def _face_parts(self):
        s = self.spec
        hw = float(s.get("head_w", 0.96))
        flat = ("front", "left", "right", "top", "bottom")
        exp = self._expr_params()
        open_h = max(0.0, min(1.0, exp["mouth_open"] + self._mouth_open))
        eh = exp["eye_h"]
        brow_y = 0.178 + exp["brow_y"]
        brow_tilt = exp["brow_tilt"]

        face = []
        face2 = []

        # 1. Classic rig.py blocky eyes (sclera + dark espresso iris + heavy lid + under-eye shadow)
        for exx in (-0.046, 0.046):
            # Subtle brooding under-eye shadow bar
            face.append(box(0.044, 0.011, 0.004, UNDER_EYE,
                            center=(exx, 0.132, 0.1216), skip=flat))
            # Sclera
            face.append(box(0.046, 0.024 * eh, 0.004, SCLERA,
                            center=(exx, 0.148, 0.1220), skip=flat))
            # Dark espresso iris + tiny catchlight pixel
            face2.append(box(0.024, 0.024 * eh, 0.004, IRIS,
                             center=(exx, 0.148, 0.1234), skip=flat))
            if eh > 0.35:
                face2.append(box(0.0055, 0.0055, 0.004, GLINT,
                                 center=(exx + 0.005, 0.1525, 0.1243), skip=flat))
            # Hooded upper lash/lid bar
            face2.append(box(0.048, 0.0085, 0.004, LASH,
                             center=(exx, 0.148 + 0.012 * eh + 0.0032, 0.1238), skip=flat))

        # 2. Classic blocky eyebrows — DOUBLE SLITS on his LEFT brow (-X = photo right!)
        # Right eyebrow (+X, viewer left): solid thick bar
        rb = Mesh()
        rb.add(box(0.056, 0.0165, 0.004, BROW_COL, skip=flat),
               m=rot_z(brow_tilt), t=(+0.047, brow_y, 0.1226))
        face2.append(rb)
        # Left eyebrow (-X, viewer right): 3 crisp blocky segments separated by 2 razor slits!
        lb = Mesh()
        lb_m = rot_z(-brow_tilt)
        lb_t = (-0.047, brow_y, 0.1226)
        lb.add(box(0.036, 0.0165, 0.004, BROW_COL, center=(+0.010, 0.0, 0.0), skip=flat),
               m=lb_m, t=lb_t)
        lb.add(box(0.0065, 0.0155, 0.004, BROW_COL, center=(-0.0165, 0.0, 0.0), skip=flat),
               m=lb_m, t=lb_t)
        lb.add(box(0.0090, 0.0140, 0.004, BROW_COL, center=(-0.0295, 0.0, 0.0), skip=flat),
               m=lb_m, t=lb_t)
        face2.append(lb)

        # 3. Gothic "M" under-eye tattoo on RIGHT cheek (+X = photo left!)
        tx, ty, tz = +0.060, 0.114, 0.1242
        for dx_p in (-0.0050, 0.0, +0.0050):
            face2.append(box(0.0024, 0.0120, 0.004, TATTOO_INK,
                             center=(tx + dx_p, ty, tz), skip=flat))
            face2.append(box(0.0034, 0.0020, 0.004, TATTOO_INK,
                             center=(tx + dx_p, ty - 0.0054, tz), skip=flat))
        face2.append(box(0.0130, 0.0024, 0.004, TATTOO_INK,
                         center=(tx, ty + 0.0052, tz), skip=flat))

        # 4. Classic blocky mouth (responsive to EXPRESSIONS + mouth_open)
        mc_y = 0.055
        curve = exp["mouth_curve"]
        mw = 0.062 * exp["mouth_w"]
        face.append(box(mw * 0.82, 0.013, 0.004, LIP_LOW, center=(0.0, mc_y - 0.002, 0.1222), skip=flat))
        face.append(box(mw * 0.78, 0.007, 0.004, LIP_UP, center=(0.0, mc_y + 0.004, 0.1224), skip=flat))
        face2.append(box(mw * 0.62, 0.0045, 0.004, LIP_LINE, center=(0.0, mc_y + 0.0005, 0.1232), skip=flat))
        for sx in (-1.0, 1.0):
            face2.append(box(mw * 0.24, 0.0045, 0.004, LIP_LINE,
                             center=(sx * mw * 0.36, mc_y + curve * 0.85, 0.1232), skip=flat))
        if open_h > 0.01:
            face2.append(box(mw * 0.56, 0.006 + 0.022 * open_h, 0.004, (44, 18, 18),
                             center=(0.0, mc_y - 0.004, 0.1235), skip=flat))

        # 5. Light wispy blocky mustache (split cleanly under septum ring) + soul patch
        for sx in (-1.0, 1.0):
            ms = Mesh()
            ms.add(box(0.028, 0.0075, 0.004, STACHE_COL, skip=flat),
                   m=rot_z(sx * -10.0), t=(sx * 0.020, 0.0675, 0.1236))
            face2.append(ms)
        face2.append(box(0.012, 0.0065, 0.004, BEARD_COL, center=(0.0, 0.041, 0.1232), skip=flat))

        # 6. Crisp blocky chinstrap jawline beard (clean cheeks, hugs chin + outer jaw!)
        face.append(box(0.188 * hw, 0.022, 0.003, BEARD_SOFT, center=(0.0, 0.024, 0.1214), skip=flat))
        face2.append(box(0.186 * hw, 0.015, 0.003, BEARD_COL, center=(0.0, 0.018, 0.1222), skip=flat))
        for sx in (-1.0, 1.0):
            face.append(box(0.017, 0.088, 0.003, BEARD_SOFT,
                            center=(sx * (0.092 * hw), 0.066, 0.1214), skip=flat))
            face2.append(box(0.011, 0.082, 0.003, BEARD_COL,
                             center=(sx * (0.094 * hw), 0.062, 0.1222), skip=flat))

        return face, face2, False

    def _build_parts(self):
        super()._build_parts()
        s = self.spec
        hw = float(s.get("head_w", 0.96))
        nw = float(s.get("bulk", 0.96))
        flat = ("front", "left", "right", "top", "bottom")

        # 1. Authentic blocky engine3d head (exact rig.py box skull, box nose, box ears!)
        head = [
            box(0.20 * hw, 0.24, 0.22, SKIN, center=(0.0, 0.13, 0.01)),
            # Classic rig.py box nose (lifted 4 mm so septum sits cleanly above mustache)
            box(0.035, 0.054, 0.034, mix(SKIN, (0, 0, 0), 0.12), center=(0.0, 0.117, 0.130)),
        ]
        # Classic rig.py blocky ears
        for sx in (-1.0, 1.0):
            head.append(box(0.024, 0.055, 0.045, mix(SKIN, (40, 10, 10), 0.12),
                            center=(sx * (0.10 * hw + 0.01), 0.135, 0.0)))

        # Left ear blocky silver/diamond stud (-X = photo right!)
        stud_x = -(0.10 * hw + 0.020)
        head.append(box(0.009, 0.009, 0.009, _mat_col("char_metal", STUD_METAL),
                        center=(stud_x, 0.111, 0.008)))
        head.append(box(0.007, 0.007, 0.007, _mat_col("char_metal", STUD_GEM),
                        center=(stud_x - 0.003, 0.111, 0.011)))

        # Blocky black horseshoe septum ring cleanly beneath the box nose (bottom y=0.090)
        sep_m = _mat_col("char_metal", SEPTUM_DARK)
        bead_m = _mat_col("char_metal", SEPTUM_BEAD)
        for sx in (-1.0, 1.0):
            head.append(box(0.0032, 0.009, 0.004, sep_m, center=(sx * 0.0072, 0.0865, 0.135)))
            head.append(box(0.0050, 0.0050, 0.0050, bead_m, center=(sx * 0.0054, 0.0812, 0.136)))

        # Chinstrap beard wrapping cleanly around the sides & bottom of the boxy jaw!
        head.append(box(0.202 * hw, 0.016, 0.110, BEARD_COL, center=(0.0, 0.014, 0.068)))
        for sx in (-1.0, 1.0):
            head.append(box(0.008, 0.026, 0.118, BEARD_COL,
                            center=(sx * (0.101 * hw), 0.024, 0.064)))
            head.append(box(0.008, 0.084, 0.020, BEARD_SOFT,
                            center=(sx * (0.101 * hw), 0.068, 0.095)))

        # Classic engine3d boxy mop/fringe + crisp faded undercut sides!
        # Main fluffy mop cap (boxy rig.py style, slightly wider than faded sides)
        head.append(box(0.236 * hw, 0.074, 0.250, HAIR, center=(0.0, 0.262, -0.004)))
        head.append(box(0.214 * hw, 0.125, 0.056, HAIR, center=(0.0, 0.188, -0.104)))
        # Faded back nape + buzzed tapered sides above ears
        head.append(box(0.204 * hw, 0.068, 0.032, FADE_MID, center=(0.0, 0.100, -0.100)))
        head.append(box(0.198 * hw, 0.044, 0.024, FADE_LOW, center=(0.0, 0.054, -0.098)))
        for sx in (-1.0, 1.0):
            # Overhanging mop side bulk
            head.append(box(0.024, 0.058, 0.195, HAIR_WARM,
                            center=(sx * (0.112 * hw), 0.242, -0.008)))
            # Tapered clipper fade above the ear (narrow & flush!)
            head.append(box(0.008, 0.042, 0.165, FADE_TOP,
                            center=(sx * (0.101 * hw), 0.208, -0.020)))
            head.append(box(0.006, 0.036, 0.145, FADE_MID,
                            center=(sx * (0.101 * hw), 0.176, -0.028)))
            head.append(box(0.005, 0.026, 0.115, FADE_LOW,
                            center=(sx * (0.101 * hw), 0.150, -0.040)))

        # Classic boxy top curls/tufts (just like rig.py "mop", compact so full head frames cleanly)
        for tx, ty, tz, tw, th, col in (
            (-0.070, 0.296, +0.034, 0.068, 0.030, HAIR_WARM),
            (+0.015, 0.302, -0.012, 0.082, 0.032, HAIR),
            (+0.075, 0.294, +0.042, 0.062, 0.028, HAIR_DARK),
            (-0.028, 0.300, +0.072, 0.066, 0.030, HAIR),
            (+0.048, 0.296, -0.074, 0.070, 0.028, HAIR_WARM),
            (-0.080, 0.292, -0.058, 0.064, 0.028, HAIR_DARK),
            (+0.032, 0.302, +0.068, 0.058, 0.028, HAIR_HI),
        ):
            head.append(box(tw, th, tw, col, center=(tx * hw, ty, tz)))

        # Asymmetric chunky blocky fringe locks (longer over right brow/+X, shorter over left/-X slits!)
        for fx, fh, fz_, rz, col in (
            (+0.076, 0.046, 0.119, -8,  HAIR_DARK),
            (+0.042, 0.058, 0.123, -12, HAIR),
            (+0.006, 0.052, 0.124, -14, HAIR_WARM),
            (-0.030, 0.038, 0.122, -6,  HAIR_DARK),
            (-0.066, 0.034, 0.119, +8,  HAIR),
        ):
            fm = Mesh()
            fm.add(box(0.052, fh, 0.028, col), m=rot_z(rz),
                   t=(fx * hw, 0.256 - fh * 0.5, fz_))
            head.append(fm)

        self._parts["head"] = self._flatten(head)

        # 2. Keep the 100% standard blocky Humanoid torso/arms/legs — add crisp blocky
        #    crew-neck skin U-scoop + thin blocky gold chain on chest/torso!
        torso = [
            box(0.40 * nw, 0.52, 0.24, TEE_COL, center=(0.0, 0.30, 0.0)),
            box(0.42 * nw, 0.40, 0.28, TEE_COL, center=(0.0, 0.36, 0.0)),
            box(0.112, 0.085, 0.112, SKIN, center=(0.0, 0.60, 0.0)),
            # Blocky crew-neck ribbed collar rim
            box(0.152, 0.020, 0.148, TEE_COLLAR, center=(0.0, 0.562, 0.0)),
        ]
        # Gold chain wrapping cleanly around the blocky neck + bridging over shoulder top to front V!
        gold_a = _mat_col("char_metal", GOLD_MAIN)
        gold_b = _mat_col("char_metal", GOLD_HI)
        torso.append(box(0.126, 0.008, 0.126, gold_a, center=(0.0, 0.576, 0.0)))
        for sx in (-1.0, 1.0):
            torso.append(box(0.008, 0.008, 0.086, gold_b,
                             center=(sx * 0.059, 0.562, 0.100)))
        self._parts["torso"] = self._flatten(torso)

        # Chest layer 1 (chest): blocky skin crew-neck opening + black rim
        skin_mat = _mat_col("char_skin", SKIN)
        fz = 0.142
        chest = [
            box(0.136, 0.028, 0.004, skin_mat, center=(0.0, 0.546, fz), skip=flat),
            box(0.104, 0.024, 0.004, skin_mat, center=(0.0, 0.522, fz), skip=flat),
            box(0.064, 0.016, 0.004, skin_mat, center=(0.0, 0.504, fz), skip=flat),
            # Crisp dark crew-neck rim lining the skin scoop
            box(0.082, 0.009, 0.004, TEE_COLLAR, center=(0.0, 0.494, fz + 0.0008), skip=flat),
        ]
        for sx in (-1.0, 1.0):
            rm = Mesh()
            rm.add(box(0.011, 0.068, 0.004, TEE_COLLAR, skip=flat),
                   m=rot_z(sx * -26.0), t=(sx * 0.056, 0.526, fz + 0.0008))
            chest.append(rm)
        self._parts["chest"] = self._flatten(chest)

        # Chest layer 2 (chest2): thin blocky gold chain draping in a clean V over tee!
        chest2 = []
        for sx in (-1.0, 1.0):
            cm = Mesh()
            cm.add(box(0.0075, 0.132, 0.004, gold_a, skip=flat),
                   m=rot_z(sx * -24.0), t=(sx * 0.032, 0.498, fz + 0.0024))
            chest2.append(cm)
        chest2.append(box(0.012, 0.009, 0.004, gold_b, center=(0.0, 0.436, fz + 0.0028), skip=flat))
        self._parts["chest2"] = self._flatten(chest2)
        self._parts["chest3"] = ([], [])
        self._parts["uarm_acc"] = ([], [])
        self._uniq = None


def build_guy_humanoid(expression="brood", style="blocky"):
    """Build and return the custom engine3d.Humanoid ('blocky' or 'sculpted')."""
    if style == "sculpted":
        return PhotoGuyHumanoid({"expression": expression})
    return BlockyGuyHumanoid({"expression": expression})


# ── Studio Backdrop & Rendering Helpers ─────────────────────────────────
def _studio_bg_surface(w, h, top_col, glow_col, floor_col):
    """Pre-render a smooth studio vignette backdrop matching the red portrait."""
    surf = pygame.Surface((w, h))
    sw, sh = max(64, w // 4), max(64, h // 4)
    small = pygame.Surface((sw, sh))
    scx, scy = sw * 0.5, sh * 0.46
    smax = math.hypot(sw * 0.60, sh * 0.60)
    px = pygame.PixelArray(small)
    for y in range(sh):
        fy = y / max(1, sh - 1)
        for x in range(sw):
            d = math.hypot(x - scx, (y - scy) * 1.02) / smax
            glow = max(0.0, 1.0 - d * 1.08) ** 1.45
            base = (
                int(top_col[0] + (floor_col[0] - top_col[0]) * fy * 0.40),
                int(top_col[1] + (floor_col[1] - top_col[1]) * fy * 0.40),
                int(top_col[2] + (floor_col[2] - top_col[2]) * fy * 0.40),
            )
            r = min(255, int(base[0] + (glow_col[0] - base[0]) * glow))
            g = min(255, int(base[1] + (glow_col[1] - base[1]) * glow))
            b = min(255, int(base[2] + (glow_col[2] - base[2]) * glow))
            px[x, y] = (r << 16) | (g << 8) | b
    del px
    pygame.transform.smoothscale(small, (w, h), surf)
    return surf


def _life_pose(base_pose, t_s):
    """Subtle breathing & natural micro-sway for the interactive viewer."""
    out = dict(base_pose)
    br = math.sin(t_s * 1.85)
    sw = math.sin(t_s * 0.72)
    out["spine"] = out.get("spine", 3.0) + br * 0.65
    out["head_p"] = out.get("head_p", 0.0) - br * 0.55
    out["head_y"] = out.get("head_y", 0.0) + sw * 1.4
    out["lsh_r"] = out.get("lsh_r", 6.0) + br * 0.4
    out["rsh_r"] = out.get("rsh_r", 6.0) + br * 0.4
    return out


def _make_studio_renderer(w, h, backdrop_idx=0, show_floor=True):
    _name, top_c, _glow_c, floor_c, light_kw = BACKDROPS[backdrop_idx]
    r = engine3d.Renderer(w, h, fog=top_c, fog_start=18.0, fog_end=55.0)
    r.light = Light(**light_kw)
    if show_floor:
        r.bake(quad_xz(-8, -8, 8, 8, 0.0, floor_c, seg=4,
                       colfn=lambda i, j: mix(floor_c, (255, 255, 255), 0.04) if (i + j) % 2 else floor_c))
        r.bake(cbox(0.86, 0.05, 0.86, mix(floor_c, (70, 56, 58), 0.35),
                    center=(0.0, 0.025, 0.0), bevel=0.14))
    return r


def _studio_lights(backdrop_idx=0):
    """Balanced key + subtle crimson rim lighting matching the studio portrait."""
    if backdrop_idx == 0:
        return [
            dict(pos=(-0.85, 2.05, -0.85), color=(255, 234, 218), intensity=0.34, range=4.5, kind="point"),
            dict(pos=(0.95, 1.95, 0.80), color=(220, 62, 74), intensity=0.45, range=4.0, kind="point"),
        ]
    return [
        dict(pos=(-0.85, 2.05, -0.85), color=(240, 236, 232), intensity=0.30, range=4.5, kind="point"),
        dict(pos=(0.95, 1.95, 0.80), color=(150, 180, 230), intensity=0.42, range=4.0, kind="point"),
    ]


def render_still(hum, *, w=540, h=540, yaw=180.0, pitch=2.0, dist=1.22,
                 target_y=1.70, fov=28.0, pose="portrait", expression=None,
                 backdrop_idx=0, show_floor=False):
    """Render one studio frame to a pygame Surface."""
    if expression is not None:
        hum.set_expression(expression, 0.0)
    _name, top_c, glow_c, floor_c, _lk = BACKDROPS[backdrop_idx]
    bg = _studio_bg_surface(w, h, top_c, glow_c, floor_c)
    r = _make_studio_renderer(w, h, backdrop_idx=backdrop_idx, show_floor=show_floor)
    pr = math.radians(pitch)
    cam = (0.0, target_y + math.sin(pr) * dist, -math.cos(pr) * dist)
    r.set_lights(_studio_lights(backdrop_idx))
    r.set_camera(cam, (0.0, target_y, 0.0), fov)
    r.surface.blit(bg, (0, 0))
    r.begin()
    if show_floor:
        r.add_static()
    pose_dict = EXTRA_POSES.get(pose) or POSES.get(pose, {})
    r.add_humanoid(hum, pose_dict, (0.0, 0.0, 0.0), yaw, rifle_on=False)
    r.flush(r.surface)
    out = r.surface.copy()
    if hasattr(r, "release"):
        r.release()
    return out


# ── Showcase / Contact Sheet Export ─────────────────────────────────────
def _build_turnaround_sheet(hum, panels, font, tw=420, th=420, lab=28):
    cols, rows = 3, 2
    sheet = pygame.Surface((tw * cols, (th + lab) * rows))
    sheet.fill((16, 12, 15))
    for idx, (title, kw) in enumerate(panels):
        surf = render_still(hum, w=tw, h=th, backdrop_idx=0, **kw)
        cx, cy = (idx % cols) * tw, (idx // cols) * (th + lab)
        sheet.blit(surf, (cx, cy))
        pygame.draw.rect(sheet, (86, 28, 36), (cx, cy, tw, th + lab), 1)
        txt = font.render(title, True, (238, 226, 220))
        sheet.blit(txt, (cx + (tw - txt.get_width()) // 2, cy + th + 5))
    return sheet


def save_shots(outdir=None, backend=None):
    if backend:
        os.environ["ACARISTAN_RENDERER"] = backend
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    pygame.init()
    pygame.display.set_mode((64, 64))

    outdir = outdir or os.path.join(ROOT, "outputs", "guy3d")
    os.makedirs(outdir, exist_ok=True)
    font_path = os.path.join(ROOT, "assets", "fonts", "IBMPlexMono-SemiBold.ttf")
    font = pygame.font.Font(font_path, 15) if os.path.exists(font_path) else pygame.font.SysFont(None, 18)

    hum_blocky = build_guy_humanoid("brood", style="blocky")
    hum_sculpt = build_guy_humanoid("brood", style="sculpted")

    panels = [
        ("FRONT PORTRAIT", dict(yaw=180.0, pitch=2.0, dist=1.22, target_y=1.70, fov=28.0, pose="portrait", expression="brood", show_floor=False)),
        ("LEFT 3/4 (SLITS + STUD)", dict(yaw=216.0, pitch=4.0, dist=1.26, target_y=1.70, fov=29.0, pose="portrait", expression="brood", show_floor=False)),
        ("RIGHT 3/4 (M TATTOO)", dict(yaw=144.0, pitch=4.0, dist=1.26, target_y=1.70, fov=29.0, pose="portrait", expression="brood", show_floor=False)),
        ("LEFT PROFILE (FADE + STUD)", dict(yaw=266.0, pitch=2.0, dist=1.30, target_y=1.70, fov=29.0, pose="portrait", expression="brood", show_floor=False)),
        ("BACK (FADE + CHAIN)", dict(yaw=0.0, pitch=5.0, dist=1.35, target_y=1.68, fov=30.0, pose="portrait", expression="brood", show_floor=False)),
        ("FULL BODY (STREETWEAR)", dict(yaw=198.0, pitch=9.0, dist=3.15, target_y=0.96, fov=36.0, pose="relaxed", expression="brood", show_floor=True)),
    ]

    # 1. Blocky (authentic engine3d house style) portrait + turnaround
    blocky_p = render_still(
        hum_blocky, w=640, h=640, yaw=180.0, pitch=2.0, dist=1.22,
        target_y=1.70, fov=28.0, pose="portrait", expression="brood",
        backdrop_idx=0, show_floor=False,
    )
    blocky_p_path = os.path.join(outdir, "blocky_portrait.png")
    pygame.image.save(blocky_p, blocky_p_path)

    blocky_sheet = _build_turnaround_sheet(hum_blocky, panels, font)
    blocky_s_path = os.path.join(outdir, "blocky_turnaround.png")
    pygame.image.save(blocky_sheet, blocky_s_path)

    # 2. Keep sculpted portrait + turnaround too
    sculpt_p = render_still(
        hum_sculpt, w=640, h=640, yaw=180.0, pitch=2.0, dist=1.22,
        target_y=1.70, fov=28.0, pose="portrait", expression="brood",
        backdrop_idx=0, show_floor=False,
    )
    portrait_path = os.path.join(outdir, "portrait_front.png")
    pygame.image.save(sculpt_p, portrait_path)

    sculpt_sheet = _build_turnaround_sheet(hum_sculpt, panels, font)
    sheet_path = os.path.join(outdir, "turnaround_sheet.png")
    pygame.image.save(sculpt_sheet, sheet_path)

    # 3. Side-by-side comparison sheet: Blocky vs Sculpted (portrait + full body)
    cw, ch, clab = 460, 460, 28
    comp = pygame.Surface((cw * 2, (ch + clab) * 2))
    comp.fill((16, 12, 15))
    comp_items = [
        ("BLOCKY (HOUSE ENGINE3D STYLE) — PORTRAIT", hum_blocky,
         dict(yaw=180.0, pitch=2.0, dist=1.22, target_y=1.70, fov=28.0, pose="portrait", expression="brood", show_floor=False)),
        ("SCULPTED VARIANT — PORTRAIT", hum_sculpt,
         dict(yaw=180.0, pitch=2.0, dist=1.22, target_y=1.70, fov=28.0, pose="portrait", expression="brood", show_floor=False)),
        ("BLOCKY (HOUSE ENGINE3D STYLE) — FULL BODY", hum_blocky,
         dict(yaw=198.0, pitch=9.0, dist=3.15, target_y=0.96, fov=36.0, pose="relaxed", expression="brood", show_floor=True)),
        ("SCULPTED VARIANT — FULL BODY", hum_sculpt,
         dict(yaw=198.0, pitch=9.0, dist=3.15, target_y=0.96, fov=36.0, pose="relaxed", expression="brood", show_floor=True)),
    ]
    for idx, (title, h_rig, kw) in enumerate(comp_items):
        surf = render_still(h_rig, w=cw, h=ch, backdrop_idx=0, **kw)
        cx, cy = (idx % 2) * cw, (idx // 2) * (ch + clab)
        comp.blit(surf, (cx, cy))
        pygame.draw.rect(comp, (86, 28, 36), (cx, cy, cw, ch + clab), 1)
        txt = font.render(title, True, (238, 226, 220))
        comp.blit(txt, (cx + (cw - txt.get_width()) // 2, cy + ch + 5))
    comp_path = os.path.join(outdir, "both_compare.png")
    pygame.image.save(comp, comp_path)

    for p in (blocky_p_path, blocky_s_path, portrait_path, sheet_path, comp_path):
        print(f"Saved {p}")
    return blocky_p_path, blocky_s_path, comp_path


# ── Interactive 3D Studio Viewer ────────────────────────────────────────
def run_viewer(start_preset="portrait", start_style="blocky"):
    pygame.init()
    win_w, win_h = 960, 760
    hud_h = 34
    view_h = win_h - hud_h
    screen = pygame.display.set_mode((win_w, win_h))
    pygame.display.set_caption("engine3d Studio Viewer — Custom 3D Guy (Standalone)")
    clock = pygame.time.Clock()

    font_path = os.path.join(ROOT, "assets", "fonts", "IBMPlexMono-SemiBold.ttf")
    font = pygame.font.Font(font_path, 14) if os.path.exists(font_path) else pygame.font.SysFont(None, 17)

    rw, rh = 720, int(720 * view_h / win_w)
    backdrop_idx = 0
    r = _make_studio_renderer(rw, rh, backdrop_idx=backdrop_idx, show_floor=True)
    bg_surf = _studio_bg_surface(rw, rh, *BACKDROPS[backdrop_idx][1:4])

    styles = ("blocky", "sculpted")
    si = styles.index(start_style) if start_style in styles else 0
    rigs = {st: build_guy_humanoid("brood", style=st) for st in styles}
    pose_names = list(EXTRA_POSES.keys()) + list(POSES.keys())
    expr_names = list(EXTRA_EXPRESSIONS.keys()) + list(EXPRESSIONS.keys())

    def apply_preset(key):
        pr = PRESETS[key]
        return (pr["yaw"], pr["pitch"], pr["dist"], pr["target_y"], pr["fov"],
                pose_names.index(pr["pose"]))

    yaw, pitch, dist, target_y, fov, pi = apply_preset(start_preset)
    ei = expr_names.index("brood")
    spinning = False
    dragging = False
    life_on = True
    t_acc = 0.0
    toast = ""
    toast_t = 0.0

    try:
        while True:
            dt = min(0.05, clock.tick(60) / 1000.0)
            t_acc += dt
            if toast_t > 0.0:
                toast_t = max(0.0, toast_t - dt)

            hum = rigs[styles[si]]

            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    return
                if ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE:
                        return
                    if ev.key == pygame.K_1:
                        yaw, pitch, dist, target_y, fov, pi = apply_preset("portrait")
                    elif ev.key == pygame.K_2:
                        yaw, pitch, dist, target_y, fov, pi = apply_preset("bust")
                    elif ev.key == pygame.K_3:
                        yaw, pitch, dist, target_y, fov, pi = apply_preset("full")
                    elif ev.key == pygame.K_v:
                        si = (si + 1) % len(styles)
                        hum = rigs[styles[si]]
                        hum.set_expression(expr_names[ei], 0.0)
                    elif ev.key == pygame.K_p:
                        pi = (pi + 1) % len(pose_names)
                    elif ev.key == pygame.K_e:
                        ei = (ei + 1) % len(expr_names)
                        for rg in rigs.values():
                            rg.set_expression(expr_names[ei], 0.0)
                    elif ev.key == pygame.K_b:
                        backdrop_idx = (backdrop_idx + 1) % len(BACKDROPS)
                        if hasattr(r, "release"):
                            r.release()
                        r = _make_studio_renderer(rw, rh, backdrop_idx=backdrop_idx, show_floor=True)
                        bg_surf = _studio_bg_surface(rw, rh, *BACKDROPS[backdrop_idx][1:4])
                    elif ev.key == pygame.K_l:
                        life_on = not life_on
                    elif ev.key == pygame.K_SPACE:
                        spinning = not spinning
                    elif ev.key == pygame.K_r:
                        yaw, pitch, dist, target_y, fov, pi = apply_preset("portrait")
                        ei = expr_names.index("brood")
                        for rg in rigs.values():
                            rg.set_expression("brood", 0.0)
                    elif ev.key == pygame.K_F12:
                        outdir = os.path.join(ROOT, "outputs", "guy3d")
                        os.makedirs(outdir, exist_ok=True)
                        snap_path = os.path.join(outdir, f"snap_{styles[si]}_{int(t_acc * 100)}.png")
                        pygame.image.save(screen.subsurface((0, 0, win_w, view_h)), snap_path)
                        toast = f"Saved {os.path.relpath(snap_path, ROOT)}"
                        toast_t = 2.5
                elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                    dragging = True
                elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
                    dragging = False
                elif ev.type == pygame.MOUSEMOTION and dragging:
                    yaw = (yaw - ev.rel[0] * 0.55) % 360.0
                    pitch = max(-25.0, min(55.0, pitch + ev.rel[1] * 0.35))
                elif ev.type == pygame.MOUSEWHEEL:
                    dist = max(0.68, min(5.5, dist - ev.y * 0.16))

            keys = pygame.key.get_pressed()
            if keys[pygame.K_LEFT] or keys[pygame.K_a]:
                yaw = (yaw - 1.8) % 360.0
            if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
                yaw = (yaw + 1.8) % 360.0
            if keys[pygame.K_UP]:
                dist = max(0.68, dist - 0.04)
            if keys[pygame.K_DOWN]:
                dist = min(5.5, dist + 0.04)
            if keys[pygame.K_w]:
                target_y = min(1.92, target_y + 0.018)
            if keys[pygame.K_s]:
                target_y = max(0.25, target_y - 0.018)
            if spinning and not dragging:
                yaw = (yaw + 0.65) % 360.0

            pr = math.radians(pitch)
            cam = (0.0, target_y + math.sin(pr) * dist, -math.cos(pr) * dist)
            r.set_lights(_studio_lights(backdrop_idx))
            r.set_camera(cam, (0.0, target_y, 0.0), fov)
            r.surface.blit(bg_surf, (0, 0))
            r.begin()
            if dist > 1.45:
                r.add_static()
            pname = pose_names[pi]
            pose_dict = EXTRA_POSES.get(pname) or POSES.get(pname, {})
            if life_on:
                pose_dict = _life_pose(pose_dict, t_acc)
            r.add_humanoid(hum, pose_dict, (0.0, 0.0, 0.0), yaw, rifle_on=False)
            r.flush(r.surface)

            pygame.transform.smoothscale(r.surface, (win_w, view_h),
                                         screen.subsurface((0, 0, win_w, view_h)))
            screen.fill((14, 12, 15), (0, view_h, win_w, hud_h))
            bg_name = BACKDROPS[backdrop_idx][0]
            backend_name = getattr(r, "backend", "software").upper()
            hud = (f"[{backend_name}] V:{styles[si].upper()} | 1/2/3 view | P:{pname} | "
                   f"E:{expr_names[ei]} | B:{bg_name} | Space:spin | F12:snap")
            if toast_t > 0.0:
                hud = toast
            txt = font.render(hud, True, (235, 225, 220))
            screen.blit(txt, (12, view_h + 8))
            pygame.display.flip()
    finally:
        if hasattr(r, "release"):
            r.release()
        pygame.quit()


def main():
    ap = argparse.ArgumentParser(description="Standalone engine3d custom 3D guy viewer")
    ap.add_argument("--shots", action="store_true", help="Render PNG showcase shots headless")
    ap.add_argument("--software", action="store_true", help="Force SoftwareRenderer")
    ap.add_argument("--style", choices=("blocky", "sculpted"), default="blocky",
                    help="Rig style to start in (toggle live with V)")
    ap.add_argument("--preset", choices=tuple(PRESETS.keys()), default="portrait")
    ap.add_argument("--out", default=None, help="Output directory for --shots")
    args = ap.parse_args()
    if args.software:
        os.environ["ACARISTAN_RENDERER"] = "software"
    if args.shots:
        save_shots(outdir=args.out, backend="software" if args.software else None)
    else:
        run_viewer(start_preset=args.preset, start_style=args.style)


if __name__ == "__main__":
    main()
