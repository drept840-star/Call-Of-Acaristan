"""Native 9:16 (540x960 GL -> 1080x1920) bespoke 3D stage directors for Shorts v3.

Every scene here is freshly directed specifically for vertical 9:16 YouTube Shorts
(horizontal FOV 38..48 deg for cinema portrait perspective, zero fisheye, zero
recycled trailer clips).

Run ``python tools/shorts_pack/v3_stages.py --probe`` to render a 4x4 visual audit
contact sheet of all bespoke 9:16 3D stages before assembling any Shorts.
"""
from __future__ import annotations

import math
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ["ACARISTAN_RENDERER"] = "gl"
os.environ["ACA_SHADER_UPGRADE"] = "1"
os.environ.pop("ACA_MP_2D", None)

for _p in (str(ROOT / "src"), str(ROOT / "tools"), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

_SCRATCH = Path(tempfile.mkdtemp(prefix="aca_v3stages_"))
from core import profile_store as _pf   # noqa: E402
from core import save_system as _sv     # noqa: E402
from core import settings_store as _st  # noqa: E402

_sv.SAVE_FILE = str(_SCRATCH / "save_data.json")
_st.SAVE_FILE = str(_SCRATCH / "settings.json")
_pf.PROFILE_FILE = str(_SCRATCH / "profile.json")

import numpy as np                      # noqa: E402
import pygame                           # noqa: E402

from core import appearance             # noqa: E402
from core.outfits import OUTFIT_GUARD   # noqa: E402
from core.state import STATE            # noqa: E402
from cutscenes import m6fx3d as FX6     # noqa: E402
from cutscenes import m6world3d as W6   # noqa: E402
from engine.anim import locomotion_pose, mask_pose  # noqa: E402
from engine3d import Mesh, POSES, Renderer, blend, box, pose_run  # noqa: E402
from engine3d.core import (             # noqa: E402
    Light,
    SoftwareRenderer,
    disc_xz,
    m_apply,
    m_mul,
    quad_xz,
    rot_x,
    rot_y,
    rot_z,
    v_add,
)
from engine3d.hold import hold_cached, hold_weapon  # noqa: E402
from engine3d.rig import solve_look     # noqa: E402
from game import fpv3d as _fpv          # noqa: E402
from game import grade3d_luts as _luts  # noqa: E402
from ui import arena_fp3d as _fp3d      # noqa: E402
from ui import arena_set3d as _set3d    # noqa: E402
from ui import defusal_anim3d as _df3d  # noqa: E402
from ui import mp3d                     # noqa: E402
from ui.arena_view3d import _play_curve  # noqa: E402

STATE.quality_3d = 2
STATE.reduced_motion = False
STATE.flash_reduction = False
STATE.shake_scale = 100

RW, RH = 540, 960
OUT_W, OUT_H = 1080, 1920
BIRI = ("biribel", OUTFIT_GUARD)
GUARD = ("guard", "rifle")

_SKY_PRESETS = {
    "fallow": dict(
        sky_top=(42, 70, 122), sky_bot=(222, 138, 76), sky_sodium=(244, 160, 86),
        fog=(98, 70, 54), fog_start=42.0, fog_end=175.0,
        ambient=0.58, diffuse=0.88, sky_fill=0.30, key=(1.10, 0.96, 0.80),
        stars=0, moon=False,
    ),
    "yard": dict(
        sky_top=(28, 44, 72), sky_bot=(84, 106, 138), sky_sodium=(124, 102, 82),
        fog=(50, 64, 84), fog_start=38.0, fog_end=165.0,
        ambient=0.52, diffuse=0.80, sky_fill=0.28, key=(0.94, 0.98, 1.08),
        stars=25, moon=(120.0, 22.0),
    ),
    "crossfire": dict(
        sky_top=(28, 36, 62), sky_bot=(138, 98, 70), sky_sodium=(170, 108, 56),
        fog=(52, 44, 46), fog_start=36.0, fog_end=160.0,
        ambient=0.48, diffuse=0.80, sky_fill=0.24, key=(1.04, 0.92, 0.82),
        stars=12, moon=False,
    ),
    "marble": dict(
        ambient=0.52, diffuse=0.78, sky_fill=0.26, key=(1.04, 0.98, 0.92),
        marble_refl=0.34,
    ),
    "north_customs": dict(
        sky_top=(18, 32, 60), sky_bot=(58, 84, 118), sky_sodium=(114, 86, 56),
        fog=(34, 48, 72), fog_start=44.0, fog_end=185.0,
        ambient=0.48, diffuse=0.76, sky_fill=0.25, key=(0.92, 0.96, 1.10),
    ),
    "foundry": dict(
        sky_top=(14, 24, 46), sky_bot=(58, 54, 74), sky_sodium=(140, 80, 44),
        fog=(26, 30, 44), fog_start=34.0, fog_end=150.0,
        ambient=0.44, diffuse=0.76, sky_fill=0.24, key=(0.98, 0.94, 1.04),
        wetness=0.68,
    ),
}


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def smooth(u: float) -> float:
    u = clamp(u)
    return u * u * (3.0 - 2.0 * u)


def mix(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def vmix(a, b, u):
    return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u)


def yaw_to(src, dst) -> float:
    return math.degrees(math.atan2(dst[0] - src[0], dst[2] - src[2])) % 360.0


def fp_basis(yaw_deg: float, pitch_deg: float):
    yr, pr = math.radians(yaw_deg), math.radians(pitch_deg)
    cp, sp = math.cos(pr), math.sin(pr)
    sy, cy = math.sin(yr), math.cos(yr)
    return (sy * cp, sp, cy * cp), (cy, 0.0, -sy), (-sy * sp, cp, -cy * sp)


def _dyn_faces(mesh: Mesh):
    return [(f[0], f[1], f[2], f[3], None, f[4], *f[5:]) for f in mesh.faces]


def _submit(r, mesh: Mesh, rot=None, tr=(0.0, 0.0, 0.0), bias: float = 0.0) -> None:
    if not mesh.verts or not mesh.faces:
        return
    if rot is None and tr == (0.0, 0.0, 0.0):
        wverts = mesh.verts
    elif rot is None:
        wverts = [v_add(v, tr) for v in mesh.verts]
    else:
        wverts = [v_add(m_apply(rot, v), tr) for v in mesh.verts]
    r.add_dynamic(wverts, _dyn_faces(mesh), bias=bias)


def _make_look(pal="pal_olive", head="head_kevlar", finish=None):
    return appearance.normalize({"palette": pal, "head": head, "finish": dict(finish or {})})


LOOK_ARCTIC = _make_look("pal_arctic", "head_balaclava", {"k9": "k9_arctic", "os12": "os12_blued"})
LOOK_NOIR = _make_look("pal_noir", "head_heavy_helmet", {"os12": "os12_crimson", "k9": "k9_gunmetal"})
LOOK_PARADE = _make_look("pal_parade", "head_beret", {"os12": "os12_goldleaf", "k9": "k9_gunmetal"})
LOOK_RUST = _make_look("pal_rust", "head_goggles", {"shotgun": "shotgun_standard", "os12": "os12_sandpoly"})
LOOK_OLIVE = _make_look("pal_olive", "head_kevlar")


def _aimed_w6(key, base, pos, yaw, target, mode="aim", flags=(), recoil_k=0.0):
    h = W6.hum(key, hd=False, flags=flags)
    p = dict(base)
    hy, hp = solve_look((pos[0], pos[1] + 1.56, pos[2]), target, yaw)
    p["head_y"], p["head_p"] = hy, hp
    p = hold_weapon(h, p, pos, yaw, getattr(h, "_weapon", "rifle"), mode=mode, aim=target)
    if recoil_k > 0.005:
        p = dict(p)
        p["spine"] = p.get("spine", 0.0) - 5.5 * recoil_k
        p["rsh_p"] = p.get("rsh_p", 0.0) + 11.0 * recoil_k
        p["lsh_p"] = p.get("lsh_p", 0.0) + 8.0 * recoil_k
        p["rifle_p"] = p.get("rifle_p", 0.0) - 8.5 * recoil_k
    return p


def _walk_pose(dist_m: float, phase_off: float = 0.0, lean: float = 4.5):
    p = pose_run((dist_m / 1.25) * math.tau + phase_off, lean=lean)
    for k in ("lhip_p", "rhip_p", "lkn", "rkn"):
        if k in p:
            p[k] *= 0.68
    p["lift"] = 0.0
    return p


def _recoil(t_s: float, shots_s, decay: float = 0.16) -> float:
    best = 0.0
    for s in shots_s:
        age = t_s - s
        if 0.0 <= age < decay:
            best = max(best, math.exp(-age / (decay * 0.34)))
    return best


def _draw_tracer_ribbon(r, p0, p1, col=(255, 224, 134), width=0.026):
    dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    d = math.sqrt(dx * dx + dy * dy + dz * dz)
    if d < 0.05:
        return
    # Crossed 2-plane bright emissive ribbon (visible from any camera angle & depth-tested!)
    px, pz = -dz / d * width, dx / d * width
    m = Mesh()
    m.face([
        (p0[0] - px, p0[1], p0[2] - pz),
        (p0[0] + px, p0[1], p0[2] + pz),
        (p1[0] + px, p1[1], p1[2] + pz),
        (p1[0] - px, p1[1], p1[2] - pz),
    ], col, layer=2, double=True, emissive=True)
    m.face([
        (p0[0], p0[1] - width, p0[2]),
        (p0[0], p0[1] + width, p0[2]),
        (p1[0], p1[1] + width, p1[2]),
        (p1[0], p1[1] - width, p1[2]),
    ], col, layer=2, double=True, emissive=True)
    _submit(r, m)


def _draw_muzzle_star(r, pos, fwd, k: float, seed: int = 1, scale: float = 0.24):
    if k <= 0.02:
        return
    from missions.m8.revenge import chase3d as C3
    d = math.sqrt(fwd[0] ** 2 + fwd[1] ** 2 + fwd[2] ** 2) or 1.0
    fb = (fwd[0] / d, fwd[1] / d, fwd[2] / d)
    ref = (0.0, 1.0, 0.0) if abs(fb[1]) < 0.92 else (1.0, 0.0, 0.0)
    rx = (ref[1] * fb[2] - ref[2] * fb[1], ref[2] * fb[0] - ref[0] * fb[2], ref[0] * fb[1] - ref[1] * fb[0])
    rd = math.sqrt(rx[0] ** 2 + rx[1] ** 2 + rx[2] ** 2) or 1.0
    rx = (rx[0] / rd, rx[1] / rd, rx[2] / rd)
    ry = (fb[1] * rx[2] - fb[2] * rx[1], fb[2] * rx[0] - fb[0] * rx[2], fb[0] * rx[1] - fb[1] * rx[0])
    fm = C3.flash_star(pos, fb, rx, ry, k, seed, scale=scale)
    _submit(r, fm)


def _draw_sparks_3d(r, origin, t_s: float, hit_times, seed: int = 1, n: int = 9):
    for idx, hs in enumerate(hit_times):
        age = t_s - hs
        if not (0.0 <= age < 0.36):
            continue
        for k in range(n):
            ang = k * 2.39996 + (seed + idx * 7) * 0.71
            spd = 2.4 + (k % 4) * 1.15
            vy0 = 1.6 + (k % 3) * 0.85
            p1 = (
                origin[0] + math.cos(ang) * spd * age,
                max(0.05, origin[1] + vy0 * age - 4.9 * age * age),
                origin[2] + math.sin(ang) * spd * age,
            )
            p0 = (
                origin[0] + math.cos(ang) * spd * max(0.0, age - 0.045),
                max(0.05, origin[1] + vy0 * max(0.0, age - 0.045) - 4.9 * max(0.0, age - 0.045) ** 2),
                origin[2] + math.sin(ang) * spd * max(0.0, age - 0.045),
            )
            col = (255, 232, 148) if age < 0.14 else (246, 134, 48)
            _draw_tracer_ribbon(r, p0, p1, col=col, width=0.016)


def _draw_crosshair_916(dst: pygame.Surface, *, gap: int = 14, hit_age: float = 9.0, kill: bool = False):
    cx, cy = dst.get_width() // 2, dst.get_height() // 2
    arm = 12
    for a, b in (
        ((cx - gap - arm, cy), (cx - gap, cy)),
        ((cx + gap, cy), (cx + gap + arm, cy)),
        ((cx, cy - gap - arm), (cx, cy - gap)),
        ((cx, cy + gap), (cx, cy + gap + arm)),
    ):
        pygame.draw.line(dst, (0, 0, 0), (a[0] + 1, a[1] + 1), (b[0] + 1, b[1] + 1), 4)
        pygame.draw.line(dst, (242, 244, 236), a, b, 2)
    if 0.0 <= hit_age < 0.24:
        k = 1.0 - hit_age / 0.24
        col = (232, 56, 46) if kill else (246, 160, 56)
        r0, r1 = 10, int(22 + 9 * (1.0 - k))
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            pygame.draw.line(dst, (0, 0, 0), (cx + sx * r0 + 1, cy + sy * r0 + 1), (cx + sx * r1 + 1, cy + sy * r1 + 1), 5)
            pygame.draw.line(dst, col, (cx + sx * r0, cy + sy * r0), (cx + sx * r1, cy + sy * r1), 3)


def _draw_pso1_scope_916(dst: pygame.Surface, periph: pygame.Surface, zoomed: pygame.Surface, kick_px: float = 0.0):
    """Crisp native 1080x1920 PSO-1 Soviet sniper scope over defocused peripheral view."""
    w, h = dst.get_size()
    cx, cy = w // 2, h // 2 - 40 + int(round(kick_px))
    rad = 415
    dst.blit(pygame.transform.smoothscale(periph, (w, h)), (0, 0))
    # Dark outer eyepiece vignette
    ov = pygame.Surface((w, h), pygame.SRCALPHA)
    ov.fill((4, 6, 10, 210))
    pygame.draw.circle(ov, (0, 0, 0, 0), (cx, cy), rad)
    # Circular zoomed lens
    z_full = pygame.transform.smoothscale(zoomed, (w, h))
    lens = pygame.Surface((rad * 2, rad * 2), pygame.SRCALPHA)
    lens.blit(z_full, (0, 0), (cx - rad, cy - rad, rad * 2, rad * 2))
    mask = pygame.Surface((rad * 2, rad * 2), pygame.SRCALPHA)
    pygame.draw.circle(mask, (255, 255, 255, 255), (rad, rad), rad)
    lens.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    dst.blit(lens, (cx - rad, cy - rad))
    dst.blit(ov, (0, 0))
    # Crisp PSO-1 illuminated amber chevron reticle
    pygame.draw.circle(dst, (16, 20, 24), (cx, cy), rad + 12, 22)
    pygame.draw.circle(dst, (74, 82, 92), (cx, cy), rad + 2, 3)
    rc = (28, 30, 32)
    pygame.draw.line(dst, rc, (cx - rad + 24, cy), (cx - 26, cy), 3)
    pygame.draw.line(dst, rc, (cx + 26, cy), (cx + rad - 24, cy), 3)
    pygame.draw.line(dst, rc, (cx, cy + 32), (cx, cy + rad - 24), 3)
    # Glowing amber center chevron
    chev = (255, 112, 48)
    pygame.draw.lines(dst, chev, False, [(cx - 16, cy + 16), (cx, cy), (cx + 16, cy + 16)], 4)
    for k in (1, 2, 3):
        yy = cy + k * 36
        pygame.draw.lines(dst, rc, False, [(cx - 9, yy + 9), (cx, yy), (cx + 9, yy + 9)], 2)
    # Rangefinder stadia ticks
    for xoff in range(-180, 181, 36):
        if abs(xoff) > 28:
            pygame.draw.line(dst, rc, (cx + xoff, cy - 8), (cx + xoff, cy + 8), 2)


# ===========================================================================
# 1. SAFEHOUSE 9:16 DIRECTOR (Short #5 — Secret Rotary Phone)
# ===========================================================================
class Safehouse916:
    def __init__(self):
        from ui import menu3d
        self.m3d = menu3d
        # Reset & build native 9:16 portrait GL renderer inside menu3d
        menu3d._S["r"] = None
        menu3d._S["buf"] = None
        menu3d._S["baked"] = False
        menu3d._GL_SIZE = (RW, RH)
        self.r, self.buf = menu3d._ensure_renderer()
        self.r.resize(RW, RH)

    def render(
        self,
        dst: pygame.Surface,
        t_s: float,
        *,
        eye,
        tgt,
        fov: float = 38.0,
        roll: float = 0.0,
        station: str = "phone",
        lamp_on: bool = True,
        lamp_k: float = 1.24,
        phone_ringing: bool = False,
        phone_active: bool = False,
        phone_talking: bool = False,
        crt_mode: str = "",
        crt_rgb=(246.0, 176.0, 68.0),
        biribel_expr: str = "stern",
        biribel_look_cam: bool = False,
        biribel_turned: bool = False,
        bloom: float = 0.30,
    ) -> None:
        m = self.m3d
        m.set_props_state(
            lamp_on=lamp_on,
            phone_ringing=phone_ringing,
            phone_active=phone_active,
            phone_talking=phone_talking,
            crt_mode=crt_mode,
            biribel_expr=biribel_expr,
            biribel_look_cam=biribel_look_cam,
            biribel_turned=biribel_turned,
        )
        t_ms = int(round(t_s * 1000.0))
        self.r.set_camera(eye, tgt, fov, roll=roll)
        m._draw_dynamic_and_fx(self.r, self.buf, t_ms, station, 0, None, crt_rgb, lamp_k)
        post = {
            "bloom": bloom,
            "bloom_knee": 0.72,
            "gamma": 0.94,
            "vignette": 0.28,
            "vig_mode": 2,
            "grain": 0.08,
            "grain_seed": (t_ms // 33) & 0xFFFF,
            "hdr_rolloff": True,
        }
        if hasattr(self.r, "flush_to"):
            self.r.flush_to(dst, post=post)
        else:
            self.r.flush(self.buf)
            pygame.transform.smoothscale(self.buf, dst.get_size(), dst)


# ===========================================================================
# 2. FARM 9:16 DIRECTOR (Short #4 — Dawn 3D Pig Macro + Night Burning Raid)
# ===========================================================================
class Farm916:
    def __init__(self, look: str = "dawn"):
        from cutscenes import m7world3d as W7
        from cutscenes import m7pig3d as PIG
        self.W7 = W7
        self.PIG = PIG
        self.look = look
        self.r = Renderer(RW, RH, fog=W7.LOOKS[look]["fog"],
                          fog_start=W7.LOOKS[look]["fog_start"],
                          fog_end=W7.LOOKS[look]["fog_end"])
        W7.setup(self.r, look)
        if hasattr(self.r, "hdr"):
            self.r.hdr = True
        if hasattr(self.r, "char_pop"):
            self.r.char_pop = 0.35
        self.buf = pygame.Surface((RW, RH))
        if W6.static_scene(self.r, f"shorts_v3_farm_{look}"):
            W7.build_static(self.r, look)
            W6.static_end(self.r)

    def render_pig_macro(self, dst: pygame.Surface, t_s: float, *, closeup: bool = False) -> None:
        """Golden-dawn native 9:16 low-angle macro tracking Bodi's 32-frame 3D pig!"""
        W7, PIG = self.W7, self.PIG
        r = self.r
        tm = int(round(t_s * 1000.0))
        # Pig trots cheerfully along farm dirt yard toward the camera (+x -> -z diagonal!)
        speed = 0.52
        dist = t_s * speed
        pig_yaw = 132.0 + 10.0 * math.sin(t_s * 0.9)
        px = -2.2 + dist * math.cos(math.radians(pig_yaw)) * 0.85
        pz = -5.4 + dist * math.sin(math.radians(pig_yaw)) * 0.85
        # Local +x of pig_pose is forward -> rotate by -pig_yaw around Y to point along heading
        head_x = math.cos(math.radians(38.0))
        head_z = -math.sin(math.radians(38.0))
        px = -2.8 + dist * head_x
        pz = -5.6 + dist * head_z

        if closeup:
            eye = (px + 1.15, 0.56, pz - 0.88)
            tgt = (px + 0.38, 0.38, pz - 0.20)
            fov = 34.0
        else:
            u = smooth(clamp(t_s / 5.0))
            orbit = mix(-28.0, 24.0, u)
            rad = mix(1.95, 1.38, u)
            ang = math.radians(38.0 + orbit)
            eye = (px + math.cos(ang) * rad, mix(0.68, 0.44, u), pz - math.sin(ang) * rad)
            tgt = (px + 0.24, 0.38, pz - 0.16)
            fov = mix(42.0, 35.0, u)

        r.set_camera(eye, tgt, fov, roll=0.0)
        W7.sky(r, r.surface if hasattr(r, "surface") else self.buf, tm, "dawn", seed=71)
        r.begin()
        r.set_sun_shadow((-0.65, -0.55, -0.45), (px, 0.0, pz), half=14.0, k=0.45)
        r.add_static()
        r.set_lights([
            {"pos": (px + 2.4, 2.8, pz - 2.2), "color": (255, 224, 178), "intensity": 0.95, "range": 14.0},
        ], cap=8)

        # Submit animated 32-frame 3D pig!
        frame_i = PIG.walking_frame(dist)
        pm = PIG.pig_pose(frame_i)
        _submit(r, pm, rot=rot_y(38.0), tr=(px, 0.0, pz))

        # Soft ground shadow under pig
        sh = disc_xz(px, pz, 0.46, 0.015, (34, 28, 22), n=12, layer=1)
        _submit(r, sh)

        # Bodi standing warmly in background watching his prized pig!
        bodi_pos = (px - 2.6, 0.0, pz + 2.2)
        bodi_yaw = yaw_to(bodi_pos, (px, 0.0, pz))
        W6.actor(r, "bodi", POSES["stand"], bodi_pos, bodi_yaw, tm, seed=72, amp=0.35, rifle_on=False, expression="grin")

        post = {
            "bloom": 0.18, "bloom_knee": 0.92, "gamma": 0.96,
            "vignette": 0.22, "vig_mode": 2, "grain": 0.06, "grain_seed": (tm // 33) & 0xFFFF,
            "hdr_rolloff": True,
        }
        r.flush_to(dst, post=post)

    def render_farm_burn(self, dst: pygame.Surface, t_s: float, shot_times=(0.15, 0.95, 1.75, 2.55)) -> None:
        """Night burning farmyard shotgun ambush — 100% original 9:16 low-angle staging!"""
        W7 = self.W7
        r = self.r
        tm = int(round(t_s * 1000.0))
        biri_pos = (-0.8, 0.0, -5.8)
        g1_pos = (-3.2 + 0.55 * min(t_s, 1.0), 0.0, -13.5 + 1.2 * min(t_s, 1.0))
        g2_pos = (2.4 - 0.35 * min(t_s, 2.2), 0.0, -15.2 + 0.9 * min(t_s, 2.2))

        rk = _recoil(t_s, shot_times, decay=0.22)
        eye = (biri_pos[0] + 1.15 - 0.25 * smooth(t_s / 3.4), 1.48 + 0.04 * rk, biri_pos[2] + 2.35)
        tgt = (mix(-2.0, 1.2, smooth(clamp((t_s - 0.9) / 1.4))), 1.25 + 0.08 * rk, -13.0)
        r.set_camera(eye, tgt, 44.0 - 2.0 * rk, roll=-1.5 * rk)
        W7.sky(r, r.surface if hasattr(r, "surface") else self.buf, tm, "burn", seed=81)
        r.begin()
        r.add_static()

        # Roaring barn + yard fire clusters
        fl = 0.85 + 0.15 * math.sin(t_s * 14.0)
        lights = [
            {"pos": (-6.0, 3.8, -12.0), "color": (255, 118, 42), "intensity": 2.4 * fl, "range": 28.0},
            {"pos": (5.5, 3.2, -11.0), "color": (255, 102, 36), "intensity": 2.0 * fl, "range": 24.0},
        ]
        if rk > 0.25:
            lights.append({"pos": (biri_pos[0], 1.45, biri_pos[2] - 0.8), "color": (255, 220, 138), "intensity": 3.4 * rk, "range": 14.0})
        r.set_lights(lights, cap=8)

        W7.fire(r, (-6.2, 0.2, -13.0), tm, seed=1, size=2.3)
        W7.fire(r, (6.0, 0.2, -12.5), tm, seed=2, size=1.9)
        W7.fire(r, (-1.8, 0.2, -17.5), tm, seed=3, size=2.1)

        aim_t = g1_pos if t_s < 1.35 else g2_pos
        b_yaw = yaw_to(biri_pos, aim_t)
        b_pose = _aimed_w6(BIRI, POSES["aim"], biri_pos, b_yaw, (aim_t[0], 1.25, aim_t[2]),
                           flags=("shotgun",), recoil_k=rk)
        j = W6.actor(r, BIRI, b_pose, biri_pos, b_yaw, tm, seed=82, amp=0.0, rifle_on=True, flags=("shotgun",), expression="stern")

        # Guards: Guard 1 drops at t=1.0s, Guard 2 returns fire then drops at t=2.6s!
        if t_s < 1.0:
            g1_y = yaw_to(g1_pos, biri_pos)
            g1_p = _aimed_w6(GUARD, _walk_pose(t_s * 1.4), g1_pos, g1_y, (biri_pos[0], 1.3, biri_pos[2]))
            W6.actor(r, GUARD, g1_p, g1_pos, g1_y, tm, seed=83, amp=0.0, rifle_on=True)
        else:
            fk = smooth((t_s - 1.0) / 0.35)
            W6.actor(r, GUARD, blend(POSES["aim"], POSES["dead_back"], fk), g1_pos, yaw_to(g1_pos, biri_pos), tm, seed=83, amp=0.0, rifle_on=False)

        if t_s < 2.6:
            g2_y = yaw_to(g2_pos, biri_pos)
            g2_p = _aimed_w6(GUARD, _walk_pose(t_s * 1.1, 1.2), g2_pos, g2_y, (biri_pos[0], 1.3, biri_pos[2]))
            W6.actor(r, GUARD, g2_p, g2_pos, g2_y, tm, seed=84, amp=0.0, rifle_on=True)
        else:
            fk = smooth((t_s - 2.6) / 0.35)
            W6.actor(r, GUARD, blend(POSES["aim"], POSES["dead_side"], fk), g2_pos, yaw_to(g2_pos, biri_pos), tm, seed=84, amp=0.0, rifle_on=False)

        # Muzzle star & buckshot tracer bursts!
        muz = j.get("muzzle") if isinstance(j, dict) else (biri_pos[0], 1.38, biri_pos[2] - 0.7)
        if rk > 0.2:
            fwd = (aim_t[0] - muz[0], 1.22 - muz[1], aim_t[2] - muz[2])
            _draw_muzzle_star(r, muz, fwd, rk, seed=int(t_s * 30), scale=0.42)
            for p_i in range(4):
                off = ((p_i - 1.5) * 0.14, ((p_i % 2) - 0.5) * 0.10, 0.0)
                _draw_tracer_ribbon(r, muz, (aim_t[0] + off[0], 1.22 + off[1], aim_t[2]), col=(255, 220, 128), width=0.022)
        _draw_sparks_3d(r, (g1_pos[0], 1.25, g1_pos[2]), t_s, (0.17, 0.97), seed=91)
        _draw_sparks_3d(r, (g2_pos[0], 1.25, g2_pos[2]), t_s, (1.77, 2.57), seed=92)

        post = {
            "bloom": 0.36, "bloom_knee": 0.76, "gamma": 0.90,
            "vignette": 0.34, "vig_mode": 2, "grain": 0.12, "grain_seed": (tm // 33) & 0xFFFF,
            "hdr_rolloff": True,
        }
        r.flush_to(dst, post=post)


# ===========================================================================
# 3. ARENA 9:16 DIRECTOR (Short #1 Golden FPS, Short #2 Tech Flex, Short #6 Mobile)
# ===========================================================================
class ArenaStage916:
    def __init__(self, map_name: str, *, backend: str = "gl", size=(RW, RH)):
        self.map_name = map_name
        self.backend = backend
        self.w, self.h = size
        self.rig = _set3d.make_preview_rig(map_name)
        th = dict(self.rig.theme)
        th.update(_SKY_PRESETS.get(map_name, {}))
        self.theme = th
        self.rig.theme = th

        if backend == "software":
            self.r = SoftwareRenderer(self.w, self.h, fog=th["fog"], fog_start=th["fog_start"], fog_end=th["fog_end"])
        else:
            self.r = Renderer(self.w, self.h, fog=th["fog"], fog_start=th["fog_start"], fog_end=th["fog_end"])
        self.r.light = Light(direction=(-0.45, 0.78, -0.42), ambient=th["ambient"],
                             diffuse=th["diffuse"], sky=th["sky_fill"], tint=th["key"])
        if hasattr(self.r, "hdr"):
            self.r.hdr = True
        if hasattr(self.r, "light_albedo"):
            self.r.light_albedo = True
        if hasattr(self.r, "light_gain"):
            self.r.light_gain = 1.72
        self.buf = pygame.Surface((self.w, self.h))
        _set3d.bake_static_preview(self.r, self.rig, f"shorts_v3_{map_name}_{backend}_{self.w}x{self.h}")
        self._last_lights = []

    def begin(self, eye, tgt, fov: float, t_s: float, *, roll: float = 0.0,
              extra_lights=(), fog_on: bool = True, weather: bool = True,
              unlit: bool = False):
        r, th = self.r, self.theme
        tm = int(round(t_s * 1000.0))
        if unlit:
            r.light = Light(direction=(0.0, 1.0, 0.0), ambient=0.88, diffuse=0.14, sky=0.0, tint=(0.68, 0.76, 0.88))
            r.fog_start, r.fog_end = 900.0, 1200.0
        else:
            r.light = Light(direction=(-0.45, 0.78, -0.42), ambient=th["ambient"],
                            diffuse=th["diffuse"], sky=th["sky_fill"], tint=th["key"])
            if fog_on:
                r.fog, r.fog_start, r.fog_end = th["fog"], th["fog_start"], th["fog_end"]
            else:
                r.fog_start, r.fog_end = 500.0, 900.0
        if hasattr(r, "wetness"):
            r.wetness = 0.0 if unlit else float(th.get("wetness", 0.2))
        if hasattr(r, "marble_refl"):
            r.marble_refl = 0.0 if unlit else float(th.get("marble_refl", 0.0))
        if hasattr(r, "char_pop"):
            r.char_pop = 0.0 if unlit else 0.42
        r.set_camera(eye, tgt, fov, roll=roll)
        _set3d.paint_preview_sky(r, self.buf, th, tm)
        r.begin()
        if not unlit:
            r.set_sun_shadow((0.45, -0.78, 0.42), (tgt[0], 0.0, tgt[2]), half=24.0, k=0.52)
        r.add_static()
        if weather and not unlit:
            _set3d.draw_weather(r, self.rig, tm, eye)
        if unlit:
            r.set_lights([], cap=8)
            r.set_pools([], cap=16)
            self._last_lights = []
        else:
            lights, pools = _set3d.preview_lights_and_pools(self.rig, eye, tm)
            all_l = list(extra_lights) + list(lights)
            cap = getattr(r, "light_cap", 16)
            r.set_lights(all_l[:cap], cap=cap)
            r.set_pools(list(pools)[:32], cap=32)
            self._last_lights = all_l[:cap]
        return r

    def place_op(self, look, rig: str, pos, yaw: float, t_s: float, *,
                 aim_target=None, mode="aim", move_speed=0.0, phase=0.0, recoil=0.0, dead_u: float | None = None):
        h = mp3d.hum(look, rig)
        if dead_u is not None:
            p = blend(POSES["aim"], POSES["dead_back"], smooth(dead_u))
            return self.r.add_humanoid(h, p, pos, yaw, rifle_on=(dead_u < 0.25))
        base = POSES["aim"] if mode == "aim" else POSES["ready"]
        if move_speed > 0.1:
            gait = locomotion_pose(move_speed, phase, 0.0)
            base = mask_pose(gait, base)
        p = dict(base)
        if aim_target is not None:
            hy, hp = solve_look((pos[0], pos[1] + 1.52, pos[2]), aim_target, yaw)
            p["head_y"], p["head_p"] = hy, hp
            p = hold_weapon(h, p, pos, yaw, getattr(h, "_weapon", "rifle"), mode=mode, aim=aim_target)
        else:
            p = hold_cached(h, p, getattr(h, "_weapon", "rifle"), mode, key=("sv3", rig, mode))
        if recoil > 0.01:
            p = dict(p)
            p["spine"] = p.get("spine", 0.0) - 5.0 * recoil
            p["rsh_p"] = p.get("rsh_p", 0.0) + 10.0 * recoil
            p["rifle_p"] = p.get("rifle_p", 0.0) - 8.0 * recoil
        return self.r.add_humanoid(h, p, pos, yaw, rifle_on=True)

    def flush(self, dst: pygame.Surface, *, vm_frame=None, t_s: float = 0.0,
              bloom: float = 0.30, use_lut: bool = True, clay_wire: bool = False):
        r = self.r
        tm = int(round(t_s * 1000.0))
        if self.backend == "software" or not hasattr(r, "flush_to"):
            r.flush(self.buf)
            if vm_frame is not None:
                r.begin()
                _fp3d.draw_viewmodel(r, vm_frame, tm, scene_lights=self._last_lights, ambient_tint=self.theme["key"])
                r.flush(self.buf)
            pygame.transform.scale(self.buf, dst.get_size(), dst)
            return

        post = {
            "bloom": float(bloom),
            "bloom_knee": 0.86,
            "dither_step": FX6.DITHER_STEP,
        }
        if use_lut:
            post["lut"] = _play_curve()
            post["lut3d"] = _luts.preset("mp_tactical")
        if vm_frame is not None and hasattr(r, "flush_overlay"):
            r.flush_to(r.surface, resolve=False)
            r.begin()
            _fp3d.draw_viewmodel(r, vm_frame, tm, scene_lights=self._last_lights, ambient_tint=self.theme["key"])
            r.flush_overlay(r.surface, into_fbo=True)
            r.present_to(dst, post=post)
        else:
            r.flush_to(dst, post=post)

        if clay_wire:
            # Clean technical clay/edge-detection wireframe visualization for Pass 1!
            arr = pygame.surfarray.array3d(dst).astype(np.float32)
            luma = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
            gx = np.abs(np.diff(luma, axis=0, prepend=luma[:1, :]))
            gy = np.abs(np.diff(luma, axis=1, prepend=luma[:, :1]))
            edge = np.clip((gx + gy) * 3.2, 0.0, 255.0)
            base = luma * 0.36
            out = np.zeros_like(arr)
            out[:, :, 0] = np.clip(base * 0.45 + edge * 0.32, 0, 255)
            out[:, :, 1] = np.clip(base * 0.72 + edge * 0.92, 0, 255)
            out[:, :, 2] = np.clip(base * 0.95 + edge * 0.82, 0, 255)
            pygame.surfarray.blit_array(dst, out.astype(np.uint8))


def _fpv_frame(ctl: _fpv.FPVController, eye, yaw: float, pitch: float, weapon: str,
               t_s: float, *, ads: float = 0.0, recoil_k: float = 0.0, move: float = 0.0,
               look=LOOK_ARCTIC):
    fwd, rgt, up = fp_basis(yaw, pitch)
    return _fp3d.compute_frame(
        eye, fwd, rgt, up, look, weapon,
        ads=ads, kick=recoil_k, t=t_s, walk_speed=move * 3.0, walk_phase=t_s * 7.2,
        controller=ctl,
    )


# ===========================================================================
# 4. STUDIO 3D MESH TURNTABLE (Short #2 — Spinning .mesh.json Showcase)
# ===========================================================================
class Turntable916:
    def __init__(self):
        self.r = Renderer(RW, RH, fog=(10, 14, 22), fog_start=8.0, fog_end=26.0)
        self.r.light = Light(direction=(-0.35, 0.85, -0.40), ambient=0.46, diffuse=0.82, sky=0.28, tint=(0.95, 0.97, 1.05))
        if hasattr(self.r, "hdr"):
            self.r.hdr = True
        self.buf = pygame.Surface((RW, RH))
        self.meshes: dict[str, tuple[Mesh, int, int, float]] = {}
        self._load_all()

    def _fit(self, m: Mesh, target_span: float, y_center: float = 1.05) -> tuple[Mesh, int, int]:
        xs = [v[0] for v in m.verts]
        ys = [v[1] for v in m.verts]
        zs = [v[2] for v in m.verts]
        cx, cy, cz = 0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys)), 0.5 * (min(zs) + max(zs))
        span = max(1e-4, max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
        sc = target_span / span
        nv = [((v[0] - cx) * sc, (v[1] - cy) * sc + y_center, (v[2] - cz) * sc) for v in m.verts]
        out = Mesh(nv, list(m.faces))
        return out, len(nv), len(out.faces)

    def _load_asset(self, stem: str, span: float) -> tuple[Mesh, int, int]:
        from game.render3d_bridge import load_mesh_asset
        verts, faces = load_mesh_asset(stem)
        m = Mesh()
        m.verts = [tuple(float(c) for c in v) for v in verts]
        m.faces = [(tuple(f[0]), tuple(f[1]), 2, True, False) for f in faces]
        return self._fit(m, span)

    def _load_all(self):
        for key, stem, span in (
            ("ak74", "ak74", 1.55),
            ("k9", "k93d", 1.48),
            ("tractor", "tractor_m7", 1.72),
            ("truck", "truck_m7", 1.78),
        ):
            try:
                m, nv, nf = self._load_asset(stem, span)
                self.meshes[key] = (m, nv, nf, 1.05)
            except Exception:
                pass
        # Gunship fuselage + tail boom + rotors (maru_gunship_parts returns 4 Meshes + info dict)
        try:
            from missions.m8.revenge import chase_set as CS
            parts = CS.maru_gunship_parts()
            gm = Mesh()
            for part_m in parts[:4]:
                if hasattr(part_m, "verts") and part_m.verts:
                    gm.add(part_m)
            m, nv, nf = self._fit(gm, 2.05)
            self.meshes["gunship"] = (m, nv, nf, 1.08)
        except Exception:
            pass
        # Bodi's 3D Pig!
        try:
            from cutscenes import m7pig3d as PIG
            m, nv, nf = self._fit(PIG.pig_pose(8), 1.45)
            self.meshes["pig"] = (m, nv, nf, 1.02)
        except Exception:
            pass

    def render(self, dst: pygame.Surface, t_s: float, key: str) -> tuple[int, int]:
        r = self.r
        tm = int(round(t_s * 1000.0))
        m, nv, nf, yc = self.meshes.get(key) or next(iter(self.meshes.values()))
        eye = (0.0, 1.38, -2.55)
        tgt = (0.0, yc, 0.0)
        r.set_camera(eye, tgt, 42.0, roll=0.0)
        FX6.night_sky(r, r.surface if hasattr(r, "surface") else self.buf, tm, (8, 12, 20), (18, 24, 38), stars=0, moon=False, clouds=0, sodium=None, seed=9, gpu=True)
        r.begin()
        r.set_lights([
            {"pos": (-2.4, 2.8, -1.8), "color": (255, 188, 112), "intensity": 1.65, "range": 10.0},
            {"pos": (2.6, 2.2, 1.4), "color": (108, 196, 255), "intensity": 1.45, "range": 10.0},
            {"pos": (0.0, 0.6, -2.2), "color": (248, 242, 232), "intensity": 0.90, "range": 8.0},
        ], cap=8)
        # Sleek studio pedestal disc & ring
        ped = disc_xz(0.0, 0.0, 1.05, 0.255, (24, 28, 36), n=24, layer=1)
        ring = disc_xz(0.0, 0.0, 1.12, 0.24, (246, 152, 52), n=24, layer=0)
        _submit(r, ring)
        _submit(r, ped)
        # Rotate mesh smoothly on pedestal
        rot = m_mul(rot_y(t_s * 125.0 + 25.0), rot_x(8.0 * math.sin(t_s * 2.1)))
        # Center rotation around (0, yc, 0)
        wv = [v_add(m_apply(rot, (v[0], v[1] - yc, v[2])), (0.0, yc + 0.04 * math.sin(t_s * 3.5), 0.0)) for v in m.verts]
        r.add_dynamic(wv, _dyn_faces(m))
        post = {"bloom": 0.34, "bloom_knee": 0.78, "gamma": 0.95, "vignette": 0.32, "vig_mode": 2, "grain": 0.05, "grain_seed": (tm // 33) & 0xFFFF, "hdr_rolloff": True}
        r.flush_to(dst, post=post)
        return nv, nf


# ===========================================================================
# 5. CAMPAIGN 9:16 SETPIECE DIRECTOR (Train, Palace, Gunship, Sniper, Highway, Noir)
# ===========================================================================
class Campaign916:
    """Lazy-cached bespoke native 9:16 campaign setpieces (zero trailer recycling)."""

    def __init__(self):
        self._cache: dict = {}
        self._fpv_ctl = _fpv.FPVController()

    def _mansion(self):
        if "mansion" not in self._cache:
            from missions.m8.duty import mansion_set as MS
            self._cache["MS"] = MS
        return self._cache["MS"]

    def _flight(self):
        if "flight" not in self._cache:
            from missions.m8.duty import flight_set as FS
            from missions.m8.duty import flight_fx as FFX
            from missions.m8.revenge import chase_set as CS
            self._cache["flight"] = (FS, FFX, CS)
        return self._cache["flight"]

    def _chase(self):
        if "chase" not in self._cache:
            from missions.m8.revenge import chase_set as CS
            from missions.m8.revenge import chase3d as C3
            self._cache["chase"] = (CS, C3)
        return self._cache["chase"]

    def _s3(self):
        if "s3" not in self._cache:
            from missions.m8.revenge import set3d as S3
            self._cache["s3"] = S3
        return self._cache["s3"]

    def _ridge(self):
        if "ridge" not in self._cache:
            from cutscenes import m8duty_sets as DS
            from missions.m8.revenge import chase_set as CS
            self._cache["ridge"] = (DS, CS)
        return self._cache["ridge"]

    # --- A. PALACE VERTICAL CRANE SHOT (Short #1 Bar 4..5) ---
    def palace_crane(self, dst: pygame.Surface, t_s: float) -> None:
        MS = self._mansion()
        tm = int(round(t_s * 1000.0))
        u = smooth(clamp(t_s / 2.4))
        shots = (0.35, 0.65, 1.05, 1.45, 1.85)
        rk = _recoil(t_s, shots)
        # Dramatic vertical crane sweep looking UP at marble columns, golden doors & Biribel in clear open center!
        bpos = (0.3 + 0.5 * u, 0.0, -7.4 + 1.6 * u)
        gpos = (2.4 - 0.3 * u, 0.0, -3.2)
        eye = (mix(2.6, 1.4, u), mix(1.22, 2.55, u), mix(-10.8, -9.0, u))
        tgt = (mix(1.1, 1.2, u), mix(1.85, 2.25, u), mix(-4.4, -3.0, u))

        r = MS.renderer()[0]
        r.resize(RW, RH)
        lights = list(MS.house_lights())
        if rk > 0.2:
            lights.insert(0, {"pos": (bpos[0], 1.5, bpos[2] + 0.7), "color": (255, 212, 128), "intensity": 3.0 * rk, "range": 14.0})
        r = MS.frame(eye, tgt, 44.0, lights=lights, t=tm, size=(RW, RH))
        MS.draw_dynamic_props(r, tm)
        byaw = yaw_to(bpos, gpos)
        bp = _aimed_w6(BIRI, _walk_pose(u * 4.2), bpos, byaw, (gpos[0], 1.35, gpos[2]), flags=("os12",), recoil_k=rk)
        j = W6.actor(r, BIRI, bp, bpos, byaw, tm, seed=101, amp=0.0, rifle_on=True, flags=("os12",))
        gyaw = yaw_to(gpos, bpos)
        if t_s < 1.55:
            gp = _aimed_w6(GUARD, POSES["aim"], gpos, gyaw, (bpos[0], 1.3, bpos[2]))
            W6.actor(r, GUARD, gp, gpos, gyaw, tm, seed=102, amp=0.0, rifle_on=True)
        else:
            W6.actor(r, GUARD, blend(POSES["aim"], POSES["dead_back"], smooth((t_s - 1.55) / 0.35)), gpos, gyaw, tm, seed=102, amp=0.0, rifle_on=False)
        muz = j.get("muzzle") if isinstance(j, dict) else (bpos[0], 1.4, bpos[2] + 0.6)
        if rk > 0.2:
            _draw_muzzle_star(r, muz, (gpos[0] - muz[0], 1.3 - muz[1], gpos[2] - muz[2]), rk, seed=int(t_s * 60), scale=0.34)
            _draw_tracer_ribbon(r, muz, (gpos[0], 1.35, gpos[2]), col=(255, 224, 134), width=0.028)
        _draw_sparks_3d(r, (gpos[0], 1.3, gpos[2]), t_s, (0.37, 1.07, 1.47), seed=103)
        MS.present(r, dst)

    # --- B. CARPATHIAN GUNSHIP EXTERIOR PASS (Short #1 Bar 5..6) ---
    def gunship_exterior(self, dst: pygame.Surface, t_s: float) -> None:
        FS, FFX, CS = self._flight()
        tm = int(round(t_s * 1000.0))
        u = clamp(t_s / 2.4)
        z_h = 340.0 + t_s * 24.0
        hx = FS.corridor_x(z_h) + 2.0
        hy = FS.surface_y(hx, z_h) + 19.5
        hyaw = FS.corridor_yaw(z_h)
        hroll = 14.0 * math.sin(t_s * 1.4)

        eye = (hx + mix(-11.5, -8.2, u), hy + mix(2.6, -1.8, u), z_h + mix(12.5, 9.2, u))
        tgt = (hx, hy - 0.4, z_h)
        r = FS.frame(eye, tgt, 44.0, t=tm, size=(RW, RH), lights=[
            {"pos": (hx - 4.0, hy + 4.0, z_h + 4.0), "color": (196, 220, 255), "intensity": 1.3, "range": 38.0},
            {"pos": (hx + 2.0, hy - 1.5, z_h + 3.0), "color": (255, 186, 102), "intensity": 1.4, "range": 28.0},
        ])
        FS.draw_horizon_ring(r, (hx, hy, z_h))
        FS.draw_corridor_fx(r, (hx, hy, z_h), tm)
        CS.put_maru_gunship(r, (hx, hy, z_h), hyaw, -4.0, -hroll,
                            (t_s * 1440.0) % 360.0, (t_s * 2400.0) % 360.0)
        # Tracer stream plunging from open cabin door into snow ridge!
        if (int(t_s * 12) % 2) == 0:
            p0 = (hx + 1.2, hy - 0.3, z_h + 0.6)
            p1 = (hx + 8.5, hy - 17.0, z_h + 24.0)
            _draw_tracer_ribbon(r, p0, p1, col=(255, 206, 98), width=0.08)
            _draw_muzzle_star(r, p0, (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]), 0.9, seed=int(t_s * 50), scale=0.45)
        W6.snow3d(r, tm, seed=201, n=95, spread=20.0, height=14.0, speed=2.4)
        FS.present(r, dst)

    # --- C. GUNSHIP INTERIOR DOOR-GUNNER FPV (Short #3 CH 05) ---
    def gunship_door_gunner(self, dst: pygame.Surface, t_s: float) -> None:
        FS, FFX, CS = self._flight()
        tm = int(round(t_s * 1000.0))
        z_h = 520.0 + t_s * 22.0
        hx = FS.corridor_x(z_h)
        hy = FS.surface_y(hx, z_h) + 19.0
        hyaw = FS.corridor_yaw(z_h)
        hroll = 8.0 * math.sin(t_s * 1.9)
        shots = [0.22 + k * 0.13 for k in range(12)]
        rk = _recoil(t_s, shots, decay=0.10)
        # Eye inside doorway looking down gunmetal LMG onto glowing snow valley
        aim_yaw = hyaw + 68.0 + 14.0 * math.sin(t_s * 1.6)
        aim_pitch = -15.0 + 2.5 * math.cos(t_s * 2.1) + 1.8 * rk
        fwd, _rgt, _up = fp_basis(aim_yaw, aim_pitch)
        eye = (hx + 0.95, hy + 1.62, z_h)
        tgt = (eye[0] + fwd[0] * 30.0, eye[1] + fwd[1] * 30.0, eye[2] + fwd[2] * 30.0)
        r = FS.frame(eye, tgt, 48.0, t=tm, size=(RW, RH), lights=[
            {"pos": (eye[0] + fwd[0] * 1.5, eye[1] + 0.2, eye[2] + fwd[2] * 1.5),
             "color": (255, 198, 108), "intensity": 2.4 * rk if rk > 0.2 else 0.35, "range": 12.0},
        ])
        FS.draw_horizon_ring(r, (hx, hy, z_h))
        FS.draw_corridor_fx(r, (hx, hy, z_h), tm)
        # Draw tactical LMG mounted in lower foreground pointing along aim vector
        try:
            from game.render3d_bridge import load_mesh_asset
            verts, faces = load_mesh_asset("tactical_lmg")
            raw = Mesh([tuple(float(c) for c in v) for v in verts], [(tuple(f[0]), tuple(f[1]), 2, True, False) for f in faces])
            lmg = FFX.tactical_lmg_mesh(raw)
        except Exception:
            lmg = CS.lmg_body()
        gun_pos = (eye[0] + fwd[0] * 0.62, eye[1] + fwd[1] * 0.62 - 0.20, eye[2] + fwd[2] * 0.62)
        rot_g = m_mul(rot_y(aim_yaw), rot_x(-aim_pitch))
        _submit(r, lmg, rot=rot_g, tr=gun_pos)
        muz = (gun_pos[0] + fwd[0] * 0.65, gun_pos[1] + fwd[1] * 0.65 + 0.04, gun_pos[2] + fwd[2] * 0.65)
        if rk > 0.25:
            _draw_muzzle_star(r, muz, fwd, rk, seed=int(t_s * 60), scale=0.38)
            _draw_tracer_ribbon(r, muz, (eye[0] + fwd[0] * 55.0, eye[1] + fwd[1] * 55.0, eye[2] + fwd[2] * 55.0),
                                col=(255, 214, 110), width=0.07)
        W6.snow3d(r, tm, seed=205, n=80, spread=18.0, height=12.0, speed=2.6)
        FS.present(r, dst)
        _draw_crosshair_916(dst, gap=16 + int(8 * rk))

    # --- D. ROUTE 12 SNIPER SCOPE 9:16 (Short #3 CH 02) ---
    def sniper_scope(self, dst: pygame.Surface, t_s: float, fire_t: float = 1.25) -> None:
        DS, CS = self._ridge()
        tm = int(round(t_s * 1000.0))
        pad = (CS.road_x(2300.0) + 70.0, 0.0, 2300.0)
        eye = (pad[0] - 40.0, 12.2, pad[2] - 26.0)
        u = clamp(t_s / 1.9)
        sway = 1.0 - smooth(clamp(t_s / 1.05))
        gx = pad[0] - 0.8 + 0.65 * min(t_s, fire_t)
        gz = pad[2] - 1.0 + 0.25 * min(t_s, fire_t)
        tgt = (gx + math.cos(t_s * 2.1) * 0.55 * sway, 1.38 + math.sin(t_s * 2.7) * 0.42 * sway, gz)
        lights = [
            {"pos": (pad[0] - 8.0, 10.0, pad[2] - 10.0), "color": (176, 210, 255), "intensity": 0.72, "range": 48.0},
            {"pos": (pad[0] + 6.5, 5.5, pad[2] + 3.0), "color": (255, 198, 132), "intensity": 0.65, "range": 36.0},
        ]
        pools = [{"pos": (pad[0], 0.4, pad[2] - 1.0), "range": 18.0, "color": (188, 206, 234), "intensity": 0.74}]

        def _actors(r):
            if t_s < fire_t + 0.04:
                W6.actor(r, GUARD, _walk_pose(t_s * 1.1), (gx, 0.0, gz), 210.0, tm, seed=301, amp=0.1, rifle_on=True)
            else:
                fk = smooth((t_s - fire_t - 0.04) / 0.30)
                W6.actor(r, GUARD, blend(POSES["aim"], POSES["dead_back"], fk), (gx, 0.0, gz), 210.0, tm, seed=301, amp=0.0, rifle_on=False)
                _draw_sparks_3d(r, (gx, 1.35, gz), t_s, (fire_t + 0.03,), seed=302, n=10)
            W6.actor(r, GUARD, POSES["ready"], (pad[0] + 3.2, 0.0, pad[2] - 3.6), 245.0, tm, seed=303, amp=0.15, rifle_on=True)
            W6.snow3d(r, tm, seed=304, n=75, spread=18.0, height=12.0, speed=1.3)

        # Peripheral blurred pass
        p_sm = pygame.Surface((135, 240))
        rp = DS.ridge_frame(pad, eye, tgt, 42.0, t=tm, size=(135, 240), lights=lights, pools=pools)
        _actors(rp)
        rp.flush(p_sm)
        p_sm.fill((112, 128, 154), special_flags=pygame.BLEND_RGB_MULT)

        # Zoomed scope pass
        z_surf = pygame.Surface((RW, RH))
        zfov = mix(10.5, 6.4, smooth(clamp(t_s / 1.1)))
        rs = DS.ridge_frame(pad, eye, tgt, zfov, t=tm, size=(RW, RH), lights=lights, pools=pools)
        _actors(rs)
        DS.ridge_present(rs, z_surf)

        kick = -85.0 * math.exp(-(t_s - fire_t) / 0.09) if t_s >= fire_t else 0.0
        _draw_pso1_scope_916(dst, p_sm, z_surf, kick_px=kick)

    # --- E. HIGHWAY FLATBED TURRET CHASE (Short #3 CH 07) ---
    def highway_turret(self, dst: pygame.Surface, t_s: float) -> None:
        CS, C3 = self._chase()
        tm = int(round(t_s * 1000.0))
        tz = 920.0 + t_s * 26.0
        tx = CS.road_x(tz)
        ty = CS.surface_y(tx, tz)
        tyaw = CS.road_yaw(tz)
        shots = [0.12 + k * 0.12 for k in range(15)]
        rk = _recoil(t_s, shots, decay=0.09)

        # Pursuing police jeep swerving behind in rain!
        jz = tz - 17.5 + 2.2 * math.sin(t_s * 2.1)
        jx = CS.road_x(jz) + 2.1 * math.sin(t_s * 1.8)
        jy = CS.surface_y(jx, jz)
        eye = (tx + 0.15 * math.sin(t_s * 8.0), ty + 2.25 + 0.04 * math.sin(t_s * 15.0), tz - 3.6)
        tgt = (jx, jy + 1.05 + 0.08 * rk, jz)

        r = Renderer(RW, RH, fog=(14, 18, 28), fog_start=26.0, fog_end=150.0) if "chase_r" not in self._cache else self._cache["chase_r"]
        self._cache["chase_r"] = r
        r.light = Light(direction=(-0.3, 0.7, -0.4), ambient=0.38, diffuse=0.62, sky=0.22, tint=(0.76, 0.84, 1.0))
        if hasattr(r, "hdr"):
            r.hdr = True
        r.set_camera(eye, tgt, 46.0, roll=1.8 * math.sin(t_s * 4.5))
        FX6.night_sky(r, r.surface, tm, (6, 9, 18), (22, 28, 44), stars=40, moon=False, clouds=0, sodium=(46, 36, 28), seed=401, gpu=True)
        r.begin()

        # Road corridor & roadside silhouettes built around tz
        road_m = Mesh()
        for dz in range(-40, 25, 4):
            z0, z1 = tz + dz, tz + dz + 4.0
            x0, x1 = CS.road_x(z0), CS.road_x(z1)
            y0, y1 = CS.surface_y(x0, z0), CS.surface_y(x1, z1)
            road_m.face([(x0 - 5.5, y0, z0), (x0 + 5.5, y0, z0), (x1 + 5.5, y1, z1), (x1 - 5.5, y1, z1)],
                        (38, 42, 48), layer=0, double=True)
            road_m.face([(x0 - 24.0, y0 - 0.1, z0), (x0 - 5.5, y0, z0), (x1 - 5.5, y1, z1), (x1 - 24.0, y1 - 0.1, z1)],
                        (24, 30, 26), layer=0, double=True)
            road_m.face([(x0 + 5.5, y0, z0), (x0 + 24.0, y0 - 0.1, z0), (x1 + 24.0, y1 - 0.1, z1), (x1 + 5.5, y1, z1)],
                        (24, 30, 26), layer=0, double=True)
            if (int(z0 // 4) % 2) == 0:
                road_m.face([(x0 - 0.12, y0 + 0.02, z0), (x0 + 0.12, y0 + 0.02, z0),
                             (x1 + 0.12, y1 + 0.02, z1), (x1 - 0.12, y1 + 0.02, z1)],
                            (210, 196, 128), layer=1, double=True, emissive=True)
        _submit(r, road_m)

        strobe_blue = ((tm // 140) % 2) == 0
        s_col = (72, 138, 255) if strobe_blue else (255, 58, 48)
        r.set_lights([
            {"pos": (jx, jy + 2.2, jz), "color": s_col, "intensity": 2.6, "range": 22.0},
            {"pos": (jx, jy + 1.1, jz + 2.6), "color": (255, 240, 200), "intensity": 2.2, "range": 24.0},
            {"pos": (eye[0], eye[1] - 0.2, eye[2] - 1.2), "color": (255, 212, 122), "intensity": 3.0 * rk if rk > 0.2 else 0.2, "range": 14.0},
        ], cap=8)

        CS.put_wheeled(r, "jeep", (jx, jy, jz), yaw=tyaw, odo=tz)
        CS.put_jeep_beacon(r, (jx, jy, jz), yaw=tyaw, blue=strobe_blue)
        # Pintle LMG barrel in foreground firing tracers at pursuing jeep!
        fwd = (tgt[0] - eye[0], tgt[1] - eye[1], tgt[2] - eye[2])
        d = math.sqrt(fwd[0] ** 2 + fwd[1] ** 2 + fwd[2] ** 2) or 1.0
        fn = (fwd[0] / d, fwd[1] / d, fwd[2] / d)
        ay = math.degrees(math.atan2(fn[0], fn[2]))
        ap = math.degrees(math.asin(clamp(fn[1], -0.95, 0.95)))
        lmg = CS.lmg_body()
        gpos = (eye[0] + fn[0] * 0.72, eye[1] + fn[1] * 0.72 - 0.22, eye[2] + fn[2] * 0.72)
        _submit(r, lmg, rot=m_mul(rot_y(ay), rot_x(-ap)), tr=gpos)
        muz = (gpos[0] + fn[0] * 0.65, gpos[1] + fn[1] * 0.65 + 0.03, gpos[2] + fn[2] * 0.65)
        if rk > 0.22:
            _draw_muzzle_star(r, muz, fn, rk, seed=int(t_s * 60), scale=0.38)
            _draw_tracer_ribbon(r, muz, (jx + math.sin(t_s * 17) * 0.35, jy + 1.0, jz), col=(255, 216, 114), width=0.05)
        _draw_sparks_3d(r, (jx, jy + 1.15, jz + 1.5), t_s, shots, seed=409, n=7)
        W6.snow3d(r, tm, seed=410, n=70, spread=16.0, height=10.0, speed=3.2)
        post = {"bloom": 0.38, "bloom_knee": 0.76, "gamma": 0.92, "vignette": 0.32, "vig_mode": 2, "grain": 0.10, "grain_seed": (tm // 33) & 0xFFFF, "hdr_rolloff": True}
        r.flush_to(dst, post=post)
        _draw_crosshair_916(dst, gap=14 + int(8 * rk))

    # --- F. NIGHT NOIR CHECKPOINT OPENER (Short #4 Act I — Dead-Serious Spy) ---
    def noir_checkpoint(self, dst: pygame.Surface, t_s: float, *, profile: bool = False) -> None:
        S3 = self._s3()
        tm = int(round(t_s * 1000.0))
        r = S3.renderer()[0]
        r.resize(RW, RH)
        bpos = (-1.5, 0.0, -4.5)
        u = smooth(clamp(t_s / 2.6))
        if not profile:
            # Slow ominous low-angle push-in facing Biribel's stern 3/4 silhouette under cold sodium lamp!
            eye = (bpos[0] + mix(-1.25, -0.75, u), mix(1.18, 1.44, u), bpos[2] - mix(2.95, 1.95, u))
            tgt = (bpos[0], 1.42, bpos[2])
            fov = 36.0
        else:
            # Dramatic close-up 3/4 face & shoulder profile aiming rifle into foggy night
            eye = (bpos[0] + 1.15, 1.50, bpos[2] - mix(1.45, 1.05, u))
            tgt = (bpos[0] - 0.08, 1.44, bpos[2] + 0.1)
            fov = 33.0
        r.set_camera(eye, tgt, fov, roll=0.0)
        r.fog, r.fog_start, r.fog_end = (14, 19, 30), 8.0, 72.0
        r.light = Light(direction=(-0.4, 0.7, -0.4), ambient=0.30, diffuse=0.46, sky=0.16, tint=(0.72, 0.82, 1.0))
        FX6.night_sky(r, r.surface, tm, (5, 8, 16), (18, 25, 42), stars=45, moon=False, clouds=0, sodium=(64, 42, 24), seed=501, gpu=True)
        r.begin()
        r.add_static()
        fl = 0.92 + 0.08 * math.sin(t_s * 13.0)
        r.set_lights([
            {"pos": (bpos[0] - 1.8, 3.6, bpos[2] - 2.4), "color": (255, 178, 92), "intensity": 2.1 * fl, "range": 18.0},
            {"pos": (bpos[0] + 2.6, 2.2, bpos[2] + 2.8), "color": (124, 178, 255), "intensity": 1.65, "range": 22.0},
        ], cap=8)
        aim_pt = (bpos[0] + 2.8, 1.42, bpos[2] - 8.0) if profile else (bpos[0] - 0.8, 1.40, bpos[2] - 9.0)
        byaw = 152.0 if profile else 192.0
        bp = _aimed_w6("biribel", POSES["aim"] if profile else POSES["ready"], bpos, byaw, aim_pt, mode="aim" if profile else "ready", flags=("os12",))
        W6.actor(r, "biribel", bp, bpos, byaw, tm, seed=502, amp=0.12, rifle_on=True, flags=("os12",), expression="stern")
        W6.snow3d(r, tm, seed=503, n=85, spread=16.0, height=12.0, speed=1.4)
        post = {"bloom": 0.30, "bloom_knee": 0.78, "gamma": 0.88, "vignette": 0.44, "vig_mode": 2, "grain": 0.14, "grain_seed": (tm // 33) & 0xFFFF, "hdr_rolloff": True}
        r.flush_to(dst, post=post)


# ===========================================================================
# HIGH-LEVEL CHOREOGRAPHED 9:16 ARENA SHOTS (Used by Shorts 1, 2, 3, 6)
# ===========================================================================
_ARENA_CACHE: dict[tuple, ArenaStage916] = {}
_FPV_CTL_CACHE: dict[str, _fpv.FPVController] = {}


def get_arena(map_name: str, backend: str = "gl", size=(RW, RH)) -> ArenaStage916:
    k = (map_name, backend, size)
    st = _ARENA_CACHE.get(k)
    if st is None:
        st = _ARENA_CACHE[k] = ArenaStage916(map_name, backend=backend, size=size)
    return st


def _ctl(k: str) -> _fpv.FPVController:
    c = _FPV_CTL_CACHE.get(k)
    if c is None:
        c = _FPV_CTL_CACHE[k] = _fpv.FPVController()
    return c


def render_marble_pass(dst: pygame.Surface, t_s: float, pass_idx: int) -> None:
    """Short #2 Opening: Live 4-stage engine pass reveal in Marble Hall Palace."""
    st = get_arena("marble")
    # Verified clear Marble Hall plaza: x=24.0, z=-22.4..-30.4
    cx, cz = 24.0, -26.2
    ang = math.radians(-22.0 + t_s * 14.0)
    eye = (cx + math.sin(ang) * 4.4, 1.72 + 0.14 * math.sin(t_s * 1.1), cz - math.cos(ang) * 4.4)
    tgt = (cx, 1.32, cz + 0.8)
    unlit = (pass_idx == 0)
    fog_on = (pass_idx >= 2)
    weather = (pass_idx >= 2)
    bloom = 0.36 if pass_idx >= 3 else 0.0
    use_lut = (pass_idx >= 3)

    r = st.begin(eye, tgt, 42.0, t_s, fog_on=fog_on, weather=weather, unlit=unlit)
    op1 = (cx - 1.1, 0.0, cz - 0.8)
    op2 = (cx + 1.1, 0.0, cz + 2.4)
    st.place_op(LOOK_NOIR, "os12", op1, yaw_to(op1, op2), t_s, aim_target=(op2[0], 1.35, op2[2]), mode="aim")
    st.place_op(LOOK_PARADE, "k9", op2, yaw_to(op2, op1), t_s, aim_target=(op1[0], 1.35, op1[2]), mode="aim")
    if pass_idx >= 2:
        _draw_tracer_ribbon(r, (op1[0] + 0.25, 1.38, op1[2] + 0.3), (op2[0], 1.36, op2[2]), col=(255, 224, 134), width=0.026)
    st.flush(dst, t_s=t_s, bloom=bloom, use_lut=use_lut, clay_wire=(pass_idx == 0))


def render_arctic_tps_fps(dst: pygame.Surface, t_s: float) -> None:
    """Short #2 Bar 2..4: Live TPS -> [V] -> FPS iron-sight snap & burst kill in Arctic North Customs."""
    st = get_arena("north_customs")
    # Verified clear plaza: x=44.8, z=-12.8..-20.8
    switch_t = 1.85
    shots = (2.15, 2.33, 2.51, 2.75)
    kill_t = 2.77
    rk = _recoil(t_s, shots, decay=0.14)

    p_pos = (43.6 + 0.75 * min(t_s, switch_t), 0.0, -20.2 + 0.65 * min(t_s, switch_t))
    e_pos = (45.8 - 0.55 * min(t_s, kill_t), 0.0, -13.2 - 0.25 * min(t_s, kill_t))
    eyaw = yaw_to(p_pos, e_pos)
    epitch = -1.5 + 1.8 * rk

    if t_s < switch_t:
        u = smooth(t_s / switch_t)
        rad = mix(3.2, 1.9, u)
        rad_y = math.radians(eyaw)
        eye = (p_pos[0] - math.sin(rad_y) * rad + math.cos(rad_y) * 0.56, 1.62, p_pos[2] - math.cos(rad_y) * rad - math.sin(rad_y) * 0.56)
        tgt = (e_pos[0], 1.32, e_pos[2])
        r = st.begin(eye, tgt, 44.0, t_s)
        st.place_op(LOOK_ARCTIC, "k9", p_pos, eyaw, t_s, aim_target=(e_pos[0], 1.32, e_pos[2]), move_speed=2.6, phase=t_s * 6.5)
        st.place_op(LOOK_NOIR, "os12", e_pos, yaw_to(e_pos, p_pos), t_s, aim_target=(p_pos[0], 1.35, p_pos[2]), move_speed=2.2, phase=t_s * 6.0)
        st.flush(dst, t_s=t_s, bloom=0.30)
    else:
        lt = t_s - switch_t
        ads = smooth(clamp(lt / 0.22))
        eye = (p_pos[0], 1.54, p_pos[2])
        fwd, _rgt, _up = fp_basis(eyaw, epitch)
        tgt = (eye[0] + fwd[0] * 18.0, eye[1] + fwd[1] * 18.0, eye[2] + fwd[2] * 18.0)
        ex_l = [{"pos": (eye[0] + fwd[0] * 1.0, eye[1] - 0.1, eye[2] + fwd[2] * 1.0), "color": (255, 214, 128), "intensity": 2.6 * rk, "range": 12.0}] if rk > 0.2 else []
        r = st.begin(eye, tgt, mix(46.0, 34.0, ads), t_s, extra_lights=ex_l)
        dead_u = (t_s - kill_t) / 0.34 if t_s >= kill_t else None
        st.place_op(LOOK_NOIR, "os12", e_pos, yaw_to(e_pos, p_pos), t_s, aim_target=(p_pos[0], 1.4, p_pos[2]),
                    move_speed=2.0 if dead_u is None else 0.0, phase=t_s * 6.0, dead_u=dead_u)
        if rk > 0.22:
            muz = (eye[0] + fwd[0] * 0.9, eye[1] + fwd[1] * 0.9 - 0.06, eye[2] + fwd[2] * 0.9)
            _draw_muzzle_star(r, muz, fwd, rk, seed=int(t_s * 60), scale=0.22)
            _draw_tracer_ribbon(r, muz, (e_pos[0], 1.35, e_pos[2]), col=(255, 224, 134), width=0.024)
        _draw_sparks_3d(r, (e_pos[0], 1.38, e_pos[2]), t_s, shots, seed=602)
        vm = _fpv_frame(_ctl("arctic"), eye, eyaw, epitch, "k9", t_s, ads=ads, recoil_k=rk, look=LOOK_ARCTIC)
        st.flush(dst, vm_frame=vm, t_s=t_s, bloom=0.34)
        hit_age = min((t_s - s for s in shots if t_s >= s), default=9.0)
        _draw_crosshair_916(dst, gap=12 + int(8 * rk), hit_age=hit_age, kill=(t_s >= kill_t))


def render_yard_dual_backend(dst_gl: pygame.Surface, dst_sw: pygame.Surface, t_s: float) -> None:
    """Short #2 Bar 4..6: Frame-identical OpenGL 3.3 vs Pure CPU SoftwareRenderer snow shootout!"""
    # Verified clear Border Yard plaza: x=22.4, z=-14.4..-22.4
    shots = (0.35, 0.72, 1.15, 1.68, 2.12, 2.65, 3.05)
    rk = _recoil(t_s, shots, decay=0.16)
    u = clamp(t_s / 3.87)
    p1 = (21.0 + 1.2 * u, 0.0, -21.2 + 1.2 * u)
    p2 = (23.8 - 0.9 * min(u, 0.68), 0.0, -14.8 - 0.6 * min(u, 0.68))
    eye = (mix(19.6, 20.8, u), 1.92 + 0.12 * math.sin(t_s * 1.7), mix(-24.2, -22.2, u))
    tgt = (mix(22.2, 22.8, u), 1.32, mix(-17.8, -16.2, u))

    for backend, dst in (("gl", dst_gl), ("software", dst_sw)):
        st = get_arena("yard", backend=backend)
        ex_l = [{"pos": (p1[0] + 0.5, 1.45, p1[2] + 0.5), "color": (255, 212, 126), "intensity": 2.8 * rk, "range": 14.0}] if rk > 0.2 else []
        r = st.begin(eye, tgt, 44.0, t_s, extra_lights=ex_l)
        j = st.place_op(LOOK_ARCTIC, "os12", p1, yaw_to(p1, p2), t_s, aim_target=(p2[0], 1.35, p2[2]), move_speed=2.2, phase=t_s * 6.0, recoil=rk)
        dead_u = (t_s - 2.68) / 0.35 if t_s >= 2.68 else None
        st.place_op(LOOK_NOIR, "k9", p2, yaw_to(p2, p1), t_s, aim_target=(p1[0], 1.35, p1[2]), move_speed=1.8 if dead_u is None else 0.0, phase=t_s * 5.8, dead_u=dead_u)
        muz = j.get("muzzle") if isinstance(j, dict) else (p1[0] + 0.4, 1.38, p1[2] + 0.4)
        if rk > 0.2:
            _draw_muzzle_star(r, muz, (p2[0] - muz[0], 1.32 - muz[1], p2[2] - muz[2]), rk, seed=int(t_s * 60), scale=0.30)
            _draw_tracer_ribbon(r, muz, (p2[0], 1.35, p2[2]), col=(255, 224, 134), width=0.028)
        _draw_sparks_3d(r, (p2[0], 1.35, p2[2]), t_s, shots, seed=650)
        st.flush(dst, t_s=t_s, bloom=0.34 if backend == "gl" else 0.0)


def render_fallow_golden_fps(dst: pygame.Surface, t_s: float) -> None:
    """Short #1 Bar 6..7: Sunlit Golden-Hour Fallow Yard FPV double-tap kill!"""
    # Verified clear Fallow Yard plaza: x=27.2, z=-8.0..-16.0
    st = get_arena("fallow")
    shots = (0.42, 0.68, 1.18, 1.44, 1.72)
    kill_t = 1.48
    rk = _recoil(t_s, shots, decay=0.14)
    eye = (25.8 + 0.7 * t_s, 1.54, -15.6 + 0.55 * t_s)
    e_pos = (28.2 - 0.55 * min(t_s, kill_t), 0.0, -8.4 - 0.25 * min(t_s, kill_t))
    eyaw = yaw_to(eye, e_pos)
    epitch = -1.6 + 2.2 * rk
    fwd, _, _ = fp_basis(eyaw, epitch)
    tgt = (eye[0] + fwd[0] * 18.0, eye[1] + fwd[1] * 18.0, eye[2] + fwd[2] * 18.0)
    r = st.begin(eye, tgt, 44.0, t_s)
    dead_u = (t_s - kill_t) / 0.35 if t_s >= kill_t else None
    st.place_op(LOOK_RUST, "k9", e_pos, yaw_to(e_pos, eye), t_s, aim_target=eye, move_speed=2.4 if dead_u is None else 0.0, phase=t_s * 6.5, dead_u=dead_u)
    if rk > 0.22:
        muz = (eye[0] + fwd[0] * 0.9, eye[1] + fwd[1] * 0.9 - 0.07, eye[2] + fwd[2] * 0.9)
        _draw_muzzle_star(r, muz, fwd, rk, seed=int(t_s * 60), scale=0.26)
        _draw_tracer_ribbon(r, muz, (e_pos[0], 1.34, e_pos[2]), col=(255, 224, 134), width=0.025)
    _draw_sparks_3d(r, (e_pos[0], 1.35, e_pos[2]), t_s, shots, seed=710)
    vm = _fpv_frame(_ctl("fallow"), eye, eyaw, epitch, "os12", t_s, ads=0.45, recoil_k=rk, move=0.35, look=LOOK_OLIVE)
    st.flush(dst, vm_frame=vm, t_s=t_s, bloom=0.28)
    hit_age = min((t_s - s for s in shots if t_s >= s), default=9.0)
    _draw_crosshair_916(dst, gap=13 + int(7 * rk), hit_age=hit_age, kill=(t_s >= kill_t))


def render_crossfire_shotgun(dst: pygame.Surface, t_s: float) -> None:
    """Short #2 Climax: Warm-Dusk Crossfire FPV Fallow-12 Shotgun Breach!"""
    # Verified clear Crossfire plaza: x=38.4, z=-11.2..-19.2
    st = get_arena("crossfire")
    shots = (0.38, 1.18)
    kill_t = 1.22
    rk = _recoil(t_s, shots, decay=0.24)
    eye = (37.2 + 0.8 * t_s, 1.54, -18.8 + 0.9 * t_s)
    e_pos = (39.4 - 0.3 * min(t_s, kill_t), 0.0, -11.8)
    eyaw = yaw_to(eye, e_pos)
    epitch = -1.6 + 4.2 * rk
    fwd, _, _ = fp_basis(eyaw, epitch)
    tgt = (eye[0] + fwd[0] * 16.0, eye[1] + fwd[1] * 16.0, eye[2] + fwd[2] * 16.0)
    ex_l = [{"pos": (eye[0] + fwd[0] * 1.1, eye[1] - 0.08, eye[2] + fwd[2] * 1.1), "color": (255, 206, 114), "intensity": 3.4 * rk, "range": 14.0}] if rk > 0.2 else []
    r = st.begin(eye, tgt, 46.0 - 2.0 * rk, t_s, extra_lights=ex_l)
    dead_u = (t_s - kill_t) / 0.32 if t_s >= kill_t else None
    st.place_op(LOOK_PARADE, "os12", e_pos, yaw_to(e_pos, eye), t_s, aim_target=eye, move_speed=1.6 if dead_u is None else 0.0, phase=t_s * 6.0, dead_u=dead_u)
    if rk > 0.25:
        muz = (eye[0] + fwd[0] * 0.9, eye[1] + fwd[1] * 0.9 - 0.08, eye[2] + fwd[2] * 0.9)
        _draw_muzzle_star(r, muz, fwd, rk, seed=int(t_s * 60), scale=0.38)
        for p_i in range(4):
            _draw_tracer_ribbon(r, muz, (e_pos[0] + (p_i - 1.5) * 0.14, 1.32 + ((p_i % 2) - 0.5) * 0.12, e_pos[2]), col=(255, 214, 116), width=0.022)
    _draw_sparks_3d(r, (e_pos[0], 1.32, e_pos[2]), t_s, shots, seed=720)
    vm = _fpv_frame(_ctl("crossfire"), eye, eyaw, epitch, "shotgun", t_s, ads=0.25, recoil_k=rk, move=0.45, look=LOOK_RUST)
    st.flush(dst, vm_frame=vm, t_s=t_s, bloom=0.36)
    hit_age = min((t_s - s for s in shots if t_s >= s), default=9.0)
    _draw_crosshair_916(dst, gap=22 + int(10 * rk), hit_age=hit_age, kill=(t_s >= kill_t))


def render_train_corridor(dst: pygame.Surface, t_s: float, *, fpv: bool = False) -> None:
    """Short #1 Bar 3..4 (3rd-person snowy rail sweep) & Short #3 CH 04 (raw First-Person push) in Border Yard!"""
    # Verified clear Border Yard plaza: x=22.4, z=-14.4..-22.4
    st = get_arena("yard")
    shots = (0.28, 0.52, 0.88, 1.12, 1.48, 1.82)
    kill_t = 1.52
    rk = _recoil(t_s, shots, decay=0.14)
    u = clamp(t_s / 2.4)
    bpos = (21.2 + 0.9 * u, 0.0, -21.4 + 1.6 * u)
    gpos = (23.6 - 0.5 * min(u, 0.65), 0.0, -14.6 - 0.4 * min(u, 0.65))
    byaw = yaw_to(bpos, gpos)

    if fpv:
        eye = (bpos[0], 1.54, bpos[2])
        epitch = -1.2 + 2.4 * rk
        fwd, _, _ = fp_basis(byaw, epitch)
        tgt = (eye[0] + fwd[0] * 18.0, eye[1] + fwd[1] * 18.0, eye[2] + fwd[2] * 18.0)
        ex_l = [{"pos": (eye[0] + fwd[0], eye[1], eye[2] + fwd[2]), "color": (255, 214, 128), "intensity": 2.8 * rk, "range": 14.0}] if rk > 0.2 else []
        r = st.begin(eye, tgt, 46.0, t_s, extra_lights=ex_l)
        dead_u = (t_s - kill_t) / 0.34 if t_s >= kill_t else None
        st.place_op(LOOK_NOIR, "k9", gpos, yaw_to(gpos, eye), t_s, aim_target=eye, move_speed=1.8 if dead_u is None else 0.0, phase=t_s * 6.0, dead_u=dead_u)
        if rk > 0.22:
            muz = (eye[0] + fwd[0] * 0.9, eye[1] + fwd[1] * 0.9 - 0.06, eye[2] + fwd[2] * 0.9)
            _draw_muzzle_star(r, muz, fwd, rk, seed=int(t_s * 60), scale=0.28)
            _draw_tracer_ribbon(r, muz, (gpos[0], 1.35, gpos[2]), col=(255, 224, 134), width=0.026)
        _draw_sparks_3d(r, (gpos[0], 1.35, gpos[2]), t_s, shots, seed=810)
        W6.snow3d(r, int(t_s * 1000), seed=811, n=95, spread=16.0, height=12.0, speed=2.2)
        vm = _fpv_frame(_ctl("train_fpv"), eye, byaw, epitch, "k9", t_s, ads=0.65, recoil_k=rk, move=0.45, look=LOOK_ARCTIC)
        st.flush(dst, vm_frame=vm, t_s=t_s, bloom=0.34)
        hit_age = min((t_s - s for s in shots if t_s >= s), default=9.0)
        _draw_crosshair_916(dst, gap=13 + int(7 * rk), hit_age=hit_age, kill=(t_s >= kill_t))
    else:
        eye = (bpos[0] + mix(1.65, 1.05, u), mix(1.26, 1.72, u), bpos[2] - mix(2.4, 2.8, u))
        tgt = (mix(bpos[0], gpos[0], 0.55), 1.34, mix(bpos[2], gpos[2], 0.60))
        ex_l = [{"pos": (bpos[0] + 0.4, 1.5, bpos[2] + 0.5), "color": (255, 214, 128), "intensity": 3.0 * rk, "range": 14.0}] if rk > 0.2 else []
        r = st.begin(eye, tgt, 44.0, t_s, extra_lights=ex_l)
        j = st.place_op(LOOK_ARCTIC, "k9", bpos, byaw, t_s, aim_target=(gpos[0], 1.35, gpos[2]), move_speed=2.6, phase=t_s * 6.5, recoil=rk)
        dead_u = (t_s - kill_t) / 0.34 if t_s >= kill_t else None
        st.place_op(LOOK_NOIR, "os12", gpos, yaw_to(gpos, bpos), t_s, aim_target=(bpos[0], 1.35, bpos[2]), move_speed=2.0 if dead_u is None else 0.0, phase=t_s * 6.0, dead_u=dead_u)
        muz = j.get("muzzle") if isinstance(j, dict) else (bpos[0] + 0.4, 1.38, bpos[2] + 0.4)
        if rk > 0.2:
            _draw_muzzle_star(r, muz, (gpos[0] - muz[0], 1.32 - muz[1], gpos[2] - muz[2]), rk, seed=int(t_s * 60), scale=0.34)
            _draw_tracer_ribbon(r, muz, (gpos[0], 1.35, gpos[2]), col=(255, 224, 134), width=0.030)
        _draw_sparks_3d(r, (gpos[0], 1.35, gpos[2]), t_s, shots, seed=812)
        W6.snow3d(r, int(t_s * 1000), seed=813, n=110, spread=18.0, height=12.0, speed=2.4)
        st.flush(dst, t_s=t_s, bloom=0.36)


_MOBILE_OV = None


def _get_mobile_overlay():
    global _MOBILE_OV
    if _MOBILE_OV is None:
        os.environ["ACA_PLATFORM"] = "mobile"
        from mobile import platform as mp, touch_overlay
        mp.apply_mobile_strings()
        _MOBILE_OV = touch_overlay.overlay()
        _MOBILE_OV.set_state("GAME", combat_ctx={"is_3d": True, "has_molotov": False, "has_brick": False, "can_swap_wep": True})
    return _MOBILE_OV


def render_foundry_pc_mobile(dst_pc: pygame.Surface | None, dst_mob: pygame.Surface | None, t_s: float) -> dict:
    """Short #6: Active rain-slick Foundry 3D firefight on BOTH PC (GL) & Android Preview (wide + TouchOverlay)!"""
    shots = (0.35, 0.62, 0.90, 1.45, 1.72, 2.02, 2.65, 2.95, 3.30, 3.85, 4.15, 4.55)
    kill1_t, kill2_t = 1.75, 4.20
    rk = _recoil(t_s, shots, decay=0.14)
    # Verified clear Foundry plaza: x=35.2, z=-25.6..-33.6
    u = clamp(t_s / 5.2)
    eye = (34.2 + 1.0 * u, 1.54, -33.2 + 1.4 * u)
    e1 = (36.4 - 0.45 * min(t_s, kill1_t), 0.0, -26.4)
    e2 = (34.0 + 0.40 * max(0.0, min(t_s - 1.8, 2.4)), 0.0, -25.4 - 0.4 * max(0.0, min(t_s - 1.8, 2.4)))
    tgt_e = e1 if t_s < 2.1 else e2
    blend_u = smooth(clamp((t_s - 1.95) / 0.35))
    aim_pt = vmix((e1[0], 1.35, e1[2]), (e2[0], 1.35, e2[2]), blend_u)
    eyaw = yaw_to(eye, aim_pt)
    epitch = -1.6 + 2.2 * rk
    fwd, _, _ = fp_basis(eyaw, epitch)
    tgt = (eye[0] + fwd[0] * 18.0, eye[1] + fwd[1] * 18.0, eye[2] + fwd[2] * 18.0)

    def _draw_into(st: ArenaStage916, surf: pygame.Surface, fov: float, bloom: float, is_mob: bool):
        ex_l = [{"pos": (eye[0] + fwd[0], eye[1], eye[2] + fwd[2]), "color": (255, 214, 128), "intensity": 2.8 * rk, "range": 14.0}] if rk > 0.2 else []
        r = st.begin(eye, tgt, fov, t_s, extra_lights=ex_l)
        d1 = (t_s - kill1_t) / 0.34 if t_s >= kill1_t else None
        d2 = (t_s - kill2_t) / 0.34 if t_s >= kill2_t else None
        st.place_op(LOOK_NOIR, "k9", e1, yaw_to(e1, eye), t_s, aim_target=eye, move_speed=2.0 if d1 is None else 0.0, phase=t_s * 6.0, dead_u=d1)
        st.place_op(LOOK_RUST, "os12", e2, yaw_to(e2, eye), t_s, aim_target=eye, move_speed=2.2 if d2 is None else 0.0, phase=t_s * 6.2, dead_u=d2)
        if rk > 0.22:
            muz = (eye[0] + fwd[0] * 0.9, eye[1] + fwd[1] * 0.9 - 0.06, eye[2] + fwd[2] * 0.9)
            _draw_muzzle_star(r, muz, fwd, rk, seed=int(t_s * 60), scale=0.28)
            _draw_tracer_ribbon(r, muz, aim_pt, col=(255, 224, 134), width=0.025)
        _draw_sparks_3d(r, (e1[0], 1.35, e1[2]), t_s, [s for s in shots if s < 2.1], seed=880)
        _draw_sparks_3d(r, (e2[0], 1.35, e2[2]), t_s, [s for s in shots if s >= 2.1], seed=881)
        vm = _fpv_frame(_ctl("foundry_m" if is_mob else "foundry_p"), eye, eyaw, epitch, "os12", t_s, ads=0.45, recoil_k=rk, move=0.35, look=LOOK_OLIVE)
        st.flush(surf, vm_frame=vm, t_s=t_s, bloom=bloom)
        hit_age = min((t_s - s for s in shots if t_s >= s), default=9.0)
        _draw_crosshair_916(surf, gap=13 + int(7 * rk), hit_age=hit_age, kill=((0.0 <= t_s - kill1_t < 0.25) or (0.0 <= t_s - kill2_t < 0.25)))
        if is_mob:
            _get_mobile_overlay().draw(surf)

    if dst_pc is not None:
        st_pc = get_arena("foundry", backend="gl", size=(540, 480))
        _draw_into(st_pc, dst_pc, fov=58.0, bloom=0.34, is_mob=False)
    if dst_mob is not None:
        st_mob = get_arena("foundry", backend="gl", size=(758, 350))
        _draw_into(st_mob, dst_mob, fov=68.0, bloom=0.14, is_mob=True)
    return {
        "sx": 0.65 * math.cos(t_s * 1.4),
        "sy": -0.72,
        "fire": rk > 0.35,
        "ads": True,
    }


# ===========================================================================
# VISUAL PROBE SHEET (Run directly to verify ALL bespoke 9:16 3D stages!)
# ===========================================================================
def run_probe() -> Path:
    from PIL import Image, ImageDraw
    pygame.init()
    pygame.display.set_mode((1, 1))
    s = pygame.Surface((RW, RH))
    s2 = pygame.Surface((RW, RH))
    s_mob = pygame.Surface((1516, 700))

    sh = Safehouse916()
    farm_d = Farm916("dawn")
    farm_b = Farm916("burn")
    tt = Turntable916()
    camp = Campaign916()

    tiles: list[tuple[str, pygame.Surface]] = []

    def _cap(label: str, surf: pygame.Surface = s):
        tiles.append((label, surf.copy()))

    sh.render(s, 1.5, eye=(-0.58, 1.24, 0.72), tgt=(0.06, 0.96, 1.72), fov=36.0, phone_ringing=True, crt_mode="vostral")
    _cap("01_safehouse_2019")
    sh.render(s, 6.2, eye=(-0.38, 1.18, 0.88), tgt=(0.14, 0.98, 1.80), fov=34.0, roll=6.5, lamp_on=False, lamp_k=0.0, crt_mode="666", biribel_expr="surprised", biribel_turned=True)
    _cap("02_safehouse_0666")
    farm_d.render_pig_macro(s, 2.4)
    _cap("03_pig_dawn_916")
    farm_b.render_farm_burn(s, 0.98)
    _cap("04_farm_burn_916")

    render_marble_pass(s, 1.2, 0)
    _cap("05_marble_pass0_wire")
    render_marble_pass(s, 2.4, 3)
    _cap("06_marble_pass3_hdr")
    render_arctic_tps_fps(s, 2.34)
    _cap("07_arctic_fps_kill")
    render_yard_dual_backend(s, s2, 1.70)
    _cap("08_yard_gl_916", s)
    _cap("09_yard_cpu_sw_916", s2)

    tt.render(s, 1.1, "ak74")
    _cap("10_turntable_ak74")
    tt.render(s, 1.8, "gunship")
    _cap("11_turntable_gunship")
    render_fallow_golden_fps(s, 1.45)
    _cap("12_fallow_golden_fps")

    camp.palace_crane(s, 1.1)
    _cap("13_palace_crane_916")
    camp.gunship_exterior(s, 1.2)
    _cap("14_gunship_ext_916")
    camp.sniper_scope(s, 1.24)
    _cap("15_sniper_scope_916")
    camp.highway_turret(s, 1.0)
    _cap("16_highway_turret_916")
    camp.noir_checkpoint(s, 1.4, profile=False)
    _cap("17_noir_opener_916")
    render_train_corridor(s, 1.15, fpv=False)
    _cap("18_train_tps_916")
    camp.gunship_door_gunner(s, 0.9)
    _cap("19_gunship_door_916")
    render_foundry_pc_mobile(None, s_mob, 1.73)
    _cap("20_foundry_mobile", pygame.transform.smoothscale(s_mob, (RW, int(RW * 700 / 1516))))

    tw, th = 270, 480
    cols, rows = 5, 4
    out = Image.new("RGB", (tw * cols, th * rows), (10, 12, 16))
    for i, (lbl, surf) in enumerate(tiles[:20]):
        im = Image.frombytes("RGB", surf.get_size(), pygame.image.tobytes(surf, "RGB")).resize((tw, th), Image.BILINEAR)
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, tw, 24), fill=(0, 0, 0))
        d.text((6, 5), lbl, fill=(252, 206, 98))
        r_i, c_i = divmod(i, cols)
        out.paste(im, (c_i * tw, r_i * th))
    out_path = ROOT / "outputs" / "shorts_pack" / "audit_v3" / "stages_probe.jpg"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out.save(out_path, quality=90)
    print(f"[PROBE OK] {out_path}")
    return out_path


if __name__ == "__main__":
    if "--probe" in sys.argv:
        run_probe()
