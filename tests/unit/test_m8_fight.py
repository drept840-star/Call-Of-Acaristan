"""M8 Revenge fight on the rebuilt Route 12: the way through it, and its rules."""
import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src"))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

pygame.init()
pygame.display.set_mode((1000, 700))

from core.state import STATE
from entities.player import Player
from missions.m8.revenge import fight3d as X
from missions.m8.revenge import fight_brain as FB
from missions.m8.revenge import fight_world as FW


class _Keys(dict):
    def __getitem__(self, code):
        return self.get(code, False)


class FightTest(unittest.TestCase):
    def setUp(self):
        self.was = {k: getattr(STATE, k, None) for k in ("player", "dt", "m8_trap_cp", "mission8_stage")}
        STATE.player, STATE.dt = Player(64, 64), 1.0 / 60.0

    def tearDown(self):
        X.abort()
        for k, v in self.was.items():
            setattr(STATE, k, v)

    def scene(self, cp):
        STATE.m8_trap_cp = cp
        s = X.scene()
        s.begin()
        s.audio = None
        return s

    def run_for(self, s, seconds, keys=None):
        for _ in range(int(seconds * 60)):
            s.update(keys or _Keys())

    def test_every_checkpoint_opens_on_its_own_phase(self):
        for cp, phase in ((0, "barrier"), (1, "dark"), (2, "tractor"), (4, "stand"), (3, "clear")):
            s = self.scene(cp)
            self.assertEqual(s.phase, phase)
            self.assertFalse(s.world.blocked(s.px, s.pz), phase)
            self.assertEqual(s.brain.sniper["up"], cp < 3)

    def test_the_drive_is_clear_of_solids(self):
        w = FW.World(False)
        for i in range(int(X.WAY_M * 2)):
            x, z, yaw = X.on_way(i * 0.5)
            a = math.radians(yaw)
            for ahead in (-1.2, 0.0, 1.8):
                self.assertFalse(w.blocked(x + math.sin(a) * ahead, z + math.cos(a) * ahead), (i, ahead))
            self.assertFalse(w.blocked(x - math.sin(a) * 2.8, z - math.cos(a) * 2.8), "nowhere to walk at %d" % i)

    def test_the_lamps_bring_the_dark(self):
        s = self.scene(0)
        for lamp in range(3):
            self.assertIsNotNone(s.sniper_needs())
            s._kill_power(lamp)
        STATE.player.hp = 100
        self.run_for(s, 4.0)
        self.assertEqual(s.phase, "dark")
        self.assertEqual(STATE.m8_trap_cp, 1)
        self.assertEqual(s.power(50.0), 0.0)

    def test_the_band_stops_for_the_blackout_and_the_sign(self):
        s = self.scene(0)
        self.assertEqual(s.score(), "rev_ambush")
        s.out_at = s.t
        self.assertIsNone(s.score())
        for cp, cue in ((1, "rev_hunted"), (2, "rev_tractor"), (4, "rev_stand")):
            s = self.scene(cp)
            self.assertEqual(s.score(), cue)
        s._begin_sign()
        s.sign_t = X.RIP
        self.assertIsNone(s.score())

    def test_the_sniper_needs_light(self):
        s = self.scene(1)
        self.assertIsNone(s.sniper_needs())

    def test_down_behind_concrete_no_torch_finds_him(self):
        s = self.scene(1)
        s.brain.enemies.clear()
        e = s.brain.man("rifle", s.px, s.pz + 9.0, "search")
        e["torch"], e["sweep"] = True, 0.0
        s.duck_k = 1.0
        self.assertTrue(s.world.low_cover((s.px, s.pz), (e["x"], e["z"])))
        s.brain._spot(e, 0.5)
        self.assertEqual(e["seen"], 0.0)
        s.duck_k = 0.0
        s.brain._spot(e, 0.5)
        self.assertGreater(e["seen"], 0.0)

    def test_the_tractor_waits_for_him(self):
        s = self.scene(2)
        s.px, s.pz = s.trac["x"] + 6.0, s.trac["z"] - 14.0
        s.hurt_player = lambda *a, **k: None
        try:
            self.run_for(s, 3.0)
            self.assertEqual(s.trac["s"], 0.0)
            for _ in range(240):
                s.px, _y, s.pz = s.on_tractor((0.0, 0.0, -2.8))
                s.update(_Keys())
            self.assertGreater(s.trac["s"], 1.5)
        finally:
            del s.hurt_player

    def test_the_sign_takes_the_sniper_and_skips(self):
        for skip in (False, True):
            s = self.scene(2)
            s.trac["s"] = X.WAY_M
            s._begin_sign()
            self.run_for(s, 1.0)
            if skip:
                s.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
            else:
                self.run_for(s, X.SIGN_S)
            self.assertEqual(s.phase, "stand")
            self.assertFalse(s.brain.sniper["up"])
            self.assertTrue(s.world.signs_down)
            self.assertEqual(STATE.m8_trap_cp, 4)
            self.assertEqual(sum(e["alive"] for e in s.brain.enemies if e["mode"] in ("post", "hunt")) >= len(FB.STAND), True)

    def test_every_phase_draws(self):
        out = pygame.Surface((1000, 700))
        for cp in (0, 1, 2, 4, 3):
            s = self.scene(cp)
            self.run_for(s, 0.2)
            s.draw(out)
            self.assertGreater(sum(pygame.transform.average_color(out)[:3]), 12, cp)


if __name__ == "__main__":
    unittest.main()
