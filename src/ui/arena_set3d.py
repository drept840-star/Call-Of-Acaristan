"""Per-map 3D set architecture, atmospheres, baked props & pickups for MP.

Kept separate from ``ui/arena_view3d.py`` so every Acaristan arena gets rich
materials, architectural landmarks (boxcars, toll canopy, brick colonnades,
farm well & barn, marble rotunda), baked 3D vehicles/crates/medkits, and
distinct lighting/weather without bloating the camera/HUD controller.
"""
import math
import traceback

from core.config import TILE_SIZE
from core.state import STATE
from game import topdown3d as td
from game.topdown3d import K, to3
from missions import arena as AR
from missions import defusal_maps as DM
from net import protocol as P
from ui import mp3d

WALL_H = AR.WALL_H_3D
OUTER_WALL_H = AR.OUTER_WALL_H_3D
COVER_H = AR.COVER_H_3D
WINDOW_SILL_H = AR.WINDOW_SILL_H_3D
WINDOW_HEAD_H = AR.WINDOW_HEAD_H_3D
CANOPY_Y = AR.CANOPY_Y_3D
LAMP_Y = WALL_H - 0.36
WALL_SHADE = ((0.0, 0.36, 0.68), (0.36, 0.88, 0.86))
WALL_LIT = (0.28, 1.12)

PICKUP_COL = {"health": (90, 230, 130), "armour": (110, 170, 255)}
WEAPON_PICKUP_COL = {
    P.WPN_PISTOL: (182, 192, 204),
    P.WPN_OS12: (235, 150, 70),
    P.WPN_K9: (200, 120, 235),
    P.WPN_SHOTGUN: (176, 200, 112),
    P.WPN_SUPP_PISTOL: (132, 206, 224),
    P.WPN_KG74U: (236, 178, 92),
    P.WPN_AKM: (232, 118, 76),
    P.WPN_SNIPER: (158, 224, 168),
    P.WPN_LMG: (218, 188, 96),
    P.WPN_TACTICAL_LMG: (116, 224, 244),
}
PICKUP_RIG = {
    P.WPN_PISTOL: "pistol",
    P.WPN_OS12: "os12",
    P.WPN_K9: "k9_smg",
    P.WPN_SHOTGUN: "shotgun",
    P.WPN_SUPP_PISTOL: "suppressed_pistol",
    P.WPN_KG74U: "kg74u",
    P.WPN_AKM: "akm",
    P.WPN_SNIPER: "sniper",
    P.WPN_LMG: "lmg",
    P.WPN_TACTICAL_LMG: "tactical_lmg",
}

# Per-map atmosphere, textures, sky, lighting & reflections.
THEMES = {
    "yard": dict(
        # Border Rail — cold snowy M6 whiteout night
        floor=("snow_trod", (152, 162, 176)),
        wall=("concrete", (96, 102, 110)),
        cap=(168, 176, 188),
        cover=("crate", (114, 90, 62)),
        canopy=("metal_rib", (64, 72, 82)),
        sky_top=(6, 10, 20), sky_bot=(26, 36, 56), sky_sodium=(64, 52, 36),
        fog=(20, 28, 42), fog_start=32.0, fog_end=145.0,
        lamp=(255, 198, 118), key=(0.82, 0.90, 1.08),
        ambient=0.36, diffuse=0.64, sky_fill=0.18,
        moon=(124.0, 19.0), stars=130, skyline=(22, 28, 40),
        wetness=0.22, marble_refl=0.0, weather="snow",
    ),
    "crossfire": dict(
        # Route 12 — overcast amber-dusk highway border checkpoint
        floor=("pavement", (56, 58, 62)),
        wall=("concrete", (104, 100, 94)),
        cap=(82, 80, 76),
        cover=("concrete", (118, 114, 108)),
        canopy=("steel", (58, 64, 72)),
        sky_top=(18, 22, 34), sky_bot=(66, 54, 46), sky_sodium=(108, 68, 36),
        fog=(30, 28, 32), fog_start=34.0, fog_end=150.0,
        lamp=(255, 192, 106), key=(0.98, 0.88, 0.78),
        ambient=0.34, diffuse=0.68, sky_fill=0.16,
        moon=False, stars=35, skyline=(26, 25, 30),
        wetness=0.44, marble_refl=0.0, weather="none",
    ),
    "foundry": dict(
        # Print Works — wet neon/sodium M5 Lower Quarter curfew courtyard
        floor=("pavement", (48, 50, 56)),
        wall=("brick", (102, 64, 52)),
        cap=(72, 66, 62),
        cover=("crate", (152, 144, 128)),
        canopy=("metal_rib", (52, 56, 62)),
        sky_top=(7, 9, 16), sky_bot=(28, 26, 36), sky_sodium=(96, 52, 28),
        fog=(18, 19, 26), fog_start=30.0, fog_end=138.0,
        lamp=(255, 162, 86), key=(0.92, 0.88, 0.98),
        ambient=0.30, diffuse=0.66, sky_fill=0.14,
        moon=(215.0, 22.0), stars=80, skyline=(20, 21, 28),
        wetness=0.56, marble_refl=0.0, weather="rain",
    ),
    "fallow": dict(
        # Fallow Yard — warm golden-hour / late-dusk M7 farmstead
        floor=("m7_dirt", (112, 92, 68)),
        wall=("m7_barnboard", (104, 72, 48)),
        cap=(96, 84, 70),
        cover=("m7_hay", (158, 134, 78)),
        canopy=("m7_tin", (92, 86, 78)),
        sky_top=(24, 34, 56), sky_bot=(122, 78, 52), sky_sodium=(134, 82, 42),
        fog=(48, 38, 36), fog_start=36.0, fog_end=160.0,
        lamp=(255, 206, 132), key=(1.04, 0.92, 0.78),
        ambient=0.42, diffuse=0.74, sky_fill=0.20,
        moon=False, stars=20, skyline=(36, 30, 28),
        wetness=0.14, marble_refl=0.0, weather="none",
    ),
    "marble": dict(
        # Marble Hall — moody indoor M8 Ministry/Palace colonnade
        floor=("concrete", (154, 150, 142)),
        wall=("stucco", (142, 134, 122)),
        cap=(116, 108, 96),
        cover=("m7_plank", (92, 60, 40)),
        canopy=("ashlar", (124, 118, 108)),
        sky_top=(10, 13, 20), sky_bot=(26, 32, 44), sky_sodium=(74, 58, 42),
        fog=(22, 24, 30), fog_start=30.0, fog_end=130.0,
        lamp=(255, 224, 168), key=(0.96, 0.95, 0.92),
        ambient=0.38, diffuse=0.68, sky_fill=0.18,
        moon=False, stars=0, skyline=(22, 24, 30),
        wetness=0.16, marble_refl=0.30, weather="none",
    ),
    "north_customs": dict(
        # North Customs (Defusal) — snowy border depot under orange sodium lamps
        floor=("snow_trod", (148, 158, 174)),
        wall=("concrete", (94, 100, 110)),
        cap=(166, 174, 186),
        cover=("crate", (116, 92, 64)),
        canopy=("metal_rib", (62, 70, 82)),
        sky_top=(6, 10, 20), sky_bot=(24, 36, 56), sky_sodium=(72, 54, 36),
        fog=(18, 26, 40), fog_start=40.0, fog_end=180.0,
        lamp=(255, 194, 112), key=(0.84, 0.90, 1.08),
        ambient=0.36, diffuse=0.66, sky_fill=0.18,
        moon=(124.0, 20.0), stars=125, skyline=(22, 28, 40),
        wetness=0.24, marble_refl=0.0, weather="snow",
    ),
    "press_house": dict(
        # Press House (Defusal) — rainy dusk print hall + marble atrium + wet yard
        floor=("pavement", (50, 54, 60)),
        wall=("brick", (102, 66, 54)),
        cap=(76, 70, 66),
        cover=("crate", (146, 138, 122)),
        canopy=("metal_rib", (54, 58, 66)),
        sky_top=(8, 11, 18), sky_bot=(30, 30, 42), sky_sodium=(96, 58, 32),
        fog=(18, 20, 28), fog_start=38.0, fog_end=175.0,
        lamp=(255, 174, 96), key=(0.94, 0.90, 0.98),
        ambient=0.33, diffuse=0.68, sky_fill=0.16,
        moon=(212.0, 22.0), stars=75, skyline=(20, 22, 30),
        wetness=0.52, marble_refl=0.08, weather="rain",
    ),
}

_MESH_CACHE = {}
_PICKUP_MESH_CACHE = {}
_ERR_ONCE = set()
_mix = td.mix


def _scale_col(col, k):
    return tuple(max(0, min(255, int(c * k))) for c in col)


def _tile_col(col, ci, ri):
    h = (ci * 73856093) ^ (ri * 19349663)
    k = 1.0 + (h % 9 - 4) * 0.011
    lean = ((h >> 5) % 5 - 2) * 0.006
    return (col[0] * k * (1.0 + lean), col[1] * k, col[2] * k * (1.0 - lean))


def _load_baked_mesh(ref, target_w, target_h, target_d):
    """Load an ``ae.mesh/1`` asset (2- or 3-item faces), grounded at y=0."""
    key = (ref, round(target_w, 2), round(target_h, 2), round(target_d, 2))
    if key in _MESH_CACHE:
        return _MESH_CACHE[key]
    from engine3d import Mesh, box
    try:
        from game.render3d_bridge import load_mesh_asset
        verts, faces = load_mesh_asset(ref)
        if not verts or not faces:
            raise ValueError("empty mesh %s" % ref)
        xs = [float(v[0]) for v in verts]
        ys = [float(v[1]) for v in verts]
        zs = [float(v[2]) for v in verts]
        cx = 0.5 * (min(xs) + max(xs))
        y0 = min(ys)
        cz = 0.5 * (min(zs) + max(zs))
        bw = max(1e-4, max(xs) - min(xs))
        bh = max(1e-4, max(ys) - y0)
        bd = max(1e-4, max(zs) - min(zs))
        # Uniform fit inside target footprint + height so proportions stay real.
        sc = min(target_w / bw, target_h / bh, target_d / bd)
        m = Mesh()
        m.verts = [((float(v[0]) - cx) * sc,
                    (float(v[1]) - y0) * sc,
                    (float(v[2]) - cz) * sc) for v in verts]
        m.faces = []
        for f in faces:
            idx = tuple(f[0])
            col = tuple(int(c) for c in f[1][:3])
            flag = int(f[2]) if len(f) > 2 else 0
            emissive = (flag == 1)
            m.faces.append((idx, col, 2, True, emissive))
    except Exception:
        if ref not in _ERR_ONCE:
            _ERR_ONCE.add(ref)
            traceback.print_exc()
        m = box(target_w * 0.88, target_h * 0.85, target_d * 0.88,
                (76, 80, 86), center=(0.0, target_h * 0.425, 0.0))
    _MESH_CACHE[key] = m
    return m


def _boxcar_mesh(w, h, d, col):
    """Corrugated Eastern-bloc freight boxcar grounded on steel bogies."""
    from engine3d import Mesh, box, tex
    m = Mesh()
    body_col = tex("boxcar", like=col, tint=True)
    trim = _scale_col(col, 0.58)
    roof = tex("metal_rib", like=(78, 82, 88), tint=True)
    iron = (32, 34, 38)
    # Undercarriage + bogie wheel blocks
    m.add(box(w * 0.94, 0.44, d * 0.82, iron, center=(0.0, 0.22, 0.0)))
    for sx in (-w * 0.32, w * 0.32):
        m.add(box(0.75, 0.42, d * 0.92, (24, 26, 30), center=(sx, 0.21, 0.0)))
    # Main ribbed hull
    m.add(box(w * 0.96, h - 0.62, d * 0.94, body_col,
              center=(0.0, 0.44 + (h - 0.62) * 0.5, 0.0), seg=2.4))
    # Central sliding freight door on both long sides
    m.add(box(1.35, h - 0.86, d * 0.98, trim,
              center=(0.0, 0.44 + (h - 0.86) * 0.5, 0.0)))
    # Arched roof cap + snow crust
    m.add(box(w * 0.99, 0.18, d * 0.98, roof, center=(0.0, h - 0.09, 0.0)))
    m.add(box(w * 0.92, 0.07, d * 0.88, (186, 194, 206),
              center=(0.0, h + 0.03, 0.0)))
    return m


def _well_roof_mesh():
    """Timber-framed stone courtyard well canopy (M7 Fallow Yard landmark)."""
    from engine3d import Mesh, box, tex
    m = Mesh()
    timber = tex("m7_plank", like=(88, 64, 42), tint=True)
    tin = tex("m7_tin", like=(96, 92, 86), tint=True)
    # Two outer timber posts + overhead crossbeam + pitched corrugated tin roof
    for sx in (-1.10, 1.10):
        m.add(box(0.16, 2.75, 0.16, timber, center=(sx, 1.375, 0.0)))
    m.add(box(2.50, 0.18, 0.18, timber, center=(0.0, 2.68, 0.0)))
    m.add(box(2.80, 0.12, 1.95, tin, center=(0.0, 2.92, 0.0)))
    m.add(box(2.50, 0.10, 1.20, tin, center=(0.0, 3.04, 0.0)))
    return m


def _workstation_mesh():
    """Compact Soviet desk + PC/CRT terminal for Signal Box / Marble Hall."""
    from engine3d import Mesh, box, tex
    m = Mesh()
    wood = tex("m7_plank", like=(86, 62, 44), tint=True)
    m.add(box(1.10, 0.08, 0.62, wood, center=(0.0, 0.76, 0.0)))
    for sx in (-0.48, 0.48):
        m.add(box(0.08, 0.74, 0.56, _scale_col((86, 62, 44), 0.72),
                  center=(sx, 0.37, 0.0)))
    crt = _load_baked_mesh("monitor_crt", 0.42, 0.40, 0.40)
    pc = _load_baked_mesh("pc_zarya", 0.44, 0.22, 0.42)
    m.add(crt, t=(-0.22, 0.80, 0.0))
    m.add(pc, t=(0.24, 0.80, 0.0))
    return m


def _pitched_roof_mesh(w, d, base_y, ridge_h, style="metal"):
    """Overhanging pitched gable roof built from outward-wound boxes."""
    from engine3d import Mesh, box, rot_x, tex
    m = Mesh()
    if style == "tile":
        roof_col = tex("m7_tile", like=(126, 62, 46), tint=True)
        gable_col = tex("stucco", like=(134, 126, 114), tint=True)
        trim_col = (76, 46, 34)
    elif style == "tin":
        roof_col = tex("m7_tin", like=(94, 88, 80), tint=True)
        gable_col = tex("m7_barnboard", like=(96, 68, 46), tint=True)
        trim_col = (64, 52, 42)
    else:
        roof_col = tex("metal_rib", like=(68, 76, 86), tint=True)
        gable_col = tex("concrete", like=(92, 98, 106), tint=True)
        trim_col = (46, 52, 60)
    half_d = d * 0.5 + 0.34
    slope_len = math.hypot(half_d, ridge_h)
    slope_deg = math.degrees(math.atan2(ridge_h, half_d))
    # Two sloped eaves pitched along +/-Z so ridge runs east-west along X
    slab = box(w + 0.44, 0.14, slope_len, roof_col, center=(0.0, 0.0, 0.0))
    m.add(slab, m=rot_x(-slope_deg), t=(0.0, base_y + ridge_h * 0.5, -half_d * 0.5))
    m.add(slab, m=rot_x(slope_deg), t=(0.0, base_y + ridge_h * 0.5, half_d * 0.5))
    # Ridge beam cap
    m.add(box(w + 0.50, 0.18, 0.28, trim_col, center=(0.0, base_y + ridge_h + 0.04, 0.0)))
    # Stepped gable-end infill walls on +/-X ends
    steps = 4
    sh = ridge_h / float(steps)
    for i in range(steps):
        frac = 1.0 - (i + 0.5) / float(steps)
        gw = max(0.35, d * frac)
        gy = base_y + (i + 0.5) * sh
        for sx in (-w * 0.5 + 0.14, w * 0.5 - 0.14):
            m.add(box(0.24, sh + 0.04, gw, gable_col, center=(sx, gy, 0.0)))
    return m


def _gantry_mesh(w, d, h):
    """Overhead Route 12 steel toll gantry spanning the border highway."""
    from engine3d import Mesh, box, tex
    m = Mesh()
    steel = tex("steel", like=(62, 68, 76), tint=True)
    conc = tex("concrete", like=(112, 108, 102), tint=True)
    sign_bg = (32, 58, 46)
    # Four outer concrete piers + steel truss towers at +/-X, +/-Z corners
    for sx in (-w * 0.48, w * 0.48):
        for sz in (-d * 0.48, d * 0.48):
            m.add(box(0.54, 1.35, 0.54, conc, center=(sx, 0.675, sz)))
            m.add(box(0.30, h - 1.2, 0.30, steel, center=(sx, 1.2 + (h - 1.2) * 0.5, sz)))
    # Overhead longitudinal steel trusses + cross-girders above the canopy
    for sx in (-w * 0.48, w * 0.48):
        m.add(box(0.34, 0.52, d + 0.4, steel, center=(sx, h - 0.35, 0.0)))
        # Highway signboard facing east and west traffic
        m.add(box(0.18, 1.12, d * 0.72, sign_bg, center=(sx, h - 0.25, 0.0)))
        m.add(box(0.22, 0.14, d * 0.60, (226, 224, 214), center=(sx, h - 0.10, 0.0)))
        m.add(box(0.22, 0.10, d * 0.40, (226, 224, 214), center=(sx, h - 0.36, 0.0)))
        # Amber lane beacons above each highway lane
        for lz in (-d * 0.22, d * 0.22):
            m.add(box(0.26, 0.22, 0.36, (255, 188, 78),
                      center=(sx, h - 0.96, lz), emissive=True))
    for sz in (-d * 0.48, 0.0, d * 0.48):
        m.add(box(w + 0.2, 0.28, 0.28, steel, center=(0.0, h - 0.35, sz)))
    return m


def _pine_mesh(h):
    """Grounded 4-tier Carpathian spruce tree (solid trunk footprint only)."""
    from engine3d import Mesh, box, tex
    m = Mesh()
    bark = tex("m7_bark", like=(70, 52, 38), tint=True)
    m.add(box(0.46, h * 0.42, 0.46, bark, center=(0.0, h * 0.21, 0.0)))
    tiers = (
        (2.45, 1.35, h * 0.44, (44, 62, 42)),
        (1.95, 1.30, h * 0.62, (50, 70, 46)),
        (1.38, 1.20, h * 0.78, (56, 76, 50)),
        (0.76, 1.05, h * 0.92, (62, 84, 54)),
    )
    for tw, th_t, ty, col in tiers:
        m.add(box(tw, th_t, tw, tex("m7_leaf", like=col, tint=True), center=(0.0, ty, 0.0)))
    return m


def _fire_barrel_mesh():
    """Rusted 55-gallon steel burn barrel with glowing ember bed."""
    from engine3d import Mesh, box, tex
    m = Mesh()
    rust = tex("rust", like=(88, 52, 38), tint=True)
    rim = (42, 40, 38)
    m.add(box(0.62, 0.92, 0.62, rust, center=(0.0, 0.46, 0.0)))
    for ry in (0.06, 0.46, 0.88):
        m.add(box(0.66, 0.06, 0.66, rim, center=(0.0, ry, 0.0)))
    m.add(box(0.50, 0.08, 0.50, (255, 118, 34), center=(0.0, 0.91, 0.0), emissive=True))
    return m


def _press_machine_mesh(w, h, d):
    """Soviet rotary newspaper press with steel ink rollers & paper rolls."""
    from engine3d import Mesh, box, tex
    m = Mesh()
    iron = tex("steel", like=(52, 62, 68), tint=True)
    frame = (34, 40, 46)
    roller = (128, 134, 142)
    paper = (212, 206, 192)
    # Heavy cast-iron plinth & twin side stanchions
    m.add(box(w * 0.94, 0.34, d * 0.94, frame, center=(0.0, 0.17, 0.0)))
    for sx in (-w * 0.38, w * 0.38):
        m.add(box(0.26, h - 0.34, d * 0.88, iron,
                  center=(sx, 0.34 + (h - 0.34) * 0.5, 0.0)))
    # Upper & lower rotary steel print cylinders
    for ry, rz in ((1.05, -d * 0.22), (1.62, 0.0), (1.05, d * 0.22)):
        m.add(box(w * 0.72, 0.40, 0.42, roller, center=(0.0, ry, rz)))
    # Mounted newsprint paper roll + amber status lamp
    m.add(box(w * 0.64, 0.56, 0.56, paper, center=(0.0, 0.64, -d * 0.30)))
    m.add(box(0.18, 0.14, 0.18, (255, 168, 66),
              center=(w * 0.42, h - 0.12, d * 0.34), emissive=True))
    return m


def _column_mesh(h):
    """Neoclassical fluted marble column with square plinth & gilded capital."""
    from engine3d import Mesh, box, tex
    m = Mesh()
    marble = tex("stucco", like=(164, 158, 148), tint=True)
    trim = (132, 126, 116)
    gold = (186, 154, 78)
    m.add(box(0.84, 0.36, 0.84, trim, center=(0.0, 0.18, 0.0)))
    m.add(box(0.68, 0.14, 0.68, marble, center=(0.0, 0.43, 0.0)))
    m.add(box(0.58, h - 0.94, 0.58, marble, center=(0.0, 0.50 + (h - 0.94) * 0.5, 0.0)))
    m.add(box(0.76, 0.14, 0.76, gold, center=(0.0, h - 0.37, 0.0)))
    m.add(box(0.88, 0.28, 0.88, trim, center=(0.0, h - 0.14, 0.0)))
    return m


def _portrait_mesh(w, h):
    """Framed state portrait mounted on Marble Hall interior walls."""
    from engine3d import Mesh, box
    m = Mesh()
    m.add(box(w, h, 0.10, (54, 34, 22), center=(0.0, 2.05, 0.0)))
    m.add(box(w - 0.14, h - 0.14, 0.12, (176, 142, 68), center=(0.0, 2.05, 0.0)))
    m.add(box(w - 0.28, h - 0.28, 0.13, (46, 52, 60), center=(0.0, 2.05, 0.0)))
    # Stylized silhouette bust inside the canvas
    m.add(box(w * 0.36, h * 0.34, 0.14, (28, 30, 36), center=(0.0, 1.82, 0.0)))
    m.add(box(w * 0.20, h * 0.18, 0.14, (158, 132, 114), center=(0.0, 2.24, 0.0)))
    return m


def _watchtower_mesh(w, h, d):
    """Perimeter concrete/steel border watchtower silhouette landmark."""
    from engine3d import Mesh, box, tex
    m = Mesh()
    conc = tex("concrete", like=(84, 90, 98), tint=True)
    cabin = tex("metal_rib", like=(62, 68, 76), tint=True)
    for sx in (-w * 0.38, w * 0.38):
        for sz in (-d * 0.38, d * 0.38):
            m.add(box(0.34, h - 2.2, 0.34, conc, center=(sx, (h - 2.2) * 0.5, sz)))
    m.add(box(w, 0.28, d, conc, center=(0.0, h - 2.2, 0.0)))
    m.add(box(w * 0.92, 1.0, d * 0.92, cabin, center=(0.0, h - 1.56, 0.0)))
    m.add(box(w * 0.86, 0.72, d * 0.86, (198, 166, 98), center=(0.0, h - 0.72, 0.0), emissive=True))
    m.add(box(w * 1.12, 0.24, d * 1.12, (48, 52, 58), center=(0.0, h - 0.22, 0.0)))
    return m


def _wall_overlaps_boxcar(wr, boxcar_props):
    """Skip raw concrete walls that are replaced by 3D freight boxcars."""
    if not boxcar_props:
        return False
    cx_t = wr.centerx / float(TILE_SIZE)
    cy_t = wr.centery / float(TILE_SIZE)
    for pr in boxcar_props:
        if (abs(cx_t - pr["tx"]) < pr["tw"] * 0.5
                and abs(cy_t - pr["ty"]) < pr["th"] * 0.5):
            return True
    return False


def _floor_material_for(map_name, ci, ri, th):
    """Per-tile floor texture & albedo giving each arena rich spatial zones."""
    from engine3d import tex
    fname, fcol = th["floor"]
    if map_name == "yard":
        if 16 <= ci <= 23 and 7 <= ri <= 14:
            return tex("m7_plank", like=_tile_col((92, 74, 58), ci, ri), tint=True)
        if ri in (3, 4, 18, 19):
            return tex("ballast", like=_tile_col((82, 80, 78), ci, ri), tint=True)
        if ci <= 3 or ci >= 32 or ri <= 2 or ri >= 21:
            return tex("snow", like=_tile_col((174, 184, 198), ci, ri), tint=True)
        return tex("snow_trod", like=_tile_col(fcol, ci, ri), tint=True)
    if map_name == "crossfire":
        if ri >= 15:
            return tex("m7_grass", like=_tile_col((72, 78, 54), ci, ri), tint=True)
        if ri <= 4:
            if 11 <= ci <= 24:
                return tex("concrete", like=_tile_col((86, 84, 82), ci, ri), tint=True)
            return tex("m7_gravel", like=_tile_col((84, 78, 70), ci, ri), tint=True)
        if 14 <= ci <= 21 and 6 <= ri <= 12:
            return tex("concrete", like=_tile_col((82, 82, 84), ci, ri), tint=True)
        return tex("pavement", like=_tile_col(fcol, ci, ri), tint=True)
    if map_name == "foundry":
        if 5 <= ci <= 19 and 3 <= ri <= 14:
            return tex("concrete", like=_tile_col((66, 68, 70), ci, ri), tint=True)
        if 24 <= ci <= 31 and 17 <= ri <= 21:
            return tex("m7_plank", like=_tile_col((86, 66, 48), ci, ri), tint=True)
        return tex("pavement", like=_tile_col(fcol, ci, ri), tint=True)
    if map_name == "fallow":
        if (3 <= ci <= 13 and 3 <= ri <= 10) or (20 <= ci <= 31 and 14 <= ri <= 21):
            return tex("m7_plank", like=_tile_col((104, 78, 54), ci, ri), tint=True)
        if ((ci >= 21 and ri <= 11) or (ci <= 14 and ri >= 15)
                or ci <= 2 or ci >= 32 or ri <= 2 or ri >= 23):
            return tex("m7_grass", like=_tile_col((78, 88, 56), ci, ri), tint=True)
        if 14 <= ci <= 18 and 11 <= ri <= 16:
            return tex("m7_gravel", like=_tile_col((112, 102, 86), ci, ri), tint=True)
        return tex("m7_dirt", like=_tile_col(fcol, ci, ri), tint=True)
    if map_name == "marble":
        # Checkerboard marble tiles + crimson central nave runner + hardwood Study
        if 13 <= ci <= 16 and 4 <= ri <= 19:
            return tex("stucco", like=_tile_col((124, 34, 36), ci, ri), tint=True)
        if 3 <= ci <= 9 and 5 <= ri <= 18:
            return tex("m7_plank", like=_tile_col((98, 66, 42), ci, ri), tint=True)
        if (ci + ri) % 2 == 0:
            return tex("concrete", like=_tile_col((168, 162, 152), ci, ri), tint=True)
        return tex("concrete", like=_tile_col((120, 122, 126), ci, ri), tint=True)
    if map_name == "north_customs":
        if 7 <= ci <= 17 and 8 <= ri <= 16:
            return tex("concrete", like=_tile_col((92, 96, 102), ci, ri), tint=True)
        if 39 <= ci <= 54 and 7 <= ri <= 23:
            return tex("ballast", like=_tile_col((84, 80, 76), ci, ri), tint=True)
        if 26 <= ci <= 29 and 14 <= ri <= 19:
            return tex("m7_plank", like=_tile_col((92, 74, 56), ci, ri), tint=True)
        return tex("snow_trod", like=_tile_col(fcol, ci, ri), tint=True)
    if map_name == "press_house":
        if 3 <= ci <= 17 and 7 <= ri <= 21:
            return tex("concrete", like=_tile_col((72, 74, 78), ci, ri), tint=True)
        if 19 <= ci <= 36 and 6 <= ri <= 30:
            if 27 <= ci <= 28:
                return tex("stucco", like=_tile_col((118, 36, 38), ci, ri), tint=True)
            if (ci + ri) % 2 == 0:
                return tex("concrete", like=_tile_col((154, 148, 140), ci, ri), tint=True)
            return tex("concrete", like=_tile_col((116, 118, 122), ci, ri), tint=True)
        return tex("pavement", like=_tile_col(fcol, ci, ri), tint=True)
    return tex(fname, like=_tile_col(fcol, ci, ri), tint=True)


def _wall_spec_for(map_name, wr, th):
    """Allow regional wall materials (e.g. stone farmhouse vs timber barn)."""
    if map_name == "fallow":
        cx_t = wr.centerx / float(TILE_SIZE)
        cy_t = wr.centery / float(TILE_SIZE)
        if cx_t >= 19.0 and cy_t >= 13.0:
            return ("stucco", (142, 134, 120))
    return th["wall"]


def _add_map_ground_details(r, view, s):
    """Map-specific floor details: rail tracks, road stripes, carpet trim."""
    from cutscenes import m6world3d as _w
    from engine3d import box, quad_xz, tex
    mname = view.map_name
    if mname == "yard":
        # Twin east-west railway lines with wooden sleepers and steel rails
        rail_col = (94, 98, 106)
        slp_col = tex("sleeper", like=(68, 52, 40), tint=True)
        x0, x1 = s * 1.1, (view.cols - 1.1) * s
        for track_r in (4.0, 19.0):
            zc = -track_r * s
            for dz in (-0.52, 0.52):
                _w.add(r, box(x1 - x0, 0.06, 0.09, rail_col,
                              center=((x0 + x1) * 0.5, 0.03, zc + dz)))
            x = x0 + 0.35
            while x < x1 - 0.3:
                _w.add(r, box(0.22, 0.035, 1.55, slp_col, center=(x, 0.018, zc)))
                x += 0.78
    elif mname == "crossfire":
        # Dashed amber highway centerline + red/white toll curb markings
        z_mid = -9.5 * s
        for ci in range(2, view.cols - 2, 2):
            xc = (ci + 0.5) * s
            _w.add(r, quad_xz(xc - 0.55, z_mid - 0.08, xc + 0.55, z_mid + 0.08,
                              0.014, (198, 168, 72), layer=1))
        for cx_t in (14.0, 22.0):
            xc = cx_t * s
            _w.add(r, quad_xz(xc - 0.14, -13.5 * s, xc + 0.14, -5.5 * s,
                              0.015, (186, 188, 192), layer=1))
    elif mname == "marble":
        # Gold trim edging the crimson central carpet runner
        for gx in (13.0 * s, 17.0 * s):
            _w.add(r, quad_xz(gx - 0.08, -20.0 * s, gx + 0.08, -4.0 * s,
                              0.015, (184, 152, 76), layer=1))
        # Enclosed coffered palace ceiling with central skylight atrium & chandeliers
        ceil_y = OUTER_WALL_H
        ceil_col = tex("ashlar", like=(118, 112, 102), tint=True)
        beam_col = (84, 78, 70)
        gold = (184, 152, 76)
        w_tot, d_tot = view.cols * s, view.rows * s
        # Four ceiling slabs framing an open skylight atrium over cols 11..19, rows 6..18
        ax0, ax1 = 11.0 * s, 19.0 * s
        az1, az0 = -6.0 * s, -18.0 * s
        _w.add(r, box(ax0, 0.24, d_tot, ceil_col, center=(ax0 * 0.5, ceil_y + 0.12, -d_tot * 0.5)))
        _w.add(r, box(w_tot - ax1, 0.24, d_tot, ceil_col, center=((ax1 + w_tot) * 0.5, ceil_y + 0.12, -d_tot * 0.5)))
        _w.add(r, box(ax1 - ax0, 0.24, 6.0 * s, ceil_col, center=((ax0 + ax1) * 0.5, ceil_y + 0.12, -3.0 * s)))
        _w.add(r, box(ax1 - ax0, 0.24, (view.rows - 18.0) * s, ceil_col,
                      center=((ax0 + ax1) * 0.5, ceil_y + 0.12, -(18.0 + view.rows) * 0.5 * s)))
        # Skylight mullion grid across the atrium opening
        for mx in (13.0 * s, 15.0 * s, 17.0 * s):
            _w.add(r, box(0.14, 0.22, az1 - az0, beam_col, center=(mx, ceil_y + 0.08, (az0 + az1) * 0.5)))
        for mz in (-9.0 * s, -12.0 * s, -15.0 * s):
            _w.add(r, box(ax1 - ax0, 0.22, 0.14, beam_col, center=((ax0 + ax1) * 0.5, ceil_y + 0.08, mz)))
        # Six hanging brass chandeliers in the vestibules & nave
        for ch_x, ch_r in ((15.0, 2.5), (15.0, 7.5), (15.0, 16.5), (15.0, 21.5), (6.5, 11.5), (23.5, 15.0)):
            cx_c, cz_c = ch_x * s, -ch_r * s
            _w.add(r, box(0.08, 0.85, 0.08, gold, center=(cx_c, ceil_y - 0.42, cz_c)))
            _w.add(r, box(1.10, 0.10, 1.10, gold, center=(cx_c, ceil_y - 0.86, cz_c)))
            for dx, dz in ((-0.45, 0.0), (0.45, 0.0), (0.0, -0.45), (0.0, 0.45)):
                _w.add(r, box(0.16, 0.22, 0.16, (255, 228, 172),
                              center=(cx_c + dx, ceil_y - 0.96, cz_c + dz), emissive=True))
    elif mname == "north_customs":
        # N-S east rail line beside Site B staggered freight boxcars
        rail_col = (96, 100, 108)
        slp_col = tex("sleeper", like=(68, 52, 40), tint=True)
        xc = 51.0 * s
        z0, z1 = -24.5 * s, -6.5 * s
        for dx in (-0.52, 0.52):
            _w.add(r, box(0.09, 0.06, z1 - z0, rail_col,
                          center=(xc + dx, 0.03, (z0 + z1) * 0.5)))
        z = z0 + 0.35
        while z < z1 - 0.3:
            _w.add(r, box(1.55, 0.035, 0.22, slp_col, center=(xc, 0.018, z)))
            z += 0.78

    # Painted Bomb Site A / B hazard perimeter & bold letter stencil on floor
    for sname, srect in DM.site_bounds(view.map_rows).items():
        x0 = srect.left * K
        x1 = srect.right * K
        z0 = -srect.bottom * K
        z1 = -srect.top * K
        col = (232, 148, 54) if sname == "A" else (96, 188, 212)
        bw = 0.16
        _w.add(r, quad_xz(x0, z0, x1, z0 + bw, 0.018, col, layer=1, emissive=True))
        _w.add(r, quad_xz(x0, z1 - bw, x1, z1, 0.018, col, layer=1, emissive=True))
        _w.add(r, quad_xz(x0, z0, x0 + bw, z1, 0.018, col, layer=1, emissive=True))
        _w.add(r, quad_xz(x1 - bw, z0, x1, z1, 0.018, col, layer=1, emissive=True))
        cx, cz = (x0 + x1) * 0.5, (z0 + z1) * 0.5
        # Bold blocky stencil 'A' or 'B' painted flat on site floor
        if sname == "A":
            bars = (
                (cx - 0.65, cz - 0.90, cx - 0.38, cz + 0.90),
                (cx + 0.38, cz - 0.90, cx + 0.65, cz + 0.90),
                (cx - 0.65, cz + 0.62, cx + 0.65, cz + 0.90),
                (cx - 0.65, cz - 0.14, cx + 0.65, cz + 0.14),
            )
        else:
            bars = (
                (cx - 0.65, cz - 0.90, cx - 0.38, cz + 0.90),
                (cx + 0.38, cz - 0.90, cx + 0.65, cz + 0.90),
                (cx - 0.65, cz + 0.62, cx + 0.65, cz + 0.90),
                (cx - 0.65, cz - 0.14, cx + 0.65, cz + 0.14),
                (cx - 0.65, cz - 0.90, cx + 0.65, cz - 0.62),
            )
        for bx0, bz0, bx1, bz1 in bars:
            _w.add(r, quad_xz(bx0, bz0, bx1, bz1, 0.020, col, layer=1, emissive=True))


def _add_cover_block(r, map_name, cx, cz, s, th, ci, ri):
    """Themed waist-high cover ('+') matching each arena's architecture."""
    from cutscenes import m6world3d as _w
    from engine3d import box, tex
    cover_tex = tex(th["cover"][0], like=th["cover"][1], tint=True)
    trim = _scale_col(th["cover"][1], 0.68)
    if map_name == "crossfire":
        # Sloped highway jersey barrier with yellow/black hazard top cap
        _w.add(r, box(s * 0.96, 0.34, s * 0.92, trim, center=(cx, 0.17, cz)))
        _w.add(r, box(s * 0.92, COVER_H - 0.34, s * 0.66, cover_tex,
                      center=(cx, 0.34 + (COVER_H - 0.34) * 0.5, cz)))
        stripe = (196, 156, 56) if (ci + ri) % 2 == 0 else (188, 52, 46)
        _w.add(r, box(s * 0.94, 0.09, s * 0.68, stripe,
                      center=(cx, COVER_H - 0.04, cz)))
    elif map_name == "fallow":
        # Strapped golden hay bales
        _w.add(r, box(s * 0.96, COVER_H, s * 0.94, cover_tex,
                      center=(cx, COVER_H * 0.5, cz)))
        for off in (-0.34, 0.34):
            _w.add(r, box(0.06, COVER_H + 0.02, s * 0.96, (92, 68, 38),
                          center=(cx + off, COVER_H * 0.5, cz)))
    elif map_name == "marble":
        # Mahogany & brass balustrade desk
        _w.add(r, box(s * 0.94, COVER_H - 0.08, s * 0.90, cover_tex,
                      center=(cx, (COVER_H - 0.08) * 0.5, cz)))
        _w.add(r, box(s * 1.00, 0.09, s * 0.98, (166, 158, 146),
                      center=(cx, COVER_H - 0.04, cz)))
        _w.add(r, box(s * 0.98, 0.05, s * 0.94, (176, 144, 72),
                      center=(cx, 0.14, cz)))
    else:
        # Border Rail military crates + oil drum / Print Works paper bales
        _w.add(r, box(s * 0.96, COVER_H, s * 0.96, cover_tex,
                      center=(cx, COVER_H * 0.5, cz)))
        _w.add(r, box(s * 1.00, 0.09, s * 1.00, trim,
                      center=(cx, COVER_H - 0.03, cz)))
        _w.add(r, box(s * 1.00, 0.10, s * 1.00, trim,
                      center=(cx, 0.05, cz)))
        if map_name == "yard" and (ci + ri) % 2 == 0:
            # Snow drift cap on outdoor rail crates
            _w.add(r, box(s * 0.86, 0.05, s * 0.86, (186, 194, 206),
                          center=(cx, COVER_H + 0.03, cz)))


def _add_window_tile(r, cx, cz, s, wall_tex, cap_col, trim_col):
    """Windowed embrasure ('='): sill + overhead lintel + side jambs."""
    from cutscenes import m6world3d as _w
    from engine3d import box
    # Lower sill (0..WINDOW_SILL_H)
    _w.add(r, box(s, WINDOW_SILL_H, s, wall_tex,
                  center=(cx, WINDOW_SILL_H * 0.5, cz)))
    _w.add(r, box(s + 0.06, 0.08, s + 0.06, cap_col,
                  center=(cx, WINDOW_SILL_H - 0.03, cz)))
    # Upper lintel (WINDOW_HEAD_H..WALL_H)
    lh = WALL_H - WINDOW_HEAD_H
    _w.add(r, box(s, lh, s, wall_tex,
                  center=(cx, WINDOW_HEAD_H + lh * 0.5, cz)))
    _w.add(r, box(s + 0.08, 0.10, s + 0.08, cap_col,
                  center=(cx, WALL_H + 0.03, cz)))
    # Slim vertical steel frame posts at the outer corners (keeps sightline clear)
    oh = WINDOW_HEAD_H - WINDOW_SILL_H
    for sx in (-s * 0.45, s * 0.45):
        for sz in (-s * 0.45, s * 0.45):
            _w.add(r, box(0.08, oh, 0.08, trim_col,
                          center=(cx + sx, WINDOW_SILL_H + oh * 0.5, cz + sz)))


def _add_skyline(r, view, th, cx, cz):
    """360-degree map-specific perimeter skyline (urban towers or orchard pines)."""
    from cutscenes import m6world3d as _w
    from engine3d import box, tex
    base = th["skyline"]
    lamp = th["lamp"]
    rad_base = max(view.map_w, view.map_h) * K * 0.66 + 15.0
    if view.map_name == "fallow":
        # Carpathian pine & farm hill ring
        bark = tex("m7_bark", like=(68, 52, 38), tint=True)
        leaf = tex("m7_leaf", like=(46, 62, 42), tint=True)
        for i in range(36):
            ang = i * (math.tau / 36.0) + 0.07
            seed = (i * 2654435761) & 0xFFFF
            dist = rad_base + (seed % 20)
            bx = cx + math.sin(ang) * dist
            bz = cz + math.cos(ang) * dist
            h = 7.5 + (seed % 7)
            _w.add(r, box(0.65, h * 0.45, 0.65, bark, center=(bx, h * 0.22, bz)))
            for tier in range(3):
                tw = (4.6 - tier * 1.15)
                ty = h * (0.42 + tier * 0.22)
                _w.add(r, box(tw, 2.2, tw, _scale_col((54, 70, 48), 0.85 + 0.1 * tier),
                              center=(bx, ty, bz)))
        return

    for i in range(28):
        ang = i * (math.tau / 28.0) + 0.11
        h_seed = (i * 2654435761) & 0xFFFF
        dist = rad_base + (h_seed % 26)
        bw = 9.0 + (h_seed % 11)
        bd = 8.0 + ((h_seed >> 4) % 9)
        bh = 11.0 + ((h_seed >> 8) % 22)
        bx = cx + math.sin(ang) * dist
        bz = cz + math.cos(ang) * dist
        k = 0.85 + 0.30 * ((h_seed % 7) / 6.0)
        col = _scale_col(base, k)
        _w.add(r, box(bw, bh, bd, col, center=(bx, bh * 0.5, bz)))
        if i % 3 == 0:
            ix, iz = -math.sin(ang), -math.cos(ang)
            for row in range(2):
                wy = bh * (0.45 + 0.24 * row)
                _w.add(r, box(1.2, 0.7, 1.2, _mix(lamp, (220, 190, 130), 0.35),
                              center=(bx + ix * (min(bw, bd) * 0.5 + 0.04),
                                      wy,
                                      bz + iz * (min(bw, bd) * 0.5 + 0.04)),
                              emissive=True))
        if i % 7 == 2:
            sh = bh + 12.0
            _w.add(r, box(1.6, sh, 1.6, _scale_col(base, 0.78),
                          center=(bx + 3.0, sh * 0.5, bz - 2.0)))
            _w.add(r, box(0.36, 0.36, 0.36, (236, 54, 42),
                          center=(bx + 3.0, sh + 0.22, bz - 2.0),
                          emissive=True))


def build_arena_set(r, view):
    """Bake static 3D geometry for ``view.map_name`` onto renderer ``r``."""
    from cutscenes import m6world3d as _w
    from engine3d import box, quad_xz, rot_y, tex
    th = view.theme
    T = TILE_SIZE
    s = T * K
    cxm, _, czm = to3(view.map_w * 0.5, view.map_h * 0.5)

    # Outer skirt beyond perimeter walls
    _w.add(r, quad_xz(cxm - 140.0, czm - 140.0, cxm + 140.0, czm + 140.0,
                      -0.05, _scale_col(th["floor"][1], 0.45), layer=0))
    # Per-tile arena floor with map-specific zones
    for ri, row in enumerate(view.map_rows):
        for ci in range(len(row)):
            x0, z1 = ci * s, -ri * s
            _w.add(r, quad_xz(x0, z1 - s, x0 + s, z1, 0.0,
                              _floor_material_for(view.map_name, ci, ri, th),
                              layer=0))
    _add_map_ground_details(r, view, s)

    props = AR.props_for(view.map_name, view.map_rows)
    boxcars = [p for p in props if p.get("kind") == "boxcar"]

    wname, wcol = th["wall"]
    wall = tex(wname, like=wcol, tint=True)
    outer_wall = tex(wname, like=_scale_col(wcol, 0.84), tint=True)
    cap = th["cap"]
    lip = _mix(cap, (255, 255, 255), 0.14)
    pilaster_col = _scale_col(cap, 0.72)
    canopy_tex = tex(th["canopy"][0], like=th["canopy"][1], tint=True)
    canopy_trim = _scale_col(th["canopy"][1], 0.68)

    for wr in view.walls:
        if _wall_overlaps_boxcar(wr, boxcars):
            continue
        is_outer = (wr.left <= 0 or wr.top <= 0
                    or wr.right >= view.map_w or wr.bottom >= view.map_h)
        wh = OUTER_WALL_H if is_outer else WALL_H
        cx, _, cz = to3(wr.centerx, wr.centery)
        w, d = wr.w * K, wr.h * K
        rw_name, rw_col = _wall_spec_for(view.map_name, wr, th)
        rw_tex = (outer_wall if (is_outer and rw_name == wname)
                  else tex(rw_name, like=_scale_col(rw_col, 0.84 if is_outer else 1.0), tint=True))
        _w.add(r, box(w, wh, d, rw_tex,
                      center=(cx, wh * 0.5, cz), cols={"top": cap}, seg=3.2))
        for y0, y1, k in WALL_SHADE:
            _w.add(r, box(w + 0.02, y1 - y0, d + 0.02,
                          tex(rw_name, like=_scale_col(rw_col, k), tint=True),
                          center=(cx, (y0 + y1) * 0.5, cz),
                          skip=("top", "bottom"), seg=3.2))
        band, k = WALL_LIT
        _w.add(r, box(w + 0.015, band, d + 0.015,
                      tex(rw_name, like=_scale_col(rw_col, k), tint=True),
                      center=(cx, wh - band * 0.5 - 0.04, cz),
                      skip=("top", "bottom"), seg=3.2))
        _w.add(r, box(w + 0.10, 0.12, d + 0.10, lip,
                      center=(cx, wh + 0.04, cz), cols={"top": cap}, seg=3.2))
        long_x = w >= d
        span = w if long_x else d
        if span >= 4.8:
            n_pil = max(2, int(span / 4.8))
            for i in range(1, n_pil):
                u = -0.5 + i / float(n_pil)
                px = cx + (u * w if long_x else 0.0)
                pz = cz + (0.0 if long_x else u * d)
                _w.add(r, box(0.28 if long_x else w + 0.16, wh + 0.18,
                              d + 0.16 if long_x else 0.28, pilaster_col,
                              center=(px, (wh + 0.18) * 0.5, pz)))

    # Waist cover ('+'), windowed embrasures ('='), and overhead canopies ('^')
    for ri, row in enumerate(view.map_rows):
        for ci, ch in enumerate(row):
            cx, _, cz = to3(ci * T + T * 0.5, ri * T + T * 0.5)
            if ch in AR.PASSABLE_TILES:
                _add_cover_block(r, view.map_name, cx, cz, s, th, ci, ri)
            elif ch in AR.WINDOW_TILES:
                _add_window_tile(r, cx, cz, s, wall, cap, pilaster_col)
            elif ch in AR.CANOPY_TILES:
                _w.add(r, box(s + 0.02, 0.24, s + 0.02, canopy_tex,
                              center=(cx, CANOPY_Y + 0.12, cz)))
                if (ci + ri) % 2 == 0:
                    _w.add(r, box(s * 0.88, 0.08, 0.12, canopy_trim,
                                  center=(cx, CANOPY_Y - 0.02, cz)))
                # Subtle recessed skylight / industrial soffit light strips under canopies
                if view.map_name in ("crossfire", "foundry", "marble") and (ci + ri) % 3 == 0:
                    _w.add(r, box(0.55, 0.04, 0.18, th["lamp"],
                                  center=(cx, CANOPY_Y - 0.02, cz), emissive=True))

    # Anchored 3D setpieces (boxcars, vehicles, well roof, workstations)
    for pr in props:
        kind = pr.get("kind")
        cx, cz = pr["tx"] * s, -pr["ty"] * s
        w_m, h_m, d_m = pr["tw"] * s, float(pr["h"]), pr["th"] * s
        yaw = float(pr.get("yaw", 0.0))
        if kind == "boxcar":
            rot_side = (45.0 <= (yaw % 180.0) <= 135.0)
            bw = d_m if rot_side else w_m
            bd = w_m if rot_side else d_m
            mesh = _boxcar_mesh(bw, h_m, bd, pr.get("color", (92, 54, 48)))
            _w.add(r, _xform(mesh, yaw, (cx, 0.0, cz)))
        elif kind == "well_roof":
            _w.add(r, _xform(_well_roof_mesh(), yaw, (cx, 0.0, cz)))
        elif kind == "workstation":
            _w.add(r, _xform(_workstation_mesh(), yaw, (cx, 0.0, cz)))
        elif kind == "pitched_roof":
            mesh = _pitched_roof_mesh(
                w_m, d_m, float(pr.get("base_y", WALL_H)),
                float(pr.get("ridge_h", 1.4)), pr.get("style", "metal"),
            )
            _w.add(r, _xform(mesh, yaw, (cx, 0.0, cz)))
        elif kind == "gantry":
            _w.add(r, _xform(_gantry_mesh(w_m, d_m, h_m), yaw, (cx, 0.0, cz)))
        elif kind == "pine":
            _w.add(r, _xform(_pine_mesh(h_m), yaw, (cx, 0.0, cz)))
        elif kind == "fire_barrel":
            _w.add(r, _xform(_fire_barrel_mesh(), yaw, (cx, 0.0, cz)))
        elif kind == "press_machine":
            _w.add(r, _xform(_press_machine_mesh(w_m, h_m, d_m), yaw, (cx, 0.0, cz)))
        elif kind == "column":
            _w.add(r, _xform(_column_mesh(h_m), yaw, (cx, 0.0, cz)))
        elif kind == "portrait":
            _w.add(r, _xform(_portrait_mesh(max(w_m, d_m), h_m), yaw, (cx, 0.0, cz)))
        elif kind == "watchtower":
            _w.add(r, _xform(_watchtower_mesh(w_m, h_m, d_m), yaw, (cx, 0.0, cz)))
        elif kind == "mesh":
            # Swap local W/D when rotated ~90/270 deg so mesh aligns with footprint
            rot_side = (45.0 <= (yaw % 180.0) <= 135.0)
            mw = d_m if rot_side else w_m
            md = w_m if rot_side else d_m
            raw_m = _load_baked_mesh(pr["ref"], mw, h_m, md)
            _w.add(r, _xform(raw_m, yaw, (cx, 0.0, cz)))

    # Wall sconces
    for lx, ly, px, py in view._lamps:
        mx, _, mz = to3(lx, ly)
        ox, _, oz = to3(px, py)
        n = math.hypot(ox - mx, oz - mz) or 1.0
        ux, uz = (ox - mx) / n, (oz - mz) / n
        along_x = abs(uz) > abs(ux)
        _w.add(r, box(0.32 if along_x else 0.14, 0.11,
                      0.14 if along_x else 0.32, (36, 38, 44),
                      center=(mx + ux * 0.07, LAMP_Y + 0.06, mz + uz * 0.07)))
        _w.add(r, box(0.22 if along_x else 0.08, 0.06,
                      0.08 if along_x else 0.22, th["lamp"],
                      center=(mx + ux * 0.10, LAMP_Y - 0.02, mz + uz * 0.10),
                      emissive=True))

    # Corner floodlight masts (omitted inside indoor Marble Hall)
    if view.map_name != "marble":
        for mx, _, mz in view._masts:
            _w.add(r, box(0.22, 8.2, 0.22, (32, 36, 42), center=(mx, 4.1, mz)))
            _w.add(r, box(0.86, 0.26, 0.44, (44, 48, 56), center=(mx, 8.25, mz)))
            _w.add(r, box(0.68, 0.18, 0.28, th["lamp"],
                          center=(mx, 8.08, mz), emissive=True))

    _add_skyline(r, view, th, cxm, czm)


def _xform(mesh, yaw_deg, pos):
    from engine3d import Mesh, rot_y
    out = Mesh()
    out.add(mesh, m=rot_y(yaw_deg), t=pos)
    return out


def pickup_base_mesh(kind, value):
    """Grounded 3D prop mesh for health/armour/weapon map pads."""
    key = (kind, value)
    if key in _PICKUP_MESH_CACHE:
        return _PICKUP_MESH_CACHE[key]
    from engine3d import Mesh, box
    m = Mesh()
    if kind == "health":
        # Grounded medical tray + real baked medkit asset
        m.add(box(0.56, 0.05, 0.56, (34, 40, 38), center=(0.0, 0.025, 0.0)))
        m.add(box(0.48, 0.015, 0.48, (90, 230, 130),
                  center=(0.0, 0.055, 0.0), emissive=True))
        kit = _load_baked_mesh("medkit", 0.44, 0.34, 0.24)
        m.add(kit, t=(0.0, 0.06, 0.0))
    elif kind == "armour":
        # Tactical ballistic plate carrier crate
        m.add(box(0.56, 0.06, 0.56, (30, 36, 46), center=(0.0, 0.03, 0.0)))
        m.add(box(0.46, 0.28, 0.38, (46, 66, 98), center=(0.0, 0.20, 0.0)))
        m.add(box(0.36, 0.06, 0.40, (74, 118, 178), center=(0.0, 0.24, 0.0)))
        m.add(box(0.42, 0.02, 0.34, (110, 170, 255),
                  center=(0.0, 0.35, 0.0), emissive=True))
    else:
        # Open military ammo_crate weapon rack with colour-coded status strip
        col = WEAPON_PICKUP_COL.get(value, (220, 220, 220))
        crate = _load_baked_mesh("ammo_crate", 0.68, 0.36, 0.46)
        m.add(crate, t=(0.0, 0.0, 0.0))
        m.add(box(0.58, 0.025, 0.36, col, center=(0.0, 0.37, 0.0), emissive=True))
    _PICKUP_MESH_CACHE[key] = m
    return m


def draw_weather(r, view, tm, eye):
    """Subtle per-map 3D snowfall (Border Rail) or curfew rain (Print Works)."""
    weather = view.theme.get("weather", "none")
    if weather == "none":
        return
    if bool(getattr(STATE, "reduced_motion", False)):
        return
    from game.render3d_bridge import quality_3d
    if quality_3d() <= 0:
        return
    if weather == "snow":
        from cutscenes import m6world3d as _w
        _w.snow3d(r, tm, seed=91, n=72, spread=18.0, height=11.0,
                  speed=1.25, col=(214, 224, 238))
    elif weather == "rain":
        # Lightweight world-space rain streaks around the camera
        segs = []
        t_s = tm * 0.001
        cx, cz = eye[0], eye[2]
        for i in range(44):
            h1 = ((i * 73856093) ^ 19349663) & 0xFFFF
            h2 = ((i * 83492791) ^ 297121507) & 0xFFFF
            rx = cx + ((h1 % 1000) / 1000.0 - 0.5) * 20.0
            rz = cz + ((h2 % 1000) / 1000.0 - 0.5) * 20.0
            ry = 9.0 - ((t_s * 12.0 + (i * 0.47)) % 9.0)
            segs.append(((rx, ry + 0.52, rz), (rx + 0.05, ry, rz + 0.03),
                         (138, 152, 174), 1))
        if hasattr(r, "add_lines3d"):
            r.add_lines3d([(a, b, c, w) for a, b, c, w in segs], layer=4)
        else:
            for a, b, c, w in segs:
                r.add_line3d(a, b, c, width=w, layer=4)


class _PreviewRig(object):
    """Lightweight geometry holder matching the attributes ``build_arena_set`` reads."""

    def __init__(self, map_name):
        key = (map_name or "yard").lower()
        if key not in AR.ARENAS:
            key = "yard"
        self.map_name = key
        self.map_rows = AR.ARENAS[key]
        self.cols, self.rows = AR.map_size(self.map_rows)
        self.map_w = self.cols * TILE_SIZE
        self.map_h = self.rows * TILE_SIZE
        self.theme = THEMES.get(key, THEMES["yard"])
        self.walls = AR.build_walls(self.map_rows)
        s = TILE_SIZE * K
        self._lamps = _preview_lamps(self.map_rows, self.cols, self.rows)
        self._masts = _preview_masts(self.map_w, self.map_h)
        self._fire_barrels = tuple(
            (pr["tx"] * s, -pr["ty"] * s)
            for pr in AR.props_for(self.map_name, self.map_rows)
            if pr.get("kind") == "fire_barrel"
        )


def _preview_lamps(map_rows, cols, rows):
    """Evenly spaced wall sconces mirroring ArenaView3D's perimeter spacing."""
    out = []
    step = 7
    T = TILE_SIZE
    for ci in range(3, cols - 3, step):
        if map_rows[1][ci] != "#":
            out.append((ci * T + T * 0.5, T, ci * T + T * 0.5, T * 2))
        if map_rows[rows - 2][ci] != "#":
            out.append((ci * T + T * 0.5, (rows - 1) * T,
                        ci * T + T * 0.5, (rows - 2) * T))
    for ri in range(3, rows - 3, step):
        if map_rows[ri][1] != "#":
            out.append((T, ri * T + T * 0.5, T * 2, ri * T + T * 0.5))
        if map_rows[ri][cols - 2] != "#":
            out.append(((cols - 1) * T, ri * T + T * 0.5,
                        (cols - 2) * T, ri * T + T * 0.5))
    return out


def _preview_masts(map_w, map_h):
    pad = TILE_SIZE * 1.5
    pts = (
        (pad, pad),
        (map_w - pad, pad),
        (pad, map_h - pad),
        (map_w - pad, map_h - pad),
    )
    return [to3(px, py) for px, py in pts]


def make_preview_rig(map_name):
    """Build a standalone geometry/theme descriptor for 3D menu flythroughs."""
    return _PreviewRig(map_name)


def _m6w():
    from cutscenes import m6world3d as _w
    return _w


def bake_static_preview(r, rig, cache_key):
    """Bake ``rig``'s static 3D set onto ``r`` via the shared static batch."""
    _w = _m6w()
    if _w.static_scene(r, cache_key):
        ok = False
        try:
            build_arena_set(r, rig)
            ok = True
        finally:
            _w.static_end(r, ok)


def paint_preview_sky(r, buf, th, t_ms):
    """Paint per-map atmospheric night/dusk sky on ``r`` and ``buf``."""
    _m6w().night(
        r, buf, t_ms,
        top=th["sky_top"],
        bot=th["sky_bot"],
        stars=th.get("stars", 60),
        moon=th.get("moon", False),
        sodium=th["sky_sodium"],
        seed=41,
        gpu=hasattr(r, "flush_to"),
    )


def preview_lights_and_pools(rig, eye, t_ms):
    """Local sodium lamps, chandeliers & flickering barrel fires for previews."""
    th = rig.theme
    lcol = th["lamp"]
    lights = []
    pools = []
    sec = t_ms * 0.001
    if rig.map_name == "marble":
        s = TILE_SIZE * K
        for ch_x, ch_r in ((15.0, 2.5), (15.0, 7.5), (15.0, 16.5),
                           (15.0, 21.5), (6.5, 11.5), (23.5, 15.0)):
            cx, cz = ch_x * s, -ch_r * s
            lights.append({"pos": (cx, OUTER_WALL_H - 1.0, cz), "color": lcol,
                           "intensity": 1.15, "range": 14.0})
            pools.append({"pos": (cx, 0.04, cz), "range": 6.5, "color": lcol,
                          "intensity": 0.42, "hot": (255, 240, 206)})
    else:
        for mx, _, mz in rig._masts:
            lights.append({"pos": (mx, 7.6, mz), "color": lcol,
                           "intensity": 1.25, "range": 26.0})
            pools.append({"pos": (mx, 0.04, mz), "range": 10.0, "color": lcol,
                          "intensity": 0.34, "hot": (255, 224, 162)})
    if rig.map_name == "crossfire":
        # Warm overhead highway toll gantry & roadside lamps for crisp silhouettes
        for gx, gz in ((28.8, -15.2), (38.5, -15.6), (20.5, -15.2)):
            lights.append({"pos": (gx, 4.9, gz), "color": (255, 194, 102),
                           "intensity": 1.35, "range": 18.0})
            pools.append({"pos": (gx, 0.04, gz), "range": 9.0,
                          "color": (255, 186, 94), "intensity": 0.44,
                          "hot": (255, 228, 164)})
    for i, (fx, fz) in enumerate(rig._fire_barrels):
        flick = 0.88 + 0.14 * math.sin(sec * 8.5 + i * 2.1)
        lights.append({"pos": (fx, 1.35, fz), "color": (255, 132, 48),
                       "intensity": 1.45 * flick, "range": 12.0})
        pools.append({"pos": (fx, 0.04, fz), "range": 5.5,
                      "color": (255, 128, 46), "intensity": 0.50 * flick,
                      "hot": (255, 194, 112)})
    lights.sort(key=lambda l: (l["pos"][0] - eye[0]) ** 2 + (l["pos"][2] - eye[2]) ** 2)
    return lights[:12], pools[:12]
