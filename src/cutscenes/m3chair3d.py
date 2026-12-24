"""M3 chair break: the cell from the intro after the charge, and one steel strut.

His cuff chain runs round the strut of the bolted chair, so breaking it is what
frees him. Four takes on one baked set: the pull, the crack, "Finally.", and on
his feet while the rest of the chair gives up behind him. Seekable from the
shot-local ``t``; reads no mission state. The 2D takes in ``cutscenes.chair``
stay as the fallback.
"""
import math
import os
import random

import pygame

from core.config import WIDTH
from cutscenes.cast3d import film_failed
from cutscenes.m3archives3d import BOTTOM, SIZE, TOP, _k, _mix, _prop, _put, _rig
from engine3d import look as _look

SCENES = ("cb_strain", "cb_crack", "cb_grab", "cb_ready")
CHAIR = (-0.65, 1.55)                       # as in m3intro3d, facing -z
STRUT = (-0.23, 1.15)                       # front right arm post, floor to rail
LEG, RAIL = 0.64, 0.665                     # strut length, underside of the arm
KNEEL_Z, SIT_Z, SIT_H = 0.60, 0.10, 0.15    # he faces the chair, +z
BOLTS = ((0, 950), (0, 2050), (0, 3150), (1, 160))   # (shot, ms) each one lets go
CRACK, FALL_MS = 160, 480
STAND = (0.42, 0.0, 0.95)
TAP, DROP = 1000, 1750                      # shot 4: into the palm; the armrest falls
STEEL, WORN, BRIGHT = (92, 92, 86), (70, 58, 44), (176, 178, 168)
_KNEEL = dict(spine=30, head_p=-8, lhip_p=64, lhip_r=9, lkn=146, rhip_p=64, rhip_r=9, rkn=146)
_SIT = dict(spine=-10, head_p=16, lhip_p=112, lhip_r=10, lkn=62, rhip_p=106, rhip_r=12, rkn=44)
_cache = {"set": None, "failed": False, "err": None}


# ------------------------------------------------------------------ acting
def _pull(t):
    """0..1 effort in shot 1: three heaves, each longer than the last."""
    return max(_k(t, a, 260) * (1.0 - _k(t, b, 220)) * g
               for a, b, g in ((350, 1050, 0.6), (1450, 2250, 0.8), (2600, 4600, 1.0)))


def _axis(leg):
    from engine3d import m_apply, m_mul, rot_x, rot_z
    return m_apply(m_mul(rot_x(leg[1]), rot_z(leg[2])), (0.0, 1.0, 0.0))


def leg_at(shot, t):
    """The strut: (centre, pitch, roll), its own +y along the tube."""
    if shot == 0 or (shot == 1 and t < CRACK):
        p = _pull(t) if shot == 0 else 1.0
        give = (2.0 + 5.0 * _k(t, 0, 3600)) * p if shot == 0 else 8.0 + 4.0 * _k(t, 0, CRACK)
        give += 0.5 * p * math.sin(t * 0.055)
        ax = _axis((None, give, 0.0))       # hangs from the rail, foot dragged to him
        return (STRUT[0] - ax[0] * LEG / 2, RAIL - ax[1] * LEG / 2, STRUT[1] - ax[2] * LEG / 2), give, 0.0
    lap = (STRUT[0], 0.47, SIT_Z + 0.42)
    if shot == 1:
        p = _k(t, CRACK, FALL_MS)
        x, y, z = _mix((STRUT[0], 0.36, STRUT[1] - 0.08), lap, p)
        return (x, y + 0.24 * math.sin(math.pi * p), z), 12.0 + 20.0 * p, 74.0 * _k(t, CRACK + 150, FALL_MS)
    if shot == 2:                           # up to eye level, turned once to see the break
        p = _k(t, 350, 750)
        x, y, z = _mix(lap, (STRUT[0], 0.72, SIT_Z + 0.37), p)
        return (x, y, z), 32.0 - 26.0 * p, 74.0 + 18.0 * p
    # Shot 4: gripped by the bolt end, the torn end swings into the left palm.
    hand = _club_hand(t)
    up = 58.0 * (1.0 - _k(t, TAP - 260, 260)) + 7.0 * math.exp(-max(0, t - TAP) / 90.0) * (t >= TAP)
    roll = -(90.0 - up)
    ax = _axis((None, 0.0, roll))
    return tuple(hand[i] + ax[i] * (LEG / 2 - 0.10) for i in range(3)), 0.0, roll


def _club_hand(t):
    return (STAND[0] - 0.17, 1.03 + 0.006 * math.sin(t * 0.002), STAND[2] - 0.34)


def _floor(pose, z, height):
    pose["lift"] = 0.0
    root = _rig("biribel").pose_world(pose, (STRUT[0], 0.0, z), 0.0, rifle_on=False)[2]
    if height is not None:
        pose["lift"] = height - root[1]
    return root[1]


def actor(shot, t):
    """-> (pose, pos, yaw) with both hands solved onto the strut."""
    from engine3d import POSES
    from cutscenes import m6world3d as motion  # lazy: breath, arm IK
    leg = leg_at(shot, t)
    ax = _axis(leg)
    if shot < 3:
        p = 0.0 if shot == 0 else _k(t, CRACK, FALL_MS) if shot == 1 else 1.0
        pose = {k: _KNEEL.get(k, 0) + (_SIT.get(k, 0) - _KNEEL.get(k, 0)) * p for k in {*_KNEEL, *_SIT}}
        z = KNEEL_Z + (SIT_Z - KNEEL_Z) * p
        if shot == 0:
            e = _pull(t)
            pose["spine"] -= 17.0 * e
            pose["head_p"] += 12.0 * e
            pose["head_y"] = 3.0 * e * math.sin(t * 0.05)
        elif shot == 1:
            pose["head_p"] -= 20.0 * math.sin(math.pi * p)
            for hip in ("lhip_p", "rhip_p"):                            # knees tuck, or they plough the floor
                pose[hip] += 32.0 * math.sin(math.pi * p)
            jolt = max(0.0, 1.0 - abs(t - CRACK - FALL_MS) / 130.0)     # the floor arrives
            pose["spine"] += 7.0 * jolt
            pose["head_y"] = -34.0 * _k(t, 1300, 260) * (1.0 - _k(t, 1900, 250))
        else:
            pose["head_p"] = 20.0 - 14.0 * _k(t, 350, 750)
            pose = motion.life_pose(pose, t, amp=1.2, seed=2)
        rest = _floor(dict(_KNEEL), z, None)
        _floor(pose, z, rest + (SIT_H - rest) * p)
        pos, yaw = (STRUT[0], 0.0, z), 0.0
        gap, high = 0.06 + 0.08 * p, 0.17 * (1.0 - p)       # high on the post, then either side of the middle
        a, b = (tuple(leg[0][i] + (high + s * gap) * ax[i] for i in range(3)) for s in (1, -1))
        # The tube ends up lying across him: whichever end is on his left gets that hand.
        grips = (("l", a), ("r", b))
    else:
        pose = motion.life_pose(dict(POSES["stand"], spine=3), t, amp=1.0, seed=2)
        pose["head_p"] = pose.get("head_p", 0) + 9.0 * _k(t, 200, 400) * (1.0 - _k(t, TAP + 80, 420))
        # The crash behind him: the eyes go, the head almost does, neither bothers.
        pose["head_y"] = pose.get("head_y", 0) + 26.0 * _k(t, DROP + 330, 240) * (1.0 - _k(t, DROP + 800, 380))
        pos, yaw = STAND, 180.0
        palm = (STAND[0] + 0.19, 0.985, STAND[2] - 0.34)
        grips = (("r", _club_hand(t)), ("l", palm))
    for side, at in grips:
        pose = motion.reach(_rig("biribel"), pose, side, at, pos, yaw)
    return pose, pos, yaw


# -------------------------------------------------------------------- props
def _leg_mesh(torn):
    from engine3d import Mesh, box
    m = Mesh()
    m.add(box(0.05, LEG - 0.04, 0.05, WORN))
    m.add(box(0.056, 0.05, 0.056, (54, 44, 34), center=(0, -LEG / 2 + 0.09, 0)))
    m.add(box(0.12, 0.022, 0.12, (58, 56, 52), center=(0, -LEG / 2 + 0.011, 0)))
    if torn:                                # bright metal where the weld let go
        for x, z, h in ((-0.016, -0.014, 0.05), (0.014, -0.016, 0.025), (-0.012, 0.016, 0.018), (0.016, 0.014, 0.06)):
            m.add(box(0.02, h, 0.02, BRIGHT, center=(x, LEG / 2 - 0.02 + h / 2, z)))
    else:
        m.add(box(0.05, 0.02, 0.05, WORN, center=(0, LEG / 2 - 0.01, 0)))
    return m


def _bolt():
    from engine3d import Mesh, box
    m = Mesh()
    m.add(box(0.034, 0.016, 0.034, BRIGHT, center=(0, 0.025, 0)))
    m.add(box(0.016, 0.05, 0.016, (130, 130, 122)))
    return m


def _cuff():
    from engine3d import Mesh, box
    m = Mesh()
    for s in (-1, 1):
        m.add(box(0.014, 0.045, 0.13, (150, 152, 148), center=(s * 0.058, 0, 0)))
        m.add(box(0.13, 0.045, 0.014, (128, 130, 126), center=(0, 0, s * 0.058)))
    return m


def _link(flat):
    from engine3d import box
    return box(0.026, 0.034, 0.011, STEEL) if flat else box(0.011, 0.034, 0.026, BRIGHT)


def _arm_mesh():
    """The right armrest, origin at the bolt on the chair back."""
    from engine3d import Mesh, box
    m = Mesh()
    m.add(box(0.26, 0.09, 0.78, (44, 44, 42), center=(0, 0, -0.39)))
    m.add(box(0.27, 0.012, 0.62, (42, 37, 32), center=(0, 0.05, -0.42)))
    return m


def _throw(t, start, vel, floor=0.02, spot=(0.0, 0.0, 0.0)):
    """A dropped scrap: ballistic, two bounces, then it stays where it stopped."""
    s = max(0.0, t - start) / 1000.0
    x, y, z = spot
    vx, vy, vz = vel
    for _ in range(3):
        land = (vy + math.sqrt(vy * vy + 19.6 * max(0.0, y - floor))) / 9.8
        if s <= land:
            return (x + vx * s, y + vy * s - 4.9 * s * s, z + vz * s), True
        x, z, y, s = x + vx * land, z + vz * land, floor, s - land
        vx, vz, vy = vx * 0.45, vz * 0.45, (9.8 * land - vy) * 0.34
    return (x, floor, z), False


# ---------------------------------------------------------------------- set
def _set(r):
    from engine3d import Mesh, box, quad_xz, rot_x, rot_y, rot_z, m_mul
    from cutscenes.m3intro3d import _build_cell
    from cutscenes.ps2mat import mesh as textured

    def bake(m):
        r.bake(textured(m))
    _build_cell(r, breached=True)
    cx, cz = CHAIR
    bake(box(0.64, 0.08, 0.62, (42, 42, 40), center=(cx, 0.48, cz)))
    for dx in (-0.28, 0.28):
        for dz in (-0.26, 0.26):
            bake(box(0.07, 0.48, 0.07, (32, 32, 30), center=(cx + dx, 0.24, cz + dz)))
            bake(box(0.14, 0.04, 0.14, (58, 56, 52), center=(cx + dx, 0.03, cz + dz)))
    bake(box(0.64, 0.96, 0.09, (36, 36, 35), center=(cx, 0.96, cz + 0.28)))
    bake(box(0.46, 0.22, 0.12, (26, 26, 26), center=(cx, 1.32, cz + 0.24)))
    bake(box(0.26, 0.09, 0.78, (44, 44, 42), center=(cx - 0.36, 0.71, cz - 0.13)))
    bake(box(0.08, 0.71, 0.08, (32, 32, 30), center=(cx - 0.42, 0.355, cz - 0.40)))
    # The strap Volkov already cut, still hanging off the back.
    bake(box(0.075, 0.42, 0.02, (34, 38, 40), center=(cx - 0.24, 0.86, cz + 0.22)))
    bake(box(0.075, 0.30, 0.02, (34, 38, 40), center=(cx + 0.24, 0.92, cz + 0.22)))
    # Right wall with Volkov's way in: stepped edges, blocks and a dead door.
    wall, dado, core = (50, 54, 56), (30, 38, 40), (104, 100, 92)
    z0, z1, top = 0.55, 2.25, 2.35
    for a, b in ((-3.0, z0), (z1, 4.4)):
        bake(box(0.20, 3.2, b - a, wall, center=(3.3, 1.6, (a + b) / 2), seg=0.8))
        bake(box(0.06, 0.96, b - a, dado, center=(3.18, 0.48, (a + b) / 2), seg=0.8))
    bake(box(0.20, 3.2 - top, z1 - z0, wall, center=(3.3, (3.2 + top) / 2, (z0 + z1) / 2), seg=0.8))
    rng = random.Random(8)
    for i in range(9):
        y = 0.13 + i * 0.26
        for z, s in ((z0, 1), (z1, -1)):
            w = rng.uniform(0.08, 0.34)
            bake(box(0.22, 0.26, w, core if i % 3 else wall, center=(3.3, y, z + s * w / 2)))
    for i in range(6):
        h = rng.uniform(0.06, 0.26)
        bake(box(0.22, h, 0.29, core if i % 2 else wall, center=(3.3, top - h / 2, z0 + 0.14 + i * 0.285)))
    for i in range(26):
        s = rng.uniform(0.05, 0.20)
        m = Mesh()
        m.add(box(s, s * 0.7, s * 1.2, core if i % 3 else (76, 76, 72)), m=rot_y(rng.uniform(0, 90)),
              t=(3.0 - rng.random() ** 1.7 * 2.0, s * 0.35, rng.uniform(0.3, 2.6)))
        bake(m)
    m = Mesh()
    m.add(box(1.12, 2.1, 0.09, (44, 50, 52)))
    m.add(box(0.56, 0.12, 0.10, (18, 22, 24), center=(0, 0.6, 0)))
    m.add(box(0.05, 0.28, 0.16, (110, 112, 106), center=(0.42, 0.0, 0)))
    out = Mesh()
    out.add(m, m=m_mul(rot_y(68), rot_x(-86)), t=(2.05, 0.14, 1.75))
    bake(out)
    # Corridor behind it, for the alarm to run along.
    bake(quad_xz(3.2, -1.6, 5.4, 4.6, 0.0, (52, 54, 52), seg=0.9))
    bake(box(0.1, 3.0, 6.4, (72, 76, 72), center=(5.3, 1.5, 1.5), seg=0.8))
    bake(box(0.06, 0.12, 6.4, (128, 44, 38), center=(5.23, 1.1, 1.5), seg=0.8))
    r.bake(box(0.12, 0.14, 0.2, (240, 64, 48), center=(5.18, 2.3, 1.1), emissive=True))
    # The one-way glass took it badly. Nobody is sitting behind it any more.
    for a, n in ((12, 0.50), (58, 0.34), (97, 0.40), (141, 0.62), (188, 0.42), (229, 0.36), (281, 0.46), (326, 0.72)):
        c, k = math.cos(math.radians(a)), math.sin(math.radians(a))
        for q, w, bend in ((0.25, 0.5, 0), (0.75, 0.5, 9)):
            m = Mesh()
            m.add(box(n * w, 0.010, 0.006, (112, 134, 140)), m=rot_z(a + bend), t=(-1.62 + c * n * q, 1.92 + k * n * q, 4.094))
            r.bake(m)


def _renderer():
    if _cache["set"] is None:
        from engine3d import Light, Renderer
        r = Renderer(*SIZE, fog=(10, 12, 14), fog_start=5, fog_end=16)
        r.light = Light(direction=(-0.2, 0.9, -0.3), ambient=0.30, diffuse=0.44,
                        sky=0.05, tint=(0.90, 0.96, 1.0))
        r.light_albedo, r.light_gain = True, 2.3
        r.light_cap = 8
        _set(r)
        _cache["set"] = (r, pygame.Surface(SIZE))
    return _cache["set"]


# -------------------------------------------------------------------- draw
def _camera(shot, t):
    if shot == 0:                           # past the strut, up into his face
        p = _k(t, 0, 4000)
        return _mix((1.02, 0.60, 1.98), (0.76, 0.58, 1.82), p), (-0.24, 0.80, 0.84), 62, 0.02 + 0.05 * _pull(t)
    if shot == 1:                           # profile: room to land in
        hit = max(0.0, 1.0 - abs(t - CRACK) / 160.0)
        return (2.15, 0.78, 0.42), (-0.25, 0.54, 0.62), 60, 0.03 + 0.12 * hit
    if shot == 2:
        p = _k(t, 0, 2400)
        return _mix((0.32, 0.86, 1.62), (0.24, 0.86, 1.46), p), (-0.23, 0.74, 0.2), 52, 0.02
    p = _k(t, 0, 3000)
    return _mix((-0.05, 1.30, -2.10), (0.0, 1.34, -1.86), p), (-0.03, 1.25, 1.3), 58, 0.02


def _iron(r, shot, t, state):
    """Cuffs on both wrists; the chain round the strut until there is no strut."""
    from engine3d import Mesh, m_apply
    places, joints, root = _rig("biribel").pose_world(*state, rifle_on=False)
    hands = {}
    for slot, side in ((6, "l"), (12, "r")):
        M = next(pl[2] for pl in places if pl[0] == slot)       # the forearm's own frame
        up, at = m_apply(M, (0.0, 0.085, 0.0)), joints[side + "hand"]
        hands[side] = tuple(at[i] + up[i] for i in range(3))
        ring = Mesh().add(_prop("chair_cuff", _cuff), m=M, t=hands[side])
        r.add_dynamic(ring.verts, [(f[0], f[1], f[2], f[3], None, f[4], *f[5:]) for f in ring.faces])
    held = shot == 0 or (shot == 1 and t < CRACK)
    a, b = hands["l"], hands["r"]
    for i in range(9 if held else 6):
        mesh = _prop("chair_link%d" % (i % 2), lambda: _link(i % 2))
        if held:
            u = i / 8.0
            x, y, z = _mix(a, b, u)
            bow = math.sin(math.pi * u)
            _put(r, mesh, (x + 0.05 * bow, y, z + 0.055 * bow))
        else:                               # three links left on each side, swinging
            x, y, z = a if i < 3 else b
            sway = 0.014 * math.sin(t * 0.006 + i) * (i % 3)
            _put(r, mesh, (x + sway, y - 0.085 - 0.032 * (i % 3), z))


def _scraps(r, shot, t):
    bolt = _prop("chair_bolt", _bolt)
    for i, (when, ms) in enumerate(BOLTS):
        dx, dz = (-0.045 if i % 2 else 0.045), (-0.045 if i < 2 else 0.045)
        home = (STRUT[0] + dx, 0.05, STRUT[1] + dz)
        clock = (shot - when) * 5000 + t
        at, flying = _throw(clock, ms, (0.5 - 0.35 * i, 2.1 + 0.25 * i, -0.35 - 0.2 * i), spot=home) \
            if clock > ms else (home, False)
        spin = (clock - ms) * 1.1 if flying else 90.0 if clock > ms else 0.0
        _put(r, bolt, at, spin * 0.7, spin)
    if shot == 0 or t < CRACK and shot == 1:
        return
    rng = random.Random(21)
    clock = (shot - 1) * 5000 + t
    from engine3d import box
    for i in range(16):
        v = (rng.uniform(-1.3, 1.3), rng.uniform(0.4, 2.4), rng.uniform(-1.5, 0.7))
        at, flying = _throw(clock, CRACK, v, 0.008, (STRUT[0], RAIL, STRUT[1]))
        mesh = _prop("chair_chip%d" % (i % 3), lambda: box(0.012 + 0.006 * (i % 3), 0.010, 0.026,
                                                           (BRIGHT, WORN, STEEL)[i % 3]))
        _put(r, mesh, at, i * 40 + (clock * 0.9 if flying else 0), clock * 1.3 if flying else 0.0)


def _draw(scene, surface, t):
    from engine3d import mouth_flap
    from cutscenes import m6fx3d as fx  # lazy: presentation/camera kit
    shot = SCENES.index(scene)
    r, buf = _renderer()
    eye, target, fov, hand = _camera(shot, t)
    fx.set_cam(r, t, eye, target, fov, hh=hand)
    # The tube survived the blast, barely; the corridor is on alarm.
    clock = shot * 3100 + t
    tube = 0.92 + 0.08 * math.sin(clock * 0.021)
    if clock % 2300 < 90 or 170 < clock % 2300 < 220:
        tube = 0.45
    red = 0.35 + 0.65 * max(0.0, math.sin(clock * 0.0052))
    r.set_lights([
        {"pos": (0.0, 2.75, 1.15), "color": (208, 226, 226), "intensity": (1.15 if shot == 2 else 1.6) * tube, "range": 6.8},
        {"pos": (4.3, 1.9, 1.3), "color": (255, 70, 48), "intensity": 2.0 * red, "range": 5.4},
        {"pos": (2.2, 1.5, 1.2), "color": (255, 86, 60), "intensity": 0.75 * red, "range": 3.6},
        {"pos": (-1.6, 1.7, 3.0), "color": (110, 150, 180), "intensity": 0.7, "range": 3.6},
    ])
    buf.fill((10, 12, 14))
    r.begin()
    _look.scene(r, "film")
    r.add_static()
    pose, pos, yaw = actor(shot, t)
    h = _rig("biribel")
    talk = {0: (250, 1500), 2: (900, 1500), 3: (250, 2100)}.get(shot, (0, 0))
    h.set_expression("stern", mouth_flap(int(t), 3) if talk[0] <= t < talk[1] else 0.0)
    r.add_humanoid(h, pose, pos, yaw, rifle_on=False)
    centre, pitch, roll = leg_at(shot, t)
    torn = shot > 1 or (shot == 1 and t >= CRACK)
    _put(r, _prop("chair_leg%d" % torn, lambda: _leg_mesh(torn)), centre, 0.0, pitch, roll)
    _iron(r, shot, t, (pose, pos, yaw))
    _scraps(r, shot, t)
    # The armrest hangs on for one more shot, then it is just furniture.
    sag = 9.0 * _k(t, CRACK, 200) if shot == 1 else 9.0 if shot > 1 else 0.6 * _pull(t) * math.sin(t * 0.05)
    drop = min(1.0, max(0.0, t - DROP) / 330.0) if shot == 3 else 0.0
    bounce = 5.0 * abs(math.sin((t - DROP) * 0.016)) * math.exp(-(t - DROP - 330) / 150.0) if drop >= 1.0 else 0.0
    _put(r, _prop("chair_arm", _arm_mesh), (CHAIR[0] + 0.36, 0.71 - 0.20 * drop * drop, CHAIR[1] + 0.26),
         0.0, -(sag + 28.0 * drop * drop - bounce))
    # Dust: out of the breach, off the weld, and up from wherever he lands.
    for i in range(7):
        a = (clock * 0.00012 + i / 7.0) % 1.0
        r.add_sprite((2.9 - 2.0 * a, 0.5 + 0.25 * i % 1.6 + 0.3 * a, 0.7 + 0.26 * i),
                     fx.haze((150, 128, 116), 0.7 + 0.5 * a, t=t, seed=i, intensity=0.26 * math.sin(math.pi * a)), layer=2)
    puffs = (((STRUT[0], RAIL, STRUT[1]), 1, CRACK), ((STRUT[0], 0.08, SIT_Z), 1, CRACK + FALL_MS - 60),
             ((CHAIR[0] + 0.36, 0.08, 1.2), 3, DROP + 320))
    for n, (at, when, ms) in enumerate(puffs):
        a = (t - ms) / 900.0
        if shot == when and 0.0 < a < 1.0:
            for i in range(4):
                q = i * 1.57 + n
                r.add_sprite((at[0] + math.cos(q) * 0.30 * a, at[1] + 0.12 * a, at[2] + math.sin(q) * 0.30 * a),
                             fx.haze((158, 150, 134), 0.20 + 0.34 * a, t=t, seed=i + 9 * n,
                                     intensity=0.55 * (1.0 - a)), layer=2)
    r.flush(buf)
    surface.fill((5, 6, 7))
    fx.grade_cine(buf)
    fx.present_crisp(buf, surface.subsurface((0, TOP, WIDTH, BOTTOM - TOP)))


def draw(scene, surface, t):
    """Return False to let the 2D take in cutscenes.chair paint instead."""
    if scene not in SCENES or os.environ.get("ACARISTAN_CUTSCENE3D", "1").strip() == "0" or _cache["failed"]:
        return False
    try:
        _draw(scene, surface, max(0.0, float(t)))
        return True
    except Exception as exc:
        film_failed(_cache, exc, scene)
        return False
