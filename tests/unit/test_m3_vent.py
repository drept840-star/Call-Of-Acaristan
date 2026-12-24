"""M3 vent crawl: planted contacts, duct clearance, seeking and fallback."""
import math
import os
import unittest
from unittest.mock import Mock, patch

from tests.unit import _helpers  # noqa: F401
import pygame

from core.cutscene_registry import scene_renderer
from cutscenes import m3ops, m3vent3d as film


def _world(pose, pos):
    from engine3d import m_apply, v_add
    h = film._rig()
    places, joints, root = h.pose_world(pose, pos, 0.0, rifle_on=False)
    verts = [v_add(root, v_add(org, m_apply(m, v)))
             for _slot, key, m, org, _g, _fb in places for v in h._unique_verts().get(key, ())]
    return verts, joints


class M3VentTests(unittest.TestCase):
    def test_body_stays_inside_the_duct(self):
        for t in range(0, 5400, 40):
            verts, _ = _world(*film.shaft_actor(t))
            self.assertLess(max(abs(v[0]) for v in verts), film.HW, t)
            self.assertLess(max(v[1] for v in verts), film.H, t)
            self.assertGreater(min(v[1] for v in verts), -0.03, t)

    def test_planted_palms_do_not_slide(self):
        plants = {}
        for t in range(0, 5200, 20):
            _, joints = _world(*film.shaft_actor(t))
            phase = film.shaft_travel(t) / film.STRIDE
            for name in ("lhand", "rhand"):
                at, up = film.limb(name, phase)
                if up == 0.0:
                    plants.setdefault((name, round(at, 3)), []).append(joints[name])
        self.assertGreater(len(plants), 10)
        for key, pts in plants.items():
            self.assertLess(max(math.dist(p, pts[0]) for p in pts), 0.03, key)

    def test_getting_up_is_one_continuous_move(self):
        heads = [_world(*film.exit_actor(t)[:2])[1]["head"] for t in range(0, 3600, 20)]
        self.assertLess(max(math.dist(a, b) for a, b in zip(heads, heads[1:])), 0.06)
        self.assertLess(max(h[1] for h in heads), heads[-1][1] + 0.03, "no hop on the way up")

    def test_hands_carry_the_k9_from_the_wall(self):
        from engine3d.hold import GRIPS, _seg_dist
        for t in range(film.GRAB, film.GRAB + 4000, 40):
            pose, pos, gun = film.exit_actor(t)
            hands = _world(pose, pos)[1]
            guard, fore = (film._gun_point(gun, GRIPS["k9"][k]) for k in ("guard", "fore"))
            self.assertLess(_seg_dist(hands["lhand"], guard, fore), 0.05, t)
            if t >= film.GRAB + 720:
                self.assertLess(math.dist(hands["rhand"], film._gun_point(gun, GRIPS["k9"]["grip"])), 0.03, t)
        palms = [_world(*film.exit_actor(t)[:2])[1] for t in range(3700, 5600, 20)]
        for side in ("lhand", "rhand"):
            self.assertLess(max(math.dist(a[side], b[side]) for a, b in zip(palms, palms[1:])), 0.07, side)
        guns = [film.exit_actor(t)[2][0] for t in range(3000, 6000, 20)]
        self.assertLess(max(math.dist(a, b) for a, b in zip(guns, guns[1:])), 0.05, "the gun never jumps")
        self.assertIsNone(film.exit_actor(6000, armed=False)[2])

    def test_vent_route_reaches_comms_armed(self):
        from core.state import STATE
        from missions import m3
        from missions.m3 import flow
        with patch.object(flow, "_save_progress"), patch("core.save_system.set_slot_progress"):
            m3.start_mission3_breakout_checkpoint(preserve_timer=True)
            self.assertFalse(STATE.k9_unlocked)
            STATE.m3_volkov_run_active, STATE.m3_volkov_run_done = True, False
            STATE.mission3_stage = "vent_cutscene"
            flow._start_comms_phase()
            self.assertEqual((STATE.mission3_stage, STATE.current_weapon), ("comms", "k9_smg"))
            self.assertEqual((STATE.k9_ammo_in_mag, STATE.k9_spare_mags), (24, 2))
            self.assertFalse(STATE.player_disarmed)
            self.assertFalse(STATE.m3_volkov_run_active)
            # The armory route keeps the ammo it arrives with.
            STATE.mission3_stage, STATE.k9_ammo_in_mag = "breakout", 7
            flow._start_comms_phase()
            self.assertEqual(STATE.k9_ammo_in_mag, 7)
            STATE.k9_unlocked = False

    def test_shots_match_the_film(self):
        from missions.m3 import meta
        shaft, leave = meta.vent_escape_shots
        self.assertEqual((shaft["scene"], leave["scene"]), film.SCENES)
        self.assertTrue(shaft["auto_advance"])
        self.assertGreater(shaft["min_ms"], film.CUT_GRATE)
        self.assertEqual(leave["caption_after_ms"], film.SPEAK)
        self.assertGreaterEqual(leave["min_ms"], film.GRAB + 720)

    def test_failed_or_disabled_3d_paints_the_old_take(self):
        old, surf = Mock(), pygame.Surface((1000, 700))
        with patch.dict(os.environ, {"ACARISTAN_CUTSCENE3D": "0"}):
            m3ops._staged_vent_take("vent_shaft", old)(surf, 500)
        old.assert_called_once_with(surf, 500)

    def test_software_backend_renders_and_seeks_identically(self):
        from engine3d import SoftwareRenderer
        surf = pygame.Surface((1000, 700))
        with patch.dict(os.environ, {"ACARISTAN_CUTSCENE3D": "1"}), \
                patch.dict(film._cache, renderer=None, failed=False, err=None), \
                patch("engine3d.Renderer", SoftwareRenderer):
            for scene in film.SCENES:
                draw = scene_renderer(scene)
                draw(surf, 1500)
                self.assertIsNone(film._cache["err"], film._cache["err"])
                first = pygame.image.tobytes(surf, "RGB")
                draw(surf, 4000)
                self.assertNotEqual(first, pygame.image.tobytes(surf, "RGB"))
                draw(surf, 1500)
                self.assertEqual(first, pygame.image.tobytes(surf, "RGB"), scene)


if __name__ == "__main__":
    unittest.main()
