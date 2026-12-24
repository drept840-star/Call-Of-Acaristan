"""M4 simulates molotovs: they clear Biribel's barricades and burn loyalists."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.unit import _helpers  # noqa: F401
from core import save_system
from core.state import STATE
from entities import weapons
from missions import m4
from missions.m4 import fortify, siege


class _NoKeys:
    def __getitem__(self, key):
        return False


class M4MolotovTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # Checkpoints write slot progress: keep that off the real save.
        guard = patch.object(save_system, "SAVE_FILE", str(Path(tmp.name) / "save.json"))
        guard.start()
        self.addCleanup(guard.stop)
        self.addCleanup(siege.clear_snapshots)
        siege.clear_snapshots()
        m4.start_m4()
        m4.start_mission4_tower_checkpoint()

    def _throw(self, target):
        with patch("game.topdown3d.mouse_world", return_value=target):
            weapons.handle_throw_bottle()

    def test_bottle_crosses_own_barricade_and_burns_a_loyalist(self):
        door = (17, 21)
        fortify._place(door, "plate")
        x, y = fortify.site_center(*door)
        for a in STATE.m4_allies:
            a["armed"] = False
        e = siege._spawn("loyalist", "S")
        STATE.player.rect.center = (x, y - 128)
        before = STATE.player_bottles
        self._throw((x, y + 128))
        self.assertEqual(STATE.player_bottles, before - 1)
        for _ in range(60):
            e.rect.center = (x, y + 128)
            m4.game_update(_NoKeys())
            if STATE.molotov_fires:
                break
        self.assertEqual(STATE.thrown_bottles, [])
        self.assertGreater(STATE.molotov_fires[0]["y"], y + 32)
        for _ in range(200):
            e.rect.center = (x, y + 128)
            m4.game_update(_NoKeys())
        self.assertLessEqual(e.hp, 0)

    def test_wave_restart_restores_the_count_and_clears_the_fire(self):
        STATE.player_bottles = 3
        siege.snapshot(2, 5700)
        self._throw(STATE.player.rect.center)
        weapons.spawn_molotov_fire(500, 500, [])
        m4.start_mission4_tower_checkpoint()
        self.assertEqual(STATE.player_bottles, 3)
        self.assertEqual((STATE.thrown_bottles, STATE.molotov_fires, STATE.fire_zones), ([], [], []))

    def test_restock_stops_at_the_cap(self):
        for _ in range(9):
            siege.add_bottle(0, 0)
        self.assertEqual(STATE.player_bottles, 4)


if __name__ == "__main__":
    unittest.main()
