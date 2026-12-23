"""Unit tests for the real studio SFX library and multi-material footstep system."""
import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)


class RealSfxAndSurfacesTest(unittest.TestCase):
    def test_all_sfx_assets_load_in_pygame(self):
        import pygame
        if not pygame.mixer.get_init():
            pygame.mixer.init(frequency=44100, size=-16, channels=2)
        sfx_dir = os.path.join(ROOT, "assets", "sfx")
        self.assertTrue(os.path.isdir(sfx_dir), "assets/sfx directory missing")
        files = sorted(f for f in os.listdir(sfx_dir) if f.endswith((".ogg", ".wav")))
        self.assertGreaterEqual(len(files), 150, "Expected >=150 real SFX files")
        for fn in files:
            snd = pygame.mixer.Sound(os.path.join(sfx_dir, fn))
            self.assertGreater(snd.get_length(), 0.01, f"Empty/corrupt SFX: {fn}")

    def test_all_surface_materials_have_real_and_procedural_footsteps(self):
        from audio import audio as mod
        from core import surfaces

        # Real asset index must cover all material prefixes.
        idx = mod._sfx_index()
        for mat in surfaces.MATERIALS:
            prefix, count = surfaces.footstep_prefix(mat)
            for i in range(1, count + 1):
                key = f"{prefix}_{i}"
                self.assertIn(key, idx, f"Missing real footstep asset for {mat}: {key}")

        # AudioManager.play_footstep succeeds for every material.
        am = mod.AudioManager()
        for mat in surfaces.MATERIALS:
            am.play_footstep(mat, volume=0.35)
            prefix, _ = surfaces.footstep_prefix(mat)
            self.assertTrue(
                any(k.startswith(prefix) and am.sounds.get(k) is not None for k in am.sounds),
                f"AudioManager failed to load footstep for material {mat}",
            )

    def test_procedural_fallback_env_flag(self):
        from audio import audio as mod
        old = os.environ.get("ACA_SFX")
        try:
            os.environ["ACA_SFX"] = "procedural"
            self.assertTrue(mod._sfx_use_procedural())
            self.assertIsNone(mod._load_sfx_asset("gunshot"))
        finally:
            if old is None:
                os.environ.pop("ACA_SFX", None)
            else:
                os.environ["ACA_SFX"] = old

    def test_material_resolvers_across_all_missions(self):
        from core import surfaces as S
        T = S.TILE
        # M1: wet gate, metal bay, debris yard, wood staging, concrete default
        self.assertEqual(S.material_at(15 * T, 24 * T, "MISSION1"), "wet")
        self.assertEqual(S.material_at(13 * T, 21 * T, "MISSION1"), "metal")
        self.assertEqual(S.material_at(5 * T, 6 * T, "MISSION1"), "debris")
        self.assertEqual(S.material_at(5 * T, 21 * T, "MISSION1"), "wood")
        # M2: metal tanker pad, water ditch, tile/grass/dirt via tile_char
        self.assertEqual(S.material_at(22 * T, 18 * T, "MISSION2"), "metal")
        self.assertEqual(S.material_at(11 * T, 21 * T, "MISSION2"), "water")
        self.assertEqual(S.material_at(0, 0, "MISSION2", tile_char="g"), "grass")
        self.assertEqual(S.material_at(0, 0, "MISSION2", tile_char="d"), "dirt")
        # M3: wet shower, grate corridor, metal server room, tile interior
        self.assertEqual(S.material_at(17 * T, 31 * T, "MISSION3"), "wet")
        self.assertEqual(S.material_at(22 * T, 22 * T, "MISSION3"), "grate")
        self.assertEqual(S.material_at(38 * T, 34 * T, "MISSION3"), "metal")
        self.assertEqual(S.material_at(0, 0, "MISSION3", tile_char="O"), "tile")
        # M5: HQ carpet, Quarter wet street, Print wood, Tunnel water
        self.assertEqual(S.material_at(22 * T, 3 * T, "MISSION5", stage="hq"), "carpet")
        self.assertEqual(S.material_at(1 * T, 1 * T, "MISSION5", tile_char=".", stage="quarter"), "wet")
        self.assertEqual(S.material_at(1 * T, 1 * T, "MISSION5", tile_char="O", stage="print"), "wood")
        self.assertEqual(S.material_at(1 * T, 1 * T, "MISSION5", tile_char="W", stage="tunnel"), "water")
        # M6: snow, gravel rail, wood plank, concrete apron, plus yard3d
        self.assertEqual(S.material_at(1 * T, 1 * T, "MISSION6", tile_char="g", stage="customs"), "snow")
        self.assertEqual(S.material_at(1 * T, 1 * T, "MISSION6", tile_char=".", stage="rail"), "gravel")
        self.assertEqual(S.material_at(1 * T, 1 * T, "MISSION6", tile_char="Y", stage="rail"), "wood")
        self.assertEqual(S.material_at(1 * T, 1 * T, "MISSION6", tile_char="L", stage="rail"), "concrete")
        self.assertEqual(S.m6_yard_material(0.0, 0.04, -2.0), "snow")
        self.assertEqual(S.m6_yard_material(0.0, 0.04, -6.0), "gravel")
        self.assertEqual(S.m6_yard_material(0.0, 0.5, 6.0), "concrete")
        # WALK: wood dock, wet alley, debris rubble
        self.assertEqual(S.material_at(38 * T, 5 * T, "WALK"), "wood")
        self.assertEqual(S.material_at(12 * T, 9 * T, "WALK"), "wet")
        self.assertEqual(S.material_at(22 * T, 8 * T, "WALK"), "debris")
        # M7 farm & 3D raid
        self.assertEqual(S.m7_farm_material("grass"), "grass")
        self.assertEqual(S.m7_farm_material("pen"), "mud")
        self.assertEqual(S.m7_farm_material("track"), "gravel")
        self.assertEqual(S.m7_farm_material("hay"), "hay")
        self.assertEqual(S.m7_raid_material(26.0, 0.0), "grass")
        self.assertEqual(S.m7_raid_material(0.0, -10.0), "gravel")
        self.assertEqual(S.m7_raid_material(12.0, 6.0), "hay")
        self.assertEqual(S.m7_raid_material(-12.0, 6.0), "wood")
        # M8 trap & mansion
        self.assertEqual(S.m8_trap_material(3.6, 57.1, on_catwalk=True), "grate")
        self.assertEqual(S.m8_mansion_material(0.0, 0.5, 10.0), "carpet")
        self.assertEqual(S.m8_mansion_material(6.0, 0.5, 10.0), "tile")
        self.assertEqual(S.m8_mansion_material(8.0, 0.5, 30.0), "wood")
        self.assertEqual(S.m8_mansion_material(0.0, 4.5, 38.0), "tile")
        self.assertEqual(S.m8_mansion_material(0.0, 0.0, -25.0), "gravel")
        self.assertEqual(S.m8_mansion_material(20.0, 0.0, -25.0), "grass")

    def test_distinct_weapon_sfx_and_instant_onset(self):
        import numpy as np
        import pygame
        from audio import audio as mod
        from missions import arena as AR
        from net import protocol as P

        if not pygame.mixer.get_init():
            pygame.mixer.init(frequency=44100, size=-16, channels=2)
        freq, _fmt, chans = pygame.mixer.get_init()

        # Arena weapons map to distinct reports
        self.assertEqual(AR.WEAPONS[P.WPN_PISTOL]["sound"], "gunshot")
        self.assertEqual(AR.WEAPONS[P.WPN_OS12]["sound"], "gunshot_rifle")
        self.assertEqual(AR.WEAPONS[P.WPN_K9]["sound"], "gunshot_suppressed")
        self.assertEqual(AR.WEAPONS[P.WPN_SHOTGUN]["sound"], "shotgun_blast")

        # Critical combat SFX must exist and start within 15ms (no silent-lead lag)
        idx = mod._sfx_index()
        for key in ("gunshot", "gunshot_rifle", "gunshot_suppressed", "gunshot_distant",
                    "shotgun_blast", "sniper_crack", "reload", "melee_swing", "melee_hit",
                    "m6_rifle_crack", "m8_rifle_1", "m8_lmg_1", "m8_door_kick", "door_break"):
            self.assertIn(key, idx, f"Missing critical combat SFX: {key}")
            snd = pygame.mixer.Sound(idx[key])
            pcm = np.frombuffer(snd.get_raw(), dtype="<i2").reshape(-1, chans)
            mono = np.max(np.abs(pcm), axis=1).astype(np.float32)
            pk = float(mono.max())
            self.assertGreater(pk, 2000.0, f"Combat SFX too quiet: {key}")
            first = int(np.flatnonzero(mono >= pk * 0.08)[0])
            lead_ms = first * 1000.0 / freq
            self.assertLessEqual(lead_ms, 15.0, f"Combat SFX has {lead_ms:.1f}ms lag: {key}")


if __name__ == "__main__":
    unittest.main()
