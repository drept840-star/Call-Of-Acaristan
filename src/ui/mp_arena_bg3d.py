"""Live 3D arena flythrough backdrop, 3D map thumbnails & operator turntable.

Isolated from ``cutscenes/m6world3d`` and ``missions/arena`` imports so
``tools/check_boundaries.py`` stays clean: all arena set building and lighting
delegate through ``ui/arena_set3d.py``.
"""
import math
import os
import traceback

import pygame

from core import appearance
from core.state import STATE
from engine.core import now_ms as _now_ms
from ui import arena_set3d as _set3d
from ui import mp3d

_ERR_ONCE = set()
_GL_BG_SIZE = (600, 420)
_SW_BG_SIZE = (320, 224)
_THUMB_RENDER_SIZE = (180, 70)
_CROSSFADE_S = 0.38


def _log_once(tag):
    if tag not in _ERR_ONCE:
        _ERR_ONCE.add(tag)
        traceback.print_exc()


def _reduced():
    return (
        bool(getattr(STATE, "reduced_motion", False))
        or os.environ.get("ACA_FREEZE", "").strip() == "1"
    )


def _fly_camera(map_name, t_s):
    """Ground-level cinematic dolly rails along verified open hero lanes.

    Stays at eye/shoulder height (1.9..2.5 m) with a 44..48 deg cinematic lens
    so every theatre frames streets, landmarks, vehicles, and lighting rather
    than orbiting above roofs and wall caps.
    """
    # Smoothly eased 0..1 dolly travel that lingers gently at both ends
    u = 0.5 - 0.5 * math.cos(t_s * 0.17)
    breathe = math.sin(t_s * 0.42)

    if map_name == "yard":
        # Border Rail: open west track apron (cols 11..14, rows 14..16)
        # looking NNE past the glowing burn barrel into Signal House & boxcars.
        ex = 18.2 + 4.4 * u
        ez = -24.8 + 1.4 * u
        ey = 1.95 + 0.28 * u + 0.08 * breathe
        tx = 25.8 + 3.2 * (1.0 - u)
        tz = -13.2 + 1.6 * u
        return (ex, ey, ez), (tx, 1.85, tz), 46.0

    if map_name == "crossfire":
        # Route 12: east highway approach (cols 29.5..31, rows 8..11.5)
        # looking west past the wrecked sedan straight through the toll gantry.
        ex = 46.8 - 2.2 * u
        ez = -13.6 - 4.4 * u
        ey = 2.15 + 0.24 * u + 0.07 * breathe
        tx = 27.4
        tz = -15.3 + 0.8 * (u - 0.5)
        return (ex, ey, ez), (tx, 2.35, tz), 45.0

    if map_name == "foundry":
        # Print Works: rain-slick East Curfew Avenue (cols 29..31, rows 8..10.5)
        # looking SW past the parked sedan & glowing barrel toward Press Hall.
        ex = 47.4 + 1.8 * u
        ez = -13.0 - 3.8 * u
        ey = 2.00 + 0.25 * u + 0.08 * breathe
        tx = 34.4 + 1.6 * u
        tz = -20.8 - 1.2 * (1.0 - u)
        return (ex, ey, ez), (tx, 1.70, tz), 46.0

    if map_name == "fallow":
        # Fallow Yard: open SW paddock pulled slightly west so the burn barrel
        # sits cleanly in the midground instead of looming over the foreground.
        ex = 12.2 + 3.6 * u
        ez = -27.2 - 1.4 * u
        ey = 2.25 + 0.26 * u + 0.08 * breathe
        tx = 26.2 + 1.8 * (1.0 - u)
        tz = -16.8 - 1.4 * u
        return (ex, ey, ez), (tx, 1.80, tz), 45.0

    if map_name == "north_customs":
        # North Customs: snowy south-west mid apron looking ENE past burn barrel
        # toward Central Checkpoint Guardhouse and Site B rail siding.
        ex = 19.6 + 3.4 * u
        ez = -37.2 + 1.6 * u
        ey = 2.20 + 0.25 * u + 0.07 * breathe
        tx = 42.0 - 2.0 * u
        tz = -26.5
        return (ex, ey, ez), (tx, 1.85, tz), 46.0

    if map_name == "press_house":
        # Press House: rain-slicked SE Loading Yard looking NNW past KRAP van &
        # burn barrel toward Site B and the Marble Atrium colonnade.
        ex = 71.5 - 3.6 * u
        ez = -40.2 + 1.8 * u
        ey = 2.20 + 0.24 * u + 0.07 * breathe
        tx = 66.0 - 5.0 * u
        tz = -22.0
        return (ex, ey, ez), (tx, 1.85, tz), 46.0

    # Marble Hall: unobstructed east nave colonnade (col 16.5..17.6, rows 4.9..6.7),
    # clear of the central pillar (cols 13..15) and below the 3.64 m chandeliers.
    ex = 26.4 + 1.5 * u
    ez = -7.8 - 2.6 * u
    ey = 2.05 + 0.22 * u + 0.06 * breathe
    tx = 26.4 - 0.8 * u
    tz = -28.5
    return (ex, ey, ez), (tx, 1.85, tz), 48.0


def _thumb_camera(map_name):
    """Matching ground-level hero still per map for the 3D map cards."""
    if map_name == "yard":
        return (19.6, 2.05, -24.4), (27.4, 1.85, -12.8), 46.0
    if map_name == "crossfire":
        return (45.8, 2.25, -15.6), (27.4, 2.35, -15.3), 45.0
    if map_name == "foundry":
        return (48.2, 2.10, -14.8), (35.2, 1.70, -21.2), 46.0
    if map_name == "fallow":
        return (13.8, 2.30, -27.8), (26.8, 1.80, -17.4), 45.0
    if map_name == "north_customs":
        return (21.2, 2.30, -36.4), (41.0, 1.85, -26.5), 46.0
    if map_name == "press_house":
        return (69.8, 2.30, -39.4), (63.5, 1.85, -22.0), 46.0
    return (27.2, 2.15, -8.8), (26.0, 1.85, -28.5), 48.0


def _desaturate(surf, dim=0.58):
    """Cool noir desaturation for idle 3D map thumbnails."""
    out = surf.copy()
    try:
        import numpy as np
        arr = pygame.surfarray.pixels3d(out)
        lum = (
            arr[:, :, 0].astype(np.float32) * 0.299
            + arr[:, :, 1].astype(np.float32) * 0.587
            + arr[:, :, 2].astype(np.float32) * 0.114
        )
        # Keep 22% hue whisper shifted slightly cool so dark cards stay legible
        r = (arr[:, :, 0].astype(np.float32) * 0.22 + lum * 0.78) * (dim * 0.96)
        g = (arr[:, :, 1].astype(np.float32) * 0.22 + lum * 0.78) * (dim * 1.00)
        b = (arr[:, :, 2].astype(np.float32) * 0.24 + lum * 0.76) * (dim * 1.08)
        arr[:, :, 0] = np.clip(r, 0, 255).astype(np.uint8)
        arr[:, :, 1] = np.clip(g, 0, 255).astype(np.uint8)
        arr[:, :, 2] = np.clip(b, 0, 255).astype(np.uint8)
        del arr
    except Exception:
        veil = pygame.Surface(out.get_size(), pygame.SRCALPHA)
        veil.fill((12, 16, 22, 128))
        out.blit(veil, (0, 0))
    return out


class _ArenaFlythrough3D(object):
    """Owns the isolated 3D renderer for the live map flythrough + thumbnails."""

    def __init__(self):
        self.r = None
        self.buf = None
        self.is_gl = False
        self.failed = False
        self.gen = 0
        self.baked_map = None
        self.rigs = {}
        self.active_map = None
        self.prev_snap = None
        self.fade_u = 1.0
        self.last_ms = -1
        self.last_sw_ms = -1
        self.sw_frame = None
        self.last_out = None
        self.overlay_cache = {}
        self.thumbs = {}         # (map_name, size) -> (lit_surf, idle_surf)
        self.thumb_r = None
        self.thumb_buf = None
        self.thumb_gen = 0
        self.thumb_budget_frame = -1

    def _rig(self, map_name):
        key = (map_name or "yard").lower()
        rig = self.rigs.get(key)
        if rig is None:
            rig = _set3d.make_preview_rig(key)
            self.rigs[key] = rig
        return rig

    def _ensure(self):
        if self.r is not None:
            return self.r, self.buf
        from engine3d import Renderer
        from game.render3d_bridge import render_scale_3d
        sc = max(0.65, min(1.0, float(render_scale_3d())))
        w = max(320, int(_GL_BG_SIZE[0] * sc) // 2 * 2)
        h = max(224, int(_GL_BG_SIZE[1] * sc) // 2 * 2)
        r = Renderer(w, h, fog=(20, 28, 42), fog_start=28.0, fog_end=135.0)
        is_gl = hasattr(r, "flush_to")
        if not is_gl:
            r.resize(_SW_BG_SIZE[0], _SW_BG_SIZE[1])
        buf = pygame.Surface((r.w, r.h))
        self.r, self.buf, self.is_gl = r, buf, is_gl
        return r, buf

    def _bake(self, r, map_name):
        rig = self._rig(map_name)
        if self.baked_map == rig.map_name:
            return rig
        if r.objs:
            r.objs.clear()
            inv = getattr(r, "invalidate_static", None)
            if inv:
                inv()
        self.gen += 1
        _set3d.bake_static_preview(r, rig, ("mp_fly3d", rig.map_name, self.gen))
        self.baked_map = rig.map_name
        return rig

    def _vignette_and_grain(self, size):
        s = self.overlay_cache.get(size)
        if s is not None:
            return s
        w, h = size
        ov = pygame.Surface((w, h), pygame.SRCALPHA)
        # Atmospheric dark radial-stepped vignette keeping text razor-sharp
        for i, a in enumerate((88, 54, 28, 14, 6)):
            pad = i * 24
            pygame.draw.rect(ov, (4, 6, 10, a), (pad, pad, w - 2 * pad, h - 2 * pad), 24)
        # Subtle scanlines
        for y in range(0, h, 3):
            pygame.draw.line(ov, (0, 0, 0, 22), (0, y), (w, y))
        # Subtle static film grain speckle (deterministic, zero per-frame alloc)
        seed = 0x51F15E
        for _ in range(950):
            seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
            gx = seed % w
            seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
            gy = seed % h
            v = 235 if (seed & 1) else 10
            ov.set_at((gx, gy), (v, v, v, 14))
        self.overlay_cache[size] = ov
        return ov

    def draw_backdrop(self, surface, map_name):
        """Render the live 3D map flythrough full-bleed onto ``surface``."""
        if self.failed or not mp3d.enabled():
            return False
        try:
            r, buf = self._ensure()
            now = _now_ms()
            dt = 0.0 if self.last_ms < 0 else min(0.06, max(0.0, (now - self.last_ms) / 1000.0))
            self.last_ms = now
            reduced = _reduced()

            key = (map_name or "yard").lower()
            if self.active_map is not None and self.active_map != key:
                if self.last_out is not None and not reduced:
                    self.prev_snap = self.last_out.copy()
                    self.fade_u = 0.0
                else:
                    self.prev_snap = None
                    self.fade_u = 1.0
            self.active_map = key
            if self.fade_u < 1.0:
                self.fade_u = min(1.0, self.fade_u + (dt / _CROSSFADE_S if dt > 0.0 else 1.0))

            rig = self._bake(r, key)
            t_ms = 0 if reduced else int(now)
            t_s = t_ms * 0.001

            # Throttle software rendering to ~12 Hz to stay snappy on CPU-only PCs
            out_size = surface.get_size()
            if (not self.is_gl and self.sw_frame is not None
                    and self.sw_frame.get_size() == out_size
                    and self.fade_u >= 1.0
                    and (reduced or (t_ms - self.last_sw_ms) < 85)):
                surface.blit(self.sw_frame, (0, 0))
                return True

            eye, tgt, fov = _fly_camera(rig.map_name, t_s)
            th = rig.theme
            from engine3d import Light
            r.light = Light(
                direction=(-0.48, 0.78, 0.40),
                ambient=th["ambient"],
                diffuse=th["diffuse"],
                sky=th["sky_fill"],
                tint=th["key"],
            )
            r.fog = th["fog"]
            r.fog_start = th["fog_start"] * 0.82
            r.fog_end = th["fog_end"] * 0.85
            lights, pools = _set3d.preview_lights_and_pools(rig, eye, t_ms)
            r.set_lights(lights, cap=12)
            r.set_pools(pools, cap=12)
            r.set_camera(eye, tgt, fov, roll=0.0)
            _set3d.paint_preview_sky(r, buf, th, t_ms)
            r.begin()
            if hasattr(r, "wetness"):
                r.wetness = th.get("wetness", 0.25)
            if hasattr(r, "marble_refl"):
                r.marble_refl = th.get("marble_refl", 0.0)
            r.add_static()
            _set3d.draw_weather(r, rig, t_ms, eye)

            # Render into a slightly softer buffer -> gentle DoF softness when scaled up
            fast_2d = (
                os.environ.get("ACA_FAST_2D", "").strip() == "1"
                or bool(getattr(r, "_mobile_fast", False))
            )
            scale_fn = pygame.transform.scale if fast_2d else pygame.transform.smoothscale
            if self.is_gl and hasattr(r, "flush_to"):
                if self.last_out is None or self.last_out.get_size() != (r.w, r.h):
                    self.last_out = pygame.Surface((r.w, r.h))
                post = {
                    "bloom": 0.34,
                    "bloom_knee": 0.74,
                    "gamma": 0.94,
                    "vignette": 0.32,
                    "vig_mode": 2,
                    "grain": 0.06 if (not reduced and not fast_2d) else 0.0,
                    "grain_seed": (t_ms // 45) & 0xFFFF,
                    "hdr_rolloff": True,
                }
                r.flush_to(self.last_out, post=post)
                scale_fn(self.last_out, out_size, surface)
            else:
                r.flush(buf)
                scaled = scale_fn(buf, out_size)
                self.last_out = scaled.copy()
                self.sw_frame = scaled
                self.last_sw_ms = t_ms
                surface.blit(scaled, (0, 0))

            if self.prev_snap is not None and self.fade_u < 1.0:
                u = self.fade_u
                eased = u * u * (3.0 - 2.0 * u)
                alpha = max(0, min(255, int(255 * (1.0 - eased))))
                if alpha > 0:
                    snap = (self.prev_snap if self.prev_snap.get_size() == out_size
                            else scale_fn(self.prev_snap, out_size))
                    snap.set_alpha(alpha)
                    surface.blit(snap, (0, 0))
                else:
                    self.prev_snap = None

            # Atmospheric DoF dark wash + vignette + scanline/grain
            if fast_2d:
                from core.config import draw_vignette as _draw_vig
                _draw_vig(surface)
            else:
                surface.blit(self._vignette_and_grain(out_size), (0, 0))
            return True
        except Exception:
            _log_once("arena_bg3d")
            self.failed = True
            return False

    def map_thumbnail(self, map_name, size, lit=True):
        """Return a cached 3D establishing thumbnail ``(lit or idle)``, or None."""
        if self.failed or not mp3d.enabled():
            return None
        key = ((map_name or "yard").lower(), (int(size[0]), int(size[1])))
        pair = self.thumbs.get(key)
        if pair is not None:
            return pair[0] if lit else pair[1]

        # Build at most one new 3D map thumbnail per frame to prevent hitching
        frame_bucket = int(_now_ms() // 16)
        if self.thumb_budget_frame == frame_bucket:
            return None
        self.thumb_budget_frame = frame_bucket

        try:
            from engine3d import Light, Renderer
            if self.thumb_r is None:
                tw, th_px = _THUMB_RENDER_SIZE
                self.thumb_r = Renderer(tw, th_px, fog=(20, 28, 42),
                                        fog_start=26.0, fog_end=130.0)
                self.thumb_buf = pygame.Surface((tw, th_px))
            tr, tbuf = self.thumb_r, self.thumb_buf
            rig = self._rig(key[0])
            if tr.objs:
                tr.objs.clear()
                inv = getattr(tr, "invalidate_static", None)
                if inv:
                    inv()
            self.thumb_gen += 1
            _set3d.bake_static_preview(tr, rig, ("mp_thumb3d", rig.map_name, self.thumb_gen))

            eye, tgt, fov = _thumb_camera(rig.map_name)
            th = rig.theme
            tr.light = Light(
                direction=(-0.48, 0.78, 0.40),
                ambient=min(0.55, th["ambient"] + 0.08),
                diffuse=th["diffuse"],
                sky=th["sky_fill"],
                tint=th["key"],
            )
            tr.fog = th["fog"]
            tr.fog_start = th["fog_start"] * 0.85
            tr.fog_end = th["fog_end"] * 0.88
            lights, pools = _set3d.preview_lights_and_pools(rig, eye, 0)
            tr.set_lights(lights, cap=10)
            tr.set_pools(pools, cap=8)
            tr.set_camera(eye, tgt, fov, roll=0.0)
            _set3d.paint_preview_sky(tr, tbuf, th, 0)
            tr.begin()
            tr.add_static()
            if hasattr(tr, "flush_to"):
                out = pygame.Surface(tbuf.get_size())
                tr.flush_to(out, post={"bloom": 0.24, "bloom_knee": 0.78, "gamma": 0.96})
            else:
                tr.flush(tbuf)
                out = tbuf.copy()

            lit_surf = pygame.transform.smoothscale(out, key[1])
            idle_surf = _desaturate(lit_surf)
            self.thumbs[key] = (lit_surf, idle_surf)
            return lit_surf if lit else idle_surf
        except Exception:
            _log_once("thumb3d_" + key[0])
            return None


class _OperatorTurntable3D(object):
    """Isolated 3D renderer for the rotating operator deployment preview."""

    def __init__(self):
        self.r = None
        self.is_gl = False
        self.failed = False
        self.cache_surf = None
        self.cache_key = None
        self.last_ms = -1

    def render(self, look, rig, size):
        if self.failed or not mp3d.enabled():
            return None
        w, h = int(size[0]), int(size[1])
        look = appearance.normalize(look)
        reduced = _reduced()
        now = _now_ms()
        # 18 Hz on GL, static crisp 3/4 pose on software or reduced_motion
        step_ms = 55 if (self.is_gl and not reduced) else 240
        t_bucket = 0 if reduced else int(now // step_ms)
        lkey = (appearance.key_of(look), rig, w, h, t_bucket if (self.is_gl and not reduced) else 0)
        if self.cache_surf is not None and self.cache_key == lkey:
            return self.cache_surf

        try:
            from engine3d import Light, POSES, Renderer
            if self.r is None:
                self.r = Renderer(w, h, fog=(10, 12, 16), fog_start=40.0, fog_end=120.0)
                self.is_gl = hasattr(self.r, "flush_to")
            elif (self.r.w, self.r.h) != (w, h):
                self.r.resize(w, h)
            r = self.r
            t_s = 0.0 if reduced else (now * 0.001)
            # Humanoid forward is +Z; camera sits at +Z looking toward origin,
            # so yaw ~ +16 deg turns him front-3/4 toward the viewer with rifle visible.
            yaw = 18.0 if (reduced or not self.is_gl) else (16.0 + math.sin(t_s * 0.65) * 24.0)

            r.light = Light(
                direction=(-0.45, 0.72, 0.62),
                ambient=0.46,
                diffuse=0.78,
                sky=0.24,
                tint=(1.0, 0.97, 0.92),
            )
            r.set_lights([
                {"pos": (1.5, 1.9, 2.5), "color": (255, 194, 114), "intensity": 1.05, "range": 5.5},
                {"pos": (-1.6, 1.6, -1.0), "color": (118, 186, 236), "intensity": 0.85, "range": 5.5},
            ], cap=4)
            r.set_camera((0.0, 1.24, 4.15), (0.0, 0.92, 0.0), 34.0)
            r.begin()

            hum = mp3d.hum(look, rig)
            pose = mp3d.held(hum, dict(POSES["stand"]), rig, "ready")
            if not reduced:
                pose["spine"] = pose.get("spine", 0.0) + 0.9 * math.sin(t_s * 1.5)
                pose["head_y"] = pose.get("head_y", 0.0) + 5.5 * math.sin(t_s * 0.55)
            r.add_blob_shadow((0.0, 0.0, 0.0), 0.42, 0.42, strength=0.42)
            r.add_humanoid(hum, pose, (0.0, 0.0, 0.0), yaw, rifle_on=True)

            out = pygame.Surface((w, h), pygame.SRCALPHA)
            out.fill((0, 0, 0, 0))
            r.flush(out)
            self.cache_surf = out
            self.cache_key = lkey
            self.last_ms = now
            return out
        except Exception:
            _log_once("op_turntable3d")
            self.failed = True
            return None


_FLY = _ArenaFlythrough3D()
_TURN = _OperatorTurntable3D()


def draw_backdrop(surface, map_name):
    """Draw the live 3D flythrough for ``map_name`` onto ``surface``."""
    return _FLY.draw_backdrop(surface, map_name)


def map_thumbnail(map_name, size=(112, 42), lit=True):
    """Cached 3D establishing shot thumbnail for ``map_name``."""
    return _FLY.map_thumbnail(map_name, size, lit=lit)


def operator_turntable(look, rig="os12", size=(136, 152)):
    """Cached rotating 3D preview of the player's equipped operator."""
    return _TURN.render(look, rig, size)
