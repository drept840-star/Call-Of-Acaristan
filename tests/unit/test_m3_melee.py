"""Every M3 weapon must start a swing, show it in 3D and land the hit."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tests.unit import _helpers  # noqa: F401
import pygame
from core.state import STATE
from entities import weapons
from missions.m3 import draw3d, systems

FIELDS = dict(active_mission="MISSION3", mission3_stage="breakout", player_disarmed=False,
              weapons_locked=False, player_dead=False, is_reloading=False, reload_timer=0,
              melee_active=False, melee_timer=0, melee_hit_done=False, muzzle_flash_timer=0,
              shots_hit=0, mission2_card=None, mission2_stage="")


class M3MeleeTests(unittest.TestCase):
    def test_every_weapon_swings_and_hits(self):
        for weapon, gun in (("chair_leg", "pistol"), ("shiv", "pistol"),
                            ("sidearm", "pistol"), ("k9_smg", "k9_smg")):
            with self.subTest(weapon=weapon):
                player = SimpleNamespace(rect=pygame.Rect(100, 100, 24, 24), angle=0.0,
                                         rig_weapon_name=lambda gun=gun: gun)
                foe = SimpleNamespace(rect=pygame.Rect(136, 100, 24, 24), hp=200,
                                      on_hit=lambda x, y: None)
                fields = dict(FIELDS, mission3_weapon=weapon, current_weapon=gun,
                              player=player, enemies=[foe])
                with patch.multiple(STATE, create=True, **fields), \
                        patch.object(weapons.audio, "play"), \
                        patch.object(draw3d._m1, "_feet"), \
                        patch.object(draw3d._m1, "_body") as body:
                    weapons.handle_melee()
                    self.assertTrue(STATE.melee_active)
                    drawn = []
                    for _ in range(40):
                        systems._update_mission3_melee([])
                        if not STATE.melee_active:
                            break
                        draw3d._draw_player(None, [])
                        drawn.append(body.call_args.kwargs.get("melee"))
                    self.assertFalse(STATE.melee_active)
                    self.assertTrue(drawn and all(m is not None for m in drawn))
                    self.assertEqual(drawn, sorted(drawn))
                    self.assertEqual(foe.hp, 200 - STATE.melee_damage)


if __name__ == "__main__":
    unittest.main()
