"""depot_world.py - 4-zone architectural 3D geometry, collision & nav for Depot 114.

Maps the 10x15 ``mission0.depot.level.json`` grid onto a 42.0 m x 28.0 m
vaulted Soviet underground archive depot (``TILE_M = 2.8``, ``WALL_H = 4.4``):
  1. SW Intake Airlock & Security Post (Zarya PK-86 desk, telephone, medkit)
  2. NW Archive Stacks (steel shelving, caged lamps, blood drag trail)
  3. NE Vault 114 (Manifest 114 crate, cold-storage bulkhead, supply crates)
  4. SE Loading Bay & Cracked Shutter (parked KRAP van, rain storm exit)

Coordinate convention: native engine3d left-handed metres (+X East, +Y Up,
+Z North). ``to3(sim_x, sim_y) = (sim_x * K, 0.0, -sim_y * K)`` so yaw 0°
faces North (+Z) and untouched W/A/S/D matches the grid BFS 1:1.
"""
from __future__ import annotations

from collections import deque
import math
import random
import traceback

from core.config import TILE_SIZE
from engine.collision import BoxWorld
from engine3d import Mesh, box, tex
from engine3d.core import disc_xz, m_apply, quad_xz, rot_y

MAP_COLS = 15
MAP_ROWS = 10
TILE_M = 2.8
K = TILE_M / float(TILE_SIZE)       # 0.04375 m/px
MAP_W_M = MAP_COLS * TILE_M         # 42.0 m
MAP_H_M = MAP_ROWS * TILE_M         # 28.0 m
WALL_H = 4.4
CEIL_Y = 4.55
BODY_R = 0.36
CAM_R = 0.22

# Y-6 (six years pre-Harbor Day) covert outfit for Biribel: weathered dark
# leather/wool trenchcoat over charcoal turtleneck, zero KRAP/Guard markings.
Y6_BIRIBEL_SPEC = {
    "jacket": (78, 52, 40),
    "long_coat": (78, 52, 40),
    "coat_len": 0.44,
    "lapel": (52, 34, 26),
    "shirt": (30, 33, 38),
    "vest": None,
    "pouches": False,
    "accent": None,
    "armband": (78, 52, 40),
    "cuff": (52, 34, 26),
    "pants": (38, 42, 48),
    "boots": (28, 24, 22),
    "glove": (36, 30, 28),
    "belt": (46, 34, 26),
}
_Y6_HUMS = {}


def biribel_y6_hum(weapon="k9"):
    """Cached Y-6 undercover Biribel ``Humanoid`` shared by depot3d & outro3d."""
    h = _Y6_HUMS.get(weapon)
    if h is not None:
        return h
    from cutscenes.cast3d import humanoid3d
    spec = dict(Y6_BIRIBEL_SPEC)
    if weapon == "shotgun":
        spec["rifle"] = "shotgun"
        h = humanoid3d("biribel", **spec)
        from engine3d.rig import shotgun_mesh
        h._rifle = shotgun_mesh(with_pump=False)
        h._weapon = "shotgun"
        h._gl_spec_key = repr(sorted(h.spec.items())) + "|m0_y6_sg_nopump"
    elif weapon == "ak74":
        spec["rifle"] = "ak74"
        h = humanoid3d("biribel", **spec)
    else:
        h = humanoid3d("biribel", **spec)
    _Y6_HUMS[weapon] = h
    return h

# Key world anchors (metres, derived from the 10x15 grid)
CRATE_TILE = (10, 3)
CRATE_POS = ((CRATE_TILE[0] + 0.62) * TILE_M, 0.0, -(CRATE_TILE[1] + 0.50) * TILE_M)
DESK_POS = (5.55 * TILE_M, 0.0, -7.85 * TILE_M)
VAN_POS = (12.45 * TILE_M, 0.0, -5.55 * TILE_M)
SHUTTER_POS = (13.92 * TILE_M, 0.0, -8.50 * TILE_M)

# Interactive supply stations: (id, kind, (x, y, z), label)
SUPPLIES = (
    ("med_sec", "medkit", (5.15 * TILE_M, 0.0, -7.15 * TILE_M), "Field medkit (+45 HP)"),
    ("ammo_sec", "ammo", (6.15 * TILE_M, 0.0, -5.55 * TILE_M), "Guard ammo crate (+30 K-9 / +6 12GA)"),
    ("ammo_vlt", "ammo", (12.45 * TILE_M, 0.0, -1.65 * TILE_M), "Vault supply crate (+30 K-9 / +6 12GA)"),
    ("med_vlt", "medkit", (13.05 * TILE_M, 0.0, -3.15 * TILE_M), "Emergency medkit (+45 HP)"),
)

# Overhead caged lamps: (x, y, z, flicker_phase)
# Matched 1:1 with ``LAMP_PROFILES`` so depot3d drives dead/flicker/sodium/cold behavior.
LAMPS = (
    (1.55 * TILE_M, 3.85, -6.50 * TILE_M, 0.4),   # 0: Intake corridor
    (5.30 * TILE_M, 3.85, -7.25 * TILE_M, 1.9),   # 1: Security Post
    (2.15 * TILE_M, 3.85, -1.65 * TILE_M, 3.3),   # 2: Archive Stacks West (pops dead)
    (6.25 * TILE_M, 3.85, -2.50 * TILE_M, 4.7),   # 3: Archive Archway (dead threshold)
    (10.55 * TILE_M, 3.85, -3.35 * TILE_M, 0.0),  # 4: Vault 114 Hero Lamp (cold)
    (11.15 * TILE_M, 3.85, -7.50 * TILE_M, 2.5),  # 5: Loading Bay
)

LAMP_PROFILES = (
    "dim_sodium",   # 0: Intake corridor
    "flicker",      # 1: Security Post
    "flicker",      # 2: Archive Stacks West (paired with SCARE_ANCHORS["pipe_pop_lamp"])
    "dead",         # 3: Archive Archway
    "cold_vault",   # 4: Vault 114 Hero Lamp
    "dim_sodium",   # 5: Loading Bay
)

# Scripted horror-beat world anchors (metres, verified clear of solid walls)
SCARE_ANCHORS = {
    "rattle_door": (2.90, 1.35, -23.80),      # Barred intake bulkhead behind spawn (1,8)
    "pipe_pop_lamp": LAMPS[2][:3],            # Archive Stacks West lamp (pops dark)
    "stacks_sighting": (13.20, 0.0, -4.20),   # Far end of NW Archive Stacks corridor (4,1)
    "archive_console": (17.55, 0.0, -14.30),  # Cold reel-to-reel tape console (6,5)
    "vault_drag_end": (36.80, 0.0, -4.30),    # Vault 114 NE dead-end drag terminus (13,1)
    "bay_door_shadow": (37.15, 0.0, -21.00),  # Shadow mouth beside van & exit shutter (13,7)
}

# Shadowy corner/shelf alcoves where crouching + flashlight OFF breaks LOS cleanly:
# (id, (x, y, z), radius_m, label)
HIDE_SPOTS = (
    ("hide_intake_pillar", (7.15, 0.0, -18.20), 1.35, "Shadow behind Security pillar"),
    ("hide_sec_alcove", (18.15, 0.0, -15.40), 1.40, "Security NE tape alcove"),
    ("hide_stacks_nook", (18.05, 0.0, -9.85), 1.35, "Archive SE brick pocket"),
    ("hide_vault_recess", (37.10, 0.0, -4.35), 1.40, "Vault 114 NE recess"),
    ("hide_bay_van", (37.65, 0.0, -17.95), 1.40, "Shadow behind parked van"),
)

# Overhead rusted-hook / leaking-pipe blood-drip emitters (x, y, z) for depot3d.py
GORE_DRIP_ANCHORS = (
    (4.95, 3.85, -18.80),    # Intake drain drip under rusted pipe
    (17.55, 3.65, -14.70),   # Above Security tape console splatter
    (19.90, 3.45, -7.05),    # Vault archway hanging chain hook
    (29.74, 3.60, -9.80),    # Above Manifest 114 crate
    (36.75, 3.50, -4.35),    # Above butchered archivist at vault_drag_end
    (35.80, 3.65, -22.60),   # Loading Bay exit hook over rain puddle
)

_ERR_LOGGED = set()
_PROP_CACHE = {}


def _log_once(tag):
    if tag not in _ERR_LOGGED:
        _ERR_LOGGED.add(tag)
        traceback.print_exc()


def to3(px, py, h=0.0):
    return (float(px) * K, float(h), -float(py) * K)


def to_sim(x, z):
    return (float(x) / K, -float(z) / K)


def tile_center(tx, ty):
    return ((tx + 0.5) * TILE_M, 0.0, -(ty + 0.5) * TILE_M)


def world_to_tile(x, z):
    return (
        max(0, min(MAP_COLS - 1, int(math.floor(x / TILE_M)))),
        max(0, min(MAP_ROWS - 1, int(math.floor(-z / TILE_M)))),
    )


def surface_material(x, z):
    """Floor material token for multi-material footstep audio."""
    # Metal drainage grates along the intake spine, vault chute, and cold-pipe trench
    if (
        (3.6 <= x <= 4.8 and -24.6 <= z <= -5.7)
        or (22.8 <= x <= 25.0 and -18.2 <= z <= -9.5)
        or (33.0 <= x <= 34.2 and -11.0 <= z <= -6.0)
    ):
        return "grate"
    # Wet puddles under leaking pipes and east loading-bay shutter seepage
    if (
        (3.1 <= x <= 5.9 and -21.6 <= z <= -17.8)
        or (5.6 <= x <= 8.6 and -6.2 <= z <= -3.5)
        or (18.6 <= x <= 21.8 and -8.1 <= z <= -5.8)
        or (27.5 <= x <= 31.4 and -11.1 <= z <= -8.3)
        or (32.2 <= x <= 39.0 and -25.0 <= z <= -20.6)
    ):
        return "wet"
    if 12.0 <= x <= 18.0 and -23.0 <= z <= -18.0:
        return "tile"
    return "concrete"


def load_prop_mesh(ref, *, target_h=None, yaw=0.0, pos=(0.0, 0.0, 0.0),
                   align_long_x=False, tint_mul=1.0):
    """Load an ``ae.mesh/1`` prop safely (2- or 3-item faces), grounded at y=0."""
    cache_key = (ref, target_h, round(yaw, 1), align_long_x, round(tint_mul, 2))
    base = _PROP_CACHE.get(cache_key)
    if base is None:
        try:
            from game.render3d_bridge import load_mesh_asset
            raw_v, raw_f = load_mesh_asset(ref)
            if not raw_v or not raw_f:
                return None
            xs = [float(v[0]) for v in raw_v]
            ys = [float(v[1]) for v in raw_v]
            zs = [float(v[2]) for v in raw_v]
            cx = 0.5 * (min(xs) + max(xs))
            cz = 0.5 * (min(zs) + max(zs))
            min_y = min(ys)
            dx = max(1e-4, max(xs) - min(xs))
            dy = max(1e-4, max(ys) - min_y)
            dz = max(1e-4, max(zs) - min(zs))
            sc = (float(target_h) / dy) if target_h else 1.0
            extra_yaw = 90.0 if (align_long_x and dz > dx * 1.15) else 0.0
            rm = rot_y(yaw + extra_yaw)
            m = Mesh()
            verts = []
            for v in raw_v:
                lv = ((float(v[0]) - cx) * sc, (float(v[1]) - min_y) * sc, (float(v[2]) - cz) * sc)
                verts.append(m_apply(rm, lv))
            m.verts = verts
            faces = []
            for f in raw_f:
                idx = tuple(int(i) for i in f[0])
                c = f[1]
                col = (
                    max(0, min(255, int(c[0] * tint_mul))),
                    max(0, min(255, int(c[1] * tint_mul))),
                    max(0, min(255, int(c[2] * tint_mul))),
                )
                em = bool(len(f) >= 3 and f[2] == 1)
                faces.append((idx, col, 2, True, em))
            m.faces = faces
            base = _PROP_CACHE[cache_key] = m
        except Exception:
            _log_once(f"prop:{ref}")
            return None
    out = Mesh()
    ox, oy, oz = pos
    out.verts = [(v[0] + ox, v[1] + oy, v[2] + oz) for v in base.verts]
    out.faces = list(base.faces)
    return out


def _proc_barrel(cx, cz, col=(56, 62, 68), h=0.92, r=0.29):
    m = Mesh()
    pts = [(cx + math.cos(i * math.tau / 8.0) * r, cz + math.sin(i * math.tau / 8.0) * r)
           for i in range(8)]
    for i in range(8):
        x0, z0 = pts[i]
        x1, z1 = pts[(i + 1) % 8]
        m.face([(x0, 0.0, z0), (x1, 0.0, z1), (x1, h, z1), (x0, h, z0)], col, double=True)
    m.face([(x, h, z) for x, z in reversed(pts)],
           (int(col[0] * 0.78), int(col[1] * 0.78), int(col[2] * 0.78)))
    rim = (min(255, int(col[0] * 1.25)), min(255, int(col[1] * 1.25)), min(255, int(col[2] * 1.25)))
    for by in (0.28, 0.64):
        for i in range(8):
            a0, a1 = i * math.tau / 8.0, (i + 1) * math.tau / 8.0
            x0, z0 = cx + math.cos(a0) * (r + 0.014), cz + math.sin(a0) * (r + 0.014)
            x1, z1 = cx + math.cos(a1) * (r + 0.014), cz + math.sin(a1) * (r + 0.014)
            m.face([(x0, by, z0), (x1, by, z1), (x1, by + 0.05, z1), (x0, by + 0.05, z0)],
                   rim, double=True)
    return m


def _proc_shelf(cx, cz, w=2.3, h=2.55, d=0.68, yaw=0.0):
    m = Mesh()
    steel = tex("steel", like=(34, 38, 42))
    wood = tex("crate", like=(62, 50, 36))
    for sx in (-w * 0.47, w * 0.47):
        for sz in (-d * 0.44, d * 0.44):
            m.add(box(0.08, h, 0.08, steel, center=(sx, h * 0.5, sz)))
    bcols = ((62, 58, 50), (48, 52, 58), (78, 38, 34), (56, 52, 42))
    for i, sy in enumerate((0.30, 0.96, 1.62, 2.28)):
        m.add(box(w, 0.05, d, wood, center=(0.0, sy, 0.0)))
        if i < 3:
            for bi in range(3):
                bx = -w * 0.30 + bi * (w * 0.30)
                bh = 0.32 + ((i + bi) % 2) * 0.14
                m.add(box(0.48, bh, 0.44, bcols[(i * 3 + bi) % len(bcols)],
                          center=(bx, sy + 0.025 + bh * 0.5, 0.0)))
    out = Mesh()
    out.add(m, rot_y(yaw), (cx, 0.0, cz))
    return out


def _proc_van(pos, yaw=0.0):
    """Low-poly van silhouette fallback for software renderer / missing GLB."""
    m = Mesh()
    body = tex("metal_rib", like=(46, 50, 56))
    dark = (20, 22, 26)
    m.add(box(4.6, 1.35, 1.95, body, center=(0.0, 0.95, 0.0)))
    m.add(box(3.1, 0.72, 1.88, (36, 40, 44), center=(-0.65, 1.96, 0.0)))
    m.add(box(0.08, 0.58, 1.65, (22, 30, 38), center=(0.94, 1.92, 0.0)))
    for wx in (-1.45, 1.45):
        for wz in (-0.92, 0.92):
            m.add(box(0.62, 0.62, 0.24, (16, 18, 20), center=(wx, 0.31, wz)))
    for wz in (-0.62, 0.62):
        m.add(box(0.08, 0.18, 0.26, (124, 108, 72), center=(2.32, 0.88, wz)))
    m.add(box(4.55, 0.18, 2.02, dark, center=(0.0, 0.32, 0.0)))
    out = Mesh()
    out.add(m, rot_y(yaw), pos)
    return out


def _proc_desk_workstation(pos, *, detailed=True):
    """Security Post steel desk with Zarya PK-86, dim CRT & rotary phone."""
    m = Mesh()
    steel = tex("steel", like=(32, 35, 40))
    ox, oy, oz = pos
    # Desk slab + legs (faces -Z / west toward Intake)
    m.add(box(1.90, 0.08, 0.92, steel, center=(ox, 0.78, oz)))
    for lx in (-0.86, 0.86):
        for lz in (-0.38, 0.38):
            m.add(box(0.08, 0.78, 0.08, (22, 24, 28), center=(ox + lx, 0.39, oz + lz)))
    m.add(box(1.76, 0.44, 0.06, (26, 28, 32), center=(ox, 0.52, oz + 0.36)))
    if detailed:
        try:
            from game import scenery3d as _s3
            ws = _s3.workstation(pc="pc_zarya", monitor="monitor_crt", live=True)
            m.add(ws, rot_y(180.0), (ox - 0.18, 0.82, oz + 0.02))
            tb = load_prop_mesh("telephone_base", target_h=0.14, yaw=165.0,
                                pos=(ox + 0.58, 0.82, oz - 0.08))
            if tb is not None:
                m.add(tb)
            th = load_prop_mesh("telephone_handset", target_h=0.11, yaw=165.0,
                                pos=(ox + 0.58, 0.90, oz - 0.08))
            if th is not None:
                m.add(th)
            return m
        except Exception:
            _log_once("workstation")
    # Dying phosphor CRT + keyboard proxy (muted cold green LED, zero glare)
    m.add(box(0.62, 0.48, 0.46, (26, 28, 28), center=(ox - 0.18, 1.06, oz + 0.06)))
    m.add(box(0.50, 0.36, 0.04, (16, 40, 26), center=(ox - 0.18, 1.06, oz - 0.18), emissive=True))
    m.add(box(0.32, 0.025, 0.02, (48, 118, 72), center=(ox - 0.22, 1.13, oz - 0.205), emissive=True))
    m.add(box(0.22, 0.025, 0.02, (42, 102, 62), center=(ox - 0.27, 1.05, oz - 0.205), emissive=True))
    m.add(box(0.46, 0.06, 0.22, (36, 38, 40), center=(ox - 0.18, 0.85, oz - 0.26)))
    return m


def _flat_sheet(mesh, cx, cz, y, w, d, yaw, col, ink_col=None, layer=1):
    """Thin top-facing paper/decal quad on the XZ plane with +Y winding."""
    rm = rot_y(yaw)
    hw, hd = w * 0.5, d * 0.5
    pts = [
        (-hw, 0.0, -hd),
        (-hw, 0.0, hd),
        (hw, 0.0, hd),
        (hw, 0.0, -hd),
    ]
    wpts = []
    for p in pts:
        rp = m_apply(rm, p)
        wpts.append((cx + rp[0], y, cz + rp[2]))
    mesh.face(wpts, col, layer=layer)
    if ink_col is not None:
        # Small typed header rule + margin bar so sheets read as blank service forms
        for lz, lw, ld in ((-hd * 0.52, w * 0.62, d * 0.07), (0.0, w * 0.72, d * 0.035), (hd * 0.34, w * 0.52, d * 0.035)):
            lhw, lhd = lw * 0.5, ld * 0.5
            lpts = [(-lhw, 0.0, lz - lhd), (-lhw, 0.0, lz + lhd), (lhw, 0.0, lz + lhd), (lhw, 0.0, lz - lhd)]
            mesh.face([(cx + m_apply(rm, p)[0], y + 0.002, cz + m_apply(rm, p)[2]) for p in lpts], ink_col, layer=layer)


def _cable_seg(mesh, p0, p1, half_w, col):
    """Low-poly double-sided ribbon cable segment between two 3D points."""
    x0, y0, z0 = p0
    x1, y1, z1 = p1
    dx, dz = x1 - x0, z1 - z0
    ln = math.hypot(dx, dz)
    if ln > 1e-4:
        nx, nz = -dz / ln * half_w, dx / ln * half_w
    else:
        nx, nz = half_w, 0.0
    mesh.face([(x0 - nx, y0, z0 - nz), (x0 + nx, y0, z0 + nz),
               (x1 + nx, y1, z1 + nz), (x1 - nx, y1, z1 - nz)], col, double=True)
    mesh.face([(x0, y0 - half_w, z0), (x0, y0 + half_w, z0),
               (x1, y1 + half_w, z1), (x1, y1 - half_w, z1)], col, double=True)


def _add_medical_cross(mesh, cx, cy, cz, face, scale=1.0, white=(164, 158, 142), red=(106, 38, 34)):
    """Muted faded medical-freight stencil panel + rust-red cross (non-emissive)."""
    pw, ph, t = 0.44 * scale, 0.30 * scale, 0.016
    bar_l, bar_w = 0.19 * scale, 0.062 * scale
    if face == "front":
        mesh.add(box(pw, ph, t, white, center=(cx, cy, cz)))
        mesh.add(box(bar_l, bar_w, t + 0.008, red, center=(cx, cy, cz - 0.004)))
        mesh.add(box(bar_w, bar_l, t + 0.008, red, center=(cx, cy, cz - 0.004)))
    elif face == "left":
        mesh.add(box(t, ph, pw, white, center=(cx, cy, cz)))
        mesh.add(box(t + 0.008, bar_w, bar_l, red, center=(cx - 0.004, cy, cz)))
        mesh.add(box(t + 0.008, bar_l, bar_w, red, center=(cx - 0.004, cy, cz)))


def build_manifest_crate(cx, cz, *, opened=False, lid_u=0.0):
    """Hero Manifest 114 crate: falsified medical freight holding Y-6 forged service records.

    Canon: The Vostral rumor began with PM Balaceanu's fabricated Y-6 military service
    record assembled from blank forms and bought/political medal blanks — grounded
    paperwork evidence, zero neon glow. A tiny muted warm-amber metal inspection
    clip-lamp marks the crate subtly in darkness.
    """
    wood = tex("crate", like=(86, 70, 48))
    dark_w = tex("crate", like=(50, 40, 28))
    iron = tex("steel", like=(40, 44, 48))
    rust = tex("rust", like=(68, 46, 36))
    olive = tex("steel", like=(46, 54, 40))
    felt = (24, 22, 20)
    ivory = (206, 194, 158)
    cream = (186, 172, 136)
    manila = (148, 124, 88)
    wax = (118, 28, 26)
    blood = (46, 14, 14)
    ink = (28, 25, 24)
    brass = (172, 138, 66)
    brass_d = (132, 102, 46)
    ribbon = (92, 26, 24)
    m = Mesh()

    def _add_inspection_clip_lamp(lx, ly, lz, yaw=0.0):
        # Grounded small hooded metal clip-lamp with tiny muted warm-amber bulb
        lamp = Mesh()
        lamp.add(box(0.05, 0.14, 0.05, iron, center=(0.0, 0.07, 0.0)))
        lamp.add(box(0.14, 0.08, 0.12, (36, 38, 40), center=(0.0, 0.15, -0.02)))
        lamp.add(box(0.08, 0.045, 0.05, (218, 168, 92), center=(0.0, 0.125, -0.055), emissive=True))
        m.add(lamp, rot_y(yaw), (lx, ly, lz))

    if not opened and lid_u <= 0.02:
        m.add(box(1.32, 0.86, 1.02, wood, center=(cx, 0.43, cz)))
        # Strengthening battens & rusted corner brackets
        for by in (0.14, 0.72):
            m.add(box(1.35, 0.08, 1.05, dark_w, center=(cx, by, cz)))
        for sx in (-0.64, 0.64):
            for sz in (-0.49, 0.49):
                m.add(box(0.08, 0.88, 0.08, rust, center=(cx + sx, 0.44, cz + sz)))
        # Heavy strapped lid + iron hasps
        m.add(box(1.36, 0.08, 1.06, dark_w, center=(cx, 0.88, cz)))
        for hx in (-0.34, 0.34):
            m.add(box(0.06, 0.18, 0.04, iron, center=(cx + hx, 0.82, cz - 0.535)))
        # Faded medical-white stencil & muted rust-red cross (non-emissive)
        _add_medical_cross(m, cx - 0.20, 0.44, cz - 0.525, "front", scale=1.0)
        _add_medical_cross(m, cx - 0.675, 0.44, cz, "left", scale=0.95)
        # Stenciled 114 brass-olive tag plate (non-emissive)
        m.add(box(0.36, 0.18, 0.024, (36, 38, 34), center=(cx + 0.30, 0.46, cz - 0.525)))
        m.add(box(0.30, 0.045, 0.030, (162, 134, 78), center=(cx + 0.30, 0.50, cz - 0.530)))
        m.add(box(0.24, 0.030, 0.030, (148, 122, 72), center=(cx + 0.30, 0.42, cz - 0.530)))
        # Folded cream manifest sheet + dull red Guard wax seal + dark stain streak
        _flat_sheet(m, cx - 0.18, cz - 0.06, 0.926, 0.40, 0.30, -8.0, ivory, ink_col=ink, layer=2)
        m.add(box(0.11, 0.020, 0.11, wax, center=(cx + 0.14, 0.932, cz + 0.08)))
        m.add(box(0.12, 0.26, 0.014, blood, center=(cx - 0.24, 0.72, cz - 0.528)))
        m.add(box(0.06, 0.18, 0.014, blood, center=(cx - 0.21, 0.54, cz - 0.528)))
        _add_inspection_clip_lamp(cx - 0.56, 0.90, cz - 0.42, yaw=-22.0)
        return m

    # Opened hollow crate: lower front (-Z) and west (-X) lips so contents read clearly
    m.add(box(1.32, 0.24, 1.02, wood, center=(cx, 0.12, cz)))
    m.add(box(0.09, 0.62, 1.02, dark_w, center=(cx - 0.615, 0.31, cz)))
    m.add(box(0.09, 0.80, 1.02, dark_w, center=(cx + 0.615, 0.40, cz)))
    m.add(box(1.32, 0.80, 0.09, dark_w, center=(cx, 0.40, cz + 0.465)))
    m.add(box(1.32, 0.56, 0.09, wood, center=(cx, 0.28, cz - 0.465)))
    for sx in (-0.64, 0.64):
        sh = 0.64 if sx < 0 else 0.82
        for sz in (-0.49, 0.49):
            ch = 0.58 if (sx < 0 and sz < 0) else sh
            m.add(box(0.08, ch, 0.08, rust, center=(cx + sx, ch * 0.5, cz + sz)))
    # Faded medical markings on front & side exterior + heavy dried/wet arterial streaks
    _add_medical_cross(m, cx - 0.18, 0.28, cz - 0.52, "front", scale=0.88)
    _add_medical_cross(m, cx - 0.67, 0.30, cz + 0.04, "left", scale=0.84)
    m.add(box(0.32, 0.15, 0.022, (34, 36, 32), center=(cx + 0.30, 0.28, cz - 0.52)))
    m.add(box(0.26, 0.036, 0.026, (162, 134, 78), center=(cx + 0.30, 0.31, cz - 0.524)))
    blood_wet = (78, 12, 14)
    m.add(box(0.14, 0.38, 0.014, blood, center=(cx - 0.28, 0.30, cz - 0.526)))
    m.add(box(0.06, 0.28, 0.016, blood_wet, center=(cx - 0.24, 0.18, cz - 0.529)))
    m.add(box(0.09, 0.24, 0.014, ink, center=(cx - 0.08, 0.22, cz - 0.526)))
    m.add(box(0.10, 0.22, 0.016, blood_wet, center=(cx + 0.44, 0.38, cz - 0.527)))
    m.add(box(0.016, 0.30, 0.22, blood, center=(cx - 0.675, 0.26, cz - 0.18)))
    # Fresh dark arterial pool oozing under crate front/west onto floor
    _flat_sheet(m, cx - 0.28, cz - 0.72, 0.020, 1.38, 0.88, -9.0, (34, 6, 8), layer=1)
    _flat_sheet(m, cx - 0.18, cz - 0.68, 0.021, 0.86, 0.54, 14.0, blood_wet, layer=1)
    _flat_sheet(m, cx - 0.86, cz - 0.12, 0.020, 0.76, 0.62, 22.0, (40, 8, 9), layer=1)

    # Dark packing liner at base
    m.add(box(1.12, 0.04, 0.82, (26, 24, 22), center=(cx, 0.26, cz)))
    # Heavy blood / black-ink spill pooling inside crate floor
    _flat_sheet(m, cx - 0.22, cz - 0.14, 0.285, 0.64, 0.48, 16.0, blood, layer=2)
    _flat_sheet(m, cx - 0.14, cz - 0.20, 0.287, 0.38, 0.26, -12.0, blood_wet, layer=2)
    _flat_sheet(m, cx + 0.08, cz - 0.24, 0.288, 0.22, 0.16, -24.0, ink, layer=2)

    # Dark olive/steel Guard lockbox (hinged open!) holding raw brass medal blanks
    lb = Mesh()
    lb.add(box(0.56, 0.16, 0.40, olive, center=(0.0, 0.08, 0.0)))
    lb.add(box(0.50, 0.04, 0.34, felt, center=(0.0, 0.165, 0.0)))
    # Brass medal blanks & dark ribbon strips nested in felt tray
    for mi, mx in enumerate((-0.16, 0.0, 0.16)):
        for mz in (-0.08, 0.08):
            lb.add(box(0.095, 0.022, 0.095, brass if (mi + (1 if mz > 0 else 0)) % 2 == 0 else brass_d,
                       center=(mx, 0.194, mz)))
            lb.add(box(0.052, 0.012, 0.068, ribbon, center=(mx, 0.190, mz + 0.048)))
    # Popped-open hinged lockbox lid leaning back toward +Z (hinge sits at y=0.16, z=+0.20)
    lb_lid = box(0.56, 0.036, 0.40, olive, center=(0.0, 0.0, 0.0))
    lb_lid.add(box(0.18, 0.042, 0.08, iron, center=(0.0, 0.008, -0.14)))
    rad = math.radians(68.0)
    lid_rm = (1.0, 0.0, 0.0,
              0.0, math.cos(rad), -math.sin(rad),
              0.0, math.sin(rad), math.cos(rad))
    lb.add(lb_lid, lid_rm, (0.0, 0.345, 0.125))
    m.add(lb, rot_y(-14.0), (cx + 0.22, 0.28, cz + 0.06))

    # Stacked yellowed cream/ivory Y-6 blank service-record ledgers + dark bindings
    for i, (lx, ly, lz, yaw, col) in enumerate((
        (-0.28, 0.31, -0.02, 8.0, cream),
        (-0.26, 0.38, 0.02, -5.0, ivory),
        (-0.30, 0.45, -0.06, 16.0, cream),
    )):
        book = Mesh()
        book.add(box(0.36, 0.06, 0.44, col, center=(0.0, 0.0, 0.0)))
        book.add(box(0.05, 0.066, 0.45, (48, 38, 32), center=(-0.165, 0.0, 0.0)))
        book.add(box(0.24, 0.008, 0.03, ink, center=(0.03, 0.034, -0.11)))
        book.add(box(0.22, 0.008, 0.02, ink, center=(0.03, 0.034, -0.02)))
        if i >= 1:
            # Blood-smeared thumbprint & corner soak on Y-6 ledgers
            book.add(box(0.11, 0.009, 0.13, blood if i == 1 else blood_wet, center=(-0.06, 0.034, 0.11)))
            book.add(box(0.06, 0.009, 0.08, blood, center=(0.11, 0.034, 0.15)))
        m.add(book, rot_y(yaw), (cx + lx, ly, cz + lz))

    # Stamped manila dossier folder with dull red-wax seal & bloody smeared handprint
    dos = Mesh()
    dos.add(box(0.30, 0.022, 0.38, manila, center=(0.0, 0.0, 0.0)))
    dos.add(box(0.09, 0.018, 0.09, wax, center=(0.08, 0.018, 0.11)))
    dos.add(box(0.18, 0.008, 0.025, ink, center=(-0.02, 0.015, -0.08)))
    dos.add(box(0.095, 0.010, 0.11, blood_wet, center=(-0.07, 0.015, 0.06)))
    dos.add(box(0.022, 0.010, 0.085, blood, center=(-0.09, 0.015, -0.02)))
    dos.add(box(0.022, 0.010, 0.070, blood, center=(-0.04, 0.015, -0.03)))
    m.add(dos, rot_y(28.0), (cx - 0.12, 0.50, cz - 0.18))

    # Tiny muted warm-amber metal inspection clip-lamp on rear-east rim
    _add_inspection_clip_lamp(cx + 0.54, 0.80, cz + 0.44, yaw=18.0)

    # Pried-off lid knocked crooked beside the crate
    lid = box(1.34, 0.08, 1.04, dark_w, center=(0.0, 0.04, 0.0))
    _flat_sheet(lid, -0.18, -0.06, 0.085, 0.40, 0.30, -10.0, ivory, ink_col=ink, layer=2)
    lid.add(box(0.12, 0.022, 0.12, wax, center=(0.14, 0.092, 0.08)))
    lid.add(box(0.08, 0.025, 0.24, iron, center=(0.48, 0.092, -0.34)))
    lid.add(box(0.28, 0.018, 0.38, blood, center=(-0.34, 0.088, 0.18)))
    lid.add(box(0.14, 0.020, 0.20, blood_wet, center=(-0.24, 0.090, 0.10)))
    m.add(lid, rot_y(24.0), (cx - 0.88, 0.0, cz + 0.78))

    # Spilled blank Y-6 service sheets (some soaked in blood puddle!) + dropped medal
    for idx, (dx, dz, syaw, scol) in enumerate((
        (-0.34, -0.78, -22.0, ivory),
        (0.18, -0.74, 14.0, cream),
        (0.68, -0.62, 42.0, ivory),
        (0.92, 0.04, -36.0, cream),
        (0.24, 0.78, 19.0, ivory),
        (-0.56, -0.62, 64.0, cream),
    )):
        _flat_sheet(m, cx + dx, cz + dz, 0.0225 + idx * 0.0004,
                    0.26, 0.34, syaw, scol, ink_col=ink, layer=1)
        if idx in (0, 1, 5):
            _flat_sheet(m, cx + dx + 0.04, cz + dz - 0.03, 0.0248 + idx * 0.0004,
                        0.15, 0.18, syaw + 18.0, blood_wet if idx != 1 else blood, layer=1)
    m.add(box(0.09, 0.02, 0.09, brass, center=(cx + 0.44, 0.025, cz - 0.68)))
    m.add(box(0.05, 0.012, 0.06, ribbon, center=(cx + 0.44, 0.022, cz - 0.63)))
    return m


class DepotWorld:
    """Authoritative 3D geometry, collision BoxWorld, and tile BFS navigation."""

    def __init__(self, level):
        self.level = level
        self.grid = tuple(level.grid("floor"))
        self.rows = len(self.grid)
        self.cols = len(self.grid[0]) if self.rows else 0
        self.exit_tile = (13, 8)
        self.spawn_tile = (1, 8)
        self.crate_pos = CRATE_POS
        self.exit_pos = tile_center(13, 8)
        self.wall_boxes = []
        self.prop_boxes = []
        self._walkable = set()
        self._build_collision()

    def _build_collision(self):
        wb = []
        for ty, row in enumerate(self.grid):
            for tx, ch in enumerate(row):
                x0 = tx * TILE_M
                z0 = -(ty + 1) * TILE_M
                x1 = x0 + TILE_M
                z1 = z0 + TILE_M
                if ch == "#":
                    wb.append((x0, 0.0, z0, x1, WALL_H + 0.4, z1))
                else:
                    self._walkable.add((tx, ty))
                    if ch == "=":
                        self.exit_tile = (tx, ty)
                        self.exit_pos = tile_center(tx, ty)
        for obj in self.level.objects:
            if obj.get("kind") == "spawn" and (obj.get("props") or {}).get("who") == "player":
                tx, ty = obj.get("tile", [1, 8])
                self.spawn_tile = (int(tx), int(ty))
            elif obj.get("kind") == "inspect":
                tx, ty = obj.get("tile", list(CRATE_TILE))
                self.crate_pos = ((int(tx) + 0.62) * TILE_M, 0.0, -(int(ty) + 0.50) * TILE_M)

        # Low solid cover & prop boxes (all placed clear of the BFS spine!)
        pb = [
            # Manifest 114 Crate collider
            (self.crate_pos[0] - 0.68, 0.0, self.crate_pos[2] - 0.54,
             self.crate_pos[0] + 0.68, 0.94, self.crate_pos[2] + 0.54),
            # Security Post Desk collider
            (DESK_POS[0] - 0.98, 0.0, DESK_POS[2] - 0.48,
             DESK_POS[0] + 0.98, 0.88, DESK_POS[2] + 0.48),
            # Parked KRAP Van in SE Loading Bay NE alcove (rows 5..6 only; rows 7..8 open)
            (VAN_POS[0] - 2.35, 0.0, VAN_POS[2] - 1.02,
             VAN_POS[0] + 2.35, 2.25, VAN_POS[2] + 1.02),
            # Waist-high cover crate clusters in Stacks & Loading Bay
            (4.15 * TILE_M - 0.55, 0.0, -3.55 * TILE_M - 0.55,
             4.15 * TILE_M + 0.55, 1.05, -3.55 * TILE_M + 0.55),
            (10.25 * TILE_M - 0.55, 0.0, -6.55 * TILE_M - 0.55,
             10.25 * TILE_M + 0.55, 1.05, -6.55 * TILE_M + 0.55),
        ]
        # Ceiling slab keeps upward bullet/camera rays inside the depot
        wb.append((0.0, CEIL_Y, -MAP_H_M, MAP_W_M, CEIL_Y + 0.5, 0.0))
        self.wall_boxes = tuple(wb)
        self.prop_boxes = tuple(pb)
        self.all_boxes = self.wall_boxes + self.prop_boxes
        self.box_world = BoxWorld(self.all_boxes, cell=4.0)
        self.wall_bw = BoxWorld(self.wall_boxes, cell=4.0)

    def ground_y(self, _x, _z):
        return 0.0

    def blocked(self, x, z, r=BODY_R, y0=0.05, y1=1.75):
        if x < TILE_M + r or x > MAP_W_M - TILE_M - r:
            return True
        if z > -TILE_M - r or z < -MAP_H_M + TILE_M + r:
            return True
        return self.box_world.body_hits(x, z, r, y0, y1)

    def move_capsule(self, x, z, dx, dz, r=BODY_R):
        """Slide a cylinder cleanly along walls/props with corner-bevel assist."""
        nx = x + dx
        if not self.blocked(nx, z, r):
            x = nx
        elif abs(dx) > 1e-4 and abs(dz) < 1e-4:
            # Gentle doorway corner-assist so shoulders never snag on tile edges
            step = min(abs(dx), 0.12)
            for sgn in (-1.0, 1.0):
                if not self.blocked(nx, z + sgn * (r + 0.14), r) and not self.blocked(x, z + sgn * step, r):
                    z += sgn * step
                    break
        nz = z + dz
        if not self.blocked(x, nz, r):
            z = nz
        elif abs(dz) > 1e-4 and abs(dx) < 1e-4:
            step = min(abs(dz), 0.12)
            for sgn in (-1.0, 1.0):
                if not self.blocked(x + sgn * (r + 0.14), nz, r) and not self.blocked(x + sgn * step, z, r):
                    x += sgn * step
                    break
        # Final penetration push-out
        for _ in range(2):
            contacts = self.box_world.capsule_contacts(x, z, r, 0.05, 1.75)
            if not contacts:
                break
            for cnx, cnz, depth, _idx in contacts:
                x += cnx * depth
                z += cnz * depth
        return x, z

    def segment_blocked(self, a, b, slack=0.18):
        return self.box_world.segment_blocked(a, b, slack=slack)

    def ray_world(self, o, d, tmax=65.0):
        hit = self.box_world.ray(o, d, tmax=tmax)
        best = hit[0] if hit is not None else tmax
        if d[1] < -1e-6:
            gy = (0.0 - o[1]) / d[1]
            if 0.0 < gy < best:
                best = gy
        return best

    def boom_clear(self, o, d, want, floor_d=0.28):
        """Camera boom clearance with CAM_R air margin against walls/ceiling."""
        hit = self.wall_bw.ray(o, d, tmax=want + CAM_R)
        if hit is not None:
            return max(floor_d, min(want, hit[0] - CAM_R))
        return want

    def bfs_next_waypoint(self, src_xz, dst_xz):
        """Next world (x, z) step along the 10x15 walkable grid toward ``dst_xz``."""
        s = world_to_tile(*src_xz)
        g = world_to_tile(*dst_xz)
        if s == g:
            return dst_xz
        if s not in self._walkable:
            # Snap to closest walkable neighbour
            for ox, oy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if (s[0] + ox, s[1] + oy) in self._walkable:
                    s = (s[0] + ox, s[1] + oy)
                    break
        prev = {s: None}
        dq = deque([s])
        while dq:
            cur = dq.popleft()
            if cur == g:
                break
            cx, cy = cur
            for ox, oy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nb = (cx + ox, cy + oy)
                if nb in self._walkable and nb not in prev:
                    prev[nb] = cur
                    dq.append(nb)
        if g not in prev:
            return dst_xz
        step = g
        while prev[step] is not None and prev[step] != s:
            step = prev[step]
        wx, _wy, wz = tile_center(*step)
        return (wx, wz)

    def _add_horror_dressing(self, add, rng):
        """Non-blocking atmospheric Soviet black-site horror dressing."""
        steel = tex("steel", like=(34, 38, 42))
        rust = tex("rust", like=(58, 38, 30))
        wood_d = tex("crate", like=(54, 42, 30))
        cable_c = (18, 19, 22)
        blood = (48, 11, 12)
        blood_d = (34, 8, 9)
        soot = (20, 21, 24)
        ivory = (192, 180, 146)
        cream = (166, 154, 122)
        ink = (28, 25, 24)

        # Barred heavy intake airlock door behind spawn (1,8) -> SCARE_ANCHORS["rattle_door"]
        ax, az = 2.86, -23.80
        add(box(0.10, 2.52, 1.72, (26, 28, 32), center=(ax, 1.26, az)))
        add(box(0.14, 0.12, 1.88, steel, center=(ax + 0.02, 2.54, az)))
        for dz in (-0.88, 0.88):
            add(box(0.14, 2.54, 0.12, steel, center=(ax + 0.02, 1.27, az + dz)))
        for bz in (-0.56, -0.28, 0.0, 0.28, 0.56):
            add(box(0.05, 1.05, 0.05, rust, center=(ax + 0.08, 1.65, az + bz)))
        add(box(0.06, 0.08, 1.64, iron_bar := (44, 46, 50), center=(ax + 0.08, 1.15, az)))
        add(box(0.10, 0.26, 0.18, (88, 66, 30), center=(ax + 0.09, 1.02, az - 0.62)))

        # Boarded & chained recessed side door on Security pillar (3,6) west face
        bx, bz = 8.34, -18.20
        add(box(0.08, 2.25, 1.26, (20, 21, 24), center=(bx, 1.125, bz)))
        for py, pdeg in ((0.72, 9.0), (1.30, -7.0), (1.82, 5.0)):
            plank = box(0.05, 0.22, 1.48, wood_d, center=(0.0, 0.0, 0.0))
            prad = math.radians(pdeg)
            pr = (1.0, 0.0, 0.0,
                  0.0, math.cos(prad), -math.sin(prad),
                  0.0, math.sin(prad), math.cos(prad))
            m_p = Mesh()
            m_p.add(plank, pr, (bx - 0.05, py, bz))
            add(m_p)
        add(box(0.06, 0.05, 1.38, iron_bar, center=(bx - 0.08, 1.04, bz)))
        add(box(0.08, 0.16, 0.14, rust, center=(bx - 0.09, 1.02, bz)))

        # Boarded & chained dead bay alcove on Vault 114 north wall (x=23.8)
        vx, vz = 23.80, -2.86
        add(box(1.52, 2.35, 0.08, (20, 21, 24), center=(vx, 1.175, vz)))
        for py, tilt in ((0.68, -8.0), (1.28, 7.0), (1.84, -4.0)):
            plank = box(1.70, 0.20, 0.06, wood_d, center=(0.0, 0.0, 0.0))
            trad = math.radians(tilt)
            tr = (math.cos(trad), -math.sin(trad), 0.0,
                  math.sin(trad), math.cos(trad), 0.0,
                  0.0, 0.0, 1.0)
            m_t = Mesh()
            m_t.add(plank, tr, (vx, py, vz - 0.05))
            add(m_t)
        add(box(1.62, 0.05, 0.07, iron_bar, center=(vx, 1.02, vz - 0.08)))
        add(box(0.14, 0.16, 0.09, rust, center=(vx + 0.12, 0.99, vz - 0.09)))

        # Heavy barred observation grate set into Security/Archive wall (4,4 south face)
        gx, gz = 12.60, -14.05
        add(box(2.10, 1.08, 0.08, (12, 13, 16), center=(gx, 1.98, gz)))
        add(box(2.26, 0.10, 0.14, steel, center=(gx, 2.54, gz - 0.02)))
        add(box(2.26, 0.10, 0.14, steel, center=(gx, 1.42, gz - 0.02)))
        for dx in (-0.82, -0.55, -0.28, 0.0, 0.28, 0.55, 0.82):
            add(box(0.055, 1.08, 0.06, rust if abs(dx) > 0.4 else iron_bar,
                    center=(gx + dx, 1.98, gz - 0.04)))

        # Cold abandoned reel-to-reel tape console in Security NE dead-end (6,5)
        cx, cz = SCARE_ANCHORS["archive_console"][0], SCARE_ANCHORS["archive_console"][2]
        add(box(1.18, 1.56, 0.46, steel, center=(cx, 0.78, cz)))
        add(box(1.10, 0.56, 0.04, (22, 24, 28), center=(cx, 1.18, cz - 0.24)))
        # Two dark magnetic tape reels + patch strip + faint dying amber LED
        for rx in (-0.28, 0.28):
            add(box(0.32, 0.32, 0.06, (30, 30, 34), center=(cx + rx, 1.24, cz - 0.27)))
            add(box(0.10, 0.10, 0.075, (72, 68, 62), center=(cx + rx, 1.24, cz - 0.275)))
        add(box(0.96, 0.16, 0.05, (32, 30, 28), center=(cx, 0.72, cz - 0.245)))
        add(box(0.055, 0.04, 0.03, (186, 114, 42), center=(cx + 0.36, 0.74, cz - 0.27), emissive=True))
        add(box(0.04, 0.03, 0.03, (96, 36, 28), center=(cx + 0.24, 0.74, cz - 0.27)))

        # Tipped steel chair tucked beside Security Post desk
        chair = Mesh()
        chair.add(box(0.42, 0.05, 0.42, (40, 44, 48), center=(0.0, 0.44, 0.0)))
        chair.add(box(0.42, 0.42, 0.05, (44, 46, 50), center=(0.0, 0.68, 0.19)))
        for lx in (-0.18, 0.18):
            for lz in (-0.18, 0.18):
                chair.add(box(0.04, 0.44, 0.04, iron_bar, center=(lx, 0.22, lz)))
        tipped = (1.0, 0.0, 0.0,
                  0.0, 0.0, -1.0,
                  0.0, 1.0, 0.0)
        cm = Mesh()
        cm.add(chair, tipped, (0.0, 0.22, 0.0))
        add(cm, rot_y(132.0), (DESK_POS[0] - 0.45, 0.0, DESK_POS[2] - 0.92))

        # Overturned archive binder stacks hugging walls/shelves (off main paths)
        for bx, bz, byaw in (
            (3.32, -6.15, 22.0),
            (10.05, -3.26, -18.0),
            (38.55, -3.40, 41.0),
        ):
            bm = Mesh()
            for bi, (ox, oy, oz, col) in enumerate((
                (0.0, 0.07, 0.0, (56, 50, 42)),
                (0.14, 0.18, 0.08, (72, 34, 30)),
                (-0.12, 0.06, 0.22, (44, 48, 54)),
            )):
                bm.add(box(0.32, 0.12, 0.40, col, center=(ox, oy, oz)))
                bm.add(box(0.28, 0.08, 0.36, cream, center=(ox + 0.02, oy, oz)))
            add(bm, rot_y(byaw), (bx, 0.0, bz))

        # Overhead weathered steel transom lintel + hazard chevrons above Vault archway (7,2)
        add(box(0.30, 0.44, TILE_M, (34, 36, 40), center=(21.0, 3.38, -7.0)))
        for si in range(6):
            sz = -8.20 + si * 0.46
            hcol = (128, 96, 36) if si % 2 == 0 else (20, 20, 22)
            add(box(0.34, 0.18, 0.24, hcol, center=(21.0, 3.28, sz)))
        # Threshold hazard stripes on floor at Vault archway
        for si in range(5):
            sz = -8.22 + si * 0.56
            add(quad_xz(19.62, sz, 20.08, sz + 0.28, 0.017, (124, 92, 34), layer=1))

        # Rusted warning signage plaques (muted ochre/oxblood enamel, non-emissive)
        for px, py, pz, axis, sign_col in (
            (2.84, 1.68, -21.70, "x", (112, 76, 32)),   # Intake airlock sign
            (14.35, 1.88, -14.04, "z", (104, 36, 30)),  # Divider restricted sign
            (29.74, 2.02, -11.16, "z", (116, 86, 34)),  # Vault 114 plaque behind crate
            (39.14, 1.82, -22.20, "x", (104, 36, 30)),  # Exit bay shutter warning
        ):
            if axis == "x":
                add(box(0.04, 0.42, 0.68, (30, 30, 32), center=(px, py, pz)))
                add(box(0.05, 0.32, 0.58, sign_col, center=(px + (0.01 if px < 10 else -0.01), py, pz)))
                add(box(0.06, 0.07, 0.44, (24, 22, 20), center=(px + (0.015 if px < 10 else -0.015), py + 0.06, pz)))
            else:
                add(box(0.72, 0.42, 0.04, (30, 30, 32), center=(px, py, pz)))
                add(box(0.62, 0.32, 0.05, sign_col, center=(px, py, pz + (0.01 if pz > -12.0 else -0.01))))
                add(box(0.46, 0.07, 0.06, (24, 22, 20), center=(px, py + 0.06, pz + (0.015 if pz > -12.0 else -0.015))))

        # Longitudinal overhead rusted steam pipes + bolted flange collars (y >= 3.88)
        for px, py in ((3.55, 4.02), (4.95, 4.16), (29.10, 4.04), (33.55, 3.92)):
            add(box(0.14, 0.14, MAP_H_M - 2.0 * TILE_M, rust, center=(px, py, -MAP_H_M * 0.5)))
            for fz in (-22.0, -17.0, -12.0, -7.0):
                add(box(0.22, 0.22, 0.12, iron_bar, center=(px, py, fz)))
        for pz, py in ((-3.55, 4.00), (-5.05, 4.20), (-21.45, 3.96)):
            add(box(MAP_W_M - 2.0 * TILE_M, 0.13, 0.13, rust, center=(MAP_W_M * 0.5, py, pz)))
            for fx in (8.0, 15.0, 22.0, 29.0, 36.0):
                add(box(0.12, 0.21, 0.21, iron_bar, center=(fx, py, pz)))

        # Vertical wall standpipes with small wheel valves
        for sx, sz in ((2.90, -17.50), (2.90, -8.20), (19.50, -10.40), (39.08, -3.50), (39.08, -19.80)):
            add(box(0.12, 4.10, 0.12, rust, center=(sx, 2.05, sz)))
            add(box(0.24, 0.08, 0.24, steel, center=(sx, 1.35, sz)))
            add(box(0.20, 0.20, 0.05, (92, 32, 28), center=(sx + (0.10 if sx < 10 else -0.10), 1.35, sz)))

        # Sagging catenary cables overhead between I-beams
        cable_m = Mesh()
        for x0, z0, x1, z1, sag in (
            (5.6, -21.0, 12.6, -20.2, 0.52),
            (5.6, -4.6, 12.6, -5.0, 0.58),
            (12.6, -4.8, 19.6, -6.2, 0.62),
            (19.6, -7.2, 26.6, -9.2, 0.50),
            (26.6, -9.4, 33.6, -4.8, 0.65),
            (26.6, -21.2, 33.6, -22.0, 0.48),
        ):
            segs = 6
            pts = []
            for k in range(segs + 1):
                u = k / segs
                drop = 4.0 * sag * u * (1.0 - u)
                pts.append((x0 + (x1 - x0) * u, 4.12 - drop, z0 + (z1 - z0) * u))
            for k in range(segs):
                _cable_seg(cable_m, pts[k], pts[k + 1], 0.025, cable_c)
        # Snapped dangling conduit ends (kept >= 2.55 m so player/camera never clip)
        for dx, dz, tip_y in (
            (6.25, -4.92, 2.68),    # Beside pipe_pop_lamp in Archive Stacks
            (36.45, -9.95, 2.60),   # Vault 114 SE shadow
            (36.80, -23.10, 2.75),  # Loading Bay shutter
        ):
            _cable_seg(cable_m, (dx, 4.20, dz), (dx + 0.08, 3.40, dz - 0.06), 0.026, cable_c)
            _cable_seg(cable_m, (dx + 0.08, 3.40, dz - 0.06), (dx - 0.04, tip_y, dz + 0.04), 0.022, rust)
        add(cable_m)

        # Damp soot & rust wall drip streaks along corridors & under leaking pipes
        for sx, sz, axis, w, h, col in (
            (2.83, -19.50, "x", 1.35, 2.6, soot),
            (2.83, -5.20, "x", 1.50, 2.9, soot),
            (19.56, -7.80, "x", 0.55, 2.4, rust),
            (31.20, -8.43, "z", 1.20, 2.8, soot),
            (39.15, -21.80, "x", 1.40, 2.6, soot),
            (6.80, -2.84, "z", 1.45, 2.7, soot),
        ):
            if axis == "x":
                add(box(0.02, h, w, col, center=(sx, h * 0.5, sz)))
            else:
                add(box(w, h, 0.02, col, center=(sx, h * 0.5, sz)))

        # Blood drag trails + wet arterial pools + viscera smears + corpses (non-blocking)
        blood_wet = (78, 12, 14)
        viscera = (58, 14, 16)
        flesh = (126, 108, 96)
        for tx0, tz0, tx1, tz1, col, w in (
            (4.85, -20.80, 5.10, -17.00, blood_d, 0.30),   # Intake spine hint
            (5.18, -20.20, 5.40, -17.40, blood_wet, 0.20),
            (13.60, -4.45, 16.50, -5.85, blood_d, 0.34),   # Archive west approach
            (16.00, -5.55, 18.95, -7.05, blood_wet, 0.30),
            (18.50, -7.20, 24.40, -6.95, blood, 0.38),     # Through dark Vault archway
            (18.80, -7.56, 23.90, -7.28, blood_d, 0.28),
            (24.00, -9.95, 29.20, -9.66, blood_wet, 0.34), # Fork A -> Manifest 114 crate
            (24.20, -10.28, 28.80, -10.02, blood_d, 0.26),
            (24.40, -6.95, 29.40, -4.90, blood_d, 0.34),   # Fork B -> Vault NE dead-end corpse
            (29.10, -4.92, 34.80, -4.50, blood, 0.36),
            (34.60, -4.58, 38.10, -4.55, blood_wet, 0.34),
            (29.80, -9.15, 36.20, -4.95, viscera, 0.20),   # Viscera smear linking Crate 114 -> NE corpse
            (34.20, -23.15, 38.40, -23.75, blood_d, 0.30), # Loading Bay exit drag trail
        ):
            mx, mz = 0.5 * (tx0 + tx1), 0.5 * (tz0 + tz1)
            ln = math.hypot(tx1 - tx0, tz1 - tz0)
            yaw = math.degrees(math.atan2(tx1 - tx0, tz1 - tz0))
            _flat_sheet(add_m := Mesh(), mx, mz, 0.019, w, max(0.3, ln), yaw, col, layer=1)
            add(add_m)

        # Drain grates oozing dark crimson
        ooze_m = Mesh()
        for gx, gz, gw, gd, gy in (
            (4.20, -19.20, 0.72, 2.80, 0.016),
            (4.22, -16.80, 0.58, 1.50, 0.0165),
            (23.95, -12.40, 0.88, 2.90, 0.016),
            (33.60, -8.50, 0.78, 2.40, 0.016),
        ):
            _flat_sheet(ooze_m, gx, gz, gy, gw, gd, 0.0, blood_d, layer=1)
            _flat_sheet(ooze_m, gx + 0.04, gz - 0.15, gy + 0.001, gw * 0.56, gd * 0.65, 6.0, blood_wet, layer=1)
        add(ooze_m)

        # Large glistening arterial pools across all 4 zones
        pool_m = Mesh()
        for px, pz, pw, pd, pyaw in (
            (5.15, -18.85, 1.35, 1.05, 14.0),   # Intake wet puddle gore
            (15.20, -23.10, 1.15, 0.85, -18.0), # Under tipped chair
            (17.55, -15.10, 1.25, 0.92, 9.0),   # Under tape console splatter
            (18.82, -5.92, 1.85, 1.55, -14.0),  # Vault archway butchered guard
            (22.10, -7.25, 1.30, 1.10, 26.0),   # Threshold pool
            (37.45, -4.45, 2.35, 1.85, 18.0),   # Vault NE dead-end butchered archivist
            (36.74, -4.42, 1.18, 0.94, -22.0),  # Wet sheen layer
            (36.45, -23.55, 1.55, 1.15, 11.0),  # East Loading Bay shutter seepage
        ):
            _flat_sheet(pool_m, px, pz, 0.020, pw, pd, pyaw, blood_d, layer=1)
            _flat_sheet(pool_m, px - 0.08, pz + 0.05, 0.0212, pw * 0.62, pd * 0.58, pyaw + 21.0, blood_wet, layer=1)
        add(pool_m)

        # Bloody bootprints trailing Intake -> Archive -> Vault -> Loading Bay
        boot_m = Mesh()
        boot_runs = (
            ((5.05, -21.80), (5.30, -16.80), 9),
            ((18.90, -7.15), (26.20, -9.25), 11),
            ((32.60, -22.65), (37.65, -23.70), 8),
        )
        for (bx0, bz0), (bx1, bz1), steps in boot_runs:
            ang = math.atan2(bx1 - bx0, bz1 - bz0)
            byaw = math.degrees(ang)
            nx, nz = math.cos(ang), -math.sin(ang)
            for si in range(steps):
                u = si / max(1, steps - 1)
                side = 0.14 if si % 2 == 0 else -0.14
                fx = bx0 + (bx1 - bx0) * u + nx * side
                fz = bz0 + (bz1 - bz0) * u + nz * side
                _flat_sheet(boot_m, fx, fz, 0.0222, 0.11, 0.24, byaw,
                            blood_wet if si % 3 == 0 else blood, layer=1)
        add(boot_m)

        # Butchered slumped bodies (non-blocking visual props hugging walls off walk spine)
        def _add_corpse(cx, cz, yaw, coat_col, pants_col):
            cm_b = Mesh()
            # Slumped torso leaning back against wall, lolled head, splayed torn limbs
            cm_b.add(box(0.46, 0.54, 0.28, coat_col, center=(0.0, 0.28, -0.06)))
            cm_b.add(box(0.28, 0.24, 0.18, blood_wet, center=(0.02, 0.34, 0.08)))  # Chest wound
            cm_b.add(box(0.20, 0.22, 0.20, flesh, center=(-0.05, 0.64, -0.02)))     # Lolled head
            cm_b.add(box(0.14, 0.10, 0.12, blood_d, center=(0.02, 0.58, 0.04)))     # Jaw/neck gore
            # Splayed arms & legs in blood pool
            cm_b.add(box(0.14, 0.12, 0.58, coat_col, center=(-0.34, 0.09, 0.20)))
            cm_b.add(box(0.11, 0.08, 0.14, flesh, center=(-0.38, 0.06, 0.52)))
            cm_b.add(box(0.14, 0.12, 0.50, blood, center=(0.30, 0.09, 0.16)))
            cm_b.add(box(0.17, 0.14, 0.72, pants_col, center=(-0.16, 0.08, 0.44)))
            cm_b.add(box(0.17, 0.14, 0.66, pants_col, center=(0.18, 0.08, 0.38)))
            cm_b.add(box(0.12, 0.12, 0.22, (20, 18, 18), center=(-0.16, 0.07, 0.84)))
            cm_b.add(box(0.12, 0.12, 0.20, (20, 18, 18), center=(0.18, 0.07, 0.74)))
            # Viscera ribbon spilling across lap
            cm_b.add(box(0.22, 0.06, 0.30, viscera, center=(0.04, 0.14, 0.16)))
            add(cm_b, rot_y(yaw), (cx, 0.0, cz))

        _add_corpse(19.05, -5.85, -122.0, (44, 48, 52), (28, 30, 34))   # Vault archway guard
        _add_corpse(38.45, -4.55, -90.0, (58, 54, 46), (34, 32, 30))    # Vault NE dead-end archivist

        # High-velocity arterial wall splatter arcs & dripping plinth clots
        for wx, wy, wz, axis, span_w, span_h in (
            (17.55, 1.48, -14.04, "z", 1.55, 1.35),  # Behind cold tape console
            (19.56, 1.35, -21.80, "x", 1.65, 1.40),  # Security east wall behind desk/chair
            (19.56, 1.25, -5.92, "x", 1.80, 1.55),   # Vault archway north wall above guard corpse
            (12.60, 1.42, -14.08, "z", 1.35, 0.92),  # Dripping beneath barred observation grate
            (39.14, 1.30, -4.52, "x", 2.05, 1.65),   # Vault NE dead-end above archivist corpse
            (39.14, 1.12, -23.70, "x", 1.25, 0.95),  # Loading Bay shutter jamb
        ):
            for di in range(5):
                off = (di - 2) * (span_w * 0.21)
                sh = span_h * (0.38 + 0.16 * ((di * 3) % 4))
                sw = 0.09 + 0.04 * (di % 3)
                dcol = blood_wet if di % 2 == 0 else blood_d
                if axis == "x":
                    add(box(0.024, sh, sw, dcol, center=(wx, max(sh * 0.5, wy - (di % 2) * 0.18), wz + off)))
                    add(box(0.022, 0.14, sw * 1.4, blood, center=(wx, wy + span_h * 0.28 - (di % 3) * 0.16, wz + off * 0.7)))
                else:
                    add(box(sw, sh, 0.024, dcol, center=(wx + off, max(sh * 0.5, wy - (di % 2) * 0.18), wz)))
                    add(box(sw * 1.4, 0.14, 0.022, blood, center=(wx + off * 0.7, wy + span_h * 0.28 - (di % 3) * 0.16, wz)))

        # Hanging rusted ceiling hooks & blood-stained chains (kept >= 2.65 m clear!)
        for hx, hy, hz in GORE_DRIP_ANCHORS[2:]:
            add(box(0.04, CEIL_Y - (hy - 0.72), 0.04, rust, center=(hx, (CEIL_Y + hy - 0.72) * 0.5, hz)))
            add(box(0.16, 0.05, 0.05, blood_d, center=(hx + 0.05, hy - 0.74, hz)))
            add(box(0.05, 0.18, 0.05, blood_wet, center=(hx + 0.11, hy - 0.68, hz)))

        # Smeared wall handprints (palm blotch + 4 vertical finger smears)
        for hx, hy, hz in (
            (2.86, 1.28, -20.20),    # Intake west wall
            (8.34, 1.24, -17.42),    # Security pillar (facing -X)
            (19.56, 1.22, -8.95),    # Vault archway south jamb (facing -X)
            (19.56, 1.28, -15.65),   # Security NE hide alcove (facing -X)
            (39.14, 1.16, -4.55),    # Vault NE dead-end corner (facing -X)
            (39.14, 1.32, -22.95),   # Loading Bay exit wall (facing -X)
        ):
            add(box(0.025, 0.12, 0.11, blood_wet, center=(hx, hy, hz)))
            for fi, fz in enumerate((-0.055, -0.02, 0.015, 0.05)):
                fh = 0.12 + (fi % 2) * 0.035
                add(box(0.025, fh, 0.019, blood_d, center=(hx, hy + 0.095 + fh * 0.35, hz + fz)))

        # Scattered fallen blank Y-6 record sheets (deterministic, flat on floor, some blood-soaked)
        sheets_m = Mesh()
        sheet_zones = (
            (14.0, 17.5, -23.6, -20.6, 6),   # Around Security desk
            (11.4, 18.4, -7.8, -4.1, 6),     # Archive Stacks floor
            (22.6, 36.2, -10.5, -4.4, 8),    # Vault 114 hallway & corner
            (33.4, 36.9, -24.5, -21.8, 3),   # Loading Bay exit scatter
        )
        si = 0
        for x0, x1, z0, z1, count in sheet_zones:
            for _ in range(count):
                sx = rng.uniform(x0, x1)
                sz = rng.uniform(z0, z1)
                # Keep sheets off solid pillar (11,2)
                if 30.6 <= sx <= 33.8 and -8.6 <= sz <= -5.4:
                    continue
                syaw = rng.uniform(-180.0, 180.0)
                scol = ivory if si % 2 == 0 else cream
                _flat_sheet(sheets_m, sx, sz, 0.022 + (si % 6) * 0.0004,
                            0.25, 0.33, syaw, scol, ink_col=ink, layer=1)
                if si % 3 == 0:
                    _flat_sheet(sheets_m, sx + 0.03, sz - 0.02, 0.0246 + (si % 6) * 0.0004,
                                0.14, 0.17, syaw + 24.0, blood_wet, layer=1)
                si += 1
        add(sheets_m)

    def build_static_mesh(self, *, detailed=True):
        """Build the complete architectural 4-zone Depot 114 static ``Mesh``."""
        m = Mesh()
        add = m.add
        rng = random.Random(114)
        floor_c = tex("concrete", like=(52, 56, 62))
        wall_c = tex("concrete", like=(44, 46, 50))
        plinth_c = tex("concrete", like=(28, 30, 34))
        brick_c = tex("brick", like=(50, 40, 38))
        ceil_c = tex("concrete", like=(20, 22, 26))
        steel_c = tex("steel", like=(36, 39, 44))
        crate_c = tex("crate", like=(72, 56, 40))

        # Dark damp concrete floor + subdivided ceiling underside (prevents near-clip straddle)
        add(quad_xz(0.0, -MAP_H_M, MAP_W_M, 0.0, 0.0, floor_c, layer=0, seg=2.8))
        add(box(MAP_W_M, 0.24, MAP_H_M, ceil_c,
                center=(MAP_W_M * 0.5, CEIL_Y + 0.12, -MAP_H_M * 0.5),
                skip=("top", "left", "right", "front", "back"), seg=5.6))

        # Worn dark olive-grey linoleum floor tiles in Security Post (matches surface_material=="tile")
        for tx in range(12, 18, 2):
            for tz in range(-23, -18, 2):
                tc = (40, 44, 40) if ((tx + tz) // 2) % 2 == 0 else (33, 36, 34)
                add(quad_xz(float(tx), float(tz), float(tx + 2), float(tz + 2), 0.010, tc, layer=1))

        # Grated drainage channels along Intake spine, Vault chute & cold-pipe trench
        grate_c = tex("metal_rib", like=(34, 38, 42))
        add(quad_xz(3.85, -24.5, 4.55, -5.8, 0.012, grate_c, layer=1, seg=1.4))
        add(quad_xz(23.5, -18.0, 24.4, -9.8, 0.012, grate_c, layer=1, seg=1.4))
        add(quad_xz(33.2, -10.8, 34.0, -6.2, 0.012, grate_c, layer=1, seg=1.4))

        # Wet standing puddles under leaking pipes & shutter seepage (matches surface_material=="wet")
        for px0, pz0, px1, pz1 in (
            (3.15, -21.5, 5.85, -17.9),
            (5.70, -6.1, 8.50, -3.6),
            (18.70, -8.0, 21.70, -5.9),
            (27.60, -11.0, 31.30, -8.4),
            (32.30, -24.9, 38.85, -20.8),
        ):
            add(quad_xz(px0, pz0, px1, pz1, 0.014, (20, 24, 30), layer=1))

        # Structural walls from the 10x15 level grid with soot plinths & upper lintel trim
        for ty, row in enumerate(self.grid):
            for tx, ch in enumerate(row):
                x0 = tx * TILE_M
                z0 = -(ty + 1) * TILE_M
                cx = x0 + TILE_M * 0.5
                cz = z0 + TILE_M * 0.5
                if ch == "#":
                    wcol = brick_c if (tx <= 6 and ty in (2, 3)) else wall_c
                    add(box(TILE_M, WALL_H, TILE_M, wcol, center=(cx, WALL_H * 0.5, cz)))
                    add(box(TILE_M + 0.06, 0.44, TILE_M + 0.06, plinth_c, center=(cx, 0.22, cz)))
                    add(box(TILE_M + 0.06, 0.22, TILE_M + 0.06, (26, 28, 32), center=(cx, WALL_H - 0.11, cz)))
                elif ch == "=":
                    # East Loading Bay cracked roller shutter & faded hazard threshold
                    add(quad_xz(x0 + 0.08, z0 + 0.08, x0 + TILE_M - 0.08, z0 + TILE_M - 0.08,
                                0.015, (22, 54, 34), layer=1))
                    for si in range(5):
                        sx = x0 + 0.16 + si * 0.50
                        add(quad_xz(sx, z0 + 0.10, sx + 0.26, z0 + 0.36, 0.020, (132, 98, 36), layer=1))
                    ex = x0 + TILE_M - 0.08
                    add(box(0.18, 2.05, TILE_M - 0.14, tex("metal_rib", like=(46, 50, 56)),
                            center=(ex, 3.35, cz)))
                    # Cold bleak storm-blue exterior slit underneath cracked shutter
                    add(box(0.10, 2.15, TILE_M - 0.24, (44, 68, 108),
                            center=(ex + 0.06, 1.10, cz), emissive=True))
                    # Muted emerald EXIT bulkhead beacon (readable cue without blowout)
                    add(box(0.16, 0.26, 1.06, (42, 148, 78),
                            center=(ex - 0.12, 2.52, cz), emissive=True))

        # Overhead ceiling I-beams spanning the depot
        for bx in (5.6, 12.6, 19.6, 26.6, 33.6):
            add(box(0.34, 0.44, MAP_H_M - 2.0 * TILE_M, steel_c,
                    center=(bx, WALL_H - 0.22, -MAP_H_M * 0.5)))

        # High barred clerestory slits along the north wall (cold moonlight whisper)
        for wx in (4.2, 12.6, 26.6, 35.0):
            add(box(1.9, 0.58, 0.12, (58, 76, 108), center=(wx, 3.65, -TILE_M - 0.04), emissive=True))
            for bx in (-0.55, 0.0, 0.55):
                add(box(0.06, 0.60, 0.16, (22, 24, 28), center=(wx + bx, 3.65, -TILE_M - 0.06)))

        # Overhead caged lamp fixtures matching LAMP_PROFILES (no glaring neon blobs)
        tube_spec = {
            "dead": ((18, 20, 22), False),
            "flicker": ((148, 108, 56), True),
            "dim_sodium": ((172, 126, 62), True),
            "cold_vault": ((148, 162, 168), True),
        }
        for i, (lx, ly, lz, _ph) in enumerate(LAMPS):
            prof = LAMP_PROFILES[i] if i < len(LAMP_PROFILES) else "dead"
            tcol, tem = tube_spec.get(prof, ((18, 20, 22), False))
            add(box(0.05, CEIL_Y - ly, 0.05, steel_c, center=(lx, (CEIL_Y + ly) * 0.5, lz)))
            add(box(0.80, 0.14, 0.46, (28, 30, 34), center=(lx, ly + 0.08, lz)))
            add(box(0.62, 0.06, 0.26, tcol, center=(lx, ly - 0.02, lz), emissive=tem))
            for gx in (-0.28, 0.0, 0.28):
                add(box(0.03, 0.10, 0.34, (38, 40, 44), center=(lx + gx, ly - 0.03, lz)))

        # Zone 1: SW Security Post Desk (Zarya PK-86 + dim CRT + rotary telephone)
        add(_proc_desk_workstation(DESK_POS, detailed=detailed))

        # Zone 2: NW Archive Stacks shelving (hug walls, keep walkways wide open)
        add(_proc_shelf(3.25, -4.4, w=2.2, yaw=90.0))
        add(_proc_shelf(11.6, -3.25, w=2.6, yaw=0.0))
        add(_proc_shelf(16.2, -3.25, w=2.6, yaw=0.0))
        add(box(1.06, 0.96, 1.06, crate_c, center=(4.15 * TILE_M, 0.48, -3.55 * TILE_M)))

        # Zone 3: Vault 114 industrial shelves & flaking mustard floor box around crate
        cx, _cy, cz = self.crate_pos
        haz_c = (112, 86, 36)
        add(quad_xz(cx - 1.25, cz - 1.05, cx + 1.25, cz - 0.96, 0.017, haz_c, layer=1))
        add(quad_xz(cx - 1.25, cz + 0.96, cx + 1.25, cz + 1.05, 0.017, haz_c, layer=1))
        add(quad_xz(cx - 1.25, cz - 1.05, cx - 1.16, cz + 1.05, 0.017, haz_c, layer=1))
        add(quad_xz(cx + 1.16, cz - 1.05, cx + 1.25, cz + 1.05, 0.017, haz_c, layer=1))
        add(_proc_shelf(27.2, -3.25, w=2.4, yaw=0.0))
        add(_proc_shelf(38.6, -6.5, w=2.6, yaw=90.0))

        # Zone 4: East Loading Bay parked KRAP van + cover crate
        van_m = (load_prop_mesh("krap_van", target_h=2.25, yaw=0.0,
                                pos=VAN_POS, align_long_x=True, tint_mul=0.72)
                 if detailed else None)
        add(van_m if van_m is not None else _proc_van(VAN_POS, yaw=0.0))
        add(box(1.06, 0.96, 1.06, crate_c, center=(10.25 * TILE_M, 0.48, -6.55 * TILE_M)))

        # Oil drums clustered in corners (weathered & darker)
        barrel_spots = (
            (3.45, -24.4), (4.15, -24.6),
            (18.6, -14.6), (18.9, -15.3),
            (37.6, -11.4), (38.3, -11.6),
            (26.2, -24.4), (26.9, -24.6),
        )
        for i, (bx, bz) in enumerate(barrel_spots):
            bm = (load_prop_mesh("barrel", target_h=0.92, yaw=i * 37.0, pos=(bx, 0.0, bz), tint_mul=0.76)
                  if detailed else None)
            if bm is not None:
                add(bm)
            else:
                add(_proc_barrel(bx, bz, col=(44, 48, 52) if i % 2 == 0 else (58, 40, 34)))

        self._add_horror_dressing(add, rng)
        return m
