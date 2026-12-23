"""Platform detection and Android runtime paths.

PC is always the default unless running inside an Android runtime
(python-for-android / SDL2) or explicitly launched in Mobile Preview mode
via ``--mobile`` / ``--android`` or ``ACA_PLATFORM=mobile|android``.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

_MOBILE_FLAGS = frozenset({"--mobile", "--android"})
_MOBILE_ENV_VALUES = frozenset({"mobile", "android"})

# Modern Android phone landscape aspect ratio (19.5:9) for PC preview windows.
PREVIEW_ASPECT = 19.5 / 9.0
PREVIEW_MIN_W = 1280
PREVIEW_MIN_H = 700

# Logical display height for hardware GPU-scaled Android presentation (matches
# core.config.HEIGHT so 10:7 fit is a 1:1 blit with zero CPU scaling, while
# SDL2's OpenGL ES renderer upscales to native 1080p/1440p on the GPU).
ANDROID_LOGICAL_H = 700
ANDROID_MIN_ASPECT = 10.0 / 7.0
ANDROID_MAX_ASPECT = 2.5

# Mobile-exclusive single-player campaign survivability boost (+75% health).
MOBILE_HP_SCALE = 1.75


def scale_campaign_hp(base_hp: int | float) -> int:
    """Scale campaign player/vehicle HP & heal amounts by +75% on mobile only.

    Desktop PC always returns the exact integer ``base_hp`` untouched.
    Multiplayer PvP never calls this so cross-platform HP stays fair (100 HP).
    """
    val = float(base_hp)
    if is_mobile():
        return max(1, int(round(val * MOBILE_HP_SCALE)))
    return int(round(val))


def apply_mobile_strings() -> int:
    """Overlay touch-friendly strings onto ``engine.text.table()`` on mobile only.

    Keeps ``src/engine/`` completely free of ``mobile`` imports and leaves
    desktop PC strings 100% untouched. Returns number of overlaid keys.
    """
    if not is_mobile():
        return 0
    try:
        import json
        from engine.text import table as _str_table

        p = Path(__file__).resolve().parents[1] / "game" / "content" / "strings" / "mobile_en.json"
        if not p.is_file():
            return 0
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return 0
        tbl = _str_table()
        for k, v in data.items():
            tbl[str(k)] = str(v)
        return len(data)
    except Exception:
        return 0


def android_display_size(phys_w: int, phys_h: int) -> tuple[int, int]:
    """Compute an aspect-matched landscape logical display size for Android.

    Always normalizes to landscape (handles pre-rotation portrait boot metrics)
    and clamps extreme aspect ratios so ``pygame.FULLSCREEN | pygame.SCALED``
    fills the phone screen cleanly without oversized CPU framebuffers.
    """
    if phys_w <= 0 or phys_h <= 0:
        return (1516, ANDROID_LOGICAL_H)
    lw = max(int(phys_w), int(phys_h))
    lh = min(int(phys_w), int(phys_h))
    aspect = max(ANDROID_MIN_ASPECT, min(ANDROID_MAX_ASPECT, lw / float(max(1, lh))))
    logical_w = max(1000, int(round(ANDROID_LOGICAL_H * aspect)) // 2 * 2)
    return (logical_w, ANDROID_LOGICAL_H)


def is_android() -> bool:
    """True when running inside a real Android runtime (p4a / SDL2)."""
    if sys.platform == "android":
        return True
    env = os.environ
    return bool(
        env.get("ANDROID_ARGUMENT")
        or env.get("ANDROID_PRIVATE")
        or env.get("P4A_BOOTSTRAP")
    )


def is_mobile_preview() -> bool:
    """True when simulating Android on desktop PC (--mobile / ACA_PLATFORM=mobile)."""
    if is_android():
        return False
    if any(arg in _MOBILE_FLAGS for arg in sys.argv[1:]):
        return True
    plat = os.environ.get("ACA_PLATFORM", "").strip().lower()
    return plat in _MOBILE_ENV_VALUES


def is_mobile() -> bool:
    """True on real Android OR desktop Android Preview mode."""
    return is_android() or is_mobile_preview()


def platform_name() -> str:
    """Return ``'android'``, ``'mobile_preview'``, or ``'pc'``."""
    if is_android():
        return "android"
    if is_mobile_preview():
        return "mobile_preview"
    return "pc"


_RAM_MB_CACHE: list[int | None] = []
_MODEL_CACHE: list[str] = []

RAM_BUCKET_ULTRA_LOW_MB = 2560
RAM_BUCKET_LOW_MB = 4600
RAM_BUCKET_MID_MB = 6656


def device_ram_mb() -> int | None:
    """Total system RAM in MiB on Android/Linux (via ``/proc/meminfo``), else None."""
    env = os.environ.get("ACA_RAM_MB", "").strip()
    if env:
        try:
            return max(256, int(env))
        except ValueError:
            pass
    if _RAM_MB_CACHE:
        return _RAM_MB_CACHE[0]
    ram_mb = None
    if is_android() or sys.platform.startswith("linux"):
        try:
            with open("/proc/meminfo", "r", encoding="ascii", errors="ignore") as fh:
                for line in fh:
                    if line.startswith("MemTotal:"):
                        parts = line.split()
                        if len(parts) >= 2:
                            ram_mb = max(256, int(parts[1]) // 1024)
                        break
        except OSError:
            ram_mb = None
    _RAM_MB_CACHE.append(ram_mb)
    return ram_mb


def ram_bucket() -> str:
    """Classify device RAM into 4 buckets (accounting for kernel carveout).

    Returns ``'ultra_low'`` (<= 2560 MiB / 2-3 GB), ``'low'`` (<= 4600 MiB / 3-4 GB),
    ``'mid'`` (<= 6656 MiB / 6 GB), ``'high'`` (> 6656 MiB / 8+ GB), or ``'unknown'``.
    """
    mb = device_ram_mb()
    if mb is None:
        return "unknown"
    if mb <= RAM_BUCKET_ULTRA_LOW_MB:
        return "ultra_low"
    if mb <= RAM_BUCKET_LOW_MB:
        return "low"
    if mb <= RAM_BUCKET_MID_MB:
        return "mid"
    return "high"


def is_low_ram() -> bool:
    """True on 2-4 GB (<= 4600 MiB) Android devices or when ``ACA_LOW_RAM=1``."""
    env = os.environ.get("ACA_LOW_RAM", "").strip().lower()
    if env in ("1", "true", "on"):
        return True
    if env in ("0", "false", "off"):
        return False
    if not is_android():
        return False
    return ram_bucket() in ("ultra_low", "low")


def cpu_cores() -> int:
    """Logical CPU core count (overridable via ``ACA_CPU_CORES`` for tests)."""
    env = os.environ.get("ACA_CPU_CORES", "").strip()
    if env:
        try:
            return max(1, int(env))
        except ValueError:
            pass
    return max(1, int(os.cpu_count() or 4))


def device_model() -> str:
    """Best-effort device model string (cached; overridable via ``ACA_DEVICE_MODEL``)."""
    env = os.environ.get("ACA_DEVICE_MODEL", "").strip()
    if env:
        return env
    if _MODEL_CACHE:
        return _MODEL_CACHE[0]
    model = ""
    if is_android():
        try:
            import subprocess
            mfg = subprocess.check_output(
                ["getprop", "ro.product.manufacturer"], timeout=0.5, text=True
            ).strip()
            mod = subprocess.check_output(
                ["getprop", "ro.product.model"], timeout=0.5, text=True
            ).strip()
            if mfg and mod:
                model = mod if mod.lower().startswith(mfg.lower()) else f"{mfg} {mod}"
            else:
                model = mod or mfg
        except Exception:
            model = ""
    if not model:
        try:
            import platform as _plat
            model = _plat.machine() or sys.platform
        except Exception:
            model = sys.platform
    _MODEL_CACHE.append(model)
    return model


def classify_gpu(renderer: str | None) -> str:
    """Classify a GL_RENDERER string into ``'high'``, ``'mid'``, ``'low'``, ``'software'``, or ``'unknown'``."""
    if not renderer:
        return "unknown"
    r = str(renderer).strip().lower()
    if not r:
        return "unknown"
    if any(tok in r for tok in ("software", "llvmpipe", "swiftshader", "softpipe")):
        return "software"
    import re
    # Qualcomm Adreno: 3xx/4xx/5xx/610-619 = low, 620-699 = mid, 700+ = high.
    m = re.search(r"adreno[^\d]*(\d{3})", r)
    if m:
        num = int(m.group(1))
        if num >= 700:
            return "high"
        if num >= 620:
            return "mid"
        return "low"
    # ARM Immortalis / Samsung Xclipse = high.
    if "immortalis" in r or "xclipse" in r:
        return "high"
    # ARM Mali: Valhall high (G710/G715/G720/G615), mid (G68/G72/G76/G77/G78/G610),
    # entry/legacy low (G57/G52/G51/G31/T-series/4xx).
    if "mali" in r:
        if any(tok in r for tok in ("g710", "g715", "g720", "g615", "g925")):
            return "high"
        if any(tok in r for tok in ("g68", "g72", "g76", "g77", "g78", "g610")):
            return "mid"
        return "low"
    if "powervr" in r or "rogue" in r or "videocore" in r:
        return "low"
    if any(tok in r for tok in ("nvidia", "geforce", "rtx", "gtx", "radeon", "apple", "intel")):
        return "high"
    return "unknown"


def recommended_mobile_tier(profile: dict | None = None) -> int:
    """Return initial ``MOBILE_TIERS`` index (0..3) from hardware capabilities.

    Calibrated around 2019+ budget Android phones (e.g. Oukitel WP50:
    4 GB RAM + Mali-G57 MC2 -> Tier 2) so weak phones start smooth instead
    of janking down from Tier 0.
    """
    prof = profile if profile is not None else device_profile()
    rb = prof.get("ram_bucket", "unknown")
    gc = prof.get("gpu_class", "unknown")
    cores = int(prof.get("cpu_cores", 4) or 4)
    if rb == "ultra_low" or gc == "software" or (gc == "low" and cores <= 4):
        return 3
    if rb == "low" or gc == "low":
        return 2
    if rb == "mid" or gc == "mid":
        return 1
    if rb == "high" and gc in ("high", "unknown"):
        return 0
    return 1


def mobile_cap_width(profile: dict | None = None, *, apply_user_scale: bool = True) -> int:
    """Target mobile 3D FBO width cap (480 / 416 / 360) scaled by user slider."""
    prof = profile if profile is not None else device_profile()
    rb = prof.get("ram_bucket", "unknown")
    gc = prof.get("gpu_class", "unknown")
    if rb == "ultra_low" or gc == "software":
        cap = 360
    elif rb == "low" or gc == "low" or is_low_ram():
        cap = 416
    else:
        cap = 480
    if apply_user_scale:
        try:
            from core.user_settings import SETTINGS
            pct = max(50, min(100, int(getattr(SETTINGS, "mobile_res_scale", 100))))
            if pct < 100:
                cap = max(224, (int(round(cap * (pct / 100.0))) // 2) * 2)
        except Exception:
            pass
    return cap


def device_profile(gl_renderer: str | None = None) -> dict:
    """Snapshot hardware capabilities once for boot tiering and diagnostics."""
    renderer = gl_renderer
    if renderer is None:
        renderer = os.environ.get("ACA_GL_RENDERER", "").strip()
    if not renderer:
        try:
            from engine3d import gl as _gl
            if getattr(_gl, "_CTX", None) is not None:
                renderer = str(_gl.gl_info().get("renderer", "") or "")
        except Exception:
            renderer = ""
    rb = ram_bucket()
    gc = classify_gpu(renderer)
    cores = cpu_cores()
    prof = {
        "platform": platform_name(),
        "model": device_model(),
        "ram_mb": device_ram_mb(),
        "ram_bucket": rb,
        "cpu_cores": cores,
        "gl_renderer": renderer or "",
        "gpu_class": gc,
    }
    prof["recommended_tier"] = recommended_mobile_tier(prof)
    prof["cap_width"] = mobile_cap_width(prof, apply_user_scale=False)
    return prof


_TEXT_INPUT_ACTIVE = False
_MULTICAST_LOCK = None
_MULTICAST_LOCK_REFS = 0


def set_text_input(active: bool) -> None:
    """Show or hide the Android virtual keyboard cleanly (no-op on desktop PC)."""
    global _TEXT_INPUT_ACTIVE
    if not is_android():
        return
    want = bool(active)
    if want == _TEXT_INPUT_ACTIVE:
        return
    try:
        import pygame
        (pygame.key.start_text_input if want else pygame.key.stop_text_input)()
        _TEXT_INPUT_ACTIVE = want
    except Exception:
        pass


def acquire_multicast_lock(tag: str = "acaristan_lan") -> bool:
    """Acquire Android ``WifiManager.MulticastLock`` for LAN UDP discovery.

    Many Android Wi-Fi drivers drop incoming UDP broadcast/multicast packets
    (ports 27018/27019) unless this lock is held. Ref-counted so scanner and
    broadcaster can overlap safely; no-op returning False on PC/preview.
    """
    global _MULTICAST_LOCK, _MULTICAST_LOCK_REFS
    if not is_android():
        return False
    _MULTICAST_LOCK_REFS += 1
    if _MULTICAST_LOCK is not None:
        try:
            if not _MULTICAST_LOCK.isHeld():
                _MULTICAST_LOCK.acquire()
            return True
        except Exception:
            pass
    try:
        from jnius import autoclass  # type: ignore[import-not-found]
    except Exception:
        _MULTICAST_LOCK_REFS = max(0, _MULTICAST_LOCK_REFS - 1)
        return False
    try:
        activity = None
        for cls_name in ("org.kivy.android.PythonActivity", "org.libsdl.app.SDLActivity"):
            try:
                cls = autoclass(cls_name)
                activity = getattr(cls, "mActivity", None) or getattr(cls, "mSingleton", None)
                if activity is not None:
                    break
            except Exception:
                continue
        if activity is None:
            _MULTICAST_LOCK_REFS = max(0, _MULTICAST_LOCK_REFS - 1)
            return False
        context_cls = autoclass("android.content.Context")
        wifi = activity.getSystemService(context_cls.WIFI_SERVICE)
        if wifi is None:
            _MULTICAST_LOCK_REFS = max(0, _MULTICAST_LOCK_REFS - 1)
            return False
        lock = wifi.createMulticastLock(str(tag or "acaristan_lan"))
        lock.setReferenceCounted(False)
        lock.acquire()
        _MULTICAST_LOCK = lock
        return True
    except Exception:
        _MULTICAST_LOCK_REFS = max(0, _MULTICAST_LOCK_REFS - 1)
        return False


def release_multicast_lock() -> None:
    """Release one reference to the Android ``WifiManager.MulticastLock``."""
    global _MULTICAST_LOCK, _MULTICAST_LOCK_REFS
    if not is_android():
        return
    if _MULTICAST_LOCK_REFS <= 0:
        return
    _MULTICAST_LOCK_REFS -= 1
    if _MULTICAST_LOCK_REFS > 0:
        return
    lock = _MULTICAST_LOCK
    _MULTICAST_LOCK = None
    if lock is not None:
        try:
            if lock.isHeld():
                lock.release()
        except Exception:
            pass


def data_dir(repo_root: Path | str) -> Path:
    """Return writable user-data directory for saves, settings and profiles.

    On PC and Mobile Preview this stays at ``repo_root`` so existing PC files
    work identically. On real Android it resolves to ``ANDROID_PRIVATE/user_data``.
    """
    if is_android():
        base = os.environ.get("ANDROID_PRIVATE") or os.environ.get("HOME")
        if base:
            target = Path(base) / "user_data"
            try:
                target.mkdir(parents=True, exist_ok=True)
                return target
            except OSError:
                pass
    return Path(repo_root)


def preview_window_size(desktop_w: int, desktop_h: int) -> tuple[int, int]:
    """Compute a comfortable 19.5:9 Android landscape preview window for desktop.

    Targets height >= 700 when the desktop allows so the 1000x700 canvas is
    never downscaled with nearest-neighbour aliasing.
    """
    if desktop_w <= 0 or desktop_h <= 0:
        return (1516, 700)
    max_w = int(desktop_w * 0.90)
    max_h = int(desktop_h * 0.84)
    target_h = min(max_h, max(PREVIEW_MIN_H, int(desktop_h * 0.72)))
    w = int(round(target_h * PREVIEW_ASPECT))
    h = target_h
    if w > max_w:
        w = max_w
        h = max(360, int(round(w / PREVIEW_ASPECT)))
    return (int(w), int(h))
