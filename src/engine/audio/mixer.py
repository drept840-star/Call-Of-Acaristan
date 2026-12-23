"""engine.audio.mixer - bus hierarchy, smooth dt-driven ducking, and channel ownership."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .backend import MixerBackend, PygameBackend

__all__ = [
    "BUS_MASTER",
    "BUS_SFX",
    "BUS_AMBIENCE",
    "BUS_MUSIC",
    "BUS_VOICE",
    "BUS_UI",
    "STANDARD_BUSES",
    "Bus",
    "AudioMixer",
]

BUS_MASTER = "master"
BUS_SFX = "sfx"
BUS_AMBIENCE = "ambience"
BUS_MUSIC = "music"
BUS_VOICE = "voice"
BUS_UI = "ui"
STANDARD_BUSES: tuple[str, ...] = (
    BUS_MASTER, BUS_SFX, BUS_AMBIENCE, BUS_MUSIC, BUS_VOICE, BUS_UI,
)


@dataclass(slots=True)
class _DuckEnvelope:
    target: float
    hold_s: float
    attack_s: float
    release_s: float
    elapsed: float = 0.0

    def gain(self) -> float:
        t = self.elapsed
        a = max(0.0, self.attack_s)
        h = max(0.0, self.hold_s)
        r = max(0.0, self.release_s)
        if a > 0.0 and t < a:
            u = t / a
            return 1.0 + (self.target - 1.0) * u
        if t < a + h:
            return self.target
        if r > 0.0 and t < a + h + r:
            u = (t - (a + h)) / r
            return self.target + (1.0 - self.target) * u
        return 1.0

    def finished(self) -> bool:
        total = max(0.0, self.attack_s) + max(0.0, self.hold_s) + max(0.0, self.release_s)
        return self.elapsed >= total


@dataclass(slots=True)
class Bus:
    """Named volume bus with optional parent and active duck envelopes."""

    name: str
    volume: float = 1.0
    muted: bool = False
    parent: str | None = BUS_MASTER
    _ducks: list[_DuckEnvelope] = field(default_factory=list, repr=False)

    def duck_gain(self) -> float:
        if not self._ducks:
            return 1.0
        g = 1.0
        for env in self._ducks:
            eg = env.gain()
            if eg < g:
                g = eg
        return max(0.0, min(1.0, g))

    def step(self, dt: float) -> bool:
        """Advance duck envelopes; returns True while any envelope is active."""
        if not self._ducks:
            return False
        step_dt = max(0.0, float(dt))
        kept = []
        for env in self._ducks:
            env.elapsed += step_dt
            if not env.finished():
                kept.append(env)
        self._ducks = kept
        return True


@dataclass(slots=True)
class _LoopEntry:
    channel: Any
    bus: str
    base_gain: float
    pan: float = 0.0


class AudioMixer:
    """Owns the mixer backend, bus hierarchy, smooth ducking, and active loops."""

    def __init__(self, backend: MixerBackend | None = None) -> None:
        self.backend: MixerBackend = backend if backend is not None else PygameBackend()
        self._buses: dict[str, Bus] = {
            BUS_MASTER: Bus(BUS_MASTER, volume=0.8, parent=None),
            BUS_SFX: Bus(BUS_SFX, volume=1.0, parent=BUS_MASTER),
            BUS_AMBIENCE: Bus(BUS_AMBIENCE, volume=1.0, parent=BUS_MASTER),
            BUS_MUSIC: Bus(BUS_MUSIC, volume=1.0, parent=BUS_MASTER),
            BUS_VOICE: Bus(BUS_VOICE, volume=1.0, parent=BUS_MASTER),
            BUS_UI: Bus(BUS_UI, volume=1.0, parent=BUS_MASTER),
        }
        self._named_channels: dict[str, int] = {}
        self._reserved_count = 1
        self._next_named_idx = 1
        self._loops: dict[str, _LoopEntry] = {}
        self._music_base_vol = 0.5
        self._music_paused = False
        self._focus_muted = False
        self._dirty = False

    def boot(self, freq: int = 22050, size: int = -16, channels: int = 2,
             num_channels: int = 32, reserved_channels: int = 1) -> bool:
        self._reserved_count = max(0, int(reserved_channels))
        self._next_named_idx = max(1, self._reserved_count)
        return self.backend.init(
            freq=freq, size=size, channels=channels,
            num_channels=num_channels, reserved_channels=reserved_channels,
        )

    def shutdown(self) -> None:
        self.hard_stop(include_music=True)
        self.backend.quit()

    def is_ready(self) -> bool:
        return self.backend.is_ready()

    # ── bus management ──────────────────────────────────────────────────────
    def add_bus(self, name: str, *, volume: float = 1.0, parent: str | None = BUS_MASTER) -> Bus:
        bus = Bus(name=str(name), volume=max(0.0, min(1.0, float(volume))), parent=parent)
        self._buses[bus.name] = bus
        self._dirty = True
        return bus

    def bus(self, name: str) -> Bus:
        return self._buses[name]

    def bus_names(self) -> tuple[str, ...]:
        return tuple(self._buses)

    def set_bus_volume(self, name: str, volume: float) -> float:
        b = self._buses[name]
        b.volume = max(0.0, min(1.0, float(volume)))
        self._dirty = True
        self._refresh_volumes()
        return b.volume

    def set_bus_muted(self, name: str, muted: bool) -> bool:
        b = self._buses[name]
        b.muted = bool(muted)
        self._dirty = True
        self._refresh_volumes()
        return b.muted

    def effective_gain(self, bus_name: str = BUS_SFX) -> float:
        gain = 1.0
        seen = set()
        cur: str | None = bus_name
        while cur is not None and cur not in seen:
            seen.add(cur)
            b = self._buses.get(cur)
            if b is None:
                break
            if b.muted:
                return 0.0
            gain *= b.volume * b.duck_gain()
            cur = b.parent
        return max(0.0, min(1.0, gain))

    def duck(self, bus_name: str = BUS_AMBIENCE, *, factor: float = 0.35,
             hold_s: float = 1.2, attack_s: float = 0.05, release_s: float = 0.30) -> None:
        b = self._buses.get(bus_name)
        if b is None:
            return
        env = _DuckEnvelope(
            target=max(0.0, min(1.0, float(factor))),
            hold_s=max(0.0, float(hold_s)),
            attack_s=max(0.0, float(attack_s)),
            release_s=max(0.0, float(release_s)),
        )
        b._ducks.append(env)
        self._dirty = True

    def clear_ducks(self, bus_name: str | None = None) -> None:
        if bus_name is None:
            for b in self._buses.values():
                b._ducks.clear()
        elif bus_name in self._buses:
            self._buses[bus_name]._ducks.clear()
        self._dirty = True
        self._refresh_volumes()

    # ── channels & playback ─────────────────────────────────────────────────
    def named_channel(self, name: str) -> int:
        if name not in self._named_channels:
            idx = min(self._next_named_idx, 31)
            self._named_channels[name] = idx
            self._next_named_idx += 1
        return self._named_channels[name]

    @staticmethod
    def _pan_lr(gain: float, pan: float) -> tuple[float, float]:
        p = max(-1.0, min(1.0, float(pan)))
        if abs(p) <= 1e-4:
            return gain, gain
        return gain * min(1.0, 1.0 - p), gain * min(1.0, 1.0 + p)

    def play_sound(self, sound: Any, *, bus: str = BUS_SFX, volume: float = 1.0,
                   pan: float = 0.0, loops: int = 0, channel: str | int | None = None,
                   fade_ms: int = 0) -> Any:
        if sound is None or not self.backend.is_ready():
            return None
        ch_idx: int | None
        if isinstance(channel, str):
            ch_idx = self.named_channel(channel)
        elif channel is not None:
            ch_idx = int(channel)
        else:
            ch_idx = None
        ch = self.backend.play_sound(sound, loops=loops, channel_idx=ch_idx, fade_ms=fade_ms)
        if ch is not None:
            gain = max(0.0, min(1.0, self.effective_gain(bus) * float(volume)))
            if abs(pan) <= 1e-4:
                self.backend.channel_set_volume(ch, gain)
            else:
                l, r = self._pan_lr(gain, pan)
                self.backend.channel_set_volume(ch, l, r)
        return ch

    def start_loop(self, loop_id: str, sound: Any, *, bus: str = BUS_AMBIENCE,
                   volume: float = 1.0, pan: float = 0.0, fade_ms: int = 0) -> Any:
        self.stop_loop(loop_id)
        ch = self.play_sound(sound, bus=bus, volume=volume, pan=pan, loops=-1, fade_ms=fade_ms)
        if ch is not None:
            self._loops[loop_id] = _LoopEntry(
                channel=ch, bus=bus, base_gain=float(volume), pan=float(pan),
            )
        return ch

    def set_loop_gain(self, loop_id: str, volume: float, *, pan: float | None = None) -> None:
        entry = self._loops.get(loop_id)
        if entry is None:
            return
        entry.base_gain = float(volume)
        if pan is not None:
            entry.pan = float(pan)
        self._apply_loop_entry(entry)

    def stop_loop(self, loop_id: str) -> None:
        entry = self._loops.pop(loop_id, None)
        if entry is not None:
            self.backend.channel_stop(entry.channel)

    def stop_all_loops(self) -> None:
        for lid in list(self._loops):
            self.stop_loop(lid)

    def active_loops(self) -> tuple[str, ...]:
        return tuple(self._loops)

    def _apply_loop_entry(self, entry: _LoopEntry) -> None:
        gain = max(0.0, min(1.0, self.effective_gain(entry.bus) * entry.base_gain))
        if abs(entry.pan) <= 1e-4:
            self.backend.channel_set_volume(entry.channel, gain)
        else:
            l, r = self._pan_lr(gain, entry.pan)
            self.backend.channel_set_volume(entry.channel, l, r)

    # ── music volume & pause/mute lifecycle ─────────────────────────────────
    def set_music_base_volume(self, volume: float) -> None:
        self._music_base_vol = max(0.0, min(1.0, float(volume)))
        self._apply_music_volume()

    def _apply_music_volume(self) -> None:
        vol = max(0.0, min(1.0, self.effective_gain(BUS_MUSIC) * self._music_base_vol))
        self.backend.music_set_volume(vol)

    def pause_music(self) -> None:
        self._music_paused = True
        self.backend.music_pause()

    def resume_music(self) -> None:
        if not self._music_paused:
            return
        self._music_paused = False
        if not self._focus_muted:
            self.backend.music_resume()

    def pause_all(self) -> None:
        self._focus_muted = True
        self.backend.pause_channel(-1)
        self.backend.music_pause()

    def resume_all(self) -> None:
        self._focus_muted = False
        self.backend.resume_channel(-1)
        if not self._music_paused:
            self.backend.music_resume()

    def hard_stop(self, include_music: bool = False) -> None:
        self._loops.clear()
        self.clear_ducks()
        self.backend.stop_all_sfx()
        if include_music:
            self._music_paused = False
            self.backend.music_stop()

    def _refresh_volumes(self) -> None:
        for loop_id, entry in list(self._loops.items()):
            if not self.backend.channel_busy(entry.channel):
                self._loops.pop(loop_id, None)
                continue
            self._apply_loop_entry(entry)
        self._apply_music_volume()

    def update(self, dt: float) -> None:
        """Advance bus ducking envelopes and apply live volume updates."""
        changed = self._dirty
        for b in self._buses.values():
            if b.step(dt):
                changed = True
        if changed:
            self._refresh_volumes()
            self._dirty = False
