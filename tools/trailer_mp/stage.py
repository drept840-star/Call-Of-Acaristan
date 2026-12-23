"""v2 Shared GL 4-Pillar 3D stage host with vibrant atmosphere variety & live SZ-84 LCD.

Upgrades over v1:
  - Breaks "eternal pitch-black night" by giving Fallow Yard a warm golden-hour
    sunset sky + sunlit directional key, Border Rail an overcast winter-dusk
    sky + rim fill, and Marble Hall rich warm chandeliers, plus boosted
    ``char_pop = 0.42`` so tactical operators always read clearly off walls.
  - Projects a REAL dynamic countdown / arming-code readout onto the SZ-84 LCD
    screen in 3D (never frozen on ``00:40``!).
  - Clean 3D muzzle flash (compact emissive star at the gun muzzle, never a
    giant flat yellow cone on an enemy's chest).
"""
from __future__ import annotations

import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ["ACARISTAN_RENDERER"] = "gl"
os.environ["ACA_SHADER_UPGRADE"] = "1"
os.environ.pop("ACA_MP_2D", None)

for _p in (os.path.join(ROOT, "src"), os.path.join(ROOT, "tools"), HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

_SCRATCH = tempfile.mkdtemp(prefix="trailer_mp_v2_")
from core import profile_store as _pf   # noqa: E402
from core import save_system as _sv     # noqa: E402
from core import settings_store as _st  # noqa: E402

_sv.SAVE_FILE = os.path.join(_SCRATCH, "save_data.json")
_st.SAVE_FILE = os.path.join(_SCRATCH, "settings.json")
_pf.PROFILE_FILE = os.path.join(_SCRATCH, "profile.json")

import numpy as np                      # noqa: E402
import pygame                           # noqa: E402

from core import appearance             # noqa: E402
from core.state import STATE            # noqa: E402
from cutscenes import m6fx3d as _fx     # noqa: E402
from engine.anim import locomotion_pose, mask_pose  # noqa: E402
from engine.collision import BoxWorld   # noqa: E402
from engine3d import POSES, Renderer    # noqa: E402
from engine3d.core import Light, m_apply  # noqa: E402
from engine3d.particles import PKIND_DUST, PKIND_SPARK  # noqa: E402
from engine3d.rig import solve_look     # noqa: E402
from game import fpv3d as _fpv          # noqa: E402
from game import grade3d_luts as _luts  # noqa: E402
from game import k9_reload as _k9r      # noqa: E402
from game.topdown3d import K            # noqa: E402
from missions import arena as AR        # noqa: E402
from net import protocol as P           # noqa: E402
from ui import arena_fp3d as _fp3d      # noqa: E402
from ui import arena_set3d as _set3d    # noqa: E402
from ui import defusal_anim3d as _df3d  # noqa: E402
from ui import mp3d                     # noqa: E402
from ui.arena_gore3d import (           # noqa: E402
    DeathBody3D,
    GoreSystem3D,
    submit_body_wounds,
    trace_body_wound,
)
from ui.arena_view3d import _play_curve  # noqa: E402

STATE.quality_3d = 2
STATE.reduced_motion = False
STATE.flash_reduction = False
STATE.shake_scale = 100

RENDER_W, RENDER_H = 1280, 720
RENDER_SIZE = (RENDER_W, RENDER_H)

_STAGES: dict[str, "ArenaStage"] = {}
_GORE_CACHE: dict[str, dict] = {}
_FPV_CTLS: dict[str, _fpv.FPVController] = {}

# Per-map trailer atmosphere boosts (gives real day/sunset/overcast/night variety!)
_TRAILER_SKY_OVERRIDES = {
    "fallow": dict(
        # Golden-hour Romanian countryside sunset!
        sky_top=(46, 72, 118), sky_bot=(214, 132, 74), sky_sodium=(236, 152, 82),
        fog=(96, 68, 52), fog_start=42.0, fog_end=175.0,
        ambient=0.58, diffuse=0.86, sky_fill=0.30, key=(1.10, 0.96, 0.80),
        stars=0, moon=False,
    ),
    "yard": dict(
        # Crisp Eastern-European winter blue-hour / overcast snow (readable silhouettes!)
        sky_top=(32, 48, 76), sky_bot=(86, 108, 138), sky_sodium=(124, 104, 86),
        fog=(52, 66, 86), fog_start=38.0, fog_end=165.0,
        ambient=0.52, diffuse=0.78, sky_fill=0.28, key=(0.94, 0.98, 1.08),
        stars=25, moon=(124.0, 22.0),
    ),
    "crossfire": dict(
        # Warm amber highway dusk
        sky_top=(30, 38, 62), sky_bot=(132, 96, 72), sky_sodium=(164, 106, 56),
        fog=(52, 44, 46), fog_start=38.0, fog_end=165.0,
        ambient=0.46, diffuse=0.78, sky_fill=0.24, key=(1.04, 0.92, 0.82),
        stars=15, moon=False,
    ),
    "marble": dict(
        # Rich warm-lit Ministry palace interior
        ambient=0.50, diffuse=0.76, sky_fill=0.24, key=(1.02, 0.98, 0.92),
    ),
    "north_customs": dict(
        # Cold crisp arctic twilight (deep cobalt sky, never pitch-black void!)
        sky_top=(18, 30, 56), sky_bot=(56, 78, 110), sky_sodium=(110, 82, 54),
        fog=(34, 46, 68), fog_start=44.0, fog_end=185.0,
        ambient=0.46, diffuse=0.74, sky_fill=0.24, key=(0.92, 0.96, 1.08),
    ),
    "press_house": dict(
        # Moody wet blue-amber evening rain (higher contrast + wet pavement shimmer)
        sky_top=(14, 22, 40), sky_bot=(52, 56, 76), sky_sodium=(124, 78, 44),
        fog=(26, 30, 44), fog_start=36.0, fog_end=160.0,
        ambient=0.42, diffuse=0.74, sky_fill=0.22, key=(0.96, 0.94, 1.02),
        wetness=0.68,
    ),
    "foundry": dict(
        # Rain-slick wet neon/sodium courtyard with rich blue twilight sky
        sky_top=(16, 24, 44), sky_bot=(58, 52, 68), sky_sodium=(134, 76, 42),
        fog=(28, 30, 42), fog_start=34.0, fog_end=150.0,
        ambient=0.42, diffuse=0.74, sky_fill=0.22, key=(0.98, 0.94, 1.02),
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
    return (a[0] + (b[0] - a[0]) * u,
            a[1] + (b[1] - a[1]) * u,
            a[2] + (b[2] - a[2]) * u)


def yaw_to(src, dst) -> float:
    return math.degrees(math.atan2(dst[0] - src[0], dst[2] - src[2])) % 360.0


def fp_basis(yaw_deg: float, pitch_deg: float):
    yr = math.radians(yaw_deg)
    pr = math.radians(pitch_deg)
    cp, sp = math.cos(pr), math.sin(pr)
    sy, cy = math.sin(yr), math.cos(yr)
    fwd = (sy * cp, sp, cy * cp)
    rgt = (cy, 0.0, -sy)
    up = (-sy * sp, cp, -cy * sp)
    return fwd, rgt, up


def make_look(pal: str = "pal_olive", head: str = "head_kevlar",
              finish: dict | None = None) -> dict:
    return appearance.normalize({"palette": pal, "head": head, "finish": dict(finish or {})})


LOOK_NOIR_NVG = make_look(
    "pal_noir", "head_heavy_helmet",
    {"os12": "os12_crimson", "k9": "k9_gunmetal", "pistol": "pistol_redline"},
)
LOOK_NOIR_BALA = make_look(
    "pal_noir", "head_balaclava",
    {"os12": "os12_crimson", "k9": "k9_arctic", "pistol": "pistol_redline"},
)
LOOK_ARCTIC_BALA = make_look(
    "pal_arctic", "head_balaclava",
    {"k9": "k9_arctic", "os12": "os12_blued", "shotgun": "shotgun_synthetic"},
)
LOOK_PARADE_BERET = make_look(
    "pal_parade", "head_beret",
    {"os12": "os12_goldleaf", "k9": "k9_gunmetal", "pistol": "pistol_gold"},
)
LOOK_RUST_GOGGLES = make_look(
    "pal_rust", "head_goggles",
    {"os12": "os12_sandpoly", "k9": "k9_olivepoly", "shotgun": "shotgun_standard"},
)
LOOK_JUNGLE_CAP = make_look(
    "pal_jungle", "head_peaked_cap",
    {"os12": "os12_woodland", "k9": "k9_olivepoly"},
)
LOOK_OLIVE_ISSUE = make_look("pal_olive", "head_kevlar")


def _build_box_world(rig) -> BoxWorld:
    boxes = []
    for wr in rig.walls:
        x0, z0 = wr.left * K, -wr.bottom * K
        x1, z1 = wr.right * K, -wr.top * K
        boxes.append((x0, 0.0, z0, x1, AR.WALL_H_3D, z1))
    for cr in AR.build_cover(rig.map_rows):
        x0, z0 = cr.left * K, -cr.bottom * K
        x1, z1 = cr.right * K, -cr.top * K
        boxes.append((x0, 0.0, z0, x1, AR.COVER_H_3D, z1))
    for b6 in AR.prop_boxes_3d(rig.map_name, rig.map_rows):
        boxes.append(b6)
    return BoxWorld(boxes)


class ArenaStage:
    """Cached GL 3D arena set + collision world for one multiplayer map."""

    def __init__(self, map_name: str):
        self.map_name = map_name
        self.rig = _set3d.make_preview_rig(map_name)
        # Apply trailer atmosphere enhancements (golden sunset / crisp winter / brighter dusk)
        th = dict(self.rig.theme)
        th.update(_TRAILER_SKY_OVERRIDES.get(map_name, {}))
        self.theme = th
        self.rig.theme = th
        self.box_world = _build_box_world(self.rig)

        self.r = Renderer(
            RENDER_W, RENDER_H,
            fog=th["fog"], fog_start=th["fog_start"], fog_end=th["fog_end"],
        )
        self.r.light = Light(
            direction=(-0.45, 0.78, -0.42),
            ambient=th["ambient"],
            diffuse=th["diffuse"],
            sky=th["sky_fill"],
            tint=th["key"],
        )
        if hasattr(self.r, "hdr"):
            self.r.hdr = True
        if hasattr(self.r, "light_albedo"):
            self.r.light_albedo = True
        if hasattr(self.r, "light_gain"):
            self.r.light_gain = 1.72
        self.buf = pygame.Surface((RENDER_W, RENDER_H))
        _set3d.bake_static_preview(self.r, self.rig, f"mp_trailer_v2_{map_name}")
        self._last_lights: list[dict] = []

    def begin(
        self,
        eye,
        tgt,
        fov: float,
        t_s: float,
        *,
        roll: float = 0.0,
        extra_lights: list[dict] | tuple = (),
        extra_pools: list[dict] | tuple = (),
        sun_focus=None,
    ):
        r = self.r
        th = self.theme
        tm = int(round(t_s * 1000.0))

        if hasattr(r, "wetness"):
            r.wetness = float(th.get("wetness", 0.2))
        if hasattr(r, "marble_refl"):
            r.marble_refl = float(th.get("marble_refl", 0.0))
        if hasattr(r, "char_pop"):
            r.char_pop = 0.42   # crisp operator rim-light separation off dark walls!
        if hasattr(r, "tex_scale"):
            r.tex_scale = 1.0

        r.set_camera(eye, tgt, fov, roll=roll)
        _set3d.paint_preview_sky(r, self.buf, th, tm)
        r.begin()

        fc = sun_focus if sun_focus is not None else tgt
        r.set_sun_shadow(
            (0.45, -0.78, 0.42),
            (fc[0], 0.0, fc[2]),
            half=26.0,
            k=0.56 if self.map_name != "marble" else 0.34,
        )

        r.add_static()
        _set3d.draw_weather(r, self.rig, tm, eye)

        lights, pools = _set3d.preview_lights_and_pools(self.rig, eye, tm)
        all_lights = list(extra_lights) + list(lights)
        all_pools = list(extra_pools) + list(pools)
        cap = getattr(r, "light_cap", 16)
        r.set_lights(all_lights[:cap], cap=cap)
        r.set_pools(all_pools[:32], cap=32)
        self._last_lights = all_lights[:cap]
        return r

    def flush(
        self,
        out_surf: pygame.Surface,
        *,
        vm_frame: dict | None = None,
        t_s: float = 0.0,
        bloom: float = 0.30,
        bloom_knee: float = 0.88,
        lut_name: str = "mp_tactical",
    ) -> None:
        r = self.r
        tm = int(round(t_s * 1000.0))
        post = {
            "bloom": float(bloom),
            "bloom_knee": float(bloom_knee),
            "lut": _play_curve(),
            "lut3d": _luts.preset(lut_name),
            "dither_step": _fx.DITHER_STEP,
        }
        if hasattr(r, "flush_to"):
            if vm_frame is not None and hasattr(r, "flush_overlay"):
                r.flush_to(r.surface, resolve=False)
                r.begin()
                _fp3d.draw_viewmodel(
                    r, vm_frame, tm,
                    scene_lights=self._last_lights,
                    ambient_tint=self.theme["key"],
                )
                r.flush_overlay(r.surface, into_fbo=True)
                r.present_to(out_surf, post=post)
            else:
                r.flush_to(out_surf, post=post)
        else:
            r.flush(self.buf)
            if vm_frame is not None:
                r.begin()
                _fp3d.draw_viewmodel(
                    r, vm_frame, tm,
                    scene_lights=self._last_lights,
                    ambient_tint=self.theme["key"],
                )
                r.flush(self.buf)
            pygame.transform.scale(self.buf, out_surf.get_size(), out_surf)


def get_stage(map_name: str) -> ArenaStage:
    st = _STAGES.get(map_name)
    if st is None:
        st = _STAGES[map_name] = ArenaStage(map_name)
    return st


def get_fpv_ctl(key: str) -> _fpv.FPVController:
    ctl = _FPV_CTLS.get(key)
    if ctl is None:
        ctl = _FPV_CTLS[key] = _fpv.FPVController()
    return ctl


# ── Live 3D SZ-84 LED 7-Segment Countdown Mesh (never stuck on 00:40!) ─────

# 7-segment bitmaps: a=top, b=tr, c=br, d=bot, e=bl, f=tl, g=mid
_SEG7 = {
    "0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg",
    "5": "acdfg", "6": "acdefg", "7": "abc", "8": "abcdefg", "9": "abcdfg",
    "-": "g", " ": "",
}


def build_lcd_overlay_mesh(text: str, col=(255, 72, 48), bg=(16, 18, 20)):
    """Tiny flat 3D mesh in SZ-84 local space covering the static ``00:40`` LCD with live digits."""
    from engine3d import Mesh
    m = Mesh()
    # Measured SZ-84 LCD recess in bomb local space — slightly oversized backing hides static 00:40 cleanly
    x0, x1 = 0.006, 0.114
    z0, z1 = 0.028, 0.076
    y_bg = 0.1006
    y_fg = 0.1024
    m.face([(x0, y_bg, z0), (x1, y_bg, z0), (x1, y_bg, z1), (x0, y_bg, z1)],
           bg, layer=2, double=True, emissive=False)

    # Render up to 5 characters (e.g. "00:03" or "4471 ") inside the clean inner margin
    chars = list(text[:5].ljust(5))
    mx, mz = 0.009, 0.008
    cw = (x1 - x0 - 2.0 * mx) / 5.0
    ch = z1 - z0 - 2.0 * mz
    th = 0.0024

    def _rect(rx0, rz0, rx1, rz1):
        m.face([(rx0, y_fg, rz0), (rx1, y_fg, rz0), (rx1, y_fg, rz1), (rx0, y_fg, rz1)],
               col, layer=2, double=True, emissive=True)

    for i, ch_c in enumerate(chars):
        cx = x0 + mx + i * cw
        cz = z0 + mz
        w = cw * 0.72
        h = ch
        if ch_c == ":":
            _rect(cx + w * 0.35, cz + h * 0.25, cx + w * 0.65, cz + h * 0.40)
            _rect(cx + w * 0.35, cz + h * 0.62, cx + w * 0.65, cz + h * 0.77)
            continue
        segs = _SEG7.get(ch_c, "")
        if "a" in segs:
            _rect(cx, cz + h - th, cx + w, cz + h)
        if "d" in segs:
            _rect(cx, cz, cx + w, cz + th)
        if "g" in segs:
            _rect(cx, cz + h * 0.5 - th * 0.5, cx + w, cz + h * 0.5 + th * 0.5)
        if "f" in segs:
            _rect(cx, cz + h * 0.5, cx + th, cz + h)
        if "e" in segs:
            _rect(cx, cz, cx + th, cz + h * 0.5)
        if "b" in segs:
            _rect(cx + w - th, cz + h * 0.5, cx + w, cz + h)
        if "c" in segs:
            _rect(cx + w - th, cz, cx + w, cz + h * 0.5)
    return m


def attach_live_lcd_to_fpv(vm_frame: dict, text: str, col=(255, 72, 48)) -> dict:
    """Append the live 3D LCD digit mesh onto the SZ-84 base transform inside ``vm_frame``."""
    parts = list(vm_frame.get("parts") or ())
    if not parts:
        return vm_frame
    # Part 0 of build_fpv_parts is always the SZ-84 case base (mesh, case_org, case_cols, scale)
    _m0, case_org, case_cols, scale = parts[0]
    lcd_m = build_lcd_overlay_mesh(text, col=col)
    parts.append((lcd_m, case_org, case_cols, scale))
    out = dict(vm_frame)
    out["parts"] = parts
    return out


# ── Choreographed Actors, Tracers, Gore & SZ-84 ────────────────────────────

def place_operator(
    r,
    look: dict,
    rig: str,
    pos,
    yaw: float,
    t_s: float,
    *,
    aim_target=None,
    mode: str = "aim",
    move_speed: float = 0.0,
    phase: float = 0.0,
    crouch: bool = False,
    lean: float = 0.0,
    recoil: float = 0.0,
    k9_reload_p: float | None = None,
    df_action: str | None = None,
    df_u: float = 0.0,
    df_has_kit: bool = False,
    df_bomb_pos=None,
    df_bomb_yaw: float = 24.0,
    carried_bomb: bool = False,
    seed: int = 0,
):
    h = mp3d.hum(look, rig)
    if move_speed > 0.25:
        lower = locomotion_pose(min(6.0, move_speed), 0.0, phase,
                                sprint=1.0 if move_speed > 3.8 else 0.0)
        base = mask_pose(lower, POSES["stand"])
        base["spine"] = lower.get("spine", 4.0) * 0.55
        base["spine_r"] = lower.get("spine_r", 0.0) * 0.75 + lean
    elif crouch:
        base = dict(POSES["crouch"])
        base["spine_r"] = base.get("spine_r", 0.0) + lean
    else:
        base = dict(POSES["stand"])
        base["spine"] = base.get("spine", 0.0) + 1.0 * math.sin(t_s * 2.4 + seed)
        base["spine_r"] = base.get("spine_r", 0.0) + lean

    pose = mp3d.held(h, base, rig, mode)

    if aim_target is not None and df_action is None:
        hy, hp = solve_look((pos[0], pos[1] + 1.54, pos[2]), aim_target, yaw)
        pose["head_y"] = pose.get("head_y", 0.0) + hy * 0.80
        pose["head_p"] = pose.get("head_p", 0.0) + hp * 0.80
        pose["rifle_p"] = pose.get("rifle_p", 0.0) + hp * 0.65

    if recoil > 0.001 and df_action is None:
        pose["rifle_p"] = pose.get("rifle_p", 0.0) - 10.5 * recoil
        pose["spine"] = pose.get("spine", 0.0) - 3.0 * recoil

    if k9_reload_p is not None and rig == "k9_smg" and df_action is None:
        pose = _k9r.apply_rig_reload_pose(pose, clamp(k9_reload_p), dry=True)

    if df_action in ("plant", "defuse"):
        pose = _df3d.tpv_action_pose(
            base, df_action, clamp(df_u), t_s,
            hum=h, pos=pos, yaw=yaw,
            bomb_pos=df_bomb_pos, bomb_yaw=df_bomb_yaw, has_kit=df_has_kit,
        )

    rifle_in_hands = (k9_reload_p is None) and (df_action is None)
    places, joints, root = h.pose_world(pose, pos, yaw, rifle_on=rifle_in_hands)
    r.add_blob_shadow((pos[0], 0.02, pos[2]), 0.36, 0.32, 0.42, layer=1)
    r.add_humanoid(h, pose, pos, yaw, rifle_on=rifle_in_hands, shadow=(1, -0.5))

    if df_action is not None:
        _df3d.draw_tpv_slung_weapon(r, places, root, rig, look)
        if df_action == "plant":
            _df3d.draw_tpv_planting_bomb(r, pos, yaw, clamp(df_u), t_s)
        elif df_action == "defuse" and df_has_kit:
            _df3d.draw_tpv_defuse_tool(r, places, root)
    elif carried_bomb:
        _df3d.draw_tpv_carried_bomb(r, places, root)

    if k9_reload_p is not None and rig == "k9_smg" and df_action is None:
        rslot = next((pl for pl in places if pl[0] == 16), None)
        if rslot is not None:
            fin = look.get("finish", {}).get("k9")
            bm, mm, ma, mg = mp3d.k9_split(fin)
            _k9r.draw_k9_in_slot(r, bm, mm, ma, mg, rslot[2], rslot[3],
                                 root, clamp(k9_reload_p), dry=True)

    muzzle = joints.get("muzzle")
    if muzzle is None:
        rhand = joints.get("rhand", (pos[0], pos[1] + 1.32, pos[2]))
        rm = joints.get("rifle_m")
        mz = getattr(h, "_muzzle", (0.0, 0.02, getattr(h, "_muzzle_z", 0.55)))
        if rm is not None:
            off = m_apply(rm, mz)
            muzzle = (rhand[0] + off[0], rhand[1] + off[1], rhand[2] + off[2])
        else:
            yr = math.radians(yaw)
            muzzle = (rhand[0] + math.sin(yr) * 0.55, rhand[1] + 0.02,
                      rhand[2] + math.cos(yr) * 0.55)
    return places, joints, root, muzzle


def draw_tracer_and_flash(
    r,
    p0,
    p1,
    age_s: float,
    eye,
    *,
    dur_s: float = 0.12,
    col=(255, 224, 146),
    width: float = 0.022,
    flash: bool = True,
) -> dict | None:
    """Depth-tested 3D tracer ribbon + subtle star flash strictly at the shooter's muzzle."""
    if age_s < 0.0 or age_s > dur_s:
        return None
    u = age_s / dur_s
    tail = max(0.0, u * 1.45 - 0.55)
    head = min(1.0, u * 2.4 + 0.12)
    if head <= tail + 1e-4:
        return None
    a = vmix(p0, p1, tail)
    b = vmix(p0, p1, head)

    dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    mx, my, mz = (a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5, (a[2] + b[2]) * 0.5
    vx, vy, vz = eye[0] - mx, eye[1] - my, eye[2] - mz
    sx = dy * vz - dz * vy
    sy = dz * vx - dx * vz
    sz = dx * vy - dy * vx
    sln = math.sqrt(sx * sx + sy * sy + sz * sz) or 1.0
    hw = width * (1.0 - 0.55 * u)
    sx, sy, sz = sx / sln * hw, sy / sln * hw, sz / sln * hw

    fade = 1.0 - u
    c = (int(col[0] * fade), int(col[1] * fade), int(col[2] * fade))
    r.add_dynamic([
        (a[0] - sx, a[1] - sy, a[2] - sz),
        (a[0] + sx, a[1] + sy, a[2] + sz),
        (b[0] + sx, b[1] + sy, b[2] + sz),
        (b[0] - sx, b[1] - sy, b[2] - sz),
    ], [((0, 1, 2, 3), c, 2, True, None, True)])

    if flash and age_s < 0.045:
        fk = 1.0 - age_s / 0.045
        # Small glowing incandescent core right at the muzzle (never a flat yellow triangle!)
        rad = 0.055 * fk + 0.025
        fcol = (255, int(236 * fk + 18), int(164 * fk + 16))
        oct_v = [
            (p0[0] + rad, p0[1], p0[2]), (p0[0] - rad, p0[1], p0[2]),
            (p0[0], p0[1] + rad, p0[2]), (p0[0], p0[1] - rad, p0[2]),
            (p0[0], p0[1], p0[2] + rad), (p0[0], p0[1], p0[2] - rad),
        ]
        oct_f = [
            ((0, 2, 4), fcol, 2, True, None, True), ((2, 1, 4), fcol, 2, True, None, True),
            ((1, 3, 4), fcol, 2, True, None, True), ((3, 0, 4), fcol, 2, True, None, True),
            ((2, 0, 5), fcol, 2, True, None, True), ((1, 2, 5), fcol, 2, True, None, True),
            ((3, 1, 5), fcol, 2, True, None, True), ((0, 3, 5), fcol, 2, True, None, True),
        ]
        r.add_dynamic(oct_v, oct_f)
        return {"pos": p0, "color": (255, 204, 118), "intensity": 2.4 * fk, "range": 8.0}
    return None


def draw_blast_particles(r, bx: float, bz: float, e_age: float) -> None:
    if e_age < 0.0 or e_age >= 3.8:
        return
    u_e = e_age / 3.8
    rows = []
    if e_age < 0.95:
        du = e_age / 0.95
        for i in range(48):
            ang = i * (math.tau / 48.0) + 0.08
            r_d = 0.8 + 13.8 * (du ** 0.70) * (0.90 + 0.20 * ((i * 5) % 3) * 0.5)
            al = (1.0 - du) * 0.78
            rows.append((
                bx + math.cos(ang) * r_d, 0.35 + 1.05 * du, bz + math.sin(ang) * r_d,
                math.cos(ang) * 4.8, 0.8, math.sin(ang) * 4.8,
                0.60, 0.50, 0.40, al, 0.76 + 1.10 * du,
                float(PKIND_DUST), du, float(i),
            ))
    if e_age < 1.80:
        fu = e_age / 1.80
        for i in range(40):
            ang = i * 2.39996
            r_f = (0.35 + (i % 6) * 0.44) * (0.55 + 1.25 * fu)
            py_f = 0.65 + (i % 5) * 0.64 * smooth(min(1.0, fu / 0.55)) + 3.4 * fu
            al = (1.0 - fu) * 0.95
            rows.append((
                bx + math.cos(ang) * r_f, py_f, bz + math.sin(ang) * r_f,
                0.0, 2.4, 0.0,
                1.55, max(0.30, 0.98 - 0.65 * fu), max(0.10, 0.38 - 0.30 * fu),
                al, 0.80 + 1.55 * fu,
                float(PKIND_DUST), fu, float(100 + i),
            ))
    if e_age > 0.12:
        su = (e_age - 0.12) / 3.48
        for i in range(52):
            ang = i * 2.39996 + 1.2
            is_cap = (i % 3 != 0)
            r_s = ((0.7 + (i % 6) * 0.55) * (0.65 + 1.5 * su)
                   if is_cap else (0.3 + (i % 4) * 0.32) * (0.8 + 0.6 * su))
            py_s = ((2.4 + (i % 5) * 0.95) * smooth(min(1.0, su / 0.45)) + 3.4 * su
                    if is_cap else 0.7 + (i % 8) * 0.62 * (0.6 + 0.8 * su))
            al = max(0.0, (1.0 - max(0.0, (su - 0.35) / 0.65)) * 0.86)
            warm = max(0.0, 1.0 - su * 2.2) * (0.8 if not is_cap else 0.4)
            rows.append((
                bx + math.cos(ang) * r_s, py_s, bz + math.sin(ang) * r_s,
                0.0, 1.4, 0.0,
                0.18 + 0.72 * warm, 0.17 + 0.34 * warm, 0.16 + 0.08 * warm,
                al, 0.95 + 1.90 * su,
                float(PKIND_DUST), su, float(200 + i),
            ))
    for i in range(84):
        ang = i * 2.39996 + 0.5
        spd = 4.8 + (i % 8) * 1.80
        vy0 = 4.4 + (i % 6) * 1.85
        life_s = 1.10 + (i % 5) * 0.28
        if e_age >= life_s:
            continue
        fade_p = max(0.0, 1.0 - e_age / life_s)
        px_p = bx + math.cos(ang) * spd * e_age
        pz_p = bz + math.sin(ang) * spd * e_age
        py_p = max(0.04, 0.35 + vy0 * e_age - 4.9 * e_age * e_age)
        rows.append((
            px_p, py_p, pz_p,
            math.cos(ang) * spd, vy0 - 9.8 * e_age, math.sin(ang) * spd,
            1.95, 1.24, 0.42, fade_p, 0.12,
            float(PKIND_SPARK), u_e, float(300 + i),
        ))
    if rows:
        r.add_particles(np.asarray(rows, dtype=np.float32))


def draw_kill_gore(
    r,
    stage: ArenaStage,
    shot_key: str,
    *,
    victim_look: dict,
    victim_rig: str,
    victim_pos,
    victim_yaw: float,
    shooter_pos,
    weapon_id: int,
    hit_zone: str = "chest",
    elapsed_s: float = 0.0,
    seed: int = 101,
) -> None:
    sim_dt = 1.0 / 60.0
    target_steps = max(0, int(round(max(0.0, elapsed_s) / sim_dt)))
    entry = _GORE_CACHE.get(shot_key)
    if entry is None or entry["steps"] > target_steps:
        gore = GoreSystem3D(box_world=stage.box_world, seed=seed)
        h = mp3d.hum(victim_look, victim_rig)
        was_pose = mp3d.held(h, dict(POSES["stand"]), victim_rig, "aim")
        places, _j, root = h.pose_world(was_pose, victim_pos, victim_yaw, rifle_on=True)

        hit_y = {"head": 1.62, "chest": 1.24, "pelvis": 0.90, "legs": 0.50}.get(hit_zone, 1.24)
        hit_pt = (victim_pos[0], hit_y, victim_pos[2])
        dx = hit_pt[0] - shooter_pos[0]
        dy = hit_pt[1] - shooter_pos[1]
        dz = hit_pt[2] - shooter_pos[2]
        dln = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
        ray = (dx / dln, dy / dln, dz / dln)

        wounds = []
        w_in, w_out, w_ent, w_ext, w_slot = trace_body_wound(
            h, places, root, shooter_pos, ray, hit_pt,
            zone=hit_zone, weapon=weapon_id, seed=seed,
        )
        if w_in is not None:
            wounds.append(w_in)
        if w_out is not None:
            wounds.append(w_out)
        if hit_zone == "head":
            w_slot = 2

        vx_px, vy_px = victim_pos[0] / K, -victim_pos[2] / K
        sx_px, sy_px = shooter_pos[0] / K, -shooter_pos[2] / K
        body = DeathBody3D(
            pid=90 + (seed % 10),
            x=vx_px, y=vy_px, yaw=victim_yaw,
            hum=h, was_pose=was_pose,
            head_id=victim_look.get("head", "head_kevlar"),
            rig_name=victim_rig,
            box_world=stage.box_world,
            killer_pos=(sx_px, sy_px),
            killer_weapon=weapon_id,
            is_headshot=(hit_zone == "head"),
            hit_pos3=w_ent,
            exit_pos3=w_ext,
            hit_ray=ray,
            hit_zone=hit_zone,
            hit_slot=w_slot,
            pellet_count=6 if weapon_id == P.WPN_SHOTGUN else 1,
            wounds=wounds,
            lethal_wound=w_in,
            seed=seed,
        )
        gore.spawn_kill_gore(body)
        entry = {"gore": gore, "body": body, "steps": 0}
        _GORE_CACHE[shot_key] = entry

    gore: GoreSystem3D = entry["gore"]
    body: DeathBody3D = entry["body"]
    while entry["steps"] < target_steps:
        gore.step_body(body, sim_dt)
        body.fall.at(body.age_s, 0.0)
        gore.update(sim_dt, floor_y=0.0)
        entry["steps"] += 1

    h_d = body.fall.hum
    h_d.set_expression(body.fall.expression)
    pose, root_d, dyaw = body.fall.at(body.age_s, 0.0)
    body.last_places = pose.get("_places")
    ch = body.chest_pos()
    r.add_blob_shadow((ch[0], 0.02, ch[2]), 0.58, 0.48, 0.38, layer=1)
    r.add_humanoid(h_d, pose, root_d, dyaw, rifle_on=body.fall.rifle_on, shadow=(1, -0.5))
    if body.last_places and body.wounds:
        submit_body_wounds(r, body.last_places, (0.0, 0.0, 0.0), body.wounds)
    body.fall.draw_gun(r)
    gore.submit(r, hasattr(r, "flush_to"), int(round(elapsed_s * 1000.0)))
