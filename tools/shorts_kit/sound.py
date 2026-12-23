"""Voice, effects and the mix. The creator's room sound is kept: no gate, no noise removal."""
import subprocess
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

RATE = 48000
ROOT = Path(__file__).resolve().parents[2]


@lru_cache(None)
def read(path):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(RATE), "-"])
    return np.frombuffer(raw, np.float32)


def loudness(x, step=480):
    n = len(x) // step * step
    return np.sqrt((x[:n].reshape(-1, step) ** 2).mean(1)) if n else np.zeros(1)


def speech(x, lead=.05, tail=.12):
    """Cut a take to the words, with a little room either side."""
    r = loudness(x)
    on = np.flatnonzero(r > r.max() * .07)
    a, b = max(0, on[0] / 100 - lead), min(len(x) / RATE, (on[-1] + 1) / 100 + tail)
    return x[round(a * RATE):round(b * RATE)]


def level(x, to=.17):
    r = loudness(x)
    return x * to / np.sqrt(np.mean(r[r > r.max() * .15] ** 2))


def guess(text):
    """Seconds a line will take before it is recorded."""
    return .35 + len(text) / 14.5


def jaw(x, at):
    """Mouth opening 0-1 at a time inside a clip."""
    j = round(at * RATE)
    if not 0 <= j < len(x):
        return 0.0
    v = x[max(0, j - 1000):j + 1800]
    return float(min(1, np.sqrt(np.mean(v * v)) * 4.6))


def pause_near(x, at, within=.35):
    """The quietest moment close to a time, so a caption changes between words."""
    r = np.convolve(loudness(x), np.ones(7) / 7, "same")
    a, b = max(0, round((at - within) * 100)), round((at + within) * 100)
    near = r[a:b] * (1 + .5 * abs(np.arange(a, a + len(r[a:b])) / 100 - at) / within)
    return (a + int(near.argmin())) / 100 if len(near) else at


class Mix:
    def __init__(self, seconds):
        self.a = np.zeros((round(seconds * RATE), 2))

    def add(self, x, at, gain=1.0, length=99.0, start=0.0, pan=0.0, fade=.005):
        i = round(at * RATE)
        v = np.array(x[round(start * RATE):round((start + length) * RATE)][:max(0, len(self.a) - i)], float)
        if i < 0 or not len(v):
            return
        f = max(1, min(len(v) // 2, round(fade * RATE)))
        v[:f] *= np.linspace(0, 1, f)
        v[-f:] *= np.linspace(1, 0, f)
        self.a[i:i + len(v)] += v[:, None] * gain * np.array([1 - pan, 1 + pan])

    def duck(self, voice, depth=.45):
        """Lower everything mixed so far while someone talks."""
        g = np.ones(len(self.a))
        for at, n in voice:
            g[max(0, round((at - .12) * RATE)):round((at + n + .15) * RATE)] = depth
        k = round(.09 * RATE)
        soft = np.convolve(np.pad(g, k, mode="edge")[::48], np.ones(2 * k // 48) / (2 * k // 48), "same")
        self.a *= np.interp(np.arange(len(g)) + k, np.arange(len(soft)) * 48, soft)[:, None]

    def save(self, path, gain=.72):
        a = self.a * gain
        with wave.open(str(path), "wb") as f:
            f.setparams((2, 2, RATE, 0, "NONE", "NONE"))
            f.writeframes(np.int16(np.clip(a, -1, 1) * 32765).tobytes())
        return float(abs(a).max())
