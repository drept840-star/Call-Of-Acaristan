"""On-device mobile performance telemetry and JSON diagnostics report export.

Records per-scene frame/work timings in bounded O(1) rings and tracks
PerfGovernor tier transitions with zero per-frame disk I/O. When the player
or tester taps ``EXPORT REPORT`` in Settings -> VIDEO, writes a single
self-contained JSON file containing device hardware, GLES caps/quirks,
active mobile settings, tier timeline, and per-scene median/p95 frame ms.
"""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time

_MAX_SAMPLES_PER_SCENE = 600
_MAX_SCENES = 32
_MAX_TIMELINE = 256


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    idx = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = int(idx)
    hi = min(len(sorted_vals) - 1, lo + 1)
    frac = idx - lo
    return float(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac)


class MobileDiagnostics:
    """Bounded-memory mobile performance recorder."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._start_t = time.monotonic()
        self._scenes: dict[str, dict] = {}
        self._timeline: list[dict] = []

    def record_frame(self, scene: str, frame_ms: float, work_ms: float = 0.0) -> None:
        """Record one presented frame's total and unslept work durations."""
        fms = float(frame_ms)
        if fms <= 0.0 or fms > 1000.0:
            return
        name = str(scene or "UNKNOWN")
        bucket = self._scenes.get(name)
        if bucket is None:
            if len(self._scenes) >= _MAX_SCENES:
                return
            bucket = {
                "frames": 0,
                "frame_ms": deque(maxlen=_MAX_SAMPLES_PER_SCENE),
                "work_ms": deque(maxlen=_MAX_SAMPLES_PER_SCENE),
            }
            self._scenes[name] = bucket
        bucket["frames"] += 1
        bucket["frame_ms"].append(fms)
        wms = max(0.0, float(work_ms))
        if wms <= 1000.0:
            bucket["work_ms"].append(wms)

    def record_tier_change(
        self,
        scene: str,
        old_tier: int,
        new_tier: int,
        reason: str,
        ema_ms: float | None = None,
    ) -> None:
        """Append a governor tier transition or 2D fallback event."""
        if len(self._timeline) >= _MAX_TIMELINE:
            del self._timeline[0]
        entry = {
            "t_s": round(max(0.0, time.monotonic() - self._start_t), 2),
            "scene": str(scene or "UNKNOWN"),
            "old_tier": int(old_tier),
            "new_tier": int(new_tier),
            "reason": str(reason or ""),
        }
        if ema_ms is not None:
            entry["ema_ms"] = round(float(ema_ms), 2)
        self._timeline.append(entry)

    def build_report(self, display_size: tuple[int, int] | None = None) -> dict:
        """Build a JSON-serializable device & per-scene performance report."""
        from .platform import device_profile

        gl_summary: dict = {"available": False}
        gles_caps_summary: dict | None = None
        try:
            from engine3d import gl as _gl
            if getattr(_gl, "_CTX", None) is not None:
                gl_summary = _gl.gl_info()
            else:
                gl_summary = {"available": False, "renderer": os.environ.get("ACA_GL_RENDERER", "")}
        except Exception:
            pass
        try:
            from engine3d import gles as _gles
            gles_caps_summary = _gles.last_gles_caps()
        except Exception:
            gles_caps_summary = None

        gl_renderer = str(gl_summary.get("renderer", "") or "") or None
        profile = device_profile(gl_renderer=gl_renderer)

        settings_snap: dict = {}
        try:
            from core.user_settings import SETTINGS
            settings_snap = {
                "mobile_quality": int(getattr(SETTINGS, "mobile_quality", 0)),
                "mobile_res_scale": int(getattr(SETTINGS, "mobile_res_scale", 100)),
                "mobile_fps_cap": int(getattr(SETTINGS, "mobile_fps_cap", 60)),
                "mobile_perf_mode": bool(getattr(SETTINGS, "mobile_perf_mode", False)),
                "mobile_fill_mode": int(getattr(SETTINGS, "mobile_fill_mode", 0)),
                "quality_3d": int(getattr(SETTINGS, "quality_3d", 1)),
            }
        except Exception:
            pass

        scenes_out: dict[str, dict] = {}
        for name, b in sorted(self._scenes.items()):
            f_sorted = sorted(b["frame_ms"])
            w_sorted = sorted(b["work_ms"])
            med_f = _percentile(f_sorted, 50.0)
            p95_f = _percentile(f_sorted, 95.0)
            max_f = float(f_sorted[-1]) if f_sorted else 0.0
            med_w = _percentile(w_sorted, 50.0)
            p95_w = _percentile(w_sorted, 95.0)
            scenes_out[name] = {
                "frames": int(b["frames"]),
                "median_ms": round(med_f, 2),
                "p95_ms": round(p95_f, 2),
                "max_ms": round(max_f, 2),
                "median_work_ms": round(med_w, 2),
                "p95_work_ms": round(p95_w, 2),
                "p95_fps": round(1000.0 / p95_f, 1) if p95_f > 0.0 else 0.0,
                "min_fps": round(1000.0 / max_f, 1) if max_f > 0.0 else 0.0,
            }

        return {
            "schema": "acaristan.mobile_diag/1",
            "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "uptime_s": round(max(0.0, time.monotonic() - self._start_t), 2),
            "display_size": [int(display_size[0]), int(display_size[1])] if display_size else None,
            "device": profile,
            "gl": gl_summary,
            "gles_caps": gles_caps_summary,
            "settings": settings_snap,
            "scenes": scenes_out,
            "tier_timeline": list(self._timeline),
        }

    def export_report(
        self,
        repo_root: Path | str | None = None,
        display_size: tuple[int, int] | None = None,
    ) -> Path:
        """Write a timestamped JSON diagnostics report and return its Path."""
        from .platform import data_dir, is_android

        if repo_root is None:
            repo_root = Path(__file__).resolve().parents[2]
        out_dir = data_dir(repo_root) / "diagnostics"
        out_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        filename = f"perf_report_{ts}.json"
        target = out_dir / filename
        payload = json.dumps(self.build_report(display_size=display_size), indent=2, sort_keys=True) + "\n"
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, target)

        if is_android():
            ext_root = os.environ.get("ANDROID_EXTERNAL_STORAGE", "/sdcard")
            if ext_root:
                try:
                    ext_dir = Path(ext_root) / "Android" / "data" / "com.retardovici.acaristan" / "files" / "diagnostics"
                    ext_dir.mkdir(parents=True, exist_ok=True)
                    (ext_dir / filename).write_text(payload, encoding="utf-8")
                except OSError:
                    pass
        return target


_TRACKER = MobileDiagnostics()


def tracker() -> MobileDiagnostics:
    return _TRACKER


def reset() -> None:
    _TRACKER.reset()


def record_frame(scene: str, frame_ms: float, work_ms: float = 0.0) -> None:
    _TRACKER.record_frame(scene, frame_ms, work_ms=work_ms)


def record_tier_change(
    scene: str,
    old_tier: int,
    new_tier: int,
    reason: str,
    ema_ms: float | None = None,
) -> None:
    _TRACKER.record_tier_change(scene, old_tier, new_tier, reason, ema_ms=ema_ms)


def build_report(display_size: tuple[int, int] | None = None) -> dict:
    return _TRACKER.build_report(display_size=display_size)


def export_report(
    repo_root: Path | str | None = None,
    display_size: tuple[int, int] | None = None,
) -> Path:
    return _TRACKER.export_report(repo_root=repo_root, display_size=display_size)
