"""M3 lift ride into the archives: staging, clearances, seeking and fallback."""
import math
import os
import unittest
from unittest.mock import patch

from tests.unit import _helpers  # noqa: F401
import pygame

from cutscenes import m3archives3d as film
from missions.m3 import draw as m3draw, meta


class M3ArchivesTests(unittest.TestCase):
    def test_shots_match_the_film(self):
        enter, talk, doors, reveal = meta.archives_transition_shots
        self.assertEqual((enter["scene"], talk["scene"], reveal["scene"]), film.SCENES)
        self.assertEqual(doors["scene_time_offset_ms"], film.DOORS_AT)
        self.assertGreaterEqual(doors["min_ms"], film.GO + film.GO_MS)
        self.assertGreater(reveal["min_ms"], film.LOOK + film.LOOK_MS)

    def test_silent_shots_advance_by_themselves(self):
        for shots in (meta.archives_transition_shots, meta.vostral_pickup_shots):
            for shot in shots:
                if not shot.get("text"):
                    self.assertTrue(shot.get("auto_advance"), shot["scene"])

    def test_they_walk_out_through_open_doors_without_touching(self):
        last = {}
        for t in range(film.GO, film.GO + 4500, 40):
            at = {who: film.exit_actor(who, t)[1] for who in ("biribel", "volkov")}
            self.assertGreater(math.dist(at["biribel"], at["volkov"]), 0.75, t)
            for who, pos in at.items():
                if pos[2] > film.DOOR_Z - 0.35:
                    self.assertGreaterEqual(t, film.OPEN + film.OPEN_MS)
                if abs(pos[2] - film.DOOR_Z) < 0.35:
                    self.assertLess(abs(pos[0]), 0.56, (who, t))
                if who in last:
                    self.assertLess(math.dist(pos, last[who]), 0.12, (who, t))
            last = at

    def test_nobody_is_at_the_window_when_the_guard_looks(self):
        for t in range(0, 3 * film.CYCLE, 20):
            if film._glance(t) > 0.35:
                for who in film.PEEKERS:
                    self.assertLess(film.peek(who, t), 0.12, (who, t))
        self.assertEqual(film.peek("biribel", 1500), 1.0)

    def test_disabled_3d_paints_the_live_map_take(self):
        surf = pygame.Surface((1000, 700))
        with patch.dict(os.environ, {"ACARISTAN_CUTSCENE3D": "0"}), \
                patch.object(m3draw, "draw_archives_transition_cinematic") as old:
            m3draw._staged_archives_take("join")(surf, 500)
        old.assert_called_once_with(surf, 500, "join")

    def test_software_backend_renders_and_seeks_identically(self):
        from engine3d import SoftwareRenderer
        surf = pygame.Surface((1000, 700))
        with patch.dict(os.environ, {"ACARISTAN_CUTSCENE3D": "1"}), \
                patch.dict(film._cache, sets={}, failed=False, err=None), \
                patch("engine3d.Renderer", SoftwareRenderer):
            for scene, base in zip(film.SCENES + (film.SCENES[1],), (0, 0, 0, film.DOORS_AT)):
                shots = []
                for t in (900, 2900, 900):
                    self.assertTrue(film.draw(scene, surf, base + t), film._cache["err"])
                    shots.append(pygame.image.tobytes(surf, "RGB"))
                self.assertNotEqual(shots[0], shots[1], scene)
                self.assertEqual(shots[0], shots[2], scene)


if __name__ == "__main__":
    unittest.main()
