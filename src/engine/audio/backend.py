"""engine.audio.backend - mixer backend abstraction and GIL-free SDL2 mixlock.

Importing this module has zero side effects (RPE6 R7): it never initialises
pygame, opens a mixer, or loads ``SDL2_mixer.dll`` at import time.
"""
from __future__ import annotations

import ctypes
import io
import os
from typing import Any

from engine.assets import load_music as _load_music, load_sound as _load_sound

__all__ = [
    "MixerBackend",
    "PygameBackend",
    "NullBackend",
    "mix_pause",
    "mix_resume",
    "mix_pause_music",
    "mix_resume_music",
]

_MIX_DLL: Any = None
_MIX_DLL_TRIED = False


def _ensure_mix_dll():
    """Lazily resolve SDL2_mixer.dll so ctypes releases the GIL on pause/resume."""
    global _MIX_DLL, _MIX_DLL_TRIED
    if _MIX_DLL_TRIED:
        return _MIX_DLL
    _MIX_DLL_TRIED = True
    try:
        import pygame
        path = os.path.join(os.path.dirname(pygame.__file__), "SDL2_mixer.dll")
        if os.path.exists(path):
            dll = ctypes.CDLL(path)
            dll.Mix_Pause.argtypes = [ctypes.c_int]
            dll.Mix_Resume.argtypes = [ctypes.c_int]
            _MIX_DLL = dll
    except Exception:
        _MIX_DLL = None
    return _MIX_DLL


def _mix_ready() -> bool:
    import pygame
    dll = _ensure_mix_dll()
    return dll is not None and bool(pygame.mixer.get_init())


def mix_pause(channel: int = -1) -> None:
    """Pause one channel (by index) or every channel (-1) without holding the GIL."""
    import pygame
    if _mix_ready():
        _MIX_DLL.Mix_Pause(int(channel))
    elif not pygame.mixer.get_init():
        return
    elif channel < 0:
        pygame.mixer.pause()
    else:
        pygame.mixer.Channel(int(channel)).pause()


def mix_resume(channel: int = -1) -> None:
    """Resume one channel (by index) or every channel (-1) without holding the GIL."""
    import pygame
    if _mix_ready():
        _MIX_DLL.Mix_Resume(int(channel))
    elif not pygame.mixer.get_init():
        return
    elif channel < 0:
        pygame.mixer.unpause()
    else:
        pygame.mixer.Channel(int(channel)).unpause()


def mix_pause_music() -> None:
    """Pause streaming music without the pygame-ce SDL/GIL deadlock."""
    import pygame
    if _mix_ready():
        _MIX_DLL.Mix_PauseMusic()
    elif pygame.mixer.get_init():
        pygame.mixer.music.pause()


def mix_resume_music() -> None:
    """Resume streaming music without the pygame-ce SDL/GIL deadlock."""
    import pygame
    if _mix_ready():
        _MIX_DLL.Mix_ResumeMusic()
    elif pygame.mixer.get_init():
        pygame.mixer.music.unpause()


class MixerBackend:
    """Abstract mixer backend interface for ``AudioMixer`` / ``MusicPlayer``."""

    def init(self, freq: int = 22050, size: int = -16, channels: int = 2,
             num_channels: int = 32, reserved_channels: int = 1) -> bool:
        raise NotImplementedError

    def quit(self) -> None:
        raise NotImplementedError

    def is_ready(self) -> bool:
        raise NotImplementedError

    def mixer_format(self) -> tuple[int, int, int] | None:
        raise NotImplementedError

    def load_sound(self, src: Any) -> Any:
        raise NotImplementedError

    def sound_raw_pcm(self, sound: Any) -> bytes | None:
        return None

    def play_sound(self, sound: Any, *, loops: int = 0, channel_idx: int | None = None,
                   fade_ms: int = 0) -> Any:
        raise NotImplementedError

    def channel_stop(self, ch: Any) -> None:
        raise NotImplementedError

    def channel_set_volume(self, ch: Any, left: float, right: float | None = None) -> None:
        raise NotImplementedError

    def channel_busy(self, ch: Any) -> bool:
        raise NotImplementedError

    def channel_sound(self, ch: Any) -> Any:
        raise NotImplementedError

    def channel_id(self, ch: Any) -> int | None:
        raise NotImplementedError

    def pause_channel(self, channel_idx: int = -1) -> None:
        raise NotImplementedError

    def resume_channel(self, channel_idx: int = -1) -> None:
        raise NotImplementedError

    def stop_all_sfx(self) -> None:
        raise NotImplementedError

    def music_load(self, src: Any) -> None:
        raise NotImplementedError

    def music_play(self, loops: int = -1, fade_ms: int = 0) -> None:
        raise NotImplementedError

    def music_stop(self) -> None:
        raise NotImplementedError

    def music_fadeout(self, ms: int) -> None:
        raise NotImplementedError

    def music_pause(self) -> None:
        raise NotImplementedError

    def music_resume(self) -> None:
        raise NotImplementedError

    def music_set_volume(self, vol: float) -> None:
        raise NotImplementedError

    def music_busy(self) -> bool:
        raise NotImplementedError


class PygameBackend(MixerBackend):
    """``pygame.mixer`` backend routed through ``engine.assets`` loaders and ``mix_*``."""

    def __init__(self, *, adopt_existing: bool = True) -> None:
        self.adopt_existing = bool(adopt_existing)
        self._owns_mixer = False

    def init(self, freq: int = 22050, size: int = -16, channels: int = 2,
             num_channels: int = 32, reserved_channels: int = 1) -> bool:
        import pygame
        already = bool(pygame.mixer.get_init())
        if not already:
            try:
                pygame.mixer.init(frequency=int(freq), size=int(size), channels=int(channels))
                self._owns_mixer = True
            except Exception:
                return False
        elif not self.adopt_existing:
            self._owns_mixer = False
        try:
            if pygame.mixer.get_num_channels() < int(num_channels):
                pygame.mixer.set_num_channels(int(num_channels))
            if int(reserved_channels) > 0:
                pygame.mixer.set_reserved(int(reserved_channels))
        except Exception:
            pass
        _ensure_mix_dll()
        return bool(pygame.mixer.get_init())

    def quit(self) -> None:
        if not self._owns_mixer:
            return
        import pygame
        try:
            if pygame.mixer.get_init():
                pygame.mixer.quit()
        except Exception:
            pass
        self._owns_mixer = False

    def is_ready(self) -> bool:
        import pygame
        return bool(pygame.mixer.get_init())

    def mixer_format(self) -> tuple[int, int, int] | None:
        import pygame
        init = pygame.mixer.get_init()
        return tuple(init) if init else None

    def load_sound(self, src: Any) -> Any:
        if not self.is_ready():
            return None
        if isinstance(src, (bytes, bytearray, memoryview)):
            return _load_sound(io.BytesIO(bytes(src)))
        if isinstance(src, str):
            return _load_sound(src, resolve=True)
        return _load_sound(src)

    def sound_raw_pcm(self, sound: Any) -> bytes | None:
        try:
            return sound.get_raw()
        except Exception:
            return None

    def play_sound(self, sound: Any, *, loops: int = 0, channel_idx: int | None = None,
                   fade_ms: int = 0) -> Any:
        if sound is None or not self.is_ready():
            return None
        import pygame
        kw = {"loops": int(loops)}
        if fade_ms > 0:
            kw["fade_ms"] = int(fade_ms)
        if channel_idx is not None:
            ch = pygame.mixer.Channel(int(channel_idx))
            ch.play(sound, **kw)
            return ch
        return sound.play(**kw)

    def channel_stop(self, ch: Any) -> None:
        if ch is not None:
            try:
                ch.stop()
            except Exception:
                pass

    def channel_set_volume(self, ch: Any, left: float, right: float | None = None) -> None:
        if ch is None:
            return
        l = max(0.0, min(1.0, float(left)))
        try:
            if right is None:
                ch.set_volume(l)
            else:
                r = max(0.0, min(1.0, float(right)))
                ch.set_volume(l, r)
        except Exception:
            pass

    def channel_busy(self, ch: Any) -> bool:
        if ch is None:
            return False
        try:
            return bool(ch.get_busy())
        except Exception:
            return False

    def channel_sound(self, ch: Any) -> Any:
        if ch is None:
            return None
        try:
            return ch.get_sound()
        except Exception:
            return None

    def channel_id(self, ch: Any) -> int | None:
        if ch is None:
            return None
        return getattr(ch, "id", None)

    def pause_channel(self, channel_idx: int = -1) -> None:
        try:
            mix_pause(int(channel_idx))
        except Exception:
            pass

    def resume_channel(self, channel_idx: int = -1) -> None:
        try:
            mix_resume(int(channel_idx))
        except Exception:
            pass

    def stop_all_sfx(self) -> None:
        import pygame
        try:
            if pygame.mixer.get_init():
                mix_resume(-1)
                pygame.mixer.stop()
        except Exception:
            pass

    def music_load(self, src: Any) -> None:
        if isinstance(src, str):
            _load_music(src, resolve=True)
        else:
            _load_music(src)

    def music_play(self, loops: int = -1, fade_ms: int = 0) -> None:
        import pygame
        pygame.mixer.music.play(loops=int(loops), fade_ms=max(0, int(fade_ms)))

    def music_stop(self) -> None:
        import pygame
        try:
            pygame.mixer.music.stop()
        except Exception:
            pass

    def music_fadeout(self, ms: int) -> None:
        import pygame
        try:
            pygame.mixer.music.fadeout(max(0, int(ms)))
        except Exception:
            pass

    def music_pause(self) -> None:
        try:
            mix_pause_music()
        except Exception:
            pass

    def music_resume(self) -> None:
        try:
            mix_resume_music()
        except Exception:
            pass

    def music_set_volume(self, vol: float) -> None:
        import pygame
        try:
            pygame.mixer.music.set_volume(max(0.0, min(1.0, float(vol))))
        except Exception:
            pass

    def music_busy(self) -> bool:
        import pygame
        try:
            return bool(pygame.mixer.music.get_busy())
        except Exception:
            return False


class _NullSound:
    __slots__ = ("source", "length_s", "raw")

    def __init__(self, source: Any, length_s: float = 0.5, raw: bytes | None = None) -> None:
        self.source = source
        self.length_s = float(length_s)
        self.raw = raw


class _NullChannel:
    __slots__ = ("id", "sound", "loops", "left", "right", "busy", "paused", "fade_ms")

    def __init__(self, idx: int) -> None:
        self.id = int(idx)
        self.sound: Any = None
        self.loops = 0
        self.left = 1.0
        self.right = 1.0
        self.busy = False
        self.paused = False
        self.fade_ms = 0


class NullBackend(MixerBackend):
    """In-memory deterministic backend for headless tests and silent runs."""

    def __init__(self) -> None:
        self.ready = False
        self.fmt = (22050, -16, 2)
        self.channels: list[_NullChannel] = []
        self.reserved = 1
        self.music_loaded: Any = None
        self.music_playing = False
        self.music_paused = False
        self.music_vol = 1.0
        self.play_log: list[tuple[Any, int, int]] = []
        self.music_log: list[tuple[str, Any]] = []

    def init(self, freq: int = 22050, size: int = -16, channels: int = 2,
             num_channels: int = 32, reserved_channels: int = 1) -> bool:
        self.fmt = (int(freq), int(size), int(channels))
        self.reserved = max(0, int(reserved_channels))
        self.channels = [_NullChannel(i) for i in range(max(1, int(num_channels)))]
        self.ready = True
        return True

    def quit(self) -> None:
        self.ready = False
        self.channels.clear()
        self.music_playing = False
        self.music_paused = False

    def is_ready(self) -> bool:
        return self.ready

    def mixer_format(self) -> tuple[int, int, int] | None:
        return self.fmt if self.ready else None

    def load_sound(self, src: Any) -> Any:
        if not self.ready:
            return None
        if isinstance(src, _NullSound):
            return src
        raw = bytes(src) if isinstance(src, (bytes, bytearray, memoryview)) else None
        return _NullSound(src, raw=raw)

    def sound_raw_pcm(self, sound: Any) -> bytes | None:
        if isinstance(sound, _NullSound) and sound.raw is not None:
            if sound.raw[:4] == b"RIFF" and len(sound.raw) > 44:
                return sound.raw[44:]
            return sound.raw
        return None

    def play_sound(self, sound: Any, *, loops: int = 0, channel_idx: int | None = None,
                   fade_ms: int = 0) -> Any:
        if not self.ready or sound is None:
            return None
        ch = None
        if channel_idx is not None:
            idx = int(channel_idx)
            if 0 <= idx < len(self.channels):
                ch = self.channels[idx]
        else:
            for cand in self.channels[self.reserved:]:
                if not cand.busy:
                    ch = cand
                    break
            if ch is None and len(self.channels) > self.reserved:
                ch = self.channels[self.reserved]
        if ch is None:
            return None
        ch.sound = sound
        ch.loops = int(loops)
        ch.busy = True
        ch.paused = False
        ch.fade_ms = int(fade_ms)
        self.play_log.append((getattr(sound, "source", sound), ch.id, int(loops)))
        return ch

    def channel_stop(self, ch: Any) -> None:
        if isinstance(ch, _NullChannel):
            ch.busy = False
            ch.paused = False
            ch.sound = None

    def channel_set_volume(self, ch: Any, left: float, right: float | None = None) -> None:
        if isinstance(ch, _NullChannel):
            ch.left = max(0.0, min(1.0, float(left)))
            ch.right = ch.left if right is None else max(0.0, min(1.0, float(right)))

    def channel_busy(self, ch: Any) -> bool:
        return bool(isinstance(ch, _NullChannel) and ch.busy)

    def channel_sound(self, ch: Any) -> Any:
        return ch.sound if isinstance(ch, _NullChannel) and ch.busy else None

    def channel_id(self, ch: Any) -> int | None:
        return ch.id if isinstance(ch, _NullChannel) else None

    def pause_channel(self, channel_idx: int = -1) -> None:
        if channel_idx < 0:
            for ch in self.channels:
                if ch.busy:
                    ch.paused = True
        elif 0 <= int(channel_idx) < len(self.channels):
            ch = self.channels[int(channel_idx)]
            if ch.busy:
                ch.paused = True

    def resume_channel(self, channel_idx: int = -1) -> None:
        if channel_idx < 0:
            for ch in self.channels:
                ch.paused = False
        elif 0 <= int(channel_idx) < len(self.channels):
            self.channels[int(channel_idx)].paused = False

    def stop_all_sfx(self) -> None:
        for ch in self.channels:
            self.channel_stop(ch)

    def music_load(self, src: Any) -> None:
        self.music_loaded = src
        self.music_log.append(("load", src))

    def music_play(self, loops: int = -1, fade_ms: int = 0) -> None:
        self.music_playing = True
        self.music_paused = False
        self.music_log.append(("play", (self.music_loaded, int(loops), int(fade_ms))))

    def music_stop(self) -> None:
        self.music_playing = False
        self.music_paused = False
        self.music_log.append(("stop", None))

    def music_fadeout(self, ms: int) -> None:
        self.music_playing = False
        self.music_paused = False
        self.music_log.append(("fadeout", int(ms)))

    def music_pause(self) -> None:
        if self.music_playing:
            self.music_paused = True
            self.music_log.append(("pause", None))

    def music_resume(self) -> None:
        if self.music_paused:
            self.music_paused = False
            self.music_log.append(("resume", None))

    def music_set_volume(self, vol: float) -> None:
        self.music_vol = max(0.0, min(1.0, float(vol)))

    def music_busy(self) -> bool:
        return bool(self.music_playing)
