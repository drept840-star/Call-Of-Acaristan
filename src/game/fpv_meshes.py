"""Multi-part articulated first-person weapon meshes, hands, sights and casings.

Shared by Multiplayer (``ui.arena_view3d`` / ``ui.arena_fp3d``) and Story Mode
3D OTS scenes (M6 Yard, M7 Raid, M8 Revenge Trap, M8 Duty Mansion).

Every weapon is cached as independently transformable chunks in gun space
(``+x`` right, ``+y`` up, ``+z`` muzzle, origin on the right pistol grip):
  * ``body``   — static receiver/barrel/sight additions
  * ``rhand``  — articulated right firing glove + wrist strap + sleeve
  * ``lhand``  — articulated left support glove + wrist strap + sleeve
  * ``part``   — weapon-specific moving part (pistol slide, K-9 / OS-12 mag,
                 or Fallow 12 sliding wooden pump)
  * ``extra``  — secondary animated prop (pistol stick mag, 12ga shell)

GL vertex rows are packed once per ``(id(renderer), id(mesh))`` so runtime
drawing is purely vectorized matrix transforms with zero hot-loop repacking.
"""
from collections import OrderedDict
import json
import math
import os
import traceback

import pygame

from core import appearance
from core.config import resource_path
from core.outfits import GUARD_KIT
from engine3d import Mesh, box
from engine3d.core import m_apply, m_mul, rot_x, rot_y, rot_z

# Shifted K-9 grip offset (matches ui.mp3d.K9_GRIP / missions.m6.yard3d.K9_GRIP)
K9_GRIP = (0.0, -0.077, -0.113)
OS12_MAG_REST = (0.0, -0.075, 0.135)
SG_PUMP_REST_Z = 0.320

VM_TINT = ((132, 146, 168), 0.18)
VM_TINT_SKIN = ((232, 236, 244), 0.04)


def tint_for(finish=None):
    """Keep standard story guns at VM_TINT while preserving saturated weapon skins."""
    from ui import weapon_skins3d as _skins3d
    return VM_TINT_SKIN if _skins3d.is_custom_finish(finish) else VM_TINT

# Per-weapon canonical viewmodel dimensions in local gun space.
WEAPONS = {
    "pistol": dict(
        sight=(0.0, 0.072, 0.020),
        muzzle=(0.0, 0.046, 0.195),
        port=(0.018, 0.056, 0.068),
        hip=(0.40, 0.145, 0.168),
        ads_fwd=0.30,
        scale=1.08,
        rhand=(0.0, 0.0, 0.0),
        lhand=(-0.016, -0.044, -0.004),
        reticle=False,
        casing="brass_9",
    ),
    "suppressed_pistol": dict(
        sight=(0.0, 0.070, 0.020),
        muzzle=(0.0, 0.046, 0.305),
        port=(0.018, 0.056, 0.068),
        hip=(0.40, 0.145, 0.168),
        ads_fwd=0.30,
        scale=1.04,
        rhand=(0.0, 0.0, 0.0),
        lhand=(-0.016, -0.044, -0.004),
        reticle=False,
        casing="brass_9",
        suppressed=True,
    ),
    "k9_smg": dict(
        sight=(0.0, 0.268, 0.103),
        muzzle=(0.0, 0.163, 0.535),
        port=(0.036, 0.170, 0.162),
        hip=(0.39, 0.165, 0.295),
        ads_fwd=0.33,
        scale=0.96,
        rhand=(0.0, 0.0, 0.0),
        lhand=(-0.022, 0.061, 0.351),
        mag_rest=(0.0, -0.060, 0.240),
        reticle=True,
        glass_m=0.052,
        casing="brass_9",
    ),
    "os12": dict(
        sight=(0.0, 0.0755, 0.198),
        muzzle=(0.0, 0.005, 0.640),
        port=(0.028, 0.030, 0.110),
        hip=(0.37, 0.165, 0.160),
        ads_fwd=0.29,
        scale=0.94,
        rhand=(0.0, 0.0, 0.0),
        lhand=(-0.032, -0.022, 0.285),
        mag_rest=OS12_MAG_REST,
        reticle=False,
        casing="brass_556",
    ),
    "shotgun": dict(
        sight=(0.0, 0.114, 0.100),
        muzzle=(0.0, 0.090, 0.702),
        port=(0.028, 0.088, 0.140),
        hip=(0.38, 0.178, 0.208),
        ads_fwd=0.30,
        scale=0.92,
        rhand=(0.0, 0.0, 0.0),
        lhand=(-0.020, 0.028, SG_PUMP_REST_Z),
        pump_rest_z=SG_PUMP_REST_Z,
        reticle=False,
        casing="shell_12",
    ),
    "kg74u": dict(
        sight=(0.0, 0.1125, -0.0155),
        muzzle=(0.0, 0.0680, 0.4410),
        port=(0.024, 0.076, 0.125),
        hip=(0.40, 0.175, 0.225),
        ads_fwd=0.35,
        scale=0.94,
        rhand=(0.0, 0.0, 0.0),
        lhand=(-0.028, 0.044, 0.271),
        reticle=False,
        casing="brass_556",
    ),
    "akm": dict(
        sight=(0.0, 0.092, 0.185),
        muzzle=(0.0, 0.032, 0.720),
        port=(0.030, 0.044, 0.125),
        hip=(0.38, 0.170, 0.186),
        ads_fwd=0.29,
        scale=0.90,
        rhand=(0.0, 0.0, 0.0),
        lhand=(-0.028, -0.016, 0.300),
        reticle=False,
        casing="brass_556",
    ),
    "sniper": dict(
        sight=(0.0, 0.132, 0.120),
        muzzle=(0.0, 0.045, 0.960),
        port=(0.032, 0.056, 0.100),
        hip=(0.40, 0.176, 0.215),
        ads_fwd=0.31,
        scale=0.88,
        rhand=(0.0, 0.0, 0.0),
        lhand=(-0.026, -0.012, 0.330),
        reticle=False,
        casing="brass_556",
        suppressed=True,
    ),
    "lmg": dict(
        sight=(0.0, 0.125, 0.140),
        muzzle=(0.0, 0.040, 0.780),
        port=(0.038, 0.054, 0.130),
        hip=(0.40, 0.184, 0.220),
        ads_fwd=0.31,
        scale=0.90,
        rhand=(0.0, 0.0, 0.0),
        lhand=(-0.034, -0.024, 0.300),
        reticle=False,
        casing="brass_556",
    ),
    "tactical_lmg": dict(
        sight=(0.0, 0.160, 0.055),
        muzzle=(0.0, 0.062, 0.760),
        port=(0.040, 0.064, 0.115),
        hip=(0.40, 0.184, 0.232),
        ads_fwd=0.32,
        scale=0.90,
        rhand=(0.0, 0.0, 0.0),
        lhand=(-0.034, -0.016, 0.295),
        reticle=False,
        dot_reticle=True,
        casing="brass_556",
    ),
}

_PARTS_CACHE = OrderedDict()
_GL_ROWS_CACHE = OrderedDict()
_CASING_CACHE = {}
_RETICLE_IMG = None
_RETICLE_GL = OrderedDict()
_K9_MAG_FACES = None
_K9_BOLT_FACES = None
_LOGGED_ERRORS = set()


def _log_once(tag):
    if tag not in _LOGGED_ERRORS:
        _LOGGED_ERRORS.add(tag)
        traceback.print_exc()


def _mix(a, b, t):
    return tuple(max(0, min(255, int(a[i] + (b[i] - a[i]) * t))) for i in range(3))


def story_arms(armband=True):
    """Biribel's M6-M8 Guard-black sleeve + tactical leather glove palette."""
    coat = _mix(GUARD_KIT["black"], (44, 48, 56), 0.18)
    cuff = _mix(coat, (88, 94, 108), 0.16)
    return (
        "story_guard_%d" % int(bool(armband)),
        (24, 26, 30),                      # glove leather
        (38, 42, 48),                      # glove highlight
        (46, 50, 58),                      # knuckle armor
        (54, 58, 66),                      # wrist strap
        coat,                              # sleeve
        cuff,                              # cuff
        GUARD_KIT["armband"] if armband else None,
    )


def mp_arms(look):
    """Outfitter-resolved glove & uniform sleeve palette for Multiplayer."""
    norm = appearance.normalize(look)
    res = appearance.resolve(norm)
    glove = _mix(res["kevlar_edge"], (24, 26, 30), 0.48)
    glove_hi = _mix(glove, (255, 255, 255), 0.16)
    knuckle = _mix(glove, (96, 104, 118), 0.25)
    strap = _mix(res["kevlar"], (90, 96, 108), 0.30)
    sleeve = res["uniform"]
    cuff = _mix(sleeve, (0, 0, 0), 0.20)
    accent = res["kevlar_ridge"]
    return (
        "mp_%s" % norm["palette"],
        glove, glove_hi, knuckle, strap, sleeve, cuff, accent,
    )


def _double_sided(mesh):
    mesh.faces = [(f[0], f[1], f[2], True, f[4]) for f in mesh.faces]
    return mesh


def _add_box_rot(m, w, h, d, col, center, rx=0.0, ry=0.0, rz=0.0, cols=None, em=False):
    part = box(w, h, d, col, center=(0.0, 0.0, 0.0), cols=cols, emissive=em)
    mat = m_mul(rot_y(ry), m_mul(rot_x(rx), rot_z(rz)))
    m.add(part, mat, center)


def _add_tapered_limb(m, p0, p1, rx0, ry0, rx1, ry1, col, sides=6, cap0=True, cap1=True):
    dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    ln = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
    fwd = (dx / ln, dy / ln, dz / ln)
    ref = (0.0, 1.0, 0.0) if abs(fwd[1]) < 0.92 else (1.0, 0.0, 0.0)
    rgt = (ref[1] * fwd[2] - ref[2] * fwd[1],
           ref[2] * fwd[0] - ref[0] * fwd[2],
           ref[0] * fwd[1] - ref[1] * fwd[0])
    rl = math.sqrt(rgt[0] ** 2 + rgt[1] ** 2 + rgt[2] ** 2) or 1.0
    rgt = (rgt[0] / rl, rgt[1] / rl, rgt[2] / rl)
    up = (fwd[1] * rgt[2] - fwd[2] * rgt[1],
          fwd[2] * rgt[0] - fwd[0] * rgt[2],
          fwd[0] * rgt[1] - fwd[1] * rgt[0])
    ring0, ring1 = [], []
    for i in range(sides):
        ang = (i + 0.5) * (math.tau / sides)
        ca, sa = math.cos(ang), math.sin(ang)
        ring0.append(tuple(p0[k] + rgt[k] * (ca * rx0) + up[k] * (sa * ry0) for k in range(3)))
        ring1.append(tuple(p1[k] + rgt[k] * (ca * rx1) + up[k] * (sa * ry1) for k in range(3)))
    part = Mesh()
    for i in range(sides):
        j = (i + 1) % sides
        shade = 0.86 + 0.22 * (0.5 + 0.5 * math.sin((i + 1.0) * (math.tau / sides)))
        fc = tuple(min(255, max(0, int(c * shade))) for c in col)
        part.face([ring0[i], ring0[j], ring1[j], ring1[i]], fc, layer=2, double=True)
    if cap0:
        part.face(list(reversed(ring0)), col, layer=2, double=True)
    if cap1:
        part.face(list(ring1), col, layer=2, double=True)
    m.add(part)


def _build_right_hand(rig, arms):
    """Articulated right firing glove, fingers, wrist strap and sleeve."""
    _tag, glove, glove_hi, knuckle, strap, sleeve, cuff, _accent = arms
    gcols = {"top": glove_hi, "bottom": _mix(glove, (0, 0, 0), 0.34)}
    m = Mesh()
    B, T = _add_box_rot, _add_tapered_limb

    if rig in ("pistol", "suppressed_pistol"):
        # High-tang combat pistol grip centered at (0, -0.042, -0.004)
        ox, oy, oz = 0.0, -0.040, -0.004
        B(m, 0.022, 0.056, 0.048, glove, (ox + 0.017, oy - 0.004, oz - 0.008),
          rx=-16.0, ry=6.0, rz=-6.0, cols=gcols)
        B(m, 0.032, 0.052, 0.020, glove, (ox + 0.002, oy, oz - 0.028),
          rx=-16.0, cols=gcols)
        B(m, 0.012, 0.048, 0.018, knuckle, (ox + 0.026, oy - 0.002, oz + 0.002),
          rx=-16.0, ry=10.0, rz=-6.0)
        # Extended trigger finger
        B(m, 0.011, 0.012, 0.040, glove, (ox + 0.016, oy + 0.028, oz + 0.032),
          rx=-4.0, ry=-8.0, cols=gcols)
        B(m, 0.010, 0.011, 0.024, glove_hi, (ox + 0.008, oy + 0.028, oz + 0.056),
          ry=-24.0, cols=gcols)
        # Three wrapped fingers around front grip strap
        for i in range(3):
            B(m, 0.032, 0.0125, 0.015, glove, (ox + 0.001, oy + 0.006 - i * 0.016, oz + 0.020 - i * 0.004),
              rx=-14.0, cols=gcols)
        # Right thumb tucked on left tang
        B(m, 0.013, 0.014, 0.034, glove, (ox - 0.017, oy + 0.020, oz + 0.008),
          rx=-6.0, ry=-10.0, cols=gcols)
        T(m, (ox + 0.018, oy - 0.022, oz - 0.032), (ox + 0.034, oy - 0.048, oz - 0.074),
          0.022, 0.025, 0.025, 0.028, glove)
        T(m, (ox + 0.030, oy - 0.042, oz - 0.064), (ox + 0.038, oy - 0.054, oz - 0.082),
          0.027, 0.030, 0.028, 0.031, strap)
        T(m, (ox + 0.036, oy - 0.052, oz - 0.078), (ox + 0.056, oy - 0.084, oz - 0.126),
          0.032, 0.034, 0.036, 0.038, cuff, sides=8)
        T(m, (ox + 0.054, oy - 0.080, oz - 0.122), (ox + 0.155, oy - 0.220, oz - 0.365),
          0.036, 0.038, 0.048, 0.050, sleeve, sides=8)
        return _double_sided(m)

    # Rifle / SMG / Shotgun right firing hand centered on grip origin (0, 0, 0)
    if rig == "os12":
        # OS-12 pistol grip in rig.os12_mesh sits at (0, -0.095, -0.005), rx=+16 deg
        dy, dz, rx_g = -0.086, -0.006, 16.0
        B(m, 0.024, 0.058, 0.050, glove, (0.018, dy, dz),
          rx=rx_g, ry=6.0, rz=-8.0, cols=gcols)
        B(m, 0.036, 0.054, 0.022, glove, (0.002, dy + 0.004, dz - 0.024),
          rx=rx_g, cols=gcols)
        B(m, 0.012, 0.048, 0.018, knuckle, (0.028, dy + 0.005, dz + 0.008),
          rx=rx_g, ry=10.0, rz=-8.0)
        # Trigger finger riding cleanly below receiver into the trigger guard (z~0.045)
        B(m, 0.012, 0.013, 0.040, glove, (0.018, dy + 0.036, dz + 0.032),
          rx=-4.0, ry=-10.0, cols=gcols)
        B(m, 0.011, 0.012, 0.024, glove_hi, (0.007, dy + 0.034, dz + 0.058),
          rx=-2.0, ry=-26.0, cols=gcols)
        # Three curled fingers wrapping the front strap of the angled AK grip
        for i in range(3):
            B(m, 0.034, 0.0135, 0.016, glove,
              (0.002, dy + 0.014 - i * 0.0175, dz + 0.034 - i * 0.005),
              rx=rx_g, cols=gcols)
        # Thumb wrapped cleanly on left tang below the receiver
        B(m, 0.014, 0.015, 0.032, glove, (-0.018, dy + 0.026, dz + 0.010),
          rx=6.0, ry=-12.0, cols=gcols)
        T(m, (0.020, dy - 0.020, dz - 0.026), (0.036, dy - 0.046, dz - 0.066),
          0.023, 0.026, 0.026, 0.029, glove)
        T(m, (0.032, dy - 0.040, dz - 0.056), (0.040, dy - 0.052, dz - 0.074),
          0.028, 0.031, 0.029, 0.032, strap)
        T(m, (0.038, dy - 0.050, dz - 0.070), (0.056, dy - 0.078, dz - 0.114),
          0.033, 0.035, 0.037, 0.039, cuff, sides=8)
        T(m, (0.054, dy - 0.074, dz - 0.110), (0.145, dy - 0.184, dz - 0.334),
          0.037, 0.039, 0.048, 0.050, sleeve, sides=8)
        return _double_sided(m)

    dy = 0.005 if rig == "k9_smg" else -0.014
    dz = -0.006 if rig == "k9_smg" else -0.010
    rx_g = -22.0 if rig != "shotgun" else -32.0
    B(m, 0.024, 0.058, 0.052, glove, (0.018, dy, dz),
      rx=rx_g, ry=6.0, rz=-8.0, cols=gcols)
    B(m, 0.036, 0.054, 0.022, glove, (0.002, dy + 0.004, dz - 0.024),
      rx=rx_g, cols=gcols)
    B(m, 0.012, 0.050, 0.020, knuckle, (0.028, dy + 0.006, dz + 0.008),
      rx=rx_g, ry=10.0, rz=-8.0)
    # Trigger finger reaching forward onto trigger shoe
    B(m, 0.012, 0.013, 0.044, glove, (0.018, dy + 0.040, dz + 0.050),
      rx=-8.0, ry=-10.0, cols=gcols)
    B(m, 0.011, 0.012, 0.028, glove_hi, (0.008, dy + 0.048, dz + 0.084),
      rx=-4.0, ry=-26.0, cols=gcols)
    # Three curled fingers around grip front strap
    for i in range(3):
        B(m, 0.034, 0.0135, 0.016, glove, (0.002, dy + 0.015 - i * 0.0175, dz + 0.040 - i * 0.008),
          rx=rx_g + 2.0, cols=gcols)
    # Thumb wrapped over left backstrap
    B(m, 0.014, 0.015, 0.034, glove, (-0.018, dy + 0.028, dz + 0.012),
      rx=-16.0, ry=-12.0, cols=gcols)
    # Gloved wrist -> strap -> coat cuff -> tapered forearm
    T(m, (0.020, dy - 0.018, dz - 0.028), (0.036, dy - 0.044, dz - 0.068),
      0.023, 0.026, 0.026, 0.029, glove)
    T(m, (0.032, dy - 0.038, dz - 0.058), (0.040, dy - 0.050, dz - 0.076),
      0.028, 0.031, 0.029, 0.032, strap)
    T(m, (0.038, dy - 0.048, dz - 0.072), (0.056, dy - 0.076, dz - 0.116),
      0.033, 0.035, 0.037, 0.039, cuff, sides=8)
    T(m, (0.054, dy - 0.072, dz - 0.112), (0.145, dy - 0.200, dz - 0.340),
      0.037, 0.039, 0.048, 0.050, sleeve, sides=8)
    return _double_sided(m)


def _build_left_hand(rig, arms):
    """Articulated left support hand + sleeve authored around local origin (0,0,0).

    The hand attaches at ``spec["lhand"]`` when resting on the foregrip/pump/frame,
    and detaches dynamically during reload, pump rack, bolt pull, or crate grab.
    """
    _tag, glove, glove_hi, knuckle, strap, sleeve, cuff, accent = arms
    gcols = {"top": glove_hi, "bottom": _mix(glove, (0, 0, 0), 0.34)}
    m = Mesh()
    B, T = _add_box_rot, _add_tapered_limb

    if rig in ("pistol", "suppressed_pistol"):
        # Thumbs-forward support hand cupping right fingers
        B(m, 0.022, 0.050, 0.054, glove, (-0.004, -0.004, 0.004),
          rx=-12.0, ry=-6.0, rz=8.0, cols=gcols)
        B(m, 0.012, 0.044, 0.018, knuckle, (-0.012, -0.002, 0.022),
          rx=-12.0, ry=-12.0, rz=8.0)
        for i in range(4):
            fy = 0.014 - i * 0.014
            B(m, 0.038, 0.0115, 0.015, glove, (0.016, fy, 0.032 - i * 0.003),
              rx=-10.0, ry=8.0, cols=gcols)
        # Extended support thumb riding along the left dust cover
        B(m, 0.013, 0.014, 0.046, glove_hi, (-0.004, 0.026, 0.038),
          rx=-2.0, ry=4.0, cols=gcols)
        T(m, (-0.006, -0.016, -0.024), (-0.028, -0.042, -0.068),
          0.022, 0.025, 0.025, 0.028, glove)
        T(m, (-0.024, -0.038, -0.060), (-0.034, -0.050, -0.078),
          0.027, 0.029, 0.028, 0.030, strap)
        T(m, (-0.032, -0.048, -0.074), (-0.056, -0.078, -0.124),
          0.032, 0.034, 0.036, 0.038, cuff, sides=8)
        T(m, (-0.054, -0.074, -0.120), (-0.185, -0.228, -0.375),
          0.036, 0.038, 0.048, 0.050, sleeve, sides=8)
        if accent:
            T(m, (-0.118, -0.150, -0.246), (-0.138, -0.175, -0.286),
              0.043, 0.045, 0.045, 0.047, accent, sides=8, cap0=False, cap1=False)
        return _double_sided(m)

    if rig == "k9_smg":
        # Vertical stubby-grip / C-clamp support hand (matches train3d craft)
        B(m, 0.022, 0.052, 0.056, glove, (0.0, 0.0, 0.0),
          rx=8.0, ry=-6.0, rz=10.0, cols=gcols)
        B(m, 0.012, 0.050, 0.018, knuckle, (-0.003, 0.002, 0.028),
          rx=8.0, ry=-12.0, rz=10.0)
        for i in range(4):
            fy = 0.024 - i * 0.0155
            B(m, 0.036, 0.0125, 0.015, glove, (0.020, fy, 0.035),
              rx=4.0, ry=6.0, cols=gcols)
            B(m, 0.013, 0.0120, 0.022, glove, (0.040, fy - 0.001, 0.020),
              ry=-8.0, cols=gcols)
        B(m, 0.014, 0.016, 0.034, glove, (-0.004, 0.036, -0.002),
          rx=-24.0, ry=6.0, cols=gcols)
        B(m, 0.012, 0.013, 0.026, glove_hi, (-0.003, 0.050, 0.022),
          rx=-10.0, ry=10.0, cols=gcols)
    elif rig in ("os12", "kg74u", "akm", "sniper", "lmg", "tactical_lmg"):
        # Cradled under-handguard grip for OS-12 (lhand at (-0.032, -0.022, 0.285));
        # palm & sleeve stay cleanly outside the handguard (-0.028) and receiver (-0.025).
        B(m, 0.020, 0.038, 0.064, glove, (0.0, -0.006, 0.0),
          rx=6.0, ry=-4.0, rz=16.0, cols=gcols)
        B(m, 0.050, 0.018, 0.062, glove, (0.026, -0.023, 0.002),
          rx=4.0, cols=gcols)
        B(m, 0.011, 0.034, 0.020, knuckle, (-0.008, -0.004, 0.024),
          rx=6.0, ry=-8.0, rz=14.0)
        for i in range(4):
            fz = -0.020 + i * 0.0155
            B(m, 0.014, 0.030, 0.013, glove, (0.058, -0.006, fz),
              rz=-10.0, cols=gcols)
            B(m, 0.015, 0.012, 0.012, glove_hi, (0.052, 0.010, fz),
              rz=12.0, cols=gcols)
        B(m, 0.014, 0.014, 0.044, glove_hi, (-0.002, 0.020, 0.014),
          rx=-6.0, ry=8.0, cols=gcols)
        # Outward-angled wrist & forearm so the cuff never clips the receiver wall
        T(m, (-0.006, -0.010, -0.024), (-0.028, -0.038, -0.066),
          0.022, 0.025, 0.025, 0.028, glove)
        T(m, (-0.025, -0.034, -0.060), (-0.035, -0.047, -0.078),
          0.027, 0.030, 0.028, 0.031, strap)
        T(m, (-0.033, -0.044, -0.074), (-0.058, -0.076, -0.122),
          0.033, 0.035, 0.037, 0.039, cuff, sides=8)
        T(m, (-0.056, -0.072, -0.118), (-0.188, -0.235, -0.388),
          0.037, 0.039, 0.048, 0.050, sleeve, sides=8)
        if accent:
            T(m, (-0.120, -0.152, -0.252), (-0.140, -0.178, -0.294),
              0.044, 0.046, 0.046, 0.048, accent, sides=8, cap0=False, cap1=False)
        return _double_sided(m)
    else:
        # Cradled pump-action grip (Fallow 12)
        B(m, 0.024, 0.042, 0.068, glove, (0.0, -0.010, 0.0),
          rx=6.0, ry=-4.0, rz=24.0, cols=gcols)
        B(m, 0.044, 0.020, 0.066, glove, (0.020, -0.026, 0.002),
          rx=4.0, cols=gcols)
        B(m, 0.012, 0.038, 0.022, knuckle, (-0.008, -0.008, 0.026),
          rx=6.0, ry=-8.0, rz=20.0)
        for i in range(4):
            fz = -0.020 + i * 0.0155
            B(m, 0.014, 0.032, 0.013, glove, (0.042, -0.008, fz),
              rz=-12.0, cols=gcols)
            B(m, 0.016, 0.012, 0.012, glove_hi, (0.036, 0.010, fz),
              rz=12.0, cols=gcols)
        # High support thumb along left side of fore-end
        B(m, 0.014, 0.015, 0.046, glove_hi, (-0.004, 0.016, 0.014),
          rx=-8.0, ry=8.0, cols=gcols)

    T(m, (-0.002, -0.008, -0.024), (-0.020, -0.030, -0.064),
      0.022, 0.026, 0.025, 0.028, glove)
    T(m, (-0.017, -0.026, -0.058), (-0.026, -0.037, -0.076),
      0.027, 0.030, 0.028, 0.031, strap)
    T(m, (-0.024, -0.034, -0.072), (-0.046, -0.062, -0.120),
      0.033, 0.035, 0.037, 0.039, cuff, sides=8)
    T(m, (-0.044, -0.059, -0.116), (-0.175, -0.220, -0.385),
      0.037, 0.039, 0.048, 0.050, sleeve, sides=8)
    if accent:
        T(m, (-0.110, -0.140, -0.250), (-0.130, -0.165, -0.292),
          0.044, 0.046, 0.046, 0.048, accent, sides=8, cap0=False, cap1=False)
    return _double_sided(m)


def _build_pistol_mag():
    m = Mesh()
    steel = (44, 48, 56)
    base = (24, 26, 30)
    brass = (208, 170, 74)
    _add_box_rot(m, 0.023, 0.092, 0.032, steel, (0.0, -0.046, -0.005), rx=-14.0)
    _add_box_rot(m, 0.027, 0.012, 0.038, base, (0.0, -0.092, -0.016), rx=-14.0)
    _add_box_rot(m, 0.011, 0.010, 0.022, brass, (0.0, 0.002, 0.006), rx=-8.0)
    return _double_sided(m)


def _build_12ga_shell():
    """Red-and-brass 12-gauge shell centered on local origin, oriented along +z."""
    m = Mesh()
    m.add(box(0.020, 0.020, 0.044, (194, 38, 32), center=(0.0, 0.0, 0.008)))
    m.add(box(0.022, 0.022, 0.016, (218, 178, 78), center=(0.0, 0.0, -0.020)))
    return _double_sided(m)


def _add_kg74u_tritium(body_mesh, sight_pt, front_pt):
    """Add low-profile tritium dots to kg74u.glb's existing rear notch & front post."""
    trit_r = (118, 218, 154)
    trit_f = (255, 224, 118)
    for sx in (-0.0045, 0.0045):
        body_mesh.add(box(0.0022, 0.0022, 0.0020, trit_r,
                          center=(sx, sight_pt[1] - 0.001, sight_pt[2] - 0.003), emissive=True))
    body_mesh.add(box(0.0026, 0.0026, 0.0022, trit_f,
                      center=(0.0, front_pt[1] + 0.0005, front_pt[2] - 0.001), emissive=True))


def _k9_meta_face_sets():
    """Load (mag_faces, bolt_faces) index sets from k93d.mesh.json once."""
    global _K9_MAG_FACES, _K9_BOLT_FACES
    if _K9_MAG_FACES is not None and _K9_BOLT_FACES is not None:
        return _K9_MAG_FACES, _K9_BOLT_FACES
    try:
        from game.render3d_bridge import MESHES_DIR
        path = os.path.join(MESHES_DIR, "k93d.mesh.json")
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        meta = data.get("meta", {})
        _K9_MAG_FACES = frozenset(int(i) for i in meta.get("mag_faces", ()))
        _K9_BOLT_FACES = frozenset(int(i) for i in meta.get("bolt_faces", ()))
    except Exception:
        _K9_MAG_FACES = frozenset()
        _K9_BOLT_FACES = frozenset()
    return _K9_MAG_FACES, _K9_BOLT_FACES


def _is_k9_bolt_fallback(pts):
    """Geometric fallback if k93d.mesh.json predates bolt_faces export."""
    n = len(pts)
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    cz = sum(p[2] for p in pts) / n
    return cx < -0.0285 and 0.171 <= cy <= 0.190 and 0.273 <= cz <= 0.304


def _split_faces(src, predicate):
    """Split ``src`` Mesh into ``(kept, moved)`` by face predicate ``fn(fi, pts)``."""
    kept, moved = Mesh(), Mesh()
    for fi, f in enumerate(src.faces):
        idx = f[0]
        pts = [src.verts[i] for i in idx]
        dst = moved if predicate(fi, pts) else kept
        dst.face(pts, f[1], f[2], True, f[4])
    return kept, moved


def _recolor_finish(mesh, rig, finish, part_hint=None):
    from ui import weapon_skins3d as _skins3d
    return _skins3d.paint_weapon(mesh, rig, finish, part_hint=part_hint)


def _add_pistol_sights(slide_mesh):
    """Add crisp 3-dot tritium iron sights onto the pistol slide (aligned on y=0.072)."""
    tritium = (138, 255, 178)
    steel = (28, 30, 34)
    # Rear sight notch ears flanking x=0
    for sx in (-0.011, 0.011):
        slide_mesh.add(box(0.007, 0.011, 0.012, steel, center=(sx, 0.068, -0.006)))
        slide_mesh.add(box(0.0034, 0.0034, 0.003, tritium,
                           center=(sx, 0.0715, -0.0125), emissive=True))
    # Front sight blade + bright center tritium dot dead-on (0.0, 0.072)
    slide_mesh.add(box(0.005, 0.012, 0.014, steel, center=(0.0, 0.068, 0.168)))
    slide_mesh.add(box(0.0038, 0.0038, 0.003, (176, 255, 204),
                       center=(0.0, 0.072, 0.1605), emissive=True))


def _add_os12_sights(body_mesh):
    """Add AKS-74U/OTs-12 rear flip notch + front sight aligned on y=0.0755.

    Seated flush onto os12_mesh's existing rear hinge block (y=0.035..0.065,
    z=0.205) and front trunnion/sight post (y=0.017..0.063, z=0.405).
    """
    steel = (32, 36, 42)
    recess = (12, 14, 16)
    trit_rear = (118, 214, 152)
    trit_front = (255, 224, 118)
    # Rear sight saddle embedded into hinge block (y_top=0.065) + open U-notch ears
    body_mesh.add(box(0.028, 0.014, 0.026, steel, center=(0.0, 0.064, 0.198)))
    for sx in (-0.0095, 0.0095):
        body_mesh.add(box(0.006, 0.013, 0.018, steel, center=(sx, 0.0755, 0.198)))
        body_mesh.add(box(0.0028, 0.0028, 0.0025, trit_rear,
                          center=(sx, 0.0755, 0.1885), emissive=True))
    # Front sight tower collar seated into trunnion + AK protective ears + glowing post
    body_mesh.add(box(0.016, 0.044, 0.018, steel, center=(0.0, 0.044, 0.405)))
    for sx in (-0.010, 0.010):
        body_mesh.add(box(0.0036, 0.020, 0.014, steel, center=(sx, 0.074, 0.405)))
    body_mesh.add(box(0.0032, 0.012, 0.005, steel, center=(0.0, 0.070, 0.405)))
    body_mesh.add(box(0.0036, 0.0036, 0.0035, trit_front,
                      center=(0.0, 0.0755, 0.402), emissive=True))
    # Ejection port recess on right receiver face (behind reciprocating bolt)
    body_mesh.add(box(0.004, 0.018, 0.080, recess, center=(0.0242, 0.030, 0.100)))


def _build_os12_bolt():
    """Reciprocating right-side AK bolt carrier + charging handle hook."""
    m = Mesh()
    m.add(box(0.005, 0.015, 0.062, (98, 104, 114), center=(0.0260, 0.030, 0.106)))
    m.add(box(0.018, 0.009, 0.011, (64, 68, 76), center=(0.035, 0.030, 0.130)))
    m.add(box(0.009, 0.013, 0.013, (88, 94, 104), center=(0.045, 0.033, 0.130)))
    return _double_sided(m)


def _add_shotgun_sights(body_mesh):
    """Add low machined rear groove + hi-vis brass/fiber front bead on y=0.114."""
    steel = (36, 38, 42)
    bead = (255, 194, 68)
    # Low rear ghost-groove ears on top of the Fallow 12 receiver
    for sx in (-0.0125, 0.0125):
        body_mesh.add(box(0.006, 0.010, 0.022, steel, center=(sx, 0.109, 0.088)))
    # Front sight ramp & glowing brass bead dead-on (0.0, 0.114)
    body_mesh.add(box(0.010, 0.012, 0.024, steel, center=(0.0, 0.105, 0.676)))
    body_mesh.add(box(0.006, 0.006, 0.008, bead, center=(0.0, 0.114, 0.678), emissive=True))


def _add_tactical_lmg_optic(body_mesh, base_y=0.132, optic_z=0.055):
    """Open-window reflex housing mounted flush onto the Tactical LMG top rail."""
    frame = (34, 38, 44)
    rail = (26, 30, 36)
    body_mesh.add(box(0.036, 0.012, 0.072, rail, center=(0.0, base_y + 0.004, optic_z)))
    for sx in (-0.017, 0.017):
        body_mesh.add(box(0.005, 0.036, 0.046, frame, center=(sx, base_y + 0.028, optic_z)))
    body_mesh.add(box(0.039, 0.005, 0.046, frame, center=(0.0, base_y + 0.047, optic_z)))
    # Subtle luminous red reflex dot inside the open window
    body_mesh.add(box(0.0038, 0.0038, 0.003, (255, 76, 62),
                      center=(0.0, base_y + 0.032, optic_z), emissive=True))


def _add_rifle_sights(body_mesh, top_y, z_rear=0.08, z_front=0.44):
    """Add low tritium iron sights flush onto a baked rifle/LMG receiver top."""
    steel = (30, 34, 40)
    trit_r = (118, 218, 154)
    trit_f = (255, 224, 118)
    body_mesh.add(box(0.024, 0.010, 0.022, steel, center=(0.0, top_y + 0.003, z_rear)))
    for sx in (-0.009, 0.009):
        body_mesh.add(box(0.005, 0.012, 0.016, steel, center=(sx, top_y + 0.012, z_rear)))
        body_mesh.add(box(0.0028, 0.0028, 0.0024, trit_r,
                          center=(sx, top_y + 0.014, z_rear - 0.0085), emissive=True))
    body_mesh.add(box(0.004, 0.014, 0.010, steel, center=(0.0, top_y + 0.009, z_front)))
    body_mesh.add(box(0.0034, 0.0034, 0.003, trit_f,
                      center=(0.0, top_y + 0.015, z_front - 0.004), emissive=True))


def _clip_mesh_z_ge(src, z_cut):
    """Sutherland-Hodgman clip ``src`` keeping only geometry with ``z >= z_cut``."""
    out = Mesh()
    verts = src.verts
    for f in src.faces:
        pts = [verts[i] for i in f[0]]
        if all(p[2] >= z_cut for p in pts):
            out.face(pts, f[1], f[2], True, f[4])
            continue
        if all(p[2] < z_cut for p in pts):
            continue
        clipped = []
        n = len(pts)
        for i in range(n):
            a = pts[i]
            b = pts[(i + 1) % n]
            ain = a[2] >= z_cut
            bin_ = b[2] >= z_cut
            if ain:
                clipped.append(a)
            if ain != bin_:
                dz = b[2] - a[2]
                t = (z_cut - a[2]) / dz if abs(dz) > 1e-8 else 0.0
                clipped.append((
                    a[0] + (b[0] - a[0]) * t,
                    a[1] + (b[1] - a[1]) * t,
                    z_cut,
                ))
        if len(clipped) >= 3:
            if len(clipped) <= 4:
                out.face(clipped, f[1], f[2], True, f[4])
            else:
                for k in range(1, len(clipped) - 1):
                    out.face([clipped[0], clipped[k], clipped[k + 1]], f[1], f[2], True, f[4])
    return out


_BAKED_STEM = {
    "suppressed_pistol": "suppressed_pistol",
    "kg74u": "kg74u",
    "akm": "akrifle",
    "sniper": "sniper_rifle",
    "lmg": "lmg",
    "tactical_lmg": "tactical_lmg",
}


def _fit_fpv_baked(rig, full, muzzle, base_spec):
    """Normalize a baked 3rd-person weapon mesh cleanly into First-Person gun space.

    Centers X, shifts pistol grip onto ``(0, 0, 0)``, clips the shoulder-buried
    buttstock behind ``z = -0.11 m`` so rifles never clip the camera near-plane,
    and computes exact sight, handguard, and hip-framing metrics from live verts.
    """
    spec = dict(base_spec)
    if not full.verts:
        return Mesh(list(full.verts), list(full.faces)), muzzle, spec

    meta = {}
    stem = _BAKED_STEM.get(rig)
    if stem:
        try:
            from game.render3d_bridge import MESHES_DIR
            with open(os.path.join(MESHES_DIR, stem + ".mesh.json"), encoding="utf-8") as fh:
                meta = json.load(fh).get("meta") or {}
        except Exception:
            meta = {}

    xs = [v[0] for v in full.verts]
    ys = [v[1] for v in full.verts]
    zs = [v[2] for v in full.verts]
    cx = 0.5 * (min(xs) + max(xs))

    # Align grip to (0, 0, 0) using mesh metadata if available; fall back cleanly.
    grip = meta.get("grip")
    if isinstance(grip, (list, tuple)) and len(grip) == 3:
        gx, gy, gz = float(grip[0]), float(grip[1]), float(grip[2])
    else:
        gx = cx
        # If mesh sits entirely above y=0 (grounded export), shift grip down to origin
        gy = (min(ys) + 0.055) if min(ys) > -0.015 else 0.0
        gz = 0.0

    shifted = Mesh(
        [(v[0] - gx, v[1] - gy, v[2] - gz) for v in full.verts],
        list(full.faces),
    )
    mz_pt = (muzzle[0] - gx, muzzle[1] - gy, muzzle[2] - gz)

    # Clip shoulder-buried rear buttstock on long guns so it never enters the camera lens
    if rig != "suppressed_pistol":
        body = _clip_mesh_z_ge(shifted, -0.115)
        if not body.faces:
            body = shifted
    else:
        body = shifted

    # Measure actual receiver top and handguard underside for exact sights & framing
    rec_ys = [v[1] for v in body.verts if -0.04 <= v[2] <= 0.24 and abs(v[0]) <= 0.055]
    y_top = max(rec_ys) if rec_ys else max(v[1] for v in body.verts)
    fore_ys = [v[1] for v in body.verts if 0.16 <= v[2] <= 0.34 and abs(v[0]) <= 0.06]
    y_fore = min(fore_ys) if fore_ys else (y_top - 0.08)

    if rig == "tactical_lmg":
        optic_z = 0.06
        _add_tactical_lmg_optic(body, base_y=y_top, optic_z=optic_z)
        sight_y = y_top + 0.032
        spec["sight"] = (0.0, sight_y, optic_z)
    elif rig == "suppressed_pistol":
        sight_y = y_top + 0.008
        spec["sight"] = (0.0, sight_y, 0.02)
    elif rig == "sniper":
        sight_y = y_top + 0.010
        spec["sight"] = (0.0, sight_y, 0.08)
    elif rig == "kg74u" and isinstance(meta.get("sight"), (list, tuple)):
        sm = meta["sight"]
        fm = meta.get("front_sight") or [0.0, sm[1], max(0.24, mz_pt[2] - 0.09)]
        sight_pt = (float(sm[0]) - gx, float(sm[1]) - gy, float(sm[2]) - gz)
        front_pt = (float(fm[0]) - gx, float(fm[1]) - gy, float(fm[2]) - gz)
        _add_kg74u_tritium(body, sight_pt, front_pt)
        sight_y = sight_pt[1]
        spec["sight"] = sight_pt
    else:
        z_front = max(0.24, min(0.46, mz_pt[2] - 0.08))
        _add_rifle_sights(body, y_top, z_rear=0.07, z_front=z_front)
        sight_y = y_top + 0.014
        spec["sight"] = (0.0, sight_y, 0.07)

    sc = float(spec["scale"])
    if rig != "suppressed_pistol":
        hip_d = max(0.165, sight_y * sc + (0.118 if rig == "kg74u" else 0.145))
        spec["hip"] = (0.40 if rig == "kg74u" else 0.43,
                       0.175 if rig == "kg74u" else 0.185, hip_d)
        spec["ads_fwd"] = 0.35
        fore_m = meta.get("fore")
        if rig == "kg74u" and isinstance(fore_m, (list, tuple)) and len(fore_m) == 3:
            spec["lhand"] = (-0.028, max(-0.05, min(0.06, float(fore_m[1]) - gy + 0.008)),
                             float(fore_m[2]) - gz)
        else:
            spec["lhand"] = (-0.030, max(-0.075, min(0.035, y_fore - 0.010)),
                             max(0.20, min(0.32, mz_pt[2] * 0.44)))
    else:
        spec["hip"] = (0.40, 0.145, max(0.155, sight_y * sc + 0.125))
        spec["ads_fwd"] = 0.31

    _double_sided(body)
    return body, mz_pt, spec


def get_weapon_parts(rig, arms, finish=None):
    """Cached multi-part viewmodel bundle for ``(rig, finish, arm_palette)``."""
    rig = rig if rig in WEAPONS else "pistol"
    arm_tag = arms[0]
    key = (rig, finish, arm_tag)
    got = _PARTS_CACHE.get(key)
    if got is not None:
        _PARTS_CACHE.move_to_end(key)
        return got

    from engine3d import os12_mag_mesh, os12_mesh, shotgun_mesh, shotgun_pump_mesh
    from ui import mp3d

    spec = WEAPONS[rig]
    part = None
    extra = None
    bolt = None
    part_kind = "none"
    mag_axis = mag_grip = None
    muzzle_pt = mp3d.gun_muzzle(rig)

    if rig == "pistol":
        full, _mz = mp3d.gun("pistol", finish)
        body, slide = _split_faces(
            full,
            lambda _fi, pts: (sum(p[1] for p in pts) / len(pts) >= 0.036
                              and sum(p[2] for p in pts) / len(pts) < 0.174),
        )
        if not slide.faces:
            body = full
            slide = Mesh()
        _add_pistol_sights(slide if slide.faces else body)
        _double_sided(body)
        _double_sided(slide)
        part = slide
        extra = _build_pistol_mag()
        part_kind = "slide"

    elif rig == "k9_smg":
        from . import k9_reload as _k9r
        full, _mz = mp3d.gun("k9_smg", finish)
        mag_ids, bolt_ids = _k9_meta_face_sets()
        body, mag, bolt = Mesh(), Mesh(), Mesh()
        for fi, f in enumerate(full.faces):
            pts = [full.verts[i] for i in f[0]]
            if mag_ids and fi in mag_ids:
                dst = mag
            elif (bolt_ids and fi in bolt_ids) or (not bolt_ids and _is_k9_bolt_fallback(pts)):
                dst = bolt
            else:
                dst = body
            dst.face(pts, f[1], f[2], True, f[4])
        part = mag
        extra = mag
        part_kind = "k9_mag"
        mag_axis, mag_grip = _k9r.measure_mag(mag)

    elif rig == "os12":
        body = _double_sided(_recolor_finish(os12_mesh(with_mag=False), "os12", finish))
        _add_os12_sights(body)
        _double_sided(body)
        mag = _double_sided(_recolor_finish(os12_mag_mesh(), "os12", finish, part_hint="os12_mag"))
        bolt = _build_os12_bolt()
        part = mag
        part_kind = "os12_mag"

    elif rig in ("suppressed_pistol", "kg74u", "akm", "sniper", "lmg", "tactical_lmg"):
        full, _mz = mp3d.gun(rig, finish)
        body, muzzle_pt, spec = _fit_fpv_baked(rig, full, muzzle_pt, spec)
        part_kind = "none"

    else:  # shotgun (Fallow 12)
        body = _double_sided(_recolor_finish(shotgun_mesh(with_pump=False), "shotgun", finish))
        _add_shotgun_sights(body)
        pump = _double_sided(_recolor_finish(shotgun_pump_mesh(), "shotgun", finish, part_hint="shotgun_pump"))
        part = pump
        extra = _build_12ga_shell()
        part_kind = "pump"

    rhand = _build_right_hand(rig, arms)
    lhand = _build_left_hand(rig, arms)

    bundle = dict(
        rig=rig,
        spec=spec,
        body=body,
        rhand=rhand,
        lhand=lhand,
        part=part,
        bolt=bolt,
        extra=extra,
        part_kind=part_kind,
        muzzle=muzzle_pt,
        mag_axis=mag_axis,
        mag_grip=mag_grip,
    )
    _PARTS_CACHE[key] = bundle
    while len(_PARTS_CACHE) > 48:
        _PARTS_CACHE.popitem(last=False)
    return bundle


def casing_mesh(kind):
    """Tiny cached 3D ejected brass casing or red-and-brass 12ga hull."""
    m = _CASING_CACHE.get(kind)
    if m is not None:
        return m
    m = Mesh()
    if kind == "shell_12":
        m.add(box(0.017, 0.017, 0.042, (198, 40, 34), center=(0.0, 0.0, 0.007)))
        m.add(box(0.0185, 0.0185, 0.014, (220, 182, 78), center=(0.0, 0.0, -0.019)))
    elif kind == "brass_556":
        m.add(box(0.009, 0.009, 0.044, (214, 174, 72), center=(0.0, 0.0, 0.0)))
    else:
        m.add(box(0.009, 0.009, 0.022, (216, 178, 76), center=(0.0, 0.0, 0.0)))
    _CASING_CACHE[kind] = _double_sided(m)
    return _CASING_CACHE[kind]


def fp_flash_mesh(tip, fwd, rgt, up, k, seed, rig="pistol"):
    """Compact bore-aligned 3D muzzle flash mesh for first-person viewmodels."""
    m = Mesh()
    k = max(0.0, min(1.0, float(k)))
    if k <= 0.02:
        return m
    suppressed = rig in ("k9_smg", "os12", "suppressed_pistol", "sniper")
    shotgun = rig == "shotgun"
    roll = math.radians((seed * 137.5) % 360.0)
    z0 = 0.006

    def pt(ahead, rx_v, ry_v):
        return (
            tip[0] + fwd[0] * ahead + rgt[0] * rx_v + up[0] * ry_v,
            tip[1] + fwd[1] * ahead + rgt[1] * rx_v + up[1] * ry_v,
            tip[2] + fwd[2] * ahead + rgt[2] * rx_v + up[2] * ry_v,
        )

    def _h(n):
        x = math.sin(seed * 127.1 + n * 311.7) * 43758.5453
        return x - math.floor(x)

    if suppressed:
        length = 0.115 * (0.45 + 0.55 * k)
        core_r = 0.010 * (0.75 + 0.25 * k)
        c_root, c_mid, c_tip = (255, 246, 212), (236, 168, 86), (170, 92, 46)
        n_s = 5
        r0 = [pt(z0, math.cos(roll + i * math.tau / n_s) * core_r * 0.6,
                 math.sin(roll + i * math.tau / n_s) * core_r * 0.6) for i in range(n_s)]
        r1 = [pt(z0 + length * 0.28, math.cos(roll + i * math.tau / n_s) * core_r * 1.25,
                 math.sin(roll + i * math.tau / n_s) * core_r * 1.25) for i in range(n_s)]
        apex = pt(z0 + length, 0.0, 0.0)
        for i in range(n_s):
            j = (i + 1) % n_s
            m.face([r0[i], r0[j], r1[j]], c_root, 2, True, True)
            m.face([r0[i], r1[j], r1[i]], c_root, 2, True, True)
            m.face([r1[i], r1[j], apex], c_mid, 2, True, True)
        for i in range(3):
            ang = roll + i * (math.tau / 3.0) + (_h(i * 5 + 1) - 0.5) * 0.4
            ca, sa = math.cos(ang), math.sin(ang)
            fin_r = 0.017 * (0.70 + 0.30 * _h(i * 5 + 2))
            p_a = pt(z0, ca * core_r * 0.35, sa * core_r * 0.35)
            p_edge = pt(z0 + length * 0.40, ca * fin_r, sa * fin_r)
            p_end = pt(z0 + length * 0.90, ca * 0.002, sa * 0.002)
            m.face([p_a, pt(z0 + length * 0.12, -sa * 0.003, ca * 0.003), p_edge], c_mid, 2, True, True)
            m.face([p_a, p_edge, pt(z0 + length * 0.12, sa * 0.003, -ca * 0.003)], c_tip, 2, True, True)
            m.face([p_a, p_edge, p_end], c_tip, 2, True, True)
        return m

    length = (0.24 if shotgun else 0.145) * (0.52 + 0.48 * k)
    core_r = (0.020 if shotgun else 0.013) * (0.75 + 0.25 * k)
    crown_r = (0.056 if shotgun else 0.036) * (0.68 + 0.32 * k)
    n_c = 6
    c_root, c_mid = (255, 252, 236), (255, 230, 158)
    r0 = [pt(z0, math.cos(roll + i * math.tau / n_c) * core_r * 0.65,
             math.sin(roll + i * math.tau / n_c) * core_r * 0.65) for i in range(n_c)]
    r1 = [pt(z0 + length * 0.22, math.cos(roll + i * math.tau / n_c) * core_r,
             math.sin(roll + i * math.tau / n_c) * core_r) for i in range(n_c)]
    apex = pt(z0 + length * 0.80, 0.0, 0.0)
    for i in range(n_c):
        j = (i + 1) % n_c
        m.face([r0[i], r0[j], r1[j]], c_root, 2, True, True)
        m.face([r0[i], r1[j], r1[i]], c_root, 2, True, True)
        m.face([r1[i], r1[j], apex], c_mid, 2, True, True)
    n_b = 5 if shotgun else 4
    c_blade, c_tip = (255, 222, 134), (252, 148, 52)
    for i in range(n_b):
        h1, h2 = _h(i * 7 + 1), _h(i * 7 + 2)
        ang = roll + i * (math.tau / n_b) + (h1 - 0.5) * 0.35
        ca, sa = math.cos(ang), math.sin(ang)
        ca_o, sa_o = -sa, ca
        w0 = core_r * 0.45
        p_in = pt(z0, ca * core_r * 0.3, sa * core_r * 0.3)
        p_l = pt(z0, ca_o * w0, sa_o * w0)
        p_r = pt(z0, -ca_o * w0, -sa_o * w0)
        p_cr = pt(z0 + length * (0.16 + 0.08 * h1),
                  ca * crown_r * (0.82 + 0.35 * h2), sa * crown_r * (0.82 + 0.35 * h2))
        p_jet = pt(z0 + length * (0.82 + 0.20 * h2), ca * core_r * 0.32, sa * core_r * 0.32)
        m.face([p_in, p_l, p_cr], c_blade, 2, True, True)
        m.face([p_in, p_cr, p_r], c_blade, 2, True, True)
        m.face([p_l, p_jet, p_cr], c_tip, 2, True, True)
        m.face([p_cr, p_jet, p_r], c_tip, 2, True, True)
    return m


def reticle_image():
    """Load K93D_reticle.png via engine.assets with crisp procedural fallback."""
    global _RETICLE_IMG
    if _RETICLE_IMG is not None:
        return _RETICLE_IMG
    try:
        from engine.assets import load_image
        path = resource_path(os.path.join("assets", "3D", "K93D_reticle.png"))
        img = load_image(path)
        try:
            img = img.convert_alpha()
        except Exception:
            pass
        _RETICLE_IMG = img
        return img
    except Exception:
        pass
    img = pygame.Surface((128, 128), pygame.SRCALPHA)
    pygame.draw.circle(img, (240, 82, 68), (64, 64), 34, 3)
    pygame.draw.circle(img, (255, 190, 165), (64, 64), 4)
    for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
        pygame.draw.line(img, (240, 82, 68),
                         (64 + dx * 28, 64 + dy * 28),
                         (64 + dx * 40, 64 + dy * 40), 3)
    _RETICLE_IMG = img
    return img


def reticle_gl_surface(px, aq):
    key = (px, aq)
    hit = _RETICLE_GL.get(key)
    if hit is not None:
        _RETICLE_GL.move_to_end(key)
        return hit
    img = reticle_image()
    tile = pygame.transform.scale(img, (px, px))
    if aq < 255:
        tile.fill((255, 255, 255, aq), special_flags=pygame.BLEND_RGBA_MULT)
    _RETICLE_GL[key] = tile
    while len(_RETICLE_GL) > 64:
        _RETICLE_GL.popitem(last=False)
    return tile


def gl_rows(r, mesh, tint=VM_TINT):
    """Pre-packed GL float32 rows cached per ``(id(renderer), id(mesh), tint)``."""
    if mesh is None or not mesh.faces:
        return None
    key = (id(r), id(mesh), tint)
    ent = _GL_ROWS_CACHE.get(key)
    if ent is not None:
        _GL_ROWS_CACHE.move_to_end(key)
        return ent
    faces = [(f[0], f[1], f[2], f[3], None, f[4]) for f in mesh.faces]
    try:
        rows = r.pack(mesh.verts, faces, tint=tint, smooth_deg=42.0)
    except TypeError:
        rows = r.pack(mesh.verts, faces, tint=tint)
    if rows is None:
        return None
    ent = (rows, rows[:, 0:3].copy(), rows[:, 6:9].copy())
    _GL_ROWS_CACHE[key] = ent
    while len(_GL_ROWS_CACHE) > 96:
        _GL_ROWS_CACHE.popitem(last=False)
    return ent


def clear_gl_cache():
    _GL_ROWS_CACHE.clear()
