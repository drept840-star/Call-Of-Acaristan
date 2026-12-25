"""Mission 8 Revenge - modelled props of the Route 12 toll plaza (``route12``).

Every builder returns a ``Mesh`` standing on y = 0, centred on its own x/z,
its public face toward -z (south, where the player comes from).  Shapes are
bevelled, lathed or lettered so they hold up in a close shot; the painted
surfaces are the engine's pixel textures.
"""
import math
import random
from functools import lru_cache

from engine3d import Mesh, box, prism, rot_x, rot_y, rot_z, m_mul
from engine3d.core import _orient_outward, v_cross, v_dot, v_sub
from engine3d.textures import tex
from game.tanker3d import _cyl_y as post, _ring_pts, _strut as bar

STEEL, STEEL_D = (82, 88, 96), (50, 55, 63)
CONCRETE, CONCRETE_D = (128, 125, 118), (92, 90, 84)
SIGN_G, SIGN_W = (20, 82, 52), (220, 228, 218)
ROAD_RED, ROAD_WHITE = (176, 38, 32), (214, 212, 202)
HAZ_Y, HAZ_K = (204, 156, 40), (30, 30, 32)
RUST = (92, 54, 34)
GLASS = (30, 40, 50)


def T(name, col):
    return tex(name, like=col, tint=True)


# -- shapes -------------------------------------------------------------------

def cbox(w, h, d, c, col, center=(0.0, 0.0, 0.0), top=None):
    """Box with every edge bevelled by ``c``; ``top`` recolours the lid."""
    x, y, z = w / 2.0, h / 2.0, d / 2.0
    m = Mesh()
    corner = {}
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                corner[sx, sy, sz] = ((sx * x, sy * (y - c), sz * (z - c)),
                                      (sx * (x - c), sy * y, sz * (z - c)),
                                      (sx * (x - c), sy * (y - c), sz * z))
    ring = ((-1, -1), (1, -1), (1, 1), (-1, 1))
    for s in (-1, 1):
        m.face([corner[s, a, b][0] for a, b in ring], col)
        m.face([corner[a, s, b][1] for a, b in ring], top if top and s > 0 else col)
        m.face([corner[a, b, s][2] for a, b in ring], col)
    for a in (-1, 1):
        for b in (-1, 1):
            m.face([corner[a, b, -1][0], corner[a, b, 1][0], corner[a, b, 1][1], corner[a, b, -1][1]], col)
            m.face([corner[a, -1, b][0], corner[a, 1, b][0], corner[a, 1, b][2], corner[a, -1, b][2]], col)
            m.face([corner[-1, a, b][1], corner[1, a, b][1], corner[1, a, b][2], corner[-1, a, b][2]], col)
    for tri in corner.values():
        m.face(list(tri), col)
    _orient_outward(m)
    return Mesh().add(m, t=center)


def lathe(prof, n, cols, cx=0.0, cz=0.0, y=0.0, emissive=False, top=True):
    """Turn ``prof`` [(radius, height), ...] bottom to top round the y axis.
    ``cols`` is one colour or one per segment; open ends get a cap (``top=False``
    leaves the upper one open)."""
    m = Mesh()
    ring = _ring_pts(1.0, n)
    cols = list(cols) if isinstance(cols, list) else [cols] * (len(prof) - 1)
    for k, ((r0, y0), (r1, y1)) in enumerate(zip(prof[:-1], prof[1:])):
        if abs(r0 - r1) < 1e-6 and abs(y0 - y1) < 1e-6:
            continue
        for i in range(n):
            (ax, az), (bx, bz) = ring[i], ring[(i + 1) % n]
            pts = [(cx + ax * r0, y + y0, cz + az * r0), (cx + bx * r0, y + y0, cz + bz * r0),
                   (cx + bx * r1, y + y1, cz + bz * r1), (cx + ax * r1, y + y1, cz + az * r1)]
            if r0 < 1e-6:
                pts = pts[1:]
            elif r1 < 1e-6:
                pts = pts[:3]
            mx, mz = (ax + bx) * 0.5, (az + bz) * 0.5
            want = (mx * (y1 - y0), r0 - r1, mz * (y1 - y0))
            if v_dot(v_cross(v_sub(pts[1], pts[0]), v_sub(pts[2], pts[0])), want) < 0.0:
                pts.reverse()
            m.face(pts, cols[k], 2, False, emissive)
    for (r, h), up, col in ((prof[0], -1, cols[0]), (prof[-1], 1, cols[-1])):
        if r > 1e-6 and (top or up < 0):
            pts = [(cx + a * r, y + h, cz + b * r) for a, b in ring]
            if v_cross(v_sub(pts[1], pts[0]), v_sub(pts[2], pts[0]))[1] * up < 0.0:
                pts.reverse()
            m.face(pts, col, 2, False, emissive)
    return m


@lru_cache(None)
def _glyph_rects(text):
    from cutscenes.m5decal import _rects  # lazy: the decal bake's run merger
    from ui.pixfont import PixelFont
    img = PixelFont("R7", 1).render(text, False, (255, 255, 255))
    return tuple(r[:4] for r in _rects(img, q=1)), img.get_size()


def letters(text, x, y, z, height, col, *, center=True, emissive=False, skip=()):
    """Painted pixel lettering on a south face: ``height`` is a capital's.
    ``skip`` leaves out glyph rects by index (letters that wore off)."""
    rects, (w, h) = _glyph_rects(text)
    ys = [r[1] for r in rects] + [r[3] for r in rects]
    top, tall = min(ys), max(ys) - min(ys)
    u = height / tall
    x0 = x - (w * u / 2.0 if center else 0.0)
    m = Mesh()
    for i, (ax, ay, bx, by) in enumerate(rects):
        if i in skip:
            continue
        xa, xb = x0 + ax * u, x0 + bx * u
        ya, yb = y + height / 2.0 - (by - top) * u, y + height / 2.0 - (ay - top) * u
        m.face(((xa, ya, z), (xa, yb, z), (xb, yb, z), (xb, ya, z)), col, 2, False, emissive)
    return m


def pock(x, y, z, r, seed=0, face=-1):
    """A bullet mark on a wall facing ``face`` z: pale spall round a dark hole."""
    rng = random.Random(seed)
    m = Mesh()
    for k, (rr, col) in enumerate(((r, (168, 164, 154)), (r * 0.45, (34, 32, 30)))):
        pts = [(x + math.cos(i * math.tau / 7) * rr * rng.uniform(0.7, 1.2),
                y + math.sin(i * math.tau / 7) * rr * rng.uniform(0.7, 1.2),
                z + face * (0.006 + 0.004 * k)) for i in range(7)]
        m.face(pts, col, 2, True)
    return m


# -- road furniture -----------------------------------------------------------

def jersey(length, seed=0, shot=0):
    """One precast jersey barrier along x: chamfered New Jersey profile, forklift
    slots, lifting loops, red and white ends, chips; ``shot`` = bullet marks on
    the north face."""
    rng = random.Random(seed)
    conc, dark = T("concrete", CONCRETE), T("concrete", CONCRETE_D)
    half = length / 2.0 - 0.02
    prof = [(-0.34, 0.0), (-0.34, 0.09), (-0.19, 0.32), (-0.115, 0.79), (-0.085, 0.82),
            (0.085, 0.82), (0.115, 0.79), (0.19, 0.32), (0.34, 0.09), (0.34, 0.0)]
    m = Mesh()
    for (za, ya), (zb, yb) in zip(prof[:-1], prof[1:]):
        for i in range(3):
            xa, xb = -half + i * 2 * half / 3.0, -half + (i + 1) * 2 * half / 3.0
            tone = dark if ya < 0.05 or yb < 0.05 else conc
            pts = [(xa, ya, za), (xa, yb, zb), (xb, yb, zb), (xb, ya, za)]
            nrm = v_cross(v_sub(pts[1], pts[0]), v_sub(pts[2], pts[0]))
            if v_dot(nrm, (0.0, 0.01 + zb - za, ya - yb if za < 0 else ya - yb)) < 0.0:
                pts.reverse()
            m.face(pts, tone, 2, True)
    for s in (-1, 1):
        m.face([(s * half, y, z) for z, y in prof], dark, 2, True)
        # scotchlite end stripes, worn
        for k in range(3):
            xa = s * (half - 0.10 - k * 0.24)
            for face in (-1, 1):
                pts = [(xa, 0.36, face * 0.186), (xa - s * 0.12, 0.36, face * 0.186),
                       (xa - s * 0.12 - s * 0.10, 0.74, face * 0.126), (xa - s * 0.10, 0.74, face * 0.126)]
                m.face(pts, ROAD_RED if k % 2 == 0 else ROAD_WHITE, 2, True)
    for sx in (-0.30, 0.30):
        x = sx * length
        for face in (-1, 1):
            m.add(box(0.34, 0.10, 0.02, (20, 20, 22), center=(x, 0.055, face * 0.342)))
        # lifting loop
        m.add(bar((x - 0.07, 0.81, 0.0), (x - 0.05, 0.90, 0.0), 0.018, col=RUST))
        m.add(bar((x + 0.07, 0.81, 0.0), (x + 0.05, 0.90, 0.0), 0.018, col=RUST))
        m.add(bar((x - 0.055, 0.90, 0.0), (x + 0.055, 0.90, 0.0), 0.018, col=RUST))
    for _ in range(3):                                 # broken top edge, rebar showing
        x, face = rng.uniform(-half * 0.85, half * 0.85), rng.choice((-1, 1))
        w = rng.uniform(0.08, 0.22)
        m.face([(x - w, 0.826, face * 0.03), (x + w, 0.826, face * 0.03), (x + w * 0.6, 0.70, face * 0.135),
                (x - w * 0.4, 0.66, face * 0.140)], (74, 70, 64), 2, True)
        m.add(bar((x - w * 0.7, 0.775, face * 0.128), (x + w * 0.7, 0.768, face * 0.128), 0.014, col=RUST))
    for i in range(shot):
        y = rng.uniform(0.40, 0.74)
        m.add(pock(rng.uniform(-half * 0.8, half * 0.8), y, 0.115 + (0.79 - y) * 0.16, rng.uniform(0.035, 0.06),
                   seed * 31 + i, face=1))
    return m


def cone(down=False):
    """Traffic cone: square rubber foot, two reflective collars."""
    o, w = (206, 84, 30), (222, 220, 210)
    m = cbox(0.40, 0.045, 0.40, 0.012, (34, 32, 32), center=(0, 0.0225, 0))
    m.add(lathe([(0.145, 0.045), (0.112, 0.22), (0.090, 0.34), (0.068, 0.46), (0.050, 0.55), (0.030, 0.68), (0.022, 0.70)],
                10, [o, w, o, w, o, (40, 36, 34)]))
    if down:
        return Mesh().add(m, rot_z(-101.0), (0.0, 0.17, 0.0))
    return m


def sandbag(seed):
    """One filled bag, short and fat: sagging belly, flat seam, tied neck."""
    rng = random.Random(seed)
    k = rng.randint(-14, 10)
    c, seam = T("stucco", (142 + k, 134 + k, 112 + k)), (104 + k, 96 + k, 78 + k)
    m = Mesh()
    prof = ((-0.235, 0.050, 0.10), (-0.19, 0.085, 0.155), (-0.06, 0.102, 0.18), (0.08, 0.104, 0.18), (0.19, 0.085, 0.155), (0.235, 0.045, 0.10))
    rings = []
    for x, h, d in prof:
        h, d = h * rng.uniform(0.92, 1.06), d * rng.uniform(0.94, 1.05)
        rings.append([(x, -h * 0.80, -d * 0.72), (x, -h * 0.80, d * 0.72), (x, 0.0, d), (x, h * 0.86, d * 0.62), (x, h * 0.86, -d * 0.62), (x, 0.0, -d)])
    for p, q in zip(rings[:-1], rings[1:]):
        for i in range(6):
            j = (i + 1) % 6
            m.face([p[i], p[j], q[j], q[i]], c, 2, True)
    m.face(rings[0], seam, 2, True)
    m.face(rings[-1], seam, 2, True)
    m.add(box(0.05, 0.05, 0.11, seam, center=(0.255, 0.01, 0.0)))
    return m


def sandbag_wall(length, rows=5, seed=0):
    """Bags in running bond, the ends turned as headers, every one sagging."""
    rng = random.Random(seed)
    m = Mesh()
    for row in range(rows):
        wide = 0.17 if row < rows - 2 else 0.0
        for deep in ((-wide, wide) if wide else (0.0,)):
            x, end = -length / 2 + 0.05 * row + (0.24 if row % 2 else 0.0), length / 2 - 0.05 * row
            while x + 0.30 < end:
                m.add(sandbag(rng.randrange(1 << 20)), m_mul(rot_y(rng.uniform(-9, 9)), rot_z(rng.uniform(-4, 4))),
                      (x + 0.24, 0.085 + row * 0.158 + rng.uniform(-0.008, 0.008), deep + rng.uniform(-0.03, 0.03)))
                x += 0.445
            if row % 2 and deep <= 0.0:
                m.add(sandbag(rng.randrange(1 << 20)), rot_y(90 + rng.uniform(-8, 8)), (-length / 2 + 0.10, 0.085 + row * 0.158, 0.0))
    return m


def lamp_post(side, on=True):
    """9 m cobra-head street lamp; the arm reaches toward ``-side`` x."""
    s, d = T("steel", STEEL), T("steel", STEEL_D)
    m = lathe([(0.30, 0.0), (0.30, 0.05), (0.17, 0.07), (0.17, 0.9), (0.125, 0.95), (0.075, 8.4)], 8, [d, d, d, d, s])
    for a in range(4):
        m.add(post(math.cos(a * math.pi / 2 + 0.78) * 0.24, math.sin(a * math.pi / 2 + 0.78) * 0.24, 0.022, 0.05, 0.10,
                   (120, 116, 108), 6))
    m.add(box(0.17, 0.46, 0.012, (36, 40, 46), center=(0.0, 0.52, -0.172)))
    arm = [(0.0, 8.35), (-0.30 * side, 8.82), (-0.95 * side, 9.06), (-1.75 * side, 9.12)]
    for (xa, ya), (xb, yb) in zip(arm[:-1], arm[1:]):
        m.add(bar((xa, ya, 0), (xb, yb, 0), 0.10, col=s))
    hx = -2.12 * side
    m.add(cbox(0.86, 0.15, 0.30, 0.05, d, center=(hx, 9.14, 0)))
    m.add(box(0.62, 0.05, 0.20, (255, 214, 148) if on else (112, 112, 106), center=(hx - 0.04 * side, 9.045, 0), emissive=on))
    return m


def guardrail(length, bent=0.0, ends=(False, False)):
    """W-beam crash barrier along z, its face toward -x; ``bent`` pushes the
    middle outward (metres), ``ends`` closes the -z / +z end with a flared
    plate."""
    s, d = T("steel", (132, 136, 138)), T("steel", STEEL_D)
    w = [(0.0, 0.50), (-0.075, 0.545), (-0.075, 0.60), (-0.01, 0.645), (-0.075, 0.69), (-0.075, 0.745), (0.0, 0.79)]
    m = Mesh()
    n = max(2, int(round(length / 2.0)))
    push = lambda i: bent * math.sin(math.pi * i / n) ** 2
    for i in range(n):
        za, zb = -length / 2 + i * length / n, -length / 2 + (i + 1) * length / n
        pa, pb = push(i), push(i + 1)
        for (xa, ya), (xb, yb) in zip(w[:-1], w[1:]):
            m.face([(xa + pa, ya - pa * 0.25, za), (xb + pa, yb - pa * 0.25, za),
                    (xb + pb, yb - pb * 0.25, zb), (xa + pb, ya - pb * 0.25, zb)], s, 2, True)
        m.add(box(0.10, 0.84, 0.14, d, center=(0.10 + pa, 0.42 - pa * 0.2, za)))
        m.add(box(0.09, 0.26, 0.12, d, center=(0.015 + pa, 0.645 - pa * 0.25, za)))
        m.add(box(0.012, 0.07, 0.07, (190, 46, 34) if i % 2 else (222, 214, 190),
                  center=(-0.082 + pa, 0.717 - pa * 0.25, za)))
    for sz, on in zip((-1, 1), ends):
        if on:
            if sz > 0:
                m.add(box(0.10, 0.84, 0.14, d, center=(0.10, 0.42, length / 2)))
                m.add(box(0.09, 0.26, 0.12, d, center=(0.015, 0.645, length / 2)))
            m.add(cbox(0.09, 0.36, 0.34, 0.03, s, center=(-0.035, 0.645, sz * (length / 2 + 0.16))))
            m.add(box(0.012, 0.26, 0.10, (214, 172, 40), center=(-0.088, 0.645, sz * (length / 2 + 0.18))))
    return m


# -- toll plaza ---------------------------------------------------------------

def booth(number, dark=False):
    """Toll booth on its island: glazed on four sides, someone's desk inside."""
    wall, band = T("stucco", (150, 144, 132)), T("metal_rib", (118, 38, 32))
    frame, roof = T("steel", (62, 66, 72)), T("metal_rib", (96, 40, 34))
    w, d, sill, head = 1.34, 2.60, 1.12, 2.22
    m = Mesh()
    m.add(cbox(w + 0.10, 0.14, d + 0.10, 0.03, T("concrete", CONCRETE_D), center=(0, 0.07, 0)))
    for z in (-d / 2 + 0.04, d / 2 - 0.04):
        m.add(box(w, sill - 0.14, 0.08, wall, center=(0, (sill + 0.14) / 2, z)))
        m.add(box(w, 0.20, 0.09, band, center=(0, sill - 0.17, z)))
    for x in (-w / 2 + 0.04, w / 2 - 0.04):
        m.add(box(0.08, sill - 0.14, d - 0.1, wall, center=(x, (sill + 0.14) / 2, 0)))
        m.add(box(0.09, 0.20, d - 0.1, band, center=(x, sill - 0.17, 0)))
    for sx in (-1, 1):
        for sz in (-1, 1):
            m.add(box(0.09, head - sill, 0.09, frame, center=(sx * (w / 2 - 0.045), (head + sill) / 2, sz * (d / 2 - 0.045))))
        m.add(box(0.06, head - sill, 0.05, frame, center=(sx * (w / 2 - 0.03), (head + sill) / 2, 0.25)))
        m.add(cbox(0.24, 0.05, 0.72, 0.012, frame, center=(sx * (w / 2 + 0.07), sill + 0.03, -0.45)))   # pay shelf
        m.add(box(0.16, 0.012, 0.22, (150, 152, 150), center=(sx * (w / 2 + 0.08), sill + 0.062, -0.45)))
    m.add(box(0.05, head - sill, 0.05, frame, center=(0, (head + sill) / 2, -d / 2 + 0.03)))
    for y in (sill, head):
        m.add(box(w + 0.02, 0.06, 0.10, frame, center=(0, y, -d / 2 + 0.04)))
        m.add(box(w + 0.02, 0.06, 0.10, frame, center=(0, y, d / 2 - 0.04)))
        for x in (-w / 2 + 0.04, w / 2 - 0.04):
            m.add(box(0.10, 0.06, d, frame, center=(x, y, 0)))
    # inside: back panel, desk, till, lamp, chair back, a calendar still on the wrong day
    lit = (34, 38, 42) if dark else (206, 184, 132)
    m.add(box(w - 0.18, 0.02, d - 0.18, lit, center=(0, head - 0.05, 0), emissive=not dark))
    m.add(box(w - 0.18, 0.04, d - 0.2, (40, 38, 36), center=(0, 0.62, 0)))
    m.add(box(w - 0.18, 0.44, 0.26, T("m7_plank", (86, 66, 46)), center=(0, sill + 0.24, d / 2 - 0.22)))      # shelf of ledgers
    for i in range(7):
        m.add(box(0.09, 0.27, 0.18, ((112, 40, 34), (52, 70, 92), (150, 134, 98))[i * 2 % 3],
                  center=(-0.42 + i * 0.125, sill + 0.59, d / 2 - 0.22)))
    m.add(box(w - 0.24, 0.05, 0.62, (92, 70, 48), center=(0, 1.02, -0.72)))
    m.add(cbox(0.34, 0.26, 0.30, 0.04, (58, 60, 62), center=(-0.26, 1.17, -0.66)))
    m.add(box(0.24, 0.15, 0.01, (24, 40, 34) if dark else (92, 190, 140), center=(-0.26, 1.20, -0.815), emissive=not dark))
    m.add(cbox(0.42, 0.56, 0.08, 0.03, (52, 34, 30), center=(0.22, 1.36, 0.36)))
    m.add(box(0.26, 0.34, 0.012, (208, 202, 184), center=(0.44, 1.95, d / 2 - 0.10)))
    m.add(box(0.26, 0.09, 0.014, (168, 40, 34), center=(0.44, 2.08, d / 2 - 0.105)))
    if dark:                                           # glass gone, shards on the sill
        for i, x in enumerate((-0.5, -0.18, 0.12, 0.44)):
            h = (0.30, 0.14, 0.40, 0.20)[i]
            m.face([(x - 0.13, sill + 0.03, -d / 2 + 0.03), (x + 0.12, sill + 0.03, -d / 2 + 0.03),
                    (x + 0.02, sill + 0.03 + h, -d / 2 + 0.03)], (92, 112, 118), 2, True)
    m.add(cbox(w + 0.46, 0.13, d + 0.50, 0.035, roof, center=(0, 2.36, 0)))
    m.add(box(w + 0.30, 0.07, d + 0.34, frame, center=(0, 2.265, 0)))
    m.add(cbox(0.62, 0.36, 0.44, 0.03, T("steel", (126, 128, 124)), center=(0.1, 2.60, 0.6)))         # air conditioner
    m.add(lathe([(0.13, 0.0), (0.13, 0.02)], 10, (30, 32, 36), 0.1, 0.6, 2.78))
    m.add(box(0.46, 0.46, 0.05, SIGN_G, center=(0, 2.68, -d / 2 - 0.16)))
    m.add(letters(str(number), 0.0, 2.68, -d / 2 - 0.19, 0.30, SIGN_W))
    return m


def boom(angle, length=5.4, snapped=None):
    """Barrier machine and its arm (local +x), raised ``angle`` degrees.
    ``snapped`` breaks the arm off at that many metres; the rest lies on the road."""
    m = Mesh()
    body = T("steel", (186, 142, 52))
    m.add(cbox(0.42, 0.10, 0.42, 0.02, T("concrete", CONCRETE_D), center=(0, 0.05, 0)))
    m.add(cbox(0.36, 0.98, 0.34, 0.035, body, center=(0, 0.59, 0), top=T("steel", (60, 62, 66))))
    m.add(box(0.27, 0.62, 0.012, (156, 118, 42), center=(0, 0.56, -0.176)))
    m.add(box(0.03, 0.10, 0.02, (36, 36, 38), center=(0.10, 0.60, -0.186)))
    m.add(box(0.16, 0.10, 0.013, (24, 24, 26), center=(-0.02, 0.93, -0.178)))
    m.add(lathe([(0.06, 0.0), (0.06, 0.09), (0.0, 0.12)], 8, (196, 60, 34), 0, 0, 1.08))
    r = rot_z(angle)
    arm = Mesh()
    arm.add(cbox(0.52, 0.17, 0.09, 0.02, (44, 46, 50), center=(-0.30, 0, -0.21)))
    n = int(length / 0.45)
    stop = n if snapped is None else int(snapped / 0.45)
    for i in range(stop):
        arm.add(cbox(0.45, 0.11 - 0.004 * i, 0.05, 0.012, ROAD_RED if i % 2 == 0 else ROAD_WHITE,
                     center=(0.15 + 0.45 * i, 0, -0.21)))
    m.add(arm, r, (0, 0.95, 0))
    if snapped is not None:
        rest = Mesh()
        for i in range(stop, n):
            rest.add(cbox(0.45, 0.05, 0.10, 0.012, ROAD_RED if i % 2 == 0 else ROAD_WHITE, center=(0.45 * (i - stop), 0, 0)))
        m.add(rest, rot_y(38.0), (stop * 0.45 + 0.3, 0.03, 1.1))
    return m


def lane_light(go):
    """Lane signal hung under the canopy: green arrow or red cross in lamps."""
    m = cbox(0.86, 0.86, 0.16, 0.04, (26, 28, 32))
    m.add(box(0.98, 0.05, 0.30, (32, 34, 38), center=(0, 0.45, -0.10)))
    on = (("..X..", "..X..", "X.X.X", ".XXX.", "..X..") if go else ("X...X", ".X.X.", "..X..", ".X.X.", "X...X"))
    col = (96, 236, 130) if go else (236, 52, 40)
    for r_, row in enumerate(on):
        for c_, ch in enumerate(row):
            m.add(box(0.10, 0.10, 0.02, col if ch == "X" else (44, 46, 50),
                      center=((c_ - 2) * 0.145, (2 - r_) * 0.145, -0.09), emissive=ch == "X"))
    for i in range(5):                          # louvres and a reflective frame on its back
        m.add(box(0.52, 0.045, 0.03, T("steel", (92, 100, 112)), center=(0.0, -0.22 + 0.11 * i, 0.092)))
    for side in (-1, 1):
        m.add(box(0.80, 0.045, 0.02, (206, 170, 46), center=(0.0, 0.385 * side, 0.088)))
        m.add(box(0.045, 0.80, 0.02, (206, 170, 46), center=(0.385 * side, 0.0, 0.088)))
    return m


def canopy(length, depth, y):
    """Plaza roof with a lettered red fascia, gutter, soffit tubes and round columns."""
    red, soffit = T("metal_rib", (150, 40, 34)), T("concrete", (112, 110, 104))
    trim, steel = T("steel", (196, 190, 176)), T("steel", STEEL_D)
    m = Mesh()
    m.add(box(length, 0.78, depth, red, center=(0, y + 0.45, 0), seg=3.2, cols={"bottom": soffit, "top": T("metal_rib", (92, 94, 96))}))
    for z in (-depth / 2 - 0.03, depth / 2 + 0.03):
        m.add(box(length + 0.12, 0.09, 0.08, trim, center=(0, y + 0.86, z), seg=4.0))
        m.add(box(length + 0.12, 0.07, 0.08, trim, center=(0, y + 0.07, z), seg=4.0))
    for z in (-2.4, 2.4):
        for i in range(-5, 6):
            x = i * 2.55
            dead = (i * 7 + int(z)) % 6 == 0
            m.add(box(1.30, 0.07, 0.24, (60, 62, 64), center=(x, y + 0.03, z)))
            m.add(box(1.18, 0.03, 0.12, (72, 74, 74) if dead else (255, 228, 176), center=(x, y - 0.02, z), emissive=not dead))
    f = -depth / 2 - 0.012
    m.add(box(9.4, 0.66, 0.03, (24, 26, 30), center=(-1.0, y + 0.47, f)))
    m.add(letters("ROUTE 12", -3.1, y + 0.47, f - 0.02, 0.42, (232, 224, 200), emissive=True))
    m.add(letters("T", 0.55, y + 0.47, f - 0.02, 0.42, (232, 224, 200), emissive=True))
    m.add(letters("LL", 1.98, y + 0.47, f - 0.02, 0.42, (232, 224, 200), emissive=True))
    drop = letters("O", 0.0, 0.0, 0.0, 0.46, (196, 186, 160))     # the O hangs by one screw
    m.add(drop, rot_z(-38.0), (1.26, y + 0.02, f - 0.06))
    m.add(bar((1.10, y + 0.60, f - 0.03), (1.20, y + 0.22, f - 0.05), 0.02, col=(120, 114, 100)))
    for x in (-length / 2 + 0.2, length / 2 - 0.2):
        m.add(bar((x, y + 0.1, depth / 2 + 0.06), (x, 0.1, depth / 2 + 0.06), 0.09, col=steel))
    return m


def canopy_column(h):
    conc = T("concrete", CONCRETE_D)
    m = lathe([(0.36, 0.0), (0.36, 0.10), (0.27, 0.16), (0.27, h - 0.35), (0.44, h)], 10, conc)
    for k in range(4):
        m.add(lathe([(0.277, 0.0), (0.277, 0.24)], 10, HAZ_Y if k % 2 == 0 else HAZ_K, 0, 0, 0.30 + 0.24 * k))
    return m


def price_board():
    """The Ministry's price list.  Tankers stopped being welcome on Day 1."""
    m = Mesh()
    for x in (-0.82, 0.82):
        m.add(post(x, 0.04, 0.045, 0.0, 2.75, T("steel", STEEL), 8))
    m.add(cbox(2.0, 1.55, 0.09, 0.025, (218, 214, 200), center=(0, 1.95, 0)))
    m.add(box(1.90, 0.34, 0.012, SIGN_G, center=(0, 2.50, -0.05)))
    m.add(letters("TOLL", 0, 2.50, -0.06, 0.19, SIGN_W))
    for i, (a, b) in enumerate((("CAR", "5"), ("TRUCK", "12"), ("TANKER", "NO"))):
        y = 2.13 - i * 0.29
        m.add(letters(a, -0.84, y, -0.05, 0.15, (32, 34, 36), center=False))
        m.add(letters(b, 0.62, y, -0.05, 0.15, (170, 34, 30) if b == "NO" else (32, 34, 36)))
        m.add(box(1.78, 0.012, 0.006, (150, 146, 134), center=(0, y - 0.145, -0.047)))
    return m


def notice_board():
    """State reassurance, shot twice."""
    m = Mesh()
    for x in (-1.25, 1.25):
        m.add(box(0.12, 2.5, 0.12, T("m7_plank", (92, 74, 54)), center=(x, 1.25, 0.06)))
    m.add(cbox(3.1, 1.36, 0.07, 0.02, (214, 206, 184), center=(0, 1.78, 0)))
    m.add(box(3.0, 0.10, 0.012, ROAD_RED, center=(0, 2.37, -0.04)))
    m.add(letters("ROUTE 12 IS SAFE", 0, 2.08, -0.042, 0.20, (34, 36, 40)))
    m.add(letters("IT HAS ALWAYS BEEN SAFE", 0, 1.76, -0.042, 0.13, (34, 36, 40)))
    m.add(letters("MINISTRY OF ROADS", 0, 1.36, -0.042, 0.10, (120, 40, 34)))
    m.add(pock(0.62, 2.14, -0.036, 0.055, 5))
    m.add(pock(-0.98, 1.60, -0.036, 0.05, 6))
    return m


# -- what grows and what burned ------------------------------------------------

def blob(cx, cy, cz, rx, ry, rng, col, n=7):
    """A lump of foliage: rings pushed in and out, shaded face by face."""
    m = Mesh()
    rings = []
    for v, k in ((-0.72, 0.62), (-0.15, 1.0), (0.42, 0.84), (0.82, 0.42)):
        turn = rng.uniform(0, 1)
        rings.append([(cx + math.cos((i + turn) * math.tau / n) * rx * k * rng.uniform(0.80, 1.16), cy + ry * (v + rng.uniform(-0.10, 0.10)),
                       cz + math.sin((i + turn) * math.tau / n) * rx * k * rng.uniform(0.80, 1.16)) for i in range(n)])
    shade = lambda y: T("m7_leaf", tuple(max(0, int(c * (0.80 + 0.26 * (y - cy) / ry + rng.uniform(-0.07, 0.07)))) for c in col))
    for a, b in zip(rings[:-1], rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            m.face([a[i], b[i], b[j], a[j]], shade((a[i][1] + b[i][1]) / 2), 2, True)
    top, foot = (cx, cy + ry, cz), (cx, cy - ry * 0.95, cz)
    for i in range(n):
        j = (i + 1) % n
        m.face([rings[-1][i], top, rings[-1][j]], shade(top[1]), 2, True)
        m.face([rings[0][j], foot, rings[0][i]], shade(foot[1]), 2, True)
    return m


def poplar(seed, h):
    """Lombardy poplar: one tall ragged flame of leaves on a short trunk."""
    rng = random.Random(seed)
    col = rng.choice(((62, 78, 44), (70, 82, 42), (84, 82, 42)))
    m = lathe([(0.26, 0.0), (0.16, h * 0.18)], 6, T("m7_bark", (78, 64, 50)))
    n, rings = 7, []
    for i in range(11):
        v = i / 10.0
        r = h * 0.092 * (math.sin(math.pi * min(1.0, 0.10 + v * 0.94) ** 0.72)) ** 0.8
        turn = i * 0.45
        rings.append([(math.cos((j + turn) * math.tau / n) * r * rng.uniform(0.72, 1.24), h * (0.11 + 0.86 * v) + rng.uniform(-0.03, 0.03) * h,
                       math.sin((j + turn) * math.tau / n) * r * rng.uniform(0.72, 1.24)) for j in range(n)])
    shade = lambda v: T("m7_leaf", tuple(int(c * (0.78 + 0.34 * v + rng.uniform(-0.10, 0.10))) for c in col))
    for i, (a, b) in enumerate(zip(rings[:-1], rings[1:])):
        for j in range(n):
            k = (j + 1) % n
            m.face([a[j], b[j], b[k]], shade(i / 10.0), 2, True)
            m.face([a[j], b[k], a[k]], shade(i / 10.0), 2, True)
    for j in range(n):
        k = (j + 1) % n
        m.face([rings[0][k], (0.0, h * 0.07, 0.0), rings[0][j]], shade(0.0), 2, True)
        m.face([rings[-1][j], (0.0, h, 0.0), rings[-1][k]], shade(1.0), 2, True)
    return m


def ridge(seed, length, h, side):
    """A run of worn hills along z: broken crest, three folds of slope.  Only
    the slopes facing the road exist; ``side`` says where the hills stand."""
    rng = random.Random(seed)
    m = Mesh()
    n = max(4, int(length / 11.0))
    crest = [h * (0.55 + 0.45 * math.sin(i * 0.9 + seed) * math.sin(i * 0.37 + seed * 2.0)) * rng.uniform(0.82, 1.12) for i in range(n + 1)]
    crest[0] = crest[n] = -4.0                  # both ends dive under the plain
    crest[1] *= 0.55
    crest[n - 1] *= 0.55
    rows = []
    for k, (x, share) in enumerate(((-34.0, 0.0), (-21.0, 0.34), (-9.0, 0.74), (0.0, 1.0), (10.0, 0.70), (22.0, 0.30), (34.0, 0.0))):
        rows.append([(x + rng.uniform(-3.5, 3.5), crest[i] * share * (rng.uniform(0.85, 1.15) if 0 < k < 6 else 1.0) - (4.0 if k in (0, 6) else 0.0),
                      -length / 2 + length * i / n) for i in range(n + 1)])
    for a, b in list(zip(rows[:-1], rows[1:]))[slice(0, 3) if side > 0 else slice(3, 6)]:
        for i in range(n):
            v = rng.randint(-6, 6)
            c = T("stucco", (76 + v, 82 + v, 66 + v))
            m.face([a[i], a[i + 1], b[i + 1]], c, 2, True)
            m.face([a[i], b[i + 1], b[i]], c, 2, True)
    return m


def broadleaf(seed, h=5.5):
    """Roadside walnut or lime: forked trunk, five uneven crowns."""
    rng = random.Random(seed)
    col = rng.choice(((66, 80, 46), (74, 82, 44), (96, 84, 42), (58, 74, 46)))
    bark = T("m7_bark", (74, 60, 48))
    m = lathe([(0.34, 0.0), (0.20, 0.25), (0.16, h * 0.36)], 6, bark)
    for i in range(4):
        a = i * math.tau / 4 + rng.uniform(-0.5, 0.5)
        d, y = h * rng.uniform(0.16, 0.25), h * rng.uniform(0.52, 0.72)
        m.add(bar((0, h * 0.33, 0), (math.cos(a) * d, y, math.sin(a) * d), 0.11, col=bark))
        m.add(blob(math.cos(a) * d, y, math.sin(a) * d, h * rng.uniform(0.17, 0.24), h * rng.uniform(0.13, 0.19), rng, col))
    m.add(blob(rng.uniform(-0.2, 0.2), h * 0.80, rng.uniform(-0.2, 0.2), h * 0.21, h * 0.18, rng, col))
    return m


def hedge(x, z0, z1, seed):
    """Overgrown field hedge along z, no two bushes the same size."""
    rng = random.Random(seed)
    m = Mesh()
    z = z0
    while z < z1:
        r = rng.uniform(0.75, 1.45)
        if rng.random() < 0.90:
            y = rng.uniform(0.55, 0.95)
            m.add(blob(x + rng.uniform(-0.4, 0.4), y, z, r, y + rng.uniform(0.1, 0.5), rng, rng.choice(((56, 70, 42), (64, 74, 42), (82, 76, 42))), n=6))
        z += r * 1.25
    return m


def grass(seed, n=36, spread=1.4):
    """Dead grass: a few tight clumps, tallest in the middle, all leaning one way."""
    rng = random.Random(seed)
    m = Mesh()
    spots = [(rng.uniform(-spread, spread), rng.uniform(-spread, spread), rng.uniform(0.16, 0.34)) for _ in range(4)]
    wind = rng.uniform(0.02, 0.12)
    for i in range(n):
        cx, cz, r = spots[i % 4]
        a, d = rng.uniform(0, math.tau), rng.random() * r
        x, z, h, f = cx + math.cos(a) * d, cz + math.sin(a) * d, rng.uniform(0.18, 0.34) * (1.7 - d / r), rng.uniform(0, math.tau)
        dx, dz = math.cos(f) * 0.024, math.sin(f) * 0.024
        m.face([(x - dx, 0, z - dz), (x + math.cos(a) * d * 0.5 + wind, h, z + math.sin(a) * d * 0.5), (x + dx, 0, z + dz)],
               rng.choice(((116, 104, 66), (94, 92, 56), (134, 118, 76), (82, 86, 52))), 2, True)
    return m


@lru_cache(None)
def _car_faces():
    from game.render3d_bridge import load_mesh_asset  # lazy: asset registry
    verts, faces = load_mesh_asset("car_m2")
    return [(-z * 1.45, y * 1.45, x * 1.45) for x, y, z in verts], [(tuple(f[0]), tuple(f[1]), f[2] if len(f) > 2 else 0) for f in faces]


def _is_glass(verts, idx, col):
    return col[2] > col[0] * 1.55 and min(verts[i][1] for i in idx) > 0.98


def car(col, seed=0):
    """An abandoned saloon, nose +z: dusty paint, lights long dead."""
    verts, faces = _car_faces()
    m = Mesh()
    m.verts = list(verts)
    base = 145.0
    for idx, c, grp in faces:
        if grp == 3:
            k = sum(c) / 3.0 / (base * 0.87)
            low = min(verts[i][1] for i in idx)
            dust = 0.30 if low < 0.75 else 0.12
            c = T("steel", tuple(int((v * k) * (1 - dust) + d * dust) for v, d in zip(col, (120, 108, 92))))
        elif grp == 1:
            c = (150, 146, 128)
        elif grp == 2:
            c = (92, 30, 30)
        elif _is_glass(verts, idx, c):
            c = (44, 52, 60)
        elif min(c) > 150:
            c = tuple(int(v * 0.66) for v in c)
        m.faces.append((idx, c, 2, True, False))
    return m


def wreck(seed=0):
    """The same saloon after the fire: a cage of pillars, bare seat springs,
    the bonnet sprung open, sitting on its rims."""
    verts, faces = _car_faces()
    rng = random.Random(seed)
    m = Mesh()
    m.verts = [(x, max(0.0, y - 0.13), z) for x, y, z in verts]
    soot, scale, rust, ash = T("scorch", (40, 36, 34)), T("rust", (74, 52, 42)), T("rust", (96, 60, 42)), T("rust", (70, 64, 60))
    panel = {}
    for idx, c, grp in faces:
        ys = [verts[i][1] for i in idx]
        if _is_glass(verts, idx, c) or (grp == 3 and 1.59 < max(ys) and min(ys) < 1.59):
            continue                                            # glass gone, and the solid cabin behind it
        if grp == 3:
            nx, ny, nz = v_cross(v_sub(verts[idx[1]], verts[idx[0]]), v_sub(verts[idx[2]], verts[idx[0]]))
            big = max(abs(nx), abs(ny), abs(nz)) or 1.0
            key = (round(nx / big), round(ny / big), round(nz / big), min(ys) > 1.5, sum(verts[i][2] for i in idx) > 0)
            c = panel.setdefault(key, rng.choice((scale, rust, ash, scale, soot)))
        elif min(c) > 120 or grp in (1, 2):
            c = (58, 48, 42)
        else:
            c = (24, 22, 22)
        m.faces.append((idx, c, 2, True, False))
    for s in (-1, 1):
        for (za, ya), (zb, yb) in (((0.39, 1.455), (0.97, 0.82)), ((-0.14, 1.46), (-0.14, 0.82)), ((-0.60, 1.455), (-1.14, 0.82))):
            m.add(bar((s * 0.625, ya, za), (s * 0.69, yb, zb), 0.075, 0.06, col=rng.choice((scale, soot, rust))))
    m.add(box(1.36, 0.035, 1.07, rng.choice((scale, soot)), center=(0, 1.458, -0.105)))
    m.add(box(1.30, 0.012, 2.0, (15, 14, 14), center=(0, 0.835, -0.08)))
    for x, z in ((-0.33, 0.24), (0.33, 0.24), (-0.33, -0.58), (0.33, -0.58)):              # what is left of the seats
        for i in range(5):
            m.add(bar((x - 0.20 + i * 0.10, 0.84, z), (x - 0.20 + i * 0.10, 1.20, z - 0.15), 0.016, col=(96, 66, 46)))
        for y in (0.98, 1.10, 1.20):
            m.add(bar((x - 0.22, y, z - 0.15 * (y - 0.84) / 0.36), (x + 0.22, y, z - 0.15 * (y - 0.84) / 0.36), 0.016, col=(96, 66, 46)))
    m.add(Mesh().add(lathe([(0.15, 0.0), (0.16, 0.012), (0.15, 0.024)], 10, (30, 28, 28)), rot_x(-62.0), (-0.33, 1.00, 0.62)))
    m.add(cbox(1.24, 0.04, 1.02, 0.012, rng.choice((scale, rust))), m_mul(rot_x(-34.0), rot_z(5.0)), (0.0, 1.06, 1.24))
    m.add(cbox(0.74, 0.30, 0.62, 0.05, (40, 36, 34), center=(0, 0.60, 1.36)))
    m.add(debris(seed + 7, 7, 1.5))
    return m


# -- the gantry ---------------------------------------------------------------

def tower(h, wide=1.1, deep=1.3):
    """Lattice leg: four angle posts, X bracing, a bolted foot on concrete."""
    s, d = T("steel", STEEL), T("steel", STEEL_D)
    m = cbox(wide + 0.8, 0.42, deep + 0.8, 0.08, T("concrete", CONCRETE_D), center=(0, 0.21, 0))
    x, z = wide / 2, deep / 2
    for sx in (-1, 1):
        for sz in (-1, 1):
            m.add(box(0.15, h - 0.4, 0.04, s, center=(sx * x, 0.4 + (h - 0.4) / 2, sz * (z + 0.055))))
            m.add(box(0.04, h - 0.4, 0.15, s, center=(sx * (x + 0.055), 0.4 + (h - 0.4) / 2, sz * z)))
            m.add(box(0.34, 0.05, 0.34, d, center=(sx * x, 0.445, sz * z)))
            for bx, bz in ((-0.11, -0.11), (0.11, 0.11)):
                m.add(post(sx * x + bx, sz * z + bz, 0.026, 0.47, 0.54, (118, 112, 100), 6))
    n = 5
    for k in range(n):
        ya, yb = 0.5 + k * (h - 0.6) / n, 0.5 + (k + 1) * (h - 0.6) / n
        flip = k % 2
        for sz in (-1, 1):
            a, b = (-x, x) if flip else (x, -x)
            m.add(bar((a, ya, sz * z), (b, yb, sz * z), 0.06, col=d))
            m.add(bar((-x, yb, sz * z), (x, yb, sz * z), 0.055, col=d))
        for sx in (-1, 1):
            a, b = (-z, z) if flip else (z, -z)
            m.add(bar((sx * x, ya, a), (sx * x, yb, b), 0.06, col=d))
            m.add(bar((sx * x, yb, -z), (sx * x, yb, z), 0.055, col=d))
    return m


def truss(x0, x1, y0, y1, z0, z1):
    """Box girder that carries the deck: chords, posts, zigzag webs, rust at the joints."""
    s, d, ru = T("steel", STEEL), T("steel", STEEL_D), T("rust", (96, 60, 42))
    m = Mesh()
    n = int(round((x1 - x0) / 1.55))
    step = (x1 - x0) / n
    for z in (z0, z1):
        for y, w in ((y0, 0.15), (y1, 0.17)):
            m.add(box(x1 - x0, w, w, s, center=((x0 + x1) / 2, y, z), seg=3.0))
        for i in range(n + 1):
            x = x0 + i * step
            m.add(box(0.09, y1 - y0, 0.08, d, center=(x, (y0 + y1) / 2, z)))
            m.add(box(0.24, 0.20, 0.10, ru if i % 4 == 1 else d, center=(x, y1 - 0.12, z)))
            if i < n:
                a, b = (y0, y1) if i % 2 else (y1, y0)
                m.add(bar((x, a, z), (x + step, b, z), 0.075, col=d))
    for i in range(n + 1):
        x = x0 + i * step
        for y in (y0, y1):
            m.add(box(0.07, 0.07, z1 - z0, d, center=(x, y, (z0 + z1) / 2)))
        if i < n:
            a, b = (z0, z1) if i % 2 else (z1, z0)
            m.add(bar((x, y0, a), (x + step, y0, b), 0.05, col=d))
    return m


def rail_run(xa, xb, y, z, posts=None):
    """Tube handrail along x: round top rail, knee rail, toe board, posts on feet."""
    s, d = T("steel", (112, 116, 120)), T("steel", STEEL_D)
    m = Mesh()
    ln = xb - xa
    m.add(prism(_ring_pts(0.030, 8), ln, s, seg=3.0), rot_y(90.0), (xa, y + 1.0, z))
    m.add(prism(_ring_pts(0.021, 6), ln, d, seg=3.0), rot_y(90.0), (xa, y + 0.52, z))
    m.add(box(ln, 0.12, 0.02, d, center=((xa + xb) / 2, y + 0.06, z), seg=3.0))
    n = posts or max(1, int(round(ln / 1.5)))
    for i in range(n + 1):
        x = xa + ln * i / n
        m.add(post(x, z, 0.025, y, y + 1.0, d, 6))
        m.add(box(0.13, 0.02, 0.11, d, center=(x, y + 0.01, z)))
    return m


def sign_panel(w, lines, closed=False, h=2.6):
    """Overhead sign, centred on its own middle, lettering toward -z.  ``lines``
    is ((text, y, cap height, arrow), ...); ``closed`` pastes the border notice."""
    bare, frame = T("steel", (104, 108, 108)), T("steel", (66, 70, 74))
    m = Mesh()
    m.add(box(w, h, 0.10, SIGN_G))
    m.add(box(w - 0.10, h - 0.10, 0.014, bare, center=(0, 0, 0.054)))   # nobody paints the back
    m.add(box(w - 0.02, h - 0.02, 0.012, SIGN_G, center=(0, 0, -0.052)))
    for y in (-h / 2 + 0.10, h / 2 - 0.10):
        m.add(box(w - 0.20, 0.045, 0.01, SIGN_W, center=(0, y, -0.064)))
    for x in (-w / 2 + 0.10, w / 2 - 0.10):
        m.add(box(0.045, h - 0.20, 0.01, SIGN_W, center=(x, 0, -0.064)))
    for x in (-w * 0.32, 0.0, w * 0.32):                          # back stiffeners
        m.add(box(0.10, h * 0.96, 0.10, frame, center=(x, 0, 0.10)))
    for y in (-h * 0.30, h * 0.30):
        m.add(box(w * 0.97, 0.08, 0.06, frame, center=(0, y, 0.085)))
    for text, y, cap, arrow in lines:
        m.add(letters(text, -0.30 if arrow else 0.0, y, -0.066, cap, (184, 196, 184), emissive=True))
        if arrow:
            a = Mesh()
            for ax, ay, aw, ah in ((0, -0.10, 0.11, 0.46), (0, 0.17, 0.33, 0.09), (0, 0.25, 0.21, 0.08), (0, 0.32, 0.09, 0.07)):
                a.add(box(aw, ah, 0.008, (184, 196, 184), center=(ax, ay, 0), emissive=True))
            m.add(a, rot_z({"up": 0.0, "right": -90.0, "left": 90.0}[arrow]), (w / 2 - 0.55, y, -0.068))
    if closed:
        s = Mesh()
        s.add(box(3.1, 0.62, 0.012, (212, 172, 42)))
        s.add(letters("CLOSED", 0, 0, -0.010, 0.36, (28, 28, 30)))
        m.add(s, rot_z(7.0), (0.3, -0.52, -0.078))
    return m


def floodlight(on=True):
    """Site flood on a yoke, tilted down the road.  Pivot at the clamp."""
    k = (30, 32, 36)
    m = Mesh()
    m.add(box(0.12, 0.12, 0.12, STEEL_D))
    m.add(bar((-0.36, -0.05, 0), (0.36, -0.05, 0), 0.05, col=k))
    head = cbox(0.68, 0.48, 0.24, 0.05, k)
    for i in range(6):
        head.add(box(0.60, 0.018, 0.08, (44, 46, 52), center=(0, -0.17 + i * 0.068, 0.15)))
    head.add(box(0.58, 0.38, 0.02, (255, 246, 214) if on else (70, 76, 80), center=(0, 0, -0.122), emissive=on))
    for x in (-0.15, 0.15):
        head.add(box(0.014, 0.40, 0.02, k, center=(x, 0, -0.140)))
    for y in (-0.10, 0.10):
        head.add(box(0.60, 0.014, 0.02, k, center=(0, y, -0.140)))
    m.add(head, rot_x(-16.0), (0, -0.36, -0.10))
    for x in (-0.36, 0.36):
        m.add(bar((x, -0.05, 0), (x, -0.40, -0.10), 0.045, col=k))
    return m


def junction_box():
    m = cbox(0.34, 0.46, 0.18, 0.025, T("steel", (118, 122, 120)))
    m.add(box(0.13, 0.11, 0.008, HAZ_Y, center=(0, 0.06, -0.092)))
    m.add(box(0.022, 0.07, 0.010, HAZ_K, center=(0, 0.06, -0.097)))
    m.add(bar((0.10, -0.23, 0), (0.10, -0.66, 0), 0.03, col=(24, 24, 26)))
    return m


# -- the small things the story uses ------------------------------------------

def thermos(cap=True):
    """Steel flask with a plaid sleeve and its screw-on cup (``cap=False`` = open, to pour)."""
    red, dark, cream = (132, 32, 28), (40, 26, 26), (196, 176, 132)
    prof = [(0.047, 0.0), (0.052, 0.008), (0.052, 0.045), (0.053, 0.046), (0.053, 0.075), (0.053, 0.085), (0.053, 0.125),
            (0.053, 0.135), (0.053, 0.175), (0.053, 0.185), (0.053, 0.214), (0.052, 0.215), (0.050, 0.232), (0.040, 0.246)]
    chrome = T("steel", (170, 174, 178))
    m = lathe(prof, 12, [chrome, chrome, dark, red, cream, red, dark, red, cream, red, dark, chrome, chrome])
    if cap:
        m.add(thermos_cap(), t=(0, 0.246, 0))
    else:
        m.add(lathe([(0.030, 0.246), (0.030, 0.262), (0.026, 0.263)], 12, [(60, 58, 54), (24, 18, 14)]))
    for a in range(0, 12, 3):                                     # plaid uprights
        an = (a + 0.5) * math.tau / 12
        m.add(box(0.010, 0.166, 0.004, dark, center=(0, 0.130, -0.0525)), rot_y(math.degrees(an)))
    m.add(bar((0.054, 0.205, 0), (0.092, 0.180, 0), 0.012, col=dark))
    m.add(bar((0.092, 0.180, 0), (0.092, 0.095, 0), 0.012, col=dark))
    m.add(bar((0.092, 0.095, 0), (0.054, 0.070, 0), 0.012, col=dark))
    return m


def thermos_cap():
    red = (150, 30, 30)                         # not another white mug
    return lathe([(0.040, 0.0), (0.042, 0.006), (0.039, 0.046), (0.034, 0.052)], 12, [(60, 58, 56), red, red])


def scrim_hood():
    """A sniper's cowl in head space: open at the front, burlap strips all over."""
    rng = random.Random(12)
    tones = ((66, 72, 52), (52, 58, 42), (82, 80, 56), (44, 50, 40))
    cloth = T("char_cloth", tones[0])
    m = Mesh()
    m.add(box(0.262, 0.030, 0.262, cloth, center=(0.0, 0.292, -0.010)))
    m.add(box(0.262, 0.300, 0.034, cloth, center=(0.0, 0.150, -0.134)))
    m.add(box(0.250, 0.030, 0.034, T("char_cloth", tones[1]), center=(0.0, 0.284, 0.132)))
    for side in (-1, 1):
        m.add(box(0.028, 0.284, 0.150, cloth, center=(0.121 * side, 0.146, -0.050)))
        m.add(box(0.030, 0.110, 0.080, T("char_cloth", tones[1]), center=(0.120 * side, 0.236, 0.060), ))
    m.add(box(0.330, 0.070, 0.290, T("char_cloth", tones[1]), center=(0.0, -0.030, -0.030)))
    for _ in range(46):                         # torn strips: top, back and both sides
        tone, ln, w = rng.choice(tones), rng.uniform(0.05, 0.12), rng.uniform(0.016, 0.030)
        where, a, y = rng.randrange(4), rng.uniform(-0.115, 0.115), rng.uniform(0.02, 0.27)
        if where == 0:
            m.add(box(w, 0.012, ln, tone, center=(0.0, 0.0, 0.0)), rot_y(rng.uniform(-50, 50)), (a, 0.312, rng.uniform(-0.11, 0.10)))
        elif where == 1:
            m.add(box(w, ln, 0.012, tone), rot_z(rng.uniform(-16, 16)), (a, y, -0.156))
        else:
            m.add(box(0.012, ln, w, tone), rot_x(rng.uniform(-16, 16)), (0.140 * (1 if where == 2 else -1), y, rng.uniform(-0.115, 0.015)))
    return m


def cup(text="", full=1.0):
    """White enamel mug with a blue rim, chipped at the foot, ``text`` round its south side.
    ``full`` 0..1 is how high the coffee stands."""
    n = 24
    w, blue, inside = (206, 204, 194), (36, 58, 104), (168, 166, 156)
    m = lathe([(0.0365, 0.0), (0.0400, 0.003), (0.0410, 0.009), (0.0410, 0.079), (0.0426, 0.0805), (0.0430, 0.083),
               (0.0424, 0.0855), (0.0405, 0.0865), (0.0385, 0.0850)], n, [w] * 3 + [blue] * 5, top=False)
    level = 0.012 + 0.066 * max(0.0, min(1.0, full))
    lip, wall = _ring_pts(0.0385, n), _ring_pts(0.0375, n)
    for i in range(n):                                          # the far wall is seen through the mouth: real depth, both sides
        (xa, za), (xb, zb), (xc, zc), (xd, zd) = lip[i], lip[(i + 1) % n], wall[(i + 1) % n], wall[i]
        m.face(((xa, 0.0850, za), (xb, 0.0850, zb), (xc, level, zc), (xd, level, zd)), inside, 2, True)
    m.face([(x, level, z) for x, z in wall], (40, 24, 15) if full > 0.0 else inside, 2, True)
    ear = [(0.0395, 0.0690), (0.0520, 0.0705), (0.0620, 0.0665), (0.0675, 0.0570), (0.0670, 0.0450), (0.0610, 0.0335),
           (0.0510, 0.0255), (0.0395, 0.0220)]
    for (xa, ya), (xb, yb) in zip(ear[:-1], ear[1:]):
        dx, dy = (xb - xa) * 0.14, (yb - ya) * 0.14             # overlap, so the bend has no gaps
        m.add(bar((xa - dx, ya - dy, 0), (xb + dx, yb + dy, 0), 0.0065, 0.0125, col=w))
    for deg, y, r in ((52, 0.0135, 0.0042), (59, 0.0165, 0.0024)):       # where it was dropped once
        flake = Mesh()
        flake.face([(math.cos(i * math.tau / 6) * r * (1.0, 0.7, 1.1)[i % 3], y + math.sin(i * math.tau / 6) * r * (0.8, 1.1, 0.7)[i % 3], -0.04125)
                    for i in range(6)], (74, 56, 46), 2, True)
        m.add(flake, rot_y(deg))
    for j, ch in enumerate(text):                               # letter by letter, so the name follows the curve
        m.add(letters(ch, 0.0, 0.043, -0.0416, 0.0125, (150, 34, 30)), rot_y((0.5 * (len(text) - 1) - j) * 15.5))
    return m


def handset(live=False):
    """The Guard's field radio, standing up: stub aerial, slotted speaker, a lamp that lights when somebody calls."""
    k, dk = (52, 56, 46), (24, 26, 24)
    m = cbox(0.074, 0.150, 0.040, 0.006, k, center=(0, 0.075, 0))
    m.add(box(0.078, 0.030, 0.044, dk, center=(0, 0.018, 0)))
    for i in range(5):
        m.add(box(0.046, 0.005, 0.003, dk, center=(0, 0.052 + 0.011 * i, -0.0205)))
    m.add(box(0.030, 0.014, 0.003, (116, 128, 92), center=(-0.012, 0.124, -0.0205)))
    m.add(box(0.008, 0.008, 0.004, (255, 58, 40) if live else (74, 26, 22), center=(0.024, 0.124, -0.0215), emissive=live))
    m.add(post(0.022, 0.0, 0.0085, 0.150, 0.168, dk, 8))
    m.add(post(-0.022, 0.0, 0.0065, 0.150, 0.290, dk, 8))
    return m


def rail_shelf():
    """A strip of flat steel somebody bolted to the handrail so a cup would stand on it.  Top at y = 0."""
    s, d = T("steel", (112, 116, 120)), T("steel", STEEL_D)
    m = cbox(0.62, 0.010, 0.104, 0.002, s, center=(0, -0.005, 0))
    for x in (-0.27, 0.27):
        m.add(box(0.030, 0.026, 0.078, d, center=(x, -0.018, 0)))
        m.add(prism(_ring_pts(0.0075, 6), 0.004, d), rot_x(-90.0), (x, 0.0, 0.0))
    return m


def _finger(m, pts, w, skin, nail=True):
    """One finger through ``pts``: knuckles a shade darker, a nail on the last joint."""
    for i, (a, b) in enumerate(zip(pts[:-1], pts[1:])):
        tone = tuple(int(c * (1.0 - 0.05 * (i % 2))) for c in skin)
        m.add(bar(a, b, w * (1.0 - 0.07 * i), col=tone))
    if nail:
        a, b = pts[-2], pts[-1]
        out = tuple(q + (q - p) * 0.05 for p, q in zip(a, b))
        m.add(bar(tuple(p + (q - p) * 0.45 for p, q in zip(a, b)), out, w * 0.72, w * 0.98, col=tuple(min(255, int(c * 1.12) + 8) for c in skin)))


def grip_hand(r, skin):
    """A right hand closed round a cylinder of radius ``r`` (axis y, hand centred
    on the origin's height, palm on +z, fingers round the -x side)."""
    m = Mesh()
    ring = lambda deg, y, rr: (math.cos(math.radians(deg)) * rr, y, math.sin(math.radians(deg)) * rr)
    for i in range(4):
        y = 0.030 - 0.0205 * i
        ln = (0, 6, 2, -12)[i]
        _finger(m, [ring(a, y, r + 0.010) for a in (104, 140, 176, 206 + ln)], 0.0192, skin)
    m.add(cbox(0.078, 0.088, 0.030, 0.008, skin, center=(0.004, 0.000, r + 0.020)))
    _finger(m, [ring(a, yy, r + 0.011) for a, yy in ((74, 0.022), (44, 0.044), (14, 0.052))], 0.0215, skin)
    return m


def pinch_hand(skin):
    """Finger and thumb closed on something small at the origin, hand above it."""
    m = Mesh()
    _finger(m, [(0.004, 0.092, 0.046), (0.030, 0.052, 0.024), (0.0175, -0.002, 0.004)], 0.0185, skin)
    _finger(m, [(0.022, 0.092, 0.050), (0.046, 0.048, 0.030), (0.030, 0.006, 0.020)], 0.0185, skin)
    _finger(m, [(0.040, 0.094, 0.054), (0.062, 0.060, 0.044), (0.050, 0.028, 0.034)], 0.0180, skin)
    _finger(m, [(-0.030, 0.092, 0.048), (-0.034, 0.044, 0.016), (-0.0175, -0.004, 0.002)], 0.0205, skin)
    m.add(cbox(0.088, 0.034, 0.082, 0.010, skin, center=(0.008, 0.104, 0.076)))
    return m


def sleeve(a, b, w, cloth, cuff=None, trim=None):
    """Forearm in uniform from wrist ``a`` to elbow ``b``; ``cuff`` is the shirt
    showing, ``trim`` a rank stripe and two buttons."""
    m = Mesh()
    along = lambda u: tuple(p + (q - p) * u for p, q in zip(a, b))
    ln = math.dist(a, b)
    if cuff:
        m.add(bar(a, along(0.050 / ln), w * 0.86, col=cuff))
    m.add(bar(along(0.022 / ln), along(0.075 / ln), w * 1.10, col=cloth))
    m.add(bar(along(0.070 / ln), b, w * 1.02, col=cloth))
    if trim:
        m.add(bar(along(0.052 / ln), along(0.060 / ln), w * 1.125, col=trim))
        m.add(bar(along(0.030 / ln), along(0.038 / ln), w * 1.125, col=trim))
    return m


def shell(name=""):
    """12-gauge shell standing on its brass: crimped red hull, rim, primer side
    down, ``name`` in white marker up its south side."""
    brass, brass_d = (196, 152, 66), (150, 110, 44)
    hull, hull_d = (150, 26, 24), (112, 20, 20)
    m = lathe([(0.0118, 0.0), (0.0118, 0.0022), (0.0100, 0.0030), (0.0103, 0.0170), (0.0099, 0.0175), (0.0099, 0.0600),
               (0.0092, 0.0660), (0.0052, 0.0640)], 10, [brass_d, brass, brass, brass_d, hull, hull_d, hull_d])
    if name:
        m.add(letters(name, 0.0, 0.0, -0.0101, min(0.0075, 0.046 / len(name)), (226, 220, 200)), rot_z(90.0), (0, 0.0385, 0))
    return m


def field_radio():
    """Darius's pack radio, where it fell: dials, dead lamp, handset off the hook."""
    g, gd, k = T("steel", (66, 74, 54)), T("steel", (44, 50, 38)), (20, 20, 20)
    m = cbox(0.46, 0.34, 0.22, 0.025, g, center=(0, 0.17, 0))
    m.add(cbox(0.42, 0.13, 0.03, 0.010, gd, center=(0, 0.25, -0.115)))
    for i, x in enumerate((-0.15, -0.06, 0.03)):
        m.add(Mesh().add(lathe([(0.024, 0.0), (0.020, 0.024)], 8, k), rot_x(-90.0), (x, 0.255, -0.130)))
        m.add(box(0.005, 0.020, 0.004, (200, 198, 180), center=(x, 0.262 + i * 0.002, -0.156)))
    m.add(box(0.09, 0.05, 0.006, (120, 116, 84), center=(0.14, 0.262, -0.132)))
    m.add(box(0.022, 0.022, 0.012, (40, 60, 40), center=(0.20, 0.205, -0.132)))
    for i in range(5):
        m.add(box(0.16, 0.010, 0.006, k, center=(-0.10, 0.07 + i * 0.020, -0.112)))
    m.add(bar((-0.17, 0.34, 0), (-0.13, 0.40, 0), 0.020, col=k))
    m.add(bar((0.17, 0.34, 0), (0.13, 0.40, 0), 0.020, col=k))
    m.add(bar((-0.13, 0.40, 0), (0.13, 0.40, 0), 0.024, col=k))
    m.add(bar((0.19, 0.33, 0.06), (0.22, 0.80, 0.07), 0.012, col=k))            # aerial, bent when it fell
    m.add(bar((0.22, 0.80, 0.07), (0.44, 1.08, 0.13), 0.009, col=k))
    m.add(cbox(0.055, 0.045, 0.22, 0.014, k, center=(-0.42, 0.028, -0.20)))
    m.add(cbox(0.066, 0.05, 0.06, 0.014, k, center=(-0.42, 0.034, -0.30)))
    pts = [(-0.23, 0.10, -0.06)] + [(-0.23 - 0.035 * i, 0.03 + 0.016 * (i % 2), -0.07 - 0.02 * i + 0.02 * (i % 2)) for i in range(1, 6)]
    for a, b in zip(pts[:-1], pts[1:]):
        m.add(bar(a, b, 0.013, col=k))
    return m


def grave_candle(lit=False):
    """Red glass cemetery candle with a tin lid."""
    glass, tin = (124, 22, 20), (150, 128, 62)
    m = lathe([(0.040, 0.0), (0.040, 0.012), (0.034, 0.018), (0.040, 0.10), (0.036, 0.128)], 9, [tin, tin, glass, glass], emissive=False)
    if lit:
        m.add(lathe([(0.0345, 0.03), (0.0405, 0.095)], 9, (236, 86, 34), emissive=True))
    m.add(lathe([(0.041, 0.128), (0.041, 0.140), (0.018, 0.158), (0.018, 0.166)], 9, tin))
    return m


def stain(r, seed, cell=0.055):
    """What the rain left of a body: brown pixels sunk into the asphalt, thinning
    out to nothing at the edge, with a tongue washed toward the verge."""
    rng = random.Random(seed)
    waves = [(rng.uniform(0, math.tau), k, rng.uniform(0.05, 0.13)) for k in (2, 3, 5, 7)]
    m = Mesh()
    n = int(r * 1.9 / cell)
    for j in range(-n, n + 1):
        run = None
        for i in range(-n, n + 2):
            x, z = i * cell, j * cell
            a, d = math.atan2(z, x), math.hypot(x * (0.62 if x > 0 else 1.0), z * 1.25)
            edge = r * (0.82 + sum(k * math.sin(a * f + p) for p, f, k in waves))
            u = d / edge + rng.uniform(-0.13, 0.13)
            tone = 0 if u < 0.42 else 1 if u < 0.76 else 2 if u < 1.0 else None
            if run is not None and tone != run[1]:
                x0, x1 = run[0] * cell, i * cell
                m.face([(x0, 0.012, z), (x0, 0.012, z + cell), (x1, 0.012, z + cell), (x1, 0.012, z)],
                       ((37, 28, 29), (42, 33, 34), (46, 40, 42))[run[1]], 1, True)
                run = None
            if tone is not None and run is None:
                run = (i, tone)
    return m


def debris(seed, n=10, spread=1.2):
    """Broken concrete, glass and a hubcap."""
    rng = random.Random(seed)
    m = Mesh()
    for _ in range(n):
        s = rng.uniform(0.04, 0.17)
        m.add(cbox(s, s * 0.6, s * rng.uniform(0.7, 1.4), s * 0.14, T("concrete", rng.choice((CONCRETE_D, (78, 76, 72), (108, 102, 92))))),
              m_mul(rot_y(rng.uniform(0, 360)), rot_z(rng.uniform(-25, 25))),
              (rng.uniform(-spread, spread), s * 0.27, rng.uniform(-spread, spread)))
    for _ in range(n):
        x, z, s = rng.uniform(-spread, spread), rng.uniform(-spread, spread), rng.uniform(0.02, 0.06)
        m.face([(x, 0.014, z), (x + s, 0.014, z + s * 0.3), (x + s * 0.2, 0.014, z + s)], (126, 142, 142), 1, True)
    return m
