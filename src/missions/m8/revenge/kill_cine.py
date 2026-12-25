"""Mission 8 Revenge - staging of the kill: cuts, timings and performances.

A timeline is a mode (``chest``, ``nutshot``, ``headshot``, ``bodi``); a man
still kneeling at ``CHOICE_AT`` waits there until the player fires again or
lowers the gun, which is the ``*_let`` timeline.  Every one of them ends on
the road below and then on the handrail (``cups``).
"""

import math

from core.outfits import OUTFIT_GUARD
from cutscenes import m6world3d as _w
from engine.anim import gait_cycle_m, locomotion_pose, mask_pose
from engine3d import POSES, blend, clamp
from engine3d.hold import hold_cached as _hold_cached
from missions.m7 import raid3d as R

from . import bridge as B
from . import route12 as S

VX, VY, VZ = S.VASILE_AT
CY, CZ = S.CATWALK_Y, S.CATWALK_Z
BX, BZ, BYAW = 6.2, S.CATWALK_Z, 270.0
WALK_END_X = 4.95

# Bodi on the road below, aiming up past the handrail.
BODI_POS = (9.2, 0.0, 46.2)
BODI_YAW = -27.0
BODI_SLOPE = 0.50

# Sideways standoff framing (matches the end of m8_friends_raise on entry).
# From the south-east, so the sun stands between the two of them.
STANDOFF_ENTRY = ((6.20, CY + 1.52, CZ - 5.00), (4.88, CY + 1.36, CZ), 44.0)
STANDOFF_AIM0 = ((6.14, CY + 1.50, CZ - 4.86), (4.87, CY + 1.34, CZ), 43.0)
STANDOFF_AIM1 = ((5.96, CY + 1.46, CZ - 4.42), (4.84, CY + 1.32, CZ), 41.5)

CHOICE_CAM = ((5.25, CY + 1.50, CZ - 3.05), (4.38, CY + 1.32, CZ))

# Branch timings (performance seconds after death_t).
KNEE_AT = 0.58
WALK_START = 1.76
WALK_END = 2.82
PUMP_START = 1.68
BODI_BURST_AT = (0.0, 0.14, 0.29)
COUGH_AT = {"chest": 0.96, "nutshot": 1.00, "bodi": 1.35}
FINISHER_AT = {"chest": 3.25, "nutshot": 3.62, "headshot": None, "bodi": None}
GROUND_AT = {"chest": 3.68, "nutshot": 4.06, "headshot": 0.94, "bodi": 2.42, "chest_let": 7.95, "nutshot_let": 8.35}
DEATH_S = {"chest": 5.45, "nutshot": 5.75, "headshot": 3.35, "bodi": 4.25, "chest_let": 9.4, "nutshot_let": 9.8}     # the body is still

# On his knees, looking up the barrel: the clock stops here for the player.
CHOICE_AT = {"chest": 2.92, "nutshot": 3.32}
HOLD_S = 7.0                                    # then his arms decide for him
WORD_AT, EYES_AT = 1.75, 3.55                   # after CHOICE_AT, if the gun goes down

WITNESS_S, CUPS_S = 3.1, 5.6
CUTS = {
    "chest": (("impact", 0.52), ("grate", 1.65), ("walkup", 2.90), ("choice", 3.25), ("finisher", 4.55)),
    "nutshot": (("impact", 0.50), ("grate", 2.05), ("walkup", 3.30), ("choice", 3.62), ("finisher", 4.92)),
    "headshot": (("impact", 0.56), ("grate", 2.10)),
    "bodi": (("bodi", 1.12), ("grate", 2.95)),
    "chest_let": (("impact", 0.52), ("grate", 1.65), ("walkup", 2.90), ("choice", 4.05), ("mercy", 7.05)),
    "nutshot_let": (("impact", 0.50), ("grate", 2.05), ("walkup", 3.30), ("choice", 4.45), ("mercy", 7.45)),
}
SCHEDULES = {m: c + (("witness", c[-1][1] + WITNESS_S), ("cups", 99.0)) for m, c in CUTS.items()}
END_S = {m: c[-1][1] + WITNESS_S + CUPS_S for m, c in CUTS.items()}


def base_mode(tl):
    """The wound a timeline belongs to."""
    return tl.split("_")[0]


_KNEEL = dict(
    POSES["kneel"],
    spine=18.0, head_p=-10.0, head_y=-4.0,
    lsh_p=-24.0, lsh_r=-5.0, lel=76.0,
    rsh_p=-12.0, rsh_r=8.0, rel=28.0,
)
_GROUND = dict(
    POSES["dead_back"],
    body_r=0.0, spine=0.0, twist=0.0,
    head_p=0.0, head_y=-8.0,
    lhip_p=0.0, lhip_r=0.0, lkn=0.0,
    rhip_p=0.0, rhip_r=0.0, rkn=0.0,
    lsh_p=0.0, lsh_r=-6.0, lel=12.0,
    rsh_p=0.0, rsh_r=9.0, rel=5.0,
)

_LIMB_LAG = {
    "head_p": 0.055, "head_y": 0.07,
    "lsh_p": 0.08, "lsh_r": 0.06, "lel": 0.10,
    "rsh_p": 0.12, "rsh_r": 0.08, "rel": 0.14,
}


def _ease(k):
    k = clamp(k, 0.0, 1.0)
    return k * k * (3.0 - 2.0 * k)


def _point(a, b, k):
    return (
        a[0] + (b[0] - a[0]) * k,
        a[1] + (b[1] - a[1]) * k,
        a[2] + (b[2] - a[2]) * k,
    )


def _wrap(a):
    return (a + 180.0) % 360.0 - 180.0


def _mix(a, b, k):
    keys = set(a) | set(b)
    return {n: a.get(n, 0.0) + (b.get(n, 0.0) - a.get(n, 0.0)) * k for n in keys}


def _full(p):
    return blend(POSES["stand"], p, 1.0)


def _settle(age, start, duration, strength, frequency=11.0):
    t = age - start
    if t <= 0.0 or t >= duration:
        return 0.0
    env = math.exp(-5.0 * t) * (1.0 - _ease(t / duration))
    return strength * math.sin(frequency * t) * env


def _build_tracks():
    stand = _full({})
    rock = _full(dict(
        spine=-18.0, head_p=-18.0, twist=-14.0,
        lsh_p=12.0, lsh_r=14.0, lel=34.0,
        rsh_p=-38.0, rsh_r=18.0, rel=46.0,
    ))
    fold = _full(dict(
        spine=24.0, head_p=8.0, twist=-6.0,
        lsh_p=-22.0, lsh_r=-8.0, lel=74.0,
        rsh_p=-26.0, rsh_r=8.0, rel=44.0,
    ))
    knee_hit = _full(dict(_KNEEL, spine=30.0, head_p=10.0, rel=22.0))
    kneel_look = _full(dict(_KNEEL, spine=18.0, head_p=-15.0, head_y=-3.0, lel=82.0, rel=36.0))
    # Weak, trembling raised left hand as Biribel walks in over him (chest branch)
    kneel_plea = _full(dict(
        _KNEEL, spine=16.0, head_p=-20.0, head_y=-2.0,
        lsh_p=56.0, lsh_r=-4.0, lel=26.0,
        rsh_p=-16.0, rsh_r=6.0, rel=68.0,
    ))
    kneel_glare = _full(dict(
        _KNEEL, spine=24.0, head_p=-22.0, head_y=-2.0,
        lsh_p=30.0, lsh_r=2.0, lel=74.0,
        rsh_p=30.0, rsh_r=2.0, rel=74.0,
    ))
    fin_snap = _full(dict(
        _KNEEL, spine=-28.0, head_p=-44.0, twist=-16.0,
        lsh_p=-18.0, lsh_r=22.0, lel=28.0,
        rsh_p=-24.0, rsh_r=24.0, rel=22.0,
    ))
    head_snap = _full(dict(
        spine=-26.0, head_p=-48.0, twist=-16.0,
        lsh_p=-12.0, lsh_r=24.0, lel=22.0,
        rsh_p=-24.0, rsh_r=26.0, rel=26.0,
    ))
    head_crumple = _full(dict(
        _KNEEL, spine=38.0, head_p=24.0, twist=-8.0,
        lsh_p=-22.0, lsh_r=16.0, lel=20.0,
        rsh_p=-20.0, rsh_r=18.0, rel=18.0,
    ))
    # Bodi 3-round upward burst: progressive jolts, and nothing behind him to lean on
    bodi_j1 = _full(dict(
        spine=-14.0, head_p=-12.0, twist=-10.0,
        lsh_p=10.0, lsh_r=12.0, lel=30.0, rsh_p=-26.0, rsh_r=14.0, rel=38.0,
    ))
    bodi_j2 = _full(dict(
        spine=-22.0, head_p=-24.0, twist=12.0,
        lsh_p=18.0, lsh_r=22.0, lel=40.0, rsh_p=-34.0, rsh_r=20.0, rel=48.0,
    ))
    bodi_j3 = _full(dict(
        spine=-30.0, head_p=-38.0, twist=-6.0,
        lsh_p=26.0, lsh_r=26.0, lel=46.0, rsh_p=14.0, rsh_r=24.0, rel=42.0,
    ))
    sway = _full(dict(
        spine=16.0, head_p=18.0, twist=8.0,
        lhip_p=10.0, rhip_p=8.0, lkn=22.0, rkn=20.0,
        lsh_p=22.0, lsh_r=-8.0, lel=84.0,
        rsh_p=-8.0, rsh_r=14.0, rel=30.0,
    ))
    sink = _full(dict(_KNEEL, spine=28.0, head_p=24.0, twist=6.0, lsh_p=12.0, lsh_r=-10.0, lel=78.0, rsh_p=-10.0, rsh_r=12.0, rel=30.0))
    # the hand he had up comes down, he looks at him, and then at nothing
    kneel_rest = _full(dict(_KNEEL, spine=12.0, head_p=-17.0, head_y=-2.0, lsh_p=4.0, lsh_r=-4.0, lel=34.0, rsh_p=2.0, rsh_r=5.0, rel=30.0))
    kneel_gone = _full(dict(_KNEEL, spine=24.0, head_p=26.0, head_y=6.0, lsh_p=-8.0, lsh_r=2.0, lel=16.0, rsh_p=-8.0, rsh_r=6.0, rel=14.0))
    tip_back = _full(dict(_KNEEL, spine=-6.0, head_p=8.0, head_y=8.0, lsh_p=-14.0, lsh_r=14.0, lel=14.0, rsh_p=-14.0, rsh_r=16.0, rel=12.0))
    ground = _full(_GROUND)

    def _two_stage(fin_t, gnd_t, end_t, wait_pose):
        return (
            (0.00, stand, 0.0, 90.0, 1.80, "ease"),
            (0.09, rock, 0.0, 96.0, 1.80, "ease"),
            (0.22, fold, 0.0, 94.0, 1.70, "ease"),
            (KNEE_AT, knee_hit, -0.03, 92.0, 1.15, "fall"),
            (0.86, kneel_look, -0.03, 92.0, 1.18, "ease"),
            (fin_t - 0.42, wait_pose, -0.03, 91.0, 1.16, "ease"),
            (fin_t, wait_pose, -0.03, 91.0, 1.16, "ease"),
            (fin_t + 0.12, fin_snap, -0.03, 94.0, 1.05, "ease"),
            (gnd_t, ground, -0.03, 90.0, 0.42, "fall"),
            (end_t, ground, -0.03, 90.0, 0.42, "ease"),
        )

    def _let(mode, wait_pose):
        c, gnd = CHOICE_AT[mode], GROUND_AT[mode + "_let"]
        head = _two_stage(FINISHER_AT[mode], GROUND_AT[mode], DEATH_S[mode], wait_pose)[:6]
        return head + (
            (c, wait_pose, -0.03, 91.0, 1.16, "ease"),
            (c + 1.15, kneel_rest, -0.03, 91.0, 1.16, "ease"),
            (c + EYES_AT, kneel_rest, -0.03, 91.0, 1.16, "ease"),
            (c + EYES_AT + 0.55, kneel_gone, -0.03, 92.0, 1.05, "fall"),
            (gnd - 0.55, kneel_gone, -0.03, 92.0, 1.05, "ease"),
            (gnd - 0.32, tip_back, -0.03, 91.0, 1.00, "ease"),
            (gnd, ground, -0.03, 90.0, 0.42, "fall"),
            (DEATH_S[mode + "_let"], ground, -0.03, 90.0, 0.42, "ease"),
        )

    return {
        "chest_let": _let("chest", kneel_plea),
        "nutshot_let": _let("nutshot", kneel_glare),
        "chest": _two_stage(FINISHER_AT["chest"], GROUND_AT["chest"], DEATH_S["chest"], kneel_plea),
        "nutshot": _two_stage(FINISHER_AT["nutshot"], GROUND_AT["nutshot"], DEATH_S["nutshot"], kneel_glare),
        "headshot": (
            (0.00, stand, 0.0, 90.0, 1.80, "ease"),
            (0.10, head_snap, 0.0, 97.0, 1.74, "ease"),
            (0.44, head_crumple, -0.02, 93.0, 1.02, "fall"),
            (GROUND_AT["headshot"], ground, -0.03, 90.0, 0.42, "fall"),
            (DEATH_S["headshot"], ground, -0.03, 90.0, 0.42, "ease"),
        ),
        "bodi": (
            (0.00, stand, 0.0, 90.0, 1.80, "ease"),
            (0.10, bodi_j1, 0.03, 96.0, 1.78, "ease"),
            (0.24, bodi_j2, 0.07, 84.0, 1.74, "ease"),
            (0.42, bodi_j3, 0.11, 94.0, 1.66, "ease"),
            (0.92, sway, 0.12, 92.0, 1.60, "ease"),
            (1.45, sink, 0.09, 91.0, 1.10, "fall"),
            (1.98, sink, 0.08, 91.0, 1.10, "ease"),
            (GROUND_AT["bodi"], ground, 0.06, 90.0, 0.42, "fall"),
            (DEATH_S["bodi"], ground, 0.06, 90.0, 0.42, "ease"),
        ),
    }


TRACKS = _build_tracks()


def _sample_track(track, age):
    if age <= track[0][0]:
        return track[0][1:5]
    for a, b in zip(track, track[1:]):
        if age <= b[0]:
            k = clamp((age - a[0]) / max(1e-6, b[0] - a[0]), 0.0, 1.0)
            k = k * k if b[5] == "fall" else _ease(k)
            return (
                _mix(a[1], b[1], k),
                a[2] + (b[2] - a[2]) * k,
                a[3] + _wrap(b[3] - a[3]) * k,
                a[4] + (b[4] - a[4]) * k,
            )
    return track[-1][1:5]


def warm():
    """Prewarm shotgun nopump holds and Bodi's upward OS-12 aim behind the cut."""
    hum = _w.hum(("biribel", OUTFIT_GUARD), flags=("shotgun", "nopump"))
    for mode in ("ready", "aim"):
        R._sg_holds(hum, mode, ("m7player_sg", mode))
    bhum = _w.hum(("ally", "bodi"), flags=("os12",))
    _bodi_poses(bhum)


def _bodi_poses(bhum):
    ready = _hold_cached(bhum, dict(POSES["ready"]), "os12", "ready",
                         key=("m8_bodi_os12", "ready"))
    aim_st = dict(
        blend(POSES["stand"], "aim", 0.85),
        twist=R.AIM_TWIST, head_y=-0.8 * R.AIM_TWIST,
    )
    aim_base = _hold_cached(
        bhum, aim_st, "os12", "aim",
        aim=(0.0, 1.45 + 10.0 * BODI_SLOPE, 10.0),
        key=("m8_bodi_os12", "up_kill"),
    )
    aim_up = dict(aim_base)
    d_sp = -14.0 - aim_base.get("spine", 0.0)
    aim_up["spine"] = -14.0
    aim_up["head_p"] = -18.0
    aim_up["rifle_p"] = aim_base.get("rifle_p", 0.0) + d_sp
    return ready, aim_up


def shot_at(mode, age):
    """(shot_name, local_age, duration) for ``mode`` at ``age`` seconds."""
    sched = SCHEDULES.get(mode, SCHEDULES["chest"])
    prev = 0.0
    for name, end in sched:
        if age < end:
            return name, max(0.0, age - prev), max(0.01, end - prev)
        prev = end
    name, end = sched[-1]
    return name, max(0.0, age - prev), 1.0


def time_scale(mode, age):
    """Brief micro-slowmo ramp on shot impacts; 1.0 everywhere else."""
    if mode == "headshot":
        if 0.0 <= age < 0.28:
            return 0.28 + 0.72 * _ease(age / 0.28)
        return 1.0
    if mode == "bodi":
        if 0.29 <= age < 0.51:
            return 0.42 + 0.58 * _ease((age - 0.29) / 0.22)
        return 1.0
    if 0.0 <= age < 0.22:
        return 0.40 + 0.60 * _ease(age / 0.22)
    fin_t = FINISHER_AT.get(mode)               # a timeline without one has no second shot
    if fin_t is not None and fin_t <= age < fin_t + 0.28:
        return 0.30 + 0.70 * _ease((age - fin_t) / 0.28)
    return 1.0


def _reduced_motion():
    try:
        from core.user_settings import SETTINGS
        return bool(getattr(SETTINGS, "reduced_motion", False))
    except Exception:
        return False


def _drift(age, seed, amp=0.014):
    if _reduced_motion():
        return (0.0, 0.0, 0.0)
    return (
        math.sin(age * 1.4 + seed) * amp,
        math.cos(age * 1.9 + seed * 1.7) * amp * 0.7,
        math.sin(age * 1.1 + seed * 2.3) * amp * 0.6,
    )


def _shake_scale():
    try:
        from core.user_settings import SETTINGS
        if getattr(SETTINGS, "reduced_motion", False):
            return 0.0
        return clamp(float(getattr(SETTINGS, "shake_scale", 100)) / 100.0, 0.0, 1.0)
    except Exception:
        return 1.0


def shake_offset(age, fire_age, slam_age):
    """Damped camera impact jolt on shotgun blasts and dead-weight grate slam."""
    sc = _shake_scale()
    if sc <= 0.0:
        return (0.0, 0.0, 0.0)
    sx = sy = sz = 0.0
    if 0.0 <= fire_age < 0.28:
        env = math.exp(-11.0 * fire_age) * (1.0 - fire_age / 0.28)
        amp = 0.062 * env * sc
        sx += math.sin(fire_age * 74.0) * amp
        sy += math.cos(fire_age * 88.0) * amp * 0.85
        sz += math.sin(fire_age * 62.0 + 1.1) * amp * 0.65
    if 0.0 <= slam_age < 0.26:
        env = math.exp(-12.0 * slam_age) * (1.0 - slam_age / 0.26)
        sy -= abs(math.sin(slam_age * 46.0)) * 0.045 * env * sc
    return (sx, sy, sz)


def vasile_dx(mode, age):
    """X-axis drag/recoil along the catwalk (-0.24 m groin crawl on nutshot)."""
    if base_mode(mode) != "nutshot":
        return 0.0
    return -0.24 * _ease((age - 0.78) / 0.95)


def vasile_performance(tl, age, t_now=0.0):
    """Branch-aware Vasile collapse pose, Z offset, yaw, and hit height.  ``t_now``
    keeps running while the choice holds ``age`` still."""
    mode = base_mode(tl)
    track = TRACKS[tl]
    end_s = DEATH_S[tl]
    if age >= end_s:
        return track[-1][1:5]
    base, dz, yaw, height = _sample_track(track, age)
    pose = dict(base)
    for joint, lag in _LIMB_LAG.items():
        delayed, _, _, _ = _sample_track(track, max(0.0, age - lag))
        pose[joint] = delayed.get(joint, 0.0)
    gnd_t = GROUND_AT[tl]
    if mode in ("chest", "nutshot"):
        pose["head_p"] += _settle(age, KNEE_AT, 0.50, 12.0)
        pose["spine"] += _settle(age, KNEE_AT, 0.42, 6.0)
    # Wet blood-cough convulsion on knees / against north rail
    cough_t = COUGH_AT.get(mode)
    if cough_t is not None and cough_t <= age < cough_t + 0.46:
        c = (age - cough_t) / 0.46
        heave = math.sin(math.pi * c) * math.exp(-2.2 * c)
        pose["spine"] = pose.get("spine", 0.0) + 14.0 * heave
        pose["head_p"] = pose.get("head_p", 0.0) + 18.0 * heave
    # He is shaking, and breathing in a way that will not last
    if mode in CHOICE_AT and 2.10 < age < CHOICE_AT[mode] + (EYES_AT if tl != mode else 0.4):
        pose["lsh_p"] = pose.get("lsh_p", 0.0) + math.sin(t_now * 24.0) * 1.8
        pose["lel"] = pose.get("lel", 0.0) + math.cos(t_now * 21.0) * 2.2
        pose["spine"] = pose.get("spine", 0.0) + 2.6 * math.sin(t_now * 3.3)
        pose["head_p"] = pose.get("head_p", 0.0) - 1.8 * math.sin(t_now * 3.3 - 0.5)
    # Ground-slam settle + one brief agonal limb twitch before utter stillness
    settle_dur = max(0.45, min(1.05, end_s - gnd_t))
    pose["head_p"] += _settle(age, gnd_t + 0.03, settle_dur - 0.03, -10.0)
    pose["lel"] += _settle(age, gnd_t + 0.08, settle_dur - 0.08, 22.0, 12.0)
    pose["rel"] += _settle(age, gnd_t + 0.12, settle_dur - 0.12, 30.0, 10.0)
    tw_t = age - (gnd_t + 0.14)
    if 0.0 < tw_t < 0.34:
        tw = math.sin(math.pi * tw_t / 0.34) * math.sin(tw_t * 30.0)
        pose["rel"] = pose.get("rel", 0.0) + 10.0 * tw
        pose["rkn"] = pose.get("rkn", 0.0) + 6.0 * max(0.0, tw)
    if mode == "nutshot":
        fin_t = FINISHER_AT["nutshot"] if tl == mode else CHOICE_AT[mode] + 0.9
        if age < fin_t:
            clutch_k = _ease(age / 0.35) * (1.0 - _ease((age - (fin_t - 0.25)) / 0.25))
            clutch = dict(
                pose,
                spine=pose["spine"] + 18.0 + math.sin(age * 19.0) * 1.6,
                head_p=pose["head_p"] + 10.0,
                lsh_p=34.0, lsh_r=2.0, lsh_y=36.0, lel=74.0,
                rsh_p=34.0, rsh_r=2.0, rsh_y=-36.0, rel=74.0,
            )
            pose = _mix(pose, clutch, clutch_k)
    return pose, dz, yaw, height


def vasile_face(mode, age):
    if mode not in CUTS or mode.endswith("_let"):
        c = CHOICE_AT[base_mode(mode)]
        if age >= c:
            return "sad" if age < c + EYES_AT else "closed"
        mode = base_mode(mode)
    end_s = DEATH_S.get(mode, DEATH_S["chest"])
    if age >= end_s:
        return "neutral"
    if mode == "headshot":
        return "surprised" if age < 0.45 else "neutral"
    if mode == "nutshot":
        if age < 0.70:
            return "surprised"
        if age < FINISHER_AT["nutshot"]:
            return "angry"
        return "neutral" if age >= GROUND_AT["nutshot"] else "worried"
    fin_t = FINISHER_AT.get(mode)
    if age < 0.80:
        return "surprised"
    if fin_t is not None and age < fin_t:
        return "sad" if age > 1.8 else "worried"
    if age >= GROUND_AT.get(mode, 3.06):
        return "neutral"
    return "worried"


def vasile_head_world(pose, dz, yaw, wound=1, flags=("cig_dropped",), dx=0.0):
    """World-space head joint of Vasile so close-ups never crop his face."""
    try:
        hum = _w.hum("vasile", hd=True, wound=wound, bloody=True, flags=flags)
        _, joints, _ = hum.pose_world(pose, (VX + dx, VY, VZ + dz), yaw, rifle_on=False)
        h = joints.get("head")
        if h is not None:
            return h
    except Exception:
        pass
    return (VX + dx, VY + 1.24, VZ + dz)


def biribel_state(mode, age, base_yaw, yaw_off, fire_age):
    """Return ``(pos, yaw, pose, pump_k, use_nopump)`` for Biribel post-trigger."""
    hum = _w.hum(("biribel", OUTFIT_GUARD), flags=("shotgun", "nopump"))
    let_t = CHOICE_AT[base_mode(mode)] if mode.endswith("_let") else None
    mode = base_mode(mode)
    fin_t = FINISHER_AT.get(mode)
    walk_shift = 0.47 if mode == "nutshot" else 0.0
    w0, w1 = WALK_START + walk_shift, WALK_END + walk_shift
    p0 = PUMP_START + walk_shift
    end_x = WALK_END_X + (0.10 if mode == "nutshot" else 0.0)

    # Walk-up progress (chest / groin branches only).
    if fin_t is not None:
        walk_u = _ease((age - w0) / max(0.05, w1 - w0))
        bx = BX + (end_x - BX) * walk_u
        bz = BZ + (VZ + 0.08 - BZ) * walk_u
        moving = w0 < age < w1
        down_k = _ease((age - (w0 + 0.20)) / 0.72) * (1.0 - _ease((age - (fin_t + 0.55)) / 0.65))
        lower_k = _ease((age - (fin_t + 0.70)) / 0.75)
        pump_k = R._pump_k(age - p0)
        if let_t is not None:                   # it does not go down at once
            lower_k = _ease((age - let_t - 0.25) / 1.25)
            down_k *= 1.0 - lower_k
    else:
        bx, bz = BX, BZ
        moving = False
        down_k = 0.0
        lower_k = _ease((age - (1.85 if mode == "headshot" else 2.70)) / 0.75)
        pump_k = 0.0

    # Aim-down lean via spine keeps the IK left hand locked onto the wooden pump.
    base = dict(POSES["ready"])
    if moving:
        dist = abs(bx - BX)
        spd = abs(end_x - BX) / max(0.1, w1 - w0)
        phase = dist / gait_cycle_m(spd) * math.tau
        lower = locomotion_pose(spd, 0.0, phase)
        base = mask_pose(lower, base)
        base["spine_r"] = lower.get("spine_r", 0.0) * 0.7
    recoil = max(0.0, 1.0 - fire_age / 0.24) if 0.0 <= fire_age < 0.24 else 0.0
    base["spine"] = base.get("spine", 6.0) + 9.0 * down_k - 8.5 * recoil
    base["head_p"] = base.get("head_p", 0.0) + 12.0 * down_k + (14.0 * lower_k if let_t is not None else 0.0)

    aim_pose = R._shotgun_hold(hum, base, "aim", ("m7player_sg", "aim"), pump_k)
    ready_pose = R._shotgun_hold(hum, base, "ready", ("m7player_sg", "ready"), pump_k)
    pose = _mix(aim_pose, ready_pose, lower_k)
    # Angle barrel muzzle down directly onto kneeling Vasile's cheek/temple
    if down_k > 0.0:
        pose["rifle_p"] = pose.get("rifle_p", 0.0) + 13.0 * down_k
    if recoil > 0.0:
        pose["rifle_p"] = pose.get("rifle_p", 0.0) - 10.5 * recoil

    # Aim yaw eases from player's trigger angle straight onto Vasile during walk-up.
    aim_yaw = BYAW + _wrap(base_yaw + yaw_off * 0.40 - BYAW) * (1.0 - lower_k)
    if fin_t is not None:
        aim_yaw = aim_yaw + _wrap(BYAW - aim_yaw) * _ease((age - 0.42) / 0.52)
    return (bx, VY, bz), aim_yaw, pose, pump_k, True


def bodi_state(age):
    """Bodi at the gantry foot: 3-round upward OS-12 burst, lowering after 0.65 s."""
    bhum = _w.hum(("ally", "bodi"), flags=("os12",))
    ready, aim_up = _bodi_poses(bhum)
    lower_k = _ease((age - 0.65) / 0.58)
    recoil = 0.0
    for t_r in BODI_BURST_AT:
        dt_r = age - t_r
        if 0.0 <= dt_r < 0.14:
            recoil = max(recoil, 1.0 - dt_r / 0.14)
    pose = _mix(aim_up, ready, lower_k)
    if recoil > 0.0:
        pose["spine"] = pose.get("spine", 0.0) - 6.0 * recoil
        pose["rifle_p"] = pose.get("rifle_p", 0.0) - 8.0 * recoil
    return BODI_POS, BODI_YAW, pose


def standoff_camera(t_s, intro_s):
    """Continuous sideways standoff camera from ``friends_raise`` through aim."""
    if t_s < intro_s:
        k = _ease(t_s / max(1e-4, intro_s))
        eye = _point(STANDOFF_ENTRY[0], STANDOFF_AIM0[0], k)
        tgt = _point(STANDOFF_ENTRY[1], STANDOFF_AIM0[1], k)
        fov = STANDOFF_ENTRY[2] + (STANDOFF_AIM0[2] - STANDOFF_ENTRY[2]) * k
    else:
        u = _ease(clamp((t_s - intro_s) / 7.5, 0.0, 1.0))
        eye = _point(STANDOFF_AIM0[0], STANDOFF_AIM1[0], u)
        tgt = _point(STANDOFF_AIM0[1], STANDOFF_AIM1[1], u)
        fov = STANDOFF_AIM0[2] + (STANDOFF_AIM1[2] - STANDOFF_AIM0[2]) * u
    # Let the handheld movement settle as the two men stop talking.
    dr = _drift(t_s, 0.7, 0.008 - 0.005*_ease(clamp(t_s/4.0, 0.0, 1.0)))
    return (eye[0] + dr[0], eye[1] + dr[1], eye[2] + dr[2]), tgt, fov


def camera(tl, age, head_w=None, fire_age=9.0, slam_age=9.0, impact_cam0=None, hold=0.0):
    """``(eye, tgt, fov)`` of the active cut; ``hold`` is how long the choice has waited."""
    mode = base_mode(tl)
    shot, local, dur = shot_at(tl, age)
    u = _ease(local / dur)

    if shot == "impact":
        eye0, tgt0, fov0 = impact_cam0 if impact_cam0 is not None else STANDOFF_AIM0
        if mode == "headshot":
            # Opens on the exact sideways aim framing, pushing smoothly in
            # toward Vasile's disintegrating skull against the dusk skyline.
            eye = _point(eye0, (5.25, CY + 1.56, CZ - 3.6), u)
            tgt = _point(tgt0, (4.15, CY + 1.42, CZ), u)
            fov = fov0 - 6.0 * u
        else:
            # Sideways two-shot framing both silhouettes across the catwalk
            # (matches aiming phase with zero cut on trigger pull).
            eye = _point(eye0, (5.70, CY + 1.48, CZ - 4.1), u)
            tgt = _point(tgt0, (4.70, CY + 1.28, CZ), u)
            fov = fov0 - 3.0 * u
        dr = _drift(age, 1.1, 0.012)
    elif shot == "bodi":
        # Behind Bodi, looking up the way he is firing
        eye = _point((11.0, 1.40, 42.2), (10.8, 1.48, 42.7), u)
        tgt = _point((6.7, 3.9, 51.6), (6.6, 4.0, 51.6), u)
        fov = 54.0 - 3.0 * u
        dr = _drift(age, 2.3, 0.014)
    elif shot == "grate":
        # Inside the south rail at deck height, clear of railings and Biribel:
        # tracks Vasile's live head joint down to the steel grating.
        hx, hy, hz = head_w if head_w is not None else (VX, CY + 1.32, VZ - 0.03)
        if mode == "headshot":
            ty = max(CY + 0.16, hy - 0.08)
            eye = _point((4.95, CY + 0.86, CZ - 0.38), (4.70, CY + 0.72, CZ - 0.36), u)
            tgt = (hx - 0.10, ty, hz)
            fov = 54.0 - 4.0 * u
        elif mode == "bodi":
            ty = max(CY + 0.24, hy - 0.12)
            eye = _point((5.35, CY + 1.06, CZ - 0.36), (5.15, CY + 0.78, CZ - 0.34), u)
            tgt = (hx, ty, hz)
            fov = 56.0 - 4.0 * u
        else:
            ty = max(CY + 0.34, hy - 0.14)
            eye = _point((5.58, CY + 0.90, CZ - 0.34), (5.42, CY + 0.88, CZ - 0.32), u)
            tgt = (hx, ty, hz)
            fov = 55.0 - 4.0 * u
        dr = _drift(age, 3.7, 0.010)
    elif shot == "walkup":
        # Clean south-side 3/4 tracking shot above the handrail: opens on
        # Biribel racking the Fallow 12 (red hull ejecting), then tracks left
        # with him into a two-shot looming over kneeling Vasile.
        eye = _point((6.25, CY + 1.50, CZ - 3.10), CHOICE_CAM[0], u)
        tgt = _point((5.75, CY + 1.42, CZ), CHOICE_CAM[1], u)
        fov = 46.0
        dr = _drift(age, 5.1, 0.012)
    elif shot == "choice":
        # One man standing, one kneeling, their coffee in front of them
        w = _ease(min(1.0, (hold + local) / 7.0))
        eye = _point(CHOICE_CAM[0], (5.02, CY + 1.46, CZ - 2.85), w)
        tgt = _point(CHOICE_CAM[1], (4.28, CY + 1.32, CZ), w)
        fov = 46.0 - 2.0 * w
        dr = _drift(age + hold, 5.1, 0.008)
    elif shot == "mercy":
        # From where Biribel stands: he is only a man of fifty with a hole in him
        hx, hy, hz = head_w if head_w is not None else (VX, CY + 1.24, VZ - 0.03)
        w = _ease(local / dur)
        eye = _point((hx + 1.42, CY + 1.52, hz - 0.62), (hx + 1.18, CY + 1.44, hz - 0.50), w)
        tgt = (hx + 0.02, hy - 0.02, hz)
        fov = 38.0 - 3.0 * w
        dr = _drift(age, 6.0, 0.006)
    elif shot == "finisher":
        # Tight high-angle close-up locked to Vasile's live head joint through
        # the point-blank cranial blowout AND all the way down onto the grate.
        hx, hy, hz = head_w if head_w is not None else (VX, CY + 1.24, VZ - 0.03)
        fin_t = FINISHER_AT.get(mode, 3.25)
        post_u = _ease((age - fin_t) / 0.56)
        ex = hx + 1.32 - 0.14 * u + 0.24 * post_u
        ey = max(CY + 0.54, hy + 0.22 - 0.04 * u + 0.75 * post_u)
        ez = hz - 0.42 + 0.30 * post_u          # inside the handrail, then up over him
        eye = (ex, ey, ez)
        tgt = (hx + 0.04 * (1.0 - post_u), max(CY + 0.16, hy - 0.06), hz)
        fov = 46.0 - 2.0 * u + 5.0 * post_u
        dr = _drift(age, 6.4, 0.008)
    else:
        # From the road: the bridge, the morning, and one man left standing on it
        wu = _ease(min(1.0, local / WITNESS_S))
        eye = _point((7.7, 1.55, 36.2), (8.0, 1.45, 34.6), wu)
        tgt = _point((3.9, 6.15, CZ), (4.0, 6.05, CZ), wu)
        fov = 34.0
        dr = _drift(age, 8.2, 0.006)
    if shot == "cups":
        cu = _ease(local / CUPS_S)
        x = B.CUPS[1][0]
        eye = _point((x + 0.31, B.RAIL_Y + 0.165, B.RAIL_Z - 0.80), (x + 0.25, B.RAIL_Y + 0.135, B.RAIL_Z - 0.74), cu)
        tgt = _point((x + 0.00, B.RAIL_Y + 0.072, B.RAIL_Z), (x - 0.01, B.RAIL_Y + 0.066, B.RAIL_Z), cu)
        return eye, tgt, 34.0

    sh = shake_offset(age, fire_age, slam_age)
    return (eye[0] + dr[0] + sh[0], eye[1] + dr[1] + sh[1], eye[2] + dr[2] + sh[2]), tgt, fov
