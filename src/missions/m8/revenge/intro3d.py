"""Mission 8 Revenge intro: Route 12, day 12, before the light.

Somebody has been waiting on the bridge since before dawn, with coffee.  The
film is told down the Mission 2 sniper's scope and from the road it watches,
and the last shot settles into the fight's first camera.

Scene renderers take ``(surface, t_ms)`` and are registered from
``missions/m8/meta.py``; order, captions and sound live in
``m8.meet.timeline.json``.  Everything is staged on ``route12``.
"""
import math
import random

import pygame

from core.config import HEIGHT, SCENE_BOT, SCENE_TOP, WIDTH, draw_vignette, font_terminal
from cutscenes import m5fx3d, m6fx3d as _fx
from cutscenes import m6world3d as _w
from cutscenes import m8films as F
from engine3d import Mesh, POSES, blend, box, quad_xz, rot_x, rot_y
from engine3d.core import m_mul
from engine3d.hold import hold_weapon, solve_arm_safe
from missions.m7 import raid3d as R
from missions.m8.revenge import chase_set as CS
from missions.m8.revenge import route12 as S
from missions.m8.revenge import route12_props as P

BAND = (WIDTH, SCENE_BOT - SCENE_TOP)            # the letterboxed picture
K_DAWN = 0.12                                   # the fight's first light
CY = S.CATWALK_Y
LANE_X = 6.5                                    # Bodi keeps to the right, as if anybody checked
EYEPIECE = (3.55, 7.12, 56.22)
CRATE = (2.60, 57.46)                           # what the coffee stands on
WATCH_AT = (4.42, CY, 57.0)                     # Vasile at the rail, framed by the gap between two signs
BIRI_AT = S.START_AT
PLAY_EYE, PLAY_TGT, PLAY_FOV = (-3.9, 2.1, -0.2), (-1.4, 1.7, 20.0), 62.0
NAMES = ("GABI", "SEBY", "DARIUS")
_SEAT = dict(POSES["stand"], lhip_p=88, lkn=86, rhip_p=88, rkn=86, lsh_p=46, lel=40, rsh_p=46, rel=40)
# up on the mudguard, legs over the outside: one hand by the shells, one on his knee
_RIDER = dict(_SEAT, spine=10, head_p=16, lsh_p=14, lel=58, rsh_p=16, rel=30, rsh_r=14)

_cache = {}


def _u(t, a, b):
    """Eased 0..1 between two moments of a shot (ms)."""
    return F.k(t, a, b - a)


def _pt(pos, rgb, power, reach):
    return dict(pos=pos, color=rgb, intensity=power, range=reach)


_STILL = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)


def _put(r, key, build, pos, m=None, bias=0.0):
    """Queue a cached prop.  On the GPU it is packed and sent once, then only placed;
    ``bias`` lifts it over what it stands on in the depth-sorted software renderer."""
    mesh = _cache.get(key)
    if mesh is None:
        mesh = _cache[key] = build()
    if not hasattr(r, "add_rigid"):
        _w.add(r, Mesh().add(mesh, m or _STILL, pos), bias)
        return
    rows = _cache.get(("rows", key))
    if rows is None:
        rows = _cache["rows", key] = r.pack(mesh.verts, [(f[0], f[1], f[2], f[3], None, f[4]) for f in mesh.faces])
    m = m or _STILL
    r.add_rigid(rows, (m[0::3], m[1::3], m[2::3]), pos)


# -- lens ---------------------------------------------------------------------
def _film(surface, r, focus=0.0, blur=0.0):
    """Grade the frame into the letterboxed band."""
    band = surface.subsurface((0, SCENE_TOP) + BAND)
    r.dof_strength, r.dof_focus = blur, -focus
    S.present(r, band)
    r.dof_strength = r.dof_focus = 0.0
    draw_vignette(surface)


SCOPE_R, SCOPE_C = 262, (WIDTH // 2, HEIGHT // 2)


def _eyecup():
    """The black round the eyepiece, soft at the edge of the pupil."""
    m = _cache.get("eyecup")
    if m is None:
        m = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        m.fill((0, 0, 0, 255))
        for i in range(34):
            u = i / 33.0
            pygame.draw.circle(m, (0, 0, 0, int(255 * (1.0 - u) ** 1.7)), SCOPE_C, SCOPE_R - i)
        _cache["eyecup"] = m
    return m


def _scope(surface, r, t, eye=(0.0, 0.0), glass=1.0):
    """The Mission 2 scope: same posts, same dots, same red point.  ``eye`` is
    how far the eye sits off the axis, which is where the black comes in."""
    S.present(r, surface)
    cx, cy = SCOPE_C
    ex, ey = int(eye[0]), int(eye[1])
    if glass > 0.0:
        ink = (10, 12, 12)
        rad = SCOPE_R
        for a, b in (((cx - rad, cy), (cx - 48, cy)), ((cx + 48, cy), (cx + rad, cy)), ((cx, cy - rad), (cx, cy - 48)), ((cx, cy + 48), (cx, cy + rad))):
            pygame.draw.line(surface, ink, a, b, 3)
        pygame.draw.line(surface, ink, (cx - 48, cy), (cx + 48, cy), 1)
        pygame.draw.line(surface, ink, (cx, cy - 48), (cx, cy + 48), 1)
        for i in range(1, 6):
            d = i * 22
            pygame.draw.line(surface, ink, (cx - 5, cy + d), (cx + 5, cy + d), 1)
            pygame.draw.line(surface, ink, (cx - d, cy - 4), (cx - d, cy + 4), 1)
            pygame.draw.line(surface, ink, (cx + d, cy - 4), (cx + d, cy + 4), 1)
        pygame.draw.circle(surface, (120, 18, 14), (cx, cy), 4)
        pygame.draw.circle(surface, (235, 36, 26), (cx, cy), 2)
    cup = _eyecup()
    surface.blit(cup, (0, 0))
    if ex or ey:                                # the eye is off the axis: its shadow slides across the glass
        surface.blit(cup, (ex, ey))
        if ex:
            surface.fill((0, 0, 0), (0 if ex > 0 else WIDTH + ex, 0, abs(ex), HEIGHT))
        if ey:
            surface.fill((0, 0, 0), (0, 0 if ey > 0 else HEIGHT + ey, WIDTH, abs(ey)))


def _breath(t, amp=1.0):
    """A trained rifleman's sway: slow, two-lobed, never quite still."""
    s = t * 0.001
    return (amp * (0.7 * math.sin(s * 0.93) + 0.3 * math.sin(s * 2.31 + 1.1)),
            amp * (0.8 * math.sin(s * 1.47 + 0.6) + 0.2 * math.sin(s * 3.05)))


# -- cast ---------------------------------------------------------------------
GLOVE = (58, 60, 52)


def _sniper_hum():
    """The Mission 2 sniper: same man, same rifle, but close enough now to need a face."""
    h = _cache.get("sniper")
    if h is None:
        from missions.m2.sniper3d import SPECS, _build_actor  # lazy: his spec and his rifle live there
        h = _build_actor("sniper", dict(SPECS["sniper"], hood=None, balaclava=(40, 44, 38), iris=(96, 128, 134), glove=GLOVE, ghillie=(66, 72, 52),
                                        jacket=(58, 64, 48), vest=(50, 54, 42), pants=(50, 54, 44)))
        verts, faces = h._parts["head"]
        cowl = P.scrim_hood()
        more, extra = h._flatten([cowl])
        h._parts["head"] = (list(verts) + list(more), list(faces) + [(tuple(i + len(verts) for i in f[0]),) + tuple(f[1:]) for f in extra])
        h._gl_spec_key = repr(sorted(h.spec.items(), key=str)) + "|sniper_rifle|scrim"
        _cache["sniper"] = h
    return h


def _sniper(r, t, yaw=180.0, look=0.0):
    """Prone behind the rifle, on Biribel, breathing."""
    pose = _cache.get("prone")
    if pose is None:
        base = dict(POSES["prone"], spine=-12, head_p=-64, head_r=-9)
        pose = _cache["prone"] = hold_weapon(_sniper_hum(), base, S.NEST_AT, 180.0, "sniper_rifle", "aim", aim=(BIRI_AT[0], 1.5, BIRI_AT[2]))
    pose = dict(pose, head_p=pose["head_p"] + 0.7 * math.sin(t * 0.0015), head_y=pose.get("head_y", 0.0) + look)
    j = r.add_humanoid(_sniper_hum(), pose, S.NEST_AT, yaw, rifle_on=True)
    glove = lambda: P.grip_hand(0.055, P.T("char_cloth", GLOVE))
    back = [a - b for a, b in zip(j["rhand"], j["muzzle"])]
    n = math.sqrt(sum(c * c for c in back))
    by, bz = back[1] / n, back[2] / n           # along the barrel, toward him
    fore, trig = j["lhand"], j["rhand"]
    _put(r, "glove", glove, (fore[0] - 0.006, fore[1] + 0.036, fore[2] - 0.012), (1.0, 0.0, 0.0, 0.0, by, -bz, 0.0, bz, by))
    _put(r, "glove", glove, (trig[0] - 0.006, trig[1] + 0.030, trig[2] + 0.012), (1.0, 0.0, 0.0, 0.0, by, -bz, 0.0, bz, by))
    return j


def _biribel(r, pose, pos, yaw, t, **kw):
    kw.setdefault("expression", "neutral")
    return _w.actor(r, F.BIRI, F._biri_gun(pose), pos, yaw, t, seed=93, amp=kw.pop("amp", 0.2), rifle_on=True, flags=("shotgun",), **kw)


def _tractor(r, pos, odo, t, *, shells=3, held=None, bodi=None, biri=None, mouth=0.0, beams=True):
    """Bodi's tractor with both of them on it.  ``shells`` stand on the fender."""
    shake = 0.006 * math.sin(t * 0.071) + 0.004 * math.sin(t * 0.113)
    at = (pos[0], pos[1] + shake, pos[2])
    CS.put_wheeled(r, "tractor", at, 0.0, 0.0, odo, 0.0)
    put = lambda p: CS._xf(p, at, 0.0, 0.0, 0.0)
    if bodi is not None:
        _w.actor(r, F.BODI, bodi, put((0.0, 0.88, -0.75)), 0.0, t, seed=61, amp=0.25, mouth=mouth, expression="neutral")
    if biri is not None:
        _w.actor(r, F.BIRI, biri, put((-1.00, 1.33, -0.95)), -62.0, t, seed=93, amp=0.2, expression="sad", mouth=0.0)
    _put(r, "wear", _fender_wear, put(FENDER))
    for i in range(shells):
        _put(r, ("shell", i), lambda i=i: P.shell(NAMES[i]), put((FENDER[0] + 0.052 * i, FENDER[1], FENDER[2])), bias=-1.0)
    if beams:
        for d in (-0.52, 0.52):
            r.add_sprite(put((d, 1.16, 2.0)), _fx.glow((255, 224, 160), 0.62, int(t), core=(255, 250, 230), intensity=1.3, max_px=46), layer=_fx.FX_LAYER)
    return at


FENDER = (-1.12, 1.842, -0.30)                  # top of the left mudguard, where the shells stand


def _fender_wear():
    """Thirty harvests on the mudguard: chipped paint, rust, dried mud, a welded seam."""
    rng, m = random.Random(12), Mesh()
    for i in range(46):
        x, z = rng.uniform(-0.10, 0.40), rng.uniform(-0.12, 0.42)
        w, d = rng.choice((0.006, 0.010, 0.016)), rng.choice((0.006, 0.010, 0.014))
        col = rng.choice(((18, 78, 34), (18, 78, 34), (96, 58, 34), (74, 46, 30), (112, 98, 72), (126, 134, 126)))
        m.add(quad_xz(x, z, x + w, z + d, 0.0006, col, layer=2, seg=4.0))
        if i % 3 == 0:
            m.add(quad_xz(x + w, z + 0.003, x + w + 0.006, z + d + 0.004, 0.0006, col, layer=2, seg=4.0))
    for i in range(26):
        m.add(box(0.009, 0.003 + 0.0015 * (i % 2), 0.012, (24, 92, 42), center=(0.17 + 0.0015 * (i % 3), 0.001, -0.12 + 0.021 * i)))
    return m


def _goat(r, x, z, yaw, t, walk=1.0, down=0.0):
    """Bodi's cream goat, loose since Mission 7, making better time than they are.
    The coat is a stop under her film colour: she walks right through the headlights."""
    from cutscenes import m7goat3d as G  # lazy: her model lives with her film
    G._put_goat(r, (158, 148, 130), (x, 0.0, z), yaw, t, walk=walk, head_down=down)


# -- the film -----------------------------------------------------------------
def prepare():
    """Load step: build the road and draw every shot once, so no cut hitches."""
    if _cache.get("warm"):
        return
    _cache["warm"] = True
    scratch = pygame.Surface((WIDTH, HEIGHT))
    for scene, t in ((scope_road, 3000), (scope_again, 1500), (coffee, 1500), (coffee, 6000), (ride, 1200), (shells, 1400),
                     (barrier, 4500), (crosshair, 3000), (watcher, 2500), (lights, 2600), (lights, 7000)):
        scene(scratch, t)
    from audio import voice
    voice.warm()
    for speaker, line in (("VASILE", "Route's clean. I checked it myself."), ("VASILE", "Biribel. Stay behind the barrier. Do not look up.")):
        voice._load(voice.find_line(speaker, line), True)     # the radio filter is slow the first time
    # the fight opens on this film's last frame: draw it once here, not there
    from core.config import audio
    from missions.m8 import m8_audio
    from . import fight3d
    fight3d.scene().warm()
    m8_audio.instance(audio).warm()


def _card(surface, day, t, a, b, y=634):
    """Two words of place and time under the picture."""
    if a <= t < b:
        img = font_terminal.render(day, False, (206, 200, 180))
        img.set_alpha(int(255 * min(1.0, (t - a) / 260.0, (b - t) / 260.0)))
        surface.blit(img, (WIDTH // 2 - img.get_width() // 2, y))


def black(surface, t):
    """Nothing but the old line, the way it came over the radio that night."""
    surface.fill((0, 0, 0))
    _card(surface, "DAY 01   RADIO RECORDING", t, 250, 3900, y=HEIGHT // 2 - 8)


def _glare(col, rad, t, power=1.4, px=90):
    """A lamp seen down its own beam: distance does not shrink the dazzle."""
    g = _fx.glow(col, rad, int(t), core=(255, 250, 232), intensity=power, max_px=px)
    g._gl_spec = dict(g._gl_spec, far_fade=400.0, far_span=200.0)
    return g


def _road_watch(surface, t, z, goat, k, *, sway=1.0, eye=(0.0, 0.0), fov=8.0, look=None):
    s = t * 0.001
    bx, by = _breath(t, 0.20 * sway)
    tgt = look or (LANE_X, 1.55, z)
    r = S.frame(EYEPIECE, (tgt[0] + bx, tgt[1] + by, tgt[2]), fov, k=k, t=int(t),
                lights=[_pt((LANE_X, 1.0, z + 8.5), (255, 214, 150), 1.5, 15.0)])
    r.fog_start, r.fog_end = 90.0, 330.0         # the glass cuts the haze
    for d in (-0.52, 0.52):
        r.add_sprite((LANE_X + d, 1.16, z + 2.1), _glare((255, 214, 140), 0.62, t, 1.0, 34), layer=_fx.FX_LAYER)
    _tractor(r, (LANE_X, 0.0, z), s * 1.3, t, bodi=dict(_SEAT, spine=6), biri=_RIDER, shells=0, beams=False)
    goat(r)
    _scope(surface, r, t, eye)


def scope_road(surface, t):
    """An eye comes to the glass.  An empty road; then two headlights, in no hurry."""
    s = t * 0.001
    z = -92.0 + 1.3 * s
    find = _u(t, 1500, 2900)
    over = math.sin(max(0.0, min(1.0, (t - 2500) / 900.0)) * math.pi) * 0.35
    look = F.mix((-7.2, 1.7, -92.0), (LANE_X - over, 1.55, z), find)
    zoom = _u(t, 3500, 3780)
    off = 560.0 * (1.0 - _u(t, 0, 700)) ** 2
    _road_watch(surface, t, z, lambda r: _goat(r, LANE_X + 1.0 + 0.62 * (s - 2.9), z - 7.0 + 1.0 * (s - 2.9), 32.0, t),
                0.02, eye=(off * 0.35, off), fov=11.0 - 4.4 * zoom, look=look)
    _card(surface, "DAY 12   ROUTE 12", t, 500, 3300)


def scope_again(surface, t):
    """The tractor has covered nine metres.  The goat has not waited."""
    s = t * 0.001
    z = -83.0 + 1.3 * s
    off = 480.0 * (1.0 - _u(t, 0, 420)) ** 2
    _road_watch(surface, t, z, lambda r: _goat(r, LANE_X + 3.0 - 1.15 * min(s, 1.5), -75.5, -82.0 - 62.0 * _u(t, 1450, 1850), t, walk=1.0 - _u(t, 1400, 1550), down=_u(t, 2100, 2500)),
                0.03, eye=(-off * 0.3, off), fov=6.6)


def coffee(surface, t):
    """Coffee for two on an ammunition crate; the focus finds who the second watcher is."""
    top = CY + 0.46
    x, z = CRATE
    tilt = _u(t, 500, 1100) * (1.0 - _u(t, 3500, 4000))
    over = _u(t, 1750, 2250)                    # from his own cup to the other one
    a, b = (x - 0.12, top, z + 0.10), (x - 0.02, top, z - 0.13)
    level = (_u(t, 950, 1950), _u(t, 2150, 3600))
    rack = _u(t, 4150, 4850)
    eye = F.mix((x - 0.86, top + 0.19, z - 0.08), (x - 0.74, top + 0.165, z - 0.04), F.k(t, 0, 6600))
    tgt = F.mix((x + 0.02, top + 0.085, z + 0.025), (x + 0.50, top + 0.030, z + 0.05), _u(t, 3900, 5400))
    slide = _u(t, 3950, 5700)                   # round the crate, to who is lying behind it
    eye = F.mix(eye, (x - 0.50, top + 0.20, z - 0.66), slide)
    tgt = F.mix(tgt, (x + 0.80, top - 0.01, z - 0.10), slide)
    r = S.frame(eye, tgt, 50.0 - 6.0 * slide, k=0.06, t=int(t), size=BAND,
                lights=[_pt((x - 0.75, CY + 1.35, z - 0.75), (255, 190, 120), 1.5, 3.4), _pt((x + 1.5, CY + 1.5, z - 1.1), (132, 160, 224), 1.1, 3.6)])
    _put(r, "crate", lambda: S._asset("ammo_crate"), (x, CY, z), rot_y(94.0))
    _put(r, ("cup", int(level[0] * 12)), lambda: P.cup("", level[0]), a, rot_y(60.0))
    _put(r, ("cupB", int(level[1] * 12)), lambda: P.cup("BIRIBEL", level[1]), b, rot_y(88.0))
    _put(r, "cap", P.thermos_cap, (x + 0.06, top, z + 0.20))
    # the flask turns about its mouth, so the coffee always leaves from over the cup
    spout, up = F.mix(a, b, over), 1.0 - tilt
    away = _u(t, 3750, 4500)
    mouth = (spout[0] - 0.05 * up, spout[1] + 0.128 + 0.20 * up + 0.34 * away, spout[2] + 0.024 + 0.07 * up + 0.42 * away)
    M = m_mul(rot_y(8.0), rot_x(-(14.0 + 98.0 * tilt)))
    foot = tuple(m - M[i * 3 + 1] * 0.262 for i, m in enumerate(mouth))
    _put(r, "flask", lambda: P.thermos(cap=False), foot, M)
    who = _w.hum("vasile").spec
    grip = tuple(f + M[i * 3 + 1] * 0.115 for i, f in enumerate(foot))
    _put(r, "fist", lambda: P.grip_hand(0.053, P.T("char_skin", who["skin"])), grip, M)
    wrist = tuple(g + M[i * 3 + 2] * 0.098 for i, g in enumerate(grip))
    elbow = (wrist[0] + M[2] * 0.2 - 0.12, wrist[1] + M[5] * 0.26 + 0.10, wrist[2] + M[8] * 0.2 + 0.40)
    _w.add(r, P.sleeve(tuple(g + M[i * 3 + 2] * 0.082 for i, g in enumerate(grip)), elbow, 0.092, P.T("char_cloth", who["jacket"]), who["cuff"], who["buttons"]))
    if tilt > 0.8 and not 0.04 < over < 0.96:
        cup_y = top + 0.012 + 0.066 * level[int(over > 0.5)]
        m = Mesh()
        for i in range(5):                      # the stream thins and wobbles as it falls
            ya, yb = (mouth[1] - 0.012 + (cup_y - mouth[1] + 0.012) * j / 5.0 for j in (i, i + 1))
            w = 0.0115 - 0.0012 * i
            m.add(box(w, ya - yb + 0.001, w, (70, 42, 25), center=(spout[0] + 0.0012 * math.sin(t * 0.02 + i * 1.7), (ya + yb) / 2, mouth[2] - 0.006 - 0.014 * math.sqrt(i / 4.0))))
        _w.add(r, m)
    for i, c in enumerate((a, b)):
        if level[i] > 0.1:
            _steam(r, (c[0], c[1] + 0.09, c[2]), t, 40 + i)
    _sniper(r, t)
    near = math.dist(eye, (x - 0.05, top + 0.05, z - 0.05))
    far = math.dist(eye, (3.55, CY + 0.40, 57.45))
    _film(surface, r, focus=near + (far - near) * rack, blur=0.8)


def _steam(r, at, t, seed):
    for i in range(5):
        a = (t * 0.00052 + i * 0.2 + seed * 0.37) % 1.0
        p = (at[0] + 0.05 * a + 0.012 * math.sin(a * 9.0 + seed + i), at[1] + 0.19 * a, at[2] + 0.016 * math.sin(a * 7.0 + i * 2.1))
        r.add_sprite(p, _fx.haze((196, 200, 214), 0.022 + 0.050 * a, int(t), seed=seed + i, intensity=0.34 * math.sin(math.pi * min(1.0, a * 1.15))), layer=_fx.FX_LAYER)


def ride(surface, t):
    """The fender seat.  Bodi has settled who does what."""
    s = t * 0.001
    pos = (LANE_X, 0.0, -66.0 + 2.4 * s)
    eye = (pos[0] - 3.30, 2.40, pos[2] + 3.25 - 0.09 * s)
    shake, roll = F._handheld(t, amp=0.010, roll_amp=0.16, seed=6)
    r = S.frame(tuple(a + b for a, b in zip(eye, shake)), (pos[0] - 0.58, 2.21, pos[2] - 0.75), 37.0, k=0.10, t=int(t), size=BAND, roll=roll,
                lights=[_pt((pos[0] - 3.2, 3.1, pos[2] + 2.6), (150, 172, 224), 0.75, 9.0), _pt((pos[0] - 0.4, 1.9, pos[2] + 2.8), (255, 206, 140), 0.5, 5.0)])
    look = _u(t, 250, 700) * (1.0 - _u(t, 2500, 3000))
    bodi = dict(_SEAT, spine=6, lsh_p=46 + 1.5 * math.sin(s * 3.0), head_y=-34 * look, head_p=-2 + 5 * math.sin(_u(t, 1500, 2000) * math.pi))
    biri = dict(_RIDER, head_y=12 * look)
    _tractor(r, pos, 2.4 * s, t, shells=2, bodi=bodi, biri=biri, mouth=F._talk(t, 480, 1450))
    _film(surface, r, focus=3.95, blur=0.55)


def shells(surface, t):
    """Three shells that will never be fired.  The third one gets a name too."""
    s = t * 0.001
    pos = (LANE_X, 0.0, -57.0 + 2.4 * s)
    at = (pos[0], 0.006 * math.sin(t * 0.071) + 0.004 * math.sin(t * 0.113), pos[2])
    base = CS._xf(FENDER, at, 0.0, 0.0, 0.0)
    push = F.k(t, 0, 4200)
    eye = (base[0] - 0.13 + 0.05 * push, base[1] + 0.105, base[2] - 0.47 + 0.07 * push)
    r = S.frame(eye, (base[0] + 0.058, base[1] + 0.050, base[2]), 31.0, k=0.10, t=int(t), size=BAND,
                lights=[_pt((base[0] - 0.6, base[1] + 0.7, base[2] - 0.8), (190, 204, 236), 0.42, 2.4), _pt((base[0] + 0.7, base[1] + 0.4, base[2] + 0.5), (255, 196, 128), 0.50, 2.2)])
    r.wetness = 0.0                             # worn paint, not a wet road
    down = _u(t, 500, 1350)
    away = _u(t, 1650, 2450)
    third = (base[0] + 0.104, base[1] + 0.13 * (1.0 - down), base[2])
    hand = (third[0] + 0.20 * away, third[1] + 0.050 + 0.13 * away, third[2] + 0.02 * away)
    who = _w.hum(F.BIRI).spec
    # in from the side: thumb to the lens, so the name only shows once the hand has gone
    turn = (0.0, 0.97, -0.25, 0.0, 0.25, 0.97, 1.0, 0.0, 0.0)
    _put(r, "pinch", lambda: P.pinch_hand(P.T("char_skin", who["skin"])), hand, turn)
    _w.add(r, P.sleeve((hand[0] + 0.082, hand[1] + 0.120, hand[2] + 0.012), (hand[0] + 0.34, hand[1] + 0.34, hand[2] + 0.14), 0.094, P.T("char_cloth", who["jacket"]), who["shirt"]))
    _tractor(r, pos, 2.4 * s, t, shells=2, bodi=dict(_SEAT, spine=6), beams=False)
    jit = 0.0012 * math.sin(t * 0.09) * down
    _put(r, ("shell", 2), lambda: P.shell(NAMES[2]), (third[0] + jit, third[1], third[2]), bias=-1.0)
    _film(surface, r, focus=math.dist(eye, base), blur=0.7)


def walk_in(t):
    """Biribel's way from the open lane to the start position: x, z, yaw, metres walked."""
    dist = 6.4 * _w.travel(t, 0, 4400)
    at = lambda d: (-1.9 + (BIRI_AT[0] + 1.9) * _u(d, 2.6, 6.2), BIRI_AT[2] - 6.4 + d)
    (x, z), (xa, za) = at(dist), at(dist - 0.15)
    return x, z, math.degrees(math.atan2(x - xa, z - za)), dist


def barrier(surface, t):
    """Up to the line they were told to stay behind.  Somebody still lights the candle."""
    x, z, yaw, dist = walk_in(t)
    speed = 1.45 if 0 < t < 4300 else 0.0
    stop = _u(t, 4000, 4900)
    pose = F._walk_loco(dict(POSES["ready"], spine=4), dist, speed)
    pose = blend(pose, dict(POSES["ready"], spine=4, head_p=24), stop)
    rise = _u(t, 900, 3700)                    # up from the stain, with the one who comes to look at it
    eye = F.mix((-1.20, 0.74, 11.9), (-1.75, 0.92, 10.8), F.k(t, 0, 6200))
    r = S.frame(eye, F.mix((-2.22, 0.28, 6.6), (-2.70, 0.88, 6.0), rise), 40.0, k=0.10, t=int(t), size=BAND,
                lights=[_pt((-1.0, 2.4, 8.2), (176, 194, 232), 0.95, 7.0), _pt((0.2, 1.4, -5.0), (255, 214, 150), 1.4, 12.0)])
    _tractor(r, (0.0, 0.0, -11.0), 0.0, t, shells=0, bodi=dict(_SEAT, spine=6), biri=None)
    _biribel(r, pose, (x, 0.0, z), yaw + (4.0 - yaw) * stop, t, expression="sad" if stop > 0.4 else "neutral")
    near = math.dist(eye, (S.STAIN_AT[0], 0.1, S.STAIN_AT[1]))
    far = math.dist(eye, (x, 1.5, z))
    _film(surface, r, focus=near + (far - near) * _u(t, 1300, 2500), blur=0.36)


def crosshair(surface, t):
    """The glass finds a face.  The old order plays; this time it is not obeyed."""
    up = _u(t, 6900, 7700)
    bx, by = _breath(t, 0.045 * (1.0 - 0.75 * up))
    climb = _u(t, 700, 6800)
    look = F.mix((BIRI_AT[0], 1.12, BIRI_AT[2]), (BIRI_AT[0], 1.80, BIRI_AT[2]), climb)
    fov = 4.6 - 1.9 * _u(t, 500, 7600)
    r = S.frame(EYEPIECE, (look[0] + bx, look[1] + by, look[2]), fov, k=0.11, t=int(t),
                lights=[_pt((-1.2, 3.0, 8.0), (176, 194, 232), 0.95, 8.0)])
    pose = dict(POSES["ready"], spine=4 - 5 * up, head_p=22 - 42 * up, head_y=6 * up)
    _biribel(r, pose, BIRI_AT, 6.0, t, expression="stern" if up > 0.5 else "sad", amp=0.25)
    off = 460.0 * (1.0 - _u(t, 0, 420)) ** 2
    _scope(surface, r, t, (off * 0.3, off))


def watcher(surface, t):
    """Who is up there: one lying down, one standing, one hand that says wait."""
    raised = _u(t, 500, 950) * (1.0 - _u(t, 4150, 4330))
    sip = _u(t, 1700, 2250) * (1.0 - _u(t, 2950, 3450))
    eye = (-2.6, 1.62, 4.9)
    r = S.frame(eye, (4.05, CY + 0.98, 57.0), 5.6 - 0.7 * F.k(t, 0, 5000), k=0.11, t=int(t), size=BAND,
                lights=[_pt((2.6, CY + 2.0, 54.2), (255, 204, 148), 1.0, 7.0)])
    hum = _w.hum("vasile")
    pose = dict(POSES["stand"], head_p=7 - 9 * sip, spine=1)
    x, y, z = WATCH_AT
    pose = solve_arm_safe(hum, pose, WATCH_AT, 180.0, "r", F.mix((x - 0.34, y + 0.96, z - 0.12), (x - 0.50, y + 1.90, z - 0.16), raised), poles=((1.0, -0.6, 0.0),), margin=0.0)
    hold = F.mix((x + 0.26, y + 1.16, z - 0.34), (x + 0.03, y + 1.60, z - 0.27), sip)
    pose = solve_arm_safe(hum, pose, WATCH_AT, 180.0, "l", hold, margin=0.0)
    j = _w.actor(r, "vasile", pose, WATCH_AT, 180.0, t, seed=71, amp=0.12, expression="neutral")
    h = j["lhand"]
    _put(r, ("cup", 12), lambda: P.cup("", 1.0), (h[0], h[1] - 0.02, h[2] - 0.07), rot_x(34.0 * sip))
    _sniper(r, t)
    _film(surface, r)


GUARDS = ((-8.6, 23.6, 172), (0.4, 26.6, 184), (8.2, 29.4, 196), (-11.4, 31.2, 165), (2.6, 41.6, 184), (-6.2, 38.4, 175), (-6.4, 55.2, 178), (4.0, 55.8, 184))


def lights(surface, t):
    """The hand has dropped.  One lamp, two, three - and everybody was already here."""
    lit = (t > 420, t > 900, t > 1380)
    n = sum(lit)
    settle = F.k(t, 2500, 3300)
    kick = sum(math.exp(-(t - a) / 90.0) for a in (420, 900, 1380) if t > a) * 0.012
    eye = F.mix((-2.40, 1.66, 1.75), PLAY_EYE, settle)
    tgt = F.mix((0.6, 4.6, 40.0), (PLAY_TGT[0] + (PLAY_TGT[0] - PLAY_EYE[0]), PLAY_TGT[1] - 0.4, 40.2), settle)
    fov = 50.0 + (PLAY_FOV - 50.0) * settle
    spill = 1.0 - 0.42 * F.k(t, 4300, 2600)      # the eye gets used to it; the lights stay on
    wash = [_pt((x, 5.6, z), (255, 224, 170), 5.0 * spill, 26.0) for on, x, z in zip(lit, (-9.0, -2.0, 7.0), (44.0, 34.0, 44.0)) if on]
    if n:                                        # the lamps find the one who looked up: hair, cheek, shoulder
        wash.append(_pt((BIRI_AT[0] + 1.7, 2.9, BIRI_AT[2] + 0.5), (255, 226, 176), 0.95 * n * spill, 4.2))
    r = S.frame((eye[0], eye[1] + kick, eye[2]), tgt, fov, k=K_DAWN * F.k(t, 1900, 4300), t=int(t), floods=lit, lights=wash, size=(WIDTH, HEIGHT))
    gun = R._held(_w.hum("guard", flags=("os12",)), dict(POSES["ready"]), "os12", "ready", ("m8_intro_guard", "ready"))
    for i, (x, z, yaw) in enumerate(GUARDS):
        rise = _u(t, 1700 + 90 * i, 2350 + 90 * i)
        pose = blend(dict(gun, **{q: POSES["crouch"][q] for q in ("spine", "lhip_p", "lkn", "rhip_p", "rkn")}), gun, rise)
        _w.actor(r, "guard", pose, (x, 0.0, z), yaw, t, seed=200 + i, amp=0.15, rifle_on=True, flags=("os12",))
    for (x, y, z), on, since in zip(S.FLOODS, lit, (420, 900, 1380)):
        if on:
            hit = math.exp(-(t - since) / 240.0)
            r.add_sprite((x, y - 0.4, z - 0.6), _glare((255, 220, 164), 3.2 + 3.4 * hit, t, (0.30 + 0.55 * hit) * spill, 84 + int(96 * hit)), layer=_fx.FX_LAYER)
    _w.actor(r, "vasile", dict(POSES["stand"], head_p=7), WATCH_AT, 180.0, t, seed=71, amp=0.12)
    _sniper(r, t)
    flinch = math.exp(-(t - 420) / 260.0) if t > 420 else 0.0
    ready = _u(t, 2500, 3300)
    pose = blend(dict(POSES["ready"], spine=1 - 6 * flinch, head_p=-12 + 10 * flinch, head_y=6), dict(POSES["ready"]), ready)
    F._biri_pump(r, pose, BIRI_AT, 6.0 * (1.0 - ready), t, (t - 3300) / 560.0, expression="angry", mouth=0.0)
    S.present(r, surface)
    draw_vignette(surface)
    dazzle = sum(math.exp(-(t - a) / 70.0) for a in (420, 900, 1380) if t > a) * m5fx3d.flash_scale()
    if dazzle > 0.03:
        surface.fill((int(34 * dazzle), int(30 * dazzle), int(20 * dazzle)), special_flags=pygame.BLEND_ADD)
    bar = int(round(SCENE_TOP * (1.0 - F.k(t, 4700, 1500))))
    surface.fill((0, 0, 0), (0, 0, WIDTH, bar))
    surface.fill((0, 0, 0), (0, HEIGHT - bar, WIDTH, bar))


def road_ahead(surface, _t):
    """What Mission 7's ending glimpses of this road: the bridge, before anybody is on it."""
    r = S.frame((-6.5, 1.5, 9.5), (1.0, 5.2, 57.0), 56.0, k=0.05, size=(WIDTH, HEIGHT))
    S.present(r, surface)
    draw_vignette(surface)
