"""depot3d.py - Full ground-level 3D survival-horror scene for FILE 00 // DEPOT 114.

Over-the-shoulder 3D survival horror with instant ``[V]`` First-Person
viewmodel toggle (``game.fpv3d.FPVController``), matching M6 Yard / M7 Raid /
M8 Mansion:
  * Weapons (scarce survival balance): Suppressed K-9 SMG (15+15, quiet),
    Fallow 12 shotgun (2+2 emergency stagger shells, loud), ``[Q]`` quick swap,
    ``[F]`` stealth melee takedown/shove, ``[G]`` single Molotov cocktail with
    GPU-native ``fire3d`` flames.
  * Stealth & horror: ``[T]`` toggleable 3D tactical flashlight with battery
    drain / low-power sputter / hand-dynamo recovery when OFF, ``[C]`` crouch
    to hide in shadows, sparse lethal Guards, Vault 114 blackout sequence
    (breaker slam -> pitch darkness -> crimson strobes -> Y-6 archive tape ->
    un-killable repellable **Witness** stalker) with Vault 114 checkpoint.
  * Renderer: GL HDR MRT ``flush_to`` + bloom + ``winter_noir`` 3D LUT +
    ``set_sun_shadow`` + wetness + creeping height fog + ADS DoF +
    ``DecalPool`` + ``ParticlePool`` + ``death3d.Fall`` ragdolls, zero
    ``cpu_sprites``, and clean ``SoftwareRenderer`` fallback parity.
  * CI contract: starts at native ``yaw = 0°`` (+Z North) so untouched
    ``W/A/S/D`` walks the 10x15 ``mission0.depot.level.json`` grid 1:1.
"""
from __future__ import annotations

import math
import os
import traceback

import pygame

from core.config import HEIGHT, WIDTH, audio, draw_vignette, font_terminal
from core.state import STATE
from cutscenes import death3d as _death
from cutscenes import fire3d as _fire3d
from cutscenes import m6fx3d as _fx
from cutscenes import m6world3d as _w
from cutscenes.cast3d import humanoid3d
from engine.anim import LayeredAnimState, gait_cycle_m, locomotion_pose, mask_pose
from engine.core import now_ms as _now_ms
from engine3d import look as _look
from engine3d import Light, Mesh, NEUTRAL, POSES, Renderer, blend, box, clamp
from engine3d.core import disc_xz, m_apply, rot_y
from engine3d.hold import _HOLD_KEYS, hold_cached
from engine3d.particles import DKIND_BLOOD, DecalPool, PKIND_DUST, PKIND_SPARK, ParticlePool
from engine3d.rig import shotgun_pump_mesh
from game import fpv3d as _fpv
from game import fpv_meshes as _fpvm
from game import grade3d_luts as _luts
from game import k9_reload as _k9r
from missions.m6 import hud3d as H
from missions.m6 import yard_hud as U

from . import depot_ai as AI
from . import depot_audio as AUDIO
from . import depot_world as W

# ── movement, camera & combat tuning ─────────────────────────────────────
WALK, SPRINT, AIM_WALK, CROUCH_WALK = 4.6, 6.3, 2.7, 2.35
EYE_STAND, EYE_CROUCH = 1.54, 1.06
BOOM = (2.15, 0.58, 0.10)
BOOM_ADS = (1.55, 0.44, 0.08)
BLADE = 28.0
HIP_TURN = 52.0
FOV, FOV_ADS = 64.0, 48.0
FOV_FP, FOV_FP_ADS = 72.0, 52.0
SENS = 0.12
PITCH_LIM = (-40.0, 34.0)

WPN_SPECS = {
    "k9_smg": dict(
        label="K-9 SMG", caliber="9MM-S", kind="stick", cw="k9_smg",
        mag=15, reserve0=15, reserve_cap=45, fire_gap=0.095, reload_s=1.70,
        reload_ms=72, dmg=26, head_mul=3.0, stealth_mul=2.2, pellets=1,
        spread=0.010, noise_r=8.5, suppressed=True, kick=0.62,
    ),
    "shotgun": dict(
        label="FALLOW 12", caliber="12GA", kind="shell", cw="fallow12",
        mag=2, reserve0=2, reserve_cap=8, fire_gap=0.82, reload_s=2.05,
        reload_ms=132, dmg=20, head_mul=1.65, stealth_mul=1.5, pellets=8,
        spread=0.058, noise_r=26.0, suppressed=False, kick=2.15,
    ),
}
WPN_ORDER = ("k9_smg", "shotgun")
SWAP_S = 0.42
MELEE_R, MELEE_CONE, MELEE_GAP, MELEE_S = 2.05, 0.52, 0.65, 0.46
MELEE_HIT_S = 0.17
HP_REGEN_DELAY, HP_REGEN = 999.0, 0.0
LOOT_R = 2.3
# Flashlight battery / capacitor tension (~58 s drain, ~16 s hand-dynamo recover OFF)
FLASH_DRAIN_PER_S = 1.0 / 58.0
FLASH_RECHARGE_PER_S = 1.0 / 16.0
FLASH_LOW_THRESH = 0.22
FLASH_CUTOUT_S = 0.75
FLASH_RECOVER_MIN = 0.10
BLACKOUT_DARK_S = 0.72
K9_TINT = ((150, 162, 182), 0.22)
K9_GRIP = (0.0, -0.077, -0.113)
K9_FORE = (0.0, -0.011, 0.240)
K9_GUARD = (0.0, 0.042, 0.162)
K9_SIGHT_Y = 0.191
K9_BUTT_Z = -0.436
ARM_REACH = 0.58
UARM, FARM = 0.30, 0.31

TWIST_CARD_HOLD_S = 8.5
TWIST_CARD_FADE_S = 1.2
TOAST_HOLD_S = 4.0
TOAST_FADE_S = 0.7
SCREEN_GORE_LIFE_S = 4.6
_TWIST_LINES = (
    ("MANIFEST 114", "BLANK Y-6 LEDGERS  //  POWER CUT. LEAVE NO WITNESS. EXIT EAST."),
)

_ERR_LOGGED = set()
_K9_CACHE = {}
_HUM_CACHE = {}


def _log_once(tag):
    if tag not in _ERR_LOGGED:
        _ERR_LOGGED.add(tag)
        traceback.print_exc()


def _smooth(x):
    x = clamp(float(x), 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def _sstep(a, b, x):
    if b <= a:
        return 1.0 if x >= b else 0.0
    return _smooth((x - a) / (b - a))


def _wrap(deg):
    return (deg + 180.0) % 360.0 - 180.0


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _unit(v):
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    return (v[0] / n, v[1] / n, v[2] / n) if n > 1e-9 else (0.0, 0.0, 1.0)


def _fwd(yaw, pitch=0.0):
    yr, pr = math.radians(yaw), math.radians(pitch)
    cp = math.cos(pr)
    return (math.sin(yr) * cp, math.sin(pr), math.cos(yr) * cp)


def _rgt(yaw):
    yr = math.radians(yaw)
    return (math.cos(yr), 0.0, -math.sin(yr))


def _gun_basis(yaw, pitch, roll=0.0):
    f = _fwd(yaw, pitch)
    rgt = _rgt(yaw)
    up = _cross(f, rgt)
    if roll:
        c, sn = math.cos(math.radians(roll)), math.sin(math.radians(roll))
        rgt, up = (tuple(rgt[i] * c + up[i] * sn for i in range(3)),
                   tuple(up[i] * c - rgt[i] * sn for i in range(3)))
    return (rgt, up, f)


def _gun_pt(O, B, g):
    return tuple(O[i] + B[0][i] * g[0] + B[1][i] * g[1] + B[2][i] * g[2] for i in range(3))


def _ray_sphere(o, d, c, rad):
    ox, oy, oz = o[0] - c[0], o[1] - c[1], o[2] - c[2]
    b = ox * d[0] + oy * d[1] + oz * d[2]
    cc = ox * ox + oy * oy + oz * oz - rad * rad
    disc = b * b - cc
    if disc < 0.0:
        return None
    t = -b - math.sqrt(disc)
    return t if t > 0.05 else None


def _dyn_faces(mesh):
    return [(f[0], f[1], f[2], f[3], None, f[4], *f[5:]) for f in mesh.faces]


def _sfx(name, volume=0.45):
    try:
        audio.play(name, volume=volume)
    except Exception:
        pass


def _k9_split():
    if "split" in _K9_CACHE:
        return _K9_CACHE["split"]
    body, mag, muzzle = None, None, (0.0, 0.086, 0.422)
    mag_axis, mag_grip = _k9r.DEFAULT_MAG_AXIS, (0.0, -0.137, 0.127)
    try:
        import json
        from game.render3d_bridge import MESHES_DIR
        with open(os.path.join(MESHES_DIR, "k93d.mesh.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        verts = [tuple(float(c) for c in v) for v in data["verts"]]
        raw_faces = data["faces"]
        meta = data.get("meta", {})
        mag_set = {int(i) for i in meta.get("mag_faces", ()) if 0 <= int(i) < len(raw_faces)}
        body, mag = Mesh(), Mesh()
        for fi, f in enumerate(raw_faces):
            pts = [verts[i] for i in f[0]]
            (mag if fi in mag_set else body).face(pts, tuple(f[1]), 2, True, False)
        if not mag.faces:
            mag = None
        else:
            mag_axis, mag_grip = _k9r.measure_mag(mag)
        muzzle = tuple(float(c) for c in meta.get("muzzle", (0.0, 0.086, 0.422)))
    except Exception:
        _log_once("k9_split")
        body = box(0.05, 0.14, 0.56, (38, 42, 48), center=(0.0, 0.05, 0.18))
        mag = None
    _K9_CACHE["split"] = (body, mag, muzzle, mag_axis, mag_grip)
    return _K9_CACHE["split"]


def _get_hum(key):
    h = _HUM_CACHE.get(key)
    if h is not None:
        return h
    if key == "witness":
        h = humanoid3d(
            "krap",
            jacket=(18, 17, 18),
            vest=None,
            pouches=False,
            long_coat=(14, 13, 15),
            coat_len=0.58,
            pants=(9, 8, 10),
            boots=(6, 6, 7),
            armband=(15, 14, 16),
            accent=None,
            helmet=None,
            hat=None,
            cap=None,
            skin=(148, 142, 132),
            glove=(24, 3, 4),
            hair=(10, 9, 10),
            bulk=0.80,
            scale=1.08,
            stubble=False,
            cuff=None,
            belt=(12, 11, 12),
            buckle=None,
            buttons=None,
            epaulets=None,
            medal=None,
            tie=None,
            lapel=None,
            shirt=None,
            rifle=None,
        )
    elif key == "biribel_sg":
        h = W.biribel_y6_hum("shotgun")
    elif key == "biribel_k9":
        h = W.biribel_y6_hum("k9")
    else:
        h = _w.hum(("guard", key), hd=True)
    _HUM_CACHE[key] = h
    return h


def _arm_ik(hum, pose, side, target, pos, yaw, pole):
    p = dict(pose)
    places, _j, root = hum.pose_world(p, pos, yaw, rifle_on=False)
    S = next(m for slot, _k, m, _o, _g, _f in places if slot == 1)
    sh = next(o for slot, _k, _m, o, _g, _f in places
              if slot == (4 if side == "l" else 10))
    sc2 = S[0] * S[0] + S[3] * S[3] + S[6] * S[6]
    d = [target[i] - root[i] - sh[i] for i in range(3)]
    t = [(S[i] * d[0] + S[3 + i] * d[1] + S[6 + i] * d[2]) / sc2 for i in range(3)]
    th = _unit(t)
    dist = clamp(math.sqrt(sum(x * x for x in t)), 0.05, UARM + FARM - 0.002)
    t = [x * dist for x in th]
    along = (UARM * UARM - FARM * FARM + dist * dist) / (2.0 * dist)
    rho = math.sqrt(max(0.0, UARM * UARM - along * along))
    sx = -1.0 if side == "l" else 1.0
    n = (pole[0] * sx, pole[1], pole[2])
    k = sum(n[i] * th[i] for i in range(3))
    n = _unit([n[i] - k * th[i] for i in range(3)])
    elbow = [th[i] * along + n[i] * rho for i in range(3)]
    u = _unit(elbow)
    v = _unit([t[i] - elbow[i] for i in range(3)])
    cu = sum(v[i] * u[i] for i in range(3))
    w = [v[i] - cu * u[i] for i in range(3)]
    sw = math.sqrt(sum(x * x for x in w))
    w = _unit(w) if sw > 1e-5 else _unit([n[i] - sum(n[j] * u[j] for j in range(3)) * u[i]
                                          for i in range(3)])
    el = math.atan2(sw, cu)
    a = math.atan2(u[0], -u[1])
    b = math.asin(clamp(-u[2], -1.0, 1.0))
    ca, sa = math.cos(a), math.sin(a)
    wx, wy = ca * w[0] + sa * w[1], -sa * w[0] + ca * w[1]
    g = math.atan2(wx, -math.sin(b) * wy + math.cos(b) * w[2])
    p[side + "sh_r"] = math.degrees(a) * sx
    p[side + "sh_p"] = -math.degrees(b)
    p[side + "sh_y"] = math.degrees(g)
    p[side + "el"] = math.degrees(el)
    return p


def _draw_k9_part(r, mesh, cache_key, O, B, piv=None, off=(0.0, 0.0, 0.0), eul=(0.0, 0.0, 0.0)):
    if mesh is None or not mesh.faces:
        return
    rx, ry, rz = eul
    ox, oy, oz = off
    if hasattr(r, "add_packed"):
        import numpy as np
        rk = (cache_key, id(r))
        rows = _K9_CACHE.get(rk)
        if rows is None:
            rows = _K9_CACHE[rk] = r.pack(mesh.verts, _dyn_faces(mesh), tint=K9_TINT)
        if rows is None:
            return
        M = np.array(B, dtype=np.float32)
        pos = rows[:, 0:3]
        nrm = rows[:, 6:9]
        if rx or ry or rz:
            sm = np.array(_k9r.sub_mat(rx, ry, rz), dtype=np.float32).reshape(3, 3)
            pv = np.asarray(piv, dtype=np.float32)
            pos = ((pos - pv) @ sm.T) + pv + np.asarray(off, dtype=np.float32)
            nrm = nrm @ sm.T
        elif ox or oy or oz:
            pos = pos + np.asarray(off, dtype=np.float32)
        out = rows.copy()
        out[:, 0:3] = pos @ M + np.array(O, dtype=np.float32)
        out[:, 6:9] = nrm @ M
        r.add_packed(out)
        return
    sm = _k9r.sub_mat(rx, ry, rz) if (rx or ry or rz) else None
    m = Mesh()
    verts = []
    for vx, vy, vz in mesh.verts:
        if sm is not None and piv is not None:
            rv = m_apply(sm, (vx - piv[0], vy - piv[1], vz - piv[2]))
            lv = (rv[0] + piv[0] + ox, rv[1] + piv[1] + oy, rv[2] + piv[2] + oz)
        else:
            lv = (vx + ox, vy + oy, vz + oz)
        verts.append(_gun_pt(O, B, lv))
    m.verts = verts
    m.faces = list(mesh.faces)
    _w.add(r, m)


def _flash_star_mesh(pos, fwd, seed):
    f = _unit(fwd)
    up = (0.0, 1.0, 0.0) if abs(f[1]) < 0.94 else (1.0, 0.0, 0.0)
    rx = _unit(_cross(up, f))
    ry = _cross(f, rx)
    parts = [box(0.04, 0.04, 0.26, (255, 234, 178), center=(0.0, 0.0, 0.13), emissive=True)]
    for i in range(4):
        ang = math.radians((seed * 37) % 90 + i * 45)
        pl = 0.22 if i % 2 == 0 else 0.14
        p = box(pl, 0.024, 0.02, (255, 192, 96), center=(0.0, 0.0, 0.03), emissive=True)
        ca, sa = math.cos(ang), math.sin(ang)
        p.verts = [(v[0] * ca - v[1] * sa, v[0] * sa + v[1] * ca, v[2]) for v in p.verts]
        parts.append(p)
    out = Mesh()
    for part in parts:
        part.verts = [tuple(pos[k] + rx[k] * v[0] + ry[k] * v[1] + f[k] * v[2]
                            for k in range(3)) for v in part.verts]
        out.add(part)
    return out


def _supply_mesh(kind, pos, detailed=True):
    ox, oy, oz = pos
    if detailed:
        ref = "medkit" if kind == "medkit" else "ammo_crate"
        m = W.load_prop_mesh(ref, target_h=0.28 if kind == "medkit" else 0.44,
                             yaw=22.0, pos=(ox, oy, oz))
        if m is not None:
            return m
    m = Mesh()
    if kind == "medkit":
        m.add(box(0.36, 0.20, 0.28, (206, 204, 198), center=(ox, oy + 0.10, oz)))
        m.add(box(0.14, 0.02, 0.05, (148, 38, 36), center=(ox, oy + 0.21, oz), emissive=False))
        m.add(box(0.05, 0.02, 0.14, (148, 38, 36), center=(ox, oy + 0.21, oz), emissive=False))
    else:
        m.add(box(0.68, 0.36, 0.42, (74, 82, 60), center=(ox, oy + 0.18, oz)))
        m.add(box(0.72, 0.06, 0.46, (56, 62, 46), center=(ox, oy + 0.36, oz)))
        m.add(box(0.24, 0.08, 0.02, (226, 178, 72), center=(ox, oy + 0.20, oz - 0.22), emissive=True))
    return m


def _beam_cone_sprites(r, head, hit, col, tm, seed, *, radius=1.2, intensity=0.16):
    dx, dy, dz = hit[0] - head[0], hit[1] - head[1], hit[2] - head[2]
    steps = 5
    for i in range(steps):
        frac = (i + 0.5) / float(steps)
        pt = (head[0] + dx * frac, max(0.20, head[1] + dy * frac), head[2] + dz * frac)
        rad_m = 0.28 + radius * frac
        k = intensity * (0.4 + 0.6 * math.sin(math.pi * frac)) * 0.55
        r.add_sprite(pt, _fx.haze(col, rad_m, tm, seed=seed + i, intensity=k), layer=_fx.FX_LAYER)


class DepotScene:
    """Full ground-level 3D stealth-horror encounter for FILE 00 // DEPOT 114."""

    def __init__(self):
        self._active = False
        self.paused = False
        self.in_briefing = False
        self.world = None
        self._r = None
        self._buf = None
        self._baked_key = None
        self._fpv = _fpv.FPVController()
        self._fp_arms = _fpvm.story_arms(armband=False)
        self._decals = DecalPool(capacity=640)
        self._fx_pool = ParticlePool(1536, seed=114)
        self._pump_mesh = shotgun_pump_mesh()
        self._checkpoint_twist = False
        self._last_rect_center = None
        self._marker_screen = None
        self._crate_closed = None
        self._crate_open = None
        self._supply_meshes = {}
        self._dread_vig = None
        self._dread_vig_size = None
        self._audio = AUDIO.get_audio()
        self.reset_state()

    def _fp_active(self):
        return _fpv.is_story_fp() and not self.dying

    def _anim_ctl(self):
        ctl = getattr(self, "_anim", None)
        if ctl is None or getattr(self, "_anim_t0", 0.0) > self.t + 0.05:
            ctl = LayeredAnimState(yaw_deg=self.body_yaw, y0=self.pos[1], stride_gain=1.9)
            self._anim = ctl
        self._anim_t0 = self.t
        return ctl

    def reset_state(self, *, from_checkpoint=False):
        self.t = 0.0
        self._anim = None
        self.yaw = 0.0
        self.pitch = -3.0
        self.body_yaw = 0.0
        self.vel = (0.0, 0.0)
        self.stride = 0.0
        self._step_i = 0
        self.gait = 0.0
        self.twist_body = 0.0
        self.gun_up = 0.0
        self.ads = 0.0
        self._boom_d = BOOM[0]
        self.wall_k = 0.0
        self.aiming = False
        self.firing = False
        self.sprint = False
        self.crouching = False
        self.flashlight_on = True
        self.flash_battery = 1.0
        self.flash_mul = 1.0
        self._flash_fizzle_next = 0.0
        self._flash_lock_until = -9.0
        self.weapon = "k9_smg"
        self.swap_t = -9.0
        self.swap_to = None
        self.mags = {k: int(s["mag"]) for k, s in WPN_SPECS.items()}
        self.reserves = {k: int(s["reserve0"]) for k, s in WPN_SPECS.items()}
        self.bottles = 1
        self.reloading = 0.0
        self.reload_dry = False
        self._reload_shells_done = 0
        self.last_fire = -9.0
        self._pump_snd_at = -9.0
        self.recoil = 0.0
        self.gun_kick = 0.0
        self.cam_kick = 0.0
        self.shake = 0.0
        self.shots = 0
        self.melee_t = -9.0
        self.melee_due = False
        self.hitstop = 0.0
        self.hurt = 0.0
        self.last_hurt = -9.0
        self.hit_mark = -9.0
        self.hit_kind = None
        self.dmg_marks = []
        self.screen_gore = []
        self._gore_rng_i = 0
        self._wit_drip_next = 0.0
        self.tracers = []
        self.sparks = []
        self.impacts = []
        self.molotovs = []
        self.fires = []
        self.supplies_taken = set()
        self.awareness_peak = 0.0
        self.witness_dist = 999.0
        self.dread = 0.14
        self.glitch_t = 0.0
        self.tinnitus_t = 0.0
        self.trauma_roll = 0.0
        self.popped_lamps = set()
        self._beats_done = set()
        self._ai_events = []
        self._witness_enraged = False
        self._witness_hunted = False
        self._strobe_hit_due = False
        self.toast = None
        if getattr(self, "_audio", None) is not None:
            self._audio.stop_all()
        self.twist = False
        self.twist_t = -9.0
        self.twist_idx = 0
        self.twist_line_t = 0.0
        self._drip_next = 3.5
        self._hum_next = 0.8
        self._track_pos = None
        self._track_dist = 0.0
        self._track_side = 1
        self._muzzle = None
        self._gun = None
        self.dying = False
        self.death_t = 0.0
        self.done = False
        self.guards = []
        self._decals = DecalPool(capacity=640)
        self._fx_pool = ParticlePool(1536, seed=114)
        self._fpv.reset()
        U.reset_hud()

        if self.world is not None:
            if from_checkpoint and self._checkpoint_twist:
                cx, _cy, cz = self.world.crate_pos
                self.pos = (cx - 1.6, 0.0, cz)
                self.yaw = 180.0
                self.body_yaw = 180.0
                self.guards = []
                self._trigger_twist(checkpoint_restore=True)
            else:
                sx, sy, sz = W.tile_center(*self.world.spawn_tile)
                # Stand slightly north within spawn tile (1,8) so the OTS camera
                # boom clears the south outer wall on frame 1 (still inside tile (1,8)).
                self.pos = (sx, sy, sz + 0.85)
                self._boom_d = BOOM[0]
                self.guards = AI.initial_roster(self.world)
            self._sync_player_rect()

        p = STATE.player
        if p is not None:
            from mobile import scale_campaign_hp as _scale_hp
            top = _scale_hp(115)
            p.max_hp = top
            p.hp = top

    def begin(self, level, *, in_briefing=True):
        self.world = W.DepotWorld(level)
        self._checkpoint_twist = False
        self._crate_closed = W.build_manifest_crate(
            self.world.crate_pos[0], self.world.crate_pos[2], opened=False
        )
        self._crate_open = W.build_manifest_crate(
            self.world.crate_pos[0], self.world.crate_pos[2], opened=True
        )
        self._supply_meshes = {}
        self.reset_state(from_checkpoint=False)
        self._active = True
        self.paused = False
        self.in_briefing = bool(in_briefing)
        STATE.m0_3d_active = True
        self._audio.warm()
        _fire3d.prewarm()
        for v in ("rifle", "rusher", "officer", "heavy"):
            try:
                hold_cached(_get_hum(v), POSES["ready"], "rifle", "ready", key=("m0_guard", v))
            except Exception:
                pass
        if not self.in_briefing:
            self._grab(True)

    def unlock_play(self):
        self.in_briefing = False
        self._grab(True)

    def active(self):
        return self._active

    def _grab(self, on):
        if os.environ.get("SDL_VIDEODRIVER", "") == "dummy":
            return
        try:
            from mobile import is_android as _is_android
            if _is_android():
                return
        except Exception:
            pass
        try:
            pygame.event.set_grab(bool(on))
            pygame.mouse.set_visible(not on)
            pygame.mouse.get_rel()
        except Exception:
            pass

    def set_paused(self, paused):
        self.paused = bool(paused)
        self._audio.set_paused(self.paused)
        self._grab(self._active and not self.paused and not self.in_briefing)

    def abort(self):
        self._active = False
        self.paused = False
        self.firing = False
        self.aiming = False
        self._audio.stop_all()
        STATE.m0_3d_active = False
        self._grab(False)

    def finish(self):
        if self.done:
            return
        self.done = True
        self._active = False
        self.firing = False
        self.aiming = False
        self._audio.stop_all()
        STATE.m0_3d_active = False
        self._grab(False)
        _sfx("door_open", volume=0.55)

    def _sync_player_rect(self):
        p = STATE.player
        if p is None:
            return
        sx, sy = W.to_sim(self.pos[0], self.pos[2])
        cx, cy = int(round(sx)), int(round(sy))
        p.rect.center = (cx, cy)
        self._last_rect_center = (cx, cy)

    def _adopt_external_rect(self):
        """Respect external test-harness teleports of ``STATE.player.rect``."""
        p = STATE.player
        if p is None or self._last_rect_center is None:
            return
        if p.rect.center != self._last_rect_center:
            x, _y, z = W.to3(p.rect.centerx, p.rect.centery)
            self.pos = (x, 0.0, z)
            self._last_rect_center = p.rect.center

    def look_fwd(self):
        return _fwd(self.yaw, self.pitch)

    # ── input ──────────────────────────────────────────────────────────
    def handle_event(self, event):
        if not self._active or self.paused or self.in_briefing:
            return
        if event.type == pygame.MOUSEMOTION and not self.dying:
            dx, dy = event.rel
            sens = SENS * (1.0 - 0.38 * self.ads)
            self.yaw = (self.yaw + dx * sens) % 360.0
            self.pitch = clamp(self.pitch - dy * sens, *PITCH_LIM)
            if self._fp_active():
                self._fpv.on_mouse_rel(dx, dy)
        elif event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 1:
                self.firing = True
            elif event.button == 3:
                self.aiming = True
        elif event.type == pygame.MOUSEBUTTONUP:
            if event.button == 1:
                self.firing = False
            elif event.button == 3:
                self.aiming = False
        elif event.type == pygame.KEYDOWN and not self.dying:
            if event.key == pygame.K_r:
                self._begin_reload()
            elif event.key == pygame.K_q:
                self._switch_weapon()
            elif event.key == pygame.K_f:
                self._melee()
            elif event.key == pygame.K_g:
                self._throw_molotov()
            elif event.key == pygame.K_t:
                self._toggle_flashlight()
            elif event.key in (pygame.K_c, pygame.K_LCTRL):
                self.crouching = not self.crouching
            elif event.key == pygame.K_v:
                _fpv.toggle_story_fp()
            elif event.key == pygame.K_e:
                self._interact()

    def _toggle_flashlight(self):
        if self.flashlight_on:
            self.flashlight_on = False
            self.flash_mul = 0.0
            self._horror_sfx("flash_click", 0.55)
            return
        if self.t < self._flash_lock_until or self.flash_battery < FLASH_RECOVER_MIN:
            self.flashlight_on = False
            self.flash_mul = 0.0
            self._horror_sfx("flash_click", 0.42)
            self._horror_sfx("flash_fizzle", 0.48)
            return
        self.flashlight_on = True
        self.flash_mul = 1.0 if self.flash_battery > FLASH_LOW_THRESH else 0.72
        self._horror_sfx("flash_click", 0.60)

    def _pan_for(self, world_pos):
        if world_pos is None:
            return 0.0
        dx = float(world_pos[0]) - self.pos[0]
        dz = float(world_pos[2]) - self.pos[2]
        n = math.hypot(dx, dz)
        if n < 0.15:
            return 0.0
        rgt = _rgt(self.yaw)
        return clamp((dx * rgt[0] + dz * rgt[2]) / n, -1.0, 1.0)

    def _horror_sfx(self, cue, volume=0.75, pan=0.0):
        try:
            self._audio.play(cue, volume=volume, pan=pan)
        except Exception:
            pass

    def _in_hide_spot(self):
        if not (self.crouching and not self.flashlight_on):
            return False
        px, _py, pz = self.pos
        for _hid, hpos, hrad, _lbl in getattr(W, "HIDE_SPOTS", ()):
            if math.hypot(px - hpos[0], pz - hpos[2]) <= float(hrad):
                return True
        return False

    def _check_dread_beats(self):
        anchors = getattr(W, "SCARE_ANCHORS", None) or {}
        px, _py, pz = self.pos
        if not self.twist and "intake_rattle" not in self._beats_done and self.t > 1.2:
            rd = anchors.get("rattle_door")
            if rd is not None and math.hypot(px - rd[0], pz - rd[2]) >= 4.2:
                self._beats_done.add("intake_rattle")
                self._horror_sfx("door_rattle", 0.72, self._pan_for(rd))
                self._horror_sfx("pipe_groan", 0.42, self._pan_for(rd))
        if not self.twist and "stacks_lamp_pop" not in self._beats_done:
            lp = anchors.get("pipe_pop_lamp")
            if lp is not None and math.hypot(px - lp[0], pz - lp[2]) <= 6.2:
                self._beats_done.add("stacks_lamp_pop")
                self.popped_lamps.add(2)
                self.sparks.append((self.t, (lp[0], lp[1] - 0.15, lp[2])))
                self.shake = max(self.shake, 0.25)
                self._horror_sfx("lamp_pop", 0.85, self._pan_for(lp))
        if not self.twist and "archive_whisper" not in self._beats_done:
            ac = anchors.get("archive_console")
            if ac is not None and math.hypot(px - ac[0], pz - ac[2]) <= 3.6:
                self._beats_done.add("archive_whisper")
                self._horror_sfx("whisper_static", 0.56, self._pan_for(ac))
                self._horror_sfx("tape_dropout", 0.45, self._pan_for(ac))
        if "vault_drag_dread" not in self._beats_done:
            vd = anchors.get("vault_drag_end")
            if vd is not None and math.hypot(px - vd[0], pz - vd[2]) <= 4.5:
                self._beats_done.add("vault_drag_dread")
                self._horror_sfx("witness_scrape", 0.62, self._pan_for(vd))
                self._horror_sfx("scare_hit", 0.44, self._pan_for(vd))
        if self._strobe_hit_due and self.twist and (self.t - self.twist_t) >= BLACKOUT_DARK_S:
            self._strobe_hit_due = False
            self._horror_sfx("scare_hit", 0.82)
            self._horror_sfx("witness_scrape", 0.52, -0.35)

    def _drain_ai_events(self):
        evs = self._ai_events
        if evs:
            self._ai_events = []
            for ev in evs:
                if not ev:
                    continue
                kind = ev[0]
                actor = ev[1] if len(ev) > 1 else None
                pos = ev[2] if len(ev) > 2 else (actor["pos"] if isinstance(actor, dict) else None)
                pan = self._pan_for(pos)
                if kind == "witness_glimpse_vanish":
                    self._horror_sfx("witness_shriek", 0.64, pan)
                    self._horror_sfx("scare_hit", 0.58)
                    self.glitch_t = max(self.glitch_t, 0.55)
                elif kind == "witness_enrage":
                    self._horror_sfx("witness_shriek", 0.92, pan)
                    self.shake = max(self.shake, 0.45)
                    self.glitch_t = max(self.glitch_t, 0.45)
                elif kind == "witness_lunge":
                    self._horror_sfx("witness_lunge", 0.72, pan)
                elif kind == "witness_banish":
                    self._horror_sfx("witness_banish", 0.92, pan)
                    self.glitch_t = max(self.glitch_t, 0.65)
                    if not (isinstance(actor, dict) and actor.get("glimpse")):
                        self.toast = (self.t, "IT RETREATED  //  MOVE")
                elif kind == "witness_reemerge":
                    self._horror_sfx("witness_scrape", 0.78, pan)
                    self._horror_sfx("scare_hit", 0.48, pan)
                elif kind == "witness_listen":
                    self._horror_sfx("witness_step", 0.52, pan)
                elif kind == "guard_panic":
                    self._horror_sfx("whisper_static", 0.48, pan)
                elif kind == "guard_taken":
                    self._horror_sfx("scare_hit", 0.45, pan)
                    self._horror_sfx("pipe_groan", 0.42, pan)
        enraged = False
        hunted = False
        for g in self.guards:
            if g.get("kind") == "witness" and g.get("alive") and not g.get("hidden") and not g.get("glimpse"):
                st = g.get("state", "")
                if st in ("ENRAGED", "LUNGE"):
                    enraged = True
                    hunted = True
                elif st == "STALK" and g.get("awareness", 0.0) > 0.45:
                    hunted = True
        self._witness_enraged = enraged
        self._witness_hunted = hunted

    def _update_flashlight(self, dt):
        if self.flashlight_on:
            self.flash_battery = max(0.0, self.flash_battery - FLASH_DRAIN_PER_S * dt)
            if self.flash_battery <= 0.0:
                self.flashlight_on = False
                self.flash_mul = 0.0
                self._flash_lock_until = self.t + FLASH_CUTOUT_S
                self._horror_sfx("flash_fizzle", 0.85)
                self._horror_sfx("flash_click", 0.40)
            elif self.flash_battery < FLASH_LOW_THRESH:
                low_k = clamp(self.flash_battery / FLASH_LOW_THRESH, 0.0, 1.0)
                wave = math.sin(self.t * 31.0) * math.sin(self.t * 17.3 + 0.8)
                sput = 0.12 if wave > (0.28 + 0.48 * low_k) else (0.62 + 0.38 * low_k)
                self.flash_mul = sput
                if sput < 0.25 and self.t >= self._flash_fizzle_next:
                    self._flash_fizzle_next = self.t + 0.45 + 0.9 * low_k
                    self._horror_sfx("flash_fizzle", 0.48 * (1.0 - 0.5 * low_k))
            else:
                self.flash_mul = 1.0
        else:
            self.flash_mul = 0.0
            self.flash_battery = min(1.0, self.flash_battery + FLASH_RECHARGE_PER_S * dt)

    # ── weapons, melee, molotov, interact ──────────────────────────────
    def _spec(self):
        return WPN_SPECS[self.weapon]

    def _begin_reload(self):
        spec = self._spec()
        if self.reloading > 0.0 or self.swap_to is not None:
            return
        if self.mags[self.weapon] >= spec["mag"] or self.reserves[self.weapon] <= 0:
            return
        self.reload_dry = self.mags[self.weapon] <= 0
        self.reloading = spec["reload_s"]
        self._reload_shells_done = 0
        _sfx("shell_insert" if self.weapon == "shotgun" else "reload", volume=0.45)

    def _switch_weapon(self):
        if self.swap_to is not None:
            return
        nxt = WPN_ORDER[1] if self.weapon == WPN_ORDER[0] else WPN_ORDER[0]
        self.reloading = 0.0
        self.swap_to = nxt
        self.swap_t = self.t
        _sfx("rifle_handle", volume=0.42)

    def _throw_molotov(self):
        if self.bottles <= 0 or self.reloading > 0.0:
            return
        self.bottles -= 1
        f = _fwd(self.yaw, clamp(self.pitch + 14.0, -25.0, 42.0))
        eye_h = EYE_CROUCH if self.crouching else EYE_STAND
        p0 = [self.pos[0] + f[0] * 0.45, eye_h - 0.12, self.pos[2] + f[2] * 0.45]
        vel = [f[0] * 13.5, f[1] * 13.5 + 2.4, f[2] * 13.5]
        self.molotovs.append([p0, vel])
        _sfx("molotov_throw", volume=0.50)

    def _nearest_interact(self):
        px, _py, pz = self.pos
        if not self.twist:
            cx, _cy, cz = self.world.crate_pos
            if math.hypot(px - cx, pz - cz) <= 3.8:
                return ("crate", "Inspect Manifest 114", None)
        for sid, kind, spos, label in W.SUPPLIES:
            if sid in self.supplies_taken:
                continue
            if math.hypot(px - spos[0], pz - spos[2]) <= 2.4:
                if kind == "ammo":
                    label = "Ammo & Torch Cell"
                elif kind == "medkit":
                    label = "Medkit (+50 HP)"
                return ("supply", label, (sid, kind))
        return None

    def _interact(self):
        hit = self._nearest_interact()
        if hit is None:
            return
        kind, _label, payload = hit
        if kind == "crate":
            self._trigger_twist()
        elif kind == "supply":
            sid, skind = payload
            if skind == "medkit":
                p = STATE.player
                top = (getattr(p, "max_hp", 115) or 115) if p else 115
                if p is not None and p.hp >= top:
                    self.toast = (self.t, "HEALTH FULL")
                    return
                if p is not None:
                    p.hp = min(top, p.hp + 50)
                self.supplies_taken.add(sid)
                self.toast = (self.t, "+50 HP  //  MEDKIT")
                _sfx("pickup", volume=0.48)
            elif skind == "ammo":
                full_k9 = self.reserves["k9_smg"] >= WPN_SPECS["k9_smg"]["reserve_cap"]
                full_sg = self.reserves["shotgun"] >= WPN_SPECS["shotgun"]["reserve_cap"]
                full_bat = self.flash_battery >= 0.90
                if full_k9 and full_sg and full_bat:
                    self.toast = (self.t, "SUPPLIES FULL")
                    return
                self.reserves["k9_smg"] = min(WPN_SPECS["k9_smg"]["reserve_cap"],
                                              self.reserves["k9_smg"] + 12)
                self.reserves["shotgun"] = min(WPN_SPECS["shotgun"]["reserve_cap"],
                                               self.reserves["shotgun"] + 2)
                self.flash_battery = 1.0
                self._flash_lock_until = -9.0
                self.supplies_taken.add(sid)
                self.toast = (self.t, "+12 K-9  //  +2 12GA  //  +CELL")
                _sfx("pickup", volume=0.48)

    def _trigger_twist(self, *, checkpoint_restore=False):
        if self.twist and not checkpoint_restore:
            return
        self.twist = True
        self._checkpoint_twist = True
        self.twist_t = self.t
        self.twist_idx = 0
        self.twist_line_t = self.t
        self.glitch_t = 1.65
        self.shake = max(self.shake, 0.95)
        self._strobe_hit_due = not checkpoint_restore
        if not checkpoint_restore:
            self._horror_sfx("breaker_slam", 0.95)
            self._horror_sfx("tape_dropout", 0.72)
            self._horror_sfx("lamp_pop", 0.65, -0.3)
            _sfx("m8_breaker_pop", volume=0.38)
            _sfx("glass_shatter", volume=0.36)
        for g in self.guards:
            if g.get("kind") == "witness" and g.get("glimpse"):
                g["hidden"] = True
                g["state"] = "VANISHED"
                g["glimpse_triggered"] = True
                continue
            if g["alive"]:
                g["alerted"] = True
                g["awareness"] = 1.0
                g["state"] = "ALERT"
                g["last_seen_pos"] = (self.pos[0], self.pos[2])
        next_slot = 10 + len(self.guards)
        self.guards.extend(AI.spawn_blackout_wave(
            self.pos, next_slot=next_slot,
            world=self.world, look_fwd=self.look_fwd(), now_t=self.t,
        ))

    def _melee_target(self):
        f = _fwd(self.yaw, 0.0)
        best, best_d = None, MELEE_R
        for g in self.guards:
            if not g["alive"] or g.get("hidden"):
                continue
            dx, dz = g["pos"][0] - self.pos[0], g["pos"][2] - self.pos[2]
            d = math.hypot(dx, dz)
            if 1e-5 < d < best_d and (dx * f[0] + dz * f[2]) / d >= MELEE_CONE:
                best, best_d = g, d
        return best, (f[0], f[2])

    def _melee(self):
        if self.t - self.melee_t < MELEE_GAP:
            return
        self.reloading = 0.0
        self.melee_t = self.t
        self.melee_due = True
        _sfx("melee_swing", volume=0.42)
        if self._fp_active():
            self._fpv.on_melee(MELEE_S)

    def _blood_spray(self, pos, dir_xz=(0.0, 0.0), *, n=16, speed=3.6,
                     heavy=False, dark=False):
        """Directional arterial blood spray + floor/wall decals behind target."""
        bx, by, bz = float(pos[0]), float(pos[1]), float(pos[2])
        dx, dz = float(dir_xz[0]), float(dir_xz[1])
        dn = math.hypot(dx, dz)
        if dn > 1e-4:
            dx, dz = dx / dn, dz / dn
        else:
            dx, dz = 0.0, 0.0
        col_hi = (78, 8, 10) if dark else (118, 14, 16)
        col_lo = (48, 5, 7) if dark else (76, 9, 11)
        for i in range(int(n)):
            self._gore_rng_i += 1
            k = self._gore_rng_i
            ang = math.sin(k * 2.39996) * (0.95 if dn > 0.1 else math.pi)
            if dn > 0.1:
                ca, sa = math.cos(ang), math.sin(ang)
                vx, vz = dx * ca - dz * sa, dx * sa + dz * ca
            else:
                vx, vz = math.cos(k * 2.39996), math.sin(k * 2.39996)
            sp = speed * (0.40 + 0.65 * ((k * 37 % 100) / 100.0))
            vy = 0.35 + 1.85 * ((k * 53 % 100) / 100.0)
            is_drop = (i % 3 != 0)
            self._fx_pool.emit(
                PKIND_SPARK if is_drop else PKIND_DUST,
                (bx, by, bz),
                (vx * sp, vy, vz * sp),
                col=col_hi if (i % 2 == 0) else col_lo,
                size0=0.055 if is_drop else (0.12 if heavy else 0.08),
                size1=0.025 if is_drop else (0.34 if heavy else 0.22),
                life=0.38 + 0.36 * ((k * 19 % 100) / 100.0),
                gravity=9.6 if is_drop else 3.2,
                drag=1.4 if is_drop else 3.0,
                alpha=0.92 if is_drop else 0.72,
            )
        # Floor blood splatter decals slightly downrange
        n_dec = 5 if heavy else 2
        for j in range(n_dec):
            self._gore_rng_i += 1
            k = self._gore_rng_i
            dist = (0.28 + 1.35 * ((k * 41 % 100) / 100.0)) * (1.25 if heavy else 0.9)
            lat = ((k * 29 % 100) / 100.0 - 0.5) * (1.05 if heavy else 0.55)
            fx = bx + dx * dist - dz * lat
            fz = bz + dz * dist + dx * lat
            rad = (0.18 + 0.26 * ((k * 67 % 100) / 100.0)) * (1.25 if heavy else 0.9)
            self._decals.add(
                DKIND_BLOOD, (fx, 0.017, fz), rad,
                col=col_lo if (j % 2) else col_hi,
                yaw=(k * 1.37) % math.tau, life=120.0, alpha=0.94, wet=0.92,
            )
        # Vertical wall splatter behind target when hit near concrete/shelves
        if dn > 0.1 and self.world is not None:
            wd = self.world.ray_world((bx, by, bz), (dx, 0.0, dz), tmax=2.8 if heavy else 2.0)
            if wd < (2.75 if heavy else 1.95):
                wx = bx + dx * (wd - 0.04)
                wz = bz + dz * (wd - 0.04)
                wy = clamp(by + (((self._gore_rng_i * 17) % 100) / 100.0 - 0.4) * 0.4, 0.28, 2.2)
                wyaw = math.atan2(-dx, -dz)
                self._decals.add(
                    DKIND_BLOOD, (wx, wy, wz), 0.36 if heavy else 0.22,
                    col=col_hi, yaw=wyaw, life=140.0, alpha=0.90, wet=0.85, wall=True,
                )

    def _add_screen_gore(self, count=7, *, heavy=False):
        """Splash outer-edge dripping blood droplets (never blocks center crosshair)."""
        for _ in range(int(count)):
            self._gore_rng_i += 1
            k = self._gore_rng_i
            side = -1 if (k % 2 == 0) else 1
            if k % 3 == 0:
                xn = 0.05 + 0.90 * ((k * 37 % 100) / 100.0)
                yn = 0.04 + 0.16 * ((k * 53 % 100) / 100.0) if (k % 6 == 0) else (0.78 + 0.14 * ((k * 43 % 100) / 100.0))
            else:
                xn = (0.03 + 0.18 * ((k * 31 % 100) / 100.0)) if side < 0 else (0.79 + 0.18 * ((k * 31 % 100) / 100.0))
                yn = 0.08 + 0.72 * ((k * 61 % 100) / 100.0)
            rad = (10.0 + 18.0 * ((k * 19 % 100) / 100.0)) * (1.28 if heavy else 0.92)
            drip = (22.0 + 64.0 * ((k * 47 % 100) / 100.0)) * (1.25 if heavy else 0.75)
            self.screen_gore.append((self.t, xn, yn, rad, drip, side))
        if len(self.screen_gore) > 36:
            self.screen_gore = self.screen_gore[-36:]

    def _melee_tick(self):
        if not self.melee_due or self.t - self.melee_t < MELEE_HIT_S:
            return
        self.melee_due = False
        g, (fx, fz) = self._melee_target()
        if g is None:
            return
        gx, gz = AI._dir_of(g["yaw"])
        behind = (gx * fx + gz * fz) > 0.30
        unaware = not g["alerted"]
        self.cam_kick = min(2.2, self.cam_kick + 1.0)
        self.shake = min(1.0, self.shake + 0.40)
        self.hitstop = 0.065
        _sfx("m6_body_thud", volume=0.55)
        _sfx("melee_hit", volume=0.52)
        if g["kind"] == "witness":
            self._blood_spray((g["pos"][0], g["pos"][1] + 1.25, g["pos"][2]),
                              (fx, fz), n=18, speed=3.6, heavy=True, dark=True)
            self._hurt_actor(g, 42, (fx, fz), hit_ctx=dict(
                is_head=False, hit_zone="chest", weapon="melee", dmg=42, hit_ray=(fx, 0.0, fz),
            ))
            return
        if unaware or behind or self.t < g.get("down_until", -9.0):
            dmg = g["hp"]
            if unaware:
                self.toast = (self.t, "SILENT TAKEDOWN")
        else:
            dmg = 48 if g["kind"] == "heavy" else 22
            if g["kind"] != "heavy" and g["hp"] > dmg:
                g["fall_from"] = g.get("pose") or POSES["stand"]
                g["down_t"] = self.t
                g["up_at"] = self.t + 3.2
                g["down_until"] = g["up_at"] + 0.85
        self._blood_spray((g["pos"][0], g["pos"][1] + 1.25, g["pos"][2]),
                          (fx, fz), n=16 if dmg >= g["hp"] else 10, speed=3.4, heavy=(dmg >= g["hp"]))
        self._hurt_actor(g, dmg, (fx, fz), hit_ctx=dict(
            is_head=False, hit_zone="chest", weapon="melee", dmg=dmg, hit_ray=(fx, -0.05, fz),
        ))

    def _fire(self):
        spec = self._spec()
        if self.t - self.last_fire < spec["fire_gap"] or self.wall_k > 0.65:
            return
        if self.mags[self.weapon] <= 0:
            if self.t - self.last_fire > 0.32:
                self.last_fire = self.t
                _sfx("empty_click", volume=0.45)
                self._begin_reload()
            return
        self.mags[self.weapon] -= 1
        self.last_fire = self.t
        self.shots += 1
        self.recoil = min(3.2, self.recoil + spec["kick"])
        self.gun_kick = 1.0
        self.cam_kick = min(2.4, self.cam_kick + spec["kick"] * 1.1)
        self.shake = min(1.0, self.shake + (0.55 if self.weapon == "shotgun" else 0.28))
        self.pitch = clamp(self.pitch + (0.85 if self.weapon == "shotgun" else 0.28), *PITCH_LIM)
        self.yaw = (self.yaw + 0.18 * math.sin(self.shots * 2.39)) % 360.0
        self._fpv.on_shot(self.weapon, pump_delay=0.16)
        if self.weapon == "shotgun":
            _sfx("shotgun_blast", volume=0.58)
            self._pump_snd_at = self.t + 0.22
        else:
            _sfx("gunshot_suppressed", volume=0.42)
        AI.notify_noise(self.guards, (self.pos[0], self.pos[2]), spec["noise_r"],
                        self.t, lethal_loud=not spec["suppressed"])

        o, base_d = self._aim_ray()
        rgt = _rgt(self.yaw)
        up = _cross(base_d, rgt)
        n_pel = spec["pellets"]
        sp_ang = spec["spread"] * (0.62 if self.ads > 0.5 else 1.0) * (0.75 if self.crouching else 1.0)
        for pi in range(n_pel):
            if n_pel == 1:
                jx = math.sin(self.shots * 11.3) * sp_ang * self.recoil * 0.35
                jy = math.cos(self.shots * 7.7) * sp_ang * self.recoil * 0.35
            else:
                ang = pi * (math.tau / float(n_pel)) + self.shots * 0.7
                rad = (0.35 if pi == 0 else (0.72 if pi % 2 else 1.0)) * sp_ang
                jx, jy = math.cos(ang) * rad, math.sin(ang) * rad
            d = _unit((base_d[0] + rgt[0] * jx + up[0] * jy,
                       base_d[1] + rgt[1] * jx + up[1] * jy,
                       base_d[2] + rgt[2] * jx + up[2] * jy))
            best = self.world.ray_world(o, d, tmax=60.0)
            best_g, head, best_zone = None, False, "chest"
            for g in self.guards:
                if not g["alive"]:
                    continue
                gx, gy0, gz = g["pos"]
                for dy, rad_s, is_h, zname in AI.guard_spheres(g):
                    hit = _ray_sphere(o, d, (gx, gy0 + dy, gz), rad_s)
                    if hit is not None and hit < best:
                        best, best_g, head, best_zone = hit, g, is_h, zname
            end = (o[0] + d[0] * best, o[1] + d[1] * best, o[2] + d[2] * best)
            src = o if (self._fp_active() and best < 1.0) else (self._muzzle or o)
            if pi < 4:
                self.tracers.append((self.t, src, end,
                                     (255, 224, 152) if self.weapon == "shotgun" else (246, 208, 138)))
            if best_g is None:
                if pi < 3:
                    self.sparks.append((self.t, end))
                    self.impacts.append((self.t, end, "dust"))
                    n_xz = (o[0] - end[0], o[2] - end[2]) if end[1] > 0.22 else None
                    self._decals.add_pock(end, normal_xz=n_xz, material="concrete",
                                          radius=0.08, life=45.0)
                if pi == 0:
                    _sfx("concrete_impact", volume=0.34)
                continue
            unaware = not best_g["alerted"]
            dmg = spec["dmg"] * (spec["head_mul"] if head else 1.0) * (spec["stealth_mul"] if unaware else 1.0)
            self.impacts.append((self.t, end, "blood"))
            if pi == 0 or (self.weapon == "shotgun" and pi % 2 == 0):
                is_sg = (self.weapon == "shotgun")
                self._blood_spray(
                    end, (d[0], d[2]),
                    n=(14 if is_sg else 9) + (8 if head else 0),
                    speed=4.8 if is_sg else 3.2,
                    heavy=(is_sg or head),
                    dark=(best_g.get("kind") == "witness"),
                )
            if pi == 0:
                _sfx("m6_headshot" if head else "bullet_impact_enemy", volume=0.52)
            self._hurt_actor(best_g, int(round(dmg)), (d[0], d[2]), hit_ctx=dict(
                is_head=head, hit_zone=best_zone, hit_pos=end, hit_ray=d,
                weapon="shotgun" if self.weapon == "shotgun" else "smg",
                dmg=dmg, hit_dist=best,
            ))

    def _hurt_actor(self, g, dmg, hit_dir, hit_ctx=None):
        ctx = hit_ctx or {}
        if g.get("kind") == "witness":
            heavy = (ctx.get("weapon") in ("shotgun", "melee")) or bool(ctx.get("is_head"))
            ev = AI.apply_witness_damage(
                g, dmg, self.t, heavy=heavy, source_xz=(self.pos[0], self.pos[2]),
            )
            g["hit_t"] = self.t
            g["hit_dir"] = hit_dir
            if dmg >= 1.5 or ev in ("stagger", "banish"):
                self.hit_mark = self.t
                self.hit_kind = "head" if ev in ("stagger", "banish") else "hit"
                if ev in ("stagger", "banish") or dmg >= 12:
                    self._blood_spray(
                        (g["pos"][0], g["pos"][1] + 1.22, g["pos"][2]),
                        hit_dir, n=22 if ev == "banish" else 12,
                        speed=4.4 if ev == "banish" else 3.0,
                        heavy=(ev in ("stagger", "banish")), dark=True,
                    )
            if ev == "stagger":
                self._horror_sfx("witness_shriek", 0.56, self._pan_for(g["pos"]))
            elif ev == "banish":
                self._horror_sfx("witness_banish", 0.92, self._pan_for(g["pos"]))
                self.glitch_t = max(self.glitch_t, 0.65)
                if not g.get("glimpse"):
                    self.toast = (self.t, "IT RETREATED  //  MOVE")
            return
        prev_hp = g["hp"]
        g["hp"] -= dmg
        g["hit_t"] = self.t
        g["hit_dir"] = hit_dir
        g["alerted"] = True
        g["awareness"] = 1.0
        g["state"] = "ALERT"
        g["last_seen_pos"] = (self.pos[0], self.pos[2])
        self.hit_mark = self.t
        self.hit_kind = "kill" if g["hp"] <= 0 else ("head" if ctx.get("is_head") else "hit")
        if g["hp"] <= 0 and g["alive"]:
            g["alive"] = False
            g["dead_t"] = self.t
            dctx = dict(ctx)
            dctx.setdefault("dmg", dmg)
            dctx["overkill"] = max(0.0, dmg - prev_hp)
            g["death_ctx"] = dctx
            is_blast = (ctx.get("weapon") == "shotgun") or bool(ctx.get("is_head"))
            self._blood_spray(
                (g["pos"][0], g["pos"][1] + 1.22, g["pos"][2]),
                hit_dir, n=26 if is_blast else 16,
                speed=5.2 if is_blast else 3.6, heavy=True,
            )

    # ── AI callbacks ───────────────────────────────────────────────────
    def on_guard_alert(self, g):
        _sfx("m8_pa_squelch", volume=0.30)
        self._horror_sfx("whisper_static", 0.42)

    def on_guard_shot(self, g, src, p_chest, dist):
        moving = math.hypot(*self.vel) > 1.2
        p_hit = clamp(0.62 - dist * 0.014 - (0.14 if moving else 0.0)
                      - (0.10 if self.crouching else 0.0), 0.16, 0.82)
        roll = (math.sin(self.t * 89.3 + g["slot"] * 17.1) + 1.0) * 0.5
        hit = roll < p_hit
        wob = 0.0 if hit else 0.85
        dst = (p_chest[0] + math.sin(self.t * 9.1 + g["slot"]) * wob,
               p_chest[1] + 0.16,
               p_chest[2] + math.cos(self.t * 7.3 + g["slot"]) * wob)
        self.tracers.append((self.t, src, dst, (255, 198, 128)))
        g["shot_dir"] = tuple(dst[i] - src[i] for i in range(3))
        _sfx("gunshot_rifle", volume=0.46)
        if not hit:
            _sfx("m6_whiz", volume=0.30)
            return
        self._damage_player(g["dmg"], g["pos"])

    def on_witness_strike(self, g):
        _sfx("melee_hit", volume=0.66)
        _sfx("radio_static", volume=0.58)
        self._horror_sfx("witness_lunge", 0.95)
        self._horror_sfx("breath_panic", 0.85)
        self.glitch_t = max(self.glitch_t, 0.95)
        self.tinnitus_t = max(self.tinnitus_t, 1.45)
        self.shake = 1.0
        self.cam_kick = min(3.2, self.cam_kick + 2.4)
        self._add_screen_gore(11, heavy=True)
        if not getattr(STATE, "reduced_motion", False):
            side = 1.0 if (int(self.t * 31) % 2 == 0) else -1.0
            self.yaw = (self.yaw + side * 6.5) % 360.0
            self.trauma_roll = side * 8.5
        self._damage_player(g["dmg"], g["pos"])

    def _damage_player(self, dmg, src_pos):
        p = STATE.player
        if p is None or self.dying:
            return
        p.hp = max(0, p.hp - int(dmg))
        self.hurt = min(1.0, self.hurt + 0.28 + dmg * 0.018)
        self.last_hurt = self.t
        if dmg >= 18:
            self._add_screen_gore(5, heavy=(dmg >= 32))
        bearing = _wrap(_w.yaw_to(self.pos, src_pos) - self.yaw)
        self.dmg_marks.append((self.t, bearing))
        if p.hp <= 0 and not self.dying:
            self.dying = True
            self.death_t = 0.0
            self.firing = self.aiming = False
            _sfx("m8_dead_carrier", volume=0.55)

    # ── update ─────────────────────────────────────────────────────────
    def update(self, keys=None):
        if not self._active or self.paused:
            return
        dt = clamp(float(getattr(STATE, "dt", 1.0 / 60.0) or (1.0 / 60.0)), 0.0, 0.05)
        if self.hitstop > 0.0:
            self.hitstop -= dt
            dt *= 0.15
        self.t += dt

        if self.t >= self._drip_next:
            self._drip_next = self.t + 5.2 + (int(self.t * 17) % 4)
            _sfx("drip_echo", volume=0.14)

        if self.in_briefing:
            self._audio.update(dt, dread=0.18, witness_dist=999.0, hunted=False,
                               lights_dim=0.6, lamp_near=False, low_hp=False, paused=False)
            return

        if self.dying:
            self.death_t += dt
            if self.death_t >= 2.2:
                self.reset_state(from_checkpoint=self._checkpoint_twist)
            return

        self._adopt_external_rect()
        try:
            from mobile import aim_assist as _mob_aa, is_mobile as _is_mob
            if _is_mob():
                ey, tg, fv, _d = self.camera()
                _mob_aa.apply_3d_aim_assist(
                    self, dt, enemies=self.guards, camera=(ey, tg, fv),
                    yaw_sign=1.0, pitch_sign=1.0, pitch_clamp=PITCH_LIM,
                )
        except Exception:
            pass

        if self.swap_to is not None:
            u = (self.t - self.swap_t) / SWAP_S
            if u >= 0.5 and self.weapon != self.swap_to:
                self.weapon = self.swap_to
            if u >= 1.0:
                self.swap_to = None

        self.ads += ((1.0 if self.aiming and self.reloading <= 0.0 and self.swap_to is None else 0.0)
                     - self.ads) * min(1.0, dt * 12.0)
        up = (self.ads > 0.25 or self.firing or self.t - self.last_fire < 0.65)
        punching = (self.t - self.melee_t) < MELEE_S * 0.85
        up_w = 0.0 if (self.sprint or self.reloading > 0.0 or self.swap_to is not None or punching or not up) else 1.0
        self.gun_up += (up_w - self.gun_up) * min(1.0, dt * 15.0)

        self._update_flashlight(dt)
        self._move(keys, dt)
        self._update_boom(dt)
        self._update_wall_k(dt)

        rgt_v = _rgt(self.yaw)
        strafe_v = self.vel[0] * rgt_v[0] + self.vel[1] * rgt_v[2]
        spec = self._spec()
        rel_prog = (1.0 - self.reloading / spec["reload_s"]) if self.reloading > 0.0 else 0.0
        swap_u = clamp((self.t - self.swap_t) / SWAP_S, 0.0, 1.0) if self.swap_to is not None else 1.0
        self._fpv.update(
            dt,
            weapon=self.weapon,
            walk_speed=math.hypot(*self.vel),
            strafe_speed=strafe_v,
            walk_phase=self.gait * math.tau,
            sprint=self.sprint,
            ads=self.ads,
            reloading=self.reloading > 0.0,
            reload_prog=rel_prog,
            reload_dry=self.reload_dry,
            swapping=self.swap_to is not None,
            swap_u=swap_u,
            wall_k=self.wall_k,
            py=self.pos[1],
        )

        if self._pump_snd_at > 0.0 and self.t >= self._pump_snd_at:
            self._pump_snd_at = -9.0
            _sfx("shotgun_pump", volume=0.45)

        if self.reloading > 0.0:
            self.reloading = max(0.0, self.reloading - dt)
            if self.weapon == "shotgun":
                done_sh = int(rel_prog * float(WPN_SPECS["shotgun"]["mag"]))
                if done_sh > self._reload_shells_done and self.reloading > 0.15:
                    self._reload_shells_done = done_sh
                    _sfx("shell_insert", volume=0.38)
            if self.reloading <= 0.0:
                need = spec["mag"] - self.mags[self.weapon]
                take = min(need, self.reserves[self.weapon])
                self.mags[self.weapon] += take
                self.reserves[self.weapon] -= take
                if self.weapon == "shotgun" and self.reload_dry:
                    _sfx("shotgun_pump", volume=0.45)

        if self.firing and self.reloading <= 0.0 and self.swap_to is None and not punching:
            if self.mags[self.weapon] <= 0 and self.reserves[self.weapon] <= 0:
                self._melee()
            else:
                self._fire()

        self._melee_tick()
        self._step_molotovs_and_fires(dt)
        self._loot_bodies()

        # Vault 114 auto-breach sensor on the mandatory south chute (cols 8..9, row >= 4.5)
        if not self.twist and 22.4 <= self.pos[0] <= 28.0 and self.pos[2] <= -12.6:
            self._trigger_twist()

        # Single concise Y-6 transcript card (no rapid multi-card cycling)
        if self.twist and self.twist_idx == 0 and (self.t - self.twist_line_t) >= TWIST_CARD_HOLD_S:
            self.twist_idx = len(_TWIST_LINES)

        self._check_dread_beats()
        self.awareness_peak, self.witness_dist = AI.update_actors(self, self.world, dt)
        self._drain_ai_events()

        # Retreating Witness leaves a wet crimson-black drip trail into the dark
        if self.t >= self._wit_drip_next:
            for g in self.guards:
                if (g.get("kind") == "witness" and g.get("alive") and not g.get("hidden")
                        and g.get("state") == "RETREAT"):
                    self._wit_drip_next = self.t + 0.22
                    self._gore_rng_i += 1
                    gx, _gy, gz = g["pos"]
                    rad = 0.14 + 0.14 * ((self._gore_rng_i * 37 % 100) / 100.0)
                    self._decals.add(
                        DKIND_BLOOD, (gx, 0.016, gz), rad,
                        col=(58, 7, 9), yaw=(self._gore_rng_i * 1.1) % math.tau,
                        life=120.0, alpha=0.92, wet=0.95,
                    )
                    break

        self.recoil = max(0.0, self.recoil - dt * 6.0)
        self.gun_kick = max(0.0, self.gun_kick - dt * 13.0)
        self.cam_kick *= math.exp(-dt * 11.0)
        self.shake = max(0.0, self.shake - dt * 4.5)
        self.glitch_t = max(0.0, self.glitch_t - dt)
        self.tinnitus_t = max(0.0, self.tinnitus_t - dt)
        self.trauma_roll *= math.exp(-dt * 7.5)
        self.hurt = max(0.0, self.hurt - dt * 1.15)
        p = STATE.player
        hp_frac = (p.hp / float(max(1, getattr(p, "max_hp", 115) or 115))) if p is not None else 1.0
        wit_prox = clamp((16.0 - self.witness_dist) / 12.5, 0.0, 1.0)
        base_dread = 0.42 if self.twist else 0.14
        dark_add = 0.12 if (self.twist and not self.flashlight_on) else 0.0
        want_dread = clamp(
            base_dread + wit_prox * 0.56 + self.awareness_peak * 0.22
            + (1.0 - hp_frac) * 0.24 + self.hurt * 0.30 + dark_add
            + (0.20 if self._witness_enraged else 0.0),
            0.0, 1.0,
        )
        self.dread += (want_dread - self.dread) * min(1.0, dt * (3.6 if want_dread > self.dread else 1.1))
        blackout_dark = self.twist and (self.t - self.twist_t) < BLACKOUT_DARK_S
        profiles = getattr(W, "LAMP_PROFILES", None) or ()
        lamp_near = False
        if not blackout_dark:
            for li, (lx, _ly, lz, _ph) in enumerate(W.LAMPS):
                prof = profiles[li] if li < len(profiles) else "dim_sodium"
                if isinstance(prof, dict):
                    prof = prof.get("kind", "dim_sodium")
                if li in self.popped_lamps or prof == "dead":
                    continue
                if math.hypot(self.pos[0] - lx, self.pos[2] - lz) <= 6.5:
                    lamp_near = True
                    break
        lights_dim = 1.0 if blackout_dark else (0.85 if self.twist else min(0.85, 0.35 + 0.15 * len(self.popped_lamps)))
        self._audio.update(
            dt,
            dread=self.dread,
            witness_dist=self.witness_dist,
            hunted=self._witness_hunted,
            lights_dim=lights_dim,
            lamp_near=lamp_near,
            low_hp=hp_frac < 0.40,
            paused=self.paused,
        )

        self._decals.update(dt)
        px, py, pz = self.pos
        if self._track_pos is not None:
            step = math.hypot(px - self._track_pos[0], pz - self._track_pos[1])
            self._track_dist += step
            if self._track_dist >= 0.85:
                self._track_dist = 0.0
                self._track_side = -self._track_side
                self._decals.add_bootprint((px, py, pz), math.radians(self.yaw),
                                           side=self._track_side, surface="wet", life=20.0)
        self._track_pos = (px, pz)

        now = self.t
        self.tracers = [x for x in self.tracers if now - x[0] < 0.09]
        self.sparks = [x for x in self.sparks if now - x[0] < 0.42]
        self.impacts = [x for x in self.impacts if now - x[0] < 0.55]
        self.dmg_marks = [m for m in self.dmg_marks if now - m[0] < 0.90]
        self.screen_gore = [s for s in self.screen_gore if now - s[0] < SCREEN_GORE_LIFE_S]

        ex, _ey, ez = self.world.exit_pos
        if math.hypot(px - ex, pz - ez) <= 1.75:
            if self.twist:
                self.finish()
            else:
                self._trigger_twist()

    def _move(self, keys, dt):
        k = keys if keys is not None else pygame.key.get_pressed()

        def down(*codes):
            try:
                return any(k[c] for c in codes)
            except Exception:
                return False

        fwd_in = (1 if down(pygame.K_w, pygame.K_UP) else 0) - (1 if down(pygame.K_s, pygame.K_DOWN) else 0)
        side_in = (1 if down(pygame.K_d, pygame.K_RIGHT) else 0) - (1 if down(pygame.K_a, pygame.K_LEFT) else 0)
        self.sprint = (down(pygame.K_LSHIFT, pygame.K_RSHIFT) and fwd_in > 0
                       and self.ads < 0.25 and not self.firing and not self.crouching)
        f = _fwd(self.yaw, 0.0)
        rgt = _rgt(self.yaw)
        mx = f[0] * fwd_in + rgt[0] * side_in
        mz = f[2] * fwd_in + rgt[2] * side_in
        n = math.hypot(mx, mz)
        if self.sprint:
            speed = SPRINT
        elif self.crouching:
            speed = CROUCH_WALK
        elif self.ads > 0.5:
            speed = AIM_WALK
        else:
            speed = WALK
        want = (mx / n * speed, mz / n * speed) if n > 1e-6 else (0.0, 0.0)
        a = min(1.0, dt * 16.0)
        self.vel = (self.vel[0] + (want[0] - self.vel[0]) * a,
                    self.vel[1] + (want[1] - self.vel[1]) * a)
        nx, nz = self.world.move_capsule(self.pos[0], self.pos[2],
                                         self.vel[0] * dt, self.vel[1] * dt, r=W.BODY_R)
        self.pos = (nx, 0.0, nz)
        self._sync_player_rect()

        sp = math.hypot(*self.vel)
        self.stride += sp * dt
        self.gait += sp * dt / clamp(0.75 + 0.36 * sp, 1.0, 2.7)
        step = int(self.stride / (1.05 if self.crouching else 0.86))
        if step != self._step_i:
            self._step_i = step
            mat = W.surface_material(nx, nz)
            vol = 0.14 if self.crouching else (0.34 if self.sprint else 0.22)
            try:
                audio.play_footstep(mat, volume=vol, walk=not self.sprint)
            except Exception:
                pass
            if not self.crouching and sp > 2.2:
                AI.notify_noise(self.guards, (nx, nz), 9.5 if self.sprint else 4.2, self.t)

        torso = self.yaw + BLADE
        hips = torso
        if sp > 0.4:
            rel = _wrap(math.degrees(math.atan2(self.vel[0], self.vel[1])) - self.yaw)
            if abs(rel) > 100.0:
                rel = _wrap(rel - 180.0)
            hips = torso + clamp(_wrap(rel - BLADE), -HIP_TURN, HIP_TURN)
        self.body_yaw = _w.yaw_mix(self.body_yaw, hips, min(1.0, dt * 18.0))
        lag = _wrap(hips - self.body_yaw)
        if abs(lag) > 36.0:
            self.body_yaw = (hips - math.copysign(36.0, lag)) % 360.0
        self.twist_body = clamp(_wrap(torso - self.body_yaw), -52.0, 52.0)
        self._anim_ctl().update(
            dt, vel_xz=self.vel, yaw_deg=self.body_yaw,
            aiming=(self.ads > 0.3 or self.t - self.last_fire < 0.45),
            sprint=self.sprint, crouch=self.crouching,
            floor_fn=self.world.ground_y, pos=self.pos,
        )

    def _step_molotovs_and_fires(self, dt):
        keep_m = []
        for pos, vel in self.molotovs:
            vel[1] -= 15.0 * dt
            nx, ny, nz = pos[0] + vel[0] * dt, pos[1] + vel[1] * dt, pos[2] + vel[2] * dt
            hit = ny <= 0.12 or self.world.blocked(nx, nz, r=0.14, y0=max(0.05, ny - 0.1), y1=ny + 0.15)
            if hit:
                fx, fz = pos[0], pos[2]
                self.fires.append([fx, fz, self.t + 8.5, int(self.t * 100) + len(self.fires)])
                self.shake = min(1.0, self.shake + 0.45)
                _sfx("glass_shatter", volume=0.52)
                _sfx("molotov_explode", volume=0.55)
                AI.notify_noise(self.guards, (fx, fz), 24.0, self.t, lethal_loud=True)
            else:
                pos[0], pos[1], pos[2] = nx, ny, nz
                keep_m.append([pos, vel])
        self.molotovs = keep_m

        keep_f = []
        for fx, fz, end_t, seed in self.fires:
            if self.t >= end_t:
                continue
            keep_f.append([fx, fz, end_t, seed])
            for g in self.guards:
                if not g["alive"]:
                    continue
                if math.hypot(g["pos"][0] - fx, g["pos"][2] - fz) <= 2.35:
                    if g["kind"] == "witness" and self.t - g["stagger_t"] > 1.1:
                        g["stagger_t"] = self.t
                    self._hurt_actor(g, 28.0 * dt, (0.0, 0.0), hit_ctx=dict(
                        is_head=False, hit_zone="chest", weapon="fire", dmg=28.0 * dt,
                    ))
        self.fires = keep_f

    def _loot_bodies(self):
        px, _py, pz = self.pos
        for g in self.guards:
            if g["alive"] or not g.get("mags"):
                continue
            if math.hypot(g["pos"][0] - px, g["pos"][2] - pz) > LOOT_R:
                continue
            k9_room = WPN_SPECS["k9_smg"]["reserve_cap"] - self.reserves["k9_smg"]
            sg_room = WPN_SPECS["shotgun"]["reserve_cap"] - self.reserves["shotgun"]
            if k9_room <= 0 and sg_room <= 0:
                continue
            g["mags"] -= 1
            add_k9 = min(8, k9_room)
            add_sg = min(1, sg_room)
            self.reserves["k9_smg"] += add_k9
            self.reserves["shotgun"] += add_sg
            self.toast = (self.t, f"+{add_k9} K-9  +{add_sg} 12GA")
            _sfx("pickup", volume=0.40)

    def _update_wall_k(self, dt):
        x, y, z = self.pos
        f = _fwd(self.yaw, self.pitch)
        rgt = _rgt(self.yaw)
        h = 1.02 if self.crouching else 1.34
        best = 2.0
        for o in ((x, y + h, z), (x + rgt[0] * 0.14, y + h, z + rgt[2] * 0.14)):
            hit = self.world.ray_world(o, f, tmax=2.0)
            if hit < best:
                best = hit
        want = _smooth(clamp((1.05 - best) / (1.05 - 0.58), 0.0, 1.0))
        rate = 18.0 if want > self.wall_k else 12.0
        self.wall_k = clamp(self.wall_k + (want - self.wall_k) * min(1.0, dt * rate), 0.0, 1.0)

    def _boom_raw(self):
        back, right, up = (BOOM[i] + (BOOM_ADS[i] - BOOM[i]) * self.ads for i in range(3))
        x, y, z = self.pos
        eye_h = EYE_CROUCH if self.crouching else EYE_STAND
        pivot = (x, y + eye_h + up, z)
        f = _fwd(self.yaw, self.pitch)
        rgt = _rgt(self.yaw)
        right = self.world.boom_clear(pivot, rgt, right, 0.0)
        shoulder = (pivot[0] + rgt[0] * right, pivot[1], pivot[2] + rgt[2] * right)
        d = (-f[0], -f[1], -f[2])
        return shoulder, d, self.world.boom_clear(shoulder, d, back, 0.35)

    def _update_boom(self, dt):
        _sh, _d, raw_d = self._boom_raw()
        if raw_d <= self._boom_d:
            self._boom_d = raw_d
        else:
            self._boom_d += (raw_d - self._boom_d) * min(1.0, dt * 12.0)

    def camera(self):
        x, y, z = self.pos
        eye_h = EYE_CROUCH if self.crouching else EYE_STAND
        reduced = bool(getattr(STATE, "reduced_motion", False))
        wit_k = clamp((10.5 - self.witness_dist) / 8.0, 0.0, 1.0)
        fov_tight = 4.5 * wit_k * (1.0 - self.ads)
        tremor = 0.0 if reduced else (0.0045 * (self.dread ** 2))
        if self._fp_active():
            bob_r, bob_u, nod_p, _roll, fov_d = self._fpv.camera_offsets()
            rgt = _rgt(self.yaw)
            eye = (x + rgt[0] * bob_r, y + eye_h + bob_u, z + rgt[2] * bob_r)
            if not reduced and (self.shake > 0.0 or tremor > 0.0):
                k = 0.022 * self.shake + tremor
                eye = (eye[0] + math.sin(self.t * 71.0) * k,
                       eye[1] + math.sin(self.t * 59.0 + 1.3) * k,
                       eye[2] + math.sin(self.t * 83.0 + 2.1) * k)
            fv = _fwd(self.yaw, clamp(self.pitch + 0.85 * self.cam_kick + nod_p, *PITCH_LIM))
            tgt = (eye[0] + fv[0] * 12.0, eye[1] + fv[1] * 12.0, eye[2] + fv[2] * 12.0)
            fov = (FOV_FP + (FOV_FP_ADS - FOV_FP) * self.ads
                   + fov_d * (1.0 - self.ads) - 1.3 * self.cam_kick - fov_tight)
            return eye, tgt, fov, 0.0
        shoulder, d, raw_d = self._boom_raw()
        dist = min(raw_d, self._boom_d)
        eye = (shoulder[0] + d[0] * dist,
               max(0.32, shoulder[1] + d[1] * dist),
               shoulder[2] + d[2] * dist)
        if not reduced and (self.shake > 0.0 or tremor > 0.0):
            k = 0.028 * self.shake + tremor
            eye = (eye[0] + math.sin(self.t * 71.0) * k,
                   eye[1] + math.sin(self.t * 59.0 + 1.3) * k,
                   eye[2] + math.sin(self.t * 83.0 + 2.1) * k)
        fv = _fwd(self.yaw, clamp(self.pitch + 0.9 * self.cam_kick, *PITCH_LIM))
        tgt = (eye[0] + fv[0] * 12.0, eye[1] + fv[1] * 12.0, eye[2] + fv[2] * 12.0)
        if self.dying:
            k = clamp(self.death_t / 1.2, 0.0, 1.0)
            eye = (eye[0], eye[1] + 1.2 * k, eye[2])
            tgt = (x, y + 0.35, z)
        fov = FOV + (FOV_ADS - FOV) * self.ads - 1.3 * self.cam_kick - fov_tight
        return eye, tgt, fov, dist

    def _aim_ray(self):
        eye, _tgt, _fov, dist = self.camera()
        f = _fwd(self.yaw + self.recoil * 0.25, self.pitch + self.recoil * 0.85)
        o = (eye[0] + f[0] * dist, eye[1] + f[1] * dist, eye[2] + f[2] * dist)
        return o, f

    # ── renderer & drawing ─────────────────────────────────────────────
    def _ensure_renderer(self):
        try:
            from mobile import is_mobile
            mob = is_mobile()
        except Exception:
            mob = False
        if self._r is None:
            w, h = (480, 336) if mob else (720, 504)
            r = Renderer(w, h, fog=(8, 10, 15), fog_start=5.5, fog_end=26.0)
            if getattr(r, "backend", "") != "gl":
                r.resize(400, 280)
                w, h = 400, 280
            self._r = r
            self._buf = pygame.Surface((w, h))
            self._baked_key = None
        return self._r, self._buf

    def _build_lights_and_pools(self, tm):
        sec = self.t
        twist = self.twist
        blackout_dark = twist and (self.t - self.twist_t) < BLACKOUT_DARK_S
        lights = []
        pools = []
        bulbs = Mesh()
        profiles = getattr(W, "LAMP_PROFILES", None) or ()

        for i, (lx, ly, lz, ph) in enumerate(W.LAMPS):
            prof = profiles[i] if i < len(profiles) else ("flicker" if i in (0, 2) else "dim_sodium")
            if isinstance(prof, dict):
                prof = prof.get("kind", "dim_sodium")
            dead = (i in self.popped_lamps) or (prof == "dead")
            if blackout_dark or dead:
                bcol = (18, 16, 18) if dead else (24, 14, 14)
            elif twist:
                # Dying intermittent bulkhead crimson strobes — dark Soviet red, zero neon clip
                wave = math.sin(sec * 4.4 + ph * 1.7) * 0.5 + 0.5
                gate = 1.0 if math.sin(sec * 1.35 + i * 2.1) > -0.25 else 0.0
                p_k = gate * (0.14 + 0.86 * (wave ** 1.8))
                if p_k > 0.08:
                    lights.append({"pos": (lx, ly - 0.18, lz), "color": (218, 48, 40),
                                   "intensity": 1.45 * p_k, "range": 13.0, "kind": "point"})
                    pools.append({"pos": (lx, ly, lz), "range": 7.0,
                                  "color": (196, 36, 32), "hot": (232, 92, 78),
                                  "intensity": 0.95 * p_k})
                bcol = (int(214 * max(0.10, p_k)), int(40 * max(0.10, p_k)), int(36 * max(0.10, p_k)))
            else:
                flick = 1.0
                if prof == "flicker":
                    if math.sin(sec * 17.3 + i) > 0.58 and math.sin(sec * 3.1 + i * 0.7) > -0.1:
                        flick = 0.10
                    elif math.sin(sec * 29.0 + i * 1.9) > 0.86:
                        flick = 0.40
                elif i == 0 and math.sin(sec * 13.1) > 0.82:
                    flick = 0.40
                if prof == "cold_vault":
                    col = (158, 188, 222)
                    pcol, phot = (142, 172, 210), (206, 226, 246)
                    inten, rng = 1.05 * flick, 11.2
                else:
                    col = (234, 184, 116)
                    pcol, phot = (224, 170, 98), (250, 212, 148)
                    inten, rng = 1.15 * flick, 12.0
                if flick > 0.14:
                    lights.append({"pos": (lx, ly - 0.18, lz), "color": col,
                                   "intensity": inten, "range": rng, "kind": "point"})
                    pools.append({"pos": (lx, ly, lz), "range": rng * 0.62,
                                  "color": pcol, "hot": phot,
                                  "intensity": 0.82 * flick})
                bcol = (int(col[0] * 0.82 * max(0.14, flick)),
                        int(col[1] * 0.82 * max(0.14, flick)),
                        int(col[2] * 0.82 * max(0.14, flick)))
            bulbs.add(box(0.62, 0.06, 0.30, bcol, center=(lx, ly - 0.02, lz), emissive=True))

        # Security Post CRT dim phosphor bounce
        dx, _dy, dz = W.DESK_POS
        crt_flick = 0.15 if blackout_dark else (0.52 + 0.08 * math.sin(sec * 23.0))
        lights.append({"pos": (dx - 0.2, 1.25, dz - 0.4), "color": (60, 194, 118),
                       "intensity": crt_flick, "range": 5.8, "kind": "point"})

        # Manifest 114 muted archival tungsten inspection lamp (grounded Y-6 paperwork)
        cx, _cy, cz = self.world.crate_pos
        if not blackout_dark:
            cp = 0.86 + 0.14 * math.sin(sec * 11.7)
            lights.append({"pos": (cx, 0.92, cz),
                           "color": (218, 170, 110) if twist else (208, 172, 122),
                           "intensity": (0.48 if twist else 0.28) * cp,
                           "range": 5.0 if twist else 4.0, "kind": "point"})

        # East Loading Bay cracked shutter: cold storm blue + subtle EXIT emerald
        ex, _ey, ez = self.world.exit_pos
        lights.append({"pos": (ex + 0.6, 1.5, ez), "color": (86, 138, 212),
                       "intensity": 0.58 if blackout_dark else 0.95, "range": 9.0, "kind": "point"})
        lights.append({"pos": (ex + 0.5, 2.45, ez), "color": (68, 218, 124),
                       "intensity": 1.05 if (twist and not blackout_dark) else (0.34 if blackout_dark else 0.58),
                       "range": 6.6, "kind": "point"})

        # Parked KRAP van dim headlights silhouetting the Loading Bay
        vx, _vy, vz = W.VAN_POS
        if not blackout_dark:
            lights.append({"pos": (vx + 2.5, 0.95, vz), "dir": (0.96, -0.22, 0.0),
                           "cone": math.cos(math.radians(32.0)),
                           "color": (232, 206, 160), "intensity": 0.58 if twist else 1.05,
                           "range": 10.5, "kind": "spot"})

        # Biribel's off-axis weapon-mounted tactical flashlight (crosshair-converged,
        # 34 deg cone clears gl.py's 0.12 cosine penumbra; peak balanced for
        # textured Crate 114 at 2 m + wide corridor bounce spill so [T] carves hallways).
        if self.flashlight_on and self.flash_mul > 0.05 and not self.dying:
            o_aim, d_aim = self._aim_ray()
            d_hit = min(26.0, self.world.ray_world(o_aim, d_aim, tmax=26.0))
            f = _fwd(self.yaw, self.pitch)
            rgt = _rgt(self.yaw)
            eye_h = EYE_CROUCH if self.crouching else EYE_STAND
            chest_o = (self.pos[0] + rgt[0] * 0.20, eye_h - 0.14, self.pos[2] + rgt[2] * 0.20)
            wall_d = self.world.ray_world(chest_o, f, tmax=2.0)
            fwd_off = max(0.18, min(0.98, wall_d - 0.22))
            lpos = (chest_o[0] + f[0] * fwd_off, chest_o[1] + f[1] * fwd_off, chest_o[2] + f[2] * fwd_off)
            if d_hit > fwd_off + 0.8:
                aim_pt = (o_aim[0] + d_aim[0] * d_hit,
                          o_aim[1] + d_aim[1] * d_hit,
                          o_aim[2] + d_aim[2] * d_hit)
                ldir = _unit((aim_pt[0] - lpos[0], aim_pt[1] - lpos[1], aim_pt[2] - lpos[2]))
            else:
                ldir = f
            bat_k = 0.45 + 0.55 * min(1.0, self.flash_battery / 0.35)
            low_shift = 1.0 - clamp(self.flash_battery / FLASH_LOW_THRESH, 0.0, 1.0)
            fl_col = (int(232 + 16 * low_shift),
                      int(238 - 22 * low_shift),
                      int(248 - 76 * low_shift))
            lights.insert(0, {
                "pos": lpos,
                "dir": ldir,
                "cone": math.cos(math.radians(34.0)),
                "color": fl_col,
                "intensity": (12.2 if twist else 10.6) * bat_k * self.flash_mul,
                "range": 26.0 * (0.76 + 0.24 * bat_k),
                "kind": "spot",
                "shadow": True,
            })
            # Wide soft mid-range floor/wall bounce spill (no shadow map)
            spill_d = min(3.4, max(0.0, self.world.ray_world(lpos, f, tmax=4.0) - 0.65))
            if spill_d > 1.2:
                sp_pos = (lpos[0] + f[0] * spill_d, max(0.75, lpos[1] - 0.15), lpos[2] + f[2] * spill_d)
                lights.append({
                    "pos": sp_pos,
                    "dir": _unit((f[0], -0.10, f[2])),
                    "cone": math.cos(math.radians(52.0)),
                    "color": (212, 222, 236),
                    "intensity": (2.6 if twist else 2.2) * bat_k * self.flash_mul,
                    "range": 19.0 * (0.76 + 0.24 * bat_k),
                    "kind": "spot",
                })
        # Subtle close silhouette fill so Biribel's shoulders read cleanly against dark concrete
        lights.append({
            "pos": (self.pos[0], 1.35, self.pos[2]),
            "color": (162, 174, 196), "intensity": 0.11, "range": 3.0, "kind": "point",
        })
        if self.t - self.last_fire < 0.055 and self._muzzle:
            lights.append({
                "pos": self._muzzle,
                "color": (255, 206, 128),
                "intensity": 2.4 if self.weapon == "shotgun" else 1.35,
                "range": 8.5 if self.weapon == "shotgun" else 5.0,
                "kind": "point",
            })

        # Active Molotov fire lights
        for fx, fz, _end_t, seed in self.fires:
            flk = 0.82 + 0.18 * math.sin(sec * 18.0 + seed)
            lights.append({"pos": (fx, 0.85, fz), "color": (255, 134, 48),
                           "intensity": 2.1 * flk, "range": 10.5, "kind": "point"})
            pools.append({"pos": (fx, 0.8, fz), "range": 5.2,
                          "color": (255, 118, 38), "hot": (255, 214, 126),
                          "intensity": 1.4 * flk})

        # Closest Guard shoulder torches (with panicked bay torch jitter)
        for g in sorted((x for x in self.guards if x["alive"] and x["torch"] and not x.get("hidden")),
                        key=lambda x: math.hypot(x["pos"][0] - self.pos[0], x["pos"][2] - self.pos[2]))[:2]:
            gx, gy, gz = g["pos"]
            dfx, dfz = AI._dir_of(g["yaw"] + float(g.get("torch_jitter", 0.0)))
            lights.append({
                "pos": (gx + dfx * 0.4, gy + 1.35, gz + dfz * 0.4),
                "dir": (dfx, -0.18, dfz),
                "cone": math.cos(math.radians(24.0)),
                "color": (255, 118, 86) if g["alerted"] else (228, 214, 174),
                "intensity": 1.35 if g["alerted"] else 1.10,
                "range": 12.5,
                "kind": "spot",
            })

        return lights, pools, bulbs, blackout_dark

    def _draw_player_ots(self, r, tm):
        is_sg = (self.weapon == "shotgun")
        h = _get_hum("biribel_sg" if is_sg else "biribel_k9")
        if self.dying:
            k = clamp(self.death_t / 0.65, 0.0, 1.0)
            pose = blend("kneel", "dead_back", k)
            h.set_expression("angry")
            r.add_humanoid(h, pose, self.pos, self.body_yaw, rifle_on=False)
            self._gun = None
            return

        pose = self._anim_ctl().compose(
            POSES["crouch"] if self.crouching else POSES["stand"],
            None, pitch_deg=0.0, time_s=self.t, breath_amp=0.22,
        )
        if self.crouching:
            pose = blend(pose, POSES["crouch"], 0.72)
        wk = self.wall_k
        k = self.gun_up * (1.0 - wk)
        pose["twist"] = pose.get("twist", 0.0) + self.twist_body
        pose["spine"] = pose.get("spine", 4.0) + POSES["aim"]["spine"] * k - 0.35 * self.pitch - 2.6 * self.gun_kick
        pose["head_p"] = pose.get("head_p", 0.0) + (POSES["aim"]["head_p"] + 3.0) * k - 0.55 * self.pitch
        pose["head_y"] = _wrap(self.yaw - self.body_yaw - pose.get("twist", 0.0))

        if is_sg:
            mode = "aim" if (self.ads > 0.25 or self.gun_up > 0.5) else "ready"
            if wk > 0.35:
                mode = "carry"
            aim_p = _fwd(self.yaw, self.pitch)
            arms = hold_cached(h, POSES["ready"], "shotgun", mode, key=("m0_sg", mode))
            pose = dict(pose, **{kk: arms[kk] for kk in _HOLD_KEYS if kk in arms})
            pose["rifle_p"] = arms.get("rifle_p", 0.0) - self.pitch * 0.65 + 24.0 * wk
            pose["rifle_y"] = arms.get("rifle_y", 0.0) + pose.get("twist", 0.0)
            lp = _w.life_pose(pose, int(tm), amp=0.14, seed=114)
            h.set_expression("stern")
            joints = r.add_humanoid(h, lp, self.pos, self.body_yaw, rifle_on=True)
            r.add_blob_shadow((self.pos[0], 0.01, self.pos[2]), 0.44, 0.44, strength=0.45)
            rh = joints.get("rhand")
            rm = joints.get("rifle_m")
            if rh is not None and rm is not None:
                p_age = self.t - (self.last_fire + 0.18)
                slide = 0.0
                if 0.0 <= p_age < 0.30:
                    u = p_age / 0.30
                    slide = -0.075 * math.sin(u * math.pi)
                pm = self._pump_mesh
                if pm is not None and pm.faces:
                    wv = [tuple(rh[i] + m_apply(rm, (v[0], v[1], v[2] + slide))[i] for i in range(3))
                          for v in pm.verts]
                    r.add_dynamic(wv, _dyn_faces(pm))
            self._muzzle = joints.get("muzzle") or (
                self.pos[0] + aim_p[0] * 0.9, self.pos[1] + 1.32, self.pos[2] + aim_p[2] * 0.9
            )
            if self.t - self.last_fire < 0.05 and self._muzzle:
                _w.add(r, _flash_star_mesh(self._muzzle, aim_p, self.shots))
            return

        # K-9 SMG: exact shouldered two-hand IK + animated two-mag reload
        pl, j0, root = h.pose_world(pose, self.pos, self.body_yaw, rifle_on=False)
        sh = {slot: (root[0] + o[0], root[1] + o[1], root[2] + o[2])
              for slot, _k, _m, o, _g, _f in pl if slot in (4, 10)}
        spec = WPN_SPECS["k9_smg"]
        reload_p = (1.0 - self.reloading / spec["reload_s"]) if self.reloading > 0.0 else None
        tilt = slap = 0.0
        if reload_p is not None:
            st0 = _k9r.reload_state(reload_p, dry=self.reload_dry)
            tilt, slap = st0["hold"], st0["slap"]
        carry = 1.0 - k
        gyaw = self.yaw - 8.0 * carry - 20.0 * wk - 4.0 * tilt
        gpitch = self.pitch * k - 18.0 * carry - 48.0 * wk + 4.5 * self.gun_kick * (1.0 - wk) + 12.0 * tilt + 4.0 * slap
        B = _gun_basis(gyaw, gpitch, roll=-28.0 * tilt - 14.0 * wk)

        def _dot(pt, ax):
            return pt[0] * ax[0] + pt[1] * ax[1] + pt[2] * ax[2]

        sh_g = [_dot(sh[10], a) for a in B]
        ads_c = (_dot(j0["head"], B[0]) + 0.13,
                 _dot(j0["head"], B[1]) - 0.03 - K9_SIGHT_Y,
                 sh_g[2] + 0.05 - K9_BUTT_Z)
        low_c = (sh_g[0] - 0.04, sh_g[1] - 0.08, sh_g[2] + 0.08 - K9_BUTT_Z)
        c = [ads_c[i] * k + low_c[i] * carry for i in range(3)]
        c[2] -= 0.05 * self.gun_kick * (1.0 - wk) + 0.04 * tilt
        c[1] += 0.02 * tilt + 0.02 * slap
        O = tuple(B[0][i] * c[0] + B[1][i] * c[1] + B[2][i] * c[2] for i in range(3))
        self._gun = (O, B)

        rt = _gun_pt(O, B, K9_GRIP)
        lt = _gun_pt(O, B, K9_FORE)
        guard = _gun_pt(O, B, K9_GUARD)
        for _ in range(4):
            if math.dist(sh[4], lt) <= ARM_REACH:
                break
            lt = tuple(lt[i] + (guard[i] - lt[i]) * 0.4 for i in range(3))

        rel_st = None
        body_m, mag_m, muzzle, mag_axis, mag_grip = _k9_split()
        if reload_p is not None:
            rel_st = _k9r.reload_state(reload_p, dry=self.reload_dry, mag_axis=mag_axis)
            pouch_w = (sh[4][0] + B[2][0] * 0.10 - B[0][0] * 0.04,
                       sh[4][1] - 0.42,
                       sh[4][2] + B[2][2] * 0.10 - B[0][2] * 0.04)
            mw_w = _gun_pt(O, B, mag_grip)
            if reload_p < 0.34:
                u = _sstep(0.0, 0.34, reload_p)
                lt = tuple(lt[i] + (pouch_w[i] - lt[i]) * u for i in range(3))
            elif reload_p < 0.64:
                u = _sstep(0.34, 0.64, reload_p)
                lt = tuple(pouch_w[i] + (mw_w[i] - pouch_w[i]) * u for i in range(3))
            else:
                u = _sstep(0.64, 0.96, reload_p)
                lt = tuple(mw_w[i] + (lt[i] - mw_w[i]) * u for i in range(3))
            dd = math.dist(sh[4], lt)
            if dd > ARM_REACH:
                sc = ARM_REACH / dd
                lt = tuple(sh[4][i] + (lt[i] - sh[4][i]) * sc for i in range(3))

        pose = _arm_ik(h, pose, "r", rt, self.pos, self.body_yaw, (0.8, -1.0, -0.1))
        pose = _arm_ik(h, pose, "l", lt, self.pos, self.body_yaw, (0.4, -1.0, 0.0))
        lp = _w.life_pose(pose, int(tm), amp=0.14, seed=114)
        h.set_expression("stern")
        r.add_humanoid(h, lp, self.pos, self.body_yaw, rifle_on=False)
        r.add_blob_shadow((self.pos[0], 0.01, self.pos[2]), 0.44, 0.44, strength=0.45)

        _draw_k9_part(r, body_m, "m0_k9_body", O, B)
        if rel_st is not None and mag_m is not None:
            for m_off, m_rot in rel_st["mags"]:
                _draw_k9_part(r, mag_m, "m0_k9_mag", O, B, piv=mag_grip, off=m_off, eul=m_rot)
        elif mag_m is not None:
            _draw_k9_part(r, mag_m, "m0_k9_mag", O, B)

        self._muzzle = _gun_pt(O, B, muzzle)
        if self.flashlight_on and self.flash_mul > 0.25 and self.wall_k < 0.55:
            fl_pt = _gun_pt(O, B, (0.04, 0.03, 0.30))
            r.add_sprite(fl_pt, _fx.glow((226, 236, 248), 0.06, tm, seed=115,
                                         core=(255, 255, 255),
                                         intensity=0.38 * self.flash_mul, max_px=7),
                         layer=_fx.FX_LAYER)
        if self.t - self.last_fire < 0.04:
            _w.add(r, _flash_star_mesh(self._muzzle, B[2], self.shots))

    def _add_still(self, r, mesh):
        """A prop that never moves: packed once, then only drawn."""
        if not hasattr(r, "add_resident"):
            r.add_dynamic(mesh.verts, _dyn_faces(mesh))
            return
        ent = self._still_rows.get(id(mesh))
        if ent is None:
            ent = self._still_rows[id(mesh)] = (mesh, r.pack(mesh.verts, _dyn_faces(mesh)))
        r.add_resident(ent[1])

    def _draw_actors(self, r, tm):
        bw = self.world.box_world
        for g in self.guards:
            if g.get("hidden"):
                continue
            x, y, z = g["pos"]
            is_w = (g["kind"] == "witness")
            hum = _get_hum("witness" if is_w else g["rig_variant"])
            if not g["alive"]:
                fall = g.get("fall")
                if fall is None:
                    was = g.get("pose") or POSES["stand"]
                    hx, hz = g.get("hit_dir") or (0.0, 0.0)
                    hl = math.hypot(hx, hz) or 1.0
                    fx, fz = AI._dir_of(g["yaw"])
                    track = _death.track_for(fx * hx + fz * hz < 0.0, g["slot"])
                    fall = g["fall"] = _death.Fall(
                        hum, was, track, (x, y, z), g["yaw"],
                        (hx / hl * 0.35, hz / hl * 0.35), g["slot"],
                        box_world=bw, **(g.get("death_ctx") or {}),
                    )
                pose, (fx, fy, fz), yaw = fall.at(self.t - g["dead_t"], self.world.ground_y)
                r.add_humanoid(hum, pose, (fx, fy, fz), yaw, rifle_on=fall.rifle_on and not is_w)
                fall.draw_gun(r)
                # Expanding irregular arterial blood pool under dead body
                age_d = max(0.0, self.t - g["dead_t"])
                p_rad = 0.24 + 0.68 * _smooth(age_d / 5.0)
                pool = disc_xz(fx, fz, p_rad, 0.017, (58, 7, 9), n=12, layer=1)
                r.add_dynamic(pool.verts, _dyn_faces(pool))
                sa = g["slot"] * 1.9
                lobe1 = disc_xz(fx + math.cos(sa) * p_rad * 0.58, fz + math.sin(sa) * p_rad * 0.58,
                                p_rad * 0.48, 0.016, (44, 5, 7), n=8, layer=1)
                lobe2 = disc_xz(fx - math.sin(sa) * p_rad * 0.52, fz + math.cos(sa) * p_rad * 0.52,
                                p_rad * 0.36, 0.018, (74, 10, 12), n=8, layer=1)
                r.add_dynamic(lobe1.verts, _dyn_faces(lobe1))
                r.add_dynamic(lobe2.verts, _dyn_faces(lobe2))
                continue

            if is_w:
                # Uncanny silent Witness stalker: jerky frame-stepped head tilts,
                # low hunched creep stretching into tall flailing lunge silhouette.
                st = g.get("state", "")
                stance = g.get("stance", "")
                snap_t = math.floor(self.t * 7.0) / 7.0
                twitch_y = 21.0 * math.sin(snap_t * 11.3 + g["slot"])
                twitch_p = 10.0 * math.cos(snap_t * 17.1)
                crook = 9.0 if (g["slot"] % 2 == 0) else -9.0
                if stance == "stagger":
                    pose = dict(POSES["slump"], spine=-18, spine_r=-crook, head_p=-24,
                                head_y=twitch_y * 0.6, lsh_p=48, rsh_p=40, lel=56, rel=48)
                elif stance in ("enrage_windup", "enrage_charge") or st == "ENRAGED":
                    shud = 7.0 * math.sin(self.t * 42.0)
                    lift = 82.0 if stance == "enrage_charge" else 58.0
                    pose = dict(POSES["stand"], spine=28.0 + shud * 0.4, spine_r=crook * 1.2,
                                head_p=-18.0 + twitch_p * 0.7, head_y=twitch_y * 1.2,
                                lsh_p=lift + shud, rsh_p=lift - 10.0 - shud,
                                lel=20.0, rel=16.0, lsh_r=18.0, rsh_r=18.0)
                elif stance == "lunge" and (self.t - g.get("lunge_t", -9.0)) < 0.48:
                    u = (self.t - g.get("lunge_t", -9.0)) / 0.48
                    lu = math.sin(u * math.pi)
                    pose = dict(POSES["stand"], spine=34 * lu, spine_r=crook * 0.6, head_p=-18 * lu,
                                head_y=twitch_y * 0.4,
                                lsh_p=106 * lu, rsh_p=108 * lu, lel=12, rel=12,
                                lsh_r=18, rsh_r=18)
                elif stance == "recover":
                    pose = dict(POSES["slump"], spine=32.0, spine_r=crook, head_p=28.0,
                                head_y=twitch_y * 0.5, lsh_p=16.0, rsh_p=10.0, lel=48.0, rel=44.0)
                elif stance == "listen":
                    pose = dict(POSES["stand"], spine=22.0, spine_r=crook * 1.35, head_p=20.0,
                                head_y=28.0 * (1.0 if math.sin(snap_t * 3.0) >= 0 else -1.0),
                                lsh_p=22.0, rsh_p=12.0, lel=38.0, rel=24.0)
                elif stance in ("retreat", "glimpse_vanish") or st == "RETREAT":
                    lower = locomotion_pose(g["speed"] if g["moving"] else 0.0, 0.0, g["gphase"], sprint=0.75)
                    upper = dict(POSES["slump"], spine=30.0, spine_r=-crook, head_p=22.0,
                                 head_y=twitch_y, lsh_p=20.0, rsh_p=14.0, lel=44.0, rel=42.0)
                    pose = mask_pose(lower, upper)
                elif stance == "glimpse" or g.get("glimpse") or not g["moving"]:
                    pose = dict(POSES["stand"], spine=24.0, spine_r=crook * 1.25,
                                head_p=14.0 + twitch_p * 0.7, head_y=twitch_y * 1.15,
                                lsh_p=28.0, rsh_p=14.0, lel=42.0, rel=24.0)
                else:
                    lower = locomotion_pose(g["speed"], 0.0, g["gphase"], sprint=0.55)
                    upper = dict(POSES["stand"], spine=26.0 + 3.5 * math.sin(snap_t * 5.0),
                                 spine_r=crook + 4.0 * math.sin(snap_t * 3.7),
                                 head_p=14.0 + twitch_p * 0.6, head_y=twitch_y * 0.95,
                                 lsh_p=34.0, rsh_p=18.0, lel=42.0, rel=22.0)
                    pose = mask_pose(lower, upper)
                g["pose"] = pose
                hum.set_expression("angry" if stance in ("lunge", "enrage_windup", "enrage_charge") or st == "ENRAGED" else "closed")
                w_joints = r.add_humanoid(hum, pose, (x, y, z), g["yaw"], rifle_on=False)
                # Dried & wet dark arterial blood smears on Witness jaw, chest & forearms
                # (kept ultra-dark so direct flashlight turns them deep crimson, never pink)
                if w_joints:
                    wfx, wfz = AI._dir_of(g["yaw"])
                    sm = Mesh()
                    hd = w_joints.get("head")
                    if hd is not None:
                        sm.add(box(0.11, 0.055, 0.04, (28, 3, 4),
                                   center=(hd[0] + wfx * 0.11, hd[1] - 0.08, hd[2] + wfz * 0.11)))
                    ch = w_joints.get("chest")
                    if ch is not None:
                        sm.add(box(0.06, 0.24, 0.04, (22, 2, 4),
                                   center=(ch[0] + wfx * 0.13 + wfz * 0.04, ch[1] - 0.05,
                                           ch[2] + wfz * 0.13 - wfx * 0.04)))
                        sm.add(box(0.045, 0.19, 0.04, (32, 3, 5),
                                   center=(ch[0] + wfx * 0.14 - wfz * 0.05, ch[1] - 0.11,
                                           ch[2] + wfz * 0.14 + wfx * 0.05)))
                    for hk in ("lhand", "rhand"):
                        hp = w_joints.get(hk)
                        if hp is not None:
                            sm.add(box(0.08, 0.12, 0.08, (26, 3, 4),
                                       center=(hp[0], hp[1] + 0.04, hp[2])))
                    if sm.faces:
                        r.add_dynamic(sm.verts, _dyn_faces(sm))
                r.add_blob_shadow((x, 0.01, z), 0.52, 0.52, strength=0.72)
                # Subtle pale cold rim haze so the gaunt hunched silhouette separates from pure black
                haze_i = 0.09 if st == "ENRAGED" else 0.055
                r.add_sprite((x, y + 1.28, z),
                             _fx.haze((142, 150, 166), 1.30, tm, seed=314 + g["slot"], intensity=haze_i),
                             layer=_fx.FX_LAYER)
                continue

            # Living Guard
            if self.t < g.get("down_until", -9.0):
                since = self.t - g["down_t"]
                if since < 0.35:
                    pose = blend(g["fall_from"] or POSES["stand"], "dead_back", _smooth(since / 0.35))
                elif self.t < g["up_at"]:
                    pose = dict(POSES["dead_back"], head_y=18.0 * math.sin(self.t * 2.5))
                else:
                    q = clamp((self.t - g["up_at"]) / 0.85, 0.0, 1.0)
                    pose = blend("dead_back", "kneel", q * 2.0) if q < 0.5 else blend("kneel", "ready", (q - 0.5) * 2.0)
            else:
                aiming = g["alerted"] or g["burst_left"] > 0 or (self.t - g["last_shot_t"]) < 0.45
                if g["moving"]:
                    lower = locomotion_pose(g["speed"], 0.0, g["gphase"], sprint=0.35 if g["alerted"] else 0.0)
                    upper = blend(POSES["stand"], "aim", 0.85) if aiming else POSES["ready"]
                    pose = mask_pose(lower, upper)
                elif g["stance"] == "crouch":
                    pose = blend(POSES["crouch"], "aim", 0.72) if aiming else dict(POSES["crouch"])
                else:
                    pose = blend(POSES["stand"], "aim", 0.85) if aiming else dict(POSES["ready"])
                stag = max(0.0, 1.0 - (self.t - g["hit_t"]) / 0.28)
                if stag > 0.0:
                    pose = dict(pose, spine=pose.get("spine", 6.0) - 12.0 * stag)
                arms = hold_cached(hum, POSES["ready"], "rifle", "ready", key=("m0_guard", g["rig_variant"]))
                tw, sp = pose.get("twist", 0.0), pose.get("spine", 0.0)
                pose = dict(pose, **{kk: arms[kk] for kk in _HOLD_KEYS if kk in arms})
                pose["rifle_p"] = arms.get("rifle_p", 0.0) + sp - POSES["ready"]["spine"]
                pose["rifle_y"] = arms.get("rifle_y", 0.0) + tw
            g["pose"] = pose
            joints = _w.actor(r, ("guard", g["rig_variant"]), pose, (x, y, z), g["yaw"],
                              int(tm), seed=100 + g["slot"], amp=0.35, rifle_on=True, hd=True)
            r.add_blob_shadow((x, 0.01, z), 0.42, 0.42, strength=0.45)

            mz = joints.get("muzzle")
            if mz is not None:
                if g["torch"]:
                    fx, fz = AI._dir_of(g["yaw"] + float(g.get("torch_jitter", 0.0)))
                    t_col = (255, 118, 86) if g["alerted"] else (238, 224, 184)
                    r.add_sprite(mz, _fx.glow(t_col, 0.16, tm, seed=500 + g["slot"],
                                              core=t_col, intensity=0.68),
                                 layer=_fx.FX_LAYER)
                    hit_pt = (mz[0] + fx * 4.2, 0.55, mz[2] + fz * 4.2)
                    _beam_cone_sprites(r, mz, hit_pt, t_col, tm, seed=520 + g["slot"] * 8,
                                       radius=0.85, intensity=0.11)
                if self.t - g["last_shot_t"] < 0.05:
                    sd = g.get("shot_dir") or (AI._dir_of(g["yaw"])[0], 0.0, AI._dir_of(g["yaw"])[1])
                    _w.add(r, _flash_star_mesh(mz, sd, g["slot"] + int(self.t * 60)))

    def _draw_fx(self, r, tm, eye):
        now = self.t
        use_gl = getattr(r, "backend", "") == "gl"
        self._decals.submit(r)

        if use_gl and self._muzzle and now - self.last_fire < 0.025:
            if getattr(self, "_fx_mz_t", -1.0) != self.last_fire:
                self._fx_mz_t = self.last_fire
                self._fx_pool.burst_muzzle(self._muzzle, _fwd(self.yaw, self.pitch), n=5)
        if use_gl:
            dt = clamp(now - getattr(self, "_fx_last_t", now), 0.0, 0.05)
            self._fx_last_t = now
            self._fx_pool.update(dt, floor_y=0.0)
            self._fx_pool.submit(r)

        # Layer-2 camera-facing tracer ribbons (depth-occluded by pillars & crates!)
        if self.tracers:
            tr_m = Mesh()
            for t0, a, b, col in self.tracers:
                k = (now - t0) / 0.06
                head, tail = min(1.0, k), max(0.0, k - 0.42)
                if tail >= 1.0:
                    continue
                pa = tuple(a[i] + (b[i] - a[i]) * tail for i in range(3))
                pb = tuple(a[i] + (b[i] - a[i]) * head for i in range(3))
                seg = (pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2])
                if seg[0] * seg[0] + seg[1] * seg[1] + seg[2] * seg[2] < 1e-4:
                    continue
                mid = (0.5 * (pa[0] + pb[0]), 0.5 * (pa[1] + pb[1]), 0.5 * (pa[2] + pb[2]))
                to_c = (eye[0] - mid[0], eye[1] - mid[1], eye[2] - mid[2])
                side = _unit(_cross(seg, to_c))
                w = 0.016
                s = (side[0] * w, side[1] * w, side[2] * w)
                tr_m.face([
                    (pa[0] - s[0], pa[1] - s[1], pa[2] - s[2]),
                    (pa[0] + s[0], pa[1] + s[1], pa[2] + s[2]),
                    (pb[0] + s[0], pb[1] + s[1], pb[2] + s[2]),
                    (pb[0] - s[0], pb[1] - s[1], pb[2] - s[2]),
                ], col, layer=2, double=True, emissive=True)
            if tr_m.faces:
                r.add_dynamic(tr_m.verts, _dyn_faces(tr_m))

        # Molotovs in flight + GPU-native fire3d blazes
        if self.molotovs:
            bm = Mesh()
            for pos, _vel in self.molotovs:
                bm.add(box(0.11, 0.22, 0.11, (76, 134, 72), center=tuple(pos)))
                bm.add(box(0.08, 0.08, 0.08, (255, 198, 72),
                           center=(pos[0], pos[1] + 0.14, pos[2]), emissive=True))
            r.add_dynamic(bm.verts, _dyn_faces(bm))
        for fx, fz, end_t, seed in self.fires:
            heat = clamp((end_t - now) / 1.8, 0.25, 1.15)
            _fire3d.emit_fire(r, (fx, 0.02, fz), tm, seed=seed, size=1.15, heat=heat,
                              smoky=True, embers=True, bed=True, glow=True, layer=2)

        # Hanging lamp glows & restrained dusty shafts (respecting dead/popped lamps)
        blackout_dark = self.twist and (now - self.twist_t) < BLACKOUT_DARK_S
        profiles = getattr(W, "LAMP_PROFILES", None) or ()
        for i, (lx, ly, lz, ph) in enumerate(W.LAMPS):
            prof = profiles[i] if i < len(profiles) else ("flicker" if i in (0, 2) else "dim_sodium")
            if isinstance(prof, dict):
                prof = prof.get("kind", "dim_sodium")
            if blackout_dark or (i in self.popped_lamps) or (prof == "dead"):
                continue
            if self.twist:
                r.add_sprite((lx, ly - 0.10, lz),
                             _fx.beacon((242, 34, 30), 0.85, tm, period_ms=1380.0,
                                        phase=ph * 0.18, intensity=0.72),
                             layer=_fx.FX_LAYER)
            else:
                r.add_sprite((lx, ly - 0.12, lz),
                             _fx.sodium_lamp(tm, seed=210 + i, radius_m=1.05, intensity=0.40),
                             layer=_fx.FX_LAYER)
                if prof != "flicker" and i in (2, 4):
                    r.add_sprite((lx, ly - 0.25, lz),
                                 _fx.light_shaft((224, 184, 126), 3.4, 0.30, 1.35,
                                                 tm, seed=230 + i, intensity=0.032),
                                 layer=_fx.FX_LAYER)

        # Subtle muted archival dust haze over Manifest 114
        if not blackout_dark:
            cx_m, _cy_m, cz_m = self.world.crate_pos
            r.add_sprite((cx_m, 0.82, cz_m),
                         _fx.haze((208, 174, 122), 0.95, tm, seed=1140,
                                  intensity=0.08 if self.twist else 0.06),
                         layer=_fx.FX_LAYER)

        # Rain blowing under the East Loading Bay cracked shutter (only when near the bay)
        ex, _ey, ez = self.world.exit_pos
        if use_gl and math.hypot(self.pos[0] - ex, self.pos[2] - ez) < 12.0:
            segs = []
            for i in range(22):
                h = ((i * 73 + int(now * 28) * 19) % 100) / 100.0
                rx = ex + 0.25 + (i % 5) * 0.22 - h * 0.65
                ry = 2.15 * (1.0 - h)
                rz = ez - 1.15 + (i * 0.11 % 2.3)
                segs.append(((rx, ry + 0.26, rz), (rx - 0.10, max(0.02, ry), rz),
                             (152, 184, 232, 130), 1.3))
            if segs:
                r.add_lines3d(segs, layer=4, depth_test=True)
        r.add_sprite((ex + 0.4, 2.45, ez),
                     _fx.glow((72, 236, 132), 1.1, tm, seed=777, core=(176, 255, 204),
                              intensity=0.85 if self.twist else 0.55),
                     layer=_fx.FX_LAYER)

        # Subtle falling crimson blood drops from ceiling/corpse gore anchors
        drip_pts = getattr(W, "GORE_DRIP_ANCHORS", ()) or ()
        if drip_pts:
            if use_gl:
                d_rows = []
                for di, (ax, ay, az) in enumerate(drip_pts):
                    cyc = (now * (0.72 + (di % 3) * 0.14) + di * 0.37) % 1.0
                    if cyc < 0.72:
                        u = cyc / 0.72
                        dy = max(0.02, ay * (1.0 - u * u))
                        d_rows.append((ax, dy, az, 0.0, -2.5, 0.0,
                                       0.38, 0.03, 0.04, 0.90, 0.045, float(PKIND_SPARK), u, float(di)))
                if d_rows:
                    import numpy as np
                    r.add_particles(np.asarray(d_rows, dtype=np.float32))
            else:
                dm = Mesh()
                for di, (ax, ay, az) in enumerate(drip_pts):
                    cyc = (now * (0.72 + (di % 3) * 0.14) + di * 0.37) % 1.0
                    if cyc < 0.72:
                        u = cyc / 0.72
                        dy = max(0.02, ay * (1.0 - u * u))
                        dm.add(box(0.03, 0.07, 0.03, (96, 10, 12), center=(ax, dy, az)))
                if dm.faces:
                    r.add_dynamic(dm.verts, _dyn_faces(dm))

        # Impact sparks & blood mist (100% GPU particles on GL; m6fx3d on software)
        if use_gl:
            rows = []
            for t0, p in self.sparks:
                age = now - t0
                if 0.0 <= age < 0.40:
                    u = age / 0.40
                    for i in range(7):
                        ang = i * 2.39996 + t0 * 13.0
                        vx, vy, vz = math.cos(ang) * 2.2, 1.2 + (i % 3) * 0.6 - 9.8 * age, math.sin(ang) * 2.2
                        rows.append((p[0] + vx * age, max(0.02, p[1] + vy * age), p[2] + vz * age,
                                     vx, vy, vz, 1.0, 0.78, 0.45, 1.0 - u, 0.05, float(PKIND_SPARK), u, float(i)))
            for t0, p, kind in self.impacts:
                age = now - t0
                if 0.0 <= age < 0.50:
                    u = age / 0.50
                    c = (0.58, 0.09, 0.08) if kind == "blood" else (0.58, 0.60, 0.64)
                    for i in range(6):
                        ang = i * 1.047 + t0 * 7.0
                        sp = 0.8 + (i % 2) * 0.5
                        rows.append((p[0] + math.cos(ang) * sp * age, max(0.02, p[1] + 0.5 * age),
                                     p[2] + math.sin(ang) * sp * age, 0.0, 0.2, 0.0,
                                     c[0], c[1], c[2], (1.0 - u) * 0.65, 0.10 + 0.20 * u, float(PKIND_DUST), u, float(i)))
            if rows:
                import numpy as np
                r.add_particles(np.asarray(rows, dtype=np.float32))
        else:
            for t0, p in self.sparks:
                r.add_sprite(p, _fx.sparks(7, (now - t0) * 1000.0, n=8, speed_m=1.8, dur_ms=400),
                             layer=_fx.FX_LAYER)

    def _project(self, r, p):
        try:
            x, y, z = r.to_cam(p)
        except Exception:
            return (WIDTH * 0.5, 0.0, False)
        k = WIDTH / float(r.w)
        if z <= 0.05:
            return (WIDTH * 0.5 + x * 1000.0, HEIGHT * 0.5 - y * 1000.0, False)
        return ((r.w * 0.5 + x / z * r.focal) * k, (r.h * 0.5 - y / z * r.focal) * k, True)

    def _objective_point(self):
        if self.twist:
            ex, _ey, ez = self.world.exit_pos
            return (ex, 1.5, ez)
        cx, _cy, cz = self.world.crate_pos
        return (cx, 1.35, cz)

    def draw(self, surface):
        if not self._active or self.world is None:
            return
        r, buf = self._ensure_renderer()
        use_gl = getattr(r, "backend", "") == "gl"
        tm = self.t * 1000.0
        eye, tgt, fov, _dist = self.camera()
        lights, pools, bulbs, blackout_dark = self._build_lights_and_pools(tm)

        if blackout_dark:
            r.fog = (3, 2, 4)
            r.fog_start, r.fog_end = 2.0, 10.5
            r.light = Light(direction=(-0.30, 0.85, -0.35), ambient=0.032, diffuse=0.05,
                            sky=0.015, tint=(0.50, 0.32, 0.34))
        elif self.twist:
            pulse = 0.5 + 0.5 * math.sin(self.t * 4.4)
            r.fog = (int(12 + 10 * pulse), 4, 6)
            r.fog_start, r.fog_end = 3.6, 18.0
            r.light = Light(direction=(-0.30, 0.85, -0.35), ambient=0.048 + 0.022 * pulse,
                            diffuse=0.11 + 0.04 * pulse, sky=0.02, tint=(0.86, 0.42, 0.42))
        else:
            r.fog = (7, 9, 14)
            r.fog_start, r.fog_end = 4.8, 22.0
            r.light = Light(direction=(-0.30, 0.85, -0.35), ambient=0.11, diffuse=0.28,
                            sky=0.045, tint=(0.74, 0.82, 0.96))

        r.light_cap = 64
        r.light_albedo = True
        r.light_gain = 1.22
        if use_gl:
            r.hdr = True
        r.set_lights(lights, cap=16)
        r.set_pools(pools, cap=12)

        fp_on = self._fp_active() and not self.in_briefing
        cam_roll = (self._fpv.camera_offsets()[3] if fp_on else 0.0) + (
            0.0 if getattr(STATE, "reduced_motion", False) else self.trauma_roll
        )
        r.set_camera(eye, tgt, fov, roll=cam_roll)

        vm_frame = None
        if fp_on:
            fvec, rvec, uvec = _fpv.camera_basis(eye, tgt)
            vm_frame = self._fpv.compute_frame(
                eye, fvec, rvec, uvec, self._fp_arms, self.weapon, ads=self.ads,
            )
            self._muzzle = vm_frame["muzzle_world"]

        target_buf = r.surface if use_gl else buf
        target_buf.fill(r.fog)
        r.begin()
        _look.scene(r, "m0_twist" if self.twist else "m0_depot")

        if use_gl:
            r.char_pop = 0.10
            r.wetness = 0.56
            r.height_fog = (0.012, 0.0, 1.25, r.fog)
            r.volumetrics = 0.0
            r.dof_strength = 0.28 * float(self.ads)
            r.ground_bounce = (0.18, 0.05, 0.05) if self.twist else (0.20, 0.22, 0.28)
            ex, _ey, ez = self.world.exit_pos
            d_ex = math.hypot(self.pos[0] - ex, self.pos[2] - ez)
            r.lens_rain = clamp((6.5 - d_ex) / 5.5, 0.0, 0.55)
            if self.fires:
                r.heat_sources = [(fx, 0.6, fz, 1.6) for fx, fz, _e, _s in self.fires[:4]]
            r.set_sun_shadow((-0.32, -0.84, -0.35),
                             (self.pos[0], 0.0, self.pos[2]), 20.0,
                             k=0.45, col=(0.04, 0.06, 0.10))

        bkey = (id(r), use_gl)
        if self._baked_key != bkey:
            r.bake(self.world.build_static_mesh(detailed=use_gl))
            self._supply_meshes = {
                sid: _supply_mesh(kind, spos, detailed=use_gl)
                for sid, kind, spos, _lbl in W.SUPPLIES
            }
            self._still_rows = {}
            self._baked_key = bkey
        r.add_static()

        r.add_dynamic(bulbs.verts, _dyn_faces(bulbs))
        crate_m = self._crate_open if self.twist else self._crate_closed
        if crate_m is not None:
            self._add_still(r, crate_m)
        for sid, kind, spos, _lbl in W.SUPPLIES:
            if sid in self.supplies_taken:
                continue
            sm = self._supply_meshes.get(sid)
            if sm is not None:
                self._add_still(r, sm)
            col = (212, 58, 54) if kind == "medkit" else (214, 172, 74)
            r.add_sprite((spos[0], 0.42, spos[2]),
                         _fx.glow(col, 0.36, tm, seed=600 + hash(sid) % 97, intensity=0.28),
                         layer=_fx.FX_LAYER)

        if not fp_on:
            self._draw_player_ots(r, tm)
        self._draw_actors(r, tm)
        self._draw_fx(r, tm, eye)
        self._marker_screen = self._project(r, self._objective_point())

        overlay_fn = None
        if vm_frame is not None:
            overlay_fn = lambda rr: _fpv.draw_overlay(
                rr, vm_frame, tm, scene_lights=lights,
                ambient_tint=(0.94, 0.56, 0.56) if self.twist else (0.80, 0.86, 1.00),
            )
        _fpv.present_with_overlay(
            r, surface, buf,
            post={
                "bloom": 0.24 if self.twist else 0.18,
                "bloom_knee": 0.94,
                "lut3d": _luts.preset("winter_noir"),
                "dither_step": 0,
            },
            sw_grade=lambda b: _fx.grade_cine(b),
            sw_present=lambda src, dst: _fx.present_crisp(src, dst),
            overlay_fn=overlay_fn,
        )
        draw_vignette(surface)
        self._draw_tape_chrome(surface)
        if not self.in_briefing:
            self._draw_hud(surface)

    def _dread_vignette(self, surface):
        sz = surface.get_size()
        if self._dread_vig is None or self._dread_vig_size != sz:
            w, h = sz
            vig = pygame.Surface((w, h), pygame.SRCALPHA)
            # Outer-perimeter darkening ring only — keeps center 65% crystal clear
            band = max(14, int(min(w, h) * 0.028))
            for i in range(6):
                inset = i * band
                alpha = int(42 * (1.0 - i / 6.0) ** 1.8)
                pygame.draw.rect(vig, (6, 1, 2, alpha),
                                 (inset, inset, max(1, w - inset * 2), max(1, h - inset * 2)),
                                 width=band + 2)
            self._dread_vig = vig
            self._dread_vig_size = sz
        p = STATE.player
        hp_f = (p.hp / float(max(1, getattr(p, "max_hp", 115) or 115))) if p is not None else 1.0
        low_pulse = 0.0
        if hp_f < 0.45:
            low_pulse = (0.45 - hp_f) * (0.6 + 0.4 * math.sin(self.t * 6.4)) * 1.4
        k = clamp(self.dread * 0.72 + low_pulse + self.tinnitus_t * 0.35, 0.0, 1.0)
        if k > 0.10:
            self._dread_vig.set_alpha(int(180 * k))
            surface.blit(self._dread_vig, (0, 0))

    def _draw_screen_gore(self, surface):
        if not self.screen_gore:
            return
        reduced = bool(getattr(STATE, "reduced_motion", False))
        w, h = surface.get_size()
        layer = pygame.Surface((w, h), pygame.SRCALPHA)
        for idx, (t0, xn, yn, rad, drip, side) in enumerate(self.screen_gore):
            age = self.t - t0
            if age < 0.0 or age >= SCREEN_GORE_LIFE_S:
                continue
            fade = clamp((SCREEN_GORE_LIFE_S - age) / 1.4, 0.0, 1.0)
            a_dark = int(195 * fade)
            a_mid = int(148 * fade)
            px = int(xn * w)
            py = int(yn * h)
            slide = 0.0 if reduced else (drip * _smooth(age / 3.4))
            r_px = max(3, int(rad * 0.72))
            # Irregular multi-lobe smear blotch + fine micro-spray satellites
            for li in range(4):
                ang = idx * 2.1 + li * 1.55
                ox = int(math.cos(ang) * r_px * (0.45 + 0.25 * (li % 2)))
                oy = int(math.sin(ang) * r_px * (0.35 + 0.28 * ((li + 1) % 2)))
                lw = max(3, int(r_px * (0.95 if li == 0 else 0.52)))
                lh = max(4, int(r_px * (1.28 if li == 0 else 0.72)))
                pygame.draw.ellipse(layer, (48, 4, 6, a_dark if li < 2 else a_mid),
                                    (px + ox - lw // 2, py + oy - lh // 2, lw, lh))
            # Tiny flung droplets around main smear
            for si in range(5):
                sa = idx * 1.3 + si * 1.26
                sd = r_px * (1.2 + 0.65 * (si % 3))
                sr = max(1, r_px // (4 + (si % 3)))
                pygame.draw.circle(layer, (68, 6, 8, a_mid),
                                   (px + int(math.cos(sa) * sd), py + int(math.sin(sa) * sd)), sr)
            # Tapered downward gravity drip streak
            y_end = min(h - 2, int(py + r_px * 0.4 + slide))
            if y_end > py + 3:
                w_top = max(2, r_px // 3)
                pygame.draw.polygon(layer, (54, 4, 6, int(162 * fade)), [
                    (px - w_top // 2, py + 2),
                    (px + w_top // 2, py + 2),
                    (px + 1, y_end),
                    (px - 1, y_end),
                ])
                pygame.draw.ellipse(layer, (76, 7, 9, a_dark), (px - 2, y_end - 3, 5, 7))
        surface.blit(layer, (0, 0))

    def _draw_tape_chrome(self, surface):
        from ui import kit as _kit

        # Outer-edge persistent blood splatter & drips (never blocks crosshair)
        self._draw_screen_gore(surface)

        # Creeping dread vignette (plus low-HP / Witness-proximity pulse)
        self._dread_vignette(surface)

        # Subtle VHS tracking distortion ONLY when Witness is close, lunging, or blackout hits
        wit_k = clamp((7.5 - self.witness_dist) / 6.0, 0.0, 1.0)
        if (self.glitch_t > 0.0 or wit_k > 0.42) and not getattr(STATE, "flash_reduction", False):
            gy = int((_now_ms() * 0.41) % HEIGHT)
            gl = pygame.Surface((WIDTH, 14), pygame.SRCALPHA)
            a = int(34 if self.glitch_t > 0.0 else 20 * wit_k)
            gl.fill((218, 186, 182, a))
            surface.blit(gl, (0, gy))
            if self.tinnitus_t > 0.15:
                gl2 = pygame.Surface((WIDTH, 6), pygame.SRCALPHA)
                gl2.fill((236, 224, 218, int(28 * clamp(self.tinnitus_t, 0.0, 1.0))))
                surface.blit(gl2, (0, int((_now_ms() * 0.73 + 190) % HEIGHT)))

        # Subtle archive timecode stamp top-right
        rf = _kit.font(11, "bold")
        el = max(0, int(self.t))
        tc = "ERR // Y-6" if (self.glitch_t > 0.0 and (_now_ms() // 140) % 2 == 0) else f"00:{el // 60:02d}:{el % 60:02d}"
        txt = f"REC  FILE 00 // DEPOT 114  {tc}"
        col = (218, 104, 90) if self.twist else (172, 152, 126)
        img = rf.render(txt, True, col)
        sx = WIDTH - img.get_width() - 24
        pygame.draw.rect(surface, (10, 9, 11), (sx - 18, 18, img.get_width() + 26, 20))
        pygame.draw.rect(surface, (116, 46, 42) if self.twist else (64, 58, 52),
                         (sx - 18, 18, img.get_width() + 26, 20), 1)
        if (_now_ms() // 550) % 2 == 0:
            pygame.draw.circle(surface, (218, 52, 46), (sx - 9, 28), 3)
        surface.blit(img, (sx, 21))

    def _draw_hud(self, surface):
        if self.hurt > 0.02 and not getattr(STATE, "flash_reduction", False):
            surface.fill((int(58 * clamp(self.hurt, 0.0, 1.0)), 0, 0),
                         special_flags=pygame.BLEND_RGB_ADD)
        cx, cy = WIDTH // 2, HEIGHT // 2
        if self.dying:
            k = clamp(self.death_t / 1.9, 0.0, 1.0)
            veil = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            veil.fill((0, 0, 0, int(250 * k)))
            surface.blit(veil, (0, 0))
            msg = "SIGNAL LOST  //  REWINDING TO VAULT 114" if self._checkpoint_twist else "SIGNAL LOST  //  REWINDING TAPE 114"
            img = font_terminal.render(msg, True, (226, 198, 188))
            surface.blit(img, img.get_rect(center=(cx, cy)))
            return

        # Minimal objective + subtle 3D marker (NO arcade hostiles counter spoiling dread!)
        obj_pt = self._objective_point()
        dist = math.hypot(obj_pt[0] - self.pos[0], obj_pt[2] - self.pos[2])
        head = "Escape through the East Loading Shutter" if self.twist else "Locate Manifest 114 in the Cold Vault"
        U.objective(surface, f"{head} ({int(round(dist))} m)")
        if self._marker_screen is not None and dist > 2.4:
            H.marker(surface, self._marker_screen, dist,
                     "EXIT SHUTTER" if self.twist else "CRATE 114",
                     col=(82, 208, 126) if self.twist else U.OBJECTIVE_COL)

        # Subtle dread / awareness arc around reticle (no noisy ALERT banner)
        arc_v = max(self.awareness_peak, clamp((self.dread - 0.55) / 0.45, 0.0, 0.72) if self.twist else 0.0)
        if 0.12 < arc_v:
            ar = 28
            rect = pygame.Rect(cx - ar, cy - ar, ar * 2, ar * 2)
            col = (218, 64, 52) if (arc_v > 0.65 or self._witness_hunted) else (218, 172, 74)
            pygame.draw.arc(surface, col, rect, math.pi * 0.5 - min(1.0, arc_v) * 1.1,
                            math.pi * 0.5 + min(1.0, arc_v) * 1.1, 2)

        # Reticle, hit marker, reload ring & damage arcs
        spec = self._spec()
        fp_on = self._fp_active()
        if not (fp_on and self.weapon == "k9_smg" and self.ads > 0.80 and self.reloading <= 0.0 and self.wall_k < 0.08):
            U.reticle(surface, int(3 * self.recoil - 2 * self.ads))
        H.crosshair(surface, 0, lines=False,
                    reload_frac=(1.0 - self.reloading / spec["reload_s"]) if self.reloading > 0.0 else 0.0,
                    hit_age=self.t - self.hit_mark, hit_kind=self.hit_kind)
        H.damage_arcs(surface, self.dmg_marks, self.t, life=0.9)

        # Shared 3D HP + weapon panel + [V] camera badge
        p = STATE.player
        top = (getattr(p, "max_hp", 115) or 115) if p else 115
        U.weapon(surface, p.hp if p else 0, top,
                 self.mags[self.weapon], spec["mag"], self.reserves[self.weapon],
                 self.reloading, spec["reload_s"],
                 cw=spec["cw"], label=spec["label"], caliber=spec["caliber"],
                 kind=spec["kind"], reload_ms=spec["reload_ms"])
        _fpv.draw_view_pill(surface, fp_on, x_right=28, y_bottom=118)

        # Minimal battery bar + stealth/light indicator above HP bar
        from ui import kit as _kit
        tf = _kit.font(11, "bold")
        bx, by = 28, HEIGHT - 78
        # Awareness pip (shadowed / hidden dark-slate / lit amber / exposed pulsing crimson)
        in_alcove = self._in_hide_spot()
        hidden = self.crouching and not self.flashlight_on
        if self._witness_hunted or self.awareness_peak > 0.72:
            pip_col = (226, 56, 48)
            pip_lbl = "EXPOSED"
        elif in_alcove:
            pip_col = (74, 114, 152)
            pip_lbl = "SHADOWED"
        elif hidden:
            pip_col = (98, 128, 162)
            pip_lbl = "HIDDEN"
        elif self.flashlight_on:
            pip_col = (224, 198, 134)
            pip_lbl = "LIT"
        else:
            pip_col = (132, 138, 144)
            pip_lbl = "DARK"
        pygame.draw.circle(surface, pip_col, (bx + 5, by + 7), 4)
        lbl_t = f"{pip_lbl}   [T] LIGHT"
        t_img = tf.render(lbl_t, True, (176, 178, 174))
        surface.blit(t_img, (bx + 15, by))
        bar_x = bx + 15 + t_img.get_width() + 8
        bar_w, bar_h = 56, 7
        pygame.draw.rect(surface, (20, 20, 24), (bar_x, by + 4, bar_w, bar_h))
        fill_w = int(round(bar_w * clamp(self.flash_battery, 0.0, 1.0)))
        if self.flash_battery <= FLASH_LOW_THRESH:
            bcol = (218, 72, 58) if (int(self.t * 8) % 2 == 0 or not self.flashlight_on) else (228, 152, 68)
        elif self.flashlight_on:
            bcol = (218, 224, 210)
        else:
            bcol = (118, 138, 126)
        if fill_w > 0:
            pygame.draw.rect(surface, bcol, (bar_x + 1, by + 5, max(1, fill_w - 2), bar_h - 2))
        pygame.draw.rect(surface, (76, 78, 76), (bar_x, by + 4, bar_w, bar_h), 1)
        extra_img = tf.render(f"[C] {'CROUCH' if self.crouching else 'HIDE'}   [G] x{self.bottles}   [Q] SWAP",
                              True, (148, 150, 146))
        surface.blit(extra_img, (WIDTH - extra_img.get_width() - 28, HEIGHT - 168))

        # Contextual prompts / toasts (held 4.0 s with smooth fade on last 0.7 s)
        inter = self._nearest_interact()
        if self.toast and self.t - self.toast[0] < TOAST_HOLD_S:
            U.prompt(surface, self.toast[1])
        elif inter is not None:
            U.prompt(surface, inter[1], "E")
        elif self._melee_target()[0] is not None:
            tgt_g = self._melee_target()[0]
            U.prompt(surface, "Silent takedown" if not tgt_g["alerted"] else "Melee", "F")

        # Single non-blocking Y-6 blackout card (8.5 s hold, smooth 1.2 s fade)
        if self.twist and self.twist_idx < len(_TWIST_LINES):
            age_c = self.t - self.twist_line_t
            if age_c < TWIST_CARD_HOLD_S:
                fade_c = clamp((TWIST_CARD_HOLD_S - age_c) / TWIST_CARD_FADE_S, 0.0, 1.0)
                sp, line_txt = _TWIST_LINES[self.twist_idx]
                sp_s = _kit.font(11, "bold").render(sp, True, (238, 108, 92))
                ln_s = _kit.font(12, "regular").render(line_txt, True, (236, 224, 212))
                bw = min(WIDTH - 320, max(sp_s.get_width(), ln_s.get_width()) + 30)
                bx, by = 28, HEIGHT - 134
                card = pygame.Surface((bw, 48), pygame.SRCALPHA)
                card.fill((16, 11, 12, 226))
                pygame.draw.rect(card, (196, 72, 62), (0, 0, bw, 48), 1)
                pygame.draw.rect(card, (232, 74, 62), (0, 0, 3, 48))
                card.blit(sp_s, (12, 6))
                card.blit(ln_s, (12, 23))
                card.set_alpha(int(255 * fade_c))
                surface.blit(card, (bx, by))


_scene = DepotScene()


def scene():
    return _scene


def begin(level, *, in_briefing=True):
    return _scene.begin(level, in_briefing=in_briefing)


def unlock_play():
    return _scene.unlock_play()


def active():
    return _scene.active()


def update(keys=None):
    return _scene.update(keys)


def draw(surface):
    return _scene.draw(surface)


def handle_event(event):
    return _scene.handle_event(event)


def set_paused(paused):
    return _scene.set_paused(paused)


def abort():
    return _scene.abort()
