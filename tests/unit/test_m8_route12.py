"""M8 Revenge: the rebuilt Route 12 keeps the old gantry's geometry and can be
walked from the barrier to the ladder.

Run: python -m unittest tests.unit.test_m8_route12 -v
"""
import math
import unittest
from collections import deque

from tests.unit import _helpers  # noqa: F401 (src path and headless SDL)

from missions.m8.revenge import route12 as S
from missions.m8.revenge import set3d as S3


class Route12Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = S.World()

    def test_gantry_matches_the_set_the_films_were_staged_on(self):
        for name in ("CATWALK_Y", "CATWALK_Z", "DECK_D", "VASILE_AT", "LADDER_X", "LADDER_Z",
                     "LADDER_RAIL_HW", "LADDER_TOP_Y", "LADDER_RUNG_YS"):
            self.assertEqual(getattr(S, name), getattr(S3, name), name)

    def test_story_spots_are_free_to_stand_on(self):
        for x, z in ((S.START_AT[0], S.START_AT[2]), S.STAIN_AT, (S.LADDER_X, S.LADDER_Z - 0.7), (1.0, S.BARRIER_Z)):
            self.assertFalse(self.world.blocked(x, z), (x, z))
        self.assertTrue(self.world.on_deck(S.VASILE_AT[0], S.VASILE_AT[2]))
        self.assertTrue(self.world.on_deck(S.NEST_AT[0], S.NEST_AT[2]))

    def test_barrier_row_stops_a_body(self):
        x, _y, z = S.START_AT
        for _ in range(120):
            x, _y, z = self.world.move(x, 0.0, z, 0.0, 0.05)
        self.assertLess(z, S.BARRIER_Z)

    def test_barrier_to_ladder_is_walkable(self):
        step, start = 0.4, (S.START_AT[0], S.START_AT[2])
        goal = (S.LADDER_X, S.LADDER_Z - 0.7)
        free = {}

        def ok(c):
            if c not in free:
                x, z = start[0] + c[0] * step, start[1] + c[1] * step
                free[c] = abs(x) < 13.5 and -6 < z < 64 and not self.world.blocked(x, z)
            return free[c]
        seen, todo = {(0, 0)}, deque([(0, 0)])
        while todo:
            c = todo.popleft()
            if math.hypot(start[0] + c[0] * step - goal[0], start[1] + c[1] * step - goal[1]) < 0.5:
                return
            for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (c[0] + d[0], c[1] + d[1])
                if n not in seen and ok(n):
                    seen.add(n)
                    todo.append(n)
        self.fail("no way from the barrier to the ladder")

    def test_a_body_slides_along_a_wreck_parked_askew(self):
        for (cx, cz), yaw, _burned in S.CARS:
            for aim in range(0, 360, 30):
                a = math.radians(aim)
                x, z = cx - math.sin(a) * 4.0, cz - math.cos(a) * 4.0
                if self.world.blocked(x, z):
                    continue
                b = a + math.radians(14.0)      # a glancing push must end up past the car, not in it
                for _ in range(400):
                    x, _y, z = self.world.move(x, 0.0, z, math.sin(b) * 0.055, math.cos(b) * 0.055)
                    self.assertFalse(self.world.blocked(x, z, S.BODY_R - 0.03), (cx, cz, aim))

    def test_catwalk_rails_hold(self):
        x, y, z = S.VASILE_AT
        for dx, dz in ((0.0, -0.1), (0.1, 0.0), (0.0, 0.1), (-0.1, 0.0)):
            px, py, pz = x, y, z
            for _ in range(400):
                px, py, pz = self.world.move(px, py, pz, dx, dz)
            self.assertEqual(py, S.CATWALK_Y)
            self.assertTrue(self.world.on_deck(px, pz, S.BODY_R - 0.01), (px, pz))

    def test_kerbs_are_floors_not_walls(self):
        self.assertAlmostEqual(self.world.floor(9.6, 54.0), 0.12)
        self.assertEqual(self.world.floor(0.0, 20.0), 0.0)


class IntroFilmTests(unittest.TestCase):
    """m8.meet: ten shots on the new road, wired by meta, m8_audio and the timeline."""
    @classmethod
    def setUpClass(cls):
        from missions.m8 import meta
        cls.shots = meta.film_shots("meet")

    def test_every_shot_is_wired(self):
        from missions.m8 import m8_audio, meta
        for shot in self.shots:
            self.assertEqual(meta.M8_SCENES[shot["scene"]][0], "missions.m8.revenge.intro3d")
            score, bed = m8_audio.FILM[shot["scene"]]
            self.assertIn(bed, m8_audio.BEDS)
            self.assertTrue(score is None or shot is self.shots[-1], "no music before the lights")
            self.assertTrue(shot["hold_skip"] and shot["auto_advance"])
        self.assertLess(sum(s["min_ms"] for s in self.shots), 60000)

    def test_spoken_lines_are_the_recorded_ones_and_fit_their_shots(self):
        from audio import voice
        spoken = [s for s in self.shots if s["text"]]
        self.assertEqual([voice.find_line(s["speaker"], s["text"]) for s in spoken], ["VO_199", "VO_387", "VO_114"])
        for s in spoken:
            self.assertLessEqual(s["caption_after_ms"] + voice.clip_ms(s["speaker"], s["text"]), s["min_ms"])

    def test_preloading_keeps_the_radio_lines(self):
        from unittest.mock import patch
        from audio import voice
        from missions.m8.revenge import intro3d
        with patch.object(voice, "_files", None), patch.object(voice, "_radio", {}), patch.object(voice, "_clean", {}), \
                patch.dict(intro3d._cache, clear=False):
            intro3d._cache.pop("warm", None)
            intro3d.prepare()
            for vo in ("VO_199", "VO_114"):
                self.assertIsNotNone(voice._radio.get(vo), vo)

    def test_nobody_walks_through_the_toll_plaza(self):
        from missions.m8.revenge import intro3d
        world = S.World()
        for t in range(0, 6200, 50):
            x, z, _yaw, _dist = intro3d.walk_in(t)
            self.assertFalse(world.blocked(x, z, 0.24), (t, round(x, 2), round(z, 2)))
        self.assertAlmostEqual(x, S.START_AT[0], 2)
        self.assertAlmostEqual(z, S.START_AT[2], 2)

    def test_every_shot_draws(self):
        import pygame
        from core.config import HEIGHT, WIDTH
        from missions.m8 import meta
        out = pygame.Surface((WIDTH, HEIGHT))
        for shot in self.shots:
            for t in (0, shot["min_ms"] // 2, shot["min_ms"]):
                out.fill((255, 0, 255))
                meta._lazy_scene(*meta.M8_SCENES[shot["scene"]])(out, t + shot.get("scene_time_offset_ms", 0))
                self.assertNotEqual(out.get_at((WIDTH // 2, HEIGHT // 2))[:3], (255, 0, 255), shot["scene"])


if __name__ == "__main__":
    unittest.main()
