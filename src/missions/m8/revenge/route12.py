"""Mission 8 Revenge - the rebuilt Route 12: toll plaza, road and sign gantry.

World frame is Mission 2's (north = +z): barrier row at z 6, gantry at z 57.
The catwalk, Vasile's spot and the ladder sit exactly where ``set3d`` has
them, so scenes staged there can move over without re-animating.

The set is packed into live-lit chunks, so one number ``k`` moves the whole
place from first light (0.0) to sun-up (1.0).  ``frame`` opens a frame,
``present`` closes it, ``World`` is what a body can stand on and bump into.
"""
import math
import random
from functools import lru_cache

import pygame

from engine.collision import BoxWorld, MeshCollider, box_xz_h, slide_capsule
from engine3d import Light, Mesh, box, look as _look, m_mul, quad_xz, rot_x, rot_y, rot_z
from . import route12_props as P
from .route12_props import T, bar, letters

RES = (640, 448)
CATWALK_Y = 6.76
CATWALK_Z = 57.1
DECK_X = (-13.0, 9.6)
DECK_D = 1.4
VASILE_AT = (3.6, CATWALK_Y, CATWALK_Z - 0.1)
NEST_AT = (3.7, CATWALK_Y + 0.02, 58.35)       # the hooded sniper, prone on the widened deck
NEST = (1.4, 57.8, 5.6, 59.3)
LADDER_X = 8.7
LADDER_Z = CATWALK_Z - DECK_D / 2.0 - 0.15
LADDER_RAIL_HW = 0.22
LADDER_TOP_Y = CATWALK_Y + 1.0
LADDER_RUNG_YS = tuple(0.30 + 0.32 * i for i in range(int((CATWALK_Y + 0.6 - 0.30) / 0.32) + 1))

START_AT = (-3.0, 0.0, 4.4)                    # behind the barrier row
STAIN_AT = (-2.0, 8.3)                         # where the squad's friend fell in Mission 2
RADIO_AT = (6.7, 9.0)
ROAD_HW = 14.0
ROAD_Z = (-236.0, 150.0)
BARRIER_Z = 6.0
FLYOVER_Z = -150.0                             # the farm bridge at the fog line, seen from the gantry
BARRIERS = ((-9.6, -6.6), (-6.6, -3.6), (-3.6, -0.6), (2.6, 5.6), (5.6, 8.6))
BOOTHS = (-10.5, -3.5, 3.5, 10.5)
PLAZA_Z = -3.6
CANOPY_Y = 5.95
SUN_AZ = math.atan2(-0.30, 0.95)               # radians from north; it rises left of the gantry
LAMP_ZS = tuple(range(-206, 146, 22))
CARS = (((-9.0, 14.0), 18, True), ((4.5, 21.0), -24, True), ((-3.0, 30.0), 70, True),
        ((10.0, 34.0), 8, False), ((-10.5, 42.0), -12, True), ((6.4, 45.0), 30, True),
        ((-6.0, -16.0), 4, False), ((8.5, -20.0), -6, True))
# the big signs: x, width, lettering, pasted CLOSED notice; and where each one ends up (x, y, z, yaw, tip, roll)
SIGNS = ((-8.2, 7.6, (("ROUTE 12", 0.58, 0.78, None), ("KIM KIM BORDER", -0.56, 0.44, None)), True),
         (0.6, 6.2, (("CAPITAL", 0.52, 0.68, "up"), ("CURFEW 20-06", -0.62, 0.40, None)), False),
         (7.9, 5.8, (("VALEA SEACA", 0.52, 0.46, "right"), ("LAST EXIT", -0.56, 0.46, None)), False))
SIGNS_AT = (9.35, 57.96)                       # height and z they hang at
SIGNS_LAY = ((-7.6, 0.40, 50.2, 9.0, 86.0, 0.0), (-0.4, 0.30, 63.4, -14.0, 90.0, 0.0), (11.3, 1.66, 61.9, 7.0, 17.0, -9.0))
JUNCTION_AT = (-2.2, 5.85, 56.45)
FLOODS = ((-10.0, 6.30, 56.25), (-4.5, 6.30, 56.25), (5.6, 6.30, 56.25))

BODY_R, BODY_H = 0.32, 1.9
STEP_H = 0.26                                  # kerbs a man walks up without thinking
_cache = {}

# The sunrise: first light, the red minute, sun-up.  The last row meets the
# chase's own dawn (cutscenes.m7world3d LOOKS["dawn"]).
_DAY = (
    (0.0, dict(fog=(62, 70, 92), top=(12, 18, 40), mid=(38, 48, 80), bot=(86, 94, 120), glow=(96, 58, 44), amb=0.42, dif=0.26, sky=0.16,
               tint=(0.78, 0.88, 1.08), cloud=(34, 40, 62), rim=(112, 92, 108), shadow=0.34, el=-5.0)),
    (0.5, dict(fog=(122, 86, 94), top=(30, 38, 78), mid=(98, 72, 104), bot=(166, 100, 98), glow=(120, 58, 18), amb=0.50, dif=0.60, sky=0.14,
               tint=(1.04, 0.88, 0.88), cloud=(66, 50, 82), rim=(238, 116, 82), shadow=0.44, el=1.6)),
    (1.0, dict(fog=(186, 158, 146), top=(74, 112, 158), mid=(134, 150, 172), bot=(200, 164, 146), glow=(52, 24, -14), amb=0.56, dif=0.84, sky=0.14,
               tint=(1.08, 0.95, 0.80), cloud=(150, 134, 150), rim=(255, 218, 172), shadow=0.50, el=8.5)),
)


@lru_cache(64)
def _day(step):
    k = step / 48.0
    for (ka, a), (kb, b) in zip(_DAY[:-1], _DAY[1:]):
        if k <= kb:
            u = (k - ka) / (kb - ka)
            mix = lambda p, q: p + (q - p) * u
            return {n: tuple(mix(p, q) for p, q in zip(a[n], b[n])) if isinstance(a[n], tuple) else mix(a[n], b[n])
                    for n in a}
    return dict(_DAY[-1][1])


def _rgb(c):
    return tuple(int(v) for v in c)


# -- building -----------------------------------------------------------------

class _Site:
    """Meshes of the set sorted by the state that shows them."""

    def __init__(self):
        self.groups = {}
        self.solids = []                        # (x0, z0, x1, z1, height)
        self.turned = []                        # the ones parked askew, as placed colliders

    def add(self, mesh, x=0.0, z=0.0, yaw=0.0, y=0.0, group="set", m=None):
        turn = rot_y(yaw) if m is None else m_mul(rot_y(yaw), m)
        self.groups.setdefault(group, Mesh()).add(mesh, turn, (x, y, z))

    def mains(self, mesh, x=0.0, z=0.0, yaw=0.0, y=0.0):
        """Something on the road's own supply: lit, and the same with the power cut."""
        self.add(mesh, x, z, yaw, y, group="power_on")
        dead = Mesh()
        dead.verts = mesh.verts
        dead.faces = [(f[0], tuple(int(c * 0.22) for c in f[1]), f[2], f[3], False) if f[4] else f for f in mesh.faces]
        self.add(dead, x, z, yaw, y, group="power_off")

    def solid(self, x, z, w, d, h, yaw=0.0):
        """Block a footprint.  One that is turned keeps its true angle, so a
        car parked askew does not claim the road beside it."""
        q = yaw % 90.0
        if min(q, 90.0 - q) < 3.0:
            if round(yaw / 90.0) % 2:
                w, d = d, w
            self.solids.append((x - w / 2, z - d / 2, x + w / 2, z + d / 2, h))
        else:
            v = [(sx * w / 2, y, sz * d / 2) for y in (0.0, h) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            f = [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)] + [(4, 5, 6, 7)]
            self.turned.append(MeshCollider(v, f).at(x, 0.0, z, yaw))


def _worn(m, rng, x0, z0, x1, z1, col, y=0.011, cell=0.5, keep=0.86):
    """Road paint with pieces missing, cut on a pixel grid along z."""
    z = z0
    while z < z1 - 1e-6:
        zn = min(z1, z + cell)
        if rng.random() < keep:
            inset = 0.0 if rng.random() < 0.7 else (x1 - x0) * rng.choice((0.25, 0.5))
            side = rng.random() < 0.5
            m.add(quad_xz(x0 + (inset if side else 0.0), z, x1 - (0.0 if side else inset), zn, y, col, layer=1))
        z = zn


def _pool_of_rain(rng, x, z, r):
    """A puddle: pixel-edged, dark, with a thin wet rim."""
    m = Mesh()
    cell = 0.16
    waves = [(rng.uniform(0, math.tau), f, rng.uniform(0.06, 0.16)) for f in (2, 3, 5)]
    wet, deep = T("pavement", (34, 36, 42)), T("pavement", (22, 25, 32))
    n = int(r * 1.5 / cell)
    for j in range(-n, n + 1):
        for tone, scale, y in ((wet, 1.18, 0.008), (deep, 1.0, 0.010)):
            row = []
            for i in range(-2 * n, 2 * n + 1):
                a, d = math.atan2(j, i * 0.55), math.hypot(i * 0.55, j) * cell
                if d < r * scale * (0.85 + sum(k * math.sin(a * f + p) for p, f, k in waves)):
                    row.append(i)
            if row:
                m.add(quad_xz(x + row[0] * cell, z + j * cell, x + (row[-1] + 1) * cell, z + (j + 1) * cell, y, tone, layer=1))
    return m


def _road(s, rng):
    a, b = T("pavement", (52, 54, 59)), T("pavement", (47, 49, 54))
    pick = lambda i, j: a if (i * 7 + j * 3) % 5 else b
    s.add(quad_xz(-ROAD_HW, -48, ROAD_HW, 72, 0.0, a, seg=4.0, colfn=pick))
    s.add(quad_xz(-ROAD_HW, ROAD_Z[0], ROAD_HW, -48, 0.0, a, seg=9.0, colfn=pick))
    s.add(quad_xz(-ROAD_HW, 72, ROAD_HW, ROAD_Z[1], 0.0, a, seg=9.0, colfn=pick))
    s.add(quad_xz(-ROAD_HW, ROAD_Z[1], ROAD_HW, 260, -0.01, b, seg=30.0))
    m = Mesh()
    white, yellow = T("concrete", (186, 184, 174)), T("concrete", (184, 142, 58))
    for lx in (-7.0, 0.0, 7.0):
        z = ROAD_Z[0] if lx else -42.0
        while z < ROAD_Z[1]:
            near = -40 < z < 70
            if not -11 < z < 6.5:
                _worn(m, rng, lx - 0.08, z, lx + 0.08, z + 3.0, white, cell=0.5 if near else 3.0, keep=0.82 if near else 1.0)
            z += 9.0
    for ex in (-13.35, 13.35):
        _worn(m, rng, ex - 0.09, -48, ex + 0.09, 72, yellow, cell=1.0, keep=0.90)
        for z0, z1 in ((ROAD_Z[0], -48), (72, ROAD_Z[1])):
            m.add(quad_xz(ex - 0.09, z0, ex + 0.09, z1, 0.011, yellow, layer=1, seg=12.0))
    for x0, x1 in ((-12.9, -11.4), (-9.6, -4.4), (-2.6, 2.6), (4.4, 9.6), (11.4, 12.9)):      # stop line per lane
        _worn(m, rng, x0, 2.4, x1, 2.8, white, cell=0.4, keep=1.0)
    for i in range(9):                                                                       # rumble bars before the plaza
        m.add(quad_xz(-13.0, -30.0 + i * 1.4, 13.0, -29.75 + i * 1.4, 0.011, white, layer=1, seg=6.5))
    for x, z, w, d in ((-8.2, 11.0, 3.4, 5.2), (3.4, 27.0, 2.4, 8.0), (-1.2, 38.0, 4.6, 3.2), (9.2, 25.0, 2.0, 6.4),
                       (-11.2, 25.0, 2.6, 3.6), (6.0, -14.0, 5.2, 3.0), (-3.0, -24.0, 2.6, 8.0)):  # repairs, no two alike
        m.add(quad_xz(x - w / 2, z - d / 2, x + w / 2, z + d / 2, 0.006, T("pavement", (38, 40, 45)), layer=1, seg=3.0))
        for e in (-1, 1):
            m.add(quad_xz(x + e * w / 2 - 0.05, z - d / 2, x + e * w / 2 + 0.05, z + d / 2, 0.009, (26, 27, 31), layer=1, seg=3.0))
    for n in range(26):                                                                      # cracks: broken pixel lines
        x, z = rng.uniform(-13, 13), rng.uniform(-36, 60)
        along = rng.random() < 0.4
        for _ in range(rng.randint(5, 14)):
            ln = rng.uniform(0.16, 0.5)
            dx, dz = (0.045, ln) if along else (ln, 0.045)
            m.add(quad_xz(x, z, x + dx, z + dz, 0.012, (27, 28, 32), layer=1))
            x, z = x + (rng.choice((-0.09, 0.0, 0.09)) if along else dx), z + (dz if along else rng.choice((-0.09, 0.0, 0.09)))
    for x0, z0, bend, ln in ((-1.9, 12.0, 0.9, 13.0), (-0.4, 12.0, 0.9, 13.0), (5.4, 31.0, -1.4, 9.0), (6.8, 31.0, -1.4, 9.0)):
        for i in range(int(ln / 0.4)):                                                       # tyre marks of the ambush
            u = i * 0.4 / ln
            x = x0 + bend * u * u * 2.0
            m.add(quad_xz(x - 0.10, z0 + i * 0.4, x + 0.10, z0 + i * 0.4 + 0.42, 0.013, (30, 30, 34), layer=1))
    s.add(m)
    for x, z, r in ((-5.4, 10.6, 1.0), (1.4, 14.4, 1.25), (7.6, 12.6, 0.75), (-11.4, 18.6, 0.9), (2.6, 33.6, 1.35), (-6.8, 25.4, 1.1),
                    (-0.6, 43.4, 1.0), (10.8, 40.6, 0.8), (-4.6, 50.6, 1.3), (5.0, 52.4, 0.9), (0.6, 3.6, 0.7), (-9.6, 34.6, 0.7),
                    (4.6, -12.0, 1.1), (-7.0, -26.0, 1.3), (1.4, -40.0, 1.2)):
        s.add(_pool_of_rain(rng, x, z, r))
    # gravel shoulders, then the ditch grass
    grav = T("m7_gravel", (92, 88, 80))
    for side in (-1, 1):
        lo, hi = sorted((side * ROAD_HW, side * 19.0))
        s.add(quad_xz(lo, ROAD_Z[0], hi, ROAD_Z[1], -0.02, grav, seg=10.0))
        for z0, z1 in ((-46, -14), (-13, 5), (11, 47), (62, 150), (-232, -46)):
            n = max(1, round((z1 - z0) / 16.0))
            for i in range(n):
                ln = (z1 - z0) / n
                hit = side < 0 and z0 == 11 and i == 1
                ends = (i == 0, i == n - 1) if side > 0 else (i == n - 1, i == 0)
                s.add(P.guardrail(ln, 0.85 if hit else 0.0, ends), side * 14.35, z0 + (i + 0.5) * ln, 0.0 if side > 0 else 180.0)
            s.solid(side * 14.40, (z0 + z1) / 2, 0.30, z1 - z0, 0.8)


def _plaza(s):
    kerb = T("concrete", P.CONCRETE_D)
    for i, x in enumerate(BOOTHS):
        s.add(P.cbox(1.62, 0.22, 11.4, 0.05, kerb), x, -3.1, y=0.11)
        s.solid(x, -3.1, 1.62, 11.4, 0.22)
        s.mains(P.booth(i + 1, dark=(i == 2)), x, PLAZA_Z, y=0.20)
        s.solid(x, PLAZA_Z, 1.44, 2.70, 2.7)
        for z in (-7.7, -1.75):
            s.add(P.canopy_column(CANOPY_Y - 0.2), x, z, y=0.2)
            s.solid(x, z, 0.60, 0.60, 6.0)
        # crash cushion: three barrels strapped on the island's nose
        for j in range(3):
            s.add(P.lathe([(0.27, 0.0), (0.28, 0.03), (0.28, 0.30), (0.28, 0.60), (0.28, 0.86), (0.25, 0.90)], 10,
                          [P.HAZ_K, P.HAZ_Y, P.HAZ_K, P.HAZ_Y, P.HAZ_K]), x + (j - 1) * 0.50, -9.2 - 0.32 * (j == 1))
        s.solid(x, -9.3, 1.6, 0.9, 0.9)
    s.mains(P.canopy(30.0, 10.6, CANOPY_Y), 0.0, -3.2)
    for x, go in ((-7.0, False), (0.0, True), (7.0, False)):
        s.mains(P.lane_light(go), x, -8.30, y=CANOPY_Y - 0.52)
    for x, ang, snap in ((-10.0, 0.0, None), (-3.0, 0.0, 1.5), (4.0, 0.0, None), (11.0, 62.0, None)):
        s.add(P.boom(ang, length=5.4 if x < 10 else 2.6, snapped=snap), x, 0.6)
        s.solid(x, 0.6, 0.42, 0.42, 1.2)
        if not snap and x < 10:
            s.solid(x + 2.9, 0.4, 5.4, 0.12, 1.05)
    for x, z, down in ((-1.2, 3.2, False), (3.2, 3.4, False), (1.9, 4.5, True), (-12.8, 4.2, False), (9.6, 5.2, False), (12.4, 6.3, True),
                       (-10.6, 6.3, False)):
        s.add(P.cone(down), x, z, yaw=x * 53)
    s.add(P.price_board(), -16.2, -13.0, yaw=8)
    s.add(P.notice_board(), 16.8, -16.0, yaw=-10)


def _approach(s):
    """The empty half of the road, where Bodi's tractor comes from: a planted
    median, the last warnings, and the cars that turned out to be slower."""
    m = Mesh()
    kerb, soil = T("concrete", P.CONCRETE), T("m7_grass", (72, 74, 50))
    z0, z1 = ROAD_Z[0], -46.0
    m.add(quad_xz(-0.95, z0, 0.95, z1, 0.15, soil, seg=8.0))
    for x in (-1.05, 1.05):
        m.add(box(0.24, 0.20, z1 - z0, kerb, center=(x, 0.10, (z0 + z1) / 2), seg=6.0))
    s.add(m)
    s.add(P.cbox(2.34, 0.20, 1.2, 0.05, kerb), 0.0, z1 + 0.3, y=0.10)
    s.solid(0.0, (z0 + z1) / 2, 2.3, z1 - z0 + 1.6, 0.2)
    for i, z in enumerate(range(int(z0) + 6, int(z1), 12)):
        s.add(P.post(0, 0, 0.045, 0.0, 0.95, (196, 192, 180), 6), 0.0, z, y=0.15)
        s.add(box(0.10, 0.10, 0.05, (214, 92, 40), center=(0, 0.86, -0.045), emissive=True), 0.0, z, y=0.15)
        if i % 2:
            s.add(P.grass(700 + i, 30, 0.75), 0.0, z + 5.0, y=0.15)
    for x, z, yaw, w, lines in ((-17.0, -62.0, 6, 4.6, (("CHECKPOINT 12", 0.42, 0.34, None), ("STOP ENGINE", -0.34, 0.26, None))),
                                (17.2, -104.0, -6, 4.4, (("ROUTE 12", 0.42, 0.40, None), ("NO STOPPING", -0.36, 0.28, None))),
                                (-17.0, -168.0, 6, 5.0, (("VALEA SEACA", 0.42, 0.36, None), ("BEHIND YOU", -0.36, 0.28, None)))):
        s.add(P.sign_panel(w, lines, h=1.9), x, z, yaw=yaw, y=3.2)
        for sx in (-w / 2 + 0.5, w / 2 - 0.5):
            s.add(P.post(0, 0, 0.07, 0.0, 4.1, T("steel", P.STEEL), 8), x + sx, z + 0.16)
    for x, z, yaw, seed in ((-11.6, -58.0, 12, 81), (10.9, -92.0, -8, 0), (11.4, -140.0, 6, 83), (-11.2, -186.0, 176, 0)):
        s.add(P.wreck(seed) if seed else P.car((110, 104, 92)), x, z, yaw=yaw)
        s.solid(x, z, 1.95, 4.15, 1.4, yaw)


def _barrier_row(s):
    for i, (x0, x1) in enumerate(BARRIERS):
        s.add(P.jersey(x1 - x0, seed=11 + i, shot=(3, 7, 11, 6, 2)[i]), (x0 + x1) / 2, BARRIER_Z)
        s.solid((x0 + x1) / 2, BARRIER_Z, x1 - x0, 0.62, 0.82)
    s.add(P.stain(0.74, 4), *STAIN_AT, yaw=24)
    for i, (dx, dz) in enumerate(((-0.52, 0.92), (-0.34, 1.04), (-0.66, 1.08))):
        s.add(P.grave_candle(lit=(i == 0)), STAIN_AT[0] + dx, STAIN_AT[1] + dz)
    s.add(P.field_radio(), RADIO_AT[0], RADIO_AT[1], yaw=26)
    s.add(P.debris(5, 14, 1.6), -5.0, 7.4)
    s.add(P.debris(9, 10, 1.1), 3.6, 7.1)


def _tower_ladder(s):
    m = Mesh()
    col = T("steel", (108, 104, 92))
    for sx in (-LADDER_RAIL_HW, LADDER_RAIL_HW):
        m.add(box(0.05, LADDER_TOP_Y, 0.06, col, center=(LADDER_X + sx, LADDER_TOP_Y / 2, LADDER_Z), seg=2.0))
        for y in (2.2, 4.6):                                    # stand-offs back to the girder's hangers
            m.add(bar((LADDER_X + sx, y, LADDER_Z), (LADDER_X + sx, y, CATWALK_Z - 0.55), 0.04, col=P.STEEL_D))
    for sx in (-0.30, 0.30):
        m.add(box(0.07, 5.2, 0.07, T("steel", P.STEEL_D), center=(LADDER_X + sx, 2.6, CATWALK_Z - 0.55), seg=2.6))
    for y in LADDER_RUNG_YS:
        m.add(P.post(0, 0, 0.018, -LADDER_RAIL_HW, LADDER_RAIL_HW, col, 6), rot_z(90.0), (LADDER_X, y, LADDER_Z))
    s.add(m)
    plate = Mesh()                                              # the warning nobody read
    plate.add(box(0.62, 0.42, 0.02, P.HAZ_Y))
    plate.add(letters("STAFF", 0, 0.08, -0.014, 0.11, P.HAZ_K))
    plate.add(letters("ONLY", 0, -0.09, -0.014, 0.11, P.HAZ_K))
    s.add(plate, 9.62, 56.38, y=1.75)


def _gantry(s):
    zc = CATWALK_Z
    y_top = CATWALK_Y - 0.10
    s.add(P.tower(y_top - 0.12, 1.1, 1.3), -15.6, zc)
    s.solid(-15.6, zc, 1.9, 2.1, 7.0)
    s.add(P.tower(y_top - 0.12, 0.9, 1.3), 10.35, zc, y=0.10)
    s.solid(10.35, zc, 1.6, 2.1, 7.0)
    island = T("concrete", P.CONCRETE)
    s.add(P.cbox(4.0, 0.12, 9.0, 0.04, island), 9.6, 56.6, y=0.06)
    s.solid(9.6, 56.6, 4.0, 9.0, 0.12)
    m = Mesh()
    for i in range(8):                                          # hatching on the divider
        m.add(quad_xz(7.75, 52.35 + i * 1.06, 11.45, 52.72 + i * 1.06, 0.127, P.HAZ_Y, layer=1, seg=2.0))
    s.add(m)
    s.add(P.truss(-15.9, 14.2, 5.15, y_top - 0.09, zc - 0.55, zc + 0.55))
    deck = T("steel", (88, 92, 98))
    s.add(box(DECK_X[1] - DECK_X[0], 0.06, DECK_D, deck, center=((DECK_X[0] + DECK_X[1]) / 2, CATWALK_Y - 0.03, zc), seg=1.4))
    for z in (zc - DECK_D / 2, zc + DECK_D / 2):
        s.add(box(DECK_X[1] - DECK_X[0], 0.16, 0.06, T("steel", P.STEEL_D), center=((DECK_X[0] + DECK_X[1]) / 2, CATWALK_Y - 0.09, z), seg=3.0))
    # the widened bay north of the deck: Vasile's seat for two
    x0, z0, x1, z1 = NEST
    s.add(box(x1 - x0, 0.06, z1 - z0, deck, center=((x0 + x1) / 2, CATWALK_Y - 0.03, (z0 + z1) / 2), seg=1.5))
    for x in (x0 + 0.1, (x0 + x1) / 2, x1 - 0.1):
        s.add(bar((x, CATWALK_Y - 0.08, z1 - 0.1), (x, 5.35, zc + 0.6), 0.08, col=P.STEEL_D))
    south, north = zc - DECK_D / 2 + 0.03, zc + DECK_D / 2 - 0.03
    s.add(P.rail_run(DECK_X[0], LADDER_X - 0.34, CATWALK_Y, south, posts=15))
    s.add(P.rail_run(LADDER_X + 0.34, DECK_X[1], CATWALK_Y, south))
    s.add(P.rail_run(DECK_X[0], x0, CATWALK_Y, north))
    s.add(P.rail_run(x1, DECK_X[1], CATWALK_Y, north))
    s.add(P.rail_run(x0, x1, CATWALK_Y, z1 - 0.03))
    for x, za, zb in ((DECK_X[0], south, north), (DECK_X[1], south, north), (x0, north, z1), (x1, north, z1)):
        s.add(P.rail_run(0.0, zb - za, 0.0, 0.0), x, zb, yaw=90, y=CATWALK_Y)
    _tower_ladder(s)
    for i, (x, y, z) in enumerate(FLOODS):
        s.add(P.floodlight(True), x, z, y=y, group=f"flood{i}_on")
        s.add(P.floodlight(False), x, z, y=y, group=f"flood{i}_off")
    s.add(P.junction_box(), JUNCTION_AT[0], JUNCTION_AT[2], y=JUNCTION_AT[1])
    for xa, xb in ((-10.0, -4.5), (-4.5, -2.2), (-2.2, 5.6)):   # flood cable, strapped and sagging
        for i in range(6):
            ua, ub = i / 6.0, (i + 1) / 6.0
            sag = lambda u: 6.32 - 0.20 * math.sin(math.pi * u)
            s.add(bar((xa + (xb - xa) * ua, sag(ua), 56.42), (xa + (xb - xa) * ub, sag(ub), 56.42), 0.025, col=(22, 22, 24)))
    # sandbag parapet on the nest's rail
    s.add(P.sandbag_wall(1.7, rows=3, seed=7), 4.75, 58.95, y=CATWALK_Y)
    st = T("steel", P.STEEL_D)
    for i, (x, w, lines, closed) in enumerate(SIGNS):
        panel = P.sign_panel(w, lines, closed)
        s.add(panel, x, 57.96, y=9.35, group="signs_up")
        for sx in (-w / 2 + 0.7, w / 2 - 0.7):
            s.add(box(0.14, 4.4, 0.14, st, center=(x + sx, 8.45, 58.12)), group="signs_up")
            s.add(bar((x + sx, 6.60, 57.75), (x + sx, 6.60, 58.16), 0.12, col=P.STEEL_D))
            bend = (0.34, 0.18, 0.26)[i]                        # what is left standing once they come down
            torn = 7.12 + 0.16 * ((i + (sx > 0)) % 3)
            s.add(box(0.14, torn - 6.25, 0.14, st, center=(x + sx, (torn + 6.25) / 2, 58.12)), group="signs_down")
            s.add(bar((x + sx, torn - 0.03, 58.12), (x + sx + 0.05, torn + 0.24, 58.12 - bend), 0.12, col=P.STEEL_D), group="signs_down")
            s.add(bar((x + sx + 0.05, torn + 0.24, 58.12 - bend), (x + sx + 0.03, torn + 0.27, 58.08 - bend * 1.35), 0.025, col=(118, 112, 104)), group="signs_down")
            s.add(box(0.34, 0.03, 0.34, st, center=(x + sx, CATWALK_Y + 0.02, 58.12)))
        # two flat on the road with their posts torn off under them, one dropped on a corner against the tower
        lay = SIGNS_LAY[i]
        fallen = Mesh().add(panel)
        for sx in (-w / 2 + 0.7, w / 2 - 0.7) if i < 2 else ():
            fallen.add(box(0.14, 3.1 + 0.5 * (sx > 0), 0.14, st, center=(sx, -0.75 - 0.25 * (sx > 0), 0.17)))
        s.add(fallen, lay[0], lay[2], yaw=lay[3], y=lay[1], group="signs_lay", m=m_mul(rot_x(lay[4]), rot_z(lay[5])))


def _asset(name):
    from game.render3d_bridge import load_mesh_asset  # lazy: asset registry
    verts, faces = load_mesh_asset(name)
    m = Mesh()
    m.verts = [tuple(v) for v in verts]
    m.faces = [(tuple(f[0]), tuple(f[1]), 2, True, False) for f in faces]
    return m


def _wrecks(s, rng):
    paint = ((96, 104, 106), (118, 104, 78), (82, 50, 44))
    for i, ((x, z), yaw, burned) in enumerate(CARS):
        s.add(P.wreck(60 + i) if burned else P.car(paint[i % 3], i), x, z, yaw=yaw)
        s.solid(x, z, 1.95, 4.15, 1.4, yaw)
        if burned:
            s.add(P.stain(2.1, 40 + i, cell=0.22), x, z, yaw=yaw)
    truck = _asset("truck_m7")
    for x, z, yaw in ((-11.6, 63.5, 78), (12.9, 66.0, 97)):      # the Guard's roadblock behind the bridge
        s.add(truck, x, z, yaw=yaw)
        s.solid(x, z, 6.1, 2.6, 3.4, yaw)
    for x, z, yaw, ln, seed in ((-6.9, 54.4, 4, 3.4, 3), (4.4, 55.0, -5, 2.8, 5), (-11.6, 30.2, 8, 2.8, 8), (12.0, 46.0, -80, 2.2, 6)):
        s.add(P.sandbag_wall(ln, rows=6, seed=seed), x, z, yaw=yaw)
        s.solid(x, z, ln, 0.62, 0.98, yaw)
    for x, z, yaw, seed in ((-8.4, 22.6, 12, 31), (0.6, 25.6, -8, 32), (9.0, 28.6, 84, 33), (-6.4, 37.4, -16, 34), (2.4, 40.6, 6, 35),
                            (-12.2, 48.2, 90, 36)):
        s.add(P.jersey(2.6, seed=seed, shot=2), x, z, yaw=yaw)
        s.solid(x, z, 2.6, 0.62, 0.82, yaw)
    crate, barrel = _asset("ammo_crate"), _asset("barrel")
    for x, z, yaw, y in ((-8.8, 55.6, 12, 0.0), (-8.0, 55.5, -6, 0.0), (-8.5, 55.55, 4, 0.46), (5.4, 55.9, 80, 0.0)):
        s.add(crate, x, z, yaw=yaw, y=y)
    s.solid(-8.4, 55.55, 1.7, 0.6, 0.9)
    for x, z in ((-13.0, 54.0), (-12.3, 54.5), (13.0, 54.2)):
        s.add(barrel, x, z, yaw=rng.uniform(0, 360))
        s.solid(x, z, 0.62, 0.62, 0.9)


def _control_post(s):
    """The Guard's two-storey control post in the east yard."""
    wall, wall_d = T("stucco", (148, 142, 128)), T("stucco", (104, 100, 92))
    conc, steel, dark = T("concrete", P.CONCRETE_D), T("steel", P.STEEL_D), (24, 28, 36)
    w, d, h = 12.0, 16.0, 6.6
    m = Mesh()
    m.add(box(w, h, d, wall, center=(0, h / 2, 0), seg=2.6))
    m.add(P.cbox(w + 0.3, 0.9, d + 0.3, 0.05, wall_d, center=(0, 0.45, 0)))
    m.add(P.cbox(w + 0.26, 0.22, d + 0.26, 0.05, conc, center=(0, 3.42, 0)))
    for z in (-d / 2 + 0.1, d / 2 - 0.1):
        m.add(box(w + 0.3, 0.7, 0.24, conc, center=(0, h + 0.35, z), seg=3.0))
    for x in (-w / 2 + 0.1, w / 2 - 0.1):
        m.add(box(0.24, 0.7, d + 0.3, conc, center=(x, h + 0.35, 0), seg=3.0))
    def window(q, lit, blind):
        q.add(box(0.12, 1.5, 2.1, steel, center=(0.0, 0, 0)))
        q.add(box(0.05, 1.28, 1.88, (222, 184, 112) if lit else dark, center=(-0.06, 0, 0), emissive=lit))
        for z in (-0.32, 0.32):
            q.add(box(0.06, 1.28, 0.06, steel, center=(-0.08, 0, z)))
        for i in range(blind):
            q.add(box(0.03, 0.055, 1.86, (120, 112, 92), center=(-0.10, 0.60 - i * 0.11, 0)))
        q.add(P.cbox(0.34, 0.09, 2.3, 0.02, conc, center=(-0.12, -0.80, 0)))
    for i, z in enumerate((-5.6, -2.0, 1.6, 5.2)):
        for y, lit in ((1.95, i in (0, 3)), (5.0, i == 1)):
            if y < 3 and i == 2:
                continue
            q = Mesh()
            window(q, lit, (3, 7, 0, 5)[(i + (y > 3)) % 4])
            m.add(q, t=(-w / 2 - 0.02, y, z))
    for x in (-3.6, 0.0, 3.6):
        for y, lit in ((1.95, x == 0.0), (5.0, False)):
            q = Mesh()
            window(q, lit, 4 if x else 1)
            m.add(q, rot_y(-90.0), (x, y, -d / 2 - 0.02))
    m.add(box(0.14, 2.3, 1.2, (70, 40, 34), center=(-w / 2 - 0.03, 1.15, 1.6)))
    m.add(P.cbox(1.5, 0.16, 2.0, 0.03, conc, center=(-w / 2 - 0.7, 0.08, 1.6)))
    m.add(P.cbox(1.3, 0.12, 2.2, 0.03, T("metal_rib", (110, 40, 34)), center=(-w / 2 - 0.65, 2.72, 1.6)))
    m.add(box(0.05, 0.62, 3.9, (28, 30, 34), center=(-w / 2 - 0.05, 3.98, 1.6)))
    q = letters("CHECKPOINT 12", 0, 0, 0, 0.30, (220, 214, 190))
    m.add(q, rot_y(90.0), (-w / 2 - 0.09, 3.98, 1.6))
    for x, z in ((-2.4, -3.6), (1.8, 2.4)):
        m.add(P.cbox(1.7, 1.0, 1.4, 0.05, T("steel", (120, 124, 124)), center=(x, h + 0.75, z)))
        m.add(P.lathe([(0.46, 0.0), (0.46, 0.05)], 12, (28, 30, 34), x, z, h + 1.25))
    m.add(P.tower(6.0, 0.5, 0.5), t=(-4.0, h, 5.6))
    m.add(box(0.05, 3.0, 0.05, steel, center=(-4.0, h + 7.4, 5.6)))
    m.add(box(0.18, 0.18, 0.18, (240, 48, 38), center=(-4.0, h + 8.95, 5.6), emissive=True))
    m.add(P.lathe([(0.10, 0.0), (0.55, 0.22), (0.72, 0.46)], 12, T("steel", (150, 150, 146))), m_mul(rot_y(200), rot_x(62)), (3.8, h + 1.0, -6.0))
    s.add(m, 29.0, 34.0)
    s.solid(29.0, 34.0, 12.3, 16.3, 7.0)


def _yard(s, rng):
    s.add(quad_xz(19.0, -6.0, 42.0, 52.0, -0.01, T("concrete", (86, 84, 80)), seg=6.0))
    _control_post(s)
    from game import tanker3d  # lazy: Mission 2's tanker, after its fire
    s.add(tanker3d.build_wreck(8.0, 3.0, weathered=True, embers=False, seed=3), 20.4, 17.4, yaw=98)
    s.add(P.stain(3.4, 77, cell=0.30), 20.4, 17.4)
    s.solid(20.4, 17.4, 8.0, 3.0, 2.6, 98)
    s.add(P.booth(5), 21.0, 7.0, yaw=90)
    s.solid(21.0, 7.0, 2.7, 1.5, 2.7)
    wall = T("concrete", P.CONCRETE)
    for i in range(19):                                         # precast wall, one panel shoved out
        z = -4.4 + i * 3.02
        lean = 9.0 if i == 6 else 0.0
        s.add(box(0.18, 2.5, 2.92, wall, center=(0, 1.25, 0)), 42.0, z, m=rot_z(lean))
        s.add(P.cbox(0.34, 2.8, 0.30, 0.03, T("concrete", P.CONCRETE_D), center=(0, 1.4, 0)), 42.0, z - 1.51)
    crate = _asset("ammo_crate")
    for x, z, yaw in ((17.6, 27.0, 20), (18.5, 27.4, -10), (17.4, 38.6, 76)):
        s.add(crate, x, z, yaw=yaw)


def _wire(m, a, b, sag, n=6):
    pt = lambda u: (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u - sag * 4 * u * (1 - u), a[2] + (b[2] - a[2]) * u)
    for i in range(n):
        m.add(bar(pt(i / n), pt((i + 1) / n), 0.05, col=(28, 29, 34)))


def _country(s, rng):
    from cutscenes import m7world3d as W7, m7palette3d as P7  # lazy: Valea Seaca's trees and farms
    grass = [T("m7_grass", c) for c in ((66, 72, 50), (60, 67, 48))]
    for side in (-1, 1):
        lo, hi = sorted((side * 19.0, side * 170.0))
        s.add(quad_xz(lo, ROAD_Z[0] - 20, hi, 262, -0.06, grass[0], seg=26.0, colfn=lambda i, j: grass[(i + j) % 2]))
    kinds = [T("m7_stubble", W7._v(W7.STUBBLE, -30)), T("m7_furrow", W7._v(P7.TRACK_D, -22)), T("m7_grass", W7._v(W7.GRASS, -28))]
    for side in (-1, 1):
        z = -240.0
        while z < 150.0:
            z1 = z + rng.uniform(30, 52)
            x = 26.0
            while x < 150.0:
                x1 = x + rng.uniform(26, 46)
                yard = side > 0 and x < 46 and z1 > -10 and z < 60
                if rng.random() < 0.80 and not yard:
                    lo, hi = sorted((side * x, side * (x1 - 0.8)))
                    s.add(quad_xz(lo, z, hi, z1 - 0.8, -0.045, rng.choice(kinds), seg=16.0))
                x = x1
            z = z1
    for z0, z1, seed in ((-232, -150, 3), (-140, -60, 5), (-52, 36, 12), (46, 128, 14)):
        s.add(P.hedge(-21.5, z0, z1, seed))
    for z0, z1, seed in ((-232, -128, 4), (-116, -18, 6), (60, 130, 19)):
        s.add(P.hedge(22.0, z0, z1, seed))
    for i in range(150):
        side = rng.choice((-1, 1))
        z = rng.uniform(-60, 90) if i < 110 else rng.uniform(-230, 145)
        if side > 0 and -8 < z < 54:
            side = -1
        s.add(P.grass(300 + i), side * rng.uniform(15.6, 20.5), z)
    wires = Mesh()
    prev = None
    for z in range(-226, 140, 30):
        s.add(W7._pole(), -18.4, z)
        if prev is not None and not prev < FLYOVER_Z < z:       # the line goes under the farm bridge's bank
            for dx in (-0.7, 0.7):
                _wire(wires, (-18.4 + dx, W7.POLE_H, prev), (-18.4 + dx, W7.POLE_H, z), 0.55)
        prev = z
    s.add(wires)
    leafy = lambda i: P.broadleaf(40 + i, 4.6 + (i * 7) % 5 * 0.7)
    road, none = s, _Site()
    for i, z in enumerate(range(-232, 138, 9)):
        s = none if abs(z - FLYOVER_Z) < 10.0 else road         # no tree through the farm bridge
        if i % 3 == 0 and not 40 < z < 92:                      # keep the sun and the bridge's west view open
            s.add(P.poplar(10 + i, rng.uniform(10.5, 15.0)), -25.0 - rng.uniform(0, 5), z)
        if i % 2 == 0:
            s.add(leafy(i), -28.0 - rng.uniform(0, 16), z + rng.uniform(-3, 3), yaw=rng.uniform(0, 360))
        if i % 3 == 1:
            s.add(leafy(i + 50), -56.0 - rng.uniform(0, 34), z, yaw=rng.uniform(0, 360))
        if z < -14 or z > 58:
            if i % 2:
                s.add(leafy(i + 100), 26.0 + rng.uniform(0, 18), z + rng.uniform(-3, 3), yaw=rng.uniform(0, 360))
        if i % 3 == 2:
            s.add(P.poplar(200 + i, rng.uniform(11, 15.5)), 47.0 + rng.uniform(0, 9), z)
    s = road
    for mk, x, z, yaw in ((W7.house(lit=True), -54, 18, 82), (W7.barn(), -64, 34, 90), (W7._farm_silo(), -56, 42, 0), (W7.shed(), -48, 4, 90),
                          (W7.house(), 62, 14, -95), (W7._landscape_water_tower(), 58, 78, 0), (W7.barn(), 60, -74, -80),
                          (W7.house(), -46, -118, 96), (W7.shed(), -40, -134, 70), (W7.house(lit=True), 48, -168, -84), (W7.hay(3), -34, 12, 20),
                          (W7.hay(4), -38, 24, 130), (W7.hay(2), -36, -96, 60), (W7.hay(3), 40, -120, 10)):
        s.add(mk, x, z, yaw=yaw)
    conc, conc_d = T("concrete", (108, 105, 100)), T("concrete", (84, 82, 78))
    m = Mesh()                                                  # the overpass Mission 2 looked at
    m.add(box(112, 1.6, 9, conc, center=(0, 7.4, 120), seg=8, cols={"front": conc_d}))
    m.add(box(112, 0.9, 0.4, conc, center=(0, 8.6, 115.7), seg=8))
    for x in (-48, -34, -20, -6, 6, 20, 34, 48):
        m.add(P.lathe([(0.8, 0.0), (0.8, 6.0), (1.3, 6.6)], 10, conc_d, x, 120))
    earth = T("stucco", (80, 82, 56))
    for e in (-1, 1):                                           # it comes down to the plain on an earth bank
        m.add(box(1.4, 8.2, 10.4, conc_d, center=(e * 55.6, 4.1, 120)))
        a0, a1, b0, b1 = (e * 55, 8.2, 115), (e * 55, 8.2, 125), (e * 104, 0.0, 115), (e * 104, 0.0, 125)
        f0, f1 = (e * 52, -0.2, 102), (e * 52, -0.2, 138)
        m.face([a0, a1, b1, b0], conc_d, 2, True)
        m.face([f0, a0, b0], earth, 2, True)
        m.face([f1, a1, b1], earth, 2, True)
        m.face([f0, a0, (e * 55, 0.0, 115)], earth, 2, True)
    s.add(m)
    far = Mesh()                                                # the capital's first blocks, low in the haze; open where the sun rises
    for i in range(46):
        x = -190 + i * 8.6 + rng.uniform(-2, 2)
        z = 196 + rng.uniform(0, 26)
        if abs(math.atan2(x, z) - SUN_AZ) < 0.12:
            continue
        h, w = rng.uniform(4, 9) + (rng.uniform(5, 13) if x > 6 else 0.0), rng.uniform(6, 12)
        far.add(box(w, h, w, (58, 58, 66), center=(x, h / 2, z), skip=("bottom",)))
        if rng.random() < 0.35:
            far.add(box(0.5, rng.uniform(2, 5), 0.5, (50, 50, 58), center=(x + w * 0.2, h + 1.6, z)))
        for _ in range(rng.randint(0, 3)):
            far.add(box(0.8, 0.6, 0.1, (222, 176, 104), center=(x + rng.uniform(-w / 2 + 1, w / 2 - 1), rng.uniform(1.5, h - 1), z - w / 2 - 0.08),
                        emissive=True))
    s.add(far)
    for side in (-1, 1):
        for i, z in enumerate((-190.0, -70.0, 50.0, 170.0)):
            s.add(P.ridge(5 + i * 3 + side, 150.0, 21.0 + 4 * (i % 3), side), side * (138 + 9 * (i % 2)), z)


def _flyover(s):
    """A farm road over Route 12.  Whatever comes up the road comes out from under it."""
    conc, conc_d, stain = T("concrete", (74, 70, 68)), T("concrete", (60, 57, 56)), T("concrete", (42, 40, 40))     # soot-dark: it has to read through haze
    m = Mesh()
    m.add(box(56, 1.3, 9, conc, center=(0, 6.45, 0), seg=7, cols={"front": conc_d}))
    m.add(box(56, 0.12, 8.6, stain, center=(0, 5.76, 0), seg=7))
    for z in (-4.35, 4.35):
        m.add(box(56, 0.75, 0.3, conc, center=(0, 7.45, z), seg=7))
    for x, w in ((-16.6, 1.1), (0.0, 0.9), (16.6, 1.1)):
        for z in (-2.7, 2.7):
            m.add(P.cbox(w, 5.2, 1.1, 0.06, conc_d, center=(x, 2.6, z)))
        m.add(P.cbox(w + 0.5, 0.6, 7.6, 0.06, conc, center=(x, 5.45, 0)))
    earth = T("m7_grass", (74, 78, 52))
    for e in (-1, 1):                                           # earth banks down to the fields
        m.add(box(1.2, 7.1, 9.4, conc_d, center=(e * 27.6, 3.5, 0), seg=4))
        a0, a1, b0, b1 = (e * 28, 7.1, -4.5), (e * 28, 7.1, 4.5), (e * 84, -0.1, -4.5), (e * 84, -0.1, 4.5)
        f0, f1 = (e * 26, -0.1, -15.0), (e * 26, -0.1, 15.0)
        for pts in ([a0, a1, b1, b0], [f0, a0, b0], [f1, a1, b1], [f0, a0, (e * 27, 0.0, -4.5)], [f1, a1, (e * 27, 0.0, 4.5)]):
            m.face(pts, earth, 2, True)
    plate = Mesh()
    plate.add(box(1.7, 0.72, 0.03, P.HAZ_Y))
    plate.add(letters("4.8 M", 0, 0, -0.022, 0.40, P.HAZ_K))
    for x in (-6.5, 6.5):
        m.add(plate, rot_y(180.0), (x, 6.45, 4.54))
    s.add(m, 0.0, FLYOVER_Z)


def _beyond(s):
    """The way the convoy comes: the same road and fields, on past where the haze
    closes, so no lens finds the edge of the map."""
    from cutscenes import m7world3d as W7, m7palette3d as P7  # lazy: see _country
    rng = random.Random(77)
    z0, z1, end = -640.0, ROAD_Z[0], -440.0
    a, b = T("pavement", (52, 54, 59)), T("pavement", (47, 49, 54))
    s.add(quad_xz(-ROAD_HW, z0, ROAD_HW, z1, 0.0, a, seg=14.0, colfn=lambda i, j: a if (i * 7 + j * 3) % 5 else b))
    grass = [T("m7_grass", c) for c in ((66, 72, 50), (60, 67, 48))]
    kinds = [T("m7_stubble", W7._v(W7.STUBBLE, -30)), T("m7_furrow", W7._v(P7.TRACK_D, -22)), T("m7_grass", W7._v(W7.GRASS, -28))]
    m = Mesh()
    white, yellow, kerb = T("concrete", (186, 184, 174)), T("concrete", (184, 142, 58)), T("concrete", P.CONCRETE)
    m.add(quad_xz(-0.95, z0, 0.95, z1, 0.15, T("m7_grass", (72, 74, 50)), seg=14.0))
    for x in (-1.05, 1.05):
        m.add(box(0.24, 0.20, z1 - z0, kerb, center=(x, 0.10, (z0 + z1) / 2), seg=14.0))
    for x in (-13.35, 13.35):
        m.add(quad_xz(x - 0.09, z0, x + 0.09, z1, 0.011, yellow, layer=1, seg=14.0))
    z = ROAD_Z[0] - 9.0
    while z > end:
        for x in (-7.0, 7.0):
            m.add(quad_xz(x - 0.08, z, x + 0.08, z + 3.0, 0.011, white, layer=1))
        z -= 9.0
    for side in (-1, 1):
        lo, hi = sorted((side * ROAD_HW, side * 19.0))
        m.add(quad_xz(lo, z0, hi, z1, -0.02, T("m7_gravel", (92, 88, 80)), seg=14.0))
        lo, hi = sorted((side * 19.0, side * 330.0))
        m.add(quad_xz(lo, z0, hi, z1 - 20, -0.06, grass[0], seg=40.0, colfn=lambda i, j: grass[(i + j) % 2]))
        lo, hi = sorted((side * 170.0, side * 330.0))           # and out past the fields beside the plaza
        m.add(quad_xz(lo, z1 - 20, hi, 262, -0.06, grass[0], seg=40.0, colfn=lambda i, j: grass[(i + j) % 2]))
        z = end
        while z < z1 - 8:
            zn = min(z1 - 4, z + rng.uniform(34, 56))
            x = 26.0
            while x < 150.0:
                xn = x + rng.uniform(30, 50)
                if rng.random() < 0.8:
                    lo, hi = sorted((side * x, side * (xn - 0.8)))
                    m.add(quad_xz(lo, z, hi, zn - 0.8, -0.045, rng.choice(kinds), seg=25.0))
                x = xn
            z = zn
        for i in range(12):
            s.add(P.guardrail(16.0, 0.0, (i == 11, False) if side > 0 else (False, i == 11)), side * 14.35, z1 - 8 - 16 * i, 0.0 if side > 0 else 180.0)
        s.add(P.hedge(side * 21.8, end, z1 - 6, 40 + side))
        for i, z in enumerate(range(int(end), int(z1), 11)):
            if i % 3 == 0:
                s.add(P.poplar(400 + i, rng.uniform(10.5, 15.0)), side * rng.uniform(25, 31), z)
            else:
                s.add(P.broadleaf(420 + i, rng.uniform(4.6, 7.0)), side * rng.uniform(27, 60), z + rng.uniform(-3, 3), yaw=rng.uniform(0, 360))
    for z in range(int(end), int(z1), 30):
        s.add(W7._pole(), -18.4, z)
    for mk, x, z, yaw in ((W7.house(lit=True), -44, -262, 84), (W7.barn(), -60, -286, 96), (W7._farm_silo(), -52, -300, 0), (W7.house(), 46, -318, -88)):
        s.add(mk, x, z, yaw=yaw)
    s.add(m)


def _build(s):
    rng = random.Random(1212)
    _road(s, rng)
    _plaza(s)
    _approach(s)
    _barrier_row(s)
    _gantry(s)
    _wrecks(s, rng)
    _yard(s, rng)
    _country(s, rng)
    _flyover(s)
    _beyond(s)
    for z in LAMP_ZS:
        for side in (-1, 1):
            if side > 0 and z == 58:
                continue
            for on in (True, False):
                s.add(P.lamp_post(side, on), side * 15.2, z, group="lamps_on" if on else "lamps_off")
            s.solid(side * 15.2, z, 0.5, 0.5, 9.0)


def _chunks(r, mesh, cell=32.0):
    """Pack one group into live-lit GPU chunks of ``cell`` metres."""
    bins = {}
    for f in mesh.faces:
        x, _y, z = mesh.verts[f[0][0]]
        bins.setdefault((int(x // cell), int(z // cell)), []).append(f)
    out = []
    for faces in bins.values():
        remap, verts, packed = {}, [], []
        for idx, col, layer, ds, em in faces:
            ids = []
            for i in idx:
                if i not in remap:
                    remap[i] = len(verts)
                    verts.append(mesh.verts[i])
                ids.append(remap[i])
            packed.append((tuple(ids), col, layer, ds, None, em))
        out.append(r.pack(verts, packed))
    return out


def renderer():
    """The set's renderer, built on first use (call it from a load step)."""
    r = _cache.get("r")
    if r is not None:
        return r
    from engine3d import Renderer  # lazy: the caller owns renderer import errors
    r = Renderer(RES[0], RES[1], fog=(104, 78, 90), fog_start=20.0, fog_end=236.0)
    d = _day(30)
    r.light = Light(direction=_sun(20.0), ambient=d["amb"], diffuse=d["dif"], sky=d["sky"], tint=d["tint"])
    s = _site()
    live = hasattr(r, "add_resident")
    _cache["groups"] = {n: _chunks(r, m) if live else [r.bake(m, tag=n)] for n, m in s.groups.items()}
    s.groups.clear()                            # packed: the meshes are not needed again
    _cache["r"] = r
    return r


def _site():
    s = _cache.get("site")
    if s is None:
        s = _cache["site"] = _Site()
        _build(s)
    return s


# -- standing on it -----------------------------------------------------------

class World:
    """Route 12 for a body: walls, wrecks and barriers push back, kerbs are
    stepped over, and the catwalk is a floor with rails."""

    def __init__(self):
        solids = _site().solids
        self.turned = _site().turned
        self.kerbs = [b for b in solids if b[4] <= STEP_H]
        self.boxes = [b for b in solids if b[4] > STEP_H]
        self.box_world = BoxWorld(box_xz_h(b) for b in self.boxes)
        self.bounds = (-13.9, 13.9, ROAD_Z[0] + 8.0, 112.0)

    def floor(self, x, z, y=0.0):
        if y > CATWALK_Y - 1.0:
            return CATWALK_Y
        return max((b[4] for b in self.kerbs if b[0] < x < b[2] and b[1] < z < b[3]), default=0.0)

    @staticmethod
    def on_deck(x, z, r=BODY_R):
        zc, half = CATWALK_Z, DECK_D / 2.0
        bay = NEST[0] + r < x < NEST[2] - r
        return DECK_X[0] + r < x < DECK_X[1] - r and zc - half + r - 0.08 < z < (NEST[3] - r if bay else zc + half - r + 0.08)

    def move(self, x, y, z, dx, dz, r=BODY_R):
        """Slide a body from ``(x, y, z)`` by ``(dx, dz)`` -> its new place."""
        if y > CATWALK_Y - 1.0:
            if self.on_deck(x + dx, z, r):
                x += dx
            if self.on_deck(x, z + dz, r):
                z += dz
            return x, CATWALK_Y, z
        x, _y, z, _hit = slide_capsule(x, 0.0, z, dx, dz, r, BODY_H, box_world=self.box_world,
                                       meshes=self._near(x, z, r + 1.0), bounds=self.bounds)
        return x, self.floor(x, z), z

    def _near(self, x, z, r):
        out = []
        for m in self.turned:
            b = m.world_box()
            if b[0] - r < x < b[3] + r and b[2] - r < z < b[5] + r:
                out.append(m)
        return out

    def blocked(self, x, z, r=BODY_R):
        """Would a body standing at ``(x, z)`` be inside something?"""
        return bool(self.box_world.capsule_contacts(x, z, r, STEP_H, BODY_H)
                    or any(m.capsule_contacts(x, z, r, STEP_H, BODY_H) for m in self._near(x, z, r)))

    def clear(self, o, d, dist):
        """How far a ray from ``o`` along unit ``d`` gets, at most ``dist``."""
        hit = self.box_world.ray(o, d, dist)
        dist = hit[0] if hit else dist
        for m in self._near(o[0], o[2], dist):
            dist = min(dist, m.ray(o, d, dist) or dist)
        return dist


# -- a frame ------------------------------------------------------------------

def _sun(el):
    e = math.radians(el)
    return (math.sin(SUN_AZ) * math.cos(e), math.sin(e), math.cos(SUN_AZ) * math.cos(e))


_SKY_FAR = 5                                   # smoothing steps towards the horizon


def _cloud_tile(n=256):
    """Wrapping cloud map in four hard steps: clear, edge, body, core.  One
    copy per distance, each smoother, so far cloud lies still as you turn."""
    import numpy as np
    rng = np.random.default_rng(12)
    f = np.zeros((n, n), dtype=np.float32)
    for cx, cz, k in ((6, 16, 1.0), (12, 34, 0.55), (28, 64, 0.30), (64, 110, 0.16)):
        g = rng.random((cx, cz), dtype=np.float32)
        x, z = np.arange(n) * cx / n, np.arange(n) * cz / n
        x0, z0 = x.astype(int), z.astype(int)
        fx, fz = x - x0, z - z0
        fx, fz = (fx * fx * (3 - 2 * fx))[:, None], (fz * fz * (3 - 2 * fz))[None, :]
        x1, z1 = (x0 + 1) % cx, (z0 + 1) % cz
        f += k * ((g[np.ix_(x0, z0)] * (1 - fx) + g[np.ix_(x1, z0)] * fx) * (1 - fz)
                  + (g[np.ix_(x0, z1)] * (1 - fx) + g[np.ix_(x1, z1)] * fx) * fz)
    out = []
    for i in range(_SKY_FAR):
        if i:
            k = 1 << (i - 1)
            f = (np.roll(f, k, 0) + 2 * f + np.roll(f, -k, 0)) / 4
            f = (np.roll(f, k, 1) + 2 * f + np.roll(f, -k, 1)) / 4
        out.append(np.digitize(f, np.quantile(f, (0.56, 0.66, 0.82))).astype(np.uint8))
    return np.stack(out)


_SKY_EL, _SKY_NEAR = 384, 64                   # table steps: height, closeness to the sun


def _sky_table(d, step):
    """Every colour the sky can have at this minute, as mapped pixels indexed
    by cloud step, height and closeness to the sun."""
    import numpy as np
    got = _cache.get("sky_table")
    if got is not None and got[0] == step:
        return got[1]
    dy = np.linspace(-0.02, 0.74, _SKY_EL, dtype=np.float32)
    n4 = np.linspace(0.0, 1.0, _SKY_NEAR, dtype=np.float32)
    stops = (-0.02, 0.0, 0.11, 0.30, 0.72)
    pal = np.array((d["fog"], d["bot"], [(a + b) / 2 for a, b in zip(d["bot"], d["mid"])], d["mid"], d["top"]), dtype=np.float32)
    ramp = np.stack([np.interp(dy, stops, pal[:, c]) for c in range(3)], axis=1).astype(np.float32)
    glow = (n4 * n4)[None, :] * (1.0 - np.clip(dy * 1.9, 0.0, 1.0))[:, None]
    clear = ramp[:, None, :] + glow[..., None] * np.array(d["glow"], dtype=np.float32)
    lit = np.array((0.0, 1.0, 0.52, 0.16), dtype=np.float32)[:, None] * (0.22 + 0.78 * n4)
    body, rim = np.array(d["cloud"], dtype=np.float32), np.array(d["rim"], dtype=np.float32)
    col = body + lit[..., None] * (rim - body)
    cover = np.array((0.0, 0.50, 0.80, 0.92), dtype=np.float32)[:, None] * np.clip((dy - 0.03) * 9.0, 0.0, 1.0)
    out = clear[None] + (col[:, None] - clear[None]) * cover[..., None, None]
    v = np.clip(out, 0, 255).astype(np.uint32)
    table = ((v[..., 0] << 16) | (v[..., 1] << 8) | v[..., 2]).reshape(-1)
    _cache["sky_table"] = (step, table)
    return table


def _hills():
    """Two far ranges as sin(elevation) round the compass, low where the sun comes up."""
    import numpy as np
    az = np.linspace(0.0, math.tau, 1024, endpoint=False)
    off = np.abs((az - SUN_AZ + math.pi) % math.tau - math.pi)
    open_ = np.clip((off - 0.35) / 0.9, 0.0, 1.0)
    wave = lambda *parts: sum(k * np.sin(az * f + p) for f, p, k in parts)
    back = 0.046 + wave((3, 0.7, 0.012), (7, 2.1, 0.009), (17, 0.3, 0.005), (41, 1.9, 0.0025))
    front = 0.024 + wave((4, 2.9, 0.008), (11, 0.4, 0.005), (29, 2.2, 0.0028), (67, 0.9, 0.0016))
    return [np.maximum(h * (0.22 + 0.78 * open_), 0.004).astype(np.float32) for h in (back, front)]


def _paint_hills(px, d, dx, dy, dz, inv):
    """The ranges stand in the haze: strongest at the crest, gone at the foot."""
    import numpy as np
    up = dy * inv
    rows = np.nonzero(((up > 0.0) & (up < 0.085)).any(axis=0))[0]
    if not len(rows):
        return
    cut = slice(int(rows[0]), int(rows[-1]) + 1)
    hills = _cache.get("hills")
    if hills is None:
        hills = _cache["hills"] = _hills()
    up = up[:, cut]
    at = (np.arctan2(dx[:, cut], dz[:, cut]) * (1024 / math.tau)).astype(np.int32) & 1023
    view = px[:, cut]
    dark = np.array(d["cloud"], dtype=np.float32) * 0.86
    for h, k in zip(hills, (0.42, 0.72)):
        top = h[at]
        on = (up > 0.0) & (up < top)
        old = view[on]
        v = np.stack(((old >> 16) & 255, (old >> 8) & 255, old & 255), axis=-1).astype(np.float32)
        v = (v + (dark - v) * (k * np.minimum(1.0, 1.25 * up[on] / top[on]))[:, None]).astype(np.uint32)
        view[on] = (v[:, 0] << 16) | (v[:, 1] << 8) | v[:, 2]


def _sky(r, d, step, t):
    """Dawn painted ray by ray in 3 px blocks: gradient, glow, the sun's disc
    and a real cloud ceiling that runs to the horizon, lit from below."""
    import numpy as np
    if hasattr(r, "set_sky"):
        r.set_sky(None)
    buf = r.surface
    w, h = buf.get_size()
    gw, gh = (w + 2) // 3, (h + 2) // 3
    grid = _cache.get(("grid", gw, gh))
    if grid is None:
        grid = _cache["grid", gw, gh] = ((np.arange(gw, dtype=np.float32) + 0.5) * 6.0 / w - 1.0, 1.0 - (np.arange(gh, dtype=np.float32) + 0.5) * 6.0 / h,
                                         pygame.Surface((gw, gh), 0, 32))
    tile = _cache.get("clouds")
    if tile is None:
        up = np.maximum(np.linspace(-0.02, 0.74, _SKY_EL), 0.02)
        far = np.clip(np.log2(0.22 / (up * up)), 0, _SKY_FAR - 1).astype(np.int32)
        tile = _cache["clouds"] = (_cloud_tile(), far)
    f32 = np.float32
    sx, sy = grid[0][:, None] * f32(r.tan_h), grid[1][None, :] * f32(r.tan_v)
    low = r.fwd[1] + r.up[1] * sy[0] + abs(r.right[1]) * r.tan_h        # the ray's height per row; under the horizon is only road
    seen = max(8, int(np.count_nonzero(low > -0.09)))
    if r.up[1] > 0.0:
        sy = sy[:, :seen]
    dx, dy, dz = (f32(r.fwd[i]) + f32(r.right[i]) * sx + f32(r.up[i]) * sy for i in range(3))
    inv = 1.0 / np.sqrt(dx * dx + dy * dy + dz * dz)
    s1 = _sun(3.0)
    near = np.maximum((dx * f32(s1[0]) + dy * f32(s1[1]) + dz * f32(s1[2])) * inv, 0.0)
    near *= near
    near *= near
    q = 34.0 / np.maximum(dy, f32(0.002))                       # where the ray meets the cloud ceiling
    el = np.clip((dy * inv + 0.02) * f32((_SKY_EL - 1) / 0.76), 0, _SKY_EL - 1).astype(np.int32)
    lev = tile[0][tile[1][el], (dx * q + f32(t * 0.0011 % 256.0)).astype(np.int32) & 255, (dz * q).astype(np.int32) & 255].astype(np.int32)
    idx = (lev * _SKY_EL + el) * _SKY_NEAR + (near * (_SKY_NEAR - 1) + 0.5).astype(np.int32)
    small = grid[2]
    if sy.shape[1] < gh:
        small.fill([int(c) for c in d["fog"]])
        gh_all, gh = gh, sy.shape[1]
    else:
        gh_all = gh
    whole = pygame.surfarray.pixels2d(small)
    px = whole[:, :gh]
    px[...] = _sky_table(d, step)[idx]
    if d["el"] > -2.5:
        s0 = _sun(d["el"])
        sz = sum(a * b for a, b in zip(s0, r.fwd))
        if sz > 0.1:
            cx = int((sum(a * b for a, b in zip(s0, r.right)) / sz / r.tan_h + 1) * gw / 2)
            cy = int((1 - sum(a * b for a, b in zip(s0, r.up)) / sz / r.tan_v) * gh_all / 2)
            m = int(gh_all * 0.12 / r.tan_v) + 3
            x0, x1, y0, y1 = max(0, cx - m), min(gw, cx + m), max(0, cy - m), min(gh, cy + m)
            if x0 < x1 and y0 < y1:
                cut = (slice(x0, x1), slice(y0, y1))
                c = (dx[cut] * f32(s0[0]) + dy[cut] * f32(s0[1]) + dz[cut] * f32(s0[2])) * inv[cut]
                old = px[cut]
                img = np.stack(((old >> 16) & 255, (old >> 8) & 255, old & 255), axis=-1).astype(f32)
                veil = np.array((1.0, 0.62, 0.34, 0.18), dtype=f32)[lev[cut]]
                for deg, col, a in ((5.4, d["rim"], 0.16), (3.4, d["rim"], 0.24), (1.75, (255, 196, 132), 1.0), (1.35, (255, 232, 190), 1.0)):
                    k = np.where(c > math.cos(math.radians(deg)), veil * f32(a), f32(0.0))[..., None]
                    img += (np.array(col, dtype=f32) - img) * k
                v = img.astype(np.uint32)
                px[cut] = (v[..., 0] << 16) | (v[..., 1] << 8) | v[..., 2]
    _paint_hills(px, d, dx, dy, dz, inv)
    del px, whole
    buf.blit(pygame.transform.scale(small, (gw * 3, gh_all * 3)), (0, 0))
    if step < 18:                                               # the last stars
        for v, shine in _stars():
            z = v[0] * r.fwd[0] + v[1] * r.fwd[1] + v[2] * r.fwd[2]
            if z > 0.1:
                x = (v[0] * r.right[0] + v[1] * r.right[1] + v[2] * r.right[2]) / z / r.tan_h
                y = (v[0] * r.up[0] + v[1] * r.up[1] + v[2] * r.up[2]) / z / r.tan_v
                if abs(x) < 1 and abs(y) < 1:
                    b = int((1.0 - step / 18.0) * shine)
                    buf.fill((b, b, b), ((x + 1) * w / 2, (1 - y) * h / 2, 2, 2), special_flags=pygame.BLEND_ADD)


@lru_cache(1)
def _stars():
    rng = random.Random(82)
    out = []
    for _ in range(44):
        az, el = rng.uniform(0, math.tau), rng.uniform(0.16, 0.9)
        out.append(((math.sin(az) * math.cos(el), math.sin(el), math.cos(az) * math.cos(el)), rng.uniform(70, 170)))
    return out


def lamp_level(k):
    """Street lamps: full until the sky reddens, off before the sun is up."""
    return max(0.0, min(1.0, (0.72 - k) / 0.12))


def _full(_z):
    return 1.0


def _lights(tgt, k, floods, power=_full):
    on = lamp_level(k)
    out = []
    if on > 0.0:
        for z in LAMP_ZS:
            if abs(z - tgt[2]) < 60.0 and power(z) > 0.0:
                for side in (-1, 1):
                    if side < 0 or z != 58:
                        out.append(dict(pos=(13.0 * side, 8.8, z), color=(255, 172, 88), intensity=1.5 * on * power(z), range=19.0))
    tubes = (0.5 + 0.5 * on) * power(PLAZA_Z)
    if abs(tgt[2] - PLAZA_Z) < 70.0:
        for x in (-7.0, 0.0, 7.0) if tubes > 0.0 else ():
            out.append(dict(pos=(x, 5.6, -3.2), color=(255, 218, 158), intensity=1.15 * tubes, range=11.0))
        out.append(dict(pos=(STAIN_AT[0] - 0.5, 0.16, STAIN_AT[1] + 0.85), color=(255, 96, 40), intensity=0.9, range=1.6))
    for (x, y, z), lit in zip(FLOODS, floods):
        if lit:
            dx, dy, dz = -x * 0.35, -5.6, -34.0
            ln = math.sqrt(dx * dx + dy * dy + dz * dz)
            out.append(dict(pos=(x, y - 0.36, z - 0.3), color=(255, 240, 208), intensity=1.5, range=78.0, kind="spot",
                            dir=(dx / ln, dy / ln, dz / ln), cone=math.cos(math.radians(25.0))))
    return out


def frame(eye, tgt, fov, k=0.5, floods=False, signs=True, lights=(), t=0, size=None, roll=0.0, power=_full):
    """Open a frame from ``eye`` toward ``tgt`` at time of morning ``k``;
    queue actors on the returned renderer, then call ``present``.  ``floods``
    is one switch for the bridge lamps, or one per lamp; ``power(z)`` is the
    mains along the road, 0..1.  ``signs`` None leaves the big signs to the caller, who is
    dropping them."""
    r = renderer()
    if not isinstance(floods, (tuple, list)):
        floods = (bool(floods),) * len(FLOODS)
    step = int(round(max(0.0, min(1.0, k)) * 48))
    d = _day(step)
    _cache["k"] = step / 48.0
    r.resize(*(size or RES))
    r.set_camera(eye, tgt, fov, roll)
    r.fog, r.fog_start, r.fog_end = _rgb(d["fog"]), 20.0, 236.0
    ld = _sun(max(15.0, d["el"] + 9.0))
    r.light = Light(direction=ld, ambient=d["amb"], diffuse=d["dif"], sky=d["sky"], tint=d["tint"])
    r.light_albedo, r.light_gain = True, 1.5
    r.set_lights(_lights(tgt, k, floods, power) + list(lights), cap=8 if getattr(r, "_mobile_fast", False) else 32)
    _sky(r, d, step, t)
    r.begin()
    _look.scene(r, "m7_dawn")
    r.set_sun_shadow(tuple(-c for c in ld), (tgt[0], 0.0, tgt[2]), 30.0, k=d["shadow"], col=(0.18, 0.17, 0.28), depth_span=90.0)
    r.volumetrics = 0.10 if any(floods) else 0.45
    r.wetness = 0.42
    r.char_pop = 0.30                           # dark uniforms on dark asphalt: keep an edge on everyone
    r.ground_bounce = (0.32, 0.31, 0.34)
    r.fog_scatter = (_sun(12.0), _rgb([c * 0.34 for c in d["rim"]]))
    show = {"set", "lamps_on" if lamp_level(k) * power(24.0) > 0.05 else "lamps_off",
            "power_on" if power(PLAZA_Z) > 0.05 else "power_off", "signs_up" if signs else "signs_down"}
    if signs is not None and not signs:
        show.add("signs_lay")
    show.update(f"flood{i}_{'on' if lit else 'off'}" for i, lit in enumerate(floods))
    for name, chunks in _cache["groups"].items():
        if hasattr(r, "add_resident"):
            if name in show:
                for c in chunks:
                    r.add_resident(c)
        else:
            for o in chunks:
                o.visible = name in show
    if not hasattr(r, "add_resident"):
        r.add_static()
    if any(floods):
        _flood_glare(r, t, floods)
    return r


def _flood_glare(r, t, floods):
    """Lamp glare that still blinds from the barrier, 50 m away."""
    from cutscenes import m6fx3d as _fx  # lazy: numpy stack
    for (x, y, z), lit in zip(FLOODS, floods):
        if lit and r.cam[2] < z:                                     # only from the side they shine on
            for rad, cap, power in ((2.6, 74, 0.62), (0.9, 34, 1.5)):
                halo = _fx.glow((255, 226, 176), rad, int(t), core=(255, 250, 236), intensity=power, max_px=cap)
                halo._gl_spec = dict(halo._gl_spec, far_fade=170.0, far_span=60.0)
                r.add_sprite((x, y - 0.40, z - 0.42), halo, layer=_fx.FX_LAYER)


@lru_cache(16)
def _grade(step):
    from game import grade3d_luts as _luts  # lazy: numpy stack
    a, b = _luts.preset("moon_estate"), _luts.preset("amber_dawn")
    u = step / 8.0
    return (a * (1.0 - u) + b * u).astype(a.dtype)


@lru_cache(4)
def _corners(size):
    small = pygame.Surface((60, 42), pygame.SRCALPHA)
    for y in range(42):
        for x in range(60):
            d = math.hypot((x - 29.5) / 30.0, (y - 20.5) / 21.0)
            u = max(0.0, min(1.0, (d - 0.62) / 0.75))
            small.set_at((x, y), (0, 0, 0, int(118 * u * u * (3.0 - 2.0 * u))))
    return pygame.transform.smoothscale(small, size)


def vignette(surface):
    """Dark corners.  (``core.config.draw_vignette`` darkens the middle.)"""
    surface.blit(_corners(surface.get_size()), (0, 0))


def present(r, surface, overlay_fn=None):
    """Flush the frame and upscale it crisp onto the canvas."""
    from cutscenes import m6fx3d as _fx  # lazy: numpy stack
    from game import fpv3d as _fpv
    if getattr(r, "backend", "") == "gl":
        r.hdr = True
    _fpv.present_with_overlay(
        r, surface, r.surface,
        post={"bloom": 0.26, "bloom_knee": 0.96, "lut": _fx.cine_curve(), "lut3d": _grade(int(_cache.get("k", 0.5) * 8)),
              "dither_step": _fx.DITHER_STEP},
        sw_grade=_fx.grade_cine, sw_present=_fx.present_crisp, overlay_fn=overlay_fn)
