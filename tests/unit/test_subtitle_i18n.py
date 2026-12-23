"""Unit tests for Romanian subtitle & objective localization (core.subtitles_i18n + pixfont)."""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import pygame  # noqa: E402

from audio import voice  # noqa: E402
from audio.voice_manifest import VOICE_LINES  # noqa: E402
from core import font_coverage, settings_store, subtitles_i18n as i18n, user_settings  # noqa: E402
from ui import pixfont  # noqa: E402

RO_DIACRITICS = "ăâîșțĂÂÎȘȚ"
RO_CEDILLAS = "şţŞŢ"
IDENTICAL_OK = {"Biribel? ...Biribel?!", "Bodi!", "CALL OF ACARISTAN", "Vasile? ...Vasile!"}


class SubtitleI18nTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        pygame.init()
        pygame.font.init()
        i18n.reload_table()

    def tearDown(self) -> None:
        i18n.set_language("en")

    def test_language_switch_and_fallback(self) -> None:
        i18n.set_language("en")
        self.assertEqual(i18n.lang(), "en")
        self.assertFalse(i18n.is_ro())
        self.assertEqual(i18n.tr_line("They framed KRAP."), "They framed KRAP.")
        self.assertEqual(i18n.tr_objective("Reach exfil"), "Reach exfil")
        self.assertEqual(i18n.tr_objective_label(), "OBJECTIVE: ")

        i18n.set_language("ro")
        self.assertEqual(i18n.lang(), "ro")
        self.assertTrue(i18n.is_ro())
        self.assertEqual(i18n.tr_line("They framed KRAP."), "I-au înscenat KRAP-ului.")
        self.assertEqual(i18n.tr_objective("Reach exfil"), "Ajungi la extracție")
        self.assertEqual(i18n.tr_objective_label(), "OBIECTIV: ")
        # Unknown string falls back safely to input without markers or exceptions
        self.assertEqual(i18n.tr_line("Completely unknown line 12345"), "Completely unknown line 12345")
        self.assertEqual(i18n.tr_objective("Unknown objective XYZ"), "Unknown objective XYZ")

    def test_speaker_translation_preserves_proper_names(self) -> None:
        i18n.set_language("ro")
        self.assertEqual(i18n.tr_speaker("NARRATOR"), "NARATOR")
        self.assertEqual(i18n.tr_speaker("CAPTAIN VASILE"), "CĂPITANUL VASILE")
        self.assertEqual(i18n.tr_speaker("PRESIDENT RETARDOVICI"), "PREȘEDINTELE RETARDOVICI")
        self.assertEqual(i18n.tr_speaker("PA SYSTEM"), "SISTEM PA")
        self.assertEqual(i18n.tr_speaker("BIRIBEL"), "BIRIBEL")
        self.assertEqual(i18n.tr_speaker("VASILE"), "VASILE")
        self.assertEqual(i18n.tr_speaker("VOLKOV"), "VOLKOV")
        self.assertEqual(i18n.tr_speaker("LOYALIST COMMS (JAMMED)"), "COMUNICAȚII LOIALISTE (BRUIAT)")

    def test_dynamic_objective_patterns_and_distances(self) -> None:
        i18n.set_language("ro")
        self.assertEqual(
            i18n.tr_objective("Clear hostiles (4 remaining)"),
            "Termină inamicii (4 rămași)",
        )
        self.assertEqual(
            i18n.tr_objective("CLEAR REMAINING IPA CONTACTS (3 left)"),
            "TERMINĂ CONTACTELE IPA RĂMASE (3 rămase)",
        )
        self.assertEqual(
            i18n.tr_objective("Clear IPA cleanup team - wave 2/3 (5 left)"),
            "Termină echipa de lichidare IPA - valul 2/3 (5 rămași)",
        )
        self.assertEqual(
            i18n.tr_objective("Inspect green evidence terminals with [E] (2/3)"),
            "Inspectează terminalele verzi cu dovezi cu [E] (2/3)",
        )
        self.assertEqual(
            i18n.tr_objective("Clear hostiles: 6 guard(s) left."),
            "Termină inamicii: 6 paznici rămași.",
        )
        self.assertEqual(
            i18n.tr_objective("Sprint across the tracks to Maru's gunship! (42 m)."),
            "Aleargă peste șine spre elicopterul lui Maru! (42 m).",
        )
        self.assertEqual(
            i18n.tr_objective("OBJECTIVE: Walk east toward the harbor."),
            "OBIECTIV: Mergi spre est, către port.",
        )
        self.assertEqual(
            i18n.tr_objective("Hold the dock - door cycles in 0:32 - clear 2 sweep hostile(s)."),
            "Ține docul - ușa se deschide în 0:32 - elimină 2 inamici.",
        )

    def test_dynamic_line_patterns_and_prefix_stripping(self) -> None:
        i18n.set_language("ro")
        self.assertEqual(i18n.tr_line("Vasile is down."), "Vasile a căzut.")
        self.assertEqual(i18n.tr_line("Wave 2 inbound. Hold the rack."), "Valul 2 se apropie. Ține emițătorul.")
        self.assertEqual(
            i18n.tr_line('VASILE: "They framed KRAP."'),
            'VASILE: "I-au înscenat KRAP-ului."',
        )

    def test_typewriter_shown_scaling(self) -> None:
        orig = "Hold on."
        tr = "Ține-te bine, nu te mișca."
        self.assertEqual(i18n.tr_shown(orig, tr, 0, len(orig)), (0, len(tr)))
        self.assertEqual(i18n.tr_shown(orig, tr, len(orig), len(orig)), (len(tr), len(tr)))
        self.assertEqual(i18n.tr_shown(orig, tr, None), (len(tr), len(tr)))
        mid_n, mid_tot = i18n.tr_shown(orig, tr, len(orig) // 2, len(orig))
        self.assertEqual(mid_tot, len(tr))
        self.assertGreater(mid_n, 0)
        self.assertLess(mid_n, len(tr))

    def test_pixfont_romanian_diacritics(self) -> None:
        for fname in ("R7", "R5"):
            folded = pixfont.fold(RO_DIACRITICS, fname)
            self.assertEqual(folded, RO_DIACRITICS, f"{fname} stripped diacritics: {folded!r}")
            ced = pixfont.fold(RO_CEDILLAS, fname)
            self.assertEqual(ced, "șțȘȚ", f"{fname} did not map cedillas: {ced!r}")
            f = pixfont.font(fname, 2)
            surf = f.render("Și fără țintă, învățăm!", False, (255, 255, 255))
            self.assertGreater(surf.get_width(), 20)
            self.assertGreater(surf.get_height(), 8)

    def test_ttf_coverage_for_ro_subtitles(self) -> None:
        cov = font_coverage.glyph_coverage()
        ro_data = json.loads(i18n.DEFAULT_RO_PATH.read_text(encoding="utf-8"))
        # Collect every non-ASCII character used across ro_subtitles.json
        non_ascii = set()
        def walk(obj):
            if isinstance(obj, str):
                for ch in obj:
                    if ord(ch) >= 128:
                        non_ascii.add(ch)
            elif isinstance(obj, dict):
                for v in obj.values():
                    walk(v)
            elif isinstance(obj, list):
                for v in obj:
                    walk(v)
        walk(ro_data)
        for face, cps in cov.items():
            missing = [ch for ch in sorted(non_ascii) if ord(ch) not in cps and ch not in ("→",)]
            self.assertEqual(missing, [], f"TTF face {face} missing Romanian glyphs: {missing}")

    def test_full_voice_timeline_and_dialogue_coverage(self) -> None:
        i18n.set_language("ro")
        # 1. All VOICE_LINES
        missing_vo = [
            (vo_id, txt) for vo_id, _sp, txt in VOICE_LINES
            if txt not in IDENTICAL_OK and i18n.tr_line(txt) == txt
        ]
        self.assertEqual(missing_vo, [], f"Untranslated VOICE_LINES: {missing_vo[:5]}")

        # 2. All timelines
        missing_tl = []
        for p in sorted((SRC / "game" / "content" / "timelines").glob("*.json")):
            d = json.loads(p.read_text(encoding="utf-8"))
            for sh in d.get("shots", []):
                t = sh.get("text")
                if t and t not in IDENTICAL_OK and i18n.tr_line(t) == t:
                    missing_tl.append((p.stem, t))
                for ev in sh.get("dialogue_events", []):
                    if isinstance(ev, list) and len(ev) >= 3 and ev[2]:
                        et = ev[2]
                        if et not in IDENTICAL_OK and i18n.tr_line(et) == et:
                            missing_tl.append((p.stem, et))
        self.assertEqual(missing_tl, [], f"Untranslated timeline shots: {missing_tl[:5]}")

        # 3. All dialogues
        missing_dlg = []
        for p in sorted((SRC / "game" / "content" / "dialogue").glob("*.json")):
            d = json.loads(p.read_text(encoding="utf-8"))
            for nid, n in (d.get("nodes") or {}).items():
                t = n.get("text")
                if t and t not in IDENTICAL_OK and i18n.tr_line(t) == t:
                    missing_dlg.append((p.stem, nid, t))
                for c in (n.get("choices") or []):
                    lbl = c.get("label")
                    if lbl and i18n.tr_choice(lbl) == lbl:
                        missing_dlg.append((p.stem, nid + ":choice", lbl))
        self.assertEqual(missing_dlg, [], f"Untranslated dialogues: {missing_dlg[:5]}")

    def test_voice_clip_matching_unaffected_in_romanian(self) -> None:
        i18n.set_language("ro")
        self.assertEqual(voice.find_line("BIRIBEL", "They framed KRAP."), "VO_038")
        self.assertEqual(voice.find_line("VASILE", "No. They framed you first."), "VO_039")
        self.assertEqual(
            voice.find_line("PRESIDENT RETARDOVICI", "Route 12 will be remembered as the day KRAP discipline failed the nation."),
            "VO_001",
        )

    def test_settings_store_validation_and_user_settings(self) -> None:
        norm_ok = settings_store._normalize({"subtitle_lang": "ro"})
        self.assertEqual(norm_ok["subtitle_lang"], "ro")
        norm_bad = settings_store._normalize({"subtitle_lang": "xx"})
        self.assertEqual(norm_bad["subtitle_lang"], "en")

        s = user_settings._Settings()
        s.push_from_raw({"subtitle_lang": "ro"})
        self.assertEqual(s.subtitle_lang, "ro")
        s.push_from_raw({"subtitle_lang": "en"})
        self.assertEqual(s.subtitle_lang, "en")

    def test_headless_render_widgets_in_romanian(self) -> None:
        from ui import hud, radio, speechbox
        from missions.m6 import yard_hud

        i18n.set_language("ro")
        surf = pygame.Surface((1000, 700), pygame.SRCALPHA)
        r1 = speechbox.draw_box(surf, "CAPTAIN VASILE", "Welcome to Acaristan, Biribel. / Hope you enjoyed the scenery.", 40, 62)
        self.assertIsNotNone(r1)
        r2 = speechbox.draw_caption(surf, "NARRATOR", "They framed KRAP.")
        self.assertIsNotNone(r2)
        r3 = radio.draw_comms_card(surf, "VASILE", "Biribel, they spotted you! Alarm is active!", alpha=255)
        self.assertIsNotNone(r3)
        hud.draw_objective_panel(surf, "Locate Volkov in the warehouse")
        yard_hud.objective(surf, "Sprint across the tracks to Maru's gunship! (42 m).", with_radio=False)


if __name__ == "__main__":
    unittest.main()
