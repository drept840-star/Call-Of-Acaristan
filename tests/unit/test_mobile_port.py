"""Unit tests for the Android / Mobile port overhaul (FPS, touch, resolution)."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = Path(__file__).resolve().parents[2]
SRC = str(ROOT / "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

import pygame  # noqa: E402

from core import config  # noqa: E402
from core.user_settings import SETTINGS  # noqa: E402
from game import input_adapter  # noqa: E402
from mobile import TouchOverlay, android_display_size, preview_window_size  # noqa: E402


class _FakeJoy:
    def __init__(self, name: str, buttons: int, axes: list[float]):
        self._name = name
        self._buttons = buttons
        self._axes = axes

    def init(self):
        pass

    def quit(self):
        pass

    def get_name(self):
        return self._name

    def get_numbuttons(self):
        return self._buttons

    def get_numaxes(self):
        return len(self._axes)

    def get_axis(self, i):
        return self._axes[i]

    def get_button(self, i):
        return 0


class TestMobilePlatformAndFill(unittest.TestCase):
    def test_android_display_size_normalizes_landscape_and_aspect(self):
        # 20:9 phone in landscape
        self.assertEqual(android_display_size(2400, 1080), (1556, 700))
        # Portrait pre-rotation boot metrics still yield landscape 700p
        self.assertEqual(android_display_size(1080, 2400), (1556, 700))
        # 16:9 phone
        self.assertEqual(android_display_size(1920, 1080), (1244, 700))
        # Clamped narrow / ultra-wide
        self.assertEqual(android_display_size(800, 700), (1000, 700))
        self.assertEqual(android_display_size(3600, 1000), (1750, 700))

    def test_preview_window_size_keeps_700p_height_on_1080p(self):
        w, h = preview_window_size(1920, 1080)
        self.assertGreaterEqual(h, 700)
        self.assertLessEqual(w, 1920)

    def test_letterbox_and_window_to_canvas_modes(self):
        prev_mode = SETTINGS.mobile_fill_mode
        try:
            # Desktop PC stays strictly 10:7 regardless of mobile_fill_mode.
            with mock.patch.dict(os.environ, {"ACA_PLATFORM": "pc"}, clear=False):
                SETTINGS.mobile_fill_mode = 1
                self.assertEqual(config.letterbox_rect(1556, 700), (278, 0, 1000, 700))

            # Mobile WIDE / FULL / FIT modes + exact window_to_canvas round-trip.
            with mock.patch.dict(os.environ, {"ACA_PLATFORM": "mobile"}, clear=False):
                SETTINGS.mobile_fill_mode = 0  # WIDE (16:9)
                ox, oy, sw, sh = config.letterbox_rect(1556, 700)
                self.assertEqual((oy, sh), (0, 700))
                self.assertEqual(sw, 1244)
                self.assertEqual(ox, (1556 - 1244) // 2)
                self.assertEqual(config.window_to_canvas(ox, 0, (1556, 700)), (0, 0))
                self.assertEqual(config.window_to_canvas(ox + sw // 2, 350, (1556, 700)), (500, 350))
                self.assertEqual(config.window_to_canvas(ox + sw, 700, (1556, 700)), (1000, 700))

                SETTINGS.mobile_fill_mode = 1  # FULL (edge-to-edge)
                self.assertEqual(config.letterbox_rect(1556, 700), (0, 0, 1556, 700))
                self.assertEqual(config.window_to_canvas(778, 350, (1556, 700)), (500, 350))

                SETTINGS.mobile_fill_mode = 2  # FIT (exact 10:7)
                self.assertEqual(config.letterbox_rect(1556, 700), (278, 0, 1000, 700))
                self.assertEqual(config.window_to_canvas(278 + 500, 350, (1556, 700)), (500, 350))
        finally:
            SETTINGS.mobile_fill_mode = prev_mode


class TestTouchOverlayAndInput(unittest.TestCase):
    def setUp(self):
        pygame.display.set_mode((1556, 700))
        self.ov = TouchOverlay()
        self._prev_fill = SETTINGS.mobile_fill_mode
        SETTINGS.mobile_fill_mode = 0

    def tearDown(self):
        SETTINGS.mobile_fill_mode = self._prev_fill

    def test_android_menu_tap_updates_pointer_and_emits_same_frame_click(self):
        with mock.patch.dict(os.environ, {"ANDROID_PRIVATE": "/tmp/test_android"}, clear=False):
            self.ov.set_state("MENU")
            ev_down = pygame.event.Event(pygame.FINGERDOWN, finger_id=7, x=0.5, y=0.5)
            consumed, emitted = self.ov.process_event(ev_down, "MENU")
            self.assertTrue(consumed)
            self.assertEqual(len(emitted), 1)
            self.assertEqual(emitted[0].type, pygame.MOUSEBUTTONDOWN)
            self.assertEqual(emitted[0].button, 1)
            self.assertEqual(self.ov.pointer_canvas(), (500, 350))

            # Drag updates pointer and emits slider-compatible MOUSEMOTION(buttons=(1,0,0))
            ev_move = pygame.event.Event(pygame.FINGERMOTION, finger_id=7, x=0.6, y=0.5)
            consumed_m, emitted_m = self.ov.process_event(ev_move, "MENU")
            self.assertTrue(consumed_m)
            self.assertEqual(emitted_m[0].type, pygame.MOUSEMOTION)
            self.assertEqual(emitted_m[0].buttons, (1, 0, 0))
            self.assertGreater(self.ov.pointer_canvas()[0], 500)

            # Duplicate SDL2 touch-mouse event is suppressed on Android
            dup = pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(778, 350), button=1, touch=True)
            c_dup, e_dup = self.ov.process_event(dup, "MENU")
            self.assertTrue(c_dup)
            self.assertEqual(e_dup, [])

            # Release emits MOUSEBUTTONUP
            ev_up = pygame.event.Event(pygame.FINGERUP, finger_id=7, x=0.6, y=0.5)
            consumed_u, emitted_u = self.ov.process_event(ev_up, "MENU")
            self.assertTrue(consumed_u)
            self.assertEqual(emitted_u[0].type, pygame.MOUSEBUTTONUP)

    def test_combat_held_fire_and_floating_stick_and_modal_passthrough(self):
        with mock.patch.dict(os.environ, {"ANDROID_PRIVATE": "/tmp/test_android"}, clear=False):
            self.ov.set_state("GAME")
            self.ov._ensure_layout(1556, 700)
            fire = next(b for b in self.ov._buttons if b.id == "fire")

            # Press FIRE -> held_mouse_buttons()[0] is True
            ev_fire = pygame.event.Event(
                pygame.FINGERDOWN, finger_id=1, x=fire.cx / 1556.0, y=fire.cy / 700.0
            )
            c1, e1 = self.ov.process_event(ev_fire, "GAME")
            self.assertTrue(c1)
            self.assertEqual(e1[0].type, pygame.MOUSEBUTTONDOWN)
            self.assertEqual(self.ov.held_mouse_buttons(), (True, False, False))

            # Floating left stick anywhere in left zone (e.g. x=0.22, y=0.45)
            ev_st = pygame.event.Event(pygame.FINGERDOWN, finger_id=2, x=0.22, y=0.45)
            self.ov.process_event(ev_st, "GAME")
            ev_st_m = pygame.event.Event(pygame.FINGERMOTION, finger_id=2, x=0.30, y=0.45)
            self.ov.process_event(ev_st_m, "GAME")
            self.assertIn(pygame.K_d, self.ov.forced_keys())

            # Focus loss releases all held touches cleanly
            ev_blur = pygame.event.Event(pygame.ACTIVEEVENT, gain=0, state=1)
            _cb, eb = self.ov.process_event(ev_blur, "GAME")
            self.assertEqual(self.ov.held_mouse_buttons(), (False, False, False))
            self.assertEqual(self.ov.forced_keys(), frozenset())
            self.assertTrue(any(ev.type == pygame.MOUSEBUTTONUP for ev in eb))

            # Modal UI inside GAME routes taps straight to UI as clicks
            self.ov.set_state("GAME", modal_ui=True)
            ev_pad = pygame.event.Event(pygame.FINGERDOWN, finger_id=3, x=0.5, y=0.5)
            cm, em = self.ov.process_event(ev_pad, "GAME")
            self.assertTrue(cm)
            self.assertEqual(em[0].type, pygame.MOUSEBUTTONDOWN)
            self.assertEqual(self.ov.pointer_canvas(), (500, 350))

    def test_prerendered_draw_has_no_fullscreen_layer(self):
        surf = pygame.display.get_surface()
        self.ov.set_state("GAME")
        self.ov.draw(surf)
        self.assertFalse(hasattr(self.ov, "_layer"))
        self.assertTrue(all(b.surf_idle is not None and b.surf_hot is not None for b in self.ov._buttons))

    def test_accelerometer_joystick_is_ignored(self):
        accel = _FakeJoy("Android Accelerometer", buttons=0, axes=[0.95, 0.1, 0.0])
        self.assertTrue(input_adapter._is_sensor_joystick(accel))
        real_pad = _FakeJoy("Xbox Wireless Controller", buttons=12, axes=[0.0, 0.0])
        self.assertFalse(input_adapter._is_sensor_joystick(real_pad))


class TestMobileZeroLagAndTouchDismiss(unittest.TestCase):
    def test_save_system_stat_ttl_invalidates_on_save(self):
        import tempfile
        from core import save_system

        prev_file = save_system.SAVE_FILE
        try:
            with tempfile.TemporaryDirectory() as td:
                save_system.SAVE_FILE = os.path.join(td, "save_test.json")
                save_system._LOAD_CACHE.update(key=None, data=None, path=None, checked_at=0.0)
                with mock.patch("core.save_system.os.stat", wraps=os.stat) as st_mock:
                    d1 = save_system.load_data()
                    calls_after_first = st_mock.call_count
                    for _ in range(10):
                        save_system.load_data()
                    # Subsequent calls within TTL perform zero os.stat syscalls.
                    self.assertEqual(st_mock.call_count, calls_after_first)
                    d1["slots"][0]["occupied"] = True
                    d1["slots"][0]["progress"] = "m2"
                    save_system.save_data(d1)
                    d2 = save_system.load_data()
                    self.assertTrue(d2["slots"][0]["occupied"])
                    self.assertEqual(d2["slots"][0]["progress"], "m2")
        finally:
            save_system.SAVE_FILE = prev_file
            save_system._LOAD_CACHE.update(key=None, data=None, path=None, checked_at=0.0)

    def test_software_renderer_vectorized_emit_renders_pixels(self):
        from engine3d.core import Mesh, SoftwareRenderer, box

        r = SoftwareRenderer(160, 100)
        r.set_camera((0.0, 1.5, -4.0), (0.0, 1.0, 0.0), 50.0)
        m = Mesh()
        for cx in (-1.2, 0.0, 1.2):
            m.add(box(0.9, 0.9, 0.9, (200, 120, 60), center=(cx, 1.0, 0.0)))
        r.bake(m)
        r.set_lights([{"pos": (0.0, 3.0, -2.0), "color": (255, 220, 160), "intensity": 1.2, "range": 10.0}])
        surf = pygame.Surface((160, 100))
        surf.fill((0, 0, 0))
        r.begin()
        r.add_static()
        r.add_dynamic(m.verts, [(f[0], f[1], f[2], f[3], None, f[4]) for f in m.faces])
        r.flush(surf)
        # Verify non-black pixels were rasterized by the vectorized emitter.
        self.assertNotEqual(surf.get_at((80, 50))[:3], (0, 0, 0))
        # Also verify parity against _emit_scalar on the same dynamic mesh.
        surf_ref = pygame.Surface((160, 100))
        surf_ref.fill((0, 0, 0))
        r.begin()
        r._emit_scalar(m.verts, [(f[0], f[1], f[2], f[3], None, f[4]) for f in m.faces],
                       dynamic_light=r.light)
        r.flush(surf_ref)
        c_vec = surf.get_at((80, 50))[:3]
        c_ref = surf_ref.get_at((80, 50))[:3]
        self.assertTrue(all(abs(a - b) <= 2 for a, b in zip(c_vec, c_ref)),
                        f"vectorized {c_vec} vs scalar {c_ref}")

    def test_m4_and_m5_dialogues_accept_click_advance(self):
        from missions.m4 import flow as m4_flow
        from missions.m5 import flow as m5_flow

        click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(500, 350), button=1)

        prev_m4 = dict(m4_flow._m4_dlg)
        try:
            m4_flow._m4_dlg.update(
                active=True,
                beats=[{"type": "line", "speaker": "MARU", "text": "Hold the door."}],
                index=0,
                char_idx=2,
            )
            m4_flow.handle_dialogue_event(click)
            self.assertEqual(m4_flow._m4_dlg["char_idx"], len("Hold the door."))
        finally:
            m4_flow._m4_dlg.clear()
            m4_flow._m4_dlg.update(prev_m4)

        prev_m5 = dict(m5_flow._m5_dlg)
        try:
            m5_flow._m5_dlg.update(
                active=True,
                beats=[{"speaker": "MARU", "text": "Move now."}],
                index=0,
                char_idx=1,
            )
            m5_flow.handle_dialogue_event(click)
            self.assertEqual(m5_flow._m5_dlg["char_idx"], len("Move now."))
        finally:
            m5_flow._m5_dlg.clear()
            m5_flow._m5_dlg.update(prev_m5)

    def test_mobile_3d_fast_caps_cutscene_buffer_and_bypasses_cpu_post(self):
        from cutscenes import m6fx3d, m6world3d, post3d

        prev_r = dict(m6world3d._cache["r"])
        try:
            with mock.patch.dict(os.environ, {"ACA_MOBILE_3D_FAST": "1", "ACA_FAST_2D": "1"}, clear=False):
                m6world3d._cache["r"].clear()
                r, buf = m6world3d.rend(640, 345)
                self.assertLessEqual(r.w, 448)
                self.assertEqual(buf.get_size(), (r.w, r.h))
                # present_crisp single-pass scale works cleanly
                dst = pygame.Surface((1000, 500))
                m6fx3d.present_crisp(buf, dst)
                # post3d.apply_post returns early without mutating surface
                test_s = pygame.Surface((64, 64))
                test_s.fill((120, 130, 140))
                post3d.apply_post(test_s, {"vignette": 0.8, "grain": 0.5}, 1000, "test")
                self.assertEqual(test_s.get_at((0, 0))[:3], (120, 130, 140))
        finally:
            m6world3d._cache["r"].clear()
            m6world3d._cache["r"].update(prev_r)

    def test_2d_twin_stick_aim_assist_and_360_tap_lock(self):
        from types import SimpleNamespace
        from core.state import STATE
        from mobile import aim_assist

        ov = TouchOverlay()
        ov.set_state("GAME", combat_ctx={
            "is_3d": False, "has_molotov": False, "has_brick": False,
            "can_swap_wep": False, "near_interact": False, "is_walk": False,
        })
        ov._ensure_layout(1556, 700)
        # No misleading ADS button in 2D top-down mode!
        self.assertIsNone(ov._find_button_by_id("ads"))
        self.assertIsNotNone(ov._find_button_by_id("fire"))

        prev_p, prev_e, prev_w, prev_d = STATE.player, STATE.enemies, STATE.walls, STATE.doors
        prev_cx, prev_cy, prev_aa = STATE.camera_x, STATE.camera_y, SETTINGS.aim_assist
        try:
            STATE.camera_x, STATE.camera_y = 0.0, 0.0
            STATE.walls, STATE.doors = [], []
            STATE.player = SimpleNamespace(rect=pygame.Rect(480, 330, 40, 40), angle=0.0)
            STATE.player_dead = False
            # Enemy directly to the LEFT of player (impossible to hit under old right-half cursor!)
            STATE.enemies = [SimpleNamespace(rect=pygame.Rect(240, 330, 40, 40), hp=100)]
            SETTINGS.aim_assist = True

            # Quick-tap 360° auto-lock snaps straight onto the enemy on the left!
            with mock.patch.dict(os.environ, {"ACA_TD_2D": "1"}, clear=False):
                aim = aim_assist.compute_2d_aim(ov, "GAME", force_360_snap=True)
            self.assertIsNotNone(aim)
            self.assertEqual(aim, (260, 350))
            self.assertTrue(aim_assist.lock_state()["active"])
            self.assertTrue(aim_assist.lock_state()["strong"])
        finally:
            STATE.player, STATE.enemies, STATE.walls, STATE.doors = prev_p, prev_e, prev_w, prev_d
            STATE.camera_x, STATE.camera_y, SETTINGS.aim_assist = prev_cx, prev_cy, prev_aa
            aim_assist.clear_lock()

    def test_3d_tap_to_toggle_ads_and_reload_untoggles(self):
        pygame.display.set_mode((1556, 700))
        ov = TouchOverlay()
        with mock.patch.dict(os.environ, {"ANDROID_PRIVATE": "/tmp/test_android"}, clear=False):
            ov.set_state("GAME", combat_ctx={
                "is_3d": True, "has_molotov": False, "has_brick": False,
                "can_swap_wep": True, "near_interact": False, "is_walk": False,
            })
            ov._ensure_layout(1556, 700)
            ads = ov._find_button_by_id("ads")
            rld = ov._find_button_by_id("reload")
            self.assertIsNotNone(ads)
            self.assertIsNotNone(rld)

            # First tap toggles ADS ON and keeps it ON after finger up.
            c1, e1 = ov.process_event(
                pygame.event.Event(pygame.FINGERDOWN, finger_id=10, x=ads.cx / 1556.0, y=ads.cy / 700.0),
                "GAME",
            )
            self.assertTrue(c1)
            self.assertTrue(ov.ads_toggled())
            self.assertEqual(e1[0].type, pygame.MOUSEBUTTONDOWN)
            self.assertEqual(e1[0].button, 3)
            _c2, e2 = ov.process_event(
                pygame.event.Event(pygame.FINGERUP, finger_id=10, x=ads.cx / 1556.0, y=ads.cy / 700.0),
                "GAME",
            )
            self.assertTrue(ov.ads_toggled())
            self.assertEqual(e2, [])
            self.assertEqual(ov.held_mouse_buttons()[2], True)

            # Tapping Reload automatically untoggles ADS!
            _c3, e3 = ov.process_event(
                pygame.event.Event(pygame.FINGERDOWN, finger_id=11, x=rld.cx / 1556.0, y=rld.cy / 700.0),
                "GAME",
            )
            self.assertFalse(ov.ads_toggled())
            self.assertTrue(any(ev.type == pygame.MOUSEBUTTONUP and ev.button == 3 for ev in e3))

    def test_rig_bombing_mobile_caps_resolution_and_caches_wrecks(self):
        from core.state import STATE
        from missions import walking_attack3d as wa

        prev_scene = wa._SCENE
        try:
            wa._SCENE = None
            with mock.patch.dict(os.environ, {"ACA_MOBILE_3D_FAST": "1", "ACARISTAN_RENDERER": "software"}, clear=False):
                surf = pygame.Surface((1000, 700))
                STATE.walk_attack_active = True
                STATE.walk_attack_timer = 1950
                STATE.walk_boat_active = True
                STATE.walk_boat_x = 400.0
                STATE.rig_status = ["DESTROYED", "DESTROYED", "DESTROYED"]
                STATE.walk_missiles = []
                wa.draw_oilrig_attack_3d(surf, STATE, (1410, 990, 1850))
                self.assertIsNotNone(wa._SCENE)
                self.assertLessEqual(wa._SCENE.w, 360)
                self.assertEqual(len(wa._SCENE._wreck_cache), 3)
        finally:
            wa._SCENE = prev_scene


class TestMobilePortFixesBatch(unittest.TestCase):
    def test_offcenter_fire_tap_keeps_lock_without_flinging_crosshair(self):
        from types import SimpleNamespace
        from core.state import STATE
        from mobile import aim_assist

        pygame.display.set_mode((1556, 700))
        ov = TouchOverlay()
        prev_p, prev_e, prev_w, prev_d = STATE.player, STATE.enemies, STATE.walls, STATE.doors
        prev_cx, prev_cy, prev_aa = STATE.camera_x, STATE.camera_y, SETTINGS.aim_assist
        try:
            with mock.patch.dict(
                os.environ,
                {"ANDROID_PRIVATE": "/tmp/test_android", "ACA_TD_2D": "1"},
                clear=False,
            ):
                STATE.camera_x, STATE.camera_y = 0.0, 0.0
                STATE.walls, STATE.doors = [], []
                STATE.player = SimpleNamespace(rect=pygame.Rect(480, 330, 40, 40), angle=0.0)
                STATE.player_dead = False
                STATE.enemies = [SimpleNamespace(rect=pygame.Rect(240, 330, 40, 40), hp=100)]
                SETTINGS.aim_assist = True

                ov.set_state("GAME", combat_ctx={
                    "is_3d": False, "has_molotov": True, "has_brick": False,
                    "can_swap_wep": False, "near_interact": False, "is_walk": False,
                })
                ov._ensure_layout(1556, 700)
                fire = ov._find_button_by_id("fire")
                self.assertIsNotNone(fire)

                # Tap far off-center (bottom-right edge) inside FIRE button:
                # previously this emitted fmag ~0.85 pointing bottom-right and flung
                # the crosshair away from the enemy on the left!
                tap_x = (fire.cx + fire.radius * 0.80) / 1556.0
                tap_y = (fire.cy + fire.radius * 0.45) / 700.0
                ov.process_event(
                    pygame.event.Event(pygame.FINGERDOWN, finger_id=21, x=tap_x, y=tap_y),
                    "GAME",
                )
                self.assertEqual(ov.fire_stick_vector()[:3], (0.0, 0.0, 0.0))
                aim = aim_assist.compute_2d_aim(ov, "GAME")
                self.assertEqual(aim, (260, 350))
                self.assertTrue(aim_assist.lock_state()["active"])
                self.assertEqual(aim_assist.locked_enemy_2d(), (260.0, 350.0))
        finally:
            STATE.player, STATE.enemies, STATE.walls, STATE.doors = prev_p, prev_e, prev_w, prev_d
            STATE.camera_x, STATE.camera_y, SETTINGS.aim_assist = prev_cx, prev_cy, prev_aa
            aim_assist.clear_lock()

    def test_25d_aim_projection_roundtrips_with_topdown3d_mouse_world(self):
        from game import topdown3d as td
        from mobile import aim_assist

        cam = td.CAMS["MISSION1"]
        cam_x, cam_y = 200.0, 150.0
        ex, ey = 460.0, 390.0
        with mock.patch("game.topdown3d.active_cam", return_value=cam):
            sx, sy = aim_assist._world_to_canvas_2d(ex, ey, cam_x, cam_y, h=1.2)
            view = td.View(cam, cam_x + 500.0, cam_y + 350.0)
            wx, wy = view.ground((sx, sy), 1.2)
            self.assertAlmostEqual(wx, ex, delta=1.5)
            self.assertAlmostEqual(wy, ey, delta=1.5)

    def test_3d_aim_assist_pulls_toward_target_for_both_yaw_conventions(self):
        from types import SimpleNamespace
        from mobile import aim_assist

        prev_aa = SETTINGS.aim_assist
        try:
            SETTINGS.aim_assist = True
            # M7 Raid convention: fwd=(+sin y, 0, +cos y), yaw_sign=+1.0
            # Enemy slightly to the RIGHT (+X) at z=+12 -> yaw must INCREASE toward target.
            raid_sc = SimpleNamespace(
                yaw=0.0, pitch=0.0, firing=True, aiming=False, dying=False,
                brain=SimpleNamespace(enemies=[{"alive": True, "hp": 100, "pos": (1.5, 0.0, 12.0)}]),
            )
            ok = aim_assist.apply_3d_aim_assist(
                raid_sc, 0.016,
                camera=((0.0, 1.5, 0.0), (0.0, 1.5, 10.0), 60.0),
                yaw_sign=1.0, pitch_sign=1.0,
            )
            self.assertTrue(ok)
            self.assertGreater(raid_sc.yaw, 0.0)
            self.assertTrue(aim_assist.is_3d_target_under_reticle())

            # M6 Train convention: fwd=(+sin y, 0, -cos y), screen-right is -X, yaw_sign=-1.0
            # Enemy to screen-RIGHT (-X) at z=-12 -> yaw must DECREASE toward target.
            train_sc = SimpleNamespace(
                yaw=0.0, pitch=0.0, firing=True, aiming=False, dying=False,
                guards=[{"alive": True, "active": True, "hp": 100, "pos": (-1.5, 0.0, -12.0)}],
            )
            ok2 = aim_assist.apply_3d_aim_assist(
                train_sc, 0.016,
                camera=((0.0, 1.5, 0.0), (0.0, 1.5, -10.0), 60.0),
                yaw_sign=-1.0, pitch_sign=1.0, yaw_clamp=(-60.0, 60.0),
            )
            self.assertTrue(ok2)
            self.assertLess(train_sc.yaw, 0.0)
        finally:
            SETTINGS.aim_assist = prev_aa
            aim_assist.clear_lock()

    def test_molotov_and_brick_buttons_appear_and_molotov_emits_k_g(self):
        from core.state import STATE
        from mobile import aim_assist

        prev_m = getattr(STATE, "active_mission", "MISSION1")
        prev_b = getattr(STATE, "player_bottles", 0)
        prev_br = getattr(STATE, "_m1_bricks", 0)
        try:
            STATE.active_mission = "MISSION1"
            STATE.player_bottles = 2
            STATE._m1_bricks = 2
            ctx = aim_assist.combat_context("GAME")
            self.assertTrue(ctx["has_molotov"])
            self.assertTrue(ctx["has_brick"])

            ov = TouchOverlay()
            ov.set_state("GAME", combat_ctx=ctx)
            ov._ensure_layout(1556, 700)
            mol = ov._find_button_by_id("molotov")
            brk = ov._find_button_by_id("brick")
            self.assertIsNotNone(mol)
            self.assertIsNotNone(brk)
            self.assertEqual(mol.key, pygame.K_g)
            self.assertEqual(brk.key, pygame.K_q)
        finally:
            STATE.active_mission = prev_m
            STATE.player_bottles = prev_b
            STATE._m1_bricks = prev_br

    def test_weapon_switch_button_appears_for_os12_and_k9_and_swaps(self):
        from types import SimpleNamespace
        from core.state import STATE
        from entities import weapons
        from mobile import aim_assist

        prev = (
            STATE.active_mission, STATE.os12_unlocked, STATE.k9_unlocked,
            STATE.mission3_sidearm_acquired, STATE.current_weapon,
            STATE.weapon_swap_timer, STATE.weapon_swap_pending,
            STATE.player, STATE.player_dead, STATE.player_disarmed,
        )
        try:
            STATE.player = SimpleNamespace(rect=pygame.Rect(100, 100, 32, 32))
            STATE.player_dead = False
            STATE.player_disarmed = False
            STATE.weapon_swap_timer = 0
            STATE.weapon_swap_pending = None

            # M2 with OS-12 unlocked -> WEP button appears and swaps pistol -> os12
            STATE.active_mission = "MISSION2"
            STATE.os12_unlocked = True
            STATE.k9_unlocked = False
            STATE.current_weapon = "pistol"
            ctx_m2 = aim_assist.combat_context("GAME")
            self.assertTrue(ctx_m2["can_swap_wep"])
            ov = TouchOverlay()
            ov.set_state("GAME", combat_ctx=ctx_m2)
            ov._ensure_layout(1556, 700)
            wep = ov._find_button_by_id("wep")
            self.assertIsNotNone(wep)
            self.assertEqual(wep.key, pygame.K_q)
            weapons.switch_weapon()
            self.assertEqual(STATE.weapon_swap_pending, "os12")

            # M4 with K-9 unlocked (even without M3 session flag) -> swaps k9_smg -> pistol
            STATE.active_mission = "MISSION4"
            STATE.os12_unlocked = False
            STATE.k9_unlocked = True
            STATE.mission3_sidearm_acquired = False
            STATE.current_weapon = "k9_smg"
            STATE.weapon_swap_timer = 0
            STATE.weapon_swap_pending = None
            ctx_m4 = aim_assist.combat_context("GAME")
            self.assertTrue(ctx_m4["can_swap_wep"])
            weapons.switch_weapon()
            self.assertEqual(STATE.weapon_swap_pending, "pistol")
        finally:
            (
                STATE.active_mission, STATE.os12_unlocked, STATE.k9_unlocked,
                STATE.mission3_sidearm_acquired, STATE.current_weapon,
                STATE.weapon_swap_timer, STATE.weapon_swap_pending,
                STATE.player, STATE.player_dead, STATE.player_disarmed,
            ) = prev

    def test_modern_button_first_tap_without_prior_hover(self):
        from ui.widgets import ModernButton

        btn = ModernButton(100, 200, "QUIT TO MENU")
        self.assertFalse(btn.is_hovered)
        ev = pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(150, 220), button=1)
        self.assertTrue(btn.is_clicked(ev, (150, 220)))
        # Tap outside must NOT fire even after is_hovered became True
        self.assertFalse(btn.is_clicked(ev, (10, 10)))

    def test_upload_os_canvas_pos_wide_and_full_and_arm_touch_and_esc_pause(self):
        from ui import upload_os

        pygame.display.set_mode((1516, 700))
        prev_fill = SETTINGS.mobile_fill_mode
        try:
            with mock.patch.dict(os.environ, {"ACA_PLATFORM": "mobile"}, clear=False):
                # FULL (19.5:9): Y must NOT be divided by sw/WIDTH!
                SETTINGS.mobile_fill_mode = 1
                cx, cy = upload_os._canvas_pos((758, 474))
                self.assertAlmostEqual(cx, 500, delta=2)
                self.assertAlmostEqual(cy, 474, delta=2)

                # WIDE (16:9): Y must stay 1:1 at 700p height!
                SETTINGS.mobile_fill_mode = 0
                cx2, cy2 = upload_os._canvas_pos((758, 474))
                self.assertAlmostEqual(cx2, 500, delta=2)
                self.assertAlmostEqual(cy2, 474, delta=2)

                # M3 PHASE_ARM accepts touch/mouse hold & ESC returns "pause"
                upload_os.start_upload_os(profile=upload_os.PROFILE_M3)
                upload_os._os_phase = upload_os.PHASE_ARM
                upload_os.handle_upload_os_event(
                    pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(500, 350), button=1)
                )
                self.assertTrue(upload_os._arm_holding)
                upload_os.handle_upload_os_event(
                    pygame.event.Event(pygame.MOUSEBUTTONUP, pos=(500, 350), button=1)
                )
                self.assertFalse(upload_os._arm_holding)
                res = upload_os.handle_upload_os_event(
                    pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode="")
                )
                self.assertEqual(res, "pause")

                # Desktop ESC also returns "pause" so player is never locked inside Upload OS
                upload_os._os_phase = upload_os.PHASE_DESKTOP
                res2 = upload_os.handle_upload_os_event(
                    pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode="")
                )
                self.assertEqual(res2, "pause")
        finally:
            if upload_os.is_upload_os_active():
                upload_os.deactivate_upload_os()
            SETTINGS.mobile_fill_mode = prev_fill

    def test_modal_ui_finger_sets_held_mouse_button_for_m7_choice(self):
        pygame.display.set_mode((1556, 700))
        ov = TouchOverlay()
        with mock.patch.dict(os.environ, {"ANDROID_PRIVATE": "/tmp/test_android"}, clear=False):
            ov.set_state("GAME", modal_ui=True)
            ov.process_event(pygame.event.Event(pygame.FINGERDOWN, finger_id=31, x=0.3, y=0.5), "GAME")
            self.assertEqual(ov.held_mouse_buttons()[0], True)
            ov.process_event(pygame.event.Event(pygame.FINGERUP, finger_id=31, x=0.3, y=0.5), "GAME")
            self.assertEqual(ov.held_mouse_buttons()[0], False)

    def test_android_textinput_bridges_to_keydown_unicode(self):
        pygame.display.set_mode((1556, 700))
        ov = TouchOverlay()
        with mock.patch.dict(os.environ, {"ANDROID_PRIVATE": "/tmp/test_android"}, clear=False):
            ev = pygame.event.Event(pygame.TEXTINPUT, text="ab")
            consumed, emitted = ov.process_event(ev, "MULTIPLAYER")
            self.assertTrue(consumed)
            self.assertEqual([e.unicode for e in emitted], ["a", "b"])

    def test_scene_specific_mobile_layouts_cover_m6_m7_m8_and_defusal(self):
        pygame.display.set_mode((1556, 700))
        ov = TouchOverlay()
        with mock.patch.dict(os.environ, {"ANDROID_PRIVATE": "/tmp/test_android"}, clear=False):
            # M8 Flight: FLARE (K_f), no left stick
            ov.set_state("GAME", combat_ctx={"is_3d": True, "scene_mode": "m8_flight"})
            ov._ensure_layout(1556, 700)
            self.assertFalse(ov._has_move_stick())
            self.assertEqual(ov._find_button_by_id("flare").key, pygame.K_f)

            # M8 Ridge: non-toggle ZOOM (RMB) + holdable BREATH (LSHIFT)
            ov.set_state("GAME", combat_ctx={"is_3d": True, "scene_mode": "m8_ridge"})
            ov._ensure_layout(1556, 700)
            zoom = ov._find_button_by_id("zoom")
            self.assertFalse(zoom.toggle_ads)
            self.assertEqual(zoom.mouse_button, 3)
            self.assertEqual(ov._find_button_by_id("breath").key, pygame.K_LSHIFT)

            # M8 Chase: DODGE (K_SPACE) + stick-flick emits KEYDOWN(K_d)
            ov.set_state("GAME", combat_ctx={"is_3d": True, "scene_mode": "m8_chase"})
            ov._ensure_layout(1556, 700)
            self.assertEqual(ov._find_button_by_id("dodge").key, pygame.K_SPACE)
            ov.process_event(pygame.event.Event(pygame.FINGERDOWN, finger_id=40, x=0.15, y=0.6), "GAME")
            _c, em = ov.process_event(pygame.event.Event(pygame.FINGERMOTION, finger_id=40, x=0.28, y=0.6), "GAME")
            self.assertTrue(any(e.type == pygame.KEYDOWN and e.key == pygame.K_d for e in em))

            # M6 Yard: melee on K_f
            ov.set_state("GAME", combat_ctx={"is_3d": True, "scene_mode": "m6_yard"})
            ov._ensure_layout(1556, 700)
            self.assertEqual(ov._find_button_by_id("yard_melee").key, pygame.K_f)

            # M7 Raid & M8 Walk3D: toggle crouch K_c
            ov.set_state("GAME", combat_ctx={"is_3d": True, "scene_mode": "m7_raid"})
            ov._ensure_layout(1556, 700)
            crch = ov._find_button_by_id("crouch")
            self.assertTrue(crch.toggle_key)
            ov.process_event(pygame.event.Event(pygame.FINGERDOWN, finger_id=41, x=crch.cx / 1556.0, y=crch.cy / 700.0), "GAME")
            self.assertIn(pygame.K_c, ov.forced_keys())

            # M7 Farm: ACT (K_SPACE) + USE (K_e)
            ov.set_state("GAME", combat_ctx={"is_3d": False, "scene_mode": "m7_farm"})
            ov._ensure_layout(1556, 700)
            self.assertEqual(ov._find_button_by_id("act").key, pygame.K_SPACE)
            self.assertEqual(ov._find_button_by_id("use").key, pygame.K_e)

            # Defusal MP: BUY (K_b) + DROP (K_g) + TAB
            ov.set_state("MULTIPLAYER", mp_live=True, combat_ctx={"is_3d": True, "scene_mode": "mp_defusal"})
            ov._ensure_layout(1556, 700)
            self.assertEqual(ov._find_button_by_id("buy").key, pygame.K_b)
            self.assertEqual(ov._find_button_by_id("drop").key, pygame.K_g)
            self.assertEqual(ov._find_button_by_id("tab").key, pygame.K_TAB)

            # Cutscene: II pause button (K_ESCAPE), no dead SKIP label; MENU hides BACK
            ov.set_state("CUTSCENE")
            ov._ensure_layout(1556, 700)
            self.assertEqual(ov._find_button_by_id("pause").key, pygame.K_ESCAPE)
            ov.set_state("MENU")
            ov._ensure_layout(1556, 700)
            self.assertIsNone(ov._find_button_by_id("back"))

    def test_match_screen_wants_menu_cursor_when_buy_open(self):
        from ui.match_screen import MatchScreen

        ms = MatchScreen.__new__(MatchScreen)
        ms.mode = "playing"
        ms.paused = False
        ms._buy_open = True
        ms._composing = False
        ms._howto = False
        ms._session_phase = "playing"
        self.assertTrue(ms.wants_menu_cursor())

    def test_mobile_exclusive_75pct_campaign_hp_scaling(self):
        from entities.player import Player
        from mobile import scale_campaign_hp

        with mock.patch.dict(os.environ, {"ACA_PLATFORM": "pc"}, clear=False):
            self.assertEqual(scale_campaign_hp(100), 100)
            self.assertEqual(scale_campaign_hp(115), 115)
            p_pc = Player(0, 0, max_hp=100)
            self.assertEqual(p_pc.max_hp, 100)

        with mock.patch.dict(os.environ, {"ACA_PLATFORM": "mobile"}, clear=False):
            self.assertEqual(scale_campaign_hp(100), 175)
            self.assertEqual(scale_campaign_hp(115), 201)
            self.assertEqual(scale_campaign_hp(200), 350)
            p_mob = Player(0, 0, max_hp=100)
            self.assertEqual(p_mob.max_hp, 175)
            self.assertEqual(p_mob.hp, 175)
            # Multiplayer / wing handoff explicitly opts out of re-scaling.
            p_mp = Player(0, 0, max_hp=100, scale_mobile=False)
            self.assertEqual(p_mp.max_hp, 100)

    def test_voice_mobile_map_and_fast_numpy_radio_dsp(self):
        import json
        import tempfile
        import numpy as np
        from audio import voice

        # Verify fast NumPy radio DSP produces valid non-empty int16 stereo PCM.
        t = np.linspace(0.0, 0.25, 11025, dtype=np.float32)
        tone = (np.sin(2.0 * np.pi * 600.0 * t) * 16000.0).astype("<i2")
        stereo = np.repeat(tone, 2).tobytes()
        out = voice._radio_samples_fast_np(stereo, 44100, 2, seed=42)
        self.assertGreater(len(out), len(tone) * 2)

        # Verify mobile_voice_map.json deterministic loader.
        prev_files = voice._files
        try:
            with tempfile.TemporaryDirectory() as td:
                fake_ogg = Path(td) / "VO_001.ogg"
                fake_ogg.write_bytes(b"OggS")
                (Path(td) / "mobile_voice_map.json").write_text(
                    json.dumps({"lines": {"VO_001": "VO_001.ogg"}, "deaths": {}}),
                    encoding="utf-8",
                )
                with mock.patch.object(voice, "_voice_dir", return_value=td):
                    voice._files = None
                    voice._scan_files()
                    self.assertEqual(voice._files.get("VO_001"), str(fake_ogg))
        finally:
            voice._files = prev_files

    def test_2d_menu_silences_menu_egg_phone_ringing(self):
        from ui import menu_egg

        menu_egg.reset_session()
        with mock.patch.dict(os.environ, {"ACA_MENU_2D": "1"}, clear=False):
            menu_egg.update(25.0)
            self.assertFalse(menu_egg._egg.phone_ringing)
            self.assertIsNone(menu_egg.brief_override())
            self.assertFalse(
                menu_egg.handle_keydown(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_p))
            )

    def test_android_icons_spec_and_mobile_strings_overlay(self):
        import json

        android_dir = ROOT / "mobile" / "android"
        spec_txt = (android_dir / "buildozer.spec").read_text(encoding="utf-8")
        self.assertIn("icon.filename", spec_txt)
        self.assertIn("icon.adaptive_foreground.filename", spec_txt)
        self.assertIn("presplash.filename", spec_txt)
        for fn in ("icon.png", "icon_fg.png", "icon_bg.png", "presplash.png"):
            self.assertTrue((android_dir / fn).is_file(), f"Missing {fn}")

        mob_str_path = ROOT / "src" / "game" / "content" / "strings" / "mobile_en.json"
        mob_strings = json.loads(mob_str_path.read_text(encoding="utf-8"))
        self.assertEqual(mob_strings.get("hud.molotovs"), "MOLOTOVS  [MOL]")
        self.assertIn("TAP", mob_strings.get("cutscene.space_to_continue", ""))

    def test_mobile_gl_2mrt_no_aux_small_pbo_and_char_lift(self):
        from engine3d import Light, Renderer, box, gl as gl_mod

        if not gl_mod.gl_available():
            self.skipTest("OpenGL 3.3 unavailable in headless environment")
        with mock.patch.dict(
            os.environ,
            {"ACA_MOBILE_3D_FAST": "1", "ACA_MOBILE_PBO": "1", "ACA_FREEZE": "0"},
            clear=False,
        ):
            r = Renderer(640, 448)
            try:
                self.assertTrue(r._mobile_fast)
                self.assertIsNone(r._aux)
                self.assertLessEqual(r.w, 480)
                r.light = Light((0.4, 0.8, 0.4), ambient=0.4, diffuse=0.6)
                m = box(1.0, 1.0, 1.0, (200, 80, 60), center=(0, 0.5, 0))
                r.bake(m)
                r.set_camera((0, 2.0, -4.0), (0, 0.5, 0), fov=55)
                dst = pygame.Surface((1000, 700))
                for _ in range(3):
                    r.begin()
                    r.add_static()
                    r.flush_to(dst, bg=(12, 18, 28), post={"desat": 0.2})
                st = r.stats
                self.assertEqual(st.get("readback_size"), (r.w, r.h))
                self.assertEqual(st.get("readback_bytes"), r.w * r.h * 4)
                self.assertTrue(st.get("pbo"))
                px = dst.get_at((500, 350))[:3]
                self.assertGreater(sum(px), 25)
            finally:
                r.release()

    def test_mobile_gles_lazy_context_switching_skips_2d_frames(self):
        from engine3d import gles

        class _FakeCtx:
            info = {"GL_VERSION": "OpenGL ES 3.0"}

            def __init__(self):
                self.entered = 0
                self.exited = 0

            def __enter__(self):
                self.entered += 1

            def __exit__(self, *args):
                self.exited += 1

        prev_ctx = gles._ACTIVE_GLES_CTX
        prev_acq = gles._CTX_ACQUIRED
        try:
            fake = _FakeCtx()
            gles.register_context(fake)
            self.assertTrue(gles.is_acquired())
            # Yield once after a 3D frame
            self.assertTrue(gles.yield_to_display())
            self.assertEqual(fake.exited, 1)
            self.assertFalse(gles.is_acquired())
            # Subsequent 2D frame yield is an O(1) no-op
            self.assertFalse(gles.yield_to_display())
            self.assertEqual(fake.exited, 1)
            # Next 3D frame lazily reacquires
            self.assertTrue(gles.ensure_acquired())
            self.assertEqual(fake.entered, 1)
            self.assertTrue(gles.is_acquired())
        finally:
            gles._ACTIVE_GLES_CTX = prev_ctx
            gles._CTX_ACQUIRED = prev_acq

    def test_mobile_fast_lightmap_half_res_single_pass(self):
        from engine.lighting.lightmap import LightMap, falloff_sprite

        lm = LightMap()
        lamp = falloff_sprite(120, (255, 210, 140))
        surf = pygame.Surface((400, 300))
        surf.fill((180, 180, 180))
        with mock.patch.dict(os.environ, {"ACA_FAST_LIGHT": "1"}, clear=False):
            lm.apply(surf, (40, 44, 52), [(lamp, (80, 30))])
        lit = surf.get_at((200, 150))[:3]
        dark = surf.get_at((10, 10))[:3]
        self.assertGreater(sum(lit), sum(dark) + 120)
        self.assertIn((200, 150), lm._half_maps)

    def test_mobile_perf_hud_tracks_min_fps_and_tier(self):
        ov = TouchOverlay()
        surf = pygame.display.get_surface()
        with mock.patch.dict(os.environ, {"ACA_MOBILE_PERF": "1"}, clear=False):
            for ms in (16.6, 16.6, 21.0, 16.6):
                ov.record_perf(ms, 2.0, 8.0, 1.0, 1.5)
            self.assertAlmostEqual(ov._perf_min_fps, 1000.0 / 21.0, places=1)
            rect = ov._draw_perf_hud(surf)
            self.assertIsNotNone(rect)

    def test_mobile_scene_fast_paths_oil_rig_and_m6_perf(self):
        from cutscenes.oil_rig_3d import OilRigCutscene
        from missions.m6 import perf as m6_perf

        with mock.patch.dict(
            os.environ,
            {"ACA_MOBILE_3D_FAST": "1", "ACA_FREEZE": "0"},
            clear=False,
        ):
            m6_perf.reset()
            self.assertLessEqual(m6_perf.base_scale(), 0.48)
            cut = OilRigCutscene(640, 448)
            try:
                self.assertEqual(len(cut._sea_cells), 16 * 12)
                dst = pygame.Surface((640, 448))
                cut.render(dst, 1000)
                self.assertIsNotNone(cut.r)
            finally:
                if hasattr(cut.r, "release"):
                    cut.r.release()
                m6_perf.reset()

    def test_egl_cpp_pbo_get_buffer_sub_data_and_prog_cache_present(self):
        egl_cpp = (ROOT / "mobile" / "android" / "recipes" / "glcontext" / "src" / "glcontext" / "egl.cpp").read_text(encoding="utf-8")
        self.assertIn("shim_glGetBufferSubData", egl_cpp)
        self.assertIn("glMapBufferRange", egl_cpp)
        self.assertIn("shim_glUseProgram", egl_cpp)
        self.assertIn("g_cached_prog", egl_cpp)
        recipe_py = (ROOT / "mobile" / "android" / "recipes" / "glcontext" / "__init__.py").read_text(encoding="utf-8")
        self.assertIn("3.1.1", recipe_py)

    def test_ost_music_and_asset_loaders_pass_absolute_paths_for_android_sdl(self):
        from engine.assets import loaders

        seen: list[str] = []
        with mock.patch("pygame.mixer.music.load", side_effect=lambda p: seen.append(p)):
            loaders.load_music("assets/music/ost/01_call_of_acaristan.mp3")
        self.assertEqual(len(seen), 1)
        self.assertTrue(os.path.isabs(seen[0]), f"Expected abs path for Android SDL_RWFromFile, got {seen[0]!r}")

        seen.clear()
        with (
            mock.patch("pygame.mixer.music.load", side_effect=lambda p: seen.append(p)),
            mock.patch("pygame.mixer.music.play"),
        ):
            ok = config.audio.play_music("assets/music/ost/01_call_of_acaristan.mp3", volume=0.4)
            config.audio.stop_music()
        self.assertTrue(ok)
        self.assertEqual(len(seen), 1)
        self.assertTrue(os.path.isabs(seen[0]), f"Expected abs path in play_music, got {seen[0]!r}")

    def test_m7_choice_mobile_two_step_prevents_accidental_ending_pick(self):
        from core.state import STATE
        from missions.m7 import choice as m7_choice

        prev_route = getattr(STATE, "m8_route", None)
        t_val = [1000]
        ptr = [(0, 0), False]
        try:
            with (
                mock.patch.dict(os.environ, {"ACA_PLATFORM": "mobile"}, clear=False),
                mock.patch.object(m7_choice, "_now_ms", side_effect=lambda: t_val[0]),
                mock.patch.object(m7_choice, "_mouse", side_effect=lambda: (ptr[0], ptr[1])),
            ):
                m7_choice.begin(lambda: None)
                # Tap during 900 ms grace period must be ignored completely
                t_val[0] = 1400
                ptr[0], ptr[1] = m7_choice.BAYS[0].center, True
                m7_choice.update()
                self.assertEqual(m7_choice._S["sel"], -1)
                self.assertEqual(m7_choice._S["done_at"], 0)
                ptr[1] = False
                m7_choice.update()

                # After grace period, tapping bay 0 tunes ONLY (never transmits!)
                t_val[0] = 2200
                ptr[0], ptr[1] = m7_choice.BAYS[0].center, True
                m7_choice.update()
                self.assertEqual(m7_choice._S["sel"], 0)
                self.assertEqual(m7_choice._S["done_at"], 0)
                ptr[1] = False
                m7_choice.update()

                # Player can freely switch to bay 1 without locking
                t_val[0] = 2600
                ptr[0], ptr[1] = m7_choice.BAYS[1].center, True
                m7_choice.update()
                self.assertEqual(m7_choice._S["sel"], 1)
                self.assertEqual(m7_choice._S["done_at"], 0)
                ptr[1] = False
                m7_choice.update()

                # Only tapping TRANSMIT commits the tuned ending
                t_val[0] = 3000
                ptr[0], ptr[1] = m7_choice._tx_rect().center, True
                m7_choice.update()
                self.assertGreater(m7_choice._S["done_at"], 0)
                self.assertEqual(STATE.m8_route, "revenge")
        finally:
            STATE.m8_route = prev_route

    def test_radio_comms_card_cache_and_chase_set_put_cull(self):
        from ui import radio as radio_ui
        from missions.m8.revenge import chase_set as CS

        surf = pygame.Surface((400, 200))
        radio_ui._COMMS_CACHE.clear()
        r1 = radio_ui.draw_comms_card(surf, "BODI", "Watch the barn roof.", x=10, y=10)
        self.assertIsNotNone(r1)
        self.assertEqual(len(radio_ui._COMMS_CACHE), 1)
        # Second identical call reuses cached surface without growing cache
        r2 = radio_ui.draw_comms_card(surf, "BODI", "Watch the barn roof.", x=10, y=10, alpha=180)
        self.assertEqual(r1, r2)
        self.assertEqual(len(radio_ui._COMMS_CACHE), 1)

        # Verify chase_set.put_wheeled skips wheel sub-meshes past 42m on _mobile_fast
        class _FakeMobR:
            _mobile_fast = True
            frustum_cull = True
            cam = (0.0, 10.0, 0.0)
            packed = 0

            def visible_sphere(self, pos, rad):
                return True

            def pack(self, verts, faces, smooth_deg=0.0):
                import numpy as np
                return np.zeros((3, 12), dtype=np.float32)

            def add_packed(self, arr):
                self.packed += 1

            def add_rigid(self, rows, rot, pos):
                self.packed += 1

        fr = _FakeMobR()
        CS.put_wheeled(fr, "gun_truck", (0.0, 0.0, 90.0))
        self.assertEqual(fr.packed, 1)  # body only, wheels skipped at 90 m

    def test_save_system_lock_blocks_all_disk_writes(self):
        import tempfile
        from core import save_system

        with tempfile.TemporaryDirectory() as td:
            save_path = os.path.join(td, "save_data.json")
            orig_path = save_system.SAVE_FILE
            orig_slot = save_system._current_slot
            orig_locked = save_system.is_save_locked()
            try:
                save_system.SAVE_FILE = save_path
                save_system.set_save_locked(False)
                save_system.start_new_campaign(0)
                save_system.save_mission_complete("MISSION_7", "Mission 7 complete", 120,
                                                  flags={"m8_route": "duty"}, slot_index=0)
                with open(save_path, "rb") as _fh:
                    before_bytes = _fh.read()

                # Lock saves (simulates Settings -> Jump tab)
                save_system.set_save_locked(True)
                self.assertTrue(save_system.is_save_locked())
                save_system.start_new_campaign(0)
                save_system.set_slot_progress("m1", slot_index=0, checkpoint="start")
                save_system.set_slot_flags({"m8_route": "revenge"}, slot_index=0)
                save_system.save_mission_complete("MISSION_1", "Overwritten?", 1, slot_index=0)
                self.assertFalse(save_system.save_mission_complete_record("m1", 1, slot_index=0))
                self.assertFalse(save_system.save_data({"current_slot": 2, "slots": []}))

                with open(save_path, "rb") as _fh:
                    after_bytes = _fh.read()
                self.assertEqual(before_bytes, after_bytes, "save_data.json was modified while save-locked!")

                # Unlocking restores normal saving
                save_system.set_save_locked(False)
                save_system.set_slot_progress("m8", slot_index=0, checkpoint="mansion")
                with open(save_path, "rb") as _fh:
                    unlocked_bytes = _fh.read()
                self.assertNotEqual(before_bytes, unlocked_bytes)
            finally:
                save_system.set_save_locked(orig_locked)
                save_system.SAVE_FILE = orig_path
                save_system._current_slot = orig_slot
                save_system._LOAD_CACHE["key"] = None

    def test_settings_jump_tab_targets_valid_and_renders(self):
        from core.dev_jumps import DEV_JUMPS
        from ui import system as ui_sys

        self.assertEqual(len(ui_sys.SETTINGS_TABS), 7)
        self.assertEqual(ui_sys.SETTINGS_TABS[6], "JUMP")
        total_items = 0
        for gi, (g_label, items) in enumerate(ui_sys.SETTINGS_JUMP_GROUPS):
            self.assertTrue(g_label)
            for j_key, j_title, j_sub in items:
                self.assertIn(j_key, DEV_JUMPS, f"Unknown jump target {j_key!r} in group {g_label}")
                total_items += 1
            ui_sys.draw_settings(
                6, 0, 0, 80, 70, 80, False, 0, 6, True, True, True,
                50, False, False, 50, 50, False, False, 0,
                jump_group=gi, save_locked=(gi % 2 == 1),
            )
            self.assertEqual(len(ui_sys.settings_jump_group_rects), len(ui_sys.SETTINGS_JUMP_GROUPS))
            self.assertEqual(len(ui_sys.settings_jump_item_rects), len(items))
        self.assertGreaterEqual(total_items, 50)

    def test_settings_jump_progressive_unlocks(self):
        import tempfile
        from core import save_system
        from ui import system as ui_sys

        # Every jump target in SETTINGS_JUMP_GROUPS must declare an unlock requirement.
        for g_label, items in ui_sys.SETTINGS_JUMP_GROUPS:
            for j_key, _j_title, _j_sub in items:
                self.assertIn(j_key, ui_sys.JUMP_REQUIREMENTS,
                              f"Missing JUMP_REQUIREMENTS entry for {j_key!r} ({g_label})")

        with tempfile.TemporaryDirectory() as tmp:
            orig_path = save_system.SAVE_FILE
            orig_slot = save_system._current_slot
            orig_locked = save_system.is_save_locked()
            try:
                save_system.SAVE_FILE = os.path.join(tmp, "save_data.json")
                save_system.set_save_locked(False)
                save_system._LOAD_CACHE["key"] = None
                save_system._LOAD_CACHE["data"] = None

                # Fresh save: nothing unlocked, all 6 group tabs locked.
                unlocked0 = save_system.get_unlocked_missions()
                self.assertEqual(unlocked0, set())
                for gi in range(len(ui_sys.SETTINGS_JUMP_GROUPS)):
                    ok, _tot = ui_sys.jump_group_progress(gi, unlocked0)
                    self.assertEqual(ok, 0)

                # Completing M1 unlocks m0/walk/m1-* only (not M2+).
                save_system.start_new_campaign(0)
                save_system.save_mission_complete_record("MISSION1", "05:00", slot_index=0)
                u1 = save_system.get_unlocked_missions()
                self.assertTrue(ui_sys.is_jump_unlocked("m0", u1))
                self.assertTrue(ui_sys.is_jump_unlocked("walk", u1))
                self.assertTrue(ui_sys.is_jump_unlocked("m1-game", u1))
                self.assertTrue(ui_sys.is_jump_unlocked("m1-safe", u1))
                self.assertFalse(ui_sys.is_jump_unlocked("m2", u1))
                self.assertFalse(ui_sys.is_jump_unlocked("m3-game", u1))
                self.assertEqual(ui_sys.jump_group_progress(0, u1), (4, 10))
                self.assertEqual(ui_sys.jump_group_progress(1, u1)[0], 0)

                # Starting a new campaign on slot 0 keeps earned jumps unlocked.
                save_system.start_new_campaign(0)
                u_after_reset = save_system.get_unlocked_missions()
                self.assertTrue(ui_sys.is_jump_unlocked("m1-game", u_after_reset))

                # Completing M8 Revenge unlocks M8 REV but NOT M8 DUTY, even if
                # another slot chose Duty at M7 radio without finishing M8 yet.
                save_system.start_new_campaign(1)
                save_system.set_slot_flags({"m8_route": "duty"}, slot_index=1)
                save_system.save_mission_complete(
                    "MISSION_8", "Mission 8 - The Call", "40:00",
                    flags={"mission8_complete": True, "mission8_revenge_complete": True, "m8_route": "revenge"},
                    slot_index=0,
                )
                u_rev = save_system.get_unlocked_missions()
                self.assertTrue(ui_sys.is_jump_unlocked("m7-choice", u_rev))
                self.assertTrue(ui_sys.is_jump_unlocked("m8-kill", u_rev))
                self.assertFalse(ui_sys.is_jump_unlocked("m8-duty", u_rev))
                self.assertEqual(ui_sys.jump_group_progress(4, u_rev), (10, 10))
                self.assertEqual(ui_sys.jump_group_progress(5, u_rev)[0], 0)

                # Completing M8 Duty unlocks M8 DUTY while keeping M8 REV unlocked.
                save_system.save_mission_complete(
                    "MISSION_8", "Mission 8 - The Call", "42:00",
                    flags={"mission8_complete": True, "mission8_duty_complete": True, "m8_route": "duty"},
                    slot_index=1,
                )
                u_both = save_system.get_unlocked_missions()
                self.assertTrue(ui_sys.is_jump_unlocked("m8-kill", u_both))
                self.assertTrue(ui_sys.is_jump_unlocked("m8-ridge", u_both))

                # Legacy M8 completion saved without m8_route unlocks both routes.
                legacy = {
                    "version": 1, "current_slot": 0, "completed_missions": [],
                    "slots": [{
                        "slot": 0, "occupied": True,
                        "last_completed_mission": "MISSION_8",
                        "flags": {"mission8_complete": True},
                    }],
                }
                u_leg = save_system.get_unlocked_missions(legacy)
                self.assertIn("MISSION8_REVENGE", u_leg)
                self.assertIn("MISSION8_DUTY", u_leg)

                # draw_settings renders locked, partial, and full states cleanly.
                for state_set in (set(), u1, u_both):
                    for gi in range(len(ui_sys.SETTINGS_JUMP_GROUPS)):
                        ui_sys.draw_settings(
                            6, 0, 0, 80, 70, 80, False, 0, 6, True, True, True,
                            50, False, False, 50, 50, False, False, 0,
                            jump_group=gi, save_locked=False,
                            unlocked_missions=state_set,
                        )
            finally:
                save_system.set_save_locked(orig_locked)
                save_system.SAVE_FILE = orig_path
                save_system._current_slot = orig_slot
                save_system._LOAD_CACHE["key"] = None
                save_system._LOAD_CACHE["data"] = None

    def test_low_ram_detection_voice_lru_and_topdown3d_cull(self):
        import numpy as np
        from audio import voice as _voice
        from core import runtime_perf
        from engine3d import box
        from game import topdown3d as td
        from mobile import platform as mob_plat

        with mock.patch.dict(os.environ, {"ANDROID_PRIVATE": "/tmp/t", "ACA_RAM_MB": "3072"}, clear=False):
            self.assertEqual(mob_plat.device_ram_mb(), 3072)
            self.assertTrue(mob_plat.is_low_ram())
            bw, _bh = td.buffer_res(td.CAMS["MISSION1"])
            self.assertLessEqual(bw, 416)

            # Voice LRU caps at 6 entries on 3-4 GB RAM devices
            _voice.trim_cache(keep_active=False)
            for i in range(15):
                _voice._cache_put(_voice._clean, f"VO_TEST_{i}", object())
            self.assertLessEqual(len(_voice._clean), 6)
            _voice.trim_cache(keep_active=False)
            self.assertEqual(len(_voice._clean), 0)

        with mock.patch.dict(os.environ, {"ANDROID_PRIVATE": "/tmp/t", "ACA_RAM_MB": "8192"}, clear=False):
            self.assertFalse(mob_plat.is_low_ram())

        # topdown3d.put() skips off-screen meshes via visible_sphere
        class _FakeR:
            _mobile_fast = True
            packed = 0

            def visible_sphere(self, pos, rad):
                return pos[0] < 10.0

            def pack(self, verts, faces):
                return np.ones((6, 12), dtype=np.float32)

            def add_packed(self, arr):
                self.packed += 1

        fr = _FakeR()
        cache = {}
        m = box(1.0, 1.0, 1.0, (120, 120, 120))
        td.put(fr, m, (2.0, 0.0, 0.0), cache=cache)
        td.put(fr, m, (50.0, 0.0, 0.0), cache=cache)  # off-screen -> culled
        self.assertEqual(fr.packed, 1)

        # trim_mobile_memory runs cleanly
        runtime_perf.trim_mobile_memory(force=True)

    def test_hardware_buckets_gpu_classification_and_wp50_profile(self):
        from mobile import platform as mp

        for mb, expected in ((2048, "ultra_low"), (3800, "low"), (5800, "mid"), (8192, "high")):
            with mock.patch.dict(os.environ, {"ACA_RAM_MB": str(mb)}, clear=False):
                self.assertEqual(mp.ram_bucket(), expected)

        self.assertEqual(mp.classify_gpu("Mali-G57 MC2"), "low")
        self.assertEqual(mp.classify_gpu("Adreno (TM) 610"), "low")
        self.assertEqual(mp.classify_gpu("Adreno (TM) 650"), "mid")
        self.assertEqual(mp.classify_gpu("Adreno (TM) 740"), "high")
        self.assertEqual(mp.classify_gpu("SwiftShader"), "software")

        # Oukitel WP50 profile: 4 GB RAM + Mali-G57 MC2 -> Tier 2, 416 px cap.
        with mock.patch.dict(
            os.environ,
            {"ACA_RAM_MB": "3800", "ACA_GL_RENDERER": "Mali-G57 MC2", "ACA_CPU_CORES": "8"},
            clear=False,
        ):
            prof = mp.device_profile()
            self.assertEqual(prof["ram_bucket"], "low")
            self.assertEqual(prof["gpu_class"], "low")
            self.assertEqual(prof["recommended_tier"], 2)
            self.assertEqual(prof["cap_width"], 416)

    def test_gles_driver_quirks_and_independent_off_switches(self):
        from engine3d import gles

        q_pvr = gles.driver_quirks("PowerVR Rogue GE8320")
        self.assertTrue(q_pvr["disable_pbo"])
        self.assertTrue(q_pvr["disable_r16f_mrt"])

        q_g57 = gles.driver_quirks("Mali-G57 MC2")
        self.assertFalse(q_g57["disable_pbo"])
        self.assertFalse(q_g57["disable_mediump"])

        class _FakeGLESCtx:
            info = {"GL_VERSION": "OpenGL ES 3.0", "GL_RENDERER": "Mali-G57 MC2"}
            compiled = []

            def program(self, vertex_shader, fragment_shader):
                self.compiled.append(fragment_shader)
                if "precision mediump float;" in fragment_shader:
                    raise RuntimeError("driver rejected mediump")
                return object()

            def texture(self, *a, **kw):
                return mock.MagicMock()

            def depth_texture(self, *a, **kw):
                return mock.MagicMock()

            def framebuffer(self, *a, **kw):
                return mock.MagicMock()

            def buffer(self, *a, **kw):
                return mock.MagicMock()

        gles.clear_caps_cache()
        ctx = _FakeGLESCtx()
        with mock.patch.dict(
            os.environ,
            {"ACA_GLES_R16F_MRT": "0", "ACA_GLES_MEDIUMP": "0", "ACA_MOBILE_PBO": "0"},
            clear=False,
        ):
            caps = gles.gles_caps(ctx)
            self.assertIsNone(caps["mobile_pdepth_spec"])
            self.assertFalse(caps["mobile_mediump"])
            self.assertFalse(caps["pbo_ok"])
        gles.clear_caps_cache()

        # Verify compile_program auto-falls back from mediump to highp if driver rejects it.
        ctx2 = _FakeGLESCtx()
        ctx2.compiled = []
        gles.clear_caps_cache()
        # Force caps mediump=True to test compile_program fallback path directly.
        gles._CAPS_CACHE[id(ctx2)] = {
            "gles": True, "renderer": "Mali-G57 MC2", "mobile_mediump": True,
            "pbo_ok": True, "mobile_pdepth_spec": (1, "f2"), "mobile_color_dtype": "f1",
            "color_dtype": "f2", "pdepth_spec": (1, "f2"), "f16_mipmap": True, "quirks": [],
        }
        prog = gles.compile_program(
            ctx2,
            vertex_shader="#version 330\nvoid main(){}",
            fragment_shader="#version 330\nvoid main(){}",
            mobile_mediump=True,
        )
        self.assertIsNotNone(prog)
        self.assertFalse(gles._CAPS_CACHE[id(ctx2)]["mobile_mediump"])
        self.assertEqual(len(ctx2.compiled), 2)
        gles.clear_caps_cache()

    def test_software_renderer_mobile_floor_renders_pixels(self):
        import engine3d
        from engine3d.core import box

        with mock.patch.dict(
            os.environ,
            {"ACARISTAN_RENDERER": "software", "ACA_MOBILE_3D_FAST": "1"},
            clear=False,
        ):
            r = engine3d.Renderer(640, 448)
            self.assertEqual(r.backend, "software")
            self.assertLessEqual(r.w, 360)
            r.set_camera((0.0, 2.0, -4.0), (0.0, 1.0, 0.0), 60.0)
            r.begin()
            m = box(1.5, 1.5, 1.5, (200, 140, 80), center=(0.0, 1.0, 0.0))
            r.add_dynamic(m.verts, [(f[0], f[1], f[2], f[3], None, f[4]) for f in m.faces])
            surf = pygame.Surface((r.w, r.h))
            r.flush(surf, bg=(10, 12, 16))
            self.assertNotEqual(surf.get_at((r.w // 2, r.h // 2))[:3], (10, 12, 16))

    def test_frame_pacer_30fps_battery_mode_and_60fps_cap(self):
        from core.frame_pacer import Pacer, STEP

        now = [0.0]

        def _clk():
            return now[0]

        def _slp(dt):
            now[0] += dt

        p = Pacer(clock=_clk, sleep=_slp)
        p.set_target_fps(30)
        self.assertEqual(p.target_fps(), 30)
        self.assertEqual(p.n, 2)
        now[0] += 0.005  # 5 ms work
        dt = p.wait()
        self.assertAlmostEqual(dt, 2.0 * STEP, places=4)

        p.set_target_fps(60)
        self.assertEqual(p.target_fps(), 60)
        self.assertEqual(p.n, 1)
        now[0] += 0.004
        dt60 = p.wait()
        self.assertAlmostEqual(dt60, STEP, places=4)

    def test_mobile_diagnostics_report_and_json_export(self):
        import json
        import tempfile
        from mobile import diagnostics as diag

        diag.reset()
        for ms in (15.0, 16.0, 16.5, 17.0, 24.0, 32.0):
            diag.record_frame("m6_train", ms, work_ms=ms * 0.7)
        diag.record_tier_change("m6_train", 2, 4, "panic", ema_ms=22.4)

        with tempfile.TemporaryDirectory() as tmp:
            out_path = diag.export_report(repo_root=tmp, display_size=(1600, 720))
            self.assertTrue(out_path.is_file())
            data = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(data["schema"], "acaristan.mobile_diag/1")
            self.assertEqual(data["display_size"], [1600, 720])
            self.assertIn("m6_train", data["scenes"])
            sc = data["scenes"]["m6_train"]
            self.assertEqual(sc["frames"], 6)
            self.assertGreaterEqual(sc["p95_ms"], sc["median_ms"])
            self.assertEqual(len(data["tier_timeline"]), 1)
            self.assertEqual(data["tier_timeline"][0]["reason"], "panic")

    def test_mobile_settings_video_and_image_tabs_render(self):
        from core import settings_store
        from ui import system as ui_sys

        norm = settings_store._normalize({
            "mobile_quality": 2,
            "mobile_res_scale": 75,
            "mobile_fps_cap": 30,
            "mobile_perf_mode": True,
        })
        self.assertEqual(norm["mobile_quality"], 2)
        self.assertEqual(norm["mobile_res_scale"], 75)
        self.assertEqual(norm["mobile_fps_cap"], 30)
        self.assertTrue(norm["mobile_perf_mode"])

        with mock.patch.dict(os.environ, {"ACA_PLATFORM": "mobile"}, clear=False):
            for tab in (0, 3):
                ui_sys.draw_settings(
                    tab,
                    0, 0,
                    80, 70, 85, True,
                    True, 6, True, True, True,
                    50, False, False, 50,
                    50, False,
                    False, 0,
                    mobile_fill_mode=0, mobile_perf_hud=True,
                    mobile_quality=1, mobile_res_scale=80,
                    mobile_fps_cap=30, mobile_perf_mode=True,
                )


class TestAndroidNetworkingAndP2PUdp(unittest.TestCase):
    def test_tunnel_and_playit_guards_on_android(self):
        from net import playit_agent, tcp_tunnel

        with mock.patch("mobile.is_android", return_value=True):
            self.assertTrue(tcp_tunnel.is_android_runtime())
            self.assertFalse(tcp_tunnel.tunnels_supported())
            self.assertIn("desktop-only", tcp_tunnel.download_bore("unused.exe"))
            for fn in (
                tcp_tunnel.start_bore_tunnel,
                tcp_tunnel.start_pinggy_tunnel,
                tcp_tunnel.start_ngrok_tunnel,
                tcp_tunnel.start_tunnel,
            ):
                ep, proc, err = fn(27017)
                self.assertIsNone(ep)
                self.assertIsNone(proc)
                self.assertIn("desktop-only", err)
                self.assertEqual(tcp_tunnel.explain_error(err), err)

            msgs: list[str] = []
            self.assertIn("desktop-only", playit_agent.download_playitd("unused.exe"))
            self.assertIn("desktop-only", playit_agent.start_agent("abc"))
            self.assertEqual(playit_agent.claim(msgs.append, lambda: False), "")
            self.assertEqual(playit_agent.setup(27017, msgs.append, lambda: False), "")
            self.assertTrue(all("desktop-only" in m for m in msgs))

        with mock.patch("mobile.is_android", return_value=False):
            self.assertFalse(tcp_tunnel.is_android_runtime())
            self.assertTrue(tcp_tunnel.tunnels_supported())

    def test_match_screen_android_host_labels_and_forwarding(self):
        from ui.match_screen import MatchScreen, NET_LAN, NET_PLAYIT, NET_UDP

        ms = MatchScreen()
        with mock.patch("net.tcp_tunnel.is_android_runtime", return_value=True):
            labels = dict(ms.host_net_modes())
            self.assertEqual(labels[NET_PLAYIT], "PLAYIT (EXT)")
            self.assertIn("PC-ONLY", ms.host_net_note(NET_UDP)[0])
            self.assertIn("HOTSPOT", ms.host_net_note(NET_LAN)[0])
            self.assertIn("NO ANDROID DAEMON", ms.host_net_note(NET_PLAYIT)[0])
            self.assertIn("ANDROID", ms.host_net_guide(NET_UDP)[0])

            # Empty playit address on Android refuses cleanly without launching setup worker.
            ms.net_mode = NET_PLAYIT
            ms.playit_address = ""
            ms.request_host(port=0)
            self.assertFalse(ms._playit_setup)
            self.assertIn("desktop-only", ms.status)

            # _begin_forwarding skips tcp_tunnel.start_tunnel completely on Android.
            ms.net_mode = NET_UDP
            ms._host_token = object()
            ms._network_check_pending = True
            with (
                mock.patch("net.portmap.hamachi_ipv4", return_value=None),
                mock.patch("net.portmap.open_port", return_value=None),
                mock.patch("net.tcp_tunnel.start_tunnel") as mock_tunnel,
            ):
                ms._begin_forwarding(27017, ms._host_token)
                mock_tunnel.assert_not_called()
            self.assertFalse(ms._network_check_pending)
            self.assertIn("desktop-only", ms.forward_note)
            line, _col = ms._forward_status()
            self.assertNotIn("Windows Firewall", line)
            self.assertIn("desktop-only", line)

    def test_buildozer_multicast_permission_and_pyjnius(self):
        spec = (ROOT / "mobile" / "android" / "buildozer.spec").read_text(encoding="utf-8")
        self.assertIn("CHANGE_WIFI_MULTICAST_STATE", spec)
        self.assertIn("pyjnius", spec)

    def test_multicast_lock_refcount_and_discovery_lifecycle(self):
        import types
        from mobile import platform as mplat
        from net import discovery as disc

        # Reset module globals for deterministic test isolation.
        mplat._MULTICAST_LOCK = None
        mplat._MULTICAST_LOCK_REFS = 0

        events: list[str] = []

        class _FakeLock:
            def __init__(self, tag):
                self.tag = tag
                self.held = False
                self.ref_counted = True

            def setReferenceCounted(self, v):
                self.ref_counted = bool(v)

            def acquire(self):
                self.held = True
                events.append(f"acquire:{self.tag}")

            def release(self):
                self.held = False
                events.append(f"release:{self.tag}")

            def isHeld(self):
                return self.held

        class _FakeWifi:
            def createMulticastLock(self, tag):
                return _FakeLock(tag)

        class _FakeActivity:
            def getSystemService(self, svc):
                assert svc == "wifi"
                return _FakeWifi()

        class _FakePythonActivity:
            mActivity = _FakeActivity()

        class _FakeContext:
            WIFI_SERVICE = "wifi"

        fake_jnius = types.SimpleNamespace(
            autoclass=lambda name: _FakePythonActivity if "PythonActivity" in name else _FakeContext
        )
        with (
            mock.patch.object(mplat, "is_android", return_value=True),
            mock.patch.dict(sys.modules, {"jnius": fake_jnius}),
        ):
            self.assertTrue(mplat.acquire_multicast_lock("acaristan_lan"))
            self.assertTrue(mplat.acquire_multicast_lock("acaristan_lan"))
            self.assertEqual(events, ["acquire:acaristan_lan"])
            mplat.release_multicast_lock()
            self.assertEqual(events, ["acquire:acaristan_lan"])
            mplat.release_multicast_lock()
            self.assertEqual(events, ["acquire:acaristan_lan", "release:acaristan_lan"])
            # Extra release is a safe no-op.
            mplat.release_multicast_lock()
            self.assertEqual(mplat._MULTICAST_LOCK_REFS, 0)

            # Discovery broadcaster + scanner hold overlapping locks and never double-release.
            sc = disc.LanRoomScanner()
            sc._has_mcast_lock = disc._acquire_lan_multicast_lock()
            br = disc.LanRoomBroadcaster()
            br._has_mcast_lock = disc._acquire_lan_multicast_lock()
            sc.close()
            sc.close()
            self.assertEqual(mplat._MULTICAST_LOCK_REFS, 1)
            br.close()
            br.close()
            self.assertEqual(mplat._MULTICAST_LOCK_REFS, 0)

        # Desktop PC is always a no-op returning False.
        with mock.patch.object(mplat, "is_android", return_value=False):
            self.assertFalse(mplat.acquire_multicast_lock("acaristan_lan"))
            mplat.release_multicast_lock()

    def test_p2p_rudp_loopback_frag_drop_and_stun(self):
        import socket
        import struct
        import time
        from net import rudp as RUDP
        from net import udp_punch
        from net import udp_transport as UDP

        # tune_udp_socket swallows restricted-kernel OSErrors cleanly.
        class _BadSock:
            def setsockopt(self, *args):
                raise OSError("EPERM")

        UDP.tune_udp_socket(_BadSock())

        s_a = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s_b = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s_a.bind(("127.0.0.1", 0))
        s_b.bind(("127.0.0.1", 0))
        s_a.setblocking(False)
        s_b.setblocking(False)
        UDP.tune_udp_socket(s_a)
        UDP.tune_udp_socket(s_b)
        addr_a = s_a.getsockname()
        addr_b = s_b.getsockname()
        tok = "ABCDEF0123456789"
        ch_a = RUDP.ReliableUdpChannel(tok)
        ch_b = RUDP.ReliableUdpChannel(tok)
        received_b = []

        def _pump_pair(drop_first_b_data=False):
            nonlocal dropped
            for src_s, src_ch, dst_addr, is_b in (
                (s_b, ch_b, addr_a, True),
                (s_a, ch_a, addr_b, False),
            ):
                while True:
                    try:
                        data, from_addr = src_s.recvfrom(UDP.MAX_DATAGRAM_BYTES + 1)
                    except (BlockingIOError, OSError):
                        break
                    msg = UDP.decode_datagram(data)
                    if msg is None:
                        continue
                    if is_b and drop_first_b_data and not dropped and msg.get("t") == RUDP.T_RDATA:
                        dropped = True
                        continue
                    out = src_ch.on_packet(msg, src_s, from_addr)
                    if out and is_b:
                        received_b.extend(out)

        dropped = False
        try:
            # 1) Small reliable packet with simulated first-packet drop + retransmit.
            small = {"t": "ev", "events": [{"k": "kill", "id": 1}]}
            t0 = 100.0
            self.assertTrue(ch_a.send(small, s_a, addr_b, now=t0))
            _pump_pair(drop_first_b_data=True)
            self.assertEqual(len(received_b), 0)
            self.assertEqual(ch_a.pump_retransmit(s_a, addr_b, now=t0 + 0.05), 1)
            _pump_pair()
            self.assertEqual(len(received_b), 1)
            self.assertEqual(received_b[0]["t"], "ev")
            self.assertGreaterEqual(ch_a.tx_retransmits, 1)

            # 2) Large fragmented match_state (> 2 KB across multiple <=1200 B datagrams).
            big = {"t": "ms", "seq": 9, "blob": "X" * 2400}
            self.assertTrue(ch_a.send(big, s_a, addr_b, now=t0 + 0.1))
            for _ in range(4):
                _pump_pair()
                time.sleep(0.005)
            self.assertEqual(len(received_b), 2)
            self.assertEqual(received_b[1]["blob"], "X" * 2400)

            # 3) STUN XOR-MAPPED-ADDRESS round-trip + refresh().
            puncher = udp_punch.StunPuncher(s_a, stun_servers=(addr_b,))
            self.assertTrue(puncher.pump())
            req, _ = s_b.recvfrom(256)
            self.assertTrue(udp_punch.is_stun_packet(req))
            txid = req[8:20]
            xport = 41234 ^ (udp_punch.STUN_MAGIC >> 16)
            xip = struct.unpack("!I", socket.inet_aton("203.0.113.7"))[0] ^ udp_punch.STUN_MAGIC
            attr = struct.pack("!HHBBHI", 0x0020, 8, 0, 1, xport, xip)
            resp = struct.pack("!HHI", udp_punch.STUN_BINDING_RESPONSE, len(attr), udp_punch.STUN_MAGIC) + txid + attr
            self.assertTrue(puncher.handle_packet(resp, addr_b))
            self.assertIn(("203.0.113.7", 41234), puncher.candidates())
            puncher.refresh()
            self.assertFalse(puncher._done)
        finally:
            s_a.close()
            s_b.close()


if __name__ == "__main__":
    unittest.main()
