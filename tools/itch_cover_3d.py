"""itch_cover_3d.py - Render the "Winter Streetlamp" Itch.io cover in the real GL 3D engine.

Uses the game's actual OpenGL 3.3 renderer (`engine3d.gl.GLRenderer`), Biribel's
HD rigged humanoid (`engine3d.rig.Humanoid` + `cutscenes.cast3d.humanoid3d`),
IK weapon hold (`engine3d.hold.hold_weapon`), K-9 / OS-12 weapon geometry,
paired PBR-lite textures (`engine3d.textures.tex`), shadow-mapped volumetric
sodium spotlight, snow glitter pools, GPU sky, GPU bloom, and crisp pixel-edge
Jersey 15 typography (`assets/fonts/Jersey15-Regular.ttf`, antialias=False).

Usage:
    python tools/itch_cover_3d.py
    python tools/itch_cover_3d.py --weapon os12
    python tools/itch_cover_3d.py --out-dir outputs/itch_io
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
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("ACARISTAN_RENDERER", "gl")
os.environ.setdefault("ACA_SHADER_UPGRADE", "1")

import numpy as np
import pygame

from core.outfits import OUTFIT_GUARD, biribel_3d
from cutscenes import m6fx3d as _fx
from cutscenes import m6world3d as _w
from cutscenes.cast3d import humanoid3d
from engine3d.core import Light, Mesh, box, m_apply, prism, quad_xz, rot_x, rot_y, rot_z, v_norm, v_sub
from engine3d.gl import GLRenderer, gl_info
from engine3d.hold import hold_report, hold_weapon, solve_arm_safe
from engine3d.rig import os12_mesh
from engine3d.textures import tex


DEFAULT_OUT = ROOT / "outputs" / "itch_io"
FONT_JERSEY = ROOT / "assets" / "fonts" / "Jersey15-Regular.ttf"

# Palette tuned for "Winter Streetlamp" (Lone Silhouette + Sodium Noir)
FOG_COL = (10, 19, 42)            # deep freezing Eastern-bloc indigo winter fog
SKY_TOP = (3, 7, 20)              # dark uncluttered night indigo for logo space
SKY_BOT = (11, 21, 46)            # cold indigo winter horizon mist
SODIUM_CORE = (255, 244, 196)     # hot sodium-vapor bulb core
SODIUM_WARM = (255, 166, 52)      # primary streetlamp sodium-amber
SODIUM_RIM = (255, 140, 28)       # blazing razor-sharp amber rim light
BEACON_RED = (255, 34, 28)        # faint distant checkpoint beacon
BONE_WHITE = (242, 238, 226)      # bold bone-white title wordmark
BONE_SUB = (212, 208, 196)        # smaller "CALL OF" header


def _os12_cover_mesh():
    """OS-12 shifted so the pistol grip sits directly inside the rig's right hand
    (0, 0, 0) rather than hanging below the hand joint, with slightly lifted worn
    gunmetal albedo so the sodium rim light gleams along the receiver & suppressor."""
    src = os12_mesh(with_mag=True)
    m = Mesh()
    # In os12_mesh(), pistol grip is centered at (0, -0.095, -0.005); shifting by
    # (+0.072 y, +0.005 z) seats the trigger hand cleanly on the upper pistol grip.
    m.verts = [(x, y + 0.072, z + 0.005) for x, y, z in src.verts]
    faces = []
    for idx, col, layer, ds, em in src.faces:
        # Lift near-black gunmetal by a subtle +12 so specular + sodium rim reads
        # crisply on the ribbed dust cover, sight block, and suppressor can.
        c2 = tuple(min(255, int(c) + 12) for c in col) if isinstance(col, tuple) else col
        faces.append((idx, c2, layer, ds, em))
    m.faces = faces
    return m


def _build_biribel(weapon: str = "os12"):
    """Biribel in HD dark winter coat with raised collar + KRAP blue patch."""
    kw = dict(biribel_3d(OUTFIT_GUARD))
    # Dark slate-charcoal winter coat & slightly lifted hair base so the
    # sodium backlight carves a razor-sharp amber rim down his blocky head,
    # upturned collar, shoulder, and coat edge while the shadow side stays noir.
    coat = (38, 43, 54)
    kw.update(
        detail="hd",
        hair=(36, 40, 44),
        jacket=coat,
        long_coat=coat,
        coat_len=0.45,
        vest=(48, 54, 66),
        pants=(32, 37, 48),
        lapel=(24, 28, 36),
        shirt=(54, 58, 68),
        glove=(24, 26, 32),
        boots=(18, 20, 26),
        accent=(72, 126, 214),    # kept KRAP blue chest patch
        armband=(176, 40, 36),    # Guard decree red armband
        pouches=True,
        stubble=True,
    )
    h = humanoid3d("biribel", **kw)
    if weapon == "os12":
        h._rifle = _os12_cover_mesh()
        h._weapon = "os12"
        h._muzzle_z = 0.645
        h._gl_spec_key = repr(sorted(h.spec.items())) + "|cover_os12_v4"
    else:
        from missions.m6.yard3d import K9_GRIP, _k9_asset
        h._rifle = _w._k9_rig_mesh(with_mag=True)
        h._weapon = "k9"
        _, k9_muzzle = _k9_asset()
        h._muzzle_z = float(k9_muzzle[2]) - K9_GRIP[2]
        h._gl_spec_key = repr(sorted(h.spec.items())) + "|cover_k9_v4"
    h.set_expression("stern", mouth_open=0.0)
    return h


def _build_biribel_pose(hum, pos, yaw, weapon: str):
    """Tense, human low-ready 3/4 stance with anatomically grounded weapon hold."""
    base = dict(
        spine=6.0,
        spine_r=-1.5,
        twist=10.0,
        head_p=3.0,
        head_y=-18.0,
        lhip_p=7.0,
        lhip_r=3.5,
        lkn=9.0,
        rhip_p=-7.0,
        rhip_r=4.0,
        rkn=6.0,
        lank=0.0,
        rank=0.0,
    )
    if weapon == "os12":
        # Natural patrol low-ready for the grip-centered OS-12:
        # 1) Solve right arm + gun frame with muzzle tilted gently ~11 deg down
        #    (so the suppressor silhouettes cleanly against the misty horizon
        #    band rather than burying into the dark road).
        # 2) Re-solve the left support hand directly onto the shifted polymer
        #    handguard in world space so both hands sit naturally on the rifle
        #    with relaxed, tucked elbows (zero chicken-wing, zero receiver grab).
        from engine3d.core import m_mul
        # World aim target slightly down-ahead along Biribel's facing (+12° below level)
        fwd_rad = math.radians(yaw + 6.0)
        aim_pt = (
            pos[0] + math.sin(fwd_rad) * 12.0,
            pos[1] + 0.92,
            pos[2] + math.cos(fwd_rad) * 12.0,
        )
        # Anchor right hand slightly lower & forward of the right chest so the
        # skeleton stock (z=-0.357, y=+0.052) tucks squarely into the shoulder pocket.
        pose = dict(base)
        pose.update(
            rsh_p=24.0, rsh_r=10.0, rsh_y=-12.0, rel=68.0,
            rifle_p=11.0, rifle_y=-12.0,
        )
        # Solve right hand to an exact ergonomic chest-side grip position
        _pl, j0, _rt = hum.pose_world(pose, pos, yaw, rifle_on=True)
        chest = j0["chest"]
        t_rad = math.radians(yaw + base["twist"])
        fx, fz = math.sin(t_rad), math.cos(t_rad)
        rx, rz = math.cos(t_rad), -math.sin(t_rad)
        grip_world = (
            chest[0] + rx * 0.14 + fx * 0.28,
            chest[1] - 0.14,
            chest[2] + rz * 0.14 + fz * 0.28,
        )
        pose = solve_arm_safe(hum, pose, pos, yaw, "r", grip_world,
                              poles=((0.55, -1.0, -0.35), (0.8, -1.0, -0.1)))
        # Orient the OS-12 barrel toward aim_pt (clean low-ready ~11 deg down)
        pose["rifle_p"] = 10.5
        pose["rifle_y"] = -14.0
        # Now query exact world transform of the shifted OS-12 lower handguard
        # and solve the left support hand cleanly UNDERNEATH the forend with the
        # left elbow tucked down naturally!
        _pl2, j1, _rt2 = hum.pose_world(pose, pos, yaw, rifle_on=True)
        rhand = j1["rhand"]
        rmat = j1["rifle_m"]
        fore_local = (0.0, 0.014, 0.275)
        foff = m_apply(rmat, fore_local)
        fore_world = (rhand[0] + foff[0], rhand[1] + foff[1], rhand[2] + foff[2])
        pose = solve_arm_safe(hum, pose, pos, yaw, "l", fore_world,
                              poles=((0.15, -1.0, -0.35), (0.35, -1.0, -0.15)))
        pose["head_y"] = -18.0
        pose["head_p"] = 2.5
        return pose

    pose = hold_weapon(hum, base, pos, yaw, weapon=weapon, mode="ready")
    pose["head_y"] = -18.0
    pose["head_p"] = 3.0
    return pose


def _beam(a, b, hw: float, col):
    """Square-section bar from a to b."""
    d = v_sub(b, a)
    ln = math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])
    if ln < 1e-5:
        return Mesh()
    f = (d[0] / ln, d[1] / ln, d[2] / ln)
    up = (0.0, 1.0, 0.0) if abs(f[1]) < 0.92 else (1.0, 0.0, 0.0)
    rx = up[1] * f[2] - up[2] * f[1]
    ry = up[2] * f[0] - up[0] * f[2]
    rz = up[0] * f[1] - up[1] * f[0]
    rl = math.sqrt(rx * rx + ry * ry + rz * rz) or 1.0
    u = (rx / rl, ry / rl, rz / rl)
    v = (f[1] * u[2] - f[2] * u[1], f[2] * u[0] - f[0] * u[2], f[0] * u[1] - f[1] * u[0])
    pts = []
    for p in (a, b):
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            pts.append((p[0] + u[0] * sx * hw + v[0] * sy * hw,
                        p[1] + u[1] * sx * hw + v[1] * sy * hw,
                        p[2] + u[2] * sx * hw + v[2] * sy * hw))
    bm = Mesh()
    bm.verts = pts
    for q in ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
        bm.faces.append((q, col, 2, True, False))
    return bm


def _build_streetlamp(pole_x: float, pole_z: float, head_y: float = 2.74,
                      arm_dx: float = 0.92, arm_dz: float = -0.40):
    """Soviet/Eastern-bloc concrete streetlamp with curved gooseneck & cobra head."""
    m = Mesh()
    conc_lo = tex("concrete", like=(46, 52, 64))
    conc_hi = tex("concrete", like=(56, 62, 74))
    iron = (24, 28, 36)
    iron_hi = (40, 46, 56)
    hood = (32, 36, 46)
    snow_cap = tex("snow", like=(176, 188, 212))

    # Concrete plinth base + iron flange + snow drift
    m.add(box(0.42, 0.32, 0.42, conc_lo, center=(pole_x, 0.16, pole_z)))
    m.add(box(0.30, 0.12, 0.30, iron, center=(pole_x, 0.38, pole_z)))
    m.add(box(0.58, 0.08, 0.56, snow_cap, center=(pole_x + 0.04, 0.04, pole_z - 0.03)))

    # Tapered octagonal concrete mast
    tiers = (
        (0.42, 1.25, 0.118, conc_lo),
        (1.25, 2.08, 0.098, conc_hi),
        (2.08, head_y - 0.14, 0.082, conc_hi),
    )
    for y0, y1, rad, col in tiers:
        prof = [(math.cos(math.pi * 2 * i / 8) * rad, math.sin(math.pi * 2 * i / 8) * rad)
                for i in range(8)]
        seg_m = prism(prof, y1 - y0, col, z0=0.0)
        m.add(seg_m, m=rot_x(-90), t=(pole_x, y0, pole_z))

    # Junction box & clamping bands
    m.add(box(0.22, 0.06, 0.22, iron, center=(pole_x, 1.25, pole_z)))
    m.add(box(0.18, 0.32, 0.12, iron_hi, center=(pole_x + 0.11, 1.08, pole_z - 0.04)))
    m.add(box(0.18, 0.05, 0.18, iron, center=(pole_x, head_y - 0.18, pole_z)))

    # Curved steel gooseneck arm
    top_y = head_y - 0.14
    arm_pts = [
        (pole_x, top_y, pole_z),
        (pole_x + arm_dx * 0.24, top_y + 0.19, pole_z + arm_dz * 0.24),
        (pole_x + arm_dx * 0.58, top_y + 0.25, pole_z + arm_dz * 0.58),
        (pole_x + arm_dx * 0.88, head_y + 0.07, pole_z + arm_dz * 0.88),
        (pole_x + arm_dx, head_y + 0.02, pole_z + arm_dz),
    ]
    for a, b in zip(arm_pts[:-1], arm_pts[1:]):
        m.add(_beam(a, b, 0.030, iron_hi))

    # Support strut
    m.add(_beam(
        (pole_x, top_y - 0.26, pole_z),
        (pole_x + arm_dx * 0.50, top_y + 0.22, pole_z + arm_dz * 0.50),
        0.016, iron,
    ))

    # Industrial cobra luminaire head + snow cap + glowing sodium vapor bowl
    hx = pole_x + arm_dx
    hy = head_y + 0.01
    hz = pole_z + arm_dz
    yaw_arm = math.degrees(math.atan2(arm_dx, arm_dz))
    head_m = Mesh()
    head_m.add(box(0.26, 0.10, 0.52, hood, center=(0.0, 0.045, 0.05)))
    head_m.add(box(0.22, 0.05, 0.42, snow_cap, center=(0.0, 0.11, 0.05)))
    head_m.add(box(0.21, 0.070, 0.36, SODIUM_CORE, center=(0.0, -0.026, 0.06), emissive=True))
    head_m.add(box(0.24, 0.028, 0.42, iron, center=(0.0, -0.002, 0.06)))
    m.add(head_m, m=rot_y(yaw_arm), t=(hx, hy, hz))

    bulb_pos = (hx, hy - 0.06, hz)
    return m, bulb_pos


def _build_environment(pole_x: float, pole_z: float):
    """Snow-dusted border strip road, clean winter drifts, receding fence posts,
    and a distant checkpoint + boxcar silhouette with a faint red horizon beacon."""
    m = Mesh()

    # Crisp winter snow albedos: freezing indigo under moonlight, vivid glowing
    # warm orange-amber inside the streetlamp pool!
    snow_base = tex("snow", like=(132, 148, 180))
    snow_bank = tex("snow", like=(144, 158, 190))
    road_trod = tex("snow_trod", like=(112, 124, 152))
    rut_dark = tex("snow_trod", like=(78, 88, 112))
    conc_post = tex("concrete", like=(58, 66, 82))
    fence_iron = (26, 32, 46)

    # Seamless continuous snow plain
    m.add(quad_xz(-30.0, -10.0, 36.0, 62.0, 0.0, snow_base, seg=28))

    # Border strip road running cleanly into the fog toward the right-horizon checkpoint.
    # Shifted slightly right so Biribel stands on clean snow-dusted road shoulder
    # with zero harsh dark rut seam under his boots.
    n_seg = 24
    z_min, z_max = -7.0, 48.0
    dz = (z_max - z_min) / n_seg
    for i in range(n_seg):
        za = z_min + i * dz
        zb = za + dz
        xa = 1.10 + 0.13 * za
        xb = 1.10 + 0.13 * zb
        hw = 2.45
        m.face([(xa - hw, 0.012, za), (xb - hw, 0.012, zb),
                (xb + hw, 0.012, zb), (xa + hw, 0.012, za)], road_trod, 1)
        # Subtle compacted snow tire ruts
        for rut in (-0.76, 0.80):
            rw = 0.24
            m.face([(xa + rut - rw, 0.020, za), (xb + rut - rw, 0.020, zb),
                    (xb + rut + rw, 0.020, zb), (xa + rut + rw, 0.020, za)], rut_dark, 1)
        # Soft snowbanks flanking both shoulders of the road
        for side in (-1.0, 1.0):
            s0 = hw * side
            s1 = (hw + 1.65) * side
            h_bank = 0.16 + 0.04 * math.sin(i * 0.9 + side)
            if side < 0:
                m.face([(xa + s1, 0.006, za), (xb + s1, 0.006, zb),
                        (xb + s0, h_bank, zb), (xa + s0, h_bank, za)], snow_bank, 0)
                m.face([(xa + s0, h_bank, za), (xb + s0, h_bank, zb),
                        (xb + s0 * 0.88, 0.012, zb), (xa + s0 * 0.88, 0.012, za)], snow_bank, 0)
            else:
                m.face([(xa + s0 * 0.88, 0.012, za), (xb + s0 * 0.88, 0.012, zb),
                        (xb + s0, h_bank, zb), (xa + s0, h_bank, za)], snow_bank, 0)
                m.face([(xa + s0, h_bank, za), (xb + s0, h_bank, zb),
                        (xb + s1, 0.006, zb), (xa + s1, 0.006, za)], snow_base, 0)

    # Receding concrete border-strip fence posts along the left shoulder
    for k in range(1, 10):
        fz = 8.4 + k * 3.8
        fx = (1.10 + 0.13 * fz) - 3.05
        if math.hypot(fx - pole_x, fz - pole_z) < 2.0:
            continue
        m.add(box(0.10, 1.42, 0.10, conc_post, center=(fx, 0.71, fz)))
        m.add(box(0.05, 0.28, 0.05, fence_iron), m=rot_z(26), t=(fx + 0.07, 1.50, fz))

    # ── Distant Border Checkpoint + Boxcar Yard Silhouette (z = 38..46 m) ──
    cp_z = 38.0
    cp_x = 1.10 + 0.13 * cp_z  # ~6.04 m
    hut_x = cp_x + 2.6
    m.add(box(2.8, 2.25, 2.5, tex("concrete", like=(32, 40, 56)), center=(hut_x, 1.12, cp_z)))
    m.add(box(3.1, 0.16, 2.8, (20, 26, 40), center=(hut_x, 2.30, cp_z)))
    m.add(box(3.0, 0.08, 2.7, snow_bank, center=(hut_x, 2.40, cp_z)))
    # Very subtle dim warm window in the booth (stays subordinate to the red beacon)
    m.add(box(0.62, 0.26, 0.05, (90, 56, 28), center=(hut_x - 0.35, 1.40, cp_z - 1.28), emissive=True))

    # Striped checkpoint boom gate
    m.add(box(0.24, 1.25, 0.24, (38, 44, 58), center=(cp_x - 2.3, 0.62, cp_z - 0.4)))
    m.add(box(0.24, 1.15, 0.24, (38, 44, 58), center=(cp_x + 1.5, 0.58, cp_z - 0.4)))
    for s in range(6):
        bx = (cp_x - 2.1) + s * 0.62
        bcol = (116, 30, 30) if s % 2 == 0 else (146, 152, 166)
        m.add(box(0.58, 0.11, 0.08, bcol, center=(bx, 0.98, cp_z - 0.4)))

    # Faint distant red checkpoint beacon low on the right horizon
    bcn_x = hut_x - 1.15
    bcn_y = 2.62
    bcn_z = cp_z - 1.20
    m.add(box(0.07, 0.32, 0.07, fence_iron, center=(bcn_x, bcn_y - 0.16, bcn_z)))
    m.add(box(0.15, 0.16, 0.15, BEACON_RED, center=(bcn_x, bcn_y, bcn_z), emissive=True))
    beacon_pos = (bcn_x, bcn_y, bcn_z)

    # Low ghostly boxcar silhouettes on the siding right of the checkpoint
    for bx, bz, bw, bh, bd in (
        (cp_x + 7.4, cp_z + 3.0, 3.0, 2.95, 10.5),
        (cp_x + 11.4, cp_z + 1.2, 3.0, 2.85, 9.5),
    ):
        m.add(box(bw, bh, bd, tex("boxcar", like=(22, 28, 44)), center=(bx, bh * 0.5 + 0.35, bz)),
              m=rot_y(-7))

    # Distant dark valley ridge low on the far horizon
    ridge = prism([(-36.0, 0.0), (-16.0, 1.9), (-3.0, 1.2), (12.0, 2.2),
                   (28.0, 2.6), (44.0, 0.0)], 8.0, (11, 17, 34), z0=47.0)
    m.add(ridge)

    return m, beacon_pos


def _build_snow_streaks(bulb_pos, biribel_pos, cam_pos, seed: int = 29):
    """Sparse wind-blown 3D snow streaks catching the sodium lamp cone."""
    rng = random.Random(seed)
    segs = []
    bx, by, bz = bulb_pos
    px, _py, pz = biribel_pos

    # 1) Delicate wind-blown streaks catching the warm sodium cone
    for i in range(74):
        frac = rng.uniform(0.05, 0.90)
        y = by - 0.12 - frac * (by - 0.30)
        spread = 0.25 + frac * 1.95
        axis_x = bx + 0.55 * frac
        axis_z = bz - 1.15 * frac
        x = axis_x + rng.uniform(-spread, spread)
        z = axis_z + rng.uniform(-spread * 0.85, spread * 0.85)
        if math.hypot(x - cam_pos[0], z - cam_pos[2]) < 2.1:
            continue
        # Keep streaks off Biribel's face/eyes in front of him, but allow crisp
        # backlit streaks catching the lamp cone around & behind his silhouette
        if z < pz + 0.05 and abs(x - px) < 0.45 and 1.15 < y < 1.80:
            continue
        r_cone = math.hypot(x - axis_x, z - axis_z) / max(0.32, 0.42 + frac * 1.65)
        k = max(0.0, 1.0 - r_cone * 0.82)
        if k < 0.10:
            continue
        ln = rng.uniform(0.085, 0.185)
        p0 = (x, y, z)
        p1 = (x + ln * 1.24, y - ln * 0.52, z - ln * 0.12)
        r_c = int(218 + 37 * k)
        g_c = int(156 + 76 * k)
        b_c = int(76 + 74 * k)
        a_c = int(95 + 145 * k)
        w = 2 if (k > 0.52 and i % 3 == 0) else 1
        segs.append((p0, p1, (r_c, g_c, b_c, a_c), w))

    # 2) Sparse icy flakes drifting across the cold indigo winter fog (below logo zone)
    for _ in range(30):
        x = rng.uniform(-3.4, 5.2)
        y = rng.uniform(0.22, 2.20)
        z = rng.uniform(-2.6, 13.0)
        if math.hypot(x - cam_pos[0], z - cam_pos[2]) < 2.4:
            continue
        if z < pz + 0.15 and abs(x - px) < 0.65 and 0.50 < y < 1.85:
            continue
        ln = rng.uniform(0.055, 0.125)
        p0 = (x, y, z)
        p1 = (x + ln * 1.18, y - ln * 0.50, z - ln * 0.10)
        dl = math.hypot(x - bx, z - bz)
        if dl < 2.5 and y < by:
            col = (232, 182, 114, 110)
        else:
            col = (128, 158, 212, 74)
        segs.append((p0, p1, col, 1))

    return segs


def _make_cover_lut():
    """Noir winter LUT: deep cold indigo shadows, warm saturated sodium highlights."""
    lut = np.empty((3, 256), dtype=np.uint8)
    x = np.linspace(0.0, 1.0, 256, dtype=np.float32)
    c = np.clip((x - 0.012) / 0.988, 0.0, 1.0)
    s = c * c * (3.0 - 2.0 * c)
    base = 0.70 * c + 0.30 * s
    r = np.clip(base * 0.995 - 0.018 * (1.0 - base) ** 2 + 0.032 * base ** 2, 0.0, 1.0)
    g = np.clip(base * 0.990 - 0.006 * (1.0 - base) ** 2 + 0.008 * base ** 2, 0.0, 1.0)
    b = np.clip(base * 1.012 + 0.034 * (1.0 - base) ** 2 - 0.024 * base ** 2, 0.0, 1.0)
    lut[0] = np.clip(np.rint(r * 255.0), 0, 255).astype(np.uint8)
    lut[1] = np.clip(np.rint(g * 255.0), 0, 255).astype(np.uint8)
    lut[2] = np.clip(np.rint(b * 255.0), 0, 255).astype(np.uint8)
    return lut


def _render_crisp_tracked(font_obj, text: str, color, tracking: int = 0) -> pygame.Surface:
    """Render hard-edged (antialias=False) text with exact integer letter-spacing."""
    glyphs = [font_obj.render(ch, False, color).convert_alpha() for ch in text]
    w = sum(g.get_width() for g in glyphs) + tracking * max(0, len(glyphs) - 1)
    h = max((g.get_height() for g in glyphs), default=1)
    out = pygame.Surface((max(1, w), max(1, h)), pygame.SRCALPHA)
    x = 0
    for g in glyphs:
        out.blit(g, (x, 0))
        x += g.get_width() + tracking
    return out


def _draw_logo(surface: pygame.Surface):
    """Stamp CALL OF / ACARISTAN in Jersey 15 (hard pixel edges, zero blur)
    cleanly across the uncluttered top 30% dark indigo night fog."""
    w, h = surface.get_size()
    k = w / 630.0

    sz_top = max(16, int(round(36 * k)))
    sz_main = max(32, int(round(102 * k)))
    f_top = pygame.font.Font(str(FONT_JERSEY), sz_top)
    f_main = pygame.font.Font(str(FONT_JERSEY), sz_main)

    sh_top = max(1, int(round(2 * k)))
    sh_main = max(2, int(round(4 * k)))
    trk_top = max(2, int(round(6 * k)))
    trk_main = max(1, int(round(3 * k)))

    s_top_sh = _render_crisp_tracked(f_top, "CALL OF", (2, 5, 14), tracking=trk_top)
    s_top = _render_crisp_tracked(f_top, "CALL OF", BONE_SUB, tracking=trk_top)

    s_main_sh = _render_crisp_tracked(f_main, "ACARISTAN", (2, 5, 14), tracking=trk_main)
    s_main = _render_crisp_tracked(f_main, "ACARISTAN", BONE_WHITE, tracking=trk_main)

    y_top = int(round(h * 0.032))
    x_top = (w - s_top.get_width()) // 2
    surface.blit(s_top_sh, (x_top + sh_top, y_top + sh_top))
    surface.blit(s_top, (x_top, y_top))

    y_main = y_top + int(round(sz_top * 0.80))
    x_main = (w - s_main.get_width()) // 2
    surface.blit(s_main_sh, (x_main + sh_main, y_main + sh_main))
    surface.blit(s_main, (x_main, y_main))


def render_cover(width: int = 1260, height: int = 1000, weapon: str = "os12",
                 with_logo: bool = True, verbose: bool = True) -> pygame.Surface:
    """Render the complete Winter Streetlamp cover via the game's GLRenderer."""
    pygame.init()
    pygame.font.init()

    r = GLRenderer(width, height, fog=FOG_COL, fog_start=4.8, fog_end=26.5)
    r.hdr = True
    r.light_cap = 16
    r.light_albedo = True
    r.light_gain = 2.15
    r.glitter = 1.20
    r.post_quality_cap = 3
    r.bloom_cap = 3
    r.ssao_taps_cap = 12
    r.vol_cap = 16
    r.aa_cap = 1

    # Cold freezing indigo ambient/moonlight fill: shadow side stays icy indigo
    # while local sodium lights carve blazing amber rim & warm orange snow pool.
    r.light = Light(
        direction=(0.50, 0.70, -0.50),
        ambient=0.14,
        diffuse=0.12,
        sky=0.07,
        tint=(0.40, 0.60, 1.06),
    )

    # Scene anchors:
    # - Biribel in the left third (~30% x), boots planted in the orange snow pool
    # - Tall streetlamp behind-left (~16% pole, ~20% bulb at ~33.5% y, leaving a
    #   clean dark indigo gap beneath the ACARISTAN wordmark!)
    biribel_pos = (-0.34, 0.0, 0.35)
    biribel_yaw = 114.0          # 3/4 view turned right-forward toward distant checkpoint
    pole_x, pole_z = -2.42, 4.65
    head_y = 2.74
    arm_dx, arm_dz = 0.92, -0.40

    env_mesh, beacon_pos = _build_environment(pole_x, pole_z)
    lamp_mesh, bulb_pos = _build_streetlamp(pole_x, pole_z, head_y=head_y,
                                            arm_dx=arm_dx, arm_dz=arm_dz)
    r.bake(env_mesh, tag="cover_env")
    r.bake(lamp_mesh, tag="cover_lamp")

    hum = _build_biribel(weapon=weapon)
    pose = _build_biribel_pose(hum, biribel_pos, biribel_yaw, weapon=weapon)
    if verbose:
        rep = hold_report(hum, pose, biribel_pos, biribel_yaw, weapon=weapon)
        print(f"Hold check ({weapon}): {rep}")

    # Medium-wide, slightly low angle, narrow cinematic lens (FOV 38 deg)
    eye = (0.30, 0.96, -5.90)
    tgt = (0.60, 1.48, 0.35)
    fov = 38.0
    r.set_camera(eye, tgt, fov=fov, roll=0.0)

    r.begin()
    r.fog_exp = True
    r.macro_weather = 1.0
    r.snow_accum = 0.65
    r.volumetrics = 0.56         # smooth, unmistakable volumetric sodium cone in fog
    r.height_fog = (0.048, 0.0, 1.9, (11, 21, 46))
    r.ground_bounce = (0.28, 0.15, 0.06)
    r.char_pop = 0.08
    r.fog_scatter = None

    # Pure cold indigo night sky (uncluttered dark fog across top 35%)
    _fx.night_sky(
        r, r.surface, 12000,
        top=SKY_TOP, bot=SKY_BOT,
        stars=14, moon=False, clouds=2,
        sodium=None, mist=(10, 18, 42),
        seed=71, star_cut=0.62, gpu=True,
    )

    # Local lights:
    # 0) Shadow-casting sodium streetlamp spot -> real cast shadow + volumetric cone
    spot_target = (-0.42, 0.10, 0.85)
    spot_dir = v_norm(v_sub(spot_target, bulb_pos))

    # 1) Blazing razor-sharp sodium rim light grazing the left edge of his blocky
    #    head, curly hair crown, upturned coat collar, shoulder, and sleeve!
    rim_pos = (-1.65, 2.38, 0.90)
    rim_target = (-0.28, 1.38, 0.34)
    rim_dir = v_norm(v_sub(rim_target, rim_pos))

    # 2) Subtle sodium rim kicker grazing the upper receiver, sight block, and
    #    top of the suppressor can without turning the dark steel golden!
    gun_rim_pos = (0.14, 1.72, 0.14)
    gun_rim_target = (0.36, 1.02, 0.02)
    gun_rim_dir = v_norm(v_sub(gun_rim_target, gun_rim_pos))

    # 3) Warm orange snow-pool bounce lighting his boots & coat hem from below
    snow_bounce_pos = (-0.52, 0.18, 0.82)

    r.set_lights([
        {
            "pos": (bulb_pos[0], bulb_pos[1] - 0.04, bulb_pos[2]),
            "color": (255, 154, 42),
            "intensity": 4.8,
            "range": 12.8,
            "kind": "spot",
            "dir": spot_dir,
            "cone": math.cos(math.radians(29.0)),
            "shadow": True,
        },
        {
            "pos": rim_pos,
            "color": SODIUM_RIM,
            "intensity": 7.6,
            "range": 4.5,
            "kind": "spot",
            "dir": rim_dir,
            "cone": math.cos(math.radians(31.0)),
            "shadow": False,
        },
        {
            "pos": gun_rim_pos,
            "color": (255, 174, 62),
            "intensity": 3.4,
            "range": 1.85,
            "kind": "spot",
            "dir": gun_rim_dir,
            "cone": math.cos(math.radians(34.0)),
            "shadow": False,
        },
        {
            "pos": snow_bounce_pos,
            "color": (255, 132, 30),
            "intensity": 0.65,
            "range": 2.9,
            "kind": "point",
        },
    ])

    # Rich warm orange-amber snow pool spilling beneath the streetlamp & around
    # Biribel's boots, dropping cleanly into cold blue-indigo snow across the road
    r.set_pools([
        {
            "pos": (-1.15, 2.85, 2.05),
            "range": 6.6,
            "color": (255, 118, 18),
            "hot": (255, 204, 88),
            "intensity": 2.55,
        },
        {
            "pos": (biribel_pos[0] - 0.25, 2.2, biribel_pos[2] + 0.45),
            "range": 3.4,
            "color": (255, 112, 16),
            "hot": (255, 186, 68),
            "intensity": 1.35,
        },
    ])

    r.add_static()
    joints = r.add_humanoid(hum, pose, biribel_pos, biribel_yaw, rifle_on=True, shadow=False)
    r.add_blob_shadow((biribel_pos[0] + 0.24, 0.015, biribel_pos[2] - 0.22), 0.52, 0.38, 0.62)

    # Crisp GPU sodium lamp halo + silky subtle GPU light shaft below the hood
    lamp_halo = _fx.glow(
        SODIUM_WARM, 1.45, t=12000, flicker=0.0, seed=1,
        core=SODIUM_CORE, intensity=0.92, max_px=int(78 * (width / 630.0)),
    )
    lamp_halo.light_soft = True
    r.add_sprite((bulb_pos[0], bulb_pos[1] - 0.04, bulb_pos[2]), lamp_halo, layer=_fx.FX_LAYER)

    shaft = _fx.light_shaft(
        SODIUM_WARM, height_m=2.75, top_m=0.35, bot_m=1.65,
        t=12000, seed=1, intensity=0.14, tilt=0.0,
    )
    shaft.light_soft = True
    r.add_sprite((bulb_pos[0], bulb_pos[1] - 0.06, bulb_pos[2]), shaft, layer=_fx.FX_LAYER)

    # Faint pinpoint distant red checkpoint beacon low on the right horizon
    bcn_halo = _fx.glow(
        BEACON_RED, 0.66, t=12000, flicker=0.0, seed=7,
        core=(255, 124, 112), intensity=0.72, max_px=int(23 * (width / 630.0)),
    )
    bcn_halo.light_soft = True
    r.add_sprite(beacon_pos, bcn_halo, layer=_fx.FX_LAYER)

    # Sparse wind-blown snow streaks catching the sodium lamp cone
    snow_segs = _build_snow_streaks(bulb_pos, biribel_pos, eye, seed=29)
    r.add_lines3d(snow_segs, layer=4, depth_test=True)

    gpu_items, cpu_items = r._sprites.partition(r._items)
    if verbose:
        print(f"GL queue: gpu_items={len(gpu_items)}, cpu_items={len(cpu_items)}")
        for label, pt in (
            ("Biribel feet", biribel_pos),
            ("Biribel head", joints.get("head")),
            ("Lamp bulb", bulb_pos),
            ("Red beacon", beacon_pos),
        ):
            q = r.project(pt) if pt else None
            if q:
                print(f"  {label:14s}: px=({q[0]:6.1f}, {q[1]:6.1f})  pct=({100*q[0]/width:4.1f}%, {100*q[1]/height:4.1f}%)  z={q[2]:.2f}m")

    out = pygame.Surface((width, height))
    r.flush_to(
        out,
        post={
            "bloom": 0.44,
            "bloom_knee": 0.78,
            "lut": _make_cover_lut(),
            "vignette": 0.34,
            "vig_mode": 2,
            "grain": 0.08,
            "grain_seed": 42,
            "dither_step": 0,
        },
    )
    r.release()

    if with_logo:
        _draw_logo(out)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Render Itch.io Winter Streetlamp cover in GL 3D")
    ap.add_argument("--weapon", choices=("k9", "os12"), default="os12")
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT))
    args = ap.parse_args(argv)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    info = gl_info()
    print("GL info:", info)
    if not info.get("available"):
        raise RuntimeError(f"GL 3.3 required for cover render: {info}")

    clean_hi = render_cover(1260, 1000, weapon=args.weapon, with_logo=False, verbose=True)
    p_clean = out_dir / "cover_clean_1260x1000.png"
    pygame.image.save(clean_hi, str(p_clean))

    hi = clean_hi.copy()
    _draw_logo(hi)
    p_hi = out_dir / "cover_1260x1000.png"
    pygame.image.save(hi, str(p_hi))

    lo = pygame.transform.smoothscale(clean_hi, (630, 500))
    _draw_logo(lo)
    p_lo = out_dir / "cover_630x500.png"
    pygame.image.save(lo, str(p_lo))

    thumb = pygame.transform.smoothscale(hi, (160, 127))
    p_thumb = out_dir / "cover_thumb_160w.png"
    pygame.image.save(thumb, str(p_thumb))

    print("Wrote:")
    for p in (p_lo, p_hi, p_clean, p_thumb):
        print(f"  {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
