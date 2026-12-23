"""Headless unit tests for the pure engine.audio kernel."""
from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import numpy as np  # noqa: E402

from engine.audio import (  # noqa: E402
    BUS_AMBIENCE,
    BUS_MASTER,
    BUS_MUSIC,
    BUS_SFX,
    AudioMixer,
    CueSpec,
    Listener,
    MusicCue,
    MusicPlayer,
    NullBackend,
    SAMPLE_RATE,
    SoundBank,
    StemGroup,
    bandpass,
    envelope,
    fade_edges,
    highpass,
    lowpass,
    noise,
    normalize,
    pcm_to_wav,
    pitch_shift_wav_bytes,
    place,
    play_spatial,
    ray_occluded,
    solve_spatial,
    stereo_widen,
    time_axis,
)
from engine.collision import BoxWorld  # noqa: E402
from engine.core import LEGACY_RNG  # noqa: E402


class EngineAudioMixerTests(unittest.TestCase):
    def test_bus_hierarchy_and_mute(self):
        mixer = AudioMixer(NullBackend())
        self.assertTrue(mixer.boot())
        mixer.set_bus_volume(BUS_MASTER, 0.5)
        mixer.set_bus_volume(BUS_SFX, 0.4)
        self.assertAlmostEqual(mixer.effective_gain(BUS_SFX), 0.2)
        mixer.set_bus_muted(BUS_SFX, True)
        self.assertEqual(mixer.effective_gain(BUS_SFX), 0.0)
        mixer.set_bus_muted(BUS_SFX, False)
        self.assertAlmostEqual(mixer.effective_gain(BUS_SFX), 0.2)

    def test_duck_envelope_attack_hold_release_and_loop_update(self):
        mixer = AudioMixer(NullBackend())
        mixer.boot()
        mixer.set_bus_volume(BUS_MASTER, 1.0)
        mixer.set_bus_volume(BUS_AMBIENCE, 1.0)
        snd = mixer.backend.load_sound("bed")
        ch = mixer.start_loop("wind", snd, bus=BUS_AMBIENCE, volume=0.8)
        self.assertAlmostEqual(ch.left, 0.8)

        mixer.duck(BUS_AMBIENCE, factor=0.25, hold_s=0.5, attack_s=0.1, release_s=0.2)
        mixer.update(0.05)  # half-way through attack -> ~0.625 duck * 0.8 = 0.5
        self.assertAlmostEqual(ch.left, 0.8 * 0.625, places=4)

        mixer.update(0.10)  # inside hold -> 0.25 * 0.8 = 0.2
        self.assertAlmostEqual(ch.left, 0.2, places=4)

        mixer.update(0.55)  # 0.70 total -> halfway through release (0.1/0.2) -> 0.625 * 0.8
        self.assertAlmostEqual(ch.left, 0.8 * 0.625, places=4)

        mixer.update(0.20)  # finished -> back to 0.8
        self.assertAlmostEqual(ch.left, 0.8, places=4)

    def test_focus_mute_preserves_explicit_music_pause(self):
        mixer = AudioMixer(NullBackend())
        mixer.boot()
        mixer.backend.music_load("track.ogg")
        mixer.backend.music_play()
        mixer.pause_music()
        self.assertTrue(mixer.backend.music_paused)
        mixer.pause_all()
        mixer.resume_all()
        # Explicit music pause must still hold music paused after focus returns.
        self.assertTrue(mixer.backend.music_paused)
        mixer.resume_music()
        self.assertFalse(mixer.backend.music_paused)


class EngineAudioBankTests(unittest.TestCase):
    def test_lazy_warm_cooldown_voice_cap_and_rng_isolation(self):
        mixer = AudioMixer(NullBackend())
        mixer.boot()
        bank = SoundBank(mixer, seed=99)

        built = []

        def make_shot():
            built.append("shot")
            t = time_axis(0.05)
            return pcm_to_wav(np.sin(2.0 * math.pi * 440.0 * t) * 0.5)

        bank.register(
            "shot",
            make_shot,
            CueSpec(bus=BUS_SFX, cooldown_s=0.10, max_voices=2, pitch_jitter=0.06, variants=3),
        )
        self.assertEqual(built, [])
        self.assertEqual(bank.warm(), 1)
        self.assertEqual(built, ["shot"])

        rng_before = LEGACY_RNG.getstate()
        ch1 = bank.play("shot", now_s=1.00)
        ch2 = bank.play("shot", now_s=1.05)  # blocked by cooldown
        ch3 = bank.play("shot", now_s=1.12)
        ch4 = bank.play("shot", now_s=1.25)  # steals ch1 (max_voices=2)
        self.assertEqual(LEGACY_RNG.getstate(), rng_before)

        self.assertIsNotNone(ch1)
        self.assertIsNone(ch2)
        self.assertIsNotNone(ch3)
        self.assertIsNotNone(ch4)
        # Stopping oldest channel frees it for immediate reuse; total active voices stay capped at 2.
        busy_channels = [ch for ch in mixer.backend.channels if ch.busy]
        self.assertEqual(len(busy_channels), 2)
        self.assertEqual(len(bank._active["shot"]), 2)


class EngineAudioSpatialTests(unittest.TestCase):
    def test_2d_and_3d_spatial_pan_and_box_occlusion(self):
        listener = Listener.topdown(0.0, 0.0)
        right_res = solve_spatial((10.0, 0.0), listener, max_dist=20.0)
        left_res = solve_spatial((-10.0, 0.0), listener, max_dist=20.0)
        far_res = solve_spatial((25.0, 0.0), listener, max_dist=20.0)

        self.assertTrue(right_res.audible)
        self.assertGreater(right_res.pan, 0.9)
        self.assertGreater(right_res.right, right_res.left)
        self.assertLess(left_res.pan, -0.9)
        self.assertGreater(left_res.left, left_res.right)
        self.assertFalse(far_res.audible)

        # 3D camera looking +X: world +Z is to the listener's RIGHT (if right=(0,0,1))
        cam_listener = Listener.from_camera((0.0, 1.7, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0))
        inv_res = solve_spatial((8.0, 1.7, 8.0), cam_listener, max_dist=30.0, ref_dist=2.0, rolloff="inverse")
        self.assertTrue(inv_res.audible)
        self.assertGreater(inv_res.pan, 0.5)

        bw = BoxWorld([(4.0, 0.0, -2.0, 5.0, 3.0, 2.0)])
        self.assertEqual(ray_occluded((8.0, 1.0, 0.0), (0.0, 1.0, 0.0), box_world=bw), 1.0)
        self.assertEqual(ray_occluded((8.0, 1.0, 5.0), (0.0, 1.0, 5.0), box_world=bw), 0.0)

        mixer = AudioMixer(NullBackend())
        mixer.boot()
        bank = SoundBank(mixer)
        bank.register("ping", "ping.wav", CueSpec(max_dist=30.0), lazy=False)
        ch = play_spatial(bank, "ping", (8.0, 1.0, 0.0), cam_listener, box_world=bw, now_s=0.0)
        self.assertIsNotNone(ch)
        self.assertLess(ch.left, 0.45)  # attenuated by both distance and wall occlusion


class EngineAudioMusicAndSynthTests(unittest.TestCase):
    def test_music_player_cue_handoff_and_stem_crossfade(self):
        mixer = AudioMixer(NullBackend())
        mixer.boot()
        mixer.set_bus_volume(BUS_MASTER, 1.0)
        mixer.set_bus_volume(BUS_MUSIC, 1.0)
        mp = MusicPlayer(mixer, fade_out_ms=500)
        table = {
            "quiet": MusicCue("quiet.ogg", volume=0.4, fade_in_ms=500),
            "combat": MusicCue("combat.ogg", volume=0.7, fade_in_ms=200),
        }
        mp.set_cue("quiet", table)
        self.assertEqual(mp.current_path, "quiet.ogg")
        self.assertTrue(mp.busy)

        # Switching triggers fadeout first; update starts combat once fade completes.
        mp.set_cue("combat", table)
        self.assertFalse(mp.busy)
        mp.update(0.1)
        self.assertEqual(mp.current_path, "combat.ogg")
        self.assertTrue(mp.busy)

        bank = SoundBank(mixer)
        bank.register("infiltrate", "inf.ogg", lazy=False)
        bank.register("combat", "cmb.ogg", lazy=False)
        stems = StemGroup(bank, group_id="m1")
        stems.add("infiltrate", weight=1.0)
        stems.add("combat", weight=0.0)
        stems.start()
        stems.set_targets({"infiltrate": 0.0, "combat": 1.0}, fade_s=1.0)
        stems.update(0.5)
        lv = stems.levels()
        self.assertAlmostEqual(lv["infiltrate"], 0.5)
        self.assertAlmostEqual(lv["combat"], 0.5)
        stems.stop()

    def test_synth_deterministic_dsp_and_wav_roundtrip(self):
        a = noise(128, seed=42)
        b = noise(128, seed=42)
        np.testing.assert_array_equal(a, b)
        filtered = fade_edges(bandpass(lowpass(highpass(a, 100.0), 4000.0), 150.0, 3000.0))
        sig = normalize(filtered * envelope(128, 0.001, 0.002))
        buf = np.zeros(256, dtype=np.float64)
        place(buf, sig, 0.001, gain=0.8)
        stereo = stereo_widen(buf)
        wav_bytes = pcm_to_wav(stereo, rate=SAMPLE_RATE)
        self.assertTrue(wav_bytes.startswith(b"RIFF"))
        shifted = pitch_shift_wav_bytes(wav_bytes[44:], channels=2, rate=SAMPLE_RATE, ratio=1.1)
        self.assertTrue(shifted.startswith(b"RIFF"))
        self.assertLess(len(shifted), len(wav_bytes))


if __name__ == "__main__":
    unittest.main()
