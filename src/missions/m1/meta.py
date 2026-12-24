"""Mission 1 cutscene data (RPE6 Phase 8 + WP2: the cut as ae.timeline/1).

The escape cut was the last frame-counted sequence in the game: 1080 updates of
`escape_cutscene_timer`, with the phase, the subtitles and every one-shot cue
keyed off that one integer. It is now `m1.escape` - four shots (dashboard,
close-up, truck, rear) whose scenes are the painters registered by
`missions.m1.draw`, played by `app.CutscenePlayer` like every other cut.

The cut was authored in frames and the painters still take one, so frames stay
the authoring unit here and `_ms()` is the single conversion point. Cue and
line stamps are written in the old global frame numbers and land as ms offsets
*inside their own shot* (`_at`), which is what the player fires on - there is no
global frame counter left to read.
"""
from __future__ import annotations

import game.timelines as _timelines  # RPE6 P8: timeline data access
import game.dialogues as _dialogues  # WP4c: radio text is the m1.radio dlg node

ESCAPE_FPS = 60
ESCAPE_FRAMES = 1080        # the old ESCAPE_CUTSCENE_DURATION, now a sanity bound
ESCAPE_VO_NOTEBOOK = "Good. I've got it. Later. You need sleep."   # VO_198 (caption-only)


def _ms(frame):
    """Timeline milliseconds for a frame stamp of the cut (60 fps)."""
    return int(round(frame * 1000.0 / ESCAPE_FPS))


def _at(frame, shot_start):
    """Offset in ms of a cut frame inside the shot that starts at `shot_start`."""
    return _ms(frame) - _ms(shot_start)


# The cut, cut at the painter's phase boundaries and at the two speaking beats.
# `scene_time_offset_ms` keeps each shot's scene on the cut's own clock, so the
# picture is continuous across the cuts.
escape_shots = [
    # 0-134  dashboard / wire close-up, starter catches.
    {"scene": "m1_escape_dashboard", "speaker": None, "text": None,
     "hide_caption": True, "quiet_ui": True, "self_graded": True,
     "auto_advance": True, "hard_cut": True,
     "min_ms": _ms(135), "scene_time_offset_ms": _ms(0), "lighting": (5, 7, 10),
     "cues": ((_at(18, 0), "door_open", 0.45),
              (_at(36, 0), "terminal_glitch", 0.2),
              (_at(60, 0), "terminal_glitch", 0.2),
              (_at(75, 0), "rig_low_boom", 0.2),
              (_at(105, 0), "rig_low_boom", 0.32))},
    # 135-299  Biribel at the wheel.
    {"scene": "m1_escape_closeup", "speaker": None, "text": None,
     "hide_caption": True, "quiet_ui": True, "self_graded": True,
     "auto_advance": True, "hard_cut": True,
     "min_ms": _ms(300) - _ms(135), "scene_time_offset_ms": _ms(135),
     "lighting": (5, 7, 10),
     "cues": ((_at(255, 135), "rig_low_boom", 0.3),)},
    # 300-499  the truck rams the van out through the gate. Vasile takes the
    # notebook over the radio at frame 420 (VO_198, the M6 plant) - the painter
    # draws that caption, the timeline owns the line.
    {"scene": "m1_escape_truck", "speaker": None, "text": None,
     "hide_caption": True, "quiet_ui": True, "self_graded": True,
     "auto_advance": True, "hard_cut": True,
     "min_ms": _ms(500) - _ms(300), "scene_time_offset_ms": _ms(300),
     "lighting": (5, 7, 10),
     "cues": ((_at(339, 300), "rig_metal_collapse", 0.5),
              (_at(340, 300), "rig_impact_crack", 0.45),
              (_at(345, 300), "glass_shatter", 0.35)),
     "dialogue_events": ((_at(420, 300), "VASILE", ESCAPE_VO_NOTEBOOK, True),)},
    # 500-1079  rear view: road, radio handoff, signal tear-down, report card.
    {"scene": "m1_escape_rear", "speaker": None, "text": None,
     "hide_caption": True, "quiet_ui": True, "self_graded": True,
     "auto_advance": True, "hard_cut": True,
     "min_ms": _ms(ESCAPE_FRAMES) - _ms(500), "scene_time_offset_ms": _ms(500),
     "lighting": (5, 7, 10),
     "cues": ((_at(650, 500), "radio_static", 0.22),
              (_at(735, 500), "terminal_glitch", 0.24),
              (_at(820, 500), "menu_click", 0.34))},
]
escape_shots = _timelines.shots("m1.escape", escape_shots)  # WP2: timeline data

# m1.dropoff: the beat after the briefing. The van pulls away down the street while
# Vasile and Biribel talk on the radio. Beat 2 tracks Biribel in closer and beat 3 cuts
# tighter onto the side door; scene_time_offset_ms keeps all three views on the same
# continuous action clock. min_ms covers each line's subtitle hold (subtitle_ms).
dropoff_shots = [
    {"scene": "m1_dropoff", "speaker": "VASILE", "radio": True,
     "text": _dialogues.line("m1.radio", "dropoff_1",
                             "Channel 4. You're on the street. / Two at the shutter, one walking the fence."),
     "min_ms": 4300, "scene_time_offset_ms": 0, "lighting": (5, 7, 10)},
    {"scene": "m1_dropoff_follow", "speaker": "BIRIBEL", "radio": True,
     "text": _dialogues.line("m1.radio", "dropoff_2", "Side door's dark."),
     "min_ms": 2300, "scene_time_offset_ms": 4300, "lighting": (5, 7, 10)},
    {"scene": "m1_dropoff_entry", "speaker": "VASILE", "radio": True,
     "text": _dialogues.line("m1.radio", "dropoff_3", "Then use it. Volkov's inside with the book."),
     "min_ms": 2500, "scene_time_offset_ms": 6600, "lighting": (5, 7, 10)},
]
dropoff_shots = _timelines.shots("m1.dropoff", dropoff_shots)  # WP4c: timeline data

# m1.breach: George (missions.m1.breach3d). First approach to the side door: he clocks
# in, Biribel kicks the door in and shoots him. One 8 s
# clock; update._side_door_breach has settled the world before it plays, so SPACE
# (``skip_film``) can end it at any beat. 3D only (``needs_3d``).
_BREACH = {"quiet_ui": True, "self_graded": True, "auto_advance": True, "hard_cut": True,
           "skip_film": True, "needs_3d": True, "lighting": (5, 7, 10)}
breach_shots = [
    {"scene": "m1_breach_card", "speaker": None, "text": None, "hide_caption": True,
     "min_ms": 2800, "scene_time_offset_ms": 0, "hard_cut_in": True,
     "cues": ((20, "elec_hum", 0.30), (640, "m6_paper", 0.45), (950, "m6_switch_click", 0.8),
              (960, "m8_safety_click", 0.6), (1100, "terminal_beep", 0.22), (1180, "m6_paper", 0.3),
              (1800, "drip_echo", 0.35), (2350, "m8_cloth_1", 0.3)), **_BREACH},
    # Wet steps outside the shut door, closer each time.
    {"scene": "m1_breach_quiet", "speaker": None, "text": None, "hide_caption": True,
     "min_ms": 1800, "scene_time_offset_ms": 2800,
     "cues": ((180, "m8_cloth_2", 0.3), (420, "drip_echo", 0.3), (700, "footstep_wet_1", 0.16),
              (1080, "footstep_wet_2", 0.25), (1430, "footstep_wet_3", 0.36)), **_BREACH},
    {"scene": "m1_breach_kick", "speaker": None, "text": None, "hide_caption": True,
     "min_ms": 950, "scene_time_offset_ms": 4600,
     "cues": ((60, "melee_swing", 0.45), (170, "m8_door_kick", 0.95), (180, "breach", 0.45),
              (210, "rig_metal_collapse", 0.8), (420, "m7_tin_clatter", 0.28),
              (650, "footstep_debris_1", 0.6)), **_BREACH},
    {"scene": "m1_breach_shot", "speaker": None, "text": None, "hide_caption": True,
     "min_ms": 1250, "scene_time_offset_ms": 5550,
     "cues": ((60, "m8_cloth_1", 0.4), (260, "rifle_handle", 0.5), (480, "gunshot", 0.8),
              (495, "bullet_impact_enemy", 0.5), (860, "m6_tink", 0.45), (1000, "m6_body_thud", 0.85),
              (1045, "concrete_impact", 0.3), (1060, "footstep_water_1", 0.35)), **_BREACH},
    {"scene": "m1_breach_floor", "speaker": None, "text": None, "hide_caption": True,
     "min_ms": 1200, "scene_time_offset_ms": 6800,
     "cues": ((60, "m6_tink", 0.25), (150, "door_creak", 0.35), (850, "drip_echo", 0.4)), **_BREACH},
]
breach_shots = _timelines.shots("m1.breach", breach_shots)
