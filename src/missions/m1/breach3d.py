"""Mission 1 side door: the George film (timeline m1.breach) and what it leaves.

George is on his first night shift at the warehouse. He clocks in, stands there
with his mug, Biribel kicks the side door in and shoots him. No one speaks. Five
scenes on one 8 s clock, painted through a free camera over the real M1 set
(``draw3d.render_world`` in film mode):

  * m1_breach_card   the timecard goes in: WAREHOUSE 01 / GEORGE / IN 03:00
  * m1_breach_quiet  George with his mug, steps outside the door
  * m1_breach_kick   the door bursts in, Biribel on the threshold
  * m1_breach_shot   George looks round, one shot, he goes over backwards
  * m1_breach_floor  George on the floor

The film changes nothing. ``main.settle_breach`` has already put the world in
its end state (``STATE._m1_george``, the broken ``Door``) when it starts, and
the last frame here is that state, so a skip lands in the same place. The
gameplay frame draws the same body and door through ``draw_body`` and
``draw_leaf``.
"""
import math
import random

from core.config import TILE_SIZE
from core.state import STATE
from game import topdown3d as td
from game.topdown3d import K, to3
from missions.m1 import draw3d as _d3
from missions.m1.escape3d import _FreeView, _ease, _lerp3

# shot starts on the film clock, ms (meta.breach_shots cuts at the same marks)
T_QUIET, T_KICK, T_SHOT, T_FLOOR, T_END = 2800, 4600, 5550, 6800, 8000
PUNCH = 950                        # the card hits the bottom of the slot
BURST = T_KICK + 180               # boot meets door
FIRE = T_SHOT + 480                # the round
LAND = FIRE + 520                  # his back meets the floor
IN_TIME = "03:00"                  # M1 ends at 03:17 (ui.mission_complete)

WALL_Z = -11 * TILE_SIZE * K       # inner face of the street wall
CLOCK_X = 7.15
DOOR = (5.6, -16.8)                # doorway centre, metres
STAND = (7.45, -18.45)             # where George stands
LOOK_REST = 249.0                  # rig yaw while he drinks: towards the shelves
LEAF_W, LEAF_H = 1.34, 2.18         # metres
LEAF_OPEN, LEAF_SAG, LEAF_LEAN = 83.0, -3.5, 5.0
STEEL = (86, 90, 96)
MUG_RED = (206, 44, 38)
COFFEE = (46, 26, 16)
BLOOD = (124, 16, 18)
# floor marks past his head, and where the spent case stops
SPATTER = ((9.3, -18.6, 0.06), (9.5, -18.85, 0.03), (9.42, -19.45, 0.06), (9.75, -19.1, 0.03),
           (9.05, -19.72, 0.03), (9.8, -19.6, 0.03))
CASING = (6.35, 0.01, -17.75)


def _k(t, a, b):
    return max(0.0, min(1.0, (t - a) / float(b - a)))


# ── George ─────────────────────────────────────────────────────────────

def george(shot=False):
    """George's rig with the shoulder radio; ``shot`` adds the wound."""
    def build():
        from cutscenes.cast3d import GEORGE
        from engine3d import Humanoid, box
        spec = dict(GEORGE, wound=1) if shot else dict(GEORGE)
        h = Humanoid(spec)
        verts, faces = h._parts["torso"]
        rv, rf = h._flatten([box(0.062, 0.105, 0.05, (24, 26, 30), center=(-0.15, 0.455, 0.15)),
                             box(0.012, 0.09, 0.012, (14, 15, 18), center=(-0.172, 0.54, 0.15)),
                             box(0.04, 0.03, 0.006, (58, 62, 68), center=(-0.15, 0.44, 0.178))])
        n = len(verts)
        h._parts["torso"] = (list(verts) + list(rv),
                             list(faces) + [(tuple(i + n for i in f[0]),) + tuple(f[1:]) for f in rf])
        h._gl_spec_key = repr(sorted(spec.items())) + "|m1_radio"
        return h
    return _d3._mesh(("george", shot), build)


def _mug_mesh():
    from engine3d import Mesh, box, prism, rot_x
    m = Mesh()
    for rad, h, y, col in ((0.062, 0.14, 0.0, MUG_RED), (0.064, 0.008, 0.066, (232, 220, 196)),
                           (0.052, 0.004, 0.071, (58, 30, 18))):
        ring = [(math.cos(i * math.tau / 12) * rad, math.sin(i * math.tau / 12) * rad) for i in range(12)]
        m.add(prism(ring, h, col, z0=-h / 2.0), m=rot_x(90), t=(0.0, y, 0.0))
    for y in (-0.03, 0.03):
        m.add(box(0.05, 0.018, 0.024, MUG_RED, center=(0.088, y, 0.0)))
    m.add(box(0.018, 0.075, 0.024, MUG_RED, center=(0.11, 0.0, 0.0)))
    return m


def _mug(r, pos, yaw=0.0, roll=0.0):
    _d3._put(r, _d3._mesh("george_mug", _mug_mesh), pos, yaw=yaw, roll=roll)


def _spill(r, x, z, rad, col, y=0.012):
    """A liquid on the floor: a flat uneven disc, true from any camera."""
    from engine3d import disc_xz
    rad = round(rad / 0.03) * 0.03         # few sizes, so the packed copies stay few
    if rad > 0.0:
        _d3._put(r, _d3._mesh(("spill", col), lambda: disc_xz(
            0.0, 0.0, 1.0, 0.0, col, n=14, wobble=(1.0, 0.86, 0.97, 1.08, 0.9))), (x, y, z), scale=rad)


def _dead_pose():
    """dead_back with the right arm down too: the stock pose holds it up."""
    from engine3d import POSES
    return dict(POSES["dead_back"], rsh_p=-16, rsh_r=42, rel=16)


def draw_body(r, pool=None):
    """George, his mug and the blood where the film left them."""
    g = STATE._m1_george
    at = to3(*g["pos"])
    yaw = g["yaw"]
    s, c = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
    pool = g["pool"] if pool is None else pool
    # under the chest: he lies along -facing
    _spill(r, at[0] - s * 0.42, at[2] - c * 0.42 - 0.12, 0.62 * pool, BLOOD)
    r.add_sprite((at[0] - s * 0.1, 0.02, at[2] - c * 0.1), td.shadow(0.62, 0.62, 110), layer=1, bias=-0.8)
    r.add_humanoid(george(True), _dead_pose(), at, yaw, rifle_on=False, shadow=(1, -0.5))
    mx, _, mz = to3(*g["mug"])
    _spill(r, mx - 0.14, mz - 0.06, 0.2, COFFEE)
    _mug(r, (mx, 0.064, mz), yaw=g["mug_yaw"], roll=90.0)
    for x, z, rad in SPATTER:
        _spill(r, x, z, rad, BLOOD)
    _casing(r, CASING)


def _casing(r, pos, spin=0.0):
    mesh = _d3._mesh("george_casing", lambda: _d3._box(0.045, 0.016, 0.016, (206, 160, 70)))
    _d3._put(r, mesh, pos, yaw=35.0 + spin, roll=spin * 0.6)


# ── the door ───────────────────────────────────────────────────────────

def _leaf_mesh(broken):
    """The door leaf from its hinge edge, along +x; the street side is +z."""
    from engine3d import Mesh, box, tex
    steel = tex("steel", like=STEEL)
    m = Mesh()
    m.add(box(LEAF_W, LEAF_H, 0.07, steel, center=(LEAF_W / 2.0, LEAF_H / 2.0, 0.0)))
    for side in (-1, 1):
        for y in (0.42, 1.72):     # stiffener rails
            m.add(box(LEAF_W - 0.16, 0.07, 0.012, (62, 65, 71),
                      center=(LEAF_W / 2.0, y, side * 0.04)))
        m.add(box(0.05, 0.16, 0.02, (36, 38, 42), center=(LEAF_W - 0.12, 1.02, side * 0.045)))
        m.add(box(0.13, 0.03, 0.03, (150, 152, 156), center=(LEAF_W - 0.17, 1.04, side * 0.07)))
    if broken:                     # boot dent by the lock, the lock edge torn
        for w, h, z, col in ((0.34, 0.40, 0.037, (54, 57, 62)), (0.22, 0.28, 0.039, (34, 36, 40))):
            m.add(box(w, h, 0.004, col, center=(LEAF_W - 0.42, 1.02, z)))
        m.add(box(0.05, 0.34, 0.09, (150, 154, 160), center=(LEAF_W - 0.02, 1.02, 0.0)))
        m.add(box(0.05, 0.12, 0.10, (150, 154, 160), center=(0.02, 1.95, 0.0)))
    return m


# Lock plate and torn frame on the floor inside the doorway: x, z, w, d, yaw, colour
SPLINTERS = ((0.32, -1.02, 0.17, 0.06, 24, (150, 154, 160)), (0.62, -1.38, 0.26, 0.04, -38, (70, 73, 79)),
             (-0.05, -1.62, 0.12, 0.05, 71, (112, 116, 122)), (0.86, -0.92, 0.09, 0.09, 12, (52, 55, 60)),
             (0.2, -2.0, 0.07, 0.04, -15, (150, 154, 160)))


def _splinters(r, u=1.0):
    """The torn metal, ``u`` 0 at the lock to 1 at rest on the floor."""
    for i, (x, z, w, d, yaw, col) in enumerate(SPLINTERS):
        mesh = _d3._mesh(("side_splinter", i), lambda: _d3._box(w, 0.025, d, col))
        spin = (1.0 - u) * (500.0 + 90.0 * i)
        y = 0.013 + 1.05 * (1.0 - u * u) + 0.5 * math.sin(math.pi * u) * (i % 3) * 0.4
        _d3._put(r, mesh, (DOOR[0] + 0.6 + (x - 0.6) * u, y, DOOR[1] - 0.05 + (z + 0.05) * u),
                 yaw=yaw + spin, roll=spin * 0.7)


def draw_leaf(r, k=1.0, swing=None):
    """The side-door leaf, ``k`` 0 shut to 1 broken (its resting pose)."""
    yaw = LEAF_OPEN * k if swing is None else swing
    hinge = (DOOR[0] - 0.8 + 0.12, 0.02 + 0.075 * k, DOOR[1])
    mesh = _d3._mesh(("side_leaf", k > 0.0), lambda: _leaf_mesh(k > 0.0))
    _d3._put(r, mesh, hinge, yaw=yaw, roll=LEAF_SAG * k, pitch=LEAF_LEAN * k)
    if swing is None:              # the film throws them itself
        _splinters(r)


# ── the time clock ─────────────────────────────────────────────────────

def clock_mesh():
    """The time clock and its card rack, part of the static set."""
    from cutscenes.m5harbour_art import text_mesh
    from engine3d import Mesh, box
    m = Mesh()
    z = WALL_Z - 0.11
    m.add(box(0.36, 0.40, 0.22, (74, 84, 82), center=(CLOCK_X, 1.24, z)))
    m.add(box(0.38, 0.03, 0.24, (50, 57, 57), center=(CLOCK_X, 1.445, z)))
    m.add(box(0.25, 0.012, 0.03, (10, 11, 12), center=(CLOCK_X, 1.457, z - 0.06)))
    m.add(box(0.27, 0.12, 0.012, (12, 16, 15), center=(CLOCK_X, 1.31, z - 0.112)))
    m.add(text_mesh(IN_TIME, (CLOCK_X - 0.095, 1.268, z - 0.121), (1, 0, 0), 0.19, (96, 232, 150)))
    m.add(box(0.24, 0.02, 0.01, (50, 57, 57), center=(CLOCK_X, 1.19, z - 0.113)))
    # the card rack beside it, one slot empty
    rx = CLOCK_X + 0.52
    m.add(box(0.42, 0.62, 0.04, (58, 48, 38), center=(rx, 1.38, WALL_Z - 0.02)))
    for i in range(6):
        cx, cy = rx + (-0.1, 0.1)[i % 2], 1.58 - 0.2 * (i // 2)
        if i != 2:
            m.add(box(0.14, 0.17, 0.008, (206, 196, 168), center=(cx, cy, WALL_Z - 0.05)))
            m.add(box(0.10, 0.012, 0.004, (70, 66, 60), center=(cx, cy + 0.05, WALL_Z - 0.056)))
        m.add(box(0.17, 0.07, 0.02, (42, 35, 28), center=(cx, cy - 0.06, WALL_Z - 0.06)))
    return m


def _card_mesh(stamped):
    """The timecard, centred, its face to the south."""
    from cutscenes.m5harbour_art import text_mesh
    from engine3d import Mesh, box
    ink, z = (34, 32, 40), -0.0045
    m = Mesh()
    m.add(box(0.21, 0.27, 0.006, (232, 222, 194)))
    m.add(box(0.21, 0.052, 0.002, (174, 48, 40), center=(0.0, 0.109, -0.0035)))
    m.add(text_mesh("WAREHOUSE 01", (-0.092, 0.094, z - 0.001), (1, 0, 0), 0.184, (240, 232, 210)))
    m.add(text_mesh("GEORGE", (-0.09, 0.005, z), (1, 0, 0), 0.18, ink))
    m.add(box(0.18, 0.003, 0.001, (150, 142, 122), center=(0.0, 0.0, z + 0.001)))
    m.add(text_mesh("IN", (-0.09, -0.068, z), (1, 0, 0), 0.036, (120, 112, 98)))
    m.add(box(0.18, 0.002, 0.001, (178, 170, 148), center=(0.0, -0.078, z + 0.001)))
    if stamped:
        m.add(text_mesh(IN_TIME, (-0.04, -0.069, z), (1, 0, 0), 0.11, (62, 58, 150)))
    return m


# ── the film ───────────────────────────────────────────────────────────

def _george_pose(t):
    """(pose, position, rig yaw, mug position or None) of George at film ms t."""
    from engine3d import POSES, blend
    from engine3d.hold import solve_arm_safe
    g = STATE._m1_george
    x, z = STAND
    if t < T_QUIET:                          # at the clock, card in the right hand
        pos, yaw = (CLOCK_X + 0.37, 0.0, WALL_Z - 0.56), 352.0
        pose = dict(POSES["stand"], head_p=6, head_y=-8)
        cx, cy, cz = _card_at(t)
        pose = solve_arm_safe(george(), pose, pos, yaw, "r", (cx + 0.125, cy - 0.04, cz - 0.012))
        return pose, pos, yaw, None
    turn = _ease(_k(t, BURST + 130, FIRE - 60))
    fall = _k(t, FIRE + 40, LAND) ** 1.7
    end_yaw = g["yaw"]
    yaw = LOOK_REST + (end_yaw - LOOK_REST) * _ease(_k(t, FIRE, LAND))
    # he pivots over his heels, so his hips travel to where the body rests
    ex, _, ez = to3(*g["pos"])
    lean = math.sin(math.radians(88.0 * fall))
    pos = (x + (ex - x) * lean, 0.0, z + (ez - z) * lean)
    breath = math.sin(t * 0.0032)
    stand = dict(POSES["stand"], spine=2 + 0.6 * breath, lhip_r=5, rhip_r=5, head_p=2, head_y=0,
                 rsh_p=2, rsh_r=9, rel=14)
    stand["head_y"] = 62.0 * turn
    mug = None
    if t < FIRE + 90:
        f = (math.sin(math.radians(yaw)), math.cos(math.radians(yaw)))
        left = (-f[1], f[0])
        sip = 0.03 * _ease(_k(t, T_QUIET + 200, T_QUIET + 700))
        hand = (pos[0] + f[0] * 0.30 + left[0] * 0.10, 1.13 + sip + 0.004 * breath,
                pos[2] + f[1] * 0.30 + left[1] * 0.10)
        stand = solve_arm_safe(george(), stand, pos, yaw, "l", hand)
        mug = (hand[0] + f[0] * 0.05 - left[0] * 0.09, hand[1] + 0.02,
               hand[2] + f[1] * 0.05 - left[1] * 0.09)
    if fall <= 0.0:
        return stand, pos, yaw, mug
    pose = blend(stand, _dead_pose(), fall)
    return pose, pos, yaw, mug


def _card_at(t):
    down = _ease(_k(t, 640, PUNCH)) - _ease(_k(t, PUNCH + 190, PUNCH + 480))
    return CLOCK_X, 1.615 - 0.085 * down, WALL_Z - 0.17


def _mug_fall(r, t):
    """The mug from his hand to the spot the gameplay body leaves it."""
    g = STATE._m1_george
    t0 = FIRE + 90
    start = _george_pose(t0 - 1)[3]
    ex, _, ez = to3(*g["mug"])
    k = _k(t, t0, t0 + 470)
    roll_k = _ease(_k(t, t0 + 470, t0 + 900))
    x = start[0] + (ex - start[0]) * (0.8 * k + 0.2 * roll_k)
    z = start[2] + (ez - start[2]) * (0.8 * k + 0.2 * roll_k)
    y = start[1] + (0.064 - start[1]) * k * k
    if k >= 1.0:
        y += 0.07 * abs(math.sin(math.pi * _k(t, t0 + 470, t0 + 640)))
    _mug(r, (x, y, z), yaw=g["mug_yaw"] - 140.0 * (1.0 - roll_k), roll=90.0 * min(1.0, k * 1.3))
    if k >= 1.0:
        _spill(r, ex - 0.14, ez - 0.06, 0.2 * _k(t, t0 + 470, LAND), COFFEE)


def _biribel(r, t, flashes, tm):
    """Biribel: one kick, the boot down, the gun up, one round."""
    from cutscenes import m6fx3d as _fx
    from engine3d import POSES, blend
    from engine3d.ik import solve_leg
    if t < T_KICK - 200:
        return
    hum, rig = _d3.player_hum()
    aim_at = (STAND[0] - DOOR[0], STAND[1] - DOOR[1])
    yaw_aim = math.degrees(math.atan2(aim_at[0], aim_at[1]))
    step = _ease(_k(t, BURST + 120, BURST + 480))
    raise_k = _ease(_k(t, BURST + 260, FIRE - 120))
    z0, z1 = DOOR[1] + 0.86, DOOR[1]
    pos = (DOOR[0], 0.0, z0 + (z1 - z0) * step)
    yaw = 180.0 + (yaw_aim - 180.0) * raise_k
    up = _ease(_k(t, T_KICK, BURST - 30))
    base = dict(POSES["stand"], spine=3 - 13 * up * (1.0 - step) + 3 * raise_k)
    base = td.held(hum, base, rig, "ready" if raise_k < 0.5 else "aim")
    if 0.0 < raise_k < 1.0:
        lo = td.held(hum, dict(POSES["stand"], spine=base["spine"]), rig, "ready")
        hi = td.held(hum, dict(POSES["stand"], spine=base["spine"]), rig, "aim")
        base = blend(lo, hi, raise_k)
    # right boot: floor, door, then down on the threshold; the left is planted, then closes up
    floor_r, door_r = (DOOR[0] + 0.1, 0.09, z0), (DOOR[0] + 0.14, 1.02, DOOR[1] + 0.10)
    down_r = (DOOR[0] - 0.12, 0.09, z1 - 0.20)
    boot = _lerp3(_lerp3(floor_r, door_r, up), down_r, step)
    base = solve_leg(hum, base, pos, yaw, "l", (DOOR[0] + 0.12, 0.09, z0 + 0.02 - 0.62 * _ease(_k(t, BURST + 480, FIRE - 60))))
    base = solve_leg(hum, base, pos, yaw, "r", boot)
    kick = math.exp(-(t - FIRE) / 70.0) if t >= FIRE else 0.0
    base["rifle_p"] = base.get("rifle_p", 0.0) - 9.0 * kick
    base["rsh_p"] = base.get("rsh_p", 0.0) + 5.0 * kick
    base["lsh_p"] = base.get("lsh_p", 0.0) + 5.0 * kick
    r.add_sprite((pos[0], 0.02, pos[2]), td.shadow(0.42), layer=1, bias=-0.6)
    joints = r.add_humanoid(hum, base, pos, yaw, shadow=(1, -0.5))
    a = t - FIRE
    mz = joints.get("muzzle") if joints else None
    if a < 0 or not mz:
        return
    way = (aim_at[0] / 2.5, 0.0, aim_at[1] / 2.5)
    if a < 90:
        flashes.append({"pos": mz, "color": (255, 196, 120), "intensity": 2.2 * (1.0 - a / 120.0), "range": 7.0})
        r.add_sprite(mz, _fx.glow((255, 214, 150), 0.34, tm, core=(255, 250, 236),
                                  intensity=1.4, max_px=60), layer=_fx.FX_LAYER)
    if a < 45:
        _streaks(r, [(mz, (STAND[0] - 0.12, 1.30, STAND[1] + 0.10), (255, 226, 160))], 0.010)
    _streaks(r, [(p, q, (255, int(220 - 110 * u), int(140 - 110 * u)))
                 for p, q, u in _spray(a, mz, way, 14, 6.0, 1.3, 21, 190)], 0.006)
    _puffs(r, a, mz, (way[0] * 0.5, 0.35, way[2] * 0.5), 8, 0.11, 1100, (180, 184, 194), 1.0, 22)
    u = _k(a, 20, 380)                       # the case, out to his right and down
    if t < LAND:
        gun = (DOOR[0] + 0.35, 1.38, DOOR[1] - 0.3)
        x, _, z = _lerp3(gun, CASING, u)
        _casing(r, (x, CASING[1] + (gun[1] - CASING[1]) * (1.0 - u * u) + 0.35 * math.sin(math.pi * u), z),
                900.0 * (1.0 - u))


def _door_swing(t):
    """(k, yaw) of the leaf: shut, burst past its rest, rebound, hang."""
    if t < BURST:
        return 0.0, 0.0
    a = _k(t, BURST, BURST + 150)
    if a < 1.0:
        return max(0.02, a), 92.0 * (1.0 - (1.0 - a) ** 2)
    w = (t - BURST - 150) / 1000.0
    return 1.0, LEAF_OPEN + 9.0 * math.exp(-5.0 * w) * math.cos(w * 17.0)


def _streaks(r, segs, w):
    """Glowing slivers (a, b, colour) as depth-tested quads."""
    from engine3d import Mesh
    m = Mesh()
    for a, b, col in segs:
        m.face([a, (a[0] + w, a[1] + w, a[2]), (b[0] + w, b[1] + w, b[2]), b], col, double=True, emissive=True)
    if segs:
        r.add_dynamic(m.verts, [(f[0], f[1], f[2], f[3], None, f[4]) for f in m.faces])


def _spray(age, at, way, n, speed, spread, seed, life=600.0, trail=0.018):
    """Ballistic slivers ``age`` ms after they leave ``at``: (tail, head, 0..1 age) each."""
    out, s = [], age / 1000.0
    rng = random.Random(seed)
    for _ in range(n):
        v = [way[i] * speed * rng.uniform(0.35, 1.0) + rng.uniform(-spread, spread) for i in range(3)]
        end = life * rng.uniform(0.45, 1.0)

        def pos(q):
            return (at[0] + v[0] * q, at[1] + v[1] * q - 4.9 * q * q, at[2] + v[2] * q)
        head = pos(s)
        if 0.0 <= age < end and head[1] > 0.01:
            out.append((pos(max(0.0, s - trail)), head, age / end))
    return out


def _puffs(r, age, at, way, n, size, life, col, k, seed):
    """Dust or smoke: soft lit puffs that spread, slow down and thin out."""
    from cutscenes import m6fx3d as _fx
    if not 0.0 <= age < life:
        return
    u = age / life
    go = 1.0 - (1.0 - u) ** 3
    rng = random.Random(seed)
    for i in range(n):
        d = [way[a] * rng.uniform(0.3, 1.0) + rng.uniform(-0.3, 0.3) for a in range(3)]
        o = [rng.uniform(-1.6, 1.6) * size for _ in range(3)]      # apart from the start: they add up
        p = (at[0] + o[0] + d[0] * go, max(0.08, at[1] + o[1] * 0.7 + d[1] * go), at[2] + o[2] * 0.4 + d[2] * go)
        r.add_sprite(p, _fx.haze(col, size * (0.7 + 0.9 * go), 0, 0, k * min(1.0, age / 90.0) * (1.0 - u)),
                     layer=_fx.FX_LAYER)


def _steam(r, t, at, k=0.65):
    from cutscenes import m6fx3d as _fx
    for i in range(5):
        u = (t / 1500.0 + i / 5.0) % 1.0
        p = (at[0] + 0.03 * math.sin(u * 5.0 + i), at[1] + 0.05 + 0.24 * u, at[2])
        r.add_sprite(p, _fx.haze((190, 200, 214), 0.035 + 0.05 * u, 0, i, k * math.sin(math.pi * u)),
                     layer=_fx.FX_LAYER)


def _film_fx(r, t, flashes, mug):
    """Everything loose in the air. It has all settled, or thinned out, by T_END."""
    # dust hanging in the lamp light; the kick stirs it
    stir = 1.0 + 5.0 * _ease(_k(t, BURST, BURST + 500))
    rng = random.Random(7)
    motes = []
    for _ in range(46):
        x, y, z = rng.uniform(5.2, 9.4), rng.uniform(0.3, 2.3), rng.uniform(-20.2, -17.8)
        ph = rng.uniform(0.0, 6.28)
        x += 0.10 * stir * math.sin(t * 0.0005 + ph)
        y += 0.05 * math.sin(t * 0.0008 + ph * 2.0)
        motes.append(((x, y, z), (x + 0.004, y, z), (96, 98, 100)))
    _streaks(r, motes, 0.005)
    if mug is not None and t >= T_QUIET:
        _steam(r, t, mug)

    lock = (DOOR[0] + 0.62, 1.05, DOOR[1] - 0.06)
    a = t - BURST
    if a >= 0:
        _splinters(r, _k(a, 0, 430))
        _streaks(r, [(p, q, (255, int(226 - 120 * u), int(150 - 120 * u)))
                     for p, q, u in _spray(a, lock, (-0.1, 0.35, -1.0), 34, 5.5, 1.4, 3)], 0.007)
        _puffs(r, a, (DOOR[0], 0.9, DOOR[1] - 0.5), (0.2, 0.3, -1.3), 12, 0.42, 1500, (120, 126, 140), 0.42, 5)
        _puffs(r, a, (DOOR[0], 0.12, DOOR[1] - 0.5), (0.5, 0.1, -1.7), 12, 0.36, 2000, (112, 116, 126), 0.46, 6)
        if a < 260:
            flashes.append({"pos": (lock[0], lock[1], lock[2] - 0.3), "color": (255, 214, 160),
                            "intensity": 1.5 * (1.0 - a / 260.0), "range": 3.6})
        # rain driven in through the open doorway
        _streaks(r, [(p, q, (92, 108, 136)) for p, q, _u in
                     _spray(a % 700, (DOOR[0], 1.9, DOOR[1] - 0.2), (0.1, -0.1, -1.0), 16, 2.6, 0.7, a // 700)], 0.004)

    a = t - FIRE
    if a >= 0:
        chest = (STAND[0] - 0.12, 1.30, STAND[1] + 0.10)
        away = (0.75, 0.25, -0.66)
        _streaks(r, [(p, q, (150, 20, 22)) for p, q, _u in
                     _spray(a, chest, away, 15, 3.0, 0.6, 11, 480, 0.012)], 0.012)
        _puffs(r, a, chest, (0.35, 0.1, -0.3), 5, 0.10, 380, (150, 26, 26), 0.30, 12)
    if LAND > t >= FIRE + 330:
        for x, z, rad in SPATTER:
            _spill(r, x, z, rad, BLOOD)
    a = t - LAND
    if a >= 0:                               # dust off the floor under him, coffee off the mug
        bx, _, bz = to3(*STATE._m1_george["pos"])
        _puffs(r, a, (bx + 0.3, 0.08, bz - 0.1), (0.0, 0.15, 0.0), 12, 0.34, 1200, (120, 120, 126), 0.50, 14)
    a = t - (FIRE + 560)
    mx, _, mz = to3(*STATE._m1_george["mug"])
    _streaks(r, [(p, q, (92, 54, 32)) for p, q, _u in
                 _spray(a, (mx, 0.06, mz), (-0.5, 0.9, 0.1), 16, 1.6, 0.5, 15, 700, 0.03)], 0.009)
    if a >= 0:
        _steam(r, t, (mx - 0.14, 0.0, mz - 0.06), 0.45)


def _street_rain(r, t):
    """Street rain as thin quads, so walls, door and Biribel hide it. The gameplay
    rain is a screen pass for a camera above the roofs."""
    from engine3d import Mesh
    rng = random.Random(41)
    m = Mesh()
    for _ in range(260):
        x, z = rng.uniform(2.0, 8.0), rng.uniform(-15.8, -8.0)
        y = 4.2 - (t * 0.0105 + rng.uniform(0.0, 4.2)) % 4.2
        m.face([(x, y, z), (x + 0.008, y, z), (x - 0.022, y + 0.26, z), (x - 0.030, y + 0.26, z)],
               (92, 108, 136), double=True, emissive=True)
    r.add_dynamic(m.verts, [(f[0], f[1], f[2], f[3], None, f[4]) for f in m.faces])


def _actors(t):
    def draw(r, flashes, tm):
        from cutscenes import m6fx3d as _fx
        k, swing = _door_swing(t)
        draw_leaf(r, k, swing)
        flashes.append({"pos": (6.3, 2.5, -20.4), "color": (214, 220, 236), "intensity": 0.95,
                        "range": 4.8})
        if t >= BURST:                   # the street: cold light behind Biribel, and the rain
            flashes.append({"pos": (DOOR[0] - 0.7, 1.9, DOOR[1] + 2.2), "color": (176, 204, 255),
                            "intensity": 0.45, "range": 5.0})
            _street_rain(r, t)
        if t < T_QUIET:
            _d3._put(r, _d3._mesh(("card", t >= PUNCH), lambda: _card_mesh(t >= PUNCH)), _card_at(t))
            flashes.append({"pos": (CLOCK_X - 0.5, 2.7, WALL_Z - 2.0), "color": (255, 232, 200),
                            "intensity": 0.6, "range": 3.4})
        if t >= LAND:
            draw_body(r, pool=STATE._m1_george["pool0"] * _ease(_k(t, LAND, T_END)))
        else:
            pose, pos, yaw, mug = _george_pose(t)
            r.add_sprite((pos[0], 0.02, pos[2]), td.shadow(0.42), layer=1, bias=-0.6)
            r.add_humanoid(george(t >= FIRE), pose, pos, yaw, rifle_on=False, shadow=(1, -0.5))
            if mug is not None:
                _mug(r, mug, yaw=george_mug_yaw(yaw))
            elif t >= FIRE:
                _mug_fall(r, t)
            if T_QUIET <= t < BURST and (t // 180) % 3:
                led = _led(pose, pos, yaw)
                r.add_sprite(led, _fx.glow((90, 255, 130), 0.03, tm, intensity=0.9, max_px=7),
                             layer=_fx.FX_LAYER)
        _biribel(r, t, flashes, tm)
        _film_fx(r, t, flashes, _george_pose(t)[3])
    return draw


def george_mug_yaw(yaw):
    """Handle toward the hand that holds it."""
    return yaw + 180.0


def _led(pose, pos, yaw):
    """World position of the radio's lamp on his shoulder."""
    places, _j, root = george().pose_world(pose, pos, yaw, rifle_on=False)
    _s, _p, m, org = next(pl for pl in places if pl[0] == 1)[:4]
    p = (-0.133, 0.49, 0.18)
    return tuple(root[i] + org[i] + m[3 * i] * p[0] + m[3 * i + 1] * p[1] + m[3 * i + 2] * p[2]
                 for i in range(3))


def _camera(t):
    x, z = STAND
    if t < T_QUIET:                          # over his left arm, at the card
        k = _ease(_k(t, 0, T_QUIET))
        eye = (CLOCK_X - 0.17, 1.70, WALL_Z - 0.97 + 0.07 * k)
        tgt = (CLOCK_X + 0.02, 1.605, WALL_Z - 0.17)
        shake = 0.006 * math.exp(-(t - PUNCH) / 60.0) if t >= PUNCH else 0.0
        return _FreeView((eye[0], eye[1] + shake, eye[2]), tgt, 42.0)
    if t < T_KICK:                           # George, the shut door behind him
        k = _k(t, T_QUIET, T_KICK)
        return _FreeView((6.15 - 0.05 * k, 1.62, -20.55 + 0.12 * k), (6.78, 1.53, -18.2), 52.0)
    roll = 0.0
    if t < T_SHOT:                           # past his shoulder to the door
        w = (t - BURST) / 1000.0
        a = 0.06 * math.exp(-7.0 * w) if w >= 0.0 else 0.0
        roll = 40.0 * a * math.sin(w * 60.0)
        return _FreeView((7.1, 1.60 + a * math.sin(w * 90.0), -21.2), (6.54, 1.33, -17.24), 50.0, roll)
    if t < FIRE - 40:                        # his face as he looks round
        return _FreeView((6.05, 1.80, -18.30), (7.40, 1.74, -18.45), 56.0)
    if t < T_FLOOR:                          # the two of them, side on
        w = max(0.0, (t - FIRE) / 1000.0)
        a = 0.035 * math.exp(-9.0 * w) if t >= FIRE else 0.0
        k = _ease(_k(t, FIRE + 60, LAND + 60))
        return _FreeView((7.15 + 0.2 * k, 1.62 + a * math.sin(w * 95.0), -22.3), (7.12 + 0.6 * k, 0.98 - 0.12 * k, -18.0), 58.0)
    g = STATE._m1_george
    gx, _, gz = to3(*g["pos"])
    k = _ease(_k(t, T_FLOOR, T_END))
    return _FreeView((gx - 0.10 + 0.12 * k, 2.15 - 0.15 * k, gz - 2.15 + 0.15 * k),
                     (gx - 0.10 + 0.08 * k, 0.10, gz + 0.02), 52.0)


def frame(surface, t):
    """Paint film millisecond ``t``. False when the renderer failed."""
    if getattr(STATE, "_m1_george", None) is None:
        return False
    # the grade has no depth: street lights would shine through the wall
    night = [l for l in _d3._night_lights() if l[1][2] < WALL_Z]
    film = {"night": night, "side_door": True}
    return _d3.render_world(surface, _camera(t), _actors(int(t)), film=film)
