"""Shared M8 film and live performance. Route owners supply their cast and props."""
from functools import lru_cache
import math

from cutscenes import m6fx3d as fx
from cutscenes import m6world3d as cast
from engine3d import Mesh, POSES, box
from engine3d.core import m_mul, rot_x, rot_y


def quality():
    from core.user_settings import SETTINGS  # lazy: settings initialized during boot
    return max(0, min(2, int(getattr(SETTINGS, "quality_3d", 2))))


BUFFERS = ((480, 336), (560, 392), (640, 448))


def ease(x):
    x = max(0.0, min(1.0, x))
    return x*x*(3-2*x)


def point(pos, rgb, power, reach):
    return dict(pos=pos, color=rgb, intensity=power, range=reach)


def performance(r, key, pose, pos, yaw, t, *args, **kw):
    """Secondary acting on top of authored blocking. Keep hands and root on marks."""
    who = key[0] if isinstance(key, tuple) else key
    if who in ("biribel", "alex", "vasile", "bodi", "maru", "retardovici", "president", "ucilev") or key in (("ally", "bodi"), ("ally", "alex")):
        if kw.get("expression") == "closed":
            return cast.actor(r, key, pose, pos, yaw, t, *args, **kw)
        seed = kw.get("seed", 0)
        if (t + seed*173) % 3870 < 95 and not kw.get("mouth"):
            kw["expression"] = "closed"
        beat = t * 0.001 + seed * 0.19
        speaking = kw.get("mouth") or 0
        # A glance, a hold, then a slower return to the listener.
        u = beat % 4.7
        glance = ease((u-0.8)/0.42) - ease((u-1.6)/0.85)
        pose = dict(pose)
        pose["head_y"] = pose.get("head_y", 0) + (4 if seed % 2 else -4)*glance
        pose["head_p"] = pose.get("head_p", 0) + 1.6*glance + speaking*1.8*math.sin(beat*5)
        pose["head_r"] = pose.get("head_r", 0) + 0.85*math.sin(beat*1.7)
    return cast.actor(r, key, pose, pos, yaw, t, *args, **kw)


@lru_cache(None)
def paper():
    return box(0.21, 0.006, 0.29, (228, 213, 170))


def paper_wash(r, tm, level):
    m = Mesh()
    for i in range(6+level*5):
        u = (tm*0.00032 + i*0.618) % 1
        m.add(paper(), m_mul(rot_y(660*u+i*70), rot_x(420*u)),
              (2.4*math.sin(i*13+3*u), 5.34+2.2*math.sin(math.pi*u), 36-7*u))
    cast.add(r, m)


def inferno(r, tm, level):
    from cutscenes import m8dutyfilms as film  # lazy: shared terrace composition
    for side in (-1, 1):
        pos = (side*8.6, 5.3, 37.6)
        film._fire(r, pos, tm, 120+side, size=1.7)
        film._smoke_plume(r, pos, tm, seed=100+side, n=3+level, life=3.8,
                          rise=8, size=(1, 2.2), drift=(3, -1))


def flyover(r, tm, level):
    """The same orbit is visible from the approach and while crossing the drive."""
    from cutscenes import m8dutyfilms as film  # lazy: existing flight model
    a = tm*0.00029
    pos = (34*math.sin(a), 14+2*math.cos(2*a), -4+21*math.cos(a))
    if not r.visible_sphere(pos, 10):
        return
    yaw = math.degrees(math.atan2(34*math.cos(a), -21*math.sin(a)))
    film._gunship(r, tm, pos, yaw, -3, 10, (tm*1.35) % 360)
    film._searchlight_beam(r, pos, (pos[0]*0.55, 0, pos[2]-11), t=tm,
                           steps=3+level, intensity=0.28, rad1=3.5)


def recollection(r, rigs, x, z, t, amount, angle=0):
    """A silent reunion in the same patch of road, dissolving into haze."""
    if amount <= 0:
        return
    for i, rig in enumerate(rigs):
        dx = (i-1)*1.24
        pos = (x+dx, 0.04, z-dx*0.48)
        glance = ease((t-250-i*170)/680)
        pose = dict(POSES["stand"], head_y=24*glance-12, head_p=5-6*glance,
                    spine=2*math.sin(t*0.002+i), rsh_p=8+i*6, rel=12+glance*32)
        if amount > 0.24 + i*0.08:
            r.add_humanoid(rig, pose, pos, 160+angle+i*21, rifle_on=False)
        r.add_sprite((pos[0], 1.1, pos[2]), fx.haze((255, 218, 155), 1.9, int(t),
                     seed=400+i, intensity=amount*0.55), layer=fx.FX_LAYER)
