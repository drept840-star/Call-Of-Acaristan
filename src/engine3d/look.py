"""The lamp-light look: lamps add real light, shadows go cold, figures catch an edge.

``ACA_LOOK=0`` returns the old picture. It is on for quality 2 and 3 on
desktop GL only; every function here hands its input back untouched when off.

A mission names its profile and passes its fixed lamps apart from its live
lights (muzzle flashes, fire, torch), which keep their own colour and strength:

    "grade3d": look.grade("m4_street", v, lamps, live, ambient)
    r.set_lights(flashes + look.lamps("m4_street", near))

Free-camera 3D scenes and films have no light map. They name a ``SCENES`` entry
once per frame, after ``r.begin()``: ``look.scene(r, "m7_raid")``.
"""
import os

GAIN = 2.1            # pool strength in the light map (it is not clamped at 1.0 any more)
REACH = 1.12          # pool radius
LOCAL = 1.35          # 3D local lights
SHADE = 1.08          # shadow level against the mission's old average ambient ...
FLOOR = 120.0         # ... and never under this (0..255)
EDGE = 1.15           # silhouette light on figures
SCENE_EDGE = 0.50     # ... in free-camera scenes, where figures are big and it soon reads as ink

_NIGHT = (0.86, 0.99, 1.18)
_ROOM = (1.02, 0.99, 1.00)
# lamp colour, shadow tint, then overrides
PROFILES = {
    "m1_yard": dict(lamp=(255, 176, 92), shade=_NIGHT),
    "m1_hall": dict(lamp=(255, 190, 112), shade=_ROOM),
    "m2_road": dict(lamp=(255, 158, 70), shade=(0.88, 1.00, 1.16), lift=22.0),
    "m2_control": dict(lamp=(236, 232, 160), shade=(0.96, 1.05, 0.95)),
    "m3": dict(lamp=(255, 206, 140), shade=(0.92, 1.03, 1.05)),
    "m4_street": dict(lamp=(255, 176, 92), shade=(0.86, 0.97, 1.20)),
    "m4_station": dict(lamp=(255, 212, 142), shade=(0.94, 1.05, 0.98)),
    "m5_quarter": dict(lamp=(255, 188, 98), shade=(0.95, 0.94, 1.16), lift=22.0),
    "m5_room": dict(lamp=(255, 198, 124), shade=_ROOM),
    "m5_tunnel": dict(lamp=(255, 170, 84), shade=(0.88, 1.02, 1.12)),
    "m6": dict(lamp=(255, 176, 92), shade=(0.89, 1.00, 1.18), reach=1.5),
    "walk": dict(lamp=(255, 182, 98), shade=_NIGHT),
}


def enabled():
    if os.environ.get("ACA_LOOK", "1").strip().lower() in ("0", "false", "off"):
        return False
    try:
        from core.user_settings import SETTINGS
        from mobile import is_mobile
        return int(SETTINGS.quality_3d) >= 2 and not is_mobile()
    except Exception:
        return False


def tint(col, lamp):
    """A white or pale lamp takes the mission's ``lamp`` colour; a clearly
    coloured one (signs, monitors, tail lights) keeps its own."""
    hi, lo = max(col[:3]), min(col[:3])
    return lamp if hi > 0 and (hi - lo) / hi < 0.30 else tuple(col[:3])


def lamps(key, lights):
    """3D local lights of the mission's fixed lamps."""
    if not enabled():
        return lights
    lamp = PROFILES[key]["lamp"]
    return [dict(L, color=tint(L["color"], lamp), intensity=L.get("intensity", 1.0) * LOCAL) for L in lights]


def shadow(key, ambient):
    p = PROFILES[key]
    level = max(FLOOR, sum(ambient[:3]) / 3.0 * SHADE)
    return tuple(level * k + p.get("lift", 0.0) for k in p["shade"])


def grade(key, v, fixed, live, ambient):
    """-> the ``grade3d`` tuple for ``flush_to``."""
    if not enabled():
        return v, list(fixed) + list(live), ambient
    p = PROFILES[key]
    lamp, reach = p["lamp"], p.get("reach", REACH)
    # Fire and flashes fill the map up to full light and stop there ("cap"), so a
    # heap of flames keeps its orange; only lamps and the torch go past it.
    burn, out = [], []
    for L in fixed:
        if L[0] == "pool":
            out.append(("pool", L[1], tint(L[2], lamp), L[3] * reach, L[4] * GAIN))
        elif L[0] == "glow":
            out.append(("glow", L[1], tint(L[2], lamp), L[3], L[4]))
        else:
            burn.append(L)
    for L in live:
        (out if L[0] == "cone" else burn).append(L)
    return v, burn + [("cap",)] + out, shadow(key, ambient)


# moon: world light (sun/moon + ambient) times this; lamp: colour pale pools take;
# pool/reach: lamp pools on the set; local: 3D lights; shadow: least sun-shadow depth
SCENES = {
    # night, outdoors
    "m7_raid": dict(moon=(1.50, 1.72, 1.95), lamp=(255, 164, 74), pool=1.3, reach=1.45, local=1.25, shadow=0.78),
    "m7_night": dict(moon=(1.50, 1.70, 1.90), lamp=(255, 164, 74), pool=1.3, reach=1.3, local=1.25, shadow=0.72),
    "m7_burn": dict(moon=(1.40, 1.42, 1.50), lamp=(255, 164, 74), pool=1.3, reach=1.3, local=1.2, shadow=0.70),
    "m6_yard": dict(moon=(2.10, 2.12, 2.05), lamp=(255, 150, 58), pool=2.1, reach=1.25, local=1.7, shadow=0.72),
    "m6_train": dict(moon=(2.10, 2.12, 2.05), lamp=(255, 150, 58), pool=0.7, reach=1.25, local=1.1, shadow=0.70),
    "m8_flight": dict(moon=(2.00, 2.10, 2.20), lamp=(255, 158, 66), pool=1.3, reach=1.1, local=1.3, shadow=0.70),
    "m8_ridge": dict(moon=(1.95, 2.00, 1.90), lamp=(255, 168, 80), pool=1.4, reach=1.2, local=1.35, shadow=0.70),
    "m8_crash": dict(moon=(1.65, 1.75, 1.85), lamp=(255, 164, 74), pool=1.3, reach=1.2, local=1.05, shadow=0.70),
    "m8_night": dict(moon=(1.50, 1.62, 1.75), lamp=(255, 176, 92), pool=1.4, reach=1.25, local=1.3, shadow=0.72),
    # rooms
    "m0_depot": dict(moon=(4.60, 4.70, 4.80), lamp=(255, 184, 106), pool=2.0, reach=1.25, local=1.7, shadow=0.60),
    "m0_twist": dict(moon=(3.60, 3.10, 3.10), lamp=(255, 150, 80), pool=1.3, reach=1.15, local=1.25, shadow=0.60),
    "m8_house": dict(moon=(1.08, 1.06, 1.02), lamp=(255, 190, 112), pool=1.25, reach=1.1, local=1.15, shadow=0.50),
    # dawn and dusk already have a strong sky light: only the shadows deepen
    "m2_dusk": dict(moon=(1.25, 1.25, 1.28), lamp=(255, 176, 92), pool=1.4, reach=1.2, local=1.2, shadow=0.62),
    "m7_dawn": dict(moon=(1.10, 1.10, 1.10), lamp=(255, 190, 112), pool=1.2, reach=1.0, local=1.1, shadow=0.66),
    "m8_dawn": dict(moon=(1.10, 1.10, 1.10), lamp=(255, 190, 112), pool=1.2, reach=1.0, local=1.0, shadow=0.66),
    "m8_dusk": dict(moon=(1.80, 1.80, 1.85), lamp=(255, 176, 92), pool=1.6, reach=1.2, local=1.1, shadow=0.66),
    # multiplayer: figures of both teams get the same lift on every map
    "mp_yard": dict(moon=(1.45, 1.55, 1.62), lamp=(255, 156, 66), pool=1.0, reach=1.1, local=1.2, shadow=0.66),
    "mp_crossfire": dict(moon=(1.70, 1.80, 1.95), lamp=(255, 164, 78), pool=1.0, reach=1.1, local=1.2, shadow=0.66),
    "mp_foundry": dict(moon=(2.10, 2.15, 2.30), lamp=(255, 150, 66), pool=1.3, reach=1.2, local=1.2, shadow=0.66),
    "mp_fallow": dict(moon=(1.50, 1.55, 1.65), lamp=(255, 168, 82), pool=1.1, reach=1.1, local=1.15, shadow=0.66),
    "mp_marble": dict(moon=(1.60, 1.60, 1.62), lamp=(255, 190, 112), pool=0.9, reach=1.1, local=1.1, shadow=0.55),
    "mp_north_customs": dict(moon=(1.45, 1.55, 1.62), lamp=(255, 156, 66), pool=1.1, reach=1.2, local=1.2, shadow=0.66),
    "mp_press_house": dict(moon=(1.80, 1.82, 1.90), lamp=(255, 180, 100), pool=1.3, reach=1.15, local=1.15, shadow=0.60),
    # films: moon None = lift a dark shot by its own light level, leave a lit one alone
    "film": dict(moon=None, lamp=(255, 184, 106), pool=1.3, reach=1.15, local=1.0, shadow=0.60),
    "m0_film": dict(moon=(3.00, 3.00, 3.05), lamp=(255, 184, 106), pool=1.4, reach=1.2, local=1.2, shadow=0.60),
    "m6_film": dict(moon=None, lamp=(255, 150, 58), pool=1.3, reach=1.2, local=1.0, shadow=0.64),
}


def scene(r, key):
    if enabled():
        r.scene_look = SCENES.get(key) or SCENES["film"]


def moon(p, light):
    if p["moon"] is not None:
        return p["moon"]
    level = max(0.05, light.ambient + 0.45 * light.diffuse)
    k = min(1.75, max(1.0, (0.95 / level) ** 0.8))
    return (k * 0.98, k, k * 1.02) if k > 1.0 else (1.0, 1.0, 1.0)


def scene_pools(p, pools):
    """Lamp pools on the set. Every pale or warm lamp takes the scene's colour,
    so it stays orange on snow instead of cancelling the moon to white."""
    lamp = p["lamp"]
    out = []
    for P in pools:
        c, hot = P["color"], P.get("hot", P["color"])
        if tint(c, lamp) is lamp or c[0] >= c[1] >= c[2]:
            c, hot = lamp, tuple((a + 3 * b) // 4 for a, b in zip(hot, lamp))
        out.append(dict(P, color=c, hot=hot, range=float(P.get("range", 6.0)) * p["reach"],
                        intensity=float(P.get("intensity", 1.0)) * p["pool"]))
    return out
