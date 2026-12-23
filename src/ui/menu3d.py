"""Live 3D KRAPNET Relay 7 safehouse backdrop for the Main Menu & Slot Select.

Diegetic Eastern-Bloc noir operations room built in ``engine3d`` where every
main-menu item pans the camera smoothly to a distinct, readable physical
station inside the same continuous 3D space:
- ``idle``        : Establishing noir view of the operations desk, glowing
                    Zarya CRT, dossiers, and Biribel by the rain-streaked
                    Acaristan window
- ``continue``    : Warm close focus onto the fanned physical Operation Dossier
                    folders, Black Notebook, service pistol & banker's lamp
- ``new``         : Route 12 tactical intel corkboard (map, red yarn, dossiers)
                    beside the rain-swept night Acaristan skyline & tower
- ``multiplayer`` : KRAPNET Arena Staging Bay on the east wing — armed Blue vs
                    Red arena operators, live glowing Blue-vs-Red Arena Radar
                    screen, racked K-9 / sniper rifle, ammo crate & Acaribucks
- ``settings``    : Zarya CRT calibration terminal displaying live slider bars,
                    gamma calibration strip & animated audio equalizer
- ``exit``        : Heavy steel safehouse exit door cracked ajar into the rainy
                    blue alley, beneath a glowing red EXIT bulkhead lamp
- ``slot_select`` : Overhead-angled desk view tracking the focused physical
                    Operation Dossier folder (slots 1..3)

Degrades cleanly to ``False`` (2D fallback) when ``ACA_MENU_2D=1`` or if the
3D backend is unavailable.
"""
import math
import os
import random

import pygame

from core.config import HEIGHT, WIDTH
from core.outfits import OUTFIT_GUARD, OUTFIT_KRAP, biribel_3d
from core.state import STATE
from engine.core import now_ms as _now_ms

__all__ = [
    "enabled",
    "render_into",
    "set_station",
    "reset_camera",
    "prop_at",
    "prop_rect",
    "set_props_state",
]

_GL_SIZE = (800, 560)
_GLES_SIZE = (480, 336)
_SW_SIZE = (420, 294)
_FOG = (7, 10, 16)

# Camera stations: key -> (eye, target, fov_deg)
# Composed so the left ~35% stays dark & calm for menu typography while the
# right ~65% frames an unmistakable visual cue for the hovered menu item.
_CAM_STATIONS = {
    "idle": (
        (-1.38, 1.52, -0.52),
        (0.56, 1.16, 2.45),
        47.0,
    ),
    "continue": (
        (0.18, 1.58, 0.52),
        (1.04, 0.84, 2.02),
        40.0,
    ),
    "new": (
        (-1.82, 1.62, 0.20),
        (-0.92, 1.62, 4.10),
        46.0,
    ),
    "multiplayer": (
        (0.86, 1.54, -0.88),
        (3.05, 1.32, 1.38),
        50.0,
    ),
    "settings": (
        (-0.74, 1.34, 0.44),
        (0.06, 1.06, 2.08),
        38.5,
    ),
    "exit": (
        (0.10, 1.44, -0.30),
        (-3.38, 1.32, 1.56),
        48.0,
    ),
    "phone": (
        (-0.46, 1.38, 0.72),
        (0.34, 0.96, 1.82),
        39.5,
    ),
    "slot_select": (
        (0.36, 1.66, 0.56),
        (0.98, 0.84, 2.02),
        41.5,
    ),
    "subscreen": (
        (-1.38, 1.52, -0.52),
        (0.56, 1.16, 2.45),
        47.0,
    ),
}

# CRT phosphor hue & desk lamp warmth per station.
_CRT_CUES = {
    "idle":        ((68, 198, 134), 1.00),
    "continue":    ((246, 176, 68), 1.24),
    "new":         ((255, 148, 54), 1.02),
    "multiplayer": ((76, 178, 240), 0.90),
    "settings":    ((96, 232, 152), 1.08),
    "exit":        ((186, 66, 52),  0.48),
    "phone":       ((246, 176, 68), 1.26),
    "slot_select": ((248, 184, 76), 1.22),
    "subscreen":   ((68, 178, 124), 0.90),
}

# World-space AABBs for clickable 3D safehouse props (projected each frame).
_PROP_BOXES = {
    "phone":     ((-0.18, 0.76, 1.46), (0.12, 0.96, 1.78)),
    "lamp":      ((1.62, 0.76, 1.96),  (2.06, 1.32, 2.36)),
    "notebook":  ((1.41, 0.76, 1.53),  (1.67, 0.84, 1.79)),
    "mug":       ((1.35, 0.76, 2.15),  (1.49, 0.88, 2.29)),
    "crt":       ((0.00, 0.76, 1.78),  (0.48, 1.38, 2.26)),
    "biribel":   ((1.98, 0.02, 3.26),  (2.58, 1.78, 3.84)),
    "corkboard": ((-2.06, 1.10, 4.24), (0.02, 2.38, 4.42)),
}

# Three physical Operation Dossier folders fanned on the desk blotter.
_FOLDER_SPOTS = (
    (0.74, 0.768, 1.88, -8.0),
    (1.01, 0.768, 1.84, 2.0),
    (1.28, 0.768, 1.90, 11.0),
)

_S = {
    "r": None,
    "buf": None,
    "size": None,
    "is_gl": False,
    "failed": False,
    "baked": False,
    "station": "idle",
    "slot_focus": 0,
    "eye": list(_CAM_STATIONS["idle"][0]),
    "tgt": list(_CAM_STATIONS["idle"][1]),
    "fov": _CAM_STATIONS["idle"][2],
    "crt_rgb": [68.0, 198.0, 134.0],
    "lamp_k": 1.0,
    "px": 0.0,
    "py": 0.0,
    "last_ms": -1,
    "last_sw_ms": -1,
    "sw_cache": None,
    "sw_cache_key": None,
    "rain": None,
    "motes": None,
    "folder_meshes": None,
    "prop_meshes": None,
    "prop_hits": [],
    "egg": {
        "lamp_on": True,
        "phone_ringing": False,
        "phone_active": False,
        "phone_talking": False,
        "biribel_look_cam": False,
        "biribel_expr": "stern",
        "biribel_turned": False,
        "crt_mode": "",
        "notebook_glint_ms": -10000,
    },
    "mp_rigs": None,
    "biribel_rigs": {},
    "sky_surf": None,
    "glow_cache": {},
    "desktop_surf": None,
    "desktop_col": (110, 168, 236),
    "desktop_min": -1,
}


def enabled():
    """Return True if the live 3D safehouse backdrop is enabled and healthy."""
    if os.environ.get("ACA_MENU_2D", "").strip() == "1":
        return False
    try:
        from mobile import is_android as _is_android_m3d
        if _is_android_m3d():
            import engine3d
            if not engine3d.gl_available():
                return False
    except Exception:
        pass
    return not _S["failed"]


def set_station(station, slot_focus=None):
    """Set target camera/lighting station (smoothly interpolated in render)."""
    _S["station"] = station if station in _CAM_STATIONS else "idle"
    if slot_focus is not None:
        _S["slot_focus"] = max(0, min(2, int(slot_focus)))


def reset_camera(station="idle"):
    """Snap camera to *station* immediately (used by deterministic shot tools)."""
    st = station if station in _CAM_STATIONS else "idle"
    eye, tgt, fov = _CAM_STATIONS[st]
    _S["station"] = st
    _S["eye"] = list(eye)
    _S["tgt"] = list(tgt)
    _S["fov"] = float(fov)
    col, lk = _CRT_CUES.get(st, _CRT_CUES["idle"])
    _S["crt_rgb"] = [float(c) for c in col]
    _S["lamp_k"] = float(lk)
    _S["px"] = 0.0
    _S["py"] = 0.0


def set_props_state(**kwargs):
    """Update interactive safehouse prop flags (lamp, phone, Biribel, CRT)."""
    egg = _S["egg"]
    for k, v in kwargs.items():
        if k in egg:
            egg[k] = v


def prop_at(mx, my):
    """Return the front-most interactive 3D prop under screen ``(mx, my)``."""
    if not enabled() or not _S["prop_hits"]:
        return None
    for name, _z, rect in _S["prop_hits"]:
        if rect.collidepoint(mx, my):
            return name
    return None


def prop_rect(name):
    """Return the latest projected screen ``pygame.Rect`` for prop *name*, or None."""
    for n, _z, rect in _S["prop_hits"]:
        if n == name:
            return rect.copy()
    return None


def _lerp_dt(cur, tgt, speed, dt):
    if dt <= 0.0:
        return cur
    k = 1.0 - math.exp(-speed * dt)
    return cur + (tgt - cur) * k


def _tx(name, col, tint=False):
    from engine3d import tex
    return tex(name, like=col, tint=tint)


def _faces(mesh):
    return [(f[0], f[1], f[2], f[3], None, f[4]) for f in mesh.faces]


def _fit_mesh(mesh, height_m=None, length_m=None, yaw=0.0, pitch=0.0, roll=0.0, ground=True):
    """Rotate, uniformly scale, centre X/Z, optionally ground at y=0."""
    from engine3d.core import M_IDENT, Mesh, m_apply, m_mul, rot_x, rot_y, rot_z
    if mesh is None or not mesh.verts:
        return None
    m = M_IDENT
    if yaw:
        m = m_mul(m, rot_y(yaw))
    if pitch:
        m = m_mul(m, rot_x(pitch))
    if roll:
        m = m_mul(m, rot_z(roll))
    pts = [m_apply(m, v) for v in mesh.verts]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    zs = [p[2] for p in pts]
    span_y = max(1e-4, max(ys) - min(ys))
    span_xz = max(1e-4, max(xs) - min(xs), max(zs) - min(zs))
    s = 1.0
    if height_m is not None:
        s = height_m / span_y
    elif length_m is not None:
        s = length_m / span_xz
    pts = [(x * s, y * s, z * s) for x, y, z in pts]
    cx = 0.5 * (min(p[0] for p in pts) + max(p[0] for p in pts))
    cz = 0.5 * (min(p[2] for p in pts) + max(p[2] for p in pts))
    y0 = min(p[1] for p in pts) if ground else 0.0
    return Mesh([(x - cx, y - y0, z - cz) for x, y, z in pts], list(mesh.faces))


def _load_mesh(ref, *, skip_grp=None, tint=None):
    """Load a baked ae.mesh/1 asset into an engine3d Mesh (or None)."""
    from engine3d.core import Mesh
    from game.render3d_bridge import load_mesh_asset
    try:
        verts, faces = load_mesh_asset(ref)
        m = Mesh()
        m.verts = [tuple(float(c) for c in v) for v in verts]
        out_f = []
        for f in faces:
            idx, col = tuple(f[0]), tuple(f[1])
            grp = f[2] if len(f) > 2 else 0
            if skip_grp is not None and grp == skip_grp:
                continue
            if tint is not None:
                col = tuple(min(255, max(0, int(col[i] * tint[i]))) for i in range(3))
            out_f.append((idx, col, 2, True, False))
        m.faces = out_f
        return m if m.verts and m.faces else None
    except Exception:
        return None


def _build_desk_lamp(lit=True):
    """Articulated brass & dark-enamel banker's gooseneck desk lamp (grounded)."""
    from engine3d.core import Mesh, box, rot_x, rot_y, rot_z, m_mul
    m = Mesh()
    brass = (158, 124, 66)
    brass_hi = (192, 156, 88)
    enamel = (24, 44, 34)
    dark = (26, 28, 32)
    m.add(box(0.18, 0.024, 0.18, dark, center=(0.0, 0.012, 0.0)))
    m.add(box(0.14, 0.018, 0.14, brass, center=(0.0, 0.032, 0.0)))
    m.add(box(0.024, 0.34, 0.024, brass, center=(0.0, 0.17, 0.0)),
          m=m_mul(rot_y(-36), rot_z(16)), t=(0.0, 0.03, 0.0))
    m.add(box(0.038, 0.038, 0.038, brass_hi, center=(-0.075, 0.355, -0.055)))
    m.add(box(0.020, 0.28, 0.020, brass, center=(0.0, 0.14, 0.0)),
          m=m_mul(rot_y(-36), rot_z(54)), t=(-0.075, 0.355, -0.055))
    shade_m = m_mul(rot_y(-36), rot_z(18))
    under = (212, 182, 118) if lit else (38, 42, 40)
    m.add(box(0.13, 0.075, 0.24, enamel, center=(0.0, 0.03, 0.0),
              cols={"bottom": under}),
          m=shade_m, t=(-0.258, 0.515, -0.188))
    m.add(box(0.14, 0.012, 0.25, brass_hi, center=(0.0, -0.008, 0.0)),
          m=shade_m, t=(-0.258, 0.515, -0.188))
    bulb_col = (255, 224, 152) if lit else (56, 54, 48)
    m.add(box(0.075, 0.022, 0.16, bulb_col, center=(0.0, -0.014, 0.0),
              emissive=lit),
          m=shade_m, t=(-0.258, 0.515, -0.188))
    return m


def _build_corkboard():
    """Route 12 Campaign Intel Corkboard: highway map, target cards & red yarn."""
    from engine3d.core import Mesh, box, rot_z
    m = Mesh()
    # Heavy dark oak frame + warm cork board
    m.add(box(2.14, 1.32, 0.05, (38, 28, 20), center=(0.0, 0.0, 0.0)))
    m.add(box(2.02, 1.20, 0.02, _tx("m7_plank", (104, 76, 48), tint=True),
              center=(0.0, 0.0, -0.022)))
    # Top amber classification header strip on the corkboard
    m.add(box(1.10, 0.085, 0.010, (32, 26, 22), center=(-0.26, 0.49, -0.036)))
    m.add(box(0.96, 0.024, 0.006, (238, 158, 52), center=(-0.26, 0.49, -0.043), emissive=True))

    # Large Acaristan Route 12 sector map sheet (left-center hero of the board)
    m.add(box(0.92, 0.68, 0.008, (194, 184, 160), center=(-0.38, 0.04, -0.036)))
    # Coastal bay / river blue band + grid lines
    m.add(box(0.22, 0.62, 0.004, (86, 118, 146), center=(-0.71, 0.04, -0.041)))
    for gy in (-0.16, 0.04, 0.24):
        m.add(box(0.84, 0.008, 0.004, (124, 116, 102), center=(-0.38, gy, -0.041)))
    for gx in (-0.56, -0.34, -0.12):
        m.add(box(0.008, 0.60, 0.004, (124, 116, 102), center=(gx, 0.04, -0.041)))
    # Bold crimson Route 12 highway & checkpoint pins
    m.add(box(0.70, 0.026, 0.006, (206, 56, 44), center=(-0.34, 0.05, -0.043)),
          m=rot_z(-19))
    for px, py in ((-0.58, 0.16), (-0.34, 0.06), (-0.10, -0.06)):
        m.add(box(0.038, 0.038, 0.018, (242, 138, 42), center=(px, py, -0.048), emissive=True))

    # Pinned surveillance dossiers & suspect portrait cards (right side of board)
    papers = (
        (0.38, 0.28, 0.34, 0.40, (206, 198, 178), 3.0),
        (0.76, 0.22, 0.26, 0.34, (186, 178, 158), -5.0),
        (0.42, -0.24, 0.38, 0.28, (220, 202, 160), -3.0),
        (-0.56, -0.42, 0.36, 0.22, (194, 184, 162), 4.0),
        (-0.10, -0.42, 0.32, 0.24, (170, 178, 182), -4.0),
        (0.78, -0.26, 0.24, 0.28, (206, 192, 158), 6.0),
    )
    for px, py, pw, ph, pcol, rot in papers:
        m.add(box(pw, ph, 0.008, pcol, center=(0.0, 0.0, 0.0)),
              m=rot_z(rot), t=(px, py, -0.036))
        m.add(box(pw * 0.72, ph * 0.40, 0.004, (36, 42, 52), center=(0.0, ph * 0.14, -0.005)),
              m=rot_z(rot), t=(px, py, -0.036))
        # Red dossier stamp bar
        m.add(box(pw * 0.56, 0.018, 0.004, (192, 48, 42), center=(0.0, -ph * 0.24, -0.005)),
              m=rot_z(rot), t=(px, py, -0.036))
        m.add(box(0.024, 0.024, 0.018, (224, 48, 40), center=(px, py + ph * 0.40, -0.048)))

    # Crisp red yarn threads linking Route 12 checkpoints to the suspect files (contained inside frame)
    m.add(box(0.76, 0.010, 0.006, (212, 44, 38), center=(0.02, 0.18, -0.047)), m=rot_z(11))
    m.add(box(0.70, 0.010, 0.006, (212, 44, 38), center=(0.06, -0.08, -0.047)), m=rot_z(-20))
    m.add(box(0.38, 0.010, 0.006, (212, 44, 38), center=(0.38, 0.02, -0.047)), m=rot_z(86))

    # Brass gallery lamp bar above the corkboard
    m.add(box(0.66, 0.048, 0.10, (56, 48, 36), center=(0.0, 0.74, -0.11)))
    m.add(box(0.54, 0.018, 0.045, (255, 214, 144), center=(0.0, 0.712, -0.11), emissive=True))
    return m


def _build_arena_board():
    """Wall-mounted KRAPNET Multiplayer Arena Tactical Display (east wing).

    Faces -X (into the room from the right brick wall x = 4.32) with a glowing
    steel-blue arena grid, Blue-vs-Red team indicators, and status bars so
    hovering MULTIPLAYER immediately reads as multiplayer / PvP arena.
    """
    from engine3d.core import Mesh, box
    m = Mesh()
    # Heavy industrial monitor housing facing -X
    m.add(box(0.09, 0.96, 1.48, (26, 30, 38), center=(0.0, 0.0, 0.0)))
    # Deep steel-blue phosphor glass panel
    m.add(box(0.014, 0.84, 1.36, (16, 34, 52), center=(-0.048, 0.0, 0.0), emissive=True))
    # Top KRAPNET ARENA header bar + dual team score strips (BLUE vs RED)
    m.add(box(0.008, 0.052, 1.24, (44, 122, 186), center=(-0.056, 0.355, 0.0), emissive=True))
    # Left team bar (KRAP BLUE) vs Right team bar (GUARD RED)
    m.add(box(0.010, 0.068, 0.44, (68, 168, 255), center=(-0.058, 0.255, -0.34), emissive=True))
    m.add(box(0.010, 0.068, 0.44, (242, 74, 62), center=(-0.058, 0.255, 0.34), emissive=True))
    # Center "VS" amber divider diamond
    m.add(box(0.010, 0.064, 0.064, (255, 178, 56), center=(-0.059, 0.255, 0.0), emissive=True))

    # Tactical Arena map grid (center-left of display)
    for gz in (-0.42, -0.22, -0.02, 0.18, 0.38):
        m.add(box(0.006, 0.46, 0.008, (34, 78, 114), center=(-0.056, -0.06, gz), emissive=True))
    for gy in (-0.26, -0.12, 0.02, 0.16):
        m.add(box(0.006, 0.008, 0.84, (34, 78, 114), center=(-0.056, gy, -0.02), emissive=True))
    # Cover blocks inside the arena minimap
    for cz, cy, cw, ch in ((-0.26, -0.04, 0.12, 0.10), (0.22, -0.06, 0.12, 0.10),
                           (-0.02, -0.16, 0.18, 0.06), (-0.02, 0.08, 0.16, 0.06)):
        m.add(box(0.008, ch, cw, (54, 108, 148), center=(-0.057, cy, cz), emissive=True))

    # Right-side lobby roster rows (4 player slots: 2 Blue, 2 Red)
    for idx, (col, rlen) in enumerate((
        ((76, 178, 255), 0.22),
        ((76, 178, 255), 0.18),
        ((244, 82, 68), 0.21),
        ((244, 82, 68), 0.17),
    )):
        ry = 0.11 - idx * 0.105
        m.add(box(0.009, 0.046, 0.046, col, center=(-0.058, ry, 0.48), emissive=True))
        m.add(box(0.008, 0.022, rlen, (158, 196, 224),
                  center=(-0.057, ry, 0.52 + rlen * 0.5 - 0.14), emissive=True))
    return m


def _find_wallpaper_path():
    """Return the current Windows desktop wallpaper path if accessible, else None."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(512)
        if ctypes.windll.user32.SystemParametersInfoW(0x0073, 512, buf, 0) and buf.value:
            if os.path.isfile(buf.value):
                return buf.value
    except Exception:
        pass
    try:
        appdata = os.environ.get("APPDATA", "")
        if appdata:
            tc = os.path.join(appdata, "Microsoft", "Windows", "Themes", "TranscodedWallpaper")
            if os.path.isfile(tc):
                return tc
    except Exception:
        pass
    return None


def _list_desktop_items(limit=5):
    """Collect a small list of visible (name, kind) entries from the user's Desktop."""
    items = [("Recycle Bin", "bin")]
    if os.environ.get("ACA_FREEZE", "").strip() == "1":
        return items + [("Call of Acaristan", "app"), ("Documents", "dir"), ("Notes.txt", "file")]
    home = os.path.expanduser("~")
    candidates = [os.path.join(home, "Desktop"), os.path.join(home, "OneDrive", "Desktop")]
    seen = set()
    for folder in candidates:
        if not os.path.isdir(folder):
            continue
        try:
            entries = sorted(os.listdir(folder), key=lambda s: s.lower())
        except OSError:
            continue
        for raw in entries:
            if raw.startswith(".") or raw.lower() in ("desktop.ini", "thumbs.db"):
                continue
            full = os.path.join(folder, raw)
            name = os.path.splitext(raw)[0] if raw.lower().endswith((".lnk", ".url")) else raw
            key = name.lower()
            if key in seen:
                continue
            seen.add(key)
            if os.path.isdir(full):
                kind = "dir"
            elif raw.lower().endswith((".lnk", ".exe", ".url")):
                kind = "app"
            else:
                kind = "file"
            items.append((name[:14], kind))
            if len(items) >= limit + 1:
                return items
    if len(items) == 1:
        items.extend([("Call of Acaristan", "app"), ("Documents", "dir")])
    return items


def _desktop_portal_surface():
    """Build a crisp RGB Surface showing the user's real desktop wallpaper + icons + taskbar.

    Rendered onto a real 3D quad right outside the ajar steel Exit Door so hovering
    EXIT reveals a fourth-wall glimpse back to the player's actual desktop.
    """
    import time as _time
    frozen = os.environ.get("ACA_FREEZE", "").strip() == "1"
    cur_min = 0 if frozen else (int(_time.time()) // 60)
    if _S["desktop_surf"] is not None and _S["desktop_min"] == cur_min:
        return _S["desktop_surf"], _S["desktop_col"]

    # True 16:9 desktop canvas (640x360) mapped 1:1 onto a 3.60m x 2.025m widescreen
    # portal plane behind the doorway (zero aspect distortion + real 3D parallax!)
    W, H = 640, 360
    surf = pygame.Surface((W, H))

    # 1. Load real Windows desktop wallpaper at exact 16:9 aspect-fill (zero stretch!)
    wp_loaded = False
    wp_path = None if frozen else _find_wallpaper_path()
    if wp_path:
        try:
            from engine.assets import load_image
            img = load_image(wp_path)
            if pygame.display.get_surface() is not None:
                img = img.convert()
            iw, ih = img.get_size()
            if iw > 0 and ih > 0:
                target_ratio = W / float(H)
                img_ratio = iw / float(ih)
                if img_ratio > target_ratio:
                    crop_w = int(ih * target_ratio)
                    x0 = max(0, (iw - crop_w) // 2)
                    sub = img.subsurface((x0, 0, crop_w, ih))
                else:
                    crop_h = int(iw / target_ratio)
                    y0 = max(0, (ih - crop_h) // 2)
                    sub = img.subsurface((0, y0, iw, crop_h))
                surf.blit(pygame.transform.smoothscale(sub, (W, H)), (0, 0))
                wp_loaded = True
        except Exception:
            wp_loaded = False

    if not wp_loaded:
        for y in range(H):
            u = y / float(H - 1)
            c = (
                int(18 + 38 * math.sin(u * math.pi)),
                int(58 + 72 * (1.0 - abs(u - 0.45))),
                int(128 + 86 * (1.0 - u * 0.6)),
            )
            pygame.draw.line(surf, c, (0, y), (W, y))
        bloom = pygame.Surface((W, H), pygame.SRCALPHA)
        pygame.draw.circle(bloom, (112, 198, 255, 85), (int(W * 0.56), int(H * 0.44)), 170)
        pygame.draw.circle(bloom, (62, 134, 240, 70), (int(W * 0.42), int(H * 0.56)), 130)
        surf.blit(bloom, (0, 0))

    # Compute ambient wallpaper colour to tint the doorway light spill onto the safehouse floor
    try:
        tiny = pygame.transform.smoothscale(surf, (8, 8))
        rs = gs = bs = 0
        for ty in range(8):
            for tx in range(8):
                px = tiny.get_at((tx, ty))
                rs += px[0]
                gs += px[1]
                bs += px[2]
        avg = (rs // 64, gs // 64, bs // 64)
        peak = max(1, max(avg))
        boost = max(1.0, 175.0 / peak)
        spill = tuple(min(255, int(c * boost)) for c in avg)
    except Exception:
        spill = (110, 168, 236)

    # 2. Draw crisp desktop icons cleanly inside the doorway's visible opening
    try:
        font = pygame.font.SysFont("Segoe UI", 11, bold=False)
    except Exception:
        font = pygame.font.Font(None, 14)

    items = _list_desktop_items(limit=4)
    # Place icon column inside the exact visible frustum slice through the ajar Exit Door
    ix_base, iy_base = 362, 36
    for idx, (label, kind) in enumerate(items[:4]):
        iy = iy_base + idx * 70
        ir = pygame.Rect(ix_base, iy, 28, 28)
        sh = pygame.Surface((32, 32), pygame.SRCALPHA)
        pygame.draw.rect(sh, (0, 0, 0, 105), (2, 2, 28, 28), border_radius=4)
        surf.blit(sh, (ir.x - 1, ir.y + 1))
        if kind == "bin":
            pygame.draw.rect(surf, (192, 210, 228), (ir.x + 5, ir.y + 7, 18, 19), border_radius=2)
            pygame.draw.rect(surf, (132, 152, 174), (ir.x + 3, ir.y + 4, 22, 4), border_radius=2)
            for lx in (ir.x + 9, ir.x + 14, ir.x + 19):
                pygame.draw.line(surf, (96, 114, 134), (lx, ir.y + 10), (lx, ir.y + 23), 2)
        elif kind == "dir":
            pygame.draw.rect(surf, (238, 194, 72), (ir.x + 2, ir.y + 5, 12, 5), border_radius=2)
            pygame.draw.rect(surf, (248, 208, 92), (ir.x + 2, ir.y + 8, 24, 17), border_radius=3)
            pygame.draw.line(surf, (255, 232, 156), (ir.x + 4, ir.y + 10), (ir.x + 24, ir.y + 10), 1)
        elif kind == "app":
            col = (242, 132, 38) if "acaristan" in label.lower() else (54, 138, 226)
            pygame.draw.rect(surf, col, ir, border_radius=5)
            pygame.draw.rect(surf, (255, 255, 255), ir, 1, border_radius=5)
            pygame.draw.rect(surf, (240, 246, 255), (ir.x + 7, ir.y + 7, 14, 14), border_radius=2)
            pygame.draw.rect(surf, (245, 245, 245), (ir.x + 1, ir.bottom - 9, 8, 8))
            pygame.draw.line(surf, (36, 98, 186), (ir.x + 3, ir.bottom - 3), (ir.x + 7, ir.bottom - 7), 2)
        else:
            pygame.draw.rect(surf, (234, 238, 244), (ir.x + 4, ir.y + 3, 20, 22), border_radius=2)
            for ly in (9, 14, 19):
                pygame.draw.line(surf, (132, 144, 162), (ir.x + 8, ir.y + ly), (ir.x + 20, ir.y + ly), 2)

        txt = label[:11] + (".." if len(label) > 11 else "")
        ts_sh = font.render(txt, True, (0, 0, 0))
        ts = font.render(txt, True, (248, 250, 255))
        tx = ir.centerx - ts.get_width() // 2
        ty = ir.bottom + 3
        surf.blit(ts_sh, (tx + 1, ty + 1))
        surf.blit(ts, (tx, ty))

    # 3. Sleek Windows-style frosted dark taskbar along the bottom of the 16:9 desktop
    tb_h = 28
    tb_y = H - tb_h
    tb = pygame.Surface((W, tb_h), pygame.SRCALPHA)
    tb.fill((16, 20, 28, 228))
    surf.blit(tb, (0, tb_y))
    pygame.draw.line(surf, (78, 92, 114), (0, tb_y), (W, tb_y), 1)

    # Start 4-pane logo + pinned app tiles + live clock framed inside the open doorway
    sx = 344
    sy = tb_y + 7
    for dx, dy in ((0, 0), (7, 0), (0, 7), (7, 7)):
        pygame.draw.rect(surf, (74, 174, 255), (sx + dx, sy + dy, 6, 6))
    for i, col in enumerate(((238, 194, 72), (76, 192, 134), (242, 132, 38))):
        px = sx + 22 + i * 20
        pygame.draw.rect(surf, col, (px, sy, 13, 13), border_radius=2)
        if i == 2:
            pygame.draw.rect(surf, (255, 178, 64), (px + 2, tb_y + tb_h - 3, 9, 2))

    clk_str = "22:00" if frozen else _time.strftime("%H:%M")
    clk = font.render(clk_str, True, (226, 232, 240))
    surf.blit(clk, (sx + 88, tb_y + 7))

    _S["desktop_surf"] = surf
    _S["desktop_col"] = spill
    _S["desktop_min"] = cur_min
    return surf, spill


def _build_exit_door():
    """Heavy steel safehouse exit door swung ajar onto the desktop portal."""
    from engine3d.core import Mesh, box, rot_y
    m = Mesh()
    steel = _tx("metal_rib", (36, 42, 50), tint=True)
    # Deep steel doorway tunnel jambs & header (open at the back x = -3.78 for the desktop portal!)
    m.add(box(0.36, 2.26, 0.10, (24, 28, 34), center=(-3.58, 1.13, 0.96)))
    m.add(box(0.36, 2.26, 0.10, (24, 28, 34), center=(-3.58, 1.13, 2.14)))
    m.add(box(0.38, 0.14, 1.28, (24, 28, 34), center=(-3.58, 2.26, 1.55)))

    # Door leaf swung generously open 44 deg outward at hinge (x = -3.40, z = 1.01)
    # Built with a real open peep-window cutout so the desktop glints through it too!
    leaf = Mesh()
    # Lower solid steel panel (y: 0..1.44)
    leaf.add(box(0.07, 1.44, 1.06, steel, center=(0.0, 0.72, 0.53)))
    # Top steel panel above peep-window (y: 1.84..2.12)
    leaf.add(box(0.07, 0.28, 1.06, steel, center=(0.0, 1.98, 0.53)))
    # Left & right stiles beside peep-window (y: 1.44..1.84)
    leaf.add(box(0.07, 0.40, 0.30, steel, center=(0.0, 1.64, 0.15)))
    leaf.add(box(0.07, 0.40, 0.30, steel, center=(0.0, 1.64, 0.91)))
    # Dark rubber window gasket bars around peep-window cutout
    leaf.add(box(0.08, 0.03, 0.48, (18, 20, 24), center=(0.0, 1.45, 0.53)))
    leaf.add(box(0.08, 0.03, 0.48, (18, 20, 24), center=(0.0, 1.83, 0.53)))
    # Brushed steel horizontal push crash-bar & deadbolt
    leaf.add(box(0.06, 0.06, 0.84, (124, 130, 140), center=(0.055, 1.04, 0.53)))
    leaf.add(box(0.05, 0.14, 0.07, (88, 92, 100), center=(0.045, 1.22, 0.94)))
    m.add(leaf, m=rot_y(-44.0), t=(-3.40, 0.0, 1.01))

    # Glowing red industrial EXIT bulkhead sign directly above the lintel (y = 2.40)
    m.add(box(0.12, 0.20, 0.58, (28, 30, 34), center=(-3.36, 2.40, 1.55)))
    m.add(box(0.04, 0.14, 0.50, (246, 56, 44), center=(-3.29, 2.40, 1.55), emissive=True))
    m.add(box(0.015, 0.045, 0.36, (255, 228, 214), center=(-3.268, 2.40, 1.55), emissive=True))
    return m


def _build_radio_rack():
    """Eastern-bloc KRAPNET field radio / signal rack on a steel stand."""
    from engine3d.core import Mesh, box
    m = Mesh()
    steel = _tx("steel", (34, 38, 44), tint=True)
    dark = (22, 26, 30)
    m.add(box(0.76, 0.04, 0.48, steel, center=(0.0, 0.64, 0.0)))
    m.add(box(0.76, 0.04, 0.48, steel, center=(0.0, 0.18, 0.0)))
    for sx in (-0.35, 0.35):
        for sz in (-0.21, 0.21):
            m.add(box(0.04, 0.66, 0.04, (28, 32, 38), center=(sx, 0.33, sz)))
    m.add(box(0.68, 0.34, 0.42, (32, 38, 36), center=(0.0, 0.83, 0.0)))
    m.add(box(0.64, 0.30, 0.02, dark, center=(0.0, 0.83, -0.212)))
    m.add(box(0.58, 0.26, 0.36, (38, 42, 46), center=(0.0, 1.13, 0.02)))
    m.add(box(0.54, 0.22, 0.02, dark, center=(0.0, 1.13, -0.162)))
    m.add(box(0.18, 0.11, 0.012, (34, 138, 86), center=(-0.14, 1.14, -0.174), emissive=True))
    m.add(box(0.16, 0.06, 0.012, (224, 146, 48), center=(0.12, 1.16, -0.174), emissive=True))
    for kx in (-0.20, -0.06, 0.08, 0.22):
        m.add(box(0.036, 0.036, 0.026, (68, 72, 78), center=(kx, 0.78, -0.228)))
    m.add(box(0.014, 0.78, 0.014, (74, 78, 86), center=(0.24, 1.65, 0.12)))
    return m


def _build_outside_city():
    """Night Acaristan brutalist skyline + Broadcast Tower framed inside the window."""
    from engine3d.core import Mesh, box, quad_xz
    rng = random.Random(4471)
    m = Mesh()
    m.add(quad_xz(-22.0, 4.6, 26.0, 44.0, -3.2, (10, 13, 20), layer=0, seg=4.0))

    blocks = (
        (-2.8, 13.0, 4.4, 6.2, 3.6, (16, 20, 29)),
        (1.6,  14.5, 4.2, 6.8, 3.8, (18, 22, 32)),
        (6.4,  13.2, 4.6, 5.9, 3.6, (15, 19, 28)),
        (-0.6, 20.5, 5.2, 8.2, 4.4, (13, 17, 26)),
        (4.8,  21.5, 5.0, 9.0, 4.4, (14, 18, 27)),
        (10.2, 19.5, 5.4, 7.6, 4.2, (13, 16, 24)),
        (2.4,  28.5, 6.4, 10.6, 4.8, (11, 15, 22)),
    )
    win_pal = ((238, 174, 86), (192, 136, 68), (112, 152, 192), (248, 196, 110))
    for cx, zf, w, h, d, col in blocks:
        m.add(box(w, h, d, col, center=(cx, -3.2 + h * 0.5, zf + d * 0.5), layer=1))
        m.add(box(w * 0.34, 0.7, d * 0.40, (11, 14, 21),
                  center=(cx + rng.uniform(-w * 0.16, w * 0.16), -3.2 + h + 0.35, zf + d * 0.4),
                  layer=1))
        x = cx - w * 0.42
        while x < cx + w * 0.36:
            y = -0.2
            while y < -3.2 + h - 0.55:
                if rng.random() < 0.30:
                    wc = rng.choice(win_pal)
                    m.face([
                        (x, y, zf - 0.04),
                        (x + 0.28, y, zf - 0.04),
                        (x + 0.28, y + 0.34, zf - 0.04),
                        (x, y + 0.34, zf - 0.04),
                    ], wc, layer=1, double=True, emissive=True)
                y += 0.82
            x += 0.64

    # Broadcast Tower spire framed through the window
    tx, tz = 2.65, 24.5
    m.add(box(0.32, 6.2, 0.32, (14, 18, 26), center=(tx, 0.6, tz), layer=1))
    m.add(box(0.14, 3.6, 0.14, (18, 22, 32), center=(tx, 4.8, tz), layer=1))
    m.add(box(0.90, 0.14, 0.90, (24, 28, 38), center=(tx, 3.4, tz), layer=1))
    m.add(box(0.18, 0.18, 0.18, (255, 58, 46), center=(tx, 6.65, tz), layer=1, emissive=True))
    return m


def _build_folder_meshes():
    """Build normal + highlighted Operation Dossier folder meshes (3 slots)."""
    from engine3d.core import Mesh, box, rot_y
    out = []
    for fx, fy, fz, fyaw in _FOLDER_SPOTS:
        pair = {}
        for mode in ("idle", "active"):
            m = Mesh()
            manila = (204, 174, 120) if mode == "active" else (152, 130, 94)
            tab_col = (248, 142, 42) if mode == "active" else (156, 68, 44)
            paper = (228, 222, 206) if mode == "active" else (192, 186, 172)
            lift = 0.010 if mode == "active" else 0.0
            m.add(box(0.22, 0.010, 0.29, manila, center=(0.0, 0.005 + lift, 0.0)))
            m.add(box(0.20, 0.004, 0.27, paper, center=(0.006, 0.011 + lift, -0.006)))
            m.add(box(0.085, 0.011, 0.026, tab_col, center=(-0.055, 0.006 + lift, 0.152),
                      emissive=(mode == "active")))
            m.add(box(0.095, 0.003, 0.022, (192, 48, 40), center=(0.02, 0.014 + lift, -0.04)))
            for row in range(3):
                m.add(box(0.13, 0.002, 0.008, (64, 60, 54),
                          center=(0.0, 0.014 + lift, 0.02 + row * 0.028)))
            placed = Mesh()
            placed.add(m, m=rot_y(fyaw), t=(fx, fy, fz))
            pair[mode] = (placed.verts, _faces(placed))
        out.append(pair)
    return out


def _build_mp_rigs():
    """Build two distinct KRAPNET Arena operators (KRAP Blue vs Guard Red)."""
    if _S["mp_rigs"] is not None:
        return _S["mp_rigs"]
    from engine3d import Humanoid, os12_mesh, rifle_mesh
    blue_spec = {
        "height": 1.80,
        "skin": (196, 158, 126),
        "hair": (30, 26, 22),
        "jacket": (44, 88, 152),     # KRAP tactical blue
        "vest": (28, 36, 48),
        "pants": (32, 38, 48),
        "boots": (20, 20, 22),
        "belt": (24, 24, 24),
        "accent": (74, 168, 255),
        "armband": (74, 168, 255),
        "helmet": (30, 42, 58),
        "goggles": (16, 24, 34),
        "pouches": True,
        "rifle": os12_mesh(),
    }
    red_spec = {
        "height": 1.82,
        "skin": (188, 148, 118),
        "hair": (38, 32, 26),
        "jacket": (126, 36, 36),     # Arena Crimson / Guard Red
        "vest": (32, 28, 30),
        "pants": (36, 32, 34),
        "boots": (20, 18, 18),
        "belt": (24, 22, 22),
        "accent": (236, 72, 58),
        "armband": (236, 72, 58),
        "helmet": (42, 24, 24),
        "goggles": (22, 18, 18),
        "pouches": True,
        "rifle": rifle_mesh(scope=False),
    }
    _S["mp_rigs"] = (Humanoid(blue_spec), Humanoid(red_spec))
    return _S["mp_rigs"]


def _bake_room(r):
    """Bake static safehouse architecture, desk, corkboard, exit door & MP Arena bay."""
    from engine3d.core import M_IDENT, Mesh, box, quad_xz, rot_y
    from game import scenery3d

    r.objs.clear()
    inv = getattr(r, "invalidate_static", None)
    if inv:
        inv()

    def bake(mesh, m=M_IDENT, t=(0.0, 0.0, 0.0)):
        if mesh is not None and mesh.verts and mesh.faces:
            r.bake(mesh, m, t)

    fl_col = _tx("concrete", (40, 43, 48), tint=True)
    wall_col = _tx("stucco", (52, 54, 60), tint=True)
    brick_col = _tx("brick", (56, 44, 40), tint=True)
    steel_col = _tx("metal_rib", (36, 40, 48), tint=True)
    wood_col = _tx("m7_plank", (68, 48, 32), tint=True)
    wood_dk = _tx("m7_plank", (42, 30, 20), tint=True)

    # Extended room shell: x in [-3.5, 4.5] gives room for the east MP Arena bay
    bake(quad_xz(-3.5, -2.4, 4.5, 4.5, 0.0, fl_col, layer=0, seg=0.85))
    # Worn Eastern-bloc woven rug beneath desk
    bake(quad_xz(-0.35, 0.72, 2.35, 2.95, 0.006, (44, 30, 28), layer=1, seg=0.9))
    bake(quad_xz(-0.26, 0.80, 2.26, 2.87, 0.008, (58, 38, 32), layer=1, seg=0.9))
    # Tactical dark rubber mat in the east MP Staging Bay
    bake(quad_xz(2.65, 0.35, 4.35, 3.05, 0.006, (28, 32, 38), layer=1, seg=0.9))

    # Ceiling + structural steel I-beams + overhead conduits
    bake(box(8.4, 0.16, 7.2, (26, 29, 34), center=(0.5, 3.00, 1.05), seg=1.2))
    for gz in (-0.8, 0.8, 2.4, 3.9):
        bake(box(8.2, 0.18, 0.16, steel_col, center=(0.5, 2.84, gz), seg=1.2))
    bake(box(0.05, 0.05, 6.8, (52, 56, 62), center=(-2.1, 2.72, 1.0), seg=1.5))
    bake(box(0.05, 0.05, 6.8, (52, 56, 62), center=(2.7, 2.72, 1.0), seg=1.5))

    # Left wall (x = -3.4) with carved opening for the ajar Exit Door (z in [0.96, 2.14], y in [0, 2.24])
    bake(box(0.20, 3.0, 3.40, wall_col, center=(-3.50, 1.50, -0.74), seg=1.1))
    bake(box(0.20, 3.0, 2.46, wall_col, center=(-3.50, 1.50, 3.37), seg=1.1))
    bake(box(0.20, 0.76, 1.24, wall_col, center=(-3.50, 2.62, 1.55), seg=1.0))
    bake(_build_exit_door())

    # Right wall (x = 4.4) - weathered brick + dark wainscot for the MP Arena Bay
    bake(box(0.20, 3.0, 7.0, brick_col, center=(4.50, 1.50, 1.05), seg=1.1))
    bake(box(0.06, 0.95, 6.8, (28, 32, 38), center=(4.38, 0.475, 1.05), seg=1.1))

    # Back wall (z = 4.4) around the tall casement window (x in [0.25, 2.95], y in [0.95, 2.55])
    bake(box(3.85, 3.0, 0.24, wall_col, center=(-1.675, 1.50, 4.50), seg=1.0))
    bake(box(1.65, 3.0, 0.24, brick_col, center=(3.775, 1.50, 4.50), seg=1.0))
    bake(box(2.74, 0.95, 0.24, wall_col, center=(1.60, 0.475, 4.50), seg=1.0))
    bake(box(2.74, 0.48, 0.24, wall_col, center=(1.60, 2.79, 4.50), seg=1.0))
    # Window sill, steel mullions & radiator
    bake(box(2.86, 0.08, 0.38, _tx("concrete", (58, 62, 68), tint=True),
             center=(1.60, 0.93, 4.42)))
    for mx in (0.26, 1.15, 2.05, 2.94):
        bake(box(0.07, 1.62, 0.20, (24, 28, 34), center=(mx, 1.75, 4.46)))
    for my in (0.97, 1.68, 2.53):
        bake(box(2.72, 0.06, 0.20, (24, 28, 34), center=(1.60, my, 4.46)))
    for ry in (1.16, 1.40):
        bake(box(2.68, 0.018, 0.018, (20, 24, 30), center=(1.60, ry, 4.42)))
    for fin in range(11):
        bake(box(0.05, 0.56, 0.14, (48, 52, 58), center=(0.62 + fin * 0.12, 0.36, 4.26)))
    bake(box(1.38, 0.035, 0.04, (64, 68, 74), center=(1.22, 0.62, 4.26)))

    # ── Back-Left Campaign Intel Corkboard & Radio Rack ──
    bake(_build_corkboard(), t=(-1.02, 1.74, 4.35))
    bake(_build_radio_rack(), m=rot_y(-16), t=(-2.35, 0.0, 3.65))

    # ── Hero Operations Desk (center, x in [-0.15, 2.15], z in [1.45, 2.45]) ──
    bake(box(2.30, 0.06, 1.00, wood_col, center=(1.00, 0.73, 1.95), seg=0.8))
    bake(box(2.34, 0.03, 1.04, (30, 33, 38), center=(1.00, 0.715, 1.95), seg=0.9))
    bake(box(1.18, 0.008, 0.66, (22, 26, 28), center=(1.00, 0.764, 1.92)))
    for px in (0.08, 1.92):
        bake(box(0.42, 0.70, 0.88, wood_dk, center=(px, 0.35, 1.95)))
        for dy in (0.16, 0.36, 0.56):
            bake(box(0.36, 0.16, 0.02, (52, 38, 26), center=(px, dy, 1.50)))
            bake(box(0.11, 0.02, 0.025, (116, 108, 90), center=(px, dy, 1.485)))
    bake(box(1.44, 0.56, 0.04, wood_dk, center=(1.00, 0.40, 2.34)))

    # Operator chair
    chair = Mesh()
    chair.add(box(0.48, 0.06, 0.46, (34, 32, 30), center=(0.0, 0.46, 0.0)))
    chair.add(box(0.46, 0.48, 0.06, (34, 32, 30), center=(0.0, 0.74, -0.21)))
    chair.add(box(0.06, 0.44, 0.06, (44, 48, 54), center=(0.0, 0.22, 0.0)))
    chair.add(box(0.46, 0.04, 0.06, (44, 48, 54), center=(0.0, 0.03, 0.0)))
    chair.add(box(0.06, 0.04, 0.46, (44, 48, 54), center=(0.0, 0.03, 0.0)))
    bake(chair, m=rot_y(-28), t=(0.48, 0.0, 1.06))

    # Desk props: Zarya CRT workstation, rotary phone, pistol, notebook, mug, lamp
    ws = scenery3d.workstation("pc_zarya", "monitor_crt", live=True)
    if ws is not None:
        bake(ws, m=rot_y(162), t=(0.24, 0.76, 2.02))
    else:
        bake(box(0.46, 0.16, 0.44, (132, 126, 108), center=(0.24, 0.84, 2.02)))
        bake(box(0.42, 0.42, 0.40, (124, 118, 102), center=(0.24, 1.13, 2.02)))

    phone_base = _fit_mesh(_load_mesh("telephone_base"), height_m=0.115, yaw=155)
    if phone_base is not None:
        bake(phone_base, t=(-0.03, 0.76, 1.62))

    pistol = _fit_mesh(_load_mesh("pistol"), length_m=0.23, roll=90, yaw=-36)
    if pistol is not None:
        bake(pistol, t=(1.68, 0.762, 1.98))
    for mx, mz, myaw in ((1.82, 1.76, 14), (1.90, 1.82, 22)):
        bake(box(0.032, 0.018, 0.11, (36, 40, 46), center=(0.0, 0.009, 0.0)),
             m=rot_y(myaw), t=(mx, 0.762, mz))

    nb = Mesh()
    nb.add(box(0.16, 0.022, 0.22, (20, 21, 25), center=(0.0, 0.011, 0.0)))
    nb.add(box(0.15, 0.016, 0.21, (196, 188, 168), center=(0.006, 0.011, 0.0)))
    nb.add(box(0.014, 0.004, 0.26, (204, 112, 34), center=(0.03, 0.024, 0.02)))
    bake(nb, m=rot_y(18), t=(1.54, 0.762, 1.66))

    bake(box(0.085, 0.095, 0.085, (148, 138, 122), center=(1.42, 0.808, 2.22)))
    bake(box(0.068, 0.008, 0.068, (36, 24, 18), center=(1.42, 0.854, 2.22)))
    bake(box(0.11, 0.022, 0.11, (64, 68, 72), center=(0.64, 0.771, 1.62)))

    # ── East Wing: KRAPNET Multiplayer Arena Staging Bay ──
    # Twin steel KRAP lockers at back-right corner
    bake(box(0.68, 2.15, 0.56, (34, 42, 50), center=(3.32, 1.075, 3.85)))
    bake(box(0.56, 0.09, 0.02, (58, 118, 198), center=(3.32, 1.56, 3.56)))
    bake(box(0.68, 2.15, 0.56, (44, 34, 36), center=(4.04, 1.075, 3.85)))
    bake(box(0.56, 0.09, 0.02, (196, 56, 50), center=(4.04, 1.56, 3.56)))

    # Glowing wall-mounted Blue-vs-Red Arena Tactical Display (east brick wall, x=4.34)
    bake(_build_arena_board(), t=(4.34, 1.72, 1.88))

    # Wall-mounted weapons rack right beside the Arena Display (z in [0.1, 1.05])
    bake(box(0.05, 1.08, 1.18, (28, 32, 38), center=(4.34, 1.56, 0.52)))
    k9 = _fit_mesh(_load_mesh("k93d"), length_m=0.82, yaw=0.0, ground=False)
    if k9 is not None:
        bake(k9, t=(4.24, 1.74, 0.52))
    sniper = _fit_mesh(_load_mesh("sniper_rifle"), length_m=1.10, yaw=0.0, ground=False)
    if sniper is not None:
        bake(sniper, t=(4.24, 1.34, 0.54))

    # Outfitter / Loadout Supply Crate right below the Arena Display
    crate = _fit_mesh(_load_mesh("ammo_crate"), height_m=0.48, yaw=-86)
    if crate is not None:
        bake(crate, t=(3.78, 0.0, 1.82))
    else:
        bake(box(0.56, 0.48, 0.88, (56, 64, 44), center=(3.78, 0.24, 1.82)))
    med = _fit_mesh(scenery3d.medical_supplies(), height_m=0.25, yaw=-78)
    if med is not None:
        bake(med, t=(3.82, 0.48, 1.56))
    mol = _fit_mesh(_load_mesh("molotov", skip_grp=1), height_m=0.28, yaw=20)
    if mol is not None:
        bake(mol, t=(3.76, 0.48, 2.08))
    cash = _fit_mesh(_load_mesh("moneystack"), height_m=0.10, yaw=-64)
    if cash is not None:
        bake(cash, t=(3.68, 0.48, 1.82))

    # Outside Night Acaristan Skyline & Broadcast Tower
    bake(_build_outside_city())
    _S["baked"] = True


def _ensure_particles():
    if _S["rain"] is not None:
        return
    rng = random.Random(2026)
    _S["rain"] = [
        (rng.uniform(0.38, 2.86), rng.uniform(0.98, 2.52), rng.uniform(4.95, 7.6),
         rng.uniform(3.4, 5.2), rng.uniform(0.22, 0.38))
        for _ in range(34)
    ]
    _S["motes"] = [
        (rng.uniform(0.55, 2.05), rng.uniform(0.84, 1.55), rng.uniform(1.55, 2.35),
         rng.uniform(0.0, math.tau), rng.uniform(0.35, 0.90))
        for _ in range(18)
    ]


def _build_prop_meshes():
    """Pre-build cached meshes for interactive desk props (lamp on/off, phone handset)."""
    from engine3d.core import Mesh, rot_y
    out = {}
    for lit in (True, False):
        placed = Mesh()
        placed.add(_build_desk_lamp(lit=lit), t=(1.94, 0.76, 2.24))
        out[f"lamp_{int(lit)}"] = (placed.verts, _faces(placed))
    hand = _fit_mesh(_load_mesh("telephone_handset"), length_m=0.24, yaw=155, ground=False)
    out["handset"] = hand
    if hand is not None:
        cradle = Mesh()
        cradle.add(hand, t=(-0.03, 0.88, 1.62))
        out["handset_cradle"] = (cradle.verts, _faces(cradle))
        lifted = Mesh()
        lifted.add(hand, m=rot_y(-38.0), t=(-0.19, 0.79, 1.50))
        out["handset_lifted"] = (lifted.verts, _faces(lifted))
    return out


def _ensure_renderer():
    if _S["r"] is not None:
        return _S["r"], _S["buf"]
    from engine3d import Renderer
    r = Renderer(_GL_SIZE[0], _GL_SIZE[1], fog=_FOG, fog_start=5.5, fog_end=38.0)
    is_gl = "gl" in str(getattr(r, "backend", "")).lower()
    is_gles = bool(getattr(r, "_is_gles", False))
    size = (_GLES_SIZE if is_gles else _GL_SIZE) if is_gl else _SW_SIZE
    if r.resize(*size):
        buf = pygame.Surface(size)
    else:
        size = (r.w, r.h)
        buf = pygame.Surface(size)
    r.light_cap = 8
    if is_gl:
        buf = r.surface
    _S["r"] = r
    _S["buf"] = buf
    _S["size"] = size
    _S["is_gl"] = is_gl
    _bake_room(r)
    _ensure_particles()
    _S["folder_meshes"] = _build_folder_meshes()
    _S["prop_meshes"] = _build_prop_meshes()
    return r, buf


def _biribel_outfit_for_slot(slot):
    if not isinstance(slot, dict) or not slot.get("occupied"):
        return OUTFIT_KRAP
    last = str(slot.get("last_completed_mission") or "")
    prog = str(slot.get("progress") or "")
    if last in ("MISSION_5", "MISSION_6", "MISSION_7", "MISSION_8") or prog in ("m5", "m6", "m7", "m8"):
        return OUTFIT_GUARD
    return OUTFIT_KRAP


def _life_pose(pose, t_ms, amp=0.48, seed=0):
    """Subtle self-contained breathing & idle sway (avoids mission-package imports)."""
    sec = t_ms * 0.001
    br = math.sin(sec * 1.9 + seed * 1.37) * amp
    sw = math.sin(sec * 0.82 + seed * 2.11) * amp
    out = dict(pose)
    out["spine"] = out.get("spine", 0.0) + br * 1.2
    out["spine_r"] = out.get("spine_r", 0.0) + sw * 0.9
    out["head_p"] = out.get("head_p", 0.0) + br * 0.8
    out["head_y"] = out.get("head_y", 0.0) + sw * 1.4
    return out


def _biribel_rig(outfit):
    rig = _S["biribel_rigs"].get(outfit)
    if rig is None:
        from cutscenes.cast3d import humanoid3d
        rig = humanoid3d("biribel", **biribel_3d(outfit))
        rig.set_expression("stern", 0.0)
        _S["biribel_rigs"][outfit] = rig
    return rig


def _paint_night_sky(r, buf):
    """Deep Acaristan storm-night gradient visible through the casement window."""
    if _S["is_gl"] and hasattr(r, "set_sky"):
        r.set_sky({
            "top": (6, 9, 16),
            "bot": (24, 34, 54),
            "stars": 12,
            "seed": 4471,
            "sodium": (58, 36, 20),
        })
        return
    w, h = buf.get_size()
    sky = _S["sky_surf"]
    if sky is None or sky.get_size() != (w, h):
        sky = pygame.Surface((w, h))
        for y in range(h):
            u = y / max(1.0, float(h - 1))
            c = (
                int(6 + 18 * u),
                int(9 + 25 * u),
                int(16 + 38 * u),
            )
            pygame.draw.line(sky, c, (0, y), (w, y))
        _S["sky_surf"] = sky
    buf.blit(sky, (0, 0))


def _glow_sprite(col, radius_m, intensity, max_px=36):
    """Soft radial light halo sprite (self-contained, GL depth-occluded)."""
    qcol = (int(col[0]) & 0xF8, int(col[1]) & 0xF8, int(col[2]) & 0xF8)
    qi = round(max(0.0, min(1.0, float(intensity))), 2)

    def _draw(surf, sx, sy, sc, _z):
        rad = max(3, min(int(max_px), int(radius_m * sc)))
        key = (qcol, rad, qi)
        sp = _S["glow_cache"].get(key)
        if sp is None:
            if len(_S["glow_cache"]) >= 96:
                _S["glow_cache"].pop(next(iter(_S["glow_cache"])))
            d = rad * 2 + 2
            sp = pygame.Surface((d, d))
            cx = cy = rad + 1
            for step in range(rad, 0, -max(1, rad // 7)):
                u = 1.0 - step / float(rad)
                k = (u ** 1.8) * qi * 0.55
                c = (min(255, int(qcol[0] * k)),
                     min(255, int(qcol[1] * k)),
                     min(255, int(qcol[2] * k)))
                pygame.draw.circle(sp, c, (cx, cy), step)
            _S["glow_cache"][key] = sp
        surf.blit(sp, (int(sx) - rad - 1, int(sy) - rad - 1),
                  special_flags=pygame.BLEND_RGB_ADD)

    _draw.light = True
    _draw.bounds_m = (radius_m, radius_m)
    _draw.bounds_cap_px = (max_px, max_px)
    _draw._gl_spec = {
        "kind": "halo",
        "col": qcol,
        "core": tuple(min(255, int(c * 0.5 + 128)) for c in qcol),
        "intensity": qi * 0.65,
        "radius_m": float(radius_m),
        "max_px": float(max_px),
        "power": 1.8,
        "peak": 0.55,
        "core_boost": 0.25,
        "core_r": 0.18,
        "far_fade": 45.0,
        "far_span": 15.0,
        "hdr": 1.15,
    }
    return _draw


def _biribel_pose(t_ms, station):
    """Natural, calm standing pose for Biribel by the rain-streaked window."""
    from engine3d import POSES, solve_look
    egg = _S["egg"]
    bpos = (2.28, 0.0, 3.55)
    byaw = 38.0 if egg["biribel_turned"] else -142.0
    look_targets = {
        "idle":        (0.55, 1.22, 1.75),
        "continue":    (1.02, 0.84, 1.88),
        "new":         (-0.65, 1.65, 4.10),
        "multiplayer": (3.45, 1.48, 1.72),
        "settings":    (0.24, 1.12, 2.02),
        "exit":        (-3.20, 1.32, 1.55),
        "phone":       (-0.03, 0.90, 1.62),
        "slot_select": (0.98, 0.82, 1.86),
        "subscreen":   (0.55, 1.22, 1.75),
    }
    if egg["biribel_turned"]:
        lt = (1.60, 1.65, 5.20)
    elif egg["biribel_look_cam"]:
        lt = tuple(_S["eye"])
    elif egg["phone_active"] or egg["phone_ringing"]:
        lt = (-0.03, 0.90, 1.62)
    else:
        lt = look_targets.get(station, look_targets["idle"])
    hy, hp = solve_look((bpos[0], 1.62, bpos[2]), lt, byaw)
    base = dict(POSES["stand"])
    base.update({
        "spine": 5.0,
        "twist": -10.0,
        "head_y": hy * (0.92 if egg["biribel_look_cam"] else 0.72),
        "head_p": hp * (0.92 if egg["biribel_look_cam"] else 0.72),
        "lsh_p": 18.0, "lsh_r": 8.0, "lel": 42.0,
        "rsh_p": 12.0, "rsh_r": -8.0, "rel": 30.0,
        "lhip_r": 4.0, "rhip_r": -4.0,
    })
    return bpos, byaw, _life_pose(base, t_ms, amp=0.48, seed=7)


def _crt_ui_overlay(crt_col, t_ms, station):
    """Diegetic glowing phosphor graphics flush on the Zarya CRT screen glass.

    ``monitor_crt`` screen bounds in workstation local space:
    x in [-0.142, +0.142], y in [0.345, 0.564], front glass surface z = 0.204.
    In ``settings`` mode, draws unmistakable calibration sliders, gamma test
    ramp & live audio equalizer bars!
    """
    from engine3d.core import Mesh, box, rot_y
    sec = t_ms * 0.001
    crt_mode = _S["egg"]["crt_mode"]
    if crt_mode == "666":
        crt_col = (240, 56, 48)
    elif crt_mode == "vostral":
        crt_col = (248, 174, 58)
    elif crt_mode == "relay7":
        crt_col = (72, 224, 152)
    elif crt_mode == "fuego":
        crt_col = (255, 132, 44)
    hi = tuple(min(255, int(c * 1.25 + 32)) for c in crt_col)
    mid = tuple(min(255, int(c * 0.86)) for c in crt_col)
    dim = tuple(max(14, int(c * 0.42)) for c in crt_col)

    m = Mesh()
    z_face = 0.206

    # Top title bar on every station
    m.add(box(0.244, 0.018, 0.004, hi, center=(0.0, 0.532, z_face), emissive=True))

    if crt_mode == "666":
        for row in range(5):
            jit = math.sin(sec * 24.0 + row * 1.9) * 0.018
            bw = 0.10 + 0.08 * (0.5 + 0.5 * math.cos(sec * 13.0 + row))
            m.add(box(bw, 0.014, 0.005, (255, 76, 62) if row % 2 == 0 else (180, 32, 32),
                      center=(jit, 0.494 - row * 0.030, z_face + 0.001), emissive=True))
    elif crt_mode == "vostral":
        m.add(box(0.18, 0.028, 0.005, (238, 66, 52), center=(0.0, 0.484, z_face + 0.001), emissive=True))
        for row in range(3):
            m.add(box(0.20, 0.010, 0.004, (24, 20, 16), center=(0.0, 0.440 - row * 0.026, z_face + 0.001),
                      emissive=True))
        for b in range(6):
            bh = 0.012 + 0.020 * (0.5 + 0.5 * math.sin(sec * 4.5 + b * 0.7))
            m.add(box(0.016, bh, 0.005, hi, center=(-0.075 + b * 0.030, 0.362 + bh * 0.5, z_face + 0.001),
                      emissive=True))
    elif station == "settings":
        # 4 unmistakable calibration slider rows (track + filled bar + bright knob)
        sliders = (0.78, 0.62, 0.88, 0.50)
        for idx, frac in enumerate(sliders):
            sy = 0.494 - idx * 0.032
            # Left label stub
            m.add(box(0.052, 0.011, 0.004, mid, center=(-0.094, sy, z_face), emissive=True))
            # Track rail
            m.add(box(0.148, 0.007, 0.004, dim, center=(0.040, sy, z_face), emissive=True))
            # Filled active portion
            fw = 0.148 * frac
            m.add(box(fw, 0.009, 0.005, hi, center=(-0.034 + fw * 0.5, sy, z_face + 0.001),
                      emissive=True))
            # Bright slider thumb
            m.add(box(0.012, 0.019, 0.006, (255, 246, 212),
                      center=(-0.034 + fw, sy, z_face + 0.002), emissive=True))
        # Bottom-left gamma calibration 5-step greyscale strip
        for g in range(5):
            v = 48 + g * 48
            m.add(box(0.022, 0.016, 0.005, (v, v, v),
                      center=(-0.106 + g * 0.025, 0.368, z_face + 0.001), emissive=True))
        # Bottom-right animated 5-band audio equalizer
        for b in range(5):
            bh = 0.010 + 0.030 * (0.5 + 0.5 * math.sin(sec * 5.6 + b * 1.1))
            m.add(box(0.014, bh, 0.005, (255, 190, 74) if b == 4 else hi,
                      center=(0.034 + b * 0.021, 0.358 + bh * 0.5, z_face + 0.001), emissive=True))
    elif station == "exit":
        # Standby power-off horizontal bar + pulsing red standby indicator
        m.add(box(0.18, 0.008, 0.004, hi, center=(0.0, 0.445, z_face), emissive=True))
        if ((int(t_ms) // 600) % 2) == 0:
            m.add(box(0.028, 0.028, 0.005, (255, 86, 68), center=(0.0, 0.405, z_face + 0.001),
                      emissive=True))
    else:
        # Operational KRAPNET telemetry lines + animated signal bars
        widths = (0.19, 0.14, 0.21, 0.12)
        for idx, bw in enumerate(widths):
            ly = 0.496 - idx * 0.028
            m.add(box(bw, 0.010, 0.004, mid, center=(-0.118 + bw * 0.5, ly, z_face),
                      emissive=True))
        for b in range(7):
            bh = 0.010 + 0.026 * (0.5 + 0.5 * math.sin(sec * 3.8 + b * 0.9))
            bx = -0.096 + b * 0.032
            m.add(box(0.016, bh, 0.004, hi if b % 2 == 0 else mid,
                      center=(bx, 0.362 + bh * 0.5, z_face), emissive=True))
        if ((int(t_ms) // 480) % 2) == 0:
            m.add(box(0.014, 0.018, 0.005, (248, 252, 240),
                      center=(0.088, 0.412, z_face + 0.001), emissive=True))

    placed = Mesh()
    placed.add(m, m=rot_y(162), t=(0.24, 0.76, 2.02))
    return placed


def _draw_mp_squad(r, t_ms, station):
    """Draw the two armed Arena operators & live Blue-vs-Red radar blips in the east bay."""
    from engine3d import POSES
    from engine3d.core import Mesh, box
    from engine3d.hold import hold_cached

    blue_rig, red_rig = _build_mp_rigs()
    sec = t_ms * 0.001

    # Operator 1 (KRAP Blue, armed OS-12) tucked in the east bay clear of idle's edge
    p1_pos = (3.44, 0.0, 2.34)
    p1_yaw = -132.0
    p1_base = hold_cached(blue_rig, POSES["ready"], "os12", "ready", key="menu_mp_b")
    p1_pose = _life_pose(p1_base, t_ms, amp=0.45, seed=31)
    p1_pose["head_y"] = math.sin(sec * 0.65) * 10.0
    r.add_blob_shadow(p1_pos, 0.38, 0.38, strength=0.42)
    r.add_humanoid(blue_rig, p1_pose, p1_pos, p1_yaw, rifle_on=True)

    # Operator 2 (Guard Red, armed rifle) standing closer right, facing slightly across
    p2_pos = (3.48, 0.0, 0.96)
    p2_yaw = -56.0
    p2_base = hold_cached(red_rig, POSES["stand"], "rifle", "carry", key="menu_mp_r")
    p2_pose = _life_pose(p2_base, t_ms, amp=0.45, seed=53)
    p2_pose["head_y"] = math.cos(sec * 0.55) * 12.0
    r.add_blob_shadow(p2_pos, 0.38, 0.38, strength=0.42)
    r.add_humanoid(red_rig, p2_pose, p2_pos, p2_yaw, rifle_on=True)

    # Live moving Blue vs Red radar player blips on the wall-mounted Arena Display (x=4.27)
    blips = Mesh()
    x_disp = 4.274
    blue_dots = (
        (1.66 + math.sin(sec * 1.1) * 0.06, 1.62 + math.cos(sec * 0.9) * 0.14),
        (1.56 + math.cos(sec * 0.8) * 0.07, 1.76 + math.sin(sec * 1.2) * 0.12),
    )
    red_dots = (
        (1.70 + math.cos(sec * 1.0) * 0.06, 2.02 + math.sin(sec * 0.85) * 0.12),
        (1.58 + math.sin(sec * 1.3) * 0.05, 2.12 + math.cos(sec * 1.1) * 0.10),
    )
    for by, bz in blue_dots:
        blips.add(box(0.010, 0.036, 0.036, (92, 198, 255), center=(x_disp, by, bz), emissive=True))
    for ry, rz in red_dots:
        blips.add(box(0.010, 0.036, 0.036, (255, 86, 72), center=(x_disp, ry, rz), emissive=True))
    # Sweeping vertical radar scan bar across the arena map
    scan_z = 1.46 + ((sec * 0.45) % 0.84)
    blips.add(box(0.008, 0.44, 0.012, (98, 224, 255), center=(x_disp, 1.66, scan_z), emissive=True))
    r.add_dynamic(blips.verts, _faces(blips))


def _draw_dynamic_and_fx(r, buf, t_ms, station, active_slot_idx, slot_data, crt_rgb, lamp_k):
    """Submit dynamic actors, live CRT UI, dossiers, MP squad, rain & lights."""
    from engine3d.core import Light, Mesh, box, rot_y
    from game import scenery3d

    sec = t_ms * 0.001
    egg = _S["egg"]
    if not egg["lamp_on"]:
        lamp_k = 0.0
    lamp_flick = 0.97 + 0.03 * math.sin(sec * 7.3) + (
        -0.05 if (int(t_ms) // 120) % 43 == 7 else 0.0)
    crt_flick = 0.95 + 0.05 * math.sin(sec * 11.5)
    crt_tint = crt_rgb
    if egg["crt_mode"] == "666":
        crt_tint = (232.0, 58.0, 48.0)
    elif egg["crt_mode"] == "vostral":
        crt_tint = (244.0, 168.0, 56.0)
    elif egg["crt_mode"] == "fuego":
        crt_tint = (255.0, 128.0, 42.0)
    elif egg["crt_mode"] == "relay7":
        crt_tint = (76.0, 224.0, 148.0)
    crt_col = tuple(min(255, max(12, int(crt_tint[i] * crt_flick))) for i in range(3))

    # Deep moody chiaroscuro ambient (Biribel stays dark & grounded, never washed out)
    r.light = Light(
        direction=(-0.38, 0.72, -0.56),
        ambient=0.16,
        diffuse=0.34,
        sky=0.10,
        tint=(0.74, 0.84, 1.00),
    )

    lights = [
        # 1. Focused warm tungsten desk-lamp spot aimed DOWN at dossiers & pistol
        {"pos": (1.64, 1.24, 2.02), "color": (255, 194, 112),
         "intensity": 1.15 * lamp_k * lamp_flick, "range": 2.75,
         "kind": "spot", "dir": (-0.42, -0.88, -0.20), "cone": 0.45},
        # 2. Tight soft warm fill right under the banker's shade (does not hit Biribel)
        {"pos": (1.42, 1.06, 1.94), "color": (255, 186, 102),
         "intensity": 0.36 * lamp_k * lamp_flick, "range": 1.75},
        # 3. Live phosphor CRT screen spill onto keyboard & desk
        {"pos": (0.34, 1.14, 1.62), "color": crt_col,
         "intensity": 0.62 if station == "settings" else 0.44, "range": 2.1},
        # 4. Gentle cool moonlight rim through the casement window (muted so Biribel pops)
        {"pos": (1.40, 1.96, 4.02), "color": (104, 148, 222),
         "intensity": 0.48, "range": 4.2},
        # 5. Warm corkboard gallery lamp (lifts when hovering NEW CAMPAIGN)
        {"pos": (-1.02, 2.38, 3.98), "color": (255, 188, 108),
         "intensity": 1.08 if station == "new" else 0.56, "range": 3.4},
        # 6. East-wing MP Arena Staging Bay key light (cool steel-blue + warm accent)
        {"pos": (3.15, 2.18, 1.75),
         "color": (154, 204, 250) if station == "multiplayer" else (188, 166, 134),
         "intensity": 1.12 if station == "multiplayer" else 0.34, "range": 4.2},
        # 7. Red EXIT bulkhead glow above the ajar steel door
        {"pos": (-3.00, 2.42, 1.55), "color": (242, 66, 52),
         "intensity": 1.15 if station == "exit" else 0.32, "range": 3.2},
    ]
    # 8. Real desktop-wallpaper-tinted light spilling out of the ajar Exit Door
    desk_surf, desk_spill = _desktop_portal_surface()
    lights.append(
        {"pos": (-3.18, 1.15, 1.72), "color": desk_spill,
         "intensity": 1.05 if station == "exit" else 0.28, "range": 3.4}
    )
    r.set_lights(lights, cap=8)
    r.set_pools([
        {"pos": (1.06, 0.02, 1.90), "range": 2.3, "color": (255, 186, 102),
         "intensity": 0.28 * lamp_k, "hot": (255, 222, 158)},
        {"pos": (3.35, 0.02, 1.75), "range": 2.6, "color": (96, 162, 232),
         "intensity": 0.34 if station == "multiplayer" else 0.12, "hot": (156, 208, 255)},
        {"pos": (-2.75, 0.02, 1.72), "range": 2.4, "color": desk_spill,
         "intensity": 0.42 if station == "exit" else 0.10, "hot": desk_spill},
    ], cap=4)

    _paint_night_sky(r, buf)

    r.begin()
    r.add_static()

    # ── Fourth-wall 16:9 Desktop Portal Plane behind the ajar Exit Door ──
    # Placed at x = -4.28 with exact 16:9 geometry (4.00m x 2.25m) so the user's
    # real wallpaper, icons, and taskbar render with ZERO aspect stretch and true
    # depth parallax behind the steel door frame!
    if station == "exit" or _S["tgt"][0] < -1.0:
        px = -4.28
        pverts = [
            (px, 0.00, -0.35),
            (px, 2.25, -0.35),
            (px, 2.25, 3.65),
            (px, 0.00, 3.65),
        ]
        if _S["is_gl"] and hasattr(r, "set_extra_textures"):
            r.set_extra_textures((f"desktop_{_S['desktop_min']}", desk_surf))
            puvs = ((0.0, 1.0), (0.0, 0.0), (1.0, 0.0), (1.0, 1.0))
            pfaces = [((0, 1, 2, 3), desk_spill, 1, True, None, True, 0.0, ("uv", -2.0, puvs))]
            r.add_dynamic(pverts, pfaces)
        else:
            r.add_dynamic(pverts, [((0, 1, 2, 3), desk_spill, 1, True, None, True)])

    # ── Live CRT phosphor glass + crisp diegetic UI overlay (sliders on SETTINGS!) ──
    crt_bg = tuple(max(10, int(c * 0.24)) for c in crt_col)
    crt_disp = scenery3d.workstation_display("pc_zarya", "monitor_crt", crt_bg)
    if crt_disp is not None:
        placed = Mesh()
        placed.add(crt_disp, m=rot_y(162), t=(0.24, 0.76, 2.02))
        r.add_dynamic(placed.verts, _faces(placed))
    crt_ui = _crt_ui_overlay(crt_col, t_ms, station)
    r.add_dynamic(crt_ui.verts, _faces(crt_ui))

    # ── Three physical Operation Dossier folders (active slot highlighted) ──
    for i, pair in enumerate(_S["folder_meshes"]):
        verts, faces = pair["active" if i == active_slot_idx else "idle"]
        r.add_dynamic(verts, faces)

    # ── Interactive Banker's Lamp (lit/unlit) & Rotary Phone Handset (cradled/ring/lifted) ──
    pm = _S["prop_meshes"] or {}
    lkey = "lamp_1" if egg["lamp_on"] else "lamp_0"
    if lkey in pm:
        r.add_dynamic(*pm[lkey])
    if egg["phone_active"] and "handset_lifted" in pm:
        r.add_dynamic(*pm["handset_lifted"])
    elif egg["phone_ringing"] and pm.get("handset") is not None:
        from engine3d.core import rot_z
        vib_y = abs(math.sin(sec * 82.0)) * 0.0055
        vib_x = math.sin(sec * 94.0) * 0.0035
        vib_r = math.sin(sec * 88.0) * 3.4
        hm = Mesh()
        hm.add(pm["handset"], m=rot_z(vib_r), t=(-0.03 + vib_x, 0.88 + vib_y, 1.62))
        r.add_dynamic(hm.verts, _faces(hm))
    elif "handset_cradle" in pm:
        r.add_dynamic(*pm["handset_cradle"])

    # ── Blinking radio & telephone relay LEDs + cigarette ember ──
    if egg["phone_ringing"]:
        blink_fast = 110
    elif egg["phone_active"]:
        blink_fast = 220
    else:
        blink_fast = 260 if station == "multiplayer" else 680
    led_on = ((int(t_ms) // blink_fast) % 2) == 0
    leds = Mesh()
    if led_on:
        led_col = (255, 86, 56) if egg["phone_ringing"] else ((112, 232, 138) if egg["phone_active"] else (255, 168, 56))
        leds.add(box(0.018, 0.018, 0.014, led_col,
                     center=(-0.03, 0.81, 1.54), emissive=True))
    ember_k = 0.72 + 0.28 * math.sin(sec * 3.4)
    leds.add(box(0.012, 0.010, 0.012,
                 (int(255 * ember_k), int(96 * ember_k), int(34 * ember_k)),
                 center=(0.64, 0.785, 1.62), emissive=True))
    if leds.verts:
        r.add_dynamic(leds.verts, _faces(leds))

    # ── Live 3D Biribel by the rain-streaked window (skip when camera faces west Exit) ──
    if _S["tgt"][0] > -1.8:
        from engine3d import mouth_flap
        outfit = _biribel_outfit_for_slot(slot_data)
        rig = _biribel_rig(outfit)
        mouth = mouth_flap(t_ms, 7) if egg["phone_talking"] else 0.0
        rig.set_expression(egg["biribel_expr"], mouth)
        bpos, byaw, bpose = _biribel_pose(t_ms, station)
        r.add_blob_shadow(bpos, 0.38, 0.38, strength=0.42)
        r.add_humanoid(rig, bpose, bpos, byaw, rifle_on=False)

    # ── East-wing KRAPNET Multiplayer Arena Squad & Live Radar Blips (view-culled) ──
    if station == "multiplayer" or _S["tgt"][0] > 1.35:
        _draw_mp_squad(r, t_ms, station)

    # ── Atmospheric sprites: tight lamp halo, exit sign halo, tower beacon, window rain ──
    lay = 6
    if lamp_k > 0.02:
        r.add_sprite((1.70, 1.24, 2.06),
                     _glow_sprite((255, 198, 118), 0.34, 0.36 * lamp_k * lamp_flick, max_px=30),
                     layer=lay)
    if egg["phone_ringing"] and led_on:
        r.add_sprite((-0.03, 0.84, 1.54),
                     _glow_sprite((255, 118, 58), 0.28, 0.56, max_px=26),
                     layer=lay)
    glint_age = t_ms - egg["notebook_glint_ms"]
    if 0 <= glint_age < 1200:
        gk = 1.0 - glint_age / 1200.0
        r.add_sprite((1.54, 0.80, 1.66),
                     _glow_sprite((255, 194, 96), 0.32, 0.65 * gk, max_px=28),
                     layer=lay)
    if station == "exit" or _S["tgt"][0] < -1.5:
        r.add_sprite((-3.26, 2.40, 1.55),
                     _glow_sprite((255, 68, 54), 0.56, 0.62, max_px=52),
                     layer=lay)
    beacon_k = 0.5 + 0.5 * math.sin(t_ms * (math.tau / 1300.0))
    if beacon_k > 0.25:
        r.add_sprite((2.65, 6.65, 24.5),
                     _glow_sprite((255, 58, 46), 0.85, 0.70 * beacon_k, max_px=20),
                     layer=1)

    # 3D diagonal rain strictly outside the casement window (layer=1 -> occluded by walls/CRT)
    rain_col = (132, 164, 206)
    for rx, ry0, rz, spd, length in _S["rain"]:
        span = 1.62
        ry = 2.54 - ((ry0 - 0.94 + sec * spd) % span)
        y_bot = max(0.95, ry - length)
        if ry > y_bot + 0.02:
            p0 = (rx, ry, rz)
            p1 = (rx - (ry - y_bot) * 0.14, y_bot, rz)
            r.add_line3d(p0, p1, rain_col, width=1, layer=1)

    def _make_mote(rad):
        def _draw(surf, sx, sy, _sc, _z):
            pygame.draw.circle(surf, (238, 204, 148), (int(sx), int(sy)), rad)
        _draw.light = False
        _draw.bounds = (-rad - 1, -rad - 1, rad + 1, rad + 1)
        _draw._gl_spec = {
            "kind": "halo",
            "col": (238, 204, 148),
            "core": (255, 240, 208),
            "intensity": 0.45,
            "radius_m": 0.014,
            "max_px": float(max(2, rad + 1)),
            "power": 1.5,
            "peak": 0.65,
            "core_boost": 0.4,
            "core_r": 0.35,
            "far_fade": 18.0,
            "far_span": 6.0,
            "hdr": 1.0,
        }
        return _draw

    if _S["is_gl"] and not getattr(r, "_is_gles", False):
        for mx, my, mz, ph, sp in _S["motes"][:10]:
            dx = math.sin(sec * sp + ph) * 0.06
            dy = math.cos(sec * sp * 0.7 + ph) * 0.04
            r.add_sprite((mx + dx, my + dy, mz), _make_mote(1), layer=lay)


def _update_prop_hits(r, out_size):
    """Project 3D safehouse prop bounding boxes to screen rects sorted front-to-back."""
    sw, sh = out_size
    if sw <= 0 or sh <= 0 or r.w <= 0 or r.h <= 0:
        _S["prop_hits"] = []
        return
    sx_k = sw / float(r.w)
    sy_k = sh / float(r.h)
    hits = []
    for name, (mn, mx) in _PROP_BOXES.items():
        xs, ys, zs = [], [], []
        for x in (mn[0], mx[0]):
            for y in (mn[1], mx[1]):
                for z in (mn[2], mx[2]):
                    p = r.project((x, y, z))
                    if p is not None and p[2] > 0.25:
                        xs.append(p[0] * sx_k)
                        ys.append(p[1] * sy_k)
                        zs.append(p[2])
        if len(xs) < 2:
            continue
        x0 = max(0, int(math.floor(min(xs))))
        y0 = max(0, int(math.floor(min(ys))))
        x1 = min(sw, int(math.ceil(max(xs))))
        y1 = min(sh, int(math.ceil(max(ys))))
        if x1 - x0 < 8 or y1 - y0 < 8:
            continue
        hits.append((name, sum(zs) / len(zs), pygame.Rect(x0, y0, x1 - x0, y1 - y0)))
    hits.sort(key=lambda item: item[1])
    _S["prop_hits"] = hits


def render_into(surface, *, station=None, slot_focus=None, active_slot_idx=0,
                slot_data=None, mouse_norm=(0.0, 0.0), dim_alpha=0):
    """Render the live 3D KRAPNET safehouse directly onto *surface*.

    Returns True on success, False if disabled or if rendering failed.
    """
    if not enabled():
        return False

    try:
        r, buf = _ensure_renderer()
        now = _now_ms()
        if _S["last_ms"] < 0:
            dt = 0.0
        else:
            dt = min(0.06, max(0.0, (now - _S["last_ms"]) / 1000.0))
        _S["last_ms"] = now

        if station is not None:
            set_station(station, slot_focus=slot_focus)
        st = _S["station"]
        sf = _S["slot_focus"]

        reduced = bool(getattr(STATE, "reduced_motion", False))
        frozen = os.environ.get("ACA_FREEZE", "").strip() == "1"

        base_eye, base_tgt, base_fov = _CAM_STATIONS.get(st, _CAM_STATIONS["idle"])
        t_eye = list(base_eye)
        t_tgt = list(base_tgt)
        if st == "slot_select":
            shift = (sf - 1) * 0.24
            t_eye[0] += shift
            t_tgt[0] += shift * 0.65

        cam_spd = 4.6
        if reduced or frozen or dt == 0.0:
            _S["eye"] = t_eye
            _S["tgt"] = t_tgt
            _S["fov"] = float(base_fov)
        else:
            for i in range(3):
                _S["eye"][i] = _lerp_dt(_S["eye"][i], t_eye[i], cam_spd, dt)
                _S["tgt"][i] = _lerp_dt(_S["tgt"][i], t_tgt[i], cam_spd, dt)
            _S["fov"] = _lerp_dt(_S["fov"], float(base_fov), cam_spd, dt)

        tgt_crt, tgt_lk = _CRT_CUES.get(st, _CRT_CUES["idle"])
        if reduced or frozen or dt == 0.0:
            _S["crt_rgb"] = [float(c) for c in tgt_crt]
            _S["lamp_k"] = float(tgt_lk)
        else:
            for i in range(3):
                _S["crt_rgb"][i] = _lerp_dt(_S["crt_rgb"][i], float(tgt_crt[i]), 5.2, dt)
            _S["lamp_k"] = _lerp_dt(_S["lamp_k"], float(tgt_lk), 4.5, dt)

        nx = max(-1.0, min(1.0, float(mouse_norm[0])))
        ny = max(-1.0, min(1.0, float(mouse_norm[1])))
        if reduced or frozen:
            _S["px"], _S["py"] = 0.0, 0.0
            drift_x = drift_y = 0.0
        else:
            _S["px"] = _lerp_dt(_S["px"], nx, 5.0, dt)
            _S["py"] = _lerp_dt(_S["py"], ny, 5.0, dt)
            sec = now * 0.001
            drift_x = math.sin(sec * 0.42) * 0.020
            drift_y = math.cos(sec * 0.31) * 0.012

        eye = (
            _S["eye"][0] + _S["px"] * 0.065 + drift_x,
            _S["eye"][1] - _S["py"] * 0.040 + drift_y,
            _S["eye"][2],
        )
        tgt = (
            _S["tgt"][0] + _S["px"] * 0.032,
            _S["tgt"][1] - _S["py"] * 0.022,
            _S["tgt"][2],
        )

        t_anim = 0 if (reduced or frozen) else int(now)

        egg = _S["egg"]
        egg_key = (
            egg["lamp_on"], egg["phone_ringing"], egg["phone_active"],
            egg["phone_talking"], egg["biribel_look_cam"], egg["biribel_expr"],
            egg["biribel_turned"], egg["crt_mode"],
        )

        if not _S["is_gl"]:
            cache_key = (st, sf, active_slot_idx, egg_key)
            if (_S["sw_cache"] is not None and _S["sw_cache_key"] == cache_key
                    and (reduced or frozen or (t_anim - _S["last_sw_ms"] < 95))):
                surface.blit(_S["sw_cache"], (0, 0))
                if dim_alpha > 0:
                    _blit_dim(surface, dim_alpha)
                return True

        r.set_camera(eye, tgt, _S["fov"], roll=0.0)
        _update_prop_hits(r, surface.get_size())
        _draw_dynamic_and_fx(r, buf, t_anim, st, active_slot_idx, slot_data,
                             _S["crt_rgb"], _S["lamp_k"])

        if _S["is_gl"] and hasattr(r, "flush_to"):
            is_gles = bool(getattr(r, "_is_gles", False))
            post = {
                "bloom": 0.0 if is_gles else 0.28,
                "bloom_knee": 0.74,
                "gamma": 0.94,
                "vignette": 0.30,
                "vig_mode": 2,
                "grain": 0.0 if (is_gles or reduced or frozen) else 0.09,
                "grain_seed": (t_anim // 40) & 0xFFFF,
                "hdr_rolloff": True,
            }
            r.flush_to(surface, post=post)
        else:
            r.flush(buf)
            scaled = pygame.transform.smoothscale(buf, surface.get_size())
            _S["sw_cache"] = scaled
            _S["sw_cache_key"] = (st, sf, active_slot_idx, egg_key)
            _S["last_sw_ms"] = t_anim
            surface.blit(scaled, (0, 0))

        if dim_alpha > 0:
            _blit_dim(surface, dim_alpha)
        return True
    except Exception:
        _S["failed"] = True
        return False


_DIM_CACHE = {}


def _blit_dim(surface, alpha):
    a = max(0, min(255, int(alpha)))
    s = _DIM_CACHE.get(a)
    if s is None or s.get_size() != surface.get_size():
        s = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        s.fill((6, 8, 12, a))
        _DIM_CACHE[a] = s
    surface.blit(s, (0, 0))
