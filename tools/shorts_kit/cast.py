"""Characters, faces and poses. No renderer needed, so tests can import it."""
import math
import sys
import zlib
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from cutscenes.cast3d import _attach, spec3d  # noqa: E402
from engine3d import EXPRESSIONS, Humanoid, Mesh, box, m_apply, rot_z, v_add  # noqa: E402
from engine3d.ik import solve_arm, solve_leg  # noqa: E402
from engine3d.rig import NEUTRAL, POSES, _orient_outward, cbox, pose_run, solve_look  # noqa: E402
from tools.sebi import SEBI, hat_trim  # noqa: E402

FLAT = ("front", "left", "right", "top", "bottom")
SOOT = (20, 21, 32)
# Characters that exist only in the Shorts. Everyone else comes from figure_kit by name.
EXTRA = {
    "george": dict(skin=(223, 157, 107), hair=(69, 32, 21), hair_style="crop", iris=(50, 84, 66), ears=True,
                   jacket=(53, 92, 136), vest=(28, 48, 80), pants=(28, 48, 80), boots=SOOT, moustache=(70, 32, 18),
                   brow_t=4, detail="hd", collar=True, cap=(28, 48, 80), cap_badge=(255, 189, 42), cap_band=SOOT,
                   belt=SOOT, buckle=(183, 113, 36), accent=(255, 189, 42), glove=(42, 31, 24)),
    "sebi": spec3d(SEBI, beanie=(218, 219, 218)),
}


def _blend(a, b, u):
    return tuple(round(p + (q - p) * u) for p, q in zip(a, b))


class KitRig(Humanoid):
    """Cast rig with a clearer talking mouth, movable eyes and closed joints."""

    def _face_parts(self):
        face, top, masked = super()._face_parts()
        exp = EXPRESSIONS.get(self._expression, EXPRESSIONS["neutral"])
        jaw = min(1.0, self._mouth_open + exp["mouth_open"])
        if jaw > .001 and not masked:
            def lip(m):
                xs, ys = [v[0] for v in m.verts], [v[1] for v in m.verts]
                return .044 < (min(ys) + max(ys)) / 2 < .076 and max(xs) - min(xs) < .1
            face = [m for m in face if not lip(m)]
            tall = .010 + .035 * jaw
            face.append(box((.067 - .008 * jaw) * exp["mouth_w"], tall, .004, (61, 26, 22),
                            center=(0, .066 - tall / 2, .122), skip=FLAT))
        gaze, iris = self.spec.get("_gaze", 0), self.spec.get("iris")
        if gaze and iris:
            for m in top:
                if m.faces and tuple(m.faces[0][1]) == tuple(iris):
                    m.verts = [(x + .0055 * gaze, y, z) for x, y, z in m.verts]
        return face, top, masked


def _round_joint(h, key, y):
    """Finish a limb with a half barrel round its hinge, so it bends like a joint: no open cup, no corners."""
    V, F = h._parts[key]
    end = [f for f in F if all(abs(V[i][1] - y) < .012 for i in f[0])]  # the flat cap at the hinge
    cap = max(end, key=lambda f: max(V[i][0] for i in f[0]) - min(V[i][0] for i in f[0]))
    rim = [V[i] for i in cap[0]]
    hx, hz = max(v[0] for v in rim), max(v[2] for v in rim)
    ex, ez = max(v[0] for v in rim if v[2] > hz - 1e-4), max(v[2] for v in rim if v[0] > hx - 1e-4)
    prof = [(hx, 0), (hx, ez), (ex, hz), (-ex, hz), (-hx, ez), (-hx, 0)]
    out, up, turns = Mesh(), 1 if y > -.1 else -1, 6
    for j in range(turns):
        a, b = math.pi * j / turns, math.pi * (j + 1) / turns
        for (x0, r0), (x1, r1) in zip(prof, prof[1:]):
            ring = [(x0, r0, a), (x0, r0, b), (x1, r1, b), (x1, r1, a)]
            q = list(dict.fromkeys((x, round(up * r * math.sin(t), 6) + HINGE[key], round(r * math.cos(t), 6)) for x, r, t in ring))
            if len(q) > 2:
                out.face(q, cap[1], cap[2], False, False)
    _join(h, key, [_orient_outward(out)])


HINGE = {"uarm": -.30, "farm": 0, "thigh": -.45, "shin": 0, "pelvis": 0}


def _waist(h):
    """Round the top of the hips and hang the belt on the torso, so leaning never pushes a corner out of the back."""
    V, F = h._parts["pelvis"]
    belt = {i for i, v in enumerate(V) if h.spec.get("belt") and round(abs(v[1] - .07), 4) in (.025, .0175)}
    T, G = h._parts["torso"]
    n = len(T)
    h._parts["torso"] = (T + V, G + [(tuple(i + n for i in f[0]), *f[1:]) for f in F if belt.issuperset(f[0])])
    h._parts["pelvis"] = ([(x, 0 if .08 < y < .12 else y, z) for x, y, z in V], [f for f in F if not belt.issuperset(f[0])])
    _drop_unused(h, "torso")
    _drop_unused(h, "pelvis")
    _round_joint(h, "pelvis", 0)


def _drop_unused(h, key):
    V, F = h._parts[key]
    used = {i: n for n, i in enumerate(sorted({i for f in F for i in f[0]}))}
    h._parts[key] = ([V[i] for i in used], [(tuple(used[i] for i in f[0]), *f[1:]) for f in F])
    h._uniq = None


def _close_joints(h):
    """Round every elbow, knee and waist, and fill the shoulders."""
    _waist(h)
    for key, y in (("uarm", -.305), ("farm", 0), ("thigh", -.45), ("shin", 0)):
        _round_joint(h, key, y)
    V, F = h._parts["uarm"]
    h._parts["uarm"] = ([(x, y + .035 * (y > -.04), z) for x, y, z in V], F)
    if h.spec.get("armband") in (None, h.spec["jacket"]):  # no real band: hide its square edges in the sleeve
        V, F = h._parts["uarm_acc"]
        h._parts["uarm_acc"] = ([(x * .5, y, z * .5) for x, y, z in V], F)
    # Fixed shoulder blocks fill the space between the coat and a raised sleeve.
    _join(h, "torso", [cbox(.135, .106, .116, h.spec["jacket"], center=(s * (h._sh - .0325), .485, 0), bevel=.02)
                       for s in (-1, 1)])


def _join(h, part, meshes, keep=None):
    V, F = h._parts[part]
    V2, F2 = h._flatten(meshes)
    n = len(V)
    F = F if keep is None else [f for f in F if keep([V[i] for i in f[0]])]
    h._parts[part] = (V + V2, F + [(tuple(i + n for i in f[0]), *f[1:]) for f in F2])
    h._uniq = None


def _yell(h, k):
    """Wide eyes and a dropped jaw built from the character's own colours. k is 0-1."""
    s = h.spec
    skin, brow = s["skin"], s.get("moustache") or s["hair"]
    shade, face, top = _blend(skin, (70, 24, 22), .42), [], []

    def d(to, x, y, w, t, c, r=0, z=.122):
        a = Mesh()
        a.add(box(w, t, .004, c, skip=FLAT), m=rot_z(r), t=(x, y, z))
        to.append(a)
    for e in (-1, 1):
        d(face, e * .049, .15, .06, .05, shade)
        d(top, e * .049, .15, .052, .043, (240, 233, 216), z=.1228)
        x = e * .049 + .006 * s.get("_gaze", 0)
        d(top, x, .149, .017, .02, s.get("iris") or (50, 84, 66), z=.1235)
        d(top, x, .149, .008, .011, (16, 14, 18), z=.1242)
        d(face, e * .051, .194 + .006 * k, .056, .015, brow, -e * 15)
        d(face, e * .077, .112, .012, .03, _blend(skin, (120, 50, 40), .2))
    lip, tall, n = .074, .034 + .074 * k, 9
    for j in range(n):
        u = (j + .5) / n
        half = (.026 + .02 * math.sin(math.pi * min(1, u * 1.05)) ** .6) * (1 - .12 * k)
        d(face, 0, lip - u * tall, 2 * half + .013, tall / n + .0016, shade)
        d(top, 0, lip - u * tall, 2 * half, tall / n + .0012, (74, 22, 26) if u < .3 else (46, 12, 18), z=.1232)
    d(face, 0, lip + .004, .05, .008, shade)
    d(face, 0, lip - tall - .004, .046, .009, shade)
    for x in (-.016, 0, .016):
        d(top, x, lip - .0075, .0145, .0115, (226, 214, 190), z=.1246)
    for j, w in enumerate((.034, .046, .05)):
        d(top, 0, lip - tall * .68 - j * tall * .095, w * (1 - .1 * k), tall * .1 + .001,
          [(196, 84, 84), (180, 70, 72), (156, 56, 60)][j], z=.1246)
    if s.get("moustache"):
        d(top, 0, .0925, .074, .017, brow, z=.1252)
        for e in (-1, 1):
            d(top, e * .043, .086, .02, .016, brow, e * 24, z=.1252)
    if s.get("glasses"):
        for e in (-1, 1):
            for x, y, w, t in ((0, .178, .068, .009), (0, .118, .068, .009), (-.032, .148, .009, .06), (.032, .148, .009, .06)):
                d(top, e * .05 + x, y, w, t, s["glasses"], z=.1256)
    h._parts["face"], h._parts["face2"] = h._flatten(face), h._flatten(top)
    drop = .018 + .064 * k
    # The stock chin sits where the open mouth goes, so leave it out.
    _join(h, "head", [box(.158, drop + .03, .176, skin, center=(0, .022 - drop / 2, .029)),
                      box(.1, .014, .012, _blend(skin, (0, 0, 0), .12), center=(0, .012 - drop, .117))],
          lambda f: not (min(v[2] for v in f) >= .108 and max(v[1] for v in f) < .05))


def _smug(h):
    """The character's own deadpan face, plus one raised brow and half a smirk."""
    s, new = h.spec, []
    skin, brow = s["skin"], s.get("moustache") or s["hair"]
    lip = _blend(skin, (60, 20, 20), .35)
    for x, y, w, t, c, r in ((-.05, .178, .062, .016, brow, -6), (.05, .196, .062, .016, brow, 7),
                             (-.006, .056, .05, .012, lip, 0), (.026, .0605, .02, .011, lip, 24)):
        m = Mesh()
        m.add(box(w, t, .004, c, skip=FLAT), m=rot_z(r), t=(x, y, .122))
        if y > .1 or not h._mouth_open:  # an open mouth keeps the talking shape
            new.append(m)

    def keep(f):
        y = sum(v[1] for v in f) / len(f)
        return not (y >= .17 or .044 < y < .076 and not h._mouth_open)
    _join(h, "face", new, keep)


@lru_cache(None)
def rig(who, face="neutral", jaw=0.0, gaze=0, rifle=None, outfit=()):
    """A character. face: any engine expression, or yell / smug. jaw 0-1 in quarters,
    gaze -2..2 moves the eyes. outfit: sorted (key, value) pairs over the spec."""
    spec = dict(EXTRA[who]) if who in EXTRA else spec3d(who)
    spec.update(dict(outfit), detail="hd", _gaze=gaze, _face=(face, jaw),
                expression={"yell": "surprised", "smug": "neutral"}.get(face, face), mouth_open=jaw)
    if rifle == "os12":
        spec["rifle"] = rifle
    if face == "yell":
        spec["cig"] = None
    h = KitRig(spec)
    if face == "yell":
        _yell(h, jaw)
    elif face == "smug":
        _smug(h)
    _close_joints(h)
    return _attach(h, rifle) if rifle and rifle != "os12" else h


@lru_cache(None)
def beanie():
    return hat_trim()


# ---- poses ----------------------------------------------------------------
# Named places on a body a hand can go to: part, then a point in that part's frame.
SPOTS = dict(mouth=("head", (0, .05, .185)), mouth_l=("head", (-.02, .05, .17)), mouth_r=("head", (.02, .05, .25)),
             zip_a=("head", (-.07, .05, .19)), zip_b=("head", (.12, .05, .18)), brow=("head", (0, .19, .19)), chin=("head", (.02, -.01, .17)),
             ear_l=("head", (-.19, .13, .02)), ear_r=("head", (.19, .13, .02)), crown_l=("head", (-.12, .34, 0)),
             crown_r=("head", (.12, .34, 0)), hip_l=("pelvis", (-.25, .08, .03)), hip_r=("pelvis", (.25, .08, .03)),
             fold_l=("torso", (.10, .25, .235)), fold_r=("torso", (-.10, .32, .25)), heart=("torso", (-.05, .38, .22)),
             belly=("torso", (0, .16, .21)))
OUT_ELBOWS = {"l": (-1, -.15, -.45), "r": (1, -.15, -.45)}
LOW_ELBOWS = {"l": (-.45, -1, .1), "r": (.45, -1, .1)}  # keeps the forearm off the face
# Poses beyond the engine's own list. l / r put that hand on a SPOT.
KIT_POSES = {
    "relax": dict(spine=2, lsh_p=6, rsh_p=10, lsh_r=9, rsh_r=7, lel=14, rel=20, lhip_r=4, rhip_r=5, rhip_p=3, rkn=5),
    "lean_in": dict(spine=17, head_p=-9, lsh_p=-8, rsh_p=-8, lel=24, rel=24, lhip_p=14, rhip_p=-8, lkn=10, rkn=6),
    "recoil": dict(spine=-15, head_p=9, lsh_p=52, rsh_p=46, lsh_r=26, rsh_r=30, lel=78, rel=84, lhip_p=14, rhip_p=-14,
                   lkn=8, rkn=22),
    "shrug": dict(spine=1, spine_r=3, head_p=3, lsh_p=20, rsh_p=20, lsh_r=30, rsh_r=30, lel=98, rel=98, lsh_y=-62, rsh_y=62),
    "point": dict(spine=5, twist=-9, rsh_p=88, rsh_r=3, rel=3, lsh_p=-10, lsh_r=14, lel=34, lhip_p=8, rhip_p=-6, lkn=7),
    "point_up": dict(spine=-2, rsh_p=164, rsh_r=9, rel=6, l="hip_l", lhip_r=5, rhip_r=5),
    "hands_up": dict(spine=-3, lsh_p=30, rsh_p=30, lsh_r=112, rsh_r=112, lel=66, rel=66, lhip_r=6, rhip_r=6),
    "surrender": dict(spine=-4, lsh_r=158, rsh_r=158, lel=20, rel=20, lhip_r=6, rhip_r=6),
    "cheer": dict(spine=-7, head_p=-9, lsh_r=150, rsh_r=150, lel=8, rel=8, lhip_r=9, rhip_r=9),
    "crossed": dict(spine=-2, l="fold_l", r="fold_r", lhip_r=6, rhip_r=6),
    "hips": dict(spine=-1, l="hip_l", r="hip_r", lhip_r=7, rhip_r=7),
    "shh": dict(spine=9, head_p=5, r="mouth", lsh_p=-6, lsh_r=18, lel=36, lhip_p=8, rhip_p=-8, lkn=12, rkn=10),
    "gag": dict(spine=7, head_p=6, l="mouth_l", r="mouth_r", lhip_p=6, rhip_p=-4, lkn=12, rkn=12),
    "facepalm": dict(spine=11, head_p=19, r="brow", lsh_p=4, lel=12),
    "think": dict(spine=4, head_p=5, head_y=-9, r="chin", l="belly", lhip_r=4, rhip_r=5),
    "despair": dict(spine=13, head_p=15, l="crown_l", r="crown_r", lkn=10, rkn=10, lhip_p=6, rhip_p=6),
    "sneak": dict(spine=29, head_p=-17, twist=7, lsh_p=52, rsh_p=34, lsh_r=16, rsh_r=22, lel=88, rel=96, lhip_p=58,
                  lkn=64, rhip_p=10, rkn=54),
    "tiptoe": dict(spine=11, head_p=-5, lsh_p=30, rsh_p=30, lsh_r=30, rsh_r=30, lel=98, rel=98, lhip_p=40, lkn=66, lank=-20,
                   rhip_p=2, rkn=6, rank=26),
    "back_wall": dict(spine=-5, head_y=50, lsh_r=40, rsh_r=40, lsh_p=-10, rsh_p=-10, lel=6, rel=6, lhip_r=9, rhip_r=9),
    "sit": dict(spine=2, lhip_p=88, rhip_p=88, lkn=88, rkn=88, lsh_p=34, rsh_p=34, lel=42, rel=42),
    "carry": dict(spine=-7, lsh_p=48, rsh_p=48, lsh_r=6, rsh_r=6, lel=62, rel=62, lkn=6, rkn=6),
    "salute": dict(spine=-3, r="ear_r", lsh_p=0, lsh_r=4, lel=4),
    "tall": dict(spine=-3, head_p=-3, lsh_p=-3, rsh_p=-3, lsh_r=5, rsh_r=5, lel=6, rel=6),
}


def _frames(h, p, pos=(0, 0, 0), yaw=0):
    parts, joints, off = h.pose_world(p, pos, yaw, False)
    return {q[1]: (q[2], v_add(q[3], off)) for q in parts if q[1] in ("head", "torso", "pelvis")}, joints


def spot(h, p, name, pos=(0, 0, 0), yaw=0):
    """World point of a SPOT on a posed character."""
    part, at = SPOTS[name]
    M, o = _frames(h, p, pos, yaw)[0][part]
    return v_add(o, m_apply(M, at))


_solved = {}


def pose(h, spec):
    """Name, dict, or (name, changes) -> full angle dict with hands solved onto their spots."""
    name, extra = spec if isinstance(spec, tuple) else (spec, {})
    if isinstance(name, dict):
        name, extra = "stand", {**name, **extra}
    key = (h._scale, h._sh, name, repr(sorted(extra.items())))
    if key not in _solved:
        if name not in KIT_POSES and name not in POSES:
            raise KeyError(f"no pose called {name!r}")
        p = {**KIT_POSES.get(name, POSES.get(name)), **extra}
        hands = {s: p.pop(s) for s in "lr" if s in p}
        unknown = p.keys() - NEUTRAL.keys()
        if unknown:
            raise KeyError(f"the rig has no {sorted(unknown)}")
        p = {**NEUTRAL, **p}
        for s, at in hands.items():
            p = {**NEUTRAL, **solve_arm(h, p, (0, 0, 0), 0, s, spot(h, p, at),
                                             (LOW_ELBOWS if at.startswith(("mouth", "zip", "chin", "brow")) else OUT_ELBOWS)[s])}
        # Take the short way round when two poses are blended.
        _solved[key] = {k: (v + 180) % 360 - 180 if k[1:] in ("sh_p", "sh_r", "sh_y") else v for k, v in p.items()}
    return dict(_solved[key])


def _snap(x, over):
    """Slow out, quick through the middle, a small overshoot, then settle."""
    x = max(0.0, min(1.0, x))
    x = x * x * (3 - 2 * x)
    return 1 + (over + 1) * (x - 1) ** 3 + over * (x - 1) ** 2


def act(h, u, *beats, over=1.1):
    """Pose at time u from beats (start, pose[, seconds to get there]). The first is where they begin."""
    p = pose(h, beats[0][1])
    for b in beats[1:]:
        start, to, move = (*b, .32)[:3]
        if u <= start:
            break
        q, v = pose(h, to), _snap((u - start) / move, over)
        p = {k: p.get(k, 0) + (q.get(k, 0) - p.get(k, 0)) * v for k in {*p, *q}}
    return p


def run(dist, lean=18, stride=1.9, **over):
    """Running pose for metres travelled."""
    return {**NEUTRAL, **pose_run(dist / stride * math.tau, lean), **over}


# step: metres per step. beat: seconds per step. swing: share of a step a foot spends in the air.
# lift: extra foot height. land / push / hold: foot pitch at contact, at push-off and while standing (heel up is +).
# hips: standing height of the pelvis. dip: how far it drops at each contact. pause: 0-1, how long a step lingers.
GAITS = {
    "walk": dict(step=.62, beat=.52, swing=.78, lift=.035, land=-20, push=38, hold=0, hips=1.03, dip=.03, pause=0,
                 spine=4, bob=1.5, turn=4.5, sway=2, arm=26, arm_p=6, arm_r=8, el=16, el_swing=22, wide=.085),
    "stomp": dict(step=.66, beat=.5, swing=.72, lift=.12, land=-14, push=30, hold=0, hips=1.02, dip=.055, pause=.35,
                  spine=9, bob=5, turn=6, sway=3, arm=34, arm_p=8, arm_r=14, el=38, el_swing=26, wide=.11),
    "tiptoe": dict(step=.34, beat=.46, swing=.62, lift=.15, land=30, push=44, hold=34, hips=1.09, dip=.055, pause=.5,
                   spine=15, bob=4, turn=4, sway=3, arm=7, arm_p=26, arm_r=26, el=104, el_swing=8, wide=.07),
    "sneak": dict(step=.52, beat=.85, swing=.66, lift=.2, land=16, push=40, hold=0, hips=.94, dip=.05, pause=.6,
                  spine=27, bob=6, turn=8, sway=4, arm=30, arm_p=38, arm_r=18, el=82, el_swing=22, wide=.09),
}
ANKLE, HEEL, TOE = .1, -.084, .184  # sole height and ends, seen from the ankle


def _smooth(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def _ankle(at, pitch):
    """Ankle (forward, up) for a foot whose flat sole would have its ankle over `at`, rolled on its toe or heel."""
    a, z = math.radians(pitch), TOE if pitch > 0 else HEEL
    return at + z - (z * math.cos(a) - ANKLE * math.sin(a)), ANKLE * math.cos(a) + z * math.sin(a)


def walk(who, u, start, end, seconds=None, style="walk", **over):
    """Walk from start to end, beginning and ending at a stand. -> (pos, yaw, pose)

    Each foot is planted on the floor and stays there until its next step. Use steps(...) for footstep sounds.
    A walk that should already be moving starts outside the frame or at a negative u."""
    g, h = GAITS[style], rig(who)
    k = h._scale
    far = math.dist((start[0], start[2]), (end[0], end[2])) / k
    n = max(1, round(far / g["step"]))
    size = far / n
    c = max(0.0, min(n + 1.0, u / (seconds or (n + 1) * g["beat"]) * (n + 1)))
    whole = min(int(c), n)
    c = whole + (c - whole) * (1 - g["pause"]) + _smooth(c - whole) * g["pause"]
    air, live = g["swing"], _smooth(c) * _smooth(n + 1 - c)

    def plant(j):
        return size * max(0, min(n, j))

    def trunk(c):  # speeds up over the first step, keeps its pace, slows over the last one
        return size * (c * c / 2 if c < 1 else c - .5 if c < n else n - (n + 1 - c) ** 2 / 2)
    body, feet = trunk(c), {}
    for side, odd in (("r", 1), ("l", 0)):
        j = max(odd, 2 * math.floor((c + air - odd) / 2) + odd)   # the step this foot is on or has just made
        if j > n + 1:
            j -= 2
        up, down = j - air, float(j)
        hold = g["hold"] * live

        def push(j):  # how strongly the foot leaves the floor before step j
            return max(0.0, min(1.0, (trunk(j - air) - plant(j - 2)) / (.72 * size))) if j <= n + 1 else 0.0

        def land(j):
            return max(0.0, min(1.0, (plant(j) - trunk(j)) / (.5 * size)))
        off, on = hold + (g["push"] - hold) * push(j), hold + (g["land"] - hold) * land(j)
        if up < c < down:
            q = (c - up) / air
            pitch = off + (on - off) * _smooth(q)
            a, b = _ankle(plant(j - 2), off), _ankle(plant(j), on)
            z = a[0] + (b[0] - a[0]) * _smooth(q)
            y = max(_ankle(0, pitch)[1], a[1] + (b[1] - a[1]) * q) + g["lift"] * math.sin(math.pi * q) ** 1.3
            planted = False
        else:
            at = plant(j if c >= down else j - 2)
            nxt = j + 2 if c >= down else j
            pitch = hold + (on - hold) * (1 - _smooth((c - down) / .24)) if c >= down else hold
            away = hold + (g["push"] - hold) * push(nxt)
            pitch += (away - hold) * _smooth(1 - (nxt - air - c) / .5) if nxt <= n + 1 else 0
            z, y = _ankle(at, pitch)
            planted = True
        feet[side] = (z - body, y, pitch, planted)
    lead = max(-1.0, min(1.0, (feet["l"][0] - feet["r"][0]) / size)) * live   # +1 with the left foot in front
    turn = g["turn"] * lead
    low = live * (.5 + .5 * math.cos(math.tau * (c - .1)))      # deepest just after a foot lands
    stand = 1.03
    hips = stand + (g["hips"] - stand) * live - g["dip"] * low
    for z, y, _, planted in feet.values():
        if planted:
            hips = min(hips, y + .04 + math.sqrt(max(.01, .893 ** 2 - z * z)))
    p = {**NEUTRAL, "lift": 0, "spine": 2 + (g["spine"] - 2) * live + g["bob"] * low, "spine_r": g["sway"] * live * math.cos(math.pi * c),
         "twist": -2.1 * turn, "head_y": 1.1 * turn}
    p["head_p"] = -.62 * p["spine"] + .6 * g["bob"] * live * math.cos(math.tau * (c - .28))
    a = math.radians(turn)
    for side, sx in (("l", -1), ("r", 1)):
        z, y, pitch, _ = feet[side]
        x = sx * (.1 + (g["wide"] - .1) * live)
        x, z = x * math.cos(a) - z * math.sin(a) - sx * .1, x * math.sin(a) + z * math.cos(a)
        down = math.hypot(x, y - hips + .04)
        r = min(.899, math.hypot(down, z))
        knee = 2 * math.degrees(math.acos(r / .9))
        swing = lead * sx
        p.update({side + "hip_r": sx * math.degrees(math.atan2(x, hips - .04 - y)), side + "kn": knee,
                  side + "hip_p": math.degrees(math.atan2(z, down)) + knee / 2, side + "ank": pitch,
                  side + "sh_p": 6 + (g["arm_p"] - 6) * live + g["arm"] * swing, side + "sh_r": g["arm_r"],
                  side + "el": 14 + (g["el"] - 14) * live + g["el_swing"] * max(-.4, swing)})
    f = body / far if far else 0
    pos = tuple(s + (e - s) * f for s, e in zip(start, end))
    return pos, math.degrees(math.atan2(end[0] - start[0], end[2] - start[2])) + turn, {**p, **over}


def steps(who, start, end, seconds=None, style="walk"):
    """Seconds at which each foot of the same walk lands, for footstep sounds."""
    g = GAITS[style]
    n = max(1, round(math.dist((start[0], start[2]), (end[0], end[2])) / rig(who)._scale / g["step"]))
    beat = (seconds or (n + 1) * g["beat"]) / (n + 1)
    return [beat * j for j in range(1, n + 2)]


def alive(p, t, who, amount=1.0):
    """Breathing and small weight shifts, different for each character."""
    s = zlib.crc32(who.encode()) % 100
    p = dict(p)
    p["spine"] = p.get("spine", 3) + amount * .9 * math.sin(1.9 * t + s)
    p["spine_r"] = p.get("spine_r", 0) + amount * .7 * math.sin(.83 * t + s)
    p["head_y"] = p.get("head_y", 0) + amount * 1.8 * math.sin(.71 * t + 2 * s)
    p["head_p"] = p.get("head_p", 0) + amount * .9 * math.sin(1.13 * t + 3 * s)
    return p


def blinking(t, who):
    """True for a tenth of a second every two to three seconds."""
    s = zlib.crc32(who.encode()) % 97
    return (t + s * .137) % (2.3 + s % 7 * .13) < .1


def look_at(h, p, pos, yaw, target):
    """Turn the head toward a world point."""
    eye = h.pose_world(p, pos, yaw, False)[1]["head"]
    hy, hp = solve_look(eye, target, yaw + p.get("twist", 0))
    return {**p, "head_y": hy, "head_p": hp - p.get("spine", 0)}


ELBOWS = {"l": (-.8, -1, -.25), "r": (.8, -1, -.25)}


def reach(h, p, pos, yaw, **hands):
    """Put hands (l=, r=) on world points. -> pose, worst miss in metres."""
    miss = 0.0
    for s, to in hands.items():
        p = {**NEUTRAL, **solve_arm(h, p, pos, yaw, s, to, ELBOWS[s])}
    joints = h.pose_world(p, pos, yaw, False)[1]
    for s, to in hands.items():
        miss = max(miss, math.dist(joints[s + "hand"], to))
    return p, miss


def step(h, p, pos, yaw, **feet):
    """Put ankles (l=, r=) on world points."""
    for s, to in feet.items():
        p = {**NEUTRAL, **solve_leg(h, p, pos, yaw, s, to)}
    return p


BODY = ("pelvis", "torso", "head", "uarm", "farm", "thigh", "shin", "foot")


@lru_cache(None)
def _bounds(h, key):
    V = h._parts[key][0]
    lo, hi = [min(v[k] for v in V) for k in range(3)], [max(v[k] for v in V) for k in range(3)]
    return tuple((a + b) / 2 for a, b in zip(lo, hi)), tuple((b - a) / 2 for a, b in zip(lo, hi))


def solids(h, p, pos, yaw):
    """Oriented boxes round every limb: (part, centre, 3 unit axes, 3 half sizes)."""
    parts, _, off = h.pose_world(p, pos, yaw, False)
    out = []
    for slot, key, M, o, *_ in parts:
        if key not in BODY:
            continue
        c, half = _bounds(h, key)
        axes = [(M[k], M[k + 3], M[k + 6]) for k in range(3)]
        size = [math.hypot(*a) for a in axes]
        side = "l" if 4 <= slot <= 9 else "r" if 10 <= slot <= 15 else ""
        out.append((side + key, v_add(v_add(o, off), m_apply(M, c)),
                    tuple(tuple(x / s for x in a) for a, s in zip(axes, size)),
                    tuple(a * s for a, s in zip(half, size))))
    return out
