"""M3 vent escape: Biribel crawls the duct, shoves the grate and climbs out.

Two scenes on one baked set (a sheet-metal duct along +z that ends in the
kitchen wall at z = 0). Everything is seekable from the shot-local ``t``; the
only mission state read is whether he already owns a K-9. The 2D takes in m3ops stay as the fallback.
"""
import math
import os

import pygame

from core.config import HEIGHT, SCENE_TOP, WIDTH
from core.state import STATE
from cutscenes.cast3d import humanoid3d, weapon_asset

SCENES = ("vent_shaft", "vent_exit")
TOP, BOTTOM = SCENE_TOP + 6, HEIGHT - 158
SIZE = (int(WIDTH * 0.64), int((BOTTOM - TOP) * 0.64))
_cache = {"renderer": None, "rig": None, "props": {}, "failed": False, "err": None}
_PACKED = {}

# Same prisoner wardrobe as missions.m3.draw3d (see m3staging).
_PRISONER = dict(jacket=(88, 64, 46), pants=(88, 64, 46), vest=None,
                 pouches=False, accent=None, armband=(88, 64, 46), belt=None,
                 buckle=None, cuff=(56, 42, 32), lapel=None, shirt=None)

# Duct section and layout (metres).
HW, H = 0.58, 1.08
START, PANEL = -9.6, 1.2
LOUVRE = (-4.0, -3.0)            # side grille onto the guard corridor
WALL = 0.16                      # kitchen wall thickness, z 0..WALL

# Crawl gait: diagonal pairs, each limb planted for STANCE of a cycle.
STRIDE, STANCE = 0.52, 0.64
KNEE_R, ANKLE_Y, PALM_Y = 0.075, 0.105, 0.075
_LIMBS = {"lhand": 0.0, "rknee": -0.05, "rhand": 0.5, "lknee": 0.45}
_REST = {"hand": 0.56, "knee": 0.0}
SETTLED = 0.09                   # phase (mod 0.5) with all four limbs planted

# vent_shaft cuts, vent_exit beats (ms).
CUT_SIDE, CUT_GRATE = 1900, 3500
PUSH, OPEN, OUT, RISE = 550, 1150, 1050, 2750
SPOT, GRAB, LUNCH = 3750, 4500, 6100     # sees the K-9, lifts it, eyes the lunch
SPEAK = 3000                     # == the timeline's caption_after_ms
SPEED = 0.62                     # m/s along the duct


def _k(t, start, duration):
    p = max(0.0, min(1.0, (t - start) / duration))
    return p * p * (3.0 - 2.0 * p)


def _mix(a, b, p):
    return tuple(x + (y - x) * p for x, y in zip(a, b))


def _rig():
    if _cache["rig"] is None:
        _cache["rig"] = humanoid3d("biribel", **_PRISONER)
    return _cache["rig"]


def limb(name, phase):
    """(z travelled by the body when this limb is mid-stance, lift 0..1)."""
    psi = phase + _LIMBS[name]
    n = math.floor(psi)
    u = psi - n
    base = n + STANCE / 2 - _LIMBS[name]
    if u <= STANCE:
        return base * STRIDE, 0.0
    s = (u - STANCE) / (1.0 - STANCE)
    return (base + s * s * (3 - 2 * s)) * STRIDE, math.sin(math.pi * s)


def _leg(p, B, sc, side, hip, knee):
    """Aim the thigh at ``knee`` and lay the shin back along the floor."""
    from engine3d import m_apply, m_mul, rot_x, rot_z
    sx = -1 if side == "l" else 1
    d = tuple(knee[i] - hip[i] for i in range(3))
    n = math.sqrt(sum(v * v for v in d))
    d = tuple(v / n for v in d)
    loc = tuple(B[i] * d[0] + B[3 + i] * d[1] + B[6 + i] * d[2] for i in range(3))
    P = math.asin(max(-1.0, min(1.0, loc[2])))
    # Near P = 90 the swivel is ill-conditioned and would flare the shin sideways.
    A = max(-0.24, min(0.24, math.atan2(loc[0], -loc[1])))
    p[side + "hip_p"], p[side + "hip_r"] = math.degrees(P), math.degrees(A) * sx
    T = m_mul(B, m_mul(rot_z(math.degrees(A)), rot_x(-math.degrees(P))))
    ty, tz = m_apply(T, (0, 1, 0))[1], m_apply(T, (0, 0, 1))[1]
    knee_y = hip[1] - ty * 0.45 * sc
    # -(ty cos k + tz sin k) * shin = ankle_y - knee_y, taking the folded root
    r, delta = math.hypot(ty, tz), math.atan2(tz, ty)
    c = max(-1.0, min(1.0, (knee_y - ANKLE_Y) / (0.45 * sc * r)))
    k = max(delta + math.acos(c), delta - math.acos(c))
    p[side + "kn"] = max(20.0, min(150.0, math.degrees(k)))


def ground(pose, z, height, x=0.0):
    """Set ``lift`` so the pelvis rides ``height`` above the duct floor."""
    pose["lift"] = 0.0
    root = _rig().pose_world(pose, (x, 0.0, z), 0.0, rifle_on=False)[2]
    pose["lift"] = height - root[1]
    return pose


def crawl(travel, look=0.0):
    """Hands-and-knees cycle after ``travel`` metres -> (pose, x sway, height).

    Knees and palms stay put on the metal while planted; the hips ride the
    arc of the loaded knee, so weight visibly passes from side to side."""
    from engine3d import m_apply, m_mul, rot_x, rot_z
    from engine3d.ik import solve_arm
    h = _rig()
    sc = h._scale
    phase = travel / STRIDE
    s = math.sin(2 * math.pi * (phase - 0.07))       # +1: left hand, right knee loaded
    c2 = math.cos(4 * math.pi * (phase - 0.07))
    sway = 0.022 * s
    p = dict(body_p=62.0, body_r=3.0 * s, spine=15.0 + 1.5 * c2, spine_r=-4.5 * s,
             twist=-6.0 * s, head_p=-45.0 + 3.0 * c2 + look, head_y=5.0 * s,
             lank=78.0, rank=78.0, lsh_p=120, rsh_p=120, lel=20, rel=20)
    B = m_mul(rot_x(p["body_p"]), rot_z(p["body_r"]))
    knees = {}
    for side in "lr":
        at, up = limb(side + "knee", phase)
        knees[side] = (at - travel + _REST["knee"], up)
    # The planted knee nearest under the hip carries the pelvis.
    dz = min((abs(z) for z, up in knees.values() if up == 0.0), default=0.0)
    height = KNEE_R + math.sqrt((0.45 * sc) ** 2 - dz * dz) + 0.035
    for side, sx in (("l", -1), ("r", 1)):
        off, up = knees[side]
        hip = m_apply(B, (0.1 * sx * sc, -0.04 * sc, 0.0))
        hip = (hip[0] + sway, hip[1] + height, hip[2])
        _leg(p, B, sc, side, hip, (0.135 * sx, KNEE_R + 0.055 * up, off))
    root = (sway, height, 0.0)
    for side, sx in (("l", -1), ("r", 1)):
        at, up = limb(side + "hand", phase)
        target = (0.205 * sx, PALM_Y + 0.085 * up, at - travel + _REST["hand"] * sc)
        p = solve_arm(h, p, (sway, 0.0, 0.0), 0.0, side, target,
                      pole=(0.22 * sx, -1.0, -0.25), root=root)
    return p, sway, height


def shaft_travel(t):
    """Body travel in the duct: steady, with a small pull on every hand plant."""
    g = SPEED * t / 1000.0
    return g + 0.30 * STRIDE / (4 * math.pi) * math.sin(4 * math.pi * g / STRIDE)


def shaft_actor(t):
    g = shaft_travel(t)
    # Head drops with the effort in the middle, comes up as the light nears.
    pose, sway, height = crawl(g, look=9.0 * _k(t, 900, 700) - 9.0 * _k(t, 3300, 700))
    z = -4.95 + g
    return ground(pose, z, height, sway), (sway, 0.0, z)


_EXIT_Z = -1.02
_EXIT_CYCLES = 3.0


def grate_angle(t):
    """Hinged at his right; the shove throws it wide and it rattles to rest."""
    u = max(0.0, (t - PUSH) / 1000.0)
    if u <= 0.0:
        return 0.0
    return 112.0 * (1.0 - math.exp(-5.2 * u) * (math.cos(6.0 * u) + 0.8 * math.sin(6.0 * u)))


def _grate_point(t, along=0.80, y=0.42):
    a = math.radians(grate_angle(t))
    r = 2 * HW * along
    return (HW - r * math.cos(a), y, WALL + r * math.sin(a) - 0.04)


def exit_actor(t, armed=True):
    """-> (pose, pos, gun); ``armed`` False when he already carries the K-9."""
    from engine3d import POSES, blend
    from engine3d.ik import solve_arm
    from cutscenes import m6world3d as motion  # lazy: travel easing only
    g0 = SETTLED * STRIDE
    g = g0 + _EXIT_CYCLES * STRIDE * motion.travel(t, OUT, RISE - OUT)
    pose, sway, height = crawl(g, look=-4.0)
    z = _EXIT_Z + g - g0
    pos = (sway, 0.0, z)
    ground(pose, z, height, sway)
    # Left palm to the slats, shove, then back down into the crawl.
    hold = _k(t, 60, 380) * (1.0 - _k(t, PUSH + 130, 380))
    if hold > 0.0:
        h = _rig()
        palm = h.pose_world(pose, pos, 0.0, rifle_on=False)[1]["lhand"]
        reach = solve_arm(h, pose, pos, 0.0, "l",
                          _mix(palm, _grate_point(min(t, PUSH + 130)), hold),
                          pole=(-0.75, -0.8, -0.25), root=(sway, height, z))
        pose = ground(reach, z, height, sway)
    gun = _LEANING
    rise = _k(t, RISE - 80, 850)
    if rise > 0.0:
        # Up onto one knee: a look right, then left, where a guard left his K-9.
        front = _k(t, GRAB + 500, 600)
        scan = 34.0 * _k(t, RISE + 350, 350) - 82.0 * _k(t, SPOT, 420) + 48.0 * front
        dip = 22.0 * _k(t, SPOT + 60, 420) * (1.0 - front)
        if armed:
            # One more look at the lunch. He has not eaten since the arrest.
            lunch = _k(t, LUNCH, 520) * (1.0 - _k(t, LUNCH + 1250, 380))
            scan -= 44.0 * lunch
            dip += 20.0 * lunch
        lean = _k(t, SPOT + 380, GRAB - SPOT - 380) * (1.0 - _k(t, GRAB + 60, 560)) if armed else 0.0
        breath = math.sin(t * 0.0026)
        knee = dict(POSES["kneel"], spine=20 + 0.8 * breath + 6 * lean, spine_r=17 * lean,
                    head_p=-8 + dip, head_y=scan, twist=max(-14.0, scan * 0.22) - 10 * lean,
                    lsh_p=46, lsh_r=4, lel=52, rsh_p=20, rsh_r=16, rel=46)
        if armed and t > SPOT + 200:
            knee, gun = _take_k9(knee, pos, t)
        up = _rig().pose_world(knee, pos, 0.0, rifle_on=False)[2][1]
        pose = blend(pose, knee, rise)
        # The right knee stays down; the left tucks under before its boot lands.
        tuck = math.sin(math.pi * rise)
        pose["lhip_p"] += 36.0 * tuck
        pose["lkn"] += 60.0 * tuck
        ground(pose, z, height + (up - height) * rise, sway)
    return pose, pos, gun if armed else None


# K-9 against the wall, muzzle up: (origin, rifle_p, rifle_y).
_LEANING = ((-0.70, 0.445, WALL + 0.17), -99.0, 0.0)


def _gun_point(gun, local):
    from engine3d import m_apply, m_mul, rot_x, rot_y, v_add
    return v_add(gun[0], m_apply(m_mul(rot_y(gun[2]), rot_x(gun[1])), local))


def _take_k9(knee, pos, t):
    """Left hand takes it by the fore-end, swings it round, right hand closes
    on the grip. The gun leads and both hands follow it, so neither can slip."""
    from engine3d.hold import GRIPS, hold_frame, solve_arm_safe
    h, grips = _rig(), GRIPS["k9"]
    ready, origin, R = hold_frame(h, knee, pos, 0.0, "k9", "ready")
    p = _k(t, GRAB, 720)
    arc = math.sin(math.pi * p)
    at = _mix(_LEANING[0], origin, p)
    gun = ((at[0] - 0.05 * arc, at[1] + 0.05 * arc, at[2] + 0.10 * arc),
           _LEANING[1] + (ready["rifle_p"] - _LEANING[1]) * p, ready["rifle_y"] * p)
    if p >= 1.0:
        return ready, gun
    # The ready hold takes the handguard a little further back: slide there.
    hand = h.pose_world(ready, pos, 0.0, rifle_on=False)[1]["lhand"]
    d = tuple(hand[i] - origin[i] for i in range(3))
    held = tuple(R[i] * d[0] + R[3 + i] * d[1] + R[6 + i] * d[2] for i in range(3))
    for side, grip, near in (("l", _mix(grips["fore"], held, p), _k(t, SPOT + 200, GRAB - SPOT - 200)),
                             ("r", grips["grip"], _k(t, GRAB + 300, 420))):
        if near > 0.0:
            hand = h.pose_world(knee, pos, 0.0, rifle_on=False)[1][side + "hand"]
            knee = solve_arm_safe(h, knee, pos, 0.0, side, _mix(hand, _gun_point(gun, grip), near))
    return knee, gun


# --------------------------------------------------------------------- set
def _slats(m, w, h, col, n=7):
    from engine3d import box, rot_x
    for i in range(n):
        y = h * (i + 0.5) / n
        m.add(box(w, 0.012, 0.062, col), m=rot_x(32), t=(0.0, y, 0.0))


def _grate_mesh():
    """Origin on the hinge line at the floor; the panel runs toward -x."""
    from engine3d import Mesh, box
    m = Mesh()
    frame, slat = (118, 126, 122), (92, 100, 97)
    w = 2 * HW - 0.02
    for y in (0.03, H - 0.03):
        m.add(box(w, 0.06, 0.035, frame, center=(-w / 2, y, 0.0)))
    for x in (-0.03, -w + 0.03):
        m.add(box(0.06, H, 0.035, frame, center=(x, H / 2, 0.0)))
    inner = Mesh()
    _slats(inner, w - 0.1, H - 0.12, slat, n=9)
    m.add(inner, t=(-w / 2, 0.06, 0.0))
    m.add(box(0.025, H - 0.1, 0.02, frame, center=(-w / 2, H / 2, 0.02)))
    for x in (-0.03, -w + 0.03):
        for y in (0.03, H - 0.03):
            m.add(box(0.022, 0.022, 0.012, (46, 50, 49), center=(x, y, 0.022)))
    return m


def _duct(r):
    from engine3d import Mesh, box, rot_x, rot_z
    from engine3d.textures import tex  # lazy: numpy stack
    zinc = [tex("steel", like=c, tint=True) for c in
            ((104, 112, 114), (92, 100, 103), (112, 118, 118))]
    ring, rivet, crease = (134, 142, 142), (166, 172, 168), (124, 132, 133)
    only = {"left": ("right", "front", "back", "top", "bottom"),
            "right": ("left", "front", "back", "top", "bottom"),
            "top": ("bottom", "front", "back", "left", "right"),
            "bottom": ("top", "front", "back", "left", "right")}
    n = int(round(-START / PANEL))
    for i in range(n):
        z0, z = START + i * PANEL, START + (i + 0.5) * PANEL
        col = zinc[i % 3]
        # Single inward faces: the side camera looks in through the near wall.
        r.bake(box(2 * HW, 0.02, PANEL, col, center=(0, -0.01, z), skip=only["top"], seg=0.6))
        r.bake(box(2 * HW, 0.02, PANEL, col, center=(0, H + 0.01, z), skip=only["bottom"], seg=0.6))
        r.bake(box(0.02, H, PANEL, col, center=(-HW - 0.01, H / 2, z), skip=only["right"], seg=0.6))
        lo, hi = max(z0, LOUVRE[0]), min(z0 + PANEL, LOUVRE[1])
        if lo < hi - 1e-6:               # this panel carries the side grille
            for a, b in ((z0, lo), (hi, z0 + PANEL)):
                if b - a > 0.01:
                    r.bake(box(0.02, H, b - a, col, center=(HW + 0.01, H / 2, (a + b) / 2),
                               skip=only["left"]))
            for y0, y1 in ((0.0, 0.24), (0.76, H)):
                r.bake(box(0.02, y1 - y0, hi - lo, col,
                           center=(HW + 0.01, (y0 + y1) / 2, (lo + hi) / 2), skip=only["left"]))
        else:
            r.bake(box(0.02, H, PANEL, col, center=(HW + 0.01, H / 2, z), skip=only["left"], seg=0.6))
            # Pressed cross-break: the diagonal stiffening crease of real duct.
            for a in (1, -1):
                m = Mesh()
                m.add(box(0.008, 0.012, math.hypot(PANEL, H) * 0.86, crease),
                      m=rot_x(a * math.degrees(math.atan2(H, PANEL))), t=(HW - 0.002, H / 2, z))
                r.bake(m)
        # Standing seam between the sheets, with its rivets.
        r.bake(box(2 * HW, 0.026, 0.05, ring, center=(0, H - 0.013, z0)))
        r.bake(box(2 * HW, 0.010, 0.05, ring, center=(0, 0.005, z0)))
        r.bake(box(0.026, H, 0.05, ring, center=(HW - 0.013, H / 2, z0)))
        r.bake(box(0.026, H, 0.05, ring, center=(-HW + 0.013, H / 2, z0),
                   skip=("left", "front", "back")))
        for j in range(5):
            y = H * (j + 0.5) / 5
            r.bake(box(0.012, 0.022, 0.022, rivet, center=(HW - 0.03, y, z0)))
            x = 2 * HW * ((j + 0.5) / 5 - 0.5)
            r.bake(box(0.022, 0.012, 0.022, rivet, center=(x, H - 0.03, z0)))
    # Years of dust pushed into the corners, worn off down the middle.
    for i in range(26):
        z = START + 0.35 + i * 0.36
        side = 1 if (i * 7) % 3 else -1
        w = 0.10 + 0.05 * ((i * 5) % 4)
        r.bake(box(w, 0.004, 0.24 + 0.05 * (i % 3), (72, 71, 64),
                   center=(side * (HW - w / 2 - 0.01), 0.002, z)))
    # Side grille over the lit corridor.
    zc, zw = (LOUVRE[0] + LOUVRE[1]) / 2, LOUVRE[1] - LOUVRE[0]
    for i in range(6):
        m = Mesh()
        m.add(box(0.07, 0.012, zw, (126, 132, 126)), m=rot_z(28), t=(HW + 0.02, 0.29 + i * 0.085, zc))
        r.bake(m)
    for z in LOUVRE:
        r.bake(box(0.04, 0.56, 0.04, ring, center=(HW, 0.5, z)))
    for y in (0.24, 0.76):
        r.bake(box(0.04, 0.04, zw, ring, center=(HW, y, zc)))
    r.bake(box(0.04, 1.6, 6.0, (150, 146, 120), center=(HW + 0.9, 0.5, zc), emissive=True))
    # A sagging cable along the top corner.
    for i in range(int(-START / 0.6)):
        z = START + 0.3 + i * 0.6
        r.bake(box(0.024, 0.024, 0.61, (38, 36, 34),
                   center=(HW - 0.05, H - 0.075 - 0.016 * (i % 2), z)))


_LUNCH_AT = (-0.98, WALL + 0.98)


def _kitchen(r):
    from engine3d import box
    from engine3d.textures import tex  # lazy: numpy stack
    tile = tex("concrete", like=(150, 160, 148), tint=True)
    dado = tex("concrete", like=(96, 126, 114), tint=True)
    floor = tex("concrete", like=(118, 114, 100), tint=True)
    steel = tex("steel", like=(142, 150, 152), tint=True)
    dark, edge = (44, 50, 52), (176, 184, 184)
    r.bake(box(6.4, 0.05, 5.0, floor, center=(0, -0.025, WALL + 2.5), seg=0.8))
    r.bake(box(6.4, 0.05, 5.0, (92, 100, 94), center=(0, 2.85, WALL + 2.5), seg=0.8))
    # Vent wall, built round the opening.
    z = WALL / 2
    for sx in (-1, 1):
        w = 3.2 - HW
        r.bake(box(w, 1.1, WALL, dado, center=(sx * (HW + w / 2), 0.55, z), seg=0.8))
    r.bake(box(2 * HW, 1.1 - H, WALL, dado, center=(0, (1.1 + H) / 2, z)))
    r.bake(box(6.4, 1.75, WALL, tile, center=(0, 1.975, z), seg=0.8))
    r.bake(box(6.4, 0.05, 0.03, (62, 78, 72), center=(0, 1.1, WALL + 0.01), seg=0.8))
    r.bake(box(2 * HW, 0.02, WALL + 0.02, (112, 120, 120), center=(0, -0.008, z)))
    for x in (-HW - 0.035, HW + 0.035):
        r.bake(box(0.07, H + 0.07, 0.03, (124, 132, 128), center=(x, H / 2 + 0.035, WALL + 0.012)))
    r.bake(box(2 * HW + 0.14, 0.07, 0.03, (124, 132, 128), center=(0, H + 0.035, WALL + 0.012)))
    # Grout: 22 cm wall tiles round the opening, 44 cm quarries on the floor.
    grout, gz = (88, 104, 96), WALL + 0.004
    for i in range(12):
        y = 0.22 * (i + 1)
        for x0, x1 in (((-3.2, -HW), (HW, 3.2)) if y < H else ((-3.2, 3.2),)):
            r.bake(box(x1 - x0, 0.014, 0.008, grout, center=((x0 + x1) / 2, y, gz)))
    for i in range(-14, 15):
        x = 0.22 * i
        y0 = H if abs(x) < HW else 0.0
        r.bake(box(0.014, 2.8 - y0, 0.008, grout, center=(x, (2.8 + y0) / 2, gz)))
    for i in range(1, 12):
        r.bake(box(6.4, 0.004, 0.012, (70, 68, 60), center=(0, 0.002, WALL + 0.44 * i)))
    for i in range(-7, 8):
        r.bake(box(0.012, 0.004, 5.0, (70, 68, 60), center=(0.44 * i, 0.002, WALL + 2.5), seg=1.0))
    # Far and side walls (seen past his shoulders through the slats).
    r.bake(box(6.4, 2.85, 0.1, tile, center=(0, 1.42, WALL + 4.9), seg=0.8))
    for sx in (-1, 1):
        r.bake(box(0.1, 2.85, 5.0, tile, center=(sx * 3.2, 1.42, WALL + 2.5), seg=0.8))
    # Prep counters either side of the vent.
    for sx, x0, x1 in ((-1, 0.98, 3.1), (1, 1.30, 3.1)):
        w, x = x1 - x0, sx * (x0 + x1) / 2
        r.bake(box(w, 0.05, 0.68, steel, center=(x, 0.90, WALL + 0.36), seg=0.8))
        r.bake(box(w, 0.012, 0.03, edge, center=(x, 0.915, WALL + 0.70)))
        r.bake(box(w - 0.06, 0.04, 0.6, steel, center=(x, 0.24, WALL + 0.36), seg=0.8))
        for lx in (x0 + 0.04, x1 - 0.04):
            for lz in (0.08, 0.64):
                r.bake(box(0.05, 0.88, 0.05, edge, center=(sx * lx, 0.44, WALL + lz)))
        # Stockpots and trays on the lower shelf, crockery on top.
        for i in range(3):
            px = sx * (x0 + 0.32 + i * 0.58)
            hgt = 0.22 + 0.07 * ((i + (sx > 0)) % 3)
            r.bake(box(0.36, hgt, 0.36, steel, center=(px, 0.26 + hgt / 2, WALL + 0.36)))
            r.bake(box(0.40, 0.025, 0.40, edge, center=(px, 0.27 + hgt, WALL + 0.36)))
            r.bake(box(0.07, 0.03, 0.03, dark, center=(px, 0.30 + hgt, WALL + 0.36)))
        for j in range(4):
            r.bake(box(0.30, 0.018, 0.30, (188, 188, 176),
                       center=(sx * (x0 + 0.42), 0.935 + j * 0.022, WALL + 0.34)))
    r.bake(box(0.34, 0.30, 0.34, steel, center=(-2.1, 1.075, WALL + 0.36)))
    r.bake(box(0.38, 0.03, 0.38, edge, center=(-2.1, 1.235, WALL + 0.36)))
    # Wall rail with hanging pans and ladles, centred over the vent.
    r.bake(box(3.4, 0.03, 0.03, edge, center=(0, 1.78, WALL + 0.10)))
    for i, x in enumerate((-1.45, -1.05, -0.62, -0.25, 0.2, 0.62, 1.05, 1.45)):
        r.bake(box(0.018, 0.24, 0.018, dark, center=(x, 1.66, WALL + 0.10)))
        if i % 3 == 2:
            r.bake(box(0.09, 0.07, 0.07, steel, center=(x, 1.50, WALL + 0.12)))
        else:
            s = 0.24 + 0.05 * (i % 2)
            r.bake(box(s, s, 0.05, (72, 76, 76), center=(x, 1.54 - s / 2, WALL + 0.10)))
            r.bake(box(s - 0.05, s - 0.05, 0.01, (104, 110, 110), center=(x, 1.54 - s / 2, WALL + 0.13)))
    # Island and shelf at the far side: what the slats look out on.
    r.bake(box(2.6, 0.06, 0.8, steel, center=(0.7, 0.92, WALL + 3.4), seg=0.8))
    r.bake(box(2.5, 0.86, 0.7, (84, 92, 92), center=(0.7, 0.46, WALL + 3.4), seg=0.8))
    r.bake(box(4.6, 0.05, 0.34, steel, center=(0, 1.62, WALL + 4.66), seg=0.8))
    for i in range(9):
        hgt = 0.16 + 0.05 * (i * 5 % 4)
        r.bake(box(0.30, hgt, 0.26, (120, 128, 126) if i % 2 else (96, 82, 60),
                   center=(-2.0 + i * 0.5, 1.645 + hgt / 2, WALL + 4.66)))
    # A guard's break, abandoned when the alarm went: crate, mug, one bite gone.
    x, z = _LUNCH_AT
    r.bake(box(0.42, 0.40, 0.42, tex("crate", like=(126, 92, 56), tint=True), center=(x, 0.20, z)))
    for dy in (0.05, 0.35):
        r.bake(box(0.44, 0.05, 0.44, (98, 70, 42), center=(x, dy, z)))
    r.bake(box(0.24, 0.012, 0.20, (206, 206, 194), center=(x + 0.05, 0.408, z + 0.06)))
    for dy, col in ((0.426, (196, 150, 88)), (0.446, (186, 74, 62)), (0.458, (112, 146, 70)),
                    (0.478, (206, 160, 96))):
        thick = 0.026 if col[1] in (150, 160) else 0.012
        r.bake(box(0.10, thick, 0.11, col, center=(x + 0.08, dy, z + 0.06)))
        r.bake(box(0.05, thick, 0.06, col, center=(x + 0.005, dy, z + 0.085)))
    r.bake(box(0.075, 0.10, 0.075, (176, 52, 44), center=(x - 0.12, 0.455, z - 0.08)))
    r.bake(box(0.055, 0.004, 0.055, (52, 32, 20), center=(x - 0.12, 0.507, z - 0.08)))
    r.bake(box(0.02, 0.06, 0.03, (176, 52, 44), center=(x - 0.165, 0.455, z - 0.08)))
    # Floor drain and the two fluorescent battens.
    r.bake(box(0.36, 0.008, 0.36, dark, center=(-0.95, 0.004, WALL + 1.35)))
    for i in range(5):
        r.bake(box(0.32, 0.012, 0.03, (110, 116, 112), center=(-0.95, 0.006, WALL + 1.22 + i * 0.065)))
    for z in (1.5, 3.6):
        r.bake(box(1.5, 0.08, 0.24, (70, 78, 76), center=(0, 2.78, WALL + z)))
        r.bake(box(1.36, 0.03, 0.15, (226, 238, 214), center=(0, 2.73, WALL + z), emissive=True))


def _renderer():
    if _cache["renderer"] is None:
        from engine3d import Light, Renderer
        r = Renderer(*SIZE, fog=(7, 9, 10), fog_start=4.5, fog_end=13)
        r.light = Light(direction=(-0.3, 0.9, 0.4), ambient=0.34, diffuse=0.30,
                        sky=0.04, tint=(0.94, 0.99, 1.0))
        r.light_albedo = True
        _duct(r)
        _kitchen(r)
        _cache["renderer"] = (r, pygame.Surface(SIZE))
    return _cache["renderer"]


def _lights(t, kitchen):
    near = _k(t, OUT, 1500) if kitchen else 0.0       # ease the key as he nears the lamp
    pulse = 0.5 + 0.5 * math.sin(t * 0.0042)          # the cell-block alarm behind him
    hum = 1.0 + 0.03 * math.sin(t * 0.021)
    lights = [
        # Kitchen fluorescents through the grate: his key light, barred by slats.
        {"kind": "spot", "pos": (0.10, 0.86, 2.3), "dir": (-0.02, -0.10, -1.0), "cone": 0.86,
         "color": (222, 230, 204), "intensity": (2.4 - 1.7 * near) * hum, "range": 9.5, "shadow": True},
        {"pos": (0.0, 0.5, START + 0.8), "color": (214, 42, 30),
         "intensity": 0.5 + 1.1 * pulse, "range": 6.5},
    ]
    if kitchen:
        lights += [
            {"kind": "spot", "pos": (0.5, 2.7, 1.9), "dir": (-0.18, -1.0, -0.42), "cone": 0.55,
             "color": (226, 232, 214), "intensity": 1.05 * hum, "range": 6.5, "shadow": True},
            {"pos": (0.0, 2.3, 3.6), "color": (206, 224, 200), "intensity": 0.9, "range": 5.0},
            {"pos": (-1.9, 1.5, 2.2), "color": (232, 190, 132), "intensity": 0.55, "range": 3.6},
        ]
    else:
        zc = (LOUVRE[0] + LOUVRE[1]) / 2
        lights += [
            {"kind": "spot", "pos": (HW + 0.85, 0.98, zc), "dir": (-1.0, -0.52, 0.0), "cone": 0.66,
             "color": (246, 208, 138), "intensity": 2.6, "range": 3.4, "shadow": True},
            {"pos": (0.0, 1.6, 2.2), "color": (206, 224, 200), "intensity": 1.0, "range": 4.0},
            # Cool bounce off the near sheets, so the shadow side keeps its shape.
            {"pos": (-HW + 0.05, 0.85, zc + 0.9), "color": (120, 150, 176), "intensity": 0.8, "range": 3.6},
        ]
    return lights


def _camera(scene, t, z):
    """-> (eye, target, fov, handheld)"""
    if scene == SCENES[0]:
        if t < CUT_SIDE:                  # backing away in front of his face
            p = _k(t, 0, CUT_SIDE)
            return (-0.24, 0.40, z + 2.25 - 0.15 * p), (0.04, 0.50, z + 0.4), 74, 0.08
        if t < CUT_GRATE:                 # beside him through the open near wall
            return (-1.75, 0.55, z + 0.55), (0.0, 0.46, z + 0.28), 76, 0.04
        # Waiting low behind the grate: he crawls out of the dark into the bars.
        p = _k(t, CUT_GRATE, 1900)
        return (0.26, 0.42, -0.02), (-0.03, 0.50 + 0.10 * p, -1.4), 78, 0.05
    p = _k(t, OUT, 2300)
    return (_mix((-0.75, 0.62, 2.55), (-1.15, 0.95, 3.35), p),
            _mix((0.05, 0.52, 0.1), (0.10, 0.74, 0.45), p), 66, 0.05)


def _k9():
    if "k9" not in _cache["props"]:
        from engine3d import Mesh, os12_mesh
        src = weapon_asset("k93d")[0] or os12_mesh()
        # The pale receiver burns out under the battens: take it down to steel.
        _cache["props"]["k9"] = Mesh(src.verts, [
            (f[0], tuple(int(c * 0.58) for c in f[1]), *f[2:]) for f in src.faces])
    return _cache["props"]["k9"]


def _draw(scene, surface, t):
    from engine3d import mouth_flap
    from cutscenes import m6fx3d as fx  # lazy: presentation/camera kit
    from game import topdown3d as td
    r, buf = _renderer()
    shaft = scene == SCENES[0]
    # The grant follows the film (flow._start_comms_phase), so this still reads
    # what he crawled in with.
    pose, pos, gun = (*shaft_actor(t), None) if shaft else \
        exit_actor(t, armed=not getattr(STATE, "k9_unlocked", False))
    r.set_lights(_lights(t, not shaft))
    eye, target, fov, hand = _camera(scene, t, pos[2])
    fx.set_cam(r, t, eye, target, fov, hh=hand)
    buf.fill((7, 9, 10))
    r.begin()
    r.add_static()
    if "grate" not in _cache["props"]:
        _cache["props"]["grate"] = _grate_mesh()
    td.put(r, _cache["props"]["grate"], (HW - 0.01, 0.0, WALL + 0.03),
           yaw=0.0 if shaft else grate_angle(t), cache=_PACKED, static=False)
    h = _rig()
    talk = not shaft and SPEAK <= t < SPEAK + 3200
    h.set_expression("stern", mouth_flap(int(t), 3) if talk else 0.0)
    r.add_humanoid(h, pose, pos, 0.0, rifle_on=False)
    if gun is not None:
        td.put(r, _k9(), gun[0], yaw=gun[2], pitch=gun[1], cache=_PACKED, static=False)
    if not shaft:                         # the coffee is still hot
        for i in range(3):
            age = (t * 0.00035 + i / 3.0) % 1.0
            r.add_sprite((_LUNCH_AT[0] - 0.12 + 0.02 * math.sin(age * 7 + i), 0.53 + 0.20 * age,
                          _LUNCH_AT[1] - 0.08),
                         fx.haze((196, 206, 198), 0.035 + 0.045 * age, t=t, seed=i,
                                 intensity=0.55 * math.sin(math.pi * age)), layer=2)
    r.flush(buf)
    surface.fill((4, 5, 6))
    fx.grade_cine(buf)
    fx.present_crisp(buf, surface.subsurface((0, TOP, WIDTH, BOTTOM - TOP)))


def draw(scene, surface, t):
    """Return False to let the 2D take in m3ops paint instead."""
    if scene not in SCENES or os.environ.get("ACARISTAN_CUTSCENE3D", "1").strip() == "0":
        return False
    if _cache["failed"]:
        return False
    try:
        _draw(scene, surface, max(0.0, float(t)))
        return True
    except Exception as exc:
        from cutscenes.cast3d import film_failed
        film_failed(_cache, exc, scene)
        return False
