"""OST music videos Vol. 2: twelve loopable 3D scenes for tracks 09-20 (engine3d, GL).

Registered automatically into ``ost.mv.SCENES`` and ``ost.mv.LOOPS``. Each scene
is strictly periodic over its ``LOOPS_VOL2`` bar span (supporting 7/8, 3/4, 6/8,
7/4 and 4/4 via ``Frame.bar = Frame.beat / Frame.beats``).
"""
import math

import numpy as np
import pygame

from engine3d import Mesh, box, quad_xz
from engine3d import core as C
from cutscenes.cast3d import humanoid3d
from cutscenes import fire3d
from cutscenes import m5fx3d as fx
import game.scenery3d as sc3d
import missions.m6.bloc3d as B

from . import mv
from .mv import (
    TAU, W, H, Scene, Part, mesh_of, peak, noise2, terrain, dome, disc, mix,
    rot_x, rot_y, rot_z, norm, smooth, since, hit, shot, field, wrapped,
    streaks, glow, add_light, disc_on_sky, stars, soldier, pose, march,
    ak_mesh, carry, city, side_prism,
)

# track no -> (first bar, bars)
LOOPS_VOL2 = {
    9: (32, 16),    # 7/8 (3.5 beats), 16 bars = 20.00 s
    10: (20, 8),    # 12/8 (4 beats),   8 bars = 19.20 s
    11: (40, 8),    # 4/4 (4 beats),    8 bars = 16.00 s
    12: (32, 8),    # 3/4 (3 beats),    8 bars = 20.00 s
    13: (40, 8),    # 4/4 (4 beats),    8 bars = 16.84 s
    14: (32, 8),    # 4/4 (4 beats),    8 bars = 28.24 s
    15: (48, 8),    # 6/8 (6 beats),    8 bars = 17.78 s
    16: (24, 8),    # 3/4 (3 beats),    8 bars = 17.14 s
    17: (40, 8),    # 4/4 (4 beats),    8 bars = 20.00 s
    18: (36, 12),   # 4/4 (4 beats),   12 bars = 20.57 s
    19: (40, 8),    # 3/4 (3 beats),    8 bars = 21.82 s
    20: (24, 8),    # 7/4 (7 beats),    8 bars = 29.47 s
}


# ---------------------------------------------------------------- shared builders

def _scale_mesh(src, s=1.0, yaw=0.0):
    """Return a scaled & yaw-rotated copy of a Mesh (grounded at y=0)."""
    m = Mesh()
    R = C.rot_y(yaw)
    if s != 1.0:
        R = tuple(v * s for v in R)
    m.add(src, R, (0.0, 0.0, 0.0))
    return m


def _asset_mesh(ref, fallback_fn, scale=1.0, yaw=0.0):
    """Load an ae.mesh/1 prop cleanly, falling back to a procedural Mesh if missing."""
    src = sc3d.prop(ref, None)
    if src is None:
        return fallback_fn()
    return _scale_mesh(src, scale, yaw)


def _barn(m, cx, cz, yaw=0.0, burning=False):
    """Timber Carpathian barn with pitched roof, doorway, and optional glowing fire bays."""
    b = Mesh()
    wood = (72, 46, 30) if not burning else (52, 32, 22)
    trim = (44, 28, 18)
    roof = (48, 36, 32) if not burning else (36, 22, 18)
    b.add(box(12.0, 5.2, 8.2, wood, center=(0, 2.6, 0)))
    # Gable roof slopes
    for s in (-1, 1):
        b.add(box(12.8, 0.35, 5.4, roof), C.rot_x(s * 34), (0, 6.4, s * 2.1))
    # Gable end triangles
    for sx in (-6.02, 6.02):
        b.face([(sx, 5.2, -4.1), (sx, 8.0, 0.0), (sx, 5.2, 4.1)], wood, 2, double=True)
    # Timber framing ribs
    for x in (-5.6, -2.8, 0.0, 2.8, 5.6):
        b.add(box(0.24, 5.2, 8.4, trim, center=(x, 2.6, 0)))
    # Barn double doorway (glowing orange when burning)
    door_col = (248, 118, 32) if burning else (24, 18, 14)
    b.add(box(3.4, 3.6, 0.25, door_col, center=(0, 1.8, 4.12), emissive=burning))
    # Hayloft window
    loft_col = (255, 162, 54) if burning else (32, 24, 18)
    b.add(box(1.6, 1.4, 0.25, loft_col, center=(0, 5.2, 4.12), emissive=burning))
    if burning:
        for x in (-3.6, 3.6):
            b.add(box(1.4, 1.2, 0.22, (255, 128, 36), center=(x, 2.8, 4.12), emissive=True))
    m.add(b, C.rot_y(yaw), (cx, 0.0, cz))


def _fence_run(m, x0, z0, x1, z1, posts=6, col=(68, 48, 32)):
    """Split-rail wooden pasture fence."""
    dx, dz = x1 - x0, z1 - z0
    length = math.hypot(dx, dz)
    if length < 0.2:
        return
    yaw = math.degrees(math.atan2(dx, dz))
    for i in range(posts + 1):
        u = i / posts
        m.add(box(0.14, 1.25, 0.14, col, center=(x0 + dx * u, 0.62, z0 + dz * u)))
    for y in (0.48, 0.96):
        m.add(box(0.08, 0.09, length, col), C.rot_y(yaw), (x0 + dx * 0.5, y, z0 + dz * 0.5))


def _sandbags(m, cx, cz, n=5, yaw=0.0):
    g = Mesh()
    for lvl in range(2):
        for i in range(n - lvl):
            x = (i - (n - 1 - lvl) * 0.5) * 0.72
            g.add(box(0.68, 0.28, 0.42, (132, 118, 88), center=(x, 0.14 + lvl * 0.28, 0)))
    m.add(g, C.rot_y(yaw), (cx, 0.0, cz))


def _pine_ring(m, rng, n, r0, r1, h0=5.0, h1=11.0, col=(22, 36, 26)):
    for _ in range(n):
        a = rng.uniform(0, TAU)
        rr = rng.uniform(r0, r1)
        h = rng.uniform(h0, h1)
        x, z = math.sin(a) * rr, math.cos(a) * rr
        m.add(box(0.32, h * 0.28, 0.32, (46, 32, 22), center=(x, h * 0.14, z)))
        peak(m, x, z, h * 0.24, h * 0.62, col, y0=h * 0.22)
        peak(m, x, z, h * 0.18, h * 0.52, mix(col, (34, 52, 38), 0.3), y0=h * 0.48)


def _bell_mesh(scale=1.0, col=(142, 118, 72)):
    """Bronze yard / cathedral bell pivoting around its crown at (0, 0, 0)."""
    m = Mesh()
    m.add(box(0.18 * scale, 0.18 * scale, 0.18 * scale, (70, 56, 36), center=(0, -0.09 * scale, 0)))
    m.add(box(0.46 * scale, 0.34 * scale, 0.46 * scale, col, center=(0, -0.34 * scale, 0)))
    m.add(box(0.64 * scale, 0.28 * scale, 0.64 * scale, mix(col, (180, 152, 92), 0.3),
              center=(0, -0.62 * scale, 0)))
    m.add(box(0.10 * scale, 0.22 * scale, 0.10 * scale, (44, 38, 30), center=(0, -0.78 * scale, 0)))
    return m


def _truck_mesh(body=(54, 62, 46), cab=(48, 56, 42)):
    """Fast procedural Guard military truck, nose at +z, wheels on y=0."""
    m = Mesh()
    tyre, dark, glass = (14, 14, 16), (26, 28, 30), (34, 44, 54)
    m.add(box(2.3, 0.55, 6.2, dark, center=(0, 0.85, 0)))
    m.add(box(2.2, 1.3, 1.9, cab, center=(0, 1.75, 1.8)))
    m.add(box(2.0, 0.65, 0.08, glass, center=(0, 2.0, 2.76)))
    m.add(box(2.2, 0.9, 1.3, cab, center=(0, 1.45, 3.2)))
    m.add(box(2.35, 1.6, 3.9, body, center=(0, 1.9, -1.2), cols={"top": (78, 74, 56)}))
    for sx in (-1.05, 1.05):
        for z in (2.5, -1.0, -2.3):
            m.add(box(0.36, 0.92, 0.92, tyre, center=(sx, 0.46, z)))
    for x in (-0.75, 0.75):
        m.add(box(0.28, 0.22, 0.06, (255, 244, 210), center=(x, 1.25, 3.88), emissive=True))
        m.add(box(0.28, 0.16, 0.06, (220, 36, 26), center=(x, 1.15, -3.18), emissive=True))
    return m


def _gunship_parts(hull=(44, 50, 46), accent=(30, 34, 34)):
    """Sculpted military gunship (fuselage + main rotor + tail rotor) facing +z."""
    f = Mesh()
    f.add(box(2.1, 1.65, 5.2, hull, center=(0, 0, 0)))
    f.add(box(1.5, 1.1, 1.8, hull, center=(0, -0.15, 3.3)))
    f.add(box(1.55, 0.82, 1.35, (48, 70, 88), center=(0, 0.25, 3.05)))
    f.add(box(0.55, 0.55, 5.8, hull, center=(0, 0.35, -5.2)))
    f.add(box(0.16, 1.75, 0.95, hull, center=(0, 1.05, -7.8)))
    # Stub wings + rocket pods
    f.add(box(5.6, 0.20, 1.15, accent, center=(0, -0.15, 0.1)))
    for sx in (-2.1, 2.1):
        f.add(box(0.58, 0.58, 1.55, (34, 36, 38), center=(sx, -0.50, 0.3)))
        f.add(box(0.42, 0.42, 0.06, (180, 62, 34), center=(sx, -0.50, 1.10)))
    # Skids + rotor mast
    for sx in (-1.05, 1.05):
        f.add(box(0.12, 0.12, 4.2, (20, 20, 22), center=(sx, -1.25, 0.3)))
        for z in (-0.8, 1.2):
            f.add(box(0.10, 0.55, 0.10, (20, 20, 22), center=(sx, -0.95, z)))
    f.add(box(0.45, 0.65, 0.45, (24, 26, 28), center=(0, 1.10, 0.2)))
    main_r = mesh_of(box(11.6, 0.06, 0.36, (22, 24, 26)), box(0.36, 0.06, 11.6, (22, 24, 26)))
    tail_r = mesh_of(box(0.06, 2.2, 0.18, (22, 24, 26)), box(0.06, 0.18, 2.2, (22, 24, 26)))
    return Part(f), Part(main_r), Part(tail_r)


def _fire_sprites(r, f, spots, seed0=10):
    """Periodic fire3d flames + warm glow on a list of (x, y, z, size) spots."""
    for idx, (x, y, z, sc) in enumerate(spots):
        fire3d.emit_fire(r, (x, y, z), f.ms + idx * 170, seed=seed0 + idx * 13, size=sc, glow=False)
        glow(r, (x, y + 0.9 * sc, z), (255, 130, 42), 2.4 * sc,
             0.72 + 0.25 * math.sin(TAU * f.beat * 2 + idx) + 0.15 * f.a["low"])


# ---------------------------------------------------------------- 9. Fallow Ground (M7 Raid, 7/8)

class FallowGround(Scene):
    """Burning Carpathian farmyard in 7/8: Bodi's barn ablaze, swinging yard bell, Biribel & Bodi hold the fence."""
    fog, fog_start, fog_end = (38, 18, 14), 16.0, 95.0
    sky = ((14, 10, 18), (82, 34, 20))
    light = dict(direction=(-0.3, 0.6, 0.6), ambient=0.30, diffuse=0.52, sky=0.10, tint=(1.0, 0.68, 0.46))
    FIRES = ((-3.4, 2.0, 10.05, 1.35), (0.0, 1.7, 10.05, 1.65), (3.4, 2.2, 10.05, 1.30),
             (-0.4, 5.4, 10.05, 1.15), (5.5, 0.75, 5.2, 0.90))

    def build(self, m):
        rng = np.random.default_rng(909)
        m.add(quad_xz(-140, -140, 140, 140, 0, (44, 34, 26), seg=16))
        # Distant dark ridge silhouette
        for i in range(28):
            a = TAU * i / 28
            rr = rng.uniform(75, 110)
            peak(m, math.sin(a) * rr, math.cos(a) * rr, rng.uniform(18, 34), rng.uniform(14, 32), (24, 16, 18))
        _pine_ring(m, rng, 46, 22, 62, 5.0, 10.5, (20, 26, 20))
        _barn(m, 0.0, 14.5, yaw=0.0, burning=True)
        # Split-rail pasture fences & stone well
        _fence_run(m, -16, 4.0, -5.5, 4.0, 5)
        _fence_run(m, 5.5, 4.0, 16, 4.0, 5)
        _fence_run(m, -14, -8, -14, 12, 8)
        m.add(box(1.6, 1.0, 1.6, (88, 82, 74), center=(-6.5, 0.5, 0.5)))
        for sx in (-0.7, 0.7):
            m.add(box(0.14, 2.2, 0.14, (62, 44, 30), center=(-6.5 + sx, 1.6, 0.5)))
        m.add(box(1.9, 0.25, 1.7, (54, 36, 26), center=(-6.5, 2.75, 0.5)))
        # Bell post frame (right yard)
        m.add(box(0.22, 4.2, 0.22, (58, 40, 26), center=(6.8, 2.1, -1.2)))
        m.add(box(0.22, 4.2, 0.22, (58, 40, 26), center=(8.4, 2.1, -1.2)))
        m.add(box(2.2, 0.24, 0.26, (58, 40, 26), center=(7.6, 4.15, -1.2)))
        # Foreground cover & hay bales
        _sandbags(m, -1.0, -4.6, n=6, yaw=8)
        _sandbags(m, 2.6, -4.2, n=5, yaw=-10)
        for hx, hz in ((-8.2, 6.2), (-9.8, 5.5), (8.6, 7.0)):
            m.add(box(1.5, 1.0, 1.1, (148, 120, 62), center=(hx, 0.5, hz)))
        # Parked burning hay cart
        m.add(box(2.6, 0.7, 1.6, (68, 44, 28), center=(5.5, 0.85, 5.5)))
        self.bell = Part(_bell_mesh(1.15))
        self.biribel = humanoid3d("biribel", rifle="rifle")
        self.biribel._rifle = ak_mesh()
        self.bodi = humanoid3d("bodi", rifle="rifle")
        self.bodi._rifle = ak_mesh()
        self.guards = [soldier() for _ in range(4)]
        for g in self.guards:
            g._rifle = ak_mesh()
        self.embers = field(260, 91, (-14, 0, -8), (14, 12, 18))
        self.ember = Part(box(0.07, 0.07, 0.07, (255, 152, 60), emissive=True))

    def camera(self, f):
        i, u = shot(f, 4)
        sh = 0.05 * f.a["kick"]
        if i % 4 == 0:
            return (-9.5 + 3.0 * u, 2.6 + sh, -10.5), (0.0, 3.0, 11.0), 50
        if i % 4 == 1:
            return (-3.6 + 1.4 * u, 1.35 + sh, -7.8), (0.8, 1.6, 8.0), 46
        if i % 4 == 2:
            return (11.2 - 1.2 * u, 2.2 + sh, -5.2), (6.2, 3.2, 1.5), 44
        return (8.0 - 5.0 * u, 8.5 + sh, -13.0), (0.0, 1.8, 6.0), 52

    def frame(self, r, f):
        fl = 0.85 + 0.35 * f.a["low"] + 0.2 * math.sin(TAU * f.beat)
        r.set_lights([
            dict(pos=(0.0, 4.0, 9.8), color=(255, 128, 44), intensity=2.1 * fl, range=26.0, kind="point"),
            dict(pos=(5.5, 1.6, 5.0), color=(255, 146, 54), intensity=1.2 * fl, range=14.0, kind="point"),
        ])
        r.set_pools([
            dict(pos=(0.0, 1.5, 8.5), range=14.0, color=(255, 120, 40), intensity=1.1 * fl),
            dict(pos=(5.5, 1.0, 5.5), range=7.0, color=(255, 136, 48), intensity=0.8),
        ])
        _fire_sprites(r, f, self.FIRES, seed0=90)
        # Iron yard bell swings on the 7/8 bar cycle
        swing = 0.42 * math.sin(TAU * f.bar * 2) * (0.7 + 0.3 * f.a["low"])
        self.bell.draw(r, (7.6, 4.05, -1.2), rot_z(swing))
        # Biribel & Bodi defending the barricade
        recoil = -4.0 * hit(f.beat, [0, 1, 2], 0.18, 3.5)
        r.add_humanoid(self.biribel, pose("kneel", spine=16, rsh_p=55 + recoil, rel=35, lsh_p=50, lel=45, rifle_p=recoil),
                       (-1.1, 0, -5.4), 10)
        r.add_humanoid(self.bodi, pose("crouch", spine=14, rsh_p=52, rel=38, lsh_p=46, lel=48),
                       (2.4, 0, -5.0), -14)
        # Advancing Guards across the firelit yard
        for idx, (gx, gz, yaw) in enumerate(((-4.2, 6.2, 165), (-1.4, 7.4, 178), (2.2, 7.0, -168), (4.6, 6.0, -155))):
            r.add_humanoid(self.guards[idx], pose("aim", head_p=2 * math.sin(TAU * f.beat + idx)), (gx, 0, gz), yaw)
        if hit(f.beat, [0, 2], 0.12, 3.5) > 0.45:
            glow(r, (-0.8, 1.15, -4.4), (255, 224, 140), 1.4, 1.0, core=(255, 255, 240))
            r.add_lines3d([((-0.8, 1.15, -4.4), (-1.4, 1.35, 7.0), (255, 210, 120), 2)], layer=5)
        pts = wrapped(self.embers, (-14, 0, -8), (14, 12, 18), (1, 2, -1), f.k)
        self.ember.many(r, pts)

    def post(self, surf, f):
        add_light(surf, (72, 28, 10), 0.55 * f.a["kick"])


# ---------------------------------------------------------------- 10. Head of State (M8 Duty, 12/8)

class HeadOfState(Scene):
    """Airborne night chase above Curfew Boulevard & the Presidential Palace: gunships, searchlight & flak."""
    fog, fog_start, fog_end = (12, 16, 30), 24.0, 180.0
    sky = ((4, 6, 16), (22, 28, 54))
    light = dict(direction=(0.3, 0.7, 0.4), ambient=0.34, diffuse=0.56, sky=0.14, tint=(0.80, 0.88, 1.0))
    SPAN = 192.0
    MOON = (0.38, 0.34, 1.0)

    def build(self, m):
        m.add(quad_xz(-300, -300, 300, 300, -24.0, (14, 16, 24), seg=12))
        m.add(quad_xz(-10, -300, 10, 300, -23.95, (28, 30, 38), seg=12))
        # Scrolling city corridor chunk (64 m repeat)
        rng = np.random.default_rng(1010)
        seg = Mesh()
        for side, face in ((-1, "+x"), (1, "-x")):
            for z in (8, 28, 48):
                h = rng.uniform(14, 26)
                B.panel_block(lambda mm: seg.add(mm, t=(0, -24.0, 0)),
                              side * 22, z, 12, h, 15, face, seed=int(z * 5 + side),
                              col=(36, 40, 52), lit=0.28, balconies=False)
                # Boulevard streetlamp glowing below
                seg.add(box(0.5, 0.3, 0.5, (255, 198, 118), center=(side * 10.5, -18.5, z), emissive=True))
        self.seg = Part(seg)
        # Distant Presidential Palace dome on the horizon
        pal = Mesh()
        pal.add(box(44, 16, 24, (74, 72, 80), center=(0, -16, 118)))
        pal.add(box(20, 10, 16, (92, 88, 94), center=(0, -3, 118)))
        peak(pal, 0, 118, 9.5, 9.0, (124, 108, 72), y0=2.0)
        for x in (-16, -8, 0, 8, 16):
            pal.add(box(2.4, 5.5, 0.25, (255, 214, 140), center=(x, -15, 105.8), emissive=True))
        m.add(pal)
        self.maru_fuse, self.maru_mr, self.maru_tr = _gunship_parts((62, 74, 66), (40, 46, 44))
        self.ucilev_fuse, self.ucilev_mr, self.ucilev_tr = _gunship_parts((34, 38, 46), (22, 24, 30))
        self.streaks_pts = field(180, 102, (-22, -8, -10), (22, 12, 60))

    def _maru_pos(self, f):
        return np.array([2.2 * math.sin(TAU * f.k), 0.8 * math.sin(TAU * f.k * 2), 0.0])

    def _ucilev_pos(self, f):
        return np.array([-8.5 + 4.5 * math.cos(TAU * f.k), 3.6 + 1.2 * math.sin(TAU * f.k * 2),
                         24.0 + 6.0 * math.sin(TAU * f.k)])

    def camera(self, f):
        i, u = shot(f, 2)
        mp = self._maru_pos(f)
        up = self._ucilev_pos(f)
        sh = 0.08 * f.a["kick"]
        if i % 4 == 0:
            return tuple(mp + (-5.5 + 1.5 * u, 2.2 + sh, -11.5)), tuple(mp + (0, 0.2, 8.0)), 52
        if i % 4 == 1:
            return tuple(mp + (11.5, 0.8 + sh, 4.5 - 3.0 * u)), tuple(mp + (0, 0.0, 2.0)), 48
        if i % 4 == 2:
            return tuple(mp + (-4.0, -5.5 + sh, 12.0)), tuple(mp + (0, 0.5, 0)), 56
        return tuple(mp + (8.0 - 4.0 * u, 7.5 + sh, -14.0)), tuple((mp + up) * 0.5), 50

    def backdrop(self, surf, f):
        stars(self.r, surf, seed=10, n=130)
        disc_on_sky(self.r, surf, self.MOON, 10, (226, 232, 244), (44, 54, 86), 65)

    def frame(self, r, f):
        mp = self._maru_pos(f)
        up = self._ucilev_pos(f)
        shift = (self.SPAN * 2 * f.k) % 64.0
        for k in range(-1, 4):
            self.seg.draw(r, (0, 0, k * 64.0 - shift - 32.0))
        r.set_lights([
            dict(pos=tuple(mp + (0, -0.6, 3.8)), dir=tuple(norm((0, -0.35, 1.0))),
                 cone=math.cos(math.radians(22)), range=55.0, intensity=2.0, color=(226, 236, 255), kind="spot"),
            dict(pos=tuple(up + (0, -0.5, -2.0)), color=(255, 80, 56), intensity=1.2, range=18.0, kind="point"),
        ])
        bank = -0.22 * math.cos(TAU * f.k)
        rot_m = rot_z(bank) @ rot_x(0.08)
        self.maru_fuse.draw(r, mp, rot_m)
        self.maru_mr.draw(r, mp + rot_m @ np.array([0, 1.45, 0.2]), rot_m @ rot_y(TAU * f.beat * 1.5))
        self.maru_tr.draw(r, mp + rot_m @ np.array([0.22, 1.05, -7.8]), rot_m @ rot_x(TAU * f.beat * 3.0))
        glow(r, mp + (0, -0.4, 3.9), (226, 236, 255), 1.4, 1.0, core=(255, 255, 255))
        glow(r, mp + (0, 1.7, -7.8), (255, 44, 36), 0.7, 1.0 if f.beat % 1 < 0.35 else 0.2)

        rot_u = rot_y(0.18 * math.sin(TAU * f.k)) @ rot_z(0.24 * math.sin(TAU * f.k))
        self.ucilev_fuse.draw(r, up, rot_u)
        self.ucilev_mr.draw(r, up + (0, 1.45, 0.2), rot_u @ rot_y(TAU * f.beat * 1.5))
        self.ucilev_tr.draw(r, up + (0.22, 1.05, -7.8), rot_u @ rot_x(TAU * f.beat * 3.0))
        glow(r, up + (0, -0.3, -2.2), (255, 70, 44), 1.2, 0.9)

        # Tracer exchange + rhythmic flak bursts
        if hit(f.beat, [0, 1.5, 3], 0.16) > 0.42:
            r.add_lines3d([(tuple(mp + (1.1, -0.3, 1.2)), tuple(up + (0, 0, -1.0)), (255, 220, 130), 2)], layer=5)
        flak_age = since(f.beat, [1, 3]) * f.spb * 1000
        if flak_age < 380:
            fp = tuple(mp + (6.5 * math.sin(int(f.beat) * 2.1), 2.5, 16.0))
            r.add_sprite(fp, fx.flash(flak_age, radius_m=2.6, dur_ms=160), layer=fx.FX_LAYER)
            r.add_sprite(fp, fx.sparks(int(f.beat) % 8, flak_age, n=18, speed_m=4.5, dur_ms=380), layer=fx.FX_LAYER)
        pts = wrapped(self.streaks_pts, (-22, -8, -10), (22, 12, 60), (0, 0, -6), f.k)
        streaks(r, pts, np.array([0.0, 0.0, -2.4]), (120, 138, 178))

    def post(self, surf, f):
        add_light(surf, (32, 40, 68), 0.5 * f.a["kick"])


# ---------------------------------------------------------------- 11. Old Friends (M8 Revenge, 4/4)

class OldFriends(Scene):
    """Leone golden-dusk standoff on the iron gantry: Biribel vs Vasile, Bodi on the stairs, dust in sunbeams."""
    fog, fog_start, fog_end = (146, 86, 56), 24.0, 160.0
    sky = ((36, 24, 46), (226, 118, 62))
    SUN = (0.18, 0.09, 1.0)
    light = dict(direction=(0.18, 0.25, 1.0), ambient=0.38, diffuse=0.78, sky=0.10, tint=(1.0, 0.74, 0.50))

    def build(self, m):
        rng = np.random.default_rng(1111)
        m.add(quad_xz(-220, -220, 220, 220, 0, (66, 52, 42), seg=16))
        for i in range(24):
            a = TAU * i / 24
            rr = rng.uniform(110, 165)
            peak(m, math.sin(a) * rr, math.cos(a) * rr, rng.uniform(22, 44), rng.uniform(16, 36), (62, 42, 42))
        # Steel gantry bridge at y=4.2 m spanning x=-10..10
        rust, iron = (72, 48, 38), (44, 44, 48)
        m.add(box(20.0, 0.28, 2.4, iron, center=(0, 4.06, 0)))
        for x in (-9.0, -3.5, 3.5, 9.0):
            for z in (-1.0, 1.0):
                m.add(box(0.28, 4.1, 0.28, rust, center=(x, 2.05, z)))
        # Handrails + side trusses
        for z in (-1.15, 1.15):
            m.add(box(20.0, 0.08, 0.08, iron, center=(0, 5.15, z)))
            m.add(box(20.0, 0.06, 0.06, iron, center=(0, 4.65, z)))
            for x in range(-9, 10, 2):
                m.add(box(0.08, 1.0, 0.08, iron, center=(x, 4.65, z)))
        # Overhead lamp gantry arch (wide of both Biribel and Vasile so sightlines stay open)
        for x in (-6.4, 6.4):
            m.add(box(0.22, 3.4, 0.22, rust, center=(x, 5.8, -1.15)))
        m.add(box(13.2, 0.22, 0.22, rust, center=(0, 7.45, 0)))
        # Background corrugated warehouse & water tower silhouettes
        m.add(box(22, 10, 12, (58, 44, 42), center=(-18, 5, 22)))
        m.add(box(6, 6, 6, (66, 48, 42), center=(16, 13, 28)))
        for dx, dz in ((-2, -2), (2, -2), (-2, 2), (2, 2)):
            m.add(box(0.35, 10.5, 0.35, (48, 38, 36), center=(16 + dx, 5.25, 28 + dz)))
        # Stairs landing on the left for Bodi
        m.add(box(2.4, 0.25, 2.4, iron, center=(-11.2, 2.2, 0)))
        self.lamp = Part(mesh_of(box(0.06, 1.1, 0.06, (28, 28, 30), center=(0, -0.55, 0)),
                                 box(0.55, 0.22, 0.55, (44, 42, 40), center=(0, -1.12, 0)),
                                 box(0.34, 0.14, 0.34, (255, 224, 150), center=(0, -1.24, 0), emissive=True)))
        self.biribel = humanoid3d("biribel", rifle="shotgun")
        self.vasile = humanoid3d("vasile")
        self.bodi = humanoid3d("bodi", rifle="rifle")
        self.bodi._rifle = ak_mesh()
        self.dust = field(220, 113, (-12, 1.5, -6), (12, 8.5, 10))
        self.mote = Part(box(0.05, 0.05, 0.05, (255, 198, 124), emissive=True))

    def camera(self, f):
        i, u = shot(f, 2)
        if i % 4 == 0:
            return (0.0 + 1.4 * u, 5.6, -12.5), (0.0, 5.2, 0.0), 48
        if i % 4 == 1:
            return (-6.4 + 0.5 * u, 5.65, -1.55), (3.6, 5.55, 0.0), 40
        if i % 4 == 2:
            return (6.2 - 0.5 * u, 5.25, -1.8), (-4.0, 5.65, 0.0), 40
        return (-10.0 + 4.0 * u, 9.6, -9.5), (0.0, 5.0, 0.0), 50

    def backdrop(self, surf, f):
        disc_on_sky(self.r, surf, self.SUN, 26, (255, 224, 162), (210, 108, 48), int(155 + 25 * f.a["low"]))

    def frame(self, r, f):
        sway = 0.22 * math.sin(TAU * f.k * 2)
        lp = (math.sin(sway) * 1.24, 7.45 - math.cos(sway) * 1.24, 0.0)
        r.set_lights([dict(pos=lp, color=(255, 206, 130), intensity=1.4, range=12.0, kind="point")])
        r.set_pools([dict(pos=(lp[0], 4.25, 0.0), range=5.5, color=(255, 192, 110), intensity=0.95)])
        self.lamp.draw(r, (0, 7.45, 0), rot_z(sway))
        glow(r, lp, (255, 204, 122), 1.8, 0.8 + 0.2 * f.a["kick"], core=(255, 248, 220))
        breath = 2.0 * math.sin(TAU * f.beat / 4)
        # Biribel left facing Vasile right
        r.add_humanoid(self.biribel, pose("ready", spine=4 + breath, head_p=-2), (-4.2, 4.2, 0.0), 90)
        r.add_humanoid(self.vasile, pose("stand", spine=2 - breath, head_p=-3, head_y=4 * math.sin(TAU * f.k)),
                       (4.0, 4.2, 0.0), -90)
        r.add_humanoid(self.bodi, pose("ready", head_y=12), (-10.8, 2.32, 0.0), 82)
        pts = wrapped(self.dust, (-12, 1.5, -6), (12, 8.5, 10), (2, 0, 0), f.k)
        self.mote.many(r, pts)

    def post(self, surf, f):
        add_light(surf, (64, 34, 12), 0.45 * f.a["kick"])


# ---------------------------------------------------------------- 12. Gabi, Seby, Darius (Outro, 3/4)

class GabiSebyDarius(Scene):
    """Quiet dusk candlelit room with an upright piano, three candles & framed portraits by a rainy window."""
    fog, fog_start, fog_end = (16, 16, 26), 14.0, 80.0
    sky = ((12, 14, 30), (42, 34, 56))
    light = dict(direction=(-0.3, 0.6, 0.5), ambient=0.28, diffuse=0.40, sky=0.10, tint=(0.88, 0.84, 0.96))
    CANDLES = ((-0.46, 1.38, -0.10), (0.0, 1.38, -0.06), (0.46, 1.38, -0.10))

    def build(self, m):
        # Warm timber room floor & walls with a large window behind the piano at z=2.6
        m.add(quad_xz(-5.5, -5.5, 5.5, 2.7, 0.0, (54, 40, 30), seg=6))
        m.add(box(11.0, 0.2, 8.4, (36, 32, 34), center=(0, 3.8, -1.4)))
        for sx in (-5.4, 5.4):
            m.add(box(0.25, 4.0, 8.4, (48, 42, 42), center=(sx, 2.0, -1.4)))
        # Window wall (left/right/bottom/top piers leaving wide panoramic window x=-2.8..2.8, y=0.9..3.3)
        m.add(box(2.7, 4.0, 0.28, (44, 38, 40), center=(-4.15, 2.0, 2.6)))
        m.add(box(2.7, 4.0, 0.28, (44, 38, 40), center=(4.15, 2.0, 2.6)))
        m.add(box(5.8, 0.9, 0.28, (44, 38, 40), center=(0, 0.45, 2.6)))
        m.add(box(5.8, 0.7, 0.28, (44, 38, 40), center=(0, 3.65, 2.6)))
        for x in (-1.0, 1.0):
            m.add(box(0.08, 2.4, 0.14, (34, 26, 22), center=(x, 2.1, 2.6)))
        m.add(box(5.6, 0.08, 0.14, (34, 26, 22), center=(0, 2.15, 2.6)))
        # Distant twilight Acaristan skyline visible outside the window
        city(m.add, 1212, 16, (-34, 34), (16, 48), (8, 22), "-z", y0=-9.0, lit=0.38, col=(34, 36, 48))
        # Upright piano at origin facing -z (toward the camera)
        walnut, dark_w = (60, 36, 24), (36, 22, 16)
        m.add(box(1.52, 1.32, 0.56, walnut, center=(0, 0.66, 0.0)))
        m.add(box(1.56, 0.06, 0.62, dark_w, center=(0, 1.34, 0.0)))
        m.add(box(1.48, 0.14, 0.34, dark_w, center=(0, 0.74, -0.34)))   # keybed
        for sx in (-0.68, 0.68):
            m.add(box(0.10, 0.74, 0.10, dark_w, center=(sx, 0.37, -0.44)))
        # Brass pedals
        for px in (-0.12, 0.0, 0.12):
            m.add(box(0.05, 0.04, 0.14, (186, 152, 74), center=(px, 0.08, -0.32)))
        # Piano bench
        m.add(box(0.92, 0.08, 0.36, walnut, center=(0, 0.48, -1.05)))
        for dx in (-0.38, 0.38):
            for dz in (-0.12, 0.12):
                m.add(box(0.06, 0.46, 0.06, dark_w, center=(dx, 0.23, -1.05 + dz)))
        # Three small framed portraits & three beeswax candle pillars on top of the piano
        for x, y, z in self.CANDLES:
            m.add(box(0.06, 0.16, 0.06, (232, 222, 198), center=(x, y + 0.08, z)))
            m.add(box(0.22, 0.28, 0.03, (30, 22, 18), center=(x, y + 0.14, z + 0.20)))
            m.add(box(0.16, 0.22, 0.035, (158, 146, 128), center=(x, y + 0.14, z + 0.195)))
        # Open sheet music on the stand
        m.add(box(0.46, 0.30, 0.02, (226, 218, 194), center=(0, 1.05, -0.29)))
        # Individual white & black keys as Parts for gentle playing animation
        self.wkey = Part(box(0.044, 0.03, 0.24, (236, 232, 220)))
        self.bkey = Part(box(0.028, 0.04, 0.15, (20, 20, 22)))
        self.rain = field(340, 121, (-4.5, 0.5, 3.2), (4.5, 5.5, 7.5))
        self.fall = np.random.default_rng(122).integers(8, 13, 340)
        self.dust = field(90, 123, (-3.0, 0.6, -2.5), (3.0, 3.2, 2.0))
        self.mote = Part(box(0.025, 0.025, 0.025, (255, 218, 152), emissive=True))

    def camera(self, f):
        # Continuous slow contemplative 3/4 arc in front of the piano & window
        a = -0.78 + 1.56 * (0.5 - 0.5 * math.cos(TAU * f.k))
        r_dist = 3.25 + 0.35 * math.sin(TAU * f.k)
        return (r_dist * math.sin(a), 1.48 + 0.16 * math.sin(TAU * f.k * 2), -r_dist * math.cos(a) - 0.15), (0.0, 1.18, 0.0), 44

    def frame(self, r, f):
        fl = 0.85 + 0.15 * math.sin(TAU * f.beat) + 0.22 * f.a["mid"]
        r.set_lights([
            dict(pos=(0.0, 1.72, -0.15), color=(255, 192, 108), intensity=1.45 * fl, range=7.0, kind="point"),
            dict(pos=(0.0, 2.2, 2.3), color=(110, 130, 185), intensity=0.55, range=8.0, kind="point"),
        ])
        r.set_pools([dict(pos=(0.0, 0.4, -0.8), range=4.5, color=(255, 182, 96), intensity=0.65 * fl)])
        # Animated keys depressing gently with the waltz
        active = int(f.beat * 2) % 24
        for k in range(24):
            x = -0.60 + k * 0.052
            dip = -0.015 if k in (active, (active + 4) % 24, (active + 7) % 24) else 0.0
            self.wkey.draw(r, (x, 0.825 + dip, -0.36))
            if k % 7 not in (2, 6) and k < 23:
                self.bkey.draw(r, (x + 0.026, 0.848, -0.31))
        for idx, (x, y, z) in enumerate(self.CANDLES):
            flick = 0.78 + 0.18 * math.sin(TAU * f.beat * 2 + idx * 2.1) + 0.2 * f.a["mid"]
            glow(r, (x, y + 0.20, z), (255, 182, 76), 0.72, flick, core=(255, 248, 214))
        pts = wrapped(self.rain, (-4.5, 0.5, 3.2), (4.5, 5.5, 7.5),
                      np.stack([np.zeros(340), -self.fall, np.zeros(340)], 1), f.k)
        r.add_lines3d([(tuple(p), tuple(p + np.array([0.04, -0.32, 0.0])), (120, 132, 168), 1) for p in pts], layer=1)
        dpts = wrapped(self.dust, (-3.0, 0.6, -2.5), (3.0, 3.2, 2.0), (0, 1, 0), f.k)
        self.mote.many(r, dpts)

    def post(self, surf, f):
        add_light(surf, (36, 22, 10), 0.25 * f.a["mid"])


# ---------------------------------------------------------------- 13. Wet Concrete (Early Combat, 4/4)

class WetConcrete(Scene):
    """Rain-drenched concrete loading yard firefight: KRAP van, burning barrel, Biribel behind barriers."""
    fog, fog_start, fog_end = (12, 16, 24), 10.0, 75.0
    sky = ((4, 6, 12), (20, 26, 40))
    light = dict(direction=(-0.3, 0.8, -0.2), ambient=0.26, diffuse=0.36, sky=0.10, tint=(0.74, 0.84, 1.0))

    def build(self, m):
        m.add(quad_xz(-70, -70, 70, 70, 0, (26, 28, 34), seg=12))
        # Warehouse & loading dock concrete walls
        for x in (-20, 20):
            B.panel_block(m.add, x, 10, 8, 12, 36, "+x" if x < 0 else "-x", seed=130 + x, col=(44, 46, 52),
                          lit=0.16, balconies=False)
        B.panel_block(m.add, 0, 32, 36, 14, 8, "-z", seed=139, col=(42, 44, 50), lit=0.20, balconies=False)
        # Shipping containers
        m.add(box(2.6, 2.7, 7.2, (86, 42, 38), center=(-8.5, 1.35, 6.0)))
        m.add(box(2.6, 2.7, 7.2, (42, 60, 76), center=(9.0, 1.35, 10.0)))
        # Real KRAP van asset (scaled cleanly) parked on the left
        van = _asset_mesh("krap_van", lambda: box(2.2, 2.2, 4.8, (50, 56, 62), center=(0, 1.1, 0)),
                          scale=0.68, yaw=22.0)
        m.add(van, t=(-6.2, 0.0, -2.5))
        # Jersey barriers
        for bx, bz, yaw in ((-1.2, -3.2, 8), (2.2, -2.8, -6), (-2.0, 9.5, -5), (3.4, 10.2, 10)):
            m.add(box(2.6, 0.95, 0.55, (84, 86, 88), center=(0, 0.475, 0)), C.rot_y(yaw), (bx, 0, bz))
        # Burning oil barrel on the right
        bar_m = _asset_mesh("barrel", lambda: box(0.66, 0.90, 0.66, (68, 44, 34), center=(0, 0.45, 0)))
        m.add(bar_m, t=(5.2, 0.0, -1.2))
        # Floodlight poles
        for fx_, fz_ in ((-11.5, 4.0), (11.5, 4.0)):
            m.add(box(0.22, 8.2, 0.22, (34, 36, 40), center=(fx_, 4.1, fz_)))
            m.add(box(0.8, 0.3, 0.4, (236, 242, 255), center=(fx_, 8.1, fz_), emissive=True))
        self.biribel = humanoid3d("biribel", rifle="rifle")
        self.biribel._rifle = ak_mesh()
        self.guards = [soldier() for _ in range(4)]
        for g in self.guards:
            g._rifle = ak_mesh()
        self.rain = field(760, 131, (-14, 0, -10), (14, 11, 22))
        self.fall = np.random.default_rng(132).integers(14, 20, 760)

    def camera(self, f):
        i, u = shot(f, 2)
        sh = 0.06 * f.a["kick"]
        if i % 4 == 0:
            return (-3.4 + 1.0 * u, 1.35 + sh, -6.8), (0.6, 1.3, 10.0), 48
        if i % 4 == 1:
            return (8.8 - 2.0 * u, 3.2 + sh, -8.0), (0.0, 1.5, 6.0), 50
        if i % 4 == 2:
            return (7.4, 1.4 + sh, -3.5 + 1.2 * u), (-2.0, 1.3, -1.5), 46
        return (-10.0 + 4.0 * u, 9.0 + sh, -10.0), (0.0, 1.2, 5.0), 52

    def frame(self, r, f):
        strobe = 1.0 if (f.beat % 2) < 0.45 else 0.15
        r.set_lights([
            dict(pos=(5.2, 1.6, -1.2), color=(255, 138, 48), intensity=1.4 + 0.3 * f.a["low"], range=14.0, kind="point"),
            dict(pos=(-11.0, 8.0, 4.0), color=(190, 214, 255), intensity=1.5, range=28.0, kind="point"),
            dict(pos=(-5.0, 2.2, -1.0), color=(255, 48, 36), intensity=1.2 * strobe, range=14.0, kind="point"),
        ])
        r.set_pools([
            dict(pos=(0.0, 3.0, 3.0), range=14.0, color=(150, 178, 224), intensity=0.8),
            dict(pos=(5.2, 1.0, -1.2), range=6.5, color=(255, 134, 46), intensity=0.9),
        ])
        _fire_sprites(r, f, ((5.2, 0.92, -1.2, 0.85),), seed0=130)
        glow(r, (-11.5, 8.0, 4.0), (200, 224, 255), 2.4, 0.85, core=(255, 255, 255))
        glow(r, (11.5, 8.0, 4.0), (200, 224, 255), 2.4, 0.85, core=(255, 255, 255))
        glow(r, (-5.2, 2.65, -2.5), (255, 46, 36), 1.4, strobe)
        r.add_sprite((5.2, 0.02, -1.2), fx.wet_reflection((255, 138, 48), 0, length_m=2.8), layer=1)
        r.add_sprite((-2.0, 0.02, 3.0), fx.wet_reflection((170, 200, 255), 0, length_m=3.6), layer=1)

        fire_pulse = hit(f.beat, [0, 1.5, 2, 3], 0.12)
        p_kneel = pose("kneel")
        for k in ("spine", "head_p", "lsh_p", "lsh_r", "lel", "rsh_p", "rsh_r", "rel", "rifle_p", "rifle_y"):
            if k in mv.POSES["aim"]:
                p_kneel[k] = mv.POSES["aim"][k]
        p_kneel["rifle_p"] = p_kneel.get("rifle_p", 0) - 4 * fire_pulse
        r.add_humanoid(self.biribel, p_kneel, (-1.0, 0, -4.1), 8)
        for idx, (gx, gz, yaw) in enumerate(((-3.0, 10.6, 172), (-0.4, 11.4, 180), (2.4, 11.2, -172), (5.2, 10.5, -162))):
            r.add_humanoid(self.guards[idx], pose("aim"), (gx, 0, gz), yaw)
        if fire_pulse > 0.45:
            glow(r, (-0.75, 1.18, -3.1), (255, 226, 148), 1.5, 1.0, core=(255, 255, 240))
            r.add_lines3d([((-0.75, 1.18, -3.1), (2.4, 1.35, 11.0), (255, 214, 128), 2)], layer=5)
        if hit(f.beat, [0.5, 2.5], 0.10) > 0.5:
            r.add_lines3d([((2.2, 1.42, 10.2), (-1.2, 0.92, -3.2), (255, 146, 82), 2)], layer=5)
            r.add_sprite((-1.2, 0.95, -3.2), fx.sparks(int(f.beat * 4) % 8, 40, n=12, speed_m=2.4, dur_ms=260),
                         layer=fx.FX_LAYER)
        pts = wrapped(self.rain, (-14, 0, -10), (14, 11, 22),
                      np.stack([np.zeros(760), -self.fall, np.zeros(760)], 1), f.k)
        streaks(r, pts, np.array([0.08, -0.45, 0.0]), (116, 128, 158))

    def post(self, surf, f):
        add_light(surf, (24, 34, 58), 0.48 * f.a["kick"])


# ---------------------------------------------------------------- 14. After Hours (M5 Quiet, 4/4)

class AfterHours(Scene):
    """Rain-soaked 2 AM capital boulevard under Martial Law: stranded tram wreck, neon & printworks light."""
    fog, fog_start, fog_end = (14, 16, 26), 8.0, 68.0
    sky = ((5, 7, 15), (22, 24, 40))
    light = dict(direction=(-0.2, 0.8, -0.3), ambient=0.25, diffuse=0.34, sky=0.09, tint=(0.74, 0.82, 1.0))
    LAMP = (-4.2, 4.8, 1.5)
    PRINT_WIN = (6.8, 5.2, 8.0)

    def build(self, m):
        m.add(quad_xz(-5.5, -40, 5.5, 64, 0, (22, 24, 30), seg=10))
        for x in (-6.8, 6.8):
            m.add(box(2.6, 0.16, 104, (44, 44, 50), center=(x, 0.08, 12), seg=10))
        # Tram rails down the center
        for rx in (-0.75, 0.75):
            m.add(box(0.08, 0.03, 104, (74, 76, 84), center=(rx, 0.015, 12), seg=10))
        for z in range(-28, 56, 16):
            for side, face in ((-1, "+x"), (1, "-x")):
                B.panel_block(m.add, side * 12.2, z, 8, 15 + (z * 5 % 7), 14, face, seed=140 + z * 3 + side,
                              col=(36, 38, 46), lit=0.16, balconies=False)
        # Warm glowing upstairs Printworks windows
        for dz in (-1.6, 0.0, 1.6):
            m.add(box(0.08, 1.3, 0.9, (255, 206, 124), center=(8.12, 5.2, 8.0 + dz), emissive=True))
        # Red propaganda neon across the boulevard
        B.letters(m.add, "КОМЕНДАНТ", (8.10, 8.6, 8.0), "-x", px=0.24, col=B.NEON_RED)
        # Stranded tram wreck angled across the rails
        tram = Mesh()
        tram.add(box(2.3, 2.7, 9.6, (108, 42, 36), center=(0, 1.75, 0), cols={"top": (76, 72, 68)}))
        tram.add(box(2.34, 0.9, 9.2, (210, 198, 168), center=(0, 2.25, 0)))
        for k in range(5):
            lit = k in (1, 2)
            tram.add(box(2.38, 0.75, 1.2, (255, 204, 126) if lit else (22, 26, 34),
                         center=(0, 2.25, -3.2 + k * 1.6), emissive=lit))
        tram.add(box(2.0, 0.45, 7.6, (22, 22, 26), center=(0, 0.25, 0)))
        m.add(tram, C.rot_y(16), (0.8, 0.0, 14.0))
        # Streetlamp near Biribel
        m.add(box(0.14, 4.9, 0.14, (32, 34, 38), center=(-5.6, 2.45, 1.5)))
        m.add(box(1.5, 0.1, 0.1, (32, 34, 38), center=(-4.9, 4.88, 1.5)))
        m.add(box(0.46, 0.12, 0.28, (255, 232, 164), center=self.LAMP, emissive=True))
        self.biribel = humanoid3d("biribel")
        self.rain = field(620, 141, (-8, 0, -8), (9, 10, 22))
        self.fall = np.random.default_rng(142).integers(12, 18, 620)

    def camera(self, f):
        i, u = shot(f, 2)
        if i % 4 == 0:
            return (-1.2 + 0.8 * u, 1.1, -9.0), (0.8, 2.2, 12.0), 48
        if i % 4 == 1:
            return (-2.2, 1.65, -2.0 + 0.7 * u), (-4.4, 1.45, 1.6), 44
        if i % 4 == 2:
            return (-4.8, 1.25, 3.5 + 0.8 * u), (7.8, 6.2, 8.0), 54
        return (2.8 - 1.2 * u, 2.6, -7.5 + 3.0 * u), (-1.5, 1.8, 6.0), 46

    def frame(self, r, f):
        fl = 0.85 + 0.18 * f.a["mid"]
        r.set_lights([
            dict(pos=self.LAMP, color=(255, 192, 114), intensity=1.45 * fl, range=9.0, kind="point"),
            dict(pos=(6.5, 5.2, 8.0), color=(255, 186, 104), intensity=1.1, range=12.0, kind="point"),
            dict(pos=(6.5, 8.4, 8.0), color=(255, 56, 48), intensity=0.9 + 0.3 * f.a["low"], range=14.0, kind="point"),
        ])
        r.set_pools([
            dict(pos=self.LAMP, range=6.0, color=(255, 186, 106), intensity=1.0 * fl),
            dict(pos=(1.0, 2.0, 13.0), range=7.0, color=(255, 180, 100), intensity=0.55),
        ])
        look = 18 * math.sin(TAU * f.beat / 8)
        r.add_humanoid(self.biribel, pose("stand", spine=4, head_y=24 + look, head_p=-10), (-4.5, 0.16, 1.6), 36)
        glow(r, self.LAMP, (255, 186, 94), 2.2, 0.85 + 0.15 * f.a["mid"], core=(255, 246, 214))
        glow(r, (8.0, 5.2, 8.0), (255, 194, 110), 2.4, 0.75)
        glow(r, (8.0, 8.6, 8.0), (255, 54, 46), 3.0, 0.65 + 0.25 * f.a["low"])
        # Subtle glowing manhole steam mist (no blocky cubes)
        for j in range(5):
            sy = ((j / 5.0 + f.k * 2.0) % 1.0) * 2.8 + 0.3
            glow(r, (-2.0 + 0.25 * math.sin(sy * 2 + j), sy, 5.0), (140, 152, 182), 1.4, 0.22 * (1.0 - sy / 3.4))
        r.add_sprite((self.LAMP[0], 0.02, self.LAMP[2]), fx.wet_reflection((255, 180, 96), 0, length_m=3.2), layer=1)
        r.add_sprite((4.2, 0.02, 8.0), fx.wet_reflection((255, 66, 54), 0, length_m=3.8), layer=1)
        pts = wrapped(self.rain, (-8, 0, -8), (9, 10, 22),
                      np.stack([np.zeros(620), -self.fall, np.zeros(620)], 1), f.k)
        streaks(r, pts, np.array([0.04, -0.38, 0.0]), (108, 120, 152))

    def post(self, surf, f):
        add_light(surf, (24, 28, 48), 0.35 * f.a["mid"])


# ---------------------------------------------------------------- 15. Cold Iron (M6 Combat, 6/8)

class ColdIron(Scene):
    """Frozen border rail yard ambush in 6/8: blizzard, iron boxcars, sweeping searchlight & blinking red signals."""
    fog, fog_start, fog_end = (26, 34, 50), 10.0, 80.0
    sky = ((10, 14, 24), (36, 46, 68))
    light = dict(direction=(-0.2, 0.7, -0.4), ambient=0.32, diffuse=0.40, sky=0.14, tint=(0.76, 0.86, 1.0))

    def build(self, m):
        m.add(quad_xz(-120, -120, 120, 120, 0, (164, 174, 192), seg=16))
        # Twin snow-dusted railway tracks along Z
        for cx in (-4.8, 4.8):
            m.add(box(3.2, 0.08, 140, (82, 84, 92), center=(cx, 0.04, 10), seg=12))
            for dx in (-0.72, 0.72):
                m.add(box(0.10, 0.12, 140, (48, 52, 60), center=(cx + dx, 0.12, 10), seg=12))
        # Rusted iron boxcars flanking the switchyard corridor
        for cx, cz, col in ((-4.8, 4.0, (92, 42, 36)), (-4.8, 22.0, (54, 66, 58)),
                            (4.8, 10.0, (76, 44, 38)), (4.8, -8.0, (52, 62, 58))):
            m.add(box(3.0, 3.1, 14.5, col, center=(cx, 1.95, cz), cols={"top": (190, 198, 212)}))
            m.add(box(2.5, 0.55, 13.0, (24, 26, 30), center=(cx, 0.35, cz)))
        # Concrete border customs gatehouse & floodlight tower at z=28
        m.add(box(18.0, 6.2, 6.0, (70, 74, 82), center=(0, 3.1, 30), cols={"top": (188, 196, 210)}))
        m.add(box(0.4, 11.0, 0.4, (44, 48, 54), center=(0, 5.5, 25.5)))
        m.add(box(2.4, 0.4, 0.6, (44, 48, 54), center=(0, 11.0, 25.5)))
        # Signal masts
        for sx, sz in ((-2.2, 14.0), (2.2, 0.0)):
            m.add(box(0.16, 4.8, 0.16, (38, 40, 44), center=(sx, 2.4, sz)))
            m.add(box(0.38, 0.75, 0.22, (24, 24, 28), center=(sx, 4.4, sz)))
        self.biribel = humanoid3d("biribel", rifle="rifle")
        self.biribel._rifle = ak_mesh()
        self.guards = [soldier() for _ in range(4)]
        for g in self.guards:
            g._rifle = ak_mesh()
        self.snow = field(520, 151, (-16, 0, -12), (16, 11, 30))
        self.snow_cyc = np.random.default_rng(152).integers(10, 15, 520)

    def camera(self, f):
        i, u = shot(f, 2)
        sh = 0.05 * f.a["kick"]
        if i % 4 == 0:
            return (-1.6 + 0.8 * u, 1.5 + sh, -9.5 + 1.5 * u), (0.4, 1.8, 16.0), 50
        if i % 4 == 1:
            return (9.5 - 2.0 * u, 8.2 + sh, -6.0), (0.0, 1.6, 12.0), 50
        if i % 4 == 2:
            return (1.6, 1.4 + sh, -4.8 + 0.8 * u), (-1.4, 1.5, 4.0), 44
        return (-2.4 + 2.4 * u, 2.2 + sh, 20.0), (0.0, 1.6, -2.0), 52

    def frame(self, r, f):
        sweep_x = 8.0 * math.sin(TAU * f.k * 2)
        tgt = np.array([sweep_x, 0.0, 4.0 + 4.0 * math.cos(TAU * f.k * 2)])
        tower = np.array([0.0, 10.8, 25.0])
        sig_on = (f.beat % 6.0) < 1.8 or 3.0 <= (f.beat % 6.0) < 4.5
        r.set_lights([
            dict(pos=tuple(tower), dir=tuple(norm(tgt - tower)), cone=math.cos(math.radians(14)),
                 range=45.0, intensity=2.2, color=(200, 224, 255), kind="spot"),
            dict(pos=(-2.2, 4.4, 14.0), color=(255, 52, 36), intensity=1.1 if sig_on else 0.2, range=10.0, kind="point"),
        ])
        r.set_pools([dict(pos=tuple(tgt + (0, 1.0, 0)), range=5.0, color=(190, 218, 255), intensity=1.1)])
        glow(r, tower, (220, 236, 255), 2.2, 0.95, core=(255, 255, 255))
        glow(r, (-2.2, 4.4, 13.8), (255, 48, 36), 1.1, 1.0 if sig_on else 0.15)
        glow(r, (2.2, 4.4, -0.2), (255, 178, 56), 1.1, 0.15 if sig_on else 1.0)
        # Biribel advancing down the yard corridor
        r.add_humanoid(self.biribel, pose("crouch", spine=16, rsh_p=55, rel=35, lsh_p=50, lel=45),
                       (-1.2, 0, -2.0 + 1.2 * math.sin(TAU * f.k)), 6)
        for idx, (gx, gz) in enumerate(((-1.8, 16.5), (1.5, 17.5), (-0.4, 23.0), (2.2, 22.0))):
            r.add_humanoid(self.guards[idx], pose("aim"), (gx, 0, gz), 180)
        if hit(f.beat, [0, 3], 0.15, 6.0) > 0.45:
            glow(r, (-0.95, 1.25, -1.0), (255, 224, 148), 1.3, 1.0, core=(255, 255, 240))
            r.add_lines3d([((-0.95, 1.25, -1.0), (1.5, 1.4, 17.5), (255, 210, 130), 2)], layer=5)
        pts = wrapped(self.snow, (-16, 0, -12), (16, 11, 30),
                      np.stack([self.snow_cyc, -np.ones(520) * 3, -np.ones(520) * 2], 1), f.k)
        streaks(r, pts, np.array([0.46, -0.11, -0.08]), (228, 236, 250))

    def post(self, surf, f):
        add_light(surf, (44, 58, 86), 0.45 * f.a["kick"])


# ---------------------------------------------------------------- 16. Mending Wire (M7 Farm Daytime, 3/4)

class MendingWire(Scene):
    """Golden Carpathian sunrise on Bodi's farm: green hills, timber barn, tractor, grazing pigs & circling birds."""
    fog, fog_start, fog_end = (218, 182, 140), 65.0, 380.0
    sky = ((68, 122, 192), (244, 202, 144))
    SUN = (0.32, 0.22, 1.0)
    light = dict(direction=(0.35, 0.45, 0.85), ambient=0.52, diffuse=0.72, sky=0.18, tint=(1.0, 0.90, 0.72))

    def ground_h(self, x, z):
        d = math.hypot(x, z - 8.0)
        rise = smooth((d - 42.0) / 85.0)
        return rise * (4.0 + 13.0 * (0.5 + 0.5 * self.gn(x, z)))

    def ground_col(self, x, y, z, ny):
        n = self.gn(x * 3, z * 3)
        if abs(x) < 10 and -8 < z < 12:
            return mix((102, 86, 58), (84, 96, 54), smooth((math.hypot(x, z - 2) - 5) / 6))
        c = mix((78, 108, 52), (110, 128, 62), 0.5 + 0.5 * n)
        return mix(c, (124, 118, 86), smooth((y - 24) / 24))

    def build(self, m):
        rng = np.random.default_rng(1616)
        self.gn = noise2(161, 3, 1 / 120.0)
        terrain(m, -180, -140, 180, 220, 6.0, self.ground_h, self.ground_col, 0)
        _barn(m, -7.5, 13.0, yaw=18, burning=False)
        _fence_run(m, -16, 2.5, 14, 2.5, 10, col=(98, 72, 46))
        _fence_run(m, 14, 2.5, 14, 16, 5, col=(98, 72, 46))
        # Golden hay bales
        for hx, hz in ((6.5, 7.5), (8.2, 8.2), (7.2, 6.0), (-12.5, 7.5)):
            m.add(box(1.5, 1.0, 1.1, (194, 158, 76), center=(hx, 0.5, hz)))
        # Real baked tractor_m7 + grazing pigs
        trac = _asset_mesh("tractor_m7", lambda: box(2.4, 2.2, 3.6, (158, 48, 36), center=(0, 1.1, 0)),
                           scale=0.95, yaw=-65.0)
        m.add(trac, t=(4.8, 0.0, 11.2))
        for px, pz, pyaw in ((-2.5, 6.8, 35), (-0.8, 8.2, -50), (1.4, 6.4, 120)):
            pig = _asset_mesh("pig", lambda: box(0.9, 0.5, 0.45, (214, 156, 142), center=(0, 0.25, 0)),
                              scale=1.1, yaw=pyaw)
            m.add(pig, t=(px, 0.0, pz))
        _pine_ring(m, rng, 34, 26, 70, 5.0, 10.0, (46, 78, 42))
        self.biribel = humanoid3d("biribel")
        self.bodi = humanoid3d("bodi")
        self.birds = [(rng.uniform(10, 24), rng.uniform(9, 17), 1 if i % 2 else -1, i * 0.55) for i in range(12)]
        self.pollen = field(120, 164, (-12, 0.8, -6), (12, 6.0, 14))
        self.mote = Part(box(0.04, 0.04, 0.04, (255, 240, 184), emissive=True))

    def camera(self, f):
        i, u = shot(f, 4)
        if i % 2 == 0:
            a = -0.45 + 0.80 * smooth(u)
            return (11.0 * math.sin(a), 1.65 + 0.9 * smooth(u), 2.0 - 11.0 * math.cos(a)), (0.5, 2.6, 12.0), 50
        return (-5.5 + 4.2 * u, 1.55, -2.8), (3.8, 2.3, 12.0), 48

    def backdrop(self, surf, f):
        disc_on_sky(self.r, surf, self.SUN, 24, (255, 242, 198), (236, 168, 84), int(150 + 20 * f.a["mid"]))

    def frame(self, r, f):
        breath = 2.0 * math.sin(TAU * f.beat / 3)
        r.add_humanoid(self.biribel, pose("stand", spine=4 + breath, head_y=12 * math.sin(TAU * f.k), head_p=-4),
                       (-2.6, 0.0, 1.6), 22)
        r.add_humanoid(self.bodi, pose("stand", spine=3 - breath, head_y=-14 + 10 * math.sin(TAU * f.k)),
                       (-0.9, 0.0, 1.5), -18)
        for rad, h, cyc, ph in self.birds:
            a = TAU * (cyc * f.k) + ph * TAU
            c = np.array([2 + rad * math.cos(a), h + math.sin(a * 2) * 0.5, 16 + rad * math.sin(a)])
            fwd = norm((-math.sin(a) * np.sign(cyc), 0, math.cos(a) * np.sign(cyc)))
            side = np.cross(fwd, (0, 1, 0))
            flap = math.radians(34) * math.sin(TAU * (f.beat * 1.5 + ph))
            tips = [c + side * s * 0.48 * math.cos(flap) + np.array([0, 0.48 * math.sin(flap), 0]) for s in (-1, 1)]
            r.add_dynamic([tuple(c + fwd * 0.16), tuple(c - fwd * 0.12), tuple(tips[0]), tuple(tips[1])],
                          [((0, 1, 2), (38, 36, 40), 2, True, None, False),
                           ((0, 3, 1), (38, 36, 40), 2, True, None, False)])
        pts = wrapped(self.pollen, (-12, 0.8, -6), (12, 6.0, 14), (1, 0, 0), f.k)
        self.mote.many(r, pts)

    def post(self, surf, f):
        add_light(surf, (40, 28, 10), 0.25 * f.a["mid"])


# ---------------------------------------------------------------- 17. Cold Marble (M8 Duty Mansion, 4/4)

class ColdMarble(Scene):
    """Retardovici's marble grand hall: checkered marble, colonnade, crimson stairs, chandelier & balcony silhouette."""
    fog, fog_start, fog_end = (14, 16, 26), 14.0, 72.0
    sky = ((8, 10, 20), (20, 24, 42))
    light = dict(direction=(0.2, 0.85, -0.3), ambient=0.30, diffuse=0.48, sky=0.12, tint=(0.86, 0.88, 1.0))
    CHAND = (0.0, 8.2, 3.0)

    def build(self, m):
        def tiles(i, j):
            return (156, 152, 146) if (i + j) % 2 == 0 else (40, 42, 50)
        m.add(quad_xz(-14, -22, 14, 24, 0, None, 0, seg=2, colfn=tiles))
        # Crimson ceremonial carpet
        m.add(quad_xz(-2.6, -20, 2.6, 12.0, 0.015, (118, 22, 26), 1))
        m.add(quad_xz(-2.8, -20, -2.6, 12.0, 0.016, (186, 150, 72), 1))
        m.add(quad_xz(2.6, -20, 2.8, 12.0, 0.016, (186, 150, 72), 1))
        # Walls & coffered ceiling
        marble, trim = (132, 128, 124), (82, 78, 76)
        for sx in (-13.8, 13.8):
            m.add(box(0.5, 12.0, 48.0, marble, center=(sx, 6.0, 1.0), seg=6))
            # Tall moonlit arched windows on side walls
            for z in (-10, -2, 6, 14):
                m.add(box(0.12, 6.2, 2.6, (148, 174, 224), center=(sx - 0.3 * np.sign(sx), 6.2, z), emissive=True))
        m.add(box(28.0, 12.0, 0.6, marble, center=(0, 6.0, 24.3)))
        m.add(box(28.0, 12.0, 0.6, marble, center=(0, 6.0, -22.3)))
        m.add(box(28.0, 0.5, 48.0, (46, 44, 50), center=(0, 12.0, 1.0), seg=6))
        # Twin rows of fluted marble columns
        for sx in (-8.2, 8.2):
            for z in (-14, -8, -2, 4, 10, 16):
                m.add(box(1.1, 11.4, 1.1, (164, 160, 154), center=(sx, 5.7, z)))
                m.add(box(1.5, 0.55, 1.5, trim, center=(sx, 0.28, z)))
                m.add(box(1.5, 0.55, 1.5, trim, center=(sx, 11.5, z)))
        # Grand staircase up to upper balcony at y=4.2 m, z=15..24
        for step in range(12):
            y = (step + 1) * 0.35
            z = 11.5 + step * 0.45
            m.add(box(6.4, 0.36, 0.50, (148, 144, 138), center=(0, y - 0.18, z)))
            m.add(box(4.8, 0.02, 0.52, (118, 22, 26), center=(0, y + 0.01, z)))
        m.add(box(27.0, 0.45, 7.4, (138, 134, 128), center=(0, 4.0, 20.5)))
        # Balcony balustrade
        for x in range(-12, 13, 2):
            if abs(x) > 2:
                m.add(box(0.22, 1.05, 0.22, (168, 164, 158), center=(x, 4.75, 16.9)))
        m.add(box(27.0, 0.18, 0.34, trim, center=(0, 5.3, 16.9)))
        # Monumental brass & crystal chandelier
        cx, cy, cz = self.CHAND
        m.add(box(0.14, 3.8, 0.14, (156, 128, 66), center=(cx, cy + 1.9, cz)))
        for rad, dy, n_l in ((2.4, 0.0, 12), (1.4, -0.7, 8)):
            for k in range(n_l):
                a = TAU * k / n_l
                lx, lz = cx + math.sin(a) * rad, cz + math.cos(a) * rad
                m.add(box(0.18, 0.32, 0.18, (255, 228, 164), center=(lx, cy + dy, lz), emissive=True))
                m.add(box(0.10, 0.10, rad, (148, 120, 62)), C.rot_y(math.degrees(a)), (cx + math.sin(a) * rad * 0.5, cy + dy - 0.1, cz + math.cos(a) * rad * 0.5))
        self.president = humanoid3d("president")
        self.guards = [soldier() for _ in range(4)]
        for g in self.guards:
            g._rifle = ak_mesh()

    def camera(self, f):
        i, u = shot(f, 2)
        sh = 0.04 * f.a["kick"]
        if i % 4 == 0:
            return (0.0, 2.2 + sh, -15.5 + 3.0 * u), (0.0, 4.4, 16.0), 48
        if i % 4 == 1:
            return (-6.2 + 1.0 * u, 2.6 + sh, -8.0 + 5.0 * u), (2.0, 4.2, 14.0), 46
        if i % 4 == 2:
            return (-3.2 + 1.6 * u, 6.75 + sh, 17.8), (0.0, 2.8, 1.0), 52
        return (8.4 - 1.4 * u, 2.3 + sh, 1.5), (0.0, 5.4, 16.5), 50

    def frame(self, r, f):
        ch_k = 1.0 + 0.30 * f.a["low"] + 0.25 * f.a["kick"]
        r.set_lights([
            dict(pos=self.CHAND, color=(255, 214, 140), intensity=1.7 * ch_k, range=26.0, kind="point"),
            dict(pos=(0.0, 7.0, 17.5), color=(255, 200, 128), intensity=1.1, range=16.0, kind="point"),
            dict(pos=(-11.5, 6.0, 2.0), color=(126, 158, 224), intensity=0.95, range=18.0, kind="point"),
        ])
        r.set_pools([
            dict(pos=(0.0, 1.5, 3.0), range=14.0, color=(255, 206, 132), intensity=0.85 * ch_k),
            dict(pos=(0.0, 4.5, 18.0), range=8.0, color=(255, 192, 118), intensity=0.65),
        ])
        glow(r, self.CHAND, (255, 214, 130), 3.6, 0.85 + 0.25 * f.a["kick"], core=(255, 250, 232))
        for k in range(6):
            a = TAU * k / 6
            glow(r, (math.sin(a) * 2.4, self.CHAND[1], self.CHAND[2] + math.cos(a) * 2.4), (255, 218, 138), 0.9, 0.75)
        # President Retardovici overlooking from the balcony
        r.add_humanoid(self.president, pose("stand", spine=3, head_p=8, head_y=12 * math.sin(TAU * f.k)),
                       (0.0, 4.22, 17.6), 180)
        # Guards posted symmetrically along the marble colonnade
        for idx, (gx, gz, yaw) in enumerate(((-5.2, 6.0, 155), (5.2, 6.0, -155), (-5.2, -4.0, 165), (5.2, -4.0, -165))):
            r.add_humanoid(self.guards[idx], pose("ready"), (gx, 0.0, gz), yaw)

    def post(self, surf, f):
        add_light(surf, (40, 32, 18), 0.35 * f.a["kick"])


# ---------------------------------------------------------------- 18. To the Crossing (M8 Revenge Chase, 4/4)

class ToTheCrossing(Scene):
    """High-octane diesel highway chase: Bodi's tractor + flatbed trailer, Biribel on the LMG, Guard trucks pursuing."""
    fog, fog_start, fog_end = (16, 18, 30), 22.0, 165.0
    sky = ((6, 8, 18), (38, 30, 50))
    light = dict(direction=(0.3, 0.5, 0.6), ambient=0.28, diffuse=0.42, sky=0.10, tint=(0.82, 0.82, 1.0))
    SPAN = 240.0
    MOON = (-0.28, 0.28, 1.0)

    def build(self, m):
        rng = np.random.default_rng(1818)
        m.add(quad_xz(-420, -420, 420, 420, -0.02, (28, 32, 28)))
        m.add(quad_xz(-4.5, -420, 4.5, 420, 0.0, (36, 36, 42)))
        for i in range(36):
            a = TAU * i / 36
            rr = rng.uniform(220, 310)
            peak(m, math.sin(a) * rr, math.cos(a) * rr, rng.uniform(36, 70), rng.uniform(26, 62), (20, 22, 34))
        self.dash = Part(box(0.16, 0.02, 2.4, (210, 198, 154)))
        self.pole = Part(mesh_of(box(0.22, 6.8, 0.22, (48, 40, 34), center=(0, 3.4, 0)),
                                 box(2.0, 0.14, 0.14, (48, 40, 34), center=(0, 6.4, 0))))
        seg = Mesh()
        for _ in range(56):
            x = rng.choice([-1, 1]) * rng.uniform(10, 64)
            peak(seg, x, rng.uniform(0, 60), rng.uniform(0.9, 1.7), rng.uniform(3.5, 8.0), (22, 36, 28))
        self.seg = Part(seg)
        # Hero tractor (real baked asset oriented +z) + wooden flatbed trailer
        trac = _asset_mesh("tractor_m7", lambda: box(2.4, 2.3, 3.6, (150, 44, 34), center=(0, 1.15, 0)),
                           scale=0.95, yaw=-90.0)
        self.tractor = Part(trac)
        trl = Mesh()
        trl.add(box(2.4, 0.22, 4.6, (76, 52, 34), center=(0, 0.92, 0)))
        for sx in (-1.16, 1.16):
            trl.add(box(0.10, 0.65, 4.6, (66, 44, 28), center=(sx, 1.35, 0)))
            trl.add(box(0.32, 0.84, 0.84, (14, 14, 16), center=(sx, 0.42, -0.8)))
        trl.add(box(2.4, 0.65, 0.12, (66, 44, 28), center=(0, 1.35, 2.25)))
        trl.add(box(1.1, 0.72, 0.9, (158, 128, 64), center=(-0.45, 1.38, 0.9)))
        # Pintle LMG stand at rear of trailer
        trl.add(box(0.10, 1.15, 0.10, (34, 36, 40), center=(0.0, 1.55, -1.7)))
        self.trailer = Part(trl)
        self.truck = Part(_truck_mesh())
        self.biribel = humanoid3d("biribel", rifle="lmg")
        self.bodi = humanoid3d("bodi")
        self.dust = field(130, 182, (-7, 0.2, -32), (7, 3.6, 8))

    def camera(self, f):
        i, u = shot(f, 2)
        sh = 0.05 * f.a["kick"]
        if i % 6 == 0:
            return (1.6 + 0.5 * u, 2.7 + sh, -3.5), (0.0, 1.5, -24.0), 54
        if i % 6 == 1:
            return (-6.8, 1.65 + sh, -2.5 + 3.0 * u), (0.0, 1.5, -1.5), 48
        if i % 6 == 2:
            return (3.6 - 0.8 * u, 1.6 + sh, 10.5), (0.0, 1.4, -2.0), 46
        if i % 6 == 3:
            return (-5.6 + 1.0 * u, 3.1 + sh, -11.5), (0.0, 1.4, -1.0), 50
        if i % 6 == 4:
            return (11.5 - 3.0 * u, 9.5 + sh, -10.0), (0.0, 1.2, -8.0), 52
        return (-1.35 + 0.4 * u, 2.25 + sh, -3.6), (0.2, 1.9, -12.0), 44

    def backdrop(self, surf, f):
        stars(self.r, surf, seed=18, n=110)
        disc_on_sky(self.r, surf, self.MOON, 10, (230, 232, 222), (46, 50, 74), 60)

    def frame(self, r, f):
        shift = (self.SPAN * 2 * f.k) % self.SPAN
        bob = 0.045 * f.a["kick"] + 0.02 * math.sin(TAU * f.beat * 2)
        t1_z = -17.5 + 1.8 * math.sin(TAU * f.k * 2)
        t2_z = -27.0 + 2.2 * math.cos(TAU * f.k * 2)
        r.set_lights([
            dict(pos=(0, 1.4, 5.4), dir=tuple(norm((0, -0.14, 1.0))), cone=math.cos(math.radians(24)),
                 range=44.0, intensity=1.7, color=(255, 238, 194), kind="spot"),
            dict(pos=(-1.8, 1.4, t1_z + 3.8), dir=tuple(norm((0.08, -0.10, 1.0))), cone=math.cos(math.radians(22)),
                 range=38.0, intensity=1.9, color=(255, 244, 212), kind="spot"),
        ])
        r.set_pools([dict(pos=(0, 2.0, -10.0), range=11.0, color=(220, 210, 178), intensity=0.8)])
        zs = (np.arange(0, self.SPAN, 6.0) - shift) % self.SPAN - 80
        self.dash.many(r, np.stack([np.zeros_like(zs), np.full_like(zs, 0.012), zs], 1))
        zp = (np.arange(0, self.SPAN, 12.0) - shift) % self.SPAN - 80
        self.pole.many(r, np.stack([np.full_like(zp, 6.2), np.zeros_like(zp), zp], 1))
        segz = (np.arange(0, self.SPAN, 60.0) - shift) % self.SPAN - 80
        self.seg.many(r, np.stack([np.zeros_like(segz), np.zeros_like(segz), segz], 1))

        # Hero tractor + flatbed trailer
        self.tractor.draw(r, (0.0, bob, 2.4))
        self.trailer.draw(r, (0.0, bob * 0.85, -2.5))
        r.add_humanoid(self.bodi, pose("crouch", spine=8), (0.0, 1.15 + bob, 1.8), 0)
        # Biribel firing rear LMG toward pursuing trucks
        burst = hit(f.beat, [0, 0.5, 1, 2, 2.5, 3], 0.10)
        r.add_humanoid(self.biribel, pose("aim", spine=10 - 3 * burst, head_p=4), (0.0, 1.03 + bob, -3.5), 180)
        if burst > 0.42:
            glow(r, (0.0, 2.15 + bob, -4.45), (255, 224, 136), 1.6, 1.0, core=(255, 255, 240))
            r.add_lines3d([((0.0, 2.15 + bob, -4.45), (-1.6, 1.4, t1_z + 2.5), (255, 214, 118), 2)], layer=5)
        # Pursuing Guard trucks + blinding headlights
        self.truck.draw(r, (-1.9, bob * 0.7, t1_z))
        self.truck.draw(r, (2.1, bob * 0.9, t2_z))
        for tx, tz in ((-1.9, t1_z), (2.1, t2_z)):
            for dx in (-0.75, 0.75):
                glow(r, (tx + dx, 1.25, tz + 3.92), (255, 242, 206), 1.3, 0.95, core=(255, 255, 246))
        pts = wrapped(self.dust, (-7, 0.2, -32), (7, 3.6, 8), (0, 0, -6), f.k)
        streaks(r, pts, np.array([0.0, 0.06, -1.0]), (168, 154, 138))

    def post(self, surf, f):
        add_light(surf, (46, 30, 16), 0.45 * f.a["kick"])


# ---------------------------------------------------------------- 19. Paper Trail (Dostoevsky / Tolstoy Elegy, 3/4)

class PaperTrail(Scene):
    """Dostoevsky / Tolstoy winter elegy: frozen boxcar threshold, lantern & notebook, Orthodox onion-dome belltower in snow."""
    fog, fog_start, fog_end = (14, 20, 36), 10.0, 82.0
    sky = ((6, 10, 24), (24, 34, 58))
    light = dict(direction=(-0.25, 0.65, 0.45), ambient=0.26, diffuse=0.38, sky=0.14, tint=(0.74, 0.84, 1.0))
    MOON = (-0.28, 0.34, 1.0)
    LANTERN = (-1.15, 1.08, -0.65)
    BELL_PIVOT = (2.2, 13.8, 22.0)

    def _onion_dome(self, m, cx, y0, cz, r, h, col, gold=(188, 156, 78)):
        """Tiered Russian Orthodox onion dome & cross atop a drum."""
        # Drum
        m.add(box(r * 1.4, h * 0.38, r * 1.4, (132, 136, 144), center=(cx, y0 + h * 0.19, cz)))
        # Bulging onion tiers
        tiers = ((0.0, 0.78), (0.20, 1.08), (0.45, 0.94), (0.68, 0.56), (0.85, 0.24))
        for k in range(len(tiers) - 1):
            u0, s0 = tiers[k]
            u1, s1 = tiers[k + 1]
            ya, yb = y0 + h * (0.38 + 0.62 * u0), y0 + h * (0.38 + 0.62 * u1)
            ra, rb = r * s0, r * s1
            for i in range(8):
                a0, a1 = TAU * i / 8, TAU * (i + 1) / 8
                p0 = (cx + math.sin(a0) * ra, ya, cz + math.cos(a0) * ra)
                p1 = (cx + math.sin(a1) * ra, ya, cz + math.cos(a1) * ra)
                p2 = (cx + math.sin(a1) * rb, yb, cz + math.cos(a1) * rb)
                p3 = (cx + math.sin(a0) * rb, yb, cz + math.cos(a0) * rb)
                m.face([p0, p3, p2, p1], col, 2)
        # Spire + Orthodox cross
        top_y = y0 + h
        m.add(box(0.12, 1.9, 0.12, gold, center=(cx, top_y + 0.95, cz)))
        m.add(box(0.95, 0.10, 0.10, gold, center=(cx, top_y + 1.30, cz)))
        m.add(box(0.55, 0.08, 0.08, gold, center=(cx, top_y + 1.65, cz)))
        m.add(box(0.58, 0.08, 0.08, gold), C.rot_z(22), (cx, top_y + 0.85, cz))

    def build(self, m):
        # Snow-covered stone courtyard outside the freight car
        m.add(quad_xz(-90, -40, 90, 110, -0.65, (158, 168, 188), seg=16))
        # Dark wooden freight-car interior around the origin (open wide doorway on +z side x=-1.7..1.7)
        wood, dark_w, iron = (46, 34, 26), (28, 22, 18), (34, 36, 40)
        m.add(box(7.2, 0.20, 3.6, wood, center=(0, -0.10, -1.6)))            # floor
        m.add(box(7.2, 0.22, 3.8, dark_w, center=(0, 3.05, -1.6)))          # ceiling
        m.add(box(7.2, 3.2, 0.22, dark_w, center=(0, 1.5, -3.4)))           # back wall
        for sx in (-3.55, 3.55):
            m.add(box(0.22, 3.2, 3.6, wood, center=(sx, 1.5, -1.6)))
        # Open doorway flanking walls on +z (leaving wide 3.4 m opening)
        m.add(box(1.9, 3.2, 0.20, wood, center=(-2.65, 1.5, 0.15)))
        m.add(box(1.9, 3.2, 0.20, wood, center=(2.65, 1.5, 0.15)))
        m.add(box(3.8, 0.35, 0.24, iron, center=(0, 2.85, 0.15)))           # iron lintel
        # Wooden crate table inside left of doorway with oil lantern, Volkov's open black notebook & loose papers
        m.add(box(1.15, 0.86, 0.78, (64, 46, 30), center=(-1.15, 0.43, -0.65)))
        # Brass oil lantern
        lx, ly, lz = self.LANTERN
        m.add(box(0.22, 0.10, 0.22, (132, 102, 52), center=(lx, ly - 0.18, lz)))
        m.add(box(0.16, 0.26, 0.16, (255, 224, 146), center=(lx, ly, lz), emissive=True))
        m.add(box(0.24, 0.08, 0.24, (108, 82, 42), center=(lx, ly + 0.16, lz)))
        # Volkov's open black notebook + scattered dossier sheets
        m.add(box(0.36, 0.025, 0.28, (18, 18, 22), center=(-0.82, 0.875, -0.52)))
        m.add(box(0.32, 0.015, 0.24, (224, 216, 192), center=(-0.82, 0.892, -0.52)))
        for px, pz, pyaw in ((-1.42, -0.46, 18), (-1.28, -0.84, -24), (-0.68, -0.82, 12)):
            m.add(box(0.24, 0.008, 0.18, (212, 206, 186), center=(0, 0.87, 0)), C.rot_y(pyaw), (px, 0, pz))

        # 19th-century St. Petersburg stone courtyard walls + towering Russian Orthodox Cathedral Belltower
        stone, snow_cap, slate = (126, 130, 140), (196, 206, 222), (48, 56, 74)
        bx, bz = self.BELL_PIVOT[0], self.BELL_PIVOT[2]
        # Cathedral nave + snow-topped roof
        m.add(box(14.0, 9.0, 10.0, stone, center=(bx - 4.0, 3.85, bz + 5.5)))
        m.add(box(14.6, 0.5, 10.6, snow_cap, center=(bx - 4.0, 8.55, bz + 5.5)))
        self._onion_dome(m, bx - 7.5, 8.8, bz + 5.5, 1.8, 3.8, slate)
        self._onion_dome(m, bx - 1.0, 8.8, bz + 7.5, 1.6, 3.4, slate)
        # Main tall belltower shaft (open belfry arches y=11.0..14.6)
        m.add(box(5.6, 11.4, 5.6, stone, center=(bx, 5.05, bz)))
        m.add(box(6.2, 0.5, 6.2, snow_cap, center=(bx, 10.85, bz)))
        # Four belfry corner piers leaving open archways so the swinging bronze bell is silhouetted clearly
        for dx in (-2.2, 2.2):
            for dz in (-2.2, 2.2):
                m.add(box(0.95, 3.8, 0.95, stone, center=(bx + dx, 12.85, bz + dz)))
        m.add(box(5.8, 0.65, 5.8, snow_cap, center=(bx, 14.95, bz)))
        self._onion_dome(m, bx, 15.25, bz, 2.5, 5.6, (176, 144, 68))
        # Warm glowing cathedral arched lancet windows below
        for dx in (-1.2, 1.2):
            m.add(box(0.75, 2.4, 0.14, (255, 198, 108), center=(bx + dx, 5.6, bz - 2.82), emissive=True))
        # Flanking snow-dusted historic courtyard blocks & iron lamp posts
        for sx in (-16, 18):
            m.add(box(10, 11, 22, (74, 78, 92), center=(sx, 4.85, 18), cols={"top": snow_cap}))
            for zz in (10, 16, 22):
                m.add(box(0.12, 1.6, 1.1, (255, 196, 110), center=(sx - 5.04 * np.sign(sx), 5.6, zz), emissive=True))
        for lx_, lz_ in ((-6.0, 11.5), (9.0, 13.0)):
            m.add(box(0.16, 4.6, 0.16, (30, 32, 38), center=(lx_, 1.65, lz_)))
            m.add(box(0.36, 0.48, 0.36, (255, 210, 132), center=(lx_, 4.15, lz_), emissive=True))

        self.bell = Part(_bell_mesh(1.9, col=(152, 124, 72)))
        self.biribel = humanoid3d("biribel")
        self.snow = field(820, 191, (-14, -0.5, -2), (16, 18, 30))
        self.snow_cyc = np.random.default_rng(192).integers(2, 5, 820)

    def camera(self, f):
        i, u = shot(f, 2)
        if i % 4 == 0:
            # Inside the boxcar past the warm lantern & notebook, framing Biribel & the Orthodox cathedral through the doorway
            return (-0.75 + 0.25 * u, 1.48, -2.65 + 0.12 * u), (0.8, 5.0, 18.0), 52
        if i % 4 == 1:
            # Slow snow-courtyard glide framing the full Russian Orthodox cathedral, swinging bronze bell, golden onion dome & cross
            return (-6.6 + 3.2 * u, 4.4 + 0.8 * u, 0.2), (1.8, 13.8, 22.0), 54
        if i % 4 == 2:
            # Intimate profile of Biribel at the frosty doorway beside the lantern & Volkov's notebook
            return (1.65 - 0.25 * u, 1.48, 2.2), (-0.45, 1.38, -0.45), 42
        # Vast Russian winter crane pulling back from the tiny warm lantern-lit boxcar doorway into the freezing snow
        return (4.6 + 2.6 * u, 2.2 + 1.4 * u, 5.8 + 2.2 * u), (-0.3, 1.4, -0.6), 48

    def backdrop(self, surf, f):
        stars(self.r, surf, seed=19, n=130, col=(164, 178, 212))
        disc_on_sky(self.r, surf, self.MOON, 12, (230, 236, 248), (44, 60, 98), 78)

    def frame(self, r, f):
        fl = 0.86 + 0.14 * math.sin(TAU * f.beat) + 0.22 * f.a["mid"]
        r.set_lights([
            dict(pos=self.LANTERN, color=(255, 182, 88), intensity=1.65 * fl, range=8.5, kind="point"),
            dict(pos=(self.BELL_PIVOT[0], 13.4, self.BELL_PIVOT[2] - 1.5), color=(255, 198, 118),
                 intensity=1.4 + 0.4 * f.a["low"], range=14.0, kind="point"),
            dict(pos=(-6.0, 4.2, 11.5), color=(255, 196, 114), intensity=1.0, range=12.0, kind="point"),
        ])
        r.set_pools([
            dict(pos=(self.LANTERN[0], 0.3, self.LANTERN[2]), range=5.5, color=(255, 178, 86), intensity=0.95 * fl),
            dict(pos=(-6.0, 0.2, 11.5), range=7.0, color=(255, 192, 112), intensity=0.65),
        ])
        glow(r, self.LANTERN, (255, 184, 86), 1.45, 0.85 + 0.15 * f.a["mid"], core=(255, 248, 218))
        glow(r, (-6.0, 4.15, 11.5), (255, 198, 114), 1.8, 0.78)
        glow(r, (9.0, 4.15, 13.0), (255, 198, 114), 1.8, 0.78)
        glow(r, (self.BELL_PIVOT[0], 13.4, self.BELL_PIVOT[2]), (255, 196, 112), 2.8, 0.45 + 0.35 * f.a["low"])
        # Solemn bronze cathedral bell swinging on the 3/4 downbeat
        swing = 0.46 * math.sin(TAU * f.bar)
        self.bell.draw(r, self.BELL_PIVOT, rot_z(swing))
        # Biribel standing motionless at the open threshold gazing into the snowy night
        breath = 1.6 * math.sin(TAU * f.beat / 3)
        r.add_humanoid(self.biribel, pose("stand", spine=4 + breath, head_p=-8, head_y=8 * math.sin(TAU * f.k)),
                       (0.35, 0.0, -0.35), 10)
        pts = wrapped(self.snow, (-14, -0.5, -2), (16, 18, 30),
                      np.stack([np.ones(820) * 2, -self.snow_cyc, np.zeros(820)], 1), f.k)
        streaks(r, pts, np.array([0.08, -0.14, 0.0]), (216, 224, 244))

    def post(self, surf, f):
        add_light(surf, (38, 28, 18), 0.28 * f.a["low"])


# ---------------------------------------------------------------- 20. Dust on the Road (M7 Prep, 7/4)

class DustOnTheRoad(Scene):
    """Late-dusk farm gate barricade: Biribel & Bodi watch a distant convoy of Guard headlights snaking up the valley."""
    fog, fog_start, fog_end = (64, 42, 46), 18.0, 140.0
    sky = ((18, 18, 36), (138, 72, 50))
    light = dict(direction=(-0.4, 0.25, 1.0), ambient=0.30, diffuse=0.52, sky=0.10, tint=(1.0, 0.72, 0.56))
    LANTERN = (-2.6, 2.45, -1.6)

    def build(self, m):
        rng = np.random.default_rng(2020)
        m.add(quad_xz(-160, -80, 160, 180, 0, (48, 42, 34), seg=16))
        # Winding valley dirt road stretching into the dusk distance
        for k in range(28):
            z0, z1 = -10.0 + k * 5.0, -5.0 + k * 5.0
            xc = 8.0 * math.sin(z0 * 0.035)
            m.add(quad_xz(xc - 2.6, z0, xc + 2.6, z1, 0.015, (64, 54, 42), 1))
        for i in range(26):
            a = TAU * i / 26
            rr = rng.uniform(90, 145)
            peak(m, math.sin(a) * rr, math.cos(a) * rr, rng.uniform(22, 46), rng.uniform(16, 38), (38, 28, 34))
        _pine_ring(m, rng, 38, 18, 70, 4.5, 9.5, (24, 34, 24))
        _barn(m, -11.5, -4.0, yaw=32, burning=False)
        # Half-built wooden gate barricades & sandbags across the road entrance
        _fence_run(m, -14, -1.6, -2.8, -1.6, 5, col=(76, 54, 34))
        _fence_run(m, 2.8, -1.6, 14, -1.6, 5, col=(76, 54, 34))
        _sandbags(m, -1.2, -1.0, n=5, yaw=12)
        _sandbags(m, 1.8, -0.8, n=5, yaw=-10)
        # Gate lantern post
        m.add(box(0.20, 3.0, 0.20, (66, 46, 28), center=(-2.8, 1.5, -1.6)))
        m.add(box(0.7, 0.12, 0.12, (66, 46, 28), center=(-2.5, 2.85, -1.6)))
        # Distant silhouetted Guard trucks on the valley road (headlights animate in frame)
        self.convoy = [(8.0 * math.sin(z * 0.035), z) for z in (34, 48, 64, 82)]
        self.truck = Part(_truck_mesh((34, 38, 32), (30, 34, 28)))
        self.lantern = Part(mesh_of(box(0.05, 0.35, 0.05, (26, 26, 28), center=(0, -0.18, 0)),
                                    box(0.22, 0.30, 0.22, (255, 210, 118), center=(0, -0.45, 0), emissive=True)))
        self.biribel = humanoid3d("biribel", rifle="rifle")
        self.biribel._rifle = ak_mesh()
        self.bodi = humanoid3d("bodi", rifle="rifle")
        self.bodi._rifle = ak_mesh()
        self.dust = field(260, 204, (-14, 0.2, -6), (14, 6.5, 40))
        self.mote = Part(box(0.07, 0.07, 0.07, (176, 134, 96)))

    def camera(self, f):
        i, u = shot(f, 2)
        if i % 4 == 0:
            return (-2.8 + 1.2 * u, 2.2, -6.4), (2.0, 1.8, 36.0), 48
        if i % 4 == 1:
            return (3.8 - 0.8 * u, 1.55, -4.4), (-1.4, 1.45, -1.6), 44
        if i % 4 == 2:
            return (4.5, 1.2, 16.0 - 2.0 * u), (4.0, 1.6, 52.0), 44
        return (11.5 - 2.5 * u, 4.8, -9.5), (-2.0, 2.0, 6.0), 50

    def frame(self, r, f):
        sway = 0.18 * math.sin(TAU * f.bar * 2)
        lp = (-2.3 + math.sin(sway) * 0.45, 2.85 - math.cos(sway) * 0.45, -1.6)
        pulse7 = 0.82 + 0.18 * hit(f.beat, [0, 4], 0.35, 7.0)
        r.set_lights([dict(pos=lp, color=(255, 186, 94), intensity=1.5 * pulse7, range=12.0, kind="point")])
        r.set_pools([dict(pos=(lp[0], 0.3, lp[2]), range=6.5, color=(255, 178, 86), intensity=0.9 * pulse7)])
        self.lantern.draw(r, (-2.3, 2.85, -1.6), rot_z(sway))
        glow(r, lp, (255, 188, 92), 1.6, 0.85 * pulse7, core=(255, 246, 212))
        # Biribel & Bodi fortified behind the gate watching the approaching convoy
        r.add_humanoid(self.biribel, pose("ready", spine=6, head_y=6 * math.sin(TAU * f.k)), (-1.0, 0.0, -2.0), 10)
        r.add_humanoid(self.bodi, pose("crouch", spine=10), (1.7, 0.0, -1.8), -8)
        # Approaching Guard convoy slowly crawling forward (periodic wrap on road segment)
        crawl = 12.0 * f.k
        for idx, (cx0, cz0) in enumerate(self.convoy):
            cz = cz0 - crawl
            cx = 8.0 * math.sin(cz * 0.035)
            yaw = math.degrees(math.atan2(-8.0 * 0.035 * math.cos(cz * 0.035), -1.0))
            self.truck.draw(r, (cx, 0.0, cz), rot_y(math.radians(yaw)))
            for dx in (-0.72, 0.72):
                glow(r, (cx + dx, 1.25, cz - 3.9), (255, 236, 188), 1.6 + 0.4 * f.a["low"],
                     0.88 + 0.12 * math.sin(TAU * f.beat + idx), core=(255, 255, 240))
        pts = wrapped(self.dust, (-14, 0.2, -6), (14, 6.5, 40), (2, 0, -1), f.k)
        self.mote.many(r, pts)

    def post(self, surf, f):
        add_light(surf, (54, 28, 16), 0.35 * f.a["low"])


SCENES_VOL2 = {
    9: FallowGround,
    10: HeadOfState,
    11: OldFriends,
    12: GabiSebyDarius,
    13: WetConcrete,
    14: AfterHours,
    15: ColdIron,
    16: MendingWire,
    17: ColdMarble,
    18: ToTheCrossing,
    19: PaperTrail,
    20: DustOnTheRoad,
}
