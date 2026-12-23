"""engine.audio - pure, zero-side-effect audio kernel for RPE6.

Provides:
  * ``AudioMixer`` & ``Bus`` hierarchy with smooth ``dt``-driven auto-ducking
  * ``PygameBackend`` (with GIL-free ``SDL2_mixer`` pause/resume) & ``NullBackend``
  * ``SoundBank`` & ``CueSpec`` (lazy build, cooldowns, voice caps, pitch variants)
  * ``Listener`` & ``solve_spatial`` / ``play_spatial`` (2D/3D panning + occlusion)
  * ``MusicPlayer`` & ``StemGroup`` (cue handoff + synchronized stem crossfades)
  * ``synth`` helpers (deterministic NumPy PCM/WAV synthesis & DSP)
"""
from __future__ import annotations

from .backend import (
    MixerBackend, NullBackend, PygameBackend,
    mix_pause, mix_pause_music, mix_resume, mix_resume_music,
)
from .bank import CueSpec, SoundBank
from .mixer import (
    BUS_AMBIENCE, BUS_MASTER, BUS_MUSIC, BUS_SFX, BUS_UI, BUS_VOICE,
    STANDARD_BUSES, AudioMixer, Bus,
)
from .music import MusicCue, MusicPlayer, StemGroup
from .spatial import Listener, SpatialResult, play_spatial, ray_occluded, solve_spatial
from .synth import (
    SAMPLE_RATE, bandpass, envelope, fade_edges, highpass, lowpass,
    noise, normalize, pcm_to_wav, pitch_shift_wav_bytes, place, stereo_widen, time_axis,
)

__all__ = [
    "AudioMixer",
    "BUS_AMBIENCE",
    "BUS_MASTER",
    "BUS_MUSIC",
    "BUS_SFX",
    "BUS_UI",
    "BUS_VOICE",
    "Bus",
    "CueSpec",
    "Listener",
    "MixerBackend",
    "MusicCue",
    "MusicPlayer",
    "NullBackend",
    "PygameBackend",
    "SAMPLE_RATE",
    "STANDARD_BUSES",
    "SoundBank",
    "SpatialResult",
    "StemGroup",
    "bandpass",
    "envelope",
    "fade_edges",
    "highpass",
    "lowpass",
    "mix_pause",
    "mix_pause_music",
    "mix_resume",
    "mix_resume_music",
    "noise",
    "normalize",
    "pcm_to_wav",
    "pitch_shift_wav_bytes",
    "place",
    "play_spatial",
    "ray_occluded",
    "solve_spatial",
    "stereo_widen",
    "time_axis",
]
