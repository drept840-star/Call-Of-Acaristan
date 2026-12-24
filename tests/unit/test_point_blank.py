"""A shot at a body closer than the muzzle must land (shared by every mission)."""
import math
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tests.unit import _helpers  # noqa: F401
from core.state import STATE
from entities import weapons
from missions import m4
from missions.m4 import siege


class PointBlankTests(unittest.TestCase):
    def test_every_gun_hits_at_every_close_range(self):
        with patch("core.save_system.set_slot_progress"):
            m4.start_m4()
            m4.start_mission4_tower_checkpoint()
        self.addCleanup(siege.clear_snapshots)
        px, py = STATE.player.rect.center
        for gun in ("k9_smg", "pistol", "os12"):
            for d in range(0, 100, 4):
                with self.subTest(gun=gun, distance=d):
                    STATE.bullets = []
                    STATE.current_weapon = gun
                    STATE.k9_ammo_in_mag = STATE.os12_ammo_in_mag = STATE.ammo_in_mag = 8
                    STATE.shot_cooldown = STATE.k9_shot_cooldown = STATE.os12_shot_cooldown = 0
                    STATE.is_reloading = False
                    STATE.player.angle = 0.0
                    ex = px + d
                    STATE.enemies = [SimpleNamespace(
                        hp=90, rect=SimpleNamespace(centerx=ex, centery=py),
                        hear_shot=lambda *a: None, alerted=False)]
                    with patch.object(weapons.SETTINGS, "aim_assist", False), \
                            patch("entities.enemy_ai.enemy_hear_shot"):
                        weapons.handle_shoot()
                    b = STATE.bullets[0]
                    # The missions' own test: distance after each step, radius 22.
                    hit = any(math.hypot(b["x"] + b["dx"] * k - ex, b["y"] + b["dy"] * k - py) < 22
                              for k in range(1, 8))
                    self.assertTrue(hit)

    def test_loyalist_rifle_hits_at_every_close_range(self):
        with patch("core.save_system.set_slot_progress"):
            m4.start_m4()
            m4.start_mission4_tower_checkpoint()
        self.addCleanup(siege.clear_snapshots)
        px, py = STATE.player.rect.center
        for d in range(0, 100, 4):
            with self.subTest(distance=d):
                STATE.bullets = []
                e = siege._spawn("loyalist", "N")
                e.rect.center = (px + d, py)
                e.angle = math.pi
                e._shoot(px, py, STATE.bullets, STATE.particles, [])
                b = STATE.bullets[0]
                hit = any(math.hypot(b["x"] + b["dx"] * k - px, b["y"] + b["dy"] * k - py) < 22
                          for k in range(1, 8))
                self.assertTrue(hit)


if __name__ == "__main__":
    unittest.main()
