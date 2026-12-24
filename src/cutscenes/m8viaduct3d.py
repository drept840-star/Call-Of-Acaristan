"""Mission 8 Revenge finale set: the Kim Kim 5-arch stone viaduct, river gorge,
eastern mountain tunnel portal, and Carpathian hillside hamlet.

Built once and cached on its own ``Renderer`` (mirroring ``m8duty_sets``) so
``m8films.epi_title`` renders a sculpted, sunlit river valley with the train
crossing the arches and vanishing into the border mountain tunnel rather than
running over flat chase-set grass.
"""
import math
import random

from cutscenes import m5fx3d as _sky5
from cutscenes import m7world3d as W7
from cutscenes import m8duty_sets as DS
from engine3d import look as _look
from engine3d import Mesh, box, quad_xz
from engine3d.core import Light, rot_y, rot_z
from engine3d.textures import tex

_CACHE = {}

TUNNEL_X = 98.0
WATER_Y = -8.4


def _clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def _s01(u):
    u = _clamp(u, 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


def river_x(z):
    """Winding river centreline crossing beneath the stone viaduct."""
    return 18.0 + 16.0 * math.sin(z * 0.014 + 0.25) + 7.0 * math.cos(z * 0.027)


def valley_height(x, z):
    """Contoured Carpathian river gorge heightfield:
    - Winding river channel dropping to y=-11.6 m beneath the viaduct arches.
    - Steep rocky/forested banks rising to rail grade (y=0) at x=-56 and x=+88.
    - Eastern border mountainside rising sharply over the tunnel portal (x>=102).
    - Encircling layered mountain ridges closing the horizon (zero flat edges).
    """
    rx = river_x(z)
    dr = abs(x - rx)

    # River bed & steep gorge banks
    if dr < 17.0:
        bed = -11.2 + 1.4 * (dr / 17.0) ** 2
    else:
        bank_u = _s01((dr - 17.0) / 46.0)
        bed = -9.8 + 9.8 * bank_u

    # Undulating natural valley terrain outside the immediate river channel
    undul = (
        2.6 * math.sin(x * 0.028 + 0.5) * math.cos(z * 0.026)
        + 1.5 * math.cos((x - z) * 0.042 + 1.1)
    ) * _s01((dr - 18.0) / 28.0)

    # Rail corridor shelf on the west approach (x <= -52) and east portal bench (x = 84..100)
    corridor_k = 1.0 - _s01((abs(z) - 5.2) / 14.0)

    # Eastern border mountain rising directly over the tunnel portal (x >= 98), gentle toward north
    mtn_east_u = _s01((x - 96.0) / 42.0)
    mtn_east = (24.0 * (mtn_east_u ** 0.92)
                + 4.5 * math.sin(z * 0.038 + 0.6) * mtn_east_u
                + 3.2 * math.cos(x * 0.026 - z * 0.022) * mtn_east_u)

    # Keep the carved rock approach cut strictly clear in front of the tunnel mouth (x<=96, |z|<5)
    tunnel_lip = (1.0 - corridor_k) if x < 98.5 else 1.0

    # Sculpted Carpathian horizon silhouette kept cleanly below the upper title sky band
    north_u = _s01((z - 58.0) / 118.0)
    south_u = _s01((-z - 64.0) / 110.0)
    west_u = _s01((-x - 96.0) / 100.0)
    # Rolling distant Carpathian hills dipping gently behind the village so title floats in open sky
    saddle = 0.54 + 0.36 * math.cos((x - 42.0) * 0.024)
    far_ridge = (
        16.5 * (north_u ** 1.30) * saddle
        + 16.0 * (south_u ** 1.3)
        + 18.0 * (west_u ** 1.35)
        + 5.2 * math.sin(x * 0.028 + z * 0.018) * max(north_u, south_u, west_u)
        + 3.2 * math.cos(x * 0.044 - z * 0.031) * max(north_u, west_u)
    )

    h = bed + undul + mtn_east * tunnel_lip + far_ridge * (1.0 - 0.85 * corridor_k * (1.0 - mtn_east_u))

    # Flatten the immediate west rail cut (x < -54, |z| < 4.8) smoothly down to track level y = -0.15
    if x < -50.0 and abs(z) < 12.0:
        w_blend = _s01((-50.0 - x) / 10.0) * (1.0 - _s01((abs(z) - 4.4) / 7.5))
        h = h * (1.0 - w_blend) + (-0.15) * w_blend
    # Flatten the east approach abutment pad strictly up to portal face (x = 82..96.5, |z| < 4.5)
    if 82.0 <= x <= 97.5 and abs(z) < 10.0:
        e_blend = _s01((x - 82.0) / 5.0) * (1.0 - _s01((x - 96.0) / 1.5)) * (1.0 - _s01((abs(z) - 4.3) / 5.2))
        h = h * (1.0 - e_blend) + (-0.15) * e_blend
    # Ensure mountain rock behind tunnel portal (x >= 99.5) always seals cleanly above tunnel crown (y >= 11.4)
    if x >= 99.5:
        cover_min = 11.4 + 14.5 * _s01((x - 99.5) / 38.0) + 3.0 * math.sin(z * 0.048 + 0.5)
        if h < cover_min:
            h = cover_min
    # Level sunlit hillside terrace for the Carpathian hamlet (x=36..84, z=24..56)
    if 30.0 <= x <= 90.0 and 20.0 <= z <= 62.0:
        hx = _s01((x - 30.0) / 8.0) * (1.0 - _s01((x - 82.0) / 8.0))
        hz = _s01((z - 20.0) / 7.0) * (1.0 - _s01((z - 54.0) / 8.0))
        hb = hx * hz * 0.85
        terrace_y = 2.6 + 0.10 * max(0.0, z - 24.0)
        h = h * (1.0 - hb) + terrace_y * hb
    return h


def _terrain_mesh():
    m = Mesh()
    grass = W7._t("grass", (54, 70, 50), tint=True)
    meadow = W7._t("stubble", (88, 84, 58), tint=True)
    dirt = W7._t("dirt", (52, 46, 42), tint=True)
    rock = tex("ashlar", like=(70, 68, 74), tint=True, density=24.0)
    ridge = W7._t("grass", (34, 46, 52), tint=True)

    # Non-uniform grid lines align cleanly with the stone tunnel aperture (x=96..100, z=-4.2..4.2)
    xs = sorted(set([float(v) for v in range(-150, 211, 10)] + [92.0, 96.0, 100.0, 106.0]))
    zs = sorted(set([float(v) for v in range(-130, 171, 10)] + [-4.2, 4.2]))
    pts = [[(x, valley_height(x, z), z) for x in xs] for z in zs]

    for iz in range(len(zs) - 1):
        z0, z1 = zs[iz], zs[iz + 1]
        for ix in range(len(xs) - 1):
            x0, x1 = xs[ix], xs[ix + 1]
            # Leave the open carved railway tunnel mouth clear of terrain skin,
            # and seal the cliff headwall straight down from the mountain edge to the portal lintel!
            if x0 >= 95.9 and x1 <= 100.1 and z0 >= -4.3 and z1 <= 4.3:
                top_s = pts[iz][ix + 1]      # (100, h(100, -4.2), -4.2)
                top_n = pts[iz + 1][ix + 1]  # (100, h(100, +4.2), +4.2)
                m.face([(100.0, 8.6, z0), (100.0, top_s[1] + 0.3, z0),
                        (100.0, top_n[1] + 0.3, z1), (100.0, 8.6, z1)],
                       rock, layer=2, double=True)
                continue
            p00 = pts[iz][ix]
            p01 = pts[iz + 1][ix]
            p11 = pts[iz + 1][ix + 1]
            p10 = pts[iz][ix + 1]
            my = 0.25 * (p00[1] + p01[1] + p11[1] + p10[1])
            dy = max(p00[1], p01[1], p11[1], p10[1]) - min(p00[1], p01[1], p11[1], p10[1])
            span_m = max(3.5, min(x1 - x0, z1 - z0))
            slope = dy / span_m
            # Riverbed stays layer=0 under layer=1 water; all dry hillsides & tunnel mountain
            # live on layer=2 so the mountain depth-occludes the tunnel sleeve & train cleanly!
            ly = 0 if max(p00[1], p01[1], p11[1], p10[1]) < WATER_Y + 0.35 else 2
            if my < WATER_Y + 0.65:
                col = dirt
            elif slope >= 0.44 or (x0 >= 95.0 and abs(0.5 * (z0 + z1)) < 16.0 and my > 1.5):
                col = rock
            elif my > 14.5:
                col = ridge
            elif (ix + iz) % 5 == 0 and my > -2.0:
                col = meadow
            else:
                col = grass
            m.face([p00, p01, p11], col, layer=ly)
            m.face([p00, p11, p10], col, layer=ly)
    return m


def _river_water():
    """Segmented shimmering twilight-blue Carpathian river with luminous dawn reflection channel."""
    m = Mesh()
    water_deep = tex("steel", like=(30, 50, 88), tint=True)
    water_mid = tex("steel", like=(52, 78, 118), tint=True)
    water_glint = tex("steel", like=(118, 108, 114), tint=True)
    zs = [float(v) for v in range(-135, 166, 8)]
    for z0, z1 in zip(zs, zs[1:]):
        r0, r1 = river_x(z0), river_x(z1)
        hw = 26.0
        col = water_glint if (-22.0 <= z0 <= 36.0) else (water_mid if (-56.0 <= z0 <= 84.0) else water_deep)
        m.face([(r0 - hw, WATER_Y, z0), (r1 - hw, WATER_Y, z1),
                (r1 + hw, WATER_Y, z1), (r0 + hw, WATER_Y, z0)],
               col, layer=1)
    return m


def _add_arch_span(m, x0, x1, deck_y, spring_y, half_z, stone, stone_dark, trim):
    """True curved stone masonry viaduct arch with open vault & recessed spandrel wall."""
    span = x1 - x0
    cx = 0.5 * (x0 + x1)
    rad = span * 0.46
    n = 10
    arch_top = deck_y - 0.72
    rise = max(1.5, arch_top - spring_y)

    # Outer spandrel & curved arch ring segments (south and north faces + underside intrados)
    pts_x = [cx - rad * math.cos(math.pi * i / n) for i in range(n + 1)]
    pts_y = [spring_y + rise * math.sin(math.pi * i / n) for i in range(n + 1)]

    for i in range(n):
        xa, xb = pts_x[i], pts_x[i + 1]
        ya, yb = pts_y[i], pts_y[i + 1]
        # Solid masonry spandrel fill between arch intrados and railway deck
        for sz in (-half_z, half_z):
            if sz < 0:
                m.face([(xa, ya, sz), (xa, deck_y, sz), (xb, deck_y, sz), (xb, yb, sz)], stone, layer=2)
            else:
                m.face([(xb, yb, sz), (xb, deck_y, sz), (xa, deck_y, sz), (xa, ya, sz)], stone, layer=2)
        # Underside stone barrel vault (intrados)
        m.face([(xa, ya, -half_z), (xb, yb, -half_z), (xb, yb, half_z), (xa, ya, half_z)],
               stone_dark, layer=2, double=True)
        # Projecting carved stone arch voussoir ring aligned flush along the arch curve
        mx, my = 0.5 * (xa + xb), 0.5 * (ya + yb)
        ang = math.degrees(math.atan2(yb - ya, xb - xa))
        seg_l = math.hypot(xb - xa, yb - ya) + 0.16
        for sz in (-half_z - 0.10, half_z + 0.10):
            m.add(box(seg_l, 0.52, 0.24, trim, center=(0.0, 0.24, 0.0)),
                  rot_z(ang), (mx, my, sz))
    # Proud carved keystone capping the crown of each arch
    for sz in (-half_z - 0.16, half_z + 0.16):
        m.add(box(0.86, 1.05, 0.34, trim, center=(cx, arch_top + 0.34, sz)))


def _viaduct_and_tunnel():
    """Monumental 5-arch ashlar stone viaduct spanning the river gorge + vaulted mountain tunnel."""
    m = Mesh()
    stone = tex("ashlar", like=(148, 140, 128), tint=True, density=26.0)
    stone_dark = tex("ashlar", like=(96, 92, 86), tint=True, density=26.0)
    trim = tex("stucco", like=(178, 168, 152), tint=True, density=36.0)
    ballast = tex("ballast", like=(92, 86, 80), tint=True)
    sleeper = tex("sleeper", like=(62, 50, 40), tint=True)
    rail = tex("steel", like=(150, 154, 162), tint=True)
    iron = (34, 38, 44)

    deck_y = -0.18
    half_z = 2.65
    piers = (-48.0, -22.0, 4.0, 30.0, 56.0, 82.0)

    # 5 towering stone piers plunging deep into the gorge & river water
    for px in piers:
        # Cut-water stone foundation footings & tapered pier shaft
        m.add(box(3.9, 13.6, 5.8, stone_dark, center=(px, deck_y - 6.8, 0.0)))
        m.add(box(4.5, 4.2, 6.8, stone_dark, center=(px, WATER_Y - 1.2, 0.0)))
        # Triangular/beveled cut-water pilasters facing upstream/downstream
        for sz in (-3.25, 3.25):
            m.add(box(2.6, 12.8, 0.9, stone, center=(px, deck_y - 6.5, sz)))
            m.add(box(2.9, 0.36, 1.15, trim, center=(px, deck_y - 0.55, sz)))
            m.add(box(2.9, 0.32, 1.15, trim, center=(px, -6.2, sz)))
        # Stone refuge alcove & warm vintage bridge lantern on south parapet
        m.add(box(1.9, 0.92, 0.36, trim, center=(px, 0.46, -half_z - 0.16)))
        m.add(box(0.14, 2.3, 0.14, iron, center=(px, 1.85, -half_z - 0.18)))
        m.add(box(0.32, 0.38, 0.32, (255, 212, 140), center=(px, 3.12, -half_z - 0.18), emissive=True))

    # 5 open vaulted stone arches between the piers
    for x0, x1 in zip(piers, piers[1:]):
        _add_arch_span(m, x0 + 1.85, x1 - 1.85, deck_y, -7.8, half_z, stone, stone_dark, trim)

    # West & east masonry abutment walls seating the viaduct solidly into the valley slopes
    m.add(box(14.0, 12.0, 6.0, stone_dark, center=(-56.0, deck_y - 6.0, 0.0)))
    m.add(box(14.0, 12.0, 6.0, stone_dark, center=(90.0, deck_y - 6.0, 0.0)))

    # Cantilevered stone cornice, corbel brackets, parapet coping & iron bridge railings
    m.add(box(156.0, 0.42, 6.1, trim, center=(17.0, deck_y + 0.05, 0.0), seg=24.0))
    for cx_b in range(-54, 88, 4):
        for sz in (-half_z - 0.20, half_z + 0.20):
            m.add(box(0.32, 0.46, 0.38, stone_dark, center=(float(cx_b), deck_y - 0.30, sz)))
    for sz in (-half_z - 0.22, half_z + 0.22):
        m.add(box(156.0, 0.52, 0.34, stone, center=(17.0, 0.22, sz), seg=24.0))
        m.add(box(156.0, 0.12, 0.44, trim, center=(17.0, 0.52, sz), seg=24.0))
        # Open iron handrail bar above the low parapet so the train bogies stay cleanly visible
        m.add(box(154.0, 0.06, 0.06, iron, center=(17.0, 1.05, sz), seg=24.0))
        for rx_p in range(-58, 94, 4):
            m.add(box(0.06, 0.58, 0.06, iron, center=(float(rx_p), 0.78, sz)))

    # Railway ballast bed, timber sleepers & gleaming dual steel rails (-125 .. +120)
    m.add(quad_xz(-125.0, -2.15, 118.0, 2.15, 0.02, ballast, layer=2, seg=18.0))
    for dz in (-0.75, 0.75):
        m.add(box(243.0, 0.14, 0.11, rail, center=(-3.5, 0.14, dz), seg=28.0))
    x = -120.0
    while x < 104.0:
        m.add(box(0.24, 0.08, 2.45, sleeper, center=(x, 0.06, 0.0)))
        x += 1.45

    # Carved Eastern Border Mountain Tunnel Portal at x = TUNNEL_X (98.0)
    tx = TUNNEL_X
    # Heavy stone portal buttresses & stepped wing walls
    for sz in (-4.3, 4.3):
        m.add(box(4.2, 8.8, 3.2, stone, center=(tx, 4.2, sz)))
        m.add(box(4.6, 0.55, 3.6, trim, center=(tx, 8.75, sz)))
        m.add(box(5.8, 5.4, 2.4, stone_dark, center=(tx - 2.6, 2.5, sz * 1.18)))
    # Upper stone portal lintel, crown parapet, rocky brow collar & keystone above the 5.4 m rail clearance
    m.add(box(4.6, 3.4, 11.8, stone, center=(tx, 7.2, 0.0)))
    m.add(box(5.0, 0.55, 12.6, trim, center=(tx, 9.05, 0.0)))
    m.add(box(0.75, 1.25, 1.05, trim, center=(tx - 2.35, 5.95, 0.0)))
    # Sculpted rocky cliff brow sealing the top & cheeks of the portal flush into the mountain slope
    rock_brow = tex("ashlar", like=(68, 65, 68), tint=True, density=22.0)
    m.add(box(7.2, 6.2, 16.0, rock_brow, center=(tx + 2.2, 11.6, 0.0)))
    for sz in (-7.2, 7.2):
        m.add(box(7.8, 12.6, 5.2, rock_brow, center=(tx + 1.4, 5.8, sz)))
    # Curved inner portal corner haunches
    for sz in (-2.4, 2.4):
        m.add(box(4.6, 1.15, 1.15, stone_dark, center=(tx, 5.2, sz)))
    # Pitch-black tunnel interior housing (trains enter and disappear completely inside!)
    void_c = (7, 8, 12)
    m.add(box(112.0, 0.25, 6.2, void_c, center=(tx + 56.0, 5.55, 0.0)))
    for sz in (-3.05, 3.05):
        m.add(box(112.0, 5.8, 0.25, void_c, center=(tx + 56.0, 2.8, sz)))
    m.add(box(0.35, 5.8, 6.2, void_c, center=(tx + 111.0, 2.8, 0.0)))
    m.add(box(112.0, 0.14, 6.2, (12, 13, 18), center=(tx + 56.0, -0.02, 0.0)))

    # Trackside clear-route emerald signal right before the tunnel mouth
    m.add(box(0.20, 5.8, 0.20, iron, center=(tx - 6.5, 2.9, -2.9)))
    m.add(box(0.45, 0.92, 0.36, (18, 20, 24), center=(tx - 6.5, 5.5, -2.9)))
    m.add(box(0.48, 0.28, 0.28, (72, 242, 146), center=(tx - 6.72, 5.72, -2.9), emissive=True))
    return m


def _hamlet_house(w, h, d, wall_col, roof_col, lit=True):
    """Authentic Eastern-European pitched-roof hillside cottage (no naked blocks)."""
    m = Mesh()
    wall = tex("stucco", like=wall_col, tint=True, density=42.0)
    stone = tex("ashlar", like=(112, 108, 102), tint=True, density=28.0)
    roof = tex("m7_tile", like=roof_col, tint=True)
    m.add(box(w + 0.3, 3.6, d + 0.3, stone, center=(0.0, -1.6, 0.0)))
    m.add(box(w, h, d, wall, center=(0.0, h * 0.5 + 0.15, 0.0)))
    m.add(W7._gable_z(d + 0.4, w + 0.3, h + 0.15, max(1.6, d * 0.36), roof, wall, oh=0.35),
          rot_y(90.0), (0.0, 0.0, 0.0))
    # Chimney
    m.add(box(0.55, 1.5, 0.55, stone, center=(w * 0.24, h + max(1.6, d * 0.36) + 0.10, -d * 0.12)))
    # Mullioned windows on the south (-Z) face looking across the gorge
    win_c = (255, 212, 138) if lit else (34, 42, 54)
    cols = max(2, int(w // 2.8))
    for ci in range(cols):
        wx = -w * 0.32 + ci * (w * 0.64 / max(1, cols - 1))
        m.add(box(0.85, 1.05, 0.08, win_c, center=(wx, h * 0.52 + 0.15, -d * 0.5 - 0.03), emissive=lit))
    return m


def _church_spire():
    """Slender Carpathian hillside belfry spire catching the low morning light."""
    m = Mesh()
    wall = tex("stucco", like=(214, 206, 190), tint=True, density=44.0)
    stone = tex("ashlar", like=(126, 120, 112), tint=True, density=28.0)
    roof = tex("steel", like=(52, 58, 66), tint=True)
    m.add(box(3.4, 2.6, 3.4, stone, center=(0.0, -0.5, 0.0)))
    m.add(box(3.0, 7.6, 3.0, wall, center=(0.0, 4.4, 0.0)))
    m.add(box(3.3, 0.4, 3.3, stone, center=(0.0, 8.2, 0.0)))
    # Tall tapered slate steeple aligned squarely to the belfry tower
    m.add(W7._bipyr(0.0, 8.4, 0.0, 2.15, 6.6, 0.1, roof, n=4), rot_y(45.0), (0.0, 0.0, 0.0))
    m.add(box(0.12, 1.4, 0.12, (214, 182, 108), center=(0.0, 15.1, 0.0)))
    m.add(box(0.70, 0.12, 0.12, (214, 182, 108), center=(0.0, 15.35, 0.0)))
    # Warm arched belfry light
    m.add(box(0.75, 1.35, 0.10, (255, 212, 138), center=(0.0, 6.8, -1.52), emissive=True))
    return m


def _dressing_and_trees():
    """Hillside Carpathian hamlet, dense gorge spruces, golden poplars & distant power pylons."""
    m = Mesh()
    rng = random.Random(8841)

    # Authentic Carpathian hillside hamlet perched on the sunlit north-east terrace (z = +26..+54)
    houses = (
        (40.0, 31.0, 7.0, 3.8, 5.0, (212, 202, 184), (138, 68, 48), True, -10.0),
        (50.5, 34.5, 8.4, 4.3, 5.4, (198, 190, 174), (122, 58, 44), True, 6.0),
        (61.5, 31.5, 7.2, 3.8, 5.0, (216, 208, 192), (86, 76, 70), True, -8.0),
        (73.0, 34.0, 7.8, 4.1, 5.2, (192, 184, 170), (132, 64, 46), True, 12.0),
        (46.0, 44.0, 6.8, 3.9, 4.8, (206, 196, 178), (128, 62, 46), False, 4.0),
        (58.0, 46.5, 7.6, 4.2, 5.2, (204, 194, 176), (136, 66, 48), True, -5.0),
        (78.5, 45.0, 7.4, 4.0, 5.0, (188, 180, 166), (118, 58, 44), True, 14.0),
    )
    for hx, hz, w, h, d, wc, rc, lit, yw in houses:
        hy = valley_height(hx, hz)
        m.add(_hamlet_house(w, h, d, wc, rc, lit=lit), rot_y(yw), (hx, hy, hz))
    sx, sz = 67.5, 41.0
    m.add(_church_spire(), rot_y(-8.0), (sx, valley_height(sx, sz), sz))

    # Riverbank boulders breaking up the shore line beneath the arches
    boulder = tex("ashlar", like=(78, 76, 74), tint=True, density=20.0)
    for bi in range(28):
        bz = rng.uniform(-58.0, 62.0)
        side = -1.0 if bi % 2 == 0 else 1.0
        bx = river_x(bz) + side * rng.uniform(14.5, 20.5)
        by = valley_height(bx, bz)
        bs = rng.uniform(1.1, 2.8)
        m.add(box(bs * 1.4, bs * 0.72, bs * 1.1, boulder, center=(0.0, bs * 0.2, 0.0)),
              rot_y(rng.uniform(0.0, 180.0)), (bx, by, bz))

    # Soften the front edge of the hamlet terrace with warm poplars & spruces hugging the slope
    for fx, fz, fh, is_pop in (
        (34.5, 25.5, 9.5, True), (45.0, 24.0, 8.8, False), (55.5, 25.0, 9.2, True),
        (68.0, 24.5, 9.0, False), (81.5, 26.5, 10.2, False), (33.0, 38.0, 11.0, False),
        (86.0, 36.0, 11.5, True), (64.0, 52.0, 10.5, False),
    ):
        fy = valley_height(fx, fz)
        if is_pop:
            m.add(W7._poplar(720 + int(fx), fh), t=(fx, fy - 0.4, fz))
        else:
            m.add(DS._pine_tree(760 + int(fx), fh), rot_y(fx * 5.0), (fx, fy - 0.5, fz))

    # Forested crown of spruces perched atop the eastern mountain ridge right over the tunnel portal
    for ex, ez, eh in ((103.0, -7.0, 11.5), (105.0, 6.5, 12.0), (111.0, -2.5, 13.0),
                       (114.0, 9.0, 12.0), (109.0, -14.0, 11.5), (119.0, 2.0, 13.5)):
        ey = valley_height(ex, ez)
        m.add(DS._pine_tree(900 + int(ex + ez), eh), rot_y(ex * 7.0), (ex, ey - 0.5, ez))

    # Dense Carpathian spruce & poplar forest carpeting both riverbanks & mountain flanks
    for i in range(185):
        tx = rng.uniform(-118.0, 168.0)
        tz = rng.uniform(-92.0, 132.0)
        # Keep the railway viaduct & tunnel portal mouth cleanly clear
        if abs(tz) < 8.5 and -115.0 < tx < 102.0:
            continue
        # Keep the open camera-to-viaduct AND camera-to-tunnel-mouth sightline completely unobstructed
        if -68.0 < tx < 105.0 and -66.0 < tz < -6.0:
            if -54.0 < tx < 105.0:
                continue
        # Keep river water channel & hamlet house footprints clear
        if abs(tx - river_x(tz)) < 17.5:
            continue
        if 34.0 < tx < 86.0 and 24.0 < tz < 56.0:
            continue
        ty = valley_height(tx, tz)
        if ty < WATER_Y + 0.8:
            continue
        if i % 5 == 0 and ty < 12.0:
            m.add(W7._poplar(300 + i, rng.uniform(10.5, 16.0)), t=(tx, ty - 0.3, tz))
        else:
            m.add(DS._pine_tree(500 + i, rng.uniform(9.5, 17.5)), rot_y(rng.uniform(0.0, 360.0)),
                  (tx, ty - 0.4, tz))
    return m


def viaduct_world():
    m = _CACHE.get("world")
    if m is None:
        m = _CACHE["world"] = Mesh()
        m.add(_terrain_mesh())
        m.add(_river_water())
        m.add(_viaduct_and_tunnel())
        m.add(_dressing_and_trees())
    return m


def _dawn_sky(r, t):
    """Deep slate-indigo twilight zenith fading into glowing burnt-amber dawn horizon."""
    spec = {
        "top": (8, 22, 68),
        "bot": (222, 138, 78),
        "sodium": (168, 92, 46),
        "mist": (58, 70, 108),
        "clouds": 7,
        "stars": 0,
        "star_cut": 1.0,
        "seed": 884,
        "t": float(t),
    }
    if getattr(r, "backend", "") == "gl" and r.surface is not None:
        r.set_sky(spec)
        return
    _sky5.night_sky(r, r.surface, t, spec["top"], spec["bot"], stars=0, moon=False,
                    clouds=5, sodium=spec["sodium"], mist=spec["mist"], seed=884, gpu=False)


def renderer(size=(800, 360)):
    r = _CACHE.get("r")
    if r is not None:
        return r
    from engine3d import Renderer
    r = Renderer(size[0], size[1], fog=(74, 72, 96), fog_start=115.0, fog_end=390.0)
    r.light = Light(direction=(0.45, 0.34, -0.82), ambient=0.28, diffuse=0.66,
                    sky=0.18, tint=(1.0, 0.86, 0.68))
    r.bake(viaduct_world())
    _CACHE["r"] = r
    return r


def frame(eye, tgt, fov, t=0, size=(800, 360), lights=(), pools=(), roll=0.0):
    """Set camera, rich golden-hour sunlight, GPU sky & shadows on the cached viaduct renderer."""
    r = renderer(size)
    r.resize(size[0], size[1])
    if getattr(r, "backend", "") == "gl":
        r.hdr = True
    r.set_camera(eye, tgt, fov, roll)
    r.fog, r.fog_start, r.fog_end = (74, 72, 96), 115.0, 390.0
    r.light = Light(direction=(0.45, 0.34, -0.82), ambient=0.28, diffuse=0.66,
                    sky=0.18, tint=(1.0, 0.86, 0.68))
    try:
        r.set_lights(list(lights))
        r.set_pools(list(pools))
    except Exception:
        pass
    _dawn_sky(r, t)
    r.begin()
    _look.scene(r, "m8_dawn")
    ld = r.light.dir
    r.set_sun_shadow((-ld[0], -ld[1], -ld[2]), (22.0, 0.0, 4.0), 76.0,
                     k=0.52, col=(0.14, 0.16, 0.28), depth_span=155.0)
    r.sun_volumetrics = 0.24
    r.wetness = 0.68
    r.height_fog = (0.0075, WATER_Y, 10.5, (72, 76, 104))
    r.ground_bounce = (0.44, 0.38, 0.36)
    r.fog_scatter = ((ld[0], max(0.18, ld[1]), ld[2]), (148, 92, 54))
    r.add_static()
    return r


def prepare():
    """Pre-bake the viaduct valley before CutscenePlayer starts the Revenge epilogue."""
    if _CACHE.get("warmed"):
        return
    try:
        r = renderer()
        if getattr(r, "backend", "") == "gl":
            r._sync_static()
        _CACHE["warmed"] = True
    except Exception:
        pass
