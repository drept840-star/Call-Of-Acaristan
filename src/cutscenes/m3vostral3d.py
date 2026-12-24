"""M3 Archives vault: Biribel signs out the Vostral, without signing.

One baked set, three takes: his face through the case as the glass drops, the
file coming up through his own eyes, and the empty stand noticing after he has turned
his back. Seekable from the shot-local ``t``; reads no mission state. The 2D
takes in ``missions.m3.draw`` stay as the fallback. The cast, props and
materials are the ones of ``m3archives3d``, the film before this one.
"""
import math
import os

import pygame

from core.config import WIDTH, font_terminal_small
from cutscenes.cast3d import film_failed
from cutscenes.m3archives3d import BRASS, DARK, PAPER, SIZE, STEEL, TOP, BOTTOM
from cutscenes.m3archives3d import _armed, _baker, _k, _mix, _papers, _prop, _put, _rig, _walk
from engine.text import T as _T
from engine3d import look as _look

SCENES = ("m3_vostral_case_open", "m3_vostral_take", "m3_vostral_confirm")
STAND = (0.0, 0.0, 0.66)                      # Biribel at the case, facing -z
REST, REST_PITCH = (0.0, 0.985, 0.06), 62.0   # the file on its rack
HELD, HELD_PITCH = (0.0, 1.24, 0.13), 38.0
GLASS, GLASS_MS = 250, 900                    # shot 1: the panes sink
LIFT, LIFT_MS = 300, 900                      # shot 2
GO, GO_MS = 60, 2700                          # shot 3
ALARM = 1250                                  # the stand misses the weight
ROUTE = ((0.0, 0.66), (-0.34, 1.7), (-0.40, 3.35))
VOLKOV = (0.62, 0.0, 3.55)
FILE_AT, FILE_YAW = (0.045, 0.14, 0.0), 82.0   # shot 3, from his left hand
GUN_PITCH = 55.0
BOX = (0.24, 0.32, 0.034)                     # file: width, height, thickness
CASE = 0.33                                   # half width of the glass case
_cache = {"set": None, "failed": False, "err": None}


# ------------------------------------------------------------------ acting
def file_at(t):
    """Shot 2: (position, pitch) of the file between the rack and his hands."""
    p = _k(t, LIFT, LIFT_MS)
    x, y, z = _mix(REST, HELD, p)
    return (x, y + 0.07 * math.sin(math.pi * p), z), REST_PITCH + (HELD_PITCH - REST_PITCH) * p


def take_actor(t):
    """Both hands on the file from the first frame; it leads, they follow."""
    from engine3d import POSES
    from cutscenes import m6world3d as motion  # lazy: breath, arm IK
    p = _k(t, LIFT, LIFT_MS)
    pose = motion.life_pose(dict(POSES["stand"]), t, amp=0.8, seed=4)
    pose.update(spine=15 - 11 * p, head_p=30 - 6 * p)
    at, pitch = file_at(t)
    for side, sx in (("l", 1), ("r", -1)):    # facing -z, his left is +x
        pose = motion.reach(_rig("biribel"), pose, side,
                            (at[0] + sx * (BOX[0] / 2 + 0.015), at[1] - 0.05, at[2]), STAND, 180.0)
    return pose, STAND, 180.0


def leave_actor(t):
    return _walk("biribel", ROUTE, t, GO, GO_MS)


def arms_only(hum, pose, pos, yaw):
    """The posed actor minus everything but the arms, for a lens in his head."""
    places, joints, root = hum.pose_world(pose, pos, yaw, rifle_on=False)
    kept = [(slot, key, M, tuple(org[i] + root[i] for i in range(3)), ground, fb)
            for slot, key, M, org, ground, fb in places if key in ("uarm", "uarm_acc", "farm")]
    return {"_places": kept, "_joints": joints}


# -------------------------------------------------------------------- props
def _print(mesh, surf, w, h, z):
    """Pixels of ``surf`` as quads facing -z on the plane ``z`` of ``mesh``."""
    from cutscenes.m5decal import _rects
    sw, sh = surf.get_size()
    for x0, y0, x1, y1, col in _rects(surf):
        a0, a1 = (x0 / sw - 0.5) * w, (x1 / sw - 0.5) * w
        b0, b1 = (0.5 - y1 / sh) * h, (0.5 - y0 / sh) * h
        mesh.face([(a0, b0, z), (a0, b1, z), (a1, b1, z), (a1, b0, z)], col)


def _ink(surf, text, col, width, y):
    img = font_terminal_small.render(text, False, col)
    if width < img.get_width() or width > img.get_width() * 1.5:
        img = pygame.transform.scale(img, (width, max(1, img.get_height() * width // img.get_width())))
    surf.blit(img, ((surf.get_width() - img.get_width()) // 2, y))


def _dossier():
    from engine3d import Mesh, box
    w, h, d = BOX
    m = Mesh()
    m.add(box(w - 0.012, h - 0.012, d - 0.012, PAPER, center=(0.006, -0.002, 0.0)))
    for z in (-d / 2, d / 2):
        m.add(box(w, h, 0.006, (172, 146, 100), center=(0, 0, z)))
    m.add(box(0.012, h, d, (128, 104, 70), center=(-w / 2, 0, 0)))
    m.add(box(0.05, 0.03, d + 0.02, (60, 62, 66), center=(-0.06, h / 2, 0)))
    art = pygame.Surface((126, 168), pygame.SRCALPHA)
    _ink(art, _T("m3.vostral"), (168, 40, 32), 98, 26)
    pygame.draw.rect(art, (168, 40, 32), (14, 57, 98, 4))
    _ink(art, _T("m3.service_record"), (92, 76, 52), 116, 68)
    pygame.draw.rect(art, (112, 88, 58), (16, 104, 78, 2))
    pygame.draw.rect(art, (112, 88, 58), (16, 118, 56, 2))
    pygame.draw.rect(art, (92, 74, 50), (106, 94, 7, 7))
    pygame.draw.rect(art, (92, 74, 50), (106, 138, 7, 7))
    pygame.draw.rect(art, (214, 204, 180), (109, 101, 2, 37))
    _print(m, art, w, h, -d / 2 - 0.006)
    return m


def _signout():
    """The clipboard nobody will be filling in."""
    from engine3d import Mesh, box
    m = Mesh()
    m.add(box(0.24, 0.32, 0.012, (104, 74, 46)))
    m.add(box(0.21, 0.27, 0.004, (222, 216, 196), center=(0, -0.01, -0.008)))
    m.add(box(0.09, 0.03, 0.02, (168, 172, 170), center=(0, 0.145, -0.01)))
    art = pygame.Surface((126, 162), pygame.SRCALPHA)
    _ink(art, _T("m3.sign_files_out"), (52, 48, 44), 116, 10)
    for i in range(6):
        pygame.draw.rect(art, (150, 144, 128), (10, 46 + i * 18, 106, 2))
    _print(m, art, 0.21, 0.27, -0.0135)
    m.add(box(0.012, 0.13, 0.012, (40, 62, 122), center=(0.145, -0.03, -0.012)))
    m.add(box(0.004, 0.12, 0.004, (190, 184, 166), center=(0.145, 0.09, -0.012)))
    return m


def _glass():
    """Four panes in a pale frame, two hard streaks on the side we look through."""
    from engine3d import Mesh, box, rot_z
    m, edge = Mesh(), (150, 176, 180)
    for y in (0.0, 0.5):
        for s in (-1, 1):
            m.add(box(CASE * 2, 0.012, 0.012, edge, center=(0, y, s * CASE)))
            m.add(box(0.012, 0.012, CASE * 2, edge, center=(s * CASE, y, 0)))
    for x, w in ((-0.17, 0.022), (-0.12, 0.008)):
        m.add(box(w, 0.30, 0.002, (126, 152, 158)), m=rot_z(-24), t=(x, 0.27, -CASE))
    return m


# ---------------------------------------------------------------------- set
def _set(r):
    from engine3d import box, quad_xz
    bake = _baker(r)
    wall, steel = (86, 94, 96), (78, 88, 92)
    bake(quad_xz(-3.0, -2.6, 3.0, 4.6, 0.0, (74, 76, 74), seg=0.8))
    bake(quad_xz(-1.5, 4.6, 1.2, 8.0, 0.0, (92, 86, 74), seg=0.8))
    bake(box(6.2, 0.1, 7.4, (54, 58, 58), center=(0, 3.05, 1.0), seg=1.0))
    for i in range(-2, 3):
        bake(box(0.02, 0.005, 7.2, (48, 50, 48), center=(i * 1.2, 0.003, 1.0), seg=1.2))
    # Vault door: thick frame, the leaf swung back against the wall.
    for x, w in ((-2.15, 1.7), (1.95, 2.1)):
        bake(box(w, 3.1, 0.4, wall, center=(x, 1.5, 4.7), seg=0.8))
    bake(box(2.4, 0.8, 0.4, wall, center=(-0.2, 2.7, 4.7), seg=0.8))
    for x in (-1.24, 0.84):
        bake(box(0.14, 2.3, 0.5, STEEL, center=(x, 1.15, 4.65)))
    bake(box(2.22, 0.14, 0.5, STEEL, center=(-0.2, 2.34, 4.65)))
    bake(box(1.5, 2.2, 0.2, (100, 110, 112), center=(1.72, 1.15, 4.36), seg=0.6))
    for a in range(0, 180, 45):               # locking wheel
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        for k in (-1, 1):
            bake(box(0.09, 0.09, 0.07, BRASS, center=(1.72 + k * c * 0.24, 1.25 + k * s * 0.24, 4.2)))
    bake(box(0.5, 0.05, 0.05, BRASS, center=(1.72, 1.25, 4.2)))
    bake(box(0.05, 0.5, 0.05, BRASS, center=(1.72, 1.25, 4.2)))
    for y in (0.5, 1.25, 2.0):
        bake(box(0.22, 0.1, 0.1, (150, 156, 152), center=(0.95, y, 4.34)))
    # The archives beyond: one warm lamp and somebody's abandoned boxes.
    bake(box(2.9, 3.0, 0.1, (112, 104, 88), center=(-0.15, 1.5, 8.0), seg=0.8))
    for x in (-1.55, 1.25):
        bake(box(0.1, 3.0, 3.2, (104, 98, 84), center=(x, 1.5, 6.4), seg=0.8))
    r.bake(box(0.9, 0.04, 0.3, (250, 224, 164), center=(-0.2, 2.9, 6.2), emissive=True))
    for x, y in ((-1.1, 0.16), (-0.75, 0.16), (-0.95, 0.46)):
        bake(box(0.32, 0.28, 0.42, (146, 116, 74), center=(x, y, 7.4)))
    # Deposit drawers on three walls: every one shut, numbered and forgotten.
    for sx in (-1, 1):
        bake(box(0.5, 2.5, 6.2, steel, center=(sx * 2.8, 1.25, 0.6), seg=0.8))
        for i in range(6):
            for j in range(9):
                z = -2.1 + j * 0.66
                r.bake(box(0.03, 0.34, 0.58, (96 + 5 * ((i + j) % 3), 106 + 4 * (i % 2), 110),
                           center=(sx * 2.54, 0.28 + i * 0.4, z)))
                r.bake(box(0.03, 0.05, 0.16, BRASS, center=(sx * 2.52, 0.24 + i * 0.4, z)))
                r.bake(box(0.01, 0.06, 0.12, PAPER, center=(sx * 2.52, 0.36 + i * 0.4, z)))
    bake(box(5.2, 2.5, 0.4, steel, center=(0, 1.25, -2.6), seg=0.8))
    for i in range(6):
        for j in range(8):
            x = -2.17 + j * 0.62
            r.bake(box(0.55, 0.34, 0.03, (96 + 5 * ((i + j) % 3), 106 + 4 * (i % 2), 110),
                       center=(x, 0.28 + i * 0.4, -2.39)))
            r.bake(box(0.16, 0.05, 0.03, BRASS, center=(x, 0.24 + i * 0.4, -2.37)))
            r.bake(box(0.12, 0.06, 0.01, PAPER, center=(x, 0.36 + i * 0.4, -2.37)))
    bake(box(6.0, 0.6, 0.4, wall, center=(0, 2.8, -2.6), seg=0.8))
    # The stand: a machine-room plinth, one file, six years of dust round it.
    bake(box(0.78, 0.86, 0.78, (92, 98, 100), center=(0, 0.43, 0), seg=0.4))
    bake(box(0.9, 0.1, 0.9, DARK, center=(0, 0.05, 0)))
    r.bake(box(0.74, 0.02, 0.74, (118, 116, 108), center=(0, 0.87, 0)))
    r.bake(box(0.27, 0.006, 0.22, (62, 64, 66), center=(0, 0.883, 0.05)))
    for x in (-0.08, 0.08):
        r.bake(box(0.02, 0.07, 0.2, (150, 156, 152), center=(x, 0.915, 0.03)))
    r.bake(box(0.2, 0.09, 0.02, DARK, center=(0.22, 0.79, -0.395)))
    # A lamp that has been on since the file went in.
    bake(box(0.05, 0.5, 0.05, DARK, center=(0, 2.78, 0)))
    bake(box(0.46, 0.14, 0.46, (52, 66, 66), center=(0, 2.5, 0)))
    r.bake(box(0.34, 0.03, 0.34, (240, 236, 206), center=(0, 2.42, 0), emissive=True))
    _papers(bake, ((-1.4, 2.6), (1.5, 1.9), (-0.9, 3.7)))


def _renderer():
    if _cache["set"] is None:
        from engine3d import Light, Renderer
        r = Renderer(*SIZE, fog=(13, 16, 18), fog_start=8, fog_end=20)
        r.light = Light(direction=(-0.3, 0.9, -0.35), ambient=0.20, diffuse=0.24,
                        sky=0.05, tint=(0.92, 0.98, 1.0))
        r.light_albedo = True
        _set(r)
        _cache["set"] = (r, pygame.Surface(SIZE))
    return _cache["set"]


# -------------------------------------------------------------------- draw
def _camera(scene, t):
    if scene == SCENES[0]:
        p = _k(t, 0, 1900)
        return _mix((0.62, 1.30, -1.78), (0.46, 1.34, -1.52), p), (0.06, 1.35, 0.3), 54, 0.03
    if scene == SCENES[1]:
        p = _k(t, 0, LIFT + LIFT_MS)
        return (0.0, 1.70, 0.48), _mix((0.02, 0.98, 0.0), (0.01, 1.25, 0.08), p), 56, 0.05   # his own eyes
    p = _k(t, ALARM - 200, 2600)
    return _mix((0.62, 1.12, -2.12), (0.52, 1.06, -1.86), p), (0.0, 0.98, 0.6), 50, 0.03


def _stand(r, t, sink, alarm):
    """Glass, the clipboard and the status lamp of the case."""
    from engine3d import box
    from cutscenes import m6fx3d as fx  # lazy: glow sprite
    if sink < 1.0:
        _put(r, _prop("vostral_glass", _glass), (0.0, 0.885 - 0.52 * sink, 0.0))
    _put(r, _prop("vostral_signout", _signout), (-0.17, 0.60, -0.40))
    col = (232, 56, 40) if alarm else (76, 214, 120)
    _put(r, _prop("vostral_led%d" % alarm, lambda: box(0.05, 0.05, 0.02, col, emissive=True)), (0.27, 0.79, -0.41))
    blink = 1.0 if not alarm or (t - ALARM) % 520 < 300 else 0.25
    r.add_sprite((0.27, 0.79, -0.43), fx.glow(col, 0.20 if alarm else 0.09, t=t, intensity=0.6 * blink,
                                              max_px=30), layer=6)
    return col, blink


def _carry_out(r, t, file_mesh):
    """File flat against his side under a hanging left arm, K-9 low in the right."""
    from engine3d import m_apply, m_mul, rot_x, rot_y
    from engine3d.hold import GRIPS
    from cutscenes.m3vent3d import _k9
    pose, pos, yaw = leave_actor(t)
    pose = dict(pose, lsh_p=2, lsh_r=5, lel=14, rsh_p=4, rsh_r=8, rel=30)
    h = _rig("biribel")
    h.set_expression("neutral", 0.0)
    joints = r.add_humanoid(h, pose, pos, yaw, rifle_on=False)

    def off(hand, rot, local):
        return tuple(a + b for a, b in zip(joints[hand], m_apply(rot, local)))
    _put(r, file_mesh, off("lhand", rot_y(yaw), FILE_AT), yaw + FILE_YAW)
    grip = tuple(-v for v in GRIPS["k9"]["grip"])
    _put(r, _k9(), off("rhand", m_mul(rot_y(yaw), rot_x(GUN_PITCH)), grip), yaw, GUN_PITCH)


def _draw(scene, surface, t):
    from cutscenes import m6fx3d as fx  # lazy: presentation/camera kit
    from cutscenes.m3vent3d import _k9
    from engine3d import POSES
    from cutscenes import m6world3d as motion  # lazy: breath
    r, buf = _renderer()
    alarm = scene == SCENES[2] and t >= ALARM
    eye, target, fov, hand = _camera(scene, t)
    fx.set_cam(r, t, eye, target, fov, hh=hand)
    lights = [
        {"kind": "spot", "pos": (0.0, 2.42, 0.0), "dir": (0.0, -1.0, 0.10), "cone": 0.85,
         "color": (250, 238, 200), "intensity": 1.7, "range": 3.6},
        {"pos": (0.0, 1.9, 0.1), "color": (244, 232, 200), "intensity": 0.55, "range": 2.6},
        {"pos": (-0.2, 2.6, 5.9), "color": (255, 214, 146), "intensity": 1.25, "range": 5.2},
        {"pos": (-1.7, 2.3, 2.2), "color": (138, 172, 198), "intensity": 0.6, "range": 4.2},
    ]
    buf.fill((13, 16, 18))
    r.begin()
    _look.scene(r, "film")
    sink = _k(t, GLASS, GLASS_MS) if scene == SCENES[0] else 1.0
    if alarm:
        on = 1.0 if (t - ALARM) % 520 < 300 else 0.25
        lights.append({"pos": (0.27, 0.95, -0.75), "color": (255, 60, 40), "intensity": 1.1 * on, "range": 1.9})
    r.set_lights(lights)
    r.add_static()
    _stand(r, t, sink, alarm)
    file_mesh = _prop("vostral_file", _dossier)
    pose, yaw = motion.life_pose(dict(POSES["stand"]), t, seed=1), 0.0
    if scene == SCENES[2]:                    # one look back: is that thing red?
        pose["head_y"] = pose.get("head_y", 0) - 64 * _k(t, ALARM + 250, 350)
        yaw = -150.0 * _k(t, ALARM + 350, 700)
        pose["head_y"] *= 1.0 - _k(t, ALARM + 350, 700)
    _armed(r, "volkov", (pose, VOLKOV, yaw), t)
    if scene == SCENES[0]:
        _put(r, file_mesh, REST, 180.0, REST_PITCH)
        pose = motion.life_pose(dict(POSES["stand"], spine=5), t, amp=0.8, seed=4)
        pose["head_p"] = 6 + 14 * _k(t, 1050, 450)       # the glass is gone: now he looks at it
        h = _rig("biribel")
        h.set_expression("neutral", 0.0)
        r.add_humanoid(h, pose, STAND, 180.0, rifle_on=False)
        _put(r, _k9(), (0.50, 0.46, 0.28), 90.0, -78.0)
    elif scene == SCENES[1]:
        h, (pose, pos, yaw) = _rig("biribel"), take_actor(t)
        r.add_humanoid(h, arms_only(h, pose, pos, yaw), pos, yaw, rifle_on=False)
        at, pitch = file_at(t)
        _put(r, file_mesh, at, 180.0, pitch)
        _put(r, _k9(), (0.50, 0.46, 0.28), 90.0, -78.0)
    else:
        _carry_out(r, t, file_mesh)
    r.add_sprite((0.0, 2.38, 0.0), fx.glow((250, 236, 196), 0.34, t=t, intensity=0.4, max_px=30), layer=6)
    r.flush(buf)
    surface.fill((5, 6, 7))
    fx.grade_cine(buf)
    fx.present_crisp(buf, surface.subsurface((0, TOP, WIDTH, BOTTOM - TOP)))


def draw(scene, surface, t):
    """Return False to let the 2D take in missions.m3.draw paint instead."""
    if scene not in SCENES or os.environ.get("ACARISTAN_CUTSCENE3D", "1").strip() == "0" or _cache["failed"]:
        return False
    try:
        _draw(scene, surface, max(0.0, float(t)))
        return True
    except Exception as exc:
        film_failed(_cache, exc, scene)
        return False
