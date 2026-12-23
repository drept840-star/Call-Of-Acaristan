"""Mission 6 train shootout - reactive props, atmospheric theater and cover HUD.

Split out of ``train3d.py`` so the interactive shootout stays modular and every
sprite emitted on ``GLRenderer`` stays 100% GPU-native (``_gl_surf`` /
``_gl_lines`` / ``_gl_spec`` / ``add_line3d`` / ``add_dynamic``, zero
``cpu_items`` readback stalls) while keeping full ``SoftwareRenderer`` parity.
"""
import math

import pygame

from core.config import HEIGHT, WIDTH, font_terminal_small
from cutscenes import fire3d as _fire3d
from cutscenes import m6fx3d as _fx
from cutscenes import m6world3d as _w
from engine3d import Mesh, box, clamp, disc_xz, m_apply, rot_y, tex

from . import hud3d as _hud
from . import palette3d as P

_SLOT_GROUND = 0.58
_SNOW = (176, 186, 202)

# Three red fuel barrels tucked along Guard advance lanes (clear of Volkov's
# z=6.9 run and all platform crates).
FUEL_DRUMS = (
    {"id": 0, "pos": (2.5, _SLOT_GROUND, 3.65), "r": 0.42, "h": 0.94, "blast_r": 5.2},
    {"id": 1, "pos": (8.3, _SLOT_GROUND, 3.55), "r": 0.42, "h": 0.94, "blast_r": 5.2},
    {"id": 2, "pos": (16.1, _SLOT_GROUND, 4.85), "r": 0.42, "h": 0.94, "blast_r": 5.5},
)

# Shootable overhead streetlamps and canopy fixtures.
SHOOTABLE_LAMPS = (
    {"id": "street_0", "pos": (-10.0, 3.56 + _SLOT_GROUND, 6.95), "r": 0.48},
    {"id": "street_1", "pos": (0.0, 3.56 + _SLOT_GROUND, 6.95), "r": 0.48},
    {"id": "street_2", "pos": (10.0, 3.56 + _SLOT_GROUND, 6.95), "r": 0.48},
    {"id": "canopy_0", "pos": (-8.0, 3.45, 8.55), "r": 0.42},
    {"id": "canopy_1", "pos": (0.0, 3.45, 8.55), "r": 0.42},
    {"id": "canopy_2", "pos": (8.0, 3.45, 8.55), "r": 0.42},
)

# Setpiece timestamps (seconds into the 33 s fight).
FLARE_AT = 10.8
FLARE_DUR = 13.5
SEARCHLIGHT_AT = 12.6
HORN_AT = 22.2
STEAM_AT = (22.6, 27.6)

# Biribel's personal foreground cover barricade: centered 1.55 m ahead of
# PLAYER_POS along BASE_YAW=68 deg, oriented along cam_right via rot_y(112).
# Top sits at y=1.54 m (standing eye 2.24 m shoots cleanly over; crouched eye
# 1.48 m tucks safely behind the snowy timber/sandbag crest).
COVER_CENTER = (-11.56, _SLOT_GROUND, 6.22)
COVER_YAW = 112.0
COVER_TOP_Y = 1.54

_MESH_CACHE = {}


def _smooth(a, b, x):
    x = clamp((x - a) / float(max(1e-6, b - a)), 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def _ray_sphere(origin, d, centre, radius):
    ox = origin[0] - centre[0]
    oy = origin[1] - centre[1]
    oz = origin[2] - centre[2]
    b = ox * d[0] + oy * d[1] + oz * d[2]
    c = ox * ox + oy * oy + oz * oz - radius * radius
    disc = b * b - c
    if disc < 0.0:
        return None
    s = math.sqrt(disc)
    hit = -b - s
    if hit < 0.0:
        hit = -b + s
    return hit if hit > 0.0 else None


def _hash01(seed, k):
    h = math.sin(seed * 12.9898 + k * 78.233) * 43758.5453
    return h - math.floor(h)


def _scale_mesh(mesh, sx, sy, sz):
    out = Mesh()
    out.verts = [(v[0] * sx, v[1] * sy, v[2] * sz) for v in mesh.verts]
    out.faces = list(mesh.faces)
    return out


def fuel_drum_mesh(wrecked=False):
    """Weathered Soviet crimson fuel drum (uses ``barrel.mesh.json`` when present)."""
    key = "drum_wreck" if wrecked else "drum_intact"
    cached = _MESH_CACHE.get(key)
    if cached is not None:
        return cached

    m = Mesh()
    base = None
    try:
        from game import scenery3d as _sc
        base = _sc.prop("barrel", None)
    except Exception:
        base = None

    if base is not None and base.verts and base.faces:
        if wrecked:
            scaled = _scale_mesh(base, 0.96, 0.42, 0.96)
            recol = []
            for f in scaled.faces:
                idx = f[0]
                cy = sum(scaled.verts[i][1] for i in idx) / len(idx)
                col = (26, 22, 22) if cy < 0.28 else (48, 28, 22)
                recol.append((idx, col, f[2], f[3], f[4]))
            scaled.faces = recol
            m.add(scaled)
            m.add(box(0.36, 0.06, 0.36, (186, 56, 20), center=(0.0, 0.36, 0.0),
                      emissive=True))
        else:
            scaled = _scale_mesh(base, 0.94, 1.00, 0.94)
            recol = []
            for f in scaled.faces:
                idx = f[0]
                cy = sum(scaled.verts[i][1] for i in idx) / len(idx)
                if 0.42 <= cy <= 0.56:
                    col = (212, 172, 66)        # hazard yellow band
                elif cy < 0.08 or cy > 0.86 or 0.26 <= cy <= 0.32 or 0.64 <= cy <= 0.70:
                    col = (56, 60, 66)          # rolled steel chimes
                else:
                    col = (168, 38, 32)         # weathered industrial crimson
                recol.append((idx, col, f[2], f[3], f[4]))
            scaled.faces = recol
            m.add(scaled)
            m.add(box(0.46, 0.03, 0.46, _SNOW, center=(0.0, 0.94, 0.0)))
    else:
        if wrecked:
            m.add(box(0.62, 0.38, 0.62, tex("rust", like=(34, 24, 22), tint=True),
                      center=(0.0, 0.19, 0.0)))
            m.add(box(0.34, 0.05, 0.34, (192, 62, 22), center=(0.0, 0.39, 0.0),
                      emissive=True))
        else:
            body_col = tex("rust", like=(164, 38, 32), tint=True)
            m.add(box(0.56, 0.92, 0.56, body_col, center=(0.0, 0.46, 0.0), seg=2))
            m.add(box(0.59, 0.14, 0.59, (212, 172, 66), center=(0.0, 0.48, 0.0)))
            for ry in (0.06, 0.30, 0.66, 0.88):
                m.add(box(0.60, 0.05, 0.60, (58, 62, 68), center=(0.0, ry, 0.0)))
            m.add(box(0.48, 0.03, 0.48, _SNOW, center=(0.0, 0.935, 0.0)))

    _MESH_CACHE[key] = m
    return m


def draw_cover_barricade(add):
    """Textured timber-and-sandbag cover right in front of Biribel's post.

    Sits cleanly between ``y = 0.58`` and ``y = 1.54`` so standing fire clears
    it completely while ducking drops the eye behind the sandbag lip.
    """
    local = Mesh()
    la = local.add
    wood = tex("crate", like=(62, 48, 36), tint=True)
    wood_hi = tex("crate", like=(78, 62, 46), tint=True)
    steel = tex("steel", like=(46, 50, 56), tint=True)
    bag_a = tex("concrete", like=(98, 92, 76), tint=True)
    bag_b = tex("concrete", like=(84, 78, 64), tint=True)
    snow = tex("snow", like=_SNOW)

    # Low wooden cargo pallets + heavy supply chest forming the spine
    la(box(3.15, 0.10, 0.66, (34, 28, 22), center=(0.15, 0.05, 0.0)))
    la(box(1.38, 0.68, 0.58, wood, center=(-0.62, 0.44, 0.0), seg=2))
    la(box(1.42, 0.07, 0.62, steel, center=(-0.62, 0.44, 0.0)))
    la(box(1.42, 0.07, 0.62, wood_hi, center=(-0.62, 0.77, 0.0)))

    la(box(1.26, 0.64, 0.56, tex("crate", like=(48, 54, 44), tint=True),
           center=(0.92, 0.42, 0.02), seg=2))
    la(box(1.30, 0.07, 0.60, steel, center=(0.92, 0.44, 0.02)))
    la(box(1.30, 0.07, 0.60, (66, 72, 60), center=(0.92, 0.74, 0.02)))

    # Stacked burlap sandbags along the top rim (leaving a subtle sight notch)
    bags = (
        (-1.12, 0.87, 0.02, 0.48, 0.17, 0.34, bag_a),
        (-0.62, 0.87, -0.02, 0.50, 0.18, 0.34, bag_b),
        (-0.14, 0.86, 0.03, 0.46, 0.16, 0.32, bag_a),
        (0.48, 0.85, 0.01, 0.50, 0.16, 0.34, bag_b),
        (0.98, 0.86, 0.03, 0.50, 0.18, 0.34, bag_a),
        (1.46, 0.85, -0.02, 0.44, 0.16, 0.32, bag_b),
    )
    for bx, by, bz, bw, bh, bd, col in bags:
        la(box(bw, bh, bd, col, center=(bx, by, bz)))
        la(box(bw * 0.86, 0.025, bd * 0.78, snow,
               center=(bx, by + bh * 0.5 + 0.012, bz)))

    # Steel spare ammo case tucked on the inside shelf (visible when ducking)
    la(box(0.42, 0.24, 0.24, (44, 52, 42), center=(0.16, 0.22, -0.18)))
    la(box(0.44, 0.04, 0.26, steel, center=(0.16, 0.34, -0.18)))

    add(local, rot_y(COVER_YAW), COVER_CENTER)


def truck_mesh_detailed(half_l=3.2, bed_y=1.12):
    """Detailed textured Guard troop truck (exact ``TRUCK_HALF_L`` / ``TRUCK_BED_Y``)."""
    cached = _MESH_CACHE.get("truck_detailed")
    if cached is not None:
        return cached
    m = Mesh()
    add = m.add
    olive = tex("steel", like=(46, 54, 42), tint=True)
    olive_hi = tex("steel", like=(58, 66, 52), tint=True)
    dark = tex("rust", like=(24, 26, 28), tint=True)
    canvas = tex("metal_rib", like=(78, 82, 64), tint=True)
    canvas_rib = (56, 60, 48)
    rubber = (18, 19, 22)
    snow = tex("snow", like=_SNOW)
    L = half_l

    # Heavy ladder chassis + mudguards + 6 dual-tread wheels with rims
    add(box(2.16, 0.30, 2 * L, dark, center=(0.0, 0.78, 0.0), seg=3))
    for wz in (-L + 0.92, -L + 1.98, L - 1.02):
        for side in (-1, 1):
            add(box(0.36, 0.94, 0.94, rubber, center=(side * 0.98, 0.47, wz)))
            add(box(0.40, 0.42, 0.42, (62, 66, 62), center=(side * 0.98, 0.47, wz)))
            add(box(0.42, 0.08, 1.08, dark, center=(side * 0.98, 0.98, wz)))

    # Armoured Soviet-style cab, hood, slatted radiator grille, bumper & mirrors
    add(box(2.22, 1.50, 1.72, olive, center=(0.0, 1.68, L - 1.15), seg=2))
    add(box(2.08, 0.84, 0.68, olive_hi, center=(0.0, 1.35, L - 0.26), seg=2))
    # Recessed windshield + subtle warm-green instrument glow inside cab
    add(box(1.94, 0.58, 0.06, (20, 24, 30), center=(0.0, 2.04, L - 0.28)))
    add(box(1.80, 0.46, 0.03, (34, 48, 58), center=(0.0, 2.04, L - 0.26)))
    add(box(0.06, 0.52, 0.06, dark, center=(0.0, 2.04, L - 0.25)))
    add(box(0.60, 0.08, 0.04, (92, 178, 122), center=(-0.38, 1.84, L - 0.29),
            emissive=True))
    # Radiator slats & reinforced steel bumper
    add(box(1.56, 0.54, 0.08, (20, 22, 24), center=(0.0, 1.26, L + 0.07)))
    for gy in (1.10, 1.22, 1.34, 1.44):
        add(box(1.44, 0.035, 0.10, (54, 58, 56), center=(0.0, gy, L + 0.09)))
    add(box(2.38, 0.22, 0.18, dark, center=(0.0, 0.86, L + 0.10)))
    for side in (-1, 1):
        # Side mirrors & steel headlight housings
        add(box(0.06, 0.34, 0.14, dark, center=(side * 1.22, 1.98, L - 0.56)))
        add(box(0.34, 0.24, 0.10, dark, center=(side * 0.72, 1.20, L + 0.05)))
        add(box(0.18, 0.12, 0.05, (218, 42, 32),
                center=(side * 0.95, 0.95, -L - 0.02), emissive=True))

    # Cargo bed + ribbed canvas canopy + wooden side-slats + snow cap
    bed_d = 2 * L - 2.1
    bed_z = -L + bed_d * 0.5
    add(box(2.32, 0.14, bed_d, dark, center=(0.0, bed_y - 0.07, bed_z)))
    add(box(2.36, 0.56, bed_d - 0.08, olive,
            center=(0.0, bed_y + 0.28, bed_z + 0.04), seg=3))
    add(box(2.34, 1.56, bed_d - 0.22, canvas,
            center=(0.0, bed_y + 0.80, bed_z + 0.10), seg=3))
    # Structural canvas bows
    for bi in range(4):
        bz = bed_z - (bed_d * 0.36) + bi * (bed_d * 0.24)
        add(box(2.40, 1.58, 0.07, canvas_rib, center=(0.0, bed_y + 0.81, bz)))
    # Snow on canvas & cab roof
    add(box(2.22, 0.05, bed_d - 0.36, snow,
            center=(0.0, bed_y + 1.60, bed_z + 0.10), seg=3))
    add(box(2.04, 0.05, 1.50, snow, center=(0.0, 2.46, L - 1.15)))
    # Amber roof beacon housing
    add(box(0.22, 0.18, 0.22, (238, 162, 54),
            center=(0.68, bed_y + 1.68, -L + 0.45), emissive=True))

    _MESH_CACHE["truck_detailed"] = m
    return m


class TrainCombatProps:
    """Reactive setpiece props, flare, searchlight, steam and cover impacts."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.drums = [dict(d, alive=True, blown_t=-9.0) for d in FUEL_DRUMS]
        self.broken_lamps = set()
        self.broken_headlights = set()   # -1 (left) / +1 (right)
        self.cover_hits = []             # (t0, pos, seed)
        self.lamp_sparks = []            # (t0, pos, seed)
        self.volkov_impacts = []         # (t0, pos, seed)
        self.flare_t0 = -9.0
        self.horn_fired = False
        self.steam_fired = set()
        self.searchlight_on = False
        self.drums_blown = 0

    def update(self, t, dt, audio_obj=None, shot_at=33.0):
        if t < shot_at:
            if self.flare_t0 < 0.0 and t >= FLARE_AT:
                self.flare_t0 = t
                if audio_obj is not None:
                    audio_obj.flare_pop()
            self.searchlight_on = (t >= SEARCHLIGHT_AT)
            if not self.horn_fired and t >= HORN_AT:
                self.horn_fired = True
                if audio_obj is not None:
                    audio_obj.train_horn()
            for idx, st in enumerate(STEAM_AT):
                if idx not in self.steam_fired and t >= st:
                    self.steam_fired.add(idx)
                    if audio_obj is not None:
                        audio_obj.steam_hiss()
        else:
            self.searchlight_on = False

        self.cover_hits = [x for x in self.cover_hits if t - x[0] < 0.55]
        self.lamp_sparks = [x for x in self.lamp_sparks if t - x[0] < 0.70]
        self.volkov_impacts = [x for x in self.volkov_impacts if t - x[0] < 0.55]

    def add_cover_hit(self, t, pos, seed):
        self.cover_hits.append((t, pos, seed))

    def add_volkov_impact(self, t, pos, seed):
        self.volkov_impacts.append((t, pos, seed))

    def try_hit(self, t, eye, fwd, max_dist, guards, audio_obj,
                truck_x, truck_z, truck_half_l, on_guard_damage):
        """Raycast drums, platform lamps, and truck headlights.

        Returns ``(hit_dist, hit_pos, kind)`` or ``None`` if nothing closer than
        ``max_dist`` was struck.
        """
        best = None

        # 1. Fuel drums (highest gameplay value)
        for d in self.drums:
            if not d["alive"]:
                continue
            bx, by, bz = d["pos"]
            hit = _ray_sphere(eye, fwd, (bx, by + d["h"] * 0.50, bz), d["r"] * 1.32)
            if hit is not None and hit < max_dist and (best is None or hit < best[0]):
                best = (hit, "drum", d)

        # 2. Platform streetlamps & canopy fixtures
        for lm in SHOOTABLE_LAMPS:
            if lm["id"] in self.broken_lamps:
                continue
            hit = _ray_sphere(eye, fwd, lm["pos"], lm["r"])
            if hit is not None and hit < max_dist and (best is None or hit < best[0]):
                best = (hit, "lamp", lm)

        # 3. Troop truck headlights
        front_z = truck_z + truck_half_l + 0.08
        for side in (-1, 1):
            if side in self.broken_headlights:
                continue
            hp = (truck_x + side * 0.72, 1.20, front_z)
            hit = _ray_sphere(eye, fwd, hp, 0.36)
            if hit is not None and hit < max_dist and (best is None or hit < best[0]):
                best = (hit, "headlight", (side, hp))

        if best is None:
            return None

        dist, kind, obj = best
        pos = (eye[0] + fwd[0] * dist,
               eye[1] + fwd[1] * dist,
               eye[2] + fwd[2] * dist)

        if kind == "drum":
            self._detonate_drum(t, obj, guards, audio_obj, on_guard_damage)
            return dist, (obj["pos"][0], obj["pos"][1] + 0.55, obj["pos"][2]), "drum"

        if kind == "lamp":
            self.broken_lamps.add(obj["id"])
            self.lamp_sparks.append((t, obj["pos"], int(t * 131) & 0xFFF))
            if audio_obj is not None:
                audio_obj.glass_pop()
            return dist, obj["pos"], "lamp"

        side, hp = obj
        self.broken_headlights.add(side)
        self.lamp_sparks.append((t, hp, int(t * 157) & 0xFFF))
        if audio_obj is not None:
            audio_obj.glass_pop()
        return dist, hp, "headlight"

    def _detonate_drum(self, t, drum, guards, audio_obj, on_guard_damage):
        drum["alive"] = False
        drum["blown_t"] = t
        self.drums_blown += 1
        bx, by, bz = drum["pos"]
        blast_r = float(drum["blast_r"])
        if audio_obj is not None:
            audio_obj.barrel_boom()
        for g in guards:
            if not (g.get("active") and g.get("alive")) or g.get("hidden"):
                continue
            gx, gy, gz = g["pos"]
            d = math.hypot(gx - bx, gz - bz)
            if d > blast_r:
                continue
            # Lethal inside 3.4 m, heavy splash + stagger out to blast_r
            dmg = 175.0 if d <= 3.4 else 120.0 * (1.0 - (d - 3.4) / max(0.5, blast_r - 3.4))
            dx, dz = gx - bx, gz - bz
            ln = math.hypot(dx, dz) or 1.0
            on_guard_damage(g, dmg, (dx / ln, dz / ln), explosive=True)

    # ── atmospheric actors: crimson flare & tower searchlight ──────────
    def flare_state(self, t):
        """Return ``(pos, intensity, age)`` for the Act II red signal flare, or None."""
        if self.flare_t0 < 0.0:
            return None
        age = t - self.flare_t0
        if age < 0.0 or age > FLARE_DUR:
            return None
        # Steep arc up in the first 1.5 s, then slow parachute descent drifting east
        if age < 1.5:
            u = age / 1.5
            eu = 1.0 - (1.0 - u) ** 2.6
            x = 7.2 - 1.6 * u
            y = 1.8 + 13.0 * eu
            z = 6.2 - 8.4 * u
        else:
            d = age - 1.5
            x = 5.6 + d * 0.28 + 0.55 * math.sin(d * 1.4)
            y = max(3.6, 14.8 - d * 0.72)
            z = -2.2 - d * 0.12 + 0.35 * math.cos(d * 1.1)
        flick = 0.86 + 0.14 * math.sin(age * 29.0) + 0.06 * math.sin(age * 61.0)
        fade = _smooth(0.0, 0.25, age) * (1.0 - _smooth(FLARE_DUR - 2.4, FLARE_DUR, age))
        return (x, y, z), clamp(fade * flick, 0.0, 1.15), age

    def searchlight_state(self, t, tower_eye, reduced_motion=False):
        """Return ``(origin, ground_target, intensity)`` while active, else None."""
        if not self.searchlight_on or t < SEARCHLIGHT_AT:
            return None
        age = t - SEARCHLIGHT_AT
        fade = _smooth(0.0, 0.55, age)
        # Slow menacing sweep across the platform from east toward mid-platform
        phase = 0.0 if reduced_motion else math.sin(age * 0.62)
        tx = 4.5 + 8.5 * phase
        tz = 4.6 + 1.4 * (0.0 if reduced_motion else math.cos(age * 0.45))
        return tower_eye, (tx, _SLOT_GROUND + 0.06, tz), fade

    # ── dynamic lighting & GL pools ────────────────────────────────────
    def extra_lights(self, t, flash_scale=1.0, tower_eye=None, reduced_motion=False):
        """Dynamic local lights (explosion flashes, burning drums, red flare, searchlight)."""
        out = []
        # 1. Fresh barrel blast flashes (highest priority)
        for d in self.drums:
            if d["alive"]:
                continue
            age = t - d["blown_t"]
            bx, by, bz = d["pos"]
            if 0.0 <= age < 0.45:
                k = (1.0 - age / 0.45) ** 1.4
                out.append({
                    "pos": (bx, by + 1.45, bz),
                    "color": (255, 178, 84),
                    "intensity": 3.4 * k * flash_scale,
                    "range": 14.0,
                })
            elif age >= 0.45:
                flick = 0.85 + 0.15 * math.sin(t * 17.0 + d["id"] * 2.3)
                out.append({
                    "pos": (bx, by + 1.15, bz),
                    "color": (255, 118, 42),
                    "intensity": 1.35 * flick,
                    "range": 8.5,
                })
        # 2. Crimson signal flare overhead
        fl = self.flare_state(t)
        if fl is not None:
            fpos, inten, _age = fl
            out.append({
                "pos": (fpos[0], min(fpos[1], 8.5), fpos[2] + 3.0),
                "color": (255, 62, 48),
                "intensity": 1.55 * inten,
                "range": 24.0,
            })
        # 3. Sweeping guard-tower shadow-casting searchlight
        if tower_eye is not None:
            sl = self.searchlight_state(t, tower_eye, reduced_motion=reduced_motion)
            if sl is not None:
                org, tgt, inten = sl
                dx, dy, dz = tgt[0] - org[0], tgt[1] - org[1], tgt[2] - org[2]
                dn = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
                out.append({
                    "pos": org, "color": (192, 218, 255),
                    "intensity": 1.85 * inten, "range": 38.0,
                    "kind": "spot", "dir": (dx / dn, dy / dn, dz / dn),
                    "cone": 0.86, "shadow": True,
                })
        return out

    def extra_pools(self, t, tower_eye, is_gl, reduced_motion=False):
        """Dynamic GL floor pools for burning drums, crimson flare and searchlight."""
        if not is_gl:
            return []
        out = []
        for d in self.drums:
            if d["alive"]:
                continue
            age = t - d["blown_t"]
            bx, by, bz = d["pos"]
            flick = 0.86 + 0.14 * math.sin(t * 15.0 + d["id"] * 1.9)
            if 0.0 <= age < 0.45:
                k = 1.0 - age / 0.45
                out.append({"pos": (bx, by + 0.3, bz), "range": 7.5,
                            "color": (255, 160, 64), "hot": (255, 232, 160),
                            "intensity": 1.45 * k})
            else:
                out.append({"pos": (bx, by + 0.25, bz), "range": 4.4,
                            "color": (255, 108, 36), "hot": (255, 190, 96),
                            "intensity": 0.72 * flick})
        fl = self.flare_state(t)
        if fl is not None:
            fpos, inten, _age = fl
            out.append({"pos": (fpos[0], _SLOT_GROUND + 0.2, 4.8), "range": 13.5,
                        "color": (236, 48, 42), "hot": (255, 112, 86),
                        "intensity": 0.48 * inten})
        sl = self.searchlight_state(t, tower_eye, reduced_motion=reduced_motion)
        if sl is not None:
            _org, tgt, inten = sl
            out.append({"pos": tgt, "range": 4.2,
                        "color": (172, 206, 255), "hot": (232, 242, 255),
                        "intensity": 0.88 * inten})
        return out

    # ── world drawing (GPU-safe sprites & geometry) ────────────────────
    def draw_world(self, r, t, tower_eye, train_offset=0.0,
                   quiet_vigil=False, reduced_motion=False, flash_scale=1.0):
        tm = t * 1000.0
        # 1. Fuel drums (intact or burning wrecks)
        for d in self.drums:
            bx, by, bz = d["pos"]
            mesh = fuel_drum_mesh(wrecked=not d["alive"])
            moved = Mesh()
            moved.verts = [(v[0] + bx, v[1] + by, v[2] + bz) for v in mesh.verts]
            moved.faces = list(mesh.faces)
            _w.add(r, moved)
            if not d["alive"]:
                age = t - d["blown_t"]
                if 0.0 <= age < 0.26:
                    r.add_sprite(
                        (bx, by + 0.9, bz),
                        _fx.flash(int(age * 1000), col=(255, 214, 132),
                                  radius_m=3.2 * flash_scale, dur_ms=260),
                        layer=_fx.FX_LAYER,
                    )
                if 0.0 <= age < 0.75:
                    r.add_sprite(
                        (bx, by + 0.65, bz),
                        _fx.sparks(71 + d["id"] * 19, int(age * 1000),
                                   col=(255, 186, 84), n=24, speed_m=5.8,
                                   dur_ms=720),
                        layer=_fx.FX_LAYER,
                    )
                # Simmer fire down gently during Volkov's quiet post-shot vigil
                heat = 0.48 if quiet_vigil else (
                    1.45 - 0.50 * _smooth(0.0, 0.75, age))
                size = 0.55 if quiet_vigil else (
                    1.65 - 0.72 * _smooth(0.0, 0.65, age))
                r.add_sprite(
                    (bx, by + 0.03, bz),
                    _fire3d.ember_bed_sprite(1.12, seed=81 + d["id"] * 7,
                                             t_ms=tm, heat=heat, squash=0.52),
                    layer=2, bias=-0.12,
                )
                _fire3d.emit_fire(
                    r, (bx, by + 0.24, bz), tm, seed=91 + d["id"] * 13,
                    size=size, heat=heat, smoky=True, embers=not quiet_vigil,
                    bed=False, glow=True, layer=2,
                )

        # 2. Crimson signal flare
        fl = self.flare_state(t)
        if fl is not None and not quiet_vigil:
            fpos, inten, age = fl
            _w.add(r, box(0.14, 0.24, 0.14, (255, 92, 68),
                          center=fpos, emissive=True))
            r.add_sprite(fpos, _fx.glow((255, 58, 42), 2.1, tm, flicker=0.14,
                                        seed=311, intensity=1.15 * inten),
                         layer=_fx.FX_LAYER)
            r.add_sprite(fpos, _fx.glow((255, 224, 196), 0.52, tm, flicker=0.08,
                                        seed=312, intensity=1.0 * inten),
                         layer=_fx.FX_LAYER)
            r.add_sprite(
                (fpos[0], fpos[1] + 0.25, fpos[2]),
                _fire3d.emit_smoke(tm, seed=315, size_m=1.15, heat=0.75 * inten,
                                   compact=True, shade_col=(118, 46, 44)),
                layer=2,
            )

        # 3. Signal tower searchlight sweep (foreshadows Ucilev's perch)
        sl = self.searchlight_state(t, tower_eye, reduced_motion=reduced_motion)
        if sl is not None and not quiet_vigil:
            org, tgt, inten = sl
            r.add_sprite(org, _fx.glow((196, 224, 255), 1.45, tm, flicker=0.05,
                                       seed=330, intensity=0.95 * inten),
                         layer=_fx.FX_LAYER)
            # Subtle volumetric beam threads fanning from tower to ground spot
            for off_x, off_z, col in (
                (0.0, 0.0, (176, 208, 248)),
                (-0.95, 0.35, (112, 146, 192)),
                (0.95, -0.35, (112, 146, 192)),
            ):
                r.add_line3d(org, (tgt[0] + off_x, tgt[1], tgt[2] + off_z),
                             col, 1, layer=5)
            r.add_sprite((tgt[0], tgt[1] + 0.55, tgt[2]),
                         _fx.haze((176, 208, 248), 2.6, tm, seed=334,
                                  intensity=0.13 * inten),
                         layer=_fx.FX_LAYER)

        # 4. Act III carriage undercarriage steam vents (build boarding urgency)
        if t >= STEAM_AT[0] and not quiet_vigil:
            steam_k = _smooth(STEAM_AT[0], STEAM_AT[0] + 1.2, t)
            for si, sx in enumerate((5.2, 10.9, 15.8)):
                r.add_sprite(
                    (sx + train_offset, 0.32, -2.25),
                    _fire3d.emit_smoke(tm, seed=360 + si * 7, size_m=1.05,
                                       heat=0.52 * steam_k, compact=True,
                                       shade_col=(186, 198, 216)),
                    layer=2,
                )

        # 5. Cover-hit wood/snow splinters (when enemy bursts slam Biribel's cover)
        for t0, pos, seed in self.cover_hits:
            ms = int((t - t0) * 1000.0)
            if 0 <= ms < 520:
                r.add_sprite(pos, _fx.sparks(seed, ms, col=(204, 158, 98), n=12,
                                             speed_m=3.1, dur_ms=420),
                             layer=_fx.FX_LAYER)
                r.add_sprite(pos, _fx.dust_motes(ms, seed=seed + 3, count=10,
                                                 spread_m=(0.38, 0.30),
                                                 col=(198, 206, 218)),
                             layer=_fx.FX_LAYER)
                if ms < 70:
                    r.add_sprite(pos, _fx.flash(ms, col=(255, 210, 140),
                                                radius_m=0.22, dur_ms=70),
                                 layer=_fx.FX_LAYER)

        # 6. Shattered lamp / headlight electric sparks
        for t0, pos, seed in self.lamp_sparks:
            ms = int((t - t0) * 1000.0)
            if 0 <= ms < 680:
                r.add_sprite(pos, _fx.sparks(seed, ms, col=(220, 236, 255), n=18,
                                             speed_m=3.8, dur_ms=650),
                             layer=_fx.FX_LAYER)
                if ms < 90:
                    r.add_sprite(pos, _fx.flash(ms, col=(216, 234, 255),
                                                radius_m=0.45, dur_ms=90),
                                 layer=_fx.FX_LAYER)

        # 7. Enemy suppressing impacts chewing up Volkov's cover/snow
        for t0, pos, seed in self.volkov_impacts:
            ms = int((t - t0) * 1000.0)
            if 0 <= ms < 500:
                r.add_sprite(pos, _fx.sparks(seed, ms, col=(198, 156, 102), n=10,
                                             speed_m=2.6, dur_ms=400),
                             layer=_fx.FX_LAYER)
                r.add_sprite(pos, _fx.dust_motes(ms, seed=seed + 5, count=9,
                                                 spread_m=(0.35, 0.28),
                                                 col=(204, 212, 224)),
                             layer=_fx.FX_LAYER)

    # ── HUD readability extras (Volkov marker, boarding bar, cover cue) ──
    def draw_hud_extras(self, surface, r, t, vpos, v_pinned, v_progress,
                        crouch_k, shot_at=33.0):
        """In-world diamond tracker over Volkov (2-color palette)."""
        if t >= shot_at:
            return
        # World-space diamond tag over Volkov so you can track him in the snow
        try:
            proj = r.project((vpos[0], vpos[1] + 2.02, vpos[2]))
        except Exception:
            proj = None
        if proj is not None:
            sx, sy, depth = proj
            if depth > 0.5 and 24 <= sx <= WIDTH - 24 and 24 <= sy <= HEIGHT - 24:
                # Map from internal render buffer to screen coordinates
                bw = max(1, getattr(r, "w", WIDTH))
                bh = max(1, getattr(r, "h", HEIGHT))
                px = int(sx * (WIDTH / float(bw)))
                py = int(sy * (HEIGHT / float(bh)))
                pulse = 1.0 if not v_pinned else (0.55 + 0.45 * math.sin(t * 11.0))
                mcol = (
                    (int(224 * pulse), int(68 * pulse), int(58 * pulse))
                    if v_pinned else (232, 230, 220)
                )
                _hud.diamond(surface, px, py, mcol, size=5, width=2)
                lbl = "VOLKOV  [PINNED]" if v_pinned else "VOLKOV"
                _hud._text(surface, font_terminal_small, lbl, mcol,
                           (px, py - 10), anchor="midbottom")
