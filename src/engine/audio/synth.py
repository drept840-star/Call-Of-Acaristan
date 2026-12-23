"""engine.audio.synth - deterministic NumPy PCM/WAV synthesis & DSP primitives.

Pure NumPy/stdlib (no global ``random``, no pygame init, no import side effects).
Provides the shared building blocks for procedural sound generators and
pitch-shifted take synthesis.
"""
from __future__ import annotations

import io
import wave
from typing import Sequence

import numpy as np

__all__ = [
    "SAMPLE_RATE",
    "time_axis",
    "noise",
    "lowpass",
    "highpass",
    "bandpass",
    "envelope",
    "fade_edges",
    "stereo_widen",
    "place",
    "normalize",
    "pcm_to_wav",
    "pitch_shift_wav_bytes",
]

SAMPLE_RATE = 22050


def time_axis(dur_s: float, rate: int = SAMPLE_RATE) -> np.ndarray:
    """Sample timestamp array in seconds for ``dur_s`` at ``rate`` Hz."""
    n = max(0, int(round(float(dur_s) * int(rate))))
    return np.arange(n, dtype=np.float64) / float(rate)


def noise(n: int, seed: int = 0) -> np.ndarray:
    """Deterministic Gaussian noise of length ``n`` using an isolated generator."""
    return np.random.default_rng(int(seed)).standard_normal(max(0, int(n)))


def lowpass(x: np.ndarray, cutoff_hz: float, poles: int = 2, rate: int = SAMPLE_RATE) -> np.ndarray:
    """Zero-phase Butterworth-style FFT low-pass filter."""
    arr = np.asarray(x, dtype=np.float64)
    n = len(arr)
    if n < 8:
        return arr.copy()
    freqs = np.fft.rfftfreq(n, 1.0 / float(rate))
    resp = 1.0 / np.sqrt(1.0 + (freqs / max(1.0, float(cutoff_hz))) ** (2 * max(1, int(poles))))
    return np.fft.irfft(np.fft.rfft(arr) * resp, n)


def highpass(x: np.ndarray, cutoff_hz: float, rate: int = SAMPLE_RATE) -> np.ndarray:
    """Single-pole complementary high-pass filter."""
    arr = np.asarray(x, dtype=np.float64)
    return arr - lowpass(arr, cutoff_hz, 1, rate=rate)


def bandpass(x: np.ndarray, lo_hz: float, hi_hz: float, poles: int = 2,
             rate: int = SAMPLE_RATE) -> np.ndarray:
    """Band-pass filter keeping energy between ``lo_hz`` and ``hi_hz``."""
    return highpass(lowpass(x, hi_hz, poles=poles, rate=rate), lo_hz, rate=rate)


def envelope(n: int, attack_s: float = 0.02, release_s: float = 0.2,
             peak: float = 1.0, rate: int = SAMPLE_RATE) -> np.ndarray:
    """Linear attack-release envelope over ``n`` samples."""
    count = max(0, int(n))
    if count == 0:
        return np.zeros(0, dtype=np.float64)
    t = np.arange(count, dtype=np.float64) / float(rate)
    dur = max(1e-3, count / float(rate))
    a = np.clip(t / max(1e-4, float(attack_s)), 0.0, 1.0)
    r = np.clip((dur - t) / max(1e-4, float(release_s)), 0.0, 1.0)
    return float(peak) * a * r


def fade_edges(x: np.ndarray, edge_s: float = 0.006, rate: int = SAMPLE_RATE) -> np.ndarray:
    """Apply click-free fade-in/out ramps to ``x`` (returns a new array)."""
    out = np.asarray(x, dtype=np.float64).copy()
    n = len(out)
    k = max(1, int(float(edge_s) * int(rate)))
    if n > 2 * k:
        out[:k] *= np.linspace(0.0, 1.0, k)
        out[-k:] *= np.linspace(1.0, 0.0, k)
    return out


def stereo_widen(x: np.ndarray, width: float = 0.12, delay_s: float = 0.011,
                 rate: int = SAMPLE_RATE) -> np.ndarray:
    """Expand mono ``x`` to ``(N, 2)`` stereo with subtle Haas delay."""
    arr = np.asarray(x, dtype=np.float64)
    d = max(0, min(len(arr), int(float(delay_s) * int(rate))))
    delayed = np.zeros_like(arr)
    if d > 0 and len(arr) > d:
        delayed[d:] = arr[:-d]
    w = max(0.0, min(1.0, float(width)))
    return np.column_stack((arr, (1.0 - w) * arr + w * delayed))


def place(buf: np.ndarray, seg: Sequence[float] | np.ndarray, at_s: float,
          gain: float = 1.0, rate: int = SAMPLE_RATE) -> None:
    """Mix ``seg`` into ``buf`` starting at ``at_s`` seconds."""
    i = max(0, int(float(at_s) * int(rate)))
    if i >= len(buf):
        return
    s_arr = np.asarray(seg, dtype=np.float64)
    k = min(len(s_arr), len(buf) - i)
    if k > 0:
        buf[i:i + k] += s_arr[:k] * float(gain)


def normalize(x: np.ndarray, peak: float = 0.85) -> np.ndarray:
    """Scale ``x`` down if its maximum magnitude exceeds ``peak``."""
    arr = np.asarray(x, dtype=np.float64)
    if not len(arr):
        return arr.copy()
    pk = float(np.max(np.abs(arr)))
    if pk > float(peak) > 0.0:
        return arr * (float(peak) / pk)
    return arr.copy()


def pcm_to_wav(pcm: np.ndarray, rate: int = SAMPLE_RATE, channels: int | None = None) -> bytes:
    """Encode float64 PCM in ``[-1, 1]`` (1D mono or 2D ``(N, C)``) into 16-bit WAV bytes."""
    arr = np.asarray(pcm, dtype=np.float64)
    if arr.ndim == 1:
        ch = 1 if channels is None else int(channels)
        if ch == 2:
            arr = np.column_stack((arr, arr))
    else:
        ch = int(arr.shape[1]) if channels is None else int(channels)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(2)
        w.setframerate(int(rate))
        frames = np.rint(np.clip(arr, -0.92, 0.92) * 32767.0).astype("<i2")
        w.writeframes(frames.tobytes())
    return out.getvalue()


def pitch_shift_wav_bytes(raw_pcm: bytes, channels: int = 2,
                          rate: int = SAMPLE_RATE, ratio: float = 1.0) -> bytes:
    """Resample signed 16-bit little-endian PCM by ``ratio`` (>1 = higher/shorter) -> WAV bytes."""
    ch = max(1, int(channels))
    src = np.frombuffer(raw_pcm, dtype="<i2").reshape(-1, ch)
    if not len(src):
        return pcm_to_wav(np.zeros((0, ch), dtype=np.float64), rate=rate, channels=ch)
    n = max(8, int(len(src) / max(0.05, float(ratio))))
    at = np.linspace(0.0, len(src) - 1.0, n)
    idx = np.arange(len(src))
    out = np.column_stack([np.interp(at, idx, src[:, c]) for c in range(ch)])
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(2)
        w.setframerate(int(rate))
        w.writeframes(np.rint(np.clip(out, -32768.0, 32767.0)).astype("<i2").tobytes())
    return buf.getvalue()
