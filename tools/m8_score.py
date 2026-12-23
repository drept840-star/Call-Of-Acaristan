"""Render M8-only arrangements from the shipped masters. Requires numpy and ffmpeg."""
from pathlib import Path
import subprocess

import numpy as np

MUSIC = Path(__file__).resolve().parents[1] / "assets" / "music"
RATE = 44100
# source, start, duration, pulse spacing, weight, high-frequency rolloff
PIECES = {
    "procession": ("10_head_of_state", 0, 64, 0.8, 0.46, 3600),
    "glass": ("17_cold_marble", 14, 60, 0.5, 0.86, 13200),
    "absence": ("17_cold_marble", 0, 48, 1.5, 0.15, 1100),
    "twelve": ("03_quiet_on_route_12", 0, 56, 1.0, 0.26, 5200),
    "afterimage": ("13_wet_concrete", 8, 60, 0.5, 0.78, 9600),
    "four": ("12_gabi_seby_darius", 0, 48, 1.5, 0.12, 3400),
    "oath": ("10_head_of_state", 16, 48, 1.0, 0.33, 2100),
}


def render(name, source, start, seconds, beat, strength, cutoff):
    # A two-second overlap across the loop protects sustained notes at the seam.
    path = MUSIC / "ost" / (source + ".mp3")
    data = subprocess.check_output([
        "ffmpeg", "-v", "error", "-stream_loop", "-1", "-i", str(path),
        "-ss", str(start), "-t", str(seconds + 2), "-af", f"lowpass=f={cutoff}",
        "-ac", "2", "-ar", str(RATE), "-f", "f32le", "-"])
    audio = np.frombuffer(data, "<f4").reshape(-1, 2).copy()
    n = seconds * RATE
    fade = np.linspace(0, 1, len(audio) - n)[:, None]
    audio[:len(fade)] = audio[:len(fade)] * fade + audio[n:] * (1 - fade)
    audio = audio[:n]
    audio *= 0.117 / max(0.01, np.sqrt(np.mean(audio**2)))
    # Four descending bells, tuned to the strongest low note in the source.
    freq = np.fft.rfftfreq(RATE * 4, 1 / RATE)
    spectrum = np.abs(np.fft.rfft(audio[:, 0].reshape(-1, RATE * 4), axis=1)).mean(0)
    root = freq[np.argmax(spectrum * ((freq > 49) & (freq < 100)))]
    root = 440 * 2 ** (round(12 * np.log2(root / 440)) / 12)
    rng = np.random.default_rng(814)
    t = np.arange(RATE * 3) / RATE
    for i in range(round(seconds / beat)):
        idx = (round(i * beat * RATE) + np.arange(len(t))) % n
        if i % 4 == 0:
            note = root * (4, 3, 2, 1.5)[(i // 4) % 4]
            for ch, detune in enumerate((0.998, 1.002)):
                phase = 2 * np.pi * note * detune * t
                bell = np.sin(phase) + 0.23 * np.sin(phase * 2.01)
                audio[idx, ch] += 0.055 * bell * (1 - np.exp(-15*t)) * np.exp(-1.6*t)
        if i % 8 in (0, 3, 6, 7):
            drum = np.sin(2*np.pi*(root*0.5*t + 1.9*(1-np.exp(-43*t))))
            drum += 0.17 * rng.standard_normal(len(t)) * np.exp(-65*t)
            gain = (0.32 if i % 8 == 0 else 0.15) * strength
            audio[idx] += (gain * drum * np.exp(-6*t))[:, None]
    dest = MUSIC / "m8" / (name + ".ogg")
    dest.parent.mkdir(exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ar", str(RATE), "-ac", "2",
                    "-f", "f32le", "-i", "-", "-c:a", "libvorbis", "-q:a", "4", str(dest)],
                   input=np.tanh(audio).astype("<f4").tobytes(), check=True)
    print(name, dest.stat().st_size)


if __name__ == "__main__":
    for key, spec in PIECES.items():
        render(key, *spec)
