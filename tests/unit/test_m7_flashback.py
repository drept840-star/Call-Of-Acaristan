"""Focused unit tests for M7 ending-choice flashback convergence & choice persistence."""
import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

import pygame  # noqa: E402

pygame.init()


class M7FlashbackTests(unittest.TestCase):
    def setUp(self):
        from core.state import STATE
        from cutscenes import m7flashback as FB

        STATE.reset()
        STATE.campaign_choices.clear()
        STATE.reduced_motion = False
        FB.clear_caches()

    def test_campaign_choices_survive_state_reset(self):
        from core.save_system import get_campaign_choices, record_campaign_choice
        from core.state import STATE

        record_campaign_choice("walk_helped", "kid")
        record_campaign_choice("m4_tone", 1)
        record_campaign_choice("m5_guard_kills", 0)
        record_campaign_choice("m7_preps", ["tractor", "loft"])
        STATE.reset()
        merged = get_campaign_choices()
        self.assertEqual(merged.get("walk_helped"), "kid")
        self.assertEqual(merged.get("m4_tone"), 1)
        self.assertEqual(merged.get("m5_guard_kills"), 0)
        self.assertEqual(merged.get("m7_preps"), ["tractor", "loft"])

    def test_cards_reflect_player_choices_and_distinct_routes(self):
        from cutscenes import m7flashback as FB

        sample = {
            "walk_helped": "kid",
            "m3_tone": [0, 0],
            "m4_tone": 1,
            "m5_guard_kills": 0,
            "m5_civ_saved": True,
            "m6_alarm": False,
            "m7_preps": ["tractor", "loft"],
        }
        duty_cards, duty_pills = FB.build_flashback_cards("duty", sample)
        rev_cards, rev_pills = FB.build_flashback_cards("revenge", sample)

        self.assertEqual(len(duty_cards), 7)
        self.assertEqual(len(rev_cards), 7)
        self.assertIn("FED THE KID", duty_cards[0]["stamp"])
        self.assertIn("DEFIANCE", duty_cards[2]["stamp"])
        self.assertIn("PEOPLE", duty_cards[3]["stamp"])
        self.assertIn("NO BLOOD", duty_cards[4]["stamp"])
        self.assertIn("TRACTOR + LOFT", duty_cards[6]["stamp"])
        self.assertEqual(duty_pills, rev_pills)
        # Echoes diverge between the two endings
        self.assertNotEqual(duty_cards[1]["echo"], rev_cards[1]["echo"])
        self.assertNotEqual(duty_cards[3]["echo"], rev_cards[3]["echo"])
        self.assertNotEqual(duty_cards[5]["echo"], rev_cards[5]["echo"])

    def test_outro_timelines_and_scenes_registered(self):
        from core.cutscene_registry import scene_renderer
        from missions.m7 import meta as M7M

        for route, expected_scene in (("duty", "m7_flashback_duty"), ("revenge", "m7_flashback_revenge")):
            shots = M7M.outro_shots(route)
            self.assertEqual(len(shots), 1)
            self.assertEqual(shots[0]["scene"], expected_scene)
            self.assertTrue(shots[0].get("full_frame"))
            self.assertTrue(shots[0].get("self_graded"))
            self.assertTrue(shots[0].get("auto_advance"))
            self.assertIsNotNone(scene_renderer(expected_scene))

    def test_render_all_five_phases_both_routes(self):
        from cutscenes import m7flashback as FB

        # Fast fallback render test across every phase timestamp
        prev = os.environ.get("ACARISTAN_CUTSCENE3D")
        os.environ["ACARISTAN_CUTSCENE3D"] = "0"
        try:
            surf = pygame.Surface((1000, 700))
            stamps = (0, 1200, 3200, 11200, 19800, 22200, 24200, 24950, 25900, 28500, 31750)
            for route, fn in (("duty", FB.draw_duty), ("revenge", FB.draw_revenge)):
                FB.clear_caches()
                FB.prepare(route)
                for t in stamps:
                    surf.fill((0, 0, 0))
                    fn(surf, t)
                    # Sanity: surface is never all-black before the final blackout tick
                    if t < 31700:
                        r, g, b = surf.get_at((500, 350))[:3]
                        s_edge = surf.get_at((200, 120))[:3]
                        self.assertGreater(r + g + b + sum(s_edge), 0, f"{route} blank at t={t}")
        finally:
            if prev is None:
                os.environ.pop("ACARISTAN_CUTSCENE3D", None)
            else:
                os.environ["ACARISTAN_CUTSCENE3D"] = prev

    def test_collage_slots_do_not_overlap_core_or_each_other(self):
        from cutscenes import m7flashback as FB

        rects = [slot[0] for slot in FB.COLLAGE_SLOTS] + [FB.CORE_RECT]
        for i in range(len(rects)):
            self.assertGreaterEqual(rects[i].left, 0)
            self.assertGreaterEqual(rects[i].top, 0)
            self.assertLessEqual(rects[i].right, 1000)
            self.assertLessEqual(rects[i].bottom, 700)
            for j in range(i + 1, len(rects)):
                self.assertFalse(
                    rects[i].colliderect(rects[j]),
                    f"Collage rect {i} overlaps {j}: {rects[i]} vs {rects[j]}",
                )


if __name__ == "__main__":
    unittest.main()
