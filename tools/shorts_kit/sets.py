"""Props and places shared by the Shorts. Props draw into a Mesh, places return packed geometry."""
import math
import random
from functools import lru_cache
from math import cos, sin

from cutscenes import m7pig3d as pig
from cutscenes.m7pig3d import _oval as ball  # noqa: F401

from .gfx import (AZURE, CHROME, CREAM, GOLD, INK, IRON, MINT, ORANGE, RED, Mesh, R, box, block, column, letters, m_apply,
                  m_mul, pack, paint, post, rot_x, rot_y, rot_z)

SKY = (150, 190, 220)
WOOD, PLY = paint("m7_plank", (139, 78, 40)), paint("m7_plank", (190, 128, 72))
BRICK, PLASTER = paint("brick", (150, 78, 50)), paint("concrete", (74, 92, 98))
CONCRETE, TAR = paint("concrete", (156, 150, 136)), paint("concrete", (72, 78, 86))
STEEL = {c: paint("steel", rgb) for c, rgb in dict(iron=(61, 70, 83), orange=(226, 92, 24), blue=(38, 84, 140),
                                                   red=(168, 38, 28), grey=(150, 160, 166), yellow=(240, 168, 18)).items()}
CARD = paint("crate", (176, 122, 70))
CRATES = [(171, 101, 47), (46, 121, 147), (150, 66, 40)]
CEIL = 6.2


def turned(m, part, x, y, z, yaw=0, tilt=0, roll=0, scale=1.0):
    """Add a prop built round the origin at a place, turned and scaled."""
    if scale != 1.0:
        part.verts = [(a * scale, b * scale, c * scale) for a, b, c in part.verts]
    m.add(part, m_mul(rot_y(yaw), m_mul(rot_x(tilt), rot_z(roll))), (x, y, z))


# ---- props ----------------------------------------------------------------
def sign(m, text, x, y, z, w, h, back, fore, tall=.6):
    """Framed wall sign facing +z. The lettering is sized to fit the board."""
    block(m, x, y, z, w + .09, h + .09, .05, IRON)
    block(m, x, y, z + .02, w, h, .05, back)
    probe = letters(Mesh(), text, 0, 0, 0, 1, fore)
    letters(m, text, x, y, z + .055, min(h * tall, w * .88 / probe), fore)
    for dx in (-1, 1):
        for dy in (-1, 1):
            block(m, x + dx * (w / 2 - .05), y + dy * (h / 2 - .05), z + .05, .04, .04, .02, CHROME)


def crate(m, x, y, z, d, tint=CRATES[0]):
    """Wooden crate by its centre, d metres each way."""
    block(m, x, y, z, d, d, d, paint("crate", tint))
    iron = STEEL["iron"]
    for s in (-1, 1):
        block(m, x, y + s * .41 * d, z + d * .506, d, .106 * d, .049 * d, iron)
        block(m, x + .405 * d * s, y, z + .51 * d, d * .09, d, .04 * d, iron)
        block(m, x + .402 * d * s, y + d * .51, z, .077 * d, .05 * d, d, iron)


def barrel(m, x, y, z, c):
    column(m, x, y, z, .29, .86, c)
    for h in (.02, .29, .57, .82):
        column(m, x, y + h, z, .305, .045, IRON)


def pallet(m, x, y, z, yaw=0):
    a = Mesh()
    for i in range(5):
        block(a, -.44 + i * .22, .12, 0, .17, .03, 1, PLY)
    for i in (-1, 0, 1):
        block(a, i * .44, .055, 0, .1, .1, 1, WOOD)
    turned(m, a, x, y, z, yaw)


def boxes(m, x, y, z, rng, n=3, b=.9):
    """A loose pile of cardboard boxes."""
    for j in range(n):
        h, q = rng.uniform(.26, .4), rng.uniform(.34, .5)
        a = Mesh()
        block(a, 0, h / 2, 0, q, h, q, CARD)
        block(a, 0, h + .003, 0, .07, .008, q + .01, (214, 190, 140))
        block(a, 0, h * .8, q / 2 + .004, .07, h * .4, .01, (214, 190, 140))
        block(a, -q * .25, h * .35, q / 2 + .004, .12, .09, .01, CREAM)
        turned(m, a, x + (j % 2 - .5) * b * .52, y + (j // 2) * .4, z + rng.uniform(-.08, .08), rng.uniform(-9, 9))


def cone(m, x, z):
    block(m, x, .02, z, .36, .04, .36, INK)
    for j in range(6):
        q = .24 - .036 * j
        block(m, x, .08 + j * .09, z, q, .092, q, CREAM if j in (2, 3) else (238, 88, 22))


def lamp(m, x, y, z, ceil=CEIL, on=True):
    post(m, (x, ceil, z), (x, y + .3, z), .03, INK)
    for j in range(4):
        column(m, x, y + .24 - j * .07, z, .09 + .09 * j, .08, (38, 74, 70))
    column(m, x, y - .03, z, .375, .03, INK)
    block(m, x, y - .03, z, .3, .05, .3, (255, 232, 176) if on else (92, 88, 80), emit=on)


def wheel(m, x, y, z, r, spin=0):
    for size, b, col in [(1, .245, (23, 27, 34)), (.63, .258, IRON), (.4, .271, CHROME), (.2, .279, (17, 22, 32))]:
        for i in range(4):
            m.add(box(b, r * size * 1.93, r * size * .78, col), rot_x(i * 45 + spin), (x, y, z))


def forklift(m, x, z, yaw, load=True):
    a, yel, iron = Mesh(), STEEL["yellow"], STEEL["iron"]
    for q in ((0, .54, -.1, 1.04, .52, 1.5, yel), (0, .62, -.8, 1.02, .7, .42, iron), (0, .88, -.2, .54, .12, .48, INK),
              (0, 1.2, -.43, .52, .54, .12, INK), (0, 2.6, .78, .76, .1, .13, iron), (0, .42, .88, .86, .42, .06, iron)):
        block(a, *q)
    for k in range(-2, 3):
        block(a, k * .2, .42, .66, .1, .2, .03, INK if k % 2 else yel, 20)
    post(a, (0, .6, .5), (0, 1.12, .3), .05, INK)
    column(a, 0, 1.12, .3, .17, .03, INK)
    for s in (-1, 1):
        post(a, (s * .46, .78, -.66), (s * .46, 2.02, -.5), .065, iron)
        post(a, (s * .46, .78, .56), (s * .46, 2.02, .4), .065, iron)
        block(a, s * .46, 2.03, -.05, .07, .07, 1, iron)
        block(a, s * .32, 1.4, .78, .11, 2.5, .13, iron)
        block(a, s * .27, .18, 1.4, .11, .05, 1.05, CHROME)
        for q, r in ((-.56, .24), (.5, .3)):
            wheel(a, s * .5, r, q, r)
    for q in (-.5, -.2, .1, .4):
        block(a, 0, 2.05, q, .98, .05, .05, iron)
    block(a, 0, 2.14, -.34, .15, .14, .15, (255, 140, 24), emit=True)
    if load:
        pallet(a, 0, .2, 1.4)
        boxes(a, 0, .35, 1.4, random.Random(4), 4)
    turned(m, a, x, 0, z, yaw)


def vending(m, x, z, yaw):
    a = Mesh()
    block(a, 0, 1.09, 0, .95, 2.18, .7, (178, 34, 38))
    block(a, 0, .06, 0, .97, .12, .72, INK)
    block(a, .1, 1.18, .34, .62, 1.32, .05, (24, 40, 60))
    for j in range(5):
        block(a, .1, .66 + j * .26, .37, .6, .02, .05, CHROME)
        for i in range(5):
            block(a, -.13 + i * .115, .745 + j * .26, .375, .075, .14, .05,
                  [GOLD, (60, 150, 200), CREAM, (96, 170, 80), (230, 90, 40)][(i * 2 + j) % 5], emit=j % 2 == 0)
    block(a, -.34, 1.3, .36, .14, .34, .03, INK)
    block(a, -.34, 1.4, .38, .1, .07, .02, MINT, emit=True)
    block(a, .1, .32, .36, .5, .2, .03, INK)
    letters(a, "COLA", 0, 2.02, .352, .18, CREAM, True)
    turned(m, a, x, 0, z, yaw)


def table(m, x=0, z=1.02, w=2.0, d=.72):
    block(m, x, .8, z, w, .09, d, WOOD)
    block(m, x, .735, z, w - .1, .05, d - .08, IRON)
    for s in (-1, 1):
        for q in (-1, 1):
            block(m, x + s * (w / 2 - .08), .36, z + q * (d / 2 - .07), .08, .74, .08, IRON)
        block(m, x + s * (w / 2 - .08), .2, z, .05, .05, d - .14, IRON)


def chair(m, x, z, yaw=0, tilt=0):
    a, c = Mesh(), paint("steel", (64, 108, 122))
    block(a, 0, .46, 0, .46, .06, .44, c)
    block(a, 0, .82, -.21, .46, .34, .04, c)
    for s in (-1, 1):
        post(a, (s * .21, 0, .2), (s * .21, .46, .18), .035, IRON)
        post(a, (s * .21, 0, -.24), (s * .21, .98, -.2), .035, IRON)
    turned(m, a, x, .2 if tilt else .02, z, yaw, tilt)


def mug(m, p, turn=None, c=(206, 44, 38)):
    """Coffee mug by its centre. turn is a rotation matrix."""
    a = Mesh()
    column(a, 0, -.07, 0, .062, .14, c)
    column(a, 0, .066, 0, .064, .008, CREAM)
    column(a, 0, .07, 0, .052, .004, (58, 30, 18))
    for y in (-.03, .03):
        block(a, .088, y, 0, .05, .018, .024, c)
    block(a, .11, 0, 0, .018, .075, .024, c)
    m.add(a, turn or rot_z(0), p)


def dish(m, p, tilt=0, turn=0, roll=0, r=.17):
    """A dinner plate with a blue rim. Its top faces +y before it is turned."""
    a, n = Mesh(), 28
    ring = [(math.cos(k * math.tau / n), math.sin(k * math.tau / n)) for k in range(n)]
    white, blue, under = (208, 218, 230), (34, 88, 172), (196, 202, 204)
    # (radius, height) from the middle of the top, over the rim, to the middle of the bottom
    line = [(0, .004, white), (.56, .004, white), (.62, .012, (184, 196, 212)), (.8, .1, white), (.9, .125, blue), (1, .135, blue),
            (1, .1, under), (.62, -.03, under), (.56, -.06, blue), (.5, -.03, under), (0, -.03, under)]
    for (r0, h0, _), (r1, h1, c) in zip(line, line[1:]):
        for (x0, z0), (x1, z1) in zip(ring, ring[1:] + ring[:1]):
            q = [(r * r0 * x0, r * h0, r * r0 * z0), (r * r0 * x1, r * h0, r * r0 * z1), (r * r1 * x1, r * h1, r * r1 * z1), (r * r1 * x0, r * h1, r * r1 * z0)]
            a.face(list(dict.fromkeys(q)), c, double=True)
    m.add(a, m_mul(rot_y(turn), m_mul(rot_z(roll), rot_x(tilt))), p)


def egg(m, p, tilt=0, turn=0, roll=0, r=.085):
    """A fried egg."""
    a, n = Mesh(), 18
    ring = [(1 + .16 * math.sin(3 * k * math.tau / n) + .1 * math.sin(5 * k * math.tau / n + 1), k * math.tau / n) for k in range(n)]
    top, rim = ([(r * q * s * math.cos(t), y, r * q * s * math.sin(t)) for q, t in ring] for s, y in ((.9, .012), (1, .003)))
    a.face(top, (255, 255, 250), double=True)
    for k in range(n):
        a.face([rim[k], rim[(k + 1) % n], top[(k + 1) % n], top[k]], (206, 148, 74), double=True)       # crisp edge
    dome = [(.4 * r * math.cos(b), .011 + .3 * r * math.sin(b)) for b in (0, .35, .75, 1.15, math.pi / 2)]
    for (r0, h0), (r1, h1) in zip(dome, dome[1:]):
        for k in range(n):
            s, t = k * math.tau / n, (k + 1) * math.tau / n
            q = [(r0 * math.cos(s), h0, r0 * math.sin(s)), (r0 * math.cos(t), h0, r0 * math.sin(t)),
                 (r1 * math.cos(t), h1, r1 * math.sin(t)), (r1 * math.cos(s), h1, r1 * math.sin(s))]
            a.face(list(dict.fromkeys(q)), (255, 156, 12), double=True)
    block(a, -.12 * r, .013 + .29 * r, -.12 * r, .12 * r, .004, .09 * r, (255, 236, 170))
    m.add(a, m_mul(rot_y(turn), m_mul(rot_z(roll), rot_x(tilt))), p)


def piggy(m, x, y, z, yaw=0, scale=.8, walked=None):
    """Bodi's pig. It faces +x. walked: metres travelled, or None to stand."""
    a = Mesh().add(pig.pig_pose(-1 if walked is None else pig.walking_frame(walked)))
    turned(m, a, x, y, z, yaw, scale=scale)


def car(m, x, y, z, body, yaw=0, scale=1.0):
    a, iron = Mesh(), STEEL["iron"]
    for q in ((0, .316, 0, 1.91, .331, .87, body), (0, .193, 0, 1.94, .104, .911, iron),
              (.069, .613, 0, 1.108, .322, .755, (23, 43, 60)), (.069, .786, 0, 1.154, .071, .862, body),
              (.066, .613, 0, .062, .358, .822, body)):
        block(a, *q)
    for k in (-1, 1):
        block(a, .061 + k * .523, .61, 0, .06, .298, .834, body)
        block(a, -.978, .36, .29 * k, .083, .157, .18, (255, 239, 178), emit=True)
        block(a, .96, .364, .29 * k, .063, .149, .153, (234, 41, 27), emit=True)
        for j in range(4):
            for s in (-1, 1):
                block(a, .585 * k, .218, .44 * s, .4, .165, .08, (28, 32, 42), j * 45)
                block(a, .585 * k, .218, .485 * s, .2, .08, .02, CHROME, j * 45)
    turned(m, a, x, y, z, yaw, scale=scale)


TEAL, PAPER, OFFWHITE = (30, 128, 132), (188, 138, 84), (222, 204, 164)


def van_face(a, back=None, lit=False, plate="VOLK 1"):
    """Front of the getaway van, facing +z with the windscreen left open. back: colour behind the paint, for the cardboard one."""
    body, d = (TEAL if back else paint("steel", TEAL)), (.02 if back else .1)
    cream = OFFWHITE if back else paint("steel", OFFWHITE)
    for x, y, w, h, c in ((0, .72, 1.9, .62, body), (0, 1.94, 1.9, .34, cream), (-.88, 1.4, .14, .76, body), (.88, 1.4, .14, .76, body)):
        block(a, x, y, -d / 2, w, h, d, c)
        if back:
            block(a, x, y, -d - .02, w, h, .04, back)
    for x, y, w, h, c in ((0, .985, 1.66, .05, INK), (0, 1.765, 1.66, .04, INK), (-.8, 1.38, .035, .8, INK), (.8, 1.38, .035, .8, INK),
                          (0, .72, .84, .24, INK), (0, .47, 2.0, .15, CHROME), (0, .9, 1.88, .035, cream)):
        block(a, x, y, .012, w, h, .024, c)
    for k in range(4):
        block(a, 0, .64 + k * .055, .026, .78, .02, .02, (112, 124, 136))
    for s in (-1, 1):
        block(a, s * .68, .72, .014, .33, .31, .03, CHROME)
        block(a, s * .68, .72, .03, .25, .23, .03, (255, 246, 214) if lit else (222, 214, 178), emit=lit)
        block(a, s * .68, .53 + .03, .03, .16, .045, .03, (240, 132, 30))
        block(a, s * .36, 1.03, .03, .56, .022, .02, INK, s * 7)
        block(a, s * 1.03, 1.3, -.01, .17, .28, .03 if back else .07, INK)
        block(a, s * .95, 1.3, -.01, .12, .03, .02, INK)
    block(a, 0, 1.84, .012, 1.9, .05, .024, TEAL)
    block(a, 0, 2.085, .02, 1.9, .03, .04, INK)                    # rain gutter
    for x in (-.78, -.3, 0, .3, .78):
        block(a, x, 1.985, .014, .13, .06, .028, INK)
        block(a, x, 1.985, .024, .1, .036, .03, (240, 132, 30))
    block(a, 0, .47, .03, .52, .15, .02, CREAM)
    letters(a, plate, 0, .47, .045, .1, INK)


def van(m, x, y, z, yaw=0, lit=True):
    """The real getaway van. Its nose is at z and it faces +z. Sit the driver at (x - .43, y, z - .75)."""
    a, body, cream, iron = Mesh(), paint("steel", TEAL), paint("steel", OFFWHITE), STEEL["iron"]
    van_face(a, lit=lit)
    n = 3.3
    for s in (-1, 1):
        block(a, s * .92, .72, -n / 2, .07, .62, n, body)
        block(a, s * .92, 1.94, -n / 2, .07, .34, n, cream)
        block(a, s * .92, 1.4, -n / 2 - .55, .07, .76, n - 1.1, body)
        block(a, s * .965, .72, -1.15, .02, .03, .2, CHROME)
        for q in (-.55, -2.6):
            wheel(a, s * .86, .34, q, .34)
    block(a, 0, 1.24, -n, 1.9, 1.72, .07, body)
    block(a, 0, 2.13, -n / 2, 1.9, .06, n, cream)
    block(a, 0, .42, -n / 2, 1.8, .06, n, iron)
    block(a, 0, 1.24, -1.35, 1.8, 1.7, .05, (34, 38, 48))         # wall behind the seats
    block(a, 0, .97, -.2, 1.76, .1, .3, INK)                      # dashboard
    block(a, 0, .24, -.1, 1.4, .36, .05, INK)                     # hides the driver's legs
    turned(m, a, x, y, z, yaw)


def van_cutout(m, x, y, z, fall=0, roll=0):
    """The same van as a painted sheet of cardboard. fall: degrees it has tipped forward."""
    a = Mesh()
    van_face(a, back=PAPER)
    b = Mesh()
    letters(b, "FRIDGE", 0, 0, .065, .3, (92, 52, 28))
    a.add(b, m_mul(rot_y(180), rot_z(180)), (0, .74, 0))           # reads right once it has fallen on its face
    block(a, 0, .24, -.03, 1.0, .4, .03, INK)
    for px, py, w, h, r in ((-.88, 1.03, .09, .24, 10), (.88, 1.03, .09, .24, -8), (-.88, 1.76, .09, .24, -10), (.88, 1.76, .09, .24, 7),
                            (.2, 1.96, .4, .08, 3)):
        block(a, px, py, -.066, w, h, .012, (196, 200, 196), r)    # duct tape, clear of the windscreen
    turned(m, a, x, y, z, 0, fall, roll)


def bedsheet(m, z, w=2.1, drop=0, top=0, x=0):
    """A dark sheet on a washing line. drop: 0 hanging, 1 in a heap on the floor with the line.

    top: for a view into the cab, hang it from this height, x to the side, and leave the poles out."""
    if top:
        low, high = top - 1.9, top
    else:
        low, high = .34 * (1 - drop), 2.06 * (1 - drop)
        line = max(.02, 2.08 * (1 - drop))
        for s in (-1, 1):
            post(m, (s * (w / 2 + .08), 0, z), (s * (w / 2 + .08), 2.12, z), .05, WOOD)
            block(m, s * (w / 2 + .08), .03, z, .3, .06, .3, IRON)
            block(m, s * w * .36, line, z + .02 + .3 * drop, .04, .1, .05, CREAM)
        post(m, (-w / 2 - .08, line, z + .3 * drop), (w / 2 + .08, line, z + .3 * drop), .018, CREAM)
    folds = round(w / .15)
    for k in range(folds if high - low > .02 else 0):
        block(m, x + (k - (folds - 1) / 2) * w / folds, (low + high) / 2 + .02 * (k % 2) * (1 - drop), z + .018 * (k % 2), w / folds + .004,
              high - low, .012, (40, 44, 58) if k % 2 else (34, 38, 50))
    if drop:                                                      # crumpled cloth: long soft ridges, thin at the edges
        nx, nz = 30, 9

        def at(i, j):
            x, d = i / nx * 2 - 1, j / nz * 2 - 1
            wide = .3 + .07 * math.sin(5 * x + 1) + .04 * math.sin(13 * x)
            ridge = .6 + .25 * math.sin(9 * x + 4 * d) + .25 * math.sin(4 * x - 7 * d + 2)
            up = ridge * max(0, 1 - d * d) * min(1, 6 * (1 - abs(x)))
            return (x * w * .5, .012 + drop * .27 * up, z + .08 + d * wide), up

        a = Mesh()
        for i in range(nx):
            for j in range(nz):
                q = [at(i, j), at(i, j + 1), at(i + 1, j + 1), at(i + 1, j)]
                lit = sum(u for _, u in q) / 4                    # ridges catch the light, hollows do not
                a.face([p for p, _ in q], tuple(round(c * (.55 + 1.1 * lit)) for c in (58, 64, 86)), double=True)
        m.add(a, rot_y(0), (0, 0, 0))


def cans(m, x, z, n=2, c=((196, 60, 34), (222, 170, 40), (60, 120, 170))):
    """A stack of paint cans."""
    for k in range(n):
        y = k * .19
        column(m, x + .015 * (-1) ** k, y, z, .15, .18, CHROME)
        column(m, x + .015 * (-1) ** k, y + .035, z, .154, .1, c[k % 3])


def cash(m, p, n=5, yaw=0, size=.2):
    """A fan of banknotes held at p."""
    a = Mesh()
    for k in range(n):
        b, r = Mesh(), (k - (n - 1) / 2) * min(17, 95 / n)
        block(b, 0, size * .72, .004 * k, size * .62, size * 1.25, .005, (108, 170, 104) if k % 2 else (134, 194, 122))
        block(b, 0, size * .78, .004 * k + .004, size * .26, size * .4, .004, (226, 236, 200))
        a.add(b, rot_z(r), (0, 0, 0))
    turned(m, a, *p, yaw)


def word(m, text, at, height, eye, c=(255, 178, 20), roll=0.0):
    """A spoken word as a solid thing in the room, turned toward the camera."""
    a = Mesh()
    letters(a, text, 0, 0, 0, height * 1.03, INK)
    a.verts = [(x * 1.02 + .02 * height, y - .07 * height, z - .035 * height) for x, y, z in a.verts]
    letters(a, text, 0, 0, 0, height, tuple(round(v * .8) for v in c), emit=True)
    turned(m, a, *at, math.degrees(math.atan2(eye[0] - at[0], eye[2] - at[2])), 0, roll)


def tree(m, x, y, z):
    block(m, x, y + 1, z, .197, 2, .197, WOOD)
    for k, c in enumerate([(30, 83, 70), (47, 116, 80), (76, 145, 82), (122, 170, 75)]):
        w = 1.38 - .283 * k
        block(m, x, y + 1.86 + k * .41, z, w, .56, w, paint("m7_barnboard", c))


def building(m, x, z, w, h, d, i, lit=9):
    """Town block standing at y 0. One window in `lit` is on."""
    wall = paint("brick", [(125, 73, 53), (83, 121, 129), (186, 137, 94), (137, 151, 154), (128, 87, 68)][i % 5])
    block(m, x, h / 2 - .08, z, w, h, d, wall)
    block(m, x, h, z, w + .26, .25, d + .25, IRON)
    block(m, x, h + .131, z, w - .32, .042, d - .32, CONCRETE)
    block(m, x - .21 * w, h + .61, z, 1.91, .92, 1.75, IRON)
    for level in range(int(h / 2)):
        y = 1.09 + 2 * level
        if y + .5 >= h:
            break
        for j in range(4):
            on = (i * 3 + j + level * 5) % lit == 0
            xx = x + (j - 1.5) * w * .226
            block(m, xx, y, z, w * .146, 1.02, d + .063, (240, 173, 85) if on else (41, 68, 85), emit=on and lit < 9)
            block(m, xx, y - .54, z, w * .167, .105, d + .21, (184, 176, 154))
        for j in (-1, 0, 1):
            block(m, x, y, z + j * d * .295, w + .067, 1.08, d * .15, (48, 72, 86))


def crane(m, x, z, H):
    def lattice(a, b, y):
        for d in (-.26, .26):
            for h in (0, .5):
                block(m, (a + b) * .5, y + h, z + d, b - a, .073, .076, GOLD)
            n = math.ceil((b - a) / .56)
            for k in range(n):
                p, q = a + (b - a) * k / n, a + (b - a) * (k + 1) / n
                post(m, (p, y + .5 * (k % 2), z + d), (q, y + .5 * (1 - k % 2), z + d), .047, GOLD)
    for s in (-1, 1):
        for d in (-1, 1):
            block(m, x + s * .42, H / 2, z + d * .42, .105, H, .105, GOLD)
            for k in range(int(H)):
                post(m, (x + .42 * s, k, z + d * .42), (x - .42 * s, k + 1, z + d * .42), .059, GOLD)
                block(m, x + s * .42, k, z, .084, .085, .91, ORANGE)
    lattice(x - 9, x + 2.7, H)
    block(m, x, H + 1, z, .16, 2, .16, GOLD)
    for dx in (-8, -4, 2.4):
        post(m, (x, H + 2, z), (x + dx, H + .47, z), .044, IRON)
    block(m, x + 2.06, H - .42, z, 1.15, .84, .83, IRON)
    block(m, x - .88, H - .55, z, .85, 1.1, .89, GOLD)
    block(m, x, H + 2.1, z, .18, .18, .18, RED, emit=True)


def dust(m, x, y, z, u, n=30, spread=1.2, c=(150, 150, 146)):
    """Puff of chips. u runs 0 to 1 and it is gone at 1."""
    for j in range(n):
        a, r = j * 2.4, spread * u ** .6 * ((j * .37) % 1)
        s = .07 * (1 - u) * (1 + (j % 3) * .5)
        if s > .002:
            block(m, x + r * cos(a), y + .5 * u * ((j * .61) % 1), z + r * sin(a), s, s, s, c, j * 31 + 200 * u)


# ---- the depot ------------------------------------------------------------
LAMPS = [(-1.75, -5.2), (-2.45, -2.3), (-2.32, 2.6), (1.95, -5.2), (1.95, -1.6), (1.95, 2.6)]
# Solid parts of the depot an actor must not walk through: name, centre, size.
DEPOT_SOLIDS = [("left racks", (-5.75, 2.2, .3), (1.1, 4.4, 16.6)), ("right racks", (5.75, 2.2, .3), (1.1, 4.4, 16.6)),
                ("back wall left", (-4.6, 3, -7.6), (4.4, 6, .34)), ("back wall right", (4.6, 3, -7.6), (4.4, 6, .34))]


@lru_cache(None)
def yard(night=False, cones=True):
    """Loading yard and the town behind it. cones: False when somebody drives in."""
    m, rng, iron = Mesh(), random.Random(7), STEEL["iron"]
    for i in range(-9, 10):
        for j in range(6):
            block(m, i * 4, -.11, -9.6 - j * 4, 3.98, .2, 3.98, TAR)
    for i in range(-3, 4):
        block(m, i * 2.6, .005, -12.4, .1, .012, 5.2, CREAM)
    for i in range(-14, 15):
        block(m, i * 2, .005, -19.6, 1.1, .012, .13, CREAM)
        block(m, i * 2, .1, -22.4, 1.98, .24, .5, RED if i % 2 else CREAM)
    a = Mesh()
    for q in ((0, 2, 0, 2.4, 2.5, 6.4, (226, 228, 220)), (0, .68, 0, 2.42, .16, 6.42, iron), (0, 3.28, 0, 2.46, .08, 6.46, CHROME),
              (1.215, 2.1, 0, .03, .5, 6.3, (196, 44, 36)), (-1.215, 2.1, 0, .03, .5, 6.3, (196, 44, 36))):
        block(a, *q)
    for s in (-1, 1):
        block(a, s * .6, 1.98, 3.23, 1.12, 2.34, .06, (206, 210, 206))
        block(a, s * .12, 1.62, 3.29, .05, 1.64, .05, iron)
        block(a, s * 1.0, .86, 3.24, .2, .12, .06, RED, emit=True)
        for q in (1.6, .8, -2.2):
            wheel(a, s * .98, .42, q, .42)
    letters(a, "DEPOT 7", 0, 2.7, 3.28, .34, (196, 44, 36))
    turned(m, a, -2.5, 0, -15.2, -9)
    forklift(m, 2.0, -12.6, 38)
    for k, c in ((0, (224, 84, 28)), (1, (66, 146, 152))):
        car(m, 5.2 + k * 3.6, .02, -17.4, c)
    for x, z in ((.9, -10.6), (1.5, -10.9), (-.9, -10.2)) if cones else ():
        cone(m, x, z)
    for k in range(-10, 11):
        block(m, k * 2, 1, -24, .08, 2, .08, IRON)
        for h in (.4, 1.1, 1.9):
            block(m, k * 2, h, -24, 2, .045, .045, IRON)
        if k % 2:
            tree(m, k * 2 + .6, 0, -25.4)
        else:
            block(m, k * 2, .5, -25.2, 1.7, 1, 1, paint("m7_barnboard", (71, 120, 67)))
    for k in range(-4, 5):
        building(m, k * 7.6, -33 + abs(k) % 2 * 2, 6.9, [9, 13, 7, 11, 8, 14, 9, 12, 10][k + 4], 6.4, k + 6, 3 if night else 9)
    far, pane = ((26, 38, 62), (196, 160, 96)) if night else ((110, 140, 164), (82, 114, 140))
    for k in range(-7, 8):
        h = rng.uniform(13, 25)
        block(m, k * 8 + 2, h / 2, -54, 6.6, h, 6, far)
        for j in range(2, int(h / 2)):
            block(m, k * 8 + 2, j * 2, -50.9, 5.4 if not night else 1.1, .6, .2, pane, emit=night)
    crane(m, 9, -40, 20)
    if not night:
        for k in range(8):
            for j in range(4):
                block(m, -34 + k * 9.4 + j * 1.7, 19 + 3 * sin(k * 2.1) + .5 * (j % 2), -62, 2.4, 1.3 + .5 * (j % 3), 1,
                      (246, 250, 255), emit=True)
    return pack(m)


@lru_cache(None)
def hall(night=False):
    """Warehouse interior: racks at x +-5.75, dock opening at z -7.6, ceiling at CEIL."""
    m, rng, iron = Mesh(), random.Random(18), STEEL["iron"]
    for i in range(-5, 6):
        for j in range(-7, 8):
            q = rng.randrange(-7, 8)
            block(m, i * 1.4, -.07, j * 1.2 + 1, 1.385, .14, 1.185, paint("concrete", (128 + q, 126 + q, 122 + q)))
    for s in (-1, 1):
        block(m, s * 4.25, .004, 1, .1, .008, 17, GOLD)
        block(m, s * 2.35, .004, -6.3, .08, .008, 2.2, CREAM)
    for k in range(-8, 9):
        block(m, k * .29, .005, -7.15, .16, .01, .5, GOLD if k % 2 else INK)
    for x, z, b, d in ((-2.4, -1.6, .9, .5), (-2.1, -1.35, .4, .36), (1.9, -3.7, .7, .62), (2.9, 1.5, .5, .7), (-3.3, 2.6, .8, .4)):
        block(m, x, .004, z, b, .006, d, (84, 84, 86))
        block(m, x + .1, .006, z + .05, b * .6, .006, d * .6, (66, 68, 74))
    # Rear wall in pieces, so the dock and the windows are real holes.
    for s in (-1, 1):
        block(m, s * 4.65, .55, -7.6, 4.3, 1.1, .34, PLASTER)
        block(m, s * 4.65, 1.36, -7.6, 4.3, .52, .3, BRICK)
        block(m, s * 4.65, 5.2, -7.6, 4.3, 2.0, .3, BRICK)
        for x in (2.72, 4.65, 6.6):
            block(m, s * x, 2.9, -7.6, .42, 2.6, .3, BRICK)
        for x in (3.68, 5.62):
            block(m, s * x, 2.9, -7.5, .05, 2.6, .07, IRON)
            for h in (1.66, 2.3, 2.94, 3.58, 4.16):
                block(m, s * x, h, -7.5, 1.52, .055, .07, IRON)
            for q in (-.38, .38):
                block(m, s * x + q, 2.9, -7.5, .035, 2.6, .05, IRON)
            block(m, s * x, 1.62, -7.42, 1.6, .08, .2, CREAM)
        block(m, s * 2.42, 2.1, -7.42, .24, 4.3, .26, IRON)
        block(m, s * 2.42, 1, -7.27, .2, 2, .05, GOLD)
        for k in range(6):
            block(m, s * 2.42, .2 + k * .34, -7.24, .2, .13, .02, INK, s * 24)
        block(m, s * 2.02, .5, -6.95, .17, 1, .17, GOLD)
        for h in (.3, .62, .94):
            block(m, s * 2.02, h, -6.95, .18, .1, .18, INK)
        block(m, s * 2.75, 3.7, -7.36, .2, .42, .12, INK)
        block(m, s * 2.75, 3.8, -7.28, .12, .12, .04, RED if s > 0 else (60, 60, 60), emit=s > 0)
        block(m, s * 2.75, 3.6, -7.28, .12, .12, .04, (90, 240, 120) if s < 0 else (40, 60, 46), emit=s < 0)
    block(m, 0, 5.55, -7.6, 5.1, 1.3, .3, BRICK)
    for k in range(5):
        block(m, 0, 4.12 + k * .17, -7.5, 4.6, .155, .08, paint("metal_rib", (74, 116, 128)))
    block(m, 0, 4.02, -7.48, 4.62, .07, .12, GOLD)
    block(m, 0, 5.02, -7.3, 4.9, .42, .42, IRON)
    sign(m, "DOCK 7", 0, 5.02, -7.05, 1.9, .42, (24, 70, 84), CREAM)
    for s in (-1, 1):
        block(m, s * 7.1, 3.1, 1, .24, 6.4, 17.6, BRICK)
        block(m, s * 6.95, .6, 1, .1, 1.2, 17.6, PLASTER)
        for j in range(-3, 5):
            block(m, s * 6.86, 3.1, j * 2.4, .26, 6.4, .28, IRON)
        for y, c in ((5.3, STEEL["red"]), (5.55, STEEL["grey"])):
            post(m, (s * 6.7, y, -7.4), (s * 6.7, y, 9.5), .12, c)
        for j in range(-3, 4):
            z, x = j * 2.35 + .3, s * 5.75
            for q in (-1.1, 1.1):
                for d in (-.5, .5):
                    block(m, x + d, 2.2, z + q, .09, 4.4, .09, STEEL["blue"])
                for k in range(5):
                    y = .4 + k * .8
                    post(m, (x - .5, y, z + q), (x + .5, y + .8 * (-1) ** k * .5, z + q), .04, STEEL["blue"])
            for lv in (1.45, 2.85, 4.25):
                for d in (-.5, .5):
                    block(m, x + d, lv, z, .07, .13, 2.2, STEEL["orange"])
                block(m, x, lv + .07, z, 1, .03, 2.1, PLY)
            for lv in (0, 1.54, 2.94):
                for q in (-.52, .52):
                    r = rng.random()
                    if r < .42:
                        crate(m, x, lv + .52, z + q, .92, CRATES[rng.randrange(3)])
                    elif r < .66:
                        for u in (-.24, .24):
                            barrel(m, x - s * .12 + u * .2, lv + .02, z + q + u,
                                   [(40, 104, 132), (196, 60, 34), (86, 96, 60)][rng.randrange(3)])
                    elif r < .93:
                        pallet(m, x, lv, z + q)
                        boxes(m, x, lv + .14, z + q, rng, 4)
    # Roof
    block(m, 0, CEIL + .12, 1, 14.4, .2, 17.6, paint("metal_rib", (66, 78, 92)))
    for k in range(-20, 21):
        block(m, k * .35, CEIL + .005, 1, .09, .05, 17.6, paint("metal_rib", (50, 62, 76)))
    for z in (-6, -3.9, -1.8, 3.6, 6, 8.4):
        for y in (CEIL - .1, CEIL - .72):
            block(m, 0, y, z, 14, .1, .12, iron)
        for k in range(-9, 9):
            post(m, (k * .76, CEIL - .72 + .62 * (k % 2), z), ((k + 1) * .76, CEIL - .72 + .62 * ((k + 1) % 2), z), .05, iron)
    for k in range(9):
        block(m, -2.95, 5.05, -7 + k * 2, .62, .52, 1.97, STEEL["grey"])
        block(m, -2.95, 5.05, -7 + k * 2 + .98, .7, .6, .06, IRON)
    post(m, (1.35, 5.72, -7.4), (1.35, 5.72, 9.5), .09, STEEL["red"])
    for x, z in LAMPS:
        lamp(m, x, 4.35, z, on=not night or z == -5.2)
    # Life on the walls and floor
    sign(m, "SAFETY FIRST", -4.12, 4.33, -7.42, 2.5, .44, (28, 112, 74), CREAM)
    for s, x in ((1, 3.1), (-1, -3.05)):
        block(m, x, 1.15, -7.3, .2, .5, .16, RED)
        block(m, x, 1.45, -7.3, .08, .1, .08, INK)
    for x, z in ((3.6, -6.5), (-3.4, -6.4)):
        pallet(m, x, 0, z, 8)
        boxes(m, x, .14, z, rng, 6, 1)
    barrel(m, 4.45, 0, -6.4, (196, 60, 34))
    barrel(m, -4.3, 0, -6.7, (40, 104, 132))
    for x in (2.72, -2.6):
        cone(m, x, -6.75)
    return pack(m)


@lru_cache(None)
def far_wall():
    """The wall opposite the dock, for shots that look toward +z."""
    m, a, rng = Mesh(), Mesh(), random.Random(5)
    block(a, 0, 3.1, 0, 14.4, 6.4, .3, BRICK)
    block(a, 0, .6, .18, 14.4, 1.2, .1, PLASTER)
    for x in (-4.8, -2.4, 2.4, 4.8):
        block(a, x, 3.1, .2, .3, 6.4, .2, IRON)
    block(a, 0, 1.25, .22, 1.9, 2.5, .1, STEEL["blue"])
    block(a, 0, 1.25, .28, .04, 2.5, .03, INK)
    sign(a, "EXIT", 0, 2.85, .25, 1.1, .42, (28, 112, 74), CREAM)
    vending(a, -1.75, .8, 6)
    for x, y, d, c in ((1.9, .45, .9, 0), (2.9, .45, .9, 1), (2.4, 1.3, .8, 2), (3.8, .4, .8, 0), (-3.1, .45, .9, 1), (-4.0, .4, .8, 2)):
        crate(a, x, y, .9, d, CRATES[c])
    lamp(a, 0, 3.7, 1.6)
    turned(m, a, 0, 0, 9.5, 180)
    return pack(m)


def depot(night=False, cones=True):
    """Queue the whole depot for this frame."""
    R.add_packed(far_wall())
    R.add_packed(yard(night, cones))
    R.add_packed(hall(night))
