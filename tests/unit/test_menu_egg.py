"""Unit tests for Main Menu clickable 3D props and rotary phone lore calls."""
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from tests.unit import _path  # noqa: F401,E402
import pygame  # noqa: E402


class TestMenuEgg(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        if pygame.display.get_surface() is None:
            pygame.display.set_mode((1000, 700))

    def setUp(self):
        from ui import menu_egg
        menu_egg.reset_session(clear_lamp=True)
        menu_egg._egg.biribel_pokes = 0
        menu_egg._egg.biribel_until_ms = 0
        menu_egg._egg.biribel_turn_until_ms = 0
        menu_egg._egg.incoming_idx = 0

    def tearDown(self):
        from ui import menu_egg
        menu_egg.reset_session(clear_lamp=True)

    def test_phone_lazy_audio_generators(self):
        from audio import audio as audio_mod
        for name in ("phone_ring", "phone_pickup", "phone_hangup"):
            fn = audio_mod._gen_phone_ring if name == "phone_ring" else (
                audio_mod._gen_phone_pickup if name == "phone_pickup" else audio_mod._gen_phone_hangup
            )
            wav = fn()
            self.assertTrue(wav.startswith(b"RIFF"), f"{name} did not emit WAV")
            self.assertGreater(len(wav), 512)

    def test_3d_prop_projections_and_clicks(self):
        from ui import main as menu_main
        from ui import menu3d, menu_egg

        menu3d.reset_camera("idle")
        menu_main.draw_menu()
        if menu3d.enabled():
            phone_r = menu3d.prop_rect("phone")
            lamp_r = menu3d.prop_rect("lamp")
            self.assertIsNotNone(phone_r)
            self.assertIsNotNone(lamp_r)
            self.assertEqual(menu3d.prop_at(*phone_r.center), "phone")

        # Lamp toggle updates 3D state
        self.assertTrue(menu3d._S["egg"]["lamp_on"])
        self.assertTrue(menu_egg.trigger_prop("lamp"))
        self.assertFalse(menu3d._S["egg"]["lamp_on"])
        self.assertIn("OFF", menu_egg.brief_override())

        # Notebook & corkboard & mug produce lore readouts
        for prop in ("notebook", "mug", "corkboard", "crt"):
            self.assertTrue(menu_egg.trigger_prop(prop))
            self.assertIsNotNone(menu_egg.brief_override())

        # Biribel pokes turn him around on the 5th click
        for _ in range(5):
            menu_egg.trigger_prop("biribel")
        self.assertTrue(menu3d._S["egg"]["biribel_turned"])

    def test_incoming_ring_and_secret_dialing_do_not_leak_menu_shortcuts(self):
        from ui import main as menu_main
        from ui import menu_egg

        # Advance idle clock past the incoming ring threshold (18s)
        menu_egg.update(19.0)
        self.assertTrue(menu_egg._egg.phone_ringing)
        self.assertIn("INCOMING", menu_egg.brief_override())

        # Answering via P connects an incoming call and pans to phone station
        menu_main.handle_menu_keydown(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_p, "unicode": "p"}))
        self.assertTrue(menu_egg._egg.phone_open)
        self.assertEqual(menu_egg._egg.phone_mode, "call")
        self.assertEqual(menu_egg.station_override(), "phone")
        menu_main.draw_menu()

        # Switch to dialpad, dial 4471 via keyboard, and ensure digit '1' does NOT trigger menu button 1
        menu_egg._egg.phone_mode = "dial"
        menu_egg._egg.dial_digits = ""
        for ch, k in (("4", pygame.K_4), ("4", pygame.K_4), ("7", pygame.K_7), ("1", pygame.K_1)):
            menu_main.handle_menu_keydown(pygame.event.Event(pygame.KEYDOWN, {"key": k, "unicode": ch}))
        self.assertEqual(menu_main.consume_keyboard_trigger(), -1)
        self.assertEqual(menu_egg._egg.dial_digits, "4471")

        # Submit with Return -> hits BUILD 4471 secret call
        menu_main.handle_menu_keydown(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_RETURN, "unicode": "\r"}))
        self.assertEqual(menu_egg._egg.phone_mode, "call")
        self.assertEqual(menu_egg._egg.call_entry["speaker"], "SYSTEM")
        self.assertIn("4471", menu_egg._egg.call_entry["text"])
        menu_main.draw_menu()

        # ESC hangs up
        menu_main.handle_menu_keydown(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE, "unicode": ""}))
        self.assertFalse(menu_egg._egg.phone_open)
        self.assertIsNone(menu_egg.station_override())


if __name__ == "__main__":
    unittest.main()
