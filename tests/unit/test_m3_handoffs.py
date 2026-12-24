"""M3 stage handoffs: the wing on screen stays 3D and matches the stage on both sides of a fade."""
import os
import unittest
from unittest.mock import patch

from tests.unit import _helpers  # noqa: F401
os.environ.setdefault("ACA_SAVE_SUFFIX", "_unit_handoffs")
import pygame

from core.cutscene_registry import scene_renderer
from core.state import STATE
from cutscenes import k9, m3chair3d, m3k9pickup3d
from cutscenes import m3vostral3d as film
from missions import m3
from missions.m3 import draw, flow, interrog, meta


class HandoffTests(unittest.TestCase):
    def setUp(self):
        # Another test may have imported the save module first: never write the real slot.
        guard = patch("core.save_system.save_data")
        guard.start()
        self.addCleanup(guard.stop)

    def _vent(self):
        m3.start_mission3_breakout_checkpoint(preserve_timer=True)
        STATE.mission3_stage = meta.STAGE_VENT_CUTSCENE
        STATE.request_vent_cutscene = True

    def _archives(self):
        m3.start_mission3_comms_checkpoint(preserve_timer=True)
        STATE.enemies.clear()
        STATE.m3_relay_tuned = True
        t = draw.TILE_SIZE
        STATE.player.rect.center = (flow._ARCHIVE_EXIT_COL * t + t // 2, flow._ARCHIVE_EXIT_ROW * t + t // 2)
        flow._maybe_trigger_archives_handoff()

    def _kill_order(self):
        m3.start_mission3_archives_checkpoint(preserve_timer=True)
        STATE.m3_vostral_acquired = True
        interrog._start_kill_order_phase(film=True)

    def _broadcast(self):
        m3.start_mission3_kill_order_checkpoint(preserve_timer=True)
        STATE.mission3_stage = meta.STAGE_BROADCAST_TRANSITION
        STATE.request_broadcast_transition_cutscene = True

    def test_old_wing_fades_out_and_new_wing_fades_in(self):
        for setup, flag, before, after, stage in (
                (self._vent, "request_vent_cutscene", "cell", "comms", meta.STAGE_COMMS),
                (self._archives, "request_archives_transition_cutscene", "comms", "archives", meta.STAGE_ARCHIVES),
                (self._kill_order, "request_ko_transition_cutscene", "archives", "killorder", meta.STAGE_KILL_ORDER),
                (self._broadcast, "request_broadcast_transition_cutscene", "killorder", "broadcast",
                 meta.STAGE_BROADCAST)):
            with self.subTest(flag):
                setup()
                self.assertTrue(getattr(STATE, flag))
                self.assertEqual(draw._m3_map_key(), before)
                self.assertTrue(draw._m3_td3d_gate())
                self.assertFalse(flow.land_transition(), "landed before its film was taken")
                setattr(STATE, flag, False)
                self.assertTrue(flow.land_transition())
                self.assertEqual((STATE.mission3_stage, draw._m3_map_key()), (stage, after))
                self.assertTrue(draw._m3_td3d_gate())
                self.assertFalse(flow.land_transition())

    def test_finished_mission_keeps_the_studio(self):
        m3.start_mission3_broadcast_checkpoint()
        STATE.mission3_stage = meta.STAGE_DONE
        self.assertEqual(draw._m3_view_stage(), meta.STAGE_BROADCAST)
        self.assertTrue(draw._m3_td3d_gate())


class VostralFilmTests(unittest.TestCase):
    def test_shots_match_the_film(self):
        opened, take, leave = meta.vostral_pickup_shots
        self.assertEqual((opened["scene"], take["scene"], leave["scene"]), film.SCENES)
        self.assertGreaterEqual(opened["min_ms"], film.GLASS + film.GLASS_MS)
        self.assertGreaterEqual(take["min_ms"], film.LIFT + film.LIFT_MS)
        self.assertGreater(leave["min_ms"], film.ALARM + 500)

    def test_disabled_3d_paints_the_2d_take(self):
        surf = pygame.Surface((1000, 700))
        with patch.dict(os.environ, {"ACARISTAN_CUTSCENE3D": "0"}), \
                patch.object(draw, "draw_vostral_pickup_cinematic") as old:
            scene_renderer("m3_vostral_take")(surf, 500)
        old.assert_called_once_with(surf, 500, "take")


class CellBlockFilmTests(unittest.TestCase):
    """The chair break and the K-9 pickup."""

    def test_chair_beats_fit_their_shots(self):
        shots = flow.chair_break_shots
        self.assertEqual(tuple(s["scene"] for s in shots), m3chair3d.SCENES)
        for shot, ms in m3chair3d.BOLTS:
            self.assertLess(ms, shots[shot]["min_ms"])
        self.assertLess(m3chair3d.CRACK + m3chair3d.FALL_MS, shots[1]["min_ms"])
        self.assertLess(m3chair3d.DROP + 1000, shots[3]["min_ms"])

    def test_hands_stay_on_the_strut(self):
        hum = m3chair3d._rig("biribel")
        for shot in range(3):
            for t in range(0, 2200, 100):
                state, leg = m3chair3d.actor(shot, t), m3chair3d.leg_at(shot, t)
                ax = m3chair3d._axis(leg)
                joints = hum.pose_world(*state, rifle_on=False)[1]
                for hand in ("lhand", "rhand"):
                    d = [joints[hand][i] - leg[0][i] for i in range(3)]
                    along = sum(d[i] * ax[i] for i in range(3))
                    off = sum((d[i] - along * ax[i]) ** 2 for i in range(3)) ** 0.5
                    self.assertLess(off, 0.06, (shot, t, hand))
                    self.assertLess(abs(along), m3chair3d.LEG / 2, (shot, t, hand))

    def test_k9_sections_are_one_take(self):
        self.assertEqual([s["min_ms"] for s in meta.k9_pickup_shots], [k9.WALL_MS, k9.GRAB_MS, k9.READY_MS])
        cues = [c[0] for c in meta.k9_pickup_shots[2]["cues"]]
        base = k9.WALL_MS + k9.GRAB_MS
        self.assertEqual(cues, [m3k9pickup3d.CHAMBER - base, m3k9pickup3d.HOME - base])

    def test_disabled_3d_paints_the_2d_takes(self):
        surf = pygame.Surface((1000, 700))
        with patch.dict(os.environ, {"ACARISTAN_CUTSCENE3D": "0"}), patch("cutscenes.k9.draw_grab") as old:
            scene_renderer("k9_firstperson_grab")(surf, 500)
            scene_renderer("cb_crack")(surf, 500)
        old.assert_called_once_with(surf, 500)
        self.assertIsNone(m3chair3d._cache["err"])


class SoftwareBackendTests(unittest.TestCase):
    def test_renders_and_seeks_identically(self):
        from engine3d import SoftwareRenderer
        surf = pygame.Surface((1000, 700))
        for module in (film, m3chair3d, m3k9pickup3d):
            with patch.dict(os.environ, {"ACARISTAN_CUTSCENE3D": "1"}), \
                    patch.dict(module._cache, set=None, failed=False, err=None), \
                    patch("engine3d.Renderer", SoftwareRenderer):
                for scene in module.SCENES:
                    shots = []
                    for t in (400, 1500, 400):
                        self.assertTrue(module.draw(scene, surf, t), module._cache["err"])
                        shots.append(pygame.image.tobytes(surf, "RGB"))
                    self.assertNotEqual(shots[0], shots[1], scene)
                    self.assertEqual(shots[0], shots[2], scene)


if __name__ == "__main__":
    unittest.main()
