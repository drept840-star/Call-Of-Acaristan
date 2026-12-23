"""Unit tests for the shared frame-time governor, sub-viewport GL scaling, and GPU fire3d."""
import os
import unittest

from tests.unit import _helpers  # noqa: F401  (sys.path + headless env)

import pygame

from cutscenes import fire3d
from engine3d import gl as gl_mod
from engine3d.gl_sprites import SpriteBatch
from game.perf_governor import DOWN_FRAMES, TIERS, UP_FRAMES, PerfGovernor


class PerfGovernorTests(unittest.TestCase):
    def setUp(self):
        self._saved = {k: os.environ.get(k) for k in ("ACA_FREEZE", "ACA_PERF_GOV", "ACA_M6_RES")}
        os.environ.pop("ACA_FREEZE", None)
        os.environ.pop("ACA_PERF_GOV", None)
        os.environ.pop("ACA_M6_RES", None)

    def tearDown(self):
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_steps_down_on_slow_frames_and_recovers_with_hysteresis(self):
        gov = PerfGovernor()
        t = 0.0
        for _ in range(DOWN_FRAMES + 6):
            t += 0.025  # 40 fps panic -> should step down quickly
            gov.observe("m5_td3d", now=t, dt_ms=25.0)
        self.assertGreaterEqual(gov.tier, 2)
        dropped = gov.tier
        # Recovery requires UP_FRAMES under 11.5 ms + cooldown (plus ~10 frames for EMA decay)
        for _ in range(UP_FRAMES + 40):
            t += 0.04
            gov.observe("m5_td3d", now=t, dt_ms=8.0)
        self.assertLess(gov.tier, dropped)

    def test_disabled_when_frozen_or_pinned(self):
        gov = PerfGovernor()
        os.environ["ACA_FREEZE"] = "1"
        for i in range(30):
            gov.observe("m6_train", now=float(i), dt_ms=30.0)
        self.assertEqual(gov.tier, 0)
        self.assertEqual(gov.spec()["scale"], TIERS[0]["scale"])

    def test_ignores_large_load_stalls(self):
        gov = PerfGovernor()
        gov.observe("m5_td3d", now=1.0, dt_ms=10.0)
        gov.observe("m5_td3d", now=2.0, dt_ms=450.0)
        self.assertEqual(gov.tier, 0)

    def test_steady_60fps_never_downgrades(self):
        gov = PerfGovernor()
        t = 0.0
        for _ in range(120):
            t += 1.0 / 60.0
            gov.observe("m6_train", now=t, dt_ms=16.67)
        self.assertEqual(gov.tier, 0)

    def test_host_frame_protocol_prevents_scene_ping_pong(self):
        gov = PerfGovernor()
        t = 0.0
        for _ in range(DOWN_FRAMES + 4):
            t += 0.025
            gov.begin_frame()
            gov.observe("m5_td3d", now=t)
            gov.end_frame("GAME", dt_ms=25.0, now=t)
        self.assertGreaterEqual(gov.tier, 2)
        dropped = gov.tier
        for _ in range(UP_FRAMES + 50):
            t += 0.04
            gov.begin_frame()
            gov.observe("m5_td3d", now=t)
            gov.end_frame("GAME", dt_ms=9.0, now=t)
        self.assertLess(gov.tier, dropped)

    def test_mobile_tiers_react_fast_and_apply_subviewport_with_320_floor(self):
        from unittest import mock
        from game.perf_governor import MOBILE_DOWN_FRAMES, MOBILE_TIERS

        class _FakeMobGL:
            backend = "gl"
            _mobile_fast = True
            _tex_w = 480
            w = 480
            last_scale = None
            _mobile_light_cap = 8
            _mobile_pool_cap = 8

            def set_active_scale(self, sc):
                self.last_scale = sc

        with mock.patch.dict(os.environ, {"ACA_MOBILE_3D_FAST": "1"}, clear=False):
            gov = PerfGovernor()
            t = 0.0
            for _ in range(MOBILE_DOWN_FRAMES + 2):
                t += 0.022
                gov.observe("m6_train", now=t, dt_ms=22.0)
            self.assertGreaterEqual(gov.tier, 2)
            # Push all the way to max mobile tier and confirm 320px floor clamp
            for _ in range(20):
                t += 0.024
                gov.observe("m6_train", now=t, dt_ms=24.0)
            self.assertEqual(gov.tier, len(MOBILE_TIERS) - 1)
            r = _FakeMobGL()
            gov.apply(r, resize=True)
            self.assertIsNotNone(r.last_scale)
            from game.perf_governor import MOBILE_MIN_WIDTH
            self.assertGreaterEqual(r._tex_w * r.last_scale, float(MOBILE_MIN_WIDTH) - 0.5)
            self.assertEqual(r._mobile_light_cap, MOBILE_TIERS[-1]["lights"])
            self.assertEqual(r._mobile_pool_cap, MOBILE_TIERS[-1]["pools"])

    def test_mobile_never_auto_downgrades_25d_to_2d(self):
        from unittest import mock
        from game import topdown3d
        from game.perf_governor import MOBILE_FLOOR_BREACH_FRAMES, MOBILE_TIERS

        topdown3d.reset_perf_fallback()
        with mock.patch.dict(os.environ, {"ACA_MOBILE_3D_FAST": "1"}, clear=False):
            gov = PerfGovernor()
            gov.tier = len(MOBILE_TIERS) - 1
            t = 0.0
            for scene in ("m6_train", "m5_td3d", "GAME"):
                for _ in range(MOBILE_FLOOR_BREACH_FRAMES + 10):
                    t += 0.025
                    gov.observe(scene, now=t, dt_ms=25.0)
                self.assertFalse(topdown3d.is_perf_2d_fallback())
            self.assertFalse(topdown3d.fallback_to_2d_for_perf())
            self.assertFalse(topdown3d.is_perf_2d_fallback())

    def test_mobile_boot_tier_probe_and_thermal_holddown(self):
        from unittest import mock
        from game.perf_governor import MOBILE_DOWN_FRAMES, MOBILE_UP_FRAMES

        # Oukitel WP50 profile: 4 GB RAM (~3800 MiB) + Mali-G57 MC2 -> starts at Tier 2.
        env = {
            "ACA_MOBILE_3D_FAST": "1",
            "ACA_RAM_MB": "3800",
            "ACA_GL_RENDERER": "Mali-G57 MC2",
            "ACA_MOBILE_HOLDDOWN_S": "60.0",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            gov = PerfGovernor()
            self.assertEqual(gov.spec()["scale"], 0.78)
            self.assertEqual(gov.tier, 2)
            t = 0.0
            for _ in range(MOBILE_DOWN_FRAMES + 2):
                t += 0.025
                gov.observe("m6_train", now=t, dt_ms=25.0)
            dropped = gov.tier
            self.assertGreater(dropped, 2)
            # Fast frames inside the 60 s thermal hold-down must NOT step back up.
            for _ in range(MOBILE_UP_FRAMES + 30):
                t += 0.05  # ~9 s total, well under 60 s hold-down
                gov.observe("m6_train", now=t, dt_ms=8.0)
            self.assertEqual(gov.tier, dropped)
            # Once past the 60 s hold-down, recovery is allowed.
            t += 61.0
            for _ in range(MOBILE_UP_FRAMES + 10):
                t += 0.02
                gov.observe("m6_train", now=t, dt_ms=8.0)
            self.assertLess(gov.tier, dropped)

    def test_mobile_opt_in_perf_mode_and_30fps_budget_and_presets(self):
        from unittest import mock
        from core.user_settings import SETTINGS
        from game import topdown3d
        from game.perf_governor import MOBILE_FLOOR_BREACH_FRAMES, MOBILE_TIERS

        topdown3d.reset_perf_fallback()
        orig_pm = SETTINGS.mobile_perf_mode
        orig_fps = SETTINGS.mobile_fps_cap
        orig_q = SETTINGS.mobile_quality
        try:
            # Opt-in Performance Mode enables 2.5D -> 2D fallback after sustained breach.
            SETTINGS.mobile_perf_mode = True
            SETTINGS.mobile_fps_cap = 60
            SETTINGS.mobile_quality = 0
            with mock.patch.dict(os.environ, {"ACA_MOBILE_3D_FAST": "1"}, clear=False):
                gov = PerfGovernor()
                gov._boot_probed = True
                gov.tier = len(MOBILE_TIERS) - 1
                t = 0.0
                for _ in range(MOBILE_FLOOR_BREACH_FRAMES + 10):
                    t += 0.025
                    gov.observe("m5_td3d", now=t, dt_ms=25.0)
                self.assertTrue(topdown3d.is_perf_2d_fallback())
                self.assertFalse(topdown3d.enabled())

            # Toggling Performance Mode off clears the 2D fallback.
            SETTINGS.mobile_perf_mode = False
            topdown3d.reset_perf_fallback()
            self.assertFalse(topdown3d.is_perf_2d_fallback())

            # 30 FPS battery cap: steady 28 ms frames must NOT downgrade.
            SETTINGS.mobile_fps_cap = 30
            with mock.patch.dict(os.environ, {"ACA_MOBILE_3D_FAST": "1"}, clear=False):
                gov30 = PerfGovernor()
                gov30._boot_probed = True
                gov30.tier = 0
                t = 0.0
                for _ in range(40):
                    t += 0.033
                    gov30.observe("m6_train", now=t, dt_ms=28.0)
                self.assertEqual(gov30.tier, 0)

            # Manual quality presets pin tiers (LOW=4, MEDIUM=2, HIGH=0).
            SETTINGS.mobile_fps_cap = 60
            with mock.patch.dict(os.environ, {"ACA_MOBILE_3D_FAST": "1"}, clear=False):
                for preset, expected_tier in ((1, 4), (2, 2), (3, 0)):
                    SETTINGS.mobile_quality = preset
                    gov_p = PerfGovernor()
                    gov_p.observe("m6_train", now=1.0, dt_ms=25.0)
                    self.assertEqual(gov_p.tier, expected_tier)
        finally:
            SETTINGS.mobile_perf_mode = orig_pm
            SETTINGS.mobile_fps_cap = orig_fps
            SETTINGS.mobile_quality = orig_q
            topdown3d.reset_perf_fallback()


class GLSubViewportAndFireTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not pygame.get_init():
            pygame.init()
        if pygame.display.get_surface() is None:
            pygame.display.set_mode((160, 120))

    def test_sub_viewport_keeps_fbo_identity_without_reallocation(self):
        if not gl_mod.gl_available():
            self.skipTest("OpenGL 3.3 unavailable in headless environment")
        r = gl_mod.GLRenderer(320, 240)
        try:
            fbo, col, depth = r._fbo, r._color, r._depth
            changed = r.set_active_scale(0.62)
            self.assertTrue(changed)
            self.assertIs(r._fbo, fbo)
            self.assertIs(r._color, col)
            self.assertIs(r._depth, depth)
            self.assertLess(r.w, 320)
            self.assertEqual(r._uv_scale, (r.w / 320.0, r.h / 240.0))
            r.begin()
            out = pygame.Surface((320, 240))
            r.flush_to(out, bg=(10, 12, 16), post={"bloom": 0.2})
            self.assertTrue(r.set_active_scale(1.0))
            self.assertEqual((r.w, r.h), (320, 240))
        finally:
            r.release()

    def test_fire3d_emits_zero_cpu_items_on_gl(self):
        if not gl_mod.gl_available():
            self.skipTest("OpenGL 3.3 unavailable in headless environment")
        fire3d.prewarm()
        r = gl_mod.GLRenderer(320, 240)
        try:
            r.set_camera((0.0, 2.0, -5.0), (0.0, 0.5, 0.0), 50.0)
            r.begin()
            fire3d.emit_fire(r, (0.0, 0.0, 0.0), 500.0, seed=3, size=1.0, heat=1.0)
            _gpu, cpu = SpriteBatch.partition(r._items)
            self.assertEqual(cpu, [])
        finally:
            r.release()

    def test_sub_viewport_survives_cpu_items_and_renders_nonempty(self):
        if not gl_mod.gl_available():
            self.skipTest("OpenGL 3.3 unavailable in headless environment")
        fire3d.prewarm()
        r = gl_mod.GLRenderer(320, 240)
        try:
            fbo = r._fbo
            r.set_active_scale(0.52)
            r.set_camera((0.0, 2.0, -5.0), (0.0, 0.5, 0.0), 50.0)
            r.begin()
            fire3d.emit_fire(r, (0.0, 0.0, 0.0), 500.0, seed=5, size=1.2, heat=1.0)
            r.add_line3d((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (220, 180, 90), width=2)

            def _cpu_dot(surf, sx, sy, sc, z):
                pygame.draw.circle(surf, (255, 210, 120), (int(sx), int(sy)), 4)

            r.add_sprite((0.2, 0.4, 0.0), _cpu_dot, layer=4)
            out = pygame.Surface((320, 240))
            out.fill((0, 0, 0))
            r.flush_to(out, bg=(8, 10, 14), post={"bloom": 0.2})
            self.assertIs(r._fbo, fbo)
            # Confirm image has real rendered non-background pixels
            c = out.get_at((160, 120))[:3]
            self.assertNotEqual(c, (0, 0, 0))
        finally:
            r.release()


if __name__ == "__main__":
    unittest.main()
