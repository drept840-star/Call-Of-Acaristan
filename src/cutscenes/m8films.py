"""Mission 8 Revenge films: the meet at Route 12, Old Friends on the catwalk,
and the epilogue.

Scene renderers take ``(surface, t_ms)`` and are registered lazily from
``missions/m8/meta.py`` (``M8_SCENES``); the shots, captions and pacing live
in the ``m8.*`` timelines.  The meet and Old Friends play on the trap set
(``set3d``), the epilogue on the chase set (``chase_set``) and the two small
stages ``epilogue3d`` builds off the road.  Every shot moves: eased cranes,
dollies and push-ins, with the cast walking, turning and gesturing on cue.
"""
import math

import pygame

from cutscenes import m8stage as director

from core.config import WIDTH, font_terminal_small, font_title
from core.outfits import OUTFIT_GUARD
from cutscenes import fire3d as _f3d
from cutscenes import m6fx3d as _fx
from cutscenes import m6world3d as _w
from engine.anim import locomotion_pose, mask_pose
from engine3d import look as _look
from engine3d import Mesh, POSES, blend, box
from engine3d.core import Light, m_apply, m_mul, rot_y, v_add, v_sub
from engine3d.hold import hold_cached as _hold_cached
from engine3d.hold import POLES, solve_arm_safe
from missions.m7 import raid3d as R
from missions.m8.revenge import chase_set as CS
from missions.m8.revenge import epilogue3d as E
from missions.m8.revenge import set3d as S3

FILM = (800, int(_w.FILM_H * 800 / WIDTH))       # crisp HDR letterbox buffer
BIRI = ("biribel", OUTFIT_GUARD)
BODI = ("ally", "bodi")
TX, TZ, TYAW = S3.TRUCK_AT
CY, CZ = S3.CATWALK_Y, S3.CATWALK_Z
VASILE = S3.VASILE_AT
BIRI_CAT = (6.2, CY, CZ)

_BAND_BUF = []


def _band_surface():
    if not _BAND_BUF:
        _BAND_BUF.append(pygame.Surface((WIDTH, _w.FILM_H)))
    return _BAND_BUF[0]


def _reduced_motion():
    try:
        from core.user_settings import SETTINGS
        return bool(SETTINGS.reduced_motion)
    except Exception:
        return False


def _handheld(t, amp=0.02, roll_amp=0.45, seed=0):
    if _reduced_motion():
        return (0.0, 0.0, 0.0), 0.0
    s = t * 0.001
    dx = (math.sin(s * 9.3 + seed) * 0.55 + math.sin(s * 21.1 + seed * 1.7) * 0.45) * amp
    dy = (math.cos(s * 11.7 + seed * 0.9) * 0.55 + math.sin(s * 25.3 + seed * 2.1) * 0.45) * amp
    dz = (math.sin(s * 8.1 + seed * 1.3) * 0.6 + math.cos(s * 17.5 + seed) * 0.4) * amp * 0.6
    rl = (math.sin(s * 6.4 + seed * 1.4) * 0.65 + math.cos(s * 14.9 + seed * 0.5) * 0.35) * roll_amp
    return (dx, dy, dz), rl


def _qbez3(a, b, c, u):
    inv = 1.0 - u
    return tuple(inv * inv * a[i] + 2.0 * inv * u * b[i] + u * u * c[i] for i in range(3))


# --- shared -------------------------------------------------------------------


def k(t, start, length):
    """Clamped smoothstep over [start, start + length] ms."""
    x = max(0.0, min(1.0, (t - start) / float(length)))
    return x * x * (3.0 - 2.0 * x)


def mix(a, b, u):
    return tuple(x + (y - x) * u for x, y in zip(a, b))


def _yaw(a, b):
    return math.degrees(math.atan2(b[0] - a[0], b[2] - a[2]))


def _finish(surface, r, t, seed, tint=None, lut3d="moon_estate", bloom=0.26, bloom_knee=0.96):
    from core.config import draw_vignette
    band = surface.subsurface((0, _w.SAFE_TOP, WIDTH, _w.FILM_H))
    if getattr(r, "backend", "") == "gl":
        from game import grade3d_luts as _luts
        r.hdr = True
        off = _band_surface()
        post = {
            "bloom": bloom, "bloom_knee": bloom_knee,
            "lut": _fx.cine_curve(),
            "dither_step": _fx.DITHER_STEP,
        }
        if lut3d:
            post["lut3d"] = _luts.preset(lut3d)
        r.flush_to(off, post=post)
        if tint is not None:
            off.fill(tint, special_flags=pygame.BLEND_MULT)
        band.blit(off, (0, 0))
    else:
        buf = r.surface
        r.flush(buf)
        if tint is not None:
            buf.fill(tint, special_flags=pygame.BLEND_MULT)
        try:
            _fx.grade_cine(buf)
        except Exception:
            pass
        _fx.present_crisp(buf, band)
    draw_vignette(surface)


def _finish_full(surface, r, bar_frac=0.0):
    """Full-frame gameplay-graded presentation with smoothly retracting letterbox bars
    for seamless zero-fade match-cuts into Route 12 playable 3D scenes."""
    from core.config import HEIGHT, draw_vignette
    S3.present(r, surface)
    draw_vignette(surface)
    bh = int(round(_w.SAFE_TOP * max(0.0, min(1.0, bar_frac))))
    if bh > 0:
        surface.fill((0, 0, 0), (0, 0, WIDTH, bh))
        surface.fill((0, 0, 0), (0, HEIGHT - bh, WIDTH, bh))


def _plaza(eye, tgt, fov, t, lights=(), roll=0.0, size=FILM, draw_truck=True):
    r = S3.frame(eye, tgt, fov, lights=lights, t=int(t), size=size, roll=roll, draw_truck=draw_truck)
    del _w.LAST[:]
    return r


def _searchlight_beam(r, origin, target, col=(255, 224, 168), t=0,
                      steps=5, rad0=0.38, rad1=2.6, intensity=0.30):
    """GPU-native volumetric floodlight / headlight cone (keeps HDR bloom active)."""
    r.add_sprite(origin, _fx.glow(col, rad0 * 1.4, int(t), core=(255, 250, 236),
                                  intensity=1.2, max_px=36), layer=_fx.FX_LAYER)
    for i in range(1, steps + 1):
        f = i / float(steps)
        p = mix(origin, target, f * 0.86)
        rad = rad0 + (rad1 - rad0) * f
        r.add_sprite(p, _fx.haze(col, rad, int(t), seed=400 + i,
                                 intensity=intensity * (1.0 - 0.68 * f)),
                     layer=_fx.FX_LAYER)


def _smoke_plume(r, pos, t, seed=1, n=5, life=1.4, size=(0.35, 1.35),
                 rise=0.85, drift=(0.5, -0.8), col=(72, 72, 78)):
    """GPU-native billowing dust/smoke plume using fire3d.emit_smoke sprites."""
    sec = t * 0.001
    bx, by, bz = pos
    for i in range(n):
        a = (sec / max(0.25, life) + i / float(n)) % 1.0
        px = bx + drift[0] * a + 0.18 * math.sin(sec * 2.0 + seed + i)
        py = by + rise * a
        pz = bz + drift[1] * a + 0.18 * math.cos(sec * 1.7 + seed + i)
        sz = size[0] + (size[1] - size[0]) * a
        r.add_sprite((px, py, pz),
                     _f3d.emit_smoke(t, seed=seed + i * 7, size_m=sz, heat=0.0, shade_col=col),
                     layer=2)


def _spark_burst(r, pos, age_s, seed=1, n=16, col=(255, 212, 118), speed=4.4, dur=0.72):
    """GPU-native 3D ballistic spark streaks + core flash."""
    if not (0.0 <= age_s < dur):
        return
    bx, by, bz = pos
    if age_s < 0.20:
        fk = (1.0 - age_s / 0.20) ** 1.6
        r.add_sprite(pos, _fx.flash(age_s * 1000.0, col=col, radius_m=1.35, dur_ms=200.0),
                     layer=_fx.FX_LAYER)
        r.add_sprite(pos, _fx.glow(col, 0.85 + age_s * 2.2, int(age_s * 1000.0),
                                   core=(255, 252, 240), intensity=1.8 * fk, max_px=64),
                     layer=_fx.FX_LAYER)
    hot = max(0.0, 1.0 - age_s / dur)
    for i in range(n):
        ang = i * 2.399963 + seed * 0.71
        elev = 0.22 + ((i * 37 + seed * 13) % 10) * 0.11
        spd = speed * (0.45 + ((i * 19 + seed * 7) % 11) * 0.08)
        vx, vz, vy = math.cos(ang) * spd, math.sin(ang) * spd, spd * elev
        t1, t0 = age_s, max(0.0, age_s - 0.045)
        y1 = max(0.04, by + vy * t1 - 4.9 * t1 * t1)
        y0 = max(0.04, by + vy * t0 - 4.9 * t0 * t0)
        if y1 <= 0.045 and y0 <= 0.045:
            continue
        scol = (min(255, int(col[0] * (0.55 + 0.45 * hot))),
                min(255, int(col[1] * (0.45 + 0.55 * hot))),
                min(255, int(col[2] * (0.35 + 0.65 * hot))))
        r.add_line3d((bx + vx * t0, y0, bz + vz * t0),
                     (bx + vx * t1, y1, bz + vz * t1), scol, 2 if i % 3 == 0 else 1, layer=2)


def _pump_curve(u):
    """0..1 crisp pump-action rack stroke (pull back, brief stop, slam forward)."""
    if u <= 0.0 or u >= 1.0:
        return 0.0
    if u < 0.42:
        x = u / 0.42
        return x * x * (3.0 - 2.0 * x)
    if u < 0.56:
        return 1.0
    x = (u - 0.56) / 0.44
    return 1.0 - x * x * (3.0 - 2.0 * x)


def _biri_pump(r, base_pose, pos, yaw, t, pump_u, mode="ready", **kw):
    """Draw Biribel with the Fallow 12's real IK-locked sliding fore-end pump."""
    pump_k = _pump_curve(max(0.0, min(1.0, pump_u)))
    hum = _w.hum(BIRI, flags=("shotgun", "nopump"))
    pose = R._shotgun_hold(hum, base_pose, mode, ("m7player_sg", mode), pump_k)
    kw.setdefault("expression", "angry")
    amp = 0.0 if pump_k > 0.01 else kw.pop("amp", 0.08)
    if pump_k > 0.01:
        kw.pop("amp", None)
    joints = director.performance(r, BIRI, pose, pos, yaw, t, seed=93, amp=amp,
                      rifle_on=True, flags=("shotgun", "nopump"), **kw)
    if joints:
        R.draw_shotgun_pump(r, joints.get("rhand"), joints.get("rifle_m"), pump_k)
    return joints


def _road(eye, tgt, fov, t, look="dawn", lights=(), roll=0.0):
    r = CS.frame(eye, tgt, fov, t=int(t), size=FILM, look=look, lights=lights)
    if roll:
        r.set_camera(eye, tgt, fov, roll)
    del _w.LAST[:]
    return r


def _walk_loco(upper_pose, dist_m, speed, phase_off=0.0, stride=1.48, sprint=0.0):
    """Distance-synced physical walk/sprint combining locomotion_pose legs with weapon upper body."""
    if speed <= 0.05:
        return dict(upper_pose)
    lower = locomotion_pose(speed, 0.0, dist_m * (math.tau / stride) + phase_off, sprint=sprint)
    return mask_pose(lower, upper_pose)


def _arms(pose, src):
    out = dict(pose)
    for key in R._ARMS:
        if key in src:
            out[key] = src[key]
    return out


def _walk(t, speed=0.8, **kw):
    """The M7 film walk: legs, arm swing and a light bob."""
    ph = t * 0.0062 * speed
    s = math.sin(ph)
    p = dict(POSES["stand"])
    p.update(lhip_p=24 * s, rhip_p=-24 * s, lkn=max(0.0, -s) * 34, rkn=max(0.0, s) * 34,
             lsh_p=-16 * s, rsh_p=16 * s, lel=12, rel=12, spine=4)
    p.update(kw)
    return p


def _biri_gun(pose, mode="ready"):
    """Biribel's pose with the shotgun held (``ready`` low, ``aim`` shouldered)."""
    hum = _w.hum(BIRI, flags=("shotgun",))
    return R._held(hum, pose, "shotgun", mode, ("m7player", mode))


def _bodi_gun(pose):
    hum = _w.hum(BODI, flags=("os12",))
    return R._held(hum, pose, "os12", "ready", ("m8_bodi_os12", "ready"))


def _biri(r, pose, pos, yaw, t, gun=True, **kw):
    kw.setdefault("expression", "neutral")
    return director.performance(r, BIRI, pose, pos, yaw, t, seed=93, amp=kw.pop("amp", 0.25),
                    rifle_on=gun, flags=("shotgun",) if gun else (), **kw)


def _bodi(r, pose, pos, yaw, t, **kw):
    kw.setdefault("expression", "neutral")
    return director.performance(r, BODI, pose, pos, yaw, t, seed=61, amp=kw.pop("amp", 0.3),
                    rifle_on=True, flags=("os12",), **kw)


def _vasile(r, pose, yaw, t, pos=VASILE, **kw):
    kw.setdefault("expression", "stern")
    return director.performance(r, "vasile", pose, pos, yaw, t, seed=71, amp=kw.pop("amp", 0.3), **kw)


def _talk(t, start=250, length=3000):
    """Mouth flap for a line that starts ``start`` ms in."""
    if t < start or t > start + length:
        return 0.0
    return abs(math.sin((t - start) * 0.011)) * 0.8 * (0.6 + 0.4 * abs(math.sin(t * 0.0023)))


def _sodium(t):
    """The two M2 street lamps nearest the truck, cold dawn left on."""
    out = []
    for col, row in ((16, 69), (16, 61)):
        x, z = S3.tile(col, row)
        out.append({"pos": (x, 3.6, z), "color": (255, 168, 96), "intensity": 0.7, "range": 16.0})
    return out


# --- the meet -------------------------------------------------------------------

B_MEET = (TX + 0.85, 0.0, TZ + 3.5)      # Bodi, off the tractor bonnet
Q_MEET = (TX + 2.45, 0.0, TZ + 2.7)      # Biribel, beside him


def _meet_lights(t):
    """Route 12 pre-dawn sodium lamps + warm idling tractor headlight bounce + sky rim."""
    out = list(_sodium(t))
    out.append({"pos": (TX + 0.5, 1.35, TZ + 2.8), "color": (255, 206, 138), "intensity": 0.42, "range": 13.0})
    out.append({"pos": (TX + 3.6, 2.6, TZ + 1.2), "color": (132, 162, 224), "intensity": 0.24, "range": 12.0})
    return out


def _tractor_headlights(r, t):
    """Warm idling headlight glows + subtle exhaust wisp on Bodi's parked tractor."""
    rad = math.radians(TYAW)
    sn, cs = math.sin(rad), math.cos(rad)
    for sx in (-0.52, 0.52):
        lx = TX + cs * sx + sn * 1.95
        lz = TZ - sn * sx + cs * 1.95
        r.add_sprite((lx, 1.16, lz),
                     _fx.glow((255, 224, 164), 0.72, int(t), flicker=0.04, seed=11 + int(sx * 10),
                              core=(255, 248, 228), intensity=0.95, max_px=28),
                     layer=_fx.FX_LAYER)
    # Faint warm diesel idle haze rising off the exhaust stack
    s = t * 0.001
    for i in range(3):
        eu = (s * 0.55 + i * 0.33) % 1.0
        px = TX - cs * 0.45 + sn * 0.9 + 0.25 * eu
        py = 2.05 + 1.35 * eu
        pz = TZ + sn * 0.45 + cs * 0.9 + 0.20 * eu
        r.add_sprite((px, py, pz),
                     _fx.haze((156, 152, 164), 0.24 + 0.48 * eu, int(t),
                              seed=55 + i, intensity=0.18 * math.sin(eu * math.pi)),
                     layer=_fx.FX_LAYER)


def meet_echo(surface, t):
    """Match the occupied road to the empty one without moving the horizon."""
    u = k(t, 0, 4800)
    x, z = -68.7, -11.2
    eye = (x+0.3-0.52*u, 1.76-0.18*u, z-6.1+0.36*u)
    strength = 1-k(t, 2680, 600)
    key = director.point((x-1, 2.8, z-2), (255, 207, 135), 0.49*strength, 7)
    r = _plaza(eye, (x, 1.49, z), 47-2*u, t, lights=[key])
    director.recollection(r, S3.squad(), x, z, t, strength, -12)
    _finish(surface, r, t, 82, lut3d="amber_dawn", bloom=0.28)
    if strength:
        surface.fill((int(strength*22), int(strength*12), 3), special_flags=pygame.BLEND_ADD)


def radio_echo(surface, t):
    """Darius turns to the others. The empty frame holds for the last half second."""
    u = k(t, 0, 3450)
    x, z = -68.7, -11.2
    eye = (x+1.85-0.48*u, 1.79, z-3.7+0.16*u)
    key = director.point((x+1, 2.4, z-1.6), (255, 214, 151), 0.52, 6)
    r = _plaza(eye, (x+1.15-0.5*u, 1.71, z-0.45), 34+6*u, t, lights=[key])
    director.recollection(r, S3.squad(), x, z, t, 1-k(t, 2470, 460), -8)
    _finish(surface, r, t, 83, lut3d="amber_dawn")


def friends_silence(surface, t):
    """Hold on Biribel as his eyes leave the road and return to Vasile."""
    u = k(t, 0, 2500)
    eye = (BIRI_CAT[0]-2.48+0.18*u, CY+1.76, CZ-0.97+0.15*u)
    target = (BIRI_CAT[0], CY+1.74, CZ)
    r = _plaza(eye, target, 32.0, t, lights=_catwalk_lights())
    pose = dict(POSES["stand"], head_p=10-11*k(t, 950, 910),
                head_y=-14+14*k(t, 600, 1250), spine=4-2*u)
    _biri(r, _biri_gun(pose, "ready"), BIRI_CAT, _yaw(BIRI_CAT, VASILE), t,
          mouth=0, amp=0.09, expression="sad" if t < 1420 else "stern")
    _finish(surface, r, t, 84)


def meet_dawn(surface, t):
    """High-octane Route 12 convoy arrival & ambush prep (3 hard cuts):
    0..2100ms: Low skim past smoking burnt tanker as Guard floodlights snap ON;
    2100..4400ms: Bodi's tractor roars up Route 12 south approach and skids to a halt in dust;
    4400..6400ms: Tight weapon-prep two-shot — Biribel racks 12-gauge, Bodi slaps OS-12 mag."""
    if t < 2100:
        # Cut 1A: Low aggressive flyover past smoking burnt M2 tanker + floodlights snapping ON!
        u = k(t, 0, 2100)
        floods_on = t >= 850
        snap_age = max(0.0, (t - 850) * 0.001)
        (tkx, tkz), _L, _W = S3.TANKER
        jit, jroll = _handheld(t, amp=0.030, roll_amp=0.52, seed=1)
        eye = v_add(mix((-46.0, 2.7, 21.0), (-26.5, 4.4, 33.0), u), jit)
        tgt = mix((tkx - 2.0, 2.1, tkz - 1.5), (tkx + 6.0, 4.2, tkz + 10.0), u)
        lights = list(_sodium(t))
        if floods_on:
            flash_k = 1.0 + 0.8 * math.exp(-snap_age * 7.0)
            lights.append({"pos": (-35.0, 5.4, 28.0), "color": (255, 214, 152),
                           "intensity": 1.35 * flash_k, "range": 22.0})
            lights.append({"pos": (-12.0, 5.4, 44.0), "color": (255, 206, 140),
                           "intensity": 1.25 * flash_k, "range": 22.0})
        r = _plaza(eye, tgt, 48.0 - 4.0 * u, t, lights=lights, roll=-2.4 + 1.4 * u + jroll)
        # Burnt M2 tanker still smoldering with dark smoke & low ember glow
        _smoke_plume(r, (tkx, 1.8, tkz), int(t), seed=19, n=6,
                     life=2.4, size=(0.55, 2.1), rise=1.4, drift=(0.9, 0.4), col=(44, 42, 48))
        r.add_sprite((tkx + 0.8, 1.3, tkz - 0.6),
                     _fx.glow((255, 110, 38), 1.1, int(t), flicker=0.18, seed=21,
                              core=(255, 210, 118), intensity=0.85, max_px=36), layer=_fx.FX_LAYER)
        if floods_on:
            _searchlight_beam(r, (-35.0, 5.8, 28.0), (-44.0, 0.2, 14.0), (255, 224, 166), t, steps=5, rad0=0.42, rad1=3.1, intensity=0.32)
            _searchlight_beam(r, (-12.0, 5.8, 44.0), (-24.0, 0.2, 28.0), (255, 218, 158), t, steps=5, rad0=0.42, rad1=3.1, intensity=0.28)
        _finish(surface, r, t, 1, lut3d="moon_estate")
        return

    if t < 4400:
        # Cut 1B: Bodi's tractor roaring up south approach road and skidding hard into TRUCK_AT!
        from missions.m8.revenge import chase3d as C
        u = max(0.0, min(1.0, (t - 2100) / 2300.0))
        decel = 1.0 - (1.0 - u) ** 2.5
        cur_z = (TZ - 31.0) + 31.0 * decel
        if cur_z < TZ - 6.0:
            cur_x = S3.south_road_x(cur_z)
        else:
            sx0 = S3.south_road_x(TZ - 6.0)
            cur_x = sx0 + (TX - sx0) * ((cur_z - (TZ - 6.0)) / 6.0)
        cur_yaw = TYAW * _k_val(u, 0.55, 0.95)
        brake_u = _k_val(u, 0.55, 0.96)
        pitch = 4.6 * math.sin(math.pi * _k_val(u, 0.52, 0.95))
        roll_v = -2.4 * math.sin(math.pi * _k_val(u, 0.58, 0.96))
        odo = 31.0 * decel
        tpos = (cur_x, 0.0, cur_z)

        jit, jroll = _handheld(t, amp=0.030 + 0.025 * brake_u, roll_amp=0.55, seed=5)
        eye = v_add(mix((TX - 7.8, 1.58, TZ - 13.5), (TX - 6.4, 1.76, TZ + 3.2), u), jit)
        tgt = (cur_x + 0.3, 1.52, cur_z + 0.4)
        lights = list(_sodium(t))
        lights.append({"pos": (cur_x + 0.4, 1.35, cur_z + 3.4), "color": (255, 224, 162),
                       "intensity": 1.35, "range": 17.0})
        r = _plaza(eye, tgt, 50.0 - 4.0 * u, t, lights=lights, roll=-2.8 + 1.4 * u + jroll, draw_truck=False)
        CS.put_wheeled(r, "tractor", tpos, cur_yaw, pitch, odo, roll_v)
        seat = CS._xf((0.0, 0.88, -0.75), tpos, cur_yaw, pitch, roll_v)
        drv_pose = dict(C._SEATED, spine=6.0 + 7.0 * brake_u,
                        lsh_p=46.0 + 6.0 * brake_u, rsh_p=46.0 + 6.0 * brake_u,
                        head_p=4.0 * brake_u, body_p=pitch * 0.5, body_r=roll_v * 0.5)
        director.performance(r, BODI, drv_pose, seat, cur_yaw, int(t), seed=61, amp=0.15,
                 rifle_on=False, mouth=0.0, expression="stern")
        # Headlight beams slicing the dawn mist + heavy diesel exhaust & brake-skid dust
        for sx in (-0.52, 0.52):
            hl = CS._xf((sx, 1.16, 1.95), tpos, cur_yaw, pitch, roll_v)
            h_end = CS._xf((sx * 1.4, 0.5, 10.5), tpos, cur_yaw, pitch, roll_v)
            _searchlight_beam(r, hl, h_end, (255, 230, 174), t, steps=4, rad0=0.28, rad1=1.45, intensity=0.28)
        ex_p = CS._xf((-0.45, 2.25, 0.85), tpos, cur_yaw, pitch, roll_v)
        _smoke_plume(r, ex_p, int(t), seed=61, n=4,
                     life=1.1, size=(0.22, 0.88), rise=1.2, drift=(-0.4, -1.6), col=(56, 58, 66))
        if u > 0.28:
            for wx in (-0.85, 0.85):
                dp = CS._xf((wx, 0.18, -1.35), tpos, cur_yaw, 0.0, 0.0)
                _smoke_plume(r, dp, int(t), seed=int(70 + wx * 10), n=5,
                             life=1.4, size=(0.38, 1.48), rise=0.75, drift=(0.5, -1.3), col=(86, 82, 78))
        _finish(surface, r, t, 2, lut3d="moon_estate")
        return

    # Cut 1C: Tight heroic weapon-prep two-shot beside the smoking tractor (clean headroom!)
    u = k(t, 4400, 2000)
    pump_u = max(0.0, min(1.0, (t - 4850) / 560.0))
    mag_u = max(0.0, min(1.0, (t - 5350) / 540.0))
    jit, jroll = _handheld(t, amp=0.016, roll_amp=0.32, seed=8)
    eye = v_add(mix((TX + 4.85, 1.42, TZ + 6.45), (TX + 4.10, 1.50, TZ + 5.75), u), jit)
    tgt = mix((TX + 1.45, 1.44, TZ + 3.0), (TX + 1.60, 1.48, TZ + 2.95), u)
    r = _plaza(eye, tgt, 43.0 - 3.0 * u, t, lights=_meet_lights(t), roll=1.2 * (1.0 - u) + jroll)
    _tractor_headlights(r, t)
    _smoke_plume(r, (TX - 0.5, 0.35, TZ + 0.5), int(t), seed=74, n=4,
                 life=1.5, size=(0.45, 1.4), rise=0.45, drift=(0.6, 0.4), col=(84, 82, 80))

    settle = math.sin(math.pi * mag_u) * 3.0 if 0.0 < mag_u < 1.0 else 0.0
    b_pose = _bodi_gun(dict(POSES["stand"], spine=5.0 + settle, head_y=-12.0))
    _bodi(r, b_pose, B_MEET, _yaw(B_MEET, Q_MEET) - 34.0, t, mouth=0.0, expression="stern", amp=0.10)

    _biri_pump(r, dict(POSES["ready"], spine=6.0, head_p=-4.0), Q_MEET, 14.0, t, pump_u,
               mouth=0.0, expression="angry", amp=0.08)
    _finish(surface, r, t, 3, lut3d="moon_estate")


def _k_val(u, a, b):
    x = max(0.0, min(1.0, (u - a) / max(1e-5, b - a)))
    return x * x * (3.0 - 2.0 * x)


def meet_drive(surface, t):
    """Kinetic 2-cut tight exchange ("I'll drive. You think."):
    0..1800ms: Tight handheld close-up on Bodi slapping his OS-12 bolt in headlight mist;
    1800..2800ms: Hard reverse close-up on Biribel pumping a shell and locking eyes on the gantry."""
    if t < 1800:
        u = k(t, 0, 1800)
        jit, jroll = _handheld(t, amp=0.012, roll_amp=0.22, seed=2)
        eye = v_add(mix((TX + 3.10, 1.64, TZ + 5.60), (TX + 2.75, 1.62, TZ + 5.15), u), jit)
        tgt = (B_MEET[0] + 0.15, 1.56, B_MEET[2] - 0.08)
        r = _plaza(eye, tgt, 39.0 - 2.5 * u, t, lights=_meet_lights(t), roll=-0.8 + jroll)
        _tractor_headlights(r, t)
        nod = math.sin(k(t, 1050, 580) * math.pi) * 8.0
        bp = _bodi_gun(dict(POSES["talk_turn"], head_p=nod, spine=4.0, head_y=-14.0))
        _bodi(r, bp, B_MEET, _yaw(B_MEET, Q_MEET) - 24.0, t,
              mouth=_talk(t, 180, 1500), expression="stern", amp=0.12)
        _biri(r, _biri_gun(dict(POSES["stand"], head_y=-18.0, spine=3.0)), Q_MEET,
              _yaw(Q_MEET, B_MEET) + 14.0, t, mouth=0.0, expression="angry", amp=0.08)
        _finish(surface, r, t, 4, lut3d="moon_estate")
        return

    # Cut 2B: Reverse tight close-up on Biribel racking the 12-gauge & snapping eyes north!
    u = k(t, 1800, 1000)
    pump_u = max(0.0, min(1.0, (t - 2020) / 480.0))
    jit, jroll = _handheld(t, amp=0.014, roll_amp=0.26, seed=9)
    eye = v_add(mix((Q_MEET[0] + 1.65, 1.62, Q_MEET[2] + 2.85),
                    (Q_MEET[0] + 1.30, 1.62, Q_MEET[2] + 2.45), u), jit)
    tgt = (Q_MEET[0], 1.54, Q_MEET[2])
    r = _plaza(eye, tgt, 38.0 - 2.0 * u, t, lights=_meet_lights(t), roll=1.1 + jroll)
    _tractor_headlights(r, t)
    _biri_pump(r, dict(POSES["ready"], head_y=-18.0 * (1.0 - u), head_p=-6.0 * u, spine=5.0),
               Q_MEET, 22.0, t, pump_u, mouth=0.0, expression="angry", amp=0.08)
    _bodi(r, _bodi_gun(dict(POSES["stand"], spine=3.0)), B_MEET, 14.0, t, mouth=0.0, amp=0.08)
    _finish(surface, r, t, 5, lut3d="moon_estate")


def meet_gantry(surface, t):
    """Aggressive 3-cut thriller montage on Vasile's Route 12 killbox:
    0..1750ms: Guard ambush snipers behind the sandbag bunkers snapping red laser optics ON;
    1750..3650ms: Close side-angle on Vasile flicking his lit cigarette ember off the catwalk;
    3650..5400ms: Hard telephoto punch-in straight up onto Vasile's cold silhouette."""
    s = t * 0.001

    if t < 1750:
        # Cut 3A: Guard ambush gunners behind Route 12 sandbag bunkers snapping red lasers ON!
        u = k(t, 0, 1750)
        jit, jroll = _handheld(t, amp=0.024, roll_amp=0.45, seed=13)
        eye = v_add(mix((-18.6, 1.55, 37.8), (-11.2, 1.72, 39.2), u), jit)
        tgt = mix((-14.5, 1.25, 43.2), (-2.0, 1.35, 46.2), u)
        lights = [
            {"pos": (-12.0, 5.5, 44.0), "color": (255, 204, 142), "intensity": 1.15, "range": 20.0},
            {"pos": (-16.0, 2.2, 40.5), "color": (132, 168, 236), "intensity": 0.36, "range": 12.0},
        ]
        r = _plaza(eye, tgt, 40.0 - 3.0 * u, t, lights=lights, roll=-2.2 + 1.0 * u + jroll)
        g_hum = _w.hum("guard", flags=("os12",))
        g_aim = R._held(g_hum, dict(POSES["crouch"], spine=10.0), "os12", "aim", ("m8_ambush_aim", "aim"))
        laser_on = t >= 420
        for idx, (gx, gz, gyaw) in enumerate(((-14.8, 43.7, 202.0), (-13.2, 43.9, 194.0), (1.4, 47.2, 208.0))):
            director.performance(r, "guard", g_aim, (gx, 0.0, gz), gyaw, int(t), seed=240 + idx,
                     amp=0.05, rifle_on=True, flags=("os12",))
            if laser_on:
                sw = 3.5 * math.sin(s * 3.1 + idx * 1.7)
                src = (gx - 0.15, 1.18, gz - 0.45)
                dst = (-48.0 + sw, 0.85, 2.0 + idx * 6.0)
                r.add_line3d(src, dst, (255, 42, 36), 2, layer=2)
                r.add_sprite(src, _fx.glow((255, 48, 38), 0.30, int(t), core=(255, 224, 212),
                                           intensity=1.35, max_px=22), layer=_fx.FX_LAYER)
        _finish(surface, r, t, 6, lut3d="moon_estate")
        return

    if t < 3650:
        # Cut 3B: Close side-angle on Vasile flicking his lit cigarette off the catwalk rail!
        u = k(t, 1750, 1900)
        flick_u = k(t, 2200, 420)
        fall_age = (t - 2450) * 0.001
        jit, jroll = _handheld(t, amp=0.014, roll_amp=0.25, seed=15)
        eye = v_add(mix((VASILE[0] - 2.75, CY + 1.62, VASILE[2] - 3.05),
                        (VASILE[0] - 2.55, CY + 1.46, VASILE[2] - 2.85), u), jit)
        tgt = mix((VASILE[0] - 0.1, CY + 1.52, VASILE[2] - 0.1),
                  (VASILE[0] - 0.2, CY + 1.24, VASILE[2] - 0.65), k(t, 2450, 1100))
        lights = [
            {"pos": (VASILE[0], CY - 1.0, VASILE[2] - 2.4), "color": (255, 186, 112), "intensity": 0.52, "range": 12.0},
            {"pos": (VASILE[0] - 2.6, CY + 2.0, VASILE[2] - 2.8), "color": (146, 174, 232), "intensity": 0.30, "range": 11.0},
        ]
        r = _plaza(eye, tgt, 39.0 - 2.0 * u, t, lights=lights, roll=1.0 + jroll)
        # Right arm lowers from mouth to flick cigarette over the south rail
        rsh_p = 28.0 + 18.0 * flick_u - 22.0 * k(t, 2650, 500)
        rel = 62.0 - 44.0 * flick_u
        v_pose = dict(POSES["stand"], head_p=5.0 + 8.0 * k(t, 2450, 600), spine=3.0, rsh_p=rsh_p, rel=rel)
        v_joints = _vasile(r, v_pose, 180.0, t, mouth=0.0, amp=0.10)
        if fall_age < 0.0 and v_joints and "head" in v_joints:
            hd = v_joints["head"]
            cpos = (hd[0] - 0.05, hd[1] - 0.06, hd[2] - 0.18)
            r.add_sprite(cpos, _fx.glow((255, 118, 42), 0.11, int(t), flicker=0.25, seed=71,
                                        core=(255, 228, 152), intensity=1.25, max_px=10), layer=_fx.FX_LAYER)
            _smoke_plume(r, cpos, int(t), seed=72, n=3, life=0.9, size=(0.06, 0.24),
                         rise=0.45, drift=(0.15, -0.1), col=(118, 122, 134))
        elif fall_age >= 0.0:
            # Glowing cigarette butt arcing over the catwalk rail & trailing sparks!
            ex = VASILE[0] - 0.12 - 0.25 * fall_age
            ey = max(0.08, (CY + 1.32) + 0.55 * fall_age - 4.4 * fall_age * fall_age)
            ez = VASILE[2] - 0.45 - 1.65 * fall_age
            ep = (ex, ey, ez)
            t0 = max(0.0, fall_age - 0.07)
            ep0 = (VASILE[0] - 0.12 - 0.25 * t0,
                   max(0.08, (CY + 1.32) + 0.55 * t0 - 4.4 * t0 * t0),
                   VASILE[2] - 0.45 - 1.65 * t0)
            r.add_line3d(ep0, ep, (255, 148, 52), 2, layer=2)
            r.add_sprite(ep, _fx.glow((255, 112, 34), 0.14, int(t), core=(255, 232, 154),
                                      intensity=1.45, max_px=12), layer=_fx.FX_LAYER)
        _finish(surface, r, t, 7, lut3d="moon_estate")
        return

    # Cut 3C: Hard telephoto punch-in straight up onto Vasile's cold stare!
    u = k(t, 3650, 1750)
    jit, jroll = _handheld(t, amp=0.015, roll_amp=0.28, seed=18)
    eye = v_add(mix((-4.8, 5.4, 41.8), (-2.2, 6.75, 45.2), u), jit)
    tgt = (VASILE[0], CY + 1.32, VASILE[2])
    lights = [
        {"pos": (VASILE[0], CY - 1.1, VASILE[2] - 2.2), "color": (255, 186, 112), "intensity": 0.54, "range": 12.0},
        {"pos": (VASILE[0] - 2.5, CY + 2.2, VASILE[2] - 3.0), "color": (146, 174, 232), "intensity": 0.32, "range": 11.0},
    ]
    r = _plaza(eye, tgt, 31.0 - 9.0 * u, t, lights=lights, roll=-1.2 * (1.0 - u) + jroll)
    _vasile(r, dict(POSES["stand"], head_p=7.0, spine=2.0), 180.0, t, mouth=0.0, amp=0.10, expression="stern")
    # Dramatic backlighting flood flares flanking the gantry deck
    _searchlight_beam(r, (VASILE[0] - 5.2, CY + 0.5, VASILE[2] + 0.8),
                      (VASILE[0] - 11.0, 0.2, 32.0), (255, 214, 152), t, steps=4, rad0=0.32, rad1=2.2, intensity=0.22)
    _finish(surface, r, t, 8, lut3d="moon_estate")


def meet_walk(surface, t):
    """Explosive tactical sprint-in from Bodi's idling tractor onto TrapScene cp=0 marks
    through swirling headlight dust as the camera whips around Biribel into the live OTS."""
    walk_u = k(t, 450, 3250)
    push_u = k(t, 1450, 2650)
    b_p0, b_p1 = (TX + 1.2, 0.0, TZ + 1.8), (-73.4, 0.0, -16.6)
    bd_p0, bd_p1 = (TX - 0.2, 0.0, TZ + 1.5), (-74.8, 0.0, -17.0)
    b_pos = mix(b_p0, b_p1, walk_u)
    bd_pos = mix(bd_p0, bd_p1, walk_u)

    jit, jroll = _handheld(t, amp=0.022 * (1.0 - push_u), roll_amp=0.40 * (1.0 - push_u), seed=4)
    eye_cine = v_add(mix((-70.2, 1.32, -13.8), (-70.4, 1.52, -15.2), k(t, 0, 1500)), jit)
    eye_mid = (-70.0, 1.76, -18.2)
    eye_play = (-74.3584, 1.9051, -19.0646)
    tgt_cine = mix((-74.4, 1.30, -18.2), (-73.6, 1.36, -16.6), k(t, 0, 1500))
    tgt_play = (-67.9462, 1.2075, -11.4228)
    eye = _qbez3(eye_cine, eye_mid, eye_play, push_u)
    tgt = _qbez3(tgt_cine, (b_pos[0] + 0.8, 1.42, b_pos[2] + 0.9), tgt_play, push_u)
    fov = 46.0 + (62.0 - 46.0) * push_u

    r = _plaza(eye, tgt, fov, t, lights=_meet_lights(t), roll=jroll, size=S3.RES)
    _tractor_headlights(r, t)
    # Swirling headlight dust haze as they charge into the killbox
    _smoke_plume(r, (TX + 0.8, 0.35, TZ + 2.8), int(t), seed=44, n=4,
                 life=1.5, size=(0.45, 1.5), rise=0.45, drift=(0.8, 0.9), col=(88, 86, 90))

    spd_k = math.sin(math.pi * walk_u) if 0.01 < walk_u < 0.99 else 0.0
    b_dist = math.hypot(b_p1[0] - b_p0[0], b_p1[2] - b_p0[2]) * walk_u
    bd_dist = math.hypot(bd_p1[0] - bd_p0[0], bd_p1[2] - bd_p0[2]) * walk_u
    b_yaw = _yaw(b_p0, b_p1) * (1.0 - walk_u) + 40.0 * walk_u
    bd_yaw = _yaw(bd_p0, bd_p1) * (1.0 - walk_u) + 38.0 * walk_u

    b_pose = _walk_loco(_biri_gun(dict(POSES["ready"], spine=7.0 + 6.0 * spd_k)),
                        b_dist, 4.4 * spd_k, phase_off=0.0, sprint=0.95 * spd_k)
    bd_pose = _walk_loco(_bodi_gun(dict(POSES["ready"], spine=6.0 + 6.0 * spd_k)),
                         bd_dist, 4.2 * spd_k, phase_off=1.9, sprint=0.95 * spd_k)
    _bodi(r, bd_pose, bd_pos, bd_yaw, t, mouth=0.0, expression="stern", amp=0.06)
    _biri(r, b_pose, b_pos, b_yaw, t, mouth=0.0, expression="angry", amp=0.05)
    _finish_full(surface, r, bar_frac=1.0 - push_u)


# --- Old Friends ------------------------------------------------------------------


def _catwalk_lights():
    """Subtle warm plaza floodlight under-fill + cool pre-dawn sky rim on the catwalk."""
    return [
        {"pos": (4.9, CY - 1.3, CZ - 2.6), "color": (255, 186, 118), "intensity": 0.42, "range": 14.0},
        {"pos": (2.2, CY + 2.2, CZ - 2.6), "color": (136, 168, 230), "intensity": 0.28, "range": 12.0},
        {"pos": (7.6, CY + 2.2, CZ + 2.2), "color": (224, 168, 136), "intensity": 0.24, "range": 12.0},
    ]


def _friends(r, t, vpose=None, vyaw=90.0, bmode="ready", bpos=BIRI_CAT, bmouth=0.0, vmouth=0.0,
             expression="stern"):
    _vasile(r, vpose or dict(POSES["stand"]), vyaw, t, mouth=vmouth, expression=expression)
    _biri(r, _biri_gun(dict(POSES["stand"]), bmode), bpos, _yaw(bpos, VASILE), t,
          mouth=bmouth, expression="angry", amp=0.15)


def friends_catwalk(surface, t):
    """2-cut catwalk confrontation opener:
    0..2200ms: Low upward crane as Biribel strides down the catwalk with heat-smoking shotgun over burning plaza;
    2200..4400ms: Hard cut to tight tense profile close-up as Biribel pumps a shell and Vasile turns to face him."""
    if t < 2200:
        u = k(t, 0, 2200)
        jit, jroll = _handheld(t, amp=0.016, roll_amp=0.30, seed=10)
        eye = v_add(mix((12.6, CY - 2.6, CZ - 7.6), (9.8, CY - 0.8, CZ - 5.8), u), jit)
        tgt = mix((8.2, CY + 1.05, CZ), (5.8, CY + 1.24, CZ), u)
        r = _plaza(eye, tgt, 44.0 - 2.0 * u, t, lights=_catwalk_lights(), roll=-1.4 * (1.0 - u) + jroll)
        w = k(t, 0, 2200)
        b_p0 = (8.6, CY, CZ)
        bpos = mix(b_p0, (6.55, CY, CZ), w)
        spd_k = math.sin(math.pi * w) if 0.02 < w < 0.98 else 0.0
        dist_b = abs(b_p0[0] - 6.55) * w
        pose = _walk_loco(_biri_gun(dict(POSES["stand"], spine=6.0)), dist_b, 2.2 * spd_k)
        _biri(r, pose, bpos, 270.0, t, mouth=0.0, expression="angry", amp=0.10)
        _vasile(r, dict(POSES["stand"], head_y=20.0 * u), 180.0, t, mouth=0.0)
        _searchlight_beam(r, (-12.0, 5.8, 44.0), (-2.0, 0.2, 52.0), (255, 206, 146), t, steps=4, rad0=0.36, rad1=2.4, intensity=0.22)
        _finish(surface, r, t, 10, lut3d="moon_estate", bloom=0.30, bloom_knee=0.90)
        return

    # Cut 1B: Tight dramatic catwalk profile — Biribel plants his boots, pumps the 12-gauge, Vasile turns!
    u = k(t, 2200, 2200)
    pump_u = max(0.0, min(1.0, (t - 2350) / 560.0))
    jit, jroll = _handheld(t, amp=0.012, roll_amp=0.24, seed=101)
    eye = v_add(mix((7.4, CY + 1.56, CZ - 3.65), (6.4, CY + 1.50, CZ - 3.25), u), jit)
    tgt = mix((5.6, CY + 1.44, CZ), (4.85, CY + 1.42, CZ), u)
    r = _plaza(eye, tgt, 36.0 - 2.5 * u, t, lights=_catwalk_lights(), roll=1.1 * (1.0 - u) + jroll)
    w = k(t, 2200, 750)
    bpos = mix((6.55, CY, CZ), BIRI_CAT, w)
    _biri_pump(r, dict(POSES["ready"], spine=6.0), bpos, 270.0, t, pump_u,
               mouth=0.0, expression="angry", amp=0.08)
    turn = k(t, 2500, 1250)
    _vasile(r, dict(POSES["stand"], head_y=30.0 * (1.0 - turn)), 180.0 - 90.0 * turn, t, mouth=0.0)
    _finish(surface, r, t, 102, lut3d="moon_estate")


def friends_four(surface, t):
    """Clean OTS onto Vasile (zero blocky head occlusion): "You picked the four over the three hundred." """
    d = k(t, 0, 3200)
    jit, jroll = _handheld(t, amp=0.008, roll_amp=0.18, seed=11)
    eye = v_add((7.95 - 0.30 * d, CY + 1.66, CZ - 0.95), jit)
    r = _plaza(eye, (VASILE[0] + 0.25, CY + 1.54, VASILE[2]), 37.0 - 3.0 * d, t,
               lights=_catwalk_lights(), roll=jroll)
    _friends(r, t, dict(POSES["stand"], head_p=-2), vmouth=_talk(t, 250, 2600))
    _finish(surface, r, t, 11, lut3d="moon_estate")


def friends_desk(surface, t):
    """Clean OTS onto Biribel: "You didn't pick the three hundred. You picked the desk." """
    d = k(t, 0, 3600)
    jit, jroll = _handheld(t, amp=0.008, roll_amp=0.18, seed=12)
    eye = v_add((1.85 + 0.30 * d, CY + 1.66, CZ - 0.95), jit)
    r = _plaza(eye, (BIRI_CAT[0] - 0.25, CY + 1.54, BIRI_CAT[2]), 37.0 - 3.0 * d, t,
               lights=_catwalk_lights(), roll=jroll)
    _friends(r, t, bmouth=_talk(t, 250, 2800))
    _finish(surface, r, t, 12, lut3d="moon_estate")


def friends_matter(surface, t):
    """Wide from the south, the road below: Vasile looks down at it."""
    d = k(t, 0, 4000)
    jit, jroll = _handheld(t, amp=0.012, roll_amp=0.22, seed=13)
    eye = v_add((4.9 + 0.5 * d, CY + 1.48, CZ - 6.3 - 0.5 * d), jit)
    r = _plaza(eye, (4.9, CY + 1.24, CZ), 48.0, t, lights=_catwalk_lights(), roll=jroll)
    look = k(t, 900, 1100)
    vp = dict(POSES["stand"], head_y=-38.0 * look, head_p=13.0 * look, spine=5.0 * look)
    _friends(r, t, vp, vmouth=_talk(t, 1100, 2600))
    _finish(surface, r, t, 13, lut3d="moon_estate")


def friends_taught(surface, t):
    """Medium close on Vasile with generous headroom AND visible raised hands: 'Cold barrel, steady hands.'"""
    d = k(t, 0, 4600)
    jit, jroll = _handheld(t, amp=0.008, roll_amp=0.18, seed=14)
    eye = v_add((6.75 - 0.40 * d, CY + 1.56, CZ - 2.75 + 0.25 * d), jit)
    r = _plaza(eye, (VASILE[0], CY + 1.63, VASILE[2]), 40.0 - 2.5 * d, t,
               lights=_catwalk_lights(), roll=jroll)
    hands = k(t, 1300, 900) * (1.0 - k(t, 3600, 900))
    vp = dict(POSES["stand"], lsh_p=34 * hands, lel=68 * hands, rsh_p=34 * hands, rel=68 * hands,
              head_p=-2)
    _friends(r, t, vp, vmouth=_talk(t, 250, 3600))
    _finish(surface, r, t, 14, lut3d="moon_estate")


def friends_chose(surface, t):
    """Tight clean OTS onto Vasile with proper headroom: 'I chose the many. You chose the four.'"""
    d = k(t, 0, 3200)
    jit, jroll = _handheld(t, amp=0.007, roll_amp=0.16, seed=15)
    eye = v_add((7.55 - 0.28 * d, CY + 1.66, CZ - 0.85), jit)
    r = _plaza(eye, (VASILE[0], CY + 1.54, VASILE[2]), 34.0 - 3.0 * d, t,
               lights=_catwalk_lights(), roll=jroll)
    falter = k(t, 840, 620) - k(t, 1980, 900)
    vp = dict(POSES["stand"], head_p=-3+10*falter, head_y=-17*falter,
              spine=-2+5*d, lsh_p=5*d, lel=13*d)
    _friends(r, t, vp, vmouth=_talk(t, 250, 2400), expression="sad" if t > 920 else "stern")
    _finish(surface, r, t, 15, lut3d="moon_estate")


def friends_raise(surface, t):
    """2-beat whip-cut standoff raise: sharp close-up on Biribel snapping the 12-gauge to his
    shoulder (0..780ms), hard cut into the full-frame match-cut settling onto kill_cine.STANDOFF_ENTRY."""
    from missions.m8.revenge import kill_cine as CINE
    hum = _w.hum(BIRI, flags=("shotgun",))
    low = R._held(hum, dict(POSES["stand"]), "shotgun", "ready", ("m7player", "ready"))
    aim = R._held(hum, dict(POSES["stand"]), "shotgun", "aim", ("m7player", "aim"))

    if t < 780:
        u0 = k(t, 0, 780)
        jit, jroll = _handheld(t, amp=0.014, roll_amp=0.28, seed=16)
        eye = v_add(mix((BIRI_CAT[0] - 1.85, CY + 1.56, CZ - 1.95),
                        (BIRI_CAT[0] - 1.55, CY + 1.58, CZ - 1.65), u0), jit)
        tgt = (BIRI_CAT[0] - 0.12, CY + 1.52, CZ)
        r = _plaza(eye, tgt, 39.0 - 3.0 * u0, t, lights=_catwalk_lights(), roll=-1.4 + jroll, size=S3.RES)
        _vasile(r, dict(POSES["stand"], head_p=-2), 90.0, t, mouth=0.0)
        _biri(r, blend(low, aim, k(t, 120, 620)), BIRI_CAT, _yaw(BIRI_CAT, VASILE), t,
              mouth=0.0, expression="angry", amp=0.06)
        _finish_full(surface, r, bar_frac=1.0)
        return

    u = k(t, 780, 1720)
    bar_u = k(t, 1250, 1250)
    end_eye, end_tgt, end_fov = CINE.STANDOFF_ENTRY
    eye = mix((4.90, CY + 0.96, CZ - 4.55), end_eye, u)
    tgt = mix((4.90, CY + 1.32, CZ), end_tgt, u)
    fov = 48.0 + (end_fov - 48.0) * u
    r = _plaza(eye, tgt, fov, t, lights=_catwalk_lights(), size=S3.RES)
    _vasile(r, dict(POSES["stand"], head_p=-2), 90.0, t, mouth=0.0)
    _biri(r, aim, BIRI_CAT, _yaw(BIRI_CAT, VASILE), t, mouth=0.0, expression="angry", amp=0.08)
    _finish_full(surface, r, bar_frac=1.0 - bar_u)


# --- the descent ----------------------------------------------------------------
# From the kill to the chase: he leaves Vasile on the grating when headlights
# show on the plain to the east, climbs down, Bodi has the tractor at the ladder
# foot, and the last shot lands on the chase's own opening camera.

LX, LZ = S3.LADDER_X, S3.LADDER_Z - 0.28        # on the rungs (S3.ladder_climb mark)
TRAC_AT = (11.2, 0.0, 52.2)                     # the tractor at the ladder foot, facing the road


def _convoy(r, t, x=95.0, n=4):
    """Guard pursuit convoy racing north across the eastern plain with blazing headlights,
    flashing red/blue siren strobes, and billowing road dust plumes."""
    for i in range(n):
        p = (x + i * 2.0, 0.0, CZ - 56.0 + t * 0.017 - i * 9.5)
        CS.put_wheeled(r, "jeep", p, 0.0, 0.0, t * 0.017)
        r.add_blob_shadow((p[0], 0.06, p[2]), 1.15, 2.4, 0.5)
        for dx in (-0.6, 0.6):
            r.add_sprite((p[0] + dx, p[1] + 0.9, p[2] + 2.2),
                         _fx.glow((255, 232, 186), 2.3, int(t), flicker=0.08, seed=i,
                                  core=(255, 252, 240), intensity=1.55, max_px=56),
                         layer=_fx.FX_LAYER)
        # Alternating crimson/blue Guard roof siren beacons!
        r.add_sprite((p[0] - 0.3, p[1] + 1.85, p[2] + 0.1),
                     _fx.beacon((255, 42, 36), 0.72, int(t), period_ms=420.0, phase=i * 110.0),
                     layer=_fx.FX_LAYER)
        r.add_sprite((p[0] + 0.3, p[1] + 1.85, p[2] + 0.1),
                     _fx.beacon((52, 128, 255), 0.72, int(t), period_ms=420.0, phase=210.0 + i * 110.0),
                     layer=_fx.FX_LAYER)
        _smoke_plume(r, (p[0], 0.35, p[2] - 2.4), int(t), seed=160 + i, n=4,
                     life=1.2, size=(0.65, 1.9), rise=0.85, drift=(0.5, -1.6), col=(88, 86, 84))


def _body(r, t):
    from missions.m8.revenge import kill3d as K
    K.draw_aftermath(r, t)


def _rig(tractor):
    """A drawing-only chase scene (no audio, never begun): its tractor, trailer,
    LMG mount, Bodi and Biribel at the gun.  ``tractor`` pins the rig to a
    (pos, yaw) off the chase road, for the plaza."""
    from missions.m8.revenge import chase3d as C
    sc = C.ChaseScene()
    (x, y, zz), yaw = tractor
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    trailer = ((x - C.HITCH * s, y, zz - C.HITCH * c), yaw)
    sc.tractor_pos = lambda: tractor
    sc.tractor_pitch = lambda: 0.0
    sc.trailer_pos = lambda: trailer
    return sc


def _apron_lights():
    """Subtle warm floodlight & tractor-headlight fill illuminating the gantry ladder foot and rig."""
    return [
        {"pos": (LX + 2.2, 3.4, LZ - 3.6), "color": (255, 194, 128), "intensity": 0.44, "range": 15.0},
        {"pos": (LX - 2.4, CY - 0.6, LZ - 2.4), "color": (144, 176, 236), "intensity": 0.28, "range": 13.0},
        {"pos": (TRAC_AT[0] - 1.8, 1.8, TRAC_AT[2] - 1.4), "color": (255, 206, 140), "intensity": 0.42, "range": 13.0},
    ]


def descent_body(surface, t):
    """3-cut pursuit alarm on the catwalk:
    0..1650ms: Over Vasile's fallen body, Biribel snaps his head toward headlights & sirens east;
    1650..2950ms: Hard telephoto cut to the 4-jeep Guard siren convoy tearing north in dust;
    2950..4200ms: Hard cut back to the catwalk as Biribel spins and sprints for the ladder!"""
    if 1650 <= t < 2950:
        u = k(t, 1650, 1300)
        jit, jroll = _handheld(t, amp=0.028, roll_amp=0.55, seed=301)
        lead_z = CZ - 56.0 + t * 0.017
        eye = v_add(mix((78.0, 2.4, lead_z + 18.0), (83.0, 2.0, lead_z + 12.0), u), jit)
        tgt = (96.0, 1.35, lead_z - 6.0)
        lights = [{"pos": (95.0, 2.2, lead_z + 2.0), "color": (255, 224, 168), "intensity": 1.3, "range": 24.0}]
        r = _plaza(eye, tgt, 34.0 - 4.0 * u, t, lights=lights, roll=-2.2 + jroll)
        _convoy(r, t, x=95.0, n=4)
        _finish(surface, r, t, 301, lut3d="moon_estate", bloom=0.36, bloom_knee=0.86)
        return

    d = k(t, 0, 4200)
    jit, jroll = _handheld(t, amp=0.016, roll_amp=0.30, seed=30)
    eye = v_add(mix((-0.9, CY + 1.6, CZ - 0.9), (-0.4, CY + 1.72, CZ - 1.2), d), jit)
    r = _plaza(eye, mix((5.0, CY + 0.6, CZ), (6.4, CY + 0.95, CZ), d), 50.0, t,
               lights=_catwalk_lights(), roll=jroll)
    _body(r, t)
    _convoy(r, t, x=95.0, n=4)
    turn = k(t, 2850, 450)
    w = k(t, 3000, 1200)
    b_end = (LX - 0.4, CY, CZ - 0.15)
    pos = mix(BIRI_CAT, b_end, w)
    up = k(t, 950, 550)
    look = dict(POSES["stand"], head_p=22 * (1.0 - up), head_y=-17*k(t, 1380, 590), spine=4 * (1.0 - up))
    if w > 0.02:
        dist_b = math.hypot(b_end[0] - BIRI_CAT[0], b_end[2] - BIRI_CAT[2]) * w
        pose = _walk_loco(_biri_gun(dict(POSES["ready"], spine=9.0)), dist_b, 4.2, sprint=0.9)
    else:
        pose = _biri_gun(look)
    _biri(r, pose, pos, 270.0 + 180.0 * turn, t, mouth=0.0, expression="angry" if w > 0.02 else "sad", amp=0.08)
    _finish(surface, r, t, 30, lut3d="moon_estate", bloom=0.32, bloom_knee=0.88)


def descent_ladder(surface, t):
    """Wide from the road below: down the ladder, clearly rim-lit by apron floods."""
    u_cam = k(t, 0, 5200)
    jit, jroll = _handheld(t, amp=0.012, roll_amp=0.24, seed=31)
    eye = v_add(mix((14.2, 1.25, 45.2), (13.0, 1.45, 46.6), u_cam), jit)
    hum = _w.hum(BIRI)
    if t < 900:          # back over the lip onto the top rungs
        u = 1.0 - (1.0 - S3.LADDER_CLIMB_UP) * k(t, 0, 900)
        pose, pos, yaw, _r = S3.ladder_climb(hum, u)
    elif t < 4800:       # rung by rung down to the ground
        u = S3.LADDER_CLIMB_UP * (1.0 - k(t, 900, 3900))
        pose, pos, yaw, _r = S3.ladder_climb(hum, u)
    else:                # off the bottom rung, turning for the tractor
        off = k(t, 4800, 400)
        pose0, pos0, _y, _r = S3.ladder_climb(hum, 0.0)
        pose = blend(pose0, POSES["stand"], off)
        pos = (pos0[0], 0.0, pos0[2] - 0.3 * off)
        yaw = 90.0 * off
    tgt = mix((LX, CY + 0.6, LZ), (LX, max(1.2, pos[1] + 0.6), LZ), k(t, 600, 4200))
    r = _plaza(eye, tgt, 50.0, t, lights=_apron_lights(), roll=jroll)
    _body(r, t)
    _biri(r, pose, pos, yaw, t, gun=False, mouth=0.0, amp=0.0)
    _finish(surface, r, t, 31, lut3d="moon_estate", bloom=0.28, bloom_knee=0.92)


def descent_geton(surface, t):
    """The ladder foot: Bodi on the tractor seat, engine running, headlights warming the apron."""
    from missions.m8.revenge import chase3d as C
    d = k(t, 0, 3600)
    jit, jroll = _handheld(t, amp=0.012, roll_amp=0.22, seed=32)
    eye = v_add(mix((2.6, 1.95, 49.8), (3.1, 2.02, 50.3), d), jit)
    r = _plaza(eye, mix((10.4, 1.4, 50.0), (10.8, 1.5, 50.4), d), 46.0, t,
               lights=_apron_lights(), roll=jroll)
    _body(r, t)
    sc = _rig(tractor=(TRAC_AT, CS.road_yaw(C.PULL_Z0)))  # the heading the chase starts on
    jit_m = 0.012 * math.sin(t * 0.09)         # the idle shakes the whole machine
    (tx, ty, tz), tyaw = sc.tractor_pos()
    CS.put_wheeled(r, "tractor", (tx, ty + jit_m, tz), tyaw, 0.0, 0.0)
    (lx, ly, lz), lyaw = sc.trailer_pos()
    CS.put_wheeled(r, "trailer", (lx, ly, lz), lyaw, 0.0, 0.0)
    r.add_blob_shadow((tx, 0.06, tz), 1.4, 2.1, 0.5)
    r.add_blob_shadow((lx, 0.06, lz), 1.3, 2.1, 0.5)
    sc._draw_mount(r)
    # Warm tractor headlights glowing into the pre-dawn mist
    rad = math.radians(tyaw)
    sn, cs = math.sin(rad), math.cos(rad)
    for sx in (-0.52, 0.52):
        r.add_sprite((tx + cs * sx + sn * 1.95, ty + 1.15, tz - sn * sx + cs * 1.95),
                     _fx.glow((255, 224, 164), 0.80, int(t), flicker=0.04, seed=41 + int(sx * 10),
                              core=(255, 248, 228), intensity=1.0, max_px=30),
                     layer=_fx.FX_LAYER)
    seat = C._local((tx, ty + jit_m, tz), tyaw, (0.0, 0.62, -0.75))
    turn = k(t, 0, 700)
    bp = dict(C._SEATED, head_y=-70 * turn, spine=6 + 4 * turn)
    director.performance(r, BODI, bp, seat, tyaw, int(t), seed=61, amp=0.2, rifle_on=False,
             mouth=_talk(t, 500, 700), expression="neutral")
    # Biribel sprints urgently from the ladder foot to the trailer's side, then vaults onto the bed!
    _convoy(r, t + 4500.0, x=88.0, n=3)
    _smoke_plume(r, (tx - cs * 0.45 + sn * 0.85, ty + 2.1, tz + sn * 0.45 + cs * 0.85),
                 int(t), seed=63, n=4, life=1.0, size=(0.20, 0.80), rise=1.1,
                 drift=(0.3, -0.5), col=(58, 60, 68))
    w = k(t, 0, 1950)
    p0 = (LX, 0.0, LZ - 0.3)
    side = (lx - 1.25, 0.0, lz - 0.6)
    p = mix(p0, side, w)
    climb = k(t, 2250, 780)
    if climb > 0.0:
        p = mix(side, (lx - 0.4, C.FEET, lz - 0.6), climb)
        pose = _biri_gun(blend(dict(POSES["kneel"], lsh_p=60, rsh_p=60), POSES["stand"], climb))
    else:
        spd_k = math.sin(math.pi * w) if 0.02 < w < 0.98 else 0.0
        dist_b = math.hypot(side[0] - p0[0], side[2] - p0[2]) * w
        pose = _walk_loco(_biri_gun(dict(POSES["ready"], spine=8.0)), dist_b, 4.4 * spd_k, sprint=0.95 * spd_k)
    _biri(r, pose, p, _yaw(p, (lx, 0.0, lz)) if w < 0.98 else 90.0, t, mouth=0.0,
          expression="angry")
    _finish(surface, r, t, 32, lut3d="moon_estate", bloom=0.32, bloom_knee=0.88)


def descent_pullout(surface, t):
    """The farm track: the tractor pulls away from standstill and the jeeps come
    up behind, smoothly easing from pre-dawn twilight into golden chase dawn."""
    from missions.m8.revenge import chase3d as C
    s = min(t, C.PULL_S * 1000.0) / 1000.0
    sc = C.pullout_scene(s)
    (tx, ty, tz), _ = sc.tractor_pos()
    end_eye, end_tgt, end_fov = sc.camera()
    side_eye = (CS.road_x(tz + 4.0) + 6.0, 1.4, tz + 4.0)
    side_tgt = (tx, 1.3, tz - 2.0)
    u = k(t, 2000, 2500)
    sc.render(surface, mix(side_eye, end_eye, u), mix(side_tgt, end_tgt, u),
              48.0 + (end_fov - 48.0) * u)
    # Softly bridge pre-dawn purple from descent_geton into the warm chase dawn (zero whiplash)
    dusk_u = 1.0 - k(t, 0, 2600)
    if dusk_u > 0.01:
        tint = (int(255 - 78 * dusk_u), int(255 - 86 * dusk_u), int(255 - 48 * dusk_u))
        surface.fill(tint, special_flags=pygame.BLEND_MULT)


# --- the epilogue -------------------------------------------------------------

RX, XZ = E.RX, E.CZ
SX, SZ = E.STUDIO
FX, FZ = E.FUNERAL


def _crossing_cast(r, t, train, bodi=True):
    CS.put(r, "train", CS.train, (train, 0.0, XZ), 0.0)
    CS.put_wheeled(r, "tractor_dark" if bodi else "tractor",
                   (RX, 0.0, XZ - 0.3), CS.road_yaw(XZ))
    CS.put(r, "barrier_arm", CS.barrier_arm, (RX - 3.0, 0.05, CS.BARRIER_Z + 3.0), 210.0)
    if bodi:
        director.performance(r, BODI, dict(E._SEATED, spine=22, head_p=30), (RX, 0.62, XZ - 1.05),
                 CS.road_yaw(XZ), int(t), seed=61, amp=0.0, mouth=0.0)
        # Rising dark soot smoke plume + subtle hood ember from the dead engine
        sec = t / 1000.0
        for i in range(8):
            a = (sec * 0.28 + i * (1.0 / 8.0)) % 1.0
            sx = RX + 0.15 + 1.35 * a + 0.22 * math.sin(sec * 1.4 + i)
            sy = 1.55 + 4.4 * a
            sz = XZ + 0.45 + 0.90 * a
            r.add_sprite((sx, sy, sz),
                         _f3d.emit_smoke(t, seed=140 + i, size_m=0.85 + 1.55 * a, heat=0.0,
                                         shade_col=(26, 24, 28)),
                         layer=2)
        r.add_sprite((RX + 0.15, 1.42, XZ + 0.55),
                     _fx.glow((255, 128, 48), 0.42, int(t), flicker=0.35, seed=149,
                              intensity=0.55, max_px=14),
                     layer=_fx.FX_LAYER)


def epi_radio(surface, t):
    """The last car's rear step, under way: Alex on the radio (3/4 open vestibule framing)."""
    x = E.train_x(t / 1000.0, 50.0, 7.0)
    sway = math.sin(t * 0.0021) * 0.04
    eye = (x - 4.2 + 0.55 * k(t, 0, 5000), 2.52 + sway, XZ - 3.15)
    lights = [{"pos": (x - 1.3, 2.75, XZ - 1.1), "color": (255, 198, 134), "intensity": 0.36, "range": 7.0}]
    r = _road(eye, (x - 0.3, 2.56, XZ), 40.0, t, lights=lights)
    _crossing_cast(r, t, x, bodi=False)
    radio = dict(POSES["radio"], head_p=8, spine=6)
    _biri(r, radio, (x - 0.3, 1.26, XZ), 255.0, t, gun=False, mouth=0.0, amp=0.18, expression="worried")
    _finish(surface, r, t, 20, tint=(218, 212, 232), lut3d="amber_dawn", bloom=0.22)
    _static(surface, t)


def _studio_lights():
    return [
        {"pos": (SX - 1.6, 2.7, SZ - 2.0), "color": (255, 224, 186), "intensity": 0.92, "range": 8.0},  # warm key
        {"pos": (SX + 2.4, 2.2, SZ - 2.4), "color": (122, 160, 225), "intensity": 0.30, "range": 8.0},  # cool fill
        {"pos": (SX + 0.4, 2.6, SZ + 2.5), "color": (106, 162, 255), "intensity": 0.72, "range": 6.5},  # rim
    ]


def _studio(eye, tgt, fov, t):
    """Indoor studio frame: night skybox (no outdoor dawn sun/clouds), low indoor
    ambient and no short-range distance fog washing out the back wall."""
    r = _road(eye, tgt, fov, t, look="night", lights=_studio_lights())
    r.light = Light(direction=(0.45, 0.55, -0.70), ambient=0.18, diffuse=0.40,
                    sky=0.04, tint=(0.94, 0.96, 1.0))
    r.fog_start, r.fog_end = 80.0, 400.0
    return r


def epi_president(surface, t):
    """State TV: the President seated at the desk, a slow push on the broadcast."""
    d = k(t, 0, 5000)
    eye = (SX + 0.12 * d, 1.56, SZ - 4.7 + 0.65 * d)
    r = _studio(eye, (SX, 1.48, SZ + 1.4), 41.0, t)
    CS.put(r, "studio", E.studio, (0.0, 0.0, 0.0))
    beat = k(t, 1600, 500) * (1.0 - k(t, 2800, 600))
    upper = dict(lsh_p=52 + 8 * beat, lsh_r=4, lsh_y=24, lel=58 + 10 * beat,
                 rsh_p=52, rsh_r=4, rsh_y=-24, rel=58, spine=6, head_p=-2)
    pose = _w.sit_pose(_w.hum("president"), 0.46, upper)
    director.performance(r, "president", pose, (SX, 0.0, SZ + 1.38), 180.0, int(t), seed=12, amp=0.18,
             mouth=_talk(t, 200, 3400), expression="stern", flags=("bare_sleeve",))
    _finish(surface, r, t, 21, lut3d="winter_noir", bloom=0.22, bloom_knee=0.95)
    _tv(surface, t, "STATE ADDRESS")


def epi_estate(surface, t):
    """2-cut nocturnal state funeral montage:
    0..2900ms: High sweeping crane over the lit estate as guard searchlights slice the night fog;
    2900..6000ms: Hard cut to low solemn dolly along the honour guard flanking Maru's candlelit dais."""
    s = t * 0.001
    if t < 2900:
        u = k(t, 0, 2900)
        jit, jroll = _handheld(t, amp=0.014, roll_amp=0.22, seed=22)
        eye = v_add(mix((FX + 6.5, 8.6, FZ - 28.0), (FX + 3.2, 5.4, FZ - 17.0), u), jit)
        tgt = mix((FX, 4.4, FZ + 12.0), (FX, 2.2, FZ + 2.5), u)
        r = _road(eye, tgt, 48.0 - 3.0 * u, t, look="night", lights=E.estate_lights(), roll=jroll)
        _funeral_cast(r, t)
        sw = 7.5 * math.sin(s * 0.9)
        _searchlight_beam(r, (FX - 11.0, 6.2, FZ + 10.0), (FX + sw, 0.4, FZ - 14.0),
                          (176, 206, 255), t, steps=5, rad0=0.40, rad1=2.8, intensity=0.24)
        _searchlight_beam(r, (FX + 11.0, 6.2, FZ + 10.0), (FX - sw, 0.4, FZ - 10.0),
                          (176, 206, 255), t, steps=5, rad0=0.40, rad1=2.8, intensity=0.22)
        _finish(surface, r, t, 22, lut3d="moon_estate", bloom=0.36, bloom_knee=0.86)
        return

    u = k(t, 2900, 3100)
    jit, jroll = _handheld(t, amp=0.010, roll_amp=0.18, seed=221)
    eye = v_add(mix((FX - 5.2, 1.95, FZ - 6.8), (FX - 2.6, 1.75, FZ - 5.2), u), jit)
    tgt = mix((FX + 0.4, 1.45, FZ + 0.5), (FX, 1.38, FZ), u)
    r = _road(eye, tgt, 40.0 - 2.5 * u, t, look="night", lights=E.estate_lights(), roll=jroll)
    _funeral_cast(r, t)
    _searchlight_beam(r, (FX + 9.0, 6.4, FZ + 9.0), (FX - 4.0, 0.4, FZ - 6.0),
                      (176, 206, 255), t, steps=4, rad0=0.36, rad1=2.2, intensity=0.20)
    _finish(surface, r, t, 221, lut3d="moon_estate", bloom=0.34, bloom_knee=0.88)


MARU_Y = 1.24   # root height: back rests on the satin lining (top ~1.475)


def _funeral_cast(r, t):
    CS.put(r, "funeral", E.funeral, (0.0, 0.0, 0.0))
    pos = (FX - 0.02, 1.24, FZ)
    _w.actor(r, "maru", E.maru_pose(pos, 90.0), pos, 90.0, int(t), seed=5,
             amp=0.0, mouth=0.0, expression="closed", flags=("suit",))
    honour_pose = _hold_cached(_w.hum(("guard", "officer"), flags=("os12",)),
                               dict(POSES["stand"], head_p=4),
                               "os12", "ready", key="guard_honour_ready")
    for i, (dx, dz, yaw) in enumerate(E.HONOUR):
        director.performance(r, ("guard", "officer"), honour_pose, (FX + dx, 0.30, FZ + dz), yaw,
                 int(t), seed=40 + i, amp=0.05, mouth=0.0, rifle_on=True, flags=("os12",))
    E.lamp_glows(r, t)


def epi_casket(surface, t):
    """Maru in the open casket: solemn candlelit high 3/4 looking down at his face."""
    d = k(t, 0, 5200)
    eye = mix((FX + 0.16, 2.96, FZ - 2.08), (FX - 0.18, 2.68, FZ - 1.78), d)
    r = _road(eye, (FX - 0.28, 1.32, FZ), 44.0, t, look="night", lights=E.casket_lights())
    _funeral_cast(r, t)
    _finish(surface, r, t, 23, lut3d="moon_estate", bloom=0.32, bloom_knee=0.88)


def epi_commander(surface, t):
    """State TV again: the new Commander of the Presidential Guard (full headroom on both men)."""
    from engine3d.rig import solve_look

    d = k(t, 0, 5000)
    eye = (SX - 0.08 + 0.10 * d, 1.68 - 0.04 * d, SZ - 5.05 + 0.65 * d)
    tgt = (SX - 0.02, 1.58, SZ + 1.48)
    # Press-corps camera flash strobes firing around the handshake!
    flash_k = 0.0
    for ft in (1480.0, 1860.0, 2320.0, 2860.0):
        age = t - ft
        if 0.0 <= age < 140.0:
            flash_k = max(flash_k, (1.0 - age / 140.0) ** 2.0)
    lights = list(_studio_lights())
    if flash_k > 0.05:
        lights.append({"pos": (SX - 0.4, 2.1, SZ - 2.6), "color": (235, 245, 255),
                       "intensity": 1.35 * flash_k, "range": 10.0})
    r = _road(eye, tgt, 42.0 - 2.5 * d, t, look="night", lights=lights)
    r.light = Light(direction=(0.45, 0.55, -0.70), ambient=0.18, diffuse=0.40,
                    sky=0.04, tint=(0.94, 0.96, 1.0))
    r.fog_start, r.fog_end = 80.0, 400.0
    CS.put(r, "studio_stand", lambda: E.studio(False), (0.0, 0.0, 0.0))

    p_pos, p_yaw = (SX - 0.50, 0.08, SZ + 1.52), 120.0
    u_pos, u_yaw = (SX + 0.50, 0.08, SZ + 1.44), 236.0

    engage = k(t, 200, 700) * (1.0 - k(t, 3150, 900))
    reach_u = k(t, 350, 850)
    rel_u = k(t, 3000, 850)
    hand_on = reach_u * (1.0 - rel_u)

    u_pump = max(0.0, min(1.0, (t - 1360.0) / 1500.0))
    pump_env = math.sin(math.pi * u_pump) ** 0.7 if 0.0 < u_pump < 1.0 else 0.0
    settle = -0.012 * k(t, 1200, 160) * (1.0 - k(t, 2800, 200))
    pump_y = settle + 0.036 * pump_env * math.sin(4.0 * math.pi * u_pump)
    nod = math.sin(math.pi * max(0.0, min(1.0, (t - 1450.0) / 900.0))) * 4.0

    p_hum = _w.hum("president", flags=("bare_sleeve",))
    u_hum = _w.hum("ucilev")

    p_base = dict(POSES["stand"], spine=3.0 + 5.0 * engage, twist=-20.0 * engage,
                  lsh_p=10.0, lsh_r=6.0, lel=18.0)
    u_base = dict(POSES["stand"], spine=3.0 + 7.0 * engage, twist=18.0 * engage,
                  lsh_p=6.0, lsh_r=5.0, lel=12.0)

    # Solve breathing before arm IK and pass amp=0.0 so clasped hands stay locked.
    p_live = _w.life_pose(p_base, int(t), 0.10, 12)
    u_live = _w.life_pose(u_base, int(t), 0.08, 34)

    _, pj0, _ = p_hum.pose_world(p_live, p_pos, p_yaw, rifle_on=False)
    _, uj0, _ = u_hum.pose_world(u_live, u_pos, u_yaw, rifle_on=False)
    cam_look = (eye[0], 1.62, eye[2])
    p_gaze = mix(cam_look, uj0["head"], engage)
    u_gaze = mix(cam_look, pj0["head"], engage)
    phy, php = solve_look(pj0["head"], p_gaze, p_yaw + p_live["twist"])
    uhy, uhp = solve_look(uj0["head"], u_gaze, u_yaw + u_live["twist"])
    p_live["head_y"], p_live["head_p"] = phy, php - p_live["spine"] + nod
    u_live["head_y"], u_live["head_p"] = uhy, uhp - u_live["spine"] + nod * 1.2

    if hand_on > 0.0:
        _, pj, _ = p_hum.pose_world(p_live, p_pos, p_yaw, rifle_on=False)
        _, uj, _ = u_hum.pose_world(u_live, u_pos, u_yaw, rifle_on=False)
        clasp = (SX - 0.01, 1.42 + pump_y, SZ + 1.42)
        p_clasp_pt = (clasp[0] - 0.018, clasp[1] - 0.004, clasp[2] - 0.024)
        u_clasp_pt = (clasp[0] + 0.018, clasp[1] + 0.004, clasp[2] + 0.024)
        arc = math.sin(math.pi * hand_on)
        p_tgt = tuple(mix(pj["rhand"], p_clasp_pt, hand_on)[i] + (0.06, 0.02, -0.09)[i] * arc
                      for i in range(3))
        u_tgt = tuple(mix(uj["rhand"], u_clasp_pt, hand_on)[i] + (-0.06, 0.02, 0.05)[i] * arc
                      for i in range(3))
        shake_poles = ((0.70, -0.95, -0.45),) + POLES
        p_ik = solve_arm_safe(p_hum, p_live, p_pos, p_yaw, "r", p_tgt, poles=shake_poles)
        u_ik = solve_arm_safe(u_hum, u_live, u_pos, u_yaw, "r", u_tgt, poles=shake_poles)
        w_ik = min(1.0, hand_on / 0.15)
        p_pose = blend(p_live, p_ik, w_ik) if w_ik < 1.0 else p_ik
        u_pose = blend(u_live, u_ik, w_ik) if w_ik < 1.0 else u_ik
    else:
        p_pose, u_pose = p_live, u_live

    director.performance(r, "president", p_pose, p_pos, p_yaw, int(t), seed=12, amp=0.0,
             mouth=0.0, expression="stern", flags=("bare_sleeve",))
    director.performance(r, "ucilev", u_pose, u_pos, u_yaw, int(t), seed=34, amp=0.0,
             mouth=0.0, expression="stern")
    _finish(surface, r, t, 24, lut3d="winter_noir", bloom=0.22, bloom_knee=0.95)
    _tv(surface, t, "NEW COMMANDER: UCILEV")


def epi_crossing(surface, t):
    """2-cut Kim Kim border crossing escape:
    0..3200ms: Wide shot over Bodi's smoking dead tractor as Guard siren jeeps race down the approach road;
    3200..6000ms: Hard cut to low trackside rail angle watching the border train thunder away into golden dawn."""
    tx = E.train_x(t / 1000.0, 6.0, 3.0)
    # Distant Guard pursuit jeeps racing north along the road toward the crossing with flashing sirens!
    def _pursuit(r):
        for i in range(2):
            jz = XZ - 58.0 + t * 0.008 - i * 11.0
            jx = CS.road_x(jz)
            CS.put_wheeled(r, "jeep", (jx, 0.0, jz), CS.road_yaw(jz), 0.0, t * 0.008)
            r.add_sprite((jx - 0.3, 1.85, jz),
                         _fx.beacon((255, 42, 36), 0.72, int(t), period_ms=420.0, phase=i * 140.0),
                         layer=_fx.FX_LAYER)
            r.add_sprite((jx + 0.3, 1.85, jz),
                         _fx.beacon((52, 128, 255), 0.72, int(t), period_ms=420.0, phase=210.0 + i * 140.0),
                         layer=_fx.FX_LAYER)
            r.add_sprite((jx, 0.95, jz + 2.1),
                         _fx.glow((255, 232, 186), 1.8, int(t), intensity=1.25, max_px=42),
                         layer=_fx.FX_LAYER)

    if t < 3200:
        u = k(t, 0, 3200)
        jit, jroll = _handheld(t, amp=0.014, roll_amp=0.22, seed=25)
        eye = v_add(mix((RX - 14.5, 3.2, XZ - 9.6), (RX - 10.8, 2.2, XZ - 7.0), u), jit)
        r = _road(eye, mix((RX + 4.0, 1.5, XZ), (RX + 14.0, 1.7, XZ + 0.8), u), 46.0, t, roll=jroll)
        _crossing_cast(r, t, tx)
        _pursuit(r)
        _finish(surface, r, t, 25, lut3d="amber_dawn", bloom=0.28)
        return

    u = k(t, 3200, 2800)
    jit, jroll = _handheld(t, amp=0.018, roll_amp=0.28, seed=251)
    eye = v_add(mix((RX + 5.2, 1.12, XZ - 5.4), (RX + 9.2, 1.48, XZ - 6.2), u), jit)
    r = _road(eye, mix((tx - 4.0, 1.65, XZ), (tx + 6.0, 1.85, XZ), u), 42.0, t, roll=-1.4 * (1.0 - u) + jroll)
    _crossing_cast(r, t, tx)
    _pursuit(r)
    _finish(surface, r, t, 251, lut3d="amber_dawn", bloom=0.28)


def _photo_card(r, hand, yaw):
    """Biribel's photograph in Ucilev's hand: crisp ivory-bordered monochrome portrait card."""
    M = rot_y(yaw)
    paper = (232, 224, 206)
    bg = (126, 130, 134)
    coat = (38, 42, 48)
    face = (182, 152, 128)
    hair = (30, 26, 24)
    red_band = (176, 40, 38)
    parts = (
        box(0.15, 0.19, 0.012, paper, center=(0.0, 0.095, 0.0)),
        # Printed monochrome portrait on both faces so it reads clearly from front or side
        box(0.125, 0.155, 0.002, bg, center=(0.0, 0.10, 0.007)),
        box(0.125, 0.155, 0.002, bg, center=(0.0, 0.10, -0.007)),
        box(0.088, 0.068, 0.003, coat, center=(0.0, 0.060, 0.0085)),
        box(0.088, 0.068, 0.003, coat, center=(0.0, 0.060, -0.0085)),
        box(0.044, 0.052, 0.003, face, center=(0.0, 0.124, 0.0085)),
        box(0.044, 0.052, 0.003, face, center=(0.0, 0.124, -0.0085)),
        box(0.046, 0.018, 0.003, hair, center=(0.0, 0.152, 0.0085)),
        box(0.046, 0.018, 0.003, hair, center=(0.0, 0.152, -0.0085)),
        box(0.018, 0.012, 0.0035, red_band, center=(0.032, 0.066, 0.009)),
        box(0.018, 0.012, 0.0035, red_band, center=(-0.032, 0.066, -0.009)),
    )
    for m in parts:
        verts = [tuple(a + b for a, b in zip(m_apply(M, v), hand)) for v in m.verts]
        r.add_dynamic(verts, [(f[0], f[1], f[2], f[3], None, f[4]) for f in m.faces])


def epi_ucilev(surface, t):
    """Ucilev at the border post framed cleanly in the left third holding Biribel's bright
    ivory photo card in the foreground while the train rolls past across the right."""
    tx = E.train_x(t / 1000.0, 14.0, 4.2)
    up = k(t, 500, 1100)
    u = k(t, 0, 6200)
    ux, uz = RX - 5.6, XZ - 11.0
    yaw = _yaw((ux, 0, uz), (tx, 0, XZ))
    fx, fz = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
    rx, rz = fz, -fx
    jit, jroll = _handheld(t, amp=0.008, roll_amp=0.15, seed=26)
    # Camera behind & slightly right of Ucilev: keeps Ucilev on left third, photo card center-left, train right
    back = 2.05 - 0.30 * u
    eye = v_add((ux - fx * back + rx * 0.92, 1.62, uz - fz * back + rz * 0.92), jit)
    tgt = mix((ux + fx * 1.4 + rx * 0.40, 1.48, uz + fz * 1.4 + rz * 0.40),
              (ux + fx * 2.8 + rx * 0.55, 1.50, uz + fz * 2.8 + rz * 0.55), u)
    lights = [{"pos": (ux + rx * 1.1 + fx * 0.9, 1.85, uz + rz * 1.1 + fz * 0.9),
               "color": (255, 224, 184), "intensity": 0.32, "range": 5.5}]
    r = _road(eye, tgt, 46.0 - 4.0 * u, t, lights=lights, roll=jroll)
    _crossing_cast(r, t, tx)
    look_up = k(t, 2400, 1400)
    photo = dict(POSES["stand"], rsh_p=42 + 24 * up, rsh_r=16, rel=52 + 20 * up,
                 head_p=12 - 14 * look_up, head_y=-8 * (1.0 - look_up))
    joints = director.performance(r, "ucilev", photo, (ux, 0.0, uz), yaw, int(t), seed=34,
                      amp=0.10, mouth=0.0, expression="stern")
    _photo_card(r, joints["rhand"], yaw + 18.0)
    _finish(surface, r, t, 26, lut3d="amber_dawn", bloom=0.20)


def epi_names(surface, t):
    """Close 3/4 on the rear step with generous headroom: 'Gabi, Seby, Darius. It's done.'"""
    x = E.train_x(t / 1000.0, 120.0, 6.0)
    sway = math.sin(t * 0.0021) * 0.035
    u = k(t, 0, 3800)
    eye = (x - 2.95 - 0.25 * u, 2.86 + sway, XZ - 2.15)
    lights = [{"pos": (x - 1.1, 2.85, XZ - 1.0), "color": (255, 210, 152), "intensity": 0.34, "range": 6.0}]
    r = _road(eye, (x - 0.3, 2.78, XZ), 36.0, t, lights=lights)
    _crossing_cast(r, t, x, bodi=False)
    _biri(r, dict(POSES["stand"], head_p=5+7*u, head_y=-12+9*u, spine=3+3*u), (x - 0.3, 1.26, XZ), 258.0, t,
          gun=False, mouth=_talk(t, 250, 2800), amp=0.18, expression="sad")
    _finish(surface, r, t, 27, lut3d="amber_dawn", bloom=0.22)


def epi_boxcar(surface, t):
    """Match the train step to the last look Volkov gave Biribel in the boxcar."""
    from cutscenes import m6films  # lazy: reuse M6's seated blocking and notebook
    time = int(t+1140)
    r, buf = _w.rend()
    r.fog, r.fog_start, r.fog_end = (16, 13, 10), 10.0, 26.0
    m6films._rig_boxcar(r, key=0.66, bounce=0.2)
    eye, target, fov, _ = m6films._boxcar_cam("m6_boxcar_volkov")
    r.set_camera(eye, target, fov-4*k(t, 0, 2400), 0)
    _w.night(r, buf, time, top=(5, 8, 15), bot=(20, 27, 42), stars=30,
             sodium=(52, 36, 24), seed=6203)
    r.begin()
    _look.scene(r, "film")
    _w.boxcar_interior(r, time, glow=0.7)
    actors, notebook = m6films.boxcar_stage("m6_boxcar_volkov", time)
    joints = [_w.actor(r, a["key"], a["pose"], a["pos"], a["yaw"], time,
                       seed=a["seed"], amp=a["amp"], expression=a["expr"], mouth=0.0)
              for a in actors]
    m6films._draw_notebook(r, notebook, joints, actors)
    r.flush(buf)
    _w.present(surface, buf)


def epi_volkov(surface, t):
    """Starts close enough to read Biribel on the step, then lets the train pull away into dawn."""
    u = k(t, 0, 4200)
    x = E.train_x(t / 1000.0, 14.0, 6.0)
    eye = mix((x - 5.2, 2.55, XZ - 2.9), (RX + 9.5, 3.1, XZ - 5.4), u)
    tgt = mix((x - 0.3, 2.48, XZ), (x + 5.0, 2.05, XZ), u)
    lights = [{"pos": (x - 1.2, 2.8, XZ - 1.0), "color": (255, 206, 148), "intensity": 0.32, "range": 6.5}]
    r = _road(eye, tgt, 38.0 + 4.0 * u, t, lights=lights)
    _crossing_cast(r, t, x, bodi=False)
    _biri(r, dict(POSES["stand"], head_y=-22+25*k(t, 1300, 1600), spine=3+3*u), (x - 0.3, 1.26, XZ), 262.0, t, gun=False,
          mouth=_talk(t, 250, 2400), amp=0.18, expression="neutral")
    _finish(surface, r, t, 28, lut3d="amber_dawn", bloom=0.22)


_LOCO_MESH = []


def _draw_end_title(surface, a, subtitle=None, cy_frac=0.19):
    """Prestige-cinema end title overlay: luminous warm-ivory wordmark floating directly
    over natural twilight-indigo sky (no grey bar), crisp localized drop shadow,
    expanding gold hairline rule, and tightly tracked route subtitle."""
    a = max(0.0, min(1.0, a))
    if a <= 0.01:
        return
    band_cy = _w.SAFE_TOP + int(_w.FILM_H * cy_frac)

    title = "CALL OF ACARISTAN"
    tw, th = font_title.size(title)
    tx_x = (WIDTH - tw) // 2
    tx_y = band_cy - th // 2 - (8 if subtitle else 0)
    # Crisp localized multi-offset dark shadow (reads cleanly over sky/clouds with zero muddy bar)
    for ox, oy, sa in ((0, 3, 215), (2, 2, 175), (-1, 2, 140), (0, -1, 75)):
        sh = font_title.render(title, True, (6, 8, 16))
        sh.set_alpha(int(sa * a))
        surface.blit(sh, (tx_x + ox, tx_y + oy))
    img = font_title.render(title, True, (248, 242, 226))
    img.set_alpha(int(255 * a))
    surface.blit(img, (tx_x, tx_y))

    rule_u = max(0.0, min(1.0, (a - 0.12) / 0.88))
    if rule_u > 0.02:
        half_w = int(tw * 0.34 * rule_u)
        ry = tx_y + th + 6
        cx = WIDTH // 2
        rsh = pygame.Surface((half_w * 2 + 2, 2), pygame.SRCALPHA)
        rsh.fill((6, 8, 16, int(145 * rule_u)))
        surface.blit(rsh, (cx - half_w, ry + 2))
        rule = pygame.Surface((half_w * 2 + 2, 2), pygame.SRCALPHA)
        rule.fill((224, 186, 112, int(230 * rule_u)))
        surface.blit(rule, (cx - half_w, ry))
        if subtitle:
            sub_k = max(0.0, min(1.0, (a - 0.30) / 0.70))
            if sub_k > 0.02:
                spaced = "  ".join(subtitle.upper())
                ss = font_terminal_small.render(spaced, True, (6, 8, 16))
                ss.set_alpha(int(235 * sub_k))
                sl = font_terminal_small.render(spaced, True, (242, 226, 188))
                sl.set_alpha(int(255 * sub_k))
                sx = (WIDTH - sl.get_width()) // 2
                sy = ry + 9
                surface.blit(ss, (sx + 1, sy + 1))
                surface.blit(ss, (sx, sy + 2))
                surface.blit(sl, (sx, sy))


def _east_locomotive():
    """Dark riveted diesel/steam locomotive leading ``CS.train()`` east (+X) from x=84.0."""
    if _LOCO_MESH:
        return _LOCO_MESH[0]
    m = Mesh()
    iron = (32, 36, 40)
    hull = (44, 52, 50)
    stripe = (158, 42, 38)
    gold = (206, 174, 102)
    dark = (20, 22, 26)
    win = (255, 214, 140)
    # Heavy underframe, cowcatcher plow & dual 3-axle bogies
    m.add(box(14.8, 0.65, 2.7, dark, center=(7.5, 0.92, 0.0)))
    m.add(box(1.4, 0.85, 2.6, iron, center=(15.1, 0.68, 0.0)))
    for bx in (3.0, 11.8):
        m.add(box(3.4, 0.55, 2.3, iron, center=(bx, 0.52, 0.0)))
        for wx in (-1.1, 0.0, 1.1):
            for sz in (-0.82, 0.82):
                m.add(box(0.84, 0.84, 0.14, (16, 18, 22), center=(bx + wx, 0.44, sz)))
    # Long boiler / engine hood + crimson/gold nose stripe
    m.add(box(10.8, 2.45, 2.75, hull, center=(9.2, 2.48, 0.0)))
    m.add(box(10.86, 0.24, 2.82, stripe, center=(9.2, 2.02, 0.0)))
    m.add(box(10.88, 0.08, 2.84, gold, center=(9.2, 2.18, 0.0)))
    # Elevated rear-mid cab with warm lit interior windows + overhang roof
    m.add(box(3.8, 3.15, 3.05, hull, center=(2.4, 2.82, 0.0)))
    m.add(box(4.2, 0.26, 3.25, iron, center=(2.4, 4.48, 0.0)))
    for sz in (-1.54, 1.54):
        m.add(box(2.2, 0.88, 0.04, win, center=(2.4, 3.45, sz), emissive=True))
    m.add(box(0.05, 0.88, 1.9, win, center=(4.32, 3.45, 0.0), emissive=True))
    # Smokestack chimney & nose grille
    m.add(box(0.82, 0.92, 0.82, dark, center=(12.2, 4.10, 0.0)))
    m.add(box(1.06, 0.18, 1.06, iron, center=(12.2, 4.58, 0.0)))
    m.add(box(0.18, 1.35, 1.65, dark, center=(14.62, 2.25, 0.0)))
    # Twin bright headlamps illuminating the rails east
    for sz in (-0.72, 0.72):
        m.add(box(0.18, 0.34, 0.34, (255, 240, 198), center=(14.66, 2.38, sz), emissive=True))
    m.add(box(0.18, 0.38, 0.38, (255, 244, 210), center=(14.62, 3.48, 0.0), emissive=True))
    _LOCO_MESH.append(m)
    return m


def epi_title(surface, t):
    """Revenge finale: sculpted Carpathian river gorge & 5-arch stone viaduct at dawn
    as the locomotive-led border train crosses the river and vanishes into the eastern
    mountain tunnel beneath a natural twilight-indigo sky carrying CALL OF ACARISTAN."""
    from cutscenes import m8viaduct3d as V  # lazy: dedicated finale viaduct set

    s = t / 1000.0
    u = k(t, 0, 8000)
    # Train crosses the 5-arch viaduct and slips cleanly into the mountain tunnel (x=98)
    tx = -50.0 + 18.2 * s
    nose_x = tx + 99.0
    stack_x = tx + 96.2
    in_tunnel_nose = max(0.0, min(1.0, (V.TUNNEL_X - 0.5 - nose_x) / 6.0))

    # Sunlit south-west gorge crane lifting smoothly so open twilight-indigo dawn sky crowns the valley
    eye = mix((-22.0, 4.4, -38.0), (-44.0, 9.6, -56.0), u)
    tgt = mix((28.0, 5.8, 4.0), (42.0, 10.6, 8.0), u)
    lights = [
        {"pos": (V.TUNNEL_X - 6.5, 5.6, -2.9), "color": (82, 242, 154), "intensity": 0.9, "range": 14.0},
        {"pos": (4.0, 3.6, -3.5), "color": (255, 206, 134), "intensity": 0.75, "range": 18.0},
        {"pos": (56.0, 3.6, -3.5), "color": (255, 206, 134), "intensity": 0.75, "range": 18.0},
    ]
    if in_tunnel_nose > 0.02:
        lights.append({"pos": (nose_x + 4.0, 2.4, 0.0), "color": (255, 228, 170),
                       "intensity": 2.2 * in_tunnel_nose, "range": 34.0})
    if tx < V.TUNNEL_X + 2.0:
        lights.append({"pos": (tx + 6.0, 2.8, -3.2), "color": (255, 204, 138),
                       "intensity": 0.85, "range": 16.0})

    r = V.frame(eye, tgt, 52.0 + 4.0 * u, t=int(t), size=FILM, lights=lights)
    del _w.LAST[:]
    CS.put(r, "train", CS.train, (tx, 0.0, 0.0), 0.0)
    CS.put(r, "m8_epi_loco", _east_locomotive, (tx + 84.0, 0.0, 0.0), 0.0)
    if tx < V.TUNNEL_X + 1.5:
        _biri(r, dict(POSES["stand"], head_y=-14.0, spine=4.0), (tx - 0.3, 1.26, 0.0),
              246.0, t, gun=False, mouth=0.0, amp=0.14, expression="neutral")

    # Warm vintage viaduct pier lanterns glowing above the river arches
    for idx, px in enumerate((-48.0, -22.0, 4.0, 30.0, 56.0, 82.0)):
        r.add_sprite((px, 3.16, -2.84),
                     _fx.glow((255, 208, 132), 1.35, int(t), flicker=0.06, seed=710 + idx,
                              core=(255, 242, 202), intensity=1.15, max_px=20),
                     layer=_fx.FX_LAYER)

    # Clear-route emerald signal glow guarding the mountain tunnel portal
    r.add_sprite((V.TUNNEL_X - 6.75, 5.72, -2.9),
                 _fx.glow((78, 246, 152), 1.9, int(t), core=(220, 255, 234),
                          intensity=1.45, max_px=26), layer=_fx.FX_LAYER)

    # Bright locomotive headlamp + forward cone (fades out cleanly as nose enters mountain tunnel)
    if in_tunnel_nose > 0.02:
        r.add_sprite((nose_x + 0.1, 2.55, 0.0),
                     _fx.glow((255, 234, 182), 2.5, int(t), core=(255, 252, 238),
                              intensity=1.65 * in_tunnel_nose, max_px=38), layer=_fx.FX_LAYER)
        for bi, dist_m in enumerate((5.5, 13.0, 22.0)):
            if nose_x + dist_m < V.TUNNEL_X - 0.8:
                r.add_sprite((nose_x + dist_m, 2.05, 0.0),
                             _fx.haze((255, 224, 168), 1.6 + dist_m * 0.16, int(t),
                                      seed=920 + bi, intensity=0.22 * in_tunnel_nose * (1.0 - bi * 0.25)),
                             layer=_fx.FX_LAYER)

    # Billowing morning-lit locomotive steam trailing back over the arches & curling from tunnel mouth
    steam_fade = max(0.0, min(1.0, (V.TUNNEL_X + 78.0 - stack_x) / 52.0))
    if steam_fade > 0.04:
        emit_x = min(stack_x, V.TUNNEL_X - 1.4)
        for si in range(14):
            p = ((s * 0.85 + si / 14.0) % 1.0)
            sx = emit_x - p * 46.0
            sy = (4.85 if stack_x < V.TUNNEL_X else 5.2) + p * 6.8 + 0.40 * math.sin(s * 2.0 + si)
            sz = 0.75 * math.sin(p * 4.0 + si * 0.6)
            r.add_sprite((sx, sy, sz),
                         _f3d.emit_smoke(t, seed=800 + si, size_m=(1.4 + p * 4.2) * (0.5 + 0.5 * steam_fade),
                                         heat=0.0, shade_col=(236, 220, 204)),
                         layer=2)

    # Twin ruby tail markers gliding behind Biribel's rear vestibule into the tunnel
    if tx < V.TUNNEL_X + 0.5:
        for sz in (-1.2, 1.2):
            r.add_sprite((tx - 0.15, 3.4, sz),
                         _fx.glow((255, 58, 44), 0.95, int(t), core=(255, 214, 200),
                                  intensity=1.2, max_px=18), layer=_fx.FX_LAYER)

    _finish(surface, r, t, 29, lut3d="amber_dawn", bloom=0.26, bloom_knee=0.88)
    _draw_end_title(surface, k(t, 600, 2000), subtitle="OLD FRIENDS", cy_frac=0.19)


# --- the gunship arrives (mid-chase cut) --------------------------------------


def _heli_sc_at(z_off):
    """Read-only snapshot rig for chase-road cutscene frames (never mutates live chase state)."""
    from missions.m8.revenge import chase3d as C
    sc = C._SCENE
    if sc is None or not sc.active():
        sc = C.ChaseScene()
        sc.z = CS.SECTIONS[3]
    z = sc.z + z_off
    pos = (CS.road_x(z) + sc.lane, CS.ditch_y(z), z)
    yaw = CS.road_yaw(z)
    lz = z - C.HITCH
    lpos = (CS.road_x(lz) + sc.lane, CS.ditch_y(lz), lz)
    lyaw = CS.road_yaw(lz)
    return sc, z, pos, yaw, lpos, lyaw


def _draw_cut_rig(r, sc, pos, yaw, lpos, lyaw, odo, tm):
    CS.put_wheeled(r, "tractor", pos, yaw, 0.0, odo)
    r.add_blob_shadow((pos[0], pos[1] + 0.06, pos[2]), 1.4, 2.1, 0.5)
    CS.put_wheeled(r, "trailer", lpos, lyaw, 0.0, odo)
    r.add_blob_shadow((lpos[0], lpos[1] + 0.06, lpos[2]), 1.3, 2.1, 0.5)
    old_t, old_l = sc.tractor_pos, sc.trailer_pos
    sc.tractor_pos = lambda: (pos, yaw)
    sc.trailer_pos = lambda: (lpos, lyaw)
    sc._rig_key = None                 # the moved rig is not the cached live one
    try:
        sc._draw_mount(r)
        g = sc._rig()
    finally:
        sc.tractor_pos, sc.trailer_pos = old_t, old_l
    return g


def heli_road(surface, t):
    """Shot 1: Static cuts into the radio on Route 12; Bodi glances back, full rig & heads framed."""
    from missions.m8.revenge import chase3d as C
    s = t / 1000.0
    sc, _z, pos, yaw, lpos, lyaw = _heli_sc_at(7.5 * s)
    u = k(t, 0, 3400)
    jit, jroll = _handheld(t, amp=0.015, roll_amp=0.35, seed=40)
    eye = v_add(C._local(lpos, lyaw, (-6.2 + 0.8 * u, 2.85 - 0.12 * u, -6.0 + 1.4 * u)), jit)
    tgt = C._local(lpos, lyaw, (0.0, 1.48, 0.75))
    r = _road(eye, tgt, 50.0, t, roll=jroll)
    g = _draw_cut_rig(r, sc, pos, yaw, lpos, lyaw, sc.odo + 7.5 * s, int(t))
    glance = k(t, 350, 750)
    director.performance(
        r, BODI,
        dict(C._SEATED, head_y=-62 * glance, head_p=-4, spine=6),
        C._local(pos, yaw, (0.0, 0.62, -0.75)), yaw, int(t),
        seed=61, amp=0.2, rifle_on=False, mouth=_talk(t, 450, 2600),
    )
    _biri(r, dict(g["pose"], head_y=28 * glance, head_p=-6 * glance),
          g["feet"], sc.yaw, t, gun=False, mouth=0.0, expression="angry", amp=0.1)
    _finish(surface, r, t, 40, lut3d="amber_dawn", bloom=0.24)


def _norm3(v):
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
    return (v[0] / n, v[1] / n, v[2] / n)


def _cross3(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _mat_to_quat(m):
    tr = m[0] + m[4] + m[8]
    if tr > 0.0:
        s = math.sqrt(tr + 1.0) * 2.0
        return ((m[7] - m[5]) / s, (m[2] - m[6]) / s, (m[3] - m[1]) / s, 0.25 * s)
    if m[0] > m[4] and m[0] > m[8]:
        s = math.sqrt(1.0 + m[0] - m[4] - m[8]) * 2.0
        return (0.25 * s, (m[1] + m[3]) / s, (m[2] + m[6]) / s, (m[7] - m[5]) / s)
    if m[4] > m[8]:
        s = math.sqrt(1.0 + m[4] - m[0] - m[8]) * 2.0
        return ((m[1] + m[3]) / s, 0.25 * s, (m[5] + m[7]) / s, (m[2] - m[6]) / s)
    s = math.sqrt(1.0 + m[8] - m[0] - m[4]) * 2.0
    return ((m[2] + m[6]) / s, (m[5] + m[7]) / s, 0.25 * s, (m[3] - m[1]) / s)


def _quat_to_mat(q):
    x, y, z, w = q
    return (
        1.0 - 2.0 * (y * y + z * z), 2.0 * (x * y - z * w), 2.0 * (x * z + y * w),
        2.0 * (x * y + z * w), 1.0 - 2.0 * (x * x + z * z), 2.0 * (y * z - x * w),
        2.0 * (x * z - y * w), 2.0 * (y * z + x * w), 1.0 - 2.0 * (x * x + y * y),
    )


def _quat_slerp(qa, qb, u):
    dot = sum(a * b for a, b in zip(qa, qb))
    if dot < 0.0:
        qb = tuple(-b for b in qb)
        dot = -dot
    if dot > 0.9995:
        q = tuple(qa[i] + (qb[i] - qa[i]) * u for i in range(4))
        n = math.sqrt(sum(c * c for c in q)) or 1.0
        return tuple(c / n for c in q)
    th0 = math.acos(max(-1.0, min(1.0, dot)))
    th = th0 * u
    s0 = math.cos(th) - dot * math.sin(th) / math.sin(th0)
    s1 = math.sin(th) / math.sin(th0)
    return tuple(s0 * qa[i] + s1 * qb[i] for i in range(4))


def _head_world(hum, pose, pos, yaw):
    """(neck_world, orthonormal head rotation matrix) from the posed rig."""
    places, _joints, root = hum.pose_world(pose, pos, yaw, rifle_on=False)
    sc = hum._scale
    for slot, _key, M, org, _g, _fb in places:
        if slot == 2:
            return v_add(org, root), tuple(c / sc for c in M)
    return pos, rot_y(yaw)


def _place_handset(r, mesh, scale, pos, R):
    placed = Mesh()
    placed.verts = [
        v_add(pos, m_apply(R, (v[0] * scale, v[1] * scale, v[2] * scale)))
        for v in mesh.verts
    ]
    placed.faces = list(mesh.faces)
    _w.add(r, placed)


def _phone_cord(r, jack_w, collar_w, desk_y=0.90):
    """Segmented sagging handset cord between base jack and handset collar."""
    m = Mesh()
    col = (24, 26, 32)
    pts = []
    n_seg = 12
    sag_y = max(desk_y + 0.010, min(jack_w[1], collar_w[1]) - 0.14)
    ctrl = (
        0.5 * (jack_w[0] + collar_w[0]) + 0.05,
        sag_y,
        0.5 * (jack_w[2] + collar_w[2]) - 0.02,
    )
    for i in range(n_seg + 1):
        u = i / float(n_seg)
        w0, w1, w2 = (1.0 - u) ** 2, 2.0 * (1.0 - u) * u, u * u
        px = w0 * jack_w[0] + w1 * ctrl[0] + w2 * collar_w[0]
        py = max(desk_y + 0.008, w0 * jack_w[1] + w1 * ctrl[1] + w2 * collar_w[1])
        pz = w0 * jack_w[2] + w1 * ctrl[2] + w2 * collar_w[2]
        pts.append((px, py, pz))
    for a, b in zip(pts[:-1], pts[1:]):
        mid = (0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]), 0.5 * (a[2] + b[2]))
        d = math.sqrt((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2)
        m.add(box(0.013, max(0.013, d * 0.65), 0.013, col, center=mid))
    _w.add(r, m)


def heli_retardovici(surface, t):
    """Shot 2: Retardovici seated at the command desk ordering the gunship in."""
    cx, cz = E.CMD_ROOM
    u = k(t, 0, 4800)
    # Slight right-front 3/4 framing keeps phone pickup on desk and ear hold clearly visible.
    eye = (cx - 0.54 + 0.16 * u, 1.52 - 0.04 * u, cz - 3.90 + 0.72 * u)
    tgt = (cx - 0.14 + 0.04 * u, 1.32 + 0.04 * u, cz + 1.25)
    r = _road(eye, tgt, 40.0 - 5.0 * u, t, look="night", lights=E.command_lights())
    r.light = Light(direction=(0.45, 0.55, -0.70), ambient=0.18, diffuse=0.40,
                    sky=0.04, tint=(0.94, 0.96, 1.0))
    r.fog_start, r.fog_end = 80.0, 400.0
    CS.put(r, "cmd_room", E.command_room, (0.0, 0.0, 0.0))

    reach_u = k(t, 0, 440)
    lift_u = k(t, 580, 760)
    reach_lean = reach_u * (1.0 - lift_u)
    beat = k(t, 1900, 450) * (1.0 - k(t, 3300, 600))
    upper = dict(
        spine=6.0 + 6.0 * reach_lean,
        twist=2.0 + 7.0 * reach_lean,
        head_y=-3.0 + 16.0 * reach_lean,
        head_p=-2.0 + 10.0 * reach_lean + 3.0 * beat,
    )
    r_pos, r_yaw = (cx, 0.0, cz + 1.38), 180.0
    hum = _w.hum("retardovici")
    pose = _w.sit_pose(hum, 0.46, upper)
    pose = _w.life_pose(pose, int(t), 0.14, 12)

    meta = E.telephone_meta()
    S = E.PHONE_SCALE
    bm, hm = meta["base"], meta["handset"]
    grip_local = (0.0, hm["handle_bounds_yz"][1] + 0.007, 0.0)
    grip_s = (grip_local[0] * S, grip_local[1] * S, grip_local[2] * S)

    # Cradle resting pose on the telephone base.
    cradle_y = (bm["cradle_saddle_y"] - hm["cradle_rest_y"]) * S
    H_cradle = v_add(E.PHONE_POS, m_apply(rot_y(E.PHONE_YAW), (0.0, cradle_y, bm["cradle_z"] * S)))
    R_cradle = rot_y(E.PHONE_YAW + 180.0)
    G_cradle = v_add(H_cradle, m_apply(R_cradle, grip_s))

    # Head-locked ear hold pose (earpiece on right ear, mouthpiece clear of right jaw).
    neck_w, R_head = _head_world(hum, pose, r_pos, r_yaw)
    ear_head = (0.142, 0.155, 0.0)
    mouth_head = (0.118, 0.048, 0.165)
    u_long = _norm3(v_sub(ear_head, mouth_head))
    outward = _norm3((0.97, 0.0, 0.24))
    d_ol = u_long[0] * outward[0] + u_long[1] * outward[1] + u_long[2] * outward[2]
    u_back = _norm3((
        outward[0] - d_ol * u_long[0],
        outward[1] - d_ol * u_long[1],
        outward[2] - d_ol * u_long[2],
    ))
    u_side = _norm3(_cross3(u_long, u_back))
    R_ear_head = (
        u_long[0], u_back[0], u_side[0],
        u_long[1], u_back[1], u_side[1],
        u_long[2], u_back[2], u_side[2],
    )
    R_ear = m_mul(R_head, R_ear_head)
    ear_world = v_add(neck_w, m_apply(R_head, ear_head))
    eg = hm["ear_grill"]
    H_ear = v_sub(ear_world, m_apply(R_ear, (eg[0] * S, eg[1] * S, eg[2] * S)))
    G_ear = v_add(H_ear, m_apply(R_ear, grip_s))

    if t < 440:
        idle = (cx - 0.30, 0.965, cz + 1.04)
        r_target = (
            idle[0] + (G_cradle[0] - idle[0]) * reach_u,
            idle[1] + (G_cradle[1] - idle[1]) * reach_u + 0.055 * math.sin(math.pi * reach_u),
            idle[2] + (G_cradle[2] - idle[2]) * reach_u,
        )
        R_phone, H_pos = R_cradle, H_cradle
    else:
        rot_u = k(t, 670, 670)
        R_phone = _quat_to_mat(_quat_slerp(_mat_to_quat(R_cradle), _mat_to_quat(R_ear), rot_u))
        arc = (
            -0.07 * math.sin(math.pi * lift_u),
            0.07 * (math.sin(math.pi * lift_u) ** 0.7),
            -0.04 * math.sin(math.pi * lift_u),
        )
        r_target = tuple((G_cradle[i] + (G_ear[i] - G_cradle[i]) * lift_u) + arc[i] for i in range(3))
        H_pos = v_sub(r_target, m_apply(R_phone, grip_s))

    # Solve both arms against the already-breathed pose and pass amp=0.0 so joints match exactly.
    pose = solve_arm_safe(hum, pose, r_pos, r_yaw, "l", (cx + 0.28, 0.955, cz + 0.88),
                          poles=((0.7, -0.5, -0.6),) + POLES)
    pole_r = (0.75 + 0.15 * lift_u, -0.45 - 0.55 * lift_u, -0.55 + 0.75 * lift_u)
    pose = solve_arm_safe(hum, pose, r_pos, r_yaw, "r", r_target, poles=(pole_r,) + POLES)

    _, solved_j, _ = hum.pose_world(pose, r_pos, r_yaw, rifle_on=False)
    if t >= 440:
        H_pos = v_add(H_pos, v_sub(solved_j["rhand"], r_target))

    director.performance(r, "retardovici", pose, r_pos, r_yaw, int(t), seed=12, amp=0.0,
             mouth=_talk(t, 1100, 3450), expression="stern", flags=("bare_sleeve",))

    _place_handset(r, E.telephone_handset_mesh(), S, H_pos, R_phone)
    cc = hm["cord_collar"]
    cj = bm["cord_jack"]
    collar_w = v_add(H_pos, m_apply(R_phone, (cc[0] * S, cc[1] * S, cc[2] * S)))
    jack_w = v_add(E.PHONE_POS, m_apply(rot_y(E.PHONE_YAW), (cj[0] * S, cj[1] * S, cj[2] * S)))
    _phone_cord(r, jack_w, collar_w, desk_y=0.90)

    o_turn = k(t, 400, 700)
    director.performance(
        r, ("guard", "officer"),
        dict(POSES["stand"], head_y=28 * o_turn, head_p=2, lsh_p=18, lel=34),
        (cx - 1.28, 0.0, cz + 2.15), 165.0, int(t), seed=41, amp=0.08, mouth=0.0,
        flags=("os12",),
    )
    _finish(surface, r, t, 41, lut3d="winter_noir", bloom=0.24, bloom_knee=0.94)


def _flyby_heli_at(u, base_z):
    """Smooth continuous gunship path diving right over the tractor and staying visible overhead."""
    hz = base_z + 96.0 - 94.0 * u
    hx = CS.road_x(hz) + 14.0 * (1.0 - u) - 6.5 * math.sin(math.pi * u)
    hy = 21.0 - 13.5 * math.sin(min(1.0, u * 1.05) * math.pi * 0.5) + 3.2 * max(0.0, u - 0.68) ** 1.3
    return hx, hy, hz


def heli_flyby(surface, t):
    """Shot 3: Rig-locked camera tracking the incoming gunship diving right over the tractor."""
    from missions.m8.revenge import chase3d as C
    s = t / 1000.0
    u = max(0.0, min(1.0, t / 3800.0))
    sc, z, pos, yaw, lpos, lyaw = _heli_sc_at(21.0 + 9.0 * s)

    p0 = _flyby_heli_at(max(0.0, u - 0.015), z)
    p1 = _flyby_heli_at(u, z)
    p2 = _flyby_heli_at(min(1.0, u + 0.015), z)
    vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
    hyaw = math.degrees(math.atan2(vx, vz)) % 360.0
    hpitch = math.degrees(math.atan2(vy, math.hypot(vx, vz)))
    hroll = -26.0 * math.sin(u * math.pi)

    flyover = max(0.0, 1.0 - abs(t - 2950.0) / 650.0)
    sh = (math.sin(t * 0.055) * 0.11 * flyover, math.cos(t * 0.048) * 0.11 * flyover)
    eye = C._local(lpos, lyaw, (-4.2 + sh[0], 1.78 + sh[1], -4.2))
    tgt = mix((p1[0] * 0.68 + pos[0] * 0.32, max(2.8, p1[1] * 0.58 + 1.4), p1[2] * 0.55 + (pos[2] + 18.0) * 0.45),
              (p1[0] * 0.72 + pos[0] * 0.28, max(3.6, p1[1] * 0.72), p1[2] * 0.65 + (pos[2] + 6.0) * 0.35),
              k(t, 2200, 1500))

    r = _road(eye, tgt, 56.0, t)
    g = _draw_cut_rig(r, sc, pos, yaw, lpos, lyaw, sc.odo + 21.0 + 9.0 * s, int(t))
    CS.put_helicopter(r, p1, hyaw, hpitch, hroll, (t * 1.45) % 360.0, (t * 2.4) % 360.0)
    r.add_blob_shadow((p1[0], CS.surface_y(p1[0], p1[2]) + 0.06, p1[2]),
                      3.8, 5.2, 0.45 / (1.0 + max(0.0, p1[1])))
    # Gunship nose searchlight beam + red anti-collision strobe + warning tracer strafe & road sparks!
    _searchlight_beam(r, (p1[0], p1[1] - 0.5, p1[2]), (pos[0] + 2.0, 0.3, pos[2] + 6.0),
                      (218, 232, 255), t, steps=5, rad0=0.45, rad1=3.2, intensity=0.28)
    r.add_sprite((p1[0], p1[1] + 0.2, p1[2]),
                 _fx.beacon((255, 58, 42), 0.45, int(t), period_ms=520.0), layer=_fx.FX_LAYER)
    for idx, st in enumerate((1200.0, 1520.0, 1840.0, 2160.0)):
        age = (t - st) * 0.001
        hit_p = (pos[0] + (3.6 - idx * 0.8), 0.12, pos[2] + 10.0 - idx * 3.5)
        if 0.0 <= age < 0.16:
            tu = age / 0.16
            src_p = (p1[0], p1[1] - 0.4, p1[2])
            r.add_line3d(mix(src_p, hit_p, max(0.0, tu - 0.35)),
                         mix(src_p, hit_p, min(1.0, tu + 0.10)), (255, 220, 118), 2, layer=2)
        _spark_burst(r, hit_p, age - 0.12, seed=500 + idx, n=12, col=(255, 206, 112), speed=4.2, dur=0.55)
    director.performance(r, BODI, dict(C._SEATED, head_p=-16),
             C._local(pos, yaw, (0.0, 0.62, -0.75)), yaw, int(t), seed=61, amp=0.2,
             rifle_on=False, mouth=0.0)
    _biri(r, dict(g["pose"], head_p=-18), g["feet"], sc.yaw, t, gun=False,
          mouth=_talk(t, 300, 1800), expression="angry", amp=0.1)
    _finish(surface, r, t, 42, lut3d="amber_dawn")


def heli_lockon(surface, t):
    """Shot 4: Gunship banks cleanly above the power lines into pursuit orbit as camera lands on LMG."""
    from core.config import draw_vignette
    from missions.m8.revenge import chase3d as C
    s = min(t, 2400.0) / 1000.0
    u = k(t, 0, 2200)
    sc = C._SCENE
    if sc is None or not sc.active():
        sc = C.ChaseScene()
        sc.z = CS.SECTIONS[3]
    saved = (sc.z, sc.odo, sc.yaw, sc.pitch, sc.ads, sc.shake)
    try:
        sc.z = saved[0] + 55.0 - 21.6 + 9.0 * s
        sc.odo = saved[1] + 55.0 - 21.6 + 9.0 * s
        sc.yaw, sc.pitch, sc.ads, sc.shake = 180.0, 6.0, 0.0, 0.0
        pos, yaw = sc.tractor_pos()
        lpos, lyaw = sc.trailer_pos()
        end_eye, end_tgt, end_fov = sc.camera()
        start_eye = C._local(lpos, lyaw, (4.4, 2.2, -3.2))
        hx = CS.road_x(sc.z) + 23.0 - 9.0 * u
        hy = 12.6 - 3.2 * u
        hz = lpos[2] - 22.0 - 10.0 * u
        hyaw = math.degrees(math.atan2(lpos[0] - hx, lpos[2] - hz)) % 360.0
        start_tgt = (hx, hy, hz)

        eye = mix(start_eye, end_eye, u)
        tgt = mix(start_tgt, end_tgt, u)
        fov = 50.0 + (end_fov - 50.0) * u

        r = CS.frame(eye, tgt, fov, int(t))
        del _w.LAST[:]
        sc._draw_vehicles(r, int(t))
        CS.put_helicopter(r, (hx, hy, hz), hyaw, -6.0, 22.0 * (1.0 - u),
                          (t * 1.45) % 360.0, (t * 2.4) % 360.0)
        r.add_blob_shadow((hx, CS.surface_y(hx, hz) + 0.06, hz),
                          3.8, 5.2, 0.45 / (1.0 + max(0.0, hy)))
        info = CS.helicopter_parts()[3]
        pilot = CS._xf(info["pilot_seat"], (hx, hy, hz), hyaw, -6.0, 22.0 * (1.0 - u))
        seat = CS._xf(info["gunner_seat"], (hx, hy, hz), hyaw, -6.0, 22.0 * (1.0 - u))
        director.performance(r, ("guard", "rifle"), dict(C._SEATED), pilot, hyaw, int(t), seed=150, amp=0.0,
                 rifle_on=False, flags=("os12",))
        director.performance(r, ("guard", "heavy"), blend(POSES["stand"], "aim", 0.9), seat,
                 (hyaw - 55.0) % 360.0, int(t), seed=151, amp=0.15, rifle_on=True,
                 flags=("os12",))
        sc._draw_people(r, int(t))
        sc._draw_smoke(r, int(t))
        CS.present(r, surface)
        draw_vignette(surface)
    finally:
        sc.z, sc.odo, sc.yaw, sc.pitch, sc.ads, sc.shake = saved


# --- overlays -------------------------------------------------------------------


def _tv(surface, t, strap):
    band = surface.subsurface((0, _w.SAFE_TOP, WIDTH, _w.FILM_H))
    h = band.get_height()
    lines = _cache_lines(h)
    band.blit(lines, (0, 0))
    bug = font_terminal_small.render("TVR 1   LIVE", True, (236, 230, 210))
    pygame.draw.rect(band, (150, 30, 30), (28, 22, bug.get_width() + 16, 24))
    band.blit(bug, (36, 26))
    a = k(t, 700, 500)
    if a > 0.0:
        y = h - 70
        w = int((WIDTH - 120) * a)
        pygame.draw.rect(band, (18, 30, 78), (60, y, w, 30))
        pygame.draw.rect(band, (196, 160, 60), (60, y, 6, 30))
        txt = font_terminal_small.render(strap, True, (236, 232, 220))
        if w > txt.get_width() + 30:
            band.blit(txt, (80, y + 6))


_LINES = {}


def _cache_lines(h):
    s = _LINES.get(h)
    if s is None:
        s = _LINES[h] = pygame.Surface((WIDTH, h), pygame.SRCALPHA)
        for y in range(0, h, 4):
            pygame.draw.line(s, (0, 0, 0, 26), (0, y), (WIDTH, y))
    return s


def _static(surface, t):
    band = surface.subsurface((0, _w.SAFE_TOP, WIDTH, _w.FILM_H))
    n = int(t / 33.0)
    for i in range(10):
        y = (n * 53 + i * 131) % band.get_height()
        a = 26 + (n * 17 + i * 29) % 46
        s = pygame.Surface((WIDTH, 1 + (i % 2)), pygame.SRCALPHA)
        s.fill((210, 210, 210, a))
        band.blit(s, (0, y))
