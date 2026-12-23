# Subsystem: `engine.audio`

Shipped: 2026-11-27 · Boundary: pure (`E1`–`E5`, zero import side effects `R7`)

## What it is

The pure audio kernel for Retardovici Pulse Engine 6 Gold. `engine.audio` separates bus mixing, smooth `dt`-driven ducking, cue rate-limiting, 2D/3D spatialization + wall occlusion, streaming music cue transitions, and deterministic NumPy synthesis from legacy `pygame.mixer` globals.

```
engine.audio (__init__.py facade, E4)
  backend.py   MixerBackend, PygameBackend (lazy SDL2_mixer mixlock), NullBackend
  mixer.py     AudioMixer, Bus hierarchy (master -> sfx/ambience/music/voice/ui), duck envelopes
  bank.py      SoundBank, CueSpec (lazy build, warm(), cooldown_s, max_voices, pitch_jitter)
  spatial.py   Listener (2D top-down / 3D camera), solve_spatial, ray_occluded, play_spatial
  music.py     MusicCue, MusicPlayer (fade-out -> fade-in handoff), StemGroup (dt crossfades)
  synth.py     Deterministic NumPy PCM/WAV helpers & pitch shifting (no global RNG)
```

## Contracts & Guarantees

- **Zero import side effects (`R7`):** Importing `engine.audio` never calls `pygame.init()`, `pygame.mixer.init()`, or loads `SDL2_mixer.dll`. Hardware/SDL initialization happens only inside `AudioMixer.boot()` / `PygameBackend.init()`.
- **GIL-free pause/resume (`mix_pause` / `mix_resume` / `mix_pause_music` / `mix_resume_music`):** Lazily resolves `SDL2_mixer.dll` via ctypes when available so pausing channels or music releases the GIL and avoids the `pygame-ce` SDL audio-lock deadlock on alt-tab / pause.
- **Determinism:** Variation selection in `SoundBank` uses a private `random.Random(seed)` instance (never `LEGACY_RNG` or global `random`), and cooldowns/ducks/crossfades advance via explicit `dt` or `engine.core.now_s()`.
- **Headless testing:** Passing `NullBackend()` to `AudioMixer` lets unit tests verify buses, ducking, cooldowns, voice stealing, spatial pan, and music transitions with no audio hardware.

## Legacy Adapter (A-014)

- `src/audio/mixlock.py` is a thin compatibility shim re-exporting `mix_pause`/`mix_resume`/`mix_pause_music`/`mix_resume_music` from `engine.audio`.
- `src/core/config.py` registers an adopted `AudioMixer(PygameBackend(adopt_existing=True))` on `_engine_app.services` under `"audio"` without perturbing legacy `AudioManager` or replay/loop hashes.
