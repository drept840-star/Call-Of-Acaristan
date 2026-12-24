"""M3 Comms -> Archives: a lift ride, the lobby, and two faces in a door window.

Two baked sets. The cab opens on the west wall of the archives lobby (+z east
into the room, -x north to the atrium doors, as on the gameplay map). The
atrium shot looks back at those doors from the guards' side. Everything is
seekable from the shot-local ``t`` and reads no mission state. The live-map
pan in ``missions.m3.draw`` stays as the fallback.
"""
import math
import os

import pygame

from core.config import HEIGHT, SCENE_TOP, WIDTH, font_location, font_location_sub
from cutscenes.cast3d import film_failed, humanoid3d, rifle_asset
from engine.text import T as _T
from engine3d import look as _look

SCENES = ("m3_archives_ingame_enter", "m3_archives_ingame_join", "m3_archives_ingame_reveal")
TOP, BOTTOM = SCENE_TOP + 6, HEIGHT - 158
SIZE = (int(WIDTH * 0.64), int((BOTTOM - TOP) * 0.64))
# The two "join" shots share a scene id. The second starts here
# (scene_time_offset_ms), so holding the first can never open the doors early.
DOORS_AT = 60000
OPEN, OPEN_MS = 350, 750         # leaves part, after the shot starts
GO, GO_MS = 1050, 2700           # Biribel steps off; Volkov FOLLOW ms later
FOLLOW = 600
PEEK, LOOK, LOOK_MS, CYCLE = 500, 2500, 1500, 7000   # reveal: the guard checks the doors
DOOR_Z = 1.25                    # lift door plane
VOLKOV, BIRIBEL = (0.46, 0.0, -0.15), (-0.46, 0.0, -0.15)
READER = (-1.25, 0.0, 3.9)
PEEKERS = {"biribel": (-0.72, -0.85), "volkov": (0.72, -0.85)}
_cache = {"sets": {}, "rigs": {}, "routes": {}, "props": {}, "failed": False, "err": None}
_PACKED = {}
# Same prisoner wardrobe as missions.m3.draw3d (see m3staging).
_PRISONER = dict(jacket=(88, 64, 46), pants=(88, 64, 46), vest=None,
                 pouches=False, accent=None, armband=(88, 64, 46), belt=None,
                 buckle=None, cuff=(56, 42, 32), lapel=None, shirt=None)
BRASS, WOOD, DADO = (158, 128, 70), (98, 70, 44), (104, 78, 54)
WALL, STEEL, DARK = (112, 110, 98), (92, 104, 106), (34, 38, 40)
PAPER = (206, 200, 178)


def _k(t, start, duration):
    p = max(0.0, min(1.0, (t - start) / duration))
    return p * p * (3.0 - 2.0 * p)


def _mix(a, b, p):
    return tuple(x + (y - x) * p for x, y in zip(a, b))


def _rig(who):
    if who not in _cache["rigs"]:
        extra = _PRISONER if who == "biribel" else {"rifle": "rifle"} if who == "ipa" else {}
        _cache["rigs"][who] = humanoid3d(who, **extra)
    return _cache["rigs"][who]


# ------------------------------------------------------------------ acting
def ride_actor(who, t, talking=False):
    """Shoulder to shoulder in the cab, eyes front, like any two commuters."""
    from engine3d import POSES
    from cutscenes import m6world3d as motion  # lazy: breath only
    p = motion.life_pose(dict(POSES["stand"]), t, amp=1.3, seed=1 if who == "volkov" else 4)
    if talking:
        if who == "volkov":              # the line goes at the doors, then at him
            p["head_y"] = p.get("head_y", 0) - 52 * _k(t, 2300, 420) * (1 - _k(t, 4500, 500))
        else:                            # it lands late: eyes across, then down
            p["head_y"] = p.get("head_y", 0) + 40 * _k(t, 5000, 600) * (1 - _k(t, 6500, 600))
            p["head_p"] = p.get("head_p", 0) + 13 * _k(t, 3300, 700) * (1 - _k(t, 4850, 400))
    return p, VOLKOV if who == "volkov" else BIRIBEL, 0.0


def _walk(who, points, t, start, duration):
    from cutscenes import m6world3d as motion  # lazy: planted-foot walk
    if points not in _cache["routes"]:
        route = motion.path(points)
        stride = motion.walk_stride(route.length)
        _cache["routes"][points] = (route, stride, motion.walk_span(route.length, stride))
    route, stride, (g0, g1) = _cache["routes"][points]
    return motion.walk(_rig(who), route, g0 + (g1 - g0) * motion.travel(t, start, duration), stride)


def exit_actor(who, t):
    """Biribel leads toward the atrium; Volkov takes the rear and checks it."""
    if who == "biribel":
        pose, pos, yaw = _walk(who, ((-0.46, -0.15), (-0.46, 2.1), (-1.15, 3.7)), t, GO, GO_MS)
        pose["head_y"] = pose.get("head_y", 0) - 30 * _k(t, GO + 1300, 600)
    else:
        pose, pos, yaw = _walk(who, ((0.46, -0.15), (0.42, 2.0), (0.10, 3.1)), t, GO + FOLLOW, GO_MS - 300)
        end = GO + FOLLOW + GO_MS - 300
        pose["head_y"] = pose.get("head_y", 0) + 62 * _k(t, end - 700, 500) * (1 - _k(t, end + 900, 600))
    return pose, pos, yaw


def _glance(t):
    """0..1: how far the reading guard has turned to check the doors."""
    u = t % CYCLE
    return _k(u, LOOK, 380) * (1.0 - _k(u, LOOK + LOOK_MS, 450))


def peek(who, t):
    """0..1 head height in the window: up to look, gone before he turns."""
    late = 0 if who == "biribel" else 260
    u = t % CYCLE
    up = _k(t, PEEK + late, 420)
    duck = _k(u, LOOK - 260 + late * 0.35, 200) * (1.0 - _k(u, LOOK + LOOK_MS + 700 + late * 2, 500))
    return up * (1.0 - duck)


def reader_actor(t):
    """The guard is reading the file he was told to box up."""
    from engine3d import POSES
    from cutscenes import m6world3d as motion  # lazy: breath, arm IK
    h, g = _rig("ipa"), _glance(t)
    yaw = 12.0 + 58.0 * g
    p = motion.life_pose(dict(POSES["stand"]), t, seed=2)
    p.update(head_p=30 - 28 * g, head_y=66 * g, twist=14 * g, spine=5)
    page = 0.02 * math.sin(t * 0.0012)
    a = math.radians(yaw)
    fwd, side = (math.sin(a), math.cos(a)), (math.cos(a), -math.sin(a))
    file_at = (READER[0] + fwd[0] * 0.36, 1.17 + page - 0.12 * g, READER[2] + fwd[1] * 0.36)
    for s, sx in (("l", -1), ("r", 1)):
        hand = (file_at[0] + side[0] * 0.15 * sx, file_at[1] - 0.03, file_at[2] + side[1] * 0.15 * sx)
        p = motion.reach(h, p, s, hand, READER, yaw)
    return p, READER, yaw, file_at


# -------------------------------------------------------------------- sets
def _baker(r):
    from cutscenes.ps2mat import mesh as textured  # lazy: shared film materials
    from engine3d.textures import tex  # lazy: numpy stack
    own = {c: tex(name, like=c, tint=True) for c, name in
           ((BRASS, "steel"), (WOOD, "m7_plank"), (DADO, "m7_plank"))}

    def bake(m):
        m.faces = [(f[0], own.get(f[1], f[1]), *f[2:]) for f in m.faces]
        r.bake(textured(m))
    return bake


def _papers(bake, spots):
    from engine3d import Mesh, box, rot_y
    for i, (x, z) in enumerate(spots):
        m = Mesh()
        m.add(box(0.21, 0.004, 0.29, PAPER if i % 3 else (186, 162, 112)), m=rot_y(i * 47), t=(x, 0.006 + i * 0.0006, z))
        bake(m)


def _lift_set(r):
    from engine3d import Mesh, box, m_mul, quad_xz, rot_y, rot_z
    bake = _baker(r)
    # Cab: worn wood panels, steel rail, one tired lamp.
    bake(quad_xz(-1.05, -1.15, 1.05, DOOR_Z, 0.0, (66, 60, 54), seg=0.6))
    bake(box(2.1, 2.45, 0.08, WOOD, center=(0, 1.22, -1.19), seg=0.7))
    for sx in (-1, 1):
        bake(box(0.08, 2.45, 2.4, WOOD, center=(sx * 1.09, 1.22, 0.02), seg=0.7))
        bake(box(0.05, 0.05, 1.9, (150, 156, 152), center=(sx * 0.99, 0.95, -0.05)))
        for z in (-0.85, 0.75):
            bake(box(0.08, 0.04, 0.04, STEEL, center=(sx * 1.02, 0.95, z)))
    bake(box(1.9, 0.05, 0.05, (150, 156, 152), center=(0, 0.95, -1.09)))
    for x in (-0.52, 0.52):
        bake(box(0.02, 2.2, 0.02, (60, 42, 28), center=(x, 1.2, -1.14)))
    bake(box(2.1, 0.14, 0.03, DARK, center=(0, 0.07, -1.13)))
    bake(box(2.2, 0.08, 2.44, (70, 70, 64), center=(0, 2.47, 0.02), seg=0.7))
    bake(box(0.9, 0.05, 0.5, (236, 222, 182), center=(0, 2.41, -0.1), emissive=True))
    # Call panel by the doors: nine buttons, one of them pressed.
    bake(box(0.03, 0.5, 0.2, (150, 156, 152), center=(1.035, 1.25, 0.95)))
    for i in range(9):
        bake(box(0.02, 0.035, 0.035, (240, 176, 80) if i == 7 else (70, 72, 68),
                 center=(1.012, 1.08 + (i // 3) * 0.09 + 0.05, 0.89 + (i % 3) * 0.06), emissive=i == 7))
    # Lobby: west wall round the opening, plaster over a wooden dado.
    z = DOOR_Z + 0.12
    for sx in (-1, 1):
        bake(box(3.9, 1.1, 0.24, DADO, center=(sx * 2.85, 0.55, z), seg=0.8))
        bake(box(3.9, 2.1, 0.24, WALL, center=(sx * 2.85, 2.15, z), seg=0.8))
        bake(box(3.9, 0.06, 0.05, BRASS, center=(sx * 2.85, 1.12, z + 0.13)))
        bake(box(3.9, 0.16, 0.05, DARK, center=(sx * 2.85, 0.08, z + 0.13)))
        bake(box(0.14, 2.3, 0.32, BRASS, center=(sx * 0.88, 1.15, z + 0.02)))
        for i in range(6):
            bake(box(0.03, 0.9, 0.03, (70, 50, 34), center=(sx * (1.25 + i * 0.62), 0.6, z + 0.125)))
    bake(box(1.8, 0.95, 0.24, WALL, center=(0, 2.73, z), seg=0.6))
    bake(box(1.9, 0.14, 0.32, BRASS, center=(0, 2.3, z + 0.02)))
    bake(box(1.0, 0.2, 0.06, DARK, center=(0, 2.56, z + 0.14)))
    bake(quad_xz(-4.8, DOOR_Z, 4.8, 12.0, 0.0, (92, 88, 78), seg=0.8))
    for i in range(1, 9):
        bake(box(9.6, 0.005, 0.02, (58, 56, 50), center=(0, 0.003, DOOR_Z + i * 1.2), seg=1.2))
    for i in range(-3, 4):
        bake(box(0.02, 0.005, 10.6, (58, 56, 50), center=(i * 1.2, 0.003, 6.6), seg=1.2))
    for sx in (-1, 1):
        bake(box(0.2, 1.1, 10.8, DADO, center=(sx * 4.9, 0.55, 6.6), seg=0.9))
        bake(box(0.2, 2.1, 10.8, WALL, center=(sx * 4.9, 2.15, 6.6), seg=0.9))
        bake(box(0.05, 0.06, 10.8, BRASS, center=(sx * 4.78, 1.12, 6.6), seg=0.9))
    bake(box(9.8, 0.1, 10.8, (66, 68, 64), center=(0, 3.25, 6.6), seg=0.9))
    for z in (3.4, 7.0):
        bake(box(1.5, 0.08, 0.3, DARK, center=(0, 3.17, z)))
        bake(box(1.36, 0.03, 0.2, (236, 226, 190), center=(0, 3.12, z), emissive=True))
    # Bench, a plant nobody waters, and a cart of files left mid-evacuation.
    for y, z, h in ((0.44, 1.78, 0.06), (0.78, 1.54, 0.34)):
        bake(box(2.0, h, 0.46 if h < 0.1 else 0.05, (112, 80, 48), center=(2.75, y, z)))
    for x in (1.9, 3.6):
        bake(box(0.06, 0.44, 0.4, DARK, center=(x, 0.22, 1.76)))
    bake(box(0.42, 0.42, 0.42, (122, 74, 50), center=(-1.62, 0.21, 1.85)))
    r.bake(box(0.36, 0.02, 0.36, (52, 38, 28), center=(-1.62, 0.43, 1.85)))
    r.bake(box(0.05, 0.75, 0.05, (92, 72, 46), center=(-1.62, 0.8, 1.85)))
    for i in range(9):                   # drooping leaves, one already on the floor
        m = Mesh()
        m.add(box(0.34, 0.02, 0.11, ((120, 108, 56), (96, 104, 58), (136, 104, 58))[i % 3],
                  center=(0.19, 0.0, 0.0)), m=m_mul(rot_y(i * 80), rot_z(-28 - 5 * (i % 4))),
              t=(-1.62, 0.72 + i * 0.058, 1.85))
        r.bake(m)
    r.bake(box(0.3, 0.012, 0.1, (136, 104, 58), center=(-1.25, 0.012, 2.25)))
    _cart(bake, -2.9, 2.5)
    _papers(bake, ((-2.1, 2.9), (-1.7, 3.3), (-2.4, 3.6), (0.95, 2.6), (1.5, 3.4), (-0.1, 4.6), (2.2, 2.7)))


def _cart(bake, x, z):
    from engine3d import box
    for y in (0.22, 0.78):
        bake(box(1.0, 0.04, 0.56, STEEL, center=(x, y, z)))
    for dx in (-0.47, 0.47):
        for dz in (-0.25, 0.25):
            bake(box(0.04, 0.9, 0.04, (142, 150, 148), center=(x + dx, 0.5, z + dz)))
            bake(box(0.05, 0.1, 0.1, DARK, center=(x + dx, 0.05, z + dz)))
    for i in range(3):
        bake(box(0.28, 0.24, 0.42, (146, 116, 74), center=(x - 0.32 + i * 0.32, 0.92, z)))
        bake(box(0.30, 0.05, 0.44, (122, 94, 58), center=(x - 0.32 + i * 0.32, 1.05, z)))
        bake(box(0.12, 0.07, 0.01, PAPER, center=(x - 0.32 + i * 0.32, 0.93, z + 0.215)))
    for i in range(5):
        bake(box(0.14, 0.26 + 0.03 * (i % 2), 0.36, ((164, 134, 86), (120, 52, 42), (150, 144, 120))[i % 3],
                 center=(x - 0.36 + i * 0.17, 0.38, z)))


def _atrium_set(r):
    from engine3d import box, quad_xz
    bake = _baker(r)
    bake(quad_xz(-5.6, 0.0, 5.6, 11.0, 0.0, (86, 82, 74), seg=0.8))
    # Oxblood runner with its brass edge, up to the doors.
    bake(quad_xz(-1.5, 0.3, 1.5, 11.0, 0.006, BRASS, seg=1.0))
    r.bake(quad_xz(-1.42, 0.38, 1.42, 11.0, 0.011, (96, 34, 32), seg=1.0))
    for sx in (-1, 1):
        r.bake(quad_xz(sx * 1.2 - 0.03, 0.38, sx * 1.2 + 0.03, 11.0, 0.015, (134, 98, 58), seg=1.0))
    # Door wall.
    for sx in (-1, 1):
        bake(box(4.0, 1.1, 0.24, DADO, center=(sx * 3.6, 0.55, 0), seg=0.8))
        bake(box(4.0, 3.1, 0.24, WALL, center=(sx * 3.6, 2.65, 0), seg=0.8))
        bake(box(4.0, 0.06, 0.05, BRASS, center=(sx * 3.6, 1.12, 0.14)))
        bake(box(0.16, 2.5, 0.34, BRASS, center=(sx * 1.6, 1.25, 0.02)))
        # Leaf: steel round a wired window that is only just head height.
        x = sx * 0.76
        bake(box(1.48, 1.24, 0.08, STEEL, center=(x, 0.62, 0), seg=0.5))
        bake(box(1.48, 0.42, 0.08, STEEL, center=(x, 2.17, 0), seg=0.5))
        for dx in (-0.55, 0.55):
            bake(box(0.38, 0.72, 0.08, STEEL, center=(x + dx, 1.6, 0)))
        for y in (1.24, 1.96):
            bake(box(0.8, 0.04, 0.12, DARK, center=(x, y, 0.0)))
        for dx in (-0.36, 0.36):
            bake(box(0.04, 0.72, 0.12, DARK, center=(x + dx, 1.6, 0.0)))
        for dx in (-0.12, 0.12):
            bake(box(0.016, 0.68, 0.016, (92, 90, 78), center=(x + dx, 1.6, 0.03)))
        bake(box(1.3, 0.24, 0.02, BRASS, center=(x, 0.16, 0.05)))
        bake(box(0.05, 0.34, 0.07, BRASS, center=(sx * 0.12, 1.0, 0.07)))
    bake(box(3.4, 0.16, 0.34, BRASS, center=(0, 2.46, 0.02)))
    bake(box(3.2, 1.7, 0.24, WALL, center=(0, 3.35, 0), seg=0.8))
    # The lit lobby behind the glass, so faces in the window read at once.
    r.bake(box(5.0, 3.0, 0.05, (186, 160, 112), center=(0, 1.5, -2.6), emissive=True))
    for sx in (-1, 1):
        bake(box(0.2, 4.2, 11, WALL, center=(sx * 5.7, 2.1, 5.5), seg=0.9))
        bake(box(0.1, 1.1, 11, DADO, center=(sx * 5.58, 0.55, 5.5), seg=0.9))
        # Card-catalogue walls: every small drawer is somebody.
        for z0 in (1.0, 3.3, 5.6):
            x = sx * 4.3
            bake(box(0.9, 2.3, 2.0, WOOD, center=(x, 1.15, z0 + 0.5), seg=0.8))
            bake(box(1.0, 0.08, 2.1, (122, 88, 56), center=(x, 2.33, z0 + 0.5)))
            face = x - sx * 0.455
            for i in range(7):
                for j in range(5):
                    y, z = 0.22 + i * 0.3, z0 - 0.3 + j * 0.4
                    out = 0.16 if (i * 5 + j * 3 + int(z0)) % 13 == 0 else 0.0   # left open in a hurry
                    r.bake(box(0.03 + out, 0.25, 0.35, (124, 90, 58), center=(face - sx * out / 2, y, z)))
                    r.bake(box(0.02, 0.035, 0.1, (196, 164, 92), center=(face - sx * (0.02 + out), y - 0.03, z)))
                    r.bake(box(0.008, 0.06, 0.14, PAPER, center=(face - sx * (0.017 + out), y + 0.06, z)))
        bake(box(0.62, 3.9, 0.62, (120, 116, 104), center=(sx * 2.55, 1.95, 1.3), seg=0.8))
        bake(box(0.74, 0.3, 0.74, BRASS, center=(sx * 2.55, 0.15, 1.3)))
    for z in (2.2, 5.6):
        for x in (-3.4, 0.0, 3.4):
            bake(box(0.03, 0.8, 0.03, DARK, center=(x, 3.75, z)))
            bake(box(0.5, 0.12, 0.5, (52, 84, 66), center=(x, 3.32, z)))
            bake(box(0.34, 0.03, 0.34, (250, 224, 164), center=(x, 3.25, z), emissive=True))
    bake(box(11.6, 0.1, 11, (58, 58, 54), center=(0, 4.2, 5.5), seg=1.0))
    _cart(bake, -2.45, 3.45)
    _papers(bake, ((-1.9, 4.3), (-0.7, 2.9), (0.5, 3.6), (1.9, 2.6), (-0.2, 1.5), (2.4, 4.0), (0.9, 5.0)))


def _renderer(key):
    if key not in _cache["sets"]:
        from engine3d import Light, Renderer
        r = Renderer(*SIZE, fog=(17, 16, 15), fog_start=9, fog_end=26)
        r.light = Light(direction=(-0.35, 0.85, 0.5), ambient=0.22, diffuse=0.26,
                        sky=0.05, tint=(1.0, 0.97, 0.91))
        r.light_albedo = True
        (_lift_set if key == "lift" else _atrium_set)(r)
        _cache["sets"][key] = (r, pygame.Surface(SIZE))
    return _cache["sets"][key]


# -------------------------------------------------------------------- draw
def _prop(name, build):
    if name not in _cache["props"]:
        _cache["props"][name] = build()
    return _cache["props"][name]


def _put(r, mesh, pos, yaw=0.0, pitch=0.0, roll=0.0):
    from game import topdown3d as td
    td.put(r, mesh, pos, yaw=yaw, pitch=pitch, roll=roll, cache=_PACKED, static=False)


def _armed(r, who, state, t, talk=False, mode="ready"):
    from engine3d import mouth_flap, os12_mesh
    from engine3d.hold import hold_cached
    from cutscenes.m3vent3d import _k9
    pose, pos, yaw = state
    h, weapon = _rig(who), "k9" if who == "biribel" else "os12"
    pose = hold_cached(h, pose, weapon, mode)
    h.set_expression("stern" if who == "volkov" else "neutral", mouth_flap(int(t), 3) if talk else 0.0)
    joints = r.add_humanoid(h, pose, pos, yaw, rifle_on=False)
    gun = _k9() if who == "biribel" else _prop("os12", os12_mesh)
    _put(r, gun, joints["rhand"], yaw + pose.get("rifle_y", 0), pose.get("rifle_p", 40))


def _leaves(r, gap):
    from engine3d import Mesh, box

    def build():
        m = Mesh()
        m.add(box(0.82, 2.24, 0.06, (126, 134, 132), center=(0, 1.12, 0), seg=0.5))
        for x in (-0.3, 0.0, 0.3):
            m.add(box(0.02, 2.0, 0.075, (92, 100, 100), center=(x, 1.12, 0)))
        return m
    for sx in (-1, 1):
        _put(r, _prop("leaf", build), (sx * (0.41 + 0.80 * gap), 0.0, DOOR_Z - 0.05))


def _lift(r, t, doors):
    from engine3d import box
    from cutscenes import m5decal, m6fx3d as fx  # lazy: portrait art, sprites
    lights = [
        {"pos": (0.0, 2.2, 0.15), "color": (244, 220, 170), "intensity": 1.15, "range": 3.4},
        {"pos": (0.0, 1.5, 2.2), "color": (150, 176, 196), "intensity": 0.32, "range": 3.2},
    ]
    if doors is None:                    # each floor's light drops past the door gap
        u = (t % 1150) / 1150.0
        lights.append({"kind": "spot", "pos": (0.0, 3.6 - 4.4 * u, 2.5), "dir": (0.0, -0.35 + 0.7 * u, -1.0),
                       "cone": 0.55, "color": (255, 214, 142),
                       "intensity": 1.7 * math.sin(math.pi * u), "range": 5.0})
    else:
        lights += [
            {"pos": (0.0, 2.9, 3.4), "color": (250, 226, 176), "intensity": 1.15, "range": 6.0},
            {"pos": (2.6, 2.6, 6.4), "color": (166, 190, 204), "intensity": 0.7, "range": 6.0},
        ]
    r.set_lights(lights)
    r.add_static()
    m5decal.add(r, "portrait_frame", 0, (0.0, 1.78, -1.13), (0.5, 0.5), facing="+z")
    if doors is not None:
        _leaves(r, _k(doors, OPEN, OPEN_MS))
        for i in range(5):               # floor lamps over the doors; the last is ours
            _put(r, _prop("lamp%d" % (i == 4), lambda lit=i == 4: box(
                0.1, 0.07, 0.02, (255, 190, 86) if lit else (84, 66, 44), emissive=lit)),
                 (0.34 - i * 0.17, 2.56, DOOR_Z + 0.30))
        r.add_sprite((-0.34, 2.56, DOOR_Z + 0.33),
                     fx.glow((255, 180, 80), 0.16, t=t, intensity=0.5, max_px=14), layer=6)


def _peekers(r, t):
    from engine3d import POSES, blend
    for who, (x, z) in PEEKERS.items():
        h = _rig(who)
        h.set_expression("stern", 0.0)
        up = peek(who, t)
        if up > 0.0:
            scan = 14 * math.sin(t * 0.0016 + (0 if who == "biribel" else 2))
            pose = blend(dict(POSES["crouch"]), dict(POSES["stand"], head_y=scan, head_p=-2), 0.86 * up)
            r.add_humanoid(h, pose, (x, 0.0, z), 0.0, rifle_on=False)


def _folder():
    from engine3d import Mesh, box, rot_z
    m = Mesh()
    for sx in (-1, 1):
        m.add(box(0.2, 0.012, 0.3, (176, 146, 92)), m=rot_z(sx * 14), t=(sx * 0.1, 0.0, 0.0))
        m.add(box(0.18, 0.01, 0.27, PAPER), m=rot_z(sx * 14), t=(sx * 0.098, 0.012, 0.0))
    return m


def _atrium(r, t):
    r.set_lights([
        {"pos": (0.0, 3.1, 2.2), "color": (252, 218, 154), "intensity": 1.25, "range": 6.0},
        {"pos": (-3.4, 3.1, 5.6), "color": (252, 218, 154), "intensity": 1.0, "range": 5.5},
        {"pos": (3.4, 3.1, 2.2), "color": (252, 218, 154), "intensity": 0.9, "range": 5.0},
        {"pos": (0.0, 1.9, -1.3), "color": (255, 206, 132), "intensity": 1.2, "range": 3.0},
        {"pos": (0.6, 1.9, 6.6), "color": (150, 180, 204), "intensity": 0.55, "range": 5.0},
    ])
    r.add_static()
    _peekers(r, t)
    h = _rig("ipa")
    h.set_expression("neutral", 0.0)
    pose, pos, yaw, file_at = reader_actor(t)
    r.add_humanoid(h, pose, pos, yaw, rifle_on=False)
    _put(r, _prop("folder", _folder), file_at, yaw, pitch=-38)
    gun = rifle_asset()[0]
    if gun is not None:                  # his rifle is where he cannot reach it
        _put(r, gun, (-2.05, 0.42, 3.86), yaw=196, pitch=-76)
    # His partner has just checked those doors, and walks away from them.
    pose, pos, yaw = _walk("ipa", ((1.7, 1.1), (2.0, 2.4), (2.25, 5.0)), t, 0, 4300)
    from engine3d.hold import hold_cached
    r.add_humanoid(h, hold_cached(h, pose, "akrifle", "carry"), pos, yaw, rifle_on=True)


def _camera(scene, t):
    if scene == SCENES[0]:
        p = _k(t, 0, 2600)
        return _mix((0.0, 1.50, 3.25), (0.0, 1.52, 2.9), p), (0.0, 1.47, -0.2), 46, 0.10
    if scene == SCENES[1] and t < DOORS_AT:
        return (-0.30, 1.60, 2.10), (0.04, 1.55, -0.2), 50, 0.08
    if scene == SCENES[1]:
        p = _k(t - DOORS_AT, GO, GO_MS + 300)
        return (_mix((1.35, 1.55, 6.5), (1.75, 1.65, 7.9), p), _mix((-0.05, 1.45, 1.2), (-0.55, 1.22, 2.4), p),
                58, 0.04)
    p = _k(t, 0, 5000)
    return _mix((0.55, 1.75, 8.9), (0.4, 1.68, 8.3), p), (-0.05, 1.5, 0.0), 58, 0.03


def _plate(surface, t):
    alpha = int(255 * _k(t, 450, 600))
    if alpha <= 0:
        return
    for font, key, col, at in ((font_location, "m3.archives_wing", (222, 216, 200), (54, TOP + 22)),
                               (font_location_sub, "m3.the_stabilization_center", (176, 156, 116), (58, TOP + 64))):
        for dx, ink in ((2, (0, 0, 0)), (0, col)):
            s = font.render(_T(key), True, ink)
            s.set_alpha(alpha)
            surface.blit(s, (at[0] + dx, at[1] + dx))


def _draw(scene, surface, t):
    from cutscenes import m6fx3d as fx  # lazy: presentation/camera kit
    reveal = scene == SCENES[2]
    r, buf = _renderer("atrium" if reveal else "lift")
    eye, target, fov, hand = _camera(scene, t)
    fx.set_cam(r, t, eye, target, fov, hh=hand)
    buf.fill((17, 16, 15))
    r.begin()
    _look.scene(r, "film")
    if reveal:
        _atrium(r, t)
    elif scene == SCENES[1] and t >= DOORS_AT:
        u = t - DOORS_AT
        _lift(r, u, u)
        for who in ("volkov", "biribel"):
            state = ride_actor(who, u) if u < GO + (FOLLOW if who == "volkov" else 0) else exit_actor(who, u)
            _armed(r, who, state, u, talk=who == "volkov" and u < 1700)
    else:
        _lift(r, t, None)
        talk = scene == SCENES[1]
        for who in ("volkov", "biribel"):
            _armed(r, who, ride_actor(who, t, talk), t, talk=talk and who == "volkov" and t < 4500)
    r.flush(buf)
    surface.fill((6, 6, 5))
    fx.grade_cine(buf)
    fx.present_crisp(buf, surface.subsurface((0, TOP, WIDTH, BOTTOM - TOP)))
    if reveal:
        _plate(surface, t)


def draw(scene, surface, t):
    """Return False to let the live-map take in missions.m3.draw paint instead."""
    if scene not in SCENES or os.environ.get("ACARISTAN_CUTSCENE3D", "1").strip() == "0":
        return False
    if _cache["failed"]:
        return False
    try:
        _draw(scene, surface, max(0.0, float(t)))
        return True
    except Exception as exc:
        film_failed(_cache, exc, scene)
        return False
