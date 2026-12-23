"""M8-only staging. Scene clocks own events. Rendering never advances simulation."""
from functools import lru_cache
import math
import random

import pygame

from engine3d import Mesh, box
from engine3d.core import m_mul, rot_x, rot_y, rot_z
from cutscenes import m6fx3d as fx
from cutscenes import m6world3d as cast
from cutscenes.m8stage import BUFFERS, ease, flyover, inferno, paper_wash, point, quality, recollection


def glow(r, pos, color, size, tm, strength):
    r.add_sprite(pos, fx.glow(color, size, tm, intensity=strength, max_px=46),
                 layer=fx.FX_LAYER)


def reset_house(s, cp):
    s.detail = quality()
    s.power_restored = cp >= 3
    s.fall_at = s.t - 9 if cp >= 2 else None
    s.power_at = s.t - 9 if cp >= 2 else None
    s.landed = cp >= 2
    if cp >= 2:
        for i, ch in enumerate(s.chand):
            if i in getattr(s, "fallen_at_checkpoint", ()):
                ch.update(state="down", y=1.3)


def house_tick(s):
    if s.fall_at is None and s.phase in ("hall", "andrei", "gallery") and s.pz > 7:
        s.fall_at = s.t
        s._snd("metal", -0.5)
    if s.fall_at is not None and not s.landed and s.t - s.fall_at >= 1.25:
        s.landed = True
        s._snd("crash", -0.4)
    if not s.cams_alive and s.power_at is None:
        s.power_at = s.t


def estate_lights(s):
    if s.power_at is None or s.pz < 0 or s.pz > 37:
        return []
    power = 1.15 + 0.32*math.sin(3*s.t)
    return [point((x, 4.7, z), (255, 54, 27), power, 12)
            for x, z in ((-6, 14), (6, 21), (0, 28))]


@lru_cache(None)
def fragments(level):
    rng = random.Random(802)
    items = []
    for i in range((14, 28, 48)[level]):
        size = rng.uniform(0.035, 0.15)
        chip = box(size, size*0.18, size*1.9, rng.choice(((202, 156, 68), (91, 48, 28),
                                                      (227, 216, 182), (136, 170, 179))))
        items.append((chip, rng.uniform(-2.2, 2.2), rng.uniform(-3, 3),
                      rng.uniform(1, 4.6), rng.uniform(0, 360)))
    return items


def scatter(r, pos, age, level):
    if age < 0 or not r.visible_sphere(pos, 5):
        return
    x, y, z = pos
    debris = Mesh()
    for chip, dx, dz, speed, yaw in fragments(level):
        span = 2*speed/9.81
        a = min(age, span*1.26)
        bounce = a if a <= span else a-span
        vy = speed if a <= span else speed*0.26
        height = max(0, vy*bounce-4.905*bounce*bounce)
        rot = m_mul(rot_y(yaw), rot_x(640*a if height > 0.01 else 0))
        debris.add(chip, rot, (x+dx*a, y+height, z+dz*a))
    cast.add(r, debris)


@lru_cache(maxsize=4)
def _packed(r, build):
    mesh = build()
    faces = [(a, b, c, d, None, e) for a, b, c, d, e, *_ in mesh.faces]
    return r.pack(mesh.verts, faces)


def prepare(r, build):
    if hasattr(r, "add_packed"):
        _packed(r, build)
    else:
        build()


def rigid(r, build, rot, pos):
    """Reuse the local-space triangles. Transform positions and normals together."""
    if hasattr(r, "add_packed"):
        import numpy as np
        rows = _packed(r, build)
        if rows is None:
            return
        mat = np.asarray(rot, dtype=rows.dtype).reshape(3, 3).T
        moved = rows.copy()
        moved[:, :3] = rows[:, :3] @ mat
        moved[:, :3] += np.asarray(pos, dtype=rows.dtype)
        moved[:, 6:9] = rows[:, 6:9] @ mat
        r.add_packed(moved)
    else:
        mesh = Mesh()
        mesh.add(build(), rot, pos)
        cast.add(r, mesh)


def estate(r, s):
    from .duty import mansion_set as house  # lazy: shared estate mesh helpers
    from cutscenes import m8dutyfilms as film  # lazy: use the same atmosphere as the approach
    tm = int(s.t*1000)
    if s.pz < 1:
        flyover(r, tm, s.detail)
        for side in (-1, 1):
            film._searchlight_beam(r, (side*15, 8, 2), (side*10*math.sin(s.t*0.64), 0, -30),
                                   t=tm, steps=3+s.detail*2, rad1=3.0)
            film._smoke_plume(r, (side*26, 2, 12), tm, seed=64+side, n=3+s.detail,
                              life=5, size=(2, 5), rise=14, drift=(5, -2))
    age = -1 if s.fall_at is None else s.t-s.fall_at
    if r.visible_sphere((-5.1, 3.7, 16.8), 5):
        u = max(0, min(1, (age-0.24)/1.01))
        angle = 90*ease(u) + 5*math.sin(29*max(0, age-1.25))*math.exp(-8*max(0, age-1.25))
        rot = m_mul(rot_y(14*ease(u)), m_mul(rot_x(angle), rot_z(9*math.sin(u*math.pi))))
        at = (-5.1, 6.56-5.62*u*u, 17.4-1.2*ease(u))
        if u == 0 or age > 2.5:
            house._put_resident(r, ("state_art", int(u)), house.portrait, rot, at)
        else:
            rigid(r, house.portrait, rot, at)
        scatter(r, (-5.1, 0.86, 16.2), age-1.25, s.detail)
        if 1.25 < age < 3.8:
            film._smoke_plume(r, (-5.1, 1, 16.2), tm, seed=21, n=4+s.detail,
                              size=(0.45, 1.3), col=(183, 166, 139))
    for ch in s.chand:
        if ch["state"] == "down":
            scatter(r, (ch["x"], 0.87, ch["z"]), s.t-ch["t0"]-0.8, s.detail)
    if s.power_at is not None:
        for side in (-1, 1):
            color = (100, 245, 169) if s.power_restored else (255, 87, 30)
            glow(r, (side*12.09, 6.88, 11.5), color, 0.46, tm, 1.1)
        for x in (-7.7, 7.7):
            for z in (4, 10, 16, 22):
                glow(r, (x, 4.7, z-0.4), (255, 48, 18), 0.64, tm, 1.4)
    if s.py > 4 and s.pz > 27:
        paper_wash(r, tm, s.detail)
    if s.pz > 34:
        inferno(r, tm, s.detail)


def grade_house(surface, s):
    if s.power_at is None or not 0 < s.pz < 36:
        return
    age = s.t - s.power_at
    k = ease(age/0.85)
    surface.fill((int(145+110*k), int(131+59*k), int(136+36*k)), special_flags=pygame.BLEND_MULT)
    surface.fill((16, 2, 0), special_flags=pygame.BLEND_ADD)


def memory_strength(age):
    return ease(age/0.36)*ease((3.1-age)/0.67)


def road(r, s):
    from .revenge import set3d  # lazy: squad models
    from .revenge import trap_world as world  # lazy: plaza anchors
    from cutscenes import m8films as film  # lazy: match floodlight shafts
    tm = int(s.t*1000)
    if s.phase == "approach":
        age = s.t-s._phase_at
        recollection(r, set3d.squad(), -68.7, -11.2, age*1000, memory_strength(age), 38)
    if s.phase == "advance1":
        age = s.t-s._phase_at
        recollection(r, set3d.squad(), -51.5, 0.3, age*1000, memory_strength(age), 36)
    if s.phase == "advance2" and not s.radio_checked:
        x, z = world.RADIO_AT
        glow(r, (x, 0.58, z), (255, 213, 127), 0.32, tm, 1+0.4*math.sin(4*s.t))
    if s.floods_on:
        for i, (x, z) in enumerate(world.FLOOD_POLES):
            if s.flood_poles[i] and r.visible_sphere((x, 3, z), 9):
                film._searchlight_beam(r, (x, world.FLOOD_H, z), (x-5, 0, z-6),
                                       t=tm, steps=2+s.detail, intensity=0.16)
    lane_collapse(r, s, tm)
    if -12 < s.pz < 35:
        for x in (-47, -42, -37, -32):
            color = (121, 255, 173) if s.gate_open else (255, 66, 30)
            if x != -42:
                glow(r, (x, 4.78, 12.02), color, 0.63, tm, 1.2)
            if s.gate_open:
                glow(r, (x, 4.76, 19.07), color, 0.58, tm, 1.1)
    if s.cp >= 2:
        for x, z in ((-39, 13), (-45, 22)):
            if r.visible_sphere((x, 2, z), 7):
                film._smoke_plume(r, (x, 0.7, z), tm, seed=90+x, n=2+s.detail,
                                  rise=5, life=3.6, size=(0.55, 1.8))
    if s.phase in ("clear", "climb", "catwalk"):
        glow(r, (4.6, 8.6, 72), (255, 184, 96), 3.1, tm, 1.1)


def grade_road(surface, s):
    if s.phase in ("approach", "advance1"):
        k = memory_strength(s.t-s._phase_at)
        if k:
            surface.fill((int(36*k), int(23*k), int(10*k)), special_flags=pygame.BLEND_ADD)
    elif s.phase in ("clear", "climb", "catwalk"):
        k = ease((s.t-s.sunrise_at)/4)
        surface.fill((int(25*k), int(14*k), int(6*k)), special_flags=pygame.BLEND_ADD)


def lane_collapse(r, s, tm):
    """A broken lane indicator swings on its surviving hinge, then settles."""
    from cutscenes import m8films as film  # lazy: sparks
    if not r.visible_sphere((-42, 4.7, 12.2), 5):
        return
    age = -1 if s.lane_at is None else s.t-s.lane_at
    if age < 0:
        angle = 0
    else:
        angle = -31*(1-math.exp(-1.9*age)*math.cos(6*age))
        if age < 0.72:
            film._spark_burst(r, (-40.1, 5.2, 12.1), age, seed=80, n=8+4*s.detail)
    hinge = (-43.87, 5.19, 12.2)
    rigid(r, loose_sign, rot_z(angle), hinge)
    theta = math.radians(angle)
    lamp = (hinge[0] + 1.87*math.cos(theta) + 0.42*math.sin(theta),
            hinge[1] + 1.87*math.sin(theta) - 0.42*math.cos(theta), 12.03)
    if age < 0 or age < 1 and math.sin(14*age) > 0:
        glow(r, lamp, (123, 241, 183) if s.gate_open else (255, 54, 25), 0.6, tm, 1)


@lru_cache(None)
def loose_sign():
    m = Mesh()
    m.add(box(3.76, 0.86, 0.15, (28, 72, 75), center=(1.87, -0.42, 0)))
    m.add(box(3.8, 0.065, 0.17, (202, 177, 110), center=(1.87, -0.82, 0)))
    for i in range(5):
        for side in (-1, 1):
            m.add(box(0.085, 0.085, 0.06, (182, 231, 207),
                      center=(1.87+side*i*0.08, -0.63+i*0.078, -0.103)))
    return m
