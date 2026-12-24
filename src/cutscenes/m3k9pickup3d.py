"""M3 cell-block armory: Biribel takes the K-9 off its shadow board.

One continuous take through his own eyes. The three scene ids are adjacent
sections of one clock (the lengths come from ``cutscenes.k9``, which stays as
the 2D fallback): step up, both hands on it, off the hooks, a look at its
flank, chamber, low ready. Every tool on the board has its outline painted
behind it, so what he leaves on the wall is the K-9's own absence. Seekable;
reads no mission state.
"""
import math
import os

import pygame

from core.config import WIDTH, font_terminal, font_terminal_small
from cutscenes.cast3d import film_failed
from cutscenes.k9 import GRAB_MS, READY_MS, WALL_MS
from cutscenes.m3archives3d import BOTTOM, SIZE, TOP, _baker, _k, _mix, _prop, _put, _rig
from cutscenes.m3vostral3d import _print, arms_only
from engine.text import T as _T
from engine3d import look as _look

SCENES = ("k9_wall_stand", "k9_firstperson_grab", "k9_ready_check")
_START = dict(zip(SCENES, (0, WALL_MS, WALL_MS + GRAB_MS)))
TOTAL_MS = WALL_MS + GRAB_MS + READY_MS
BOARD_Z = 0.70                              # face of the shadow board
ON_WALL = ((0.03, 1.40, 0.655), 0.0, -90.0)      # gun: position, pitch, yaw
LOOK_AT = ((0.10, 1.37, 0.47), -7.0, -72.0)      # flank to camera, muzzle a little up
REACH, REACH_MS = WALL_MS + 60, 720         # hands arrive
UNHOOK, UNHOOK_MS = WALL_MS + 850, 830      # on the timeline's second cue
CHAMBER = WALL_MS + GRAB_MS + 590           # third section's cues: 590 back, 990 home
HOME = WALL_MS + GRAB_MS + 990
READY, PLATE = HOME + 120, WALL_MS + GRAB_MS + 1260
_cache = {"set": None, "failed": False, "err": None}


# ------------------------------------------------------------------ acting
def _stance(t):
    """(pose, pos): up to the board, and half a step back with it."""
    from engine3d import POSES
    from cutscenes import m6world3d as motion  # lazy: breath, arm IK
    pose = motion.life_pose(dict(POSES["stand"]), t, amp=0.7, seed=4)
    pose["spine"] = 5.0 * _k(t, REACH, REACH_MS) * (1.0 - _k(t, UNHOOK + 200, 700))
    return pose, (0.0, 0.0, -0.95 + 0.95 * _k(t, -100, 1100) - 0.62 * _k(t, READY - 60, 900))


def gun_at(t):
    """(position, pitch, yaw) of the K-9."""
    pose, pos = _stance(t)
    p = _k(t, UNHOOK, UNHOOK_MS)
    at = _mix(ON_WALL[0], LOOK_AT[0], p)
    lift = 0.045 * math.sin(math.pi * min(1.0, p * 1.5)) if p < 0.667 else 0.0   # up, clear of the hooks
    pitch, yaw = (ON_WALL[i] + (LOOK_AT[i] - ON_WALL[i]) * p for i in (1, 2))
    kick = _k(t, CHAMBER, 150) * (1 - _k(t, CHAMBER + 200, 160)) - 1.6 * _k(t, HOME - 30, 50) * (1 - _k(t, HOME + 20, 160))
    at = (at[0] + 0.012 * kick, at[1] + lift + 0.002 * math.sin(t * 0.0021) * p, at[2])
    q = _k(t, READY, 620)
    if q > 0.0:
        ready = ((0.12, 1.37, 0.40 + _stance(t)[1][2]), 6.0, -30.0)
        at = _mix(at, ready[0], q)
        pitch, yaw = pitch + (ready[1] - pitch) * q, yaw + (ready[2] - yaw) * q
    return at, pitch - 2.0 * kick, yaw


def _pullback(t):
    return _k(t, CHAMBER, 230) * (1.0 - _k(t, HOME - 40, 70))


def actor(t):
    """Right hand to the grip, left to the fore-end; the left also chambers it."""
    from cutscenes import m6world3d as motion  # lazy: arm IK
    from cutscenes.m3vent3d import _gun_point
    from engine3d.hold import GRIPS
    h, grips, gun = _rig("biribel"), GRIPS["k9"], gun_at(t)
    pose, pos = _stance(t)
    away = _k(t, CHAMBER - 330, 300) * (1.0 - _k(t, HOME + 40, 300))
    left = _mix(grips["fore"], (lambda k: (k[0] - 0.02, k[1], k[2] + 0.02))(_knob(t)), away)
    rest = h.pose_world(pose, pos, 0.0, rifle_on=False)[1]
    for side, grip, start in (("l", left, REACH + 90), ("r", grips["grip"], REACH)):
        near = _k(t, start, REACH_MS - 90)
        if near > 0.0:
            low = (0.26 if side == "r" else -0.26, 1.02, pos[2] + 0.30)     # comes up from below frame
            goal = _mix(_mix(rest[side + "hand"], low, min(1.0, near * 3)), _gun_point(gun, grip), near)
            pose = motion.reach(h, pose, side, goal, pos, 0.0)
    return pose, pos


# -------------------------------------------------------------------- props
def _outline(src, grow, col):
    """The flank of a gun pressed flat: the painted shadow behind a tool."""
    from engine3d import Mesh
    zs, ys = [v[2] for v in src.verts], [v[1] for v in src.verts]
    cz, cy = (min(zs) + max(zs)) / 2, (min(ys) + max(ys)) / 2
    m = Mesh()
    for f in src.faces:
        pts = [src.verts[i] for i in f[0]]
        a, b, c = pts[:3]
        nx = (b[1] - a[1]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[1] - a[1])
        if abs(nx) < 1e-6:
            continue
        flat = [(cz - (cz + (p[2] - cz) * grow), cy + (p[1] - cy) * grow, 0.0) for p in pts]
        area = sum(flat[i][0] * flat[i - 1][1] - flat[i - 1][0] * flat[i][1] for i in range(len(flat)))
        m.face(flat if area > 0 else flat[::-1], col)
    return m, cz


def _label(text, w, h, ink, paper):
    from engine3d import Mesh, box
    m = Mesh()
    m.add(box(w, h, 0.006, paper))
    art = pygame.Surface((int(w * 520), int(h * 520)), pygame.SRCALPHA)
    img = font_terminal_small.render(text, False, ink)
    big = pygame.transform.scale_by(img, min((art.get_width() - 16) / img.get_width(), (art.get_height() - 8) / img.get_height()))
    art.blit(big, big.get_rect(center=art.get_rect().center))
    _print(m, art, w, h, -0.0045)
    return m


def _gun_mesh():
    """The K-9 without its charging knob, which has to travel."""
    from engine3d import Mesh
    from cutscenes.m3vent3d import _k9
    src = _k9()
    knob = [v[0] < -0.045 and 0.09 < v[1] < 0.115 and 0.155 < v[2] < 0.185 for v in src.verts]
    return Mesh(src.verts, [(f[0], tuple(int(c * 0.78) for c in f[1]), *f[2:])
                            for f in src.faces if not all(knob[i] for i in f[0])])


def _handle():
    from engine3d import box
    return box(0.030, 0.014, 0.020, (12, 99, 140))


def _knob(t):
    return (-0.056, 0.102, 0.170 - 0.105 * _pullback(t))


# ---------------------------------------------------------------------- set
def _set(r):
    from engine3d import Mesh, box, os12_mesh, quad_xz
    from cutscenes.m3vent3d import _k9
    bake = _baker(r)
    wall, locker = (70, 80, 82), (62, 78, 76)
    bake(quad_xz(-3.0, -2.0, 3.0, 1.1, 0.0, (74, 76, 74), seg=0.8))
    bake(box(6.0, 3.0, 0.2, wall, center=(0, 1.5, 0.86), seg=0.7))
    bake(box(6.0, 0.1, 3.4, (48, 52, 52), center=(0, 2.95, -0.6), seg=1.0))
    bake(box(6.0, 0.08, 0.02, (150, 122, 52), center=(0, 0.92, 0.75), seg=0.8))
    # Lockers either side; one padlocked, one that somebody stopped locking.
    for i, x in enumerate((-2.12, -1.56, 1.28, 1.84)):
        ajar = i == 2
        bake(box(0.54, 1.95, 0.42, locker, center=(x, 0.98, 0.56)))
        bake(box(0.48, 1.85, 0.02, (28, 34, 34) if ajar else (74, 92, 88), center=(x, 0.98, 0.34)))
        if ajar:
            bake(box(0.02, 1.85, 0.46, (74, 92, 88), center=(x + 0.25, 0.98, 0.12)))
            bake(box(0.44, 0.02, 0.02, (120, 124, 120), center=(x, 1.62, 0.325)))
        else:
            for k in range(4):
                r.bake(box(0.26, 0.014, 0.01, (30, 38, 38), center=(x, 1.62 + k * 0.05, 0.327)))
            r.bake(box(0.05, 0.07, 0.03, (158, 128, 70), center=(x + 0.17, 1.02, 0.325)))
    # The shadow board: every tool has its outline, one tool is home.
    bake(box(1.56, 1.24, 0.03, (52, 62, 60), center=(0, 1.52, BOARD_Z + 0.02), seg=0.4))
    for y in (0.89, 2.15):
        bake(box(1.62, 0.04, 0.06, (96, 104, 102), center=(0, y, BOARD_Z + 0.01)))
    for x in (-0.80, 0.80):
        bake(box(0.04, 1.30, 0.06, (96, 104, 102), center=(x, 1.52, BOARD_Z + 0.01)))
    for i in range(14):
        for j in range(11):
            r.bake(box(0.012, 0.012, 0.004, (30, 38, 37), center=(-0.72 + i * 0.1108, 1.0 + j * 0.104, BOARD_Z + 0.004)))
    paint = (150, 146, 118)
    for src, grow, (x, y) in ((_k9(), 1.05, ON_WALL[0][:2]), (os12_mesh(), 1.0, (0.10, 1.90))):
        flat, cz = _outline(src, grow, paint)
        m = Mesh()
        m.add(flat, t=(x - cz, y, BOARD_Z - 0.001))
        r.bake(m)
    for x, y in ((-0.17, 1.50), (0.27, 1.45), (-0.30, 1.92), (0.22, 1.92)):
        r.bake(box(0.018, 0.018, 0.09, (150, 156, 152), center=(x, y, BOARD_Z - 0.04)))
        r.bake(box(0.018, 0.04, 0.012, (150, 156, 152), center=(x, y + 0.012, BOARD_Z - 0.085)))
    for text, x, y, w, ink, paper in ((_T("k9.ipa_armory_07"), -0.44, 1.04, 0.56, (222, 214, 184), (34, 44, 42)),
                                      (_T("k9.k_9"), 0.05, 1.05, 0.24, (52, 48, 44), (206, 200, 178))):
        m = Mesh()
        m.add(_label(text, w, 0.085, ink, paper), t=(x, y, BOARD_Z - 0.004))
        r.bake(m)
    # Batten lamp over the board.
    bake(box(1.16, 0.07, 0.16, (40, 46, 46), center=(0, 2.40, 0.50)))
    r.bake(box(1.04, 0.03, 0.09, (244, 240, 208), center=(0, 2.355, 0.50), emissive=True))


def _renderer():
    if _cache["set"] is None:
        from engine3d import Light, Renderer
        r = Renderer(*SIZE, fog=(11, 14, 15), fog_start=6, fog_end=16)
        r.light = Light(direction=(-0.2, 0.9, -0.4), ambient=0.24, diffuse=0.30,
                        sky=0.05, tint=(0.94, 0.98, 0.96))
        r.light_albedo = True
        _set(r)
        _cache["set"] = (r, pygame.Surface(SIZE))
    return _cache["set"]


# -------------------------------------------------------------------- draw
def _draw(scene, surface, t):
    from cutscenes import m6fx3d as fx  # lazy: presentation/camera kit
    from cutscenes.m3vent3d import _gun_point
    t = min(TOTAL_MS, _START[scene] + t)
    r, buf = _renderer()
    pose, pos = actor(t)
    gun = gun_at(t)
    q = _k(t, READY, 620)
    step = math.sin(math.pi * _k(t, 0, 800))
    eye = (0.0, 1.70 - 0.018 * step, pos[2] + 0.02 + 0.05 * _k(t, REACH, REACH_MS) * (1 - _k(t, UNHOOK, 700)))
    look = _mix((0.0, 1.47, BOARD_Z), (0.05, 1.42, 0.55), _k(t, UNHOOK, UNHOOK_MS))
    look = _mix(look, (0.02, 1.50, BOARD_Z), q)             # up again: at the shape it left
    fx.set_cam(r, t, eye, look, 80, hh=0.03)
    flick = 0.55 if 300 < t < 345 or 400 < t < 430 else 1.0  # the lamp notices him too
    r.set_lights([
        {"pos": (0.0, 2.25, 0.25), "color": (248, 240, 204), "intensity": 1.0 * flick, "range": 3.2},
        {"pos": (0.0, 1.5, -0.7), "color": (150, 178, 190), "intensity": 0.55, "range": 2.6},
        {"pos": (-2.2, 1.9, -0.5), "color": (228, 74, 52), "intensity": 0.4 + 0.35 * math.sin(t * 0.005), "range": 3.0},
    ])
    buf.fill((11, 14, 15))
    r.begin()
    _look.scene(r, "film")
    r.add_static()
    h = _rig("biribel")
    r.add_humanoid(h, arms_only(h, pose, pos, 0.0), pos, 0.0, rifle_on=False)
    _put(r, _prop("k9_board_gun", _gun_mesh), gun[0], gun[2], gun[1])
    _put(r, _prop("k9_handle", _handle), _gun_point(gun, _knob(t)), gun[2], gun[1])
    r.add_sprite((0.0, 2.33, 0.46), fx.glow((248, 240, 200), 0.5, t=t, intensity=0.4 * flick, max_px=60), layer=6)
    r.flush(buf)
    surface.fill((5, 6, 7))
    fx.grade_cine(buf)
    fx.present_crisp(buf, surface.subsurface((0, TOP, WIDTH, BOTTOM - TOP)))
    a = round(255 * _k(t, PLATE, 200))
    if a:
        title = font_terminal.render(_T("k9.k_9_acquired"), True, (228, 236, 208))
        sub = font_terminal_small.render(_T("k9.suppressed_smg_24_rounds_2_spare"), True, (178, 198, 188))
        w = max(title.get_width(), sub.get_width()) + 32
        plate = pygame.Surface((w, 62), pygame.SRCALPHA)
        plate.fill((9, 14, 17, 205))
        pygame.draw.rect(plate, (136, 184, 158), (0, 0, 4, 62))
        plate.blit(title, (14, 8))
        plate.blit(sub, (14, 36))
        plate.set_alpha(a)
        surface.blit(plate, (46, TOP + 26))


def draw(scene, surface, t):
    """Return False to let the 2D take in cutscenes.k9 paint instead."""
    if scene not in SCENES or os.environ.get("ACARISTAN_CUTSCENE3D", "1").strip() == "0" or _cache["failed"]:
        return False
    try:
        _draw(scene, surface, max(0.0, float(t)))
        return True
    except Exception as exc:
        film_failed(_cache, exc, scene)
        return False
