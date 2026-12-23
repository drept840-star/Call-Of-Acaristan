"""Runtime frame-stability helpers: OS scheduling + spike-free GC control.

Addresses two main sources of >20 ms frame spikes across 2D, 2.5D and 3D scenes:

1. Windows scheduling & timer resolution:
   - ``winmm.timeBeginPeriod(1)`` raises the OS sleep timer from 15.625 ms to
     1 ms so ``Pacer.wait()`` does not overshoot the 16.67 ms deadline.
   - ``SetProcessInformation(ProcessPowerThrottling)`` disables Windows 11
     EcoQoS so light 2D frames are not demoted onto throttled efficiency cores.
   - ``SetPriorityClass(ABOVE_NORMAL_PRIORITY_CLASS)`` reduces preemption by
     background processes (opt out with ``ACA_NO_PRIO=1``).

2. Python cyclic GC pauses:
   - ``gc.freeze()`` after startup moves permanent modules, fonts, sprites and
     asset tables out of cyclic GC tracking (cuts Gen-2 sweeps from ~20-75 ms
     to <1 ms).
   - Automatic mid-frame GC is replaced by headroom-gated Gen-0 sweeps during
     gameplay and Gen-1/2 sweeps on safe state transitions (opt out with
     ``ACA_GC_AUTO=1``).
"""
from __future__ import annotations

import atexit
import gc
import os
import sys

__all__ = [
    "tune_os_scheduling",
    "freeze_and_tune_gc",
    "gc_tick",
    "gc_on_transition",
    "trim_mobile_memory",
    "restore_runtime",
]

_OS_TUNED = False
_TIMER_ACTIVE = False
_WINMM = None

_GC_MANAGED = False
_GC_FRAMES_SINCE_GEN0 = 0
_GC_TRANSITIONS = 0

# Gameplay states where a >1 ms GC pause would be visible.
_ACTIVE_GAMEPLAY_STATES = frozenset({"GAME", "WALK", "CUTSCENE", "MULTIPLAYER"})


def tune_os_scheduling() -> None:
    """Apply Windows 1 ms timer resolution, EcoQoS opt-out and priority boost."""
    global _OS_TUNED, _TIMER_ACTIVE, _WINMM
    if _OS_TUNED or sys.platform != "win32":
        return
    _OS_TUNED = True

    try:
        import ctypes

        # 1. 1 ms timer resolution for accurate frame pacing sleeps.
        try:
            winmm = ctypes.WinDLL("winmm")
            if winmm.timeBeginPeriod(1) == 0:
                _WINMM = winmm
                _TIMER_ACTIVE = True
                atexit.register(_release_timer)
        except Exception:
            pass

        k32 = ctypes.WinDLL("kernel32")
        hproc = k32.GetCurrentProcess()

        # 2. Disable Windows 11 EcoQoS / ProcessPowerThrottling so light 2D
        #    frames are not silently parked onto throttled E-cores.
        try:
            class _ProcessPowerThrottlingState(ctypes.Structure):
                _fields_ = [
                    ("Version", ctypes.c_ulong),
                    ("ControlMask", ctypes.c_ulong),
                    ("StateMask", ctypes.c_ulong),
                ]

            # ProcessPowerThrottling = 4, PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 1
            state = _ProcessPowerThrottlingState(1, 1, 0)
            k32.SetProcessInformation(hproc, 4, ctypes.byref(state), ctypes.sizeof(state))
        except Exception:
            pass

        # 3. Above-normal process priority to curb background preemption.
        if os.environ.get("ACA_NO_PRIO", "0").strip() != "1":
            try:
                # ABOVE_NORMAL_PRIORITY_CLASS = 0x00008000
                k32.SetPriorityClass(hproc, 0x00008000)
            except Exception:
                pass
    except Exception:
        pass


def _release_timer() -> None:
    global _TIMER_ACTIVE
    if _TIMER_ACTIVE and _WINMM is not None:
        _TIMER_ACTIVE = False
        try:
            _WINMM.timeEndPeriod(1)
        except Exception:
            pass


def freeze_and_tune_gc() -> None:
    """Freeze permanent startup objects and take over cyclic GC scheduling."""
    global _GC_MANAGED, _GC_FRAMES_SINCE_GEN0, _GC_TRANSITIONS
    if _GC_MANAGED:
        return
    if os.environ.get("ACA_GC_AUTO", "0").strip() == "1":
        return
    try:
        gc.collect()
        if hasattr(gc, "freeze"):
            gc.freeze()
        gc.disable()
        _GC_MANAGED = True
        _GC_FRAMES_SINCE_GEN0 = 0
        _GC_TRANSITIONS = 0
        atexit.register(_restore_gc)
    except Exception:
        pass


def _restore_gc() -> None:
    global _GC_MANAGED
    if _GC_MANAGED:
        _GC_MANAGED = False
        try:
            gc.enable()
        except Exception:
            pass


def _is_android_runtime() -> bool:
    return bool(
        sys.platform == "android"
        or os.environ.get("ANDROID_ARGUMENT")
        or os.environ.get("ANDROID_PRIVATE")
        or os.environ.get("P4A_BOOTSTRAP")
    )


def gc_tick(state_name: str, work_ms: float) -> None:
    """Run a tiny Gen-0 sweep only when the current frame has ample headroom."""
    global _GC_FRAMES_SINCE_GEN0
    if not _GC_MANAGED:
        return
    _GC_FRAMES_SINCE_GEN0 += 1
    in_gameplay = state_name in _ACTIVE_GAMEPLAY_STATES
    if in_gameplay:
        is_mob = _is_android_runtime()
        if is_mob:
            # On 3-4 GB Android phones running 30-40 FPS (work_ms 16-28 ms),
            # never starve Gen-0 forever: sweep opportunistically when work_ms
            # is light, OR when Gen-0 hits a hard ceiling (frozen startup keeps
            # Gen-0 sweeps <1 ms and stops zRAM/OOM thrashing).
            c0 = gc.get_count()[0]
            if (_GC_FRAMES_SINCE_GEN0 >= 180 and work_ms < 14.0 and c0 >= 1800) or (
                _GC_FRAMES_SINCE_GEN0 >= 480 or c0 >= 4000
            ):
                gc.collect(0)
                _GC_FRAMES_SINCE_GEN0 = 0
        elif _GC_FRAMES_SINCE_GEN0 >= 180 and work_ms < 8.0:
            if gc.get_count()[0] >= 1500:
                gc.collect(0)
            _GC_FRAMES_SINCE_GEN0 = 0
    else:
        # Menus/pause: keep Gen 0 clean every ~2 seconds.
        if _GC_FRAMES_SINCE_GEN0 >= 120 and work_ms < 12.0:
            if gc.get_count()[0] >= 1000:
                gc.collect(0)
            _GC_FRAMES_SINCE_GEN0 = 0


def trim_mobile_memory(keep_mission: str | None = None, *, force: bool = False) -> None:
    """Reclaim idle voice PCM, 3D FBOs, and inactive mission caches on Android.

    Uses ``sys.modules`` lookups only (never imports unloaded modules just to
    trim them). Prevents 3-4 GB phones from accumulating dead previous-mission
    VBOs, textures, NumPy vertex arrays, and decoded audio across missions.
    """
    if not force and not _is_android_runtime():
        return
    _voice = sys.modules.get("audio.voice")
    if _voice is not None and hasattr(_voice, "trim_cache"):
        try:
            _voice.trim_cache(keep_active=True)
        except Exception:
            pass
    _m6w = sys.modules.get("cutscenes.m6world3d")
    if _m6w is not None and hasattr(_m6w, "trim_caches"):
        try:
            _m6w.trim_caches(keep_max_renderers=0 if keep_mission is None else 1)
        except Exception:
            pass
    _td = sys.modules.get("game.topdown3d")
    if _td is not None and hasattr(_td, "trim_caches"):
        try:
            _td.trim_caches()
        except Exception:
            pass
    _f3d = sys.modules.get("cutscenes.fire3d")
    if _f3d is not None:
        hc = getattr(_f3d, "_HALO_CACHE", None)
        if isinstance(hc, dict):
            hc.clear()
    # Clear packed/mesh caches of *inactive* 2.5D missions only (never drops live mission).
    keep_tag = (keep_mission or "").lower()
    for mod_name, mod in list(sys.modules.items()):
        if not (mod_name.startswith("missions.") and mod_name.endswith(".draw3d")):
            continue
        if keep_tag and keep_tag in mod_name:
            continue
        if mod is None:
            continue
        cache = getattr(mod, "_cache", None)
        if isinstance(cache, dict):
            for ck in ("packed", "meshes", "walls", "roofs"):
                v = cache.get(ck)
                if isinstance(v, dict):
                    v.clear()
                elif isinstance(v, list):
                    cache[ck] = None
        fw = getattr(mod, "_FLAME_WORLD", None)
        if isinstance(fw, dict):
            fw.clear()
    try:
        gc.collect()
    except Exception:
        pass


def gc_on_transition(new_state: str) -> None:
    """Reclaim cyclic garbage at safe non-gameplay state boundaries."""
    global _GC_TRANSITIONS, _GC_FRAMES_SINCE_GEN0
    if not _GC_MANAGED:
        return
    if new_state in _ACTIVE_GAMEPLAY_STATES:
        return
    _GC_TRANSITIONS += 1
    _GC_FRAMES_SINCE_GEN0 = 0
    if _is_android_runtime():
        if new_state in ("MENU", "SLOT_SELECT", "MISSION_COMPLETE"):
            trim_mobile_memory(keep_mission=None)
        else:
            gc.collect()
    elif _GC_TRANSITIONS % 4 == 0:
        gc.collect(2)
    else:
        gc.collect(1)


def restore_runtime() -> None:
    """Clean shutdown hook: re-enable GC and release the Windows 1 ms timer."""
    _restore_gc()
    _release_timer()
