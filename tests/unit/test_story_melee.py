"""[F] gun-butt melee in the walkable story fights (game/melee3d.StoryMelee).

Run: python -m unittest tests.unit.test_story_melee -v
"""
import math
import os
import unittest

os.environ.setdefault("ACA_SAVE_SUFFIX", "_unit_melee")

from tests.unit import _helpers  # noqa: F401 (src path and headless SDL)

import pygame
from core.state import STATE
from game import melee3d
from missions.m7 import raid3d as R
from missions.m8.duty import mansion3d as MA
from missions.m8.revenge import trap3d as TR


class _Keys(dict):
    def __getitem__(self, key):
        return self.get(key, False)


def _scene(cls, **state):
    STATE.dt = 1.0 / 60.0
    for k, v in state.items():
        setattr(STATE, k, v)
    sc = cls()
    sc.begin()
    for _ in range(260):
        sc.update(_Keys())
    return sc


def _foe(sc, facing_player=True):
    """One live foot soldier 1.2 m ahead of the player; the others are dropped."""
    for o in sc.brain.enemies:
        o["alive"] = False
    sc.brain.add("rifle", sc.px, sc.pz, [], 0.0, 1)
    e = sc.brain.enemies[-1]
    e.update(alive=True, live=True, hp=70, spawn_at=0.0)
    for yaw in range(0, 360, 30):
        f = (math.sin(math.radians(yaw)), math.cos(math.radians(yaw)))
        x, z = sc.world.move(sc.px, sc.pz, f[0] * 1.2, f[1] * 1.2)
        if math.hypot(x - sc.px, z - sc.pz) > 1.15:
            break
    sc.yaw = float(yaw)
    e.update(x=x, z=z, y=getattr(sc, "py", 0.0), yaw=(yaw + (180 if facing_player else 0)) % 360.0)
    return e


def _press(sc, key=pygame.K_f):
    sc.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=""))


class StoryMeleeTests(unittest.TestCase):
    CASES = ((R.RaidScene, {}), (TR.TrapScene, {"m8_trap_cp": 0}), (MA.MansionScene, {}))

    def _each(self):
        for cls, state in self.CASES:
            with self.subTest(cls.__name__):
                sc = _scene(cls, **state)
                yield sc

    def _swing(self, sc):
        _press(sc)
        self.assertIsNotNone(sc._melee_u())
        for _ in range(int(melee3d.HIT_S * 60) + 3):
            sc.t += 1.0 / 60.0
            sc._melee_tick(1.0 / 60.0)

    def test_front_hit_hurts_and_staggers(self):
        for sc in self._each():
            e = _foe(sc)
            self.assertEqual(sc._melee_prompt()[:2], ("Gun butt", "F"))
            self._swing(sc)
            self.assertEqual(e["hp"], 70 - melee3d.DMG)
            self.assertTrue(e["alive"])
            self.assertGreater(e["next_burst"], sc.t)

    def test_back_hit_is_a_takedown(self):
        for sc in self._each():
            e = _foe(sc, facing_player=False)
            self.assertEqual(sc._melee_prompt()[0], "Takedown")
            self._swing(sc)
            self.assertFalse(e["alive"])

    def test_strike_drops_the_reload_and_keeps_the_ammo(self):
        for sc in self._each():
            sc.mag, reserve = 1, sc.reserve
            sc._begin_reload()
            self.assertTrue(sc.reloading)
            _press(sc)
            self.assertFalse(sc.reloading)
            self.assertEqual((sc.mag, sc.reserve), (1, reserve))
            _press(sc, pygame.K_r)
            self.assertFalse(sc.reloading, "reload started in the middle of the strike")

    def test_out_of_reach_misses(self):
        for sc in self._each():
            e = _foe(sc)
            sc.yaw = (sc.yaw + 180.0) % 360.0
            self._swing(sc)
            self.assertEqual(e["hp"], 70)


if __name__ == "__main__":
    unittest.main()
