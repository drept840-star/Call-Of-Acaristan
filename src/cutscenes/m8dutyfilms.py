"""Mission 8 Duty 3D films: Approach, Liftoff, Crash (wooded ridge clearing +
grounded rifle handoff), and Duty Epilogue (Capital Square Palace of Justice).

Cameras are placed by ``_eye``: the letterbox buffer is ~2.2:1 and the engine
fov is horizontal, so a shot's vertical coverage is ``0.912 * d * tan(fov/2)``.
Every shot picks its vertical span in metres (face 0.75, medium close 1.3,
two-shot 1.6, wide 15) and let the distance fall out of that, instead of
guessing a distance and cropping heads.
"""
import math

import pygame

from cutscenes import m8stage as director
import traceback

from core.config import WIDTH
from core.outfits import OUTFIT_GUARD
from cutscenes import fire3d as _f3d
from cutscenes import m6fx3d as _fx
from cutscenes import m6world3d as _w
from cutscenes import m7world3d as W7
from engine.anim import locomotion_pose, mask_pose
from engine3d import look as _look
from engine3d import Mesh, POSES, blend, box
from engine3d.core import Light, m_apply, m_mul, rot_x, rot_y, rot_z, v_add
from engine3d.hold import GRIPS, POLES, hold_cached, hold_weapon, solve_arm_safe
from engine3d.ik import shoulder_world
from engine3d.rig import rifle_mesh, solve_look
from missions.m7 import raid3d as R
from missions.m8.duty import flight_fx as FX
from missions.m8.duty import mansion_set as MS
from missions.m8.revenge import chase_set as CS

from . import m8duty_crowd as DC
from . import m8duty_sets as DS

FILM = (800, int(_w.FILM_H * 800 / WIDTH))
BIRI = ("biribel", OUTFIT_GUARD)
BODI = ("ally", "bodi")
ALEX = ("ally", "alex")

_BAND_BUF = []
_TLMG = []
_SNIPER_MESH = []
_VIP_OPEN = {}
_EPI_WARMED = [False]


def prepare_epilogue():
    """Pre-bake Capital Square, chase_set world, crowd rigs and dawn LUT before
    CutscenePlayer starts its clock (avoids a multi-second black freeze while
    VO_452 plays over the opening inauguration shot)."""
    if _EPI_WARMED[0]:
        return
    try:
        from core.config import HEIGHT
        scratch = pygame.Surface((WIDTH, HEIGHT))
        inauguration(scratch, 500)
        _EPI_WARMED[0] = True
    except Exception:
        pass


def _band_surface():
    if not _BAND_BUF:
        _BAND_BUF.append(pygame.Surface((WIDTH, _w.FILM_H)))
    return _BAND_BUF[0]


def _tactical_lmg():
    if not _TLMG:
        try:
            from game.render3d_bridge import load_mesh_asset
            verts, faces = load_mesh_asset("tactical_lmg")
            m = Mesh()
            m.verts = [tuple(float(c) for c in v) for v in verts]
            m.faces = [(tuple(f[0]), tuple(f[1]), 2, True, False) for f in faces]
            _TLMG.append(m)
        except Exception:
            _TLMG.append(CS.lmg_body())
    return _TLMG[0]


def _recolor_sniper_face(col):
    if not (isinstance(col, (tuple, list)) and len(col) >= 3):
        return col
    r, g, b = col[0], col[1], col[2]
    if r > 180 and g > 120 and b < 60:
        return (24, 36, 54)
    if r > 140 and g > 115 and b > 80:
        return (int(r * 0.36), int(g * 0.28), int(b * 0.24))
    return col


def _sniper_prop():
    if not _SNIPER_MESH:
        try:
            from cutscenes.cast3d import weapon_asset
            raw, _muzzle = weapon_asset("sniper_rifle")
        except Exception:
            raw = None
        if raw is not None:
            mesh = Mesh()
            mesh.verts = list(raw.verts)
            mesh.faces = [(f[0], _recolor_sniper_face(f[1])) + tuple(f[2:]) for f in raw.faces]
        else:
            mesh = rifle_mesh(scope=True)
        _SNIPER_MESH.append(mesh)
    return _SNIPER_MESH[0]


def _k(t, start, length):
    x = max(0.0, min(1.0, (t - start) / float(length)))
    return x * x * (3.0 - 2.0 * x)


def _mix(a, b, u):
    return tuple(x + (y - x) * u for x, y in zip(a, b))


def _eye(tgt, dirv, vspan, fov):
    """Camera eye ``vspan`` metres of vertical coverage away from ``tgt``.
    ``dirv`` is the view direction (eye -> target); the eye sits at
    ``tgt - dirv * d``.  The film buffer's aspect makes the vertical span
    0.912 * d * tan(fov/2), so d falls out of the framing."""
    d = vspan * FILM[0] / (2.0 * FILM[1] * math.tan(math.radians(fov) * 0.5))
    n = math.sqrt(sum(c * c for c in dirv)) or 1.0
    return tuple(t - c / n * d for t, c in zip(tgt, dirv))


def _finish(surface, r, t, seed, lut3d="moon_estate", bloom=0.26, bloom_knee=0.96):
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
        band.blit(off, (0, 0))
    else:
        buf = r.surface
        r.flush(buf)
        try:
            _fx.grade_cine(buf)
        except Exception:
            pass
        _fx.present_crisp(buf, band)
    draw_vignette(surface)


def _finish_full(surface, r, bar_frac=0.0):
    """Full-frame gameplay-graded presentation with smoothly retracting letterbox bars
    for seamless zero-fade match-cuts into playable 3D scenes."""
    from core.config import HEIGHT, draw_vignette
    MS.present(r, surface)
    draw_vignette(surface)
    bh = int(round(_w.SAFE_TOP * max(0.0, min(1.0, bar_frac))))
    if bh > 0:
        surface.fill((0, 0, 0), (0, 0, WIDTH, bh))
        surface.fill((0, 0, 0), (0, HEIGHT - bh, WIDTH, bh))


def _guard_line(r, t):
    """Live patrolling lawn/forecourt guards plus twin portico balcony sentries."""
    s = t * 0.001
    # Portico entrance sentries (subtle alert scanning)
    for idx, (gx, gz, gyaw) in enumerate(((-3.2, -5.2, 180.0), (3.2, -5.2, 180.0))):
        scan = 16.0 * math.sin(s * 0.8 + idx * 2.1)
        director.performance(r, "guard", dict(POSES["ready"], head_y=scan), (gx, 0.0, gz), gyaw, int(t),
                 seed=200 + idx, rifle_on=True, flags=("os12",))
    # Two front-balcony sentries (directly matching Vasile's "balconies" radio callout)
    for idx, (bx, bz) in enumerate(MS.BALCONIES):
        scan = 22.0 * math.sin(s * 0.7 + idx * 1.9)
        director.performance(r, "guard", dict(POSES["ready"], head_y=scan, head_p=8.0),
                 (bx, MS.FF, bz - 0.15), 180.0, int(t), seed=210 + idx,
                 rifle_on=True, flags=("os12",))
    # Two actively patrolling lawn/forecourt guards using physical locomotion_pose
    g_hum = _w.hum("guard", flags=("os12",))
    patrols = (
        (-6.8, -27.5, -5.6, -18.5, 0.0),
        (6.4, -18.0, 5.4, -27.0, 2.4),
    )
    for idx, (x0, z0, x1, z1, ph0) in enumerate(patrols):
        cy = (s * 0.12 + ph0 * 0.1) % 2.0
        u = cy if cy <= 1.0 else 2.0 - cy
        px = x0 + (x1 - x0) * u
        pz = z0 + (z1 - z0) * u
        dx, dz = (x1 - x0, z1 - z0) if cy <= 1.0 else (x0 - x1, z0 - z1)
        gyaw = math.degrees(math.atan2(dx, dz)) % 360.0
        dist = math.hypot(x1 - x0, z1 - z0) * u
        lower = locomotion_pose(1.65, 0.0, dist * (math.tau / 1.45), sprint=0.0)
        upper = R._held(g_hum, dict(POSES["ready"], spine=6.0), "os12", "ready", ("m8d_patrol", "ready"))
        director.performance(r, "guard", mask_pose(lower, upper), (px, 0.0, pz), gyaw, int(t),
                 seed=220 + idx, amp=0.06, rifle_on=True, flags=("os12",))


def _qbez3(a, b, c, u):
    inv = 1.0 - u
    return tuple(inv * inv * a[i] + 2.0 * inv * u * b[i] + u * u * c[i] for i in range(3))


def _spark_burst(r, pos, age_s, seed=1, n=18, col=(255, 218, 128), speed=4.8, dur=0.75):
    """GPU-native ballistic 3D spark streaks + core flash (keeps HDR bloom active)."""
    if not (0.0 <= age_s < dur):
        return
    bx, by, bz = pos
    if age_s < 0.22:
        fk = (1.0 - age_s / 0.22) ** 1.6
        r.add_sprite(pos, _fx.flash(age_s * 1000.0, col=col, radius_m=1.45, dur_ms=220.0),
                     layer=_fx.FX_LAYER)
        r.add_sprite(pos, _fx.glow(col, 0.95 + age_s * 2.4, int(age_s * 1000.0),
                                   core=(255, 252, 240), intensity=1.9 * fk, max_px=72),
                     layer=_fx.FX_LAYER)
    hot = max(0.0, 1.0 - age_s / dur)
    for i in range(n):
        ang = i * 2.399963 + seed * 0.71
        elev = 0.25 + ((i * 37 + seed * 13) % 10) * 0.11
        spd = speed * (0.48 + ((i * 19 + seed * 7) % 11) * 0.08)
        vx = math.cos(ang) * spd
        vz = math.sin(ang) * spd
        vy = spd * elev
        t1 = age_s
        t0 = max(0.0, age_s - 0.045)
        y1 = max(0.04, by + vy * t1 - 4.9 * t1 * t1)
        y0 = max(0.04, by + vy * t0 - 4.9 * t0 * t0)
        if y1 <= 0.045 and y0 <= 0.045:
            continue
        p0 = (bx + vx * t0, y0, bz + vz * t0)
        p1 = (bx + vx * t1, y1, bz + vz * t1)
        scol = (
            min(255, int(col[0] * (0.55 + 0.45 * hot))),
            min(255, int(col[1] * (0.45 + 0.55 * hot))),
            min(255, int(col[2] * (0.35 + 0.65 * hot))),
        )
        r.add_line3d(p0, p1, scol, 2 if i % 3 == 0 else 1, layer=2)


def _searchlight_beam(r, origin, target, col=(184, 214, 255), t=0,
                      steps=6, rad0=0.42, rad1=3.0, intensity=0.34):
    """GPU-native volumetric searchlight cone built from layered haze sprites + head flare."""
    r.add_sprite(origin, _fx.glow(col, rad0 * 1.45, int(t), core=(246, 252, 255),
                                  intensity=1.25, max_px=38), layer=_fx.FX_LAYER)
    for i in range(1, steps + 1):
        f = i / float(steps)
        p = _mix(origin, target, f * 0.88)
        rad = rad0 + (rad1 - rad0) * f
        a = intensity * (1.0 - 0.68 * f)
        r.add_sprite(p, _fx.haze(col, rad, int(t), seed=300 + i, intensity=a), layer=_fx.FX_LAYER)


def _smoke_plume(r, pos, t, seed=1, n=5, life=1.3, size=(0.35, 1.35),
                 rise=0.8, drift=(0.4, -0.8), col=(108, 112, 120)):
    """GPU-native billowing dust/smoke plume using fire3d.emit_smoke sprites."""
    sec = t * 0.001
    bx, by, bz = pos
    for i in range(n):
        a = (sec / max(0.25, life) + i / float(n)) % 1.0
        px = bx + drift[0] * a + 0.18 * math.sin(sec * 2.1 + seed + i)
        py = by + rise * a
        pz = bz + drift[1] * a + 0.18 * math.cos(sec * 1.8 + seed + i)
        sz = size[0] + (size[1] - size[0]) * a
        r.add_sprite((px, py, pz),
                     _f3d.emit_smoke(t, seed=seed + i * 7, size_m=sz, heat=0.0, shade_col=col),
                     layer=2)


def _sec_cam_mesh(alive=True):
    """Perimeter security camera housing + junction box mounted on the stone gate pier."""
    m = Mesh()
    # Wall junction box & armored conduit
    m.add(box(0.32, 0.40, 0.16, (56, 60, 68), center=(0.0, 0.0, 0.0)))
    m.add(box(0.06, 0.58, 0.06, (44, 48, 54), center=(0.0, -0.45, -0.02)))
    # Swivel arm + CCTV camera hood
    m.add(box(0.08, 0.08, 0.28, (48, 52, 58), center=(0.0, 0.24, -0.16)))
    m.add(box(0.18, 0.16, 0.34, (74, 78, 86) if alive else (36, 38, 42), center=(0.0, 0.26, -0.34)))
    m.add(box(0.12, 0.10, 0.04, (22, 28, 36), center=(0.0, 0.25, -0.52)))
    # Status LED + perimeter floodlamp bar
    led = (255, 42, 34) if alive else (38, 22, 22)
    m.add(box(0.04, 0.04, 0.03, led, center=(0.06, 0.30, -0.52), emissive=alive))
    lamp = (255, 228, 174) if alive else (44, 46, 50)
    m.add(box(0.36, 0.12, 0.14, (44, 48, 54), center=(0.0, 0.44, -0.14)))
    m.add(box(0.28, 0.07, 0.04, lamp, center=(0.0, 0.44, -0.22), emissive=alive))
    return m


def _rack_pose(hum, base_pose, rig_key, cache_key, rack_u):
    """Sharp tactical rifle-racking animation (left hand pulls charging handle cleanly)."""
    held = R._held(hum, base_pose, rig_key, "ready", cache_key)
    if rack_u <= 0.01:
        return held
    # Bell peak on the sharp pull-back, snappy return
    pull = math.sin(math.pi * max(0.0, min(1.0, rack_u))) ** 0.75
    return dict(
        held,
        spine=held.get("spine", 6.0) + 5.0 * pull,
        twist=held.get("twist", 0.0) - 14.0 * pull,
        head_p=held.get("head_p", 0.0) + 8.0 * pull,
        lsh_p=held.get("lsh_p", 20.0) - 24.0 * pull,
        lsh_r=held.get("lsh_r", 6.0) - 18.0 * pull,
        lel=held.get("lel", 30.0) + 42.0 * pull,
        rsh_p=held.get("rsh_p", 20.0) + 8.0 * pull,
    )


def approach_aerial(surface, t):
    """Tactical black-ops recon montage synced to Vasile's radio callout:
    0..2000ms: Low aggressive searchlight drive-up across the patrolling forecourt;
    2000..3800ms: Hard cut to Dutch-tilted telephoto up-angle on balcony sniper lasers;
    3800..5800ms: Hard cut to rear helipad terrace with VIP chopper spinning up."""
    hx, hy, hz = MS.HELIPAD_AT
    s = t * 0.001

    if t < 2000:
        # Cut 1A: Low fast sweep right down the clear estate drive corridor (strictly between the x=+-8 poplars)
        u = _k(t, 0, 2000)
        jit, jroll = _handheld(t, amp=0.030, roll_amp=0.50, seed=11)
        eye = v_add(_mix((-1.6, 2.5, -31.5), (1.2, 4.1, -15.0), u), jit)
        tgt = _mix((0.2, 3.4, -3.5), (0.0, 4.6, 3.0), u)
        fov = 50.0 - 4.0 * u
        roll = -2.0 + 1.4 * u + jroll
        sw1 = 9.5 * math.sin(s * 2.1)
        sw2 = -8.5 * math.sin(s * 1.75 + 1.1)
        lights = [
            {"pos": (sw1, 1.4, -16.0), "color": (184, 214, 255), "intensity": 0.95, "range": 18.0},
            {"pos": (sw2, 1.6, -10.0), "color": (255, 208, 146), "intensity": 0.80, "range": 18.0},
            {"pos": (0.0, 7.6, -6.0), "color": (166, 196, 255), "intensity": 0.65, "range": 26.0},
        ]
        r = MS.frame(eye, tgt, fov, lights=lights, t=int(t), size=FILM, roll=roll)
        del _w.LAST[:]
        MS.draw_dynamic_props(r, t)
        _guard_line(r, t)
        _searchlight_beam(r, (-8.4, MS.FF + 2.4, -0.5), (sw1, 0.3, -19.5), (188, 218, 255), t)
        _searchlight_beam(r, (8.4, MS.FF + 2.4, -0.5), (sw2, 0.3, -14.5), (255, 224, 174), t)
        director.flyover(r, t, director.quality())
        _finish(surface, r, t, 1, lut3d="moon_estate", bloom=0.34, bloom_knee=0.88)
        return

    if t < 3800:
        # Cut 1B: Hard cut to tense low-angle telephoto sweep on balcony Guard snipers + lasers
        u = _k(t, 2000, 1800)
        jit, jroll = _handheld(t, amp=0.022, roll_amp=0.42, seed=14)
        eye = v_add(_mix((-14.2, 2.5, -13.5), (-4.2, 3.4, -12.0), u), jit)
        tgt = _mix((-8.2, MS.FF + 1.25, -0.9), (6.8, MS.FF + 1.25, -0.9), u)
        fov = 38.0 - 2.5 * u
        roll = 2.6 - 1.2 * u + jroll
        lights = [
            {"pos": (-8.4, MS.FF + 2.2, -3.4), "color": (255, 204, 144), "intensity": 0.55, "range": 12.0},
            {"pos": (8.4, MS.FF + 2.2, -3.4), "color": (176, 208, 255), "intensity": 0.55, "range": 12.0},
        ]
        r = MS.frame(eye, tgt, fov, lights=lights, t=int(t), size=FILM, roll=roll)
        del _w.LAST[:]
        MS.draw_dynamic_props(r, t)
        _guard_line(r, t)
        # Crimson sniper laser optics sweeping out from both front balconies
        for idx, (bx, bz) in enumerate(MS.BALCONIES):
            sw = 3.8 * math.sin(s * 2.6 + idx * 2.2)
            src_pt = (bx + (0.18 if idx == 0 else -0.18), MS.FF + 1.38, bz - 0.45)
            dst_pt = (bx + sw, 0.35, -22.0)
            r.add_line3d(src_pt, dst_pt, (255, 44, 38), 2, layer=2)
            r.add_sprite(src_pt, _fx.glow((255, 46, 38), 0.34, int(t), core=(255, 224, 210),
                                          intensity=1.35, max_px=24), layer=_fx.FX_LAYER)
        _finish(surface, r, t, 2, lut3d="moon_estate", bloom=0.34, bloom_knee=0.88)
        return

    # Cut 1C: Hard cut to rear helipad terrace — VIP helicopter spinning up + scrambling escorts
    u = _k(t, 3800, 2000)
    jit, jroll = _handheld(t, amp=0.022, roll_amp=0.40, seed=17)
    eye = v_add(_mix((17.5, 9.8, 56.5), (13.4, 8.8, 53.0), u), jit)
    tgt = _mix((0.0, hy + 1.5, hz), (0.0, hy + 1.65, hz), u)
    fov = 45.0 - 3.0 * u
    spin = (t - 3800) * 0.52
    lights = [
        {"pos": (hx + 4.8, hy + 3.8, hz + 3.2), "color": (255, 204, 136), "intensity": 1.15, "range": 19.0},
        {"pos": (hx - 4.5, hy + 3.2, hz - 3.5), "color": (162, 198, 255), "intensity": 0.85, "range": 18.0},
    ]
    r = MS.frame(eye, tgt, fov, lights=lights, t=int(t), size=FILM, roll=-1.6 * (1.0 - 0.4 * u) + jroll)
    del _w.LAST[:]
    MS.draw_dynamic_props(r, t)
    CS.put_helicopter(r, MS.HELIPAD_AT, MS.HELI_YAW, 0.0, 0.0, spin, (spin * 1.8) % 360.0)
    _heli_nav_lights(r, MS.HELIPAD_AT, MS.HELI_YAW, 0.0, 0.0, t, searchlight=True)
    # Rotor-wash mist swirling off the terrace deck
    _smoke_plume(r, (hx, hy + 0.4, hz), int(t), seed=41, n=5,
                 life=1.2, size=(0.55, 1.55), rise=0.65, drift=(1.8, -1.2), col=(92, 98, 114))
    # Two armed helipad escorts jogging forward clear of the rotor/nose/tail into perimeter marks
    g_hum = _w.hum("guard", flags=("os12",))
    spd_k = math.sin(math.pi * u) if 0.02 < u < 0.98 else 0.0
    for idx, (x0, z0, x1, z1) in enumerate(((-7.6, hz - 4.8, -7.2, hz + 0.8), (7.6, hz - 4.6, 7.2, hz + 0.6))):
        gpos = _mix((x0, hy, z0), (x1, hy, z1), u)
        dist = math.hypot(x1 - x0, z1 - z0) * u
        gyaw = math.degrees(math.atan2(x1 - x0, z1 - z0)) % 360.0
        upper = R._held(g_hum, dict(POSES["ready"], spine=7.0), "os12", "ready", ("m8d_pad_esc", "ready"))
        if spd_k > 0.04:
            lower = locomotion_pose(3.0 * spd_k, 0.0, dist * (math.tau / 1.45) + idx * 1.9, sprint=0.45 * spd_k)
            gpose = mask_pose(lower, upper)
        else:
            gpose = upper
        director.performance(r, "guard", gpose, gpos, gyaw, int(t),
                 seed=230 + idx, amp=0.06, rifle_on=True, flags=("os12",))
    _finish(surface, r, t, 3, lut3d="moon_estate")


def approach_hall(surface, t):
    """A quiet look at the hall before the player sees it come apart."""
    u = _k(t, 0, 4200)
    eye = _mix((-4.3, 4.4, 9.0), (-1.9, 2.7, 6.4), u)
    target = _mix((-5.1, 6.42, 17.4), (-0.3, 4.2, 23), u)
    r = MS.frame(eye, target, 39+16*u, t=int(t), size=FILM)
    del _w.LAST[:]
    MS.draw_dynamic_props(r, t)
    MS._put_resident(r, ("state_art", 0), MS.portrait, rot_y(0), (-5.1, 6.56, 17.4))
    _finish(surface, r, t, 89, lut3d="moon_estate", bloom=0.22)


def approach_raid(surface, t):
    """Silent high-octane tactical infiltration montage outside Retardovici's gates:
    0..1450ms: Perimeter security camera & floodlight shorting out in electric sparks;
    1450..3250ms: Dark unmarked tactical jeep roaring up and skidding to a halt in gravel dust;
    3250..4600ms: Tight low heroic squad vault-out beside the smoking jeep + OS-12 rifle rack."""
    gz = MS.GATE_Z

    if t < 1450:
        # Cut 2A: Tight close-up on the west gate pier security camera shorting out
        u = _k(t, 0, 1450)
        alive = t < 420
        spark_age = (t - 420) * 0.001
        cam_pos = (-2.68, 2.72, gz - 0.38)
        jolt = 0.08 * math.exp(-max(0.0, spark_age) * 12.0) if not alive else 0.0
        jit, jroll = _handheld(t, amp=0.012 + jolt, roll_amp=0.25 + jolt * 18.0, seed=21)
        eye = v_add(_mix((-1.35, 2.28, gz - 2.75), (-1.65, 2.42, gz - 2.35), u), jit)
        tgt = (cam_pos[0], cam_pos[1] + 0.14, cam_pos[2] - 0.10)
        lights = []
        if alive:
            lights.append({"pos": (-2.68, 3.15, gz - 0.72), "color": (255, 222, 162),
                           "intensity": 1.05, "range": 10.0})
        elif spark_age < 0.35:
            fk = max(0.0, 1.0 - spark_age / 0.35) ** 1.5
            lights.append({"pos": (-2.68, 2.95, gz - 0.75), "color": (164, 224, 255),
                           "intensity": 2.4 * fk, "range": 12.0})
        lights.append({"pos": (1.8, 3.2, gz - 3.5), "color": (118, 152, 228), "intensity": 0.36, "range": 12.0})
        r = MS.frame(eye, tgt, 36.0 - 2.0 * u, lights=lights, t=int(t), size=FILM, roll=-1.8 + jroll)
        del _w.LAST[:]
        MS.draw_dynamic_props(r, t)
        cam_mesh = Mesh()
        cam_mesh.add(_sec_cam_mesh(alive=alive), rot_y(16.0), cam_pos)
        _w.add(r, cam_mesh)
        if alive:
            r.add_sprite((-2.62, 3.02, gz - 0.88),
                         _fx.beacon((255, 38, 30), 0.14, int(t), period_ms=420.0), layer=_fx.FX_LAYER)
            _searchlight_beam(r, (-2.68, 3.16, gz - 0.62), (-0.8, 0.2, gz - 7.5),
                              (255, 224, 168), t, steps=4, rad0=0.22, rad1=1.4, intensity=0.34)
        else:
            _spark_burst(r, (-2.68, 2.98, gz - 0.68), spark_age, seed=77, n=22,
                         col=(176, 232, 255), speed=3.6, dur=0.85)
            _smoke_plume(r, (-2.68, 2.98, gz - 0.68), int(t), seed=78, n=4,
                         life=1.2, size=(0.14, 0.58), rise=0.85, drift=(0.25, -0.15), col=(74, 78, 90))
        _finish(surface, r, t, 21, lut3d="moon_estate", bloom=0.38, bloom_knee=0.84)
        return

    if t < 3250:
        # Cut 2B: Dark tactical jeep roaring up the approach road and skidding to a halt!
        u = max(0.0, min(1.0, (t - 1450) / 1800.0))
        # Fast deceleration curve: arrives fast, hard brake skid between u=0.55..0.92
        decel = 1.0 - (1.0 - u) ** 2.6
        jz = (gz - 27.5) + 19.3 * decel
        jx = -0.9 + 0.55 * _k(t, 2350, 700)
        jyaw = 18.0 * _k(t, 2350, 720)
        brake_u = _k(t, 2250, 260) * (1.0 - 0.35 * _k(t, 2950, 300))
        pitch = 4.6 * math.sin(math.pi * _k(t, 2250, 780))  # nose dives hard on brakes!
        roll_v = -3.4 * math.sin(math.pi * _k(t, 2350, 750))
        odo = 19.3 * decel
        jpos = (jx, 0.0, jz)

        jit, jroll = _handheld(t, amp=0.028 + 0.03 * brake_u, roll_amp=0.55, seed=24)
        eye = v_add(_mix((-5.9, 0.72, gz - 12.2), (-4.7, 0.92, gz - 5.4), u), jit)
        tgt = (jx + 0.2, 0.98, jz + 1.1)
        lights = [
            {"pos": (jx + 0.6, 1.15, jz + 3.4), "color": (255, 236, 198), "intensity": 1.35, "range": 18.0},
            {"pos": (jx - 0.8, 0.95, jz - 2.6), "color": (255, 42, 34), "intensity": 0.95 * brake_u, "range": 8.0},
        ]
        r = MS.frame(eye, tgt, 46.0 - 4.0 * u, lights=lights, t=int(t), size=FILM, roll=-3.2 + 1.4 * u + jroll)
        del _w.LAST[:]
        MS.draw_dynamic_props(r, t)
        CS.put_wheeled(r, "jeep", jpos, jyaw, pitch, odo, roll_v)
        # Blazing headlights + volumetric beams + blazing crimson brake flares
        for sx in (-0.64, 0.64):
            hl = CS._xf((sx, 0.92, 2.05), jpos, jyaw, pitch, roll_v)
            h_end = CS._xf((sx * 1.4, 0.45, 9.5), jpos, jyaw, pitch, roll_v)
            _searchlight_beam(r, hl, h_end, (255, 238, 198), t, steps=4, rad0=0.28, rad1=1.35, intensity=0.28)
            tl = CS._xf((sx, 0.88, -1.98), jpos, jyaw, pitch, roll_v)
            r.add_sprite(tl, _fx.glow((255, 36, 30), 0.34 + 0.18 * brake_u, int(t),
                                      core=(255, 196, 180), intensity=0.85 + 0.9 * brake_u, max_px=28),
                         layer=_fx.FX_LAYER)
        # Billowing gravel skid dust clouds off all four tires
        if u > 0.22:
            for wx in (-0.82, 0.82):
                dp = CS._xf((wx, 0.18, -1.45), jpos, jyaw, 0.0, 0.0)
                _smoke_plume(r, dp, int(t), seed=int(90 + wx * 10), n=5,
                             life=1.35, size=(0.35, 1.35), rise=0.72,
                             drift=(-0.5, -1.2), col=(88, 86, 84))
        _finish(surface, r, t, 22, lut3d="moon_estate", bloom=0.34, bloom_knee=0.88)
        return

    # Cut 2C: Tight low heroic 3-shot beside the smoking jeep — all 3 operators framed with clean headroom!
    u = _k(t, 3250, 1350)
    rack_u = max(0.0, min(1.0, (t - 3400) / 560.0))
    jpos, jyaw = (-0.35, 0.0, gz - 8.8), 18.0
    jit, jroll = _handheld(t, amp=0.016, roll_amp=0.32, seed=29)
    eye = v_add(_mix((0.45, 1.34, gz + 0.55), (0.12, 1.40, gz - 0.15), u), jit)
    tgt = (-0.10, 1.38, gz - 4.2)
    lights = [
        {"pos": (0.8, 1.4, gz - 5.2), "color": (255, 226, 174), "intensity": 0.42, "range": 10.0},
        {"pos": (-2.4, 2.2, gz - 1.5), "color": (126, 166, 240), "intensity": 0.34, "range": 10.0},
    ]
    r = MS.frame(eye, tgt, 45.0 - 3.0 * u, lights=lights, t=int(t), size=FILM, roll=1.4 * (1.0 - u) + jroll)
    del _w.LAST[:]
    MS.draw_dynamic_props(r, t)
    CS.put_wheeled(r, "jeep", jpos, jyaw, 0.0, 19.3, 0.0)
    for sx in (-0.64, 0.64):
        hl = CS._xf((sx, 0.92, 2.05), jpos, jyaw, 0.0, 0.0)
        r.add_sprite(hl, _fx.glow((255, 236, 194), 0.55, int(t), core=(255, 252, 236),
                                  intensity=1.25, max_px=38), layer=_fx.FX_LAYER)
    # Settling gravel haze from the skid behind the squad
    _smoke_plume(r, (-0.3, 0.35, gz - 6.6), int(t), seed=94, n=4,
                 life=1.5, size=(0.55, 1.45), rise=0.45, drift=(0.4, 0.3), col=(86, 86, 88))

    # Biribel center (racking OS-12!), Bodi left & Alex right snapping up from crouch to ready
    snap_u = _k(t, 3250, 520)
    bp = _w.hum(BIRI, flags=("os12",))
    b_pose = _rack_pose(bp, dict(POSES["ready"], spine=7.0, head_p=-4.0), "os12", ("m8_biri_os12", "ready"), rack_u)
    director.performance(r, BIRI, b_pose, (-0.10, 0.0, gz - 4.0), 4.0, int(t), seed=93, amp=0.05,
             rifle_on=True, flags=("os12",), expression="angry")

    bd_hum = _w.hum(BODI, flags=("os12",))
    bd_up = R._held(bd_hum, dict(POSES["ready"], spine=8.0), "os12", "ready", ("m8_bodi_os12", "ready"))
    director.performance(r, BODI, blend(POSES["crouch"], bd_up, snap_u), (-1.25, 0.0, gz - 4.5), 10.0, int(t),
             seed=61, amp=0.06, rifle_on=True, flags=("os12",), expression="stern")

    al_hum = _w.hum(ALEX)
    al_up = R._held(al_hum, dict(POSES["ready"], spine=8.0), "m7rifle", "ready", ("m8_alex_rifle", "ready"))
    director.performance(r, ALEX, blend(POSES["crouch"], al_up, snap_u), (1.08, 0.0, gz - 4.4), 350.0, int(t),
             seed=62, amp=0.06, rifle_on=True, expression="stern")

    _finish(surface, r, t, 23, lut3d="moon_estate", bloom=0.34, bloom_knee=0.88)


def approach_gate(surface, t):
    """Gate breach & explosive sprint-in match-cut straight into MansionScene cp=0:
    0..1750ms: Perimeter laser sensor tripwire across the iron gate sparks & blows in a breach flash;
    1750..5200ms: Biribel slashes move-in, all three sprint hard through breach smoke onto cp=0."""
    gz = MS.GATE_Z
    breach_t = 820.0
    breach_age = (t - breach_t) * 0.001
    step_u = _k(t, 1650, 2950)
    push_u = _k(t, 2100, 2900)

    jolt = 0.14 * math.exp(-max(0.0, breach_age) * 10.0) if breach_age >= 0.0 else 0.0
    jit, jroll = _handheld(t, amp=(0.020 + jolt) * (1.0 - push_u),
                           roll_amp=(0.38 + jolt * 16.0) * (1.0 - push_u), seed=19)
    u0 = _k(t, 0, 2100)
    eye_cine = v_add(_mix((-2.25, 1.38, gz - 6.8), (-1.10, 1.52, gz - 5.6), u0), jit)
    tgt_cine = _mix((0.0, 1.38, gz + 3.2), (0.3, 1.48, gz + 9.0), u0)
    # Exact MansionScene cp=0 t=0 camera pose
    eye_play = (0.85, 1.8382, -44.0981)
    tgt_play = (0.85, 1.4892, -34.1042)
    eye = _mix(eye_cine, eye_play, push_u)
    tgt = _mix(tgt_cine, tgt_play, push_u)
    fov = 48.0 + (62.0 - 48.0) * push_u

    lights = [
        {"pos": (0.0, 3.0, gz - 2.6), "color": (255, 206, 144), "intensity": 0.42, "range": 10.5},
        {"pos": (-3.6, 2.4, gz - 5.5), "color": (122, 158, 232), "intensity": 0.28, "range": 10.0},
    ]
    if 0.0 <= breach_age < 0.45:
        fk = (1.0 - breach_age / 0.45) ** 1.6
        lights.append({"pos": (-2.4, 1.35, gz - 0.15), "color": (255, 216, 136),
                       "intensity": 2.4 * fk, "range": 13.0})
    r = MS.frame(eye, tgt, fov, lights=lights, t=int(t), roll=jroll)
    del _w.LAST[:]
    MS.draw_dynamic_props(r, t)
    CS.put_helicopter(r, MS.HELIPAD_AT, MS.HELI_YAW, 0.0, 0.0, (t * 0.45) % 360.0, (t * 0.8) % 360.0)
    _guard_line(r, t)
    # Idling unmarked jeep parked just behind the gate on the approach road
    CS.put_wheeled(r, "jeep", (-0.35, 0.0, gz - 8.2), 18.0, 0.0, 19.3, 0.0)

    # Gate perimeter laser tripwire -> blown out in a shower of sparks + smoke at breach_t!
    if breach_age < 0.0:
        for yy in (0.75, 1.35):
            r.add_line3d((-2.62, yy, gz - 0.18), (2.62, yy, gz - 0.18), (255, 42, 34), 2, layer=2)
        r.add_sprite((-2.60, 1.35, gz - 0.20),
                     _fx.beacon((255, 46, 36), 0.20, int(t), period_ms=340.0), layer=_fx.FX_LAYER)
    else:
        _spark_burst(r, (-2.55, 1.32, gz - 0.18), breach_age, seed=83, n=26,
                     col=(255, 220, 132), speed=5.2, dur=0.95)
        if breach_age < 2.8:
            _smoke_plume(r, (-2.1, 1.15, gz - 0.1), int(t), seed=84, n=6,
                         life=1.6, size=(0.35, 1.35), rise=0.85, drift=(1.2, 0.4), col=(92, 94, 102))

    # Physical start -> exact MansionScene cp=0 end marks (fast tactical sprint through the breach!)
    b_p0, b_p1 = (-0.35, 0.0, gz - 3.6), (0.0, 0.0, -41.0)
    bd_p0, bd_p1 = (-1.95, 0.0, gz - 3.2), (-1.8, 0.0, -40.5)
    al_p0, al_p1 = (1.75, 0.0, gz - 3.2), (1.8, 0.0, -40.5)
    b_pos = _mix(b_p0, b_p1, step_u)
    bd_pos = _mix(bd_p0, bd_p1, step_u)
    al_pos = _mix(al_p0, al_p1, step_u)

    spd_k = math.sin(math.pi * step_u) if 0.01 < step_u < 0.99 else 0.0
    sig_u = _k(t, 1120, 260) * (1.0 - _k(t, 1520, 260))  # sharp forward-go slash after breach

    bp = _w.hum(BIRI, flags=("os12",))
    b_dist = math.hypot(b_p1[0] - b_p0[0], b_p1[2] - b_p0[2]) * step_u
    b_lower = locomotion_pose(4.6 * spd_k, 0.0, b_dist * (math.tau / 1.55), sprint=0.95 * spd_k)
    b_ready = R._held(bp, dict(POSES["ready"], spine=7.0 + 7.0 * spd_k, head_y=-10.0 * sig_u),
                      "os12", "ready", ("m8_biri_os12", "ready"))
    if sig_u > 0.01:
        b_ready = dict(b_ready, lsh_p=b_ready.get("lsh_p", 20.0) + 56.0 * sig_u,
                       lsh_r=b_ready.get("lsh_r", 6.0) + 22.0 * sig_u,
                       lel=b_ready.get("lel", 30.0) + 34.0 * sig_u)
    b_pose = mask_pose(b_lower, b_ready) if spd_k > 0.02 else b_ready
    director.performance(r, BIRI, b_pose, b_pos, 4.0 * (1.0 - step_u), int(t), seed=93, amp=0.05,
             rifle_on=True, flags=("os12",), expression="angry")

    bd_hum = _w.hum(BODI, flags=("os12",))
    bd_dist = math.hypot(bd_p1[0] - bd_p0[0], bd_p1[2] - bd_p0[2]) * step_u
    bd_lower = locomotion_pose(4.4 * spd_k, 0.0, bd_dist * (math.tau / 1.52) + 1.6, sprint=0.95 * spd_k)
    bd_upper = R._held(bd_hum, dict(POSES["ready"], spine=7.0 + 6.0 * spd_k), "os12", "ready", ("m8_bodi_os12", "ready"))
    bd_pose = mask_pose(bd_lower, bd_upper) if spd_k > 0.02 else bd_upper
    director.performance(r, BODI, bd_pose, bd_pos, 14.0 * (1.0 - step_u), int(t), seed=61, amp=0.06,
             rifle_on=True, flags=("os12",), expression="stern")

    al_hum = _w.hum(ALEX)
    al_dist = math.hypot(al_p1[0] - al_p0[0], al_p1[2] - al_p0[2]) * step_u
    al_lower = locomotion_pose(4.4 * spd_k, 0.0, al_dist * (math.tau / 1.52) + 3.2, sprint=0.95 * spd_k)
    al_upper = R._held(al_hum, dict(POSES["ready"], spine=7.0 + 6.0 * spd_k), "m7rifle", "ready", ("m8_alex_rifle", "ready"))
    al_pose = mask_pose(al_lower, al_upper) if spd_k > 0.02 else al_upper
    director.performance(r, ALEX, al_pose, al_pos, (346.0 + 14.0 * step_u) % 360.0, int(t), seed=62, amp=0.06,
             rifle_on=True, expression="stern")

    _finish_full(surface, r, bar_frac=1.0 - push_u)


# --- Maru's gunship: the open-bay cabin the player flies, not the closed VIP hull ---

def _gunship(r, t, pos, yaw, pitch, roll, spin, burned=False, pilot=False,
             tail_on=True, main_on=True, fpv=False):
    _f, _b, _mr, _tr, info = CS.maru_gunship_parts()
    hmat = FX.heli_matrix(yaw, pitch, roll)
    # CS._xf/_rot_rt uses rot_z(+roll) while FX.heli_matrix uses rot_z(-roll)
    CS.put_maru_gunship(r, pos, yaw, pitch, -roll, spin, (spin * 1.65) % 360.0,
                        tail_on=tail_on, main_on=main_on, burned=burned, fpv=fpv)
    if not burned and tail_on:
        r.add_sprite(v_add(pos, m_apply(hmat, info["roof_beacon"])),
                     _fx.beacon((255, 72, 52), 0.30, int(t), period_ms=850.0),
                     layer=_fx.FX_LAYER)
    if pilot:
        director.performance(r, "maru", dict(FX._PILOT_POSE), v_add(pos, m_apply(hmat, info["pilot_seat"])),
                 yaw, int(t), seed=71, amp=0.12, rifle_on=False, expression="stern")


# Liftoff: the in-game rise ends ~15 m over the pad; the films pick it up there.
def _reduced_motion():
    try:
        from core.user_settings import SETTINGS
        return bool(SETTINGS.reduced_motion)
    except Exception:
        return False


def _handheld(t, amp=0.04, roll_amp=0.8, seed=0):
    """Organic multi-harmonic rotor-wash / handheld camera tremor."""
    if _reduced_motion():
        return (0.0, 0.0, 0.0), 0.0
    s = t * 0.001
    dx = (math.sin(s * 11.3 + seed) * 0.55 + math.sin(s * 23.7 + seed * 1.7) * 0.45) * amp
    dy = (math.cos(s * 13.1 + seed * 0.9) * 0.55 + math.sin(s * 29.3 + seed * 2.1) * 0.45) * amp
    dz = (math.sin(s * 9.7 + seed * 1.3) * 0.6 + math.cos(s * 19.1 + seed) * 0.4) * amp * 0.6
    rl = (math.sin(s * 7.4 + seed * 1.4) * 0.65 + math.cos(s * 16.9 + seed * 0.5) * 0.35) * roll_amp
    return (dx, dy, dz), rl


def _rotor_wash(r, center, t, seed=0, n=14, radius=6.4, intensity=1.0):
    """Swirling downwash mist and radial grit streaks across the helipad deck."""
    s = t * 0.001
    cx, cy, cz = center
    for i in range(n):
        phase = (s * (1.35 + (i % 4) * 0.22) + i / float(n) + seed * 0.13) % 1.0
        ang = i * 2.39996 + s * 1.85 + phase * 1.4
        rad = 1.1 + phase * radius
        px = cx + math.cos(ang) * rad
        pz = cz + math.sin(ang) * rad
        py = cy + 0.16 + 0.85 * (phase ** 1.35) + 0.18 * math.sin(ang * 2.0 + s * 6.0)
        fade = math.sin(phase * math.pi)
        if i % 2 == 0:
            r.add_sprite((px, py, pz),
                         _fx.haze((174, 186, 208), 0.42 + 0.65 * phase, int(t),
                                  seed=seed * 31 + i, intensity=0.22 * fade * intensity),
                         layer=2)
        else:
            tx = -math.sin(ang) * 0.55 + math.cos(ang) * 0.72
            tz = math.cos(ang) * 0.55 + math.sin(ang) * 0.72
            ln = 0.55 + 0.75 * phase
            col = (int(142 * fade + 40), int(152 * fade + 42), int(172 * fade + 46))
            r.add_line3d((px, py, pz), (px + tx * ln, py + 0.12 * phase, pz + tz * ln),
                         col, 1, layer=2)


def _air_streaks(r, pos, hmat, t, seed=0, n=10):
    """High-speed night air streaks whipping past an airborne helicopter, kept
    clear of the central doorway sightline so no line cuts across the face."""
    if _reduced_motion():
        return
    s = t * 0.001
    for i in range(n):
        u = (s * (2.2 + (i % 3) * 0.45) + i * 0.173 + seed * 0.11) % 1.0
        # Place streaks above/below the cabin or behind the starboard flank
        band = i % 3
        if band == 0:
            lx, ly = 1.9 + (i % 4) * 0.65, -0.4 + ((i * 5) % 9) * 0.35
        elif band == 1:
            lx, ly = -2.2 - (i % 3) * 0.7, -0.35 - (i % 3) * 0.32
        else:
            lx, ly = -2.2 - (i % 3) * 0.7, 2.55 + (i % 3) * 0.35
        lz = 4.6 - u * 11.2
        p0 = v_add(pos, m_apply(hmat, (lx, ly, lz)))
        p1 = v_add(pos, m_apply(hmat, (lx, ly - 0.14, lz - 1.35)))
        r.add_line3d(p0, p1, (108, 124, 156), 1, layer=2)


def _heli_nav_lights(r, pos, yaw, pitch, roll, t, searchlight=True):
    """Port/starboard nav lamps (aft of the doorway), anti-collision strobes and landing light cone."""
    # Red port / green starboard navigation lights anchored on tail stabilizer tips
    r.add_sprite(CS._xf((-1.42, 2.06, -4.25), pos, yaw, pitch, roll),
                 _fx.glow((255, 64, 52), 0.32, int(t), intensity=0.90, max_px=15),
                 layer=_fx.FX_LAYER)
    r.add_sprite(CS._xf((1.42, 2.06, -4.25), pos, yaw, pitch, roll),
                 _fx.glow((64, 244, 118), 0.32, int(t), intensity=0.90, max_px=15),
                 layer=_fx.FX_LAYER)
    # Anti-collision red strobes (belly + tail fin)
    r.add_sprite(CS._xf((0.0, 0.18, -1.6), pos, yaw, pitch, roll),
                 _fx.beacon((255, 68, 48), 0.30, int(t), period_ms=880.0, phase=0.0),
                 layer=_fx.FX_LAYER)
    r.add_sprite(CS._xf((0.20, 3.32, -5.05), pos, yaw, pitch, roll),
                 _fx.beacon((255, 68, 48), 0.32, int(t), period_ms=880.0, phase=440.0),
                 layer=_fx.FX_LAYER)
    if searchlight:
        nose = CS._xf((0.0, 0.56, 4.95), pos, yaw, pitch, roll)
        r.add_sprite(nose, _fx.glow((238, 246, 255), 0.52, int(t), intensity=1.15, max_px=26),
                     layer=_fx.FX_LAYER)
        for idx, dist in enumerate((2.4, 5.0, 8.2, 11.8)):
            bp = CS._xf((0.0, 0.56 - dist * 0.62, 4.95 + dist * 0.78), pos, yaw, pitch, roll)
            r.add_sprite(bp, _fx.haze((212, 226, 255), 0.55 + dist * 0.17, int(t),
                                      seed=700 + idx, intensity=0.22 * max(0.25, 1.0 - idx * 0.22)),
                         layer=_fx.FX_LAYER)


def _gunship_lights(r, pos, hmat, t, spot=1.0):
    """Maru's gunship nav lights, warm bay lamp, and nose searchlight flare."""
    r.add_sprite(v_add(pos, m_apply(hmat, (-1.85, 0.85, 0.35))),
                 _fx.glow((255, 64, 52), 0.32, int(t), intensity=0.85, max_px=16),
                 layer=_fx.FX_LAYER)
    r.add_sprite(v_add(pos, m_apply(hmat, (1.85, 0.85, 0.35))),
                 _fx.glow((72, 242, 122), 0.32, int(t), intensity=0.85, max_px=16),
                 layer=_fx.FX_LAYER)
    r.add_sprite(v_add(pos, m_apply(hmat, (0.0, 1.92, 0.30))),
                 _fx.glow((255, 184, 112), 0.42, int(t), intensity=0.65, max_px=20),
                 layer=_fx.FX_LAYER)
    if spot > 0.05:
        nose = v_add(pos, m_apply(hmat, (0.0, 0.62, 4.65)))
        r.add_sprite(nose, _fx.glow((232, 242, 255), 0.46, int(t), intensity=1.05 * spot, max_px=24),
                     layer=_fx.FX_LAYER)
        for idx, dist in enumerate((2.2, 4.6, 7.6)):
            bp = v_add(pos, m_apply(hmat, (0.0, 0.62 - dist * 0.45, 4.65 + dist * 0.88)))
            r.add_sprite(bp, _fx.haze((206, 224, 255), 0.50 + dist * 0.16, int(t),
                                      seed=740 + idx, intensity=0.20 * spot * (1.0 - idx * 0.25)),
                         layer=_fx.FX_LAYER)


def _vip_heli(t, t0=0.0):
    """Retardovici's helicopter climbing and banking away north-east from the terrace pad."""
    hx, hy, hz = MS.HELIPAD_AT
    u = max(0.0, (t - t0) / 1000.0)
    bank_k = _k(t, 0, 4600)
    pos = (hx + 1.2 + 1.55 * u, hy + 5.2 + 2.35 * u, hz + 2.2 + 1.95 * u)
    yaw = MS.HELI_YAW - 24.0 - 4.8 * u
    pitch = -6.5 - 5.5 * bank_k
    roll = 4.5 + 9.5 * bank_k
    return pos, yaw, pitch, roll


def _heli_lights(pos):
    """Terrace floods and the cabin glow, so the helicopter reads cleanly at night."""
    return [{"pos": (pos[0], pos[1] - 2.6, pos[2]), "color": (196, 214, 255), "intensity": 1.15, "range": 14.0},
            {"pos": (pos[0], pos[1] + 0.9, pos[2]), "color": (255, 196, 140), "intensity": 0.72, "range": 5.5}]


def _draw_vip(r, t, pos, yaw, pitch, roll, aim=False):
    CS.put_helicopter(r, pos, yaw, pitch, roll, (t * 1.6) % 360.0, (t * 2.6) % 360.0)
    _b, _m, _t, info = CS.helicopter_parts()
    seat = CS._xf(info["gunner_seat"], pos, yaw, pitch, roll)
    if aim:
        pose = dict(POSES["stand"], rsh_p=80, rel=8, lsh_p=60, lsh_r=30, spine=-6)
    else:
        pose = dict(POSES["stand"], rsh_p=40, rel=30, lsh_p=70, lsh_r=30, spine=-6)
    director.performance(r, "retardovici", pose, seat, yaw - 90.0, int(t), seed=12, amp=0.0, expression="angry")
    return seat


def _clip_poly_plane(poly, axis, bound, keep_le):
    """Clip a 3D polygon against ``p[axis] <= bound`` (or ``>=`` if not ``keep_le``)."""
    if not poly:
        return []
    out = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        va = (a[axis] <= bound) if keep_le else (a[axis] >= bound)
        vb = (b[axis] <= bound) if keep_le else (b[axis] >= bound)
        if va:
            out.append(a)
            if not vb:
                denom = b[axis] - a[axis]
                u = (bound - a[axis]) / denom if abs(denom) > 1e-8 else 0.0
                out.append((a[0] + (b[0] - a[0]) * u,
                            a[1] + (b[1] - a[1]) * u,
                            a[2] + (b[2] - a[2]) * u))
        elif vb:
            denom = b[axis] - a[axis]
            u = (bound - a[axis]) / denom if abs(denom) > 1e-8 else 0.0
            out.append((a[0] + (b[0] - a[0]) * u,
                        a[1] + (b[1] - a[1]) * u,
                        a[2] + (b[2] - a[2]) * u))
    return out


def _subtract_door_rect(tri, z0, z1, y0, y1):
    """Split a port-wall triangle into disjoint pieces outside ``[z0,z1] x [y0,y1]``."""
    zs = [p[2] for p in tri]
    ys = [p[1] for p in tri]
    if max(zs) <= z0 or min(zs) >= z1 or max(ys) <= y0 or min(ys) >= y1:
        return [tri]
    out = []
    for poly in (
        _clip_poly_plane(tri, 2, z0, True),
        _clip_poly_plane(tri, 2, z1, False),
        _clip_poly_plane(_clip_poly_plane(_clip_poly_plane(tri, 2, z0, False), 2, z1, True), 1, y0, True),
        _clip_poly_plane(_clip_poly_plane(_clip_poly_plane(tri, 2, z0, False), 2, z1, True), 1, y1, False),
    ):
        if len(poly) >= 3:
            out.append(poly)
    return out


def _vip_open_body():
    """The VIP hull with a clean doorway cut in the port cabin wall and a dark,
    fitted presidential interior (leather bench, mahogany/brass trim, grab rail,
    ceiling sconce, forward cockpit avionics)."""
    got = _VIP_OPEN.get("body")
    if got is not None:
        return got
    body, _mr, _tr, _info = CS.helicopter_parts()
    z0, z1, y0, y1 = -0.08, 1.42, 0.56, 2.16
    m = Mesh()
    for f in body.faces:
        pts = [body.verts[i] for i in f[0]]
        is_port = min(p[0] for p in pts) < -0.52 and max(p[0] for p in pts) < -0.15
        pieces = _subtract_door_rect(pts, z0, z1, y0, y1) if is_port else [pts]
        for poly in pieces:
            base = len(m.verts)
            m.verts.extend(poly)
            for k in range(1, len(poly) - 1):
                m.faces.append(((base, base + k, base + k + 1),) + tuple(f[1:]))
    # Sealed dark cabin shell behind the cut (no sky leak, rich moody VIP interior)
    cab_dark = (22, 23, 27)
    wall_panel = (34, 28, 30)
    mahog = (58, 30, 24)
    brass = (164, 134, 74)
    leather = (66, 24, 26)
    leather_hi = (84, 32, 34)
    carpet = (38, 22, 24)
    m.add(box(1.56, 0.08, 1.96, cab_dark, center=(-0.05, 0.52, 0.67)))
    m.add(box(1.36, 0.02, 1.66, carpet, center=(-0.10, 0.555, 0.66)))
    m.add(box(0.08, 1.70, 1.96, wall_panel, center=(0.70, 1.36, 0.67)))
    m.add(box(1.56, 1.70, 0.08, cab_dark, center=(-0.05, 1.36, 1.61)))
    m.add(box(1.56, 1.70, 0.08, cab_dark, center=(-0.05, 1.36, -0.28)))
    m.add(box(1.56, 0.08, 1.96, cab_dark, center=(-0.05, 2.20, 0.67)))
    # Interior mahogany wainscoting, brass waist trim & acoustic ribs on starboard bulkhead
    m.add(box(0.04, 0.54, 1.82, mahog, center=(0.64, 0.88, 0.67)))
    m.add(box(0.04, 0.035, 1.84, brass, center=(0.635, 1.16, 0.67)))
    m.add(box(0.04, 0.035, 1.84, brass, center=(0.635, 1.86, 0.67)))
    for rz in (0.05, 0.52, 0.99, 1.40):
        m.add(box(0.04, 0.66, 0.05, (28, 26, 30), center=(0.64, 1.51, rz)))
    # Forward cockpit partition console + subtle glowing avionics indicators
    m.add(box(1.24, 0.05, 0.04, brass, center=(-0.05, 1.24, 1.56)))
    for dx, col in ((-0.38, (64, 212, 128)), (-0.22, (64, 212, 128)), (-0.06, (238, 168, 56)),
                    (0.12, (238, 168, 56)), (0.28, (220, 68, 56))):
        m.add(box(0.07, 0.045, 0.025, col, center=(dx, 1.14, 1.56), emissive=True))
    # Plush burgundy leather VIP bench seat + tufted backrest + side bolster
    m.add(box(0.76, 0.28, 1.66, (30, 24, 26), center=(0.24, 0.70, 0.66)))
    m.add(box(0.82, 0.14, 1.68, leather_hi, center=(0.20, 0.89, 0.66)))
    m.add(box(0.18, 0.68, 1.64, leather, center=(0.54, 1.30, 0.66)))
    m.add(box(0.20, 0.16, 1.60, leather_hi, center=(0.52, 1.66, 0.66)))
    for bz in (-0.12, 1.44):
        m.add(box(0.72, 0.22, 0.10, leather, center=(0.22, 1.04, bz)))
    # Overhead warm sconce strip + headliner ribs + vertical steel grab rail at aft jamb
    for rz in (0.14, 0.67, 1.20):
        m.add(box(1.42, 0.04, 0.06, (36, 38, 44), center=(-0.05, 2.15, rz)))
    m.add(box(0.16, 0.03, 0.52, (255, 206, 142), center=(-0.18, 2.15, 0.67), emissive=True))
    m.add(box(0.035, 1.08, 0.035, (148, 152, 160), center=(-0.81, 1.48, 0.02)))
    for gy in (1.02, 1.94):
        m.add(box(0.08, 0.035, 0.035, (92, 96, 104), center=(-0.84, gy, 0.02)))
    # Flush doorway trim + rail-mounted slid-aft cabin door with recessed window
    frame_col = (38, 40, 46)
    for zc in (z0, z1):
        m.add(box(0.08, 1.62, 0.08, frame_col, center=(-0.84, 1.36, zc)))
    m.add(box(0.08, 0.08, 1.58, frame_col, center=(-0.84, 2.14, 0.67)))
    m.add(box(0.14, 0.07, 1.58, (88, 92, 98), center=(-0.84, 0.54, 0.67)))
    m.add(box(0.04, 0.04, 2.65, (42, 44, 50), center=(-0.92, 2.10, 0.05)))
    m.add(box(0.04, 0.04, 2.65, (42, 44, 50), center=(-0.92, 0.56, 0.05)))
    m.add(box(0.06, 0.68, 1.12, (198, 198, 194), center=(-0.96, 0.90, -0.68)))
    m.add(box(0.06, 0.16, 1.12, (198, 198, 194), center=(-0.96, 1.86, -0.68)))
    m.add(box(0.06, 0.56, 0.18, (198, 198, 194), center=(-0.96, 1.50, -0.21)))
    m.add(box(0.06, 0.56, 0.18, (198, 198, 194), center=(-0.96, 1.50, -1.15)))
    m.add(box(0.07, 0.58, 0.78, (32, 34, 40), center=(-0.96, 1.50, -0.68)))
    m.add(box(0.04, 0.50, 0.70, (24, 34, 46), center=(-0.965, 1.50, -0.68)))
    m.add(box(0.04, 0.14, 0.05, (28, 30, 34), center=(-1.00, 1.04, -0.26)))
    _VIP_OPEN["body"] = m
    return m


def _vip_base_pose():
    """Cached seated-forward-lean base pose verified against Retardovici's 2.276 m
    rig so his boots sit on the y=0.55 cabin floor while his head clears the
    y=2.14 doorway lintel with generous headroom."""
    got = _VIP_OPEN.get("base_pose")
    if got is not None:
        return dict(got)
    hum = _w.hum("retardovici")
    p = dict(POSES["stand"], lhip_p=116, lkn=128, lank=10, rhip_p=106, rkn=118, rank=10,
             lhip_r=10, rhip_r=14, spine=36, head_p=-16, head_y=-6,
             rsh_p=42, rsh_r=14, rel=38)
    for _ in range(8):
        verts = hum.build(p, (-0.28, 0.55, 0.62), -90.0, rifle_on=False)[0]
        if max(v[1] for v in verts) <= 1.98:
            break
        p["lhip_p"] += 3
        p["rhip_p"] += 3
        p["lkn"] += 3
        p["rkn"] += 3
        p["spine"] += 2
        p["head_p"] -= 1
    _VIP_OPEN["base_pose"] = dict(p)
    return dict(p)


def _vip_pose(t=0.0):
    """Animated seated pose: left hand locked onto the doorway grab-rail while
    the right hand delivers a smug dismissive wave outward toward the estate."""
    hum = _w.hum("retardovici")
    p = _vip_base_pose()
    # Beat 1 (0..2100ms): proud composed posture, open-arm dismissive wave toward the house
    # Beat 2 (2100..3500ms): assured upward gesture ("back by Monday")
    # Beat 3 (3500..4600ms): leans slightly back into the leather bench with a cold sneer
    g1 = _k(t, 200, 850) * (1.0 - _k(t, 1650, 600))
    g2 = _k(t, 2100, 700) * (1.0 - _k(t, 3400, 850))
    lean_back = _k(t, 3450, 1050)
    p["spine"] = p["spine"] - 6.0 - 4.0 * lean_back + 2.0 * g1
    p["twist"] = -8.0 * g1 + 6.0 * g2
    p["head_p"] = p["head_p"] + 2.0 + 3.0 * g1 - 2.0 * g2 - 2.0 * lean_back
    p["head_y"] = -10.0 + 14.0 * _k(t, 1750, 1400) - 6.0 * lean_back
    p["rsh_p"] = 34.0 + 48.0 * g1 + 54.0 * g2 - 8.0 * lean_back
    p["rsh_r"] = 22.0 + 36.0 * g1 + 16.0 * g2
    p["rel"] = 42.0 - 20.0 * g1 - 14.0 * g2 + 10.0 * lean_back
    # Left hand grips the vertical steel grab-rail at (-0.81, 1.54, 0.02)
    p = solve_arm_safe(hum, p, (-0.28, 0.55, 0.62), -90.0, "l", (-0.81, 1.54, 0.02),
                       poles=((-0.5, -0.4, -0.7),) + POLES)
    return p


def _draw_vip_open(r, t, pos, yaw, pitch, roll):
    """VIP hull with dark leather presidential cabin; Retardovici leans out from
    the bench gripping the doorway rail, pilot visible in the cockpit."""
    body = _vip_open_body()
    _b, main_r, tail_r, info = CS.helicopter_parts()
    CS.put(r, "m8d_vip_open", lambda: body, pos, yaw, pitch, roll)
    if main_r.faces:
        mh = CS._xf(info["main_hub"], pos, yaw, pitch, roll)
        CS._put_spun(r, "heli_main", main_r, mh, yaw, pitch, roll, spin_y=(t * 1.6) % 360.0)
    if tail_r.faces:
        th = CS._xf(info["tail_hub"], pos, yaw, pitch, roll)
        CS._put_spun(r, "heli_tail", tail_r, th, yaw, pitch, roll, spin_x=(t * 2.6) % 360.0)
    # Pilot silhouette in front cockpit seat
    pilot_p = CS._xf(info["pilot_seat"], pos, yaw, pitch, roll)
    director.performance(r, "guard", dict(FX._PILOT_POSE), pilot_p, yaw, int(t), seed=19, amp=0.06,
             rifle_on=False, expression="stern")
    feet = CS._xf((-0.28, 0.55, 0.62), pos, yaw, pitch, roll)
    pose = _vip_pose(t)
    expr = "grin" if t < 3100 else "angry"
    director.performance(r, "retardovici", pose, feet, yaw - 90.0, int(t), seed=12, amp=0.04,
             expression=expr, mouth=_talk(t, 220, 3900))
    return feet


def liftoff_study(surface, t):
    """The terrace doors burst open: Biribel sprints out into the roaring downwash,
    skids to a halt and fires a desperate burst up at the climbing VIP helicopter."""
    hx, hy, hz = MS.HELIPAD_AT
    u = t / 1000.0
    climb_k = _k(t, 0, 4000)
    # VIP heli lifts steadily off the terrace pad, banking NE (kept fully inside frame)
    pos = (hx + 0.4 + 0.85 * u, hy + 1.8 + 1.15 * u + 0.14 * u * u, hz + 1.2 + 1.35 * u)
    yaw = MS.HELI_YAW - 6.0 - 7.5 * u
    pitch = -2.5 - 5.5 * climb_k
    roll = 2.0 + 4.5 * climb_k

    # Biribel sprints from the terrace doorway onto the pad, then brakes and raises OS-12
    run = _k(t, 0, 1750)
    stop_u = _k(t, 1650, 550)
    bx = -1.6 + 1.15 * run
    bz = 37.8 + 4.8 * run
    bpos = (bx, hy, bz)
    byaw_run = math.degrees(math.atan2(1.15, 4.8))
    byaw_aim = math.degrees(math.atan2(pos[0] - bx, pos[2] - bz))
    byaw = byaw_run + (byaw_aim - byaw_run) * stop_u

    # 2-cut terrace burst-out:
    # 0..1600ms: Tight low-angle kinetic sprint camera right beside Biribel bursting into downwash;
    # 1600..4000ms: Hard cut to wide heroic terrace framing as he skids to a halt and fires up at the VIP bird!
    if t < 1600:
        u0 = _k(t, 0, 1600)
        jit, jroll = _handheld(t, amp=0.036, roll_amp=0.72, seed=310)
        eye = v_add((bx - 3.15 + 0.35 * u0, hy + 1.38, bz + 2.65 - 0.25 * u0), jit)
        tgt = (bx + 0.25, hy + 1.48, bz + 0.45)
        fov = 48.0 - 2.0 * u0
        dutch = -2.8 + 1.4 * u0 + jroll
    else:
        cam_u = _k(t, 1600, 2400)
        jit, jroll = _handheld(t, amp=0.036 * (1.0 - 0.35 * climb_k) + 0.016, roll_amp=0.60, seed=31)
        eye = _mix((-6.8, hy + 1.40, 36.9), (-4.6, hy + 1.52, 39.2), cam_u)
        eye = v_add(eye, jit)
        mid_y = hy + 2.55 + (pos[1] - hy - 1.55) * (0.48 + 0.16 * climb_k)
        tgt = _mix((bx + 0.9, hy + 2.55, bz + 3.0),
                   (pos[0] * 0.54 + bx * 0.46, mid_y, pos[2] * 0.56 + bz * 0.44),
                   0.35 + 0.65 * cam_u)
        fov = 58.0 + 4.0 * cam_u
        dutch = -2.0 + 3.2 * cam_u + jroll

    # Muzzle-flash lighting on Biribel's 3-round futile burst (2350, 2520, 2690 ms)
    shots = (2350.0, 2520.0, 2690.0)
    flash_k = 0.0
    shot_idx = -1
    for i, st in enumerate(shots):
        age = t - st
        if 0.0 <= age < 110.0:
            flash_k = max(flash_k, 1.0 - age / 110.0)
            shot_idx = i
    lights = list(_heli_lights(pos))
    lights.append({"pos": (hx, hy + 2.2, hz - 1.5), "color": (196, 214, 255),
                   "intensity": 0.40 if t < 1600 else 0.72, "range": 14.0})
    if flash_k > 0.05:
        lights.append({"pos": (bx + 0.3, hy + 1.55, bz + 0.7), "color": (255, 198, 102),
                       "intensity": 1.65 * flash_k, "range": 7.5})

    r = MS.frame(eye, tgt, fov, lights=lights, t=int(t), size=FILM, roll=dutch)
    del _w.LAST[:]
    MS.draw_dynamic_props(r, t, cams_alive=False, front_open=True, study_open=True, terrace_open=True)
    _draw_vip(r, t, pos, yaw, pitch, roll)
    _heli_nav_lights(r, pos, yaw, pitch, roll, t, searchlight=True)
    _rotor_wash(r, (hx, hy, hz), t, seed=3, n=16, radius=6.8, intensity=1.15 - 0.35 * climb_k)

    # Biribel: physical locomotion_pose sprint -> smooth blend into upward IK aim at the chopper
    bp = _w.hum(BIRI, flags=("os12",))
    dist_m = math.hypot(1.15, 4.8) * run
    phase = dist_m * (math.tau / 1.82)
    run_speed = 5.4 * (1.0 - stop_u)
    lower = locomotion_pose(run_speed, 0.0, phase, sprint=1.0 - stop_u)
    upper_run = R._held(bp, dict(POSES["ready"], spine=14.0, head_p=-10.0),
                        "os12", "ready", ("m8_biri_os12", "ready_run"))
    p_run = mask_pose(lower, upper_run)
    # Upward aimed pose targeting the climbing VIP helicopter directly via hold_weapon IK
    recoil = 7.5 * flash_k
    aim_base = dict(POSES["stand"], lhip_p=16.0, lkn=22.0, rhip_p=-14.0, rkn=18.0,
                    spine=-12.0 - recoil * 0.45, head_p=-24.0 - recoil * 0.3, head_y=0.0)
    aim_tgt = (pos[0] - 0.4, pos[1] + 0.9, pos[2] - 0.5)
    p_aim = hold_weapon(bp, aim_base, bpos, byaw, "os12", "aim", aim=aim_tgt)
    if flash_k > 0.0:
        p_aim["rifle_p"] = p_aim.get("rifle_p", 0.0) - recoil
    pose = blend(p_run, p_aim, stop_u)
    joints = director.performance(r, BIRI, pose, bpos, byaw, int(t), seed=93, amp=0.05 * stop_u,
                      rifle_on=True, flags=("os12",), expression="angry",
                      mouth=_talk(t, 280, 1500))

    # Muzzle flash + amber tracer streaks + belly skid spark ping on shot 2
    if joints and "rhand" in joints and "rifle_m" in joints:
        muzzle = v_add(joints["rhand"], m_apply(joints["rifle_m"], (0.0, 0.04, 0.64)))
        if flash_k > 0.05:
            r.add_sprite(muzzle, _fx.glow((255, 224, 138), 0.34 + 0.14 * flash_k, int(t),
                                          seed=810 + shot_idx, intensity=1.6 * flash_k, max_px=26),
                         layer=_fx.FX_LAYER)
        for i, st in enumerate(shots):
            age = t - st
            if 0.0 <= age < 140.0:
                tu = age / 140.0
                miss = ((-0.65, 0.8, 0.2), (-0.15, 0.32, 0.1), (0.85, 1.35, -0.3))[i]
                end = v_add(pos, miss)
                p0 = _mix(muzzle, end, max(0.0, tu - 0.32))
                p1 = _mix(muzzle, end, min(1.0, tu + 0.12))
                r.add_line3d(p0, p1, (255, 218, 122), 2, layer=3)
            if i == 1 and 35.0 <= age < 520.0:
                hit_p = v_add(pos, (-0.15, 0.32, 0.10))
                _spark_burst(r, hit_p, (age - 35.0) * 0.001, seed=822, n=14,
                             col=(255, 224, 132), speed=4.5, dur=0.48)

    # Bodi bursts out behind Biribel from the open terrace doors, looking up at the bird
    bodi_run = _k(t, 280, 1550)
    bodi_stop = _k(t, 1550, 500)
    bd_pos = (1.55 + 0.45 * bodi_run, hy, 36.8 + 2.5 * bodi_run)
    bd_yaw = math.degrees(math.atan2(pos[0] - bd_pos[0], pos[2] - bd_pos[2]))
    bd_hum = _w.hum(BODI, flags=("os12",))
    bd_lower = locomotion_pose(3.8 * (1.0 - bodi_stop), 0.0, bodi_run * 7.4, sprint=0.6 * (1.0 - bodi_stop))
    bd_upper = R._held(bd_hum, dict(POSES["ready"], spine=8.0 - 16.0 * bodi_stop, head_p=-22.0 * bodi_stop),
                       "os12", "ready", ("m8_bodi_os12", "ready_lift"))
    director.performance(r, BODI, mask_pose(bd_lower, bd_upper), bd_pos, bd_yaw, int(t),
             seed=61, amp=0.06, rifle_on=True, flags=("os12",), expression="worried")
    director.paper_wash(r, t, director.quality())
    director.inferno(r, t, director.quality())
    _finish(surface, r, t, 3, lut3d="moon_estate", bloom=0.30, bloom_knee=0.90)


def liftoff_window(surface, t):
    """Aerial 3/4-port climbing shot: Retardovici leans out from the dark leather
    presidential cabin bench gripping the doorway rail, gesturing smugly down at
    the receding estate as his helicopter banks into the night."""
    pos, yaw, pitch, roll = _vip_heli(t, -1800.0)
    u = _k(t, 0, 4600)
    hmat = m_mul(rot_y(yaw), m_mul(rot_x(-pitch), rot_z(roll)))
    jit, jroll = _handheld(t, amp=0.028, roll_amp=0.60, seed=41)
    # Slightly wider elevated aerial 3/4-port camera revealing both the moody cabin interior
    # and the dark night estate receding past the banking fuselage
    eye_local = (-4.4 - 1.9 * u, 1.88 + 0.48 * u, 2.35 - 0.30 * u)
    tgt_local = (-0.28, 1.38 - 0.12 * u, 0.56)
    eye = v_add(CS._xf(eye_local, pos, yaw, pitch, roll), jit)
    tgt = CS._xf(tgt_local, pos, yaw, pitch, roll)
    # Controlled moody noir lighting: warm amber cabin reading key on Retardovici's sneer,
    # cool moonlight exterior rim, and pulsing red anti-collision strobe spill
    dome = {"pos": CS._xf((-0.52, 1.94, 1.12), pos, yaw, pitch, roll),
            "color": (255, 178, 98), "intensity": 0.92, "range": 3.4}
    rim = {"pos": CS._xf((-3.8, 2.5, 2.4), pos, yaw, pitch, roll),
           "color": (118, 158, 244), "intensity": 0.68, "range": 10.5}
    strobe_on = 1.0 if ((int(t) % 880) < 130) else 0.0
    lights = [dome, rim,
              {"pos": (pos[0], pos[1] - 3.2, pos[2]), "color": (168, 196, 255),
               "intensity": 0.72, "range": 13.0}]
    if strobe_on > 0.0:
        lights.append({"pos": CS._xf((0.0, 0.2, -1.6), pos, yaw, pitch, roll),
                       "color": (255, 62, 44), "intensity": 1.05, "range": 6.5})

    cam_roll = -1.8 - 3.2 * u + jroll
    r = MS.frame(eye, tgt, 43.0 + 3.5 * u, lights=lights, t=int(t), size=FILM, roll=cam_roll)
    del _w.LAST[:]
    MS.draw_dynamic_props(r, t, cams_alive=False, front_open=True, study_open=True, terrace_open=True)
    _draw_vip_open(r, t, pos, yaw, pitch, roll)
    _heli_nav_lights(r, pos, yaw, pitch, roll, t, searchlight=True)
    _air_streaks(r, pos, hmat, t, seed=4, n=12)
    director.inferno(r, t, director.quality())
    _finish(surface, r, t, 4, lut3d="moon_estate", bloom=0.28, bloom_knee=0.90)


def _liftoff_lmg_pose(eye_w, gy_world, gp):
    """FlightScene hip-fire LMG placement lifted slightly for the letterbox band
    so the receiver, reflex optic and pintle read crisply on the match cut."""
    f = R._fwd(gy_world, gp)
    rg = R._right(gy_world)
    up = (
        f[1] * rg[2] - f[2] * rg[1],
        f[2] * rg[0] - f[0] * rg[2],
        f[0] * rg[1] - f[1] * rg[0],
    )
    at = (
        eye_w[0] + f[0] * 0.76 + rg[0] * 0.215 + up[0] * (-0.195),
        eye_w[1] + f[1] * 0.76 + rg[1] * 0.215 + up[1] * (-0.195),
        eye_w[2] + f[2] * 0.76 + rg[2] * 0.215 + up[2] * (-0.195),
    )
    basis = m_mul(rot_y(gy_world - 5.0), m_mul(rot_x(-(gp + 4.5)), rot_z(3.5)))
    return basis, at


def liftoff_maru(surface, t):
    """Maru's gunship flares in east of the x=+9.0 terrace rail, spotlight raking
    the concrete; Biribel sprints across, vaults the balustrade into the open bay,
    and the camera whips cleanly into the FlightScene gunner-eye behind the fixed-trunnion LMG."""
    from missions.m8.duty import flight3d as F3
    hx, hy, hz = MS.HELIPAD_AT
    u = _k(t, 0, 2150)
    flare = math.sin(u * math.pi)
    climb = _k(t, 3400, 1200)
    hover = (12.4, hy + 0.35, hz - 0.5)
    # Match FlightScene cp=0 t=0 exact starting state over the east-front lawn
    end_pos = F3.START_HPOS
    base = _mix((22.0, hy + 2.4, hz + 5.5), hover, u)
    bob = 0.14 * math.sin(t * 0.0055) * (1.0 - climb) * u
    hpos = _mix((base[0], base[1] + bob, base[2]), end_pos, climb)
    gyaw = (212.0 - 47.0 * u) * (1.0 - climb) + F3.START_HYAW * climb
    gpitch = (-4.0 * (1.0 - u) + 8.5 * flare) * (1.0 - climb) + F3.START_HPITCH * climb
    groll = (-14.0 * (1.0 - u) - 4.0 * flare) * (1.0 - climb) + F3.START_HROLL * climb
    hmat = FX.heli_matrix(gyaw, gpitch, groll)

    # Biribel sprints along z = hz-1.05 aligned with the open starboard cabin bay,
    # vaults cleanly over the x=9.0 balustrade into the doorway center, and lands inside.
    run = _k(t, 550, 1800)
    jump = _k(t, 2350, 1000)
    door = v_add(hover, m_apply(FX.heli_matrix(165.0, 0.0, 0.0), (0.85, 0.58, 0.45)))
    p_run = (0.4 + 7.6 * run, hy, hz - 1.10)
    arc = 1.24 * math.sin(math.pi * min(1.0, jump * 1.04)) * (1.0 - climb)
    p_jump = _mix((8.0, hy, hz - 1.10), door, jump)
    p_jump = (p_jump[0], p_jump[1] + arc, p_jump[2])
    p_in = v_add(hpos, m_apply(hmat, (0.46, 0.574, 0.22)))
    bpos = p_run if t < 2350 else _mix(p_jump, p_in, climb)

    # Exterior tracking camera -> seamless match-cut whip into FlightScene cp=0 gunner_eye
    jit, jroll = _handheld(t, amp=0.034 * (1.0 - climb), roll_amp=0.70 * (1.0 - climb), seed=52)
    eye_ext = _mix((-1.6, hy + 2.25, hz - 5.6), (4.8, hy + 2.15, hz - 6.2), _k(t, 0, 3100))
    eye_ext = v_add(eye_ext, jit)
    tgt_ext = _mix((hpos[0] - 1.4, hpos[1] + 1.35, hpos[2]),
                   (bpos[0] + 1.2, bpos[1] + 1.05, bpos[2] + 0.15),
                   _k(t, 2000, 1100))
    _f, _b, _mr, _tr, ginfo = CS.maru_gunship_parts()
    rel_y = R._wrap(F3.START_AIM_YAW - F3.START_HYAW)
    cab_eye = FX.gunner_eye(hpos, hmat, rel_y, 0.0, t * 0.001, 0.0,
                            reduced_motion=True, gp=F3.START_AIM_PITCH, gy_world=F3.START_AIM_YAW)
    aim_dir = R._fwd(F3.START_AIM_YAW, F3.START_AIM_PITCH)
    cab_tgt = (cab_eye[0] + aim_dir[0] * 10.0,
               cab_eye[1] + aim_dir[1] * 10.0,
               cab_eye[2] + aim_dir[2] * 10.0)
    whip_u = _k(t, 3450, 920)
    eye = _mix(eye_ext, cab_eye, whip_u)
    tgt = _mix(tgt_ext, cab_tgt, whip_u)
    end_roll = 0.0 if _reduced_motion() else max(-7.0, min(7.0, F3.START_HROLL * 0.32))
    cam_roll = (-2.2 * flare + jroll) * (1.0 - whip_u) + end_roll * whip_u
    fov = 54.0 + (F3.FOV - 54.0) * whip_u

    lights = list(_heli_lights(hpos))
    fy = float(ginfo.get("floor_y", 0.574))
    lights.append({"pos": v_add(hpos, m_apply(hmat, (0.15, fy + 1.48, 0.55))),
                   "color": (255, 168, 92), "intensity": 0.85, "range": 4.8})
    if climb < 0.7:
        lights.append({"pos": (9.0, hy + 1.8, hz - 0.6), "color": (222, 232, 255),
                       "intensity": 1.15 * (1.0 - climb), "range": 11.5})

    r = MS.frame(eye, tgt, fov, lights=lights, t=int(t), roll=cam_roll)
    r.light_cap = 64
    r.wetness = 0.48
    del _w.LAST[:]
    MS.draw_dynamic_props(r, t, cams_alive=False, front_open=True, study_open=True, terrace_open=True)
    in_fpv = (whip_u >= 0.78)
    _gunship(r, t, hpos, gyaw, gpitch, groll, (t * 1.45) % 360.0,
             pilot=True, fpv=in_fpv)
    if in_fpv:
        FX._submit(r, "m8d_maru_accents", FX._maru_interior_accents(ginfo), hmat, hpos)
    _gunship_lights(r, hpos, hmat, t, spot=max(0.2, 1.0 - climb * 0.7))
    if climb < 0.85:
        _rotor_wash(r, (9.4, hy, hz - 0.4), t, seed=5, n=14, radius=5.6, intensity=1.05 * (1.0 - climb))

    # Fixed-trunnion starboard doorway pintle LMG + swivel yoke + linked brass ammo belt
    lmg_mesh = FX.tactical_lmg_mesh(_tactical_lmg())
    pivot_w = v_add(hpos, m_apply(hmat, FX.PINTLE_PIVOT_LOCAL))
    gun_u = _k(t, 3420, 820)
    cur_gun_yaw = (gyaw + 72.0) * (1.0 - gun_u) + F3.START_AIM_YAW * gun_u
    cur_gun_pitch = (gpitch - 12.0) * (1.0 - gun_u) + F3.START_AIM_PITCH * gun_u
    gun_basis = m_mul(rot_y(cur_gun_yaw), rot_x(-cur_gun_pitch))
    gun_at = v_add(pivot_w, tuple(-c for c in m_apply(gun_basis, FX.TRUNNION_LOCAL)))
    yoke_basis = m_mul(hmat, rot_y(R._wrap(cur_gun_yaw - gyaw)))
    FX._submit(r, "m8d_pintle_yoke", FX._pintle_yoke_mesh(), yoke_basis, pivot_w)
    ammo_src_w = v_add(hpos, m_apply(hmat, FX.AMMO_FEED_LOCAL))
    ammo_dst_w = v_add(gun_at, m_apply(gun_basis, FX.FEED_TRAY_LOCAL))
    FX._draw_ammo_belt(r, ammo_src_w, ammo_dst_w, gun_basis)
    FX._submit(r, "m8d_tlmg_optic", lmg_mesh, gun_basis, gun_at)

    # Bodi & Alex covering from the back of the terrace as Biribel sprints and leaps
    if whip_u < 0.55:
        director.performance(r, BODI, dict(POSES["ready"], head_y=-12), (-2.6, hy, 39.2), 78.0, int(t),
                 seed=61, amp=0.08, rifle_on=True, flags=("os12",))
        director.performance(r, ALEX, dict(POSES["crouch"], head_y=-8), (-1.2, hy, 38.0), 72.0, int(t),
                 seed=62, amp=0.08, rifle_on=True)

    # Biribel's physical sprint -> athletic balustrade vault -> cabin landing crouch
    # (steps out of third-person render once the camera enters his first-person gunner eye)
    if whip_u < 0.72:
        bp = _w.hum(BIRI, flags=("os12",))
        if t < 2350:
            dist_m = 7.6 * run
            run_v = 5.6 * (1.0 if 0.02 < run < 0.98 else 0.0)
            lower = locomotion_pose(run_v, 0.0, dist_m * (math.tau / 1.85), sprint=1.0 if run_v > 0.1 else 0.0)
            upper = R._held(bp, dict(POSES["ready"], spine=14.0 if run_v > 0.1 else 4.0),
                            "os12", "ready", ("m8_biri_os12", "maru_run"))
            pose = mask_pose(lower, upper)
        elif t < 3350:
            vault_launch = dict(POSES["stand"], spine=24.0, head_p=-10.0,
                                lhip_p=76.0, lkn=84.0, rhip_p=-32.0, rkn=28.0,
                                lsh_p=68.0, lel=30.0, rsh_p=34.0, rel=54.0, rifle_p=18.0)
            vault_land = dict(POSES["crouch"], spine=26.0, head_p=-6.0,
                              lhip_p=72.0, lkn=96.0, rhip_p=62.0, rkn=88.0,
                              lsh_p=42.0, lel=52.0, rsh_p=36.0, rel=58.0, rifle_p=14.0)
            pose = blend(vault_launch, vault_land, _k(t, 2820, 520))
        else:
            land_k = _k(t, 3350, 420)
            crouch_p = dict(POSES["crouch"], spine=22.0, lhip_p=68.0, lkn=92.0, rhip_p=60.0, rkn=84.0)
            stand_p = R._held(bp, dict(POSES["ready"], spine=8.0), "os12", "ready", ("m8_biri_os12", "maru_in"))
            pose = blend(crouch_p, stand_p, land_k)
        byaw = 90.0 + (206.0 - 90.0) * climb
        director.performance(r, BIRI, pose, bpos, byaw, int(t), seed=93, amp=0.04,
                 rifle_on=True, flags=("os12",), expression="angry")
    _finish_full(surface, r, bar_frac=1.0 - whip_u)


# --- The Crash -----------------------------------------------------------------
# Wooded ridge clearing past Route 12: Maru's gunship comes down in the pines.

CRASH_AT = (0.0, 0.0, 0.0)
_MARU_CRASH_AT = (0.55, 0.0, 0.15)
_BIRI_CRASH_AT = (-0.58, 0.0, -0.96)
_HULL_CRASH_AT = (-3.15, 0.0, 5.45)
_DEBRIS_FIRE_AT = (-4.80, 0.25, -2.60)
_CRASH_WARMED = False


def warm_crash():
    """Pre-bake the crash clearing renderer, charred gunship, sniper mesh, and rigs
    during Last Flight so the Ucilev shootdown hard-cut never freezes."""
    global _CRASH_WARMED
    if _CRASH_WARMED:
        return
    try:
        r = DS.crash_renderer(FILM)
        _sniper_prop()
        _w.hum("maru")
        b_hum = _w.hum(BIRI, flags=("sniper_rifle",))
        b_wpn = getattr(b_hum, "_weapon", "sniper")
        hold_cached(b_hum, dict(POSES["kneel"], spine=14.0, head_p=12.0),
                    b_wpn, "port", key=("m8_biri_sniper", b_wpn, "port"))
        CS.maru_gunship_parts()
        CS.helicopter_parts()
        # Pre-populate the charred hull & tail-off pack caches on the crash renderer
        r.begin()
        _look.scene(r, "film")
        CS.put_maru_gunship(r, _HULL_CRASH_AT, 126.0, -10.0, -24.0, 0.0, 0.0,
                            tail_on=False, main_on=False, burned=True)
        CS.put_maru_gunship(r, (0.0, 12.0, 8.0), 0.0, -16.0, 0.0, 0.0, 0.0,
                            tail_on=False, main_on=True, burned=False)
        _CRASH_WARMED = True
    except Exception:
        traceback.print_exc()


def _talk(t, start, length):
    if t < start or t > start + length:
        return 0.0
    return abs(math.sin((t - start) * 0.011)) * 0.8


def _fire(r, at, t, seed, size=1.0):
    _f3d.emit_fire(r, at, t, seed=seed, size=0.95 * size, heat=1.25,
                   smoky=True, embers=True, bed=True, layer=2)
    _f3d.emit_fire(r, (at[0] - 0.8 * size, at[1] + 0.2, at[2] + 0.7 * size), t,
                   seed=seed + 11, size=0.60 * size, heat=1.05,
                   smoky=False, embers=True, bed=False, layer=2)


def _crash_embers(r, t, n=18):
    """Drifting glowing embers rising gently through the night clearing."""
    s = t * 0.001
    for i in range(n):
        u = (s * (0.28 + (i % 4) * 0.07) + i * 0.137) % 1.0
        ang = i * 2.39996 + math.sin(s * 1.1 + i) * 0.25
        rad = 1.2 + (i % 5) * 1.15
        ex = -1.2 + math.cos(ang) * rad + math.sin(s * 1.8 + i) * 0.45
        ez = 1.6 + math.sin(ang) * rad + math.cos(s * 1.5 + i) * 0.35
        ey = 0.25 + u * 3.6
        fade = math.sin(u * math.pi)
        if fade > 0.1:
            r.add_sprite((ex, ey, ez),
                         _fx.glow((255, 148, 52), 0.10 + (i % 3) * 0.04, int(t),
                                  core=(255, 232, 168), intensity=0.85 * fade, max_px=7),
                         layer=_fx.FX_LAYER)


def _crash_snow(r, eye, t, n=28):
    """Subtle cold Carpathian mountain snow drifting across the firelit clearing."""
    if _reduced_motion():
        return
    s = t * 0.001
    col = (152, 168, 196)
    for i in range(n):
        ox = ((i * 3.17 + s * 1.45) % 13.0) - 6.5
        oz = ((i * 2.41 + s * 0.65) % 14.0) - 4.5
        oy = ((i * 1.73 - s * 1.85) % 5.6) + 0.15
        p0 = (eye[0] * 0.35 + ox, oy, eye[2] * 0.35 + oz + 2.5)
        p1 = (p0[0] + 0.055, p0[1] - 0.10, p0[2] + 0.02)
        r.add_line3d(p0, p1, col, 1, layer=2)


def _fire_lights(t, close_key=None):
    """Balanced split noir lighting: warm flickering wreck/debris rims against cool moonlight."""
    f = 0.80 + 0.20 * math.sin(t * 0.019) * math.sin(t * 0.0131)
    out = [
        {"pos": (_HULL_CRASH_AT[0] + 0.4, 2.0, _HULL_CRASH_AT[2] - 0.6),
         "color": (255, 138, 56), "intensity": 1.65 * f, "range": 14.0},
        {"pos": (_DEBRIS_FIRE_AT[0] + 0.3, 0.95, _DEBRIS_FIRE_AT[2] + 0.2),
         "color": (255, 126, 48), "intensity": 0.90 * f, "range": 9.0},
        {"pos": (3.4, 5.8, -5.2), "color": (122, 154, 224),
         "intensity": 0.68, "range": 26.0},
    ]
    if close_key is not None:
        out.append(close_key)
    return out


def _crash_pools(t):
    """Warm orange snow-reflection pools around the wreck & foreground clearing."""
    f = 0.82 + 0.18 * math.sin(t * 0.019) * math.sin(t * 0.0131)
    return [
        {"pos": (_HULL_CRASH_AT[0] + 0.4, 0.4, _HULL_CRASH_AT[2] - 0.6),
         "range": 10.5, "color": (255, 132, 48), "intensity": 1.85 * f},
        {"pos": (0.0, 0.4, -0.3),
         "range": 5.5, "color": (255, 152, 74), "intensity": 0.85 * f},
        {"pos": (_DEBRIS_FIRE_AT[0], 0.4, _DEBRIS_FIRE_AT[2]),
         "range": 6.5, "color": (255, 120, 44), "intensity": 1.15 * f},
    ]


def _fire_pools(t):
    f = 0.80 + 0.20 * math.sin(t * 0.019)
    return [
        {"pos": (_HULL_CRASH_AT[0] + 0.5, 0.4, _HULL_CRASH_AT[2] - 0.5),
         "range": 7.5, "color": (255, 126, 44), "intensity": 1.35 * f},
        {"pos": (_DEBRIS_FIRE_AT[0], 0.3, _DEBRIS_FIRE_AT[2]),
         "range": 5.0, "color": (255, 118, 42), "intensity": 0.95 * f},
    ]


def crash_spin(surface, t):
    """Low-angle clearing view: Ucilev banks off into the night mist as Maru's tail-less
    gunship corkscrews down into the spruces and erupts on impact (zero hull clipping)."""
    u = max(0.0, min(1.0, t / 3600.0))
    p_u = u ** 1.35
    hpos = _mix((16.5, 22.5, 18.5), (_HULL_CRASH_AT[0], 0.72, _HULL_CRASH_AT[2]), p_u)
    imp_u = _k(t, 3120, 480)
    jit, jroll = _handheld(t, amp=0.045 + 0.14 * imp_u, roll_amp=1.4 + 4.5 * imp_u, seed=66)
    eye = v_add(_mix((-6.5, 2.5, -14.5), (-3.8, 2.2, -11.5), u), jit)
    tgt = _mix((hpos[0], hpos[1] - 0.4, hpos[2]), (_HULL_CRASH_AT[0], 2.2, _HULL_CRASH_AT[2]), 0.38 * _k(t, 2400, 1200))

    hyaw = (t * 0.44) % 360.0
    hpitch = -14.0 - 16.0 * u
    hroll = 26.0 * math.sin(t * 0.0055)
    hmat = FX.heli_matrix(hyaw, hpitch, hroll)
    tail_root = v_add(hpos, m_apply(hmat, (0.0, 1.80, -1.35)))

    # Firelight at severed tail turbine + strong moonlit rim illuminating fuselage and spruce canopy
    lights = [
        {"pos": tail_root, "color": (255, 142, 54), "intensity": 2.05 + 2.0 * imp_u, "range": 20.0 + 14.0 * imp_u},
        {"pos": (hpos[0] - 2.5, hpos[1] - 1.5, hpos[2] - 3.5), "color": (146, 178, 242), "intensity": 0.95, "range": 22.0},
        {"pos": (-10.0, 16.0, -14.0), "color": (124, 156, 222), "intensity": 0.72, "range": 62.0},
    ]
    pools = [{"pos": (hpos[0], 0.4, hpos[2]), "range": 12.0 + 6.0 * imp_u,
              "color": (255, 138, 52), "intensity": 1.2 + 1.8 * imp_u}]
    r = DS.crash_frame(eye, tgt, 46.0 - 4.0 * u, t=int(t), size=FILM,
                       lights=lights, pools=pools, roll=jroll, ambient=0.24)
    del _w.LAST[:]
    _crash_snow(r, eye, t, n=32)
    if t < 2000:
        u_fly = _k(t, 0, 2000)
        upos = _mix((18.0, 26.0, 34.0), (-2.0, 33.0, 56.0), u_fly)
        CS.put_helicopter(r, upos, 318.0, -8.0, -24.0, (t * 1.5) % 360.0, (t * 2.4) % 360.0)
        FX.draw_ucilev_fx(
            r, upos, 318.0, -8.0, -24.0, t,
            {"spotlight": 0.0, "pod_l": 0.0, "pod_r": 0.0, "turbine": 0.0},
            3, now=t * 0.001, seed=99,
        )
        for k in range(1, 6):
            pu = max(0.0, u_fly - 0.045 * k)
            spos = _mix((18.0, 26.0, 34.0), (-2.0, 33.0, 56.0), pu)
            r.add_sprite((spos[0], spos[1] + 2.2, spos[2]),
                         _f3d.emit_smoke(t, seed=70 + k, size_m=1.4 + 0.35 * k, heat=0.72 - 0.1 * k),
                         layer=2)
    _gunship(r, t, hpos, hyaw, hpitch, hroll, (t * 1.6) % 360.0, tail_on=False)
    _f3d.emit_fire(r, tail_root, t, seed=4, size=1.45, heat=1.55,
                   smoky=True, embers=True, bed=False, layer=2)
    # Periodic turbine electrical/metal spark showers erupting off the severed tail boom
    _spark_burst(r, tail_root, (t % 720.0) * 0.001, seed=60 + int(t // 720), n=12,
                 col=(255, 206, 108), speed=5.2, dur=0.60)
    # Thick corkscrewing smoke & ember ribbon trailing along the descent arc
    for k in range(1, 9):
        pu = max(0.0, u - 0.038 * k)
        tpos = _mix((16.5, 22.5, 18.5), (_HULL_CRASH_AT[0], 0.72, _HULL_CRASH_AT[2]), pu ** 1.35)
        r.add_sprite((tpos[0], tpos[1] + 1.2, tpos[2]),
                     _f3d.emit_smoke(t, seed=20 + k, size_m=1.6 + 0.36 * k, heat=0.82 - 0.08 * k),
                     layer=2)
        if k <= 4:
            r.add_sprite((tpos[0], tpos[1] + 1.0, tpos[2]),
                         _fx.glow((255, 138, 48), 0.85 - 0.12 * k, int(t),
                                  intensity=0.95 * (1.0 - 0.16 * k), max_px=28),
                         layer=_fx.FX_LAYER)
    # Impact fireball & explosive spark shower across the treeline right before smash-cut to black
    if imp_u > 0.0:
        ip = (_HULL_CRASH_AT[0], 1.8, _HULL_CRASH_AT[2])
        r.add_sprite(ip, _fx.glow((255, 148, 52), 5.4 * imp_u, int(t), core=(255, 244, 212),
                                  intensity=2.5 * imp_u, max_px=190),
                     layer=_fx.FX_LAYER)
        _f3d.emit_fire(r, ip, t, seed=88, size=2.3 * imp_u, heat=1.6,
                       smoky=True, embers=True, bed=False, layer=2)
        r.add_sprite((ip[0], 0.9, ip[2] - 1.2),
                     _fx.haze((212, 224, 244), 3.6 * imp_u, int(t), seed=95, intensity=0.55 * imp_u), layer=2)
        _spark_burst(r, ip, (t - 3120.0) * 0.001, seed=99, n=28,
                     col=(255, 218, 120), speed=9.5, dur=0.55)
    _finish(surface, r, t, 6, lut3d="winter_noir", bloom=0.38, bloom_knee=0.82)


def crash_black(surface, t):
    """Impact. Black. Rising firelight and drifting embers creep in at the bottom of the frame."""
    band = surface.subsurface((0, _w.SAFE_TOP, WIDTH, _w.FILM_H))
    band.fill((0, 0, 0))
    a = _k(t, 600, 1400) * (0.72 + 0.28 * math.sin(t * 0.013) * math.cos(t * 0.007))
    if a > 0.0:
        h = band.get_height()
        halo = _f3d._soft_halo((int(178 * a), int(68 * a), int(16 * a)), 220)
        halo_w = pygame.transform.smoothscale(halo, (int(WIDTH * 1.15), int(h * 1.35)))
        band.blit(halo_w, (int(-WIDTH * 0.075), int(h * 0.34)), special_flags=pygame.BLEND_RGB_ADD)
        s = t * 0.001
        for i in range(26):
            eu = (s * (0.42 + (i % 4) * 0.13) + i * 0.143) % 1.0
            ex = int((0.10 + 0.80 * ((i * 37) % 23) / 22.0) * WIDTH + math.sin(s * 2.8 + i) * 18.0)
            ey = int(h * (1.03 - eu * 0.74))
            ea = int(220 * a * (1.0 - eu))
            if ea > 12:
                col = (min(255, ea + 40), int(ea * (0.55 + 0.32 * (1.0 - eu))), int(ea * 0.18))
                rad = 2 if (i % 3 != 0) else 1
                pygame.draw.circle(band, col, (ex, ey), rad)


def _crash_set(r, t):
    _gunship(r, t, _HULL_CRASH_AT, 126.0, -10.0, 24.0, 0.0, burned=True, tail_on=False, main_on=False)
    hmat = FX.heli_matrix(126.0, -10.0, 24.0)
    # Engine deck fire + low ground fuel fire (kept clear of cabin doorway & Maru's head)
    turb_p = v_add(_HULL_CRASH_AT, m_apply(hmat, (-0.10, 1.65, -0.95)))
    spill_p = v_add(_HULL_CRASH_AT, m_apply(hmat, (0.85, 0.14, 1.75)))
    _f3d.emit_fire(r, turb_p, t, seed=10, size=1.18, heat=1.25, smoky=True, embers=True, bed=False, layer=2)
    _f3d.emit_fire(r, spill_p, t, seed=17, size=0.82, heat=1.05, smoky=True, embers=False, bed=True, layer=2)
    _f3d.emit_fire(r, _DEBRIS_FIRE_AT, t, seed=29, size=0.72, heat=1.1,
                   smoky=True, embers=True, bed=True, layer=2)
    # Rising dark smoke column illuminated from below by the burning turbine
    s = t * 0.001
    for sk in range(4):
        u_sk = (s * 0.25 + sk * 0.25) % 1.0
        sp = (turb_p[0] + u_sk * 1.4, turb_p[1] + 0.7 + u_sk * 4.2, turb_p[2] - u_sk * 0.6)
        r.add_sprite(sp, _f3d.emit_smoke(t, seed=410 + sk, size_m=1.1 + u_sk * 1.8, heat=0.65 * (1.0 - u_sk)),
                     layer=2)
    _crash_embers(r, t, n=22)


def _interp_rot(m0, m1, u):
    """Orthonormal smooth interpolation between two 3x3 left-handed rotation matrices."""
    if u <= 0.0:
        return m0
    if u >= 1.0:
        return m1
    y0, y1 = (m0[1], m0[4], m0[7]), (m1[1], m1[4], m1[7])
    z0, z1 = (m0[2], m0[5], m0[8]), (m1[2], m1[5], m1[8])
    yh, zh = _mix(y0, y1, u), _mix(z0, z1, u)
    zn = math.sqrt(sum(c * c for c in zh)) or 1.0
    Z = tuple(c / zn for c in zh)
    X = (yh[1] * Z[2] - yh[2] * Z[1], yh[2] * Z[0] - yh[0] * Z[2], yh[0] * Z[1] - yh[1] * Z[0])
    xn = math.sqrt(sum(c * c for c in X)) or 1.0
    X = tuple(c / xn for c in X)
    Y = (Z[1] * X[2] - Z[2] * X[1], Z[2] * X[0] - Z[0] * X[2], Z[0] * X[1] - Z[1] * X[0])
    return (X[0], Y[0], Z[0], X[1], Y[1], Z[1], X[2], Y[2], Z[2])


def _draw_sniper_world(r, pos, rot):
    m = _sniper_prop()
    verts = [v_add(pos, m_apply(rot, v)) for v in m.verts]
    r.add_dynamic(verts, [(f[0], f[1], f[2], f[3], None, f[4]) for f in m.faces])


def _crash_actors(r, t, maru_mouth=0.0, biri_mouth=0.0, handoff_u=0.0, has_rifle=True, nod=0.0,
                  body_p=-26.0, head_p=4.0, head_y=-6.0, biri_look_maru=False, biri_brace=0.0):
    m_hum = _w.hum("maru")
    b_hum = _w.hum(BIRI, flags=("sniper_rifle",))
    b_weapon = getattr(b_hum, "_weapon", "sniper")
    fore_local = GRIPS.get(b_weapon, GRIPS["sniper"])["fore"]
    m_yaw = 228.0
    b_yaw = 40.0

    # Maru slumped solidly against the frost-dusted spruce log; right leg pinned flat under girder
    lean_m = _k(handoff_u, 0.0, 0.20) * (1.0 - _k(handoff_u, 0.52, 0.42)) if (has_rifle and handoff_u < 1.0) else 0.0
    m_base = dict(POSES["dead_back"], body_p=body_p, spine=16.0 + 9.0 * lean_m, head_p=head_p + nod,
                  head_y=head_y, lhip_p=78.0, lkn=70.0, lank=16.0,
                  rhip_p=48.0, rkn=12.0, rank=24.0)
    m_base = solve_arm_safe(m_hum, m_base, _MARU_CRASH_AT, m_yaw, "l",
                            (_MARU_CRASH_AT[0] + 0.44, 0.12, _MARU_CRASH_AT[2] - 0.14),
                            poles=((0.7, -0.6, -0.3),) + POLES)

    # Low asymmetrical combat kneel (grounded weight forward, never a stiff 90/90 robot)
    b_kneel_base = dict(POSES["kneel"], spine=20.0 + 4.0 * biri_brace, head_p=8.0,
                        lhip_p=78.0, lkn=108.0, rhip_p=18.0, rkn=92.0)
    if biri_look_maru:
        m_head = m_hum.pose_world(m_base, _MARU_CRASH_AT, m_yaw, rifle_on=False)[1]["head"]
        hy_lk, hp_lk = solve_look((_BIRI_CRASH_AT[0] + 0.08, 1.24, _BIRI_CRASH_AT[2] + 0.08), m_head, b_yaw)
        b_kneel_base["head_y"] = hy_lk
        b_kneel_base["head_p"] = hp_lk
    b_final = hold_cached(b_hum, b_kneel_base, b_weapon, "port",
                          key=("m8_biri_sniper", b_weapon, "port"))
    r.add_blob_shadow(_MARU_CRASH_AT, 0.72, 0.62, strength=0.45)
    r.add_blob_shadow(_BIRI_CRASH_AT, 0.56, 0.56, strength=0.45)

    if not has_rifle:
        m_pose = dict(m_base, rsh_p=12.0, rsh_r=14.0, rel=32.0)
        director.performance(r, "maru", m_pose, _MARU_CRASH_AT, m_yaw, int(t), seed=71, amp=0.14,
                 expression="sad", mouth=maru_mouth)
        b_pose = dict(b_kneel_base, rsh_p=24.0, rel=48.0, lsh_p=24.0, lel=48.0)
        director.performance(r, BIRI, b_pose, _BIRI_CRASH_AT, b_yaw, int(t), seed=93, amp=0.10,
                 rifle_on=False, expression="worried", mouth=biri_mouth)
        return

    if handoff_u < 1.0:
        # Maru lifts the dark-walnut sniper rifle across his lap toward Biribel;
        # Biribel shifts weight forward and locks both hands cleanly onto grip & fore-end.
        m_sh = shoulder_world(m_hum, m_base, _MARU_CRASH_AT, m_yaw, "r")
        offer = _k(handoff_u, 0.0, 0.35)
        m_hold_tgt = (m_sh[0] - 0.26 - 0.10 * offer, max(0.50, m_sh[1] - 0.12 + 0.08 * offer),
                      m_sh[2] - 0.26 - 0.10 * offer)
        m_reach = solve_arm_safe(m_hum, m_base, _MARU_CRASH_AT, m_yaw, "r", m_hold_tgt,
                                 poles=((0.4, -0.3, -0.8),) + POLES)
        m_rhand = m_hum.pose_world(m_reach, _MARU_CRASH_AT, m_yaw, rifle_on=False)[1]["rhand"]
        rel_m = _k(handoff_u, 0.48, 0.34)
        m_rest = dict(m_base, rsh_p=12.0, rsh_r=14.0, rel=32.0)
        m_pose = blend(m_reach, m_rest, rel_m)
        director.performance(r, "maru", m_pose, _MARU_CRASH_AT, m_yaw, int(t), seed=71, amp=0.0,
                 expression="sad", mouth=maru_mouth)

        R_start = m_mul(rot_y(124.0), rot_x(-10.0))
        m_grip_off = m_apply(R_start, (0.0, 0.02, fore_local[2] * 0.62))
        O_start = (m_rhand[0] - m_grip_off[0], m_rhand[1] - m_grip_off[1], m_rhand[2] - m_grip_off[2])
        _pl, b_end_j, _rt = b_hum.pose_world(b_final, _BIRI_CRASH_AT, b_yaw, rifle_on=True)
        O_end, R_end = b_end_j["rhand"], b_end_j["rifle_m"]

        grab_u = _k(handoff_u, 0.08, 0.34)
        pull_u = _k(handoff_u, 0.46, 0.52)
        lean_b = _k(handoff_u, 0.04, 0.34) * (1.0 - _k(handoff_u, 0.46, 0.50))
        b_pos = _mix(_BIRI_CRASH_AT, (_BIRI_CRASH_AT[0] + 0.24, 0.0, _BIRI_CRASH_AT[2] + 0.22), lean_b)

        O_cur = _mix(O_start, O_end, pull_u)
        R_cur = _interp_rot(R_start, R_end, pull_u)
        l_local = _mix((0.0, 0.01, fore_local[2] * 0.45), fore_local, pull_u)
        l_off = m_apply(R_cur, l_local)
        l_tgt = (O_cur[0] + l_off[0], O_cur[1] + l_off[1], O_cur[2] + l_off[2])

        b_wait = dict(b_kneel_base, spine=18.0 + 14.0 * lean_b, head_p=12.0, head_y=-4.0,
                      rsh_p=28.0, rel=58.0, lsh_p=28.0, lel=58.0)
        b_hold = solve_arm_safe(b_hum, b_wait, b_pos, b_yaw, "r", O_cur,
                                poles=((0.6, -0.8, -0.4),) + POLES)
        b_hold = solve_arm_safe(b_hum, b_hold, b_pos, b_yaw, "l", l_tgt,
                                poles=((-0.6, -0.8, 0.4),) + POLES)
        b_pose = blend(b_wait, b_hold, grab_u)
        if pull_u > 0.0:
            b_pose = blend(b_pose, b_final, pull_u * pull_u)

        b_cur_j = b_hum.pose_world(b_pose, b_pos, b_yaw, rifle_on=False)[1]
        O_draw = _mix(O_cur, b_cur_j["rhand"], _k(grab_u, 0.65, 0.35))
        director.performance(r, BIRI, b_pose, b_pos, b_yaw, int(t), seed=93, amp=0.0,
                 rifle_on=False, expression="worried", mouth=biri_mouth)
        _draw_sniper_world(r, O_draw, R_cur)
    else:
        m_pose = dict(m_base, rsh_p=12.0, rsh_r=14.0, rel=32.0)
        director.performance(r, "maru", m_pose, _MARU_CRASH_AT, m_yaw, int(t), seed=71, amp=0.14,
                 expression="sad", mouth=maru_mouth)
        _pl, b_end_j, _rt = b_hum.pose_world(b_final, _BIRI_CRASH_AT, b_yaw, rifle_on=True)
        director.performance(r, BIRI, b_final, _BIRI_CRASH_AT, b_yaw, int(t), seed=93, amp=0.06,
                 rifle_on=False, expression="angry", mouth=biri_mouth)
        _draw_sniper_world(r, b_end_j["rhand"], b_end_j["rifle_m"])
    return m_pose


def crash_fire(surface, t):
    """Cinematic 3/4 diagonal two-shot in the snowy firelit clearing: Maru pinned under
    the sheared girder passes the rifle to Biribel with the burning wreck framed between them."""
    u = _k(t, 0, 4600)
    jit, jroll = _handheld(t, amp=0.012, roll_amp=0.22, seed=72)
    eye = v_add(_mix((2.43, 1.44, -4.19), (1.96, 1.36, -3.62), u), jit)
    tgt = _mix((-0.08, 0.85, -0.18), (-0.04, 0.87, -0.14), u)
    face_fill = {"pos": (0.35, 1.48, -1.65), "color": (255, 172, 98), "intensity": 0.62, "range": 6.0}
    r = DS.crash_frame(eye, tgt, 42.0 - 3.0 * u, t=int(t), size=FILM,
                       lights=_fire_lights(t, close_key=face_fill), pools=_crash_pools(t),
                       roll=jroll, ambient=0.24, dof=0.18, dof_focus=4.2)
    del _w.LAST[:]
    _crash_snow(r, eye, t, n=26)
    _crash_set(r, t)
    _crash_actors(r, t, maru_mouth=_talk(t, 250, 4000), handoff_u=_k(t, 1200, 3200), has_rifle=True)
    _finish(surface, r, t, 7, lut3d="winter_noir", bloom=0.38, bloom_knee=0.82)


def crash_promise(surface, t):
    """Intimate front-3/4 close-up on Biribel cradling the sniper rifle: 'I'll come back for you.'
    Angled so the moonlit snowy spruces & burning wreck frame him cleanly off-shoulder."""
    u = _k(t, 0, 3000)
    jit, jroll = _handheld(t, amp=0.009, roll_amp=0.18, seed=73)
    eye = v_add(_mix((1.73, 1.37, -3.19), (1.48, 1.30, -2.79), u), jit)
    tgt = _mix((-0.54, 1.08, -0.92), (-0.54, 1.10, -0.92), u)
    biri_key = {"pos": (-1.35, 1.48, -0.25), "color": (255, 168, 92), "intensity": 0.72, "range": 5.2}
    r = DS.crash_frame(eye, tgt, 35.0 - 2.0 * u, t=int(t), size=FILM,
                       lights=_fire_lights(t, close_key=biri_key), pools=_crash_pools(t),
                       roll=jroll, ambient=0.23, dof=0.24, dof_focus=3.1)
    del _w.LAST[:]
    _crash_snow(r, eye, t, n=22)
    _crash_set(r, t)
    _crash_actors(r, t, biri_mouth=_talk(t, 200, 2200), handoff_u=1.0, has_rifle=True,
                  biri_look_maru=True, biri_brace=_k(t, 400, 1800))
    _finish(surface, r, t, 14, lut3d="winter_noir", bloom=0.36, bloom_knee=0.82)


def crash_better(surface, t):
    """Front 3/4 medium close-up on Maru's firelit face: 'You'd better.' — then a clean upward
    crane onto the moonlit Carpathian ridge treeline with distant evacuation floodlight glow."""
    u = _k(t, 0, 2600)
    lift_u = _k(t, 1750, 850)
    m = _MARU_CRASH_AT
    nod = 6.0 * math.sin(_k(t, 600, 900) * math.pi)
    m_hum = _w.hum("maru")
    m_pose = dict(POSES["dead_back"], body_p=-26.0, spine=16.0, head_p=4.0 + nod,
                  head_y=-6.0, lhip_p=78.0, lkn=70.0, lank=16.0,
                  rhip_p=48.0, rkn=12.0, rank=24.0)
    head_j = m_hum.pose_world(m_pose, m, 228.0, rifle_on=False)[1]["head"]
    tgt_maru = (head_j[0] - 0.04, head_j[1] - 0.02, head_j[2])
    eye_maru = _mix((-0.28, 1.10, -1.32), (-0.16, 1.06, -1.14), u)
    eye_ridge = (0.20, 3.25, -2.40)
    tgt_ridge = (-0.80, 6.20, 16.00)
    jit, jroll = _handheld(t, amp=0.009, roll_amp=0.16, seed=74)
    eye = v_add(_mix(eye_maru, eye_ridge, lift_u), jit)
    tgt = _mix(tgt_maru, tgt_ridge, lift_u)
    fov = 34.0 - 2.0 * u + 12.0 * lift_u
    face_key = {"pos": (head_j[0] - 1.05, head_j[1] + 0.30, head_j[2] - 0.65),
                "color": (255, 174, 102), "intensity": 0.78, "range": 5.6}
    r = DS.crash_frame(eye, tgt, fov, t=int(t), size=FILM,
                       lights=_fire_lights(t, close_key=face_key), pools=_crash_pools(t),
                       roll=jroll, ambient=0.22 + 0.04 * lift_u,
                       dof=0.26 * (1.0 - lift_u), dof_focus=1.65)
    del _w.LAST[:]
    _crash_snow(r, eye, t, n=24)
    _crash_set(r, t)
    # Distant warm ridge-evacuation floodlight haze beyond the northern spruces (foreshadows ridge3d)
    if lift_u > 0.05:
        for idx, gx in enumerate((-3.2, 2.6)):
            r.add_sprite((gx, 5.4, 24.0),
                         _fx.haze((255, 186, 112), 4.2, int(t), seed=910 + idx,
                                  intensity=0.28 * lift_u),
                         layer=_fx.FX_LAYER)
    _crash_actors(r, t, maru_mouth=_talk(t, 200, 1800), handoff_u=1.0, has_rifle=True,
                  nod=nod, body_p=-26.0, head_p=4.0, head_y=-6.0)
    _finish(surface, r, t, 15, lut3d="winter_noir", bloom=0.38, bloom_knee=0.82)


# --- Duty epilogue: Capital Square inauguration --------------------------------

CH = DS.CH
TOP = DS.TOP
VAS_AT = DS.VAS_AT
CROWD_Z = DS.CROWD_Z
BIRI_AT = (CH[0] - 1.35, 0.08, CROWD_Z - 1.2)
MARU_AT = (CH[0] - 0.35, 0.08, CROWD_Z - 1.35)
BODI_AT = (CH[0] - 1.85, 0.08, CROWD_Z - 2.6)
ALEX_AT = (CH[0] - 0.75, 0.08, CROWD_Z - 2.7)


def _sq_grade(r, tgt):
    """Balanced golden-hour raking dawn light + real cast sun shadows across Capital Square."""
    r.light = Light(direction=(0.82, 0.30, -0.44), ambient=0.22, diffuse=0.54,
                    sky=0.11, tint=(1.0, 0.88, 0.76))
    r.fog, r.fog_start, r.fog_end = (176, 166, 174), 60.0, 240.0
    ld = r.light.dir
    r.set_sun_shadow((-ld[0], -ld[1], -ld[2]), (tgt[0], 0.0, tgt[2]), 36.0,
                     k=0.56, col=(0.18, 0.16, 0.24), depth_span=72.0)
    r.sun_volumetrics = 0.24
    r.ground_bounce = (0.44, 0.38, 0.32)


def _inaug(eye, tgt, fov, t, roll=0.0):
    r = CS.frame(eye, tgt, fov, t=int(t), size=FILM, look="dawn", lights=DS.courthouse_lights())
    if roll:
        r.set_camera(eye, tgt, fov, roll)
    _sq_grade(r, tgt)
    del _w.LAST[:]
    CS.put(r, "m8d_courthouse_sq", DS.courthouse_square, (0.0, 0.0, 0.0))
    # Ceremonial honor guard flanking the top terrace
    g_pose = dict(POSES["stand"], lsh_p=12, lel=22, rsh_p=12, rel=22)
    for gx, gyaw in ((-5.4, 180.0), (5.4, 180.0), (-8.6, 170.0), (8.6, 190.0)):
        director.performance(r, ("guard", "officer"), g_pose, (CH[0] + gx, TOP, CH[2] - 0.9),
                 gyaw, int(t), seed=int(abs(gx) * 10), amp=0.05, rifle_on=True, flags=("os12",))
    return r


def _crowd(r, t, mains=True, reaction=0):
    DC.draw_crowd(r, t, CH, VAS_AT, CROWD_Z)
    if not mains:
        return
    look = dict(POSES["stand"], spine=2+3*reaction, head_p=11*reaction, head_y=-17*reaction)
    director.performance(r, BIRI, look, BIRI_AT, 34.0, int(t), seed=93, amp=0.12,
                         expression="sad" if reaction > 0.4 else "stern")
    DC.draw_maru_with_crutches(r, t, MARU_AT, 20.0)
    director.performance(r, "bodi", dict(POSES["stand"]), BODI_AT, 26.0, int(t), seed=61, amp=0.15)
    director.performance(r, "alex", dict(POSES["stand"]), ALEX_AT, 340.0, int(t), seed=62, amp=0.15)


def _vasile(r, t, mouth=0.0, **pose):
    pose.setdefault("head_y", 12*math.sin(0.0012*t))
    pose.setdefault("spine", -2.0 + 2.5*_k(t, 320, 1800))
    director.performance(r, "vasile", dict(POSES["stand"], **pose), VAS_AT, 180.0, int(t), seed=33,
             amp=0.1, mouth=mouth, expression="stern")


def _crt_power_on(surface, t):
    """Sharp State TV CRT power-on phosphor scanline & static snap-in on the opening 380 ms."""
    if t >= 380:
        return
    try:
        from core.user_settings import SETTINGS
        flash_red = bool(SETTINGS.flash_reduction)
    except Exception:
        flash_red = False
    band = surface.subsurface((0, _w.SAFE_TOP, WIDTH, _w.FILM_H))
    h = band.get_height()
    cy = h // 2
    u = max(0.0, min(1.0, t / 380.0))
    # CRT vertical deflection expansion from a bright center horizontal scanline
    open_k = u * u * (3.0 - 2.0 * u)
    half_h = max(2, int(cy * open_k))
    top_mask = max(0, cy - half_h)
    if top_mask > 0:
        band.fill((6, 8, 10), (0, 0, WIDTH, top_mask))
        band.fill((6, 8, 10), (0, cy + half_h, WIDTH, h - (cy + half_h)))
    # Horizontal phosphor beam flash + static snow bars
    fk = (0.45 if flash_red else 1.0) * (1.0 - u)
    beam_c = (min(255, max(0, int(210 * fk + 24))),
              min(255, max(0, int(230 * fk + 24))),
              min(255, max(0, int(245 * fk + 24))))
    if top_mask > 0:
        pygame.draw.line(band, beam_c, (0, top_mask), (WIDTH, top_mask), 2)
        pygame.draw.line(band, beam_c, (0, min(h - 1, cy + half_h)), (WIDTH, min(h - 1, cy + half_h)), 2)
    for i in range(10):
        sy = int((cy - half_h) + ((i * 67 + int(t * 3)) % max(1, 2 * half_h)))
        sc = min(240, max(0, int((140 if not flash_red else 75) * (1.0 - u))))
        if sc > 8:
            pygame.draw.line(band, (sc, min(255, sc + 8), min(255, sc + 12)), (0, sy), (WIDTH, sy), 1)


def _press_flashes(r, t, times, base_z):
    """Subtle prestige-cinema press-pit camera flash strobes popping along the Capital Square barrier."""
    for i, ft in enumerate(times):
        age = t - ft
        if 0.0 <= age < 130.0:
            fk = (1.0 - age / 130.0) ** 2.0
            fx = CH[0] + (-6.5 + (i % 5) * 3.2)
            r.add_sprite((fx, 1.55, base_z),
                         _fx.glow((238, 246, 255), 0.95, int(t), core=(255, 255, 255),
                                  intensity=1.75 * fk, max_px=42),
                         layer=_fx.FX_LAYER)


def _ceremonial_flyover(r, t, u_fly, alt=23.5):
    """Ceremonial twin-helicopter dawn flyover gliding above the Palace of Justice."""
    for idx, (dx, dy, dz) in enumerate(((0.0, 0.0, 0.0), (-9.5, 1.4, 7.5))):
        hx = CH[0] - 58.0 + 116.0 * u_fly + dx
        hy = alt + dy
        hz = CH[2] + 18.0 + dz
        CS.put_helicopter(r, (hx, hy, hz), 90.0, -3.5, 4.0,
                          (t * 1.45 + idx * 90.0) % 360.0, (t * 2.2) % 360.0)


def inauguration(surface, t):
    """2-cut State TV inauguration broadcast:
    0..2900ms: Grand dawn crane across Capital Square with ceremonial twin-helicopter flyover & press flashes;
    2900..5400ms: Hard cut to dramatic press-pit diagonal looking up the marble steps to Vasile taking the oath."""
    u_fly = max(0.0, min(1.0, t / 5400.0))
    if t < 2900:
        u = _k(t, 0, 2900)
        eye = _mix((CH[0] + 16.5, 5.2, CH[2] - 36.0), (CH[0] + 11.2, 4.5, CH[2] - 28.0), u)
        tgt = _mix((CH[0], 6.2, CH[2] + 2.0), (CH[0], 5.6, CH[2] + 1.0), u)
        r = _inaug(eye, tgt, 53.0 - 3.0 * u, t)
        _ceremonial_flyover(r, t, u_fly)
        _vasile(r, t)
        _crowd(r, t)
        _press_flashes(r, t, (720.0, 1280.0, 1950.0, 2480.0), CROWD_Z + 1.4)
        _finish(surface, r, t, 8, lut3d="amber_dawn", bloom=0.26, bloom_knee=0.94)
    else:
        u = _k(t, 2900, 2500)
        jit, jroll = _handheld(t, amp=0.008, roll_amp=0.14, seed=81)
        eye = v_add(_mix((CH[0] - 8.2, 2.35, CH[2] - 13.5), (CH[0] - 6.2, 2.60, CH[2] - 10.8), u), jit)
        tgt = (VAS_AT[0], 3.15, VAS_AT[2])
        r = _inaug(eye, tgt, 42.0 - 3.0 * u, t, roll=jroll)
        _ceremonial_flyover(r, t, u_fly)
        _vasile(r, t, rsh_p=42.0, rel=58.0)
        _crowd(r, t)
        _press_flashes(r, t, (3200.0, 3850.0, 4420.0, 4950.0), CROWD_Z + 1.8)
        _finish(surface, r, t, 81, lut3d="amber_dawn", bloom=0.26, bloom_knee=0.94)
    _crt_power_on(surface, t)
    from cutscenes.m8films import _tv
    _tv(surface, t, "INTERIM PRESIDENT VASILE TAKES THE OATH")


def vasile_speech(surface, t):
    """Medium close on Vasile at the podium beneath the columns and crest with live press flashes."""
    u = _k(t, 0, 5000)
    jit, jroll = _handheld(t, amp=0.008, roll_amp=0.14, seed=9)
    eye = v_add(_mix((CH[0] + 2.0, 2.66, CH[2] - 7.1), (CH[0] + 1.4, 2.62, CH[2] - 6.2), u), jit)
    r = _inaug(eye, (VAS_AT[0], 2.94, VAS_AT[2]), 38.0, t, roll=jroll)
    gest = _k(t, 1200, 900) * (1.0 - _k(t, 3200, 900))
    _vasile(r, t, mouth=_talk(t, 300, 3600), rsh_p=24.0 * gest, rel=48.0 * gest)
    _crowd(r, t)
    _press_flashes(r, t, (650.0, 1780.0, 2940.0, 4120.0), CROWD_Z + 1.6)
    _finish(surface, r, t, 9, lut3d="amber_dawn", bloom=0.24, bloom_knee=0.96)


def crowd(surface, t):
    """In the Capital Square crowd: Biribel, Maru on crutches beside him, Bodi and Alex behind."""
    u = _k(t, 0, 5000)
    jit, jroll = _handheld(t, amp=0.008, roll_amp=0.15, seed=10)
    eye = v_add(_mix((CH[0] + 2.8, 1.58, CROWD_Z + 2.9), (CH[0] + 2.2, 1.54, CROWD_Z + 2.4), u), jit)
    r = _inaug(eye, (CH[0] - 1.05, 1.24, CROWD_Z - 1.5), 39.0, t, roll=jroll)
    _vasile(r, t)
    _crowd(r, t)
    _finish(surface, r, t, 10, lut3d="amber_dawn", bloom=0.20, bloom_knee=0.98)


def eyes(surface, t):
    """Vasile finds Biribel in the plaza crowd below: full headroom, clear of mic stalks, tiny nod."""
    u = _k(t, 0, 4200)
    nod = 8.0 * _k(t, 2200, 500) * (1.0 - _k(t, 2900, 500))
    jit, jroll = _handheld(t, amp=0.006, roll_amp=0.12, seed=11)
    eye = v_add(_mix((VAS_AT[0] - 1.38, VAS_AT[1] + 1.72, VAS_AT[2] - 3.45),
                     (VAS_AT[0] - 1.18, VAS_AT[1] + 1.68, VAS_AT[2] - 3.10), u), jit)
    r = _inaug(eye, (VAS_AT[0], VAS_AT[1] + 1.58, VAS_AT[2]), 34.0, t, roll=jroll)
    look = R._wrap(R._yaw(BIRI_AT[0] - VAS_AT[0], BIRI_AT[2] - VAS_AT[2]) - 180.0)
    _vasile(r, t, head_y=look * 0.6, head_p=nod)
    _crowd(r, t)
    _finish(surface, r, t, 11, lut3d="amber_dawn", bloom=0.20, bloom_knee=0.98)


def biribel_vo(surface, t):
    """Biribel in the square, face on from the front, the crowd massed behind him."""
    u = _k(t, 0, 5400)
    jit, jroll = _handheld(t, amp=0.007, roll_amp=0.14, seed=12)
    eye = v_add(_mix((BIRI_AT[0] + 1.38, 1.62, BIRI_AT[2] + 3.85),
                     (BIRI_AT[0] + 1.05, 1.58, BIRI_AT[2] + 3.40), u), jit)
    r = _inaug(eye, (BIRI_AT[0], 1.67, BIRI_AT[2]), 36.0, t, roll=jroll)
    _vasile(r, t)
    _crowd(r, t, reaction=_k(t, 1810, 1950))
    _finish(surface, r, t, 12, lut3d="amber_dawn", bloom=0.20, bloom_knee=0.98)


def _duty_title_sky(r, t):
    """Deep slate-indigo twilight zenith fading into glowing amber at the Palace roofline."""
    spec = {
        "top": (8, 22, 68),
        "bot": (220, 144, 86),
        "sodium": (154, 88, 46),
        "mist": (60, 72, 108),
        "clouds": 6,
        "stars": 0,
        "star_cut": 1.0,
        "seed": 891,
        "t": float(t),
    }
    if getattr(r, "backend", "") == "gl" and r.surface is not None:
        r.set_sky(spec)
        return
    from cutscenes import m5fx3d as _sky5
    _sky5.night_sky(r, r.surface, t, spec["top"], spec["bot"], stars=0, moon=False,
                    clouds=4, sodium=spec["sodium"], mist=spec["mist"], seed=891, gpu=False)


def title_card(surface, t):
    """Grand elevated Capital Square crane pullback rising over the central boulevard
    so the crowd, Vasile, the full Palace of Justice and twin helicopters frame cleanly
    in the lower two-thirds beneath wide twilight-indigo sky carrying CALL OF ACARISTAN."""
    from cutscenes.m8films import _draw_end_title
    # Reach the panoramic capital view smoothly by ~5.8s and ease gently to a regal hold
    u = _k(t, 0, 6200) * 0.90 + _k(t, 0, 7500) * 0.10
    # Opens low over the plaza showing the crowd + steps + Vasile, then cranes high & back
    # over the central boulevard above the south ministry roofs with the crowd still visible!
    eye = _mix((CH[0] + 4.0, 3.8, CH[2] - 28.0), (CH[0], 17.2, CH[2] - 60.0), u)
    tgt = _mix((CH[0], 4.6, CH[2] - 1.0), (CH[0], 14.1, CH[2] + 4.0), u)
    r = _inaug(eye, tgt, 56.0 + 7.5 * u, t)
    _duty_title_sky(r, t)
    r.fog, r.fog_start, r.fog_end = (104, 96, 118), 75.0, 285.0
    # Ceremonial flyover crosses low over the golden eastern hills & palace flanks (never behind title!)
    u_fly = max(0.0, min(1.0, (t - 2600.0) / 5600.0))
    if t >= 2200.0:
        for idx, (dx, dy, dz) in enumerate(((0.0, 0.0, 0.0), (-11.0, 1.0, 9.0))):
            hx = CH[0] - 58.0 + 126.0 * u_fly + dx
            hy = 16.4 + dy
            hz = CH[2] + 38.0 + dz
            CS.put_helicopter(r, (hx, hy, hz), 90.0, -3.5, 4.0,
                              (t * 1.45 + idx * 90.0) % 360.0, (t * 2.2) % 360.0)
    _vasile(r, t)
    _crowd(r, t, mains=True)
    _finish(surface, r, t, 13, lut3d="amber_dawn", bloom=0.24, bloom_knee=0.92)
    _draw_end_title(surface, _k(t, 1700, 1900), subtitle="HEAD OF STATE", cy_frac=0.17)