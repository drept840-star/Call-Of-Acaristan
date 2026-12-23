"""3D kit for multiplayer: soldier rigs, guns and Outfitter portraits.

The 3D arena (``ui.arena_view3d``) and the Outfitter both build their bodies
here, so what the shop sells is the rig the match renders, the same promise
the 2D sprite path made (see ``ui.shop``).

A look is the catalog appearance from ``core.appearance``: identifiers in,
RGB out through ``appearance.resolve``. Nothing in this module accepts a
colour from outside the catalog.

Everything degrades to ``None``: a missing GL context, a missing mesh asset or
a renderer error makes the caller fall back to the 2D art, never crash a menu.
"""
import json
import math
import os

import pygame

from core import appearance
from ui import weapon_skins3d as _skins3d

# Wire/sprite rig name -> engine3d.hold GRIPS key.
HOLD_BY_RIG = {
    "pistol": "pistol",
    "suppressed_pistol": "pistol",
    "os12": "os12",
    "k9_smg": "k9",
    "shotgun": "shotgun",
    "kg74u": "kg74u",
    "akm": "akrifle",
    "sniper": "sniper_rifle",
    "lmg": "lmg",
    "tactical_lmg": "lmg",
}
# Catalog finish key per rig (the shotgun has no finishes).
FINISH_BY_RIG = {"pistol": "pistol", "os12": "os12", "k9_smg": "k9", "shotgun": "shotgun"}
_ARMS = ("lsh_p", "lsh_r", "lsh_y", "lel", "rsh_p", "rsh_r", "rsh_y", "rel", "rifle_p", "rifle_y")
HAIR = (34, 28, 22)
BOOTS = (22, 20, 18)
BELT = (26, 24, 20)
GOGGLE = (18, 22, 26)
# K-9 asset: its pistol grip sits here in mesh space (missions.m6.yard3d.K9_GRIP).
K9_GRIP = (0.0, -0.077, -0.113)

_HUMS = {}
_GUNS = {}
_MUZZLES = {}
_HOLDS = {}
_ICONS = {}
_STATE = {"ok": None}


def enabled():
    """3D multiplayer art on? ``ACA_MP_2D=1`` or 3D Quality LOW forces the 2D sprites."""
    from game.render3d_bridge import quality_3d  # lazy: settings bridge
    if os.environ.get("ACA_MP_2D", "") == "1" or quality_3d() <= 0:
        return False
    if _STATE["ok"] is None:
        try:
            import engine3d  # noqa: F401
            _STATE["ok"] = True
        except Exception:
            _STATE["ok"] = False
    return _STATE["ok"]


def disable():
    """Turn the 3D art off for this run (a renderer failed)."""
    _STATE["ok"] = False


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _lum(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


# ── guns ────────────────────────────────────────────────────────────────

def _pistol_asset():
    try:
        from engine3d import Mesh
        from game.render3d_bridge import MESHES_DIR
        with open(os.path.join(MESHES_DIR, "pistol.mesh.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        m = Mesh()
        m.verts = [tuple(float(c) for c in v) for v in data["verts"]]
        m.faces = [(tuple(f[0]), tuple(f[1]), 2, True, False) for f in data["faces"]]
        mz = data["meta"]["muzzle"]
        return m, (float(mz[0]), float(mz[1]), float(mz[2]))
    except Exception:
        m, _mz = _box_pistol()
        return m, (0.0, 0.046, 0.193)


def pistol_mesh():
    """Service pistol in the rig's gun frame: origin at the right hand on the
    grip, +z muzzle. The asset (tools/ae_import_pistol.py) carries
    appearance.GUN_BASE["pistol"] colours verbatim so a finish maps role for
    role; the box pistol stands in if it is missing."""
    m, muzzle = _pistol_asset()
    return m, muzzle[2]


def _box_pistol():
    from engine3d import Mesh, box, rot_x
    c = appearance.GUN_BASE["pistol"]
    m = Mesh()
    m.add(box(0.030, 0.105, 0.042, c["grip"]), m=rot_x(-14), t=(0.0, -0.040, -0.004))
    m.add(box(0.032, 0.032, 0.17, c["frame"], center=(0.0, 0.018, 0.075)))
    m.add(box(0.036, 0.030, 0.19, c["slide"], center=(0.0, 0.048, 0.080)))
    m.add(box(0.038, 0.006, 0.19, c["slide_edge"], center=(0.0, 0.034, 0.080)))
    m.add(box(0.014, 0.014, 0.02, c["barrel"], center=(0.0, 0.046, 0.180)))
    m.add(box(0.008, 0.008, 0.004, c["bore"], center=(0.0, 0.046, 0.191)))
    m.add(box(0.014, 0.012, 0.012, c["optic"], center=(0.0, 0.070, 0.020)))
    m.add(box(0.006, 0.020, 0.040, c["frame"], center=(0.0, -0.012, 0.050)))
    return m, 0.19


def _k9_mesh():
    from engine3d import Mesh
    from game.render3d_bridge import MESHES_DIR
    with open(os.path.join(MESHES_DIR, "k93d.mesh.json"), encoding="utf-8") as fh:
        data = json.load(fh)
    m = Mesh()
    g = K9_GRIP
    m.verts = [(float(v[0]) - g[0], float(v[1]) - g[1], float(v[2]) - g[2]) for v in data["verts"]]
    m.faces = [(tuple(f[0]), tuple(f[1]), 2, True, False) for f in data["faces"]]
    muzzle = data.get("meta", {}).get("muzzle", (0.0, 0.086, 0.422))
    return m, (float(muzzle[0]) - g[0], float(muzzle[1]) - g[1], float(muzzle[2]) - g[2])


def _load_baked_gun(stem, fallback_fn, fallback_muzzle, *, gunmetal=False):
    """Load an ``ae.mesh/1`` weapon asset from MESHES_DIR with safe fallback."""
    try:
        from engine3d import Mesh
        from game.render3d_bridge import MESHES_DIR
        with open(os.path.join(MESHES_DIR, stem + ".mesh.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        m = Mesh()
        m.verts = [tuple(float(c) for c in v) for v in data["verts"]]
        faces = []
        for f in data["faces"]:
            col = tuple(int(c) for c in f[1][:3])
            if gunmetal:
                # Darken white tactical_lmg polymer into grounded Acaristan gunmetal
                lum = 0.299 * col[0] + 0.587 * col[1] + 0.114 * col[2]
                if lum > 170 and abs(col[0] - col[2]) < 24:
                    col = (46, 52, 58)
                elif lum > 120 and abs(col[0] - col[2]) < 24:
                    col = (64, 70, 78)
            em = bool(f[2] == 1) if len(f) > 2 else False
            faces.append((tuple(f[0]), col, 2, True, em))
        m.faces = faces
        meta = data.get("meta") or {}
        mz = meta.get("muzzle")
        if isinstance(mz, (list, tuple)) and len(mz) == 3:
            muzzle = (float(mz[0]), float(mz[1]), float(mz[2]))
        else:
            zs = [v[2] for v in m.verts]
            ys = [v[1] for v in m.verts]
            muzzle = (0.0, 0.5 * (min(ys) + max(ys)), max(zs))
        return m, muzzle
    except Exception:
        return fallback_fn(), fallback_muzzle


def _base_gun(rig):
    from engine3d import os12_mesh, rifle_mesh, shotgun_mesh
    if rig == "pistol":
        m, muzzle = _pistol_asset()
        _MUZZLES[rig] = muzzle
        return m, muzzle[2]
    if rig == "suppressed_pistol":
        m, muzzle = _load_baked_gun("suppressed_pistol", lambda: _pistol_asset()[0], (0.0, 0.046, 0.31))
        _MUZZLES[rig] = muzzle
        return m, muzzle[2]
    if rig == "k9_smg":
        try:
            m, muzzle = _k9_mesh()
            _MUZZLES[rig] = muzzle
            return m, muzzle[2]
        except Exception:
            _MUZZLES[rig] = (0.0, 0.015, 0.62)
            return rifle_mesh(), 0.62
    if rig == "shotgun":
        _MUZZLES[rig] = (0.0, 0.090, 0.701)
        return shotgun_mesh(), 0.701
    if rig == "kg74u":
        m, muzzle = _load_baked_gun("kg74u", os12_mesh, (0.0, 0.068, 0.441))
        _MUZZLES[rig] = muzzle
        return m, muzzle[2]
    if rig == "akm":
        m, muzzle = _load_baked_gun("akrifle", rifle_mesh, (0.0, 0.032, 0.72))
        _MUZZLES[rig] = muzzle
        return m, muzzle[2]
    if rig == "sniper":
        m, muzzle = _load_baked_gun("sniper_rifle", lambda: rifle_mesh(scope=True), (0.0, 0.045, 0.96))
        _MUZZLES[rig] = muzzle
        return m, muzzle[2]
    if rig == "lmg":
        m, muzzle = _load_baked_gun("lmg", rifle_mesh, (0.0, 0.040, 0.78))
        _MUZZLES[rig] = muzzle
        return m, muzzle[2]
    if rig == "tactical_lmg":
        m, muzzle = _load_baked_gun("tactical_lmg", rifle_mesh, (0.0, 0.062, 0.76), gunmetal=True)
        _MUZZLES[rig] = muzzle
        return m, muzzle[2]
    _MUZZLES[rig] = (0.0, 0.005, 0.638)
    return os12_mesh(), 0.638


def gun_muzzle(rig):
    """Exact (x, y, z) bore tip in gun space for ``rig``."""
    rig = rig if rig in HOLD_BY_RIG else "pistol"
    if rig not in _MUZZLES:
        gun(rig)
    return _MUZZLES[rig]


def _finish_col(col, base, roles):
    """A face colour under a finish: the nearest base role's finish colour at
    the face's own brightness. Brightness, not RGB ratio, so a warm stock
    under a pale finish turns pale instead of drifting blue."""
    best, best_d = None, 1e9
    for role, rgb in base.items():
        d = sum((col[i] - rgb[i]) ** 2 for i in range(3))
        if d < best_d:
            best, best_d = role, d
    if best is None or roles[best] == base[best]:
        return col
    k = max(0.45, min(2.2, (_lum(col) + 6.0) / (_lum(base[best]) + 6.0)))
    t = roles[best]
    return tuple(min(255, int(c * k)) for c in t)


def gun(rig, finish=None):
    """(mesh, muzzle_z) for a rig name, recoloured by a finish id."""
    rig = rig if rig in HOLD_BY_RIG else "pistol"
    key = (rig, finish)
    if key in _GUNS:
        return _GUNS[key]
    mesh, muzzle = _base_gun(rig)
    mesh = _skins3d.paint_weapon(mesh, rig, finish)
    _GUNS[key] = (mesh, muzzle)
    return _GUNS[key]


def k9_split(finish=None):
    """(body_mesh, mag_mesh, mag_axis, mag_grip) for animated K-9 reloads."""
    key = ("k9_split", finish)
    if key in _GUNS:
        return _GUNS[key]
    from engine3d import Mesh
    from game import k9_reload as _k9r
    from game.render3d_bridge import MESHES_DIR
    full, _mz = gun("k9_smg", finish)
    body, mag = full, None
    mag_axis, mag_grip = _k9r.DEFAULT_MAG_AXIS, _k9r.DEFAULT_MAG_GRIP
    try:
        with open(os.path.join(MESHES_DIR, "k93d.mesh.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        mag_set = {int(i) for i in data.get("meta", {}).get("mag_faces", ())}
        if mag_set and len(full.faces) == len(data.get("faces", ())):
            body, mag = Mesh(), Mesh()
            for fi, f in enumerate(full.faces):
                pts = [full.verts[i] for i in f[0]]
                (mag if fi in mag_set else body).face(pts, f[1], f[2], True, f[4])
            if not mag.faces:
                body, mag = full, None
            else:
                mag_axis, mag_grip = _k9r.measure_mag(mag)
    except Exception:
        body, mag = full, None
    out = (body, mag, mag_axis, mag_grip)
    _GUNS[key] = out
    return out


# ── soldiers ────────────────────────────────────────────────────────────

_PALETTE_KIT = {
    "pal_olive": dict(
        jacket=(66, 76, 54), pants=(44, 50, 40), vest=(44, 46, 50),
        glove=(32, 34, 36), boots=(24, 22, 20), sole=(12, 12, 14),
        belt=(28, 26, 22), buckle=(138, 124, 72),
        armband=(118, 108, 76), accent=(118, 108, 76),
        harness=((34, 38, 32), (124, 114, 74)), kneepads=(36, 40, 34),
    ),
    "pal_coyote": dict(
        jacket=(142, 116, 78), pants=(72, 60, 44), vest=(104, 88, 62),
        glove=(54, 46, 36), boots=(68, 54, 38), sole=(34, 28, 20),
        belt=(46, 38, 28), buckle=(166, 138, 74),
        armband=(84, 68, 44), accent=(156, 132, 86),
        harness=((68, 56, 40), (166, 138, 74)), kneepads=(64, 54, 38),
    ),
    "pal_krap": dict(
        jacket=(58, 72, 92), pants=(32, 38, 48), vest=(42, 48, 60),
        glove=(26, 30, 36), boots=(20, 22, 26), sole=(10, 12, 14),
        belt=(24, 28, 34), buckle=(118, 132, 152),
        armband=(54, 112, 194), accent=(54, 112, 194),
        harness=((30, 36, 46), (138, 152, 174)), kneepads=(34, 40, 50),
    ),
    "pal_winter": dict(
        jacket=(206, 214, 224), pants=(166, 176, 188), vest=(46, 52, 62),
        glove=(36, 40, 48), boots=(32, 36, 44), sole=(18, 20, 24),
        belt=(36, 40, 48), buckle=(132, 144, 158),
        armband=(92, 150, 206), accent=(92, 150, 206),
        harness=((34, 38, 46), (146, 160, 178)), kneepads=(42, 48, 56),
        camo=((166, 176, 190), (134, 146, 162)),
    ),
    "pal_noir": dict(
        jacket=(28, 30, 35), pants=(22, 24, 28), vest=(44, 48, 56),
        glove=(22, 24, 28), boots=(16, 18, 20), sole=(8, 9, 11),
        belt=(20, 22, 26), buckle=(128, 136, 148),
        armband=(148, 34, 40), accent=(148, 34, 40),
        harness=((18, 20, 24), (138, 148, 162)), kneepads=(38, 42, 48),
        cuff=(48, 52, 60),
    ),
    "pal_rust": dict(
        jacket=(128, 62, 40), pants=(44, 38, 38), vest=(68, 42, 34),
        glove=(38, 28, 24), boots=(32, 24, 20), sole=(16, 12, 10),
        belt=(34, 24, 20), buckle=(176, 108, 54),
        armband=(176, 108, 54), accent=(176, 108, 54),
        harness=((46, 30, 26), (186, 118, 62)), kneepads=(54, 34, 28),
    ),
    "pal_jungle": dict(
        jacket=(52, 84, 46), pants=(40, 56, 36), vest=(66, 58, 38),
        glove=(32, 38, 28), boots=(26, 24, 18), sole=(14, 14, 10),
        belt=(44, 38, 26), buckle=(118, 110, 72),
        armband=(74, 108, 58), accent=(118, 110, 72),
        harness=((44, 40, 28), (128, 118, 76)), kneepads=(38, 48, 30),
        camo=((30, 52, 28), (78, 62, 40)),
    ),
    "pal_parade": dict(
        jacket=(24, 42, 88), pants=(20, 32, 68), vest=None,
        glove=(242, 242, 244), boots=(18, 18, 22), sole=(10, 10, 12),
        belt=(20, 24, 34), buckle=(222, 184, 62),
        armband=(168, 28, 36), accent=(218, 178, 58),
        shirt=(234, 236, 242), lapel=(14, 24, 52), tie=(162, 28, 36),
        buttons=(220, 182, 58), medal=(228, 188, 62),
        epaulets=(216, 176, 56), cuff=(212, 172, 54),
    ),
}


def spec(look):
    """Humanoid spec for a catalog appearance."""
    res = appearance.resolve(look)
    pal_id = res["palette"]
    kit = dict(_PALETTE_KIT.get(pal_id, _PALETTE_KIT["pal_olive"]))
    out = dict(
        skin=res["skin"], hair=HAIR, detail="hd",
        ears=True, hair_style="crop", brow_t=2,
        pouches=kit["vest"] is not None,
        stubble_t=0.18, scale=1.0, bulk=1.06, iris=res["eyes"],
    )
    out.update(kit)
    head = res["head"]
    if head == "head_peaked_cap":
        cap_c = (24, 42, 88) if pal_id == "pal_parade" else res["uniform"]
        out["cap"] = cap_c
        out["cap_band"] = (168, 28, 36) if pal_id == "pal_parade" else res["helmet"]
        out["cap_badge"] = (224, 184, 62) if pal_id in ("pal_parade", "pal_coyote") else (188, 196, 208)
    elif head == "head_beret":
        beret_c = ((164, 28, 36) if pal_id == "pal_parade" else
                   (148, 36, 40) if pal_id == "pal_noir" else
                   (56, 102, 178) if pal_id == "pal_krap" else
                   (128, 56, 38) if pal_id == "pal_rust" else res["uniform"])
        out["beret"] = beret_c
        out["beret_band"] = (22, 24, 28)
        out["beret_badge"] = (224, 184, 62) if pal_id in ("pal_parade", "pal_coyote", "pal_olive") else (196, 204, 214)
    elif head == "head_balaclava":
        bala_c = (188, 198, 210) if pal_id == "pal_winter" else (30, 32, 36) if pal_id == "pal_noir" else _mix(res["helmet"], (22, 24, 28), 0.35)
        out["balaclava"] = bala_c
    elif head == "head_goggles":
        out["helmet"] = res["helmet"]
        out["helmet_band"] = res["helmet_rim"]
        out["goggle_lenses"] = (
            (26, 28, 32),
            (38, 42, 48),
            (86, 164, 212),
            (196, 236, 255),
        )
    elif head == "head_heavy_helmet":
        out["helmet"] = res["helmet_rim"]
        out["mask"] = res["kevlar_edge"]
        out["bulk"] = 1.12
        out["heavy_nvg"] = (
            (30, 34, 38),
            (64, 70, 78),
            (24, 27, 32),
            (72, 238, 134),
        )
    else:
        out["helmet"] = res["helmet"]
        out["helmet_band"] = res["helmet_rim"]
    return out


def hum(look, rig, wound=0, head_wound=False):
    """Cached rig.Humanoid wearing ``look`` and carrying ``rig``'s gun.

    Optional ``wound`` (1..3) and ``head_wound`` build the HD bloodied corpse
    variant under its own GPU template key without touching live-player rigs.
    """
    look = appearance.normalize(look)
    rig = rig if rig in HOLD_BY_RIG else "pistol"
    gk = FINISH_BY_RIG.get(rig)
    finish = look["finish"].get(gk) if gk else None
    wound = max(0, min(3, int(wound)))
    head_wound = bool(head_wound)
    key = ((look["palette"], look["head"], rig, finish, wound, head_wound)
           if (wound or head_wound)
           else (look["palette"], look["head"], rig, finish))
    h = _HUMS.get(key)
    if h is None:
        from engine3d import Humanoid
        s = spec(look)
        if wound or head_wound:
            s["detail"] = "hd"
            if wound:
                s["wound"] = wound
            s["blood_hands"] = True
            if head_wound:
                s["head_wound"] = True
        h = Humanoid(s)
        mesh, muzzle = gun(rig, finish)
        h._rifle = mesh
        h._weapon = HOLD_BY_RIG[rig]
        h._muzzle_z = muzzle
        h._muzzle = gun_muzzle(rig)
        # GL caches rig templates by spec repr: every gun and finish needs its own.
        suffix = ("|w%d|hw%d" % (wound, int(head_wound))) if (wound or head_wound) else ""
        h._gl_spec_key = json.dumps(s, sort_keys=True) + "|mp|%s|%s%s" % (rig, finish, suffix)
        if len(_HUMS) > 96:
            _HUMS.pop(next(iter(_HUMS)))
        _HUMS[key] = h
    return h


def held(h, base, rig, mode="aim"):
    """``base`` (legs, spine) with the arms of the cached hold for ``rig``.

    One arm solve per (gun, mode) for the whole match: every soldier shares
    proportions, so the solve does not depend on the look."""
    from engine3d import POSES
    from engine3d.hold import hold_cached
    weapon = HOLD_BY_RIG.get(rig, "pistol")
    ref = POSES["ready"]
    key = (weapon, mode)
    arms = _HOLDS.get(key)
    if arms is None:
        # a handgun has no stock for the shoulder-anchored rifle modes
        solve = "pistol_" + mode if weapon == "pistol" and mode in ("aim", "ready") else mode
        try:
            arms = hold_cached(h, ref, weapon, solve, key=("mp3d", weapon, solve))
        except Exception:
            arms = dict(POSES["aim" if mode == "aim" else "ready"])
        _HOLDS[key] = arms
    out = dict(base)
    out.update((k, arms[k]) for k in _ARMS if k in arms)
    out["rifle_p"] = arms.get("rifle_p", 0.0) + base.get("spine", 0.0) - ref["spine"]
    return out


def warm(look=None):
    """Pay the arm solves up front (20-60 ms each), behind a menu."""
    h = hum(look or appearance.default_appearance(), "os12")
    from engine3d import POSES
    for rig in HOLD_BY_RIG:
        for mode in ("aim", "ready"):
            held(hum(look or appearance.default_appearance(), rig), POSES["stand"], rig, mode)
    return h


# ── portraits (the Outfitter) ───────────────────────────────────────────

def _light():
    from engine3d import Light
    return Light(direction=(-0.45, 0.72, 0.52), ambient=0.46, diffuse=0.76, sky=0.22,
                 tint=(1.0, 0.98, 0.94))


def render(size, eye, tgt, fov, draw_fn):
    """Render ``draw_fn(r)`` into a transparent ``size`` square. -> Surface or None."""
    if not enabled():
        return None
    try:
        from cutscenes import m6world3d as _w
        r, _buf = _w.rend(size, size)
        if r.objs:
            r.objs.clear()
            inv = getattr(r, "invalidate_static", None)
            if inv:
                inv()
        saved = (r.light, r.fog, r.fog_start, r.fog_end)
        r.light = _light()
        r.fog, r.fog_start, r.fog_end = (8, 12, 10), 80.0, 200.0
        r.set_lights([
            {"pos": (1.6, 2.2, 1.8), "color": (255, 224, 184), "intensity": 0.92, "range": 7.5},
            {"pos": (-1.8, 1.8, -1.6), "color": (126, 178, 236), "intensity": 0.85, "range": 7.5},
        ], cap=4)
        r.set_camera(eye, tgt, fov)
        r.begin()
        if hasattr(r, "char_pop"):
            r.char_pop = 0.28
        draw_fn(r)
        out = pygame.Surface((size, size), pygame.SRCALPHA)
        out.fill((0, 0, 0, 0))
        r.flush(out)
        r.light, r.fog, r.fog_start, r.fog_end = saved
        return out
    except Exception:
        disable()
        return None


def _body_pose(h, rig, t):
    from engine3d import POSES
    pose = held(h, dict(POSES["stand"]), rig, "ready")
    a = t * 1.6
    pose["spine"] = pose.get("spine", 0.0) + 0.8 * math.sin(a)
    pose["head_y"] = pose.get("head_y", 0.0) + 6.0 * math.sin(a * 0.4)
    return pose


def portrait(look, rig, size, yaw=None, focus="body", t=0.0):
    """A soldier (``focus`` body|head) or a lone gun (``gun``) on alpha."""
    look = appearance.normalize(look)
    if yaw is None:
        yaw = 192.0 if focus == "gun" else 22.0
    if focus == "gun":
        gk = FINISH_BY_RIG.get(rig)
        mesh, _mz = gun(rig, look["finish"].get(gk) if gk else None)

        # Spin about the gun's own centre and frame its widest radius, so a
        # turntable never swings the barrel or the stock out of the square.
        lo = [min(v[i] for v in mesh.verts) for i in range(3)]
        hi = [max(v[i] for v in mesh.verts) for i in range(3)]
        c = [(lo[i] + hi[i]) / 2.0 for i in range(3)]
        rad = max(0.06, max(math.hypot(v[0] - c[0], v[2] - c[2]) for v in mesh.verts))

        def draw(r):
            from engine3d import Mesh, rot_y
            m = Mesh([(v[0] - c[0], v[1] - c[1], v[2] - c[2]) for v in mesh.verts], mesh.faces)
            m = Mesh().add(m, m=rot_y(yaw - 180.0))
            r.add_dynamic(m.verts, [(f[0], f[1], f[2], f[3], None, f[4]) for f in m.faces])
        fov = 30.0
        dist = rad / (0.92 * math.tan(math.radians(fov / 2.0)))
        return render(size, (dist, dist * 0.14, 0.0), (0.0, 0.0, 0.0), fov, draw)
    h = hum(look, rig)

    def draw(r):
        r.add_humanoid(h, _body_pose(h, rig, t), (0.0, 0.0, 0.0), yaw, rifle_on=True)
    if focus == "head":
        return render(size, (0.45, 2.06, 1.22), (0.0, 1.70, 0.0), 30.0, draw)
    return render(size, (0.0, 1.35, 3.9), (0.0, 0.93, 0.0), 34.0, draw)


def icon(look, rig, size, focus="body", yaw=None):
    """Cached still portrait for a shop cell or a HUD slot."""
    if yaw is None:
        yaw = 192.0 if focus == "gun" else 22.0
    key = (appearance.key_of(look), rig, int(size), focus, round(yaw, 1))
    if key not in _ICONS:
        _ICONS[key] = portrait(look, rig, int(size), yaw=yaw, focus=focus)
    return _ICONS[key]
