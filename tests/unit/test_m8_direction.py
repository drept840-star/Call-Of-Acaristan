"""Regression coverage for the Mission 8 presentation and progression changes."""
from pathlib import Path
import unittest
from unittest.mock import patch

from tests.unit import _helpers  # noqa: F401 - headless pygame and src
import pygame
from core.state import STATE
from missions.m8 import arcade, director, flow, m8_audio, meta
from missions.m8.duty.mansion3d import MansionScene
from missions.m8.revenge.trap3d import TrapScene


class DirectionTests(unittest.TestCase):
    def setUp(self):
        for name in ("dt", "m8_trap_cp", "m8_mansion_cp"):
            self.addCleanup(setattr, STATE, name, getattr(STATE, name, 0))
        STATE.dt = 1/60
        STATE.m8_trap_cp = STATE.m8_mansion_cp = 0

    def test_gallery_access_from_both_balconies(self):
        for side in (-1, 1):
            s = MansionScene()
            s._setup(2)
            with patch.object(s.brain, "pending", return_value=False):
                s._waves()
            self.assertEqual(s.phase, "blackout")
            self.assertFalse(s.power_restored)
            s.py = 5.2
            s.px = side*10.4
            for z in range(27, 10, -1):
                self.assertFalse(s.world.blocked(s.px, z, y=s.py), (side, z))
            s.pz = arcade.PANEL_Z
            self.assertEqual(s._hold_action(), "power")
            s._hold({pygame.K_e: True}, STATE.dt)
            s._waves()
            self.assertEqual((s.phase, s.cp), ("study_door", 3))
            s._setup(3)
            self.assertTrue(s.power_restored)

    def test_retry_keeps_chandelier_and_portrait(self):
        s = MansionScene()
        s._setup(1)
        s.pz = 9
        director.house_tick(s)
        self.assertEqual(s.fall_at, s.t)
        s.t += 2
        director.house_tick(s)
        self.assertTrue(s.landed)
        s.cars[0]["burned"] = True
        s.chand[0]["state"] = "down"
        s._checkpoint(2)
        s._setup(2)
        self.assertTrue(s.cars[0]["burned"])
        self.assertEqual(s.chand[0]["state"], "down")
        self.assertTrue(s.landed)
        self.assertFalse(s.cams_alive)

    def test_radio_pause_skip_and_retry(self):
        s = TrapScene()
        s._active = True
        s._setup(2)
        s.cp_state = s._cp_snapshot()
        s._check_radio()
        self.assertTrue(s.cp_state["radio"])
        self.assertFalse(s.lines)
        before = s.t
        s.update({})
        self.assertEqual(s.t, before)
        s.paused = True
        age = s.memory_elapsed
        s.update({})
        self.assertEqual(age, s.memory_elapsed)
        s.paused = False
        s.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
        self.assertIsNone(s.memory_elapsed)
        self.assertTrue(s.lines)
        s._setup(2)
        self.assertTrue(s.radio_checked)
        self.assertIsNone(s.memory_elapsed)

    def test_gantry_light_continuity(self):
        s = TrapScene()
        s._setup(2)
        self.assertTrue(s.floods_on)
        with patch.object(flow, "on_gantry_reached"):
            s._road_clear()
        self.assertFalse(s.floods_on)
        s._setup(3)
        self.assertFalse(s.floods_on)
        self.assertGreaterEqual(s.t-s.sunrise_at, 4)

    def test_silent_shots_and_assets(self):
        for stage, name in (("meet", "m8_meet_watcher"), ("friends", "m8_friends_silence"),
                            ("d_approach", "m8d_approach_hall"), ("epilogue", "m8_epi_boxcar")):
            shots = [x for x in meta.film_shots(stage) if x["scene"] == name]
            self.assertEqual(len(shots), 1)
            self.assertEqual((shots[0]["text"], shots[0]["speaker"]), ("", ""))
            self.assertIn(name, m8_audio.FILM)
        root = Path(__file__).resolve().parents[2]
        for cue in ("procession", "glass", "absence", "four", "oath", "rev_ambush", "rev_hunted",
                    "rev_tractor", "rev_stand", "rev_ladder", "rev_trigger", "rev_after", "rev_reserve"):
            with (root / m8_audio.MUSIC[cue][0]).open("rb") as stream:
                self.assertEqual(stream.read(4), b"OggS")
