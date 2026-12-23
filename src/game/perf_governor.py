"""Shared hitch-free frame-time governor for 2.5D & 3D scenes.

Adjusts GL post-FX intensity (SSR, SSAO, bloom) and active sub-viewport scale
inside pre-allocated FBOs (0 ms resize cost, zero GPU reallocation or static
re-bake) so frames hold 60 fps and never drop below 45 fps under load.

Disabled automatically whenever ``ACA_FREEZE=1`` (golden/parity/smoke gates),
``ACA_PERF_GOV=0``, or an explicit ``ACA_M6_RES`` scale is pinned.
"""
from __future__ import annotations

import os
import sys
import time

# Tier 0 = full authored quality; steps down gently when sustained > 15.8 ms
# and aggressively above 21.0 ms (~47 fps) to preserve a 45+ fps floor.
TIERS = (
    {"scale": 1.00, "post_q": 3, "bloom": 3, "ssr": 12, "ssao": 12, "vol": 16, "aa": 1, "cam_fx": 1, "lights": 8, "pools": 8, "rain": 1.00, "particles": 1.00, "shadows": 2},
    {"scale": 1.00, "post_q": 2, "bloom": 3, "ssr": 0,  "ssao": 6,  "vol": 0,  "aa": 1, "cam_fx": 1, "lights": 8, "pools": 8, "rain": 1.00, "particles": 1.00, "shadows": 2},
    {"scale": 0.88, "post_q": 2, "bloom": 2, "ssr": 0,  "ssao": 0,  "vol": 0,  "aa": 0, "cam_fx": 0, "lights": 8, "pools": 6, "rain": 0.72, "particles": 0.85, "shadows": 1},
    {"scale": 0.75, "post_q": 1, "bloom": 1, "ssr": 0,  "ssao": 0,  "vol": 0,  "aa": 0, "cam_fx": 0, "lights": 6, "pools": 4, "rain": 0.58, "particles": 0.70, "shadows": 1},
    {"scale": 0.62, "post_q": 1, "bloom": 0, "ssr": 0,  "ssao": 0,  "vol": 0,  "aa": 0, "cam_fx": 0, "lights": 4, "pools": 4, "rain": 0.45, "particles": 0.55, "shadows": 0},
    {"scale": 0.52, "post_q": 1, "bloom": 0, "ssr": 0,  "ssao": 0,  "vol": 0,  "aa": 0, "cam_fx": 0, "lights": 4, "pools": 2, "rain": 0.40, "particles": 0.45, "shadows": 0},
)

# Mobile-specific DRS tiers (relative to mobile's hardware-bucketed FBO cap;
# floor clamps to MOBILE_MIN_WIDTH=224 px). All heavy desktop post-FX are
# already 0 on mobile, so every step reclaims GPU fillrate, fragment lights,
# and readback. Tiers 5-6 give budget/low-end phones extra headroom before
# opt-in Performance Mode (2.5D -> 2D fallback) ever triggers.
MOBILE_TIERS = (
    {"scale": 1.00, "post_q": 0, "bloom": 0, "ssr": 0, "ssao": 0, "vol": 0, "aa": 0, "cam_fx": 0, "lights": 8, "pools": 8, "rain": 0.80, "particles": 0.75, "shadows": 0},
    {"scale": 0.88, "post_q": 0, "bloom": 0, "ssr": 0, "ssao": 0, "vol": 0, "aa": 0, "cam_fx": 0, "lights": 6, "pools": 6, "rain": 0.65, "particles": 0.60, "shadows": 0},
    {"scale": 0.78, "post_q": 0, "bloom": 0, "ssr": 0, "ssao": 0, "vol": 0, "aa": 0, "cam_fx": 0, "lights": 5, "pools": 4, "rain": 0.50, "particles": 0.45, "shadows": 0},
    {"scale": 0.68, "post_q": 0, "bloom": 0, "ssr": 0, "ssao": 0, "vol": 0, "aa": 0, "cam_fx": 0, "lights": 4, "pools": 4, "rain": 0.35, "particles": 0.35, "shadows": 0},
    {"scale": 0.60, "post_q": 0, "bloom": 0, "ssr": 0, "ssao": 0, "vol": 0, "aa": 0, "cam_fx": 0, "lights": 4, "pools": 2, "rain": 0.20, "particles": 0.25, "shadows": 0},
    {"scale": 0.52, "post_q": 0, "bloom": 0, "ssr": 0, "ssao": 0, "vol": 0, "aa": 0, "cam_fx": 0, "lights": 3, "pools": 2, "rain": 0.15, "particles": 0.20, "shadows": 0},
    {"scale": 0.45, "post_q": 0, "bloom": 0, "ssr": 0, "ssao": 0, "vol": 0, "aa": 0, "cam_fx": 0, "lights": 2, "pools": 1, "rain": 0.10, "particles": 0.15, "shadows": 0},
)

# Mobile quality presets (Settings -> VIDEO -> Graphics Quality):
# 0=AUTO (boot-probed starting tier + live DRS), 1=LOW (pinned T4),
# 2=MEDIUM (pinned T2), 3=HIGH (pinned T0).
MOBILE_QUALITY_PINNED_TIER = {1: 4, 2: 2, 3: 0}

DOWN_EMA_MS = 17.8
PANIC_EMA_MS = 21.2
UP_EMA_MS = 13.8
DOWN_FRAMES = 12
UP_FRAMES = 90
UP_COOLDOWN_S = 3.0
STALL_MS = 200.0

# Mobile reacts in ~5 frames (~85 ms) and holds downgraded tiers for 60 s
# so thermal throttling never causes up/down resolution flapping.
MOBILE_DOWN_EMA_MS = 16.5
MOBILE_PANIC_EMA_MS = 19.5
MOBILE_UP_EMA_MS = 12.5
MOBILE_DOWN_FRAMES = 5
MOBILE_UP_FRAMES = 150
MOBILE_UP_COOLDOWN_S = 4.0
MOBILE_THERMAL_HOLDDOWN_S = 60.0
MOBILE_MIN_WIDTH = 224
MOBILE_FLOOR_BREACH_MS = 21.5
MOBILE_FLOOR_BREACH_FRAMES = 45


def mobile_active() -> bool:
    """True on Android or when ``ACA_MOBILE_3D_FAST=1`` is forced."""
    env = os.environ.get("ACA_MOBILE_3D_FAST", "").strip().lower()
    if env in ("0", "false", "off"):
        return False
    if env in ("1", "true", "on"):
        return True
    return bool(
        sys.platform == "android"
        or os.environ.get("ANDROID_ARGUMENT")
        or os.environ.get("ANDROID_PRIVATE")
        or os.environ.get("P4A_BOOTSTRAP")
    )


def _mobile_quality_preset() -> int:
    try:
        from core.user_settings import SETTINGS
        return max(0, min(3, int(getattr(SETTINGS, "mobile_quality", 0))))
    except Exception:
        return 0


def _mobile_fps_cap() -> int:
    try:
        from core.user_settings import SETTINGS
        return 30 if int(getattr(SETTINGS, "mobile_fps_cap", 60)) <= 30 else 60
    except Exception:
        return 60


def _mobile_res_scale() -> float:
    try:
        from core.user_settings import SETTINGS
        pct = max(50, min(100, int(getattr(SETTINGS, "mobile_res_scale", 100))))
        return pct / 100.0
    except Exception:
        return 1.0


def _mobile_perf_mode() -> bool:
    env = os.environ.get("ACA_MOBILE_PERF_MODE", "").strip().lower()
    if env in ("1", "true", "on"):
        return True
    if env in ("0", "false", "off"):
        return False
    try:
        from core.user_settings import SETTINGS
        return bool(getattr(SETTINGS, "mobile_perf_mode", False))
    except Exception:
        return False


def _mobile_holddown_s() -> float:
    raw = os.environ.get("ACA_MOBILE_HOLDDOWN_S", "").strip()
    if raw:
        try:
            return max(0.0, float(raw))
        except ValueError:
            pass
    return MOBILE_THERMAL_HOLDDOWN_S


def _record_tier_event(scene: str, old_tier: int, new_tier: int, reason: str, ema_ms: float | None) -> None:
    if old_tier == new_tier:
        return
    try:
        from mobile import diagnostics as _diag
        _diag.record_tier_change(scene, old_tier, new_tier, reason, ema_ms)
    except Exception:
        pass


def _is_topdown_scene(scene: str | None) -> bool:
    """True when ``scene`` is a 2.5D top-down view that has a crisp Native 2D fallback."""
    if not scene:
        return False
    if scene.endswith("_td3d"):
        return True
    if scene in ("GAME", "WALK"):
        try:
            from game import topdown3d as _td  # lazy: keep perf_governor lightweight
            return _td.active_cam() is not None
        except Exception:
            return False
    return False


class PerfGovernor:
    """Rolling EWMA performance controller shared by M6, 2.5D, and 3D cutscenes."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.tier = 0
        self._boot_probed = False
        self.ema = None
        self._last_t = None
        self._scene = None
        self._slow_streak = 0
        self._fast_streak = 0
        self._floor_breach_streak = 0
        self._last_up_t = -1e9
        self._last_down_t = -1e9
        self._host_active = False
        self._subscene = None

    def _ensure_boot_tier(self) -> None:
        """Probe hardware once on mobile boot so weak phones start at the right tier."""
        if self._boot_probed or not mobile_active():
            return
        self._boot_probed = True
        preset = _mobile_quality_preset()
        if preset in MOBILE_QUALITY_PINNED_TIER:
            self.tier = MOBILE_QUALITY_PINNED_TIER[preset]
            return
        try:
            from mobile.platform import is_android, recommended_mobile_tier
            # Only auto-bump starting tier on real Android or when hardware env
            # probes are explicitly provided (keeps desktop/headless tests predictable).
            if (
                is_android()
                or os.environ.get("ACA_RAM_MB", "").strip()
                or os.environ.get("ACA_GL_RENDERER", "").strip()
            ):
                self.tier = max(0, min(len(MOBILE_TIERS) - 1, int(recommended_mobile_tier())))
        except Exception:
            pass

    def sync_quality_preset(self) -> None:
        """Apply Settings -> VIDEO -> Graphics Quality immediately."""
        if not mobile_active():
            return
        preset = _mobile_quality_preset()
        if preset in MOBILE_QUALITY_PINNED_TIER:
            self.tier = MOBILE_QUALITY_PINNED_TIER[preset]
            self._boot_probed = True
        else:
            self._boot_probed = False
            self._ensure_boot_tier()

    @staticmethod
    def enabled() -> bool:
        if os.environ.get("ACA_FREEZE", "") == "1":
            return False
        if os.environ.get("ACA_PERF_GOV", "1") == "0":
            return False
        if os.environ.get("ACA_M6_RES", "").strip():
            return False
        return True

    def _tiers(self) -> tuple[dict, ...]:
        return MOBILE_TIERS if mobile_active() else TIERS

    def spec(self) -> dict:
        tiers = self._tiers()
        if not self.enabled():
            return tiers[0]
        if mobile_active():
            self._ensure_boot_tier()
            preset = _mobile_quality_preset()
            if preset in MOBILE_QUALITY_PINNED_TIER:
                self.tier = MOBILE_QUALITY_PINNED_TIER[preset]
        return tiers[min(self.tier, len(tiers) - 1)]

    def begin_frame(self) -> None:
        """Mark the start of a host-loop frame so sub-scene calls tag rather than double-count."""
        self._host_active = True
        self._subscene = None

    def end_frame(self, fallback_scene: str, dt_ms: float, now: float | None = None) -> int:
        """Commit a single host-loop observation using true unslept work duration."""
        scene = self._subscene or fallback_scene
        self._host_active = False
        self._subscene = None
        return self.observe(scene, now=now, dt_ms=dt_ms)

    def observe(self, scene: str, now: float | None = None, dt_ms: float | None = None) -> int:
        """Record one presented frame and update the active quality tier."""
        if not self.enabled():
            self.tier = 0
            return 0
        if self._host_active and dt_ms is None:
            self._subscene = scene
            return self.tier
        if self._scene != scene:
            self._scene = scene
            self._last_t = None
            self._slow_streak = 0
            self._fast_streak = 0
            self._floor_breach_streak = 0
        if dt_ms is None:
            t_now = time.perf_counter() if now is None else float(now)
            prev = self._last_t
            self._last_t = t_now
            if prev is None:
                return self.tier
            dt_ms = (t_now - prev) * 1000.0
        else:
            t_now = time.perf_counter() if now is None else float(now)

        if dt_ms <= 0.0 or dt_ms > STALL_MS:
            return self.tier

        is_mob = mobile_active()
        tiers = MOBILE_TIERS if is_mob else TIERS
        max_tier = len(tiers) - 1
        if is_mob:
            self._ensure_boot_tier()
        if self.tier > max_tier:
            self.tier = max_tier

        if is_mob:
            alpha = 0.22
            if _mobile_fps_cap() <= 30:
                down_ms = 30.0
                panic_ms = 35.0
                up_ms = 22.0
                floor_breach_ms = 36.0
            else:
                down_ms = MOBILE_DOWN_EMA_MS
                panic_ms = MOBILE_PANIC_EMA_MS
                up_ms = MOBILE_UP_EMA_MS
                floor_breach_ms = MOBILE_FLOOR_BREACH_MS
            down_frames = MOBILE_DOWN_FRAMES
            up_frames = MOBILE_UP_FRAMES
            up_cd = MOBILE_UP_COOLDOWN_S
            holddown_s = _mobile_holddown_s()
        else:
            alpha = 0.15
            down_ms = DOWN_EMA_MS
            panic_ms = PANIC_EMA_MS
            up_ms = UP_EMA_MS
            floor_breach_ms = MOBILE_FLOOR_BREACH_MS
            down_frames = DOWN_FRAMES
            up_frames = UP_FRAMES
            up_cd = UP_COOLDOWN_S
            holddown_s = 0.0

        self.ema = dt_ms if self.ema is None else (self.ema * (1.0 - alpha) + dt_ms * alpha)

        # Manual mobile quality presets (LOW / MEDIUM / HIGH) pin the tier.
        if is_mob:
            preset = _mobile_quality_preset()
            if preset in MOBILE_QUALITY_PINNED_TIER:
                pinned = MOBILE_QUALITY_PINNED_TIER[preset]
                if self.tier != pinned:
                    old = self.tier
                    self.tier = pinned
                    _record_tier_event(scene, old, self.tier, "preset", self.ema)
                self._slow_streak = 0
                self._fast_streak = 0
                self._floor_breach_streak = 0
                return self.tier

        if dt_ms > panic_ms and self.ema > panic_ms and self.tier < max_tier:
            self._slow_streak += 2
            self._fast_streak = 0
            if self._slow_streak >= down_frames:
                old = self.tier
                self.tier = min(max_tier, self.tier + 2)
                self._slow_streak = 0
                self._last_up_t = t_now
                self._last_down_t = t_now
                if is_mob:
                    _record_tier_event(scene, old, self.tier, "panic", self.ema)
        elif dt_ms > down_ms and self.ema > down_ms and self.tier < max_tier:
            self._slow_streak += 1
            self._fast_streak = 0
            if self._slow_streak >= down_frames:
                old = self.tier
                self.tier += 1
                self._slow_streak = 0
                self._last_up_t = t_now
                self._last_down_t = t_now
                if is_mob:
                    _record_tier_event(scene, old, self.tier, "down", self.ema)
        elif self.ema < up_ms and self.tier > 0:
            self._slow_streak = 0
            self._fast_streak += 1
            if (
                self._fast_streak >= up_frames
                and (t_now - self._last_up_t) >= up_cd
                and (t_now - self._last_down_t) >= holddown_s
            ):
                old = self.tier
                self.tier -= 1
                self._fast_streak = 0
                self._last_up_t = t_now
                if is_mob:
                    _record_tier_event(scene, old, self.tier, "up", self.ema)
        else:
            self._slow_streak = max(0, self._slow_streak - 1)
            self._fast_streak = max(0, self._fast_streak - 1)

        # Opt-in Performance Mode: allow 2.5D -> 2D fallback only when explicitly enabled
        # by the player (default OFF keeps 2.5D active at the lowest DRS tier).
        if is_mob and self.tier >= max_tier and _mobile_perf_mode() and _is_topdown_scene(scene):
            if dt_ms > floor_breach_ms and self.ema > floor_breach_ms:
                self._floor_breach_streak += 1
                if self._floor_breach_streak >= MOBILE_FLOOR_BREACH_FRAMES:
                    self._floor_breach_streak = 0
                    try:
                        from game import topdown3d as _td
                        if _td.fallback_to_2d_for_perf():
                            _record_tier_event(scene, self.tier, self.tier, "fallback_2d", self.ema)
                    except Exception:
                        pass
            else:
                self._floor_breach_streak = max(0, self._floor_breach_streak - 1)
        else:
            self._floor_breach_streak = 0

        return self.tier

    def apply(self, renderer, *, resize: bool = True) -> dict:
        """Apply current tier caps to a GLRenderer / SoftwareRenderer without reallocation."""
        s = self.spec()
        if getattr(renderer, "backend", "") == "gl":
            if getattr(renderer, "_mobile_fast", False):
                if resize:
                    set_scale = getattr(renderer, "set_active_scale", None)
                    if set_scale is not None:
                        tex_w = int(getattr(renderer, "_tex_w", 0) or getattr(renderer, "w", 0) or MOBILE_MIN_WIDTH)
                        min_scale = min(1.0, float(MOBILE_MIN_WIDTH) / float(max(1, tex_w)))
                        want_scale = float(s["scale"]) * _mobile_res_scale()
                        set_scale(max(want_scale, min_scale))
                renderer.post_quality_cap = 0
                renderer.bloom_cap = 0
                renderer.ssr_cap = 0
                renderer.ssao_taps_cap = 0
                renderer.vol_cap = 0
                renderer.aa_cap = 0
                renderer.cam_fx_cap = 0
                renderer.shadow_cap = 0
                renderer._mobile_light_cap = int(s.get("lights", 8))
                renderer._mobile_pool_cap = int(s.get("pools", 8))
                return s
            if resize:
                set_scale = getattr(renderer, "set_active_scale", None)
                if set_scale is not None:
                    set_scale(s["scale"])
            renderer.post_quality_cap = s["post_q"]
            renderer.bloom_cap = s["bloom"]
            renderer.ssr_cap = s["ssr"]
            renderer.ssao_taps_cap = s["ssao"]
            renderer.vol_cap = s["vol"]
            renderer.aa_cap = s["aa"]
            renderer.cam_fx_cap = s.get("cam_fx", 1)
            renderer.shadow_cap = s.get("shadows", 2)
        return s


_GOVERNOR = PerfGovernor()


def governor() -> PerfGovernor:
    return _GOVERNOR


def begin_frame() -> None:
    _GOVERNOR.begin_frame()


def end_frame(fallback_scene: str, dt_ms: float, now: float | None = None) -> int:
    return _GOVERNOR.end_frame(fallback_scene, dt_ms, now=now)


def observe(scene: str, now: float | None = None, dt_ms: float | None = None) -> int:
    return _GOVERNOR.observe(scene, now=now, dt_ms=dt_ms)


def apply(renderer, *, resize: bool = True) -> dict:
    return _GOVERNOR.apply(renderer, resize=resize)


def rain_density() -> float:
    return float(_GOVERNOR.spec()["rain"])


def particle_density() -> float:
    return float(_GOVERNOR.spec().get("particles", 1.0))


def light_cap(default: int) -> int:
    return min(int(default), int(_GOVERNOR.spec()["lights"]))


def pool_cap(default: int) -> int:
    return min(int(default), int(_GOVERNOR.spec().get("pools", default)))


def current_tier() -> int:
    return _GOVERNOR.tier if _GOVERNOR.enabled() else 0


def reset() -> None:
    _GOVERNOR.reset()
