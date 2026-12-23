"""A small band for comedy timing: every note is placed by the second, so music can stop dead on a joke."""
import numpy as np

from .sound import RATE


class Score:
    def __init__(self, seconds, seed=8):
        self.a = np.zeros(round(seconds * RATE))
        self.rng = np.random.default_rng(seed)

    def _put(self, at, x):
        i = round(at * RATE)
        x = x[:max(0, len(self.a) - i)]
        n = min(len(x) // 2, 240)
        x[:n // 4] *= np.linspace(0, 1, n // 4)
        x[len(x) - n:] *= np.linspace(1, 0, n)
        self.a[i:i + len(x)] += x

    def note(self, at, key, length=.3, gain=.2, sound="pizz"):
        """key: MIDI number. sound: pizz, bell, strings (tremolo) or brass."""
        f = 440 * 2 ** ((key - 69) / 12)
        t = np.arange(round(length * RATE)) / RATE
        p = 2 * np.pi * f * t
        if sound == "pizz":
            x = (np.sin(p) + .45 * np.sin(2 * p) * np.exp(-9 * t) + .25 * np.sin(3 * p) * np.exp(-16 * t)) * np.exp(-4.5 * t / length)
        elif sound == "bell":
            x = (np.sin(p) + .3 * np.sin(2.76 * p) * np.exp(-6 * t) + .12 * np.sin(5.4 * p) * np.exp(-12 * t)) * np.exp(-4 * t / length)
        elif sound == "strings":
            x = sum(np.sin(p * k * d) / k ** 1.5 for k in range(1, 6) for d in (.997, 1.003)) * .4
            x *= np.minimum(t / .06, 1) * (.7 + .3 * np.sin(2 * np.pi * 11 * t))
        else:
            v = p + .05 * np.sin(2 * np.pi * 5.5 * t)
            x = sum(np.sin(k * v) / k * np.exp(-k * .22 * (1 + 3 * np.exp(-25 * t))) for k in range(1, 9))
            x *= np.minimum(t / .025, 1) * np.exp(-1.2 * t / length)
        self._put(at, x * gain)

    def chord(self, at, keys, length=.3, gain=.1, sound="pizz"):
        for k in keys:
            self.note(at, k, length, gain, sound)

    def slide(self, at, a, b, length, gain=.15):
        """A muted trombone gliding between two keys."""
        t = np.arange(round(length * RATE)) / RATE
        f = 440 * 2 ** ((a + (b - a) * np.clip(t / length, 0, 1) ** 1.6 - 69) / 12) * (1 + .012 * np.sin(2 * np.pi * 6 * t))
        p = 2 * np.pi * np.cumsum(f) / RATE
        self._put(at, sum(np.sin(k * p) / k ** 1.4 for k in range(1, 7)) * gain * np.minimum(t / .03, 1) * np.exp(-.8 * t / length))

    def kick(self, at, gain=.4):
        t = np.arange(round(.22 * RATE)) / RATE
        self._put(at, np.sin(2 * np.pi * (52 * t + 90 * .03 * (1 - np.exp(-t / .03)))) * np.exp(-16 * t) * gain)

    def _hiss(self, length, bright):
        n = self.rng.normal(size=round(length * RATE))
        soft = np.convolve(n, np.ones(bright) / bright, "same")
        return (n - soft) * .35

    def snare(self, at, gain=.2):
        t = np.arange(round(.16 * RATE)) / RATE
        self._put(at, (self._hiss(.16, 12) * np.exp(-28 * t) + .5 * np.sin(2 * np.pi * 185 * t) * np.exp(-35 * t)) * gain)

    def shaker(self, at, gain=.06):
        t = np.arange(round(.06 * RATE)) / RATE
        self._put(at, self._hiss(.06, 5) * np.exp(-60 * t) * gain)

    def cymbal(self, at, gain=.2, length=1.4):
        t = np.arange(round(length * RATE)) / RATE
        self._put(at, self._hiss(length, 6) * np.exp(-4 * t / length) * gain)

    def roll(self, a, b, lo=.03, hi=.14):
        """Snare roll that swells from a to b."""
        for t in np.arange(a, b, .055):
            self.snare(t, lo + (hi - lo) * (t - a) / (b - a))

    def stop(self, a, b):
        """Silence from a to b: a joke needs the room."""
        i, j, n = round(a * RATE), round(b * RATE), round(.02 * RATE)
        self.a[i:i + n] *= np.linspace(1, 0, n)
        self.a[i + n:j] = 0
