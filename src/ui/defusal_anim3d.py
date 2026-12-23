"""3D SZ-84 Case Charge asset, articulated FPV/TPV plant & defuse, and world FX.

Loads articulated sub-meshes from ``src/game/content/meshes/sz84_bomb.mesh.json``
(baked by ``tools/ae_import_bomb.py`` from ``assets/3D/sz84_case_bomb.glb``):
  * ``base``     — armored olive shell, deck, batteries, keypad, static collars
  * ``lid``      — hinged lid (rotates around ``pivots["hinge"]`` from shut to open)
  * ``guard``    — red toggle safety hood (flips open +108 deg before arming)
  * ``lever``    — silver arming toggle switch (SAFE <-> ARMED)
  * ``dial``     — brass rotary bridge dial + pointer (spins on defuse)
  * ``wire_red`` — red copper detonator lead (severs with sparks on defuse)
  * ``display``  — emissive readout panel (off / amber / red / emerald)
  * ``beacon``   — emissive dome beacon (amber / pulsing crimson / emerald)

Falls back cleanly to an identical articulated procedural rig if the baked
mesh is absent or predates ``part_faces``. Pure ``engine3d`` + ``game.fpv_meshes``
(zero ``cutscenes`` imports) to keep ``tools/check_boundaries.py`` clean.
"""
import json
import math
import os
import traceback

from engine3d import Mesh, box
from engine3d.core import m_apply, m_mul, rot_x, rot_y, rot_z
from engine3d.ik import solve_arm
from game import fpv_meshes as M

# Canon Acaristan arming code (KRAPNET relay 4471 + M1 safe 742 + ENT)
PLANT_CODE = ("4", "4", "7", "1", "7", "4", "2", "ENT")
DEFUSE_CODE = ("CLR", "0", "7", "4")

_PARTS_CACHE = None
_HAND_CACHE = {}
_LED_CACHE = {}
_TOOL_MESH = None
_ICO_SPHERE = None
_LOGGED = set()

_DEFAULT_PIVOTS = {
    "hinge": (0.0, 0.105, 0.138),
    "guard": (0.140, 0.088, 0.008),
    "lever": (0.140, 0.086, -0.019),
    "dial": (0.140, 0.085, -0.078),
    "wire_red": (-0.016, 0.106, 0.050),
}
_DEFAULT_KEYS = {
    "1": (0.034, 0.097, -0.001), "2": (0.060, 0.097, -0.001), "3": (0.086, 0.097, -0.001),
    "4": (0.034, 0.097, -0.028), "5": (0.060, 0.097, -0.028), "6": (0.086, 0.097, -0.028),
    "7": (0.034, 0.097, -0.055), "8": (0.060, 0.097, -0.055), "9": (0.086, 0.097, -0.055),
    "CLR": (0.034, 0.097, -0.082), "0": (0.060, 0.097, -0.082), "ENT": (0.086, 0.097, -0.082),
}
_EMISSIVE_PAL = {
    "off": (22, 26, 24),
    "amber_dim": (148, 96, 28),
    "amber": (255, 176, 56),
    "amber_hi": (255, 224, 124),
    "red_dim": (94, 22, 18),
    "red": (255, 48, 36),
    "green": (64, 238, 134),
}


def _clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def _smooth(u):
    u = _clamp(float(u), 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


def _ease_out_back(u):
    u = _clamp(float(u), 0.0, 1.0)
    c1 = 1.70158
    c3 = c1 + 1.0
    t = u - 1.0
    return 1.0 + c3 * t * t * t + c1 * t * t


def _lerp3(a, b, t):
    return (
        a[0] + (b[0] - a[0]) * t,
        a[1] + (b[1] - a[1]) * t,
        a[2] + (b[2] - a[2]) * t,
    )


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _unit(v):
    ln = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
    return (v[0] / ln, v[1] / ln, v[2] / ln)


def _euler_cols(yaw_rad, pitch_rad, cant_rad):
    """Columns of R_yaw @ R_pitch @ R_cant in camera/gun space (+pitch tips +z up)."""
    cy, sy = math.cos(yaw_rad), math.sin(yaw_rad)
    cp, sp = math.cos(pitch_rad), math.sin(pitch_rad)
    cc, sc = math.cos(cant_rad), math.sin(cant_rad)
    c0 = (cy * cc - sy * sp * sc, cp * sc, -sy * cc - cy * sp * sc)
    c1 = (-cy * sc - sy * sp * cc, cp * cc, sy * sc - cy * sp * cc)
    c2 = (sy * cp, sp, cy * cp)
    return (c0, c1, c2)


def _mul_cols(a, b):
    out = []
    for col in b:
        out.append((
            a[0][0] * col[0] + a[1][0] * col[1] + a[2][0] * col[2],
            a[0][1] * col[0] + a[1][1] * col[1] + a[2][1] * col[2],
            a[0][2] * col[0] + a[1][2] * col[1] + a[2][2] * col[2],
        ))
    return tuple(out)


def _apply_cols(cols, v):
    c0, c1, c2 = cols
    return (
        c0[0] * v[0] + c1[0] * v[1] + c2[0] * v[2],
        c0[1] * v[0] + c1[1] * v[1] + c2[1] * v[2],
        c0[2] * v[0] + c1[2] * v[1] + c2[2] * v[2],
    )


def _basis_along(fwd_w, up_hint=(0.0, 1.0, 0.0)):
    """Orthonormal column tuple ``(rgt, up, fwd)`` with +Z aligned to ``fwd_w``."""
    f = _unit(fwd_w)
    r = _cross(up_hint, f)
    rn = math.sqrt(r[0] * r[0] + r[1] * r[1] + r[2] * r[2])
    if rn < 1e-4:
        r = _cross((1.0, 0.0, 0.0), f)
        rn = math.sqrt(r[0] * r[0] + r[1] * r[1] + r[2] * r[2]) or 1.0
    r = (r[0] / rn, r[1] / rn, r[2] / rn)
    u = _cross(f, r)
    return (r, u, f)


def _recolor_emissive(mesh, col, emissive=True):
    out = Mesh()
    out.verts = list(mesh.verts)
    out.faces = [(f[0], col, f[2], True, emissive) for f in mesh.faces]
    return out


def _shift_mesh(mesh, pivot):
    px, py, pz = pivot
    out = Mesh()
    out.verts = [(v[0] - px, v[1] - py, v[2] - pz) for v in mesh.verts]
    out.faces = list(mesh.faces)
    return out


def _procedural_parts():
    """Articulated procedural SZ-84 briefcase fallback matching GLB geometry."""
    olive, dark, steel, brass = (61, 71, 54), (36, 42, 34), (32, 36, 42), (181, 146, 70)
    keys_c, red_g = (142, 150, 158), (184, 50, 42)
    base = Mesh()
    base.add(box(0.372, 0.100, 0.272, olive, center=(0.0, 0.050, 0.0)))
    base.add(box(0.180, 0.008, 0.244, (35, 39, 44), center=(0.082, 0.084, 0.0)))
    base.add(box(0.130, 0.048, 0.190, (194, 171, 130), center=(-0.095, 0.072, 0.0)))
    base.add(box(0.136, 0.018, 0.022, steel, center=(0.0, 0.058, -0.156)))
    for sx in (-0.112, 0.112):
        base.add(box(0.024, 0.034, 0.012, brass, center=(sx, 0.086, -0.140)))
    for k, pt in _DEFAULT_KEYS.items():
        kc = (154, 70, 43) if k == "ENT" else ((75, 82, 90) if k == "CLR" else keys_c)
        base.add(box(0.017, 0.010, 0.017, kc, center=(pt[0], pt[1] - 0.005, pt[2])))
    M._double_sided(base)

    # Open lid oriented around +Y/+Z from hinge (0, 0.105, +0.138)
    lid_raw = Mesh()
    lid_part = box(0.372, 0.028, 0.272, olive, center=(0.0, 0.014, -0.136))
    lid_raw.add(lid_part, rot_x(102.2), _DEFAULT_PIVOTS["hinge"])
    M._double_sided(lid_raw)

    guard_raw = Mesh()
    guard_raw.add(box(0.024, 0.030, 0.040, red_g, center=(0.140, 0.104, -0.012)))
    M._double_sided(guard_raw)

    lever_raw = Mesh()
    lever_raw.add(box(0.008, 0.024, 0.010, (196, 203, 210), center=(0.140, 0.098, -0.022)))
    M._double_sided(lever_raw)

    dial_raw = Mesh()
    dial_raw.add(box(0.020, 0.014, 0.020, brass, center=(0.140, 0.092, -0.078)))
    dial_raw.add(box(0.008, 0.005, 0.015, steel, center=(0.140, 0.100, -0.078)))
    M._double_sided(dial_raw)

    wire_raw = Mesh()
    wire_raw.add(box(0.050, 0.009, 0.012, (162, 52, 42), center=(-0.016, 0.108, 0.050)))
    M._double_sided(wire_raw)

    disp = Mesh()
    disp.add(box(0.084, 0.004, 0.034, (255, 176, 56), center=(0.069, 0.088, 0.072), emissive=True))
    M._double_sided(disp)

    beac = Mesh()
    beac.add(box(0.024, 0.014, 0.024, (255, 152, 32), center=(0.144, 0.096, 0.072), emissive=True))
    M._double_sided(beac)

    return _finalize_parts(
        {"base": base, "lid": lid_raw, "guard": guard_raw, "lever": lever_raw,
         "dial": dial_raw, "wire_red": wire_raw, "display": disp, "beacon": beac},
        dict(_DEFAULT_PIVOTS), dict(_DEFAULT_KEYS), -102.2, (0.144, 0.104, 0.072),
    )


def _finalize_parts(raw_map, pivots, keys, lid_closed_deg, led_loc):
    piv = {k: tuple(float(c) for c in pivots.get(k, v)) for k, v in _DEFAULT_PIVOTS.items()}
    kmap = {k: tuple(float(c) for c in keys.get(k, v)) for k, v in _DEFAULT_KEYS.items()}

    # Pre-shift articulated parts to their pivot so runtime rotation is pure rot(0,0,0).
    parts = {
        "base": raw_map["base"],
        "lid": _shift_mesh(raw_map["lid"], piv["hinge"]),
        "guard": _shift_mesh(raw_map["guard"], piv["guard"]),
        "lever": _shift_mesh(raw_map["lever"], piv["lever"]),
        "dial": _shift_mesh(raw_map["dial"], piv["dial"]),
        "wire_red": _shift_mesh(raw_map["wire_red"], piv["wire_red"]),
    }

    # Pre-tint display & beacon variants so GL packs them once (zero per-frame alloc).
    disp_variants = {}
    beac_variants = {}
    for name, rgb in _EMISSIVE_PAL.items():
        em = (name != "off")
        disp_variants[name] = _recolor_emissive(raw_map["display"], rgb, emissive=em)
        beac_variants[name] = _recolor_emissive(raw_map["beacon"], rgb, emissive=em)

    # Full open mesh (for backwards-compatible bomb_mesh()) and closed briefcase mesh.
    open_mesh = Mesh()
    for nm in ("base", "lid", "guard", "lever", "dial", "wire_red", "display", "beacon"):
        open_mesh.add(raw_map[nm])

    closed_mesh = Mesh()
    closed_mesh.add(raw_map["base"])
    closed_mesh.add(parts["lid"], rot_x(lid_closed_deg), piv["hinge"])

    return {
        "parts": parts,
        "display": disp_variants,
        "beacon": beac_variants,
        "open_mesh": open_mesh,
        "closed_mesh": closed_mesh,
        "pivots": piv,
        "keys": kmap,
        "lid_closed_deg": float(lid_closed_deg),
        "led": tuple(float(c) for c in led_loc),
    }


def bomb_parts():
    """Return cached articulated SZ-84 bundle (meshes, pivots, keypad keys)."""
    global _PARTS_CACHE
    if _PARTS_CACHE is not None:
        return _PARTS_CACHE
    try:
        from game.render3d_bridge import MESHES_DIR
        path = os.path.join(MESHES_DIR, "sz84_bomb.mesh.json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            meta = data.get("meta") or {}
            pfaces = meta.get("part_faces")
            verts = [tuple(float(c) for c in v) for v in data.get("verts", ())]
            faces = data.get("faces", ())
            if verts and faces and isinstance(pfaces, dict) and pfaces.get("lid"):
                raw_map = {}
                for pname in ("base", "lid", "guard", "lever", "dial", "wire_red", "display", "beacon"):
                    m = Mesh()
                    for fi in pfaces.get(pname, ()):
                        if 0 <= fi < len(faces):
                            f = faces[fi]
                            pts = [verts[int(i)] for i in f[0]]
                            col = tuple(int(c) for c in f[1][:3])
                            em = bool(f[2] == 1) if len(f) > 2 else False
                            m.face(pts, col, 2, True, em)
                    raw_map[pname] = m
                if raw_map["base"].faces and raw_map["lid"].faces:
                    _PARTS_CACHE = _finalize_parts(
                        raw_map,
                        meta.get("pivots") or _DEFAULT_PIVOTS,
                        meta.get("keys") or _DEFAULT_KEYS,
                        meta.get("lid_closed_deg", -102.2),
                        meta.get("led") or (0.144, 0.104, 0.072),
                    )
                    return _PARTS_CACHE
    except Exception:
        if "bomb_load" not in _LOGGED:
            _LOGGED.add("bomb_load")
            traceback.print_exc()
    _PARTS_CACHE = _procedural_parts()
    return _PARTS_CACHE


def bomb_mesh():
    """Back-compat helper returning ``(open_mesh, led_local_xyz)``."""
    bp = bomb_parts()
    return bp["open_mesh"], bp["led"]


def _led_mesh(col, size=0.026):
    key = (tuple(int(c) for c in col), round(float(size), 3))
    m = _LED_CACHE.get(key)
    if m is None:
        if len(_LED_CACHE) > 64:
            _LED_CACHE.clear()
        m = Mesh()
        m.add(box(size, size * 0.7, size, col, center=(0.0, 0.0, 0.0), emissive=True))
        _LED_CACHE[key] = m
    return m


def _submit_mesh_xform(r, mesh, mat9, pos, scale=1.0):
    if mesh is None or not mesh.faces:
        return
    ox, oy, oz = pos
    if scale != 1.0:
        verts = []
        for vx, vy, vz in mesh.verts:
            rv = m_apply(mat9, (vx * scale, vy * scale, vz * scale))
            verts.append((ox + rv[0], oy + rv[1], oz + rv[2]))
    else:
        verts = []
        for v in mesh.verts:
            rv = m_apply(mat9, v)
            verts.append((ox + rv[0], oy + rv[1], oz + rv[2]))
    faces = [(f[0], f[1], f[2], f[3], None, f[4]) for f in mesh.faces]
    r.add_dynamic(verts, faces)


# ── Shared mechanical choreography state (FPV + TPV + World Bomb) ──────────

def _key_strike_motion(code, u, keys_map):
    """Interpolate right fingertip along curved hops between physical keycaps."""
    n = len(code)
    pos_f = _clamp(u, 0.0, 0.9999) * n
    idx = min(n - 1, int(pos_f))
    f = pos_f - idx
    prev_k = keys_map[code[max(0, idx - 1)]]
    cur_k = keys_map[code[idx]]
    if f < 0.34:
        # Travel arc from previous key to next key
        tr = _smooth(f / 0.34)
        base = _lerp3(prev_k, cur_k, tr)
        lift = 0.026 + 0.018 * math.sin(tr * math.pi)
        tap = 0.0
    elif f < 0.62:
        # Crisp downward press onto keycap
        dn = _smooth((f - 0.34) / 0.28)
        base = cur_k
        lift = 0.026 * (1.0 - dn) + 0.002
        tap = dn
    else:
        # Quick spring-back release
        up = _smooth((f - 0.62) / 0.38)
        base = cur_k
        lift = 0.002 + 0.024 * up
        tap = 1.0 - up
    return (base[0], base[1] + lift, base[2]), tap, idx


def bomb_rig_state(action, progress, has_kit, t_s):
    """Compute exact mechanical & hand choreography in bomb-local coordinates."""
    bp = bomb_parts()
    piv = bp["pivots"]
    keys = bp["keys"]
    closed_deg = bp["lid_closed_deg"]
    p = _clamp(float(progress), 0.0, 1.0)

    # Rest anchors on the case walls
    l_rim = (-0.188, 0.072, -0.015)
    r_rim = (0.188, 0.072, -0.015)
    latch_r = (0.112, 0.098, -0.145)
    guard_pt = (piv["guard"][0], piv["guard"][1] + 0.028, piv["guard"][2] - 0.014)
    lever_pt = (piv["lever"][0], piv["lever"][1] + 0.026, piv["lever"][2])
    dial_pt = (piv["dial"][0], piv["dial"][1] + 0.022, piv["dial"][2])
    wire_pt = (piv["wire_red"][0], piv["wire_red"][1] + 0.018, piv["wire_red"][2])

    st = {
        "lid_deg": 0.0,
        "guard_deg": 0.0,
        "lever_deg": 0.0,
        "dial_deg": 0.0,
        "wire_cut": False,
        "display": "amber",
        "beacon": "amber_dim",
        "lhand": l_rim,
        "rhand": r_rim,
        "rrot": (0.0, 0.0, 0.0),      # (yaw, pitch, roll) deg
        "jolt_y": 0.0,
        "jolt_p": 0.0,
        "spark": None,
        "case_place": 0.0,
        "cam_crouch": 0.0,
        "cam_nod_p": 0.0,
        "cam_nod_r": 0.0,
    }

    if action == "plant":
        # 0.00-0.14: kneel & lift closed case
        # 0.14-0.28: flick latch & swing hinged lid wide open
        # 0.28-0.68: punch 4-4-7-1-7-4-2-ENT directly on physical keys
        # 0.68-0.80: flip red safety guard UP & throw arming toggle forward
        # 0.80-1.00: grip both walls & set armed case firmly onto site floor
        st["cam_crouch"] = 0.44 * _smooth(p / 0.16) * (1.0 - 0.15 * _smooth((p - 0.92) / 0.08))
        if p < 0.14:
            k = _smooth(p / 0.14)
            st["lid_deg"] = closed_deg
            st["display"] = "off"
            st["beacon"] = "off"
            st["lhand"] = l_rim
            st["rhand"] = _lerp3(r_rim, latch_r, k)
            st["rrot"] = (-10.0 * k, -10.0 * k, 0.0)
        elif p < 0.28:
            u = (p - 0.14) / 0.14
            if u < 0.28:
                # Flick brass front latch
                fl = _smooth(u / 0.28)
                st["lid_deg"] = closed_deg
                st["rhand"] = (latch_r[0], latch_r[1] + 0.012 * math.sin(fl * math.pi), latch_r[2])
                st["jolt_y"] = -0.006 * math.sin(fl * math.pi)
                st["display"] = "off"
                st["beacon"] = "off"
            else:
                # Swing lid open with crisp overshoot settle
                ou = (u - 0.28) / 0.72
                open_k = _ease_out_back(ou)
                st["lid_deg"] = closed_deg * (1.0 - min(1.04, open_k))
                # Right hand rides the lid front rim up, then settles toward keypad
                rad = math.radians(-st["lid_deg"])
                lid_rim = (
                    0.095,
                    piv["hinge"][1] + math.cos(rad) * 0.265 - math.sin(rad) * 0.04,
                    piv["hinge"][2] + math.sin(rad) * 0.265 + math.cos(rad) * 0.04,
                )
                k_start = (keys[PLANT_CODE[0]][0], keys[PLANT_CODE[0]][1] + 0.036, keys[PLANT_CODE[0]][2])
                st["rhand"] = _lerp3(lid_rim, k_start, _smooth((ou - 0.55) / 0.45))
                st["rrot"] = (-8.0, 14.0 * (1.0 - ou), -10.0)
                st["jolt_p"] = -2.4 * math.sin(min(1.0, ou) * math.pi)
                st["cam_nod_p"] = -1.2 * math.sin(min(1.0, ou) * math.pi)
                st["display"] = "amber_dim" if ou > 0.4 else "off"
                st["beacon"] = "amber_dim" if ou > 0.5 else "off"
        elif p < 0.68:
            u = (p - 0.28) / 0.40
            rh, tap, idx = _key_strike_motion(PLANT_CODE, u, keys)
            st["lid_deg"] = 0.0
            st["rhand"] = rh
            st["rrot"] = (-8.0, -14.0 * tap, -8.0)
            st["jolt_y"] = -0.005 * tap
            st["jolt_p"] = -1.4 * tap
            st["cam_nod_p"] = -0.55 * tap
            st["display"] = "amber_hi" if tap > 0.55 else "amber"
            st["beacon"] = "amber" if (tap > 0.45 or idx >= 6) else "amber_dim"
        elif p < 0.80:
            u = (p - 0.68) / 0.12
            ent_k = (keys["ENT"][0], keys["ENT"][1] + 0.025, keys["ENT"][2])
            if u < 0.46:
                # Flip red safety guard wide open (+108 deg)
                gu = u / 0.46
                st["guard_deg"] = 108.0 * _ease_out_back(gu)
                st["rhand"] = _lerp3(ent_k, (guard_pt[0], guard_pt[1] + 0.022 * gu, guard_pt[2] + 0.024 * gu), _smooth(gu))
                st["rrot"] = (6.0, 16.0 * gu, -6.0)
                st["display"] = "amber"
                st["beacon"] = "amber"
            else:
                # Throw silver toggle switch forward to ARMED!
                lu = (u - 0.46) / 0.54
                st["guard_deg"] = 108.0
                st["lever_deg"] = 42.0 * _smooth(lu)
                st["rhand"] = _lerp3(
                    (lever_pt[0], lever_pt[1] + 0.012, lever_pt[2] - 0.012),
                    (lever_pt[0], lever_pt[1] + 0.008, lever_pt[2] + 0.020),
                    _smooth(lu),
                )
                snap = math.sin(_clamp((lu - 0.35) / 0.50, 0.0, 1.0) * math.pi)
                st["jolt_y"] = -0.009 * snap
                st["jolt_p"] = -3.0 * snap
                st["cam_nod_p"] = -1.8 * snap
                armed = lu > 0.55
                st["display"] = "red" if armed else "amber_hi"
                st["beacon"] = "red" if armed else "amber"
        else:
            # Lower open armed case cleanly onto the site floor
            u = (p - 0.80) / 0.20
            pk = _smooth(u)
            st["lid_deg"] = 0.0
            st["guard_deg"] = 108.0
            st["lever_deg"] = 42.0
            st["case_place"] = pk
            st["lhand"] = _lerp3(l_rim, (-0.190, 0.068, 0.0), pk)
            st["rhand"] = _lerp3(
                (lever_pt[0], lever_pt[1] + 0.014, lever_pt[2] + 0.018),
                (0.190, 0.068, 0.0),
                _smooth(u / 0.45),
            )
            thud = math.sin(_clamp((u - 0.72) / 0.28, 0.0, 1.0) * math.pi)
            st["cam_nod_p"] = -2.8 * thud
            st["display"] = "red"
            st["beacon"] = "red" if (math.sin(t_s * 16.0) > -0.2) else "red_dim"
        return st

    # ── DEFUSE CHOREOGRAPHY (armed open bomb on site floor) ───────────────
    st["lid_deg"] = 0.0
    st["guard_deg"] = 108.0
    st["lever_deg"] = 42.0
    st["cam_crouch"] = 0.52 * _smooth(p / 0.14) * (1.0 - _smooth((p - 0.90) / 0.10))
    blink = math.sin(t_s * 18.0) > 0.0
    st["display"] = "red"
    st["beacon"] = "red" if blink else "red_dim"
    st["lhand"] = (-0.184, 0.078, -0.025)

    if has_kit:
        # Defuse Kit (3.5s): wire-snips cut red copper lead -> spin dial -> switch safe -> guard shut
        if p < 0.14:
            k = _smooth(p / 0.14)
            st["rhand"] = _lerp3((0.18, 0.18, -0.10), (wire_pt[0], wire_pt[1] + 0.036, wire_pt[2]), k)
            st["rrot"] = (-18.0 * k, -10.0 * k, 12.0 * k)
        elif p < 0.42:
            u = (p - 0.14) / 0.28
            if u < 0.52:
                al = _smooth(u / 0.52)
                st["rhand"] = (wire_pt[0], wire_pt[1] + 0.036 * (1.0 - al) + 0.004, wire_pt[2])
                st["rrot"] = (-22.0, -18.0 * al, 18.0)
            else:
                su = (u - 0.52) / 0.48
                jolt = math.sin(_clamp(su / 0.45, 0.0, 1.0) * math.pi)
                st["wire_cut"] = su > 0.22
                st["rhand"] = (wire_pt[0] + 0.012 * jolt, wire_pt[1] + 0.006 + 0.028 * _smooth(su), wire_pt[2])
                st["rrot"] = (-22.0 + 10.0 * jolt, -24.0 + 18.0 * su, 18.0 - 16.0 * jolt)
                st["jolt_y"] = -0.008 * jolt
                st["cam_nod_r"] = -2.2 * jolt
                if 0.16 < su < 0.62:
                    st["spark"] = wire_pt
                st["display"] = "amber" if st["wire_cut"] else "red"
        elif p < 0.68:
            u = (p - 0.42) / 0.26
            st["wire_cut"] = True
            st["display"] = "amber"
            if u < 0.35:
                k = _smooth(u / 0.35)
                st["rhand"] = _lerp3((wire_pt[0], wire_pt[1] + 0.032, wire_pt[2]), dial_pt, k)
                st["rrot"] = (-10.0 * (1.0 - k), -12.0, 8.0)
            else:
                du = (u - 0.35) / 0.65
                st["dial_deg"] = 180.0 * _smooth(du)
                st["rhand"] = (dial_pt[0], dial_pt[1] + 0.008, dial_pt[2])
                st["rrot"] = (0.0, -14.0, -28.0 * math.sin(du * math.pi))
                st["cam_nod_r"] = 1.1 * math.sin(du * math.pi * 2.0)
        elif p < 0.86:
            u = (p - 0.68) / 0.18
            st["wire_cut"] = True
            st["dial_deg"] = 180.0
            if u < 0.50:
                lu = _smooth(u / 0.50)
                st["lever_deg"] = 42.0 * (1.0 - lu)
                st["rhand"] = _lerp3(dial_pt, (lever_pt[0], lever_pt[1] + 0.010, lever_pt[2] - 0.012 * lu), lu)
                st["display"] = "amber_hi" if lu > 0.6 else "amber"
            else:
                gu = _smooth((u - 0.50) / 0.50)
                st["lever_deg"] = 0.0
                st["guard_deg"] = 108.0 * (1.0 - gu)
                st["rhand"] = (guard_pt[0], guard_pt[1] + 0.016 * (1.0 - gu), guard_pt[2] + 0.016 * (1.0 - gu))
                st["jolt_y"] = -0.006 * math.sin(gu * math.pi)
                st["cam_nod_p"] = -1.6 * math.sin(gu * math.pi)
                st["display"] = "green" if gu > 0.5 else "amber"
                st["beacon"] = "green" if gu > 0.5 else "amber"
        else:
            u = (p - 0.86) / 0.14
            st["wire_cut"] = True
            st["dial_deg"] = 180.0
            st["lever_deg"] = 0.0
            st["guard_deg"] = 0.0
            st["display"] = "green"
            st["beacon"] = "green"
            st["rhand"] = _lerp3(guard_pt, (0.20, 0.18, -0.10), _smooth(u))
        return st

    # Manual Defuse (6.0s): override keypad -> crank dial 3 detents -> toggle safe -> pull wire
    if p < 0.12:
        k = _smooth(p / 0.12)
        k0 = keys[DEFUSE_CODE[0]]
        st["rhand"] = _lerp3((0.18, 0.18, -0.10), (k0[0], k0[1] + 0.032, k0[2]), k)
    elif p < 0.36:
        u = (p - 0.12) / 0.24
        rh, tap, _idx = _key_strike_motion(DEFUSE_CODE, u, keys)
        st["rhand"] = rh
        st["rrot"] = (-8.0, -14.0 * tap, -6.0)
        st["jolt_y"] = -0.004 * tap
        st["cam_nod_p"] = -0.45 * tap
        st["display"] = "amber_hi" if tap > 0.55 else "red"
    elif p < 0.56:
        u = (p - 0.36) / 0.20
        if u < 0.22:
            k = _smooth(u / 0.22)
            k_end = keys[DEFUSE_CODE[-1]]
            st["rhand"] = _lerp3((k_end[0], k_end[1] + 0.025, k_end[2]), dial_pt, k)
        else:
            du = (u - 0.22) / 0.78
            # 3 crisp stepped detents on brass rotary dial
            step_i = min(2, int(du * 3.0))
            sf = _smooth((du * 3.0) - step_i)
            st["dial_deg"] = (step_i + sf) * 70.0
            st["rhand"] = (dial_pt[0], dial_pt[1] + 0.008, dial_pt[2])
            st["rrot"] = (0.0, -12.0, -24.0 * math.sin(sf * math.pi))
            st["cam_nod_r"] = 0.8 * math.sin(sf * math.pi)
            st["display"] = "amber" if step_i >= 1 else "red"
    elif p < 0.72:
        u = (p - 0.56) / 0.16
        st["dial_deg"] = 210.0
        st["display"] = "amber"
        if u < 0.55:
            lu = _smooth(u / 0.55)
            st["lever_deg"] = 42.0 * (1.0 - lu)
            st["rhand"] = _lerp3(dial_pt, (lever_pt[0], lever_pt[1] + 0.010, lever_pt[2] - 0.012 * lu), lu)
            st["jolt_p"] = -1.8 * math.sin(lu * math.pi)
        else:
            gu = _smooth((u - 0.55) / 0.45)
            st["lever_deg"] = 0.0
            st["guard_deg"] = 108.0 * (1.0 - gu)
            st["rhand"] = (guard_pt[0], guard_pt[1] + 0.015 * (1.0 - gu), guard_pt[2] + 0.015 * (1.0 - gu))
    elif p < 0.88:
        # Reach across to red copper lead and yank it loose with sparks
        u = (p - 0.72) / 0.16
        st["dial_deg"] = 210.0
        st["lever_deg"] = 0.0
        st["guard_deg"] = 0.0
        if u < 0.40:
            k = _smooth(u / 0.40)
            st["rhand"] = _lerp3(guard_pt, (wire_pt[0], wire_pt[1] + 0.018, wire_pt[2]), k)
            st["rrot"] = (-20.0 * k, -14.0, 14.0 * k)
            st["display"] = "amber"
        else:
            yu = (u - 0.40) / 0.60
            tug = math.sin(_clamp(yu / 0.55, 0.0, 1.0) * math.pi)
            st["wire_cut"] = yu > 0.35
            st["rhand"] = (wire_pt[0] - 0.010 * tug, wire_pt[1] + 0.012 + 0.055 * _smooth(yu), wire_pt[2])
            st["rrot"] = (-22.0, -8.0 + 18.0 * yu, 18.0)
            st["jolt_y"] = -0.008 * tug
            st["cam_nod_r"] = -2.4 * tug
            if 0.25 < yu < 0.68:
                st["spark"] = wire_pt
            st["display"] = "green" if st["wire_cut"] else "amber"
            st["beacon"] = "green" if st["wire_cut"] else "amber"
    else:
        u = (p - 0.88) / 0.12
        st["dial_deg"] = 210.0
        st["lever_deg"] = 0.0
        st["guard_deg"] = 0.0
        st["wire_cut"] = True
        st["display"] = "green"
        st["beacon"] = "green"
        st["rhand"] = _lerp3((wire_pt[0], wire_pt[1] + 0.068, wire_pt[2]), (0.20, 0.18, -0.10), _smooth(u))
    return st


def fpv_camera_offsets(action, progress, has_kit, reduced_motion=False):
    """Return ``(crouch_y, pitch_bias_deg, nod_pitch_deg, nod_roll_deg)``."""
    if action not in ("plant", "defuse"):
        return 0.0, 0.0, 0.0, 0.0
    st = bomb_rig_state(action, progress, has_kit, 0.0)
    crouch = st["cam_crouch"] * (0.35 if reduced_motion else 1.0)
    k = _smooth(float(progress) / 0.16) * (1.0 - _smooth((float(progress) - 0.90) / 0.10))
    pitch_bias = (-6.0 if action == "plant" else -11.0) * k * (0.35 if reduced_motion else 1.0)
    if reduced_motion:
        return crouch, pitch_bias, 0.0, 0.0
    return crouch, pitch_bias, st["cam_nod_p"], st["cam_nod_r"]


# ── Cached FPV glove & dynamic shoulder-anchored forearm meshes ────────────

def _defuse_tool_mesh():
    """Detailed insulated wire-snips / multi-tool mesh (tip at local origin)."""
    global _TOOL_MESH
    if _TOOL_MESH is not None:
        return _TOOL_MESH
    m = Mesh()
    steel, steel_hi = (152, 162, 174), (196, 206, 218)
    grip_a, grip_b = (212, 118, 34), (176, 48, 36)
    # Angled twin steel cutter jaws meeting cleanly at (0, 0, 0)
    M._add_box_rot(m, 0.005, 0.009, 0.036, steel_hi, (-0.005, 0.004, -0.014), ry=14.0, rx=-10.0)
    M._add_box_rot(m, 0.005, 0.009, 0.036, steel_hi, (0.005, 0.004, -0.014), ry=-14.0, rx=-10.0)
    # Pivot rivet collar
    M._add_box_rot(m, 0.016, 0.012, 0.014, steel, (0.0, 0.007, -0.032), rx=-10.0)
    # Twin insulated ergonomic handles extending back into palm
    M._add_box_rot(m, 0.009, 0.011, 0.072, grip_a, (-0.011, 0.014, -0.068), ry=-8.0, rx=-12.0)
    M._add_box_rot(m, 0.009, 0.011, 0.072, grip_b, (0.011, 0.014, -0.068), ry=8.0, rx=-12.0)
    M._double_sided(m)
    _TOOL_MESH = m
    return m


def _build_action_hands(arms, has_kit=False):
    """Build cached gloved hands (palm/fingers) + dynamic forearm sleeves.

    Forearms are separate cached meshes oriented along ``+Z`` from wrist (0,0,0)
    to shoulder (0,0,0.56) so they connect seamlessly to camera shoulders at any
    hand position without floating wrists or per-frame GL repacking.
    """
    key = (arms[0], bool(has_kit))
    hit = _HAND_CACHE.get(key)
    if hit is not None:
        return hit
    _tag, glove, glove_hi, knuckle, strap, sleeve, cuff, accent = arms
    dark_g = (max(0, glove[0] - 10), max(0, glove[1] - 10), max(0, glove[2] - 10))
    gcols = {"top": glove_hi, "bottom": dark_g}

    # Left bracing glove (origin at inner palm resting on case left wall)
    lh = Mesh()
    M._add_box_rot(lh, 0.022, 0.050, 0.068, glove, (-0.008, -0.004, -0.014), rz=8.0, cols=gcols)
    M._add_box_rot(lh, 0.012, 0.042, 0.020, knuckle, (-0.018, 0.002, 0.008), rz=8.0)
    # Thumb resting along top bezel rim
    M._add_box_rot(lh, 0.014, 0.014, 0.044, glove_hi, (0.006, 0.026, 0.012), ry=12.0, cols=gcols)
    # Four fingers curled under left side bumper
    for i in range(4):
        M._add_box_rot(lh, 0.028, 0.011, 0.013, glove,
                       (0.010, -0.024, -0.016 + i * 0.015), rz=-14.0, cols=gcols)
    M._double_sided(lh)

    # Right working glove (origin at index fingertip / wire-snip jaw tip)
    rh = Mesh()
    if has_kit:
        rh.add(_defuse_tool_mesh())
        # Palm & curled fingers gripping the insulated tool handles
        M._add_box_rot(rh, 0.046, 0.030, 0.064, glove, (0.006, 0.018, -0.072), rx=-10.0, cols=gcols)
        M._add_box_rot(rh, 0.042, 0.012, 0.018, knuckle, (0.006, 0.032, -0.048), rx=-10.0)
        M._add_box_rot(rh, 0.014, 0.014, 0.042, glove_hi, (-0.014, 0.024, -0.052), ry=-14.0, cols=gcols)
        for i in range(4):
            M._add_box_rot(rh, 0.036, 0.011, 0.012, glove,
                           (0.004, 0.002, -0.048 - i * 0.013), rx=10.0, cols=gcols)
        rh_wrist = (0.012, 0.016, -0.102)
    else:
        # Expressive gloved hand with extended arched index finger (tip at 0,0,0)
        M._add_box_rot(rh, 0.012, 0.012, 0.024, glove_hi, (0.0, 0.008, -0.009), rx=-32.0, cols=gcols)
        M._add_box_rot(rh, 0.013, 0.013, 0.028, glove, (0.002, 0.020, -0.030), rx=-18.0, cols=gcols)
        # Palm + armored knuckle bridge
        M._add_box_rot(rh, 0.050, 0.024, 0.060, glove, (0.018, 0.028, -0.068), rx=-12.0, cols=gcols)
        M._add_box_rot(rh, 0.046, 0.012, 0.018, knuckle, (0.018, 0.040, -0.044), rx=-12.0)
        # Tucked thumb + three curled fingers
        M._add_box_rot(rh, 0.013, 0.014, 0.034, glove, (-0.010, 0.016, -0.050), ry=18.0, rx=-14.0, cols=gcols)
        for i in range(3):
            M._add_box_rot(rh, 0.012, 0.022, 0.018, glove,
                           (0.015 + i * 0.013, 0.012, -0.044), rx=26.0, cols=gcols)
        rh_wrist = (0.024, 0.026, -0.096)
    M._double_sided(rh)

    # Cached wrist-to-shoulder sleeves extending along +Z from (0,0,0) -> (0,0,0.56)
    def _make_sleeve(with_accent):
        sm = Mesh()
        M._add_tapered_limb(sm, (0.0, 0.0, 0.0), (0.0, 0.0, 0.052), 0.022, 0.024, 0.026, 0.028, glove)
        M._add_tapered_limb(sm, (0.0, 0.0, 0.046), (0.0, 0.0, 0.070), 0.028, 0.029, 0.029, 0.030, strap)
        M._add_tapered_limb(sm, (0.0, 0.0, 0.066), (0.0, 0.0, 0.130), 0.033, 0.034, 0.037, 0.038, cuff, sides=8)
        M._add_tapered_limb(sm, (0.0, 0.0, 0.124), (0.0, 0.0, 0.560), 0.037, 0.038, 0.052, 0.054, sleeve, sides=8)
        if with_accent and accent:
            M._add_tapered_limb(sm, (0.0, 0.0, 0.250), (0.0, 0.0, 0.300),
                                0.044, 0.046, 0.046, 0.048, accent, sides=8, cap0=False, cap1=False)
        M._double_sided(sm)
        return sm

    l_sleeve = _make_sleeve(True)
    r_sleeve = _make_sleeve(False)
    lh_wrist = (-0.012, -0.008, -0.048)

    out = (lh, rh, l_sleeve, r_sleeve, lh_wrist, rh_wrist)
    _HAND_CACHE[key] = out
    return out


# ── FPV articulated SZ-84 + hands builder ──────────────────────────────────

def _append_bomb_fpv(parts_out, bp, st, case_org, case_cols):
    """Append all articulated SZ-84 sub-parts into ``parts_out`` for FPV."""
    p = bp["parts"]
    piv = bp["pivots"]

    def _to_w(loc):
        off = _apply_cols(case_cols, loc)
        return (case_org[0] + off[0], case_org[1] + off[1], case_org[2] + off[2])

    parts_out.append((p["base"], case_org, case_cols, 1.0))
    parts_out.append((bp["display"][st["display"]], case_org, case_cols, 1.0))
    parts_out.append((bp["beacon"][st["beacon"]], case_org, case_cols, 1.0))

    # Articulated hinged lid (rot_x(deg) -> _euler_cols(0, -deg, 0))
    lid_cols = _mul_cols(case_cols, _euler_cols(0.0, math.radians(-st["lid_deg"]), 0.0))
    parts_out.append((p["lid"], _to_w(piv["hinge"]), lid_cols, 1.0))

    # Red toggle safety guard (flips up & back toward +Z)
    grd_cols = _mul_cols(case_cols, _euler_cols(0.0, math.radians(-st["guard_deg"]), 0.0))
    parts_out.append((p["guard"], _to_w(piv["guard"]), grd_cols, 1.0))

    # Silver arming toggle lever
    lev_cols = _mul_cols(case_cols, _euler_cols(0.0, math.radians(-st["lever_deg"]), 0.0))
    parts_out.append((p["lever"], _to_w(piv["lever"]), lev_cols, 1.0))

    # Brass rotary dial (spins around +Y)
    dial_cols = _mul_cols(case_cols, _euler_cols(math.radians(st["dial_deg"]), 0.0, 0.0))
    parts_out.append((p["dial"], _to_w(piv["dial"]), dial_cols, 1.0))

    # Red copper detonator lead (sprung up & offset when severed)
    if not st["wire_cut"]:
        parts_out.append((p["wire_red"], _to_w(piv["wire_red"]), case_cols, 1.0))
    else:
        cut_cols = _mul_cols(case_cols, _euler_cols(math.radians(24.0), math.radians(38.0), math.radians(-22.0)))
        w_piv = (piv["wire_red"][0] - 0.012, piv["wire_red"][1] + 0.014, piv["wire_red"][2])
        parts_out.append((p["wire_red"], _to_w(w_piv), cut_cols, 1.0))


def build_fpv_parts(action, progress, has_kit, arms, eye, fwd, rgt, up, t_s):
    """Build FPV world-space parts for active bomb planting or defusing.

    Returns ``(parts_draw, gun_dip_k)`` matching ``game.fpv3d``'s
    ``[(mesh, origin, world_cols, scale), ...]`` format.
    """
    if action not in ("plant", "defuse"):
        return [], 0.0
    p = _clamp(float(progress), 0.0, 1.0)
    in_k = _smooth(p / 0.14)
    out_k = 1.0 - _smooth((p - 0.92) / 0.08) if p > 0.92 else 1.0
    cam_cols = (rgt, up, fwd)

    def cam_to_world(cx, cy, cz):
        return (
            eye[0] + rgt[0] * cx + up[0] * cy + fwd[0] * cz,
            eye[1] + rgt[1] * cx + up[1] * cy + fwd[1] * cz,
            eye[2] + rgt[2] * cx + up[2] * cy + fwd[2] * cz,
        )

    bp = bomb_parts()
    st = bomb_rig_state(action, p, has_kit, t_s)
    lh_mesh, rh_mesh, l_slv, r_slv, lh_wrist_loc, rh_wrist_loc = _build_action_hands(
        arms, has_kit=(action == "defuse" and has_kit),
    )

    if action == "plant":
        raise_k = _smooth(p / 0.14)
        place_k = st["case_place"]
        # Case lifts into lap/chest view, tilts deck (+Y) toward viewer (+pitch),
        # then flattens and drops cleanly down toward the floor at end of plant.
        case_x = -0.012 * (1.0 - place_k)
        case_y = -0.34 + 0.155 * raise_k - 0.25 * place_k + st["jolt_y"]
        case_z = 0.44 + 0.09 * place_k
        case_pitch = (36.0 * raise_k * (1.0 - 0.85 * place_k)) + st["jolt_p"]
        case_yaw = -6.0 * raise_k * (1.0 - place_k)
        case_cant = 3.5 * raise_k * (1.0 - place_k)
        dip = min(1.0, raise_k * 1.18)
    else:
        # Defuse: grounded low in front of the kneeling defender (not floating at eye level!)
        rise_k = _smooth(p / 0.14)
        exit_k = _smooth((p - 0.88) / 0.12)
        case_x = 0.0
        case_y = -0.36 + 0.135 * rise_k - 0.14 * exit_k + st["jolt_y"]
        case_z = 0.48 + 0.04 * exit_k
        case_pitch = 32.0 * (1.0 - 0.35 * exit_k) + st["jolt_p"]
        case_yaw = 3.0
        case_cant = -2.0
        dip = min(1.0, in_k * out_k * 1.18)

    case_cols = _mul_cols(
        cam_cols,
        _euler_cols(math.radians(case_yaw), math.radians(case_pitch), math.radians(case_cant)),
    )
    case_org = cam_to_world(case_x, case_y, case_z)

    parts = []
    _append_bomb_fpv(parts, bp, st, case_org, case_cols)

    def _bomb_w(loc):
        off = _apply_cols(case_cols, loc)
        return (case_org[0] + off[0], case_org[1] + off[1], case_org[2] + off[2])

    # Left bracing hand + shoulder-anchored forearm
    lh_org = _bomb_w(st["lhand"])
    lh_cols = _mul_cols(case_cols, _euler_cols(math.radians(6.0), math.radians(-8.0), 0.0))
    parts.append((lh_mesh, lh_org, lh_cols, 1.0))

    lw_off = _apply_cols(lh_cols, lh_wrist_loc)
    lw_w = (lh_org[0] + lw_off[0], lh_org[1] + lw_off[1], lh_org[2] + lw_off[2])
    l_sh = cam_to_world(-0.28, -0.38, -0.06)
    l_slv_cols = _basis_along((l_sh[0] - lw_w[0], l_sh[1] - lw_w[1], l_sh[2] - lw_w[2]), up_hint=up)
    parts.append((l_slv, lw_w, l_slv_cols, 1.0))

    # Right working hand (typing / flipping guard / spinning dial / snipping wire)
    rh_org = _bomb_w(st["rhand"])
    ry_d, rp_d, rr_d = st["rrot"]
    rh_cols = _mul_cols(case_cols, _euler_cols(math.radians(ry_d), math.radians(rp_d), math.radians(rr_d)))
    parts.append((rh_mesh, rh_org, rh_cols, 1.0))

    rw_off = _apply_cols(rh_cols, rh_wrist_loc)
    rw_w = (rh_org[0] + rw_off[0], rh_org[1] + rw_off[1], rh_org[2] + rw_off[2])
    r_sh = cam_to_world(0.28, -0.38, -0.06)
    r_slv_cols = _basis_along((r_sh[0] - rw_w[0], r_sh[1] - rw_w[1], r_sh[2] - rw_w[2]), up_hint=up)
    parts.append((r_slv, rw_w, r_slv_cols, 1.0))

    # Electrical spark burst when severing the red copper detonator lead
    if st["spark"] is not None:
        sp_w = _bomb_w(st["spark"])
        for i in range(3):
            ang = t_s * 34.0 + i * 2.1
            sp_p = (
                sp_w[0] + rgt[0] * math.cos(ang) * 0.018 + up[0] * (0.012 + 0.014 * abs(math.sin(ang))),
                sp_w[1] + rgt[1] * math.cos(ang) * 0.018 + up[1] * (0.012 + 0.014 * abs(math.sin(ang))),
                sp_w[2] + rgt[2] * math.cos(ang) * 0.018 + up[2] * (0.012 + 0.014 * abs(math.sin(ang))),
            )
            col = (255, 236, 152) if i == 0 else (150, 228, 255)
            parts.append((_led_mesh(col, 0.013), sp_p, case_cols, 1.0))

    return parts, dip


# ── World-space articulated SZ-84 submit helper (TPV plant & world bomb) ───

def _draw_articulated_world_bomb(r, st, mat9, pos, scale=1.0):
    bp = bomb_parts()
    p = bp["parts"]
    piv = bp["pivots"]

    def _piv_w(loc):
        rv = m_apply(mat9, (loc[0] * scale, loc[1] * scale, loc[2] * scale))
        return (pos[0] + rv[0], pos[1] + rv[1], pos[2] + rv[2])

    _submit_mesh_xform(r, p["base"], mat9, pos, scale=scale)
    _submit_mesh_xform(r, bp["display"][st["display"]], mat9, pos, scale=scale)
    _submit_mesh_xform(r, bp["beacon"][st["beacon"]], mat9, pos, scale=scale)
    _submit_mesh_xform(r, p["lid"], m_mul(mat9, rot_x(st["lid_deg"])), _piv_w(piv["hinge"]), scale=scale)
    _submit_mesh_xform(r, p["guard"], m_mul(mat9, rot_x(st["guard_deg"])), _piv_w(piv["guard"]), scale=scale)
    _submit_mesh_xform(r, p["lever"], m_mul(mat9, rot_x(st["lever_deg"])), _piv_w(piv["lever"]), scale=scale)
    _submit_mesh_xform(r, p["dial"], m_mul(mat9, rot_y(st["dial_deg"])), _piv_w(piv["dial"]), scale=scale)
    if not st["wire_cut"]:
        _submit_mesh_xform(r, p["wire_red"], mat9, _piv_w(piv["wire_red"]), scale=scale)
    else:
        wmat = m_mul(mat9, m_mul(rot_y(24.0), rot_x(-36.0)))
        wpos = _piv_w((piv["wire_red"][0] - 0.010, piv["wire_red"][1] + 0.014, piv["wire_red"][2]))
        _submit_mesh_xform(r, p["wire_red"], wmat, wpos, scale=scale)


def _planting_bomb_xform(pos_world, yaw_deg, progress):
    """Shared world ``(mat9, pos)`` for TPV planting bomb + IK hand locking."""
    p = _clamp(float(progress), 0.0, 1.0)
    place_k = _smooth((p - 0.80) / 0.20)
    yr = math.radians(yaw_deg)
    fwd_x, fwd_z = math.sin(yr), math.cos(yr)
    dist = 0.34 + 0.14 * place_k
    by = 0.42 * (1.0 - place_k)
    bx = pos_world[0] + fwd_x * dist
    bz = pos_world[2] + fwd_z * dist
    # Tilted slightly toward the kneeling planter (-rot_x tips +Y toward -Z)
    rmat = m_mul(rot_y(yaw_deg), rot_x(-20.0 * (1.0 - place_k)))
    return rmat, (bx, by, bz)


# ── TPV (Third-Person / OTS & Remote) kneeling IK + slung gun + carried bomb

def tpv_action_pose(base, action, progress, t_s, *, hum=None, pos=None, yaw=None,
                    bomb_pos=None, bomb_yaw=None, has_kit=False):
    """Return a grounded kneeling Humanoid pose with IK locked onto the SZ-84."""
    pose = dict(base)
    p = _clamp(float(progress), 0.0, 1.0)
    k = _smooth(p / 0.16)
    st = bomb_rig_state(action, p, has_kit, t_s)
    place_k = st["case_place"]

    # Grounded combat kneel (left knee up supporting weight, right knee lowered)
    pose["lhip_p"] = 78.0 * k
    pose["lkn"] = 110.0 * k
    pose["lank"] = 16.0 * k
    pose["rhip_p"] = 42.0 * k
    pose["rkn"] = 98.0 * k
    pose["rank"] = 18.0 * k
    pose["lift"] = 0.0

    if action == "plant":
        pose["spine"] = 24.0 * k + 16.0 * place_k + st["jolt_p"] * 0.4
        pose["head_p"] = 30.0 * k + 10.0 * place_k
        # Fallback arm angles before IK
        pose["lsh_p"] = 50.0 * k + 12.0 * place_k
        pose["lsh_r"] = -12.0 * k
        pose["lel"] = 76.0 * k - 22.0 * place_k
        pose["rsh_p"] = 54.0 * k + 12.0 * place_k
        pose["rsh_r"] = -12.0 * k
        pose["rel"] = 80.0 * k - 24.0 * place_k
    else:
        pose["spine"] = 38.0 * k + st["jolt_p"] * 0.35
        pose["head_p"] = 38.0 * k
        pose["lsh_p"] = 66.0 * k
        pose["lsh_r"] = -10.0 * k
        pose["lel"] = 46.0 * k
        pose["rsh_p"] = 68.0 * k
        pose["rsh_r"] = -8.0 * k
        pose["rel"] = 48.0 * k

    # True 2-bone arm IK onto the live SZ-84 case edges, keypad, switch, & wire
    if hum is not None and pos is not None and yaw is not None and k > 0.25:
        try:
            if action == "plant":
                bmat, bpos = _planting_bomb_xform(pos, yaw, p)
            elif bomb_pos is not None:
                byw = 24.0 if bomb_yaw is None else float(bomb_yaw)
                bmat = rot_y(byw)
                # Clamp reach cleanly if defender is standing near outer edge of defuse radius
                dx_b, dz_b = bomb_pos[0] - pos[0], bomb_pos[2] - pos[2]
                d_b = math.hypot(dx_b, dz_b)
                if d_b > 0.62:
                    s = 0.56 / d_b
                    bpos = (pos[0] + dx_b * s, 0.08, pos[2] + dz_b * s)
                else:
                    bpos = (bomb_pos[0], 0.0, bomb_pos[2])
            else:
                bmat, bpos = _planting_bomb_xform(pos, yaw, 1.0)

            lo = m_apply(bmat, st["lhand"])
            ro = m_apply(bmat, st["rhand"])
            lt = (bpos[0] + lo[0], bpos[1] + lo[1], bpos[2] + lo[2])
            rt = (bpos[0] + ro[0], bpos[1] + ro[1], bpos[2] + ro[2])
            yr = math.radians(yaw)
            fx, fz = math.sin(yr), math.cos(yr)
            rx, rz = math.cos(yr), -math.sin(yr)
            l_pole = (-rx * 0.7 - fx * 0.5, -0.55, -rz * 0.7 - fz * 0.5)
            r_pole = (rx * 0.7 - fx * 0.5, -0.55, rz * 0.7 - fz * 0.5)
            pose = solve_arm(hum, pose, pos, yaw, "l", lt, pole=l_pole)
            pose = solve_arm(hum, pose, pos, yaw, "r", rt, pole=r_pole)
        except Exception:
            pass
    return pose


def draw_tpv_slung_weapon(r, places, root, rig, look):
    """Draw the player's weapon slung diagonally across their back during plant/defuse."""
    from ui import mp3d
    tslot = next((pl for pl in (places or ()) if pl[0] == 1), None)
    if tslot is None:
        return
    tm, tt = tslot[2], tslot[3]
    gk = mp3d.FINISH_BY_RIG.get(rig)
    fin = look.get("finish", {}).get(gk) if (gk and isinstance(look, dict)) else None
    wmesh, _mz = mp3d.gun(rig, fin)
    off = m_apply(tm, (-0.06, 0.16, -0.17))
    pos = (root[0] + tt[0] + off[0], root[1] + tt[1] + off[1], root[2] + tt[2] + off[2])
    rmat = m_mul(tm, m_mul(rot_y(90.0), m_mul(rot_x(46.0), rot_z(12.0))))
    _submit_mesh_xform(r, wmesh, rmat, pos, scale=0.88)


def draw_tpv_defuse_tool(r, places, root):
    """Draw insulated wire-snips in the right hand of a TPV defender with a Kit."""
    rslot = next((pl for pl in (places or ()) if pl[0] == 12), None)
    if rslot is None:
        return
    fm, ft = rslot[2], rslot[3]
    off = m_apply(fm, (0.0, -0.26, 0.03))
    pos = (root[0] + ft[0] + off[0], root[1] + ft[1] + off[1], root[2] + ft[2] + off[2])
    rmat = m_mul(fm, rot_x(65.0))
    _submit_mesh_xform(r, _defuse_tool_mesh(), rmat, pos, scale=1.25)


def draw_tpv_carried_bomb(r, places, root):
    """Draw the CLOSED latched SZ-84 briefcase strapped cleanly onto the carrier's back."""
    tslot = next((pl for pl in (places or ()) if pl[0] == 1), None)
    if tslot is None:
        return
    tm, tt = tslot[2], tslot[3]
    bp = bomb_parts()
    off = m_apply(tm, (0.0, 0.08, -0.175))
    pos = (root[0] + tt[0] + off[0], root[1] + tt[1] + off[1], root[2] + tt[2] + off[2])
    # Flat closed briefcase flush against back (handle pointing up, top lid facing out)
    rmat = m_mul(tm, rot_x(-90.0))
    _submit_mesh_xform(r, bp["closed_mesh"], rmat, pos, scale=0.82)


def draw_tpv_planting_bomb(r, pos_world, yaw_deg, progress, t_s):
    """Draw the articulated SZ-84 case opening, arming & setting down in TPV."""
    st = bomb_rig_state("plant", progress, False, t_s)
    rmat, bpos = _planting_bomb_xform(pos_world, yaw_deg, progress)
    _draw_articulated_world_bomb(r, st, rmat, bpos, scale=1.0)


def _unit_ico():
    """Cached unit-radius icosahedron ``(verts, tris)`` for smooth volumetric blast lobes."""
    global _ICO_SPHERE
    if _ICO_SPHERE is not None:
        return _ICO_SPHERE
    phi = (1.0 + math.sqrt(5.0)) * 0.5
    raw = (
        (-1, phi, 0), (1, phi, 0), (-1, -phi, 0), (1, -phi, 0),
        (0, -1, phi), (0, 1, phi), (0, -1, -phi), (0, 1, -phi),
        (phi, 0, -1), (phi, 0, 1), (-phi, 0, -1), (-phi, 0, 1),
    )
    verts = []
    for x, y, z in raw:
        ln = math.sqrt(x * x + y * y + z * z)
        verts.append((x / ln, y / ln, z / ln))
    tris = (
        (0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
        (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
        (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
        (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1),
    )
    _ICO_SPHERE = (verts, tris)
    return _ICO_SPHERE


def _blast_blob(rad, col_hi, col_lo, *, squish_y=1.0, emissive=True):
    """Volumetric 20-face shaded blast sphere with hot-to-cool vertical gradient."""
    verts, tris = _unit_ico()
    m = Mesh()
    sv = [(x * rad, y * rad * squish_y, z * rad) for x, y, z in verts]
    for a, b, c in tris:
        ny = (verts[a][1] + verts[b][1] + verts[c][1]) / 3.0
        k = _clamp(0.5 + 0.55 * ny, 0.0, 1.0)
        col = (
            int(col_lo[0] + (col_hi[0] - col_lo[0]) * k),
            int(col_lo[1] + (col_hi[1] - col_lo[1]) * k),
            int(col_lo[2] + (col_hi[2] - col_lo[2]) * k),
        )
        m.face([sv[a], sv[b], sv[c]], col, 2, True, emissive)
    return m


def _add_ring_band(verts, faces, cx, cz, r0, r1, y0, y1, col, n=20, layer=2, emissive=True):
    for i in range(n):
        a0 = math.tau * i / float(n)
        a1 = math.tau * (i + 1) / float(n)
        c0, s0, c1, s1 = math.cos(a0), math.sin(a0), math.cos(a1), math.sin(a1)
        b = len(verts)
        verts.extend((
            (cx + c0 * r0, y0, cz + s0 * r0),
            (cx + c0 * r1, y1, cz + s0 * r1),
            (cx + c1 * r1, y1, cz + s1 * r1),
            (cx + c1 * r0, y0, cz + s1 * r0),
        ))
        faces.append(((b, b + 1, b + 2, b + 3), col, layer, True, None, emissive))


def draw_world_bomb(r, defusal, t_s, K_3D, explode_age=None, explode_pos=None):
    """Draw dropped, planted, live-defusing, defused, or detonating SZ-84 in 3D."""
    if not defusal:
        return None
    bs = defusal.get("bs", "")
    bx = float(defusal.get("bx", 0.0)) * K_3D
    bz = -float(defusal.get("by", 0.0)) * K_3D

    # 100% GPU-native HDR detonation (0 CPU sprite callbacks so GL keeps full HDR bloom!)
    if explode_age is not None and 0.0 <= explode_age < 3.8:
        if explode_pos is not None:
            bx, bz = float(explode_pos[0]), float(explode_pos[1])
        age = float(explode_age)
        u = age / 3.8
        fade = max(0.0, 1.0 - u)

        # 1. Expanding charred blast crater + incandescent magma-ember bed (layer 1)
        scorch_r = 2.0 + 4.6 * _smooth(min(1.0, age / 0.32))
        sv, sf = [], []
        for i in range(20):
            a0 = math.tau * i / 20.0
            a1 = math.tau * (i + 1) / 20.0
            b = len(sv)
            sv.extend((
                (bx, 0.025, bz),
                (bx + math.cos(a0) * scorch_r, 0.025, bz + math.sin(a0) * scorch_r),
                (bx + math.cos(a1) * scorch_r, 0.025, bz + math.sin(a1) * scorch_r),
            ))
            sf.append(((b, b + 1, b + 2), (18, 15, 14), 1, True, None, False))
        if age < 3.0:
            ek = max(0.0, 1.0 - age / 3.0)
            emb_r = 1.1 + 2.0 * _smooth(min(1.0, age / 0.24))
            ecol = (int(255 * ek + 28), int(146 * ek * ek + 16), int(36 * (ek ** 3) + 12))
            for i in range(16):
                a0 = math.tau * i / 16.0
                a1 = math.tau * (i + 1) / 16.0
                b = len(sv)
                sv.extend((
                    (bx, 0.034, bz),
                    (bx + math.cos(a0) * emb_r, 0.034, bz + math.sin(a0) * emb_r),
                    (bx + math.cos(a1) * emb_r, 0.034, bz + math.sin(a1) * emb_r),
                ))
                sf.append(((b, b + 1, b + 2), ecol, 1, True, None, ek > 0.20))

        # 2. Supersonic expanding ground pressure shockwave ring (0.00..0.52 s)
        if age < 0.52:
            su = age / 0.52
            r_out = 0.8 + 12.8 * (su ** 0.72)
            r_in = max(0.2, r_out - (1.25 * (1.0 - 0.55 * su)))
            sk = (1.0 - su) ** 1.35
            s_col = (int(255 * sk + 32), int(218 * sk + 24), int(156 * sk + 18))
            _add_ring_band(sv, sf, bx, bz, r_in, r_out, 0.10, 0.42 * (1.0 - 0.5 * su),
                           s_col, n=24, layer=2, emissive=(su < 0.65))
            # Raised vertical shockwall lip
            if su < 0.42:
                wu = su / 0.42
                rw = 0.7 + 7.2 * (wu ** 0.75)
                wk = (1.0 - wu) ** 1.4
                w_col = (int(255 * wk + 24), int(184 * wk + 18), int(112 * wk + 12))
                _add_ring_band(sv, sf, bx, bz, rw * 0.92, rw, 0.08, 1.85 * (1.0 - 0.35 * wu),
                               w_col, n=20, layer=2, emissive=True)
        r.add_dynamic(sv, sf)

        # 3. Towering 3D geodesic fireball core + mushroom cap (0.00..1.75 s)
        if age < 1.75:
            fu = age / 1.75
            heat = max(0.0, 1.0 - fu)
            # Central blazing thermal pillar & rising cap (towers up to ~7.5 m)
            c_rad = 1.15 + 2.55 * _smooth(min(1.0, age / 0.34)) * (1.0 - 0.32 * fu)
            c_y = 0.95 + 4.2 * _smooth(min(1.0, age / 1.15)) + 1.1 * fu
            c_hi = (255, int(248 - 175 * fu), int(218 - 205 * min(1.0, fu * 1.6)))
            c_lo = (int(255 - 110 * fu), int(162 - 125 * fu), int(48 - 36 * fu))
            _submit_mesh_xform(
                r, _blast_blob(c_rad, c_hi, c_lo, squish_y=0.92, emissive=(fu < 0.72)),
                m_mul(rot_y(age * 46.0), rot_x(age * 24.0)), (bx, c_y, bz),
            )
            # 6 boiling crown lobes expanding outward around the rising fireball
            for i in range(6):
                ang = i * 1.0472 + 0.35
                la = age - 0.025 * (i % 3)
                if la <= 0.0:
                    continue
                lu = min(1.0, la / 1.65)
                sp = (0.85 + 2.35 * _smooth(min(1.0, la / 0.48))) * (0.86 + 0.24 * (i % 2))
                ly = 0.85 + (1.6 + (i % 3) * 1.15) * _smooth(min(1.0, la / 0.95)) + lu * 1.4
                lr = (0.82 + 1.45 * _smooth(min(1.0, la / 0.40))) * (1.0 - 0.42 * lu)
                if lr <= 0.15:
                    continue
                l_hi = (255, int(214 - 150 * lu), int(108 - 94 * min(1.0, lu * 1.4)))
                l_lo = (int(220 - 155 * lu), int(86 - 58 * lu), int(26 - 14 * lu))
                _submit_mesh_xform(
                    r, _blast_blob(lr, l_hi, l_lo, squish_y=0.88, emissive=(lu < 0.65)),
                    rot_y(-age * 38.0 + i * 52.0),
                    (bx + math.cos(ang) * sp, ly, bz + math.sin(ang) * sp),
                )
            # Bright incandescent flash sphere at t = 0..0.28 s (triggers huge HDR bloom)
            if age < 0.28:
                fu0 = age / 0.28
                r0 = 1.6 + 2.8 * (fu0 ** 0.55) * (1.0 - 0.45 * fu0)
                _submit_mesh_xform(
                    r, _blast_blob(r0, (255, 252, 232), (255, 214, 128), squish_y=0.85, emissive=True),
                    rot_y(age * 90.0), (bx, 1.35 + 0.7 * fu0, bz),
                )

        # 4. Dense rising dark soot stem & lingering crater tongues (0.35..3.6 s)
        if age > 0.28:
            su = min(1.0, (age - 0.28) / 3.4)
            for i in range(4):
                ang = i * 1.5708 + 0.3
                fk = (0.72 + 0.28 * math.sin(t_s * 19.0 + i * 2.1)) * max(0.0, 1.0 - su * 0.9)
                if fk > 0.12:
                    fr = 0.38 * fk
                    _submit_mesh_xform(
                        r, _blast_blob(fr, (255, 224, 112), (242, 88, 22), squish_y=1.65, emissive=True),
                        rot_y(t_s * 85.0 + i * 60.0),
                        (bx + math.cos(ang) * 0.65, 0.30 + 0.25 * fk, bz + math.sin(ang) * 0.65),
                    )

        # 5. Flying ballistic steel shards & hot glowing fragments with floor bounce
        for i in range(16):
            ang = i * 0.3927 + 0.18
            spd = 4.2 + (i % 5) * 1.85
            vy0 = 4.8 + (i % 4) * 2.05
            t_flight = 2.0 * vy0 / 9.8
            if age <= t_flight:
                px_s = bx + math.cos(ang) * spd * age
                pz_s = bz + math.sin(ang) * spd * age
                py_s = max(0.05, 0.28 + vy0 * age - 4.9 * age * age)
            else:
                bt = age - t_flight
                bvy = vy0 * 0.35
                px_s = bx + math.cos(ang) * spd * (t_flight + bt * 0.42)
                pz_s = bz + math.sin(ang) * spd * (t_flight + bt * 0.42)
                py_s = max(0.05, 0.05 + bvy * bt - 4.9 * bt * bt)
            hot = (i % 2 == 0 and age < 1.65)
            col = (255, 178, 62) if hot else ((48, 54, 44) if i % 3 else (28, 30, 34))
            shard = _led_mesh(col, 0.085 if hot else 0.115)
            _submit_mesh_xform(r, shard, m_mul(rot_y(age * 320.0 + i * 47.0),
                                               rot_x(age * 390.0)), (px_s, py_s, pz_s))

        flick = 0.86 + 0.14 * math.sin(t_s * 31.0)
        l_k = (fade ** 1.35) * flick
        l_col = (255, int(232 - 140 * u), int(180 - 155 * min(1.0, u * 1.4)))
        return {"pos": (bx, 2.6, bz), "color": l_col,
                "intensity": 8.6 * l_k, "range": 34.0}

    if bs not in ("dropped", "planted", "defused"):
        return None

    bp = bomb_parts()
    rmat = rot_y(24.0)

    if bs == "dropped":
        # Closed latched briefcase on the ground + subtle pulsing amber locator
        _submit_mesh_xform(r, bp["closed_mesh"], m_mul(rmat, rot_z(6.0)), (bx, 0.0, bz), scale=1.06)
        pulse = 0.5 + 0.5 * math.sin(t_s * 5.0)
        return {"pos": (bx, 0.32, bz), "color": (255, 178, 60),
                "intensity": 0.65 + 0.35 * pulse, "range": 3.5}

    if bs == "defused":
        st = {
            "lid_deg": 0.0, "guard_deg": 0.0, "lever_deg": 0.0, "dial_deg": 180.0,
            "wire_cut": True, "display": "green", "beacon": "green",
        }
        _draw_articulated_world_bomb(r, st, rmat, (bx, 0.0, bz), scale=1.08)
        return {"pos": (bx, 0.32, bz), "color": (72, 236, 132),
                "intensity": 0.65, "range": 3.2}

    # Planted: if a defender is actively defusing, drive the world bomb live!
    if defusal.get("act_k") == "defuse" and int(defusal.get("act_p", -1)) >= 0:
        act_p = int(defusal.get("act_p", -1))
        has_kit = act_p in (defusal.get("kit") or ())
        st = bomb_rig_state("defuse", float(defusal.get("act_u", 0.0)), has_kit, t_s)
        _draw_articulated_world_bomb(r, st, rmat, (bx, 0.0, bz), scale=1.08)
        if st["spark"] is not None:
            sv = m_apply(rmat, tuple(c * 1.08 for c in st["spark"]))
            _submit_mesh_xform(r, _led_mesh((164, 234, 255), 0.032), rmat,
                               (bx + sv[0], sv[1] + 0.02, bz + sv[2]))
            return {"pos": (bx + sv[0], 0.38, bz + sv[2]), "color": (160, 224, 255),
                    "intensity": 1.6, "range": 4.2}
        if st["beacon"] == "green":
            return {"pos": (bx, 0.36, bz), "color": (72, 236, 132),
                    "intensity": 0.85, "range": 3.8}
        if st["beacon"] == "red":
            return {"pos": (bx, 0.42, bz), "color": (255, 48, 36),
                    "intensity": 1.55, "range": 5.2}
        return None

    # Planted & armed idle: open lid, red guard up, lever armed, accelerating beacon
    fuse_s = max(0.0, float(defusal.get("fuse", 0)) / 60.0)
    hz = 10.0 if fuse_s < 3.0 else (5.5 if fuse_s < 8.0 else (2.8 if fuse_s < 16.0 else 1.4))
    lit = True if fuse_s < 1.2 else (math.sin(t_s * math.tau * hz) > 0.15)
    st = {
        "lid_deg": 0.0,
        "guard_deg": 108.0,
        "lever_deg": 42.0,
        "dial_deg": 0.0,
        "wire_cut": False,
        "display": "red" if lit else "amber",
        "beacon": "red" if lit else "red_dim",
    }
    _draw_articulated_world_bomb(r, st, rmat, (bx, 0.0, bz), scale=1.08)
    if lit:
        return {"pos": (bx, 0.42, bz), "color": (255, 48, 36),
                "intensity": 1.70, "range": 5.6}
    return None
