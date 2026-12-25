"""M8 Revenge kill: the choice after the first shot, and what each answer leads to."""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src"))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

pygame.init()
pygame.display.set_mode((1000, 700))

from core.state import STATE
from missions.m8 import flow
from missions.m8.revenge import kill3d as K
from missions.m8.revenge import kill_cine as CINE


def _click(button):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=button, pos=(0, 0))


class KillTest(unittest.TestCase):
    def setUp(self):
        self.dt = getattr(STATE, "dt", None)
        STATE.dt = 1.0 / 60.0
        self.done = mock.patch.object(flow, "on_kill_done", return_value=True).start()
        self.scene = K.KillScene()
        self.scene.begin()

    def tearDown(self):
        mock.patch.stopall()
        self.scene._release()
        STATE.dt = self.dt

    def until(self, test, seconds=40.0):
        for _ in range(int(seconds * 60)):
            if test():
                return
            self.scene.update({})
        self.fail("never happened")

    def shoot(self, height):
        s = self.scene
        self.until(s.can_fire)
        s.yaw_off, s.pitch_off = s.aim_offsets_at(K.VX, K.VY + height, K.VZ)
        s.handle_event(_click(1))
        self.assertEqual(s.shots, 1)

    def test_he_fires_again(self):
        s = self.scene
        self.shoot(1.25)
        self.until(lambda: s.phase == "choice")
        s.handle_event(_click(1))               # still the finger of the first shot
        self.assertIsNone(s.second)
        self.until(lambda: s.hold > K.GUARD_S)
        s.handle_event(_click(1))
        self.assertEqual((s.second, s.shots, s.timeline()), (True, 2, "chest"))
        self.until(lambda: not s.active())
        self.done.assert_called_once_with("shot")

    def test_he_lowers_it(self):
        s = self.scene
        self.shoot(0.93)
        self.until(lambda: s.phase == "choice" and s.hold > K.GUARD_S)
        s.handle_event(_click(3))
        self.assertEqual((s.second, s.shots, s.timeline()), (False, 1, "nutshot_let"))
        self.until(lambda: s._word_t is not None)
        self.until(lambda: s.cine()[0] == "cups")
        self.until(lambda: not s.active())
        self.done.assert_called_once_with("shot")

    def test_waiting_lowers_it(self):
        s = self.scene
        self.shoot(1.25)
        self.until(lambda: s.phase == "choice")
        self.until(lambda: s.second is not None, CINE.HOLD_S + 0.5)
        self.assertIs(s.second, False)

    def test_no_choice_without_a_living_man(self):
        s = self.scene
        self.shoot(1.72)
        self.assertEqual(s.mode, "headshot")
        self.until(lambda: not s.active())
        self.assertIsNone(s.second)
        self.assertEqual(s.shots, 1)

    def test_bodi_does_it_if_nobody_does(self):
        s = self.scene
        self.until(lambda: not s.active(), 60.0)
        self.assertEqual((s.mode, s.shots), ("bodi", 1))
        self.done.assert_called_once_with("bodi")


if __name__ == "__main__":
    unittest.main()
