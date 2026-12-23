"""engine.audio.music - cue-driven streaming music and crossfaded stem groups."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .bank import SoundBank
from .mixer import BUS_MUSIC, AudioMixer

__all__ = ["MusicCue", "MusicPlayer", "StemGroup"]


@dataclass(frozen=True, slots=True)
class MusicCue:
    """Declarative streaming track cue."""

    path: str
    volume: float = 0.5
    fade_in_ms: int = 1500
    loops: int = -1


class MusicPlayer:
    """Drives streaming music toward a target ``MusicCue`` with clean fade handoff."""

    def __init__(self, mixer: AudioMixer, *, fade_out_ms: int = 1500) -> None:
        self.mixer = mixer
        self.fade_out_ms = max(0, int(fade_out_ms))
        self._current_cue: str | None = None
        self._current_path: str | None = None
        self._target: MusicCue | None = None
        self._fading_out = False
        self._failed: set[str] = set()

    @property
    def current_cue(self) -> str | None:
        return self._current_cue

    @property
    def current_path(self) -> str | None:
        return self._current_path

    @property
    def busy(self) -> bool:
        return self.mixer.backend.music_busy()

    def set_cue(self, cue_name: str | None, table: Mapping[str, MusicCue] | None = None, *,
                cue: MusicCue | None = None) -> None:
        """Declare the desired cue; ``update(dt)`` handles fade-out then fade-in."""
        spec = cue if cue is not None else (table.get(cue_name) if table and cue_name else None)
        if spec is None or cue_name is None:
            self._current_cue = None
            self._target = None
            if self._current_path is not None and not self._fading_out:
                self.fade_out(self.fade_out_ms)
            return
        self._current_cue = cue_name
        self._target = spec
        if spec.path == self._current_path and self.busy and not self._fading_out:
            self.mixer.set_music_base_volume(spec.volume)
            return
        if self._current_path is not None and spec.path != self._current_path and not self._fading_out:
            self.fade_out(self.fade_out_ms)
            return
        self.update(0.0)

    def play(self, path: str, *, volume: float = 0.5, fade_in_ms: int = 0,
             loops: int = -1, cue_name: str | None = None) -> bool:
        """Immediately load and stream ``path`` (same path updates volume without restart)."""
        if path in self._failed:
            return False
        if path == self._current_path and self.busy and not self._fading_out:
            self.mixer.set_music_base_volume(volume)
            return True
        if not self.mixer.is_ready():
            return False
        try:
            self.mixer.backend.music_load(path)
            self.mixer.set_music_base_volume(volume)
            self.mixer.backend.music_play(loops=loops, fade_ms=fade_in_ms)
            self._current_path = path
            self._current_cue = cue_name
            self._fading_out = False
            return True
        except Exception:
            self._failed.add(path)
            return False

    def stop(self) -> None:
        self._current_cue = None
        self._current_path = None
        self._target = None
        self._fading_out = False
        self.mixer.backend.music_stop()

    def fade_out(self, ms: int | None = None) -> None:
        dur = self.fade_out_ms if ms is None else max(0, int(ms))
        if dur <= 0:
            self.mixer.backend.music_stop()
            self._current_path = None
            self._fading_out = False
            return
        self._fading_out = True
        self.mixer.backend.music_fadeout(dur)

    def update(self, dt: float = 0.0) -> None:
        """Advance pending crossfade handoff once the previous fade-out finishes."""
        del dt
        if self._fading_out and not self.busy:
            self._fading_out = False
            self._current_path = None
        if self._target is not None and not self._fading_out and not self.busy:
            spec = self._target
            self.play(
                spec.path, volume=spec.volume,
                fade_in_ms=spec.fade_in_ms, loops=spec.loops,
                cue_name=self._current_cue,
            )


class StemGroup:
    """Synchronized looping audio stems with smooth ``dt`` crossfading."""

    def __init__(self, bank: SoundBank, *, bus: str = BUS_MUSIC,
                 group_id: str = "stems") -> None:
        self.bank = bank
        self.bus = bus
        self.group_id = str(group_id)
        self._cues: dict[str, str] = {}
        self._levels: dict[str, float] = {}
        self._targets: dict[str, float] = {}
        self._fade_s = 1.5
        self._started = False

    def add(self, stem_name: str, cue_name: str | None = None, *,
            weight: float = 0.0) -> None:
        key = str(stem_name)
        self._cues[key] = str(cue_name or key)
        w = max(0.0, min(1.0, float(weight)))
        self._levels[key] = w
        self._targets[key] = w

    def start(self) -> bool:
        """Start all stems together on looping channels so phase stays aligned."""
        if self._started:
            return True
        any_ok = False
        for stem, cue in self._cues.items():
            loop_id = f"{self.group_id}:{stem}"
            ch = self.bank.start_loop(
                loop_id, cue, volume=self._levels[stem], bus=self.bus,
            )
            if ch is not None:
                any_ok = True
        self._started = any_ok
        return any_ok

    def set_targets(self, targets: Mapping[str, float], *, fade_s: float = 1.5) -> None:
        self._fade_s = max(0.0, float(fade_s))
        for stem in self._cues:
            if stem in targets:
                self._targets[stem] = max(0.0, min(1.0, float(targets[stem])))

    def levels(self) -> dict[str, float]:
        return dict(self._levels)

    def update(self, dt: float) -> None:
        if not self._cues:
            return
        if not self._started:
            self.start()
        step = 1.0 if self._fade_s <= 1e-5 else max(0.0, float(dt)) / self._fade_s
        for stem in self._cues:
            cur = self._levels[stem]
            tgt = self._targets[stem]
            if cur < tgt:
                cur = min(tgt, cur + step)
            elif cur > tgt:
                cur = max(tgt, cur - step)
            if cur != self._levels[stem]:
                self._levels[stem] = cur
                self.bank.mixer.set_loop_gain(f"{self.group_id}:{stem}", cur)

    def stop(self) -> None:
        for stem in self._cues:
            self.bank.stop_loop(f"{self.group_id}:{stem}")
        self._started = False
