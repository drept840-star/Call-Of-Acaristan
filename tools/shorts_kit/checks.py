"""What a viewer would call a mistake, found before the full render. Works on frame logs only, no renderer.

error stops the final render. warn is about acting and cutting, and is printed for a decision.
A shot can waive a check by name: @SHORT.shot("name", 2, allow=("jump_cut",))."""
import math
from collections import namedtuple

import numpy as np

from . import captions

Problem = namedtuple("Problem", "level code t shot subject text")
CLIP, MISS, PROP_SPEED = .05, .03, 9.0
ANGLES = ("spine", "twist", "head_p", "head_y", "lsh_p", "lsh_r", "lel", "rsh_p", "rsh_r", "rel", "lhip_p", "rhip_p", "lkn", "rkn")


def slab(name, centre, size, yaw=0):
    """A solid in the same form as a limb box."""
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return name, tuple(centre), ((c, 0, -s), (0, 1, 0), (s, 0, c)), tuple(v / 2 for v in size)


def depth(a, b):
    """How far two oriented boxes sit inside each other, 0 if they are apart."""
    A, B = np.array(a[2]), np.array(b[2])
    gap = np.subtract(b[1], a[1])
    if gap @ gap > (np.linalg.norm(a[3]) + np.linalg.norm(b[3])) ** 2:
        return 0.0
    axes = np.vstack([A, B, np.cross(A[:, None], B[None]).reshape(-1, 3)])
    n = np.linalg.norm(axes, axis=1)
    axes = axes[n > 1e-4] / n[n > 1e-4, None]
    over = abs(axes @ A.T) @ a[3] + abs(axes @ B.T) @ b[3] - abs(axes @ gap)
    return max(0.0, float(over.min()))


def blocks(box, eye, to):
    """Does a box stand between two points?"""
    axes = np.array(box[2])
    o, d = axes @ np.subtract(eye, box[1]), axes @ np.subtract(to, eye)
    d = np.where(abs(d) < 1e-9, 1e-9, d)
    p, q = (-np.array(box[3]) - o) / d, (np.array(box[3]) - o) / d
    near, far = np.minimum(p, q).max(), np.maximum(p, q).min()
    return bool(near < far and far > 0 and near < .98)


def _frame(L, out):
    def say(level, code, subject, text):
        out.append(Problem(level, code, L["t"], L["shot"], subject, text))
    actors, solids = L["actors"], L["solids"]
    for i, a in enumerate(actors):
        if a["miss"] > MISS:
            say("error", "hand_miss", a["id"], f"{a['id']}'s hand misses its target by {a['miss'] * 100:.0f} cm")
        others = [(b["id"], b["boxes"]) for b in actors[i + 1:]] + [(s[0], [s]) for s in solids]
        for name, boxes in others:
            if name in a["touch"]:
                continue
            worst = max(((depth(p, q), p[0]) for p in a["boxes"] for q in boxes), default=(0, ""))
            if worst[0] > CLIP:
                say("error", "clip", f"{a['id']}+{name}", f"{a['id']}'s {worst[1]} goes {worst[0] * 100:.0f} cm into {name}")
        if a["speaks"] and not a["face"]:
            say("warn", "speaker_unseen", a["id"], f"{a['id']} is talking off screen")
    cap = L["caption"]
    if cap:
        l, t, r, b = captions.rect(cap)
        if l < captions.SAFE[0] - 12 or r > captions.SAFE[2] + 12 or t < captions.SAFE[1] or b > captions.SAFE[3]:
            say("error", "caption_edge", cap[0], f"caption {' '.join(cap)!r} leaves the safe area")
        for a in actors:
            if a["face"]:
                x0, y0, x1, y1 = a["face"]
                hit = max(0, min(r, x1) - max(l, x0)) * max(0, min(b, y1) - max(t, y0))
                if hit > .2 * (x1 - x0) * (y1 - y0):
                    say("error", "caption_face", a["id"], f"caption covers {a['id']}'s face")
    walls = [(a["id"], q) for a in actors for q in a["boxes"]] + [(s[0], s) for s in solids]
    for name, points, tall, inside in L["signs"]:
        if not inside:
            say("error", "sign", name, f"sign {name!r} is cut off by the frame")
        elif tall < 36:
            say("error", "sign", name, f"sign {name!r} is only {tall:.0f} px tall")
        else:
            by = next((who for p in points for who, q in walls if who != name and blocks(q, L["eye"], p)), None)
            if by:
                say("error", "sign", name, f"{by} stands in front of sign {name!r}")


def _skates(a, b):
    """True when every foot that stays on the floor is dragged along with the body."""
    gone = math.dist(a["pos"], b["pos"])
    if gone < .03:
        return False
    drag = []
    for foot in ("lfoot", "rfoot"):
        ends = []
        for x in (a, b):
            _, c, axes, half = next(q for q in x["boxes"] if q[0] == foot)
            ends.append([np.add(c, sum(k * h * np.array(v) for k, h, v in zip((0, -1, z), half, axes))) for z in (-1, 1)])
        both = [math.dist(p, q) for p, q in zip(*ends) if max(p[1] - a["pos"][1], q[1] - b["pos"][1]) < .012]
        if both:
            drag.append(min(both))
    return bool(drag) and min(drag) > .5 * gone


def _motion(logs, out):
    for a, b in zip(logs, logs[1:]):
        same, dt = a["shot"] == b["shot"], max(1e-3, b["t"] - a["t"])
        for name, p in b["props"].items():
            if name not in a["props"]:
                continue
            gone = math.dist(p, a["props"][name])
            if same and gone / dt > PROP_SPEED and gone > .3:
                out.append(Problem("error", "teleport", b["t"], b["shot"], name, f"{name} jumps {gone:.1f} m inside a shot"))
            if not same and gone > .15:
                out.append(Problem("error", "teleport", b["t"], b["shot"], name, f"{name} moves {gone:.1f} m across the cut"))
        if same:
            old = {x["id"]: x for x in a["actors"]}
            for x in b["actors"]:
                if x["id"] in old and math.dist(x["pos"], old[x["id"]]["pos"]) / dt > 14:
                    out.append(Problem("error", "teleport", b["t"], b["shot"], x["id"], f"{x['id']} jumps inside a shot"))
                elif x["id"] in old and dt < .21 and _skates(old[x["id"]], x):
                    out.append(Problem("warn", "skate", b["t"], b["shot"], x["id"], f"{x['id']}'s feet slide over the floor"))


def _seen(shot, who):
    return [a for L in shot for a in L["actors"] if a["id"] == who and a["face"]]


def _acting(logs, out):
    shots = {}
    for L in logs:
        shots.setdefault(L["shot"], []).append(L)
    names = list(shots)
    for name in names:
        S = shots[name]
        for who in dict.fromkeys(a["id"] for L in S for a in L["actors"]):
            seen = _seen(S, who)
            if len(seen) < 2 or S[-1]["t"] - S[0]["t"] < 1.6 or len(seen) < .7 * len(S):
                continue
            pts = np.array([[np.subtract(a["joints"][j], a["pos"]) for j in ("head", "lhand", "rhand")] for a in seen])
            moved = np.linalg.norm(np.ptp(pts, axis=0), axis=1).max()
            if moved < .08:
                out.append(Problem("warn", "stiff", S[0]["t"], name, who, f"{who} barely moves for the whole shot"))
    for a, b in zip(names, names[1:]):
        A, B = shots[a], shots[b]
        for who in {x["id"] for x in A[-1]["actors"]} & {x["id"] for x in B[0]["actors"]}:
            p, q = _seen(A[-1:], who), _seen(B[:1], who)
            if not p or not q:
                continue
            p, q = p[0], q[0]
            u, v = np.subtract(A[-1]["eye"], p["joints"]["head"]), np.subtract(B[0]["eye"], q["joints"]["head"])
            turn = math.degrees(math.acos(np.clip(u @ v / np.linalg.norm(u) / np.linalg.norm(v), -1, 1)))
            size = (q["face"][3] - q["face"][1]) / max(1, p["face"][3] - p["face"][1])
            if turn < 25 and 1 / 1.4 < size < 1.4:
                out.append(Problem("warn", "jump_cut", B[0]["t"], b, who,
                                   f"cut from {a!r} keeps nearly the same angle and size on {who}"))
        for who in {x["id"] for x in A[len(A) // 2]["actors"]} & {x["id"] for x in B[len(B) // 2]["actors"]}:
            p, q = (next(x for x in S[len(S) // 2]["actors"] if x["id"] == who) for S in (A, B))
            if p["face"] and q["face"] and np.mean([abs(p["pose"].get(k, 0) - q["pose"].get(k, 0)) for k in ANGLES]) < 6:
                out.append(Problem("warn", "same_pose", B[0]["t"], b, who, f"{who} holds the same pose as in {a!r}"))


def script(cues, voice, seconds, missing):
    """Checks that need no picture. voice: (take, start, length)."""
    out = [Problem("error", "no_take", 0, "voice", n, f"take {n} is not recorded yet") for n in missing]
    for c in cues:
        text, dur = " ".join(c.rows), c.end - c.start
        if dur < .45 or len(text) / dur > 22:
            out.append(Problem("warn", "caption_fast", c.start, "captions", text, f"{text!r} is up for only {dur:.2f} s"))
    for (n, a, d), (m, b, _) in zip(voice, voice[1:]):
        if a + d > b + .02:
            out.append(Problem("error", "voice_overlap", b, "voice", m, f"take {m} starts before {n} has finished"))
    out += [Problem("error", "voice_cut", a, "voice", n, f"take {n} runs past the end") for n, a, d in voice if a + d > seconds + .02]
    return out


def picture(logs, allow=None):
    """logs in time order -> one Problem per shot, check and subject, with a count of frames."""
    raw = []
    for L in logs:
        _frame(L, raw)
    _motion(logs, raw)
    _acting(logs, raw)
    first, count = {}, {}
    for p in raw:
        if p.code in (allow or {}).get(p.shot, ()):
            continue
        k = (p.shot, p.code, p.subject)
        first.setdefault(k, p)
        count[k] = count.get(k, 0) + 1
    return sorted((p._replace(text=p.text + (f" ({count[k]} samples)" if count[k] > 1 else "")) for k, p in first.items()),
                  key=lambda p: (p.level, p.t))
