"""Unified tactical First-Person View (FPV) controller & overlay renderer.

Drives both Multiplayer (``ui.arena_view3d``) and Story Mode 3D firefights
(M6 Yard, M7 Raid, M8 Revenge Trap, M8 Duty Mansion) with:
  * Critically damped mouse-look inertia (sway & roll, damped 78% in ADS)
  * Strafe cant + subtle camera roll, sprint tuck + FOV surge, stride-coupled
    figure-8 walk bob, and landing dip (all ``reduced_motion``-safe)
  * Per-weapon asymmetric recoil impulse + slide blowback + Fallow 12 pump rack
  * Staged multi-part reload choreography (mag drop/insert, bolt/slide rack,
    shell-by-shell 12ga loading synced to Story Mode timers or MP reload_prog)
  * Holster/sling swap choreography, ``wall_k`` barrel tuck, FP melee hook
    punch (M6 Yard), study door-kick surge & crate grab (M8 Mansion)
  * Spinning 3D ejected brass casings & red-and-brass 12-gauge hulls
  * Scene-aware overlay lighting + bore-aligned 3D muzzle flash + K-9 holo
"""
import math

import pygame

from core.config import font_terminal_small
from core.state import STATE
from engine3d import Light

from . import k9_reload as _k9r
from . import fpv_meshes as M

# Fallow 12 Story Mode reload stage constants (mirrors missions.m7.raid3d)
_SG_PREP = 0.16
_SG_SHELL = 0.44
_SG_PUMP = 0.46
_SG_READY = 0.18

_PILL_CACHE = {}

# Weapon-tuned recoil feel: (kick_z, kick_pitch, kick_roll, kick_yaw, freq, damp)
_RECOIL_TUNING = {
    "pistol":            (0.055, 8.5,  3.2, 1.4, 21.0, 0.80),
    "suppressed_pistol": (0.040, 6.0,  2.2, 1.0, 23.0, 0.84),
    "k9_smg":            (0.048, 5.2,  2.4, 1.2, 24.0, 0.84),
    "os12":              (0.062, 6.8,  2.8, 1.5, 22.0, 0.82),
    "shotgun":           (0.112, 14.5, 5.4, 2.0, 17.5, 0.78),
    "kg74u":             (0.056, 6.2,  2.6, 1.4, 22.5, 0.82),
    "akm":               (0.078, 9.2,  3.6, 1.8, 20.0, 0.80),
    "sniper":            (0.125, 16.0, 4.8, 1.4, 16.5, 0.78),
    "lmg":               (0.072, 8.2,  3.8, 2.2, 19.5, 0.78),
    "tactical_lmg":      (0.054, 5.8,  2.4, 1.3, 22.5, 0.84),
}


def _clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def _smooth(x):
    x = _clamp(float(x), 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def _bolt_cycle(age, dur=0.076):
    """Crisp asymmetric blowback cycle (0..1 rearward travel) per shot."""
    if age < 0.0 or age >= dur:
        return 0.0
    peak = 0.016
    if age < peak:
        return 0.65 + 0.35 * (age / peak)
    u = (age - peak) / (dur - peak)
    return (1.0 - u) * (1.0 - u * 0.45)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _unit(v):
    ln = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
    return (v[0] / ln, v[1] / ln, v[2] / ln)


def _step_spring(val, vel, target, freq, damp, dt):
    """Unconditionally stable 2nd-order spring (sub-stepped on frame hitches)."""
    if dt <= 0.0:
        return val, vel
    steps = 2 if dt > 0.02 else 1
    h = dt / float(steps)
    w2 = freq * freq
    c = 2.0 * damp * freq
    for _ in range(steps):
        acc = (target - val) * w2 - vel * c
        vel += acc * h
        val += vel * h
    return val, vel


def _euler_cols(yaw_rad, pitch_rad, cant_rad):
    """Columns ``(c0, c1, c2)`` of R_yaw @ R_pitch @ R_cant in (rgt, up, fwd) space.

    Sign conventions:
      * ``+pitch`` tips muzzle (``+z``) UP (``+y``)
      * ``+yaw`` turns muzzle (``+z``) RIGHT (``+x``)
      * ``+cant`` rolls top (``+y``) LEFT (``-x``)
    """
    cy, sy = math.cos(yaw_rad), math.sin(yaw_rad)
    cp, sp = math.cos(pitch_rad), math.sin(pitch_rad)
    cc, sc = math.cos(cant_rad), math.sin(cant_rad)
    c0 = (cy * cc - sy * sp * sc, cp * sc, -sy * cc - cy * sp * sc)
    c1 = (-cy * sc - sy * sp * cc, cp * cc, sy * sc - cy * sp * cc)
    c2 = (sy * cp, sp, cy * cp)
    return (c0, c1, c2)


def _mul_cols(a, b):
    """Matrix multiply two 3x3 column-tuple matrices ``A @ B``."""
    out = []
    for col in b:
        out.append((
            a[0][0] * col[0] + a[1][0] * col[1] + a[2][0] * col[2],
            a[0][1] * col[0] + a[1][1] * col[1] + a[2][1] * col[2],
            a[0][2] * col[0] + a[1][2] * col[1] + a[2][2] * col[2],
        ))
    return tuple(out)


def _apply_cols(cols, v):
    c0, c1, c2 = cols
    return (
        c0[0] * v[0] + c1[0] * v[1] + c2[0] * v[2],
        c0[1] * v[0] + c1[1] * v[1] + c2[1] * v[2],
        c0[2] * v[0] + c1[2] * v[1] + c2[2] * v[2],
    )


def camera_basis(eye, tgt):
    """Yaw-convention-invariant ``(fwd, rgt, up)`` orthonormal basis from camera."""
    fwd = _unit((tgt[0] - eye[0], tgt[1] - eye[1], tgt[2] - eye[2]))
    rgt = _cross((0.0, 1.0, 0.0), fwd)
    rn = math.sqrt(rgt[0] ** 2 + rgt[1] ** 2 + rgt[2] ** 2)
    if rn < 1e-5:
        rgt = (1.0, 0.0, 0.0)
    else:
        rgt = (rgt[0] / rn, rgt[1] / rn, rgt[2] / rn)
    up = _cross(fwd, rgt)
    return fwd, rgt, up


def is_story_fp():
    """Session-wide Story Mode 3D first-person preference."""
    return bool(getattr(STATE, "fpv_mode", False))


def toggle_story_fp():
    nxt = not is_story_fp()
    STATE.fpv_mode = nxt
    return nxt


def normalize_rig(weapon):
    """Map Story Mode / MP weapon ids cleanly to canonical FPV rig names."""
    if weapon in M.WEAPONS:
        return weapon
    if weapon in ("rifle", "os12"):
        return "os12"
    if weapon in ("k9", "k9_smg"):
        return "k9_smg"
    if weapon in ("shotgun", "fallow12"):
        return "shotgun"
    return "pistol"


class FPVController:
    """Stateful inertial & animation controller for one player's FPV viewmodel."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.t = 0.0
        self.weapon = "pistol"
        # Mouse-look inertia springs
        self.sway_x = self.sway_xv = 0.0
        self.sway_y = self.sway_yv = 0.0
        self.sway_r = self.sway_rv = 0.0
        # Locomotion inertia springs
        self.strafe_k = self.strafe_kv = 0.0
        self.sprint_k = 0.0
        self.land_y = self.land_yv = 0.0
        self._last_py = None
        self._walk_speed = 0.0
        self._walk_phase = 0.0
        self._ads = 0.0
        # Recoil springs (z kickback, pitch rise, roll kick, yaw jitter)
        self.rec_z = self.rec_zv = 0.0
        self.rec_p = self.rec_pv = 0.0
        self.rec_r = self.rec_rv = 0.0
        self.rec_y = self.rec_yv = 0.0
        # Camera nod spring (reload slap / pump slam / door kick)
        self.nod_p = self.nod_pv = 0.0
        self.nod_r = self.nod_rv = 0.0
        # Shot / slide / pump / flash clocks
        self.last_shot_t = -9.0
        self.flash_seed = 0
        self.slide_k = 0.0
        self.bolt_k = 0.0
        self.pump_at = -9.0
        self._pump_ejected = True
        self._pump_slammed = True
        # Special one-shot beats (M6 Yard melee punch, M8 Mansion kick & crate)
        self.melee_t = -9.0
        self.melee_dur = 0.48
        self.melee_style = "punch"
        self.kick_t = -9.0
        self.kick_dur = 0.78
        self.crate_t = -9.0
        self.crate_dur = 0.85
        # Reload nod latch so each stage fires a single crisp impulse
        self._rel_last_stage = -1
        self._was_reloading = False
        # Ejected casings in camera-local space: [age, kind, pos, vel, rot, vrot]
        self.casings = []
        self._pending_eject = None  # kind to spawn on next compute_frame
        # Cached latest frame params passed to compute_frame
        self._reloading = False
        self._reload_prog = 0.0
        self._reload_elapsed = None
        self._reload_n = None
        self._reload_dry = True
        self._swapping = False
        self._swap_u = 1.0
        self._wall_k = 0.0
        # Defusal FPV plant/defuse choreography override
        self._defusal_action = None
        self._defusal_prog = 0.0
        self._defusal_kit = False

    def set_defusal_action(self, action, progress=0.0, has_kit=False):
        """Drive FPV planting/defusing animations (action='plant'|'defuse'|None)."""
        self._defusal_action = action if action in ("plant", "defuse") else None
        self._defusal_prog = _clamp(float(progress), 0.0, 1.0)
        self._defusal_kit = bool(has_kit)

    def defusal_camera_offsets(self):
        """Return ``(crouch_y, pitch_bias_deg, nod_pitch_deg, nod_roll_deg)``."""
        if self._defusal_action not in ("plant", "defuse"):
            return 0.0, 0.0, 0.0, 0.0
        from ui import defusal_anim3d as _da3d
        return _da3d.fpv_camera_offsets(
            self._defusal_action, self._defusal_prog, self._defusal_kit,
            reduced_motion=bool(getattr(STATE, "reduced_motion", False)),
        )

    def on_mouse_rel(self, dx, dy):
        """Feed raw pointer movement (dx > 0 right, dy > 0 down) into sway spring."""
        if getattr(STATE, "reduced_motion", False):
            return
        dx = _clamp(float(dx), -42.0, 42.0)
        dy = _clamp(float(dy), -42.0, 42.0)
        self.sway_xv -= dx * 0.0085
        self.sway_yv += dy * 0.0075
        self.sway_rv -= dx * 0.14

    def on_shot(self, weapon, *, pump_delay=0.12, recoil_scale=1.0, burst_k=0.0):
        """Trigger weapon-tuned recoil impulse, slide/pump action, and brass.

        ``recoil_scale`` / ``burst_k`` default to 1.0 / 0.0 so Story Mode stays identical.
        """
        rig = normalize_rig(weapon)
        self.weapon = rig
        self.last_shot_t = self.t
        self.flash_seed += 1
        kz, kp, kr, ky, _freq, _damp = _RECOIL_TUNING.get(rig, _RECOIL_TUNING["pistol"])
        mul = float(recoil_scale) * (1.0 + 0.35 * max(0.0, float(burst_k)))
        ads_damp = (1.0 - 0.48 * self._ads) * mul
        # Deterministic micro-sign variation per shot
        h1 = math.sin(self.flash_seed * 12.9898) * 43758.5453
        h1 = (h1 - math.floor(h1)) * 2.0 - 1.0
        h2 = math.sin(self.flash_seed * 78.233) * 24634.6345
        h2 = (h2 - math.floor(h2)) * 2.0 - 1.0

        self.rec_zv += kz * 16.0 * ads_damp
        self.rec_pv += kp * 14.0 * ads_damp
        self.rec_rv += kr * (0.45 + 0.55 * h1) * 12.0 * ads_damp
        self.rec_yv += ky * h2 * 10.0 * ads_damp

        if rig == "pistol":
            self.slide_k = 1.0
            self._pending_eject = "brass_9"
        elif rig in ("k9_smg", "suppressed_pistol"):
            self._pending_eject = "brass_9"
        elif rig in ("os12", "kg74u", "akm", "sniper", "lmg", "tactical_lmg"):
            self._pending_eject = "brass_556"
        elif rig == "shotgun":
            self.pump_at = self.t + float(pump_delay)
            self._pump_ejected = False
            self._pump_slammed = False

    def on_melee(self, dur=0.48, style="punch"):
        """``punch``: the right fist, gun aside. ``butt``: the gun itself, both hands on it."""
        self.melee_style = style
        self.melee_t = self.t
        self.melee_dur = max(0.25, float(dur))
        self.nod_pv -= 10.0
        self.nod_rv += 26.0

    def on_door_kick(self, dur=0.78):
        self.kick_t = self.t
        self.kick_dur = max(0.35, float(dur))
        self.nod_pv += 18.0
        self.nod_rv -= 32.0

    def on_crate_grab(self, dur=0.85):
        self.crate_t = self.t
        self.crate_dur = max(0.4, float(dur))
        self.nod_pv -= 8.0

    def _bump_nod(self, dp=0.0, dr=0.0):
        if getattr(STATE, "reduced_motion", False):
            return
        self.nod_pv += dp
        self.nod_rv += dr

    def update(self, dt, *, weapon="pistol", walk_speed=0.0, strafe_speed=0.0,
               walk_phase=0.0, sprint=False, ads=0.0, reloading=False,
               reload_prog=0.0, reload_elapsed=None, reload_n=None,
               reload_dry=True, swapping=False, swap_u=1.0, wall_k=0.0,
               py=None):
        dt = _clamp(float(dt), 0.0, 0.05)
        self.t += dt
        rig = normalize_rig(weapon)
        self.weapon = rig
        self._walk_speed = float(walk_speed)
        self._walk_phase = float(walk_phase)
        self._ads = _clamp(float(ads), 0.0, 1.0)
        self._reloading = bool(reloading)
        self._reload_prog = _clamp(float(reload_prog), 0.0, 1.0)
        self._reload_elapsed = reload_elapsed
        self._reload_n = reload_n
        self._reload_dry = bool(reload_dry)
        self._swapping = bool(swapping)
        self._swap_u = _clamp(float(swap_u), 0.0, 1.0)
        self._wall_k = _clamp(float(wall_k), 0.0, 1.0)

        # Landing dip when stepping down stairs / platform edges
        if py is not None:
            if self._last_py is not None and (self._last_py - py) > 0.08:
                drop = _clamp(self._last_py - py, 0.0, 0.65)
                self.land_yv -= drop * 1.4
            self._last_py = float(py)

        # Mouse sway spring
        self.sway_x, self.sway_xv = _step_spring(self.sway_x, self.sway_xv, 0.0, 13.0, 0.85, dt)
        self.sway_y, self.sway_yv = _step_spring(self.sway_y, self.sway_yv, 0.0, 13.0, 0.85, dt)
        self.sway_r, self.sway_rv = _step_spring(self.sway_r, self.sway_rv, 0.0, 12.0, 0.82, dt)
        self.sway_x = _clamp(self.sway_x, -0.055, 0.055)
        self.sway_y = _clamp(self.sway_y, -0.045, 0.045)
        self.sway_r = _clamp(self.sway_r, -8.5, 8.5)

        # Strafe & sprint springs
        st_tgt = _clamp(float(strafe_speed) / 3.4, -1.0, 1.0)
        self.strafe_k, self.strafe_kv = _step_spring(self.strafe_k, self.strafe_kv, st_tgt, 11.0, 0.88, dt)
        want_sp = 1.0 if (sprint and not reloading and not swapping and self._ads < 0.25) else 0.0
        sp_rate = 9.0 if want_sp > self.sprint_k else 13.0
        self.sprint_k += (want_sp - self.sprint_k) * min(1.0, dt * sp_rate)
        self.land_y, self.land_yv = _step_spring(self.land_y, self.land_yv, 0.0, 14.0, 0.80, dt)
        self.land_y = _clamp(self.land_y, -0.075, 0.04)

        # Multi-axis recoil recovery
        _kz, _kp, _kr, _ky, freq, damp = _RECOIL_TUNING.get(rig, _RECOIL_TUNING["pistol"])
        self.rec_z, self.rec_zv = _step_spring(self.rec_z, self.rec_zv, 0.0, freq, damp, dt)
        self.rec_p, self.rec_pv = _step_spring(self.rec_p, self.rec_pv, 0.0, freq * 0.9, damp, dt)
        self.rec_r, self.rec_rv = _step_spring(self.rec_r, self.rec_rv, 0.0, freq * 0.85, damp, dt)
        self.rec_y, self.rec_yv = _step_spring(self.rec_y, self.rec_yv, 0.0, freq * 0.9, damp, dt)
        self.rec_z = _clamp(self.rec_z, -0.02, 0.17)
        self.rec_p = _clamp(self.rec_p, -4.0, 24.0)
        self.rec_r = _clamp(self.rec_r, -12.0, 12.0)
        self.rec_y = _clamp(self.rec_y, -6.5, 6.5)

        # Camera nod spring
        self.nod_p, self.nod_pv = _step_spring(self.nod_p, self.nod_pv, 0.0, 15.0, 0.82, dt)
        self.nod_r, self.nod_rv = _step_spring(self.nod_r, self.nod_rv, 0.0, 14.0, 0.82, dt)
        self.nod_p = _clamp(self.nod_p, -3.5, 4.5)
        self.nod_r = _clamp(self.nod_r, -5.0, 5.0)

        # Pistol slide & fallback bolt snap recovery
        self.slide_k = max(0.0, self.slide_k - dt * 13.5)
        self.bolt_k = max(0.0, self.bolt_k - dt * 16.0)

        # Fallow 12 post-shot pump rack shell ejection & slam nod
        if rig == "shotgun" and not reloading:
            p_age = self.t - self.pump_at
            if 0.0 <= p_age < 0.36:
                u = p_age / 0.32
                if u >= 0.36 and not self._pump_ejected:
                    self._pump_ejected = True
                    self._pending_eject = "shell_12"
                    self._bump_nod(dp=4.5, dr=5.0)
                if u >= 0.84 and not self._pump_slammed:
                    self._pump_slammed = True
                    self._bump_nod(dp=-5.5, dr=-3.5)

        # Reload stage tactile camera nods
        if reloading:
            if not self._was_reloading:
                self._rel_last_stage = -1
            if rig == "shotgun":
                st_idx = int(self._reload_prog * 5.0)
                if st_idx != self._rel_last_stage and st_idx in (1, 2, 3, 4):
                    self._rel_last_stage = st_idx
                    self._bump_nod(dp=4.2, dr=-3.0)
            else:
                if self._reload_prog >= 0.62 and self._rel_last_stage < 1:
                    self._rel_last_stage = 1
                    self._bump_nod(dp=7.0, dr=-4.0)
                elif self._reload_prog >= 0.82 and self._rel_last_stage < 2:
                    self._rel_last_stage = 2
                    self._bump_nod(dp=-5.5, dr=4.5)
        self._was_reloading = reloading

        # Step spinning camera-space ejected casings
        keep = []
        for c in self.casings:
            c[0] += dt
            if c[0] >= 0.65:
                continue
            p, v, rot, vrot = c[2], c[3], c[4], c[5]
            v[1] -= 7.8 * dt
            p[0] += v[0] * dt
            p[1] += v[1] * dt
            p[2] += v[2] * dt
            rot[0] += vrot[0] * dt
            rot[1] += vrot[1] * dt
            rot[2] += vrot[2] * dt
            keep.append(c)
        self.casings = keep[-10:]

    def camera_offsets(self):
        """Return ``(rgt_bob, up_bob, pitch_nod_deg, roll_deg, fov_delta)``."""
        red = bool(getattr(STATE, "reduced_motion", False))
        a = self._ads
        bob_scale = 0.0 if red else min(1.0, self._walk_speed / 3.4) * (1.0 - 0.72 * a)
        bob_up = 0.020 * math.sin(self._walk_phase * 2.0) * bob_scale + (0.0 if red else self.land_y * 0.45)
        bob_rgt = 0.011 * math.cos(self._walk_phase) * bob_scale
        roll = 0.0 if red else (-0.85 * self.strafe_k * (1.0 - 0.65 * a) + self.nod_r * 0.45)
        nod_p = 0.0 if red else self.nod_p * 0.45
        fov_delta = (4.5 * self.sprint_k) if not red else (1.5 * self.sprint_k)
        # M8 Mansion study door kick surge
        k_age = self.t - self.kick_t
        if 0.0 <= k_age < self.kick_dur and not red:
            u = k_age / self.kick_dur
            peak = math.sin(min(1.0, u / 0.42) * math.pi) if u < 0.42 else 0.0
            roll -= 4.2 * peak
            nod_p += 3.2 * peak
            bob_up -= 0.045 * peak
        return bob_rgt, bob_up, nod_p, roll, fov_delta

    def _pump_stroke(self):
        """0..1 wooden pump rearward stroke (firing pump or shotgun reload)."""
        p_age = self.t - self.pump_at
        if 0.0 <= p_age < 0.32:
            u = p_age / 0.32
            if u < 0.42:
                return _smooth(u / 0.42)
            if u < 0.56:
                return 1.0
            return 1.0 - _smooth((u - 0.56) / 0.44)
        return 0.0

    def _solve_reload(self, rig, bundle=None):
        """Return reload deltas for gun, left hand, moving part, and extra prop."""
        out = dict(
            gun_off=(0.0, 0.0, 0.0),
            gun_rot=(0.0, 0.0, 0.0),      # (yaw, pitch, cant) deg
            lhand_off=(0.0, 0.0, 0.0),
            lhand_rot=(0.0, 0.0, 0.0),
            part_off=(0.0, 0.0, 0.0),
            part_rot=(0.0, 0.0, 0.0),
            part_show=True,
            bolt_off=(0.0, 0.0, 0.0),
            extra_off=(0.0, 0.0, 0.0),
            extra_rot=(0.0, 0.0, 0.0),
            extra_show=False,
        )
        if not self._reloading:
            return out

        p = self._reload_prog
        if rig == "pistol":
            u_env = _smooth(p / 0.16) * (1.0 - _smooth((p - 0.86) / 0.14))
            jolt = math.sin(_clamp((p - 0.56) / 0.12, 0.0, 1.0) * math.pi)
            out["gun_off"] = (-0.03 * u_env, -0.055 * u_env + 0.018 * jolt, -0.04 * u_env)
            out["gun_rot"] = (-10.0 * u_env, 14.0 * u_env + 5.0 * jolt, 26.0 * u_env)
            # Mag drop -> pouch -> slap in -> slide rack
            if p < 0.22:
                k = _smooth(p / 0.22)
                out["lhand_off"] = (-0.04 * k, -0.22 * k, -0.03 * k)
                out["extra_show"] = True
                out["extra_off"] = (0.0, -0.24 * k, -0.04 * k)
            elif p < 0.56:
                k = _smooth((p - 0.22) / 0.34)
                out["lhand_off"] = (-0.02 * (1.0 - k), -0.24 * (1.0 - k) - 0.02, -0.02 * (1.0 - k))
                out["extra_show"] = True
                out["extra_off"] = (0.0, -0.20 * (1.0 - k), -0.03 * (1.0 - k))
            elif p < 0.70:
                k = _smooth((p - 0.56) / 0.14)
                out["lhand_off"] = (0.0, -0.04 * (1.0 - k) + 0.08 * k, 0.03 * k)
                out["extra_show"] = True
            elif p < 0.88:
                q = (p - 0.70) / 0.18
                pull = _smooth(q / 0.5) if q < 0.5 else 1.0 - _smooth((q - 0.5) / 0.5)
                out["lhand_off"] = (-0.005, 0.105, 0.04 - 0.055 * pull)
                out["part_off"] = (0.0, 0.0, -0.040 * pull)
            else:
                k = _smooth((p - 0.88) / 0.12)
                out["lhand_off"] = (0.0, 0.105 * (1.0 - k), 0.04 * (1.0 - k))
            return out

        if rig == "k9_smg":
            dry = bool(self._reload_dry)
            spec = M.WEAPONS["k9_smg"]
            lh = spec["lhand"]
            mag_axis = (bundle.get("mag_axis") if bundle else None) or _k9r.DEFAULT_MAG_AXIS
            mag_grip = (bundle.get("mag_grip") if bundle else None) or _k9r.DEFAULT_MAG_GRIP
            st = _k9r.reload_state(p, dry=dry, mag_axis=mag_axis)
            hold, rack_k, slap, bpull, bkick = (
                st["hold"], st["rack_k"], st["slap"], st["bolt_pull"], st["bolt_kick"],
            )
            # Cant left-side-up (-cant) & lift muzzle (+pitch) so the flared
            # magwell, incoming fresh mag, and blue charging handle stay in view.
            out["gun_off"] = (
                -0.045 * hold + 0.010 * rack_k,
                0.022 * hold + 0.024 * slap - 0.010 * bkick,
                -0.045 * hold - 0.024 * bkick,
            )
            out["gun_rot"] = (
                -18.0 * hold - 4.0 * rack_k,
                14.0 * hold - 4.0 * rack_k + 4.0 * slap - 2.5 * bkick,
                -24.0 * hold - 8.0 * rack_k - 4.0 * slap,
            )
            # Old magazine (part) + Fresh magazine (extra)
            out["part_show"] = st["old_off"] is not None
            if st["old_off"] is not None:
                out["part_off"] = st["old_off"]
                out["part_rot"] = (st["old_rot"][1], -st["old_rot"][0], -st["old_rot"][2])
            out["extra_show"] = st["fresh_off"] is not None
            if st["fresh_off"] is not None:
                out["extra_off"] = st["fresh_off"]
                out["extra_rot"] = (st["fresh_rot"][1], -st["fresh_rot"][0], -st["fresh_rot"][2])
            out["bolt_off"] = (0.0, 0.0, -bpull)

            # Articulated left hand: grip/strip old mag -> pouch -> carry fresh
            # mag up and seat it -> rack charging handle (dry) -> foregrip.
            to_mag = (-0.020 - lh[0], mag_grip[1] - lh[1], mag_grip[2] - lh[2])
            to_pouch = (-0.12 - lh[0], -0.28 - lh[1], 0.14 - lh[2])
            to_ch = (-0.056 - lh[0], 0.170 - lh[1], 0.282 - bpull - lh[2])

            def _l3(a, b, u):
                return (a[0] + (b[0] - a[0]) * u,
                        a[1] + (b[1] - a[1]) * u,
                        a[2] + (b[2] - a[2]) * u)

            if dry:
                if p < 0.32:
                    u = _smooth((p - 0.04) / 0.28)
                    out["lhand_off"] = _l3((0.0, 0.0, 0.0), to_pouch, u)
                    out["lhand_rot"] = _l3((0.0, 0.0, 0.0), (12.0, 18.0, -22.0), u)
                elif p < 0.58:
                    fo, fr = st["fresh_off"], st["fresh_rot"]
                    out["lhand_off"] = (to_mag[0] + fo[0], to_mag[1] + fo[1], to_mag[2] + fo[2])
                    out["lhand_rot"] = (fr[1], 14.0 - fr[0], -fr[2])
                elif p < 0.64:
                    tap = _k9r._bump(p, 0.58, 0.61, 0.64)
                    out["lhand_off"] = (to_mag[0], to_mag[1] - 0.028 * (1.0 - tap), to_mag[2] + 0.01)
                    out["lhand_rot"] = (0.0, 14.0, 0.0)
                elif p < 0.74:
                    u = _smooth((p - 0.64) / 0.10)
                    out["lhand_off"] = _l3((to_mag[0], to_mag[1] - 0.028, to_mag[2] + 0.01), to_ch, u)
                    out["lhand_rot"] = _l3((0.0, 14.0, 0.0), (-8.0, -6.0, 30.0), u)
                elif p < 0.86:
                    out["lhand_off"] = to_ch
                    out["lhand_rot"] = (-8.0, -6.0, 30.0)
                else:
                    u = _smooth((p - 0.86) / 0.13)
                    out["lhand_off"] = _l3(to_ch, (0.0, 0.0, 0.0), u)
                    out["lhand_rot"] = _l3((-8.0, -6.0, 30.0), (0.0, 0.0, 0.0), u)
            else:
                if p < 0.18:
                    u = _smooth(p / 0.18)
                    out["lhand_off"] = _l3((0.0, 0.0, 0.0), to_mag, u)
                    out["lhand_rot"] = _l3((0.0, 0.0, 0.0), (0.0, 14.0, 0.0), u)
                elif p < 0.35:
                    oo, orot = st["old_off"], st["old_rot"]
                    out["lhand_off"] = (to_mag[0] + oo[0], to_mag[1] + oo[1], to_mag[2] + oo[2])
                    out["lhand_rot"] = (orot[1], 14.0 - orot[0], -orot[2])
                elif p < 0.36:
                    out["lhand_off"] = to_pouch
                    out["lhand_rot"] = (12.0, 18.0, -22.0)
                elif p < 0.58:
                    fo, fr = st["fresh_off"], st["fresh_rot"]
                    out["lhand_off"] = (to_mag[0] + fo[0], to_mag[1] + fo[1], to_mag[2] + fo[2])
                    out["lhand_rot"] = (fr[1], 14.0 - fr[0], -fr[2])
                elif p < 0.65:
                    tap = _k9r._bump(p, 0.58, 0.615, 0.65)
                    out["lhand_off"] = (to_mag[0], to_mag[1] - 0.028 * (1.0 - tap), to_mag[2] + 0.01)
                    out["lhand_rot"] = (0.0, 14.0, 0.0)
                else:
                    u = _smooth((p - 0.65) / 0.25)
                    out["lhand_off"] = _l3((to_mag[0], to_mag[1] - 0.028, to_mag[2] + 0.01),
                                           (0.0, 0.0, 0.0), u)
                    out["lhand_rot"] = _l3((0.0, 14.0, 0.0), (0.0, 0.0, 0.0), u)
            return out

        if rig == "os12":
            u_env = _smooth(p / 0.15) * (1.0 - _smooth((p - 0.86) / 0.14))
            jolt = math.sin(_clamp((p - 0.62) / 0.10, 0.0, 1.0) * math.pi)
            out["gun_off"] = (-0.03 * u_env, -0.075 * u_env + 0.024 * jolt, -0.045 * u_env)
            out["gun_rot"] = (10.0 * u_env, 13.0 * u_env + 4.5 * jolt, -22.0 * u_env)
            to_mag = (0.024, -0.110, -0.130)
            to_ch = (0.072, 0.052, -0.155)
            if p < 0.16:
                k = _smooth(p / 0.16)
                out["lhand_off"] = tuple(c * k for c in to_mag)
            elif p < 0.40:
                k = _smooth((p - 0.16) / 0.24)
                out["lhand_off"] = (to_mag[0], to_mag[1] - 0.23 * k, to_mag[2] + 0.03 * k)
                out["part_off"] = (0.0, -0.23 * k, 0.03 * k)
                out["part_rot"] = (0.0, -24.0 * k, 0.0)
            elif p < 0.64:
                k = _smooth((p - 0.40) / 0.24)
                drop = 0.23 * (1.0 - k)
                out["lhand_off"] = (to_mag[0], to_mag[1] - drop, to_mag[2] + 0.03 * (1.0 - k))
                out["part_off"] = (0.0, -drop, 0.03 * (1.0 - k))
                out["part_rot"] = (0.0, -20.0 * (1.0 - k), 0.0)
            elif p < 0.84:
                q = (p - 0.64) / 0.20
                if q < 0.35:
                    k = _smooth(q / 0.35)
                    out["lhand_off"] = tuple(to_mag[i] + (to_ch[i] - to_mag[i]) * k for i in range(3))
                else:
                    r_q = (q - 0.35) / 0.65
                    pull = _smooth(r_q / 0.48) if r_q < 0.48 else 1.0 - _smooth((r_q - 0.48) / 0.52)
                    out["lhand_off"] = (to_ch[0], to_ch[1], to_ch[2] - 0.085 * pull)
                    out["bolt_off"] = (0.0, 0.0, -0.060 * pull)
                    out["gun_off"] = (out["gun_off"][0], out["gun_off"][1], out["gun_off"][2] - 0.025 * pull)
            else:
                k = _smooth((p - 0.84) / 0.16)
                out["lhand_off"] = tuple(to_ch[i] * (1.0 - k) for i in range(3))
            return out

        if rig != "shotgun":
            # Smooth tactical mag-swap & charging dip for GLB rifles, LMGs, sniper & supp pistol
            u_env = _smooth(p / 0.16) * (1.0 - _smooth((p - 0.84) / 0.16))
            jolt = math.sin(_clamp((p - 0.58) / 0.12, 0.0, 1.0) * math.pi)
            out["gun_off"] = (-0.035 * u_env, -0.070 * u_env + 0.022 * jolt, -0.045 * u_env)
            out["gun_rot"] = (10.0 * u_env, 14.0 * u_env + 4.5 * jolt, -24.0 * u_env)
            if p < 0.35:
                k = _smooth(p / 0.35)
                out["lhand_off"] = (0.02 * k, -0.22 * k, -0.10 * k)
            elif p < 0.65:
                k = _smooth((p - 0.35) / 0.30)
                out["lhand_off"] = (0.02 * (1.0 - k), -0.22 * (1.0 - k), -0.10 * (1.0 - k))
            else:
                q = _smooth((p - 0.65) / 0.35)
                out["lhand_off"] = (0.0, 0.04 * math.sin(q * math.pi), -0.08 * math.sin(q * math.pi))
            return out

        # Shotgun (Fallow 12): shell-by-shell loading + dry pump rack
        n_shells = max(1, int(self._reload_n)) if self._reload_n else 3
        dry = bool(self._reload_dry)
        want_dur = _SG_PREP + n_shells * _SG_SHELL + (_SG_PUMP if dry else _SG_READY)
        if self._reload_elapsed is not None and self._reload_n:
            u = _clamp(float(self._reload_elapsed), 0.0, want_dur)
        else:
            u = p * want_dur
        t_last = _SG_PREP + n_shells * _SG_SHELL
        tilt_in = _smooth(u / _SG_PREP)
        tilt_out = 1.0 - _smooth((u - (want_dur - 0.20)) / 0.20)
        env = tilt_in * tilt_out
        port_rel = (0.015, -0.075, -0.195)     # bottom loading gate relative to pump hand
        pouch_rel = (-0.04, -0.28, -0.22)
        jolt = 0.0
        if u < _SG_PREP:
            k = _smooth(u / _SG_PREP)
            out["lhand_off"] = tuple(pouch_rel[i] * k for i in range(3))
        elif u < t_last:
            local = (u - _SG_PREP) % _SG_SHELL
            t_pre = 0.42 * _SG_SHELL
            t_in = 0.72 * _SG_SHELL
            if local < t_pre:
                k = _smooth(local / t_pre)
                lh = tuple(pouch_rel[i] + (port_rel[i] - pouch_rel[i]) * k for i in range(3))
                out["lhand_off"] = lh
                out["extra_show"] = True
                out["extra_off"] = (lh[0] + 0.015, lh[1] + 0.026, lh[2] + 0.018)
                out["extra_rot"] = (0.0, 26.0 * (1.0 - k), 0.0)
            elif local < t_in:
                k = _smooth((local - t_pre) / (t_in - t_pre))
                jolt = math.sin(k * math.pi)
                lh = (port_rel[0], port_rel[1] + 0.055 * k, port_rel[2] + 0.015 * k)
                out["lhand_off"] = lh
                out["extra_show"] = True
                out["extra_off"] = (lh[0] + 0.012, lh[1] + 0.025, lh[2] + 0.022)
            else:
                k = _smooth((local - t_in) / (_SG_SHELL - t_in))
                out["lhand_off"] = tuple(port_rel[i] + (pouch_rel[i] - port_rel[i]) * k for i in range(3))
        else:
            rem = u - t_last
            tail = max(0.08, want_dur - t_last)
            if dry:
                if rem < 0.14:
                    k = _smooth(rem / 0.14)
                    out["lhand_off"] = tuple(port_rel[i] * (1.0 - k) for i in range(3))
                elif rem < 0.36:
                    q = (rem - 0.14) / 0.22
                    pk = _smooth(q / 0.45) if q < 0.45 else (1.0 if q < 0.58 else 1.0 - _smooth((q - 0.58) / 0.42))
                    out["part_off"] = (0.0, 0.0, -0.075 * pk)
                    out["lhand_off"] = (0.0, 0.0, -0.075 * pk)
                    env *= (1.0 - 0.5 * pk)
                else:
                    env = 0.0
            else:
                k = _smooth(rem / tail)
                out["lhand_off"] = tuple(port_rel[i] * (1.0 - k) for i in range(3))

        out["gun_off"] = (-0.025 * env, -0.045 * env + 0.020 * jolt, -0.05 * env)
        out["gun_rot"] = (12.0 * env, 17.0 * env + 4.0 * jolt, -34.0 * env)
        return out

    def compute_frame(self, eye, fwd, rgt, up, arms, rig, *, finish=None,
                      ads=None, reduced_motion=None):
        """Compute world-space part transforms, muzzle tip, sight & casings."""
        rig = normalize_rig(rig)
        bundle = M.get_weapon_parts(rig, arms, finish=finish)
        spec = bundle["spec"]
        k = spec["scale"]
        red = bool(getattr(STATE, "reduced_motion", False)) if reduced_motion is None else bool(reduced_motion)
        a_in = self._ads if ads is None else _clamp(float(ads), 0.0, 1.0)
        a = 0.0 if (self._reloading or self._swapping or self._wall_k > 0.35) else a_in
        motion = 0.0 if red else (1.0 - 0.78 * a)
        bob_motion = 0.0 if red else (1.0 - 0.85 * a)

        # Idle breath + distance-synced figure-8 walk sway
        bob_amp = min(1.0, self._walk_speed / 3.4) * bob_motion
        sway_x = (0.0040 * math.cos(self.t * 1.35) * motion
                  + 0.015 * math.sin(self._walk_phase) * bob_amp
                  + self.sway_x * motion
                  - 0.018 * self.strafe_k * (1.0 - 0.75 * a))
        sway_y = (0.0048 * math.sin(self.t * 2.45) * motion
                  + 0.012 * abs(math.cos(self._walk_phase)) * bob_amp
                  + self.sway_y * motion
                  + (0.0 if red else self.land_y * (1.0 - 0.7 * a)))

        # Sprint chest tuck
        sp = self.sprint_k * (1.0 - a)
        sp_x = -0.065 * sp
        sp_y = -0.055 * sp + (0.018 * math.sin(self._walk_phase * 2.0) * sp if not red else 0.0)
        sp_z = -0.045 * sp
        sp_yaw = -24.0 * sp + (4.0 * math.sin(self._walk_phase) * sp if not red else 0.0)
        sp_pitch = -11.0 * sp
        sp_cant = 18.0 * sp

        # Weapon swap holster dip & draw roll
        swap_k = 0.0
        swap_roll = 0.0
        if self._swapping:
            u = self._swap_u
            swap_k = _smooth(u * 2.0) if u < 0.5 else _smooth((1.0 - u) * 2.0)
            swap_roll = 26.0 * swap_k * (1.0 if u < 0.5 else -0.7)

        # Reload pose
        rel = self._solve_reload(rig, bundle=bundle)
        rg_x, rg_y, rg_z = rel["gun_off"]
        rg_yaw, rg_pitch, rg_cant = rel["gun_rot"]

        # Shotgun pump rack (outside reload)
        pump_k = self._pump_stroke() if (rig == "shotgun" and not self._reloading) else 0.0

        # FP melee: M6 Yard hook punch, or the gun butt
        m_age = self.t - self.melee_t
        melee_gun_x = melee_gun_y = melee_gun_z = 0.0
        melee_gun_yaw = melee_gun_pitch = melee_gun_cant = 0.0
        rhand_off = (0.0, 0.0, 0.0)
        rhand_rot = (0.0, 0.0, 0.0)
        if 0.0 <= m_age < self.melee_dur and self.melee_style == "butt":
            mu = m_age / self.melee_dur
            ck = _smooth(mu / 0.24) * (1.0 - _smooth((mu - 0.24) / 0.16))
            st = _smooth((mu - 0.24) / 0.16) * (1.0 - _smooth((mu - 0.54) / 0.46))
            melee_gun_x = 0.07 * ck - 0.17 * st
            melee_gun_y = -0.05 * ck + 0.05 * st
            melee_gun_z = -0.09 * ck + 0.16 * st
            melee_gun_yaw = 10.0 * ck - 72.0 * st
            melee_gun_pitch = 16.0 * ck + 26.0 * st
            melee_gun_cant = -14.0 * ck + 38.0 * st
        elif 0.0 <= m_age < self.melee_dur:
            mu = m_age / self.melee_dur
            g_env = _smooth(mu / 0.18) * (1.0 - _smooth((mu - 0.66) / 0.34))
            melee_gun_x = -0.18 * g_env
            melee_gun_y = -0.14 * g_env
            melee_gun_yaw = 24.0 * g_env
            melee_gun_cant = 34.0 * g_env
            # Right fist cocks back then snaps across center-screen
            if mu < 0.26:
                ck = _smooth(mu / 0.26)
                rhand_off = (0.14 * ck, -0.05 * ck, -0.14 * ck)
                rhand_rot = (18.0 * ck, -14.0 * ck, -20.0 * ck)
            elif mu < 0.42:
                pk = 1.0 - (1.0 - (mu - 0.26) / 0.16) ** 3
                rhand_off = (0.14 - 0.24 * pk, -0.05 + 0.14 * pk, -0.14 + 0.46 * pk)
                rhand_rot = (18.0 - 44.0 * pk, -14.0 + 22.0 * pk, -20.0 + 54.0 * pk)
            elif mu < 0.58:
                rhand_off = (-0.10, 0.09, 0.32)
                rhand_rot = (-26.0, 8.0, 34.0)
            else:
                rk = _smooth((mu - 0.58) / 0.42)
                rhand_off = (-0.10 * (1.0 - rk), 0.09 * (1.0 - rk), 0.32 * (1.0 - rk))
                rhand_rot = (-26.0 * (1.0 - rk), 8.0 * (1.0 - rk), 34.0 * (1.0 - rk))

        # M8 Mansion FP door kick & crate reach
        k_age = self.t - self.kick_t
        kick_dip = kick_roll = 0.0
        if 0.0 <= k_age < self.kick_dur:
            ku = k_age / self.kick_dur
            kenv = _smooth(ku / 0.18) * (1.0 - _smooth((ku - 0.55) / 0.45))
            kick_dip = 0.12 * kenv
            kick_roll = 28.0 * kenv

        c_age = self.t - self.crate_t
        crate_l_off = (0.0, 0.0, 0.0)
        crate_roll = 0.0
        if 0.0 <= c_age < self.crate_dur and not self._reloading:
            cu = c_age / self.crate_dur
            cenv = _smooth(cu / 0.22) * (1.0 - _smooth((cu - 0.72) / 0.28))
            crate_l_off = (-0.06 * cenv, -0.16 * cenv, 0.10 * cenv)
            crate_roll = -14.0 * cenv

        # Wall tuck
        wk = self._wall_k
        wall_back = 0.13 * wk
        wall_dip = 0.075 * wk

        # Active Bomb Defusal FPV planting / defusing choreography
        df_parts = []
        df_dip = 0.0
        if self._defusal_action in ("plant", "defuse"):
            from ui import defusal_anim3d as _da3d
            df_parts, df_dip = _da3d.build_fpv_parts(
                self._defusal_action, self._defusal_prog, self._defusal_kit,
                arms, eye, fwd, rgt, up, self.t,
            )

        hip_f, hip_r, hip_d = spec["hip"]
        sight = spec["sight"]
        sight_x, sight_y = sight[0] * k, sight[1] * k

        fwd_d = (hip_f + (spec["ads_fwd"] - hip_f) * a
                 - self.rec_z + rg_z + sp_z - wall_back + melee_gun_z)
        rgt_o = (hip_r * (1.0 - a) - sight_x * a
                 + sway_x + rg_x + sp_x + melee_gun_x)
        dwn_o = (hip_d + (sight_y - hip_d) * a
                 - sway_y - rg_y - sp_y - melee_gun_y
                 + 0.23 * swap_k + wall_dip + kick_dip + 0.34 * df_dip)

        origin = (
            eye[0] + fwd[0] * fwd_d + rgt[0] * rgt_o - up[0] * dwn_o,
            eye[1] + fwd[1] * fwd_d + rgt[1] * rgt_o - up[1] * dwn_o,
            eye[2] + fwd[2] * fwd_d + rgt[2] * rgt_o - up[2] * dwn_o,
        )

        # Base hip toe-in settles cleanly to 0 on ADS
        yaw_deg = (-4.5 * (1.0 - a) + self.rec_y + rg_yaw + sp_yaw
                   + melee_gun_yaw - 20.0 * wk)
        pitch_deg = (self.rec_p + rg_pitch + sp_pitch + 4.0 * pump_k
                     - 28.0 * swap_k - 14.0 * wk + melee_gun_pitch)
        cant_deg = (4.0 * (1.0 - a) + self.rec_r + rg_cant + sp_cant + swap_roll
                    + melee_gun_cant + kick_roll + crate_roll + 18.0 * wk
                    + 5.0 * pump_k
                    + (0.0 if red else (self.sway_r * motion - 3.8 * self.strafe_k * (1.0 - 0.8 * a))))

        loc_cols = _euler_cols(math.radians(yaw_deg),
                               math.radians(pitch_deg),
                               math.radians(cant_deg))
        cam_cols = (rgt, up, fwd)
        gun_world_cols = _mul_cols(cam_cols, loc_cols)

        def gun_to_world(pt):
            wx, wy, wz = _apply_cols(gun_world_cols, (pt[0] * k, pt[1] * k, pt[2] * k))
            return (origin[0] + wx, origin[1] + wy, origin[2] + wz)

        # Assemble per-part world transforms: (mesh, origin_w, world_cols, scale)
        parts_draw = []
        if df_dip < 0.92:
            parts_draw.append((bundle["body"], origin, gun_world_cols, k))

            # Right firing hand (locked to grip, except during M6 Yard melee punch)
            if rhand_off != (0.0, 0.0, 0.0) or rhand_rot != (0.0, 0.0, 0.0):
                rh_loc = _euler_cols(math.radians(rhand_rot[0]),
                                     math.radians(rhand_rot[1]),
                                     math.radians(rhand_rot[2]))
                rh_w = gun_to_world(rhand_off)
                parts_draw.append((bundle["rhand"], rh_w, _mul_cols(gun_world_cols, rh_loc), k))
            else:
                parts_draw.append((bundle["rhand"], origin, gun_world_cols, k))

        # Left support hand (tracks pump, reload mag/shell/bolt, or crate grab)
        lh_rest = spec["lhand"]
        lh_dx = rel["lhand_off"][0] + crate_l_off[0]
        lh_dy = rel["lhand_off"][1] + crate_l_off[1]
        lh_dz = rel["lhand_off"][2] + crate_l_off[2] - (0.075 * pump_k if rig == "shotgun" else 0.0)
        lh_pos = gun_to_world((lh_rest[0] + lh_dx, lh_rest[1] + lh_dy, lh_rest[2] + lh_dz))
        lh_rot = rel["lhand_rot"]
        lh_cols = (gun_world_cols if lh_rot == (0.0, 0.0, 0.0)
                   else _mul_cols(gun_world_cols, _euler_cols(math.radians(lh_rot[0]),
                                                              math.radians(lh_rot[1]),
                                                              math.radians(lh_rot[2]))))
        if df_dip < 0.92:
            parts_draw.append((bundle["lhand"], lh_pos, lh_cols, k))

        # Weapon-specific moving part (slide / K-9 mag / OS-12 mag / Fallow 12 pump)
        part_mesh = bundle["part"]
        pkind = bundle["part_kind"]
        if df_dip < 0.92 and part_mesh is not None and part_mesh.faces and rel["part_show"]:
            po = rel["part_off"]
            pr = rel["part_rot"]
            if pkind == "slide":
                slide_z = -0.036 * self.slide_k + po[2]
                p_org = gun_to_world((po[0], po[1], slide_z))
                parts_draw.append((part_mesh, p_org, gun_world_cols, k))
            elif pkind == "k9_mag":
                if pr != (0.0, 0.0, 0.0):
                    piv = bundle.get("mag_grip") or _k9r.DEFAULT_MAG_GRIP
                    sub_c = _euler_cols(math.radians(pr[0]), math.radians(pr[1]), math.radians(pr[2]))
                    rpiv = _apply_cols(sub_c, piv)
                    p_org = gun_to_world((piv[0] + po[0] - rpiv[0],
                                          piv[1] + po[1] - rpiv[1],
                                          piv[2] + po[2] - rpiv[2]))
                    parts_draw.append((part_mesh, p_org, _mul_cols(gun_world_cols, sub_c), k))
                else:
                    parts_draw.append((part_mesh, gun_to_world(po), gun_world_cols, k))
            elif pkind == "os12_mag":
                mr = spec["mag_rest"]
                p_org = gun_to_world((mr[0] + po[0], mr[1] + po[1], mr[2] + po[2]))
                p_cols = (gun_world_cols if pr == (0.0, 0.0, 0.0)
                          else _mul_cols(gun_world_cols, _euler_cols(math.radians(pr[0]),
                                                                     math.radians(pr[1]),
                                                                     math.radians(pr[2]))))
                parts_draw.append((part_mesh, p_org, p_cols, k))
            elif pkind == "pump":
                pz = spec["pump_rest_z"] - 0.075 * pump_k + po[2]
                p_org = gun_to_world((po[0], po[1], pz))
                parts_draw.append((part_mesh, p_org, gun_world_cols, k))

        # Reciprocating bolt / charging handle (K-9 SMG & OS-12)
        bolt_mesh = bundle.get("bolt")
        if df_dip < 0.92 and bolt_mesh is not None and bolt_mesh.faces:
            bo = rel["bolt_off"]
            max_pull = 0.072 if rig == "k9_smg" else 0.060
            dur_b = 0.076 if rig == "k9_smg" else 0.088
            fire_pull = max(_bolt_cycle(self.t - self.last_shot_t, dur_b), self.bolt_k) * max_pull
            bz = min(-fire_pull, bo[2])
            parts_draw.append((bolt_mesh, gun_to_world((bo[0], bo[1], bz)), gun_world_cols, k))

        # Secondary prop (pistol stick mag during reload, 12ga shell during shotgun reload)
        extra_mesh = bundle["extra"]
        if df_dip < 0.92 and extra_mesh is not None and extra_mesh.faces and rel["extra_show"]:
            eo = rel["extra_off"]
            er = rel["extra_rot"]
            if rig == "k9_smg":
                if er != (0.0, 0.0, 0.0):
                    piv = bundle.get("mag_grip") or _k9r.DEFAULT_MAG_GRIP
                    sub_c = _euler_cols(math.radians(er[0]), math.radians(er[1]), math.radians(er[2]))
                    rpiv = _apply_cols(sub_c, piv)
                    e_org = gun_to_world((piv[0] + eo[0] - rpiv[0],
                                          piv[1] + eo[1] - rpiv[1],
                                          piv[2] + eo[2] - rpiv[2]))
                    parts_draw.append((extra_mesh, e_org, _mul_cols(gun_world_cols, sub_c), k))
                else:
                    parts_draw.append((extra_mesh, gun_to_world(eo), gun_world_cols, k))
            else:
                if rig == "shotgun":
                    e_org = gun_to_world((lh_rest[0] + eo[0], lh_rest[1] + eo[1], lh_rest[2] + eo[2]))
                else:
                    e_org = gun_to_world(eo)
                e_cols = (gun_world_cols if er == (0.0, 0.0, 0.0)
                          else _mul_cols(gun_world_cols, _euler_cols(math.radians(er[0]),
                                                                     math.radians(er[1]),
                                                                     math.radians(er[2]))))
                parts_draw.append((extra_mesh, e_org, e_cols, k))
        if df_parts:
            parts_draw.extend(df_parts)

        # Spawn pending brass / 12ga shell from live ejection port in camera-local coords
        if self._pending_eject is not None:
            ekind = self._pending_eject
            self._pending_eject = None
            port_w = gun_to_world(spec["port"])
            rel_p = (port_w[0] - eye[0], port_w[1] - eye[1], port_w[2] - eye[2])
            cp = [rel_p[0] * rgt[0] + rel_p[1] * rgt[1] + rel_p[2] * rgt[2],
                  rel_p[0] * up[0] + rel_p[1] * up[1] + rel_p[2] * up[2],
                  rel_p[0] * fwd[0] + rel_p[1] * fwd[1] + rel_p[2] * fwd[2]]
            h = math.sin(self.flash_seed * 41.7) * 43758.5453
            u_j = h - math.floor(h)
            spd_r = (1.55 if ekind == "shell_12" else 1.85) + 0.45 * u_j
            spd_u = (1.30 if ekind == "shell_12" else 1.15) + 0.35 * (1.0 - u_j)
            self.casings.append([
                0.0, ekind, cp, [spd_r, spd_u, -0.25 - 0.25 * u_j],
                [0.0, 0.0, 0.0],
                [10.0 + 5.0 * u_j, 7.0, 12.0 - 4.0 * u_j],
            ])

        muzzle_world = gun_to_world(bundle["muzzle"])
        sight_world = gun_to_world(sight)
        gun_rgt = gun_world_cols[0]
        gun_up = gun_world_cols[1]
        gun_fwd = gun_world_cols[2]

        return dict(
            rig=rig,
            finish=finish,
            spec=spec,
            scale=k,
            ads=a,
            origin=origin,
            eye=eye,
            rgt=rgt,
            up=up,
            fwd=fwd,
            gun_rgt=gun_rgt,
            gun_up=gun_up,
            gun_fwd=gun_fwd,
            parts=parts_draw,
            casings=list(self.casings),
            muzzle_world=muzzle_world,
            sight_world=sight_world,
            flash_age=self.t - self.last_shot_t,
            flash_seed=self.flash_seed,
        )


def _submit_chunk(r, mesh, origin, world_cols, scale, tint=M.VM_TINT):
    if mesh is None or not mesh.faces:
        return
    c0, c1, c2 = world_cols
    if hasattr(r, "add_packed"):
        import numpy as np
        ent = M.gl_rows(r, mesh, tint=tint)
        if ent is None:
            return
        rows, pos, nrm = ent
        rot = np.array((
            (c0[0], c1[0], c2[0]),
            (c0[1], c1[1], c2[1]),
            (c0[2], c1[2], c2[2]),
        ), dtype=np.float32)
        out = rows.copy()
        out[:, 0:3] = (pos @ (rot * scale).T) + np.asarray(origin, dtype=np.float32)
        out[:, 6:9] = nrm @ rot.T
        r.add_packed(out)
        return
    ox, oy, oz = origin
    verts = []
    for vx, vy, vz in mesh.verts:
        sx, sy, sz = vx * scale, vy * scale, vz * scale
        verts.append((
            ox + c0[0] * sx + c1[0] * sy + c2[0] * sz,
            oy + c0[1] * sx + c1[1] * sy + c2[1] * sz,
            oz + c0[2] * sx + c1[2] * sy + c2[2] * sz,
        ))
    faces = [(f[0], f[1], f[2], f[3], None, f[4]) for f in mesh.faces]
    r.add_dynamic(verts, faces, bias=0.0, tint=tint)


def _setup_overlay_lights(r, frame, scene_lights, ambient_tint, flash_on):
    """Build scene-aware local lighting so the FP weapon belongs in the world."""
    eye, fwd, rgt, up = frame["eye"], frame["fwd"], frame["rgt"], frame["up"]
    tint = ambient_tint or (0.86, 0.90, 1.00)
    key_col = (
        int(_clamp(215 * tint[0], 110, 255)),
        int(_clamp(218 * tint[1], 110, 255)),
        int(_clamp(228 * tint[2], 120, 255)),
    )
    # Soft upper-left key over the receiver + subtle rim from ahead
    lights = [
        {"pos": (eye[0] + fwd[0] * 0.36 + up[0] * 0.50 - rgt[0] * 0.24,
                 eye[1] + fwd[1] * 0.36 + up[1] * 0.50 - rgt[1] * 0.24,
                 eye[2] + fwd[2] * 0.36 + up[2] * 0.50 - rgt[2] * 0.24),
         "color": key_col, "intensity": 0.62, "range": 2.6},
    ]
    # Pull up to 3 nearest scene practical/fire lights so sodium lamps & fires warm the metal
    if scene_lights:
        near = []
        for L in scene_lights:
            p = L.get("pos")
            if not p:
                continue
            d2 = (p[0] - eye[0]) ** 2 + (p[1] - eye[1]) ** 2 + (p[2] - eye[2]) ** 2
            rg = max(1.0, float(L.get("range", 8.0)))
            if d2 < (rg + 3.0) ** 2:
                near.append((d2 / (rg * rg), L))
        near.sort(key=lambda e: e[0])
        for _score, L in near[:4]:
            lights.append(L)
    if flash_on:
        sup = frame["rig"] in ("k9_smg", "os12")
        lights.append({
            "pos": frame["muzzle_world"],
            "color": (255, 204, 134),
            "intensity": 1.15 if sup else 2.25,
            "range": 2.4 if sup else 3.8,
        })
    r.set_lights(lights)


def draw_overlay(r, frame, tm, *, scene_lights=(), ambient_tint=None,
                 flash_reduction=None):
    """Submit viewmodel chunks, K-9 holo reticle, 3D muzzle flash, and brass."""
    from cutscenes import m6fx3d as _fx

    if flash_reduction is None:
        flash_reduction = bool(getattr(STATE, "flash_reduction", False))
    rig = frame["rig"]
    flash_dur = 0.032 if rig in ("k9_smg", "os12") else 0.052
    flash_age = float(frame.get("flash_age", 9.0))
    flash_on = (0.0 <= flash_age < flash_dur) and not flash_reduction

    saved_light = r.light
    saved_vm = getattr(r, "viewmodel_mode", False)
    r.viewmodel_mode = True
    tint = ambient_tint or getattr(saved_light, "tint", (0.88, 0.92, 1.0))
    r.light = Light(direction=(-0.38, 0.76, -0.42), ambient=0.40,
                    diffuse=0.66, sky=0.18, tint=tint)
    _setup_overlay_lights(r, frame, scene_lights, tint, flash_on)

    try:
        vm_tint = M.tint_for(frame.get("finish"))
        for mesh, origin, cols, sc in frame["parts"]:
            _submit_chunk(r, mesh, origin, cols, sc, tint=vm_tint)

        # Spinning ejected brass / 12ga hulls in camera space
        eye, rgt, up, fwd = frame["eye"], frame["rgt"], frame["up"], frame["fwd"]
        cam_cols = (rgt, up, fwd)
        for _age, ckind, cp, _vel, rot, _vrot in frame.get("casings", ()):
            c_org = (
                eye[0] + rgt[0] * cp[0] + up[0] * cp[1] + fwd[0] * cp[2],
                eye[1] + rgt[1] * cp[0] + up[1] * cp[1] + fwd[1] * cp[2],
                eye[2] + rgt[2] * cp[0] + up[2] * cp[1] + fwd[2] * cp[2],
            )
            c_cols = _mul_cols(cam_cols, _euler_cols(rot[1], rot[0], rot[2]))
            _submit_chunk(r, M.casing_mesh(ckind), c_org, c_cols, 1.0, tint=None)

        # K-9 projected holographic reticle (0 CPU items on GL)
        spec = frame["spec"]
        if spec.get("reticle"):
            alpha = int(255 * _clamp((frame["ads"] - 0.10) / 0.42, 0.0, 1.0))
            if alpha > 0:
                img = M.reticle_image()
                size_m = spec.get("glass_m", 0.052)

                def _draw_ret(surface, sx, sy, scale, z):
                    px = max(4, int(size_m * scale))
                    tile = pygame.transform.scale(img, (px, px))
                    tile.set_alpha(alpha)
                    surface.blit(tile, (int(sx - px * 0.5), int(sy - px * 0.5)))

                def _gl_ret(sx, sy, scale, z):
                    px = max(4, (int(size_m * scale) + 1) // 2 * 2)
                    aq = max(8, min(255, (alpha // 8) * 8))
                    tile = M.reticle_gl_surface(px, aq)
                    return (("fpv_k9_ret", px, aq), tile,
                            int(sx - px * 0.5), int(sy - px * 0.5), px, px, False),

                _draw_ret._gl_surf = _gl_ret
                r.add_sprite(frame["sight_world"], _draw_ret, layer=3)

        # Bore-aligned 3D muzzle flash + tight halo
        if flash_on:
            fk = (1.0 - flash_age / flash_dur) ** 1.65
            fk *= (1.0 - 0.35 * frame["ads"])
            fm = M.fp_flash_mesh(
                frame["muzzle_world"], frame["gun_fwd"],
                frame["gun_rgt"], frame["gun_up"],
                fk, frame.get("flash_seed", 0), rig=rig,
            )
            if fm.faces:
                faces = [(f[0], f[1], f[2], f[3], None, f[4]) for f in fm.faces]
                r.add_dynamic(fm.verts, faces)
            sup = rig in ("k9_smg", "os12")
            rad = (0.075 if sup else (0.18 if rig == "shotgun" else 0.12)) * (1.0 - 0.35 * frame["ads"])
            r.add_sprite(
                frame["muzzle_world"],
                _fx.glow(
                    (255, 192, 112) if sup else (255, 208, 134),
                    rad, tm,
                    core=(255, 240, 202) if sup else (255, 252, 232),
                    intensity=(0.38 if sup else 0.78) * fk,
                    max_px=16 if sup else 30,
                ),
                layer=_fx.FX_LAYER,
            )
        # Subtle GPU-native barrel smoke wisps after firing (zero CPU sprites)
        if (0.04 <= flash_age < 1.35 and getattr(r, "backend", "") == "gl"
                and not getattr(STATE, "reduced_motion", False)):
            try:
                import numpy as np
                from core.user_settings import SETTINGS
                pdens = float(getattr(SETTINGS, "particle_density", 1.0))
            except Exception:
                pdens = 1.0
                np = None
            if np is not None and pdens > 0.05:
                mx, my, mz = frame["muzzle_world"]
                u_s = (flash_age - 0.04) / 1.31
                rows = []
                for wi in range(3):
                    age_w = (flash_age - 0.04 - wi * 0.07)
                    if age_w <= 0.0 or age_w > 1.15:
                        continue
                    wu = age_w / 1.15
                    a = (1.0 - wu) * (1.0 - u_s * 0.55) * 0.22 * min(1.2, pdens)
                    if a <= 0.015:
                        continue
                    drift_x = math.sin(tm * 0.002 + wi * 2.1) * 0.025 * wu
                    drift_y = 0.045 * wu + 0.03 * wu * wu
                    rows.append((
                        mx + drift_x, my + drift_y, mz,
                        0.0, 0.05, 0.0,
                        0.72, 0.75, 0.80, a,
                        0.018 + 0.042 * wu, 0.0, wu, float(wi + 1),
                    ))
                if rows:
                    r.add_particles(np.asarray(rows, dtype=np.float32))
    finally:
        r.light = saved_light
        r.viewmodel_mode = saved_vm


def present_with_overlay(r, surface, buf, *, post, sw_grade, sw_present,
                         overlay_fn=None):
    """Flush world, optional depth-cleared FP viewmodel overlay, then grade/present."""
    use_gl = getattr(r, "backend", "") == "gl"
    if use_gl:
        if overlay_fn is not None and hasattr(r, "flush_overlay"):
            r.flush_to(r.surface, resolve=False)
            r.begin()
            overlay_fn(r)
            r.flush_overlay(r.surface, into_fbo=True)
            r.present_to(surface, post=post)
        else:
            r.flush_to(surface, post=post)
        return
    target = buf if buf is not None else r.surface
    r.flush(target)
    if overlay_fn is not None:
        r.begin()
        overlay_fn(r)
        r.flush(target)
    if sw_grade is not None:
        try:
            sw_grade(target)
        except Exception:
            pass
    sw_present(target, surface)


def draw_view_pill(surface, fp_mode, *, x_right=20, y_bottom=18):
    """Cached tactical ``[V] 1ST PERSON`` / ``[V] 3RD PERSON`` corner badge."""
    tag = "[V] 1ST PERSON" if fp_mode else "[V] 3RD PERSON"
    pill = _PILL_CACHE.get(tag)
    if pill is None:
        col = (224, 214, 178) if fp_mode else (172, 186, 186)
        txt = font_terminal_small.render(tag, True, col)
        pw, ph = txt.get_width() + 16, txt.get_height() + 8
        pill = pygame.Surface((pw, ph), pygame.SRCALPHA)
        pill.fill((10, 14, 18, 188))
        pygame.draw.rect(pill, (96, 112, 118) if fp_mode else (62, 78, 86),
                         (0, 0, pw, ph), 1)
        pill.blit(txt, (8, 4))
        _PILL_CACHE[tag] = pill
    sw, sh = surface.get_size()
    surface.blit(pill, (sw - pill.get_width() - x_right,
                        sh - pill.get_height() - y_bottom))
