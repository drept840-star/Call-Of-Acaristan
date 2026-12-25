"""Mission 8 Revenge — visceral 3D blocky gore, shattered cranium, bone-locked
wounds, through-grate blood rain, ejected shells, and descent aftermath.

Pure ``engine3d`` + ``m6world3d``/``m6fx3d``/``route12`` (no ``ui/`` or
``src/engine/`` boundary crossings). Uses GPU-native ``ParticlePool``,
``DecalPool``, and ``r.add_dynamic`` so ``GLRenderer`` keeps full HDR bloom and
wet specular blood sheen, with depth-tested 3D mesh fallbacks on
``SoftwareRenderer``.
"""

import math
import random
import traceback

from cutscenes import m6world3d as _w
from engine3d import Mesh, box, clamp
from engine3d.core import m_apply, m_mul, rot_x, rot_y, rot_z
from engine3d.particles import (
    DKIND_BLOOD,
    PKIND_DEBRIS,
    PKIND_DUST,
    DecalPool,
    ParticlePool,
)

from . import route12 as S
from . import route12_props as P

VX, VY, VZ = S.VASILE_AT
CY, CZ = S.CATWALK_Y, S.CATWALK_Z
DECK_Z0 = CZ - S.DECK_D * 0.5 + 0.05
DECK_Z1 = CZ + S.DECK_D * 0.5 - 0.05
RAILS_Z = (CZ - S.DECK_D * 0.5 + 0.03, CZ + S.DECK_D * 0.5 - 0.03)     # south handrail, north handrail (west of the bay)
CELL = 0.045                                # blood is laid in the same pixels as the road's old stain

# Venous, drying at the edges; never neon
COL_CLOT = (17, 3, 4)
COL_DARK = (28, 3, 5)
COL_ART = (42, 4, 6)
COL_WET = (58, 5, 8)
COL_SOAK = (27, 12, 15)                     # cloth that has drunk it
COL_BONE = (212, 198, 176)
COL_BONE_SH = (178, 162, 140)
COL_COAT_TORN = (30, 38, 52)

_BOUNDS_CACHE = {}
_HEAD_CACHE = {}
_MESHES, _ROWS = {}, {}                     # blood shapes, and the same packed for the GPU
_STILL = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)
_SHELL_MESH = None
_LOGGED_ERR = False


def _log_once():
    global _LOGGED_ERR
    if not _LOGGED_ERR:
        _LOGGED_ERR = True
        traceback.print_exc()


def _rgb(c, fallback):
    try:
        return (int(c[0]), int(c[1]), int(c[2]))
    except Exception:
        return fallback


def _part_bounds(hum, key):
    ck = (id(hum), key)
    got = _BOUNDS_CACHE.get(ck)
    if got is not None and got[0] is hum:
        return got[1]
    verts, _faces = hum._parts[key]
    if not verts:
        b = (-0.12, 0.0, -0.12, 0.12, 0.26, 0.12)
    else:
        xs = [v[0] for v in verts]
        ys = [v[1] for v in verts]
        zs = [v[2] for v in verts]
        b = (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))
    if len(_BOUNDS_CACHE) > 64:
        _BOUNDS_CACHE.pop(next(iter(_BOUNDS_CACHE)))
    _BOUNDS_CACHE[ck] = (hum, b)
    return b


def _sample_head_colors(hum):
    """Read Vasile's exact skin and hair RGB directly from his head part."""
    skin, hair = (194, 152, 126), (42, 34, 30)
    try:
        verts, faces = hum._parts["head"]
        best_skin = -1.0
        best_hair = 999.0
        for f in faces:
            c = _rgb(f[1], None)
            if c is None:
                continue
            r, g, b = c
            if r > g > b and r > 110 and (r - b) > 20:
                score = r + 0.5 * g - b
                if score > best_skin:
                    best_skin = score
                    skin = c
            lum = 0.3 * r + 0.59 * g + 0.11 * b
            if 10 < lum < best_hair and (r - g) < 35:
                best_hair = lum
                hair = c
    except Exception:
        pass
    return skin, hair


def _shattered_head_mesh(bounds, skin, hair, variant="finisher"):
    """Sculpted blocky cranial devastation mesh in head-local coordinates.

    Local axes (verified at yaw=90): +Z face (east), -Z back of skull (west),
    +X Vasile's right temple (south, facing finisher/grate cameras), -X left
    temple (north), +Y up.
    """
    ck = (bounds, skin, hair, variant)
    got = _HEAD_CACHE.get(ck)
    if got is not None:
        return got

    x0, y0, z0, x1, y1, z1 = bounds
    W = max(0.16, x1 - x0)
    H = max(0.18, y1 - y0)
    D = max(0.16, z1 - z0)
    cx = 0.5 * (x0 + x1)
    cz = 0.5 * (z0 + z1)

    skin_blood = (
        int(clamp(skin[0] * 0.25, 0, 255)),
        int(clamp(skin[1] * 0.10, 0, 255)),
        int(clamp(skin[2] * 0.10, 0, 255)),
    )
    m = Mesh()

    if variant == "headshot":
        # Massive straight-on 12-gauge upper-cranium decimation: upper ~52%
        # sheared unevenly down to cheekbones & nose bridge, jagged pale skull
        # rim ringing a recessed stepped dark-crimson cranial basin.
        m.add(box(W * 0.94, H * 0.34, D * 0.88, skin_blood,
                  center=(cx, y0 + H * 0.17, cz + D * 0.02)))
        m.add(box(W * 0.38, H * 0.12, D * 0.12, (34, 4, 7),
                  center=(cx, y0 + H * 0.16, z1 - D * 0.03)))
        m.add(box(W * 0.84, H * 0.30, D * 0.36, hair,
                  center=(cx, y0 + H * 0.17, z0 + D * 0.20)))
        # Uneven cheekbone remnants
        m.add(box(W * 0.42, H * 0.16, D * 0.48, skin_blood,
                  center=(x0 + W * 0.22, y0 + H * 0.42, z1 - D * 0.26)))
        m.add(box(W * 0.36, H * 0.10, D * 0.40, skin_blood,
                  center=(x1 - W * 0.20, y0 + H * 0.38, z1 - D * 0.24)))
        # Stepped arterial cranial basin
        m.add(box(W * 0.72, H * 0.14, D * 0.66, COL_CLOT,
                  center=(cx, y0 + H * 0.39, cz)))
        m.add(box(W * 0.48, H * 0.12, D * 0.44, COL_ART,
                  center=(cx - W * 0.06, y0 + H * 0.46, cz + D * 0.04)))
        m.add(box(W * 0.34, H * 0.10, D * 0.34, COL_WET,
                  center=(cx + W * 0.08, y0 + H * 0.44, cz - D * 0.10)))
        m.add(box(W * 0.22, H * 0.08, D * 0.22, COL_DARK,
                  center=(cx - W * 0.14, y0 + H * 0.49, cz - D * 0.14)))
        # Jagged exposed pale skull rim splinters (high silhouette contrast)
        m.add(box(W * 0.28, H * 0.13, D * 0.09, COL_BONE,
                  center=(x0 + W * 0.24, y0 + H * 0.51, z1 - D * 0.08)))
        m.add(box(W * 0.24, H * 0.10, D * 0.09, COL_BONE,
                  center=(x1 - W * 0.22, y0 + H * 0.45, z1 - D * 0.10)))
        m.add(box(W * 0.09, H * 0.12, D * 0.40, COL_BONE_SH,
                  center=(x0 + W * 0.07, y0 + H * 0.45, cz - D * 0.05)))
        m.add(box(W * 0.30, H * 0.09, D * 0.09, COL_BONE_SH,
                  center=(cx + W * 0.12, y0 + H * 0.39, z0 + D * 0.12)))
        # Heavy blood sheets down jaw and cheeks
        m.add(box(W * 0.58, H * 0.26, 0.015, COL_WET,
                  center=(cx, y0 + H * 0.20, z1 + 0.005)))
        m.add(box(0.016, H * 0.24, D * 0.36, COL_DARK,
                  center=(x1 - W * 0.02, y0 + H * 0.20, cz + D * 0.02)))
        m.add(box(0.016, H * 0.22, D * 0.32, COL_ART,
                  center=(x0 + W * 0.02, y0 + H * 0.18, cz)))
    else:
        # Point-blank finisher: asymmetric right-temple (+X) -> back-left (-Z)
        # blowout so Vasile's lower jaw and left brow remain grimly recognizable
        # while the camera-facing right temple and back cranium cave wide open.
        m.add(box(W * 0.94, H * 0.34, D * 0.88, skin_blood,
                  center=(cx, y0 + H * 0.17, cz + D * 0.02)))
        m.add(box(W * 0.36, H * 0.11, D * 0.11, (34, 4, 7),
                  center=(cx + W * 0.04, y0 + H * 0.16, z1 - D * 0.03)))
        m.add(box(W * 0.16, H * 0.19, 0.014, COL_WET,
                  center=(cx + W * 0.10, y0 + H * 0.10, z1 + 0.005)))
        # Surviving left-front face, brow, and dead eye
        m.add(box(W * 0.54, H * 0.44, D * 0.56, skin,
                  center=(x0 + W * 0.27, y0 + H * 0.54, z1 - D * 0.28)))
        m.add(box(W * 0.24, H * 0.06, 0.012, hair,
                  center=(x0 + W * 0.27, y0 + H * 0.68, z1 + 0.004)))
        m.add(box(W * 0.17, H * 0.025, 0.012, (26, 16, 14),       # the lid, down
                  center=(x0 + W * 0.27, y0 + H * 0.56, z1 + 0.004)))
        m.add(box(W * 0.44, H * 0.20, D * 0.48, hair,
                  center=(x0 + W * 0.22, y0 + H * 0.84, z1 - D * 0.24)))
        m.add(box(W * 0.62, H * 0.26, D * 0.44, hair,
                  center=(x0 + W * 0.31, y0 + H * 0.22, z0 + D * 0.22)))
        # Caved-in dark arterial cavity on right temple (+X) & upper back (-Z)
        m.add(box(W * 0.46, H * 0.34, D * 0.46, COL_CLOT,
                  center=(cx + W * 0.06, y0 + H * 0.48, cz - D * 0.08)))
        m.add(box(W * 0.32, H * 0.24, D * 0.28, COL_ART,
                  center=(cx + W * 0.14, y0 + H * 0.42, cz + D * 0.08)))
        m.add(box(W * 0.28, H * 0.18, D * 0.30, COL_WET,
                  center=(cx - W * 0.02, y0 + H * 0.56, cz - D * 0.16)))
        m.add(box(W * 0.22, H * 0.14, D * 0.20, COL_ART,
                  center=(cx + W * 0.22, y0 + H * 0.34, cz - D * 0.12)))
        # Pale jagged skull fracture edges framing the cavity
        m.add(box(W * 0.10, H * 0.14, D * 0.38, COL_BONE,
                  center=(x1 - W * 0.06, y0 + H * 0.37, cz + D * 0.08)))
        m.add(box(W * 0.10, H * 0.32, D * 0.12, COL_BONE,
                  center=(cx + W * 0.04, y0 + H * 0.64, z1 - D * 0.08)))
        m.add(box(W * 0.22, H * 0.10, D * 0.14, COL_BONE_SH,
                  center=(x0 + W * 0.34, y0 + H * 0.76, cz - D * 0.04)))
        m.add(box(W * 0.24, H * 0.12, D * 0.09, COL_BONE_SH,
                  center=(cx + W * 0.12, y0 + H * 0.33, z0 + D * 0.12)))
        # Blood streaming down surviving right cheek/jaw
        m.add(box(0.016, H * 0.26, D * 0.28, COL_WET,
                  center=(x1 - W * 0.02, y0 + H * 0.19, cz + D * 0.06)))
        m.add(box(0.014, H * 0.18, D * 0.14, COL_DARK,
                  center=(x1 - W * 0.01, y0 + H * 0.09, cz + D * 0.14)))

    if len(_HEAD_CACHE) > 16:
        _HEAD_CACHE.clear()
    _HEAD_CACHE[ck] = m
    return m


def _shell_mesh():
    """Physical red-and-brass 12-gauge Fallow 12 spent hull."""
    global _SHELL_MESH
    if _SHELL_MESH is None:
        m = Mesh()
        m.add(box(0.020, 0.020, 0.050, (158, 22, 22), center=(0.0, 0.0, 0.008)))
        m.add(box(0.022, 0.022, 0.016, (214, 178, 76), center=(0.0, 0.0, -0.025)))
        m.add(box(0.015, 0.015, 0.006, (24, 22, 22), center=(0.0, 0.0, 0.034)))
        _SHELL_MESH = m
    return _SHELL_MESH


def _deck_z1(x):
    """How far north the floor goes at ``x``: the nest's bay is wider."""
    return S.NEST[3] - 0.08 if S.NEST[0] + 0.05 < x < S.NEST[2] - 0.05 else DECK_Z1


def _pool(rad_i, seed, deck, cx, cz):
    rng = random.Random(seed)
    rad = rad_i * 0.03
    waves = [(rng.uniform(0, math.tau), f, a) for f, a in ((2, 0.16), (3, 0.12), (5, 0.08), (9, 0.05))]
    m = Mesh()
    n = int(rad * 1.9 / CELL) + 1
    for j in range(-n, n + 1):
        run = None
        for i in range(-n, n + 2):
            x, z = i * CELL, j * CELL
            a, d = math.atan2(z, x), math.hypot(x * 0.78, z)
            u = d / (rad * (0.86 + sum(k * math.sin(a * f + p) for p, f, k in waves))) + ((i * 71 + j * 37 + seed) % 13 - 6) * 0.010
            tone = None if u >= 1.0 or (deck and not DECK_Z0 - 0.02 <= cz + z <= _deck_z1(cx + x)) else 0 if u > 0.86 else 1 if u > 0.42 else 2
            if run is not None and tone != run[1]:
                m.face([(cx + run[0] * CELL, 0.0, cz + z), (cx + run[0] * CELL, 0.0, cz + z + CELL), (cx + x, 0.0, cz + z + CELL), (cx + x, 0.0, cz + z)],
                       (COL_CLOT, COL_DARK, (34, 3, 5))[run[1]], 1, True)
                run = None
            if tone is not None and run is None:
                run = (i, tone)
    return m


def _draw_pool(r, cx, cz, rad, y, seed=0, deck=True):
    """Blood standing on steel (``deck``) or asphalt, creeping outward pixel by pixel."""
    args = (max(1, int(rad / 0.03)), int(seed), deck, round(cx, 2), round(cz, 2))
    _place(r, ("pool",) + args, lambda: _pool(*args), None, (0.0, y, 0.0))


def _draw_splatter(r, mode, has_finisher):
    _place(r, ("env", mode, has_finisher), lambda: _build_env_splatter(mode, has_finisher))


def _soak(w, h, rad_i, seed, shot):
    """Cloth soaking on a torso face ``w`` x ``h`` round a shot pattern at the origin:
    the stain creeps out and, faster, down.  ``shot`` adds the holes."""
    rng = random.Random(seed)
    m = Mesh()
    c = 0.022
    rad = rad_i * 0.012
    n, k = int(w / c / 2), int(h / c)
    for j in range(-k, k):
        run = None
        for i in range(-n, n + 1):
            y, x = j * c, i * c
            lane = 1.0 + 0.55 * math.sin(i * 1.9 + seed) * math.sin(i * 0.73)       # it runs in lanes, not in a curtain
            d = math.hypot(x, y / (2.3 * max(0.45, lane)) if y < 0 else y * 1.25) / max(0.01, rad) + rng.uniform(-0.09, 0.09)
            tone = None if d >= 1.0 or i == n or not -h * 0.56 < y < h * 0.44 else 0 if d > 0.72 else 1 if d > 0.34 else 2
            if run is not None and tone != run[1]:
                x0, x1 = run[0] * c, i * c
                m.face([(x0, y, 0.002), (x1, y, 0.002), (x1, y + c, 0.002), (x0, y + c, 0.002)], (COL_SOAK, COL_DARK, COL_ART)[run[1]], 2, True)
                run = None
            if tone is not None and run is None:
                run = (i, tone)
    if shot:
        m.add(box(0.062, 0.050, 0.008, (14, 3, 4)))
        m.add(box(0.030, 0.074, 0.008, (14, 3, 4), center=(0.012, 0.004, 0.0)))
        m.add(box(0.026, 0.014, 0.012, COL_COAT_TORN, center=(-0.036, 0.030, 0.003)))
        m.add(box(0.014, 0.026, 0.012, COL_COAT_TORN, center=(0.040, -0.020, 0.003)))
        for i in range(8):                      # the pellets that did not follow the others
            a, d = i * 2.4 + 0.5, 0.058 + 0.011 * (i % 4)
            m.add(box(0.012, 0.012, 0.008, (14, 3, 4), center=(math.cos(a) * d, math.sin(a) * d * 0.9, 0.0)))
    return m


def _place(r, key, build, m=None, pos=(0.0, 0.0, 0.0), bias=0.0):
    """Blood that keeps its shape is packed once per shape and then only placed.
    A negative ``bias`` keeps it in front of the cloth it is on."""
    m = m or _STILL
    mesh = _MESHES.get(key)
    if mesh is None:
        mesh = _MESHES[key] = build()
    if not hasattr(r, "add_rigid"):
        _w.add(r, Mesh().add(mesh, m, pos), bias)
        return
    rows = _ROWS.get(key)
    if rows is None:
        rows = _ROWS[key] = r.pack(mesh.verts, [(f[0], f[1], f[2], f[3], None, f[4]) for f in mesh.faces], bias=bias)
    r.add_rigid(rows, (m[0::3], m[1::3], m[2::3]), pos)


def _submit_vasile_wounds(r, hum, places, root, mode, age, hits, head_blown,
                          cough_done=False, bodi_hits=1):
    """Bone-locked 3D entry/exit craters, torn uniform edges, bloody hands,
    and mouth/chin arterial trails on Vasile's live skeleton."""
    by_slot = {}
    for sl, key, M, org, _g, _fb in places:
        if key in hum._parts:
            by_slot[sl] = (key, M, (org[0] + root[0], org[1] + root[1], org[2] + root[2]))

    def _bone_box(slot, w, h, d, col, local_center):
        item = by_slot.get(slot)
        if item is None:
            return
        _k, M, ow = item
        _place(r, ("box", slot, w, h, d, col, local_center), lambda: box(w, h, d, col, center=local_center), M, ow, -0.015)

    # --- Torso wounds (chest / bodi / splash on headshot) ---
    if 1 in by_slot:
        tb = _part_bounds(hum, by_slot[1][0])
        tx0, ty0, tz0, tx1, ty1, tz1 = tb
        tW, tH, tD = tx1 - tx0, ty1 - ty0, tz1 - tz0
        tcx = 0.5 * (tx0 + tx1)
        ease = lambda a: 1.0 - math.exp(-max(0.0, a) * 0.55)

        def _patch(cx, cy, z, rad, seed, shot=True):
            item = by_slot[1]
            args = (round(tW * 0.94, 2), round(tH, 2), max(1, int(rad / 0.012)), seed, shot)
            off = m_apply(item[1], (cx, cy, z))
            _place(r, ("soak",) + args, lambda: _soak(*args), item[1], tuple(a + b for a, b in zip(off, item[2])), -0.015 if shot else -0.09)
        if mode == "chest":
            cy = ty0 + tH * 0.60
            _patch(tcx + tW * 0.04, cy, tz1 + 0.004, 0.05 + 0.17 * ease(age), 3)
            _patch(tcx, cy, tz0 - 0.004, 0.11 + 0.16 * ease(age * 1.6), 5)
        elif mode == "bodi":
            for idx, (ox, oy) in enumerate(((-0.14, 0.36), (0.11, 0.56), (-0.02, 0.80))[:min(3, max(1, int(bodi_hits)))]):
                _patch(tcx + tW * ox, ty0 + tH * oy, tz1 + 0.004 + 0.001 * idx, 0.03 + 0.12 * ease(age), 11 + idx)
                _patch(tcx + tW * ox, ty0 + tH * min(0.9, oy + 0.12), tz0 - 0.004 - 0.001 * idx, 0.05 + 0.12 * ease(age), 21 + idx)
        if head_blown:                          # down the collar, front and back
            late = age - (0.0 if mode == "headshot" else 3.3)
            _patch(tcx + tW * 0.06, ty1 - tH * 0.04, tz1 + 0.007, 0.08 + 0.16 * ease(late * 2.0), 31, False)
            _patch(tcx - tW * 0.04, ty1 - tH * 0.04, tz0 - 0.007, 0.11 + 0.16 * ease(late * 2.0), 33, False)

    # --- Groin / pelvis devastation (nutshot) ---
    if mode == "nutshot":
        if 0 in by_slot:
            pb = _part_bounds(hum, by_slot[0][0])
            px0, py0, pz0, px1, py1, pz1 = pb
            pW, pH = px1 - px0, py1 - py0
            pcx, pcy = 0.5 * (px0 + px1), 0.5 * (py0 + py1)
            _bone_box(0, pW * 0.78, pH * 0.84, 0.018, COL_DARK, (pcx, pcy - pH * 0.06, pz1 + 0.006))
            _bone_box(0, pW * 0.52, pH * 0.58, 0.022, COL_CLOT, (pcx, pcy - pH * 0.08, pz1 + 0.010))
            _bone_box(0, pW * 0.34, pH * 0.36, 0.024, COL_WET, (pcx + pW * 0.04, pcy - pH * 0.10, pz1 + 0.012))
            _bone_box(0, pW * 0.84, pH * 0.76, 0.020, COL_DARK, (pcx, pcy - pH * 0.06, pz0 - 0.007))
        for th_slot in (7, 13):
            if th_slot in by_slot:
                lb = _part_bounds(hum, by_slot[th_slot][0])
                lx0, ly0, lz0, lx1, ly1, lz1 = lb
                lW, lH, lD = lx1 - lx0, ly1 - ly0, lz1 - lz0
                lcx, lcz = 0.5 * (lx0 + lx1), 0.5 * (lz0 + lz1)
                _bone_box(th_slot, lW * 0.92, lH * 0.58, lD * 0.96, COL_DARK,
                          (lcx, ly1 - lH * 0.30, lcz))
                _bone_box(th_slot, lW * 0.56, lH * 0.44, 0.016, COL_WET,
                          (lcx, ly1 - lH * 0.28, lz1 + 0.005))

    # --- Blood-slicked forearms / hands from clutching torn wounds ---
    if mode in ("chest", "nutshot") and age > 0.9:
        for arm_slot in (6, 12):
            if arm_slot in by_slot:
                ab = _part_bounds(hum, by_slot[arm_slot][0])
                ax0, ay0, az0, ax1, ay1, az1 = ab
                aW, aH, aD = ax1 - ax0, ay1 - ay0, az1 - az0
                _bone_box(arm_slot, aW * 0.90, aH * 0.13, aD * 1.03, COL_DARK,
                          (0.5 * (ax0 + ax1), ay0 + aH * 0.10, 0.5 * (az0 + az1)))

    # --- Mouth / chin crimson trickle before head blowout ---
    if not head_blown and 2 in by_slot and age > 0.35:
        hb = _part_bounds(hum, by_slot[2][0])
        hx0, hy0, hz0, hx1, hy1, hz1 = hb
        hW, hH = hx1 - hx0, hy1 - hy0
        hcx = 0.5 * (hx0 + hx1)
        thick = 1.12 if cough_done else 1.0
        _bone_box(2, hW * 0.09 * thick, hH * 0.22 * thick, 0.012, COL_WET,
                  (hcx + hW * 0.14, hy0 + hH * 0.12, hz1 + 0.005))
        if cough_done or mode == "bodi":
            _bone_box(2, hW * 0.10, hH * 0.10, 0.012, COL_ART,
                      (hcx + hW * 0.04, hy0 + hH * 0.08, hz1 + 0.006))
        if mode == "bodi" and bodi_hits >= 3:
            _bone_box(2, hW * 0.42, hH * 0.16, 0.016, COL_DARK,
                      (hcx, hy0 + hH * 0.05, hz1 + 0.006))


def draw_vasile(r, pose, pos, yaw, tm, *, mode="chest", age=0.0, hits=0,
                expression="stern", mouth=0.0, wound=0, flags=(),
                head_blown=False, cough_done=False, bodi_hits=1, amp=0.0):
    """Draw Vasile — intact via ``_w.actor`` or with sculpted shattered cranium
    via ``pose_world`` + ``r.add_dynamic`` — plus bone-locked 3D wounds."""
    bloody = hits > 0
    wound = 0                                   # the rig's own wounds are flat red paint; these are not
    if not head_blown:
        joints = _w.actor(
            r, "vasile", pose, pos, yaw, tm, seed=71, amp=amp,
            rifle_on=False, expression=expression, mouth=mouth,
            hd=True, wound=wound, bloody=False, flags=flags,
            shadow=(2, -0.30),
        )
        if bloody:
            try:
                hum = _w.hum("vasile", hd=True, wound=wound, bloody=False, flags=flags)
                places, _j, root = hum.pose_world(pose, pos, yaw, rifle_on=False)
                _submit_vasile_wounds(
                    r, hum, places, root, mode, age, hits, False,
                    cough_done=cough_done, bodi_hits=bodi_hits,
                )
            except Exception:
                _log_once()
        return joints

    # Head blown open: render every body part through pose_world(), replacing
    # intact head/face slots with our sculpted blocky shattered-cranium mesh.
    try:
        hum = _w.hum("vasile", hd=True, wound=wound, bloody=False, flags=flags)
        places, joints, root = hum.pose_world(pose, pos, yaw, rifle_on=False)
        hb = _part_bounds(hum, "head")
        skin, hair = _sample_head_colors(hum)
        variant = "headshot" if mode == "headshot" else "finisher"
        shattered = _shattered_head_mesh(hb, skin, hair, variant)

        body = []                               # the same rig without its head: a bone nobody places is not drawn
        for sl, key, M, org, g, fb in places:
            ow = (org[0] + root[0], org[1] + root[1], org[2] + root[2])
            if sl == 2:
                _place(r, ("skull", variant), lambda: shattered, M, ow)
            elif sl not in (3, 18):
                body.append((sl, key, M, ow, g, fb))
        r.add_humanoid(hum, {"_places": body, "_joints": joints}, pos, yaw, rifle_on=False, shadow=(2, -0.30))
        _submit_vasile_wounds(
            r, hum, places, root, mode, age, hits, True,
            cough_done=cough_done, bodi_hits=bodi_hits,
        )
        return joints
    except Exception:
        _log_once()
        return _w.actor(
            r, "vasile", pose, pos, yaw, tm, seed=71, amp=0.0,
            rifle_on=False, expression="neutral", mouth=0.0,
            hd=True, wound=3, bloody=True, flags=flags, shadow=(2, -0.30),
        )


def _build_env_splatter(mode, has_finisher=False):
    """What left him and landed: a fan of pixels up the deck, and rings on the handrails."""
    rng = random.Random({"chest": 911, "headshot": 917, "nutshot": 923, "bodi": 929}.get(mode, 911) + 101 * has_finisher)
    m = Mesh()
    heavy = mode == "headshot" or has_finisher
    reach = 2.7 if heavy else 2.0
    for i in range(210 if heavy else 130):
        d = rng.random() ** 1.5 * reach
        z = VZ + rng.gauss(0.0, 0.07 + 0.17 * d)
        x = VX - 0.12 - d
        if not DECK_Z0 <= z <= _deck_z1(x):
            continue
        w = rng.choice((0.015, 0.015, 0.022, 0.03, 0.045)) * (1.25 - 0.3 * d / reach)
        ln = w * rng.choice((1.0, 1.6, 2.6))        # drawn out along the way it flew
        m.face([(x - ln, VY + 0.008, z - w), (x + ln, VY + 0.008, z - w), (x + ln, VY + 0.008, z + w), (x - ln, VY + 0.008, z + w)],
               rng.choice((COL_CLOT, COL_DARK, COL_DARK, COL_ART)), 1, True)
    for z, x1 in ((RAILS_Z[0], VX - 0.1), (RAILS_Z[1], S.NEST[0] - 0.05)):
        for y, rad in ((1.0, 0.0315), (0.52, 0.0225)):
            for _ in range(5 if heavy else 3):
                x = x1 - rng.random() ** 1.4 * 2.0
                m.add(P.prism(P._ring_pts(rad, 8), rng.choice((0.012, 0.02, 0.03, 0.05, 0.11)), rng.choice((COL_CLOT, COL_DARK, COL_ART))),
                      rot_y(90.0), (x, CY + y, z))
    return m


def _build_rail_drips(age, mode):
    """Threads hanging off the handrail, longer by the second."""
    grow = 1.0 - (1.0 - clamp(age / 3.8, 0.0, 1.0)) ** 2
    if grow <= 0.02:
        return None
    m = Mesh()
    for i, (dx, y, ln) in enumerate(((0.32, 0.97, 0.10), (0.61, 0.97, 0.17), (1.05, 0.97, 0.07), (0.44, 0.50, 0.12), (0.88, 0.50, 0.16))):
        ln *= grow
        m.add(box(0.008, ln, 0.008, COL_DARK if i % 2 else COL_ART, center=(VX - dx, CY + y - ln / 2, RAILS_Z[0])))
        m.add(box(0.013, 0.018, 0.013, COL_ART, center=(VX - dx, CY + y - ln, RAILS_Z[0])))
    return m


def _build_drag_trail(vdx):
    """Two knees, dragged."""
    if vdx >= -0.02:
        return None
    m = Mesh()
    for dz, hw in ((-0.15, 0.06), (0.13, 0.055)):
        m.add(box(-vdx + 0.10, 0.003, hw * 2, COL_DARK, center=(VX + vdx / 2, VY + 0.010, VZ + dz)))
    return m


class KillGore:
    """Owns all dynamic gore FX, particles, decals, through-grate drips,
    resting chunks, bloody bootprints, and physical spent Fallow 12 shells."""

    def __init__(self):
        self.deck_particles = ParticlePool(capacity=1280, seed=918)
        self.drop_particles = ParticlePool(capacity=384, seed=919)
        self.decals = DecalPool(capacity=256)
        self._rng = random.Random(918)
        self.reset()

    def reset(self):
        self.deck_particles.clear()
        self.drop_particles.clear()
        self.decals.clear()
        self._rng = random.Random(918)
        self.t = 0.0
        self.mode = "chest"
        self.splatters = []     # which fans have landed: False the first shot's, True the second's
        self.stains = []        # [(x, z, rad, col), ...]
        self.chunks = []        # [(x, y, z, sx, sy, sz, yaw, col), ...] resting 3D clots/bone
        self._landed, self._landed_n = None, (0, 0)
        self.boots = []         # [(x, z, yaw), ...] Biribel bloody bootprints
        self.shells = []        # [dict(x,y,z,vx,vy,vz,yaw,pitch,vyaw,vpitch,bounces,rest)]
        self.drops = []         # [dict(x,z,y,vy,swell,max_swell,falling)] through-grate drops
        self.sw_bits = []       # software-only airborne droplets: [t0,x,y,z,vx,vy,vz,sz,col]
        self.asphalt_pool = 0.0
        self._next_drop_t = 0.0
        self._next_spurt_t = 0.0
        self._spurt_until = 0.0
        self._spurt_src = None
        self.drip_events = 0    # incremented when a grate drop splashes onto asphalt

    def _emit_deck_decal(self, x, z, rad, col=COL_DARK, alpha=0.90, wet=0.94):
        z = clamp(z, DECK_Z0, _deck_z1(x))
        self.decals.add(
            DKIND_BLOOD, (x, VY + 0.012, z), rad, col=col,
            yaw=self._rng.uniform(0.0, math.tau), life=45.0, alpha=alpha, wet=wet,
        )

    def _emit_asphalt_decal(self, x, z, rad):
        self.decals.add(
            DKIND_BLOOD, (x, 0.018, z), rad, col=COL_CLOT,
            yaw=self._rng.uniform(0.0, math.tau), life=45.0, alpha=0.88, wet=0.92,
        )

    def _spray_burst(self, hit, exit_dir, intensity=1.0, bone_chunks=False,
                     spread_scale=1.0, count_scale=1.0):
        rng = self._rng
        hx, hy, hz = hit
        dx, dy, dz = exit_dir
        ex = (hx + dx * 0.16, hy + dy * 0.08, hz + dz * 0.12)

        # 1. Dense crimson aerosol mist hanging in the air (catches flashbulb light)
        n_mist = int(12 * intensity * count_scale)
        for i in range(n_mist):
            back = -0.12 if i < n_mist // 5 else rng.uniform(0.45, 1.35)
            sp = rng.uniform(0.7, 3.0) * intensity
            s = 0.65 * spread_scale
            vx = dx * sp * back + rng.uniform(-s, s) * sp
            vy = dy * sp * back + rng.uniform(-0.35, 0.95) * sp + 0.35
            vz = dz * sp * back + rng.uniform(-s, s) * sp
            col = (rng.randint(46, 66), rng.randint(5, 9), rng.randint(6, 10))
            self.deck_particles.emit(
                PKIND_DUST, hit if back < 0 else ex, (vx, vy, vz), col=col,
                size0=0.07, size1=rng.uniform(0.10, 0.17) * intensity,
                life=rng.uniform(0.42, 0.95), gravity=1.4, drag=3.2, alpha=0.40,
            )

        # 2. High-velocity stretched arterial ribbons blasting straight out the exit
        n_spray = int(42 * intensity * count_scale)
        for _ in range(n_spray):
            sp = rng.uniform(2.8, 8.6) * intensity
            c_sp = 0.48 * spread_scale
            vx = dx * sp + rng.uniform(-c_sp, c_sp) * sp
            vy = dy * sp + rng.uniform(-0.35, 0.75) * sp + 0.45
            vz = dz * sp + rng.uniform(-c_sp, c_sp) * sp
            col = (rng.randint(40, 62), rng.randint(3, 7), rng.randint(5, 9))
            self.deck_particles.emit(
                PKIND_DEBRIS, ex, (vx, vy, vz), col=col,
                size0=rng.uniform(0.010, 0.022), size1=0.006,
                life=rng.uniform(0.32, 0.72), gravity=9.6, drag=1.1, bounce=0.12, alpha=0.98,
            )
            if len(self.sw_bits) < 120:
                self.sw_bits.append([self.t, ex[0], ex[1], ex[2], vx, vy, vz,
                                     rng.uniform(0.022, 0.048), col])

        # 3. Heavy ballistic tissue clots + pale skull/rib splinters
        n_deb = int(22 * intensity * count_scale)
        for i in range(n_deb):
            sp = rng.uniform(1.6, 5.8) * intensity
            vx = dx * sp + rng.uniform(-0.6, 0.5) * sp
            vy = rng.uniform(0.6, 3.2) * intensity
            vz = dz * sp + rng.uniform(-0.7, 0.7) * sp
            is_bone = bone_chunks and (i % 7 == 0)
            col = (134, 92, 78) if is_bone else rng.choice((COL_CLOT, COL_DARK, COL_ART))
            self.deck_particles.emit(
                PKIND_DEBRIS, ex, (vx, vy, vz), col=col,
                size0=rng.uniform(0.012, 0.030), size1=rng.uniform(0.010, 0.022),
                life=rng.uniform(0.65, 1.60), gravity=10.4, drag=0.55, bounce=0.22, alpha=0.98,
            )

        # 4. Resting 3D tissue & pale skull/bone chunks scattered behind Vasile on the grate
        n_rest = 14 if bone_chunks else 8
        for i in range(n_rest):
            if len(self.chunks) >= 34:
                break
            cx = hx - rng.uniform(0.18, 2.15 if bone_chunks else 1.55)
            cz = clamp(hz + rng.uniform(-0.56, 0.56), DECK_Z0 + 0.04, DECK_Z1 - 0.04)
            is_bone = bone_chunks and (i % 3 == 0)
            sx = rng.uniform(0.028, 0.065)
            sy = rng.uniform(0.014, 0.034)
            sz = rng.uniform(0.028, 0.062)
            col = COL_BONE if is_bone else rng.choice((COL_CLOT, COL_DARK, COL_ART))
            self.chunks.append((cx, VY + sy * 0.5 + 0.008, cz, sx, sy, sz,
                                rng.uniform(0.0, 360.0), col))

        # 5. Immediate wet floor exit decals behind Vasile
        for i in range(6):
            dist = rng.uniform(0.28, 2.25 * intensity)
            fx = hx + dx * dist + rng.uniform(-0.22, 0.22)
            fz = clamp(hz + rng.uniform(-0.48, 0.48), DECK_Z0, DECK_Z1)
            self._emit_deck_decal(fx, fz, rng.uniform(0.14, 0.34),
                                  col=COL_ART if i < 2 else COL_DARK)

    def on_first_shot(self, mode, hit, exit_dir):
        """Called on the trigger shot (Biribel's 12-gauge or Bodi's round 1)."""
        self.mode = mode
        self.splatters = [False]
        if mode == "headshot":
            self._spray_burst(hit, exit_dir, intensity=1.65, bone_chunks=True, spread_scale=1.15)
            self._spurt_src = (VX - 0.72, VY + 0.24, VZ - 0.03)
            self._spurt_until = self.t + 2.15
            self._next_spurt_t = self.t + 0.16
            self._next_drop_t = self.t + 0.55
        elif mode == "bodi":
            self._spray_burst(hit, exit_dir, intensity=0.95, bone_chunks=False,
                              spread_scale=0.80, count_scale=0.72)
            self._next_drop_t = self.t + 1.20
        elif mode == "nutshot":
            self._spray_burst(hit, exit_dir, intensity=1.22, bone_chunks=False, spread_scale=1.05)
            self._next_drop_t = self.t + 0.85
        else:
            self._spray_burst(hit, exit_dir, intensity=1.35, bone_chunks=True, spread_scale=1.05)
            self._next_drop_t = self.t + 0.85

    def on_bodi_round(self, round_idx, hit):
        """Rounds 2 and 3 of Bodi's cold upward OS-12 burst from the apron."""
        up_dir = (-0.12, 0.68, 0.72)
        self._spray_burst(hit, up_dir, intensity=0.95 + 0.15 * round_idx,
                          bone_chunks=(round_idx >= 2), spread_scale=0.85, count_scale=0.75)

    def on_cough(self, head_pos):
        """Vasile convulses on his knees and coughs arterial splatter onto steel."""
        rng = self._rng
        hx, hy, hz = head_pos
        src = (hx + 0.12, hy - 0.02, hz - 0.02)
        for _ in range(18):
            vx = rng.uniform(0.35, 1.55)
            vy = rng.uniform(-0.85, 0.25)
            vz = rng.uniform(-0.65, 0.55)
            col = rng.choice((COL_WET, COL_ART, COL_DARK))
            self.deck_particles.emit(
                PKIND_DEBRIS, src, (vx, vy, vz), col=col,
                size0=0.018, size1=0.008, life=rng.uniform(0.28, 0.55),
                gravity=9.8, drag=1.0, alpha=0.96,
            )
            if len(self.sw_bits) < 120:
                self.sw_bits.append([self.t, src[0], src[1], src[2], vx, vy, vz, 0.024, col])
        for _ in range(4):
            fx = hx + rng.uniform(0.18, 0.62)
            fz = clamp(hz + rng.uniform(-0.26, 0.26), DECK_Z0, DECK_Z1)
            self._emit_deck_decal(fx, fz, rng.uniform(0.08, 0.16), col=COL_WET)
            if len(self.stains) < 110:
                self.stains.append((fx, fz, rng.uniform(0.04, 0.09), COL_WET))

    def on_finisher(self, head_pos):
        """Point-blank 12-gauge cranial blowout right in Vasile's face."""
        self.splatters.append(True)
        # Blast tears violently backward-left (-X, +Z) and down onto the deck/rails
        self._spray_burst(head_pos, (-0.88, -0.18, 0.36), intensity=1.78,
                          bone_chunks=True, spread_scale=1.22, count_scale=1.15)
        self._spurt_src = (head_pos[0] - 0.52, VY + 0.22, head_pos[2])
        self._spurt_until = self.t + 1.55
        self._next_spurt_t = self.t + 0.22
        self._next_drop_t = min(self._next_drop_t, self.t + 0.22)

    def on_body_slam(self, pos_x, pos_z, head_blown=False):
        """Heavy wet impact splash when Vasile's body slams onto the steel grate."""
        rng = self._rng
        cx = pos_x - (0.62 if head_blown else 0.36)
        cz = clamp(pos_z, DECK_Z0, DECK_Z1)
        for _ in range(20 if head_blown else 12):
            a = rng.uniform(0.0, math.tau)
            sp = rng.uniform(0.8, 2.9)
            vx, vy, vz = math.cos(a) * sp, rng.uniform(0.45, 1.85), math.sin(a) * sp
            col = rng.choice((COL_WET, COL_ART, COL_DARK))
            self.deck_particles.emit(
                PKIND_DEBRIS, (cx, VY + 0.06, cz), (vx, vy, vz), col=col,
                size0=0.020, size1=0.012, life=rng.uniform(0.32, 0.70),
                gravity=9.8, drag=0.9, bounce=0.14, alpha=0.95,
            )
            if len(self.sw_bits) < 120:
                self.sw_bits.append([self.t, cx, VY + 0.06, cz, vx, vy, vz, 0.028, col])
        self._emit_deck_decal(cx, cz, 0.44 if head_blown else 0.34, col=COL_DARK, alpha=0.94)
        self._emit_deck_decal(pos_x - 0.14, cz, 0.32, col=COL_ART, alpha=0.90)

    def on_pump_eject(self, breech_pos):
        """Eject a physical spinning red 12-gauge hull onto the steel grating."""
        rng = self._rng
        x, y, z = breech_pos
        self.shells.append({
            "x": x, "y": y, "z": z,
            "vx": rng.uniform(0.35, 0.72),
            "vy": rng.uniform(1.15, 1.55),
            "vz": rng.uniform(-1.05, -0.72),
            "yaw": rng.uniform(0.0, 360.0),
            "pitch": rng.uniform(10.0, 50.0),
            "vyaw": rng.uniform(420.0, 620.0),
            "vpitch": rng.uniform(580.0, 820.0),
            "bounces": 0,
            "rest": False,
        })

    def add_bootprint(self, x, z, yaw=270.0):
        if len(self.boots) < 8:
            self.boots.append((x, clamp(z, DECK_Z0 + 0.08, DECK_Z1 - 0.08), yaw))

    def _spawn_grate_drop(self, vdx=0.0):
        rng = self._rng
        # Drip points clustered under Vasile's chest, head, and south deck lip
        anchors = (
            (VX + vdx - 0.12, VZ - 0.08),
            (VX + vdx - 0.48, VZ - 0.18),
            (VX + vdx - 0.76, VZ - 0.04),
            (VX + vdx - 0.32, CZ - 0.58),   # south deck lip — stark silhouette in witness!
            (VX + vdx - 0.92, CZ - 0.62),
        )
        ax, az = rng.choice(anchors)
        self.drops.append({
            "x": ax + rng.uniform(-0.08, 0.08),
            "z": clamp(az + rng.uniform(-0.06, 0.06), CZ - 0.66, CZ + 0.50),
            "y": VY - 0.08,
            "vy": 0.0,
            "swell": 0.0,
            "max_swell": rng.uniform(0.24, 0.44),
            "falling": False,
        })

    def update(self, sdt, age, *, head_pos=None, vdx=0.0):
        """Advance particles, shells, through-grate drips, and arterial spurts."""
        if sdt <= 0.0:
            return False
        self.t += sdt
        shell_clinked = False
        self.deck_particles.update(sdt, floor_y=VY + 0.015)
        self.drop_particles.update(sdt, floor_y=0.02)
        self.decals.update(sdt)

        # Pulsing arterial neck/skull spurts on headshot & post-finisher
        if self._spurt_src is not None and self.t < self._spurt_until and self.t >= self._next_spurt_t:
            self._next_spurt_t = self.t + self._rng.uniform(0.11, 0.22)
            src = head_pos if head_pos is not None else self._spurt_src
            rng = self._rng
            for _ in range(7):
                a = rng.uniform(0.0, math.tau)
                sp = rng.uniform(0.65, 2.05)
                vx, vy, vz = math.cos(a) * sp, rng.uniform(0.55, 1.75), math.sin(a) * sp
                self.deck_particles.emit(
                    PKIND_DEBRIS, (src[0], max(VY + 0.08, src[1]), src[2]),
                    (vx, vy, vz), col=COL_WET, size0=0.018, size1=0.008,
                    life=rng.uniform(0.26, 0.50), gravity=9.8, drag=1.1, alpha=0.96,
                )
                if len(self.sw_bits) < 120:
                    self.sw_bits.append([self.t, src[0], max(VY + 0.08, src[1]), src[2],
                                         vx, vy, vz, 0.022, COL_WET])

        # Through-grate blood rain (CATWALK_Y=6.76 -> asphalt y=0.0)
        if age >= 0.55 and self.t >= self._next_drop_t and len(self.drops) < 18:
            self._spawn_grate_drop(vdx)
            rate = 0.20 if age < 4.0 else 0.36
            self._next_drop_t = self.t + self._rng.uniform(rate * 0.75, rate * 1.45)

        keep_drops = []
        for dr in self.drops:
            if not dr["falling"]:
                dr["swell"] += sdt
                if dr["swell"] >= dr["max_swell"]:
                    dr["falling"] = True
                    dr["vy"] = -0.35
                keep_drops.append(dr)
            else:
                dr["vy"] -= 9.8 * sdt
                dr["y"] += dr["vy"] * sdt
                if dr["y"] <= 0.02:
                    self.asphalt_pool = min(1.0, self.asphalt_pool + 0.085)
                    self.drip_events += 1
                    self._emit_asphalt_decal(dr["x"], dr["z"], 0.14 + 0.34 * self.asphalt_pool)
                    # Micro splash on the dark Route 12 pavement below
                    for _ in range(5):
                        a = self._rng.uniform(0.0, math.tau)
                        sp = self._rng.uniform(0.4, 1.3)
                        self.drop_particles.emit(
                            PKIND_DEBRIS, (dr["x"], 0.04, dr["z"]),
                            (math.cos(a) * sp, self._rng.uniform(0.4, 1.1), math.sin(a) * sp),
                            col=COL_ART, size0=0.02, size1=0.01,
                            life=0.32, gravity=9.8, drag=1.2, alpha=0.90,
                        )
                else:
                    keep_drops.append(dr)
        self.drops = keep_drops

        # Physical 12-gauge shells bouncing on the steel grating
        floor_y = VY + 0.014
        for sh in self.shells:
            if sh["rest"]:
                continue
            sh["vy"] -= 9.8 * sdt
            sh["x"] += sh["vx"] * sdt
            sh["y"] += sh["vy"] * sdt
            sh["z"] = clamp(sh["z"] + sh["vz"] * sdt, DECK_Z0 + 0.02, DECK_Z1 - 0.02)
            sh["yaw"] = (sh["yaw"] + sh["vyaw"] * sdt) % 360.0
            sh["pitch"] += sh["vpitch"] * sdt
            if sh["y"] <= floor_y:
                sh["y"] = floor_y
                if abs(sh["vy"]) > 0.38:
                    sh["bounces"] += 1
                    if sh["bounces"] == 1:
                        shell_clinked = True
                    sh["vy"] = -sh["vy"] * 0.36
                    sh["vx"] *= 0.54
                    sh["vz"] *= 0.54
                    sh["vyaw"] *= 0.62
                    sh["vpitch"] *= 0.45
                else:
                    sh["vy"] = 0.0
                    sh["vx"] *= max(0.0, 1.0 - 9.0 * sdt)
                    sh["vz"] *= max(0.0, 1.0 - 9.0 * sdt)
                    sh["vyaw"] *= max(0.0, 1.0 - 9.0 * sdt)
                    sh["vpitch"] = 0.0
                    sh["pitch"] += (0.0 - sh["pitch"]) * min(1.0, 16.0 * sdt)
                    if abs(sh["vx"]) < 0.02 and abs(sh["vz"]) < 0.02:
                        sh["vx"] = sh["vz"] = sh["vyaw"] = sh["pitch"] = 0.0
                        sh["rest"] = True

        # Software-renderer airborne droplet fallback (lands into floor stains)
        keep_sw = []
        for b in self.sw_bits:
            b[4] *= max(0.0, 1.0 - 1.3 * sdt)
            b[6] *= max(0.0, 1.0 - 1.3 * sdt)
            b[5] -= 9.4 * sdt
            b[1] += b[4] * sdt
            b[2] += b[5] * sdt
            b[3] += b[6] * sdt
            if b[2] <= VY + 0.012:
                if DECK_Z0 <= b[3] <= DECK_Z1 and len(self.stains) < 110:
                    self.stains.append((b[1], b[3], b[7] * 2.1, b[8]))
            elif self.t - b[0] < 1.35:
                keep_sw.append(b)
        self.sw_bits = keep_sw
        return shell_clinked

    def draw(self, r, tm, *, age, ground_at, head_blown=False, vdx=0.0):
        """Submit all depth-sorted 3D gore, pools, drips, shells, and particles."""
        use_gl = getattr(r, "backend", "") == "gl"

        # 1. Persistent environmental splatters (deck exit fan, north rails/posts, sign streaks)
        for finisher in self.splatters:
            _draw_splatter(r, self.mode, finisher)
        if age >= 3.8:
            _place(r, ("drips",), lambda: _build_rail_drips(3.8, self.mode))
        else:
            drips_m = _build_rail_drips(age, self.mode)
            if drips_m is not None:
                _w.add(r, drips_m)

        # 2. Knee-drag crimson trail & Biribel bloody bootprints
        drag_m = _build_drag_trail(vdx)
        if drag_m is not None:
            _w.add(r, drag_m)
        if self.boots:
            bm = Mesh()
            for bx, bz, byaw in self.boots:
                bm.add(box(0.24, 0.004, 0.11, COL_DARK, center=(0.0, 0.0, 0.0), layer=1),
                       rot_y(byaw), (bx, VY + 0.012, bz))
            _w.add(r, bm)

        # 3. Landed droplets, clots and bone: repacked only when another one lands
        n = (len(self.stains), len(self.chunks))
        if n != self._landed_n:
            m = Mesh()
            for x, z, rad, col in self.stains:
                m.face([(x - rad, VY + 0.010, z - rad), (x + rad, VY + 0.010, z - rad),
                        (x + rad, VY + 0.010, z + rad), (x - rad, VY + 0.010, z + rad)], col, 1, True)
            for cx, cy, cz, sx, sy, sz, cyaw, col in self.chunks:
                m.add(box(sx, sy, sz, col), rot_y(cyaw), (cx, cy, cz))
            self._landed_n = n
            _MESHES.pop("landed", None)
            _ROWS.pop("landed", None)
            self._landed = m
        if n != (0, 0):
            _place(r, "landed", lambda: self._landed)

        # 4. What he is kneeling in, then what he is lying in
        k1 = 1.0 - math.exp(-max(0.0, age - 0.5) * 0.42)
        if k1 > 0.03:
            _draw_pool(r, VX + vdx - 0.05, VZ - 0.02, 0.50 * k1, VY + 0.007, 1)
        k2 = 1.0 - math.exp(-max(0.0, age - ground_at) * 0.30)
        if k2 > 0.03:
            _draw_pool(r, VX + vdx - (1.02 if head_blown else 0.60), VZ - 0.02, 0.62 * k2, VY + 0.009, 3)

        # 6. Physical spent red 12-gauge Fallow 12 shell(s)
        if self.shells:
            shm = Mesh()
            base_sh = _shell_mesh()
            for sh in self.shells:
                rot = m_mul(rot_y(sh["yaw"]), rot_x(sh["pitch"]))
                shm.add(base_sh, rot, (sh["x"], sh["y"], sh["z"]))
            _w.add(r, shm)

        # 7. Through-grate falling crimson threads (visible on BOTH GL and Software!)
        if self.drops:
            dm = Mesh()
            for dr in self.drops:
                if not dr["falling"]:
                    u = clamp(dr["swell"] / max(0.05, dr["max_swell"]), 0.0, 1.0)
                    ln = 0.06 + 0.14 * u
                    w = 0.022 + 0.014 * u
                    dm.add(box(w, ln, w, COL_WET, center=(dr["x"], VY - 0.08 - ln * 0.5, dr["z"])))
                else:
                    spd = abs(dr["vy"])
                    ln = clamp(0.16 + spd * 0.042, 0.16, 0.48)
                    w = 0.028
                    dm.add(box(w, ln, w, COL_ART, center=(dr["x"], dr["y"] + ln * 0.45, dr["z"])))
                    dm.add(box(w * 1.25, 0.055, w * 1.25, COL_WET, center=(dr["x"], dr["y"], dr["z"])))
            _w.add(r, dm)

        # 8. Growing blood pool on the Route 12 asphalt directly below the gantry
        if self.asphalt_pool > 0.02:
            rad_a = 0.22 + 0.72 * self.asphalt_pool
            _draw_pool(r, VX + vdx - 0.42, VZ - 0.22, rad_a, 0.016, 7, False)

        # 9. GPU particles & wet decals vs. Software depth-tested 3D droplet fallback
        if use_gl:
            self.decals.submit(r)
            self.deck_particles.submit(r)
            self.drop_particles.submit(r)
        elif self.sw_bits:
            swm = Mesh()
            for _t0, x, y, z, _vx, _vy, _vz, sz, col in self.sw_bits:
                swm.add(box(sz, sz, sz, col, center=(x, y, z)))
            _w.add(r, swm)


def draw_aftermath(r, t_ms, mode="chest", second=True):
    """Vasile and the deck as the kill left them, for the films after it.
    ``second`` False: Biribel lowered the gun, and his face is still his."""
    from . import kill_cine as CINE

    mode = mode if mode in ("chest", "headshot", "nutshot", "bodi") else "chest"
    head_blown = mode == "headshot" or (mode in ("chest", "nutshot") and second)
    vdx = CINE.vasile_dx(mode, 99.0)
    flags = ["cig_dropped"] + (["head_wound"] if head_blown else ["groin_wound"] if mode == "nutshot" else [])
    draw_vasile(
        r, CINE._full(CINE._GROUND), (VX + vdx, CY, VZ + (0.06 if mode == "bodi" else -0.03)), 90.0, int(t_ms),
        mode=mode, age=12.0, hits=3 if mode == "bodi" else 2,
        expression="closed", mouth=0.0, wound=3, flags=tuple(flags),
        head_blown=head_blown, cough_done=True, bodi_hits=3, amp=0.0,
    )
    _draw_splatter(r, mode, head_blown)
    for m in (_build_rail_drips(4.0, mode), _build_drag_trail(vdx)):
        if m is not None:
            _w.add(r, m)
    _draw_pool(r, VX + vdx - 0.05, VZ - 0.02, 0.50, CY + 0.007, 1)
    _draw_pool(r, VX + vdx - (1.02 if head_blown else 0.60), VZ - 0.02, 0.62, CY + 0.009, 3)
    _draw_pool(r, VX + vdx - 0.42, VZ - 0.22, 0.88, 0.016, 7, False)

    # Resting tissue/bone fragments + spent red 12-gauge shell(s) on the steel deck
    rng = random.Random(1401 + len(mode) * 19)
    cm = Mesh()
    for i in range(12 if head_blown else 6):
        cx = VX + vdx - rng.uniform(0.22, 1.85)
        cz = clamp(VZ + rng.uniform(-0.52, 0.52), DECK_Z0 + 0.04, DECK_Z1 - 0.04)
        col = COL_BONE if (head_blown and i % 3 == 0) else rng.choice((COL_CLOT, COL_DARK, COL_ART))
        s = rng.uniform(0.026, 0.056)
        cm.add(box(s, s * 0.48, s * 0.9, col), rot_y(rng.uniform(0.0, 360.0)),
               (cx, CY + s * 0.24 + 0.008, cz))
    if mode in ("chest", "nutshot"):
        cm.add(_shell_mesh(), rot_y(38.0), (5.38, CY + 0.014, CZ - 0.36))
    _w.add(r, cm)

    # Deterministic slow through-grate crimson drops still falling in descent_ladder!
    sec = float(t_ms) * 0.001
    drop_m = Mesh()
    for i, (ox, oz, phase) in enumerate((
        (-0.32, -0.58, 0.0),
        (-0.74, -0.10, 0.62),
        (-0.92, -0.60, 1.24),
    )):
        cycle = (sec + phase) % 1.95
        if cycle < 0.40:
            u = cycle / 0.40
            ln = 0.06 + 0.14 * u
            drop_m.add(box(0.028, ln, 0.028, COL_WET,
                           center=(VX + vdx + ox, CY - 0.08 - ln * 0.5, CZ + oz)))
        elif cycle < 1.56:
            ft = cycle - 0.40
            y = CY - 0.08 - 0.35 * ft - 4.9 * ft * ft
            if y > 0.04:
                ln = clamp(0.18 + (0.35 + 9.8 * ft) * 0.04, 0.18, 0.46)
                drop_m.add(box(0.028, ln, 0.028, COL_ART,
                               center=(VX + vdx + ox, y + ln * 0.45, CZ + oz)))
                drop_m.add(box(0.036, 0.055, 0.036, COL_WET,
                               center=(VX + vdx + ox, y, CZ + oz)))
    _w.add(r, drop_m)
