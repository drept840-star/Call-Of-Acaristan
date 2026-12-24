"""core.smoothing: blended while drawing, untouched afterwards."""
import unittest

from tests.unit import _helpers  # noqa: F401  (sys.path + headless env)

import pygame

from core import smoothing
from core.state import STATE


class _Actor(object):
    def __init__(self, x, y):
        self.rect = pygame.Rect(x, y, 32, 32)


class SmoothingTest(unittest.TestCase):
    def setUp(self):
        self._saved = (STATE.player, STATE.enemies, STATE.bullets)
        STATE.player, STATE.enemies = _Actor(100, 100), [_Actor(0, 0)]
        STATE.bullets = [{"x": 10.0, "y": 20.0}]
        smoothing.remember()

    def tearDown(self):
        STATE.player, STATE.enemies, STATE.bullets = self._saved
        smoothing.forget()

    def test_blends_and_restores_exactly(self):
        STATE.player.rect.x += 10
        STATE.bullets[0]["x"] += 22.7
        with smoothing.blended(0.5):
            self.assertEqual(STATE.player.rect.x, 105)
            self.assertAlmostEqual(STATE.bullets[0]["x"], 21.35)
        self.assertEqual(STATE.player.rect.x, 110)
        self.assertEqual(STATE.bullets[0]["x"], 10.0 + 22.7)

    def test_teleport_and_newcomer_snap(self):
        STATE.player.rect.x += 65
        STATE.enemies.append(_Actor(300, 300))
        with smoothing.blended(0.2):
            self.assertEqual(STATE.player.rect.x, 165)
            self.assertEqual(STATE.enemies[1].rect.topleft, (300, 300))

    def test_restores_when_the_draw_fails(self):
        STATE.player.rect.x += 10
        with self.assertRaises(ValueError):
            with smoothing.blended(0.0):
                raise ValueError
        self.assertEqual(STATE.player.rect.x, 110)

    def test_a_scene_that_places_an_actor_wins(self):
        STATE.player.rect.x += 10
        with smoothing.blended(0.5):
            STATE.player.rect.x = 700
        self.assertEqual(STATE.player.rect.x, 700)


if __name__ == "__main__":
    unittest.main()
