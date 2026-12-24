"""M6 finale, staged inside the playable yard: boarding and the flight out.

One clock runs from the moment he reaches Maru's gunship:

* ``yard3d`` plays the boarding with no cut: the lens eases off his shoulder,
  he leaps into the bay and the skids leave the snow.
* The film ``m6_helicopter`` picks the same clock up at ``CUT_C`` and draws it
  through the same ``YardScene``: the gunship leaving, seen from the tracks,
  then the yard falling away under the open bay.

``c`` is seconds since lift-off (negative while he boards).  Everything here
is a pure function of the state made by ``begin``, so a film frame can be
drawn at any time.  Hull points are airframe-local: +z nose, +x the bay with
the pintle, ``s`` = +1/-1 for the side he came in on.
"""
import math

from engine3d import NEUTRAL, POSES, blend, clamp
from engine3d.core import m_apply, m_mul, rot_x, rot_y, rot_z

from . import train3d as T

_w = T._w
_fx = T._fx
_ss = T._smooth

FILM_MS = 8800                  # the m6_helicopter shot's min_ms
CUT_C = 1.0                     # the film takes over this long after lift-off
BAY_C = CUT_C + 3.7             # its cut into the bay
END_C = CUT_C + FILM_MS / 1000.0
FADE_S = 0.9

HUD_S = 0.3
RUN_V = 5.4                     # m/s, his sprint
LEAP_S = 0.60
SETTLE_M = 0.70                 # the skids go down for him
LENS_Z = -8.05                  # north of the parked consist's flank
BAR_H = 80                      # the cutscene player's letterbox (LETTER_H)

LZ_YAW = 112.0
HOVER_T = 5.0                   # a film started on its own: skids are down,
ARRIVE = (6.6, 0.04, -4.4)      # and he comes in from the siding's east end
FLOOR_Y = 0.574                 # bay floor above the skids
OUTSIDE = (1.62, -0.28)         # where he leaves the snow (x * s, z)
SEAT = (0.34, -0.52)            # where he kneels in the bay (x * s, z)

_LEAP = dict(spine=36, head_p=-16, lhip_p=104, lkn=112, rhip_p=26, rkn=84,
             rank=24)
_KNEEL = {k: POSES["kneel"].get(k, NEUTRAL[k])
          for k in ("lhip_p", "lkn", "rhip_p", "rkn", "lhip_r", "rhip_r",
                    "lank", "rank") if k in NEUTRAL}


def _mix(a, b, k):
    return tuple(p + (q - p) * k for p, q in zip(a, b))


# ── the airframe ──────────────────────────────────────────────────────────
def hull(pos, yaw, pitch=0.0, roll=0.0):
    """Local -> world for exactly the matrix ``put_maru_gunship`` draws."""
    m = m_mul(rot_y(yaw), m_mul(rot_x(pitch), rot_z(roll)))

    def L(x, y, z):
        v = m_apply(m, (x, y, z))
        return (pos[0] + v[0], pos[1] + v[1], pos[2] + v[2])
    return L


def _climb(c):
    c = max(0.0, c)
    return 3.2 * (c - 2.2 * (1.0 - math.exp(-c / 2.2)))


def _turn(c):
    return 84.0 * _ss(3.2, 10.5, c)


_PATH = []
_STEP = 0.02


def _drift(c):
    """Ground track since lift-off (dx, dz): down the tracks, then south.
    The nose swings toward ``s`` instead, so his side keeps facing the yard."""
    if not _PATH:
        x = z = 0.0
        for i in range(int((END_C + 1.0) / _STEP) + 2):
            _PATH.append((x, z))
            t = i * _STEP
            v = 8.0 * _ss(1.1, 6.5, t) * _STEP
            h = math.radians(LZ_YAW + _turn(t))
            x, z = x + math.sin(h) * v, z + math.cos(h) * v
    f = clamp(c / _STEP, 0.0, len(_PATH) - 1.001)
    i = int(f)
    return _mix(_PATH[i], _PATH[i + 1], f - i)


def fly(ex, pos, yaw, pitch, roll):
    """The hover ``yard3d`` flies, carried on through the boarding and out."""
    c, s = ex["x"] - ex["lift"], ex["s"]
    calm = 1.0 - 0.75 * _ss(0.0, ex["lift"], ex["x"])
    dx, dz = _drift(c)
    y = pos[1] - SETTLE_M * _ss(0.0, 0.9, ex["x"]) + _climb(c)
    return ((pos[0] + dx, y, pos[2] + dz),
            LZ_YAW + (yaw - LZ_YAW) * calm + s * _turn(c),
            pitch * calm - 2.5 * _ss(0.0, 0.7, c) * (1.0 - _ss(0.7, 1.8, c))
            + 7.0 * _ss(1.0, 3.0, c) * (1.0 - 0.6 * _ss(4.5, 8.0, c)),
            roll * calm + s * 8.0 * _ss(3.2, 5.6, c))


# ── him ───────────────────────────────────────────────────────────────────
def begin(sc, lz, cam):
    """State for one finale from the live scene (he is at ``sc.pos``)."""
    L = hull((lz[0], 0.0, lz[2]), LZ_YAW)
    ax, az = L(1, 0, 0), L(0, 0, 1)
    rel = (sc.pos[0] - lz[0], sc.pos[2] - lz[2])
    lx = rel[0] * (ax[0] - lz[0]) + rel[1] * (ax[2] - lz[2])
    nose = rel[0] * (az[0] - lz[0]) + rel[1] * (az[2] - lz[2])
    s = 1.0 if lx >= 0.0 else -1.0
    pts = [(sc.pos[0], sc.pos[2])]
    for x, z in ([(1.9, 1.7)] if nose > 2.0 else []) + [OUTSIDE]:
        p = L(x * s, 0.0, z)
        pts.append((p[0], p[2]))
    legs = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
    run = clamp(sum(legs) / RUN_V, 0.45, 1.4)
    return {"x": 0.0, "s": s, "pts": pts, "legs": legs, "run": run,
            "lift": run + LEAP_S + 0.35, "cam": cam, "t0": sc.t,
            "e0": sc.exfil_t, "film": False}


def _on_run(ex, k):
    d = clamp(k, 0.0, 1.0) * sum(ex["legs"])
    for a, b, n in zip(ex["pts"], ex["pts"][1:], ex["legs"]):
        if d <= n or b == ex["pts"][-1]:
            return _mix(a, b, clamp(d / max(n, 1e-6), 0.0, 1.0))
        d -= n


def body(ex, L, hyaw, ground):
    """(pos, body yaw, running) of Biribel at ``ex['x']``."""
    x, s = ex["x"], ex["s"]
    if x < ex["run"]:
        px, pz = _on_run(ex, x / ex["run"])
        qx, qz = _on_run(ex, x / ex["run"] + 0.02)
        if math.hypot(qx - px, qz - pz) < 1e-4:
            (px0, pz0), (qx, qz) = ex["pts"][-2:]
            return (px, ground(px, pz), pz), _w.yaw_to((px0, 0, pz0), (qx, 0, qz)), True
        return (px, ground(px, pz), pz), _w.yaw_to((px, 0, pz), (qx, 0, qz)), True
    seat = L(SEAT[0] * s, FLOOR_Y, SEAT[1])
    inward = hyaw - 90.0 * s
    u = (x - ex["run"]) / LEAP_S
    if u < 1.0:
        px, pz = ex["pts"][-1]
        p = _mix((px, ground(px, pz), pz), seat, u)
        return (p[0], p[1] + 0.95 * u * (1.0 - u), p[2]), inward, False
    # he turns past Maru, back to the bulkhead, the open side at his shoulder
    turn = _ss(0.10, 0.95, x - ex["run"] - LEAP_S)
    return seat, inward + 128.0 * s * turn, False


def pose(ex, running):
    """The legs and torso ``running`` hands over to: leap, land, kneel."""
    x = ex["x"] - ex["run"]
    if x <= -0.12:
        return running
    p = blend(running, _LEAP, _ss(-0.12, 0.20, x))
    p = blend(p, "crouch", _ss(LEAP_S * 0.72, LEAP_S + 0.10, x))
    return blend(p, dict(_KNEEL, spine=9.0, head_p=0.0, lift=0.0),
                 _ss(LEAP_S + 0.15, LEAP_S + 0.85, x))


def gaze(ex):
    """(head yaw, head pitch) off his body once he is in the bay: down at the
    yard, and at the last he turns away from it."""
    c = ex["x"] - ex["lift"]
    away = _ss(BAY_C + 2.2, BAY_C + 3.3, c)
    return ex["s"] * (46.0 - 62.0 * away), 6.0 + 9.0 * away


# ── the lens ──────────────────────────────────────────────────────────────
def camera(ex, L, lz, him):
    """(eye, target, fov, roll) for the boarding and both film shots."""
    x, s = ex["x"], ex["s"]
    c = x - ex["lift"]
    if not ex["film"]:
        G = hull((lz[0], 0.22, lz[2]), LZ_YAW)
        rise = 0.75 * _climb(c)
        eye = G(5.15 * s, 1.40, 2.0)
        door = G(0.1 * s, 1.22, 0.25)
        eye = (eye[0], eye[1] + 0.25 * rise, eye[2])
        door = (door[0], door[1] + rise, door[2])
        k = _ss(0.0, ex["run"] + 0.45, x)
        e0, t0, f0 = ex["cam"]
        # swing wide of the nose, and stay off the freight cars
        wide = G(4.4 * s, 1.60, 6.0)
        e = _mix(_mix(e0, wide, k), _mix(wide, eye, k), k)
        e = (e[0], e[1], max(e[2], LENS_Z))
        # follow him in, then settle on the bay; directions, not points, so
        # the hand-over pans and never whips
        tgt = _mix((him[0], him[1] + 1.15, him[2]), door,
                   _ss(ex["run"] * 0.5, ex["run"] + LEAP_S, x))
        d0 = _unit(tuple(t0[i] - e0[i] for i in range(3)))
        d1 = _unit(tuple(tgt[i] - e[i] for i in range(3)))
        d = _unit(_mix(d0, d1, _ss(0.0, min(0.55, ex["run"]), x)))
        return e, tuple(e[i] + 10.0 * d[i] for i in range(3)), f0 + (56.0 - f0) * k, 0.0
    if c < BAY_C:
        q = _ss(CUT_C, BAY_C, c)
        eye = (-12.6 + 1.0 * q, 1.55 + 0.25 * q, -5.9)
        tgt = _mix((3.0, 1.6, -2.6), L(0.0, 1.3, 0.0), 0.50 + 0.20 * q)
        return eye, tgt, 47.0 + 13.0 * q, 0.0
    q = _ss(BAY_C, END_C, c)
    eye = L((-1.00 + 0.12 * q) * s, 1.60, 1.12 - 0.10 * q)
    tgt = L(0.92 * s, 1.40, -0.62)
    return eye, tgt, 72.0 - 5.0 * q, _bank(eye, tgt, L)


def face(ex):
    done = ex["film"] and ex["x"] - ex["lift"] > BAY_C + 2.4
    return "sad" if done else "angry"


def in_bay(ex):
    return ex["film"] and ex["x"] - ex["lift"] >= BAY_C


def film_k(ex):
    return _ss(0.0, 0.9, ex["x"])


def inside_head(eye, pos):
    """The first-person view hands over from inside his own head."""
    return math.dist(eye, (pos[0], pos[1] + 1.5, pos[2])) < 0.95


def _unit(v):
    n = math.sqrt(sum(a * a for a in v)) or 1.0
    return tuple(a / n for a in v)


def _bank(eye, tgt, L):
    """Camera roll that keeps the lens bolted to the airframe (degrees)."""
    f = _unit(tuple(tgt[i] - eye[i] for i in range(3)))
    o, u = L(0, 0, 0), L(0, 1, 0)
    up = tuple(u[i] - o[i] for i in range(3))
    # f x world up, and the level up vector it leaves
    side = _unit((-f[2], 0.0, f[0]))
    lvl = (side[1] * f[2] - side[2] * f[1], side[2] * f[0] - side[0] * f[2],
           side[0] * f[1] - side[1] * f[0])
    return math.degrees(math.atan2(sum(up[i] * side[i] for i in range(3)),
                                   sum(up[i] * lvl[i] for i in range(3))))


# ── light, men, frame ─────────────────────────────────────────────────────
def lights(ex, L):
    """Practicals that travel with the bay, so he reads against the night."""
    s = ex["s"]
    k = _ss(0.0, 0.8, ex["x"])
    # the port bay faces away from the moon: give it a fill of its own
    fill = [{"pos": L(0.75, 1.55, 0.95), "color": (196, 176, 176),
             "intensity": 1.1, "range": 3.4}] if s < 0 and in_bay(ex) else []
    return fill + [
        {"pos": L(0.0, 2.02, -0.10), "color": (255, 92, 62),
         "intensity": 0.95 * k, "range": 2.6},
        {"pos": L(-0.10, 1.45, 1.55), "color": (92, 214, 150),
         "intensity": 0.55 * k, "range": 2.4},
        {"pos": L(1.9 * s, 1.75, 0.75), "color": (178, 202, 244),
         "intensity": (1.15 if s > 0 else 2.1) * k, "range": 4.2},
        {"pos": L(1.5 * s, 0.35, -1.5), "color": (255, 186, 112),
         "intensity": 0.60 * k, "range": 3.2},
    ]


# only kinds the exfil wave already fields: a new one would build its mesh
# on the film's first frame
_FILM_GUARDS = (("rifle", (-5.4, -4.9)), ("rusher", (-1.4, 0.9)),
                ("rifle", (8.6, -6.6)), ("rusher", (-8.2, -1.2)))


def film_guards(sc, make):
    """The men still up stay where they were; the rest of four run in."""
    alive = [g for g in sc.guards if g["alive"]]
    dead = [g for g in sc.guards if not g["alive"]]
    for i, (kind, (x, z)) in enumerate(_FILM_GUARDS[len(alive):]):
        alive.append(make(9, i, (kind, (x, 0.04, z), (), "stand", False, 0.0), sc.t))
    return dead + alive


def shoot(sc, target, ground):
    """Film clock only: every standing Guard fires bursts up at the gunship."""
    t = sc.exit["x"]
    sc.tracers = []
    for i, g in enumerate(sc.guards):
        if not g["alive"]:
            continue
        x, _y, z = g["pos"]
        g["pos"] = (x, ground(x, z), z)
        g["moving"], g["stance"], g["pose"] = False, "aim", None
        g["yaw"] = _w.yaw_to((x, 0, z), (target[0], 0, target[2]))
        flat = math.hypot(target[0] - x, target[2] - z)
        g["lean"] = clamp(math.degrees(math.atan2(target[1] - 1.4, flat)), 0.0, 34.0)
        g["last_shot_t"] = -9.0
        ph = (t + 0.47 * i) % 1.35
        n = int(ph / 0.11)
        if n > 4:
            continue
        shot = sc.t - (ph - n * 0.11)
        g["last_shot_t"] = shot
        src = (x, g["pos"][1] + 1.45, z)
        w = 1.1 + 0.5 * ((i + n) % 3)
        a = 2.4 * n + 1.7 * i + math.floor(t + 0.47 * i)
        dst = (target[0] + math.cos(a) * w, target[1] + 1.2 + math.sin(a) * w,
               target[2] + math.sin(a * 1.7) * w)
        g["shot_dir"] = tuple(dst[j] - src[j] for j in range(3))
        sc.tracers.append((shot, src, dst, (255, 208, 150)))


def bars(surface, ex):
    """Letterbox sliding in to exactly where the cutscene player keeps it."""
    w, h = surface.get_size()
    n = int(round(BAR_H * _ss(0.0, 0.8, ex["x"])))
    if n > 0:
        surface.fill((0, 0, 0), (0, 0, w, n))
        surface.fill((0, 0, 0), (0, h - n, w, n))
    if ex["film"]:
        k = _ss(END_C - FADE_S, END_C - 0.1, ex["x"] - ex["lift"])
        if k > 0.0:
            m = int(255 * (1.0 - k))
            surface.fill((m, m, m), special_flags=T.pygame.BLEND_MULT)
