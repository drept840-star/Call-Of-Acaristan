"""Direct 3D renderer for multiplayer arena matches (M6/M7 OTS + FP toggle).

Brings the multiplayer arena down to ground level with the exact feel of M6
Yard3D / M7 Raid3D plus a live First-Person (FP) toggle on ``V``:

  * Over-the-shoulder (OTS) 3D camera with wall-safe boom collision/recovery,
    RMB ADS zoom, mouse-look yaw/pitch, hip lag, wall-tuck, and crosshair
    parallax convergence onto the player's true 3D fire origin.
  * Live First-Person toggle (``V``) rendering ``ui.arena_fp3d`` viewmodels
    with the player's Outfitter weapon finish & uniform sleeves (plus the K-9
    projected holographic reticle in ADS).
  * Ground-level arena architecture: 3.2 m interior cover walls, 4.6 m outer
    perimeter walls with pilasters, floodlight masts, distant Eastern-bloc
    skyline, real night sky, GL HDR bloom + LUT grade, wetness, height fog,
    and sun shadows.
  * Preserves ``ArenaView`` HUD/scoreboard/killfeed/loadout/audio contracts
    and ``ACA_MP_2D=1`` / LOW-quality 2D fallback cleanly.
"""
import math

import pygame

from core.config import TILE_SIZE, WIDTH, HEIGHT, audio as _audio, font_terminal_small
from core.state import STATE
from engine.anim import gait_cycle_m, locomotion_pose, mask_pose
from engine.collision import BoxWorld
from game import k9_reload as _k9r
from game import fpv3d as _fpv
from game import melee3d as _melee3d
from game import topdown3d as td
from game.topdown3d import K, to3, yaw_of
from missions import arena as AR
from net import protocol as P
from ui import arena_fp3d as _fp3d
from ui import arena_set3d as _set3d
from ui import defusal_anim3d as _df3d
from ui import defusal_ui as _dfui
from ui import mp_util3d as _util3d
from ui.arena_gore3d import (
    MAX_BODY_WOUNDS,
    DeathBody3D,
    GoreSystem3D,
    submit_body_wounds,
    trace_body_wound,
)
from ui import mp3d
from ui.arena_view import ArenaView, MUZZLE_FRAMES, color_for

BASE_RES = (720, 504)
WALL_H = AR.WALL_H_3D
OUTER_WALL_H = AR.OUTER_WALL_H_3D
COVER_H = AR.COVER_H_3D
WINDOW_SILL_H = AR.WINDOW_SILL_H_3D
WINDOW_HEAD_H = AR.WINDOW_HEAD_H_3D
EYE_H = AR.EYE_H_3D             # matches arena.hitscan3d fire origin (1.48 m)
BOOM = (2.85, 0.84, 0.21)       # back, right, up (keeps 1.69 m OTS pivot)
BOOM_ADS = (1.95, 0.62, 0.19)
CAM_R = 0.24
FOV_OTS, FOV_OTS_ADS = 62.0, 46.0
FOV_FP, FOV_FP_ADS = 70.0, 50.0
SENS = 0.12
PITCH_LIM = (-45.0, 42.0)
CORPSE_FALL_FRAMES = 32
PICKUP_COL = _set3d.PICKUP_COL
WEAPON_PICKUP_COL = _set3d.WEAPON_PICKUP_COL
PICKUP_RIG = _set3d.PICKUP_RIG
THEMES = _set3d.THEMES
LAMP_GAP = 7
LAMP_REACH = 6.2
LAMP_Y = _set3d.LAMP_Y

# Multiplayer-only per-weapon recoil tuning:
# (pitch_climb_deg, yaw_kick_deg, cam_kick, shake, spray_ramp, max_spray)
_MP_RECOIL = {
    P.WPN_PISTOL:       (1.15, 0.28, 1.05, 0.24, 0.16, 1.0),
    P.WPN_SUPP_PISTOL:  (0.85, 0.20, 0.80, 0.18, 0.12, 0.8),
    P.WPN_K9:           (0.68, 0.36, 0.85, 0.20, 0.14, 1.1),
    P.WPN_KG74U:        (0.95, 0.42, 1.05, 0.26, 0.18, 1.3),
    P.WPN_OS12:         (1.05, 0.38, 1.15, 0.28, 0.18, 1.3),
    P.WPN_AKM:          (1.55, 0.62, 1.50, 0.38, 0.24, 1.6),
    P.WPN_SHOTGUN:      (3.40, 0.85, 2.35, 0.62, 0.15, 0.8),
    P.WPN_SNIPER:       (3.90, 0.65, 2.50, 0.58, 0.10, 0.5),
    P.WPN_LMG:          (1.35, 0.72, 1.45, 0.36, 0.22, 1.8),
    P.WPN_TACTICAL_LMG: (0.98, 0.44, 1.15, 0.28, 0.16, 1.3),
}

_PLAY_CURVE = None
_PLAY_LUT = None


def make_view(map_name="yard"):
    """The match's view: direct 3D when the stack is ready, else 2D."""
    if mp3d.enabled():
        try:
            return ArenaView3D(map_name)
        except Exception:
            import traceback
            traceback.print_exc()
            mp3d.disable()
    return ArenaView(map_name)


def _clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def _wrap(deg):
    return (deg + 180.0) % 360.0 - 180.0


def _ease(u):
    u = _clamp(u, 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


def _fwd(yaw_deg, pitch_deg):
    y, p = math.radians(yaw_deg), math.radians(pitch_deg)
    cp = math.cos(p)
    return (math.sin(y) * cp, math.sin(p), math.cos(y) * cp)


def _right(yaw_deg):
    y = math.radians(yaw_deg)
    return (math.cos(y), 0.0, -math.sin(y))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _add_floor_ring(r, cx, cz, r_in, r_out, col, n=16, frac=1.0,
                    dashed=False, y=0.025, emissive=False):
    """Depth-occluded 3D floor ring on layer 1 (above floor, occluded by walls)."""
    if frac <= 0.0:
        return
    steps = max(1, int(round(n * _clamp(frac, 0.0, 1.0))))
    verts, faces = [], []
    for i in range(steps):
        a0 = math.tau * i / float(n)
        a1 = math.tau * (i + (0.52 if dashed else 1.0)) / float(n)
        c0, s0, c1, s1 = math.cos(a0), math.sin(a0), math.cos(a1), math.sin(a1)
        b = len(verts)
        verts.extend((
            (cx + c0 * r_in, y, cz + s0 * r_in),
            (cx + c0 * r_out, y, cz + s0 * r_out),
            (cx + c1 * r_out, y, cz + s1 * r_out),
            (cx + c1 * r_in, y, cz + s1 * r_in),
        ))
        faces.append(((b, b + 1, b + 2, b + 3), col, 1, True, None, emissive))
    if faces:
        r.add_dynamic(verts, faces)


def _play_curve():
    """1D (3, 256) uint8 grading curve matching M6 Yard3D's crisp noir LUT."""
    global _PLAY_CURVE
    if _PLAY_CURVE is None:
        import numpy as np
        from cutscenes import m6fx3d as _fx
        x = np.arange(256, dtype=np.float32) / 255.0
        x = np.clip((x - 0.015) / 0.985, 0.0, 1.0)
        x = np.clip(0.46 + (x - 0.46) * 1.06, 0.0, 1.0)
        x = x ** 1.08
        sh, mid, hi = (1.0 - x) ** 2, 4.0 * x * (1.0 - x), x ** 2
        chan = [x - 0.004 * sh + 0.014 * mid + 0.012 * hi,
                x + 0.002 * sh + 0.002 * mid + 0.004 * hi,
                x + 0.012 * sh - 0.016 * mid - 0.020 * hi]
        rows = [np.clip(np.round(v * 255.0), 0, 255).astype(np.uint8)
                for v in _fx.ink(chan, np)]
        _PLAY_CURVE = np.stack(rows, axis=0)
    return _PLAY_CURVE


def _grade_software(surface):
    global _PLAY_LUT
    try:
        import numpy as np
        from cutscenes import m6fx3d as _fx
        if _PLAY_LUT is None:
            curve = _play_curve()
            chan = [curve[i].astype(np.float32) / 255.0 for i in range(3)]
            _PLAY_LUT = _fx.dither_lut(chan, np)
        _fx.apply_lut(surface, _PLAY_LUT, np)
    except Exception:
        pass


def _ray_aabb(o, d, box6):
    x0, y0, z0, x1, y1, z1 = box6
    tmin, tmax = 0.0, 1e9
    for i, (lo, hi) in enumerate(((x0, x1), (y0, y1), (z0, z1))):
        di = d[i]
        if abs(di) < 1e-9:
            if o[i] < lo or o[i] > hi:
                return None
        else:
            inv = 1.0 / di
            t1 = (lo - o[i]) * inv
            t2 = (hi - o[i]) * inv
            if t1 > t2:
                t1, t2 = t2, t1
            if t1 > tmin:
                tmin = t1
            if t2 < tmax:
                tmax = t2
            if tmin > tmax:
                return None
    return tmin if tmax >= 0.0 else None


def _box_gap(p, box6):
    x0, y0, z0, x1, y1, z1 = box6
    return max(0.0, x0 - p[0], p[0] - x1,
               y0 - p[1], p[1] - y1,
               z0 - p[2], p[2] - z1)


def _wall_los_2d(ax, ay, bx, by, walls):
    """True when no solid wall rect intersects the 2D segment a -> b."""
    dx, dy = bx - ax, by - ay
    dist = math.hypot(dx, dy)
    if dist < 1e-3:
        return True
    ux, uy = dx / dist, dy / dist
    for w in walls:
        t = AR._ray_rect(ax, ay, ux, uy, w)
        if t is not None and t < dist - 8.0:
            return False
    return True


def _buffer_size():
    from game.render3d_bridge import render_scale_3d
    s = render_scale_3d()
    w = max(320, int(BASE_RES[0] * s) // 2 * 2)
    h = max(224, int(BASE_RES[1] * s) // 2 * 2)
    return (w, h)


class _Meta3D(object):
    __slots__ = ("x", "y", "phase", "speed", "body_yaw", "rig", "from_rig",
                 "muzzle_pos", "recoil", "backpedal", "last_pose",
                 "last_places", "last_root")

    def __init__(self):
        self.x = self.y = None
        self.phase = 0.0
        self.speed = 0.0
        self.body_yaw = None
        self.rig = None
        self.from_rig = None
        self.muzzle_pos = None
        self.recoil = 0.0
        self.backpedal = False
        self.last_pose = None
        self.last_places = None
        self.last_root = (0.0, 0.0, 0.0)


class ArenaView3D(ArenaView):
    """Direct 3D M6/M7-style OTS + FP renderer over the multiplayer arena."""

    direct_3d = True

    def __init__(self, map_name="yard"):
        self._m3 = {}
        self._crates = {}
        self._packed = {}
        self._surf_size = (WIDTH, HEIGHT)
        # Direct 3D camera & look state
        self.fp_mode = False
        self.look_yaw = 90.0
        self.look_pitch = -2.0
        self._yaw_seeded = False
        self._was_dead = False
        self._aiming = False
        self.ads = 0.0
        self._boom_d = BOOM[0]
        self.wall_k = 0.0
        self._cam_kick = 0.0
        self._cam_yaw_kick = 0.0
        self._vm_kick = 0.0
        self._recoil_gap = 0.0
        self._shake = 0.0
        self._spray_heat = 0.0
        self._spray_shot_i = 0
        self._recoil_return_p = 0.0
        self._last_shot_time = -9.0
        self._last_flash_t = -9.0
        self._flash_seed = 0
        self._t_s = 0.0
        self._hint_t = 7.5
        self._local_pos = (0.0, 0.0)
        self._local_rig = "pistol"
        self._local_muzzle = None
        self._local_reloading = False
        self._local_reload_prog = 0.0
        self._local_swap_k = 0.0
        self._local_speed = 0.0
        self._local_phase = 0.0
        self._local_strafe = 0.0
        self._local_sprint = False
        self._local_swap_u = 1.0
        self._local_swapping = False
        self._fpv = _fpv.FPVController()
        self._scene_lights = ()
        self._last_world = {}
        self._last_eye = (0.0, EYE_H, 0.0)
        self._last_fwd = (0.0, 0.0, 1.0)
        self._last_rgt = (1.0, 0.0, 0.0)
        self._last_up = (0.0, 1.0, 0.0)
        self._last_fov = FOV_OTS
        self._ots_close_hide = False
        self._obstructed_screen = None
        self._hit_age = 9.0
        self._hit_kind = "hit"
        self._dmg_marks = []
        self._tracers3d = []
        self._sparks3d = []
        self._impacts3d = []
        self._wall_boxes = ()
        self._cover_boxes = ()
        self._blockers = ()
        self._outer_walls = ()
        self._tall_los_walls = ()
        self._box_world = None
        self._gore = GoreSystem3D()
        from engine3d.particles import DecalPool as _DecalPool
        self._combat_decals = _DecalPool(capacity=384)
        self._track_pos = None
        self._track_dist = 0.0
        self._track_side = 1
        self._remote_pitch = {}
        self._kill_ctx = {}
        self._wounds = {}       # pid -> [BodyWound, ...] on live body until respawn
        self._fire_barrels = ()
        self._death_vig = None
        self._defusal = None
        self._explode_t = -9.0
        self._explode_pos = None
        self._blast_shake = 0.0
        self._blast_dist_k = 1.0
        self._blast_flash_surf = None
        self._spectate_id = None
        self._sniper_scoped = False
        self._near_drop_name = None
        super().__init__(map_name)
        mp3d.warm()

    def set_map(self, map_name):
        super().set_map(map_name)
        self._m3 = {}
        self._yaw_seeded = False
        self._was_dead = False
        self._obstructed_screen = None
        self._tracers3d = []
        self._sparks3d = []
        self._impacts3d = []
        self._dmg_marks = []
        self._combat_decals.clear()
        self._track_pos = None
        self._track_dist = 0.0
        self._packed = {}
        self._kill_ctx = {}
        self._remote_pitch = {}
        self._wounds = {}
        self._fpv.reset()
        self._defusal = None
        self._explode_t = -9.0
        self._explode_pos = None
        self._blast_shake = 0.0
        self._blast_dist_k = 1.0
        self._spectate_id = None
        self._spray_heat = 0.0
        self._spray_shot_i = 0
        self._recoil_return_p = 0.0
        self._cam_yaw_kick = 0.0
        self._near_drop_name = None
        self.theme = THEMES.get(self.map_name, THEMES["yard"])
        self._build_blockers()
        self._gore.clear()
        self._lamps = self._lamp_spots()
        self._masts = self._mast_spots()
        s = TILE_SIZE * K
        self._fire_barrels = tuple(
            (pr["tx"] * s, -pr["ty"] * s)
            for pr in AR.props_for(self.map_name, self.map_rows)
            if pr.get("kind") == "fire_barrel"
        )

    def _build_blockers(self):
        wboxes = []
        outer = []
        for wr in self.walls:
            is_outer = (wr.left <= 0 or wr.top <= 0
                        or wr.right >= self.map_w or wr.bottom >= self.map_h)
            h = OUTER_WALL_H if is_outer else WALL_H
            box6 = (wr.left * K, 0.0, -wr.bottom * K,
                    wr.right * K, h, -wr.top * K)
            wboxes.append(box6)
            if is_outer:
                outer.append(wr)
        # Windowed embrasures ('='): full height for camera boom clearance,
        # split sill+lintel for bullet/crosshair blockers so shots pass through.
        win_cam = []
        win_shot = []
        for w in AR.build_windows(self.map_rows):
            win_cam.append((w.left * K, 0.0, -w.bottom * K,
                            w.right * K, WALL_H, -w.top * K))
            win_shot.append((w.left * K, 0.0, -w.bottom * K,
                             w.right * K, WINDOW_SILL_H, -w.top * K))
            win_shot.append((w.left * K, WINDOW_HEAD_H, -w.bottom * K,
                             w.right * K, WALL_H, -w.top * K))
        cboxes = []
        for c in AR.build_cover(self.map_rows):
            cboxes.append((c.left * K, 0.0, -c.bottom * K,
                           c.right * K, COVER_H, -c.top * K))
        pboxes = list(AR.prop_boxes_3d(self.map_name, self.map_rows))
        self._wall_boxes = tuple(wboxes + win_cam + pboxes)
        self._cover_boxes = tuple(cboxes)
        self._blockers = tuple(wboxes + win_shot + cboxes + pboxes)
        self._outer_walls = tuple(outer)
        tall_props = [
            pygame.Rect(
                int(round((pr["tx"] - pr["tw"] * 0.5) * TILE_SIZE)),
                int(round((pr["ty"] - pr["th"] * 0.5) * TILE_SIZE)),
                int(round(pr["tw"] * TILE_SIZE)),
                int(round(pr["th"] * TILE_SIZE)),
            )
            for pr in AR.props_for(self.map_name, self.map_rows)
            if pr.get("solid") and float(pr.get("h", 0.0)) >= 2.0
        ]
        self._tall_los_walls = tuple(list(self.walls) + tall_props)
        self._box_world = BoxWorld(self._blockers)
        self._gore.set_world(self._box_world)

    def set_remote_pitch(self, pid, pitch_deg):
        self._remote_pitch[int(pid)] = [float(pitch_deg), self._t_s]

    # ── direct 3D controls & look API (called by MatchScreen) ──────────

    def toggle_fp(self):
        self.fp_mode = not self.fp_mode
        return self.fp_mode

    def set_aiming(self, on):
        self._aiming = bool(on)

    def is_ads(self):
        return bool(self._aiming) and not self._local_reloading

    def on_bomb_exploded(self, pos_px=None):
        self._explode_t = self._t_s
        if pos_px is not None:
            bx, _, bz = to3(float(pos_px[0]), float(pos_px[1]))
            self._explode_pos = (bx, bz)
        elif self._defusal:
            bx, _, bz = to3(float(self._defusal.get("bx", 0.0)),
                            float(self._defusal.get("by", 0.0)))
            self._explode_pos = (bx, bz)
        dist_m = 8.0
        if self._explode_pos is not None:
            px3, _, pz3 = to3(self._local_pos[0], self._local_pos[1])
            dist_m = math.hypot(self._explode_pos[0] - px3, self._explode_pos[1] - pz3)
        dist_k = _clamp(1.25 - dist_m / 36.0, 0.38, 1.0)
        self._blast_dist_k = dist_k
        self._blast_shake = 1.0
        self._shake = max(self._shake, 1.0)
        if not bool(getattr(STATE, "reduced_motion", False)):
            self._cam_kick = min(4.2, self._cam_kick + 2.4 * dist_k)
        if self._explode_pos is not None:
            bx, bz = self._explode_pos
            self._combat_decals.add_scorch((bx, 0.0, bz), radius=2.6, crater=True, life=90.0)
            for i in range(4):
                self._sparks3d.append((self._t_s, (bx, 0.45 + 0.25 * i, bz)))

    def handle_mouse_rel(self, dx, dy):
        sniper_mul = 0.50 if (self._local_rig == "sniper" and self.ads > 0.65) else 1.0
        sens = SENS * (1.0 - 0.40 * self.ads) * sniper_mul
        self.look_yaw = (self.look_yaw + dx * sens) % 360.0
        dp = -dy * sens
        # Pulling down manually absorbs pending auto-recovery so it never fights you.
        if dp < 0.0 and self._recoil_return_p > 0.0:
            self._recoil_return_p = max(0.0, self._recoil_return_p + dp)
        self.look_pitch = _clamp(self.look_pitch + dp, *PITCH_LIM)
        if self.fp_mode:
            self._fpv.on_mouse_rel(dx, dy)

    def look_sim_angle(self):
        """Current camera yaw converted to 2D sim angle (degrees, y-down)."""
        return (self.look_yaw + self._cam_yaw_kick - 90.0) % 360.0

    def _effective_yaw(self):
        return (self.look_yaw + self._cam_yaw_kick) % 360.0

    def effective_pitch(self):
        """Rendered camera pitch in degrees, including visual recoil kick."""
        kick_mul = 1.35 if self.fp_mode else 1.20
        return _clamp(self.look_pitch + kick_mul * self._cam_kick, *PITCH_LIM)

    def look_pitch_deg(self):
        return float(self.effective_pitch())

    def _converged_aim_with_point(self, origin_sim=None, world=None, local_id=None):
        """Return ``(sim_angle_deg, pitch_deg, target_pt_or_None)`` for the crosshair.

        In FP mode the eye IS the fire origin, so raw look angles are exact.
        In OTS mode the camera sits over the right shoulder, so we trace the
        crosshair ray into the world and steer the player's centre fire ray
        onto that exact impact point.
        """
        raw_a = self.look_sim_angle()
        raw_p = self.effective_pitch()
        if self.fp_mode or origin_sim is None:
            return raw_a, raw_p, None
        eyaw = self._effective_yaw()
        px3, _, pz3 = to3(origin_sim[0], origin_sim[1])
        eye, _tgt, _fov, _dist = self._compute_ots_camera(px3, pz3, dead=False)
        f = _fwd(eyaw, raw_p)
        # Start strictly on the rendered camera ray at the player's forward
        # depth plane so we never converge onto geometry behind the player.
        t0 = max(0.05,
                 (px3 - eye[0]) * f[0]
                 + (AR.EYE_H_3D - eye[1]) * f[1]
                 + (pz3 - eye[2]) * f[2])
        o = (eye[0] + f[0] * t0, eye[1] + f[1] * t0, eye[2] + f[2] * t0)
        best = 110.0
        if f[1] < -1e-5:
            tf = -o[1] / f[1]
            if 0.0 < tf < best:
                best = tf
        for b6 in self._blockers:
            h = _ray_aabb(o, f, b6)
            if h is not None and h < best:
                best = h
        lid = self._local_id if local_id is None else local_id
        for pid, ent in (world or self._last_world or {}).items():
            if pid == lid or ent[6] == P.PS_DEAD:
                continue
            ex, _, ez = to3(ent[2], ent[3])
            for cy, rad, _zone in AR._SPHERES_3D:
                h = AR._ray_sphere3(o[0], o[1], o[2], f[0], f[1], f[2],
                                    ex, cy, ez, rad)
                if h is not None and h < best:
                    best = h
        pt = (o[0] + f[0] * best, o[1] + f[1] * best, o[2] + f[2] * best)
        if best < 0.12:
            return raw_a, raw_p, pt
        dv = (pt[0] - px3, pt[1] - AR.EYE_H_3D, pt[2] - pz3)
        ln = math.sqrt(dv[0] * dv[0] + dv[1] * dv[1] + dv[2] * dv[2]) or 1.0
        if (dv[0] * f[0] + dv[1] * f[1] + dv[2] * f[2]) / ln < 0.15:
            return raw_a, raw_p, pt
        cyaw = math.degrees(math.atan2(dv[0], dv[2])) % 360.0
        cpitch = _clamp(math.degrees(math.asin(_clamp(dv[1] / ln, -1.0, 1.0))),
                        -65.0, 65.0)
        k = _ease((best - 0.12) / 0.23)
        dyaw = _wrap(cyaw - eyaw) * k
        dpitch = (cpitch - raw_p) * k
        return ((eyaw + dyaw - 90.0) % 360.0,
                _clamp(raw_p + dpitch, -65.0, 65.0), pt)

    def converged_aim(self, origin_sim=None, world=None, local_id=None):
        """Return ``(sim_angle_deg, pitch_deg)`` aimed dead-on the crosshair."""
        aim_a, aim_p, _pt = self._converged_aim_with_point(
            origin_sim, world=world, local_id=local_id)
        return aim_a, aim_p

    def aim_point(self, mouse):
        """Compatibility helper for legacy/test callers."""
        return None

    def aim_angle(self, mouse, origin):
        if self.direct_3d and mp3d.enabled():
            return self.look_sim_angle()
        return super().aim_angle(mouse, origin)

    def on_melee_swing(self, pid, ent, world):
        super().on_melee_swing(pid, ent, world)
        if pid == self._local_id and self.fp_mode:
            self._fpv.on_melee(_melee3d.SWING_S, style="butt")

    def tick_3d(self, dt, still=False):
        """Advance smooth 3D camera, ADS, wall-tuck, and recoil springs."""
        dt = _clamp(float(dt), 0.0, 0.05)
        self._t_s += dt
        if not still and self._hint_t > 0.0:
            self._hint_t = max(0.0, self._hint_t - dt)
        want_ads = 1.0 if (self._aiming and not still and not self._local_reloading
                            and self.melee_u(self._local_id) is None) else 0.0
        rate = 12.0 if want_ads > self.ads else 8.0
        self.ads = _clamp(self.ads + (want_ads - self.ads) * min(1.0, dt * rate),
                          0.0, 1.0)
        self._cam_kick *= math.exp(-dt * 10.5)
        self._cam_yaw_kick *= math.exp(-dt * 12.0)
        self._vm_kick = max(0.0, self._vm_kick - dt * 8.5)
        self._recoil_gap = max(0.0, self._recoil_gap - dt * 6.5)
        self._shake = max(0.0, self._shake - dt * 4.5)
        self._blast_shake = max(0.0, self._blast_shake - dt * 0.58)
        # Spray heat cools cleanly after a short burst pause; partial tap recovery
        # eases 35% of muzzle rise back down while keeping 65% as true aim climb.
        since_shot = self._t_s - self._last_shot_time
        if since_shot > 0.14:
            self._spray_heat = max(0.0, self._spray_heat - dt * 2.4)
            if self._spray_heat <= 0.01:
                self._spray_shot_i = 0
        if since_shot > 0.07 and self._recoil_return_p > 0.0:
            step_p = min(self._recoil_return_p, self._recoil_return_p * min(1.0, dt * 8.5) + dt * 0.6)
            self.look_pitch = _clamp(self.look_pitch - step_p, *PITCH_LIM)
            self._recoil_return_p -= step_p
        self._hit_age += dt

        px3, _, pz3 = to3(self._local_pos[0], self._local_pos[1])
        # Smooth OTS camera boom recovery (snaps in immediately on wall hit)
        _sh, _d, raw_d = self._boom_raw(px3, pz3)
        if raw_d <= self._boom_d:
            self._boom_d = raw_d
        else:
            self._boom_d += (raw_d - self._boom_d) * min(1.0, dt * 12.0)

        # Wall-tuck probe (two shoulder-height rays, matches M6/M7)
        dist = self._wall_probe(px3, pz3)
        clear_d = 1.18 if self._local_rig == "shotgun" else 1.04
        want_wk = _ease(_clamp((clear_d - dist) / (clear_d - 0.56), 0.0, 1.0))
        wk_rate = 18.0 if want_wk > self.wall_k else 12.0
        self.wall_k = _clamp(self.wall_k + (want_wk - self.wall_k) * min(1.0, dt * wk_rate),
                             0.0, 1.0)

        self._fpv.update(
            dt,
            weapon=self._local_rig,
            walk_speed=0.0 if still else self._local_speed,
            strafe_speed=0.0 if still else self._local_strafe,
            walk_phase=self._local_phase,
            sprint=False if still else self._local_sprint,
            ads=self.ads,
            reloading=self._local_reloading,
            reload_prog=self._local_reload_prog,
            swapping=self._local_swapping,
            swap_u=self._local_swap_u,
            wall_k=self.wall_k,
        )

        now = self._t_s
        self._tracers3d = [tr for tr in self._tracers3d if now - tr[0] < 0.09]
        self._sparks3d = [sp for sp in self._sparks3d if now - sp[0] < 0.42]
        self._impacts3d = [im for im in self._impacts3d if now - im[0] < 0.48]
        self._dmg_marks = [dm for dm in self._dmg_marks if now - dm[0] < 0.90]
        # Advance 3D ragdoll blood pools, arterial spurts, particles & wall drips
        for body in list(self._corpses.values()):
            if isinstance(body, DeathBody3D):
                self._gore.step_body(body, dt)
        self._gore.update(dt, floor_y=0.0)
        self._combat_decals.update(dt)
        if not still and self._local_speed > 0.45:
            if self._track_pos is not None:
                step = math.hypot(px3 - self._track_pos[0], pz3 - self._track_pos[1])
                self._track_dist += step
                if self._track_dist >= 0.82:
                    self._track_dist = 0.0
                    self._track_side = -self._track_side
                    th = _set3d.THEMES.get(self.map_name, {})
                    snowy = self.map_name in ("yard", "north_customs")
                    if snowy or th.get("wetness", 0.0) > 0.25:
                        self._combat_decals.add_bootprint(
                            (px3, 0.0, pz3), math.radians(self.look_yaw),
                            side=self._track_side, surface="snow" if snowy else "mud", life=22.0,
                        )
            self._track_pos = (px3, pz3)

    # ── feedback hooks (3D tracers, headshots, damage arcs) ────────────

    def confirm_hit(self, wx, wy):
        super().confirm_hit(wx, wy)
        self._hit_age = 0.0
        if self._hit_kind != "head":
            self._hit_kind = "hit"

    def confirm_headshot(self, wx, wy):
        self._hit_age = 0.0
        self._hit_kind = "head"
        self._hit_confirm = max(self._hit_confirm, 12)
        from ui import mp_hud as _mphud
        _mphud.play_combat_audio("headshot")

    def _pose_places_for(self, pid, fallback_pos=None):
        """Current (hum, places, root) for ``pid`` so hits map to exact bones."""
        body = self._corpses.get(pid)
        if isinstance(body, DeathBody3D) and body.last_places is not None:
            return body.fall.hum, body.last_places, (0.0, 0.0, 0.0)
        v = self._views.get(pid)
        rig = getattr(v, "rig_weapon", None) or "pistol"
        h = mp3d.hum(self.look_for(pid), rig)
        m3 = self._m3.get(pid)
        if m3 is not None and m3.last_places is not None:
            return h, m3.last_places, m3.last_root
        ent = (self._last_world or {}).get(pid)
        if ent is not None:
            px, py = ent[2], ent[3]
            yaw = (self.look_yaw if (pid == self._local_id
                                     and not getattr(self, "aim_frozen", False))
                   else yaw_of(ent[4]))
        elif fallback_pos is not None:
            px, py = fallback_pos[0], fallback_pos[1]
            yaw = 0.0
        else:
            return None, None, None
        from engine3d import POSES
        pose = (m3.last_pose if (m3 is not None and m3.last_pose is not None)
                else dict(POSES["stand"]))
        places, _j, root = h.pose_world(pose, to3(px, py), yaw, rifle_on=False)
        return h, places, root

    def on_player_wound_3d(self, victim_id, hit_pos_px, hit_y_m, zone="chest",
                           weapon=None, shooter_pos=None):
        """Pin an entry/exit bullet hole onto the exact struck bone polygon."""
        pid = int(victim_id)
        hx3, _, hz3 = to3(hit_pos_px[0], hit_pos_px[1])
        hit3 = (hx3, float(hit_y_m), hz3)
        if shooter_pos is not None:
            sx3, _, sz3 = to3(shooter_pos[0], shooter_pos[1])
            ray = (hx3 - sx3, float(hit_y_m) - AR.EYE_H_3D, hz3 - sz3)
        else:
            ray = (0.0, 0.0, 1.0)
        h, places, root = self._pose_places_for(pid, fallback_pos=hit_pos_px)
        seed = (pid * 2654435761 + int(self._t_s * 1000.0) + len(self._wounds.get(pid, ()))) & 0x7FFFFFFF
        w_in = w_out = None
        world_in, world_out, slot = hit3, hit3, (2 if zone == "head" else 1)
        melee = weapon == P.WPN_MELEE       # a stock bruises: no bullet holes
        if melee:
            _audio.play_3d("melee_hit", hit_pos_px, self._local_pos,
                           max_dist=700, base_volume=0.68)
        if not melee and h is not None and places is not None:
            w_in, w_out, world_in, world_out, slot = trace_body_wound(
                h, places, root, (hx3, float(hit_y_m), hz3), ray, hit3,
                zone=zone, weapon=weapon, seed=seed,
            )
            wlist = self._wounds.setdefault(pid, [])
            def _near_same(cand):
                for ex in wlist:
                    if ex.slot == cand.slot and ex.is_exit == cand.is_exit:
                        dx = ex.pos[0] - cand.pos[0]
                        dy = ex.pos[1] - cand.pos[1]
                        dz = ex.pos[2] - cand.pos[2]
                        if dx * dx + dy * dy + dz * dz < 0.022 * 0.022:
                            return True
                return False
            for cw in (w_in, w_out):
                if cw is not None and not _near_same(cw):
                    wlist.append(cw)
            if len(wlist) > MAX_BODY_WOUNDS:
                del wlist[:-MAX_BODY_WOUNDS]
            # If already ragdolling, mirror immediately onto the corpse too
            body = self._corpses.get(pid)
            if isinstance(body, DeathBody3D):
                if w_in is not None:
                    body.wounds.append(w_in)
                if w_out is not None:
                    body.wounds.append(w_out)
                if len(body.wounds) > MAX_BODY_WOUNDS:
                    del body.wounds[:-MAX_BODY_WOUNDS]
        # Remember exact hit data for the ragdoll if this tick kills pid
        ctx = self._kill_ctx.get(pid)
        if ctx is None:
            ctx = self._kill_ctx[pid] = {"pellet_count": 0}
        ctx["pellet_count"] = ctx.get("pellet_count", 0) + 1
        # Keep the highest-priority hit (head > chest/gut > leg) as primary
        prio = {"head": 3, "chest": 2, "pelvis": 2, "legs": 1}
        cur_p = prio.get(ctx.get("hit_zone"), 0)
        new_p = prio.get("head" if slot == 2 else zone, 1)
        if new_p >= cur_p or "hit_pos3" not in ctx:
            ctx["hit_pos3"] = world_in
            ctx["exit_pos3"] = world_out
            ctx["hit_ray"] = ray
            # The authoritative 3D hit zone is head even when the ray enters
            # through the upper torso mesh at that height: snap the ragdoll's
            # reaction (skull impulse) to the head bone, not the struck polygon.
            ctx["hit_zone"] = "head" if (slot == 2 or zone == "head") else zone
            ctx["hit_slot"] = 2 if zone == "head" else slot
            ctx["lethal_wound"] = w_out or w_in
        if weapon is not None:
            ctx["killer_weapon"] = weapon
        if shooter_pos is not None:
            ctx["killer_pos"] = shooter_pos
        self._gore.spawn_hit_gore(world_in, ray_dir=ray,
                                  is_head=(zone == "head" or slot == 2),
                                  exit_pos3=world_out)

    def on_player_hit_3d(self, victim_id, victim_pos, shooter_pos=None,
                         is_headshot=False):
        """Fallback 3D blood spray when an older host sends EV_HIT without EV_WOUND."""
        if int(victim_id) in self._kill_ctx and "hit_pos3" in self._kill_ctx[int(victim_id)]:
            return
        self.on_player_wound_3d(
            victim_id, victim_pos, 1.60 if is_headshot else 1.18,
            zone="head" if is_headshot else "chest", shooter_pos=shooter_pos,
        )

    def on_player_kill_3d(self, victim_id, killer_id=None, killer_pos=None,
                          killer_weapon=None, is_headshot=False, victim_pos=None):
        """Store authoritative kill context so the victim's ragdoll & gore react."""
        pid = int(victim_id)
        ctx = self._kill_ctx.setdefault(pid, {})
        ctx["killer_id"] = killer_id
        if killer_pos is not None:
            ctx["killer_pos"] = killer_pos
        if killer_weapon is not None:
            ctx["killer_weapon"] = killer_weapon
        ctx["is_headshot"] = bool(is_headshot or ctx.get("is_headshot"))
        if is_headshot:
            ctx["hit_zone"] = "head"
            ctx["hit_slot"] = 2
        ctx["victim_pos"] = victim_pos
        ctx.setdefault("seed", (pid * 2654435761 + int(self._t_s * 1000.0)) & 0x7FFFFFFF)
        if is_headshot or killer_weapon == P.WPN_SHOTGUN:
            try:
                _audio.play("bullet_impact_enemy", volume=0.52)
            except Exception:
                pass

    def on_util_burst(self, kind, x_px, y_px):
        """Record a utility detonation (3D coords) for the burst glow FX."""
        bx3, _, bz3 = to3(float(x_px), float(y_px))
        if not hasattr(self, "_util_bursts3d"):
            self._util_bursts3d = []
        self._util_bursts3d.append((self._t_s, bx3, bz3, int(kind)))
        if len(self._util_bursts3d) > 16:
            del self._util_bursts3d[:-16]

    def on_local_kill(self):
        super().on_local_kill()
        # EV_HEADSHOT lands before EV_KILL; a fresh headshot confirm within
        # the last 60ms keeps its stronger reticle instead of downgrading.
        if self._hit_kind != "head" or self._hit_age > 0.06:
            self._hit_kind = "kill"
        self._hit_age = 0.0

    def on_damage_from(self, shooter_pos):
        """Record directional damage arc toward ``shooter_pos`` (sim px)."""
        if shooter_pos is None:
            return
        dx = shooter_pos[0] - self._local_pos[0]
        dy = shooter_pos[1] - self._local_pos[1]
        if dx * dx + dy * dy < 1e-4:
            return
        world_yaw = yaw_of(math.degrees(math.atan2(dy, dx)))
        bearing = _wrap(world_yaw - self.look_yaw)
        self._dmg_marks.append((self._t_s, -bearing))
        del self._dmg_marks[:-8]

    def on_local_shot(self, x, y, angle_deg, dist, hit_player, weapon=None,
                      end3=None, pellet_ends3=()):
        super().on_local_shot(x, y, angle_deg, dist, hit_player, weapon)
        wpn_id = P.WPN_PISTOL if weapon is None else int(weapon)
        climb_b, yaw_b, ck_b, shk_b, ramp, max_sp = _MP_RECOIL.get(
            wpn_id, _MP_RECOIL[P.WPN_PISTOL])
        reduced = bool(getattr(STATE, "reduced_motion", False))
        ads_m = 1.0 - 0.34 * self.ads
        # Reset spray counter on pauses > 0.32 s so tapping stays crisp
        if self._t_s - self._last_shot_time > 0.32:
            self._spray_shot_i = 0
        self._spray_shot_i += 1
        self._last_shot_time = self._t_s
        spray_mul = 1.0 + 0.55 * self._spray_heat

        # Deterministic alternating horizontal pull with subtle hash jitter
        h = math.sin((self._flash_seed + 1) * 19.37 + self._spray_shot_i * 3.1) * 43758.5453
        frac = (h - math.floor(h)) * 2.0 - 1.0
        side = (1.0 if (self._spray_shot_i % 2 == 0) else -1.0) * (0.45 + 0.55 * abs(frac))
        yaw_step = yaw_b * side * (0.45 + 0.70 * self._spray_heat) * ads_m
        pitch_step = climb_b * spray_mul * ads_m

        self.look_pitch = _clamp(self.look_pitch + pitch_step, *PITCH_LIM)
        self.look_yaw = (self.look_yaw + yaw_step) % 360.0
        self._recoil_return_p = min(4.5, self._recoil_return_p + pitch_step * 0.35)

        vis_m = 0.55 if reduced else 1.0
        self._cam_kick = min(4.2, self._cam_kick + ck_b * (0.72 if self.ads > 0.5 else 1.0) * vis_m)
        self._cam_yaw_kick = _clamp(self._cam_yaw_kick + yaw_step * 0.65 * vis_m, -3.5, 3.5)
        self._vm_kick = min(1.3, self._vm_kick + 0.92)
        self._recoil_gap = min(5.5, self._recoil_gap + 0.95 * ck_b * ads_m)
        self._shake = min(1.0, self._shake + shk_b * (0.55 if self.ads > 0.5 else 1.0) * vis_m)
        self._last_flash_t = self._t_s
        self._flash_seed += 1
        self._fpv.on_shot(self._local_rig, pump_delay=0.11,
                          recoil_scale=1.42, burst_k=self._spray_heat)
        self._spray_heat = min(max_sp, self._spray_heat + ramp)
        self._spawn_3d_tracer(self._local_id, x, y, angle_deg, dist,
                              hit_player, end3, pellet_ends3)

    def on_remote_shot(self, pid, x, y, angle_deg, dist, hit_player,
                       end3=None, pellet_ends3=(), weapon=None):
        # Do NOT append 2D bolts/casings here: ArenaView._advance_bolts() plays
        # unpanned, full-volume concrete/flesh impacts for every remote shot.
        from core.config import audio as _aud
        from ui.arena_view import (
            GUNSHOT_AUDIBLE_PX,
            GUNSHOT_FAR_PX,
            REMOTE_GUNSHOT_VOLUME,
        )
        span = math.hypot(x - self._listener[0], y - self._listener[1])
        if span <= GUNSHOT_AUDIBLE_PX:
            occluded = not _wall_los_2d(
                x, y, self._listener[0], self._listener[1],
                self._tall_los_walls or self.walls,
            )
            stats = AR.weapon_stats(weapon) if weapon is not None else None
            snd = (stats or {}).get("sound", "gunshot")
            if weapon != P.WPN_K9 and (span > GUNSHOT_FAR_PX or (occluded and span > 360.0)):
                snd = "gunshot_distant"
            vol = REMOTE_GUNSHOT_VOLUME * (0.40 if occluded else 1.0)
            _aud.play_3d(snd, (x, y), self._listener,
                         max_dist=GUNSHOT_AUDIBLE_PX, base_volume=vol)
        m3 = self._m3.get(pid)
        if m3 is not None:
            m3.recoil = 1.0
        self._spawn_3d_tracer(pid, x, y, angle_deg, dist, hit_player,
                              end3, pellet_ends3)

    def _spawn_3d_tracer(self, pid, x, y, angle_deg, dist, hit_player,
                         end3=None, pellet_ends3=()):
        m3 = self._m3.get(pid)
        if pid == self._local_id and self._local_muzzle is not None:
            src = self._local_muzzle
        elif m3 is not None and m3.muzzle_pos is not None:
            src = m3.muzzle_pos
        else:
            rad = math.radians(angle_deg)
            src = to3(x + math.cos(rad) * 28.0, y + math.sin(rad) * 28.0, 1.38)
        ends = list(pellet_ends3) if pellet_ends3 else []
        if not ends:
            if end3 is not None:
                ends = [end3]
            else:
                rad = math.radians(angle_deg)
                ends = [to3(x + math.cos(rad) * dist, y + math.sin(rad) * dist, 1.32)]
        col = (255, 224, 158)
        for pt in ends:
            self._tracers3d.append([self._t_s, src, pt, col, pid, False])
            if hit_player:
                self._impacts3d.append((self._t_s, pt, "blood"))
            else:
                self._sparks3d.append((self._t_s, pt))
                self._impacts3d.append((self._t_s, pt, "dust"))
                n_xz = (src[0] - pt[0], src[2] - pt[2]) if pt[1] > 0.22 else None
                self._combat_decals.add_pock(
                    pt, normal_xz=n_xz, material="concrete", radius=0.095, life=60.0,
                )
        del self._tracers3d[:-48]
        del self._sparks3d[:-32]
        del self._impacts3d[:-32]

    # ── camera math ────────────────────────────────────────────────────

    def _wall_probe(self, px3, pz3):
        f = _fwd(self.look_yaw, self.look_pitch)
        rg = _right(self.look_yaw)
        o1 = (px3, 1.34, pz3)
        o2 = (px3 + rg[0] * 0.14, 1.34, pz3 + rg[2] * 0.14)
        best = 1.6
        for o in (o1, o2):
            for b6 in self._wall_boxes:
                h = _ray_aabb(o, f, b6)
                if h is not None and 1e-4 < h < best:
                    best = h
        return best

    def _boom_clear(self, o, d, want, floor_d):
        dist = want
        for b6 in self._wall_boxes:
            gap = _box_gap(o, b6)
            if gap <= 0.0:
                continue
            m = min(CAM_R, gap * 0.5)
            pad = (b6[0] - m, b6[1] - m, b6[2] - m,
                   b6[3] + m, b6[4] + m, b6[5] + m)
            h = _ray_aabb(o, d, pad)
            if h is not None and h < dist:
                dist = max(floor_d, h)
        return dist

    def _push_out(self, p):
        x, y, z = p
        m = CAM_R * 0.5
        for _ in range(3):
            moved = False
            for x0, y0, z0, x1, y1, z1 in self._wall_boxes:
                if not (x0 - m < x < x1 + m and y0 - m < y < y1 + m and z0 - m < z < z1 + m):
                    continue
                opts = ((x - (x0 - m), 0, -1), (x1 + m - x, 0, 1),
                        (z - (z0 - m), 2, -1), (z1 + m - z, 2, 1),
                        (y1 + m - y, 1, 1))
                _, ax, sg = min(opts)
                if ax == 0:
                    x = x0 - m if sg < 0 else x1 + m
                elif ax == 2:
                    z = z0 - m if sg < 0 else z1 + m
                else:
                    y = y1 + m
                moved = True
            if not moved:
                break
        return (x, max(0.32, y), z)

    def _boom_raw(self, px3, pz3):
        back, right, up = (BOOM[i] + (BOOM_ADS[i] - BOOM[i]) * self.ads for i in range(3))
        pivot = (px3, EYE_H + up, pz3)
        f = _fwd(self.look_yaw, self.look_pitch)
        rg = _right(self.look_yaw)
        right = self._boom_clear(pivot, (rg[0], 0.0, rg[2]), right, 0.0)
        shoulder = (pivot[0] + rg[0] * right, pivot[1], pivot[2] + rg[2] * right)
        d = (-f[0], -f[1], -f[2])
        return shoulder, d, self._boom_clear(shoulder, d, back, 0.0)

    def _apply_blast_shake(self, eye, tgt):
        """Apply multi-frequency seismic rumble & aim jolt during bomb detonation."""
        if self._blast_shake <= 0.0:
            return eye, tgt
        reduced = bool(getattr(STATE, "reduced_motion", False))
        amp = (self._blast_shake ** 1.7) * self._blast_dist_k * (0.28 if reduced else 1.0)
        t = self._t_s
        px = (math.sin(t * 53.0) * 0.65 + math.sin(t * 89.0 + 1.1) * 0.35) * 0.16 * amp
        py = (math.sin(t * 61.0 + 0.7) * 0.65 + math.cos(t * 97.0) * 0.35) * 0.14 * amp
        pz = (math.cos(t * 47.0 + 2.0) * 0.65 + math.sin(t * 83.0) * 0.35) * 0.16 * amp
        tx = math.sin(t * 43.0 + 0.4) * 0.58 * amp
        ty = math.cos(t * 51.0 + 1.8) * 0.52 * amp
        tz = math.sin(t * 39.0 + 2.6) * 0.58 * amp
        return (
            (eye[0] + px, max(0.28, eye[1] + py), eye[2] + pz),
            (tgt[0] + tx, tgt[1] + ty, tgt[2] + tz),
        )

    def _compute_ots_camera(self, px3, pz3, dead=False):
        back, right_nom, up_nom = (BOOM[i] + (BOOM_ADS[i] - BOOM[i]) * self.ads for i in range(3))
        shoulder, d, raw_d = self._boom_raw(px3, pz3)
        dist = min(raw_d, self._boom_d)
        # Scale lateral/vertical shoulder offset down as the boom collapses
        # against a wall behind the player. Keeping the full 0.84 m offset at
        # dist ~ 0.4 m hid the local body off-screen while floating the camera
        # 0.84 m beside the player, making shots that missed to the right point
        # straight into the camera lens. Keep >= 0.48 m lateral clearance while
        # the body is drawn (dist >= 1.15 m) so the right elbow never overlaps
        # the crosshair, then ease smoothly to 0.0 m once hidden against a wall.
        min_vis = min(1.0, 0.48 / max(0.01, right_nom))
        if dist >= 1.15:
            u_hi = _clamp((dist - 1.15) / max(0.01, back - 1.15), 0.0, 1.0)
            lat_k = min_vis + (1.0 - min_vis) * u_hi
        else:
            lat_k = min_vis * _ease((dist - 0.50) / 0.65)
        if lat_k < 0.999:
            rg = _right(self.look_yaw)
            pivot = (px3, EYE_H + up_nom * lat_k, pz3)
            r_clear = self._boom_clear(pivot, (rg[0], 0.0, rg[2]), right_nom * lat_k, 0.0)
            shoulder = (pivot[0] + rg[0] * r_clear, pivot[1], pivot[2] + rg[2] * r_clear)
            dist = self._boom_clear(shoulder, d, dist, 0.0)
        eye = (shoulder[0] + d[0] * dist,
               max(0.34, shoulder[1] + d[1] * dist),
               shoulder[2] + d[2] * dist)
        eye = self._push_out(eye)
        reduced = bool(getattr(STATE, "reduced_motion", False))
        if self._shake > 0.0 and not reduced:
            k = 0.026 * self._shake
            eye = (eye[0] + math.sin(self._t_s * 71.0) * k,
                   eye[1] + math.sin(self._t_s * 59.0 + 1.3) * k,
                   eye[2] + math.sin(self._t_s * 83.0 + 2.1) * k)
        fv = _fwd(self._effective_yaw(), self.effective_pitch())
        tgt = (eye[0] + fv[0] * 12.0, eye[1] + fv[1] * 12.0, eye[2] + fv[2] * 12.0)
        if dead:
            body = self._corpses.get(self._local_id)
            if isinstance(body, DeathBody3D):
                age = body.age_s
                cx, cy, cz = body.chest_pos()
            else:
                age = self._corpse_age.get(self._local_id, 0) / 60.0
                cx, cy, cz = px3, 0.32, pz3
            k = _ease(age / 1.05)
            orbit = 0.0 if reduced else (0.28 * k)
            oyaw = math.radians(self.look_yaw) + orbit
            killer_pos = getattr(self, "_death_killer_pos3", None)
            if killer_pos is not None:
                # Gently face toward who eliminated us during the respawn beat
                kx, kz = killer_pos
                to_k = math.atan2(kx - cx, kz - cz)
                oyaw = to_k if reduced else (oyaw + _wrap(math.degrees(to_k - oyaw)) * (math.pi / 180.0) * _ease(age / 0.55))
            back_d = 2.6 + 1.35 * k
            cand = (cx - math.sin(oyaw) * back_d,
                    1.45 + 1.45 * k,
                    cz - math.cos(oyaw) * back_d)
            d_ray = (cand[0] - cx, cand[1] - (cy + 0.35), cand[2] - cz)
            dn = math.sqrt(d_ray[0] ** 2 + d_ray[1] ** 2 + d_ray[2] ** 2) or 1.0
            clear = self._boom_clear((cx, cy + 0.35, cz),
                                     (d_ray[0] / dn, d_ray[1] / dn, d_ray[2] / dn),
                                     dn, 0.75)
            eye = self._push_out((cx + d_ray[0] / dn * clear,
                                  max(0.55, cy + 0.35 + d_ray[1] / dn * clear),
                                  cz + d_ray[2] / dn * clear))
            if killer_pos is not None:
                kx, kz = killer_pos
                blend_k = 0.55 * _ease(age / 0.65)
                tgt = (cx + (kx - cx) * blend_k,
                       max(0.45, cy + (1.25 - cy) * blend_k),
                       cz + (kz - cz) * blend_k)
            else:
                tgt = (cx, max(0.18, cy), cz)
        eye, tgt = self._apply_blast_shake(eye, tgt)
        blast_fov = 0.0
        if self._blast_shake > 0.0 and not reduced:
            blast_fov = 7.0 * (self._blast_shake ** 2.4) * self._blast_dist_k
        fov = (FOV_OTS + (FOV_OTS_ADS - FOV_OTS) * self.ads
               - 1.2 * self._cam_kick + blast_fov)
        if not dead and self._local_rig == "sniper" and self.ads > 0.05:
            fov = FOV_OTS + (24.0 - FOV_OTS) * self.ads - 1.2 * self._cam_kick
        return eye, tgt, fov, dist

    def _compute_fp_camera(self, px3, pz3, dead=False):
        if dead:
            return self._compute_ots_camera(px3, pz3, dead=True)
        reduced = bool(getattr(STATE, "reduced_motion", False))
        bob_r, bob_u, nod_p, _roll, fov_d = self._fpv.camera_offsets()
        df_crouch, df_pitch, df_nod_p, _df_nod_r = self._fpv.defusal_camera_offsets()
        rg = _right(self.look_yaw)
        eye = (px3 + rg[0] * bob_r, max(0.78, EYE_H + bob_u - df_crouch), pz3 + rg[2] * bob_r)
        if self._shake > 0.0 and not reduced:
            k = 0.020 * self._shake
            eye = (eye[0] + math.sin(self._t_s * 67.0) * k,
                   eye[1] + math.sin(self._t_s * 53.0 + 1.0) * k,
                   eye[2] + math.sin(self._t_s * 79.0 + 2.0) * k)
        eff_p = _clamp(self.effective_pitch() + nod_p + df_pitch + df_nod_p, *PITCH_LIM)
        fv = _fwd(self._effective_yaw(), eff_p)
        tgt = (eye[0] + fv[0] * 12.0, eye[1] + fv[1] * 12.0, eye[2] + fv[2] * 12.0)
        eye, tgt = self._apply_blast_shake(eye, tgt)
        blast_fov = 0.0
        if self._blast_shake > 0.0 and not reduced:
            blast_fov = 7.5 * (self._blast_shake ** 2.4) * self._blast_dist_k
        fov = (FOV_FP + (FOV_FP_ADS - FOV_FP) * self.ads
               + fov_d * (1.0 - self.ads) - 1.5 * self._cam_kick + blast_fov)
        if self._local_rig == "sniper" and self.ads > 0.05:
            fov = (FOV_FP + (24.0 - FOV_FP) * self.ads
                   + fov_d * (1.0 - self.ads) - 1.5 * self._cam_kick)
        return eye, tgt, fov, 0.0

    def _compute_lobby_camera(self, px3, pz3):
        """Establishing orbit over the arena while in pre-game lobby/countdown."""
        cx, _, cz = to3(self.map_w * 0.5, self.map_h * 0.5)
        ang = self._t_s * 0.18
        rad = min(self.map_w, self.map_h) * K * 0.42
        eye_y = max(8.2, min(self.map_w, self.map_h) * K * 0.24)
        eye = (cx + math.sin(ang) * rad, eye_y, cz + math.cos(ang) * rad)
        tgt = (cx, 1.4, cz)
        return eye, tgt, 56.0, 0.0

    def _compute_aftermath_camera(self, world, local_id, winner=None):
        """Low cinematic orbit around the winner (or the local player, or
        the bomb site) while the postmatch dossier is up. Reduced motion
        holds a still angle instead of orbiting."""
        focus = None
        for pid in (winner, local_id):
            if pid is not None and world and pid in world:
                focus = world[pid]
                break
        if focus is None and world:
            focus = next(iter(world.values()), None)
        if focus is None:
            return self._compute_lobby_camera(0.0, 0.0)
        fx, _, fz = to3(focus[2], focus[3])
        reduced = bool(getattr(STATE, "reduced_motion", False))
        # Sit on the arena-centre side of the focus, looking outward: an
        # unrestricted orbit drives the eye into perimeter/cover boxes at
        # corner spawns (the shipped probe framed nothing but wall interior).
        cx, _, cz = to3(self.map_w * 0.5, self.map_h * 0.5)
        dx, dz = cx - fx, cz - fz
        dn = math.hypot(dx, dz)
        if dn < 0.5:
            yaw = math.radians(yaw_of(focus[4]) if len(focus) > 4 else 0.0)
            dx, dz, dn = math.cos(yaw), math.sin(yaw), 1.0
        dx, dz = dx / dn, dz / dn
        sway = 0.0 if reduced else math.sin(self._t_s * 0.30) * 0.35
        ca, sa = math.cos(sway), math.sin(sway)
        dx, dz = dx * ca - dz * sa, dx * sa + dz * ca
        rad = 3.4
        eye = self._push_out((fx + dx * rad, 1.65, fz + dz * rad))
        tgt = (fx, 1.15, fz)
        return eye, tgt, 54.0, rad

    # ── static set (ground-level arena + outer skyline) ────────────────

    def _lamp_spots(self):
        T = TILE_SIZE
        spots = []
        for w in self.walls:
            inner = (w.left > 0 and w.top > 0
                     and w.right < self.map_w and w.bottom < self.map_h)
            if inner:
                if max(w.w, w.h) < 3 * T:
                    continue
                if w.w >= w.h:
                    spots += [(w.centerx, y, w.centerx, y + dy * T * 1.5)
                              for y, dy in ((w.top, -1), (w.bottom, 1))]
                else:
                    spots += [(x, w.centery, x + dx * T * 1.5, w.centery)
                              for x, dx in ((w.left, -1), (w.right, 1))]
                continue
            if w.w >= w.h:
                y, dy = (w.bottom, 1) if w.top <= 0 else (w.top, -1)
                xs = range(int(w.left + T * 2), int(w.right - T), LAMP_GAP * T)
                spots += [(x, y, x, y + dy * T * 1.5) for x in xs]
            else:
                x, dx = (w.right, 1) if w.left <= 0 else (w.left, -1)
                ys = range(int(w.top + T * 2), int(w.bottom - T), LAMP_GAP * T)
                spots += [(x, y, x + dx * T * 1.5, y) for y in ys]
        return [sp for sp in spots
                if not any(o.collidepoint(sp[2], sp[3]) for o in self.walls)]

    def _mast_spots(self):
        """Corner floodlight masts rising above the perimeter wall."""
        T = TILE_SIZE
        return (
            to3(T * 1.2, T * 1.2),
            to3(self.map_w - T * 1.2, T * 1.2),
            to3(T * 1.2, self.map_h - T * 1.2),
            to3(self.map_w - T * 1.2, self.map_h - T * 1.2),
        )

    def _build_set(self, r):
        _set3d.build_arena_set(r, self)

    # ── main draw ──────────────────────────────────────────────────────

    def draw(self, surface, world, local_id, scoreboard=(), **hud):
        if not mp3d.enabled():
            return super().draw(surface, world, local_id, scoreboard, **hud)
        try:
            return self._draw3d(surface, world, local_id, scoreboard, hud)
        except Exception:
            import traceback
            traceback.print_exc()
            mp3d.disable()
            self._corpses.clear()
            self._corpse_age.clear()
            return super().draw(surface, world, local_id, scoreboard, **hud)

    def _draw3d(self, surface, world, local_id, scoreboard, hud):
        from cutscenes import m6fx3d as _fx
        from cutscenes import m6world3d as _w
        from engine3d import Light
        from engine3d import look as _look

        self._local_id = local_id
        self._last_world = world or {}
        self._respawn_remote = hud.get("respawn") or {}
        self._defusal = hud.get("defusal")
        self._util_state = hud.get("util_state") or {}
        self._spectate_id = hud.get("spectate_id")
        vw, vh = surface.get_width(), surface.get_height()
        self._surf_size = (vw, vh)

        posed = self.sync(world)
        me = (world or {}).get(local_id)
        waiting = set(self._respawn_waiting or ())
        local_dead = (me is None or me[6] == P.PS_DEAD or local_id in waiting)
        if me is not None:
            self._local_pos = (me[2], me[3])
            v_me = posed.get(local_id, (None, None))[0]
            if v_me is not None:
                self._local_rig = getattr(v_me, "rig_weapon", None) or "pistol"
            meta_me = self._view_meta.get(local_id)
            self._local_reloading = (me[6] == P.PS_RELOADING)
            if meta_me is not None and self._local_reloading:
                tot = max(1, meta_me.reload_total)
                self._local_reload_prog = 1.0 - meta_me.reload / float(tot)
            else:
                self._local_reload_prog = 0.0
            # Seed initial / respawn look yaw toward arena center so you never
            # spawn facing straight into an outer corner wall.
            if (not self._yaw_seeded) or (self._was_dead and not local_dead):
                dx = self.map_w * 0.5 - me[2]
                dy = self.map_h * 0.5 - me[3]
                if dx * dx + dy * dy > 1.0:
                    self.look_yaw = yaw_of(math.degrees(math.atan2(dy, dx))) % 360.0
                self.look_pitch = -2.0
                self._fpv.reset()
                self._spray_heat = 0.0
                self._spray_shot_i = 0
                self._recoil_return_p = 0.0
                self._cam_yaw_kick = 0.0
                self._yaw_seeded = True
        self._was_dead = local_dead

        # Find nearest floor weapon drop for HUD [E] swap/pickup prompt
        self._near_drop_name = None
        if not local_dead and not bool(getattr(self, "aim_frozen", False)):
            best_d = AR.WEAPON_SWAP_RADIUS
            best_wpn = None
            for pk in (hud.get("pickups") or ()):
                if len(pk) >= 4 and pk[2] == "drop":
                    d = math.hypot(pk[0] - self._local_pos[0], pk[1] - self._local_pos[1])
                    if d <= best_d:
                        best_d = d
                        best_wpn = pk[3]
            if best_wpn is not None:
                self._near_drop_name = AR.weapon_stats(best_wpn)["name"]

        # Drive FPV planting/defusing animation from authoritative Defusal action state
        df = self._defusal
        if df and df.get("phase") == "freeze" and self._explode_t >= 0.0:
            self._explode_t = -9.0
            self._explode_pos = None
            self._blast_shake = 0.0
        if (df and not local_dead and int(df.get("act_p", -1)) == int(local_id)
                and df.get("act_k") in ("plant", "defuse")):
            has_kit = int(local_id) in (df.get("kit") or ())
            self._fpv.set_defusal_action(df["act_k"], float(df.get("act_u", 0.0)), has_kit)
        else:
            self._fpv.set_defusal_action(None, 0.0, False)

        px3, _, pz3 = to3(self._local_pos[0], self._local_pos[1])
        # Postmatch takes camera priority over the lobby orbit (aim_frozen
        # is set for both), except the pre-match lobby itself, where the
        # establishing orbit is the right shot. Suppression of the local
        # viewmodel/reticle keys off this flag further down.
        postmatch = bool(hud.get("postmatch")
                         or getattr(self, "postmatch_active", False))
        lobby = bool(getattr(self, "aim_frozen", False)) and not postmatch
        # Killer follow-cam source: the killer's current 3D position while we
        # are dead (respawn_killer rides the HUD kwargs from MatchScreen).
        self._death_killer_pos3 = None
        rk_id = hud.get("respawn_killer")
        if local_dead and rk_id is not None and rk_id in (world or {}):
            ke = world[rk_id]
            kx3, _, kz3 = to3(ke[2], ke[3])
            self._death_killer_pos3 = (kx3, kz3)
        spec_ent = None
        if (local_dead and not lobby and df is not None
                and self._spectate_id is not None and self._spectate_id != local_id):
            cand = (world or {}).get(self._spectate_id)
            if cand is not None and cand[6] != P.PS_DEAD:
                spec_ent = cand
        if postmatch:
            eye, tgt, fov, _dist = self._compute_aftermath_camera(
                world, local_id, winner=hud.get("winner"))
        elif lobby:
            eye, tgt, fov, _dist = self._compute_lobby_camera(px3, pz3)
        elif spec_ent is not None:
            sx3, _, sz3 = to3(spec_ent[2], spec_ent[3])
            syaw = yaw_of(spec_ent[4])
            sf = _fwd(syaw, -6.0)
            sr = _right(syaw)
            eye = self._push_out((sx3 - sf[0] * 3.1 + sr[0] * 0.65, 2.25,
                                  sz3 - sf[2] * 3.1 + sr[2] * 0.65))
            tgt = (sx3 + sf[0] * 8.0, 1.45, sz3 + sf[2] * 8.0)
            eye, tgt = self._apply_blast_shake(eye, tgt)
            fov, _dist = 62.0, 3.1
        elif self.fp_mode:
            eye, tgt, fov, _dist = self._compute_fp_camera(px3, pz3, dead=local_dead)
        else:
            eye, tgt, fov, _dist = self._compute_ots_camera(px3, pz3, dead=local_dead)

        self._last_eye = eye
        self._last_fov = fov
        fvec = (tgt[0] - eye[0], tgt[1] - eye[1], tgt[2] - eye[2])
        fn = math.sqrt(fvec[0] ** 2 + fvec[1] ** 2 + fvec[2] ** 2) or 1.0
        fvec = (fvec[0] / fn, fvec[1] / fn, fvec[2] / fn)
        rvec = _cross((0.0, 1.0, 0.0), fvec)
        rn = math.sqrt(rvec[0] ** 2 + rvec[1] ** 2 + rvec[2] ** 2) or 1.0
        rvec = (rvec[0] / rn, rvec[1] / rn, rvec[2] / rn)
        uvec = _cross(fvec, rvec)
        self._last_fwd, self._last_rgt, self._last_up = fvec, rvec, uvec

        th = self.theme
        tm = self._t_s * 1000.0
        res = _buffer_size()
        r, buf = _w.rend(*res, hdr=True)
        use_gl = getattr(r, "backend", "") == "gl"
        saved = (
            r.light, r.fog, r.fog_start, r.fog_end, r.light_cap,
            getattr(r, "hdr", False),
            getattr(r, "light_albedo", False),
            getattr(r, "light_gain", 1.0),
        )
        self._sniper_scoped = (
            not lobby and not local_dead and me is not None
            and self._local_rig == "sniper" and self.ads > 0.72
            and self._fpv._defusal_action is None
        )
        show_fp_vm = (self.fp_mode and not lobby and not postmatch
                      and not local_dead
                      and me is not None and not self._sniper_scoped)
        ots_close_hide = (not self.fp_mode and not lobby and not local_dead
                          and me is not None and (_dist < 1.15 or self._sniper_scoped))
        self._ots_close_hide = ots_close_hide
        hide_local = show_fp_vm or ots_close_hide
        vm_frame = None
        if show_fp_vm:
            vm_frame = _fp3d.compute_frame(
                eye, fvec, rvec, uvec,
                self.look_for(local_id), self._local_rig,
                ads=self.ads, controller=self._fpv,
                reduced_motion=bool(getattr(STATE, "reduced_motion", False)),
            )
            self._local_muzzle = vm_frame["muzzle_world"]
        elif ots_close_hide:
            self._local_muzzle = (
                eye[0] + rvec[0] * 0.14 - uvec[0] * 0.14 + fvec[0] * 0.50,
                eye[1] + rvec[1] * 0.14 - uvec[1] * 0.14 + fvec[1] * 0.50,
                eye[2] + rvec[2] * 0.14 - uvec[2] * 0.14 + fvec[2] * 0.50,
            )

        try:
            r.light = Light(direction=(-0.34, 0.72, -0.44),
                            ambient=th.get("ambient", 0.32),
                            diffuse=th.get("diffuse", 0.66),
                            sky=th.get("sky_fill", 0.16),
                            tint=th["key"])
            r.fog = th["fog"]
            r.fog_start = th.get("fog_start", 26.0)
            r.fog_end = th.get("fog_end", 120.0)
            r.light_cap = 64 if use_gl else 8
            if hasattr(r, "hdr"):
                r.hdr = use_gl
            if hasattr(r, "light_albedo"):
                r.light_albedo = True
            if hasattr(r, "light_gain"):
                r.light_gain = 1.92
            cam_roll = 0.0
            if show_fp_vm:
                cam_roll = (self._fpv.camera_offsets()[3]
                            + self._fpv.defusal_camera_offsets()[3])
            elif local_dead and not lobby and not bool(getattr(STATE, "reduced_motion", False)):
                body_me = self._corpses.get(local_id)
                d_age = (body_me.age_s if isinstance(body_me, DeathBody3D)
                         else self._corpse_age.get(local_id, 0) / 60.0)
                cam_roll = 6.0 * _ease(d_age / 0.85)
            if self._blast_shake > 0.0 and not bool(getattr(STATE, "reduced_motion", False)):
                cam_roll += (math.sin(self._t_s * 44.0) * 5.2
                             * (self._blast_shake ** 1.6) * self._blast_dist_k)
            r.set_camera(eye, tgt, fov, roll=cam_roll)
            if not use_gl:
                buf.fill(th["sky_top"])
            _w.night(r, buf, tm, top=th["sky_top"], bot=th["sky_bot"],
                     stars=th.get("stars", 110), moon=th["moon"],
                     sodium=th["sky_sodium"],
                     seed=53, star_cut=0.55, gpu=use_gl)

            flashes = []
            r.begin()
            _look.scene(r, "mp_" + self.map_name)
            if use_gl:
                r.char_pop = 0.30
                r.wetness = th["wetness"]
                if th.get("marble_refl", 0.0) > 0.0:
                    r.marble_refl = th["marble_refl"]
                r.height_fog = (0.016, 0.0, 1.8, th["fog"])
                r.set_sun_shadow((-0.34, -0.72, -0.44), (px3, 0.0, pz3),
                                 30.0, k=0.46, col=(0.05, 0.08, 0.16))
                r.volumetrics = 0.48
                if th["wetness"] > 0.25:
                    r.rain_ripples = 0.60
                if self.map_name in ("fallow", "yard", "crossfire", "north_customs"):
                    r.wind_strength = 0.65
                if self.map_name in ("yard", "north_customs"):
                    r.snow_accum = 0.42
                    r.lens_frost = 0.36
                    r.ground_bounce = (0.48, 0.54, 0.64)
                else:
                    if th["wetness"] > 0.35:
                        r.lens_rain = 0.32
                    r.ground_bounce = (0.30, 0.30, 0.34)
                if self._fire_barrels:
                    r.heat_sources = [(b[0], 0.9, b[1], 0.9, 0.68) for b in self._fire_barrels[:4]]
                r.fog_scatter = ((0.34, 0.42, 0.84), (32, 42, 62))

            first = _w.static_scene(r, ("mp_arena3d_v8", self.map_name))
            ok = False
            try:
                if first:
                    self._build_set(r)
                ok = True
            finally:
                _w.static_end(r, ok)

            self._draw_pickups3d(r, hud.get("pickups"), tm)
            tags = self._draw_players3d(r, posed, local_id, flashes, tm,
                                        hide_local=hide_local)
            if df:
                exp_age = (self._t_s - self._explode_t) if self._explode_t >= 0.0 else None
                blight = _df3d.draw_world_bomb(
                    r, df, self._t_s, K, explode_age=exp_age,
                    explode_pos=self._explode_pos,
                )
                if blight is not None:
                    flashes.append(blight)
            self._draw_fx3d(r, tm, use_gl)
            _set3d.draw_weather(r, self, tm, eye)
            self._gore.submit(r, use_gl, tm)
            self._combat_decals.submit(r)
            self._lamp_lights(r, eye, fvec, flashes, tm, show_fp_vm)

            # Detect OTS shoulder-peek wall obstruction so the HUD marks where
            # the body-origin shot will actually hit when cover blocks the bore.
            self._obstructed_screen = None
            if not self.fp_mode and not lobby and not local_dead and me is not None:
                aim_a, aim_p, tgt_pt = self._converged_aim_with_point(
                    self._local_pos, world=world, local_id=local_id)
                if tgt_pt is not None:
                    bo = (px3, AR.EYE_H_3D, pz3)
                    bd = _fwd((aim_a + 90.0) % 360.0, aim_p)
                    d_tgt = math.sqrt((tgt_pt[0] - bo[0]) ** 2
                                      + (tgt_pt[1] - bo[1]) ** 2
                                      + (tgt_pt[2] - bo[2]) ** 2)
                    t_blk = None
                    for b6 in self._blockers:
                        h = _ray_aabb(bo, bd, b6)
                        if h is not None and 0.05 < h < d_tgt - 0.35:
                            if t_blk is None or h < t_blk:
                                t_blk = h
                    if t_blk is not None:
                        bp = (bo[0] + bd[0] * t_blk,
                              bo[1] + bd[1] * t_blk,
                              bo[2] + bd[2] * t_blk)
                        self._obstructed_screen = self._project(r, bp, vw, vh)

            # Project enemy tags while camera is active on renderer
            proj_tags = []
            for tag in tags:
                st, pid, lid, v, ent, at = tag
                sc = self._project(r, (at[0], 2.15, at[2]), vw, vh)
                if sc is not None:
                    foot = self._project(r, (at[0], 0.05, at[2]), vw, vh) or sc
                    proj_tags.append((st, pid, lid, v, ent, sc, foot))
            # Capture world-projected Site A/B & bomb marker coords while camera is active
            site_proj = []
            if df and not lobby:
                def _proj_cb(pt3):
                    return self._project(r, pt3, vw, vh)
                site_proj = _proj_cb

            # Spike GPU HDR bloom violently during the detonation flash peak
            bloom_amt, bloom_knee = 0.28, 0.92
            if self._explode_t >= 0.0:
                e_age_b = self._t_s - self._explode_t
                if 0.0 <= e_age_b < 1.35:
                    bk = (1.0 - e_age_b / 1.35) ** 1.6
                    bloom_amt = 0.28 + 0.54 * bk
                    bloom_knee = 0.92 - 0.36 * bk
            from game import grade3d_luts as _luts
            post = {
                "bloom": bloom_amt, "bloom_knee": bloom_knee,
                "lut": _play_curve(), "lut3d": _luts.preset("mp_tactical"),
                "dither_step": _fx.DITHER_STEP,
            }
            if use_gl:
                if show_fp_vm and vm_frame is not None and hasattr(r, "flush_overlay"):
                    r.flush_to(r.surface, resolve=False)
                    r.begin()
                    _fp3d.draw_viewmodel(
                        r, vm_frame, tm,
                        scene_lights=self._scene_lights,
                        ambient_tint=th["key"],
                    )
                    r.flush_overlay(r.surface, into_fbo=True)
                    r.present_to(surface, post=post)
                else:
                    r.flush_to(surface, post=post)
            else:
                r.flush(buf)
                if show_fp_vm and vm_frame is not None:
                    r.begin()
                    _fp3d.draw_viewmodel(
                        r, vm_frame, tm,
                        scene_lights=self._scene_lights,
                        ambient_tint=th["key"],
                    )
                    r.flush(buf)
                _grade_software(buf)
                _fx.present_crisp(buf, surface)
        finally:
            (r.light, r.fog, r.fog_start, r.fog_end, r.light_cap,
             shdr, salb, sgain) = saved
            if hasattr(r, "hdr"):
                r.hdr = shdr
            if hasattr(r, "light_albedo"):
                r.light_albedo = salb
            if hasattr(r, "light_gain"):
                r.light_gain = sgain

        from core.config import draw_vignette
        draw_vignette(surface)

        # Draw LOS-filtered 3D name tags & HP bars
        my_team = self._teams.get(str(local_id))
        for st, pid, lid, v, ent, sc, foot in proj_tags:
            if pid == local_id:
                continue
            p_team = self._teams.get(str(pid))
            teammate = (my_team is not None and my_team != AR.TEAM_NONE
                        and p_team == my_team)
            dist_m = math.hypot(ent[2] - self._local_pos[0],
                                ent[3] - self._local_pos[1]) * K
            if not teammate:
                if dist_m > 44.0:
                    continue
                if not _wall_los_2d(self._local_pos[0], self._local_pos[1],
                                    ent[2], ent[3], self._tall_los_walls or self.walls):
                    continue
            self._tag3d_screen(surface, st, pid, lid, v, ent, sc, foot)

        # World-projected Site A / Site B & Bomb beacons
        if df and not lobby and callable(site_proj):
            lteam = self._teams.get(str(local_id), -1)
            _dfui.draw_world_site_markers(surface, site_proj, self.map_rows, df, lteam)

        if self._sniper_scoped:
            _dfui.draw_sniper_scope(surface)

        # Existing KRAPNET MP HUD (score bar, killfeed, loadout, respawn plate)
        self.draw_hud(surface, world, local_id, scoreboard, self.map_name, **hud)
        # 3D center reticle, hit confirmation, directional damage arcs & mode pill
        self._draw_3d_hud(surface, local_dead, lobby)
        self._draw_feel(surface)
        return posed

    def _project(self, r, p, vw, vh):
        try:
            x, y, z = r.to_cam(p)
        except Exception:
            return None
        if z <= 0.12:
            return None
        sx = (r.w * 0.5 + x / z * r.focal) * (vw / float(r.w))
        sy = (r.h * 0.5 - y / z * r.focal) * (vh / float(r.h))
        if not (-80 <= sx <= vw + 80 and -80 <= sy <= vh + 80):
            return None
        return (sx, sy)

    def _lamp_lights(self, r, eye, fvec, flashes, tm, fp_mode):
        from cutscenes import m6fx3d as _fx
        col = self.theme["lamp"]
        hot = td.mix(col, (255, 250, 235), 0.5)
        fx = eye[0] + fvec[0] * 10.0
        fz = eye[2] + fvec[2] * 10.0
        pools, near = [], []
        for i, (lx, ly, px, py) in enumerate(self._lamps):
            ground = to3(px, py, LAMP_Y)
            pools.append({"pos": ground, "range": LAMP_REACH, "color": col,
                          "intensity": 1.35, "hot": hot})
            near.append(((ground[0] - fx) ** 2 + (ground[2] - fz) ** 2,
                         {"pos": ground, "color": col, "intensity": 0.72,
                          "range": LAMP_REACH + 1.5}))
            r.add_sprite(_bulb(lx, ly, px, py),
                         _fx.sodium_lamp(tm, seed=300 + i, radius_m=1.1,
                                         intensity=0.58),
                         layer=_fx.FX_LAYER)
        if self.map_name != "marble":
            for i, (mx, _, mz) in enumerate(self._masts):
                pools.append({"pos": (mx, 8.0, mz), "range": 10.0, "color": col,
                              "intensity": 1.25, "hot": hot})
                r.add_sprite((mx, 8.05, mz),
                             _fx.sodium_lamp(tm, seed=360 + i, radius_m=2.2,
                                             intensity=0.65),
                             layer=_fx.FX_LAYER)
        else:
            # Warm chandelier pools & ceiling fills inside enclosed Marble Hall
            s = TILE_SIZE * K
            for i, (cx_t, cr_t) in enumerate(((15.0, 2.5), (15.0, 7.5), (15.0, 16.5),
                                              (15.0, 21.5), (6.5, 11.5), (23.5, 15.0))):
                cx_c, cz_c = cx_t * s, -cr_t * s
                pools.append({"pos": (cx_c, OUTER_WALL_H - 1.0, cz_c), "range": 9.5,
                              "color": col, "intensity": 1.30, "hot": hot})
                near.append(((cx_c - fx) ** 2 + (cz_c - fz) ** 2,
                             {"pos": (cx_c, OUTER_WALL_H - 1.1, cz_c), "color": col,
                              "intensity": 0.95, "range": 10.5}))
                r.add_sprite((cx_c, OUTER_WALL_H - 0.96, cz_c),
                             _fx.sodium_lamp(tm, seed=380 + i, radius_m=1.6,
                                             intensity=0.55),
                             layer=_fx.FX_LAYER)
        reduced = bool(getattr(STATE, "reduced_motion", False))
        for i, (bx, bz) in enumerate(self._fire_barrels):
            flick = 1.0 if reduced else (0.86 + 0.16 * math.sin(tm * 0.013 + i * 2.3)
                                         + 0.08 * math.sin(tm * 0.029 + i * 4.1))
            fpos = (bx, 1.18, bz)
            pools.append({"pos": (bx, 0.9, bz), "range": 5.8,
                          "color": (255, 138, 52), "intensity": 1.35 * flick,
                          "hot": (255, 220, 146)})
            near.append(((bx - fx) ** 2 + (bz - fz) ** 2,
                         {"pos": fpos, "color": (255, 136, 48),
                          "intensity": 1.25 * flick, "range": 7.0}))
            r.add_sprite(fpos, _fx.glow((255, 126, 38), 0.52 * flick, tm,
                                        core=(255, 224, 148), seed=420 + i,
                                        intensity=1.15 * flick, max_px=28),
                         layer=_fx.FX_LAYER)
        u_flashes, u_pools, u_near = _util3d.collect_util_lights(
            getattr(self, "_util_state", None),
            getattr(self, "_util_bursts3d", None),
            self._t_s, tm, (fx, fz), to3,
        )
        if u_flashes:
            flashes.extend(u_flashes)
        if u_pools:
            pools.extend(u_pools)
        if u_near:
            near.extend(u_near)
        near.sort(key=lambda e: e[0])
        cap = r.light_cap
        r.set_pools(pools[:32])
        active_lights = flashes + [e[1] for e in near[:max(0, cap - len(flashes))]]
        self._scene_lights = active_lights
        r.set_lights(active_lights, cap=cap)

    # ── pickups ────────────────────────────────────────────────────────

    def _crate(self, kind, value):
        return _set3d.pickup_base_mesh(kind, value)

    def _put(self, r, mesh, pos, yaw=0.0, roll=0.0, scale=1.0):
        td.put(r, mesh, pos, yaw, roll, scale, cache=self._packed, static=False)

    def _draw_pickups3d(self, r, live, tm):
        from cutscenes import m6fx3d as _fx
        items = (live if live is not None
                 else [(px, py, kind, value, 0)
                       for (px, py, kind, value) in AR.pickups(self.map_rows)])
        t = self._t_s
        for i, (px, py, kind, value, ready_at) in enumerate(items):
            x, _, z = to3(px, py)
            if kind != "drop" and live is not None and ready_at > self._host_tick:
                self._ghost_ring(r, x, z, ready_at)
                continue
            if kind == "drop":
                # Grounded corpse-dropped weapon with pulsing amber ring
                col = WEAPON_PICKUP_COL.get(value, (255, 185, 85))
                mesh, _mz = mp3d.gun(PICKUP_RIG.get(value, "os12"))
                spin = (t * 52.0 + i * 67.0) % 360.0
                bob = 0.035 * math.sin(t * 3.0 + i)
                _add_floor_ring(r, x, z, 0.30, 0.35, col, n=16, y=0.024,
                                emissive=True)
                self._put(r, mesh, (x, 0.24 + bob, z), yaw=spin, roll=16.0,
                          scale=1.18)
                r.add_sprite((x, 0.28, z), _fx.glow(col, 0.42, tm, seed=640 + i,
                                                    intensity=0.42, max_px=18),
                             layer=_fx.FX_LAYER)
                continue
            spin = (t * 64.0 + i * 40.0) % 360.0
            bob = 0.05 * math.sin(t * 2.4 + i)
            self._put(r, self._crate(kind, value), (x, 0.0, z), yaw=0.0)
            col = (WEAPON_PICKUP_COL.get(value, (220, 220, 220))
                   if kind == "weapon" else PICKUP_COL.get(kind, (200, 200, 200)))
            _add_floor_ring(r, x, z, 0.42, 0.46, col, n=16, y=0.022)
            r.add_sprite((x, 0.35, z), _fx.glow(col, 0.55, tm, seed=500 + i,
                                                intensity=0.45, max_px=24),
                         layer=_fx.FX_LAYER)
            if kind == "weapon":
                mesh, _mz = mp3d.gun(PICKUP_RIG.get(value, "os12"))
                self._put(r, mesh, (x, 0.62 + bob, z), yaw=spin, scale=1.25)

    def _ghost_ring(self, r, x, z, ready_at):
        total = max(1, int(getattr(AR, "PICKUP_RESPAWN_TICKS", 720)))
        frac = 1.0 - min(1.0, max(0, int(ready_at) - int(self._host_tick)) / float(total))
        _add_floor_ring(r, x, z, 0.33, 0.37, (84, 90, 102), n=18, dashed=True, y=0.022)
        if frac > 0.02:
            _add_floor_ring(r, x, z, 0.43, 0.48, (120, 128, 144), n=18, frac=frac, y=0.024)

    # ── players (grounded 3D locomotion, hip lag, pitch, swaps) ────────

    def _draw_players3d(self, r, posed, local_id, flashes, tm, hide_local=False):
        from cutscenes import m6fx3d as _fx
        from engine3d import POSES, blend

        tags = []
        waiting = set(self._respawn_waiting or ())
        for pid in [p for p in self._m3 if p not in posed]:
            del self._m3[pid]
        for pid in [p for p in self._wounds if p not in posed]:
            del self._wounds[pid]

        for pid, (v, ent) in posed.items():
            m3 = self._m3.setdefault(pid, _Meta3D())
            look = self.look_for(pid)
            rig = getattr(v, "rig_weapon", None) or "pistol"
            px, py = ent[2], ent[3]
            is_local = (pid == local_id)
            aim_yaw = self.look_yaw if (is_local and not getattr(self, "aim_frozen", False)) else yaw_of(ent[4])

            if ent[6] == P.PS_DEAD or pid in waiting:
                head = v.look.get("head") or "head_kevlar"
                body = self._corpses.get(pid)
                if not isinstance(body, DeathBody3D) or body.head_id != head or body.rig_name != rig:
                    ctx = self._kill_ctx.pop(pid, None) or {}
                    is_hs = bool(ctx.get("is_headshot", False))
                    kwpn = ctx.get("killer_weapon")
                    # Clean rig without hardcoded preset chest/head stains:
                    # every bullet hole is placed on the exact bone struck.
                    h_dead = mp3d.hum(look, rig)
                    was = m3.last_pose if m3.last_pose is not None else dict(POSES["stand"])
                    dyaw0 = m3.body_yaw if m3.body_yaw is not None else aim_yaw
                    seed = ctx.get("seed", (pid * 2654435761 + int(self._t_s * 1000.0)) & 0x7FFFFFFF)
                    # If no EV_WOUND landed (e.g. legacy host or standalone test),
                    # synthesize an exact bone hit from killer_pos -> victim.
                    melee_kill = kwpn == P.WPN_MELEE
                    if "hit_pos3" not in ctx and not melee_kill:
                        places0, _j0, root0 = h_dead.pose_world(was, to3(px, py), dyaw0, rifle_on=False)
                        vx3, _, vz3 = to3(px, py)
                        hy0 = 1.60 if is_hs else 1.18
                        kp = ctx.get("killer_pos")
                        if kp is not None:
                            kx3, _, kz3 = to3(kp[0], kp[1])
                            rdir0 = (vx3 - kx3, hy0 - AR.EYE_H_3D, vz3 - kz3)
                        else:
                            yr0 = math.radians(dyaw0)
                            rdir0 = (-math.sin(yr0), 0.0, -math.cos(yr0))
                        w_in, w_out, w_p_in, w_p_out, sl0 = trace_body_wound(
                            h_dead, places0, root0, (vx3, hy0, vz3), rdir0,
                            (vx3, hy0, vz3), zone="head" if is_hs else "chest",
                            weapon=kwpn, seed=seed,
                        )
                        wlist = self._wounds.setdefault(pid, [])
                        if w_in is not None:
                            wlist.append(w_in)
                        if w_out is not None:
                            wlist.append(w_out)
                        ctx["hit_pos3"] = w_p_in
                        ctx["exit_pos3"] = w_p_out
                        ctx["hit_ray"] = rdir0
                        ctx["hit_zone"] = "head" if (is_hs or sl0 == 2) else "chest"
                        ctx["hit_slot"] = sl0
                        ctx["lethal_wound"] = w_out or w_in
                    body_wounds = self._wounds.pop(pid, [])
                    body = DeathBody3D(
                        pid, px, py, dyaw0, h_dead, was, head, rig,
                        box_world=self._box_world,
                        killer_pos=ctx.get("killer_pos"),
                        killer_weapon=kwpn,
                        is_headshot=is_hs,
                        hit_pos3=ctx.get("hit_pos3"),
                        exit_pos3=ctx.get("exit_pos3"),
                        hit_ray=ctx.get("hit_ray"),
                        hit_zone=ctx.get("hit_zone"),
                        hit_slot=ctx.get("hit_slot"),
                        pellet_count=ctx.get("pellet_count", 1),
                        wounds=body_wounds,
                        lethal_wound=ctx.get("lethal_wound"),
                        seed=seed,
                    )
                    self._corpses[pid] = body
                    self._corpse_age[pid] = 0
                    if not melee_kill:
                        self._gore.spawn_kill_gore(body)
                h = body.fall.hum
                h.set_expression(body.fall.expression)
                pose, root, dyaw = body.fall.at(body.age_s, 0.0)
                body.last_places = pose.get("_places")
                ch = body.chest_pos()
                r.add_blob_shadow((ch[0], 0.02, ch[2]), 0.58, 0.48, 0.38, layer=1)
                r.add_humanoid(h, pose, root, dyaw,
                               rifle_on=body.fall.rifle_on, shadow=(1, -0.5))
                if body.last_places and body.wounds:
                    submit_body_wounds(r, body.last_places, (0.0, 0.0, 0.0), body.wounds)
                body.fall.draw_gun(r)
                at = (ch[0], 0.0, ch[2])
                tags.append(("dead", pid, local_id, v, ent, at))
                m3.x = None
                m3.rig = None
                m3.from_rig = None
                m3.muzzle_pos = None
                m3.last_places = None
                v.swap_timer = 0
                continue

            # Respawned player: drop any stale death context & full-HP resets wounds
            if pid in self._kill_ctx and ent[5] >= AR.MAX_HP:
                self._kill_ctx.pop(pid, None)
            if ent[5] >= AR.MAX_HP and pid in self._wounds:
                self._wounds.pop(pid, None)

            if m3.x is None:
                m3.x, m3.y = px, py
                m3.body_yaw = aim_yaw
            dx_px, dy_px = px - m3.x, py - m3.y
            step = math.hypot(dx_px, dy_px) * K
            if step > 1.2:
                step = 0.0
            rad_a = math.radians(ent[4])
            fwd_dot = math.cos(rad_a) * dx_px + math.sin(rad_a) * dy_px
            m3.speed = m3.speed * 0.78 + step * 60.0 * 0.22
            cyc = gait_cycle_m(max(1.2, m3.speed), 1.0 if m3.speed > 4.4 else 0.0)
            m3.backpedal = fwd_dot < -0.05
            m3.phase += (step / cyc) * math.tau * (-1.0 if m3.backpedal else 1.0)
            m3.x, m3.y = px, py
            m3.recoil = max(0.0, m3.recoil - 0.14)

            # Clamped hip lag (<= 36 deg on rapid camera whips, matches M6 yard3d)
            if m3.body_yaw is None:
                m3.body_yaw = aim_yaw
            lag = _wrap(aim_yaw - m3.body_yaw)
            m3.body_yaw = (m3.body_yaw + lag * 0.28) % 360.0
            rem = _wrap(aim_yaw - m3.body_yaw)
            if abs(rem) > 36.0:
                m3.body_yaw = (aim_yaw - math.copysign(36.0, rem)) % 360.0

            # Weapon swap blend
            swap_t = getattr(v, "swap_timer", 0)
            if m3.rig is None:
                m3.rig = rig
            draw_rig = rig
            swap_k = 0.0
            swap_p = 1.0
            if swap_t > 0:
                if m3.rig != rig and m3.from_rig is None:
                    m3.from_rig = m3.rig
                dur = max(1, int(getattr(v, "swap_duration", 24) or 24))
                swap_p = _clamp(1.0 - swap_t / float(dur), 0.0, 1.0)
                if swap_p < 0.5 and m3.from_rig:
                    draw_rig = m3.from_rig
                else:
                    m3.rig = rig
                    m3.from_rig = None
                u = swap_p * 2.0 if swap_p < 0.5 else (1.0 - swap_p) * 2.0
                swap_k = _ease(u)
                v.swap_timer = swap_t - 1
                if v.swap_timer <= 0:
                    m3.rig = rig
                    m3.from_rig = None
            else:
                m3.rig = rig
                m3.from_rig = None

            if is_local:
                self._local_speed = m3.speed
                self._local_phase = m3.phase
                self._local_swap_k = swap_k
                self._local_swapping = swap_t > 0
                self._local_swap_u = swap_p
                self._local_sprint = (m3.speed > 4.4 and not m3.backpedal and self.ads < 0.25)
                # Project sim velocity onto screen-right (+x_sim*cos(a+90) + y_sim*sin(a+90))
                side_dot = -math.sin(rad_a) * dx_px + math.cos(rad_a) * dy_px
                self._local_strafe = self._local_strafe * 0.72 + (side_dot * K * 60.0) * 0.28

            if is_local and hide_local:
                # Local body hidden in FP mode; muzzle already set by arena_fp3d
                continue

            moving = m3.speed > 0.45
            sprinting = m3.speed > 4.4 and not m3.backpedal
            reloading = ent[6] == P.PS_RELOADING
            meta = self._view_meta.get(pid)
            muzzle = meta.muzzle if meta is not None else 0

            if moving:
                lower = locomotion_pose(
                    min(6.0, m3.speed), 0.0, m3.phase,
                    sprint=1.0 if sprinting else 0.0,
                )
                base = mask_pose(lower, POSES["stand"])
                base["spine"] = lower.get("spine", 4.0) * 0.55
                base["spine_r"] = lower.get("spine_r", 0.0) * 0.75
                base["body_r"] = lower.get("body_r", 0.0)
            else:
                base = dict(POSES["stand"])
                # Subtle idle breath
                base["spine"] = base.get("spine", 0.0) + 0.7 * math.sin(self._t_s * 2.1 + pid)

            h = mp3d.hum(look, draw_rig)
            hold_mode = "ready" if (reloading or swap_k > 0.0 or sprinting) else "aim"
            pose = mp3d.held(h, base, draw_rig, hold_mode)
            swing = self.melee_u(pid) if swap_k == 0.0 else None
            if swing is not None:
                pose = _melee3d.butt_pose(h, pose, swing, draw_rig)

            # Upper-body twist back onto aim yaw + vertical pitch tracking
            tw = _clamp(_wrap(aim_yaw - m3.body_yaw), -36.0, 36.0)
            pose["twist"] = pose.get("twist", 0.0) + tw
            pose["rifle_y"] = pose.get("rifle_y", 0.0) + tw
            pose["head_y"] = pose.get("head_y", 0.0) - tw * 0.15
            if is_local:
                p_ang = self.look_pitch
                pose["spine"] = pose.get("spine", 0.0) - 0.30 * p_ang
                pose["head_p"] = pose.get("head_p", 0.0) - 0.50 * p_ang
                pose["rifle_p"] = pose.get("rifle_p", 0.0) - 0.65 * p_ang
                if self.wall_k > 0.02 and swap_k == 0.0 and swing is None:
                    wk = self.wall_k
                    pose["rifle_p"] = pose.get("rifle_p", 0.0) + 50.0 * wk
                    pose["rifle_y"] = pose.get("rifle_y", 0.0) - 24.0 * wk
                    pose["rsh_p"] = pose.get("rsh_p", 0.0) - 12.0 * wk
                    pose["lsh_p"] = pose.get("lsh_p", 0.0) - 10.0 * wk
            else:
                rp = self._remote_pitch.get(pid)
                if rp is not None and (self._t_s - rp[1]) < 1.2:
                    p_ang = rp[0]
                    pose["spine"] = pose.get("spine", 0.0) - 0.30 * p_ang
                    pose["head_p"] = pose.get("head_p", 0.0) - 0.50 * p_ang
                    pose["rifle_p"] = pose.get("rifle_p", 0.0) - 0.65 * p_ang

            if swap_k > 0.0:
                pose = td.apply_swap_pose(pose, swap_k)

            kick = (muzzle / float(MUZZLE_FRAMES)) if muzzle > 0 else m3.recoil * 0.5
            if kick > 0.0 and swap_k == 0.0:
                pose["rifle_p"] = pose.get("rifle_p", 0.0) - 8.5 * kick
                pose["spine"] = pose.get("spine", 0.0) - 2.4 * kick

            k9_rel_p = None
            if draw_rig == "k9_smg" and reloading and swap_k == 0.0:
                if meta is not None and meta.reload_total > 0:
                    k9_rel_p = _clamp(1.0 - meta.reload / float(meta.reload_total), 0.0, 1.0)
                elif is_local:
                    k9_rel_p = self._local_reload_prog
                else:
                    k9_rel_p = (self._t_s * 0.65) % 1.0
                pose = _k9r.apply_rig_reload_pose(pose, k9_rel_p, dry=True)

            at = to3(px, py)
            # TPV Bomb Defusal planting / defusing grounded kneeling animation
            df = self._defusal
            df_act = None
            df_u = 0.0
            df_has_kit = False
            if df and int(df.get("act_p", -1)) == int(pid) and df.get("act_k") in ("plant", "defuse"):
                df_act = df["act_k"]
                df_u = float(df.get("act_u", 0.0))
                df_has_kit = int(pid) in (df.get("kit") or ())
                bpos_w = None
                byaw_w = m3.body_yaw
                if df_act == "defuse":
                    bx_m, bz_m = float(df.get("bx", 0.0)) * K, -float(df.get("by", 0.0)) * K
                    dx_b, dz_b = bx_m - at[0], bz_m - at[2]
                    if dx_b * dx_b + dz_b * dz_b > 1e-4:
                        m3.body_yaw = math.degrees(math.atan2(dx_b, dz_b)) % 360.0
                    bpos_w = (bx_m, 0.0, bz_m)
                    byaw_w = 24.0
                pose = _df3d.tpv_action_pose(
                    base, df_act, df_u, self._t_s,
                    hum=h, pos=at, yaw=m3.body_yaw,
                    bomb_pos=bpos_w, bomb_yaw=byaw_w, has_kit=df_has_kit,
                )

            m3.last_pose = pose
            rifle_in_hands = (k9_rel_p is None) and (df_act is None)
            places_l, _j_l, root_l = h.pose_world(pose, at, m3.body_yaw, rifle_on=rifle_in_hands)
            m3.last_places = places_l
            m3.last_root = root_l
            r.add_blob_shadow((at[0], 0.02, at[2]), 0.36, 0.32, 0.42, layer=1)
            joints = r.add_humanoid(h, pose, at, m3.body_yaw, rifle_on=rifle_in_hands,
                                    shadow=(1, -0.5))
            if df_act is not None:
                _df3d.draw_tpv_slung_weapon(r, places_l, root_l, draw_rig, look)
                if df_act == "plant":
                    _df3d.draw_tpv_planting_bomb(r, at, m3.body_yaw, df_u, self._t_s)
                elif df_act == "defuse" and df_has_kit:
                    _df3d.draw_tpv_defuse_tool(r, places_l, root_l)
            elif df and df.get("bs") == "carried" and int(df.get("bc", -1)) == int(pid):
                _df3d.draw_tpv_carried_bomb(r, places_l, root_l)
            if k9_rel_p is not None and df_act is None:
                rslot = next((pl for pl in places_l if pl[0] == 16), None)
                if rslot is not None:
                    fin = look.get("finish", {}).get("k9") if isinstance(look, dict) else None
                    bm, mm, ma, mg = mp3d.k9_split(fin)
                    _k9r.draw_k9_in_slot(r, bm, mm, ma, mg, rslot[2], rslot[3],
                                         root_l, k9_rel_p, dry=True)
            live_wounds = self._wounds.get(pid)
            if live_wounds:
                submit_body_wounds(r, places_l, root_l, live_wounds)
            if (ent[8] & P.F_INVULNERABLE) and not getattr(self, "aim_frozen", False):
                _add_floor_ring(r, at[0], at[2], 0.49, 0.56, (150, 210, 255),
                                n=18, y=0.025, emissive=True)
            mz = joints.get("muzzle") if joints else None
            m3.muzzle_pos = mz
            if is_local:
                self._local_muzzle = mz
            if muzzle > 0 and mz is not None:
                flashes.append({"pos": mz, "color": (255, 200, 126),
                                "intensity": 1.65, "range": 5.5})
                r.add_sprite(mz, _fx.glow((255, 214, 150), 0.24, tm,
                                          core=(255, 250, 236),
                                          intensity=1.25, max_px=22),
                             layer=_fx.FX_LAYER)
            tags.append(("live", pid, local_id, v, ent, at))
        return tags

    def _tag3d_screen(self, surface, state, pid, local_id, v, ent, head, foot):
        x, y = int(head[0]), int(head[1])
        col = color_for(pid, local_id)
        # Hide enemy nameplates when an active Smoke Canister blocks sightline
        if state != "dead" and pid != local_id and ent is not None:
            zones = (getattr(self, "_util_state", None) or {}).get("zones")
            if zones:
                my_t = self._teams.get(str(local_id), -1)
                en_t = self._teams.get(str(pid), -1)
                same_team = (my_t in (0, 1) and my_t == en_t)
                if not same_team and AR.smoke_blocks_segment(
                        zones, self._local_pos[0], self._local_pos[1], ent[2], ent[3]):
                    return
        if state == "dead":
            self._draw_name_tag(surface, x, int(foot[1]) - 6 + 31, pid, col, dimmed=True)
            self._draw_remote_respawn(surface, x, int(foot[1]) - 4, pid, col)
            return
        self._draw_name_tag(surface, x, y - 24 + 31, pid, col)
        bw = 28
        pygame.draw.rect(surface, (18, 18, 22), (x - bw // 2 - 1, y - 4, bw + 2, 6))
        fill = max(0, min(bw, int(bw * v.hp / 100.0)))
        hp_col = ((90, 230, 130) if v.hp > 50 else
                  (240, 200, 80) if v.hp > 25 else (235, 90, 80))
        pygame.draw.rect(surface, hp_col, (x - bw // 2, y - 3, fill, 4))

    # ── 3D fx & tracers ────────────────────────────────────────────────

    def _draw_fx3d(self, r, tm, use_gl):
        from cutscenes import m6fx3d as _fx
        now = self._t_s
        eye = self._last_eye
        fwd = self._last_fwd
        t_verts, t_faces = [], []
        z_near = 0.28
        for tr in self._tracers3d:
            if not tr[5]:
                # Anchor on the shot's first rendered frame using the current-
                # frame live muzzle (FP viewmodel or OTS/remote rig joint).
                pid = tr[4]
                live_mz = (self._local_muzzle if pid == self._local_id
                           else (self._m3[pid].muzzle_pos if pid in self._m3 else None))
                if live_mz is not None:
                    tr[1] = live_mz
                tr[5] = True
            t0, a, b, col = tr[0], tr[1], tr[2], tr[3]
            dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
            seg_sq = dx * dx + dy * dy + dz * dz
            if seg_sq < 1e-6:
                continue
            # Skip inverted point-blank streaks where the barrel tip is past the hit
            if tr[4] == self._local_id and (self.fp_mode or self._ots_close_hide):
                if dx * fwd[0] + dy * fwd[1] + dz * fwd[2] <= 0.05:
                    continue
            seg_len = math.sqrt(seg_sq)
            dur = _clamp(seg_len / 110.0, 0.036, 0.075)
            k = (max(0.0, now - t0) + 0.016) / dur
            head_u = min(1.0, k)
            tail_u = max(0.0, k - 0.34)
            if tail_u >= 1.0 or head_u <= tail_u:
                continue
            pa = (a[0] + dx * tail_u, a[1] + dy * tail_u, a[2] + dz * tail_u)
            pb = (a[0] + dx * head_u, a[1] + dy * head_u, a[2] + dz * head_u)
            # Clip against a safe camera near plane so near-pass remote shots
            # never blow up into screen-filling cones at z -> 0.
            za = (pa[0] - eye[0]) * fwd[0] + (pa[1] - eye[1]) * fwd[1] + (pa[2] - eye[2]) * fwd[2]
            zb = (pb[0] - eye[0]) * fwd[0] + (pb[1] - eye[1]) * fwd[1] + (pb[2] - eye[2]) * fwd[2]
            if za <= z_near and zb <= z_near:
                continue
            if za < z_near:
                t_c = (z_near - za) / (zb - za)
                pa = (pa[0] + (pb[0] - pa[0]) * t_c,
                      pa[1] + (pb[1] - pa[1]) * t_c,
                      pa[2] + (pb[2] - pa[2]) * t_c)
                za = z_near
            elif zb < z_near:
                t_c = (z_near - zb) / (za - zb)
                pb = (pb[0] + (pa[0] - pb[0]) * t_c,
                      pb[1] + (pa[1] - pb[1]) * t_c,
                      pb[2] + (pa[2] - pb[2]) * t_c)
                zb = z_near
            # True 3D camera-facing ribbon on layer 2 with per-endpoint depth-scaled
            # half-width (~3 px screen width at every range, never huge cones).
            mx, my, mz = (pa[0] + pb[0]) * 0.5, (pa[1] + pb[1]) * 0.5, (pa[2] + pb[2]) * 0.5
            vx, vy, vz = eye[0] - mx, eye[1] - my, eye[2] - mz
            sx, sy, sz = _cross((dx, dy, dz), (vx, vy, vz))
            sn = math.sqrt(sx * sx + sy * sy + sz * sz)
            if sn < 1e-5:
                sx, sy, sz = self._last_rgt
                sn = 1.0
            nx, ny, nz = sx / sn, sy / sn, sz / sn
            hwa = _clamp(za * 0.0018, 0.0006, 0.020)
            hwb = _clamp(zb * 0.0018, 0.0006, 0.020)
            i0 = len(t_verts)
            t_verts.extend((
                (pa[0] - nx * hwa, pa[1] - ny * hwa, pa[2] - nz * hwa),
                (pa[0] + nx * hwa, pa[1] + ny * hwa, pa[2] + nz * hwa),
                (pb[0] + nx * hwb, pb[1] + ny * hwb, pb[2] + nz * hwb),
                (pb[0] - nx * hwb, pb[1] - ny * hwb, pb[2] - nz * hwb),
            ))
            t_faces.append(((i0, i0 + 1, i0 + 2, i0 + 3), col, 2, True, None, True))
        if t_faces:
            r.add_dynamic(t_verts, t_faces)

        # GPU-native HDR blast flash & thermal fireball bloom halos (0 cpu_items)
        if self._explode_t >= 0.0 and self._explode_pos is not None:
            e_age_h = now - self._explode_t
            if 0.0 <= e_age_h < 3.4:
                bx, bz = self._explode_pos
                if e_age_h < 0.65:
                    fk = (1.0 - e_age_h / 0.65) ** 1.4
                    r.add_sprite((bx, 1.55 + 1.2 * e_age_h, bz),
                                 _fx.glow((255, 224, 148), 5.2 + 3.8 * e_age_h, tm,
                                          core=(255, 252, 236), intensity=3.2 * fk, max_px=380),
                                 layer=_fx.FX_LAYER)
                if e_age_h < 2.1:
                    mk = (1.0 - e_age_h / 2.1) ** 1.3
                    r.add_sprite((bx, 1.2 + 2.4 * e_age_h, bz),
                                 _fx.glow((255, 138, 42), 3.6 + 1.8 * e_age_h, tm,
                                          core=(255, 218, 124), intensity=2.1 * mk, max_px=340),
                                 layer=_fx.FX_LAYER)
                ck = max(0.0, 1.0 - e_age_h / 3.4)
                r.add_sprite((bx, 0.55, bz),
                             _fx.glow((255, 108, 28), 2.2, tm,
                                      core=(255, 186, 76), intensity=1.35 * ck, max_px=220),
                             layer=_fx.FX_LAYER)

        # 3D Tactical Utility: rigid-body grenades (baked molotov / RGD-S smoke /
        # Zarya-2 flash), burning fuel pools + multi-cluster fires, detonation
        # bursts & volumetric 3-tier smoke domes (100% GPU-native on GL).
        rows = [] if use_gl else None
        self._util_bursts3d = _util3d.draw_util_3d(
            r,
            getattr(self, "_util_state", None),
            getattr(self, "_util_bursts3d", None),
            now, tm, to3, use_gl, rows,
        )

        if use_gl:
            from engine3d.particles import PKIND_DUST, PKIND_SPARK
            for t0, p in self._sparks3d:
                age = now - t0
                if 0.0 <= age < 0.38:
                    u = age / 0.38
                    for i in range(6):
                        ang = i * 2.39996 + t0 * 13.0
                        vx = math.cos(ang) * 2.2
                        vy = 1.2 + (i % 3) * 0.6 - 9.8 * age
                        vz = math.sin(ang) * 2.2
                        rows.append((p[0] + vx * age, max(0.02, p[1] + vy * age),
                                     p[2] + vz * age, vx, vy, vz,
                                     1.0, 0.80, 0.46, 1.0 - u, 0.05,
                                     float(PKIND_SPARK), u, float(i)))
            for t0, p, kind in self._impacts3d:
                age = now - t0
                if 0.0 <= age < 0.44:
                    u = age / 0.44
                    c = (0.64, 0.09, 0.09) if kind == "blood" else (0.62, 0.62, 0.64)
                    for i in range(5):
                        ang = i * 1.256 + t0 * 7.0
                        sp = 0.8 + (i % 2) * 0.5
                        rows.append((p[0] + math.cos(ang) * sp * age,
                                     max(0.02, p[1] + 0.5 * age),
                                     p[2] + math.sin(ang) * sp * age,
                                     0.0, 0.2, 0.0, c[0], c[1], c[2],
                                     (1.0 - u) * 0.68, 0.11 + 0.20 * u,
                                     float(PKIND_DUST), u, float(i)))
            # 190-particle GPU storm: shock-dust skirt, mushroom smoke, core flames & sparks
            if self._explode_t >= 0.0 and self._explode_pos is not None:
                e_age = now - self._explode_t
                if 0.0 <= e_age < 3.6:
                    bx, bz = self._explode_pos
                    u_e = e_age / 3.6
                    # 1) Ground shock-dust skirt rolling radially outward (36 clouds)
                    if e_age < 2.4:
                        du = e_age / 2.4
                        for i in range(36):
                            ang = i * (math.tau / 36.0) + 0.12 * (i % 3)
                            spd = (9.5 + (i % 4) * 2.2) * (1.0 - 0.55 * du)
                            dist_r = 0.8 + spd * e_age * (1.0 - 0.22 * du)
                            py_d = 0.35 + (0.9 + 0.45 * (i % 3)) * du
                            al = (1.0 - du) ** 1.2 * 0.78
                            rows.append((
                                bx + math.cos(ang) * dist_r, py_d, bz + math.sin(ang) * dist_r,
                                math.cos(ang) * 2.0, 0.6, math.sin(ang) * 2.0,
                                0.52, 0.46, 0.40, al, 0.65 + 1.55 * du,
                                float(PKIND_DUST), du, float(i),
                            ))
                    # 2) Blazing HDR core flame puffs boiling upward (40 puffs, 0..1.5 s)
                    if e_age < 1.5:
                        fu = e_age / 1.5
                        for i in range(40):
                            ang = i * 2.39996 + 0.4
                            r_f = (0.35 + (i % 5) * 0.45) * (0.6 + 1.4 * fu)
                            py_f = 0.4 + (2.4 + (i % 6) * 0.85) * (fu ** 0.75)
                            al = (1.0 - fu) ** 1.1 * 0.92
                            rows.append((
                                bx + math.cos(ang) * r_f, py_f, bz + math.sin(ang) * r_f,
                                0.0, 2.2, 0.0,
                                1.45, max(0.28, 0.95 - 0.65 * fu), max(0.08, 0.36 - 0.30 * fu),
                                al, 0.75 + 1.45 * fu,
                                float(PKIND_DUST), fu, float(100 + i),
                            ))
                    # 3) Towering mushroom & column smoke clouds (48 clouds, 0.15..3.6 s)
                    if e_age > 0.12:
                        su = (e_age - 0.12) / 3.48
                        for i in range(48):
                            ang = i * 2.39996 + 1.2
                            is_cap = (i % 3 != 0)
                            r_s = ((0.7 + (i % 6) * 0.55) * (0.65 + 1.5 * su)
                                   if is_cap else (0.3 + (i % 4) * 0.32) * (0.8 + 0.6 * su))
                            py_s = ((2.4 + (i % 5) * 0.95) * _ease(min(1.0, su / 0.45)) + 3.4 * su
                                    if is_cap else 0.7 + (i % 8) * 0.62 * (0.6 + 0.8 * su))
                            al = max(0.0, (1.0 - max(0.0, (su - 0.35) / 0.65)) * 0.84)
                            warm = max(0.0, 1.0 - su * 2.2) * (0.8 if not is_cap else 0.4)
                            rows.append((
                                bx + math.cos(ang) * r_s, py_s, bz + math.sin(ang) * r_s,
                                0.0, 1.4, 0.0,
                                0.18 + 0.72 * warm, 0.17 + 0.34 * warm, 0.16 + 0.08 * warm,
                                al, 0.95 + 1.85 * su,
                                float(PKIND_DUST), su, float(200 + i),
                            ))
                    # 4) High-velocity incandescent spark streaks with floor bounce (68 sparks)
                    for i in range(68):
                        ang = i * 2.39996 + 0.5
                        spd = 4.5 + (i % 8) * 1.65
                        vy0 = 4.2 + (i % 6) * 1.75
                        life_s = 1.05 + (i % 5) * 0.28
                        if e_age >= life_s:
                            continue
                        fade_p = max(0.0, 1.0 - e_age / life_s)
                        px_p = bx + math.cos(ang) * spd * e_age
                        pz_p = bz + math.sin(ang) * spd * e_age
                        py_p = max(0.04, 0.35 + vy0 * e_age - 4.9 * e_age * e_age)
                        rows.append((
                            px_p, py_p, pz_p,
                            math.cos(ang) * spd, vy0 - 9.8 * e_age, math.sin(ang) * spd,
                            1.85, 1.18, 0.38, fade_p, 0.11,
                            float(PKIND_SPARK), u_e, float(300 + i),
                        ))
            if rows:
                import numpy as np
                r.add_particles(np.asarray(rows, dtype=np.float32))
        else:
            for t0, p in self._sparks3d:
                r.add_sprite(p, _fx.sparks(7, (now - t0) * 1000.0, n=8,
                                           speed_m=2.0, dur_ms=380),
                             layer=_fx.FX_LAYER)
            for t0, p, kind in self._impacts3d:
                col = (164, 24, 22) if kind == "blood" else (164, 164, 170)
                r.add_sprite(p, _fx.dust_motes(int((now - t0) * 1000.0),
                                               seed=int(t0 * 97), count=8,
                                               spread_m=(0.35, 0.35), col=col),
                             layer=_fx.FX_LAYER)

    # ── 3D HUD overlay (center crosshair, hit X, damage arcs, view pill) ─

    def _draw_3d_hud(self, surface, local_dead, lobby):
        from missions.m6 import hud3d as _hud3d
        if local_dead and not lobby:
            body_me = self._corpses.get(self._local_id)
            d_age = (body_me.age_s if isinstance(body_me, DeathBody3D)
                     else self._corpse_age.get(self._local_id, 0) / 60.0)
            sw, sh = surface.get_size()
            if self._death_vig is None or self._death_vig.get_size() != (sw, sh):
                vig = pygame.Surface((sw, sh), pygame.SRCALPHA)
                for i in range(10):
                    inset = i * 16
                    a_ring = int((10 - i) * 14)
                    pygame.draw.rect(
                        vig, (118, 8, 12, a_ring),
                        (inset, inset, max(1, sw - inset * 2), max(1, sh - inset * 2)),
                        16,
                    )
                self._death_vig = vig
            flash_red = bool(getattr(STATE, "flash_reduction", False))
            vig_a = int((110 if flash_red else 195) * _ease(min(1.0, d_age / 0.22)))
            if vig_a > 4:
                self._death_vig.set_alpha(vig_a)
                surface.blit(self._death_vig, (0, 0))
            if not flash_red and d_age < 0.32:
                flash_a = int(110 * (1.0 - d_age / 0.32) ** 2)
                if flash_a > 2:
                    fl = pygame.Surface((sw, sh), pygame.SRCALPHA)
                    fl.fill((176, 14, 16, flash_a))
                    surface.blit(fl, (0, 0))
        # Bomb detonation concussion screen flash & warm amber blast wash
        if self._explode_t >= 0.0 and not lobby:
            e_age = self._t_s - self._explode_t
            if 0.0 <= e_age < 1.55:
                sw, sh = surface.get_size()
                if self._blast_flash_surf is None or self._blast_flash_surf.get_size() != (sw, sh):
                    self._blast_flash_surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
                flash_red = bool(getattr(STATE, "flash_reduction", False))
                dk = self._blast_dist_k
                if e_age < 0.55:
                    u = e_age / 0.55
                    peak_a = 72.0 if flash_red else 210.0
                    a = int(peak_a * dk * ((1.0 - u) ** 1.85))
                    rgb = (255, int(244 - 88 * u), int(214 - 160 * u))
                else:
                    u = (e_age - 0.55) / 1.00
                    peak_a = 24.0 if flash_red else 64.0
                    a = int(peak_a * dk * ((1.0 - u) ** 1.6))
                    rgb = (255, 132, 42)
                if a > 2:
                    self._blast_flash_surf.fill((rgb[0], rgb[1], rgb[2], min(240, a)))
                    surface.blit(self._blast_flash_surf, (0, 0))
        # (postmatch is resolved in _draw3d; this helper only sees the view
        # attribute MatchScreen pushes, so read it from there.)
        if not local_dead and not lobby \
                and not getattr(self, "postmatch_active", False):
            # Hide outer hip crosshair lines in FP ADS so every weapon's iron
            # sights / K-9 holo reticle carry the aim cleanly (hit X stays active).
            hide_lines = (self._sniper_scoped
                          or self._fpv._defusal_action is not None
                          or (self.fp_mode
                          and self.ads > 0.82 and self.wall_k < 0.08
                          and not self._local_reloading
                          and not self._local_swapping))
            base_gap = 12 if self._local_rig == "shotgun" else 7
            gap = max(3, int(base_gap * (1.0 - 0.52 * self.ads)
                             + 4.0 * self._recoil_gap))
            _hud3d.crosshair(
                surface, gap,
                reload_frac=self._local_reload_prog if self._local_reloading else 0.0,
                hit_age=self._hit_age,
                hit_kind=self._hit_kind,
                tight=self.ads > 0.5,
                lines=not hide_lines,
            )
            if self._obstructed_screen is not None and not self.fp_mode:
                ox, oy = int(self._obstructed_screen[0]), int(self._obstructed_screen[1])
                col = (242, 168, 68)
                pygame.draw.circle(surface, (0, 0, 0), (ox + 1, oy + 1), 6, 1)
                pygame.draw.circle(surface, col, (ox, oy), 6, 1)
                for sx, sy in ((-1, -1), (1, -1)):
                    pygame.draw.line(surface, (0, 0, 0),
                                     (ox + sx * 3 + 1, oy + sy * 3 + 1),
                                     (ox - sx * 3 + 1, oy - sy * 3 + 1), 1)
                    pygame.draw.line(surface, col,
                                     (ox + sx * 3, oy + sy * 3),
                                     (ox - sx * 3, oy - sy * 3), 1)
            _hud3d.damage_arcs(surface, self._dmg_marks, self._t_s, life=0.90)

            sw, sh = surface.get_size()
            _fpv.draw_view_pill(surface, self.fp_mode, x_right=20, y_bottom=132)
            cache = getattr(self, "_hud_cache", None)
            if cache is None:
                cache = self._hud_cache = {}

            # Floor weapon pickup/swap prompt (suppressed while planting/defusing)
            if self._near_drop_name and self._fpv._defusal_action is None:
                ptxt = "PRESS [E] TO SWAP / PICK UP %s" % self._near_drop_name
                ps = font_terminal_small.render(ptxt, True, (248, 206, 118))
                pr = pygame.Rect(sw // 2 - ps.get_width() // 2 - 12, sh // 2 + 124,
                                 ps.get_width() + 24, 24)
                bg = pygame.Surface(pr.size, pygame.SRCALPHA)
                bg.fill((10, 12, 16, 212))
                surface.blit(bg, pr.topleft)
                pygame.draw.rect(surface, (235, 168, 70), pr, 1)
                surface.blit(ps, (pr.x + 12, pr.y + 4))

            if self._hint_t > 0.0:
                hints = cache.get("hints")
                if hints is None:
                    hints = cache["hints"] = (
                        font_terminal_small.render(
                            "RMB ADS  ·  C GUN BUTT  ·  V VIEW  ·  R RELOAD  ·  G DROP  ·  E USE  ·  TAB BOARD",
                            True, (164, 174, 186)),
                    )
                alpha = int(255 * _clamp(self._hint_t / 1.5, 0.0, 1.0))
                # Single bottom-center line, clear of both corner HUD cards.
                for surf_h in hints:
                    surf_h.set_alpha(alpha)
                    surface.blit(surf_h, (sw // 2 - surf_h.get_width() // 2, sh - 24))

    def _draw_feel(self, surface):
        """In direct 3D, center crosshair owns hit-confirm; floaters project
        only in 2D fallback mode (3D damage arcs & hit-X replace world text)."""
        if not mp3d.enabled():
            super()._draw_feel(surface)


_mix = td.mix


def _scale(col, k):
    return tuple(max(0, min(255, int(c * k))) for c in col)


def _tile_col(col, ci, ri):
    h = (ci * 73856093) ^ (ri * 19349663)
    k = 1.0 + (h % 9 - 4) * 0.011
    lean = ((h >> 5) % 5 - 2) * 0.006
    return (col[0] * k * (1.0 + lean), col[1] * k, col[2] * k * (1.0 - lean))


def _bulb(lx, ly, px, py):
    mx, _, mz = to3(lx, ly)
    ox, _, oz = to3(px, py)
    n = math.hypot(ox - mx, oz - mz) or 1.0
    return (mx + (ox - mx) / n * 0.14, LAMP_Y - 0.05, mz + (oz - mz) / n * 0.14)
