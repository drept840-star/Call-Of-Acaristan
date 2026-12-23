"""Cinema-grade DSP, foley-sync, VO, and mastering engine for Shorts v2."""
from __future__ import annotations

import json
import math
import subprocess
import wave
from pathlib import Path

import numpy as np

import kit as K

SR = K.SR
SFX = K.SFX_DIR
OST = K.OST_DIR
VOICE = K.ROOT / "assets" / "voice"

# ---------------------------------------------------------------------------
# Fast stereo DSP primitives (NumPy)
# ---------------------------------------------------------------------------
def _one_pole_lp(sig: np.ndarray, alpha: float) -> np.ndarray:
    """Fast vectorized-ish one-pole LP per channel using scipy-free FFT or loop."""
    if alpha >= 0.999:
        return sig.copy()
    # FFT-based smooth lowpass brick/slope for speed & zero aliasing on full tracks
    n = sig.shape[1]
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    fc = max(60.0, alpha * (SR * 0.25))
    h = 1.0 / np.sqrt(1.0 + (freqs / fc) ** 4)
    out = np.empty_like(sig)
    for c in range(sig.shape[0]):
        out[c] = np.fft.irfft(np.fft.rfft(sig[c]) * h, n=n)
    return out


def lowpass_hz(sig: np.ndarray, fc_hz: float, order: int = 2) -> np.ndarray:
    n = sig.shape[1]
    if n < 8:
        return sig.copy()
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    h = 1.0 / np.sqrt(1.0 + (freqs / max(40.0, fc_hz)) ** (2 * order))
    out = np.empty_like(sig)
    for c in range(sig.shape[0]):
        out[c] = np.fft.irfft(np.fft.rfft(sig[c]) * h, n=n)
    return out


def highpass_hz(sig: np.ndarray, fc_hz: float, order: int = 2) -> np.ndarray:
    n = sig.shape[1]
    if n < 8:
        return sig.copy()
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    safe = np.maximum(freqs, 1.0)
    h = 1.0 / np.sqrt(1.0 + (max(20.0, fc_hz) / safe) ** (2 * order))
    h[0] = 0.0
    out = np.empty_like(sig)
    for c in range(sig.shape[0]):
        out[c] = np.fft.irfft(np.fft.rfft(sig[c]) * h, n=n)
    return out


def bandpass_phone(sig: np.ndarray) -> np.ndarray:
    """Authentic Eastern-Bloc copper landline filter (320-3200 Hz + light grit)."""
    y = highpass_hz(sig, 320.0, order=2)
    y = lowpass_hz(y, 3200.0, order=3)
    peak = max(1e-6, float(np.max(np.abs(y))))
    y = np.tanh((y / peak) * 2.2) / np.tanh(2.2)
    # Subtle analog line hiss
    rng = np.random.default_rng(2019)
    hiss = rng.standard_normal(y.shape) * 0.018
    return y * 0.92 + bandpass_quick(hiss, 600.0, 2800.0)


def bandpass_quick(sig: np.ndarray, f_lo: float, f_hi: float) -> np.ndarray:
    return lowpass_hz(highpass_hz(sig, f_lo, order=1), f_hi, order=1)


def shelf_presence(sig: np.ndarray, fc_hz: float = 3000.0, boost: float = 0.42) -> np.ndarray:
    """Add crisp presence clarity for mobile phone speakers."""
    hi = bandpass_quick(sig, fc_hz * 0.65, min(SR * 0.42, fc_hz * 2.4))
    return sig + hi * boost


def add_silence_pocket(mix: np.ndarray, t0: float, t1: float, fade: float = 0.035) -> None:
    a0 = max(0, int(round((t0 - fade) * SR)))
    a1 = max(a0, int(round(t0 * SR)))
    b0 = min(mix.shape[1], int(round(t1 * SR)))
    if a1 > a0:
        mix[:, a0:a1] *= np.linspace(1.0, 0.0, a1 - a0)
    if b0 > a1:
        mix[:, a1:b0] = 0.0


def duck_range(mix: np.ndarray, t0: float, t1: float, depth: float = 0.28, ramp: float = 0.08) -> None:
    """Smooth sidechain duck so VO & massive hits cut straight through."""
    n = mix.shape[1]
    a = max(0, int(round((t0 - ramp) * SR)))
    b = max(a, int(round(t0 * SR)))
    c = min(n, max(b, int(round(t1 * SR))))
    d = min(n, c + int(round(ramp * 1.8 * SR)))
    if b > a:
        mix[:, a:b] *= np.linspace(1.0, depth, b - a)
    if c > b:
        mix[:, b:c] *= depth
    if d > c:
        mix[:, c:d] *= np.linspace(depth, 1.0, d - c)


def add_pan_clip(
    mix: np.ndarray,
    clip: np.ndarray,
    at_s: float,
    *,
    gain: float = 0.7,
    pan: float = 0.0,
    rate: float = 1.0,
    src_start: float = 0.0,
    src_dur: float | None = None,
    fade_in: float = 0.0,
    fade_out: float = 0.025,
) -> None:
    s0 = max(0, int(round(src_start * SR)))
    s1 = clip.shape[1] if src_dur is None else min(clip.shape[1], s0 + int(round(src_dur * SR)))
    seg = clip[:, s0:s1]
    if seg.shape[1] < 8:
        return
    if abs(rate - 1.0) > 1e-3:
        n_new = max(8, int(round(seg.shape[1] / rate)))
        idx = np.linspace(0.0, seg.shape[1] - 1, n_new)
        seg = np.vstack([
            np.interp(idx, np.arange(seg.shape[1]), seg[0]),
            np.interp(idx, np.arange(seg.shape[1]), seg[1]),
        ])
    else:
        seg = seg.copy()
    if fade_in > 0:
        nf = min(seg.shape[1], int(round(fade_in * SR)))
        seg[:, :nf] *= np.linspace(0.0, 1.0, nf)
    if fade_out > 0:
        nf = min(seg.shape[1], int(round(fade_out * SR)))
        seg[:, -nf:] *= np.linspace(1.0, 0.0, nf)
    ang = (max(-1.0, min(1.0, pan)) + 1.0) * math.pi * 0.25
    gl = gain * math.cos(ang) * 1.4142
    gr = gain * math.sin(ang) * 1.4142
    d0 = int(round(at_s * SR))
    if d0 >= mix.shape[1] or d0 + seg.shape[1] <= 0:
        return
    c0 = 0
    if d0 < 0:
        c0 = -d0
        d0 = 0
    k = min(mix.shape[1] - d0, seg.shape[1] - c0)
    if k > 0:
        mix[0, d0:d0 + k] += seg[0, c0:c0 + k] * gl
        mix[1, d0:d0 + k] += seg[1, c0:c0 + k] * gr


def _load_norm(path: Path) -> np.ndarray | None:
    if not path.exists():
        return None
    arr = K.load_audio(path)
    pk = float(np.max(np.abs(arr))) if arr.size else 1.0
    return arr / pk if pk > 1e-6 else arr


def add_sfx(mix: np.ndarray, name: str, at_s: float, *, gain: float = 0.7, pan: float = 0.0, rate: float = 1.0, max_dur: float | None = None, fade_in: float = 0.0, fade_out: float = 0.04) -> None:
    arr = _load_norm(SFX / name)
    if arr is None:
        return
    add_pan_clip(mix, arr, at_s, gain=gain, pan=pan, rate=rate, src_dur=max_dur, fade_in=fade_in, fade_out=fade_out)


def add_loop_bed(mix: np.ndarray, name: str, t0: float, t1: float, *, gain: float = 0.22, fade: float = 0.25) -> None:
    arr = _load_norm(SFX / name)
    if arr is None:
        return
    dur = t1 - t0
    if dur <= 0.05:
        return
    n_need = int(round(dur * SR))
    reps = (n_need // max(1, arr.shape[1])) + 2
    tiled = np.tile(arr, (1, reps))[:, :n_need]
    add_pan_clip(mix, tiled, t0, gain=gain, fade_in=fade, fade_out=fade)


def add_trailer_riser(mix: np.ndarray, t0: float, dur: float, *, gain: float = 0.65, seed: int = 101) -> None:
    """Multi-layer cinema riser: pitch-sweeping pulse + filtered jet noise + sub swell."""
    n = max(64, int(round(dur * SR)))
    u = np.linspace(0.0, 1.0, n)
    freq = 110.0 + 1750.0 * (u ** 2.7)
    phase = np.cumsum(2.0 * math.pi * freq / SR)
    tone = (np.sin(phase) * 0.55 + np.sin(phase * 1.5) * 0.25) * (u ** 1.9)
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal(n)
    noise = bandpass_quick(np.vstack([noise, np.roll(noise, 13)]), 420.0, 4800.0)
    noise *= (u ** 2.1) * 0.45
    # Crisp accelerating tail cutoff
    env = np.sin(np.minimum(1.0, u / 0.96) * math.pi * 0.5)
    env[-min(n, int(0.015 * SR)):] *= np.linspace(1.0, 0.0, min(n, int(0.015 * SR)))
    stereo = np.vstack([tone * env, tone * env]) * 0.55 + noise * env
    stereo /= max(1e-6, float(np.max(np.abs(stereo))))
    add_pan_clip(mix, stereo, t0, gain=gain)


def add_impact_boom(mix: np.ndarray, at_s: float, *, gain: float = 0.92, f0: float = 128.0, f1: float = 28.0, layer_rig: bool = True) -> None:
    """Massive cinema sub-drop + real rig_low_boom + transient snap."""
    n = int(round(1.1 * SR))
    t = np.arange(n, dtype=np.float64) / SR
    freqs = f0 * ((f1 / f0) ** (np.minimum(1.0, t / 0.42)))
    phase = 2.0 * math.pi * np.cumsum(freqs) / SR
    sub = np.sin(phase) * np.exp(-t * 3.8)
    # Initial sharp transient click/punch
    rng = np.random.default_rng(77)
    snap = rng.standard_normal(min(n, int(0.055 * SR))) * np.exp(-np.arange(min(n, int(0.055 * SR))) / (0.012 * SR))
    sub[:snap.size] += snap * 0.55
    sub /= max(1e-6, float(np.max(np.abs(sub))))
    add_pan_clip(mix, np.vstack([sub, sub]), at_s, gain=gain)
    if layer_rig:
        add_sfx(mix, "rig_low_boom.ogg", at_s, gain=gain * 0.55, max_dur=1.4, fade_out=0.25)


def add_heartbeat(mix: np.ndarray, t0: float, t1: float, *, bpm: float = 82.0, gain: float = 0.60) -> None:
    cur = t0
    step = 60.0 / bpm
    while cur < t1 - 0.15:
        add_impact_boom(mix, cur, gain=gain, f0=72.0, f1=34.0, layer_rig=False)
        add_impact_boom(mix, cur + 0.17, gain=gain * 0.55, f0=62.0, f1=32.0, layer_rig=False)
        cur += step


def add_video_audio(mix: np.ndarray, video_or_wav: Path, at_s: float, *, src_start: float = 0.0, src_dur: float = 3.0, gain: float = 0.85, fade_in: float = 0.06, fade_out: float = 0.10) -> None:
    """Slice real pre-mastered audio straight out of a trailer MP4 or WAV."""
    raw = subprocess.run([
        K.ffmpeg_exe(), "-v", "error",
        "-ss", f"{src_start:.3f}", "-t", f"{src_dur:.3f}",
        "-i", str(video_or_wav),
        "-ac", "2", "-ar", str(SR), "-f", "f32le", "-",
    ], capture_output=True, check=True).stdout
    if not raw:
        return
    arr = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).astype(np.float64).T
    add_pan_clip(mix, arr, at_s, gain=gain, fade_in=fade_in, fade_out=fade_out)


def add_foley_json(
    mix: np.ndarray,
    foley_path: Path,
    *,
    at_s: float,
    src_start: float = 0.0,
    src_dur: float = 4.0,
    weapon: str = "rifle",
    gain: float = 0.72,
    seed: int = 42,
) -> int:
    """Sync real layered SFX to exact millisecond timestamps in a ``*.foley.json``."""
    if not foley_path.exists():
        return 0
    data = json.loads(foley_path.read_text(encoding="utf-8"))
    events = data.get("events", [])
    # Normalize unit: trailers/announce_25d uses 60Hz ticks, capture_v2 uses float seconds
    is_ticks = bool(data.get("hz"))
    hz = float(data.get("hz", 60.0))
    rng = np.random.default_rng(seed)

    if weapon == "rifle":
        shot_pool = ["m8_rifle_1.ogg", "m8_rifle_2.ogg", "m8_rifle_3.ogg", "m6_rifle_crack.ogg"]
        step_pool = ["m6_snow_step.ogg", "footstep_metal_1.ogg", "footstep_metal_2.ogg"]
    elif weapon == "pistol":
        shot_pool = ["m8_pistol_shot.ogg", "gunshot.ogg", "gunshot_suppressed.ogg"]
        step_pool = ["footstep_wet_1.ogg", "footstep_wet_2.ogg", "footstep_wet_3.ogg"]
    else:
        shot_pool = ["m8_shot_1.ogg", "m8_shot_2.ogg", "m8_shot_3.ogg"]
        step_pool = ["m7_dirt_step_1.ogg", "m7_dirt_step_2.ogg", "m7_dirt_step_3.ogg"]

    count = 0
    for ev in events:
        t_ev = float(ev["t"]) / hz if is_ticks else float(ev["t"])
        if t_ev < src_start or t_ev > src_start + src_dur:
            continue
        dst_t = at_s + (t_ev - src_start)
        kind = ev.get("kind", "")
        pan = float(rng.uniform(-0.22, 0.22))
        rate = float(rng.uniform(0.95, 1.06))
        if kind in ("player_shot", "shot"):
            snd = shot_pool[int(rng.integers(0, len(shot_pool)))]
            add_sfx(mix, snd, dst_t, gain=gain, pan=pan, rate=rate, max_dur=0.48)
            if weapon == "rifle":
                add_sfx(mix, "m6_tink.ogg", dst_t + float(rng.uniform(0.28, 0.44)), gain=gain * 0.22, pan=pan + 0.25, rate=rate)
            count += 1
        elif kind == "enemy_shot":
            add_sfx(mix, "m8_rifle_far_1.ogg", dst_t, gain=gain * 0.36, pan=float(rng.uniform(-0.55, 0.55)), rate=rate, max_dur=0.42)
            count += 1
        elif kind == "hit":
            f = ["m8_hit_1.ogg", "m8_hit_2.ogg", "m8_hit_3.ogg"][int(rng.integers(0, 3))]
            add_sfx(mix, f, dst_t + 0.02, gain=gain * 0.48, pan=pan, rate=rate, max_dur=0.25)
            count += 1
        elif kind == "kill":
            add_sfx(mix, "m6_headshot.ogg", dst_t, gain=gain * 0.65, pan=0.0, max_dur=0.35)
            add_sfx(mix, "m6_body_thud.ogg", dst_t + 0.14, gain=gain * 0.48, pan=pan, max_dur=0.45)
            count += 1
        elif kind == "reload":
            add_sfx(mix, "reload.ogg", dst_t, gain=gain * 0.62, max_dur=1.2)
            count += 1
        elif kind == "footstep":
            st = step_pool[int(rng.integers(0, len(step_pool)))]
            add_sfx(mix, st, dst_t, gain=gain * 0.18, pan=pan, rate=rate, max_dur=0.22)
    return count


def master_wav(mix: np.ndarray, out_wav: Path, *, target_rms_db: float = -14.2, ceiling_db: float = -1.0) -> Path:
    """Phone-optimized mastering chain: HPF -> presence lift -> bus comp -> limiter -> WAV."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    y = highpass_hz(mix, 36.0, order=2)
    y = shelf_presence(y, fc_hz=3100.0, boost=0.32)

    # First pass loudness match
    rms = float(np.sqrt(np.mean(y ** 2))) + 1e-9
    target_rms = 10.0 ** (target_rms_db / 20.0)
    ceiling = 10.0 ** (ceiling_db / 20.0)
    y = y * (target_rms / rms)

    # Musical soft-knee glue limiter (hits punchy -14 dB RMS without pumping harshness!)
    drive = 1.55
    y = np.tanh(y * drive) / np.tanh(drive)
    # Re-normalize peak to ceiling
    pk = float(np.max(np.abs(y))) + 1e-9
    if pk > ceiling:
        y = y * (ceiling / pk)
    else:
        # Lift gently if still quiet while staying strictly below ceiling
        y = y * min(ceiling / pk, 1.35)

    pcm = (np.clip(y.T, -0.999, 0.999) * 32767.0).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    return out_wav
