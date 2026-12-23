"""Route 12 toll plaza, built for the low-poly sniper cinematic.

World layout (metres): the highway runs north along +z. The toll canopy
and booths sit at z = 0, the squad forms up in the open lanes just north of
it (z 6..9), a row of jersey barriers at z = 6.0 is the only cover, the
sign gantry with the sniper is at z = 58 and an overpass closes the view at
z = 120. Squad approaches from the south.
"""
import math
import random

from engine3d import (Mesh, box, prism, quad_xz, disc_xz, rot_y, rot_x, rot_z,
                      m_mul, M_IDENT)
from engine3d.textures import tex as _tex

ASPHALT = (44, 47, 52)
ASPHALT_B = (39, 42, 47)
WET = (52, 57, 66)
SHOULDER = (54, 52, 47)
GRASS = (38, 46, 35)
GRASS_B = (34, 42, 31)
CONCRETE = (128, 125, 118)
CONCRETE_D = (94, 92, 86)
PAINT_W = (192, 192, 182)
PAINT_Y = (194, 158, 54)
STEEL = (74, 80, 88)
STEEL_D = (48, 53, 60)
SIGN_G = (22, 86, 54)
RUST = (86, 52, 34)
CHAR = (32, 29, 27)

BARRIER_Z = 6.0            # south face of the jersey barrier row (south side = safe)
PLAZA_DZ = -2.6            # toll plaza shifted south of the barrier row
GANTRY_Z = 58.0
SNIPER_POS = (3.6, 7.05, 58.6)       # prone sniper on the catwalk (pelvis)
SNIPER_SCOPE = (3.6, 7.42, 57.35)    # scope eye point
SNIPER_MUZZLE = (3.6, 7.33, 56.1)
FIELD_RADIO = (6.7, 0.0, 9.0)

# jersey barrier segments (x0, x1); gap at x 0.6..2.6 is the lane Seby runs through
BARRIERS = [(-9.6, -6.6), (-6.6, -3.6), (-3.6, -0.6), (2.6, 5.6), (5.6, 8.6)]

# Moody rainy dusk (19:42) lighting & sky contract
DUSK_FOG = (66, 70, 82)
DUSK_FOG_START = 16.0
DUSK_FOG_END = 190.0
DUSK_LIGHT = dict(
    direction=(-0.38, 0.62, -0.52),
    ambient=0.36,
    diffuse=0.56,
    sky=0.12,
    tint=(0.86, 0.89, 1.00),
)
DUSK_SKY = dict(
    top=(22, 27, 40),
    bot=(78, 80, 92),
    sodium=(124, 96, 78),
    mist=(66, 70, 82),
    stars=0,
    clouds=1,
)

# Shared car placements: ((x, z), yaw_deg, burned)
CARS = [
    ((-9.0, 14.0), 18, True),
    ((4.5, 21.0), -24, True),
    ((-3.0, 30.0), 70, True),
    ((10.0, 34.0), 8, False),
    ((-10.5, 42.0), -12, True),
    ((2.0, 47.0), 30, True),
    ((-6.0, -14.0), 4, False),
    ((8.5, -20.0), -6, True),
]
FIRE_CARS = [(-3.0, 1.15, 30.0), (2.0, 1.05, 47.0)]

_CAR_CACHE = {}


def _t(name, col, density=None, tint=False):
    """Texture-tagged colour with safe RGB fallback."""
    try:
        return _tex(name, like=col, density=density, tint=tint)
    except Exception:
        return col


def lamp_lights():
    """Static sodium streetlamp + toll canopy point lights for r.set_lights."""
    lights = []
    # Toll canopy warm downlights (focus near the plaza & barrier)
    for lx in (-9.0, -3.0, 3.0, 9.0):
        lights.append({
            "pos": (lx, 5.75, 1.5 + PLAZA_DZ),
            "color": (255, 210, 146),
            "intensity": 1.15,
            "range": 15.0,
        })
    # Highway sodium streetlamps along both shoulders
    for z in (-8.0, 14.0, 36.0, 58.0):
        for side in (-1, 1):
            lights.append({
                "pos": (13.1 * side, 8.6, z),
                "color": (255, 186, 104),
                "intensity": 1.35,
                "range": 22.0,
            })
    # East checkpoint security hut & control building practical warmth
    lights.append({
        "pos": (17.5, 2.6, 8.5),
        "color": (255, 204, 128),
        "intensity": 0.95,
        "range": 14.0,
    })
    lights.append({
        "pos": (21.5, 3.6, 33.0),
        "color": (255, 198, 122),
        "intensity": 1.10,
        "range": 18.0,
    })
    return lights


def lamp_pools():
    """Soft sodium ground pools for wet asphalt reflections (r.set_pools)."""
    pools = []
    for lx in (-7.0, 0.0, 7.0):
        pools.append({
            "pos": (lx, 0.0, 0.8 + PLAZA_DZ),
            "range": 9.5,
            "color": (255, 206, 138),
            "intensity": 0.42,
            "hot": (255, 238, 198),
        })
    for z in (-8.0, 14.0, 36.0, 58.0):
        for side in (-1, 1):
            pools.append({
                "pos": (11.8 * side, 0.0, z),
                "range": 13.0,
                "color": (255, 182, 98),
                "intensity": 0.36,
                "hot": (255, 224, 168),
            })
    for fx, _fy, fz in FIRE_CARS:
        pools.append({
            "pos": (fx, 0.0, fz),
            "range": 10.5,
            "color": (255, 128, 44),
            "intensity": 0.52,
            "hot": (255, 196, 112),
        })
    return pools


def jersey(x0, x1, z):
    c_main = _t("concrete", CONCRETE, tint=True)
    c_dark = _t("concrete", CONCRETE_D, tint=True)
    prof = [(-0.33, 0.0), (0.33, 0.0), (0.18, 0.28), (0.11, 0.82), (-0.11, 0.82), (-0.18, 0.28)]
    m = prism(prof, x1 - x0, c_main, cols={"front": c_dark, "back": c_dark}, seg=1.5)
    # prism extrudes along z; rotate so it runs along x
    out = Mesh()
    out.add(m, rot_y(90), (x0, 0.0, z + 0.33))
    # weathered hazard stripe on both faces
    out.add(box(x1 - x0 - 0.12, 0.07, 0.012, (176, 126, 42),
                center=((x0 + x1) / 2, 0.60, z + 0.215)), M_IDENT)
    out.add(box(x1 - x0 - 0.12, 0.07, 0.012, (176, 126, 42),
                center=((x0 + x1) / 2, 0.60, z + 0.445)), M_IDENT)
    return out


def car(col, burned=False, rng=None):
    """Procedural car mesh (also kept as fallback for M8 set3d and missing assets)."""
    rng = rng or random
    m = Mesh()
    body = col if not burned else CHAR
    trim = (24, 22, 22)
    m.add(box(1.8, 0.62, 4.3, body, center=(0, 0.62, 0), seg=1.6,
              cols={"top": body if not burned else (46, 38, 34)}))
    cab_prof = [(-0.86, 0.0), (0.86, 0.0), (0.72, 0.52), (-0.72, 0.52)]
    cab = prism(cab_prof, 2.1, body if not burned else (30, 27, 26), seg=1.1,
                cols={"front": (20, 22, 26) if not burned else (16, 14, 14),
                      "back": (20, 22, 26) if not burned else (16, 14, 14)})
    m.add(cab, M_IDENT, (0, 0.93, -1.25))
    win = (34, 40, 50) if not burned else (12, 11, 11)
    m.add(box(1.76, 0.3, 1.8, win, center=(0, 1.16, -0.2)))
    for wx in (-0.86, 0.86):
        for wz in (-1.35, 1.35):
            m.add(box(0.24, 0.62, 0.62, trim if not burned else (14, 13, 13), center=(wx, 0.31, wz)))
    if burned:
        m.add(box(1.5, 0.05, 0.9, RUST, center=(0, 0.95, 1.7)))
        m.add(box(0.4, 0.04, 1.3, RUST, center=(-0.5, 1.46, -0.3)))
    else:
        m.add(box(0.36, 0.12, 0.02, (200, 190, 150), center=(-0.62, 0.72, 2.16)), M_IDENT)
        m.add(box(0.36, 0.12, 0.02, (200, 190, 150), center=(0.62, 0.72, 2.16)), M_IDENT)
    return m


def _car_asset(col, burned=False, rng=None):
    """Baked ``car_m2.mesh.json`` turned to +Z nose, repainted & charred.

    Falls back to procedural ``car()`` if the mesh asset is unavailable.
    """
    key = (tuple(col), bool(burned))
    cached = _CAR_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        from game.render3d_bridge import load_mesh_asset
        verts, faces = load_mesh_asset("car_m2")
        m = Mesh()
        rot = rot_y(-90)
        scale = 1.45
        for x, y, z in verts:
            m.verts.append(((rot[0] * x + rot[2] * z) * scale,
                            y * scale,
                            (rot[6] * x + rot[8] * z) * scale))
        p = [sum(f[1]) for f in faces if len(f) > 2 and f[2] == 3]
        base = (sum(p) / float(len(p))) if p else 1.0
        char = (26, 22, 20)
        burn_k = 0.64 if burned else 0.0
        for f in faces:
            idx, fcol = f[0], tuple(f[1])
            grp = f[2] if len(f) > 2 else 0
            if grp == 3:
                k = sum(fcol) / base
                fcol = tuple(max(0, min(255, int(c * k))) for c in col)
            if burned:
                fcol = tuple(int(a + (b - a) * 0.85 * burn_k) for a, b in zip(fcol, char))
            m.faces.append((tuple(idx), fcol, 2, True, False))
        _CAR_CACHE[key] = m
        return m
    except Exception:
        return car(col, burned, rng)


def _wire(m, a, b, col=(26, 28, 34), w=0.07):
    """Thin square tube power-line span from a to b (slopes cleanly with sag)."""
    dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    ln = math.sqrt(dx * dx + dy * dy + dz * dz)
    if ln < 0.05:
        return
    ux, uy, uz = dx / ln, dy / ln, dz / ln
    px, pz = -uz, ux
    pl = math.hypot(px, pz)
    if pl < 1e-6:
        px, pz, pl = 1.0, 0.0, 1.0
    px, pz = px / pl, pz / pl
    qx, qy, qz = uy * pz, uz * px - ux * pz, -uy * px
    h = w * 0.5
    ra = [(a[0] + px * h, a[1], a[2] + pz * h),
          (a[0] - px * h, a[1], a[2] - pz * h),
          (a[0] - qx * h, a[1] - qy * h, a[2] - qz * h),
          (a[0] + qx * h, a[1] + qy * h, a[2] + qz * h)]
    rb = [(b[0] + px * h, b[1], b[2] + pz * h),
          (b[0] - px * h, b[1], b[2] - pz * h),
          (b[0] - qx * h, b[1] - qy * h, b[2] - qz * h),
          (b[0] + qx * h, b[1] + qy * h, b[2] + qz * h)]
    for i in range(4):
        j = (i + 1) % 4
        m.face([ra[i], rb[i], rb[j], ra[j]], col, 2, True)


def _build_route12_flanks(r, rng, t_conc, t_conc_d, t_stucco, t_rib, t_steel, t_steel_d, t_rust):
    """Fill east & west flanks with accurate Route 12 landmarks from M2 and M8:
    control building, security hut, intact fuel tanker, service yard, trees,
    hedgerows, telegraph poles + sagging wires, Acaristan farmstead & hills."""
    from cutscenes import m7world3d as W7
    from cutscenes import m7palette3d as P

    # ── EAST FLANK (+X): M2 Checkpoint Control Building, Security Hut, Yard & Intact Tanker ──
    east = Mesh()
    # Concrete service yard apron east of the highway (x = 14..42, z = -4..52)
    east.add(quad_xz(14.5, -6.0, 42.0, 52.0, -0.01, t_conc_d, layer=0, seg=6.0))
    # Security hut right beside the east barrier (x = 20.5, z = 8.5)
    east.add(box(4.2, 2.9, 4.4, t_stucco, center=(20.5, 1.45, 8.5)))
    east.add(box(4.8, 0.24, 5.0, t_rib, center=(20.5, 3.02, 8.5)))
    east.add(box(0.08, 1.0, 2.2, (205, 186, 134), center=(18.36, 1.75, 8.5), emissive=True))
    east.add(box(2.0, 1.0, 0.08, (186, 172, 126), center=(20.5, 1.75, 6.26), emissive=True))
    # Route 12 Control Building (two-story checkpoint admin block, x = 29.0, z = 34.0)
    east.add(box(12.0, 6.6, 16.0, t_stucco, center=(29.0, 3.3, 34.0), seg=3.0))
    east.add(box(12.4, 0.45, 16.4, t_conc_d, center=(29.0, 6.75, 34.0), seg=4.0))
    # Roof HVAC unit & radio mast on Control Building
    east.add(box(2.4, 1.1, 2.8, t_steel_d, center=(28.0, 7.45, 32.0)))
    east.add(box(0.14, 5.5, 0.14, t_steel, center=(25.0, 9.5, 38.0)))
    east.add(box(1.4, 0.08, 0.08, t_steel, center=(25.0, 11.4, 38.0)))
    east.add(box(0.16, 0.16, 0.16, (240, 48, 38), center=(25.0, 12.3, 38.0), emissive=True))
    # Lit west-facing & south-facing windows on Control Building
    for wz in (28.5, 32.0, 35.5, 39.0):
        for wy, lit in ((2.1, True), (4.6, wz in (32.0, 35.5))):
            col = (214, 188, 128) if lit else (26, 32, 42)
            east.add(box(0.08, 1.15, 2.0, col, center=(22.96, wy, wz), emissive=lit))
    for wx in (25.5, 29.0, 32.5):
        east.add(box(2.0, 1.15, 0.08, (192, 170, 118), center=(wx, 2.1, 25.96), emissive=True))
    # Service yard crates & fuel drums near the control building / security hut
    t_crate = _t("crate", (96, 82, 58), tint=True)
    for cx, cz, cw, ch, cd in (
        (17.8, 12.6, 1.3, 1.0, 1.2), (19.2, 12.9, 1.0, 0.8, 1.0),
        (17.4, 24.5, 1.4, 1.1, 1.4), (21.5, 28.0, 1.6, 1.2, 1.3),
        (18.5, 42.0, 1.5, 1.1, 1.2),
    ):
        east.add(box(cw, ch, cd, t_crate, center=(cx, ch * 0.5, cz)))
    for bx, bz in ((17.2, 11.2), (17.9, 11.4), (22.0, 16.0), (22.6, 16.5)):
        east.add(box(0.58, 0.92, 0.58, t_rust, center=(bx, 0.46, bz)))
    # Concrete perimeter wall along the east yard edge (x = 42)
    east.add(box(0.45, 2.4, 58.0, t_conc, center=(42.0, 1.2, 23.0), seg=6.0))
    r.bake(east)

    # Intact M2 fuel tanker parked in the east service yard (before M2 finale explosion)
    try:
        from game import tanker3d
        tk = tanker3d.build_intact(7.7, 2.7, headlights=True)
        # tanker3d nose is -X; rot_y(98) turns nose slightly N-NE in the yard
        r.bake(tk, rot_y(98.0), (19.6, 0.0, 19.2))
    except Exception:
        pass

    # ── WEST & EAST COUNTRYSIDE (M8 Route 12 authentic farmland, trees, poles, farms, hills) ──
    country = Mesh()
    # Patched farmland fields beyond both highway verges
    kinds = (("m7_stubble", W7._v(W7.STUBBLE, -34)),
             ("m7_furrow", W7._v(P.TRACK_D, -26)),
             ("m7_grass", W7._v(W7.GRASS, -34)))
    for side in (-1, 1):
        x_start = -150.0 if side < 0 else 44.0
        x_end = -22.0 if side < 0 else 150.0
        z = -40.0
        while z < 175.0:
            z1 = z + rng.uniform(28.0, 48.0)
            x = x_start
            while x < x_end:
                x1 = min(x_end, x + rng.uniform(24.0, 44.0))
                if rng.random() < 0.78:
                    kname, kcol = kinds[rng.randrange(3)]
                    country.add(quad_xz(x + 0.4, z + 0.4, x1 - 0.4, z1 - 0.4, -0.042,
                                        _t(kname, kcol, tint=True), layer=0, seg=20.0))
                x = x1
            z = z1

    # West roadside hedgerow + post-and-rail fence (fills seby_west midground)
    country.add(W7._hedgerow(-17.8, -32.0, -17.8, 128.0, seed=12))
    # East perimeter hedgerow beyond the service yard
    country.add(W7._hedgerow(44.5, -30.0, 44.5, 130.0, seed=19))
    country.add(W7._hedgerow(18.0, 54.0, 44.5, 54.0, seed=23))

    # Roadside Route 12 green highway sign on the west shoulder
    country.add(box(2.2, 1.05, 0.10, SIGN_G, center=(-16.2, 2.6, 17.5)))
    country.add(box(1.7, 0.12, 0.12, (218, 224, 214), center=(-16.2, 2.75, 17.44)))
    country.add(box(1.2, 0.10, 0.12, (218, 224, 214), center=(-16.4, 2.42, 17.44)))
    for sp in (-0.75, 0.75):
        country.add(box(0.10, 2.9, 0.10, t_steel, center=(-16.2 + sp, 1.45, 17.5)))

    # Telegraph poles + sagging wires running along the west shoulder (x = -19.8)
    prev_p = None
    for pz in range(-28, 132, 26):
        px = -19.8
        country.add(W7._pole(), rot_y(0), (px, 0.0, float(pz)))
        if prev_p is not None:
            px0, pz0 = prev_p
            for dx in (-0.65, 0.65):
                pa = (px0 + dx, W7.POLE_H - 0.06, float(pz0))
                pb = (px + dx, W7.POLE_H - 0.06, float(pz))
                mid = (px + dx, W7.POLE_H - 0.85, 0.5 * (pz0 + pz))
                _wire(country, pa, mid)
                _wire(country, mid, pb)
        prev_p = (px, pz)

    # Power poles along east verge north of the control building
    for pz in range(62, 138, 28):
        country.add(W7._pole(), rot_y(0), (19.5, 0.0, float(pz)))

    # West & East roadside tree belts (poplars, shelter trees, walnuts) — breaks up the horizon!
    makers = (W7.tree, W7._shelter_tree, W7._walnut)
    for i, pz in enumerate(range(-28, 136, 9)):
        # West windbreak poplars & clustered trees
        if i % 2 == 0:
            country.add(W7._poplar(10 + i, rng.uniform(10.5, 15.5)),
                        t=(-22.5 - rng.uniform(0.0, 4.5), 0.0, float(pz)))
        country.add(makers[i % 3](40 + i), rot_y(rng.uniform(0, 360)),
                    (-26.0 - rng.uniform(0.0, 18.0), 0.0, float(pz) + rng.uniform(-3.0, 3.0)))
        if i % 3 == 0:
            country.add(makers[(i + 1) % 3](90 + i), rot_y(rng.uniform(0, 360)),
                        (-52.0 - rng.uniform(0.0, 34.0), 0.0, float(pz) + rng.uniform(-4.0, 4.0)))
        # East trees behind the control building & along the north stretch
        if pz < -6 or pz > 54:
            country.add(makers[(i + 2) % 3](140 + i), rot_y(rng.uniform(0, 360)),
                        (24.0 + rng.uniform(0.0, 18.0), 0.0, float(pz) + rng.uniform(-3.0, 3.0)))
        if i % 2 == 0:
            country.add(W7._poplar(200 + i, rng.uniform(11.0, 15.5)),
                        t=(47.0 + rng.uniform(0.0, 10.0), 0.0, float(pz)))

    # Mid-ground Acaristan farmstead on the west flank (directly visible in seby_west!)
    country.add(W7.house(lit=True), rot_y(82), (-54.0, 0.0, 18.0))
    country.add(W7.barn(), rot_y(90), (-64.0, 0.0, 34.0))
    country.add(W7._farm_silo(), t=(-56.0, 0.0, 42.0))
    country.add(W7.shed(), rot_y(90), (-48.0, 0.0, 4.0))
    for hx, hz in ((-34.0, 12.0), (-38.0, 22.0), (-32.0, 36.0), (-42.0, 46.0)):
        country.add(W7.hay(rng.randint(2, 4)), rot_y(rng.uniform(0, 360)), (hx, 0.0, hz))

    # Distant east farmstead & water tower (visible in dead_air / gabi_lane / darius)
    country.add(W7.house(lit=True), rot_y(-95), (62.0, 0.0, 14.0))
    country.add(W7.barn(), rot_y(-90), (74.0, 0.0, 28.0))
    country.add(W7._farm_silo(), t=(66.0, 0.0, 34.0))
    country.add(W7._landscape_water_tower(), t=(54.0, 0.0, 74.0))
    country.add(W7._landscape_hut(True), rot_y(-90), (50.0, 0.0, -14.0))

    # Flanking dusk hills on BOTH west and east horizons (inside fog_end so they read!)
    for side in (-1, 1):
        for i in range(7):
            hx = side * rng.uniform(128.0, 156.0)
            hz = -20.0 + i * 32.0
            country.add(W7._bipyr(hx, 0.0, hz, rng.uniform(36.0, 56.0),
                                  rng.uniform(14.0, 26.0), 1.0, (44, 48, 56), n=7))

    r.bake(country)


def build(r):
    """Bake the static set into renderer ``r``. Returns dict of handles."""
    rng = random.Random(1212)
    H = {}

    t_asph = _t("pavement", ASPHALT, tint=True)
    t_asph_b = _t("pavement", ASPHALT_B, tint=True)
    t_wet = _t("pavement", WET, tint=True)
    t_shld = _t("m7_gravel", SHOULDER, tint=True)
    t_grass = _t("m7_grass", GRASS, tint=True)
    t_grass_b = _t("m7_grass", GRASS_B, tint=True)
    t_conc = _t("concrete", CONCRETE, tint=True)
    t_conc_d = _t("concrete", CONCRETE_D, tint=True)
    t_stucco = _t("stucco", (142, 138, 130), tint=True)
    t_rib = _t("metal_rib", (158, 154, 146), tint=True)
    t_steel = _t("steel", STEEL, tint=True)
    t_steel_d = _t("steel", STEEL_D, tint=True)
    t_rust = _t("rust", RUST, tint=True)

    # ground ----------------------------------------------------------------
    def road_col(i, j):
        return t_asph if (i + j) % 2 else t_asph_b

    r.bake(quad_xz(-14, -40, 14, 30, 0.0, t_asph, layer=0, seg=3.5, colfn=lambda i, j: (
        t_wet if rng.random() < 0.14 else road_col(i, j))))
    r.bake(quad_xz(-14, 30, 14, 150, 0.0, t_asph, layer=0, seg=8.0, colfn=road_col))
    for sx0, sx1 in ((-24, -14), (14, 24)):
        r.bake(quad_xz(sx0, -40, sx1, 150, -0.02, t_shld, layer=0, seg=10.0))
    for sx0, sx1 in ((-160, -24), (24, 160)):
        r.bake(quad_xz(sx0, -40, sx1, 260, -0.05, t_grass, layer=0, seg=34.0,
                       colfn=lambda i, j: t_grass if (i + j) % 2 else t_grass_b))
    r.bake(quad_xz(-24, 150, 24, 260, -0.03, t_asph_b, layer=0, seg=30.0))

    # road markings (decal layer)
    paint = Mesh()
    for lx in (-7.0, 0.0, 7.0):
        z = -38.0
        while z < 148:
            if not (-10 < z < 7):
                paint.add(quad_xz(lx - 0.07, z, lx + 0.07, z + 3.0, 0.01, PAINT_W, layer=1))
            z += 9.0
    for ex in (-13.6, 13.6):
        paint.add(quad_xz(ex - 0.09, -40, ex + 0.09, 150, 0.01, PAINT_Y, layer=1, seg=12.0))
    # stop line
    paint.add(quad_xz(-14, 2.4, 14, 2.75, 0.01, PAINT_W, layer=1, seg=4.0))
    r.bake(paint)

    # rain puddles (wet sheen discs on asphalt)
    for _ in range(28):
        px, pz = rng.uniform(-12, 12), rng.uniform(-18, 44)
        r.bake(disc_xz(px, pz, rng.uniform(0.55, 1.75), 0.012, (64, 72, 86), n=9,
                       wobble=[rng.uniform(.72, 1.18) for _ in range(9)]))

    # highway steel guardrails along both shoulders
    rail = Mesh()
    for side in (-1, 1):
        gx = 14.35 * side
        rail.add(box(0.14, 0.28, 170.0, t_steel, center=(gx, 0.66, 52.0), seg=6.0))
        for rz in range(-32, 136, 8):
            rail.add(box(0.12, 0.80, 0.12, t_steel_d, center=(gx + 0.12 * side, 0.40, rz)))
    r.bake(rail)

    # toll plaza -------------------------------------------------------------
    plaza = Mesh()
    for ix in (-10.5, -3.5, 3.5, 10.5):
        plaza.add(box(1.42, 0.25, 11.2, t_conc_d, center=(ix, 0.125, -0.5 + PLAZA_DZ), seg=2.8))
        # yellow/black crash island nose
        plaza.add(box(1.44, 0.58, 0.64, (186, 146, 40), center=(ix, 0.30, 5.3 + PLAZA_DZ)))
        plaza.add(box(1.46, 0.16, 0.66, (28, 28, 30), center=(ix, 0.46, 5.3 + PLAZA_DZ)))
        # concrete toll booth with recessed glass & warm interior glow
        plaza.add(box(1.28, 2.45, 2.65, t_stucco, center=(ix, 1.48, -1.0 + PLAZA_DZ)))
        plaza.add(box(1.32, 0.92, 1.92, (28, 36, 46), center=(ix, 1.78, -1.0 + PLAZA_DZ),
                      skip=("top", "bottom")))
        # dimly lit interior booth windows (faces north & south)
        plaza.add(box(0.92, 0.68, 0.04, (162, 178, 170), center=(ix, 1.80, 0.34 + PLAZA_DZ),
                      emissive=True))
        plaza.add(box(0.92, 0.68, 0.04, (132, 148, 144), center=(ix, 1.80, -2.34 + PLAZA_DZ),
                      emissive=True))
        # booth overhang roof
        plaza.add(box(1.56, 0.18, 2.95, _t("metal_rib", (92, 42, 36), tint=True),
                      center=(ix, 2.78, -1.0 + PLAZA_DZ)))
        # canopy pillars
        plaza.add(box(0.52, 6.0, 0.52, t_conc_d, center=(ix, 3.0, 2.8 + PLAZA_DZ), seg=2.0))
        plaza.add(box(0.52, 6.0, 0.52, t_conc_d, center=(ix, 3.0, -4.8 + PLAZA_DZ), seg=2.0))
    r.bake(plaza)

    canopy = Mesh()
    canopy.add(box(30.0, 0.85, 9.6, t_rib, center=(0, 6.42, -1.0 + PLAZA_DZ), seg=3.2,
                   cols={"bottom": t_conc_d,
                         "front": _t("metal_rib", (166, 48, 40), tint=True),
                         "back": _t("metal_rib", (166, 48, 40), tint=True)}))
    # canopy fascia trim + warm recessed ceiling fixtures
    canopy.add(box(30.2, 0.14, 9.7, t_steel_d, center=(0, 6.90, -1.0 + PLAZA_DZ), seg=4.0))
    for lx in range(-12, 13, 3):
        canopy.add(box(0.70, 0.06, 0.70, (255, 226, 168),
                       center=(lx, 5.98, 1.6 + PLAZA_DZ), emissive=True))
        canopy.add(box(0.70, 0.06, 0.70, (235, 206, 148),
                       center=(lx, 5.98, -3.4 + PLAZA_DZ), emissive=True))
    r.bake(canopy)

    # boom barriers (one per lane, some smashed)
    boom = Mesh()
    for _i, (px, lane_dir, ang) in enumerate(((-10.5, 1, 0), (-3.5, 1, 32), (3.5, 1, 0), (10.5, -1, 74))):
        boom.add(box(0.36, 1.1, 0.36, t_stucco, center=(px + 0.5 * lane_dir, 0.8, 4.3 + PLAZA_DZ)))
        seg_m = Mesh()
        for k in range(7):
            c = (196, 34, 32) if k % 2 == 0 else (222, 222, 212)
            seg_m.add(box(0.8, 0.12, 0.1, c, center=(0.4 + 0.8 * k, 0, 0)))
        m = m_mul(rot_y(0 if lane_dir > 0 else 180), rot_z(-ang))
        boom.add(seg_m, m, (px + 0.5 * lane_dir, 1.25, 4.3 + PLAZA_DZ))
    r.bake(boom)

    # jersey barrier row: the only cover in the lane
    jb = Mesh()
    for x0, x1 in BARRIERS:
        jb.add(jersey(x0, x1, BARRIER_Z))
    H["barriers"] = r.bake(jb)

    # field radio dropped in the lane
    rad = Mesh()
    rad.add(box(0.42, 0.26, 0.24, _t("steel", (52, 60, 44), tint=True),
                center=(FIELD_RADIO[0], 0.13, FIELD_RADIO[2])))
    rad.add(box(0.02, 0.62, 0.02, (16, 16, 16),
                center=(FIELD_RADIO[0] + 0.15, 0.55, FIELD_RADIO[2] - 0.05)))
    rad.add(box(0.10, 0.05, 0.18, (18, 18, 18),
                center=(FIELD_RADIO[0] - 0.32, 0.03, FIELD_RADIO[2] + 0.1)))
    # tiny green power LED on the field radio
    rad.add(box(0.03, 0.03, 0.02, (80, 230, 120),
                center=(FIELD_RADIO[0] - 0.12, 0.20, FIELD_RADIO[2] + 0.13), emissive=True))
    H["radio"] = r.bake(rad)

    # cars (real car_m2 GLB assets + scorch decals under burned wrecks) -------
    pal = [(112, 42, 38), (58, 72, 90), (132, 124, 106)]
    car_shadows = []
    for (cx, cz), yaw, burned in CARS:
        col = rng.choice(pal)
        r.bake(_car_asset(col, burned, rng), rot_y(yaw), (cx, 0.0, cz))
        car_shadows.append((cx, cz))
        if burned:
            r.bake(disc_xz(cx, cz, 2.55, 0.014, (24, 22, 21), n=10,
                           wobble=[rng.uniform(0.82, 1.15) for _ in range(10)]))
    H["car_shadows"] = car_shadows
    H["fire_cars"] = list(FIRE_CARS)

    # gantry -------------------------------------------------------------------
    g = Mesh()
    for gx in (-15.5, 15.5):
        g.add(box(0.72, 8.6, 0.72, t_steel, center=(gx, 4.3, GANTRY_Z), seg=2.2))
        g.add(box(1.65, 0.42, 1.65, t_conc_d, center=(gx, 0.21, GANTRY_Z)))
    g.add(box(31.5, 0.50, 0.50, t_steel, center=(0, 8.2, GANTRY_Z), seg=2.5))
    g.add(box(31.5, 0.32, 0.32, t_steel_d, center=(0, 6.9, GANTRY_Z), seg=2.5))
    # truss verticals + slanted diagonal web braces
    for k in range(-15, 16, 2):
        g.add(box(0.11, 1.3, 0.11, t_steel_d, center=(k, 7.55, GANTRY_Z)))
        if k < 15:
            diag = box(0.08, 1.95, 0.08, t_rust)
            ang = 48.0 if (k // 2) % 2 == 0 else -48.0
            g.add(diag, rot_z(ang), (k + 1.0, 7.55, GANTRY_Z))
    # catwalk on the south side + safety railing
    g.add(box(31.0, 0.08, 1.35, t_steel_d, center=(0, 6.72, GANTRY_Z - 0.9), seg=3.0))
    g.add(box(31.0, 0.05, 0.05, t_steel, center=(0, 7.75, GANTRY_Z - 1.5), seg=3.0))
    g.add(box(31.0, 0.04, 0.04, t_steel_d, center=(0, 7.25, GANTRY_Z - 1.5), seg=3.0))
    for k in range(-15, 16, 3):
        g.add(box(0.05, 1.0, 0.05, t_steel_d, center=(k, 7.25, GANTRY_Z - 1.5)))
    # highway sign panels (face south, toward the plaza)
    t_sign = _t("metal_rib", SIGN_G, tint=True)
    for sx, w, txt in ((-8.0, 7.5, 3), (1.5, 6.0, 2), (9.5, 6.5, 2)):
        g.add(box(w, 2.6, 0.18, t_sign, center=(sx, 9.6, GANTRY_Z + 0.2), seg=2.0,
                  cols={"front": t_sign}))
        g.add(box(w - 0.3, 0.07, 0.02, (216, 226, 216), center=(sx, 10.75, GANTRY_Z + 0.1)))
        g.add(box(w - 0.3, 0.07, 0.02, (216, 226, 216), center=(sx, 8.45, GANTRY_Z + 0.1)))
        for k in range(txt):
            g.add(box(w * 0.62, 0.32, 0.02, (220, 228, 220),
                      center=(sx - w * 0.1, 10.1 - k * 0.62, GANTRY_Z + 0.09)))
        g.add(box(0.35, 0.9, 0.02, (220, 228, 220), center=(sx + w * 0.36, 9.2, GANTRY_Z + 0.09)))
    H["gantry"] = r.bake(g)

    # light poles ----------------------------------------------------------------
    lp = Mesh()
    for z in range(-30, 140, 22):
        for side in (-1, 1):
            x = 15.2 * side
            lp.add(box(0.22, 9.0, 0.22, t_steel_d, center=(x, 4.5, z)))
            lp.add(box(2.4, 0.15, 0.20, t_steel_d, center=(x - 1.1 * side, 9.0, z)))
            lp.add(box(0.65, 0.12, 0.34, (255, 214, 144),
                       center=(x - 2.1 * side, 8.9, z), emissive=True))
    r.bake(lp)

    # overpass -----------------------------------------------------------------
    op = Mesh()
    op.add(box(80, 1.6, 9, t_conc, center=(0, 7.4, 120), seg=8,
               cols={"front": t_conc_d}))
    op.add(box(80, 0.9, 0.4, t_conc, center=(0, 8.6, 115.7), seg=8))
    for px in (-20, -6, 6, 20):
        op.add(box(1.4, 6.6, 1.4, t_conc_d, center=(px, 3.3, 120), seg=3))
    r.bake(op)

    # distant skyline + hills (kept inside fog_end so silhouettes read) --------
    sk = Mesh()
    for i in range(44):
        x = -210 + i * 9.5 + rng.uniform(-2.5, 2.5)
        z = 166 + rng.uniform(0, 24)
        h = rng.uniform(8, 24) if abs(x) > 38 else rng.uniform(14, 34)
        w = rng.uniform(6, 13)
        c = rng.randint(40, 50)
        sk.add(box(w, h, w, (c, c + 3, c + 10), center=(x, h / 2, z), skip=("bottom",), emissive=True))
        for _ in range(rng.randint(1, 5)):
            wy = rng.uniform(2, h - 2)
            wx = x + rng.uniform(-w / 2 + 1, w / 2 - 1)
            sk.add(box(0.9, 0.65, 0.1, (210, 174, 108),
                       center=(wx, wy, z - w / 2 - 0.06), emissive=True))
    r.bake(sk)

    hills = Mesh()
    for i in range(14):
        x = -250 + i * 38
        hills.add(prism([(-30, 0), (30, 0), (0, rng.uniform(10, 22))], 6, (44, 48, 56)),
                  M_IDENT, (x, -0.5, 184))
    hills.faces = [(i, c, l, d, True) for i, c, l, d, e in hills.faces]
    r.bake(hills)

    # trash/debris near the plaza
    deb = Mesh()
    deb_cols = [t_conc_d, t_rust, (46, 46, 48)]
    for _ in range(44):
        x, z = rng.uniform(-12, 12), rng.uniform(-6, 32)
        if abs(z - BARRIER_Z - 0.3) < 1.2 or -9 < z < 3:
            continue
        s = rng.uniform(0.08, 0.30)
        deb.add(box(s, s * 0.5, s * 1.2, rng.choice(deb_cols),
                    center=(x, s * 0.25, z)), rot_y(rng.uniform(0, 90)))
    r.bake(deb)

    # Authentic M2 / M8 Route 12 flanks (control building, hut, intact tanker,
    # trees, hedgerows, telegraph poles + wires, farmsteads & dusk hills)
    _build_route12_flanks(r, rng, t_conc, t_conc_d, t_stucco, t_rib, t_steel, t_steel_d, t_rust)
    return H


def sky(w, h, pitch_span=900):
    """Tall dusk gradient strip; blit with an offset that follows the horizon."""
    import pygame
    surf = pygame.Surface((w, pitch_span))
    top = DUSK_SKY["top"]
    mid = (62, 66, 78)
    hor = (128, 108, 96)
    hy = pitch_span // 2
    for y in range(pitch_span):
        if y < hy:
            t = y / hy
            c = tuple(int(top[i] + (mid[i] - top[i]) * t ** 1.6) for i in range(3))
            if t > 0.80:
                k = (t - 0.80) / 0.20
                c = tuple(int(c[i] + (hor[i] - c[i]) * k) for i in range(3))
        else:
            c = (52, 54, 58)
        pygame.draw.line(surf, c, (0, y), (w, y))
    # cloud bands: long soft overcast dusk streaks
    rng = random.Random(4)
    band = pygame.Surface((w, pitch_span), pygame.SRCALPHA)
    for _ in range(48):
        y = rng.randint(int(hy * 0.25), int(hy * 0.96))
        x = rng.randint(-200, w)
        ww = rng.randint(150, 440)
        hh = rng.randint(2, 7)
        v = rng.randint(62, 102)
        pygame.draw.ellipse(band, (v, v - 2, v + 4, rng.randint(24, 58)), (x, y, ww, hh))
    surf.blit(band, (0, 0))
    return surf, hy
