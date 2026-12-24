"""Renderer, light and shape helpers. Importing this opens the GL renderer."""
import math
import os
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402
import pygame  # noqa: E402

pygame.init()
from engine3d import Light, Mesh, Renderer, box, m_apply, m_mul, rot_x, rot_y, rot_z, tex, v_add  # noqa: E402,F401

W, H = 1080, 1920
R = Renderer(W, H)
if R.backend != "gl":
    raise SystemExit("The Shorts kit needs the GL renderer. Use the Python that has moderngl.")
R.hdr = True

INK, IRON, CHROME = (18, 25, 42), (52, 68, 85), (161, 178, 180)
GOLD, CREAM, RED = (255, 174, 19), (255, 237, 192), (195, 41, 23)
ORANGE, AZURE, MINT = (232, 77, 18), (44, 116, 142), (133, 255, 162)


# ---- time -----------------------------------------------------------------
def ease(t, a, b):
    """0 before a, 1 after b, smooth between."""
    v = max(0.0, min(1.0, (t - a) / (b - a)))
    return v * v * (3 - 2 * v)


def bump(t, centre, radius):
    return max(0.0, 1 - abs(t - centre) / radius) ** 2


def mixed(a, b, u):
    if isinstance(a, (tuple, list)):
        return tuple(p + (q - p) * u for p, q in zip(a, b))
    return a + (b - a) * u


# ---- frame ----------------------------------------------------------------
def size(w, h):
    """Render at another size, for the rough cut."""
    if (R.w, R.h) != (w, h):
        R.resize(w, h)


def camera(eye, look, lens=38, roll=0, fog=(150, 190, 220), near=26, far=92):
    R.set_camera(eye, look, lens, roll)
    R.begin()
    R.ssao = True
    R.char_pop, R.tex_scale, R.wetness = .16, 1.6, .2
    R.fog, R.fog_start, R.fog_end = fog, near, far
    R.set_lights([])


def glow(x, y, z, color=(255, 190, 112), gain=.9, reach=3.0):
    return dict(pos=(x, y, z), color=color, intensity=gain, range=reach)


def light(look, name="day", lum=1.0, extra=(), shade=.2):
    """Light the set round the point the camera looks at. name: day, night, alarm or hand.

    hand is the one to use for a new Short: moonlight plus only the lamps you pass, and they tint a surface instead
    of painting over it, so black stays black. The other three wash dark clothes out close to a lamp.

    shade is the cast shadow. Keep it low indoors: the roof shades the whole room, faces included."""
    x, y, z = look
    R.light_albedo, R.light_gain = name == "hand", 2.0
    warm, cold = (255, 190, 112), (150, 205, 255)
    if name == "hand":
        lamps = []
        R.light = Light(direction=(-.46, .7, .62), ambient=.4 * lum, diffuse=.5 * lum, sky=.18, tint=(.88, .94, 1.07))
    elif name == "day":
        lamps = [glow(-1.1, y + 1.5, z + 1, warm, .8 * lum, 3.6), glow(1.3, y + .7, z - 1.1, cold, .85 * lum, 2.8),
                 glow(0, 2.6, -6.4, (214, 232, 255), .9 * lum, 4.2)]
        R.light = Light(direction=(-.46, .7, .62), ambient=.36 + .24 * lum, diffuse=.36 + .32 * lum, sky=.17,
                        tint=(1, .955, .885))
    else:
        rim = (255, 70, 48) if name == "alarm" else (120, 170, 255)
        lamps = [glow(x - 1.0, y + 1.1, z + 1.2, (255, 196, 128), 1.7 * lum, 3.4),
                 glow(x + 1.2, y + .7, z - 1.0, rim, 1.35 * lum, 3.0)]
        R.light = Light(direction=(-.46, .7, .62), ambient=.42 * lum, diffuse=.44 * lum, sky=.2, tint=(.86, .93, 1.08))
    R.set_lights([*lamps, *extra])
    R.set_sun_shadow((.4, -.86, -.46), (x, 0, z), 9, shade)




def shoot(sky="day", bloom=.38, target=None):
    """Finish the frame -> HxWx3 uint8. sky: day, night or an (r, g, b)."""
    h = R.h
    rows = np.arange(h)
    top = {"day": [(24, 65, 133), (130, 165, 201), (255, 204, 133), (255, 217, 169)],
           "night": [(8, 13, 34), (12, 22, 48), (22, 40, 72), (30, 52, 84)]}.get(sky) or [sky] * 4
    grad = np.stack([np.interp(rows, [0, h * .42, h * .61, h], [c[k] for c in top]) for k in range(3)], 1)
    px = pygame.surfarray.pixels3d(R.surface)
    px[:] = np.uint8(grad)[None]
    del px
    out = target or _screen(R.w, R.h)
    R.flush_to(out, bg=None, post=dict(bloom=bloom, bloom_knee=.8, gamma=.87, vignette=.35, vig_mode=2,
                                       grain=.055, grain_seed=42))
    return pygame.surfarray.array3d(out).transpose(1, 0, 2).copy()


@lru_cache(4)
def _screen(w, h):
    return pygame.Surface((w, h))


# ---- shapes ---------------------------------------------------------------
@lru_cache(None)
def paint(name, colour):
    """A game texture tinted toward a colour."""
    return tex(name, like=colour, tint=True)


def block(m, x, y, z, w, h, d, c, rot=0, emit=False):
    """Box by its centre. rot turns it round z."""
    m.add(box(w, h, d, c, emissive=emit), rot_z(rot), (x, y, z))


def post(m, a, b, thick, c, emit=False):
    """Square bar between two points."""
    dx, dy, dz = np.subtract(b, a)
    m.add(box(thick, math.dist(a, b), thick, c, emissive=emit),
          m_mul(rot_y(math.degrees(math.atan2(dx, dz))), rot_x(math.degrees(math.atan2(math.hypot(dx, dz), dy)))),
          tuple((p + q) * .5 for p, q in zip(a, b)))


def column(m, x, y, z, r, h, c, n=16):
    """Upright cylinder standing on y."""
    ring = [(math.cos(k * math.tau / n), math.sin(k * math.tau / n)) for k in range(n)]
    for (a, b), (p, q) in zip(ring, ring[1:] + ring[:1]):
        m.face([(x + r * a, y, z + r * b), (x + r * a, y + h, z + r * b), (x + r * p, y + h, z + r * q),
                (x + r * p, y, z + r * q)], c, double=True)
    m.face([(x + r * a, y + h, z + r * b) for a, b in ring], c, double=True)


@lru_cache(None)
def _glyph_runs(text, px):
    font = pygame.font.Font(str(ROOT / "assets/fonts/Jersey15-Regular.ttf"), px)
    g = font.render(text, False, (255, 255, 255), (0, 0, 0))
    g.set_colorkey((0, 0, 0))
    g = g.subsurface(g.get_bounding_rect())
    on = pygame.surfarray.array_red(g).T > 200
    runs = []
    for j, row in enumerate(on):
        edge = np.flatnonzero(np.diff(np.r_[0, row.astype(int), 0]))
        runs += [(j, int(a), int(b)) for a, b in zip(edge[::2], edge[1::2])]
    return g.get_width(), g.get_height(), runs


def letters(m, text, x, y, z, height, c, emit=False):
    """Pixel lettering facing +z, `height` metres tall. Seen from +z, +x is on the LEFT."""
    w, h, runs = _glyph_runs(text, 16)
    px = height / h
    d = min(.02, .6 * px)  # deep strokes smear small type seen at an angle
    for j, a, b in runs:
        block(m, x + (w / 2 - (a + b) / 2) * px, y + (h / 2 - j - .5) * px, z + .01 - d / 2, (b - a) * px, px * 1.02, d, c,
              emit=emit)
    return w * px


def pack(m):
    return R.pack(m.verts, [(a, b, c, q, None, e) for a, b, c, q, e in m.faces])


def put(m):
    if m.verts:
        R.add_packed(pack(m))
