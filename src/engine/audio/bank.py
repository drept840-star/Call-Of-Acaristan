"""engine.audio.bank - cue registry, lazy sound building, cooldowns, and voice caps."""
from __future__ import annotations

from dataclasses import dataclass
import random
from typing import Any, Callable

from engine.core import now_s as _now_s

from .mixer import BUS_AMBIENCE, BUS_SFX, AudioMixer
from .synth import pitch_shift_wav_bytes

__all__ = ["CueSpec", "SoundBank"]


@dataclass(frozen=True, slots=True)
class CueSpec:
    """Playback policy for a named audio cue."""

    bus: str = BUS_SFX
    volume: float = 1.0
    cooldown_s: float = 0.0
    max_voices: int = 0
    pitch_jitter: float = 0.0
    gain_jitter: float = 0.0
    variants: int = 1
    max_dist: float = 35.0


class SoundBank:
    """Stores sound sources / lazy generators and plays cues through ``AudioMixer``."""

    def __init__(self, mixer: AudioMixer, *, seed: int = 4109) -> None:
        self.mixer = mixer
        self._rng = random.Random(int(seed))
        self._sounds: dict[str, Any] = {}
        self._lazy: dict[str, Any] = {}
        self._specs: dict[str, CueSpec] = {}
        self._last_play_s: dict[str, float] = {}
        self._last_var: dict[str, int] = {}
        self._active: dict[str, list[Any]] = {}

    def register(self, name: str, source: Any, spec: CueSpec | None = None, *,
                 lazy: bool = True) -> None:
        """Register a file path, WAV bytes, Sound object, or zero-arg generator callable."""
        key = str(name)
        if spec is not None:
            self._specs[key] = spec
        if callable(source):
            self._sounds.pop(key, None)
            self._lazy[key] = source
            if not lazy:
                self.get(key)
        elif lazy:
            self._sounds.pop(key, None)
            self._lazy[key] = source
        else:
            self._lazy.pop(key, None)
            self._sounds[key] = self._materialize(source)

    def register_many(self, items: dict[str, Any] | list[tuple[str, Any]],
                      *, spec: CueSpec | None = None, lazy: bool = True) -> None:
        pairs = items.items() if isinstance(items, dict) else items
        for name, src in pairs:
            self.register(name, src, spec=spec, lazy=lazy)

    def spec(self, name: str) -> CueSpec:
        return self._specs.get(name, CueSpec())

    def has(self, name: str) -> bool:
        return name in self._sounds or name in self._lazy

    def _materialize(self, source: Any) -> Any:
        if source is None:
            return None
        val = source() if callable(source) else source
        if val is None:
            return None
        backend = self.mixer.backend
        if not backend.is_ready():
            return None
        loaded = backend.load_sound(val)
        return loaded if loaded is not None else val

    def get(self, name: str) -> Any:
        """Return the loaded sound for ``name``, building lazy entries once on demand."""
        if name in self._sounds:
            return self._sounds[name]
        if name not in self._lazy:
            return None
        if not self.mixer.is_ready():
            return None
        src = self._lazy.pop(name)
        try:
            snd = self._materialize(src)
        except Exception:
            snd = None
        self._sounds[name] = snd
        return snd

    def warm(self, names: tuple[str, ...] | list[str] | None = None) -> int:
        """Pre-build registered lazy cues; returns the number of non-None sounds ready."""
        targets = tuple(names) if names is not None else tuple(self._lazy)
        ready = 0
        for name in targets:
            if self.get(name) is not None:
                ready += 1
        return ready

    def _variant_sound(self, name: str, base: Any, spec: CueSpec) -> Any:
        count = max(1, int(spec.variants))
        if count <= 1 or spec.pitch_jitter <= 0.0:
            return base
        last = self._last_var.get(name, -1)
        pick = self._rng.randrange(count - 1) if count > 1 else 0
        if last >= 0 and pick >= last:
            pick += 1
        self._last_var[name] = pick
        if pick == 0:
            return base
        vkey = f"{name}~{pick}"
        if vkey in self._sounds:
            return self._sounds[vkey] or base
        fmt = self.mixer.backend.mixer_format()
        raw = self.mixer.backend.sound_raw_pcm(base)
        if fmt is None or raw is None or fmt[1] != -16:
            self._sounds[vkey] = None
            return base
        step = ((pick + 1) // 2) * (1 if pick % 2 else -1) / max(1, count // 2)
        ratio = 1.0 + float(spec.pitch_jitter) * step
        try:
            wav_bytes = pitch_shift_wav_bytes(raw, channels=fmt[2], rate=fmt[0], ratio=ratio)
            snd = self.mixer.backend.load_sound(wav_bytes)
        except Exception:
            snd = None
        self._sounds[vkey] = snd
        return snd if snd is not None else base

    def _prune_active(self, name: str) -> list[Any]:
        live = [ch for ch in self._active.get(name, ()) if self.mixer.backend.channel_busy(ch)]
        self._active[name] = live
        return live

    def play(self, name: str, *, volume: float = 1.0, pan: float = 0.0,
             bus: str | None = None, loops: int = 0, channel: str | int | None = None,
             fade_ms: int = 0, now_s: float | None = None) -> Any:
        """Play ``name`` respecting cooldowns, max_voices, and pitch/gain jitter."""
        spec = self.spec(name)
        t_now = float(_now_s() if now_s is None else now_s)
        if spec.cooldown_s > 0.0:
            prev = self._last_play_s.get(name)
            if prev is not None and (t_now - prev) < spec.cooldown_s:
                return None

        base = self.get(name)
        if base is None:
            return None

        if spec.max_voices > 0:
            live = self._prune_active(name)
            while len(live) >= spec.max_voices:
                oldest = live.pop(0)
                self.mixer.backend.channel_stop(oldest)

        snd = self._variant_sound(name, base, spec)
        gain_jit = 1.0 - max(0.0, min(0.95, spec.gain_jitter)) * self._rng.random()
        vol = float(volume) * spec.volume * gain_jit
        ch = self.mixer.play_sound(
            snd, bus=(bus or spec.bus), volume=vol, pan=pan,
            loops=loops, channel=channel, fade_ms=fade_ms,
        )
        if ch is not None:
            self._last_play_s[name] = t_now
            if spec.max_voices > 0:
                self._active.setdefault(name, []).append(ch)
        return ch

    def start_loop(self, loop_id: str, name: str, *, volume: float = 1.0,
                   pan: float = 0.0, bus: str | None = None, fade_ms: int = 0) -> Any:
        snd = self.get(name)
        if snd is None:
            return None
        spec = self.spec(name)
        use_bus = bus or (spec.bus if name in self._specs else BUS_AMBIENCE)
        return self.mixer.start_loop(
            loop_id, snd, bus=use_bus, volume=float(volume) * spec.volume,
            pan=pan, fade_ms=fade_ms,
        )

    def stop_loop(self, loop_id: str) -> None:
        self.mixer.stop_loop(loop_id)

    def stop_all_loops(self) -> None:
        self.mixer.stop_all_loops()

    def clear(self) -> None:
        self.stop_all_loops()
        self._sounds.clear()
        self._lazy.clear()
        self._specs.clear()
        self._last_play_s.clear()
        self._last_var.clear()
        self._active.clear()
